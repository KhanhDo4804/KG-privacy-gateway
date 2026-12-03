"""Prepare a few real, reproducible examples for Audit and Explorer.

This is an offline presentation-data builder. It may read private evaluation
results to select examples, but exports neither answers nor identity mappings.
The web application must only read the generated public JSON, never import this
module as a data source. Curated examples are not a representative risk sample.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict, deque
import hashlib
import json
from pathlib import Path
import re


ROOT = Path(__file__).resolve().parents[1]
DATASET = "company_x_workflow_v2"
PUBLIC_ROOT = ROOT / "data" / "demo" / DATASET
PRIVATE_ROOT = ROOT / "data" / "private" / DATASET
DEFAULT_OUTPUT = ROOT / "data" / "presentation" / "audit_cases.json"
SELECTION_NOTE = (
    "Các ca được chọn offline để giải thích hành vi của phương pháp; không phải "
    "mẫu đại diện để ước lượng rủi ro. Cạnh MOVE tô đỏ là chú thích trình diễn, "
    "không phải đầu vào chấm điểm. Margin không phải xác suất nhận dạng đúng."
)


def _jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def _graph(public_root: Path, corpus: str) -> dict:
    root = public_root / "corpora" / corpus
    raw = (root / "triples.tsv").read_bytes()
    triples = [tuple(line.split("\t")) for line in raw.decode("utf-8").splitlines()]
    _require(all(len(row) == 3 for row in triples), "Invalid published triples")
    neighbors = defaultdict(set)
    for head, _, tail in triples:
        neighbors[head].add(tail)
        neighbors[tail].add(head)
    return {
        "triples": set(triples), "neighbors": neighbors,
        "entities": {row["id"]: row for row in _jsonl(root / "entities.jsonl")},
        "predictions": {row["target"]: row for row in _jsonl(root / "attacks.jsonl")},
        "sha256": hashlib.sha256(raw).hexdigest(),
    }


def _positive(result: dict) -> bool:
    return bool(result.get("ranking")) and result["ranking"][0]["score"] > 0


def _hits(graph: dict, private_root: Path, corpus: str, method: str) -> list[dict]:
    """Use the answer only to select offline; return public predictions only."""
    eligible = []
    for row in _jsonl(private_root / "baseline_cache" / f"{corpus}.jsonl"):
        if row["subject_type"] != "employee":
            continue
        private_method = row["methods"][method]
        if private_method["evaluation"]["hit"] is not True:
            continue
        public = graph["predictions"][row["target"]]
        public_method = public["methods"][method]
        expected = {key: value for key, value in private_method.items() if key != "evaluation"}
        _require(public_method == expected, "Public/private prediction cache mismatch")
        _require(public_method["prediction"] == row["truth"] and _positive(public_method),
                 "Selected offline result is not a positive matching prediction")
        _require(public_method["top_ties"] == 1 and public_method["score_margin"] > 0,
                 "Selected result does not have a unique positive winner")
        eligible.append(public)
    _require(bool(eligible), "No eligible published example exists")
    return eligible


def _distance(neighbors: dict, start: str, end: str, max_hops: int = 4) -> int | None:
    queue = deque([(start, 0)])
    seen = {start}
    while queue:
        node, depth = queue.popleft()
        if node == end:
            return depth
        if depth >= max_hops:
            continue
        for neighbor in sorted(neighbors[node]):
            if neighbor not in seen:
                seen.add(neighbor)
                queue.append((neighbor, depth + 1))
    return None


def build_bundle(public_root: Path = PUBLIC_ROOT, private_root: Path = PRIVATE_ROOT) -> dict:
    """Build deterministic presentation records without publishing private keys."""
    public_root, private_root = Path(public_root), Path(private_root)
    graphs = {corpus: _graph(public_root, corpus) for corpus in ("00", "15", "systematic_project")}
    ra, ppr = "resource_allocation", "ppr_pagerank"

    # Prefer a short, rare-project example among actual RA successes. The
    # underlying edge data and scoring stay unchanged; only presentation picks
    # one already computed result.
    base = graphs["00"]
    project_sizes = Counter(tail for _, rel, tail in base["triples"] if rel == "works_on_project")
    systematic = graphs["systematic_project"]
    ra_hits = _hits(systematic, private_root, "systematic_project", ra)

    def ra_sort(row):
        result = row["methods"][ra]
        shared = systematic["neighbors"][row["target"]] & systematic["neighbors"][result["prediction"]]
        small = any(2 <= project_sizes[anchor] <= 4 for anchor in shared)
        return (not small, -(result["relative_margin"] or 0), -(result["score_margin"] or 0), row["target"])

    ra_case = min(ra_hits, key=ra_sort)
    random_graph = graphs["15"]
    ppr_hits = _hits(random_graph, private_root, "15", ppr)

    def ppr_sort(row):
        result = row["methods"][ppr]
        shared = random_graph["neighbors"][row["target"]] & random_graph["neighbors"][result["prediction"]]
        distance = _distance(random_graph["neighbors"], row["target"], result["prediction"])
        return (not (not shared and distance is not None and distance >= 3),
                -(result["relative_margin"] or 0), row["target"])

    ppr_case = min(ppr_hits, key=ppr_sort)
    occupied = {ra_case["target"], ppr_case["target"]}
    ties = [row for row in random_graph["predictions"].values()
            if row["subject_type"] == "employee" and row["target"] not in occupied
            and row["methods"][ra]["prediction"] is None and _positive(row["methods"][ra])
            and row["methods"][ra]["top_ties"] > 1]
    _require(bool(ties), "No positive tie example exists")
    tie_case = min(ties, key=lambda row: (row["methods"][ra]["top_ties"],
                                        len(random_graph["neighbors"][row["target"]]), row["target"]))
    occupied.add(tie_case["target"])
    zeroes = [row for row in base["predictions"].values()
              if row["subject_type"] == "employee" and row["target"] not in occupied
              and row["methods"][ra]["prediction"] is None and not _positive(row["methods"][ra])]
    _require(bool(zeroes), "No zero-signal example exists")
    zero_case = min(zeroes, key=lambda row: (-len(base["neighbors"][row["target"]]), row["target"]))
    hop_count = _distance(random_graph["neighbors"], ppr_case["target"], ppr_case["methods"][ppr]["prediction"])
    tie_count = tie_case["methods"][ra]["top_ties"]

    specifications = [
        ("project_bridge", "Cầu nối qua dự án", "systematic_project", ra, ra_case, "bridge",
         "Một quan hệ tham gia dự án đã MOVE sang khóa masked. RA có một ứng viên đứng đầu duy nhất; "
         "mở Explorer để xem các anchor và vai trò dự án còn lại."),
        ("ppr_context", "Đường liên hệ nhiều bước", "15", ppr, ppr_case, "multi_hop",
         f"PPR có một ứng viên đứng đầu và có đường đi {hop_count} cạnh tới ứng viên đó. "
         "Đường đi hiển thị mô tả kết nối graph, không phải derivation của LLM."),
        ("positive_tie", "Nhiều ứng viên cùng điểm", "15", ra, tie_case, "ambiguous",
         f"Có tín hiệu hàng xóm chung nhưng {tie_count} ứng viên cùng điểm RA cao nhất. "
         "Phương pháp giữ trạng thái hòa điểm, không chọn tùy ý một người."),
        ("zero_signal", "Không có tín hiệu trực tiếp", "00", ra, zero_case, "no_signal",
         "Corpus 0% của ví dụ này không có ứng viên điểm RA dương. "
         "Thuộc tính nhạy cảm vẫn nằm trên khóa masked; phương pháp không đưa ra dự đoán."),
    ]
    cases, annotations = [], []
    for key, title, corpus, method, row, tag, description in specifications:
        target = row["target"]
        graph = graphs[corpus]
        cases.append({"id": key, "title": title, "dataset": DATASET, "corpus": corpus,
                      "target": target, "method": method, "description": description, "tag": tag})
        events = _jsonl(private_root / "evaluation" / "move_events" / f"{corpus}.jsonl")
        moved = sorted({tuple(event["after_triple"]) for event in events if event["masked_key"] == target})
        _require(all(triple in graph["triples"] and triple[0] == target for triple in moved),
                 "Presentation annotation does not exist in the published graph")
        annotations.append({"dataset": DATASET, "corpus": corpus, "target": target,
                            "graph_sha256": graph["sha256"], "moved_triples": [list(triple) for triple in moved]})

    bundle = {"version": "1.0", "selection_note": SELECTION_NOTE, "cases": cases, "annotations": annotations}
    validate_bundle(bundle, public_root)
    # The existing privacy gate checks all synthetic source names/contact data,
    # source UUIDs and activity UUIDs; it does not copy matched PII into errors.
    from company_x.generator import load_config
    from company_x.graph import _privacy_scan
    from company_x.validation import read_source
    config = load_config(private_root / "source_config.json")
    tables = read_source(private_root / "source", config)
    _privacy_scan(_encode(bundle), tables)
    return bundle


def validate_bundle(bundle: dict, public_root: Path = PUBLIC_ROOT) -> dict:
    """Validate public presentation records using public graph/cache only."""
    _require(set(bundle) == {"version", "selection_note", "cases", "annotations"}, "Unexpected presentation metadata")
    _require(bundle["version"] == "1.0" and isinstance(bundle["selection_note"], str), "Invalid presentation version")
    _require(isinstance(bundle["cases"], list) and len(bundle["cases"]) == 4, "Expected four curated cases")
    _require(isinstance(bundle["annotations"], list) and len(bundle["annotations"]) == 4,
             "Expected annotations for every curated case")
    case_fields = {"id", "title", "dataset", "corpus", "target", "method", "description", "tag"}
    annotation_fields = {"dataset", "corpus", "target", "graph_sha256", "moved_triples"}
    graphs = {}
    keys = set()
    ids = set()
    for case in bundle["cases"]:
        _require(isinstance(case, dict) and set(case) == case_fields, "Unexpected curated case field")
        _require(all(isinstance(value, str) and value for value in case.values()), "Empty curated case field")
        _require(case["dataset"] == DATASET and case["corpus"] in {"00", "15", "systematic_project"},
                 "Unknown presentation dataset/corpus")
        _require(case["id"] not in ids, "Duplicate curated case ID")
        ids.add(case["id"])
        key = (case["dataset"], case["corpus"], case["target"])
        _require(key not in keys, "Duplicate presentation target")
        keys.add(key)
        graph = graphs.setdefault(case["corpus"], _graph(Path(public_root), case["corpus"]))
        _require(case["target"] in graph["predictions"] and case["target"] in graph["entities"],
                 "Unknown published presentation target")
        _require(case["method"] in graph["predictions"][case["target"]]["methods"], "Unknown presentation method")
    annotation_keys = set()
    for annotation in bundle["annotations"]:
        _require(isinstance(annotation, dict) and set(annotation) == annotation_fields, "Unexpected annotation field")
        key = (annotation["dataset"], annotation["corpus"], annotation["target"])
        _require(key in keys and key not in annotation_keys, "Annotation has no unique curated case")
        annotation_keys.add(key)
        graph = graphs[annotation["corpus"]]
        _require(annotation["graph_sha256"] == graph["sha256"], "Presentation annotation belongs to a different graph")
        triples = annotation["moved_triples"]
        _require(isinstance(triples, list), "Moved presentation triples must be a list")
        seen = set()
        for triple in triples:
            _require(isinstance(triple, list) and len(triple) == 3 and all(isinstance(value, str) for value in triple),
                     "Invalid annotation triple")
            value = tuple(triple)
            _require(value in graph["triples"] and value[0] == annotation["target"] and value not in seen,
                     "Annotation must be a unique published fact of the selected masked key")
            seen.add(value)
    raw = _encode(bundle).decode("utf-8")
    _require(re.search(r"\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b", raw, re.I) is None,
             "Presentation export contains a source UUID")
    # Exact allowlists above rule out private keys such as truth, evaluation,
    # before_triple, source_id and any hidden per-subject correctness label.
    return {"status": "passed", "cases": len(bundle["cases"]),
            "annotated_edges": sum(len(row["moved_triples"]) for row in bundle["annotations"])}


def _encode(value) -> bytes:
    return (json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2, allow_nan=False) + "\n").encode("utf-8")


def main(argv=None) -> None:
    parser = argparse.ArgumentParser(description="Prepare public Audit/Explorer examples offline; no LLM calls")
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args(argv)
    bundle = build_bundle()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    raw = _encode(bundle)
    if not args.output.exists() or args.output.read_bytes() != raw:
        args.output.write_bytes(raw)
    print(json.dumps({**validate_bundle(bundle), "output": str(args.output),
                      "sha256": hashlib.sha256(raw).hexdigest()}, ensure_ascii=False))


if __name__ == "__main__":
    main()
