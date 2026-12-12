"""Admin view of the shared public KG (trusted zone): totals and a bounded subgraph around one node.

What it returns is the public KG itself, not the link to the company: node counts by type, edge counts by relation,
profiles and facts by public channel, and a subgraph for drawing. It never returns the public-identity table
(`PUB_` → employee), source ids, or the merged profile table. Public profiles are shown by their `PUB_` id only,
never by the name on the profile.
"""
from __future__ import annotations

from collections import Counter, defaultdict, deque

from .deal import ATTACK_EXPOSURES
from .gateway_audit import _admin_side

PERSON = "public_person"
MAX_NODES = 300
CHANNELS = {"professional": "Hồ sơ nghề nghiệp", "company_team": "Trang đội ngũ công ty", "press": "Báo chí",
            "technical": "Kênh kỹ thuật", "social": "Mạng xã hội"}


def _label(node: dict) -> str:
    return node["id"] if node["type"] == PERSON else node.get("label") or node["id"]


def public_kg_view(seed: int, exposure: str, focus: str | None = None, limit: int = 150) -> dict:
    if exposure not in ATTACK_EXPOSURES:
        raise ValueError("Mức KG công khai phải là low, mid hoặc high.")
    if not 10 <= limit <= MAX_NODES:
        raise ValueError(f"Số node của đồ thị con phải từ 10 đến {MAX_NODES}.")
    side = _admin_side(seed)
    public = side[f"public_web/{exposure}.json"]
    nodes = {node["id"]: node for node in public["nodes"]}
    neighbors = defaultdict(set)
    for head, _, tail in public["triples"]:
        neighbors[head].add(tail)
        neighbors[tail].add(head)
    degree = {key: len(neighbors[key]) for key in nodes}
    allowed = ATTACK_EXPOSURES[:ATTACK_EXPOSURES.index(exposure) + 1]
    channel = {row["profile_id"]: row["channel"] for row in side["public_web/entity_aliases.json"]
               if row["alias_type"] == "profile_name" and row["first_exposure"] in allowed and row["profile_id"] in nodes}
    profiles = [key for key, node in nodes.items() if node["type"] == PERSON]
    facts_by_channel = Counter(channel.get(head, "unknown") for head, _, _ in public["triples"]
                               if nodes.get(head, {}).get("type") == PERSON)
    values = sorted((key for key, node in nodes.items() if node["type"] != PERSON),
                    key=lambda key: (-degree[key], key))
    if focus is None:
        focus = values[0] if values else None
    if focus not in nodes:
        raise KeyError(focus)

    # Two rings around the focus. Ring 1 (its most connected neighbours) takes at most a third of `limit`, so a hub
    # with hundreds of profiles does not fill the drawing as a star; the rest goes to ring 2, the other nodes those
    # neighbours link to (for a value: the other values its profiles share), most shared first.
    by_degree = lambda key: (-degree[key], key)
    ring1 = sorted(neighbors[focus], key=by_degree)[:max(1, (limit - 1) // 3)]
    kept = [focus, *ring1]
    seen = set(kept)
    shared = Counter(other for node in ring1 for other in neighbors[node] if other not in seen)
    for other, _ in sorted(shared.items(), key=lambda item: (-item[1], -degree[item[0]], item[0])):
        if len(kept) >= limit:
            break
        kept.append(other)
        seen.add(other)
    inside = set(kept)
    edges = sorted({(head, relation, tail) for head, relation, tail in public["triples"] if head in inside and tail in inside})
    return {
        "seed": seed, "exposure": exposure,
        "totals": {
            "nodes": len(nodes), "edges": len(public["triples"]), "profiles": len(profiles),
            "nodes_by_type": dict(Counter(node["type"] for node in nodes.values()).most_common()),
            "edges_by_relation": dict(Counter(relation for _, relation, _ in public["triples"]).most_common()),
            "profiles_by_channel": {CHANNELS.get(key, key): count for key, count in
                                    Counter(channel.get(key, "unknown") for key in profiles).most_common()},
            "facts_by_channel": {CHANNELS.get(key, key): count for key, count in facts_by_channel.most_common()},
            "by_exposure": {level: sum(1 for node in side[f"public_web/{level}.json"]["nodes"] if node["type"] == PERSON)
                            for level in ATTACK_EXPOSURES},
        },
        "suggestions": [{"id": key, "label": _label(nodes[key]), "type": nodes[key]["type"], "degree": degree[key]}
                        for key in values[:20]],
        "subgraph": {
            "focus": focus, "limit": limit, "truncated": len(kept) < len(_component(focus, neighbors, len(kept) + 1)),
            "nodes": [{"id": key, "label": _label(nodes[key]), "type": nodes[key]["type"], "degree": degree[key]}
                      for key in kept],
            "edges": [{"source": head, "relation": relation, "target": tail} for head, relation, tail in edges],
        },
    }


def _component(start: str, neighbors: dict, cap: int) -> set:
    """Up to `cap` nodes reachable from `start` (to tell whether the subgraph was cut)."""
    seen, queue = {start}, deque([start])
    while queue and len(seen) < cap:
        for neighbor in neighbors[queue.popleft()]:
            if neighbor not in seen:
                seen.add(neighbor)
                queue.append(neighbor)
    return seen
