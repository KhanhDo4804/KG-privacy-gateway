"""Validate the two-key corpora without publishing any person-level data."""
from collections import Counter
from hashlib import sha256
import json

from fb15k_demo.common import DEMO
from risk_engine.two_key_policy import release_gate, release_utility, rule_witnesses

from .two_key_dataset import build_artifacts, build_base, check_reference, dataset_configuration, move_pools, plan_path, read_dataset
from .v3_dataset import SENSITIVE_RELATIONS
from .v3_validation import HIERARCHY_RELATIONS, _graph_sets, _validate_public, _validate_public_aliases, require


def _validate_move(corpus, triples, rows, base):
    original = set(base.triples)
    identities = {row["masked_key"]: row["identified_key"] for row in base.identities}
    moved = {}
    for event in rows:
        require(set(event) == {"corpus", "subject", "before", "after", "inherited"} and event["corpus"] == corpus,
                "W3 · Nhật ký MOVE chứa trường sai hoặc tham chiếu corpus khác.")
        before, after = tuple(event["before"]), tuple(event["after"])
        masked = event["subject"]
        named = identities.get(masked)
        require(before in original and before not in moved and type(event["inherited"]) is bool
                and named is not None and named in (before[0], before[2]) and before[1] in base.ordinary_relations,
                "W3 · Nhật ký chọn trùng cạnh, cạnh nhạy cảm hoặc đối tượng sai.")
        head, relation, tail = before
        expected = (masked if head == named else head, relation, masked if tail == named else tail)
        require(expected == after and after not in original, "W3 · Nhật ký không thay đúng đầu mút của cạnh.")
        moved[before] = (after, masked, event["inherited"])
    for head, relation, tail in moved:
        reverse = (tail, relation, head)
        if reverse in original and reverse != (head, relation, tail):
            require(reverse in moved and moved[reverse][1:] == moved[(head, relation, tail)][1:],
                    "W3 · Cặp đảo chiều bị tách hoặc do hai đối tượng khác nhau chuyển.")
    require(len(triples) == len(original) and triples == (original - moved.keys()) | {row[0] for row in moved.values()},
            "W3 · Tập triple không khớp MOVE hoặc số triple thay đổi.")
    return moved


def validate_dataset(folder, *, reproduce=True):
    manifest, files = read_dataset(folder)
    seed, variant = manifest["seed"], manifest["variant"]
    require(files["plan.json"] == plan_path(variant).read_bytes(), "W4 · Kế hoạch lưu trong bộ dữ liệu chưa khớp kế hoạch đã chốt.")
    data = {name: json.loads(value) for name, value in files.items()}
    plan, corpora = dataset_configuration(data["plan.json"], seed, variant)
    source = data["source.json"]
    require(sorted(corpora) == manifest["corpora"] and manifest["employees"] == plan["source"]["employee_count"]
            == len(source["employees"]), "W2 · Sai số nhân viên hoặc danh sách corpus theo kế hoạch.")
    base = build_base(source, plan, seed)
    require(base.identities == data["evaluation/identities.json"], "W2 · Ánh xạ khóa không đúng nguồn hoặc RNG v3.1.")
    required_nodes = {node["id"]: node for node in base.nodes}
    masked = {row["masked_key"] for row in base.identities}
    named = {row["identified_key"] for row in base.identities}
    require(len(masked) == len(named) == manifest["employees"] and not (named & masked),
            "W2 · Thiếu khóa ANO_ hoặc node tên duy nhất.")
    pools = move_pools(base)
    moved_by_corpus, summaries = {}, {}
    for corpus, options in corpora.items():
        graph = data[f"release/{corpus}.json"]
        allowed = base.ordinary_relations | SENSITIVE_RELATIONS | HIERARCHY_RELATIONS
        nodes, triples = _graph_sets(graph, allowed, f"v3.2 {corpus}")
        require(nodes == required_nodes and all("@" not in field and not field.startswith(tuple(plan["release"]["forbidden_prefixes"]))
                                               for node in nodes.values() for field in (node["id"], node["label"])),
                "W2 · Danh mục node hoặc định danh công bố sai.")
        rows = data[f"evaluation/move_events/{corpus}.json"]
        moved = _validate_move(corpus, triples, rows, base)
        moved_by_corpus[corpus] = moved
        relative_counts = Counter(event["subject"] for event in rows)
        profile = data[f"move_profiles/{corpus}.json"]
        sizes = {key: sum(map(len, units)) for key, units in pools.items()}
        quotas = {key: min(options["fixed_k"], count) if "fixed_k" in options else int(round(count * options["rate"]))
                  for key, count in sizes.items()}
        require(profile["moved_edges"] == len(rows)
                and profile["requested_edges"] == sum(quotas.values())
                and profile["subjects_over_quota"] == sum(relative_counts[key] > quota for key, quota in quotas.items())
                and all(relative_counts[key] <= quota + 1 for key, quota in quotas.items())
                and profile["moved_edges_per_subject"] == {str(count): total for count, total in
                                                            Counter(relative_counts[key] for key in masked).items()}
                and profile["moved_edges_by_relation"] == dict(Counter(row["before"][1] for row in rows)),
                "W3 · Chỉ tiêu hoặc số liệu MOVE không khớp nhật ký.")
        witnesses = rule_witnesses(graph, base.identities, rows)
        require(data[f"evaluation/rule_violations/{corpus}.json"] == witnesses,
                "Bằng chứng luật không khớp đồ thị.")
        if corpus == "00":
            require(not rows and not witnesses and not any(relation in base.ordinary_relations
                        and (head in masked or tail in masked) for head, relation, tail in triples),
                    "W1 · Corpus 00 chứa MOVE, anchor vi phạm hoặc fact thường trên ANO_.")
        utility = release_utility(graph, base, plan)
        summaries[corpus] = {"move": profile, "utility": utility,
                             "gate": release_gate(graph, base, utility, len(witnesses), plan["policy"])}
    for corpus, options in corpora.items():
        rows = moved_by_corpus[corpus]
        inherited = {before: row[:2] for before, row in rows.items() if row[2]}
        previous = moved_by_corpus.get(options.get("inherits"), {})
        require(inherited == {before: row[:2] for before, row in previous.items()},
                "W3 · Corpus lồng nhau không giữ nguyên mọi cạnh MOVE của corpus cha.")

    _, public_nodes, public_ids = _validate_public(data, source, set())
    _validate_public_aliases(data, public_nodes, public_ids)
    check_reference(plan, seed, variant, files)
    for corpus, digest in plan["reference_inputs"]["fb15k_summary_sha256"].items():
        path = DEMO / "corpora" / corpus / "summary.json"
        require(sha256(path.read_bytes()).hexdigest() == digest, "W5 · Hash FB15k thay đổi.")
    if reproduce:
        expected_manifest, expected_files = build_artifacts(seed, variant, files["plan.json"], files["geography.json"])
        require(manifest == expected_manifest and files == expected_files,
                "W4 · Sinh lại không cho cùng byte hoặc manifest.")
    checks = dict.fromkeys(("W1", "W2", "W3", "W4", "W5", "W6"), "passed")
    if not reproduce:
        checks["W4"] = "manifest_verified"
    return {"seed": seed, "variant": variant, "checks": checks, "employees": manifest["employees"],
            "plan_sha256": manifest["plan_sha256"],
            "data_profile": {"seed": seed, "variant": variant, "employees": manifest["employees"],
                             "plan_sha256": manifest["plan_sha256"], "graph_density": base.density,
                             "corpora": summaries}}
