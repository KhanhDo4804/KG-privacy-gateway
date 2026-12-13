"""Demo upload for adding a relation to the HR domain: ten ordinary relations, the sensitive ones and `has_blood_type`.

    python -m risk_engine.gateway_extra_demo            # writes data_demo/nhan_su_them_truong/ (trusted zone, not committed)

The base is the two-key v3.3 demo bundle, corpus 15. Its triples are only filtered, so the labelling errors of the draft stay.
The ten ordinary relations include every one the HR query set reads, so the query error is still measured. `has_blood_type`
is simulated: one value per person, drawn from the seed and the named key with the assumed shares below. It follows the
two-key model: on the name in `kg_goc.tsv`, on the `ANO_` key in `ban_nhap.tsv`. `quan_he.csv` is the expected policy, for
checking only; the employee uploads the first three files.
"""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import sys

from company_rag.v3_dataset import ROOT, json_bytes

from .export_gateway import HEADER, MANIFEST, PUBLIC_DATA, SENSITIVE, _triples, bundle, parse_mapping, parse_relations, tsv_bytes

OUTPUT = ROOT / "data_demo" / "nhan_su_them_truong"
DEFAULT_SEED = 4242
RELATION = "has_blood_type"
KEPT = ("age_band", "belongs_to_department", "graduated_from", "has_job_title", "has_level", "has_skill", "hometown",
        "joined_year", "works_at_branch", "works_on_project")
SHARES = (("BLOOD_O", 0.43), ("BLOOD_B", 0.30), ("BLOOD_A", 0.21), ("BLOOD_AB", 0.06))  # an assumption, not a statistic


def blood_type(seed: int, person: str) -> str:
    draw = int.from_bytes(sha256(f"{seed}:{RELATION}:{person}".encode()).digest()[:8], "big") / 2 ** 64
    for value, share in SHARES:
        draw -= share
        if draw < 0:
            return value
    return SHARES[-1][0]


def build(seed: int = DEFAULT_SEED) -> dict[str, bytes]:
    source = bundle(seed, "nhay_cam", version="v3_3")
    policy = parse_relations(source["quan_he.csv"])
    kept = {*KEPT, *(name for name, row in policy.items() if row["loai"] == SENSITIVE)}
    people = parse_mapping(source["anh_xa.tsv"])
    added = {"kg_goc.tsv": [(name, RELATION, blood_type(seed, name)) for name in people.values()],
             "ban_nhap.tsv": [(code, RELATION, blood_type(seed, name)) for code, name in people.items()]}
    files = {name: tsv_bytes([row for row in _triples(source[name], name) if row[1] in kept] + rows) for name, rows in added.items()}
    rows = {name: policy[name] for name in kept}
    rows[RELATION] = dict(zip(HEADER, (RELATION, SENSITIVE, "khong", "employee", "blood_type", "")))
    table = "".join(",".join(line) + "\n" for line in (HEADER, *(tuple(rows[name].values()) for name in sorted(rows)))).encode()
    files.update({"anh_xa.tsv": source["anh_xa.tsv"], "quan_he.csv": table})
    origin = json.loads(source[MANIFEST])
    manifest = {
        "version": 1, "kind": "nhay_cam", "seed": seed, "named_key": origin["named_key"],
        "origin": {**origin["origin"], "base_files": {name: info["sha256"] for name, info in origin["files"].items()}},
        "extra_relation": {"quan_he": RELATION, "gia_lap": True, "ti_le_gia_dinh": dict(SHARES)},
        "files": {name: {"sha256": sha256(content).hexdigest(), "bytes": len(content), "lines": content.count(b"\n")}
                  for name, content in files.items()},
    }
    return {**files, MANIFEST: json_bytes(manifest)}


def write(seed: int = DEFAULT_SEED, out: Path = OUTPUT) -> dict[str, int]:
    if out.resolve().is_relative_to(PUBLIC_DATA.resolve()):
        raise ValueError("Bộ file Gateway chứa bảng ánh xạ, không được ghi vào data/public/.")
    content = build(seed)
    out.mkdir(parents=True, exist_ok=True)
    for name, value in content.items():
        (out / name).write_bytes(value)
    return {name: len(value) for name, value in content.items()}


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="Sinh bộ demo bổ sung quan hệ vào miền Nhân sự")
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED)
    parser.add_argument("--out", type=Path, default=OUTPUT)
    args = parser.parse_args()
    print(args.out, json.dumps(write(args.seed, args.out)))


if __name__ == "__main__":
    main()
