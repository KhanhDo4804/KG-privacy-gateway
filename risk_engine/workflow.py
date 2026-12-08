"""Trusted offline worker for approved policy builds and mitigation review."""
from __future__ import annotations

from datetime import datetime, timezone
from hashlib import sha256
import json
import re
from subprocess import TimeoutExpired
from time import sleep

from audit_demo.v3_state import PostgresProject
from audit_demo.service import DataError
from audit_storage.neo4j_store import Neo4jStore
from audit_storage.postgres import PostgresStore
from audit_storage.settings import Settings
from company_rag.v3_dataset import DATASET, DEFAULT_OUTPUT, ROOT, graph_key, json_bytes, legacy_data_path, load_dataset
from company_rag.v3_graphs import identity_rows
from .experiment import CACHE_ROOT, assess, input_hash, write_json
from .mitigation import apply_changes, apply_policy, propose, release_gate
from .ranked import analysis_for, plan_ranked
from .reporting import report_html, write_pdf
from .utility import utility


PRIVATE = legacy_data_path(ROOT, "private", "risk_v3_1") / "workflow"
VERSIONS = CACHE_ROOT / "versions"


def _publish_snapshot(settings, directory, version, release, scope, seed):
    key = graph_key(seed, version, "derived", scope["level"])
    triples = [tuple(triple) for triple in release["triples"]]
    digest = sha256("".join("\t".join(triple) + "\n" for triple in triples).encode()).hexdigest()
    metadata = {"graph_key": key, "dataset": "company_minh_hoa", "release_id": version, "corpus": scope["level"],
                "graph_hash": digest, "node_count": len(release["nodes"]), "edge_count": len(triples)}
    store = Neo4jStore(settings.neo4j_uri, settings.neo4j_user, settings.neo4j_password, settings.neo4j_database)
    try:
        store.import_graph(metadata, release["nodes"], triples)
    finally:
        store.close()
    write_json(directory / "release.json", release)
    return key


def _assessment(state, data, release, public, scope, counts=None):
    policy = {**data["policy/policy.json"], "relation_labels": state["policy"]["labels"]}
    identities = identity_rows(data["source.json"], state["configuration"]["seed"])
    usefulness = utility(release, data["source.json"], identities, data["plan.json"], counts)
    metrics, rows = assess(release, public, seed=state["configuration"]["seed"], level=scope["level"], exposure=scope["exposure"],
                           ks=(scope["k"],), policy=policy, release_ids=identities,
                           public_ids=data["evaluation/public_identity.json"], utility_result=usefulness)
    return metrics[0], rows


def _process_llm(project, kind: str, job: dict) -> dict:
    from llm_client import LLM_NOT_CONFIGURED, LLMClient, LLMError, LLMNotConfigured
    from llm_client.tasks import classify_relation, explain_evidence

    finished = {"status": "pending", "message": LLM_NOT_CONFIGURED}
    try:
        client = LLMClient()
        if client.provider == "openrouter":
            function = classify_relation if kind == "classification" else explain_evidence
            result = function(client, **job["input"])
            finished = {"status": "completed", "result": result}
    except LLMNotConfigured as error:
        finished["message"] = str(error)
    except LLMError as error:
        finished = {"status": "rejected", "message": str(error)}
    except ValueError:
        finished = {"status": "pending", "message": LLM_NOT_CONFIGURED}

    def update(state):
        jobs = state["llm_jobs"]
        jobs[kind] = {"id": job["id"], "scope": job["scope"], **finished}
        return state

    for _ in range(3):
        latest = project.read()
        current = latest.get("llm_jobs", {}).get(kind, {})
        if (current.get("id"), current.get("status")) != (job["id"], "queued"):
            return {"status": "llm_stale", "kind": kind}
        try:
            project.change(latest["revision"], "evaluator", "llm_reviewed", update)
            return {"status": "llm_" + finished["status"], "kind": kind}
        except DataError as error:
            if error.status_code != 409:
                raise
    return {"status": "llm_retry", "kind": kind}


def process(project, settings) -> dict:
    state = project.read()
    for kind, job in sorted(state.get("llm_jobs", {}).items()):
        if job["status"] == "queued":
            return _process_llm(project, kind, job)
    scope = state.get("graph")
    if not scope:
        return {"status": "idle"}
    proposal = state.get("proposal") or {}
    review = state.get("reaudit") or {}
    waiting_policy = scope["status"] == "awaiting_evaluator"
    waiting_proposal = proposal.get("status") == "pending_evaluator"
    waiting_review = review.get("status") == "pending_evaluator"
    if not (waiting_policy or waiting_proposal or waiting_review):
        return {"status": "idle"}
    seed = state["configuration"]["seed"]
    manifest, data = load_dataset(DEFAULT_OUTPUT / str(seed))
    if sha256(json_bytes(manifest)).hexdigest() != state["configuration"]["input_sha256"]:
        raise ValueError("Manifest offline khác phiên bản đang được duyệt.")
    release = data[f"release/{scope['level']}.json"]
    public = data[f"public_web/{scope['exposure']}.json"]
    labels = state["policy"]["labels"]
    if waiting_policy:
        release = apply_policy(release, labels)
        version = input_hash(state["configuration"]["input_sha256"], state["policy"], scope, "policy")
        folder = VERSIONS / version
        metrics, rows = _assessment(state, data, release, public, scope)
        key = _publish_snapshot(settings, folder, version, release, scope, seed)
        write_json(folder / "audit.json", {"metrics": metrics, "predictions": rows})

        def built(record):
            public_key = graph_key(seed, record["configuration"]["input_sha256"], "public_web", scope["exposure"])
            record["graph"].update(status="ready", version=version, graph_key=key, public_graph_key=public_key)
            return record

        project.change(state["revision"], "evaluator", "graph_built", built)
        return {"status": "graph_ready", "version": version}
    if scope.get("version"):
        release = json.loads((VERSIONS / scope["version"] / "release.json").read_bytes())
    if waiting_proposal:
        identifier = input_hash(state["configuration"], scope, state["policy"], proposal)
        identities = identity_rows(data["source.json"], seed)
        analysis = analysis_for(state, data)
        try:
            if proposal["strategy"] in {"ranked", "greedy"}:
                plan = plan_ranked(state, data, release, public, identities, analysis)
            else:
                plan = propose(data, release, public, scope, proposal["strategy"], labels, identities)
        except ValueError:
            def rejected(record):
                record["proposal"].update(status="rejected", message="Cần kiểm tra phiên bản và tạo lại đề xuất.")
                return record

            project.change(state["revision"], "evaluator", "mitigation_rejected", rejected)
            return {"status": "proposal_rejected"}
        write_json(PRIVATE / f"{identifier}.json", plan)

        def proposed(record):
            record["proposal"].update(status="proposed", strategy=plan["strategy"], proposal_id=identifier,
                                      summary=plan["summary"], count=len(plan["changes"]),
                                      analysis=analysis, selected=plan.get("selected", []), stop=plan.get("stop"))
            return record

        project.change(state["revision"], "evaluator", "mitigation_proposed", proposed)
        return {"status": "proposed", "changes": len(plan["changes"])}

    if (state.get("approval") or {}).get("proposal_id") != proposal.get("proposal_id"):
        raise ValueError("Phê duyệt không khớp đề xuất cần kiểm toán lại.")
    plan = json.loads((PRIVATE / f"{proposal['proposal_id']}.json").read_bytes())
    revised = apply_changes(release, plan["changes"], plan["nodes"])
    version = input_hash(proposal["proposal_id"], revised)
    folder = VERSIONS / version
    counts = dict.fromkeys(("relabel", "generalize", "rekey", "suppress"), 0)
    counts[plan["strategy"]] = len(plan["changes"])
    metrics, rows = _assessment(state, data, revised, public, scope, counts)
    gate = release_gate(metrics, rows, data["policy/policy.json"])
    key = _publish_snapshot(settings, folder, version, revised, scope, seed)
    result = {"status": "completed", "version": version, "graph_key": key, "metrics": metrics, "gate": gate,
              "release_sha256": sha256(json_bytes(revised)).hexdigest(), "pdf": "pending"}
    ready = {**state, "reaudit": result}
    report = folder / "report.html"
    log = project.log()
    log.append({"revision": state["revision"] + 1, "occurred_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                "actor": "evaluator", "action": "reaudit_completed"})
    report.write_text(report_html(ready, log), encoding="utf-8")
    try:
        write_pdf(report, folder / "report.pdf")
        result["pdf"] = "ready"
    except (OSError, RuntimeError, TimeoutExpired):
        pass

    def completed(record):
        record["reaudit"] = result
        return record

    project.change(state["revision"], "evaluator", "reaudit_completed", completed)
    return {"status": "reaudited", "version": version, "gate_passed": gate["passed"], "pdf": result["pdf"]}


def retry_pdf(project) -> dict:
    state = project.read()
    review = state.get("reaudit") or {}
    version = review.get("version", "")
    if review.get("status") != "completed" or not re.fullmatch(r"[0-9a-f]{64}", version):
        raise ValueError("Cần kiểm toán lại trước khi tạo bản PDF.")
    folder = VERSIONS / version
    report = folder / "report.html"
    report.write_text(report_html(state, project.log()), encoding="utf-8")
    write_pdf(report, folder / "report.pdf")

    def ready(record):
        record["reaudit"]["pdf"] = "ready"
        return record

    if review["pdf"] != "ready":
        project.change(state["revision"], "evaluator", "report_ready", ready)
    return {"status": "pdf_ready", "version": version}


def sync_grid(project) -> dict:
    cells = 0
    for seed in (4242, 7):
        directory = CACHE_ROOT / str(seed)
        index = json.loads((directory / "index.json").read_bytes())
        for level in index["levels"]:
            for exposure in index["exposures"]:
                artifact = json.loads((directory / "cells" / f"{level}-{exposure}.json").read_bytes())
                digest = input_hash(index["input_sha256"], level, exposure, index["k"])
                if artifact["input_sha256"] != digest:
                    raise ValueError("Hash cache công khai không khớp phiên bản lưới.")
                project.metrics(seed, level, exposure, digest, artifact["metrics"])
                cells += len(artifact["metrics"])
    return {"status": "synced", "cells": cells}


def run_workflow(watch: bool = False, *, pdf: bool = False, sync: bool = False) -> dict:
    settings = Settings.from_env()
    settings.require_database()
    project = PostgresProject(PostgresStore(settings.postgres_audit_dsn))
    if pdf:
        return retry_pdf(project)
    if sync:
        return sync_grid(project)
    while True:
        try:
            result = process(project, settings)
        except DataError as error:
            if not watch or error.status_code != 409:
                raise
            result = {"status": "stale_revision"}
        if not watch:
            return result
        if result["status"] != "idle":
            print(json.dumps(result, ensure_ascii=False), flush=True)
        sleep(2)


def prepare_reveal(seed: int, target: str) -> Path:
    manifest, _ = load_dataset(DEFAULT_OUTPUT / str(seed))
    version = sha256(json_bytes(manifest)).hexdigest()
    settings = Settings.from_env()
    settings.require_database(vault=True)
    vault = PostgresStore(settings.postgres_vault_dsn, settings.vault_encryption_key)
    with vault._connect() as connection:
        row = connection.execute(
            "SELECT source_id FROM vault.release_aliases WHERE dataset=%s AND release_id=%s "
            "AND entity_type='employee' AND identified_key=%s", (DATASET, version, target),
        ).fetchone()
    if not row:
        raise ValueError("Hồ sơ không có trong seed đã chọn.")
    fields = vault.get_pii(DATASET, version, "employee", str(row["source_id"]))
    if fields is None:
        raise ValueError("Vault chưa có dữ liệu liên hệ cho hồ sơ.")
    path = PRIVATE / "reveal" / str(seed) / f"{target}.json"
    write_json(path, {"seed": seed, "target": target, "name": fields["full_name"]})
    return path
