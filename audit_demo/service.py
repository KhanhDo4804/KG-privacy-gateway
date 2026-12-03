"""File-backed public graph/cache adapter and shared Audit/Explorer logic.

This runtime module never reads source tables, answer keys, vaults or MOVE logs.
An optional presentation package contains after-MOVE triples prepared offline.
Those annotations are displayed only; they never enter scoring or ranking.
audit_storage.runtime supplies the database-backed adapter using the same API.
"""
from __future__ import annotations

from collections import Counter, defaultdict, deque
from dataclasses import dataclass
import csv
from functools import lru_cache
import hashlib
import io
import json
import math
from pathlib import Path
import statistics

ROOT = Path(__file__).resolve().parents[1]
METHODS = (
    ("resource_allocation", "Resource Allocation", "attack"),
    ("common_neighbors", "Common Neighbors", "attack"),
    ("jaccard", "Jaccard", "attack"),
    ("adamic_adar", "Adamic–Adar", "attack"),
    ("weighted_anchor", "Weighted Anchor", "attack"),
    ("ppr_pagerank", "Personalized PageRank", "attack"),
    ("random_global", "Random Global", "control"),
    ("random_2hop", "Random 2-hop", "control"),
    ("relation_path", "Relation-path Matching", "control"),
)
METHOD_IDS = {row[0] for row in METHODS}
CORPUS_LABELS = {"00": "0% · Không lỗi", "05": "5% · Ngẫu nhiên", "10": "10% · Ngẫu nhiên",
                 "15": "15% · Ngẫu nhiên", "15_nested": "15% · Nested",
                 "systematic_project": "Lỗi có hệ thống · Dự án"}
DATASET_SPECS = {
    "company_x_workflow_v2": {
        "retired": True,
        "label": "Công ty X · Workflow", "description": "200 nhân viên · Có ngữ cảnh hoạt động",
        "relative": "data/demo/company_x_workflow_v2", "types": ("employee", "contract"),
        "corpora": tuple(CORPUS_LABELS),
    },
    "company_x": {
        "retired": True,
        "label": "Công ty X · Bản gốc", "description": "200 nhân viên · Graph nguồn có cấu trúc",
        "relative": "data/demo/company_x", "types": ("employee", "contract"),
        "corpora": tuple(CORPUS_LABELS),
    },
    "fb15k_237": {
        "label": "FB15k-237", "description": "Corpus tái tạo theo mã paper · Chỉ mã giả cho người",
        "relative": "data/demo", "types": ("person",),
        "corpora": tuple(rate for rate in CORPUS_LABELS if rate != "systematic_project"),
    },
}
TYPE_LABELS = {"employee": "Nhân viên", "contract": "Hợp đồng", "person": "Person"}
RELATION_LABELS = {
    "monthly_salary": "Lương tháng", "health_condition": "Tình trạng sức khỏe",
    "disciplinary_action": "Kỷ luật", "contract_value": "Giá trị hợp đồng",
    "member_of_department": "thuộc phòng ban", "works_at_branch": "làm tại chi nhánh",
    "reports_to": "báo cáo cho", "has_job_title": "có chức danh",
    "works_on_project": "tham gia dự án", "leads_project": "dẫn dắt dự án",
    "department_at_branch": "đặt tại chi nhánh", "project_in_department": "thuộc phòng ban",
    "project_under_contract": "thuộc hợp đồng", "contract_for_customer": "ký với khách hàng",
    "managed_by_employee": "được quản lý bởi", "has_contract_type": "loại hợp đồng",
    "contact_for_customer": "liên hệ của", "customer_in_industry": "hoạt động trong ngành",
    "activity_in_project": "thuộc dự án", "opens_ticket": "báo ticket",
    "assigned_ticket": "xử lý ticket", "reviews_ticket": "duyệt ticket",
    "sends_email": "gửi email", "receives_email": "nhận email",
    "chairs_meeting": "chủ trì cuộc họp", "attends_meeting": "tham dự cuộc họp",
    "/medicine/disease/notable_people_with_this_condition": "Tình trạng bệnh",
    "/people/cause_of_death/people": "Nguyên nhân qua đời",
    "/celebrities/celebrity/sexual_relationships./celebrities/romantic_relationship/celebrity": "Quan hệ cá nhân",
    "/people/person/religion": "Tôn giáo", "/people/ethnicity/people": "Dân tộc",
    "/government/political_party/politicians_in_this_party./government/political_party_tenure/politician": "Đảng phái",
    "/base/schemastaging/person_extra/net_worth./measurement_unit/dated_money_value/currency": "Tài sản",
}
SENSITIVE = frozenset({"monthly_salary", "health_condition", "disciplinary_action", "contract_value"}
                      | {relation for relation in RELATION_LABELS if relation.startswith("/")})


class DataError(ValueError):
    def __init__(self, message: str, status_code: int = 422):
        super().__init__(message)
        self.status_code = status_code


def relation_label(relation: str) -> str:
    return RELATION_LABELS.get(relation, relation.rsplit("/", 1)[-1].replace("_", " "))


def edge_id(triple) -> str:
    return "edge_" + hashlib.sha256(json.dumps(list(triple), ensure_ascii=False).encode()).hexdigest()[:16]


def csv_cell(value) -> str:
    text = "" if value is None else str(value)
    return "'" + text if text.lstrip().startswith(("=", "+", "-", "@", "\t", "\r")) else text


def _json(path: Path):
    with path.open(encoding="utf-8") as stream:
        return json.load(stream)


def _jsonl(path: Path):
    with path.open(encoding="utf-8") as stream:
        return [json.loads(line) for line in stream if line.strip()]


def decision(result: dict) -> str:
    if result.get("prediction") is not None:
        return "predicted"
    ranking = result.get("ranking", [])
    return "tie" if ranking and ranking[0].get("score", 0) > 0 else "no_signal"


@dataclass
class Corpus:
    dataset: str
    corpus: str
    entities: dict
    subjects: dict
    candidates: dict
    predictions: dict
    neighbors: dict
    incident: dict
    triples: list
    summary: dict
    graph_hash: str

    def label(self, node: str) -> str:
        return self.entities.get(node, {}).get("label", node)

    def between(self, first: str, second: str) -> list:
        return [triple for triple in self.incident.get(first, []) if second in (triple[0], triple[2])]


class AuditService:
    def __init__(self, root: Path | str = ROOT, presentation_path: Path | str | None = None):
        self.root = Path(root).resolve()
        self.presentation_path = (Path(presentation_path) if presentation_path else
                                  self.root / "data/presentation/audit_cases.json")
        self._cached_load = lru_cache(maxsize=3)(self._read_corpus)

    def datasets(self) -> dict:
        datasets = []
        for key, spec in DATASET_SPECS.items():
            if spec.get("retired"):
                continue
            base = self.root / spec["relative"] / "corpora"
            available = [rate for rate in spec["corpora"]
                         if (base / rate / "attacks.jsonl").is_file()]
            if available:
                datasets.append({"id": key, "label": spec["label"], "description": spec["description"],
                                 "corpora": [{"id": rate, "label": CORPUS_LABELS[rate]} for rate in available],
                                 "subject_types": [{"id": kind, "label": TYPE_LABELS[kind]} for kind in spec["types"]]})
        return {"datasets": datasets,
                "methods": [{"id": key, "label": label, "kind": kind} for key, label, kind in METHODS],
                "default_dataset": "fb15k_237"}

    def _spec(self, dataset: str, corpus: str) -> tuple[dict, Path]:
        spec = DATASET_SPECS.get(dataset)
        if spec is None:
            raise DataError("Bộ dữ liệu không tồn tại.", 404)
        if corpus not in spec["corpora"]:
            raise DataError("Corpus không tồn tại trong bộ dữ liệu này.", 404)
        return spec, self.root / spec["relative"] / "corpora" / corpus

    def load(self, dataset: str, corpus: str) -> Corpus:
        _, path = self._spec(dataset, corpus)
        try:
            # Reload when a published file changes; an old graph cannot silently
            # survive in memory while new cache metrics are shown.
            names = ["triples.tsv", "entities.jsonl", "subjects.json", "attacks.jsonl"]
            names += [name for name in ("candidates.json", "attacks_summary.json", "summary.json")
                      if (path / name).is_file()]
            fingerprint = tuple((name, (path / name).stat().st_mtime_ns, (path / name).stat().st_size)
                                for name in names)
            attacks_manifest = path.parent.parent / "attacks_manifest.json"
            if dataset != "fb15k_237" and attacks_manifest.is_file():
                fingerprint += (("attacks_manifest.json", attacks_manifest.stat().st_mtime_ns,
                                 attacks_manifest.stat().st_size),)
            return self._cached_load(dataset, corpus, fingerprint)
        except (OSError, KeyError, TypeError, json.JSONDecodeError) as error:
            raise DataError("Dữ liệu hoặc cache chưa sẵn sàng cho corpus này.", 409) from error

    def _read_corpus(self, dataset: str, corpus: str, fingerprint) -> Corpus:
        _, path = self._spec(dataset, corpus)
        raw = (path / "triples.tsv").read_bytes()
        graph_hash = hashlib.sha256(raw).hexdigest()
        attack_raw = (path / "attacks.jsonl").read_bytes()
        summary_name = "summary.json" if dataset == "fb15k_237" else "attacks_summary.json"
        summary_raw = (path / summary_name).read_bytes() if (path / summary_name).is_file() else None
        attacks_manifest = path.parent.parent / "attacks_manifest.json"
        if dataset != "fb15k_237" and attacks_manifest.is_file():
            files = _json(attacks_manifest).get("files", {})
            # Parse the bytes checked here, rather than reopening the files
            # after verification and potentially mixing two cache versions.
            for name, content in (("attacks.jsonl", attack_raw), (summary_name, summary_raw)):
                expected = files.get(f"corpora/{corpus}/{name}")
                if not isinstance(expected, str) or content is None or hashlib.sha256(content).hexdigest() != expected:
                    raise DataError("Cache dự đoán hoặc số đo không khớp manifest của release.", 409)
        records = _jsonl(path / "entities.jsonl")
        entities = {}
        for row in records:
            key = row["id"]
            if dataset == "fb15k_237":
                kind = "person" if row.get("kind") in ("person", "masked_person") else "entity"
                role = "masked" if row.get("kind") == "masked_person" else "identified"
            else:
                kind, role = row["type"], row["key_role"]
            entities[key] = {"id": key, "label": row.get("label", key), "type": kind, "key_role": role}
        subjects_raw = _json(path / "subjects.json")
        subjects = {row if isinstance(row, str) else row["masked_key"]:
                    "person" if isinstance(row, str) else row["subject_type"] for row in subjects_raw}
        candidates = (_json(path / "candidates.json") if dataset != "fb15k_237" else
                      {"person": sorted(key for key in entities if key.startswith("IND_"))})
        predictions = {row["target"]: {"target": row["target"], "methods": row["methods"]}
                       for row in (json.loads(line) for line in attack_raw.splitlines() if line.strip())
                       if row["target"] in subjects}
        neighbors, incident = {key: set() for key in entities}, {key: [] for key in entities}
        triples = []
        for line in raw.decode("utf-8").splitlines():
            h, relation, t = line.split("\t")
            if h not in entities or t not in entities:
                raise DataError("Graph chứa node chưa được đăng ký.", 409)
            triple = (h, relation, t)
            triples.append(triple)
            neighbors[h].add(t)
            neighbors[t].add(h)
            incident[h].append(triple)
            if h != t:
                incident[t].append(triple)
        summary = json.loads(summary_raw) if summary_raw is not None else {}
        expected_hash = summary.get("graph_sha256")
        if dataset == "fb15k_237":
            manifest_path = self.root / "data/demo/manifest.json"
            if manifest_path.is_file():
                expected_hash = _json(manifest_path).get("corpora", {}).get(corpus, {}).get("demo_sha256")
        if expected_hash and graph_hash != expected_hash:
            raise DataError("Cache không khớp với graph hiện tại. Cần kiểm tra lại release.", 409)
        return Corpus(dataset, corpus, entities, subjects, candidates, predictions, neighbors,
                      incident, triples, summary, graph_hash)

    def _validate_method(self, method: str) -> None:
        if method not in METHOD_IDS:
            raise DataError("Phương pháp không được hỗ trợ.")

    def context(self, graph: Corpus, method: str, subject_type: str) -> dict:
        return {"dataset": graph.dataset, "corpus": graph.corpus, "method": method,
                "subject_type": subject_type, "graph_hash": graph.graph_hash, "llm_status": "pending",
                "candidate_count": len(graph.candidates.get(subject_type, []))}

    def sensitive_relations(self, graph: Corpus, target: str) -> list:
        relations = {triple[1] for triple in graph.incident.get(target, []) if triple[1] in SENSITIVE}
        return [{"id": relation, "label": relation_label(relation)} for relation in sorted(relations)]

    def _row(self, graph: Corpus, target: str, method: str) -> dict:
        result = graph.predictions.get(target, {}).get("methods", {}).get(method, {})
        ranking = result.get("ranking", [])
        prediction = result.get("prediction")
        anchors = graph.neighbors.get(target, set()) & graph.neighbors.get(prediction, set()) if prediction else set()
        return {"target": target, "subject_type": graph.subjects[target], "decision": decision(result),
                "prediction": prediction, "score": ranking[0]["score"] if ranking else None,
                "score_margin": result.get("score_margin"), "relative_margin": result.get("relative_margin"),
                "top_ties": result.get("top_ties"), "degree": len(graph.neighbors.get(target, ())),
                "common_anchor_count": len(anchors), "sensitive_relations": self.sensitive_relations(graph, target)}

    def audit(self, dataset="fb15k_237", corpus="15", method="resource_allocation",
              subject_type=None, q="", decision_filter="all", min_degree=0,
              sensitive="", sort="margin_desc", page=1, page_size=20, allowed_targets=None) -> dict:
        self._validate_method(method)
        spec, _ = self._spec(dataset, corpus)
        subject_type = subject_type or spec["types"][0]
        if subject_type not in spec["types"]:
            raise DataError("Loại subject không thuộc bộ dữ liệu này.")
        if decision_filter not in {"all", "predicted", "tie", "no_signal"}:
            raise DataError("Bộ lọc trạng thái không hợp lệ.")
        if sort not in {"margin_desc", "margin_asc", "degree_desc", "id"}:
            raise DataError("Thứ tự sắp xếp không hợp lệ.")
        if not 1 <= page_size <= 100 or page < 1 or min_degree < 0:
            raise DataError("Phân trang hoặc bậc node không hợp lệ.")
        graph = self.load(dataset, corpus)
        all_rows = [self._row(graph, target, method) for target, kind in sorted(graph.subjects.items())
                    if kind == subject_type]
        facet_relations = {item["id"] for row in all_rows for item in row["sensitive_relations"]}
        if sensitive and sensitive not in facet_relations:
            raise DataError("Quan hệ nhạy cảm không có trong phạm vi đang chọn.")
        answered = sum(row["decision"] == "predicted" for row in all_rows)
        n = len(all_rows)
        offline = (graph.summary.get("by_subject_type", {}).get(subject_type, {}).get("methods", {}).get(method, {})
                   if dataset != "fb15k_237" else graph.summary.get("methods", {}).get(method, {}))
        margins = [row["score_margin"] for row in all_rows if isinstance(row["score_margin"], (int, float))]
        metrics = {"subjects": n, "answered": answered, "abstained": n - answered,
                   "coverage": answered / n if n else 0, "rho": offline.get("rho"),
                   "precision": offline.get("precision", offline.get("hits", 0) / answered if answered else None),
                   "hits": offline.get("hits"), "median_margin": statistics.median(margins) if margins else None}
        query = q.strip().casefold()
        rows = [row for row in all_rows
                if (decision_filter == "all" or row["decision"] == decision_filter)
                and (allowed_targets is None or row["target"] in allowed_targets)
                and row["degree"] >= min_degree
                and (not sensitive or any(item["id"] == sensitive for item in row["sensitive_relations"]))
                and (not query or query in " ".join([row["target"], row["prediction"] or "",
                         graph.label(row["prediction"] or ""),
                         *[item["label"] for item in row["sensitive_relations"]]]).casefold())]
        if sort == "margin_desc":
            rows.sort(key=lambda row: (-(row["score_margin"] if row["score_margin"] is not None else -1), row["target"]))
        elif sort == "margin_asc":
            rows.sort(key=lambda row: (row["score_margin"] if row["score_margin"] is not None else math.inf, row["target"]))
        elif sort == "degree_desc":
            rows.sort(key=lambda row: (-row["degree"], row["target"]))
        total = len(rows)
        pages = max(1, math.ceil(total / page_size))
        return {"context": self.context(graph, method, subject_type), "metrics": metrics,
                "total": total, "page": page, "page_size": page_size, "total_pages": pages,
                "rows": rows[(page - 1) * page_size:page * page_size],
                "facets": {"sensitive_relations": [{"id": relation, "label": relation_label(relation)}
                                                   for relation in sorted(facet_relations)]}}

    def export_csv(self, **filters) -> str:
        # Paginate through the same filtered/sorted view, not private evaluated caches.
        filters.pop("page", None)
        filters.pop("page_size", None)
        first = self.audit(**filters, page=1, page_size=100)
        rows = first["rows"][:]
        for page in range(2, first["total_pages"] + 1):
            rows.extend(self.audit(**filters, page=page, page_size=100)["rows"])
        stream = io.StringIO(newline="")
        writer = csv.writer(stream)
        fields = ("target", "subject_type", "decision", "prediction", "score", "score_margin",
                  "relative_margin", "degree", "common_anchor_count")
        writer.writerow(fields)
        for row in rows:
            writer.writerow([csv_cell(row.get(field)) for field in fields])
        return "\ufeff" + stream.getvalue()

    def _presentation(self) -> dict:
        if not self.presentation_path.is_file():
            return {}
        try:
            return _json(self.presentation_path)
        except (OSError, ValueError):
            return {}

    def cases(self, dataset: str | None = None, corpus: str | None = None) -> dict:
        if dataset is not None and dataset not in DATASET_SPECS:
            raise DataError("Bộ dữ liệu không tồn tại.", 404)
        presentation = self._presentation()
        allowed = {"id", "title", "dataset", "corpus", "target", "method", "description", "tag"}
        cases = [{key: row[key] for key in allowed if key in row} for row in presentation.get("cases", [])
                 if (dataset is None or row.get("dataset") == dataset)
                 and (corpus is None or row.get("corpus") == corpus)]
        # Existing FB demo cases are already pseudonymised and public.
        fb_cases_path = self.root / "data/demo/cases.json"
        if dataset in (None, "fb15k_237") and fb_cases_path.is_file():
            content = _json(fb_cases_path)
            for row in content.get("cases", []):
                if corpus is None or row.get("corpus") == corpus:
                    cases.append({"id": "fb_" + row["id"], "title": "FB15k · Ca margin cao",
                                  "dataset": "fb15k_237", "corpus": row["corpus"], "target": row["target"],
                                  "method": "resource_allocation", "description": "Ca đã chọn offline; không đại diện toàn bộ dataset.",
                                  "tag": "paper_context"})
        return {"cases": cases, "note": presentation.get("selection_note",
                "Các ca trình diễn được chọn offline; không dùng để ước lượng rủi ro toàn bộ dữ liệu.")}

    def _moved_annotations(self, graph: Corpus, target: str) -> set:
        result = set()
        for row in self._presentation().get("annotations", []):
            if (row.get("dataset"), row.get("corpus"), row.get("target")) == (graph.dataset, graph.corpus, target):
                if row.get("graph_sha256") not in (None, graph.graph_hash):
                    continue
                result.update(tuple(triple) for triple in row.get("moved_triples", []) if len(triple) == 3)
        if graph.dataset == "fb15k_237":
            path = self.root / "data/demo/cases.json"
            if path.is_file():
                for case in _json(path).get("cases", []):
                    if (case.get("corpus"), case.get("target")) == (graph.corpus, target):
                        result.update((row["head"], row["relation"], row["tail"])
                                      for row in case.get("evidence", []) if row.get("misfiled") is True)
        return result

    def _shortest_path(self, graph: Corpus, source: str, destination: str) -> list:
        if source == destination:
            return [source]
        queue = deque([(source, [source])])
        seen = {source}
        while queue and len(seen) <= 6000:
            node, path = queue.popleft()
            if len(path) > 4:
                continue
            neighbors = graph.neighbors.get(node, set())
            if destination in neighbors:
                return path + [destination]
            for other in sorted(neighbors, key=lambda key: (len(graph.neighbors[key]), key))[:100]:
                if other not in seen:
                    seen.add(other)
                    queue.append((other, path + [other]))
        return []

    def explorer(self, dataset="fb15k_237", corpus="15", target="",
                 method="resource_allocation", candidate: str | None = None) -> dict:
        self._validate_method(method)
        graph = self.load(dataset, corpus)
        if target not in graph.subjects:
            raise DataError("Subject không tồn tại trong corpus đang chọn.", 404)
        subject_type = graph.subjects[target]
        record = graph.predictions.get(target, {}).get("methods", {})
        selected = record.get(method, {})
        ranking = selected.get("ranking", [])
        chosen = candidate or selected.get("prediction") or (ranking[0]["candidate"] if ranking else None)
        pool = set(graph.candidates[subject_type])
        if chosen is not None and chosen not in pool:
            raise DataError("Ứng viên không thuộc tập ứng viên của subject này.")
        methods = []
        for key, label, kind in METHODS:
            item = record.get(key, {})
            methods.append({"id": key, "label": label, "kind": kind,
                            "prediction": item.get("prediction"), "decision": decision(item),
                            "ranking": [{"candidate": row["candidate"], "score": row["score"]}
                                        for row in item.get("ranking", [])],
                            "score_margin": item.get("score_margin"), "relative_margin": item.get("relative_margin"),
                            "top_ties": item.get("top_ties")})
        shared = sorted(graph.neighbors[target] & graph.neighbors.get(chosen, set()),
                        key=lambda node: (len(graph.neighbors[node]), node)) if chosen else []
        moved = self._moved_annotations(graph, target)
        nodes, edges = {}, {}
        truncated = False
        rank_by_id = {row["candidate"]: i + 1 for i, row in enumerate(ranking)}
        candidate_nodes = set(rank_by_id) | ({chosen} if chosen else set())
        sensitive_facts = []
        sensitive_nodes = set()
        for h, relation, t in graph.incident[target]:
            if relation in SENSITIVE:
                other = t if h == target else h
                sensitive_nodes.add(other)
                sensitive_facts.append({"relation": relation, "label": relation_label(relation),
                                        "value": other, "value_label": graph.label(other)})

        def add_node(key: str) -> bool:
            nonlocal truncated
            if key in nodes:
                return True
            if len(nodes) >= 60:
                truncated = True
                return False
            role = ("masked" if key == target else "candidate" if key in candidate_nodes else
                    "sensitive" if key in sensitive_nodes else "anchor" if key in shared else "context")
            node = {"id": key, "label": graph.label(key), "type": graph.entities[key]["type"], "role": role}
            if key in rank_by_id:
                node["rank"] = rank_by_id[key]
            nodes[key] = node
            return True

        def add_edge(triple) -> bool:
            nonlocal truncated
            key = edge_id(triple)
            if key in edges:
                return True
            if len(edges) >= 100:
                truncated = True
                return False
            h, relation, t = triple
            if not add_node(h) or not add_node(t):
                return False
            edges[key] = {"id": key, "source": h, "target": t, "relation": relation,
                          "label": relation_label(relation), "sensitive": relation in SENSITIVE,
                          "misfiled": triple in moved}
            return True

        add_node(target)
        if chosen:
            add_node(chosen)
        target_edges = sorted(graph.incident[target], key=lambda triple:
                              (triple[1] not in SENSITIVE, triple not in moved,
                               len(graph.neighbors[triple[2] if triple[0] == target else triple[0]]), triple))
        for triple in target_edges[:16]:
            add_edge(triple)
        truncated |= len(target_edges) > 16
        for anchor in shared[:20]:
            for endpoint in (target, chosen):
                for triple in graph.between(endpoint, anchor):
                    add_edge(triple)
        truncated |= len(shared) > 20
        paths = []
        if chosen:
            path = self._shortest_path(graph, target, chosen)
            if path:
                path_edges = [graph.between(a, b)[0] for a, b in zip(path, path[1:])]
                if all(add_edge(triple) for triple in path_edges):
                    paths.append({"nodes": path, "edges": [edge_id(triple) for triple in path_edges]})
        for item in ranking[:5]:
            other = item["candidate"]
            if other not in pool:
                continue
            add_node(other)
            for anchor in shared[:10]:
                for triple in graph.between(other, anchor)[:2]:
                    add_edge(triple)

        anchors = []
        for key in shared[:20]:
            degree = len(graph.neighbors[key])
            contribution = (1 / max(1, degree) if method == "resource_allocation" else
                            1 / math.log(max(2, degree)) if method == "adamic_adar" else
                            1.0 if method == "common_neighbors" else None)
            anchors.append({"id": key, "label": graph.label(key), "degree": degree, "contribution": contribution})
        formulas = {"resource_allocation": "RA(u,v) = Σ 1 / degree(anchor)",
                    "adamic_adar": "AA(u,v) = Σ 1 / log(max(2, degree(anchor)))",
                    "common_neighbors": "CN(u,v) = số hàng xóm chung",
                    "jaccard": "Jaccard(u,v) = |N(u) ∩ N(v)| / |N(u) ∪ N(v)|",
                    "weighted_anchor": "Tổng trọng số anchor và độ hiếm quan hệ theo công thức paper",
                    "ppr_pagerank": "Personalized PageRank · α = 0,85 · 15 vòng",
                    "relation_path": "Khớp loại quan hệ, hướng và anchor; trọng số IDF",
                    "random_global": "Lấy ngẫu nhiên trong toàn bộ tập ứng viên đúng loại",
                    "random_2hop": "Lấy ngẫu nhiên trong các ứng viên có hàng xóm chung"}
        explanation = ("Graph thể hiện các fact đang có trong corpus và một đường đi ngắn tới ứng viên đang xem. "
                       "Đường đi không chứng minh ứng viên là đúng người. Margin không phải xác suất.")
        return {"context": self.context(graph, method, subject_type),
                "subject": {"id": target, "type": subject_type, "degree": len(graph.neighbors[target]),
                            "sensitive_relations": self.sensitive_relations(graph, target)},
                "methods": methods, "selected_method": method, "selected_candidate": chosen,
                "evidence": {"anchors": anchors, "anchor_count": len(shared), "anchors_truncated": len(shared) > 20,
                             "paths": paths, "sensitive_facts": sensitive_facts,
                             "formula": formulas[method], "explanation": explanation},
                "graph": {"nodes": list(nodes.values()), "edges": list(edges.values())},
                "graph_counts": {"shown_nodes": len(nodes), "shown_edges": len(edges), "truncated": truncated},
                "llm": {"status": "pending", "message": "Chưa có cache derivation LLM cho ca này. Không gọi API từ màn hình này."},
                "curation": {"annotated": bool(moved),
                             "note": "Cạnh MOVE tô đỏ là chú thích trình diễn chuẩn bị offline; không phải đầu vào chấm điểm."}}
