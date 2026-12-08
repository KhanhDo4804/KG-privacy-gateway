"""Create the same Vietnamese risk assessment report in HTML and PDF."""
from datetime import datetime, timedelta, timezone
from html import escape
import os
from pathlib import Path
from shutil import which
import subprocess
from tempfile import TemporaryDirectory

from audit_demo.service import relation_label as _base_label


V3_RELATION_LABELS = {
    "belongs_to_department": "Phòng ban", "member_of_team": "Nhóm", "works_at_branch": "Chi nhánh",
    "has_job_title": "Chức danh", "has_level": "Cấp bậc", "joined_year": "Năm vào làm", "age_band": "Nhóm tuổi",
    "works_on_project": "Dự án", "has_skill": "Kỹ năng", "reports_to": "Quản lý", "hometown": "Quê quán",
    "born_in": "Nơi sinh", "graduated_from": "Trường", "has_medical_condition": "Nhóm bệnh",
    "receives_treatment": "Điều trị", "has_disability_status": "Tình trạng khuyết tật", "salary_band": "Nhóm lương",
    "project_for_client": "Dự án của khách hàng",
}


def relation_label(relation):
    return V3_RELATION_LABELS.get(relation) or _base_label(relation)


def _percentage(value):
    return "—" if value is None else (f"{100 * value:.2f}%").replace(".", ",")


def _time(value):
    instant = value if isinstance(value, datetime) else datetime.fromisoformat(value)
    return instant.astimezone(timezone(timedelta(hours=7))).strftime("%d/%m/%Y %H:%M:%S")


def _table(headers, rows):
    head = "".join(f"<th>{escape(str(value))}</th>" for value in headers)
    body = "".join("<tr>" + "".join(f"<td>{escape(str(value))}</td>" for value in row) + "</tr>" for row in rows)
    return f"<table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table>"


def _intervention_label(row):
    if row["id"] == "shared-projects":
        return "Tách khóa dự án và khách hàng"
    if row["id"] == "rare-anchors":
        return "Lược bỏ anchor hiếm"
    verbs = {"suppress": "Bỏ", "generalize": "Tổng quát hóa", "relabel": "Sửa nhãn"}
    return f'{verbs[row["strategy"]]} · {relation_label(row["relation"])}'


def _source_section(analysis, selected):
    if not analysis:
        return ""
    paths = analysis["paths"]
    channels = {"company_team": "Trang đội ngũ", "professional": "Hồ sơ nghề nghiệp", "social": "Hồ sơ xã hội",
                "press": "Bài viết dự án", "technical": "Hồ sơ kỹ thuật"}
    breakdown = [
        (name, row.get("label") or channels.get(row["key"]) or relation_label(row["key"]),
         row.get("degree") if row.get("degree") is not None else "—",
         row["subjects"], _percentage(row["fraction"]))
        for name, key in (("Thuộc tính", "attributes"), ("Anchor", "anchors"), ("Kênh", "channels"))
        for row in paths[key][:5]
    ]
    ablation = [(_intervention_label(row), row["delta"]["informative"], _percentage(row["delta"]["rho"]["resource_allocation"]),
                 _percentage(row["delta"]["retained"]), _percentage(row["delta"]["query_error"]))
                for row in analysis["ablation"]]
    ranked = [(_intervention_label(row), -row["delta"]["informative"], _percentage(max(0, -row["delta"]["retained"])),
               "Đã chọn" if row["id"] in selected else "Có thể xem xét") for row in analysis["proposals"]]
    guidance = "".join(f'<li>{escape(row["text"])} ({row["subjects"]} hồ sơ)</li>' for row in analysis["governance"])
    tables = [_table(("Nhóm", "Nguồn", "Bậc", "Hồ sơ", "Tỷ lệ"), breakdown)]
    if ablation:
        tables.append("<h3>Thay đổi từng thuộc tính (ablation)</h3>" + _table(
            ("Can thiệp", "Δ vi phạm informative", "Δ ρ · RA (đ.%)", "Δ fact giữ nguyên (đ.%)", "Δ sai số (đ.%)"), ablation))
    if ranked:
        tables.append("<h3>Đề xuất theo hiệu quả giảm rủi ro trên hao hụt utility</h3>" + _table(
            ("Đề xuất", "Giảm vi phạm", "Hao hụt fact thường", "Lựa chọn"), ranked))
    summary = (f'<p>{paths["strict"]} trên {paths["subjects"]} hồ sơ có đường vi phạm ở k = 2. '
               'Mỗi hồ sơ được tính cho mọi nguồn liên quan. Bảng liệt kê tối đa năm nguồn mỗi nhóm.</p>')
    if guidance:
        guidance = "<h3>Gợi ý quản trị theo kênh mô phỏng</h3><ul>" + guidance + "</ul>"
    return '<section class="details"><h2>Nguồn rủi ro và đề xuất</h2>' + summary + "".join(tables) + guidance + "</section>"


def report_html(state, events):
    config, approval, proposed = state["configuration"], state["approval"], state["proposal"]
    assessment = state["reaudit"]
    before, after = state["audit"]["metrics"], assessment["metrics"]
    gate = assessment["gate"]
    metrics = [
        ("Vi phạm strict", before["violations"]["strict"]["count"], after["violations"]["strict"]["count"]),
        ("Vi phạm informative", before["violations"]["informative"]["count"], after["violations"]["informative"]["count"]),
        ("Hồ sơ có dự đoán RA", before["methods"]["resource_allocation"]["answered"], after["methods"]["resource_allocation"]["answered"]),
        ("Tái định danh xác nhận ρ · RA", _percentage(before["methods"]["resource_allocation"]["rho"]),
         _percentage(after["methods"]["resource_allocation"]["rho"])),
        ("Lộ thuộc tính qua liên kết · RA", before["sensitive_exposure"]["by_linkage"]["resource_allocation"]["attributes"],
         after["sensitive_exposure"]["by_linkage"]["resource_allocation"]["attributes"]),
        ("Thuộc tính lộ qua đồng nhất xác nhận", before["sensitive_exposure"]["homogeneity"]["confirmed_identity_attributes"],
         after["sensitive_exposure"]["homogeneity"]["confirmed_identity_attributes"]),
        ("Fact thường còn nguyên", _percentage(before["utility"]["retained_ordinary_fraction"]),
         _percentage(after["utility"]["retained_ordinary_fraction"])),
        ("Trung vị sai số truy vấn", _percentage(before["utility"]["median_relative_error"]),
         _percentage(after["utility"]["median_relative_error"])),
    ]
    labels = {"informative": "Vi phạm informative", "anonymity": "Tập ẩn danh nhỏ nhất",
              "retained": "Fact thường còn nguyên", "relative_error": "Trung vị sai số truy vấn"}
    limits = gate["thresholds"]
    requirements = {"informative": f"≤ {limits['max_informative_violations']}",
                    "anonymity": f"≥ {limits['minimum_anonymity_size']}",
                    "retained": f"≥ {_percentage(limits['minimum_retained_ordinary_fraction'])}",
                    "relative_error": f"≤ {_percentage(limits['max_median_relative_error'])}"}
    gate_rows = [(labels[key], _percentage(gate["observed"][key]) if key in {"retained", "relative_error"} else gate["observed"][key],
                  requirements[key], "Đạt" if value else "Chưa đạt") for key, value in gate["checks"].items()]
    action_names = {"configured": "Cấu hình chia sẻ", "policy_approved": "Duyệt chính sách",
                    "graph_requested": "Yêu cầu dựng KG", "audit_completed": "Ghi kiểm toán",
                    "mitigation_requested": "Yêu cầu đề xuất", "mitigation_proposed": "Đề xuất giảm thiểu",
                    "mitigation_approved": "Duyệt giảm thiểu", "reaudit_requested": "Yêu cầu kiểm toán lại",
                    "reaudit_completed": "Hoàn tất kiểm toán lại", "report_ready": "Đã tạo PDF", "release_published": "Phát hành"}
    latest_configuration = max((row["revision"] for row in events if row["action"] == "configured"), default=0)
    log = [(row["revision"], _time(row["occurred_at"]), row["actor"], action_names.get(row["action"], row["action"]))
           for row in events if row["revision"] >= latest_configuration]
    changes = [(relation_label(row["relation"]), row["count"], row["reason"]) for row in proposed["summary"]]
    source_section = _source_section(proposed.get("analysis"), set(proposed.get("selected", [])))
    return f'''<!doctype html>
<html lang="vi"><meta charset="utf-8"><title>Privacy Risk Assessment Report</title>
<style>
@page{{size:A4;margin:16mm 14mm;@bottom-right{{content:"Trang " counter(page);font:9pt Arial;color:#40566a}}}}
*{{box-sizing:border-box}}body{{font:11pt/1.45 Arial,sans-serif;color:#172e48;margin:0;background:#fff}}
main{{max-width:810px;margin:auto}}header{{border-bottom:3px solid #1b6885;padding:0 0 14px}}
strong{{color:#154f69}}h1{{font-size:25pt;line-height:1.16;margin:5px 0 7px}}h2{{font-size:14pt;margin:18px 0 6px}}
p{{margin:5px 0}}table{{width:100%;border-collapse:collapse;margin:6px 0 10px;font-size:10pt}}
td,th{{border:1px solid #d7e3e9;text-align:left;vertical-align:top;padding:5px 7px;overflow-wrap:anywhere}}
th{{background:#e7f0f3}}tr{{break-inside:avoid}}h2{{break-after:avoid}}thead{{display:table-header-group}}
.metadata{{color:#40566a}}.status{{padding:8px;border-left:4px solid #1b6885;background:#eef5f7}}.details{{break-before:page}}
@media screen{{body{{padding:36px 22px}}}}
</style><main><header><strong>Mạch · Công ty Minh Hòa</strong><h1>Privacy Risk Assessment Report</h1>
<p class="metadata">Seed {config['seed']} · {escape(before['level'])} · e {escape(before['exposure'])} · k {before['k']}</p>
<p>Mục đích chia sẻ · {escape(config['purpose'])}</p><p>Bên nhận · {escape(config['recipient'])}</p>
<p>Phiên bản · {escape(assessment['version'][:16])} · Chính sách {escape(state['policy']['version'])}</p></header>
<h2>Phê duyệt giảm thiểu</h2><p>{escape(approval['actor'])} · {_time(approval['occurred_at'])} (UTC+7)</p>
<h2>So sánh trước và sau</h2>{_table(('Chỉ số', 'Trước', 'Sau'), metrics)}
<p>Điểm và margin dùng để xếp hạng. Tái định danh xác nhận được chấm offline.</p>
<h2>Cổng phát hành</h2><p class="status">{'Đủ điều kiện để Steward phát hành' if gate['passed'] else 'Chưa đạt điều kiện phát hành'}</p>
{_table(('Điều kiện', 'Quan sát', 'Ngưỡng policy', 'Kết quả'), gate_rows)}
{source_section}
<section class="details"><h2>Thay đổi theo quan hệ</h2>{_table(('Quan hệ', 'Số fact', 'Lý do'), changes)}
<h2>Nhật ký dự án</h2>{_table(('Bản ghi', 'Thời điểm (UTC+7)', 'Vai trò', 'Thao tác'), log)}</section>
</main></html>'''


def _browser():
    configured = os.environ.get("MACH_PDF_BROWSER")
    candidates = [configured, which("chromium"), which("msedge"), which("chrome"),
                  "C:/Program Files/Google/Chrome/Application/chrome.exe",
                  "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe"]
    return next((str(Path(path).resolve()) for path in candidates if path and Path(path).is_file()), None)


def write_pdf(html_file: Path, output: Path):
    browser = _browser()
    if browser is None:
        raise RuntimeError("Cần trình duyệt Chromium cục bộ hoặc biến MACH_PDF_BROWSER để in PDF.")
    with TemporaryDirectory(prefix="mach-print-", dir=output.parent) as scratch:
        profile = Path(scratch) / "profile"
        pending = Path(scratch) / "report.pdf"
        hidden = {"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt" else {}
        process = subprocess.run([browser, "--headless=new", "--disable-gpu", "--disable-background-networking",
                                  "--disable-component-update", "--no-first-run", "--no-default-browser-check",
                                  "--no-pdf-header-footer", f"--user-data-dir={profile}", f"--print-to-pdf={pending}",
                                  html_file.resolve().as_uri()], check=False, timeout=45, stdin=subprocess.DEVNULL,
                                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **hidden)
        if process.returncode != 0 or not pending.is_file() or not pending.read_bytes().startswith(b"%PDF-"):
            raise RuntimeError("Trình duyệt cục bộ chưa tạo được PDF.")
        pending.replace(output)
