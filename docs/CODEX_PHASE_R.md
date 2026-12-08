# Phase R — Chuyển bản phát hành công ty sang "che hết" (khóa ẩn danh + khóa công khai)

Ngày 03/12/2026. **File chỉ đọc**: không chỉnh sửa file này hay `docs/CODEX_TASK_v3.md`. Ghi nhận xét,
mâu thuẫn và đề xuất vào `reports/v3/phase_R.md`.

Đây là **thay đổi yêu cầu từ người dùng** sau khi Phase 0–6 đã chạy, không phải chỉnh theo kết quả chấm.
Ghi rõ như vậy trong plan, manifest và báo cáo.

## 1. Mô hình mới (thay cho R(x) với `EMP_` + `ANO_`)

- **Bản công ty phát hành đã che hết.** Mỗi nhân viên chỉ còn **khóa ẩn danh** `ANO_#####`. Mọi fact được
  phát hành (nhạy cảm và thường) gắn lên mã này. **Không có `EMP_`** hay khóa định danh nào khác.
  Bảng ánh xạ `ANO_` ↔ nhân viên chỉ nằm trong vault.
- **Kẻ tấn công tự xây Knowledge Graph công khai** P(e), e ∈ {`none`, `low`, `mid`, `high`}. Node người
  mang **khóa công khai** `PUB_#####` và tên thật (hư cấu). Giữ nguyên P(e) đã sinh ở Phase 1.
- Đồ thị đánh giá H(L, e) = R(L) ∪ P(e). Luật L_k (k = 2), ba mức đo và tập ẩn danh giữ nguyên như
  mục 2 của `CODEX_TASK_v3.md`, với I(v) = các hồ sơ `PUB_` thật sự là v.
- Với e = `none`, H không có khóa công khai nào, nên mọi bản phát hành đều "trông an toàn". Đây là
  điểm xuất phát của lập luận.

**Trục x bị bỏ cho dữ liệu công ty.** Thay bằng mức thuộc tính L, lồng nhau L0 ⊂ L1 ⊂ L2 ⊂ L3:

| Mức | Fact thường gắn lên `ANO_` (ngoài 4 quan hệ nhạy cảm luôn có) |
|---|---|
| L0 | Không có |
| L1 | `belongs_to_department`, `works_at_branch`, `has_level`, `age_band` |
| L2 | + `member_of_team`, `has_job_title`, `works_on_project`, `has_skill`, `joined_year`, `reports_to` (giữa hai mã `ANO_`) |
| L3 | + `hometown`, `born_in`, `graduated_from` — **mặc định cho demo** ("đổi tên thành mã nhưng giữ mọi thuộc tính") |

**Lỗi gán nhãn (over-masking ở dữ liệu công ty):** hai corpus `L2_plus_hometown`, `L2_plus_born_in`,
trong đó một quan hệ policy không định chia sẻ bị gán nhầm và lọt vào bản phát hành. Ghi vào
`evaluation.label_errors`; bỏ `move_events` khỏi luồng công ty.

FB15k giữ nguyên mô hình hai khóa của bài báo. Ở FB15k, `ANO_#####` là mã person của bài báo; ở dữ liệu
công ty, `ANO_#####` là khóa ẩn danh. Giao diện và tài liệu ghi rõ theo dataset.

## 2. Việc cần làm

- **R1 — Dữ liệu.**
  - Giữ G_src và P(e).
  - Sinh R(L) cho L0–L3 và hai corpus lỗi; tạo `plan_v3_1.json` (ghi lý do thay đổi), hash mới vào
    manifest; nạp lại Neo4j theo key (seed, L, e, hash).
  - Validator:
    - V1: R(L0) ∪ P(e) có 0 vi phạm với mọi e và mọi k ≤ 4.
    - V2: R(L) không chứa tên, email, mã nội bộ, `EMP_` hay `PUB_`.
    - V3: mọi đường vi phạm kết thúc ở `PUB_` và cạnh đầu tiên rời `ANO_` là fact thường được phát hành
      theo L hoặc một lỗi gán nhãn đã ghi.
    - V4: P(e) không có fact nhạy cảm hay `ANO_`.
    - V5–V6 như cũ.
- **R2 — Risk Engine.**
  - Ứng viên chỉ gồm `PUB_` (kể cả người ngoài công ty).
  - Lưới L × e × k ∈ {1, 2, 3} cộng hai corpus lỗi, seed 4242 và 7. CLI `rules --level`.
  - Đánh giá trung thực giả thuyết H1:
    - e = `none` → ρ = 0 ở mọi L;
    - với e ≠ `none`, rủi ro tăng theo L và e; L0 → ρ = 0 theo cấu trúc;
    - utility tăng theo L;
    - corpus lỗi gán nhãn rủi ro hơn L2 đúng nhãn.
  - **Sửa định nghĩa tập ẩn danh A(m_v)** (thay mục 2.4 của `CODEX_TASK_v3.md`). Lưới cũ cho |A| > 20
    với cả 600 người ở mọi mức, nên `qi_match` không bao giờ trả lời và chỉ số "lộ qua đồng nhất" bị
    thổi phồng (1.842 suy ra, 50 đúng ở ô x = 100, `mid`). Định nghĩa mới:
    - bộ chuẩn danh Q = (quê quán, tỉnh nơi sinh, chi nhánh hoặc thành phố làm việc, nhóm tuổi, trường,
      năm vào làm);
    - ứng viên i thuộc A(m_v) khi hồ sơ của i có ít nhất 3 thuộc tính trong Q, và mọi thuộc tính Q mà
      i có đều khớp với `m_v` (cùng giá trị, hoặc quan hệ tổ tiên theo phân cấp; tên tỉnh cũ quy về
      tỉnh mới);
    - `qi_match` dự đoán khi |A| = 1; tính lại chỉ số lộ qua đồng nhất theo A mới;
    - báo cáo phân bố |A| trước và sau khi sửa, ghi rõ đây là sửa lỗi định nghĩa trong đặc tả.
- **R3 — Giao diện.**
  - Bỏ thanh trục x và mọi hiển thị `EMP_`/`c_v` của dữ liệu công ty.
  - Màn hình Knowledge Graph: chọn L, nút "Mô phỏng lỗi gán nhãn" nạp corpus lỗi, công tắc
    "KG của kẻ tấn công" kèm chọn e; hai phía khác màu.
  - Đánh giá rủi ro: đường cong rủi ro và utility theo L, mỗi đường một mức e.
  - Nút LLM đổi tên thành "Gợi ý bằng LLM", "Giải thích bằng LLM".
- **R4 — Giảm thiểu.**
  - Ca từ đầu đến cuối mới: L3, e = `mid`, k = 2, dùng B (tổng quát hóa), C (re-key thực thể dùng chung
    bằng ID riêng, không trùng ID công khai) hoặc D (lược bỏ anchor hiếm).
  - Chiến lược A chạy trên một corpus lỗi gán nhãn.
  - Cổng phát hành đọc ngưỡng từ policy như cũ; in lại báo cáo HTML/PDF.
- **R5 — LLM.**
  - Adapter OpenRouter đã có từ Phase 6. Bỏ adapter `museai`.
  - `qwen_local` không còn là lựa chọn trong giao diện hay tài liệu demo. Có thể giữ code nhưng không
    nhắc trong hướng dẫn.
  - Đánh dấu kết quả Qwen của Phase 5 là "thử nghiệm tích hợp, không dùng cho báo cáo".
  - Cập nhật `.env.example`, `docs/llm_v3.md`, `AGENTS.md`.
- **R6 — Kết quả cũ.**
  - Chuyển `grid_4242.json`, `grid_7.json`, `minh_hoa_mitigation.*` và cache theo trục x vào
    `reports/v3/superseded_x_model/` (và thư mục tương ứng trong `data/`), kèm README một dòng.
  - Không xóa.
- **R8 — Phân tích nguồn rủi ro và đề xuất cách vá.** Chạy trong vùng tin cậy (có đáp án) cho mọi ô
  L × e, k = 2. API web chỉ nhận số tổng hợp, không nhận đường đi theo từng người.
  - **Phân rã theo đường vi phạm.** Với mỗi đường vi phạm, ghi ba thành phần:
    - thuộc tính phát hành: loại cạnh đầu tiên rời `ANO_`;
    - anchor cầu nối: các node trung gian, kèm bậc;
    - kênh công khai: kênh đã tạo hồ sơ `PUB_` ở cuối đường.

    Tổng hợp số người vi phạm theo từng thuộc tính, top 20 anchor và từng kênh. Một người có nhiều
    đường thì tính cho mọi thành phần liên quan, và báo cả số đếm lẫn tỷ lệ.
  - **Đóng góp điểm.** Với các ca phương pháp tấn công trả lời đúng (RA, Adamic–Adar, Jaccard,
    `khop_path`, `qi_match`), tính phần điểm của ứng viên đúng do từng anchor và từng loại thuộc tính
    đóng góp; với RA là 1/bậc của anchor. Tổng hợp theo loại thuộc tính.
  - **Thử bỏ từng thuộc tính (ablation).** Ở L3 với mỗi e:
    - lần lượt bỏ một loại thuộc tính thường khỏi bản phát hành;
    - chạy lại kiểm toán;
    - ghi Δ vi phạm informative, Δρ của từng phương pháp, Δ thuộc tính nhạy cảm bị lộ, Δ utility (tỷ lệ
      fact giữ nguyên và sai số các truy vấn nghiệp vụ).

    Lặp lại với tổng quát hóa thay vì bỏ hẳn, cho các thuộc tính có phân cấp (nơi sinh xã → tỉnh, năm
    vào làm → khoảng 3 năm, kỹ năng → nhóm kỹ năng). Đây là bằng chứng nhân quả chính; phân rã theo
    đường chỉ là bằng chứng mô tả.
  - **Ánh xạ nguyên nhân → cách vá** (sinh đề xuất tự động, ở trạng thái chờ Steward duyệt):

    | Nguyên nhân | Cách vá đề xuất |
    |---|---|
    | Thuộc tính rủi ro cao, policy không cần cho mục đích chia sẻ | Bỏ khỏi policy (tối thiểu hóa) |
    | Thuộc tính cần nhưng quá chi tiết | Tổng quát hóa theo phân cấp (chiến lược B) |
    | Anchor hiếm (bậc ≤ ngưỡng trong policy) | Lược bỏ hoặc gộp anchor (D) |
    | Thực thể trùng ID với thế giới công khai (dự án, khách hàng) | Re-key bằng mã riêng (C) |
    | Thuộc tính lọt ra do gán nhãn sai (corpus lỗi) | Sửa nhãn (A) |

    "Mục đích chia sẻ cần thuộc tính nào" lấy từ form mục đích và các truy vấn nghiệp vụ đã chốt
    trong plan, không suy từ kết quả rủi ro.
  - **Xếp hạng đề xuất** theo tỷ lệ Δrủi ro / Δutility, lấy từ ablation. Có thêm một chế độ chọn tham
    lam nhiều đề xuất liên tiếp cho tới khi đạt ngưỡng của cổng phát hành, hoặc không còn đề xuất nào
    làm giảm rủi ro. Mỗi đề xuất ghi lý do bằng số liệu, ví dụ: "bỏ nơi sinh cấp xã: vi phạm
    informative −X điểm %, utility −Y%".
  - **Khuyến nghị ngoài hệ thống.** Từ phân rã theo kênh, sinh khuyến nghị cho doanh nghiệp (ví dụ rà
    soát trang Đội ngũ, hướng dẫn nhân viên về hồ sơ công khai). Ghi rõ đây là gợi ý quản trị, không
    phải thay đổi dữ liệu, và dựa trên kênh mô phỏng.
  - **Giao diện màn hình 05:**
    - biểu đồ "Rủi ro theo nguồn" với ba tab: thuộc tính, anchor, kênh;
    - bảng ablation (rủi ro giảm, utility mất);
    - danh sách đề xuất xếp hạng có nút duyệt từng dòng;
    - sau khi duyệt, kiểm toán lại và hiện so sánh trước/sau như Phase 4.
  - **Kiểm thử:** đồ thị nhỏ có đáp án biết trước, cho cả phân rã đường, đóng góp điểm và ablation;
    kiểm tra đề xuất sinh đúng loại theo bảng nguyên nhân; kiểm tra API web không lộ đường theo từng
    người.
  - **Báo cáo:** thêm phần "Nguồn rủi ro và đề xuất" vào báo cáo HTML/PDF và vào `phase_R.md`, kèm
    kết quả ablation ở L3, e = `mid`.
- **R7 — Tài liệu.**
  - Cập nhật `docs/company_v3.md`, `docs/audit_workflow_v3.md`, `README.md`.
  - Chatbot/Gateway của Phase 6 dựng từ dữ liệu nguồn nên không cần đổi; chỉ kiểm tra test vẫn qua.

## 3. Hoàn thành khi

- Validator qua; lưới mới có cho cả hai seed.
- Luồng 7 bước chạy trên giao diện với L3 và e = `mid`.
- Không còn `EMP_` trong bản phát hành, API hay giao diện của dữ liệu công ty.
- `qi_match` trả lời được ở ít nhất một ô có e ≠ `none`, hoặc báo cáo giải thích vì sao không.
- Có phân rã nguồn rủi ro, bảng ablation và danh sách đề xuất xếp hạng cho L3, e = `mid`; ít nhất một đề xuất được duyệt và kiểm toán lại trên giao diện.
- Mọi test Python và frontend qua; hash `summary.json` của FB15k không đổi.
- Viết `reports/v3/phase_R.md` rồi **dừng chờ xác nhận**.
