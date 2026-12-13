"""Versioned Gateway relation policies kept in the trusted zone.

The admin edits relation labels and approves additions. Node types and forward direction describe the export format.
"""


from __future__ import annotations

import csv
from dataclasses import dataclass
from datetime import datetime, timezone
from hashlib import sha256
import io
import json
from pathlib import Path
import threading
from tempfile import NamedTemporaryFile

from risk_engine.export_gateway import CATALOG, HEADER, KINDS, ORDINARY, SENSITIVE, parse_relations
from risk_engine.policy_schema import IDENTIFIER

HR_DOMAIN = "nhan_su"
SCORE_COLUMNS = ("loai", "kieu_dau", "kieu_duoi", "chieu_xuoi")


@dataclass(frozen=True)
class DomainPolicy:
    name: str
    version: int
    threshold: float | None
    content: bytes
    person_type: str = "employee"

    @property
    def rows(self):
        return parse_relations(self.content)

    @property
    def signature(self):
        return (self.name == HR_DOMAIN, self.threshold, self.person_type,
                tuple((name, *(row[col] for col in SCORE_COLUMNS)) for name, row in sorted(self.rows.items())))

EDITABLE = {"loai": (ORDINARY, SENSITIVE, CATALOG)}
READ_ONLY_NOTE = {
    "nguoi_ngoai_biet": "Cột nguoi_ngoai_biet chỉ để xem.",
}


class PolicyError(ValueError):
    def __init__(self, message: str, status_code: int = 422):
        super().__init__(message)
        self.status_code = status_code


def csv_bytes(rows: list[dict]) -> bytes:
    """Same layout as the exporter: header, one row per relation, `\\n` line ends."""
    lines = [",".join(HEADER)] + [",".join(row[column] for column in HEADER) for row in rows]
    return ("\n".join(lines) + "\n").encode("utf-8")


def _pct(value: float) -> str:
    return f"{value * 100:.1f}".replace(".", ",") + "%"


class PolicyStore:
    def __init__(self, folder: Path):
        self.folder = folder
        self._lock = threading.Lock()

    def _meta(self) -> dict:
        path = self.folder / "policy.json"
        return json.loads(path.read_bytes()) if path.is_file() else {}

    def version(self) -> int:
        return int(self._meta().get("version", 1))

    def approved(self, kind: str) -> bytes | None:
        path = self.folder / kind / "quan_he.csv"
        return path.read_bytes() if path.is_file() else None

    def rows(self, kind: str) -> list[dict]:
        content = self.approved(kind)
        return list(parse_relations(content).values()) if content else []

    def domain_names(self) -> list[str]:
        return [HR_DOMAIN, *sorted(path.name for path in (self.folder / "domains").glob("*")
                                  if path.name != HR_DOMAIN and IDENTIFIER.fullmatch(path.name)
                                  and any(item.stem.isdecimal() for item in path.glob("*.json")))]

    def known_relations(self) -> dict[str, list[list[str]]]:
        """Relation names of every approved policy per kind, so the portal can tell which uploads need a request."""
        policies = {kind: [self.domain(name, kind) for name in self.domain_names()] for kind in KINDS}
        return {kind: [sorted(policy.rows) for policy in found if policy is not None] for kind, found in policies.items()}

    def domain(self, name: str, kind: str) -> DomainPolicy | None:
        if name == HR_DOMAIN:
            with self._lock:
                content = self.approved(kind)
                return DomainPolicy(name, self.version(), None, content) if content is not None else None
        if kind != "nhay_cam" or not IDENTIFIER.fullmatch(name):
            return None
        paths = [path for path in (self.folder / "domains" / name).glob("*.json") if path.stem.isdecimal()]
        if not paths:
            return None
        path = max(paths, key=lambda item: int(item.stem))
        item = json.loads(path.read_bytes())
        return DomainPolicy(name, int(path.stem), None, csv_bytes(item["relations"]), item["person_type"])

    def matching(self, kind: str, relations: set[str]) -> list[DomainPolicy]:
        choices = (self.domain(name, kind) for name in self.domain_names())
        return [policy for policy in choices if policy is not None and relations <= policy.rows.keys()]

    def overlaps(self, kind: str, relations: set[str]) -> list[dict]:
        """How many of an upload's relations each approved domain already has, most first. Domains with none are left out."""
        found = []
        for name in self.domain_names():
            policy = self.domain(name, kind)
            shared = len(relations & policy.rows.keys()) if policy else 0
            if shared:
                found.append({"mien": name, "policy_version": policy.version, "trung": shared, "tong": len(relations)})
        return sorted(found, key=lambda row: -row["trung"])

    def added(self, name: str) -> dict[str, int]:
        """The version that added each relation of a two-key policy, for those added after its first version."""
        if name == HR_DOMAIN:
            return self._meta().get("added", {}).get("nhay_cam", {})
        paths = sorted((path for path in (self.folder / "domains" / name).glob("*.json") if path.stem.isdecimal()),
                       key=lambda path: int(path.stem))
        first = {}
        for path in paths:
            for row in json.loads(path.read_bytes())["relations"]:
                first.setdefault(row["quan_he"], int(path.stem))
        return {relation: version for relation, version in first.items() if version != int(paths[0].stem)}

    def _save(self, meta: dict, tables: dict[str, bytes], account: str, **values) -> None:
        """Write the changed HR tables, then `policy.json` with the next version. The caller holds the lock."""
        for kind, content in tables.items():
            path = self.folder / kind / "quan_he.csv"
            temporary = path.with_suffix(".csv.tmp")
            temporary.write_bytes(content)
            temporary.replace(path)
        meta.update({"version": int(meta.get("version", 1)) + 1, **values,
                     "updated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "updated_by": account})
        meta["quan_he_sha256"] = {kind: sha256(self.approved(kind) or b"").hexdigest() for kind in KINDS}
        temporary = self.folder / "policy.json.tmp"
        temporary.write_text(json.dumps(meta, ensure_ascii=False, sort_keys=True, indent=2), encoding="utf-8")
        temporary.replace(self.folder / "policy.json")

    def _extend_hr(self, policy: DomainPolicy, actor: str) -> None:
        with self._lock:
            meta = self._meta()
            current = parse_relations(self.approved("nhay_cam"))
            if policy.content == self.approved("nhay_cam"):
                return
            if policy.version != int(meta.get("version", 1)) + 1:
                raise PolicyError("Chính sách miền vừa thay đổi. Hãy tải lại yêu cầu.", 409)
            if any(policy.rows.get(name) != row for name, row in current.items()):
                raise PolicyError("Bổ sung quan hệ không được đổi các quan hệ đã duyệt của miền.")
            added = meta.get("added", {})
            fresh = dict.fromkeys(sorted(policy.rows.keys() - current.keys()), policy.version)
            self._save(meta, {"nhay_cam": policy.content}, actor,
                       added={**added, "nhay_cam": {**added.get("nhay_cam", {}), **fresh}})

    def publish(self, policy: DomainPolicy, actor: str, request_id: str) -> None:
        if policy.name == HR_DOMAIN:
            return self._extend_hr(policy, actor)
        folder = self.folder / "domains" / policy.name
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / f"{policy.version}.json"
        record = {"relations": list(policy.rows.values()), "person_type": policy.person_type, "updated_by": actor,
                  "updated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "request_id": request_id}
        with self._lock:
            if path.exists():
                prior = json.loads(path.read_bytes())
                # Nothing changed: keep the version, as the HR policy does, so earlier runs of this domain can still Fix.
                if (prior["relations"], prior["person_type"]) == (record["relations"], policy.person_type):
                    return
                raise PolicyError("Chính sách miền vừa thay đổi. Hãy tải lại yêu cầu.", 409)
            with NamedTemporaryFile(dir=folder, delete=False) as output:
                output.write(json.dumps(record, ensure_ascii=False, indent=2).encode("utf-8"))
            Path(output.name).replace(path)

    def read(self) -> dict:
        meta = self._meta()
        return {"version": int(meta.get("version", 1)),
                "updated_at": meta.get("updated_at", meta.get("decided")), "updated_by": meta.get("updated_by"),
                "editable": {column: list(values) for column, values in EDITABLE.items()},
                "relations": {kind: self.rows(kind) for kind in KINDS}}

    def update(self, base_version: int, relations: dict | None, account: str) -> tuple[dict, list[dict]]:
        """Apply the admin's edits; returns the new policy and the changes (old → new). No change keeps the version."""
        with self._lock:
            meta = self._meta()
            current = int(meta.get("version", 1))
            if base_version != current:
                raise PolicyError(f"Chính sách đã đổi sang phiên bản {current} trong lúc bạn sửa. Tải lại rồi sửa tiếp.", 409)
            changes = []
            tables = {}
            for kind, edits in (relations or {}).items():
                if kind not in KINDS or not isinstance(edits, list):
                    raise PolicyError(f"Loại dữ liệu không hợp lệ: {kind}.")
                rows = {row["quan_he"]: dict(row) for row in self.rows(kind)}
                touched = {}
                for edit in edits:
                    name = edit.get("quan_he") if isinstance(edit, dict) else None
                    if name not in rows:
                        raise PolicyError(f"Không có quan hệ {name} trong chính sách {kind}.")
                    for column, value in edit.items():
                        if column == "quan_he":
                            continue
                        if column not in EDITABLE:
                            raise PolicyError(READ_ONLY_NOTE.get(column, f"Cột {column} chỉ để xem, không sửa được."))
                        if value not in EDITABLE[column]:
                            raise PolicyError(f"Giá trị {value} không hợp lệ cho cột {column}.")
                        if rows[name][column] != value:
                            touched[name, column] = rows[name][column]
                            rows[name][column] = value
                # A reverse relation keeps its forward relation's `loai` (parse_relations requires it).
                for name, row in rows.items():
                    forward = row["chieu_xuoi"]
                    if forward and rows[forward]["loai"] != row["loai"]:
                        source, target = (name, forward) if (name, "loai") in touched and (forward, "loai") not in touched \
                            else (forward, name)
                        touched.setdefault((target, "loai"), rows[target]["loai"])
                        rows[target]["loai"] = rows[source]["loai"]
                content = csv_bytes(list(rows.values()))
                try:
                    parse_relations(content)
                except ValueError as error:
                    raise PolicyError(str(error)) from error
                for (name, column), old in sorted(touched.items()):
                    if rows[name][column] != old:
                        changes.append({"field": "relation", "kind": kind, "quan_he": name, "cot": column,
                                        "old": old, "new": rows[name][column],
                                        "text": f"{kind} · {name} · {column}: {old} → {rows[name][column]}"})
                if any(change.get("kind") == kind for change in changes):
                    tables[kind] = content
            if not changes:
                return self.read(), []
            self._save(meta, tables, account)
            return self.read(), changes


def roundtrip_ok(content: bytes) -> bool:
    """True when the stored CSV is in the exporter's layout, so rewriting it changes only the edited cells."""
    rows = list(csv.reader(io.StringIO(content.decode("utf-8"), newline="")))
    return csv_bytes([dict(zip(HEADER, row)) for row in rows[1:]]) == content
