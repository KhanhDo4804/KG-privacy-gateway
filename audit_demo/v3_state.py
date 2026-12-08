"""Persist project workflow state without granting access to the offline store."""
from copy import deepcopy
from datetime import datetime, timezone
import os
import re
from threading import Lock

from psycopg.types.json import Jsonb

from .service import DataError


PROJECT = "minh_hoa_v31"


def project_namespace(variable, default):
    key = os.environ.get(variable, default)
    if not re.fullmatch(r"[a-z0-9_-]{1,64}", key):
        raise ValueError("Tên dự án cục bộ không hợp lệ.")
    return key


def initial_state() -> dict:
    return {"revision": 0, "configuration": None, "policy": None, "graph": None, "audit": None,
            "proposal": None, "approval": None, "reaudit": None, "publication": None, "llm_jobs": {}}


def _check_revision(current, revision):
    if current["revision"] != revision:
        raise DataError("Dự án đã có thay đổi. Hãy tải lại dữ liệu.", 409)


class MemoryProject:
    def __init__(self):
        self.state = initial_state()
        self.events = []
        self.lock = Lock()

    def read(self):
        with self.lock:
            return deepcopy(self.state)

    def change(self, revision, actor, action, update):
        with self.lock:
            _check_revision(self.state, revision)
            result = update(deepcopy(self.state))
            result["revision"] += 1
            self.state = result
            self.events.append({"revision": result["revision"], "actor": actor, "action": action,
                                "occurred_at": datetime.now(timezone.utc).isoformat()})
            return deepcopy(result)

    def log(self):
        with self.lock:
            return deepcopy(self.events)

    def metrics(self, seed, level, exposure, digest, fallback):
        return fallback


class PostgresProject:
    def __init__(self, store, project=None):
        self.store = store
        self.project = project if project is not None else project_namespace("MACH_V31_PROJECT", PROJECT)

    def read(self):
        with self.store._connect() as db:
            row = db.execute("SELECT state FROM app.v3_project WHERE project_id=%s", (self.project,)).fetchone()
            return row["state"] if row else initial_state()

    def change(self, revision, actor, action, update):
        with self.store._connect() as db:
            db.execute("INSERT INTO app.v3_project VALUES (%s, 0, %s) ON CONFLICT DO NOTHING",
                       (self.project, Jsonb(initial_state())))
            row = db.execute("SELECT state FROM app.v3_project WHERE project_id=%s FOR UPDATE", (self.project,)).fetchone()
            state = row["state"]
            _check_revision(state, revision)
            state = update(state)
            state["revision"] += 1
            db.execute("UPDATE app.v3_project SET revision=%s, state=%s WHERE project_id=%s",
                       (state["revision"], Jsonb(state), self.project))
            db.execute("INSERT INTO app.v3_project_log(project_id,revision,actor,action) VALUES (%s,%s,%s,%s)",
                       (self.project, state["revision"], actor, action))
            return state

    def log(self):
        with self.store._connect() as db:
            return list(db.execute("SELECT revision, occurred_at, actor, action FROM app.v3_project_log "
                                   "WHERE project_id=%s ORDER BY revision", (self.project,)))

    def metrics(self, seed, level, exposure, digest, fallback):
        key = seed, level, exposure, digest
        with self.store._connect() as db:
            row = db.execute("SELECT metrics FROM app.v31_grid_cache WHERE "
                             "(seed,level,exposure,input_sha256)=(%s,%s,%s,%s)", key).fetchone()
            if row:
                return row["metrics"]
            db.execute("INSERT INTO app.v31_grid_cache VALUES (%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING",
                       (*key, Jsonb(fallback)))
            return fallback
