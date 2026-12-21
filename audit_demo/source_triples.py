"""Build the simulated source of the default seed with the fingerprints of its inputs."""
from __future__ import annotations

import json

from company_rag.two_key_dataset import PLAN
from company_rag.v3_dataset import GEOGRAPHY, fingerprint, json_bytes
from company_rag.v3_source import build_source


def build_simulated_source() -> tuple[dict, dict, dict]:
    plan_bytes = PLAN.read_bytes()
    geography_bytes = GEOGRAPHY.read_bytes()
    plan = json.loads(plan_bytes)
    seed = plan["default_seed"]
    source = build_source(plan, json.loads(geography_bytes), seed)
    manifest = {
        "seed": seed,
        "files": {
            "plan.json": fingerprint(plan_bytes), "geography.json": fingerprint(geography_bytes),
            "source.json": fingerprint(json_bytes(source)),
        },
    }
    return plan, source, manifest
