"""Acquire original triples and a pinned label mapping; never export them."""
from __future__ import annotations

import urllib.request
import zipfile
import shutil
from pathlib import Path

from .common import PRIVATE, RAW, read_json, sha256, triples, write_json

DATASET_URL = (
    "https://download.microsoft.com/download/8/7/0/"
    "8700516a-ab3d-4850-b4bb-805c515aece1/FB15K-237.2.zip"
)
MAPPING_URL = (
    "https://huggingface.co/datasets/kdm-daiict/freebase-wikidata-mapping/"
    "resolve/5665c3757aa68ff4b0cf618a11a4cd79ff14838a/fb_wiki_mapping.tsv"
)
MAPPING_SHA256 = "61bb1b3349a8af111179de654c3b2b4d44e3c82ed43390b6b6eec9fa1eac4692"
SPLITS = {"train.txt": 272115, "valid.txt": 17535, "test.txt": 20466}


def fetch(url: str, target: Path, expected_hash: str | None = None) -> str:
    if target.exists():
        actual = sha256(target)
        if expected_hash is None or actual == expected_hash:
            print(f"Reusing {target.name}", flush=True)
            return actual
        raise ValueError(f"Checksum mismatch for existing {target.name}")
    target.parent.mkdir(parents=True, exist_ok=True)
    part = target.with_suffix(target.suffix + ".part")
    request = urllib.request.Request(url, headers={"User-Agent": "DATN-FB15k-demo/1.0"})
    print(f"Downloading {target.name}", flush=True)
    with urllib.request.urlopen(request, timeout=60) as response, part.open("wb") as out:
        while block := response.read(1024 * 1024):
            out.write(block)
    actual = sha256(part)
    if expected_hash and actual != expected_hash:
        raise ValueError(f"Downloaded checksum mismatch for {target.name}")
    part.replace(target)
    return actual


def validate_raw() -> dict:
    entities, relations, counts = set(), set(), {}
    for name, expected in SPLITS.items():
        count = 0
        for head, relation, tail in triples(RAW / name):
            entities.update((head, tail))
            relations.add(relation)
            count += 1
        if count != expected:
            raise ValueError(f"{name}: expected {expected} triples, got {count}")
        counts[name] = {"triples": count, "sha256": sha256(RAW / name)}
    if len(entities) != 14541 or len(relations) != 237:
        raise ValueError("Unexpected FB15k-237 entity/relation counts")
    return {"splits": counts, "triples": sum(SPLITS.values()),
            "entities": len(entities), "relations": len(relations)}


def download_inputs(author_mapping: Path | None = None) -> dict:
    archive_path = PRIVATE / "downloads" / "FB15K-237.2.zip"
    archive_hash = fetch(DATASET_URL, archive_path)
    RAW.mkdir(parents=True, exist_ok=True)
    # Only these whitelisted members are read; archive paths are never extracted.
    with zipfile.ZipFile(archive_path) as archive:
        for name in [*SPLITS, "README.txt"]:
            members = [member for member in archive.namelist()
                       if member.rsplit("/", 1)[-1] == name]
            if len(members) != 1:
                raise ValueError(f"Expected one archive member named {name}")
            (RAW / name).write_bytes(archive.read(members[0]))
    mapping_path = RAW / "fb_wiki_mapping.tsv"
    if author_mapping is None:
        mapping_hash = fetch(MAPPING_URL, mapping_path, MAPPING_SHA256)
        mapping_url = MAPPING_URL
        mapping_status = "public snapshot; paper equivalence requires corpus checks"
    else:
        author_mapping = author_mapping.resolve()
        if author_mapping != mapping_path.resolve():
            shutil.copyfile(author_mapping, mapping_path)
        mapping_hash = sha256(mapping_path)
        mapping_url = "user-provided author mapping"
        mapping_status = "author mapping supplied; verify against original corpus and traces"
    manifest = {
        "dataset_url": DATASET_URL, "archive_sha256": archive_hash,
        "mapping_url": mapping_url, "mapping_sha256": mapping_hash,
        "mapping_status": mapping_status,
        **validate_raw(),
    }
    write_json(PRIVATE / "inputs_manifest.json", manifest)
    print("Validated: 310116 triples, 14541 entities, 237 relations", flush=True)
    return manifest
