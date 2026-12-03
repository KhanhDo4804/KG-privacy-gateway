from __future__ import annotations

import hashlib
import importlib.util
import json
import os
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
UPSTREAM = ROOT / "external" / "paper"
PRIVATE = ROOT / "data" / "private"
WORK = PRIVATE / "reproduction"
RAW = WORK / "data" / "FB15k-237"
DEMO = ROOT / "data" / "demo"
SEED = 4242
CORPORA = {
    "00": "FB15k-237-id-masked",
    "05": "FB15k-237-id-move05",
    "10": "FB15k-237-id-move10",
    "15": "FB15k-237-id-move15",
    "15_nested": "FB15k-237-id-move15-nested",
}


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(
        json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
        encoding="utf-8",
    )
    os.replace(temporary, path)


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def load_upstream(name: str, relative_path: str):
    spec = importlib.util.spec_from_file_location(name, UPSTREAM / relative_path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Cannot load upstream module {relative_path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def triples(path: Path):
    with path.open(encoding="utf-8") as handle:
        for number, line in enumerate(handle, 1):
            fields = line.rstrip("\n").split("\t")
            if len(fields) != 3 or not all(fields):
                raise ValueError(f"Malformed triple at {path.name}:{number}")
            yield tuple(fields)


def corpus_path(rate: str) -> Path:
    return WORK / "data" / CORPORA[rate]

