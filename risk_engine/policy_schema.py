"""Inspect an upload without disclosing its nodes or triples."""
from collections import defaultdict
from dataclasses import dataclass, field
import re

from .export_gateway import ORDINARY, PERSON, _triples, check_node_type, parse_mapping
from .gateway_audit import _DUPLICATE_SUFFIX, _words

INVERSE_MATCH = 0.95
DESCRIPTION_LIMIT = 2_000
RARE_HOLDERS = 2  # a value held by one or two people can point to them, so a description may not quote it
IDENTIFIER = re.compile(r"[a-z][a-z0-9_]{0,79}")
PRIVATE_KEY = re.compile(r"\b(?:ANO|NV|SRC|PUB|EMP|IND|PII|PERS|VALUE)_?\d+\b", re.IGNORECASE)
EDITABLE_FIELDS = ("loai", "kieu_dau", "kieu_duoi", "chieu_xuoi")


def _summary(edges, people):
    heads_by_tail = defaultdict(set)
    for head, tail in edges:
        heads_by_tail[tail].add(head)
    return {
        "facts": len(edges),
        "distinct_tails": len(heads_by_tail),
        "unique_tail_ratio": sum(len(heads) == 1 for heads in heads_by_tail.values()) / len(heads_by_tail) if edges else 0,
        "ano_heads": sum(head.startswith("ANO_") for head, _ in edges),
        "ano_tails": sum(tail.startswith("ANO_") for _, tail in edges),
        "person_heads": sum(head in people for head, _ in edges),
        "person_tails": sum(tail in people for _, tail in edges),
    }


def _reverse_proposals(graph, stats):
    relations_by_edge = defaultdict(set)
    for relation, edges in graph.items():
        for edge in edges:
            relations_by_edge[edge].add(relation)
    matches = defaultdict(set)
    for relation, edges in graph.items():
        counts = defaultdict(int)
        for head, tail in edges:
            for reverse in relations_by_edge[tail, head] - {relation}:
                counts[reverse] += 1
        matches[relation] = {reverse for reverse, count in counts.items()
                             if count >= INVERSE_MATCH * max(len(edges), len(graph[reverse]))}
    forwards = {}
    for relation, candidates in matches.items():
        if len(candidates) != 1:
            continue
        reverse = next(iter(candidates))
        if matches[reverse] == {relation}:
            order = sorted((relation, reverse), key=lambda key: (-stats[key]["person_heads"], key))
            forwards[order[1]] = order[0]
    return forwards


@dataclass
class SchemaInspection:
    stats: list[dict]
    triples: dict = field(repr=False)
    people: set = field(repr=False)
    private_values: set = field(repr=False)
    names: set = field(repr=False)

    def description(self, text: str) -> str:
        if len(text) > DESCRIPTION_LIMIT:
            raise ValueError("Mô tả tối đa 2.000 ký tự.")
        words = _words(text)
        contents = set()
        for size in range(1, min(len(words), max(map(len, self.private_values), default=0)) + 1):
            contents.update(words[start:start + size] for start in range(len(words) - size + 1))
        if PRIVATE_KEY.search(text) or self.private_values & contents:
            raise ValueError("Không ghi họ tên, mã hay giá trị cụ thể của dữ liệu trong phần mô tả.")
        return text.strip()

    def check_rows(self, rows: dict[str, dict], *, check_inverses: bool = True, approved=frozenset()) -> str:
        """Find the person type from the private map and verify consistency across both files.

        Relations in `approved` keep the direction already approved for their domain; their forward relation may be missing here."""
        if rows.keys() != self.names:
            raise ValueError("Bảng chính sách phải có đủ và đúng các quan hệ của bộ file.")
        types = {}
        person_types = set()
        for source, triples in self.triples.items():
            for head, relation, tail in triples:
                row = rows[relation]
                for key, column in ((head, "kieu_dau"), (tail, "kieu_duoi")):
                    node_type = row[column]
                    check_node_type(types, key, node_type, relation, source)
                    if key in self.people:
                        person_types.add(node_type)
        if len(person_types) != 1:
            raise ValueError("Các khóa người trong bảng ánh xạ phải có cùng kiểu node.")
        person_type = next(iter(person_types))
        if person_type != PERSON and PERSON in types.values():
            raise ValueError("Kiểu employee dành cho node người. Hãy dùng cùng một kiểu cho mọi khóa người.")
        edges = defaultdict(set)
        for head, relation, tail in self.triples["kg_goc.tsv"]:
            edges[relation].add((head, tail))
        for relation, row in rows.items():
            forward = row["chieu_xuoi"]
            if forward and check_inverses and relation not in approved:
                reversed_edges = {(tail, head) for head, tail in edges[relation]}
                forward_edges = edges[forward]
                size = max(len(reversed_edges), len(forward_edges))
                if not size or len(reversed_edges & forward_edges) < INVERSE_MATCH * size:
                    raise ValueError(f"Quan hệ {relation} không đủ khớp nghịch đảo với {forward}.")
        tails = {relation for triples in self.triples.values() for _, relation, tail in triples
                 if rows[relation]["loai"] == ORDINARY and not rows[relation]["chieu_xuoi"] and types[tail] == person_type}
        if tails:
            raise ValueError(f"Cần xuất lại với người ở đầu các quan hệ thường: {', '.join(sorted(tails))}.")
        return person_type


def _private_values(graphs, stats, mapping):
    """Word sequences a description may not quote: every person key or name, and values held by at most two people.

    A relation joins one head type to one tail type, so when it has a mapped person at one end, every node at that end
    is a person, including names missing from `anh_xa.tsv`. `ANO_` and named keys of one person count once."""
    people = set(mapping) | set(mapping.values())
    edges = [(head, tail, counts["person_heads"] > 0, counts["person_tails"] > 0)
             for graph, by_relation in zip(graphs, stats) for relation, pairs in graph.items()
             for counts in (by_relation[relation],) for head, tail in pairs]
    for head, tail, head_person, tail_person in edges:
        people.update(node for node, person in ((head, head_person), (tail, tail_person)) if person)
    holders = defaultdict(set)
    for head, tail, *_ in edges:
        for person, value in ((head, tail), (tail, head)):
            if person in people and value not in people:
                holders[_words(value)].add(mapping.get(person, person))
    private = {words for words, persons in holders.items() if len(persons) <= RARE_HOLDERS}
    for name in people:
        private.update((_words(name), _words(_DUPLICATE_SUFFIX.sub("", name))))
    return private - {()}


def inspect_schema(files: dict[str, bytes], *, safe_identifiers: bool = True) -> SchemaInspection:
    mapping = parse_mapping(files["anh_xa.tsv"])
    people = set(mapping) | set(mapping.values())
    graphs = {}
    triples = {}
    values = set()
    for name in ("kg_goc.tsv", "ban_nhap.tsv"):
        triples[name] = _triples(files[name], name)
        if not triples[name]:
            raise ValueError("ban_nhap.tsv hoặc kg_goc.tsv trống.")
        graph = defaultdict(set)
        for head, relation, tail in triples[name]:
            graph[relation].add((head, tail))
            values.update((head, tail))
        graphs[name] = graph
    original, draft = graphs.values()
    names = original.keys() | draft.keys()
    if safe_identifiers and any(not IDENTIFIER.fullmatch(name) or PRIVATE_KEY.search(name) or name in values for name in names):
        raise ValueError("Tên quan hệ phải là định danh và không được chứa mã hay giá trị dữ liệu.")
    original_stats = {name: _summary(original.get(name, set()), people) for name in names}
    inverses = _reverse_proposals(original, original_stats)
    draft_stats = {name: _summary(draft.get(name, ()), people) for name in names}
    stats = [{"quan_he": name, "kg_goc": original_stats[name],
              "ban_nhap": draft_stats[name], "chieu_xuoi": inverses.get(name, ""),
              "person_tail": bool(original_stats[name]["person_tails"] or any(tail in people for _, tail in draft.get(name, ())))}
             for name in sorted(names)]
    return SchemaInspection(stats, triples, people, _private_values((original, draft), (original_stats, draft_stats), mapping),
                            names)
