"""Render the Vietnamese comparisons and technical release reviews in HTML and PDF."""
from hashlib import sha256
from html import escape
import json

from company_rag.two_key_dataset import PLAN

from .reporting import _percentage, _table, write_pdf
from .two_key_experiment import METHODS, REPORTS, UPPER_BOUND
from .two_key_mitigation import CORPORA, GRAPH_SOLUTIONS, LABELS, SCOPES, SOLUTIONS
from .utility import QUERY_LABELS


REPRESENTATIVES = ("resource_allocation", "ppr_pagerank")
METHOD_LABELS = dict(zip(METHODS, ("CN", "Jaccard", "AA", "RA", "WA", "PPR", "Ngẫu nhiên", "Ngẫu nhiên 2 bước",
                                  "Khớp quan hệ")))


def _difference(left, right, percentage=False):
    if percentage:
        left, right = _percentage(left), _percentage(right)
    return f"{left} → {right}"


def _scores(before, after, methods):
    for key in methods:
        left, right = before["methods"][key], after["methods"][key]
        yield _difference(left["rho"], right["rho"], percentage=True)
        yield _difference(left["sensitive_facts_disclosed"], right["sensitive_facts_disclosed"])


def _scenario(case, exposure):
    comparison = case["scopes"][exposure]
    before = comparison["before"]
    proposals = case["proposals"]
    rows, full = [], []
    for code in SOLUTIONS:
        after = proposals[code]["after"][exposure]
        utility = before["utility"], after["utility"]
        rows.append((f"{code} · {LABELS[code]}", _difference(before["violations"], after["violations"]),
                     *_scores(before, after, REPRESENTATIVES),
                     *(_difference(utility[0][key], utility[1][key], percentage=True)
                       for key in ("retained_ordinary_fraction", "median_relative_error"))))
        for method in METHODS:
            full.append((code, METHOD_LABELS[method], *_scores(before, after, (method,))))
    qualifying = comparison["greedy"]["selected"]
    ranked = ", ".join(row["solution"] for row in comparison["ranking"])
    selected = ", ".join(row["solution"] for row in qualifying) or "không có"
    title = "Chỉ bản phát hành" if exposure == "none" else f"e = high · {UPPER_BOUND}"
    return (f'<h3>{escape(title)}</h3>' + _table(("Giải pháp", "Vi phạm", "ρ RA", "Lộ RA", "ρ PPR", "Lộ PPR",
                                                  "Giữ fact", "Sai số"), rows)
            + f'<p class="rank">Xếp hạng theo giảm vi phạm trên hao hụt utility · {escape(ranked)}. '
              f'Chuỗi tham lam · {escape(selected)}.</p>'
            + '<details class="full"><summary>Đủ chín phương pháp</summary>'
            + _table(("Giải pháp", "Phương pháp", "ρ trước → sau", "Fact nhạy cảm lộ trước → sau"), full) + '</details>')


def _diagnostics(case):
    proposals = case["proposals"]
    schema = proposals["G"]["detail"]
    sample = proposals["H"]["detail"]
    upper = proposals["J"]["detail"]["recommendations"]
    aggregate = proposals["K"]["detail"]
    first = case["scopes"]["none"]["before"]["utility"]["unanswerable_query_count"]
    last = first - aggregate["queries_with_at_least_one_available_cell"]
    sample_ci = " đến ".join(_percentage(bound) for bound in sample["wilson_95"])
    tables = " ".join(
        f'{escape(QUERY_LABELS[key])} • {value["cells_available_after_suppression"]}/{value["positive_source_cells"]} ô dương; '
        f'sai số tương đối trung bình khi quy ô che về 0 là {_percentage(value["mean_relative_error_if_unavailable_counted_as_zero"])}.'
        for key, value in aggregate["query_utility"].items())
    suggestions = " ".join(f'{escape(item["advice"])} ({item["new_violations_contributed"]} hồ sơ mới).'
                           for item in upper[:2]) or "Chưa có hồ sơ vi phạm mới để phân rã theo kênh."
    return f'''<div class="notes">
<p><b>G</b> · {schema['true_positives']} cờ đúng, {schema['false_positives']} cờ sai, {schema['false_negatives']} lỗi bỏ sót.
<b>H</b> · {sample['moved_in_sample']}/{sample['sample_size']} fact gán nhầm trong mẫu, Wilson 95% {sample_ci}.
<b>I</b> · Cổng chặn bản gốc ở cả hai chế độ.</p>
<p><b>J</b> · Gợi ý theo kênh mô phỏng e = high. {suggestions}</p>
<p><b>K</b> · Bảng riêng che ô dưới {aggregate['minimum_cell_count']}. Gói dữ liệu giảm số truy vấn thiếu từ {first} xuống {last}
theo tiêu chí có ít nhất một ô trả lời được. {tables}</p></div>'''


def _reviews(plan_hash, valid_proposals):
    rows = []
    for path in sorted(REPORTS.glob("two_key_m3_review_*.json")):
        review = json.loads(path.read_bytes())
        identifier = review["proposal_id"]
        if identifier not in valid_proposals or valid_proposals[identifier]["plan_sha256"] != plan_hash:
            continue
        statuses = ", ".join(f"{scope}: {'đạt' if info['gate_passed'] else 'trượt'}"
                             for scope, info in sorted(review["scopes"].items()))
        rows.append((review["seed"], review["corpus"], review["solution"],
                     "Phê duyệt nội bộ" if review["state"] == "approved_and_reaudited" else "Diễn tập Steward", statuses))
    if not rows:
        return '<p>Đề xuất đang chờ Steward duyệt. Bảng trước/sau là kết quả đánh giá trong vùng tin cậy.</p>'
    return _table(("Seed", "Corpus", "Giải pháp", "Bản ghi", "Cổng sau kiểm toán lại"), rows)


def build_report():
    plan_bytes = PLAN.read_bytes()
    plan = json.loads(plan_bytes)
    plan_hash = sha256(plan_bytes).hexdigest()
    seeds = [plan["default_seed"], *plan["sensitivity_seeds"]]
    keys = [str(seed) for seed in seeds] + ["4242_size_2000"]
    datasets = [json.loads((REPORTS / f"two_key_m3_{key}.json").read_bytes()) for key in keys]
    if any(data["plan_sha256"] != plan_hash for data in datasets):
        raise ValueError("Báo cáo giảm thiểu khác kế hoạch đã chốt.")
    pages = []
    exact_a = 0
    proposals = {}
    for dataset, suffix in zip(datasets, keys):
        population = "2.000" if dataset["variant"] == "size_2000" else "600"
        for corpus in CORPORA:
            case = dataset["corpora"][corpus]
            exact_a += case["same_bytes_as_00_after_A"]
            proposals.update({row["proposal_id"]: row for row in case["proposals"].values()})
            tables = "".join(_scenario(case, exposure) for exposure in SCOPES)
            title = f'Seed {dataset["seed"]} · {population} người · corpus {corpus}'
            pages.append(f'''<section class="page"><p class="eyebrow">Mạch · Giải pháp</p><h2>{escape(title)}</h2>
<p class="context">Mỗi ô ghi trước → sau. “Lộ” đếm fact nhạy cảm lộ qua liên kết đúng. “Giữ fact” và “Sai số” đo utility trên KG.</p>
{tables}{_diagnostics(case)}<p class="full">Số liệu JSON · <a href="two_key_m3_{suffix}.json">{suffix}</a></p></section>''')
    gates = plan["policy"]["release_gate"]
    review = _reviews(plan_hash, proposals)
    page_description = f"{len(keys)} bộ dữ liệu · {len(pages)} cặp seed–corpus · {len(pages) * len(SCOPES)} chế độ kiểm toán"
    html = f'''<!doctype html><html lang="vi"><meta charset="utf-8"><title>Mạch · Báo cáo giải pháp giảm thiểu</title>
<style>
@page {{size:A4;margin:15mm 13mm;@bottom-right {{content:"Trang " counter(page);font:9pt Arial;color:#465c6d}}}}
* {{box-sizing:border-box}} body {{margin:0;color:#172b42;font:10.5pt/1.38 Arial,sans-serif;background:white}}
main {{max-width:900px;margin:auto}} h1,h2,h3,p {{margin:0}} h1 {{font-size:24pt;line-height:1.13;margin-bottom:7px}}
h2 {{font-size:17pt;line-height:1.14;margin-bottom:4px}} h3 {{font-size:11pt;margin:11px 0 3px;break-after:avoid}}
.intro {{padding-bottom:11px;border-bottom:3px solid #246477;margin-bottom:14px}} .eyebrow {{font-weight:bold;color:#246477;margin-bottom:5px}}
.context,.rank {{color:#42556a;font-size:9pt}} .summary {{margin:8px 0}} .page {{break-before:page}}
table {{width:100%;border-collapse:collapse;margin:5px 0 7px;font-size:8pt;line-height:1.21}}
td,th {{border:1px solid #cbd8df;padding:4px;text-align:left;vertical-align:top}} td:first-child {{width:23%}}
th {{background:#e9f1f4}} tr {{break-inside:avoid}} thead {{display:table-header-group}} p {{margin:0 0 5px}}
.notes {{margin-top:10px;padding:7px 9px;border-left:3px solid #246477;background:#f3f7f9;font-size:9pt;line-height:1.3}}
.full {{margin:7px 0}} @media print {{.full {{display:none}}}} @media screen {{body {{padding:26px 18px}} .page {{margin-top:42px}}}}
</style><main><header class="intro"><p class="eyebrow">Mạch · Công ty Minh Hòa</p><h1>Báo cáo giải pháp giảm thiểu</h1>
<p class="context">M3 · {page_description}</p></header>
<h2>Kết quả tổng quan</h2>
<p class="summary">A khôi phục từng byte bản 00 ở {exact_a}/{len(pages)} cặp seed–corpus. Xếp hạng ưu tiên giảm vi phạm luật trên mỗi đơn vị hao hụt fact thường.
Chuỗi tham lam chỉ giữ bước giảm vi phạm và bảo toàn các điều kiện utility đang đạt. Mỗi giải pháp được chấm bằng chín phương pháp với cùng tập ứng viên.</p>
<p class="summary">Cổng yêu cầu {gates['max_strict_violations']} vi phạm, {gates['max_schema_flags']} cờ schema, giữ ít nhất {_percentage(gates['minimum_retained_ordinary_fraction'])} fact thường,
sai số trung vị không quá {_percentage(gates['max_median_relative_error'])} và phê duyệt Steward. Cổng ghi hai truy vấn thiếu trên KG cạnh sai số.</p>
<h3>Phê duyệt và kiểm toán lại</h3>{review}
<h3>Phạm vi giải pháp</h3>{_table(("Nhóm", "Giải pháp", "Tác động đo được"), (
    ("Sửa bản phát hành", "A–E", "Đánh giá lại đồ thị đã sửa. E đếm node tên kề trên bản phát hành nguồn."),
    ("Phát hiện", "G–I", "Cờ schema, ước lượng theo mẫu và quyết định cổng trên bản gốc."),
    ("Bổ sung", "J, K", "J là gợi ý ngoài dữ liệu. K bổ sung một bảng riêng, tách khỏi đồ thị."),
))}
<p class="summary">Phép gộp high là {escape(UPPER_BOUND)}. Số đo của G–K trên đồ thị giữ nguyên vì các giải pháp này chỉ thêm phép kiểm tra, quyết định hoặc vật phẩm bên ngoài đồ thị.</p>
<p class="summary">H dùng mẫu phân tầng 60 fact. Với mô hình lấy mẫu gần độc lập, cần tối thiểu 59, 29 và 19 fact để có xác suất phát hiện 95% ở tỷ lệ lỗi 5%, 10% và 15%.</p>
<p class="summary">K đánh giá các ô nguồn dương. Ô bị che được tính như 0 chỉ để đo sai số do thiếu dữ liệu, không ghi 0 vào bảng. Rủi ro suy luận qua bảng riêng nằm ngoài phép chấm đồ thị.</p>
<p class="summary">Bản in hiển thị RA và PPR. Bản HTML có mục mở rộng đủ chín phương pháp cho mỗi giải pháp.</p>
{''.join(pages)}</main></html>'''
    stage = REPORTS / "two_key_m3_report.html"
    stage.write_bytes(html.encode("utf-8"))
    pdf = stage.with_suffix(".pdf")
    write_pdf(stage, pdf)
    return {"html": str(stage), "pdf": str(pdf), "compared_cases": len(pages), "solutions_per_scope": len(SOLUTIONS)}
