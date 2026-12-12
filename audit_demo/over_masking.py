"""Compare company MOVE scenarios using the published release and public KG."""

from collections import Counter, defaultdict

from .service import DataError, edge_id
from .two_key_public import read_checked


CORPORA = ("05", "10", "15")
EXPOSURE = "mid"
# Corpus 15 has three MOVE anchors with different candidate neighbourhoods for this key.
FEATURED_FOCUS = "ANO_00393"


def _claim_indexes(triples, people, values):
    by_value = defaultdict(list)
    by_person = defaultdict(list)
    for head, relation, tail in sorted(triples):
        if head in people and tail in values:
            person, value = head, tail
        elif tail in people and head in values:
            person, value = tail, head
        else:
            continue
        triple = (head, relation, tail)
        by_value[value].append((person, triple))
        by_person[person].append((value, triple))
    return by_value, by_person


def _shared_claims(anchors, by_value, limit, *, diverse=False):
    shared = defaultdict(dict)
    for value in sorted(anchors):
        for person, triple in by_value.get(value, ()):
            shared[person].setdefault(value, triple)
    ordered = sorted(shared, key=lambda key: (-len(shared[key]), key))
    if diverse:
        patterns = {}
        for person in ordered:
            patterns.setdefault(tuple(shared[person]), person)
        ordered = list(dict.fromkeys((*patterns.values(), *ordered)))
    chosen = ordered[:limit]
    return chosen, {triple for person in chosen for triple in shared[person].values()}


def _case_view(focus, own, context, public, nodes, labels):
    triples = set(own) | context | public
    ids = {focus} | {node for head, _, tail in triples for node in (head, tail)}
    roles = {"masked": "masked", "identified": "candidate", "value": "context"}
    edges = [
        {"id": edge_id(triple), "source": head, "target": tail, "relation": relation, "label": relation,
         "misfiled": focus in (head, tail) and labels.get(relation) == "regular",
         "sensitive": labels.get(relation) == "sensitive",
         "side": "public" if triple in public else "release"}
        for triple in sorted(triples) for head, relation, tail in (triple,)
    ]
    flags = sum(edge["misfiled"] for edge in edges)
    return {
        "focus": focus, "targets": [focus],
        "schema_flags": flags, "focus_flags": flags,
        "graph": {
            "nodes": [
                {"id": key, "label": key if nodes[key]["type"] == "public_person" else nodes[key]["label"], "type": nodes[key]["type"],
                 "role": "public" if nodes[key]["type"] == "public_person" else roles[nodes[key]["key_role"]]}
                for key in sorted(ids)
            ],
            "edges": edges,
        },
        "graph_counts": {"shown_nodes": len(ids), "shown_edges": len(edges), "truncated": False},
    }


def over_masking_preview(root, catalog, corpus):
    seed = "4242"
    if corpus not in CORPORA:
        raise DataError("Kịch bản over-masking không hợp lệ.", 422)
    dataset = catalog["datasets"].get(seed, {})
    entries = dataset.get("corpora", {})
    if not {"00", corpus} <= entries.keys():
        raise DataError("Chưa có bản chiếu cho kịch bản đang chọn.", 503)

    before = read_checked(root, f"{seed}/release/00.json", entries["00"]["sha256"])
    after = read_checked(root, f"{seed}/release/{corpus}.json", entries[corpus]["sha256"])
    labels = catalog["labels"]
    nodes = {row["id"]: row for row in after["nodes"]}
    masked = {key for key, row in nodes.items() if row["key_role"] == "masked"}
    named = {key for key, row in nodes.items() if row["key_role"] == "identified"}
    values = {key for key, row in nodes.items() if row["key_role"] == "value"}
    stable = set(map(tuple, before["triples"])) & set(map(tuple, after["triples"]))
    release_index, _ = _claim_indexes((edge for edge in stable if labels.get(edge[1]) == "regular"), named, values)

    public_hash = dataset.get("public_hashes", {}).get(EXPOSURE)
    public = (read_checked(root, f"{seed}/public_web/{EXPOSURE}.json", public_hash)
              if public_hash else {"nodes": [], "triples": []})
    public_people = {node["id"] for node in public["nodes"] if node["type"] == "public_person"}
    public_values = {node["id"] for node in public["nodes"] if node["key_role"] == "value"}
    public_index, public_by_person = _claim_indexes(public["triples"], public_people, public_values)
    nodes = {node["id"]: node for node in public["nodes"]} | nodes
    totals = Counter()
    moved = Counter()
    relationships = set()
    connected = set()
    affected = set()
    after_by_key = defaultdict(list)
    moved_anchors = defaultdict(set)
    for head, relation, tail in after["triples"]:
        classification = labels.get(relation)
        if classification is None:
            continue
        totals[classification] += 1
        relationships.add(relation)
        endpoints = {head, tail}
        connected.update(endpoints)
        masked_endpoints = endpoints & masked
        if classification == "regular" and masked_endpoints:
            moved[relation] += 1
            affected.update(masked_endpoints)
            for key in masked_endpoints:
                moved_anchors[key].add(tail if head == key else head)
        for key in masked_endpoints:
            after_by_key[key].append((head, relation, tail))

    before_by_key = defaultdict(list)
    for head, relation, tail in before["triples"]:
        if relation in labels:
            for key in {head, tail} & affected:
                before_by_key[key].append((head, relation, tail))
    targets = sorted(affected, key=lambda key: (
        key != FEATURED_FOCUS, not any(value in public_index for value in moved_anchors[key]), -len(before_by_key[key]), key,
    ))[:3]
    cases = []
    for key in targets:
        anchors = moved_anchors[key]
        _, context = _shared_claims(anchors, release_index, 4, diverse=True)
        profiles, public_context = _shared_claims(anchors, public_index, 2)
        own_values = {node for head, _, tail in after_by_key[key] for node in (head, tail)}
        for profile in profiles:
            attribute = next((triple for value, triple in public_by_person[profile] if value not in own_values), None)
            if attribute is not None:
                public_context.add(attribute)
        cases.append({
            "focus": key, "before": _case_view(key, before_by_key[key], context, public_context, nodes, labels),
            "after": _case_view(key, after_by_key[key], context, public_context, nodes, labels),
        })

    moved_count = sum(moved.values())
    return {
        "corpus": corpus, "seed": int(seed), "public_exposure": EXPOSURE if public_hash else None,
        "baseline_sha256": entries["00"]["sha256"],
        "featured_focus": FEATURED_FOCUS if FEATURED_FOCUS in targets else None,
        "overview": {
            "nodes": len(connected), "triples": sum(totals.values()), "relationship_types": len(relationships),
            "ordinary_triples": totals["regular"], "sensitive_triples": totals["sensitive"],
            "moved_triples": moved_count, "affected_keys": len(affected),
            "moved_by_relation": dict(sorted(moved.items(), key=lambda row: (-row[1], row[0]))),
        },
        "cases": cases,
    }
