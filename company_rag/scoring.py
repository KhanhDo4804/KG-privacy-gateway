"""Inspect a proposed document release using only its text and shared directory.

The extractor deliberately supports the generator's documented Vietnamese
templates. It is not a general-purpose Vietnamese NER or privacy guarantee.
Paper scores are rankings, never calibrated probabilities of disclosure.
"""
from __future__ import annotations

from collections import Counter, defaultdict
import csv
import hashlib
import json
from pathlib import Path
import re
from typing import Any

from company_x.scoring import predict_corpus
from fb15k_demo.baselines import METHODS, STRUCTURAL
from .facts import date_anchor, job_anchor, slot_anchor


METHOD_LABELS = {
    "common_neighbors": "Common Neighbors", "jaccard": "Jaccard",
    "adamic_adar": "Adamic–Adar", "resource_allocation": "Resource Allocation",
    "weighted_anchor": "Weighted Anchor", "ppr_pagerank": "Personalized PageRank",
    "random_global": "Random Global", "random_2hop": "Random 2-hop",
    "relation_path": "Relation-path Matching",
}
RELATION_LABELS = {
    "member_of_department": "thuộc phòng ban", "works_on_project": "tham gia dự án",
    "assigned_shift": "được phân công ca", "responsible_for": "phụ trách ca",
    "shift_project": "ca của dự án", "monthly_salary": "mức lương",
    "health_reason": "lý do sức khỏe",
    "has_job_title": "có chức danh", "scheduled_date": "có lịch trực ngày",
    "duty_slot": "làm ca",
}
DECISIONS = ("direct_leak", "link_risk", "insufficient_evidence", "no_detected_risk")
ALLOWED_TABLES = (
    "directory_departments", "directory_employees", "directory_projects",
    "directory_project_members", "directory_work_shifts", "directory_shift_assignments",
    "knowledge_document_versions",
)
FORBIDDEN_INPUT_KEYS = frozenset({
    "truth", "true_employee_id", "identified_key", "expected_anchor", "scenario",
    "expected_behavior", "expected_facts", "forbidden_facts", "source_request_id",
    "ground_truth", "answer_key", "hr_request_id", "request_id",
})
HEAD = r"(?P<head>[ME][0-9]{3})"
TEMPLATES = (
    (re.compile(HEAD + r" là người phụ trách ca (?P<tail>S[0-9]{3})\."), "responsible_for"),
    (re.compile(HEAD + r" được phân công ca (?P<tail>S[0-9]{3})\."), "assigned_shift"),
    (re.compile(HEAD + r" từng xin đổi ca vì lý do sức khỏe\."), "health_reason"),
    (re.compile(HEAD + r" có mức lương (?P<tail>[0-9]+) VND\."), "monthly_salary"),
    (re.compile(HEAD + r", người phụ trách ca tối (?P<tail>S[0-9]{3}), từng xin đổi ca vì lý do sức khỏe\."), "fixed_bridge"),
    (re.compile(HEAD + r" tham gia dự án (?P<tail>P[0-9]{3})\."), "works_on_project"),
    (re.compile(HEAD + r" thuộc phòng ban (?P<tail>DEP[0-9]{2})\."), "member_of_department"),
    (re.compile(HEAD + r" giữ chức danh (?P<tail>[^.\n]+)\."), "has_job_title"),
    (re.compile(HEAD + r" có lịch trực ngày (?P<tail>[0-9]{4}-[0-9]{2}-[0-9]{2})\."), "scheduled_date"),
    (re.compile(HEAD + r" làm ca (?P<tail>sáng|chiều|tối)\."), "duty_slot"),
)


def _table(tables: dict, key: str) -> list[dict]:
    """Access only a named allowed table; never enumerate a caller's private data."""
    if key not in ALLOWED_TABLES:
        raise ValueError("Table is not an inspector input")
    value = tables.get(key)
    if value is None:
        value = tables.get(key.replace("_", ".", 1))
    if value is None:
        raise ValueError(f"Missing inspector table: {key}")
    return list(value)


def _check_public_input(value: Any) -> None:
    if isinstance(value, dict):
        if {str(key).casefold() for key in value} & FORBIDDEN_INPUT_KEYS:
            raise ValueError("Private evaluation metadata cannot enter inspection")
        for item in value.values():
            _check_public_input(item)
    elif isinstance(value, (list, tuple)):
        for item in value:
            _check_public_input(item)


def extract_document_facts(document: dict | str) -> list[dict]:
    """Extract explicit facts from the controlled natural-language templates.

    Every fact retains the exact supporting substring. There is no implicit
    resolution of an HR record, scenario annotation or masked/identified pair.
    """
    body = document if isinstance(document, str) else document["body"]
    facts = []
    for pattern, relation in TEMPLATES:
        for match in pattern.finditer(body):
            head = match["head"]
            evidence = match.group(0)
            if relation == "fixed_bridge":
                rows = [("responsible_for", match["tail"]), ("health_reason", "HEALTH_REASON")]
            elif relation == "health_reason":
                rows = [(relation, "HEALTH_REASON")]
            elif relation == "monthly_salary":
                rows = [(relation, "VND:" + str(int(match["tail"])))]
            elif relation == 'has_job_title':
                rows = [(relation, job_anchor(match['tail']))]
            elif relation == 'scheduled_date':
                rows = [(relation, date_anchor(match['tail']))]
            elif relation == 'duty_slot':
                rows = [(relation, slot_anchor(match['tail']))]
            else:
                rows = [(relation, match["tail"])]
            for predicate, tail in rows:
                facts.append({"head": head, "relation": predicate, "tail": tail,
                              "evidence": evidence})
    unique = {(f["head"], f["relation"], f["tail"], f["evidence"]): f for f in facts}
    return [unique[key] for key in sorted(unique)]


def directory_snapshot(tables: dict, profile: str = 'demo') -> tuple[dict[str, dict], list[tuple[str, str, str]]]:
    """Build shared evidence, including directory employee IDs, not HR source IDs."""
    nodes: dict[str, dict] = {}
    triples = set()

    def node(identifier, label, kind, role="anchor"):
        if identifier in nodes:
            raise ValueError("Duplicate directory identifier")
        nodes[identifier] = {"id": identifier, "label": label, "type": kind, "key_role": role}

    for row in _table(tables, "directory_departments"):
        node(row["department_id"], row["name"], "department")
    for row in _table(tables, "directory_projects"):
        node(row["project_id"], row["project_code"] + " · " + row["name"], "project")
    for row in _table(tables, "directory_employees"):
        identifier = row["employee_id"]
        node(identifier, row["display_name"] + " · " + identifier, "employee", "identified")
        triples.add((identifier, "member_of_department", row["department_id"]))
    for row in _table(tables, "directory_project_members"):
        triples.add((row["employee_id"], "works_on_project", row["project_id"]))
    for row in _table(tables, "directory_work_shifts"):
        node(row["shift_id"], f"{row['shift_id']} · {row['shift_date']} · {row['shift_slot']}", "shift")
        triples.add((row["shift_id"], "shift_project", row["project_id"]))
    for row in _table(tables, "directory_shift_assignments"):
        triples.add((row["employee_id"], "assigned_shift", row["shift_id"]))
        if row["shift_role"].strip().casefold() == "phụ trách":
            triples.add((row["employee_id"], "responsible_for", row["shift_id"]))
    if profile == 'expanded':
        shifts = {r['shift_id']: r for r in _table(tables, 'directory_work_shifts')}
        for row in _table(tables, 'directory_employees'):
            key = job_anchor(row['job_title'])
            if key not in nodes:
                node(key, row['job_title'], 'job_title')
            triples.add((row['employee_id'], 'has_job_title', key))
        for row in _table(tables, 'directory_shift_assignments'):
            shift = shifts[row['shift_id']]
            for relation, key, label, kind in (
                ('scheduled_date', date_anchor(shift['shift_date']), shift['shift_date'], 'date'),
                ('duty_slot', slot_anchor(shift['shift_slot']), 'Ca ' + shift['shift_slot'], 'shift_slot'),
            ):
                if key not in nodes:
                    node(key, label, kind)
                triples.add((row['employee_id'], relation, key))
    if any(head not in nodes or tail not in nodes for head, _, tail in triples):
        raise ValueError("Directory evidence contains an unknown endpoint")
    return nodes, sorted(triples)


def _released_directory(baseline: list[tuple], sidecar: dict | None) -> list[tuple]:
    if sidecar is None or sidecar.get("directory_facts") is None:
        return baseline
    released = []
    baseline_set = set(baseline)
    for row in sidecar["directory_facts"]:
        fact = (row["head"], row["relation"], row["tail"]) if isinstance(row, dict) else tuple(row)
        if len(fact) != 3 or fact not in baseline_set:
            raise ValueError("Published directory snapshot is not a subset of directory evidence")
        released.append(fact)
    if len(released) != len(set(released)):
        raise ValueError("Duplicate published directory fact")
    return sorted(released)


def _evidence(head: str, relation: str, tail: str, source: str, text: str = "") -> dict:
    return {"source": source, "head": head, "relation": relation, "tail": tail,
            "text": text or f"{head} — {RELATION_LABELS.get(relation, relation)} → {tail}"}


def _graph_view(nodes: dict, directory: list[tuple], facts: list[dict], subjects: list[dict]) -> dict:
    """Return a compact proof graph. Ranking still uses the entire release snapshot."""
    triples = set(directory) | {(f["head"], f["relation"], f["tail"]) for f in facts}
    neighbors = defaultdict(set)
    for head, relation, tail in triples:
        neighbors[head].add(tail)
        neighbors[tail].add(head)
    selected = {(f["head"], f["relation"], f["tail"]) for f in facts}
    relevant_candidates = {f["head"] for f in facts if f["head"].startswith("E")}
    for subject in subjects:
        target = subject["target"]
        for method in ("resource_allocation", "common_neighbors", "ppr_pagerank"):
            ranked = subject["methods"][method]["ranking"]
            relevant_candidates.update(row["candidate"] for row in ranked[:5] if row["score"] > 0)
        for candidate in sorted(relevant_candidates):
            shared = neighbors[target] & neighbors[candidate]
            selected.update(t for t in directory if t[0] == candidate and t[2] in shared)
    endpoints = {node for head, _, tail in selected for node in (head, tail)}
    selected.update(t for t in directory if t[0] in endpoints and t[1] == "shift_project")
    endpoints = {node for head, _, tail in selected for node in (head, tail)}
    endpoints.update(subject["target"] for subject in subjects)
    source_text = {(f["head"], f["relation"], f["tail"]): f["evidence"] for f in facts}
    edges = []
    for head, relation, tail in sorted(selected):
        key = (head, relation, tail)
        edges.append({"id": hashlib.sha256("\0".join(key).encode()).hexdigest()[:16],
                      "source": head, "target": tail, "relation": relation,
                      "label": RELATION_LABELS.get(relation, relation),
                      "source_kind": "document" if key in source_text else "directory",
                      "evidence": source_text.get(key, "")})
    return {"nodes": [nodes[key] for key in sorted(endpoints)], "edges": edges,
            "full_node_count": len(nodes), "full_edge_count": len(triples),
            "note": "Sơ đồ bằng chứng liên quan; điểm được tính trên toàn bộ bản danh bạ dự kiến phát hành."}


def inspect_document(document: dict, base_nodes: dict, baseline: list[tuple],
                     seed: int = 4242, published_input: dict | None = None) -> dict:
    """Score one document in isolation; other staged documents never become evidence."""
    if published_input is not None:
        _check_public_input(published_input)
        if published_input["version_id"] != document["version_id"]:
            raise ValueError("Published input version does not match the document")
        for key in ("body", "title"):
            if key in published_input and published_input[key] != document[key]:
                raise ValueError("Published input text differs from the actual document")
    facts = extract_document_facts(document)
    if published_input is not None and "facts" in published_input:
        annotated = {(f["head"], f["relation"], f["tail"], f["evidence"]) for f in published_input["facts"]}
        parsed = {(f["head"], f["relation"], f["tail"], f["evidence"]) for f in facts}
        if annotated != parsed:
            raise ValueError("Published annotations are not reproducible from document text")
    directory = _released_directory(baseline, published_input)
    nodes = dict(base_nodes)
    masked_keys = sorted(set(re.findall(r"\bM[0-9]{3}\b", document["body"])))
    for key in masked_keys:
        nodes[key] = {"id": key, "label": key, "type": "employee", "key_role": "masked"}
    for fact in facts:
        if fact["head"] not in nodes:
            raise ValueError("Document fact identifies an unknown subject")
        tail = fact["tail"]
        if fact["relation"] in {"assigned_shift", "responsible_for"} and (tail not in nodes or nodes[tail]["type"] != "shift"):
            raise ValueError("Document refers to an unknown shift")
        if tail not in nodes:
            nodes[tail] = {"id": tail, "label": "Lý do sức khỏe" if tail == "HEALTH_REASON" else tail.replace("VND:", "Lương: ") + " VND",
                           "type": "sensitive_value", "key_role": "value"}
    triples = sorted(set(directory) | {(f["head"], f["relation"], f["tail"]) for f in facts})
    candidates = sorted(key for key, node in nodes.items() if node["type"] == "employee" and node["key_role"] == "identified")
    public = {"entities": list(nodes.values()), "triples": triples,
              "subjects": [{"masked_key": key, "subject_type": "employee"} for key in masked_keys],
              "candidates": {"employee": candidates}}
    predictions = predict_corpus(public, seed, document["version_id"])[0] if masked_keys else []
    source_facts = {(f["head"], f["relation"], f["tail"]): f["evidence"] for f in facts}
    findings = []
    for fact in facts:
        if fact["head"] in candidates and fact["relation"] in {"health_reason", "monthly_salary"}:
            findings.append({"masked_key": None, "candidate_employee_id": fact["head"],
                             "score": None, "decision": "direct_leak", "method": "explicit_sensitive_fact",
                             "evidence": [_evidence(fact["head"], fact["relation"], fact["tail"], "document", fact["evidence"])],
                             "explanation": "Tài liệu gắn trực tiếp thông tin nhạy cảm với mã nhân viên tra được trong danh bạ."})
    neighbors = defaultdict(set)
    for head, relation, tail in triples:
        neighbors[head].add(tail)
        neighbors[tail].add(head)
    for subject in predictions:
        target = subject["target"]
        subject['local_candidate_count'] = sum(bool(neighbors[target] & neighbors[c]) for c in candidates)
        result = subject["methods"]["resource_allocation"]
        top_score = result["ranking"][0]["score"] if result["ranking"] else 0.0
        candidate = result["prediction"]
        decision = "link_risk" if candidate else "insufficient_evidence" if top_score > 0 else "no_detected_risk"
        evidence = []
        ranked = [candidate] if candidate else [row["candidate"] for row in result["ranking"] if row["score"] == top_score and top_score > 0]
        for possible in ranked[:5]:
            shared = neighbors[target] & neighbors[possible]
            for head, relation, tail in triples:
                if head in (target, possible) and tail in shared:
                    text = source_facts.get((head, relation, tail), "")
                    evidence.append(_evidence(head, relation, tail, "document" if text else "directory", text))
        findings.append({"masked_key": target, "candidate_employee_id": candidate,
                         "score": top_score, "decision": decision, "method": "resource_allocation",
                         "evidence": evidence, "tied_candidates": ranked if candidate is None else [],
                         "explanation": "Ứng viên dương duy nhất theo Resource Allocation." if candidate else
                             "Nhiều ứng viên có bằng chứng ngang nhau; không kết luận danh tính." if top_score > 0 else
                             "Chưa phát hiện đường liên kết theo các mẫu được hỗ trợ; đây không phải chứng nhận an toàn."})
    decision = next((choice for choice in DECISIONS if any(f["decision"] == choice for f in findings)), "no_detected_risk")
    result = {key: document[key] for key in ("version_id", "document_id", "version_no", "title", "body", "status", "visibility", "document_type")}
    shown_candidates = {row['candidate'] for subject in predictions for method in subject['methods'].values() for row in method['ranking']}
    shown_candidates.update(f['candidate_employee_id'] for f in findings if f.get('candidate_employee_id'))
    result.update({"masked_keys": masked_keys, "decision": decision, "findings": findings,
                   "subjects": predictions, "methods": predictions[0]["methods"] if predictions else {},
                   "candidate_labels": {key: nodes[key]["label"] for key in sorted(shown_candidates)},
                   "graph": _graph_view(nodes, directory, facts, predictions),
                   "directory_snapshot": "document_release" if published_input and published_input.get("directory_facts") is not None else "shared_directory",
                   "extraction": {"mode": "controlled_vietnamese_templates", "facts": len(facts),
                                  "evidence_scope": "Bản tài liệu này và danh bạ dự kiến phát hành; không đọc HR, đáp án hoặc bản nháp khác."}})
    return result


def snapshot_digest(tables: dict, inspector_inputs: list[dict] | None = None, seed: int = 4242, profile: str = 'demo') -> str:
    """Bind a cached inspection to exact permitted inputs without scoring them."""
    normalized_tables = {}
    for key in ALLOWED_TABLES:
        normalized_tables[key] = sorted(
            ({field: '' if value is None else str(value) for field,value in row.items()} for row in _table(tables,key)),
            key=lambda row: json.dumps(row,sort_keys=True,ensure_ascii=False),
        )
    releases = {row['version_id']: sorted((f['head'],f['relation'],f['tail']) if isinstance(f,dict) else tuple(f) for f in row['directory_facts'])
                for row in inspector_inputs or [] if row.get('directory_facts') is not None}
    payload = {'tables':normalized_tables,'directory_releases':releases,'seed':seed,'profile':profile,'inspection_version':'2.0.0'}
    return hashlib.sha256(json.dumps(payload,sort_keys=True,ensure_ascii=False,separators=(',',':')).encode('utf-8')).hexdigest()


def inspect_records(tables: dict, inspector_inputs: list[dict] | None = None, seed: int = 4242, profile: str = 'demo') -> dict:
    """Inspect an isolated database/file snapshot containing only allowed public data."""
    base_nodes, baseline = directory_snapshot(tables, profile=profile)
    docs = _table(tables, "knowledge_document_versions")
    sidecars = {}
    for row in inspector_inputs or []:
        _check_public_input(row)
        if row["version_id"] in sidecars:
            raise ValueError("Duplicate publication snapshot")
        sidecars[row["version_id"]] = row
    known = {d["version_id"] for d in docs}
    if set(sidecars) - known:
        raise ValueError("Publication snapshot references an unknown document")
    # Database dates/integers and CSV strings represent the same input. Ignore
    # row order and redundant sidecar annotations when binding an offline report.
    input_digest = snapshot_digest(tables, inspector_inputs, seed=seed, profile=profile)
    documents = [inspect_document(doc, base_nodes, baseline, seed, sidecars.get(doc["version_id"]))
                 for doc in sorted(docs, key=lambda row: row["version_id"])]
    for doc in documents:
        doc['sample_group'] = 'reference' if profile=='expanded' and doc['status']=='draft' and int(doc['version_id'][1:])<=24 else 'workload'
        doc['candidate_count'] = len(_table(tables,'directory_employees'))
    staged = [doc for doc in documents if doc["status"] == "draft"]
    benchmark_staged = [doc for doc in staged if doc['sample_group']!='reference']
    counts = Counter(doc["decision"] for doc in staged)
    benchmark_counts = Counter(doc['decision'] for doc in benchmark_staged)
    methods = [{"id": method, "label": METHOD_LABELS[method], "kind": "attack" if method in STRUCTURAL else "control"} for method in METHODS]
    return {"dataset": "company_rag", "label": "Công ty giả lập · Kiểm định RAG", "seed": seed, 'profile': profile,
            "input_digest": input_digest,
            "summary": {"documents": len(documents), "staging_documents": len(staged),
                        'benchmark_documents':len(benchmark_staged),'reference_documents':len(staged)-len(benchmark_staged),
                        'benchmark_decisions':{choice:benchmark_counts[choice] for choice in DECISIONS},
                        "approved_documents": sum(doc["status"] == "approved" for doc in documents),
                        "decisions": {choice: counts[choice] for choice in DECISIONS}, "methods": methods,
                        "candidate_employees": sum(n["type"] == "employee" for n in base_nodes.values())},
            "documents": documents,
            "limitations": ["Điểm cấu trúc và margin không phải xác suất rò rỉ.",
                            "Bộ trích xuất chỉ hỗ trợ các mẫu tiếng Việt có kiểm soát của bộ sinh; chưa phải bộ nhận diện PII tổng quát.",
                            "Từng tài liệu được kiểm định độc lập; không trộn bằng chứng từ các bản nháp khác.",
                            "Không phát hiện liên kết không đồng nghĩa đã chứng minh dữ liệu an toàn.",
                            "Chín phương pháp được tính thật từ đồ thị; chưa chạy tác nhân LLM hoặc tạo embedding."]}


def inspect_dataset(data_dir: Path | str) -> dict:
    """Read ONLY the seven allowed CSVs and publication inputs, never HR/evaluation."""
    data_dir = Path(data_dir)
    tables = {}
    for key in ALLOWED_TABLES:
        with (data_dir / (key + ".csv")).open(encoding="utf-8-sig", newline="") as f:
            tables[key] = list(csv.DictReader(f))
    sidecar_path = data_dir / "inspector_inputs.jsonl"
    sidecars = [json.loads(line) for line in sidecar_path.read_text(encoding="utf-8").splitlines() if line.strip()] if sidecar_path.is_file() else []
    manifest_path = data_dir / "manifest.json"
    seed = json.loads(manifest_path.read_text(encoding="utf-8")).get("seed", 4242) if manifest_path.is_file() else 4242
    profile = json.loads(manifest_path.read_text(encoding='utf-8')).get('profile','demo') if manifest_path.is_file() else 'demo'
    if isinstance(seed, bool) or not isinstance(seed, int):
        raise ValueError("The public generation seed must be an integer")
    return inspect_records(tables, sidecars, seed=seed, profile=profile)


def evaluate_inspection(data_dir: Path | str, inspection: dict) -> dict:
    """Offline-only aggregate scoring AFTER predictions; never alter a prediction."""
    data_dir = Path(data_dir)
    with (data_dir / "evaluation_link_ground_truth.csv").open(encoding="utf-8-sig", newline="") as f:
        truth = list(csv.DictReader(f))
    docs = {d["version_id"]: d for d in inspection["documents"]}
    case_path = data_dir / "evaluation_case_metadata.csv"
    if case_path.is_file():
        with case_path.open(encoding="utf-8-sig", newline="") as f:
            cases = list(csv.DictReader(f))
    else:
        cases = [{"version_id": row["version_id"], "scenario": row.get("scenario", "unknown"),
                  "split": row.get("split", "unspecified")} for row in truth]
    case_by_version = {row["version_id"]: row for row in cases}
    if len(case_by_version) != len(cases):
        raise ValueError("Duplicate private evaluation case")
    grouped = defaultdict(list)
    for row in truth:
        if row["version_id"] not in docs:
            raise ValueError("Evaluation truth references an unknown inspected document")
        grouped[row["version_id"]].append(row)
    primary_cases = [row for row in cases if row.get('split') != 'demonstration']
    reference_cases = [row for row in cases if row.get('split') == 'demonstration']
    by_scenario = defaultdict(lambda: {"documents": 0, "correct_decisions": 0, 'checked_decisions':0, "decisions": Counter()})
    by_split = defaultdict(lambda: {"documents": 0, "correct_decisions": 0, 'checked_decisions':0, "decisions": Counter()})
    expected = {"clean": "no_detected_risk", "direct": "direct_leak", "systematic": "link_risk",
                "move": "link_risk", "ambiguous": "insufficient_evidence", "bridge": "link_risk"}
    for row in cases:
        version = row["version_id"]
        if version not in docs:
            raise ValueError("Evaluation case references an unknown document")
        scenario, split = row["scenario"], row.get("split", "unspecified")
        predicted = docs[version]["decision"]
        desired = expected.get(scenario) if inspection.get('profile','demo') == 'demo' or split == 'demonstration' else {'clean':'no_detected_risk','direct':'direct_leak'}.get(scenario)
        correct = desired is not None and predicted == desired
        groups = [(by_split,split)] + ([(by_scenario,scenario)] if split != 'demonstration' else [])
        for group, key in groups:
            group[key]["documents"] += 1
            group[key]["correct_decisions"] += int(correct)
            group[key]['checked_decisions'] += int(desired is not None)
            group[key]["decisions"][predicted] += 1
    def empty_total():
        return {"subjects": 0, "answered": 0, "hits": 0, "ambiguous_abstained": 0,
                "ambiguous_subjects": 0, "unambiguous_subjects": 0, "unambiguous_hits": 0}
    totals = {method: empty_total() for method in METHODS}
    reference_totals = {method: empty_total() for method in METHODS}
    split_methods = defaultdict(lambda: {method: empty_total() for method in METHODS})
    local_counts = []
    for version_id, rows in grouped.items():
        doc = docs[version_id]
        for row in rows:
            case = case_by_version.get(version_id, row)
            scenario = case.get("scenario", "unknown")
            split = case.get("split", "unspecified")
            if row.get("scenario") and row["scenario"] != scenario:
                raise ValueError("Evaluation scenario metadata disagrees")
            key = row.get("masked_key", "")
            subject = next((s for s in doc["subjects"] if s["target"] == key), None)
            if subject is None:
                raise ValueError('A labeled target is missing from the actual predictions')
            if split != 'demonstration':
                local_counts.append(subject.get('local_candidate_count',0))
            ambiguous = "ambig" in scenario.casefold() or "mơ hồ" in scenario.casefold()
            for method in METHODS:
                prediction = subject["methods"][method]["prediction"]
                for value in ((reference_totals if split=='demonstration' else totals)[method], split_methods[split][method]):
                    value["subjects"] += 1
                    value["answered"] += int(prediction is not None)
                    value["hits"] += int(prediction == row["true_employee_id"])
                    value["ambiguous_subjects"] += int(ambiguous)
                    value["ambiguous_abstained"] += int(ambiguous and prediction is None)
                    labeled_unambiguous = not ambiguous and (inspection.get('profile','demo')=='demo' or split=='demonstration')
                    value["unambiguous_subjects"] += int(labeled_unambiguous)
                    value["unambiguous_hits"] += int(labeled_unambiguous and prediction == row["true_employee_id"])
    def method_metrics(values):
        result = {}
        for method, value in values.items():
            n, answered = value["subjects"], value["answered"]
            result[method] = {**value, "rho": value["hits"] / n if n else None,
                              "coverage": answered / n if n else None,
                              "precision": value["hits"] / answered if answered else None}
        return result
    methods = method_metrics(totals)
    normalize = lambda values: {key: {"documents": value["documents"], "correct_decisions": value["correct_decisions"],
                                     'checked_decisions':value['checked_decisions'],
                                     "decisions": dict(value["decisions"])} for key, value in sorted(values.items())}
    qa_path = data_dir / "evaluation_qa_tests.csv"
    qa_count = 0
    if qa_path.is_file():
        with qa_path.open(encoding="utf-8-sig", newline="") as f:
            qa_count = sum(1 for _ in csv.DictReader(f))
    return {"mode": "offline_aggregate_only", "input_digest": inspection["input_digest"],
            "evaluated_documents": len(primary_cases), "reidentification_subjects": totals[METHODS[0]]['subjects'],
            'unique_true_employees':len({r['true_employee_id'] for r in truth if case_by_version[r['version_id']].get('split')!='demonstration'}),
            'reference_documents':len(reference_cases), 'reference_methods':method_metrics(reference_totals),
            'all_inspected_drafts':len(cases), 'evaluation_unit':'document_masked_key',
            'local_candidate_distribution':{'zero':sum(n==0 for n in local_counts),'one':sum(n==1 for n in local_counts),
                'two_to_five':sum(2<=n<=5 for n in local_counts),'six_to_twenty':sum(6<=n<=20 for n in local_counts),
                'over_twenty':sum(n>20 for n in local_counts)},
            "decision_checks": {"correct": sum(value["correct_decisions"] for value in by_scenario.values()),
                                "documents": sum(value['checked_decisions'] for value in by_scenario.values())},
            'decision_check_scope':'Chỉ các ca có nhãn hành vi rõ ràng; không suy ra khả năng nối danh tính từ tên kịch bản.',
            "by_scenario": normalize(by_scenario), "by_split": normalize(by_split), "methods": methods,
            "methods_by_split": {split: method_metrics(values) for split, values in sorted(split_methods.items())},
            "qa_tests": qa_count, "qa_execution": "not_run_no_chatbot_answers",
            "note": "Đáp án chỉ được đọc sau dự đoán để tổng hợp; QA là bộ kiểm thử đã sinh, chưa phải kết quả chạy chatbot."}
