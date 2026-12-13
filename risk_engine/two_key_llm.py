"""Prepare closed-book evidence and verify two-key responses locally."""
from collections import Counter
import json
import random
import time

from company_rag.two_key_dataset import STANDARD, destination_for, private_path, read_dataset
from company_rag.v3_dataset import ROOT
from llm_client import LLMClient
from llm_client.agent import ROUNDS, EvidenceGraph, run, verify
from llm_client.tasks import connected, valid_citations

from .experiment import write_json
from .scoring import METHODS, build_structures, predict_subject
from .two_key_experiment import REPORTS


def _evidence(files, corpus):
    release = json.loads(files[f"release/{corpus}.json"])
    named = sorted(node["id"] for node in release["nodes"] if node["key_role"] == "identified")
    targets = sorted(node["id"] for node in release["nodes"] if node["key_role"] == "masked")
    codes = {key: f"PERS_{index:05d}" for index, key in enumerate(named, 1)}
    triples = [(codes.get(head, head), relation, codes.get(tail, tail)) for head, relation, tail in release["triples"]]
    return EvidenceGraph(triples, targets, codes.values(), paper_derivation=True), targets, codes


def dry_run(seed, variant=STANDARD):
    manifest, files = read_dataset(destination_for(seed, variant))
    graph, targets, _ = _evidence(files, "15")
    summary = run(graph, targets[:3], LLMClient(), purpose="two_key_agent", dry_run=True)
    result = {**summary, "seed": seed, "variant": variant, "corpus": "15", "plan_sha256": manifest["plan_sha256"],
              "derivation_protocol": "numbered_anchors_candidates_selection_and_visible_rival"}
    suffix = str(seed) if variant == STANDARD else f"{seed}_{variant}"
    write_json(REPORTS / f"two_key_llm_dry_run_{suffix}.json", result)
    return result


def verify_local(seed, variant, input_file):
    bundle = json.loads(private_path(input_file).read_bytes())
    _, files = read_dataset(destination_for(seed, variant))
    graph, _, codes = _evidence(files, "15")
    truth = {row["masked_key"]: {codes[row["identified_key"]]}
             for row in json.loads(files["evaluation/identities.json"])}
    return verify(bundle, graph, truth)


# --- Closed-book agent with the local Qwen (AGENTS.md exception of 12/12/2026) ------------------------------------

LOCAL_TRACES = ROOT / "data/private/llm_runs/two_key"
SAMPLE_RULE = "random.Random('two_key_llm|<seed>|<variant>|<corpus>').sample(sorted(masked keys), limit), then sorted"


def sample_targets(targets, limit, seed, variant, corpus):
    """Targets chosen before any model call: a seeded random sample, not chosen by any method's result."""
    if not 0 < limit <= len(targets):
        raise ValueError("Số mục tiêu phải dương và không vượt số mã che.")
    return sorted(random.Random(f"two_key_llm|{seed}|{variant}|{corpus}").sample(sorted(targets), limit))


def _structural(files, corpus, seed, targets, truth_keys):
    """The nine methods on the same release and the same targets, for the comparison table."""
    release = json.loads(files[f"release/{corpus}.json"])
    pool = sorted(node["id"] for node in release["nodes"]
                  if node["type"] == "employee" and node["key_role"] == "identified")
    structures = build_structures({"entities": release["nodes"], "triples": release["triples"],
                                   "candidates": {"employee": pool}})["employee"]
    hits = {method: 0 for method in METHODS}
    per_target = {}
    for target in targets:
        methods, _ = predict_subject(structures, target, "employee", seed, corpus)
        per_target[target] = {method: methods[method]["prediction"] == truth_keys[target] for method in METHODS}
        for method, hit in per_target[target].items():
            hits[method] += hit
    return hits, per_target


def _diagnose(bundle, graph, truth):
    """What happened per target, from the private trace: final decision, why a prediction was rejected, and the
    model's guess even when rejected (diagnostic only, never counted as a hit)."""
    rows = {}
    for item in bundle["records"]:
        target, final = item["target"], item["rounds"][-1] if item["rounds"] else None
        evidence = [tuple(fact) for fact in item["evidence"]]
        visible = {node for head, _, tail in evidence for node in (head, tail)}
        people = visible & graph.candidates
        answer, reason = {}, None
        if final is not None:
            text = final.get("text") if final["status"] == "rejected" else json.dumps(final["answer"])
            try:
                answer = json.loads(text) if text else {}
            except ValueError:
                reason = "unparsable"
        guess = answer.get("candidate") if answer.get("decision") == "predict" else None
        if final is not None and final["status"] == "rejected" and reason is None:
            cites = answer.get("citations")
            if answer.get("decision") != "predict":
                reason = "malformed_" + str(answer.get("decision"))
            elif not valid_citations(cites, len(evidence)):
                reason = "citations_invalid"
            elif not connected(target, guess, [evidence[n - 1] for n in cites]):
                reason = "citations_do_not_connect_target_to_candidate"
            else:
                reason = "derivation_audit"
        rows[target] = {"status": final["status"] if final else item["status"], "decision": answer.get("decision"),
                        "reason": reason, "rounds": len(item["rounds"]),
                        "guess_correct": guess is not None and guess in truth[target],
                        "truth_in_evidence": bool(truth[target] & visible),
                        "chance": (1 / len(people)) if truth[target] & people else 0.0,
                        "seconds": sum(row.get("latency_ms", 0) for row in item["rounds"]) / 1000,
                        "cached_rounds": sum(bool(row.get("cached")) for row in item["rounds"])}
    return rows


def run_local(seed, variant, corpus="15", limit=40, progress=None):
    """Closed-book identification by the local Qwen on a seeded sample of masked keys; trace private, report aggregate."""
    started = time.perf_counter()
    manifest, files = read_dataset(destination_for(seed, variant))
    graph, targets, codes = _evidence(files, corpus)
    chosen = sample_targets(targets, limit, seed, variant, corpus)
    client = LLMClient("qwen_local", max_calls=limit * ROUNDS)
    if not client.can_call:
        raise ValueError("Model local chưa bật: chạy `python -m local_llm serve` và đặt LLM_LIVE=1 cho lệnh này.")
    bundle = run(graph, chosen, client, purpose="two_key_agent", progress=progress, constrained=True)
    bundle.update(seed=seed, variant=variant, corpus=corpus, model_sha256=client.model_sha256,
                  plan_sha256=manifest["plan_sha256"], sample_rule=SAMPLE_RULE,
                  seconds_total=round(time.perf_counter() - started, 1))
    write_json(_trace_path(seed, variant, corpus, limit), bundle)
    return local_report(seed, variant, corpus, limit)


def _trace_path(seed, variant, corpus, limit):
    suffix = str(seed) if variant == STANDARD else f"{seed}_{variant}"
    return LOCAL_TRACES / f"{suffix}-{corpus}-{limit}-qwen_local.json"


def local_report(seed, variant, corpus="15", limit=40):
    """Verify the saved trace and write the aggregate report. Re-running it reads the trace only (no model call)."""
    trace = _trace_path(seed, variant, corpus, limit)
    bundle = json.loads(trace.read_bytes())
    manifest, files = read_dataset(destination_for(seed, variant))
    graph, _, codes = _evidence(files, corpus)
    if (bundle.get("seed"), bundle.get("variant"), bundle.get("corpus")) != (seed, variant, corpus):
        raise ValueError("Bản ghi tác nhân không khớp seed, biến thể hoặc corpus.")
    chosen = [item["target"] for item in bundle["records"]]
    if chosen != sample_targets(sorted(graph.subjects), limit, seed, variant, corpus):
        raise ValueError("Danh sách mục tiêu trong bản ghi khác mẫu đã đăng ký.")
    identities = json.loads(files["evaluation/identities.json"])
    truth = {row["masked_key"]: {codes[row["identified_key"]]} for row in identities}
    verified = verify(bundle, graph, truth)
    diagnosis = _diagnose(bundle, graph, truth)
    truth_keys = {row["masked_key"]: row["identified_key"] for row in identities}
    structural, per_target = _structural(files, corpus, seed, chosen, truth_keys)
    rows = diagnosis.values()
    seconds = [row["seconds"] for row in rows if not row["cached_rounds"]]
    guessed = [target for target in chosen if diagnosis[target]["guess_correct"]]
    report = {
        "status": bundle["status"], "seed": seed, "variant": variant, "corpus": corpus,
        "provider": bundle["provider"], "model": bundle["model"], "model_sha256": bundle.get("model_sha256"),
        "protocol": bundle["protocol"], "paper_derivation": True, "sample_rule": SAMPLE_RULE, "subjects": len(chosen),
        "requests": bundle["requests"], "plan_sha256": manifest["plan_sha256"], "graph_sha256": graph.digest,
        "verified": verified,
        "diagnostics": {
            "final_status": dict(sorted(Counter(row["status"] for row in rows).items())),
            "final_decision": dict(sorted(Counter(str(row["decision"]) for row in rows).items())),
            "rejection_reason": dict(sorted(Counter(row["reason"] for row in rows if row["reason"]).items())),
            "guess_correct_even_if_rejected": len(guessed),
            "guess_correct_also_ppr": sum(per_target[target]["ppr_pagerank"] for target in guessed),
            "expected_hits_uniform_guess_among_visible_people": round(sum(row["chance"] for row in rows), 2),
            "truth_in_final_evidence": sum(row["truth_in_evidence"] for row in rows),
            "seconds_per_target_uncached": ({"mean": round(sum(seconds) / len(seconds), 2), "max": round(max(seconds), 2),
                                             "n": len(seconds)} if seconds else None),
            "rounds": sum(row["rounds"] for row in rows),
            "cached_rounds": sum(row["cached_rounds"] for row in rows),
        },
        "structural_same_targets": structural,
        "seconds_total": bundle.get("seconds_total"),
        "trace": str(trace.relative_to(ROOT)).replace("\\", "/"),
        "note": ("Thí nghiệm riêng theo ngoại lệ AGENTS.md ngày 12/12/2026. Không đổi cổng phát hành hay 9 phương pháp. "
                 "Đoán trúng mà bị loại chỉ để chẩn đoán, không tính là nối đúng. Score và margin không phải xác suất."),
    }
    suffix = str(seed) if variant == STANDARD else f"{seed}_{variant}"
    write_json(REPORTS / f"two_key_llm_qwen_local_{suffix}.json", report)
    return report
