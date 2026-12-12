"""Approved Gateway policy (trusted zone): fully masked threshold and relation table per kind, with a version.

Files: `data/private/gateway_policy/policy.json` (threshold, version, who changed it and when) and
`data/private/gateway_policy/<kind>/quan_he.csv` (the five policy columns). The admin may change the threshold
(only 0 < t ≤ 0.09) and, per relation, `loai`. The node types and the forward direction are read-only because they
describe the export format. `nguoi_ngoai_biet` is read-only too: no gate reads it (the two-key gate uses `loai`,
`chieu_xuoi` and the node types; the fully masked gate uses the public KG built on the server), so editing it would
look like a policy choice while changing nothing. Every change raises the version by one.
"""
from __future__ import annotations

import csv
from datetime import datetime, timezone
from hashlib import sha256
import io
import json
from pathlib import Path
import threading

from risk_engine.export_gateway import CATALOG, HEADER, KINDS, ORDINARY, SENSITIVE, parse_relations
from risk_engine.full_mask_ladder import PERCENT_THRESHOLD

EDITABLE = {"loai": (ORDINARY, SENSITIVE, CATALOG)}
READ_ONLY_NOTE = {
    "nguoi_ngoai_biet": "Cột nguoi_ngoai_biet chỉ để xem: mô tả kênh công khai; KG demo dựng sẵn theo mô hình kênh, "
                        "chưa đổi theo cột này.",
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

    def threshold(self) -> float:
        return self._meta().get("full_mask_threshold", PERCENT_THRESHOLD)

    def approved(self, kind: str) -> bytes | None:
        path = self.folder / kind / "quan_he.csv"
        return path.read_bytes() if path.is_file() else None

    def rows(self, kind: str) -> list[dict]:
        content = self.approved(kind)
        return list(parse_relations(content).values()) if content else []

    def read(self) -> dict:
        meta = self._meta()
        return {"version": int(meta.get("version", 1)),
                "threshold": meta.get("full_mask_threshold", PERCENT_THRESHOLD), "threshold_max": PERCENT_THRESHOLD,
                "updated_at": meta.get("updated_at", meta.get("decided")), "updated_by": meta.get("updated_by"),
                "editable": {column: list(values) for column, values in EDITABLE.items()},
                "relations": {kind: self.rows(kind) for kind in KINDS}}

    def update(self, base_version: int, threshold, relations: dict | None, account: str) -> tuple[dict, list[dict]]:
        """Apply the admin's edits; returns the new policy and the changes (old → new). No change keeps the version."""
        with self._lock:
            meta = self._meta()
            current = int(meta.get("version", 1))
            if base_version != current:
                raise PolicyError(f"Chính sách đã đổi sang phiên bản {current} trong lúc bạn sửa. Tải lại rồi sửa tiếp.", 409)
            changes = []
            old_threshold = meta.get("full_mask_threshold", PERCENT_THRESHOLD)
            if threshold is not None:
                if isinstance(threshold, bool) or not isinstance(threshold, (int, float)) or not 0 < threshold <= PERCENT_THRESHOLD:
                    raise PolicyError("Ngưỡng bản che hết phải lớn hơn 0 và không vượt 9%.")
                if float(threshold) != float(old_threshold):
                    changes.append({"field": "threshold", "old": old_threshold, "new": float(threshold),
                                    "text": f"Ngưỡng bản che hết {_pct(old_threshold)} → {_pct(threshold)}"})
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
            for kind, content in tables.items():
                path = self.folder / kind / "quan_he.csv"
                temporary = path.with_suffix(".csv.tmp")
                temporary.write_bytes(content)
                temporary.replace(path)
            meta.update({"version": current + 1, "full_mask_threshold": float(threshold) if threshold is not None else old_threshold,
                         "updated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "updated_by": account})
            meta["quan_he_sha256"] = {kind: sha256(self.approved(kind) or b"").hexdigest() for kind in KINDS}
            temporary = self.folder / "policy.json.tmp"
            temporary.write_text(json.dumps(meta, ensure_ascii=False, sort_keys=True, indent=2), encoding="utf-8")
            temporary.replace(self.folder / "policy.json")
            return self.read(), changes


def roundtrip_ok(content: bytes) -> bool:
    """True when the stored CSV is in the exporter's layout, so rewriting it changes only the edited cells."""
    rows = list(csv.reader(io.StringIO(content.decode("utf-8"), newline="")))
    return csv_bytes([dict(zip(HEADER, row)) for row in rows[1:]]) == content
