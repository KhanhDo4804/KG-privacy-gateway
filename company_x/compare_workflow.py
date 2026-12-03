"""Run a fixed paired baseline/workflow study, preserving every saved release.

Usage: python -m company_x.compare_workflow
The report includes all nine methods, all six corpora, and all five seeds.
No LLM service is called. Truth-dependent diagnostics are aggregated offline.
"""
from __future__ import annotations

from collections import Counter, defaultdict
import copy
import json
from pathlib import Path
import statistics

from .generator import ROOT, DEFAULT_CONFIG, DEFAULT_OUTPUT, generate_source, load_config, verify_source
from .graph import DEFAULT_DEMO, build_graph, verify_graph, _sha, _json, _require
from .corpora import CORPUS_IDS, prepare_corpora, read_public_corpus
from .attacks import run_attacks
from .validation import SOURCE_TABLES
from fb15k_demo.baselines import METHODS, STRUCTURAL

SEEDS = (4242, 4243, 4244, 4245, 4246)
V2_CONFIG = ROOT / "company_x/schema_workflow_v2.json"
STUDY_PRIVATE = ROOT / "data/private/company_x_workflow_study"
STUDY_DEMO = ROOT / "data/demo/company_x_workflow_study"
REPORT_JSON = ROOT / "reports/company_x_workflow_comparison.json"
REPORT_MD = ROOT / "docs/company_x_workflow_results.md"


def read_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def write_once(path: Path, raw: bytes) -> None:
    if path.exists():
        _require(path.read_bytes() == raw, f"Existing study artifact differs: {path}")
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("xb") as stream:
        stream.write(raw)


def inventory(root: Path) -> dict:
    return {path.relative_to(root).as_posix(): _sha(path.read_bytes())
            for path in sorted(root.rglob("*")) if path.is_file()}


def diagnostics(source: Path, demo: Path, rate: str) -> dict:
    public = read_public_corpus(demo, rate)
    neighbors = defaultdict(set)
    for head, _, tail in public["triples"]:
        neighbors[head].add(tail)
        neighbors[tail].add(head)
    private_rows = [json.loads(line) for line in
                    (source / f"baseline_cache/{rate}.jsonl").read_text(encoding="utf-8").splitlines()]
    result = {}
    for kind in ("employee", "contract"):
        rows = [row for row in private_rows if row["subject_type"] == kind]
        shared = [len(neighbors[row["target"]] & neighbors[row["truth"]]) for row in rows]
        methods = {}
        for method in (*STRUCTURAL, "relation_path"):
            all_zero = positive_tie = correct = wrong = 0
            for row in rows:
                entry = row["methods"][method]
                if entry["ranking"][0]["score"] <= 0:
                    all_zero += 1
                elif entry["prediction"] is None:
                    positive_tie += 1
                elif entry["evaluation"]["hit"]:
                    correct += 1
                else:
                    wrong += 1
            _require(all_zero + positive_tie + correct + wrong == len(rows), "Diagnostic count mismatch")
            methods[method] = {"all_zero": all_zero, "positive_tie": positive_tie,
                               "correct": correct, "wrong": wrong}
        result[kind] = {
            "subjects": len(rows), "true_pairs_with_common_neighbor": sum(value > 0 for value in shared),
            "common_neighbor_histogram": dict(sorted(Counter(shared).items())),
            "mean_masked_degree": statistics.mean(len(neighbors[row["target"]]) for row in rows),
            "mean_identified_degree": statistics.mean(len(neighbors[row["truth"]]) for row in rows),
            "decisions": methods,
        }
    return result


def run_release(profile: str, seed: int) -> tuple[dict, Path]:
    if profile == "baseline" and seed == 4242:
        source, demo = DEFAULT_OUTPUT, DEFAULT_DEMO
    elif profile == "workflow_v2" and seed == 4242:
        source = ROOT / "data/private/company_x_workflow_v2"
        demo = ROOT / "data/demo/company_x_workflow_v2"
    else:
        source = STUDY_PRIVATE / f"{profile}_{seed}"
        demo = STUDY_DEMO / f"{profile}_{seed}"
    config = copy.deepcopy(load_config(DEFAULT_CONFIG if profile == "baseline" else V2_CONFIG))
    config["seed"] = seed
    config_path = STUDY_PRIVATE / f"configs/{profile}_{seed}.json"
    write_once(config_path, _json(config))
    if (source / "manifest.json").exists():
        verify_source(source)
        _require(read_json(source / "source_config.json") == config, "Study config differs from saved source")
    else:
        generate_source(config_path, source)
    if not (demo / "manifest.json").exists():
        build_graph(source, demo)
    if not (demo / "move_manifest.json").exists():
        prepare_corpora(source, demo)
    if not (demo / "attacks_manifest.json").exists():
        run_attacks(source, demo)
    checked = verify_graph(source, demo)
    _require(checked["status"] == "passed", "Saved release validation failed")
    summary = {"profile": profile, "seed": seed,
               "source": source.relative_to(ROOT).as_posix(), "demo": demo.relative_to(ROOT).as_posix(),
               "source_manifest_sha256": _sha((source / "manifest.json").read_bytes()),
               "attacks_manifest_sha256": _sha((demo / "attacks_manifest.json").read_bytes()),
               "graph": read_json(demo / "corpora/00/summary.json"),
               "source_validation": read_json(source / "validation_report.json"),
               "verification": "passed", "corpora": {}}
    move = read_json(demo / "move_manifest.json")
    for rate in CORPUS_IDS:
        summary["corpora"][rate] = {
            "move": move["corpora"][rate],
            "metrics": read_json(demo / f"corpora/{rate}/attacks_summary.json")["by_subject_type"],
            "diagnostics": diagnostics(source, demo, rate),
        }
    return summary, source


def aggregate(runs: list[dict]) -> dict:
    result = {}
    for profile in ("baseline", "workflow_v2"):
        selected = [run for run in runs if run["profile"] == profile]
        result[profile] = {}
        for rate in CORPUS_IDS:
            result[profile][rate] = {}
            for kind in ("employee", "contract"):
                methods = {}
                for method in METHODS:
                    values = [run["corpora"][rate]["metrics"][kind]["methods"][method] for run in selected]
                    methods[method] = {}
                    for metric in ("hits", "rho", "coverage", "precision", "mrr"):
                        observed = [value[metric] for value in values if value[metric] is not None]
                        methods[method][metric] = {
                            "n_defined": len(observed),
                            "mean": statistics.mean(observed) if observed else None,
                            "sample_sd": statistics.stdev(observed) if len(observed) > 1 else None,
                            "min": min(observed) if observed else None, "max": max(observed) if observed else None,
                        }
                result[profile][rate][kind] = methods
    return result


def markdown(report: dict) -> str:
    lines = ["# So sánh Company X: thêm ngữ cảnh hoạt động", "",
             "Thí nghiệm ghép cặp cùng 200 nhân viên, 100 hợp đồng, seed 4242–4246. "
             "11 bảng nguồn ban đầu và khóa định danh giữ nguyên trong từng cặp. "
             "Bổ sung 180 ticket, 90 email, 30 cuộc họp ở dạng bảng ngữ cảnh; chưa sinh văn bản/annotation.", "",
             "Ticket/email chọn dự án theo trọng số số thành viên. Người tham gia chỉ thuộc dự án đó. "
             "Reporter và assignee được chọn độc lập; reviewer khác assignee. Email không tự gửi cho chính mình. "
             "Cuộc họp chia đều theo dự án, 2–6 người; chủ trì cũng tham dự. "
             "Các giả định này được chốt trước khi chấm điểm, chưa được hiệu chỉnh từ dữ liệu doanh nghiệp thực.", "",
             "Giữ nguyên 6 attack cấu trúc, 3 control, quy tắc abstain và cách tính MOVE. "
             "Tỷ lệ MOVE như nhau nhưng bản mới có nhiều cạnh đủ điều kiện hơn nên số cạnh lỗi cũng tăng. "
             "Đây không phải phép so sánh giữ nguyên ngân sách lỗi hay tái lập FB15k.", "",
             "## RA — tỷ lệ nối đúng khóa nhân viên", "",
             "| Corpus | Cũ, seed 4242 | Mới, seed 4242 | Cũ, trung bình 5 seed | Mới, trung bình 5 seed (min–max) |",
             "|---|---:|---:|---:|---:|"]
    main = {run["profile"]: run for run in report["runs"] if run["seed"] == 4242}
    for rate in CORPUS_IDS:
        old = main["baseline"]["corpora"][rate]["metrics"]["employee"]["methods"]["resource_allocation"]
        new = main["workflow_v2"]["corpora"][rate]["metrics"]["employee"]["methods"]["resource_allocation"]
        a = report["aggregate"]["baseline"][rate]["employee"]["resource_allocation"]["rho"]
        b = report["aggregate"]["workflow_v2"][rate]["employee"]["resource_allocation"]["rho"]
        lines.append(f"| {rate} | {old['hits']}/200 ({old['rho']:.2%}) | {new['hits']}/200 ({new['rho']:.2%}) | "
                     f"{a['mean']:.2%} | {b['mean']:.2%} ({b['min']:.2%}–{b['max']:.2%}) |")
    lines += ["", "## Toàn bộ phương pháp, corpus 15%, seed 4242", "",
              "| Phương pháp | Hits cũ | Hits mới | Coverage mới | Precision mới |",
              "|---|---:|---:|---:|---:|"]
    for method in METHODS:
        old = main["baseline"]["corpora"]["15"]["metrics"]["employee"]["methods"][method]
        new = main["workflow_v2"]["corpora"]["15"]["metrics"]["employee"]["methods"][method]
        precision = f"{new['precision']:.2%}" if new["precision"] is not None else "—"
        lines.append(f"| {method} | {old['hits']} | {new['hits']} | {new['coverage']:.2%} | {precision} |")
    old_diag = main["baseline"]["corpora"]["15"]["diagnostics"]["employee"]
    new_diag = main["workflow_v2"]["corpora"]["15"]["diagnostics"]["employee"]
    ra_decisions = new_diag["decisions"]["resource_allocation"]
    lines += ["", "## Kết quả cho biết điều gì?", "",
              "Trung bình 5 seed ở mức lỗi 15%:", "",
              "| Phương pháp | ρ cũ | ρ mới |",
              "|---|---:|---:|"]
    for method in ("resource_allocation", "jaccard", "ppr_pagerank", "random_global", "random_2hop"):
        a, b = (report["aggregate"][profile]["15"]["employee"][method]["rho"]["mean"]
                for profile in ("baseline", "workflow_v2"))
        lines.append(f"| {method} | {a:.2%} | {b:.2%} |")
    lines += ["",
              f"Với seed 4242, số cặp thật có hàng xóm chung tăng từ "
              f"{old_diag['true_pairs_with_common_neighbor']} lên {new_diag['true_pairs_with_common_neighbor']}/200. "
              f"Nhưng RA vẫn có {ra_decisions['positive_tie']} ca hòa điểm dương, "
              f"{ra_decisions['all_zero']} ca toàn điểm 0, {ra_decisions['wrong']} dự đoán sai và "
              f"{ra_decisions['correct']} dự đoán đúng. Người cùng dự án/hoạt động thường cùng khớp một anchor; "
              "có thêm hàng xóm chung chưa đủ để chọn duy nhất đúng người.", "",
              "PPR khai thác đường đi dài hơn nên cải thiện trong thử nghiệm này, nhưng precision còn thấp. "
              "Random 2-hop cũng tăng; chưa thể xem mức tăng là bằng chứng thuật toán hoạt động tốt trên nhân viên thực tế. "
              "Đây là bản dữ liệu có thêm ngữ cảnh để demo, chưa phải cách khắc phục hoàn toàn điểm RA thấp. "
              "Không tiếp tục sửa bộ sinh theo mục tiêu đạt điểm gần FB15k."]
    lines += ["", "## Giới hạn và cách đọc", "",
              "- ρ = hits/200; precision = hits/số dự đoán; coverage = số dự đoán/200. Điểm cao không tự chứng minh dữ liệu thực tế hơn.",
              "- Chỉ thêm ngữ cảnh nhân viên; không giải quyết riêng sự thiếu bằng chứng của hợp đồng. JSON báo cáo cả hai loại subject.",
              "- 5 seed là kiểm tra độ ổn định trong cùng mô hình giả lập, không phải khoảng tin cậy ngoài đời; không chọn seed tốt nhất.",
              "- `systematic_project` chuyển toàn bộ quan hệ thành viên dự án, không phải corpus lỗi ngẫu nhiên 15%.",
              "- LLM vẫn pending. Không gọi API, chưa có derivation LLM mới.",
              "- Bản cũ được kiểm tra checksum trước/sau; không đổi dữ liệu hay scoring của FB15k.", "",
              "Kết quả đầy đủ, gồm mọi seed/corpus/phương pháp, số cạnh MOVE, hàng xóm chung của cặp thật, "
              "all-zero/tie và hash nguồn: [JSON](../reports/company_x_workflow_comparison.json).", "",
              "Bản demo seed 4242: `data/demo/company_x_workflow_v2/`. "
              "Chạy lại: `python -m company_x.compare_workflow`.", ""]
    return "\n".join(lines)


def main() -> None:
    original = {"source": inventory(DEFAULT_OUTPUT), "demo": inventory(DEFAULT_DEMO)}
    plan = {"seeds": list(SEEDS), "profiles": ["baseline", "workflow_v2"], "corpora": list(CORPUS_IDS),
            "methods": list(METHODS), "employees": 200, "contracts": 100,
            "workflow_config_sha256": _sha(V2_CONFIG.read_bytes()),
            "workflow_code_sha256": _sha(Path(__file__).with_name("workflow.py").read_bytes()),
            "original_release_inventory": original}
    write_once(STUDY_PRIVATE / "plan.json", _json(plan))
    runs = []
    for seed in SEEDS:
        sources = {}
        for profile in plan["profiles"]:
            print(f"Starting {profile}, seed={seed}", flush=True)
            run, source = run_release(profile, seed)
            runs.append(run)
            sources[profile] = source
            print(f"Verified {profile}, seed={seed}", flush=True)
        for name in SOURCE_TABLES:
            a, b = (sources[profile] / f"source/{name}.jsonl" for profile in plan["profiles"])
            _require(a.read_bytes() == b.read_bytes(), f"Paired original table changed: {name}, seed={seed}")
        a, b = (sources[profile] / "evaluation/answer_keys.jsonl" for profile in plan["profiles"])
        _require(a.read_bytes() == b.read_bytes(), f"Paired aliases changed: seed={seed}")
        old_aliases, new_aliases = ([json.loads(line) for line in
                                   (sources[profile] / "vault/release_aliases.jsonl")
                                   .read_text(encoding="utf-8").splitlines()]
                                  for profile in plan["profiles"])
        _require(old_aliases == [row for row in new_aliases if row["entity_type"] != "activity"],
                 f"Paired source aliases changed: seed={seed}")
    _require(original == {"source": inventory(DEFAULT_OUTPUT), "demo": inventory(DEFAULT_DEMO)},
             "Original release was modified")
    report = {"study": "company_x_workflow_v2", "seeds": list(SEEDS), "original_release_unchanged": True,
              "paired_original_tables_and_answer_keys_equal": True, "llm_agent": "pending",
              "runs": runs, "aggregate": aggregate(runs)}
    write_once(REPORT_JSON, _json(report))
    write_once(REPORT_MD, markdown(report).encode("utf-8"))
    print(f"Comparison saved to {REPORT_JSON.relative_to(ROOT)}", flush=True)


if __name__ == "__main__":
    main()
