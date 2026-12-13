"""Use the published simulated-company projections for a separate LLM experiment."""
from hashlib import sha256
import json

from company_rag.v3_dataset import DEFAULT_OUTPUT, fingerprint, json_bytes, load_dataset
from company_rag.v3_graphs import identity_rows
from llm_client import LLMClient
from llm_client.agent import EvidenceGraph, run, verify
from .experiment import CACHE_ROOT, RULES_ROOT, write_json


def _graph(seed, level, exposure):
    root = CACHE_ROOT / str(seed)
    graphs = [json.loads(path.read_bytes()) for path in
              (root / "release" / f"{level}.json", root / "public_web" / f"{exposure}.json")]
    nodes = [node for graph in graphs for node in graph["nodes"]]
    return EvidenceGraph((fact for graph in graphs for fact in graph["triples"]),
                         (node["id"] for node in nodes if node["key_role"] == "masked"),
                         (node["id"] for node in nodes if node["key_role"] == "identified" and node["id"].startswith("PUB_")))


def verify_v3(seed, level, exposure, bundle):
    if (bundle.get("seed"), bundle.get("level"), bundle.get("exposure")) != (seed, level, exposure):
        raise ValueError("Bản ghi tác nhân không khớp ô v3 đang chọn.")
    manifest, data = load_dataset(DEFAULT_OUTPUT / str(seed))
    index = json.loads((CACHE_ROOT / str(seed) / "index.json").read_bytes())
    if sha256(json_bytes(manifest)).hexdigest() != index["input_sha256"]:
        raise ValueError("Phiên bản công khai và bảng đối chiếu offline khác nhau.")
    for name in (f"release/{level}.json", f"public_web/{exposure}.json"):
        if fingerprint((CACHE_ROOT / str(seed) / name).read_bytes()) != manifest["files"][name]:
            raise ValueError("Đồ thị dùng trong tác nhân không khớp manifest v3.")
    public = {}
    for row in data["evaluation/public_identity.json"]:
        public.setdefault(row["employee_id"], set()).add(row["pub_id"])
    truth = {row["masked_key"]: public.get(row["employee_id"], set())
             for row in identity_rows(data["source.json"], seed)}
    return verify(bundle, _graph(seed, level, exposure), truth)


def run_v3(seed, level, exposure, limit, dry_run):
    if limit <= 0:
        raise ValueError("Cần giới hạn mục tiêu dương.")
    graph = _graph(seed, level, exposure)
    subjects = sorted(graph.subjects)[:limit]
    result = run(graph, subjects, LLMClient(), purpose="v3_agent", dry_run=dry_run)
    result.update(seed=seed, level=level, exposure=exposure)
    folder = RULES_ROOT.parent / "llm"
    output = folder / f"{seed}-{level}-{exposure}-{len(subjects)}-{result['provider']}{'-dry' if dry_run else ''}.json"
    write_json(output, result)
    summary = {key: value for key, value in result.items() if key != "records"}
    if result.get("records"):
        summary["verified"] = verify_v3(seed, level, exposure, result)
    return {**summary, "trace_file": str(output)}
