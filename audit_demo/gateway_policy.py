"""Versioned Gateway relation policies kept in the trusted zone.

The admin edits relation labels and approves additions. Node types and forward direction describe the export format.
The HR domain has one relation table (`quan_he.csv`) for both kinds of data; until 23/12/2026 it kept one table per
kind (`nhay_cam/`, `che_het/`), merged once by `PolicyStore` on start.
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

from risk_engine.export_gateway import CATALOG, HEADER, KINDS, ORDINARY, SENSITIVE, merge_relations, parse_relations, relations_csv
from risk_engine.policy_schema import IDENTIFIER

HR_DOMAIN = "nhan_su"
LEGACY_KINDS = ("nhay_cam", "che_het")  # the two-key table first: it wins where the old tables disagreed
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


csv_bytes = relations_csv


def _pct(value: float) -> str:
    return f"{value * 100:.1f}".replace(".", ",") + "%"


class PolicyStore:
    def __init__(self, folder: Path):
        self.folder = folder
        self._lock = threading.Lock()
        self.merged = self._merge_legacy()

    @property
    def path(self) -> Path:
        return self.folder / "quan_he.csv"

    def _merge_legacy(self) -> dict | None:
        """Merge the old per-kind tables into the one table, once, as a new version.

        Runs audited under the old version must be audited again before Fix, as after any policy change. The old files
        stay where they are, unused. Returns what changed, for the log, or None when there was nothing to merge."""
        legacy = [path for path in (self.folder / kind / "quan_he.csv" for kind in LEGACY_KINDS) if path.is_file()]
        if self.path.exists() or not legacy:
            return None
        with self._lock:
            content, conflicts = merge_relations(*(path.read_bytes() for path in legacy))
            meta = self._meta()
            before = int(meta.get("version", 1))
            meta["added"] = self._added_hr(meta)
            meta.pop("source", None)
            self._save(meta, content, "gateway", merged_from=[str(path.relative_to(self.folder)).replace("\\", "/") for path in legacy])
        changes = [f"Gộp chính sách của hai loại dữ liệu thành một bảng: {len(parse_relations(content))} quan hệ."]
        changes += [f"{name}: hai bảng cũ khác nhau, giữ dòng của bảng chỉ che nhạy cảm." for name in conflicts]
        return {"version_from": before, "version_to": before + 1, "changes": changes}

    @staticmethod
    def _added_hr(meta: dict) -> dict[str, int]:
        added = meta.get("added", {})
        return added["nhay_cam"] if isinstance(added.get("nhay_cam"), dict) else added

    def _meta(self) -> dict:
        path = self.folder / "policy.json"
        return json.loads(path.read_bytes()) if path.is_file() else {}

    def version(self) -> int:
        return int(self._meta().get("version", 1))

    def approved(self) -> bytes | None:
        """The one HR relation table, used for both kinds of data."""
        return self.path.read_bytes() if self.path.is_file() else None

    def rows(self) -> list[dict]:
        content = self.approved()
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
                content = self.approved()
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
            return self._added_hr(self._meta())
        paths = sorted((path for path in (self.folder / "domains" / name).glob("*.json") if path.stem.isdecimal()),
                       key=lambda path: int(path.stem))
        first = {}
        for path in paths:
            for row in json.loads(path.read_bytes())["relations"]:
                first.setdefault(row["quan_he"], int(path.stem))
        return {relation: version for relation, version in first.items() if version != int(paths[0].stem)}

    def _save(self, meta: dict, content: bytes, account: str, **values) -> None:
        """Write the HR table, then `policy.json` with the next version. The caller holds the lock."""
        self.folder.mkdir(parents=True, exist_ok=True)
        temporary = self.path.with_suffix(".csv.tmp")
        temporary.write_bytes(content)
        temporary.replace(self.path)
        meta.update({"version": int(meta.get("version", 1)) + 1, **values,
                     "updated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "updated_by": account})
        meta["quan_he_sha256"] = sha256(content).hexdigest()
        temporary = self.folder / "policy.json.tmp"
        temporary.write_text(json.dumps(meta, ensure_ascii=False, sort_keys=True, indent=2), encoding="utf-8")
        temporary.replace(self.folder / "policy.json")

    def _extend_hr(self, policy: DomainPolicy, actor: str) -> None:
        with self._lock:
            meta = self._meta()
            current = parse_relations(self.approved())
            if policy.content == self.approved():
                return
            if policy.version != int(meta.get("version", 1)) + 1:
                raise PolicyError("Chính sách miền vừa thay đổi. Hãy tải lại yêu cầu.", 409)
            if any(policy.rows.get(name) != row for name, row in current.items()):
                raise PolicyError("Bổ sung quan hệ không được đổi các quan hệ đã duyệt của miền.")
            fresh = dict.fromkeys(sorted(policy.rows.keys() - current.keys()), policy.version)
            self._save(meta, policy.content, actor, added={**self._added_hr(meta), **fresh})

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
                "relations": self.rows()}

    def update(self, base_version: int, relations: list | None, account: str) -> tuple[dict, list[dict]]:
        """Apply the admin's edits; returns the new policy and the changes (old → new). No change keeps the version."""
        with self._lock:
            meta = self._meta()
            current = int(meta.get("version", 1))
            if base_version != current:
                raise PolicyError(f"Chính sách đã đổi sang phiên bản {current} trong lúc bạn sửa. Tải lại rồi sửa tiếp.", 409)
            if relations is not None and not isinstance(relations, list):
                raise PolicyError("Danh sách thay đổi không hợp lệ.")
            rows = {row["quan_he"]: dict(row) for row in self.rows()}
            touched = {}
            for edit in relations or []:
                name = edit.get("quan_he") if isinstance(edit, dict) else None
                if name not in rows:
                    raise PolicyError(f"Không có quan hệ {name} trong chính sách.")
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
            changes = [{"field": "relation", "quan_he": name, "cot": column, "old": old, "new": rows[name][column],
                        "text": f"{name} · {column}: {old} → {rows[name][column]}"}
                       for (name, column), old in sorted(touched.items()) if rows[name][column] != old]
            if not changes:
                return self.read(), []
            self._save(meta, content, account)
            return self.read(), changes


def roundtrip_ok(content: bytes) -> bool:
    """True when the stored CSV is in the exporter's layout, so rewriting it changes only the edited cells."""
    rows = list(csv.reader(io.StringIO(content.decode("utf-8"), newline="")))
    return csv_bytes([dict(zip(HEADER, row)) for row in rows[1:]]) == content
