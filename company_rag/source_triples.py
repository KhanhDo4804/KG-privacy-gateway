"""Build the source graph before applying either release policy."""
from __future__ import annotations

from .two_key_profile import collaboration_facts, derived_ordinary_facts
from .v3_source import ordinary_facts, sensitive_facts


Triple = tuple[str, str, str]


def build_source_triples(source: dict, *, include_collaboration: bool) -> list[Triple]:
    triples = {tuple(triple) for triple in source["hierarchy_triples"]}
    for employee in source["employees"]:
        triples.update(ordinary_facts(employee))
        triples.update(sensitive_facts(employee))

    derived, _ = derived_ordinary_facts(source)
    triples.update(derived)
    if include_collaboration:
        triples.update(collaboration_facts(source))
    return sorted(triples)
