"""Bake fixed positions for evolution-only endpoints of the six public traces."""
import hashlib
import json
import math
from pathlib import Path


def read_entry(folder, entry):
    raw = (folder / entry["file"]).read_bytes()
    if hashlib.sha256(raw).hexdigest() != entry["sha256"]:
        raise ValueError(f"Unexpected SHA-256 for {entry['file']}")
    return json.loads(raw)


def main():
    web = Path(__file__).resolve().parent
    folder = web.parent / "data/demo/paper_flow"
    release = json.loads((folder / "manifest.json").read_bytes())
    packed = {}
    for entry in release["cases"]:
        trace = read_entry(folder, entry)
        positions = read_entry(folder, trace["subgraph"]["layout"])
        endpoints = {edge[key] for edges in trace["evolution"].values()
                     for edge in edges for key in ("source", "target")}
        # JavaScript sorts strings by UTF-16 code unit in model.ts.
        extra = sorted(endpoints - set(positions["2"]), key=lambda s: s.encode("utf-16-be"))
        result = {}
        for dim in ("2", "3"):
            center = positions[dim][trace["target"]]
            result[dim] = []
            for i in range(len(extra)):
                angle = 2 * math.pi * i / len(extra)
                result[dim].append({"x": center["x"] + 95 * math.cos(angle),
                                    "y": center["y"] + 95 * math.sin(angle),
                                    "z": center["z"] + (15 * math.sin(2 * angle) if dim == "3" else 0)})
        packed[entry["sha256"]] = result
    (web / "src/evolution-layouts.json").write_bytes((json.dumps(packed, indent=2) + "\n").encode())


if __name__ == "__main__":
    main()
