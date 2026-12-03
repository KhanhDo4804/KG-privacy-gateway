# Giao việc cho Codex — Mạch v3: Kiểm toán rủi ro tái định danh trên Knowledge Graph doanh nghiệp

Ngày giao: 2026-12-03 · Repo: thư mục gốc `DATN` · Người duyệt: chủ đồ án

File này là nguồn yêu cầu chính. Khi file này mâu thuẫn với code hoặc tài liệu cũ, làm theo file này
và ghi lại mâu thuẫn trong báo cáo của Phase.

---

## 0. Cách làm việc

1. Đọc trước khi sửa code:
   - `AGENTS.md`, file này, `README.md`.
   - `docs/reference/demo_flow.md` (luồng demo 7 bước; hình trong `docs/reference/demo_flow_images/`,
     bản gốc `docs/reference/Enterprise_KG_Privacy_Auditing_Demo_Flow.docx`).
   - `docs/storage.md`, `docs/audit_explorer_design.md`, `docs/company_rag_expanded.md`.
   - `external/paper/README.md` và `external/paper/corpus/step3_move_leak.py` (cách MOVE của bài báo).
2. Làm **theo từng Phase, đúng thứ tự** ở mục 9. Hết mỗi Phase:
   - chạy toàn bộ test Python và frontend;
   - cập nhật tài liệu liên quan;
   - viết `reports/v3/phase_<n>.md`: đã làm gì, lệnh để kiểm tra lại, số liệu chính, việc còn lại, giới hạn;
   - **dừng và chờ người dùng xác nhận** rồi mới sang Phase tiếp theo.
3. Môi trường: Windows + PowerShell; Python ở `.venv`; Node portable ở `tmp/node-runtime`;
   PostgreSQL `127.0.0.1:55432`; Neo4j Bolt `127.0.0.1:17687`. Mọi dịch vụ chỉ lắng nghe localhost.
4. Gặp quyết định không có trong file này mà khó đảo ngược (xóa dữ liệu, đổi schema đã có dữ liệu,
   gọi dịch vụ trả phí): dừng và hỏi.
5. Ngôn ngữ: giao diện, tài liệu, báo cáo bằng tiếng Việt; tên biến, hàm, bảng bằng tiếng Anh.

---

## 1. Mục tiêu và các quyết định đã chốt

**Định vị sản phẩm** (theo tài liệu demo): nền tảng kiểm toán quyền riêng tư giúp doanh nghiệp đánh giá
rủi ro tái định danh trước khi chia sẻ dữ liệu có cấu trúc (Knowledge Graph) cho bên thứ ba.
Kịch bản: **Công ty Minh Hòa (hư cấu)** chia sẻ dữ liệu nhân sự cho một đối tác nghiên cứu AI.
Thay mọi chỗ "ABC Technology Corporation" trong tài liệu demo bằng tên này.

Luồng 7 bước: Upload & cấu hình → Phân loại dữ liệu nhạy cảm → Giả danh hóa có chọn lọc & dựng KG →
Kiểm toán rủi ro → Điều tra & giải thích → Giảm thiểu → Kiểm toán lại & phát hành.

| # | Quyết định |
|---|---|
| D1 | Chỉ còn **một bộ dữ liệu công ty**: Công ty Minh Hòa, profile mới `v3`. Bỏ Company X, profile `demo` (v1) và `expanded` (v2) sau khi sao lưu (Phase 0). |
| D2 | **Giữ nguyên FB15k-237** làm phần đối chiếu bài báo. Không đổi corpus, cache, kết quả hay cách chấm của nó. |
| D3 | Hai kịch bản "over-masking" và "che hết + dữ liệu công khai" **gộp thành một mô hình hai trục** (mục 2): x = tỷ lệ fact thường nằm trên khóa che; e = tri thức của kẻ tấn công. "Che hết" là x = 100%. |
| D4 | Luật an toàn mở rộng tới **k node trung gian, mặc định k = 2** (mục 2.2). |
| D5 | Sinh **Knowledge Graph công khai giả lập** từ dữ liệu nguồn qua một mô hình công bố có tham số chốt trước (mục 3.4). |
| D6 | **Mọi chức năng dùng LLM gọi qua MuseAI** bằng một lớp client chung (mục 6). Thông tin API do người dùng gửi sau. |
| D7 | Luồng chatbot/RAG và Gateway là **phần mở rộng** (Phase 6), chỉ làm khi người dùng yêu cầu. |
| D8 | Trên FB15k chỉ chạy chế độ "kẻ tấn công chỉ có bản phát hành" như bài báo. Lưới hai trục chỉ chạy trên dữ liệu công ty. |

---

## 2. Mô hình hình thức

### 2.1. Ký hiệu

- **G_src** — đồ thị nguồn, là sự thật, chỉ nằm trong vùng private: nhân viên, thuộc tính, quan hệ.
- **R(x)** — bản phát hành cho đối tác ở mức x. Mỗi nhân viên v có hai mã ngẫu nhiên, song ánh,
  ổn định theo seed:
  - `c_v` = `EMP_#####`: khóa định danh trong bản phát hành, mang các fact thường.
  - `m_v` = `IND_#####`: khóa đã che, mang fact nhạy cảm và các fact thường bị chuyển nhầm (MOVE).
  - Khi x = 100%, `c_v` không còn cạnh nào và không được xuất ra. Đây là trường hợp "che hết": mỗi người
    chỉ còn một mã `IND_#####` mang toàn bộ fact.
- **P(e)** — Knowledge Graph công khai giả lập ở mức phơi bày e ∈ {`none`, `low`, `mid`, `high`}.
  Node người công khai có mã `PUB_#####` và nhãn là tên đầy đủ (hư cấu). P(e) gồm một phần nhân viên
  và cả người ngoài công ty. `none` nghĩa là kẻ tấn công không có dữ liệu ngoài.
- **I(v)** — các node danh tính của v: `c_v` (nếu còn cạnh) cộng mọi hồ sơ `PUB_` thật sự là v.
  Một người có thể có nhiều hồ sơ công khai.
- **H(x, e) = R(x) ∪ P(e)** — đồ thị đánh giá. Các node không phải người (dự án, kỹ năng, địa danh,
  trường, chi nhánh…) được hợp theo **ID thực thể chuẩn** dùng chung cho cả hai bên. Đường đi tính
  vô hướng.

Kịch bản over-masking cũ là các ô (x nhỏ, e = `none`). "Che hết + dữ liệu công khai" là ô
(x = 100%, e ≠ `none`). Một bộ sinh, một Risk Engine, một phép kiểm tra luật dùng cho cả lưới.

### 2.2. Luật an toàn L_k (mặc định k = 2)

> Với mọi nhân viên v và mọi i ∈ I(v): trong H(x, e) **không tồn tại đường đi đơn** từ `m_v` tới i
> có **≤ k node trung gian**.

- Node trung gian là mọi node nằm giữa hai đầu đường, kể cả node người khác.
- Ví dụ vi phạm với k = 2:
  `IND_00123 —sinh tại→ Xã X —thuộc→ Tỉnh Y ←quê quán— PUB_00042 (Trần Văn Hùng)` có 2 node trung gian.
- Lưu ý: ví dụ ở mục 4.1 của tài liệu demo đi qua 3 node trung gian, **không** vi phạm L_2.
  Khi viết lại tài liệu demo (Phase 7), thay bằng một ca có thật từ dữ liệu v3.

### 2.3. Ba mức đo — phải tách bạch trên mọi màn hình, API và báo cáo

1. **Vi phạm luật.** Cần bảng ánh xạ, nên **chỉ chạy trong vùng tin cậy** (vai trò evaluator/vault),
   không bao giờ chạy trong API web thông thường.
   - `strict`: tồn tại đường ≤ k node trung gian.
   - `informative`: tồn tại đường ≤ k mà không node trung gian nào là hub. Hub là node có bậc lớn hơn
     `H_hub`. `H_hub` là tham số policy, chốt trước khi chấm. Đề xuất mặc định: 5% số node người
     trong H. Đường qua hub vẫn được liệt kê, gắn nhãn "yếu".
   - Lưu cho mỗi người vi phạm: đường ngắn nhất, tối đa N đường minh họa, và loại của cạnh đầu tiên
     rời `m_v`, để truy về sự kiện MOVE hoặc kênh công bố đã tạo ra vi phạm.
2. **Khả năng khai thác.** Góc nhìn kẻ tấn công, không dùng bảng ánh xạ: điểm và xếp hạng của các
   phương pháp ở mục 4, cùng kích thước tập ẩn danh A(m_v).
3. **Tái định danh xác nhận.** Chỉ tính offline, sau khi đã dự đoán, có dùng đáp án:
   - top-1 đúng (strict unique positive top-1; hòa điểm hoặc không trả lời tính là trượt);
   - **lộ thuộc tính nhạy cảm**:
     (a) qua tái định danh đúng;
     (b) qua đồng nhất: với node danh tính i, gọi D(i) là tập giá trị nhạy cảm của mọi `m` có i ∈ A(m).
     Nếu |D(i)| = 1 thì giá trị đó lộ cho i, dù không xác định được `m` nào là i.

Không gọi điểm hay margin là xác suất. Không coi một đường đi là bằng chứng chắc chắn hai node là một
người. Phân biệt rõ ba khái niệm: risk score, candidate linkage, confirmed re-identification.

### 2.4. Tập ẩn danh A(m_v)

A(m_v) là tập node danh tính i thỏa đồng thời:

- có ít nhất một anchor khớp với `m_v`;
- không mâu thuẫn với `m_v` trên các quan hệ đơn trị.

Quy tắc khớp:

- Khớp nghĩa là cùng ID thực thể, hoặc một bên là tổ tiên của bên kia trong cây phân cấp
  (xã/phường → tỉnh; nhóm → phòng → chi nhánh → công ty; kỹ năng → nhóm kỹ năng; dự án → khách hàng).
- Quan hệ đơn trị: phòng ban, chi nhánh, quê quán, nơi sinh, năm vào làm, nhóm tuổi.
- Thiếu thông tin không tính là mâu thuẫn.
- Thông tin cũ trong hồ sơ công khai có thể gây mâu thuẫn sai. Điều này là chủ ý, để dữ liệu thực tế hơn.

---

## 3. Dữ liệu Công ty Minh Hòa — profile `v3`

Mọi tham số sinh nằm trong `company_rag/plan_v3.json`: số lượng, phân bố, xác suất công bố, mức nhiễu,
`H_hub`, các mức x và e. File này được chốt và ghi hash vào manifest **trước khi chấm điểm lần đầu**.
Bộ sinh không import Risk Engine, không đọc kết quả chấm, không chọn seed theo điểm. Seed mặc định
`4242`; chạy thêm seed `7` để kiểm tra độ nhạy. Mọi giá trị là **giả định mô phỏng**, ghi rõ như vậy
trong plan và trong tài liệu.

### 3.1. Schema

- Giữ: `directory`, `hr_private`, `evaluation`.
- Thêm:
  - `release`: bản phát hành theo (x, version), chỉ chứa mã và ID thực thể;
  - `public_web`: KG công khai;
  - `policy`: nhãn quan hệ, phiên bản policy, ngưỡng, phê duyệt.
- `knowledge` (tài liệu cho RAG) không sinh trong v3 core. Nếu làm Phase 6 thì sinh lại từ v3.

### 3.2. Thực thể và phân bố dữ liệu nguồn

**Tổ chức**
- 600 nhân viên.
- 3 chi nhánh: Hà Nội, Đà Nẵng, TP. Hồ Chí Minh. Tỷ trọng đề xuất 60/10/30.
- 12 phòng ban; mỗi phòng 2–4 nhóm.
- Cây quản lý không có chu trình (`reports_to`).

**Tên người**
- Họ theo phân bố tham khảo: Nguyễn khoảng 31–38% tùy nguồn, Trần khoảng 10–11%, Lê khoảng 8–9,5%,
  Phạm khoảng 6–7%, rồi Hoàng/Huỳnh, Vũ/Võ, Phan, Trương, Bùi, Đặng, Đỗ, Ngô, Hồ, Dương, Đinh…
- Tên đệm và tên khớp giới tính.
- **Không ép tên duy nhất.** Báo cáo tỷ lệ trùng tên thực tế.
- Ghi nguồn tham khảo trong plan, ví dụ bài "Vietnamese name" trên Wikipedia.

**Địa danh**
- Dùng 34 đơn vị hành chính cấp tỉnh hiện hành (có hiệu lực từ 12/6/2025; chính quyền hai cấp tỉnh–xã
  từ 1/7/2025, không còn cấp huyện). Danh sách và bảng tên cũ ở **Phụ lục A**.
- Cấp xã/phường: tập con cố định 5–15 đơn vị mỗi tỉnh dùng tới. Tên xã/phường được phép hư cấu,
  nhưng phải gắn đúng tỉnh. Lưu ở `company_rag/geo_vn_v3.json`, ghi rõ nguồn và phần nào hư cấu.

**Thuộc tính mỗi nhân viên**
- Giới tính, năm sinh (phát hành dưới dạng nhóm tuổi).
- Quê quán (tỉnh). Nơi sinh (xã/phường, khoảng 80% cùng tỉnh với quê quán).
- Chi nhánh, phòng ban, nhóm, chức danh, cấp bậc (junior/senior/lead/manager), năm vào làm.
- Trường và năm tốt nghiệp.
- 3–8 kỹ năng.
- 1–2 dự án đang chạy và 0–3 dự án đã xong.

**Tương quan hợp lý**
- Quê quán lệch theo vùng của chi nhánh.
- Trường lệch theo vùng.
- Cấp bậc tương quan với tuổi và năm vào làm.

**Kỹ năng**
- Khoảng 60 kỹ năng, mỗi kỹ năng thuộc một nhóm kỹ năng.
- Phân bố đuôi dài: vài kỹ năng rất phổ biến, nhiều kỹ năng hiếm.

**Dự án**
- 60 dự án. Quy mô lognormal, trung vị khoảng 7 người, giới hạn 2–25.
- Trạng thái đang chạy hoặc đã xong.
- Khoảng 50% dự án có khách hàng (tổ chức hư cấu) và một tên công khai khác với mật danh nội bộ.

**Trường đại học**
- Khoảng 15 trường. Tên thật hay hư cấu đều được, nhưng chốt trong plan.

**Nhạy cảm (`hr_private`)**
- `has_medical_condition`: khoảng 15% nhân viên; 8–10 nhóm bệnh dạng tổng quát.
- `receives_treatment`: chỉ có khi đã có bệnh.
- `has_disability_status`: khoảng 2%.
- `salary_band`: lấy từ bảng lương.
- Có thể giữ bảng lương 3 tháng như v2 để làm nguồn cho `salary_band`.

**Liên hệ**
- Email chỉ dùng miền `example.test`. Không dùng dữ liệu cá nhân thật.

### 3.3. Bản phát hành R(x)

**Quan hệ thường** — nằm trên `c_v`, trừ khi bị MOVE:
- `belongs_to_department`, `member_of_team`, `works_at_branch`
- `has_job_title`, `has_level`, `joined_year`, `age_band`
- `works_on_project`, `has_skill`, `reports_to` (giữa hai mã `EMP_`)
- `hometown`, `born_in`, `graduated_from`

**Quan hệ nhạy cảm** — luôn nằm trên `m_v`:
- `has_medical_condition`, `receives_treatment`, `has_disability_status`, `salary_band`.

**Cạnh phân cấp** (không gắn với người, dùng chung ID với P(e)):
- xã/phường → tỉnh; nhóm → phòng → chi nhánh → công ty; kỹ năng → nhóm kỹ năng; dự án → khách hàng.

**Không phát hành:** tên, email, số điện thoại, mã nhân viên nội bộ.

**MOVE**
- Các mức x ∈ {0, 5, 10, 15, 30, 50, 100}%, chuyển theo từng người như `step3_move_leak.py`
  của bài báo, kể cả cách làm tròn.
- **Lồng nhau:** tập fact bị chuyển ở mức thấp là tập con của mức cao (cùng seed).
- Thêm corpus `systematic_project`: chuyển toàn bộ `works_on_project`.
- Mỗi sự kiện MOVE được ghi vào `evaluation.move_events`.

**Subjects:** cả 600 nhân viên (ai cũng có `salary_band` nên ai cũng có `m_v`).

### 3.4. Knowledge Graph công khai P(e)

**Cách sinh**
- Sinh **một lần cho mỗi e**, từ G_src, **độc lập với x**, để các ô cùng e so sánh được với nhau.
- **Lồng nhau:** `low` ⊂ `mid` ⊂ `high`, cùng seed, ngưỡng xác suất tăng dần.
- **Không bao giờ chứa fact nhạy cảm**, mã `EMP_` hay mã `IND_`.

**Kênh công bố** — xác suất dưới đây là đề xuất cho mức `mid`. `low` ≈ ×0,5 và `high` ≈ ×1,5 (chặn ở 1).
Có thể chỉnh **trước** lần chấm đầu tiên, sau đó không đổi.

| Kênh | Đối tượng và xác suất có hồ sơ | Fact có thể lộ (mỗi fact có xác suất riêng) |
|---|---|---|
| Hồ sơ nghề nghiệp (kiểu LinkedIn) | 55% kỹ thuật/kinh doanh, 25% bộ phận khác | tên, công ty, chức danh, thành phố làm việc, khoảng 60% kỹ năng, trường, năm tốt nghiệp, năm vào làm |
| Trang "Đội ngũ" của công ty | 100% trưởng phòng và trưởng dự án | tên, chức danh, phòng ban |
| Thông cáo báo chí về dự án | 60% dự án có khách hàng | tên công khai của dự án, khách hàng, trưởng dự án, 1–3 thành viên |
| GitHub, hội thảo, blog kỹ thuật | 20% kỹ sư | kỹ năng hiếm, dự án |
| Mạng xã hội cá nhân | 25% | quê quán, nơi sinh (thường chỉ ở cấp tỉnh), trường, thành phố |

**Nhiễu** — có chủ đích, tham số trong plan
- Khoảng 20% hồ sơ ghi chức danh hoặc dự án cũ; khoảng 10% lệch năm vào làm 1 năm.
- Có hồ sơ của người đã nghỉ việc vẫn ghi công ty Minh Hòa. Đây là người không có trong bản phát hành.
- Biến thể tên: không dấu (khoảng 30%), thiếu tên đệm (khoảng 20%), tên tiếng Anh (khoảng 5%).
- Khoảng 30% nhắc quê quán theo **tên tỉnh trước sáp nhập** (dùng bảng ở Phụ lục A); hợp vào đồ thị
  qua `public_web.entity_aliases`.
- **Người ngoài công ty** gấp 2 lần số nhân viên (khoảng 1.200 người), làm ở các công ty hư cấu khác
  nhưng cùng thành phố, trường, kỹ năng, quê quán. Một số người trùng tên với nhân viên.

**Đáp án và khớp thực thể**
- Đáp án lưu ở `evaluation.public_identity`: `pub_id` → `employee_id`, hoặc NULL nếu là người ngoài.
- Phiên bản core dùng ID thực thể chuẩn đã khớp sẵn. Chuỗi hiển thị gốc lưu ở
  `public_web.entity_aliases`.
- Chế độ "kẻ tấn công tự khớp chuỗi" là mở rộng, không làm trong v3.

### 3.5. Validator bắt buộc — trong `validate_data.py --profile v3`

- **V1:** R(0) với e = `none` có **0 vi phạm** với mọi k ≤ 4.
- **V2:** với x > 0 và e = `none`, **mọi** đường vi phạm đều chứa ít nhất một cạnh MOVE.
- **V3:** R(0) hợp với P(e) có 0 vi phạm với mọi e, vì ở x = 0 `m_v` chỉ nối với giá trị nhạy cảm.
- **V4:** P(e) không chứa node hoặc cạnh nhạy cảm, không chứa mã `EMP_` hay `IND_`.
  R(x) không chứa tên, email hay mã `PUB_`.
- **V5:** sinh lại cùng seed, plan và code cho ra cùng byte. Manifest ghi SHA-256 từng file và hash
  của plan.
- **V6:** in báo cáo phân bố `reports/v3/data_profile_<seed>.json`, chỉ để mô tả, không dùng để chỉnh
  tham số:
  - tỷ lệ trùng tên;
  - histogram quy mô dự án;
  - phân bố số dự án và số kỹ năng mỗi người;
  - độ phủ theo kênh và theo e;
  - phân bố kích thước tập ẩn danh của tổ hợp (quê quán, nơi sinh, chi nhánh, nhóm tuổi) trên dữ liệu
    nguồn.

---

## 4. Risk Engine v3

- **Tách package mới `risk_engine/`.** Chuyển logic chấm từ `company_x/scoring.py` sang đây, gồm
  `predict_corpus`, chín phương pháp, xếp hạng, margin và quy tắc hòa điểm. Sửa import ở
  `company_rag/scoring.py`, `audit_demo/reveal.py`, `audit_demo/curate.py`,
  `audit_storage/importer.py`, `audit_storage/__main__.py` và các test.
- **FB15k** tiếp tục dùng `fb15k_demo/baselines.py` (mã bài báo); không đổi.
- **Đầu vào:** mục tiêu là mọi `m_v`; tập ứng viên là mọi node danh tính có trong H (`EMP_` và `PUB_`,
  gồm cả người ngoài công ty).
- **Giữ chín phương pháp hiện có** (6 chỉ số cấu trúc và 3 control), chạy trên H(x, e).
- **Thêm hai phương pháp:**
  - `qi_match`: tính A(m_v) theo mục 2.4. Chỉ dự đoán khi |A| = 1. Xếp hạng theo tổng độ hiếm của các
    anchor khớp: anchor càng ít người dùng chung thì càng có trọng số.
  - `khop_path`: tổng quát RA lên nhiều bước. Điểm của ứng viên i là tổng, trên mọi đường đơn
    `m_v → i` có ≤ k node trung gian, của tích 1/deg(u) qua các node trung gian u. Bỏ qua đường qua hub
    có bậc lớn hơn `H_hub`. Chấm strict top-1 như các phương pháp khác.
- **LLM agent** (tấn công thứ 12) làm ở Phase 5, qua MuseAI.
- **Kiểm tra luật** (vùng tin cậy): `python -m risk_engine rules --x <x> --exposure <e> --k <k>`.
  Kết quả lưu vào vùng private; chỉ số đếm tổng hợp được phép xuất ra báo cáo công khai.
- **Lưới thí nghiệm:** `python -m risk_engine grid --seed 4242`, chạy x × e × k ∈ {1, 2, 3}.
  k dùng cho cả luật lẫn `khop_path`. Đầu ra `reports/v3/grid_<seed>.json`, mỗi ô gồm:
  - số subject;
  - số vi phạm strict và informative (số lượng và %);
  - phân bố |A|: 0, 1, 2–5, 6–20, >20;
  - mỗi phương pháp: hits, answered, ρ, coverage, precision, MRR;
  - lộ thuộc tính nhạy cảm (a) và (b);
  - utility của bản phát hành (mục 5).

  Chạy thêm với seed 7.
- **Giả thuyết H1 — kiểm chứng, không được ép kết quả:**
  - với e = `none`, ρ tăng theo x rồi về 0 ở x = 100%; điểm cuối này đúng theo cấu trúc vì `c_v`
    không còn cạnh;
  - với e ≠ `none`, ρ tiếp tục tăng tới x = 100%.

  Báo cáo đúng kết quả thu được, kể cả khi H1 bị bác bỏ.
- **Hiệu năng:** giới hạn duyệt đường ở k ≤ 3 và cắt tỉa hub. Tính trước và cache kết quả, gắn hash
  của đầu vào.

---

## 5. Giảm thiểu, utility và phát hành

**Chiến lược** (theo tài liệu demo, cộng thêm D). Mọi thay đổi ở trạng thái **đề xuất** cho đến khi
Data Steward duyệt.

| Chiến lược | Tác động lên luật L_k | Ghi chú |
|---|---|---|
| A. Sửa nhãn bị phân loại nhầm | Xóa cạnh MOVE khỏi phía `m_v` | Chỉ có nghĩa khi x < 100% |
| B. Tổng quát hóa theo phân cấp (xã → tỉnh, năm → khoảng, kỹ năng → nhóm, nhóm → phòng) | Làm tập ẩn danh lớn hơn, **không** xóa vi phạm strict | Giảm khả năng khai thác, mất độ chi tiết |
| C. Re-key thực thể dùng chung (phía `m_v` dùng bản sao riêng của dự án, kỹ năng… không nối vào phân cấp) | Cắt đường đi | Mất khả năng gộp dữ liệu qua hai khóa |
| D. Lược bỏ anchor hiếm | Cắt đường qua anchor đó | Mất fact |

**Utility** — tính trên bản phát hành, so với dữ liệu nguồn:
1. tỷ lệ fact thường được giữ nguyên chính xác;
2. ít nhất 10 truy vấn nghiệp vụ cố định, chốt trong plan, so sai số tương đối với đáp án trên G_src.
   Ví dụ: số người theo phòng × kỹ năng; phân bố nhóm bệnh theo phòng và nhóm tuổi; quy mô dự án;
   phân bố cấp bậc theo chi nhánh;
3. số cạnh bị sửa nhãn, tổng quát hóa, re-key hoặc lược bỏ.

**Quy trình**
1. Hệ thống tự đề xuất thay đổi từ các vi phạm và các tập ẩn danh nhỏ.
2. Steward duyệt.
3. Tạo phiên bản phát hành mới.
4. Kiểm toán lại đúng ô (x, e) đó.
5. Báo cáo trước/sau: vi phạm, khả năng khai thác, lộ thuộc tính, utility.

**Cổng phát hành:** ngưỡng privacy (ví dụ: 0 vi phạm informative; |A| ≥ ngưỡng k-anonymity) và ngưỡng
utility được khai báo **trước** trong file policy. Chỉ phát hành khi đạt cả hai và đã được duyệt.
Không lấy riêng việc giảm số cảnh báo làm bằng chứng an toàn.

**Mở rộng (tùy chọn):** chọn tập thay đổi tham lam để tối thiểu λ·R + (1 − λ)·L và vẽ đường Pareto
rủi ro–utility.

---

## 6. Gọi model — MuseAI cho mọi chức năng LLM

### 6.1. Lớp client chung `llm_client/`

```python
result = client.chat(messages, purpose="explain_evidence", temperature=0,
                     max_tokens=..., response_format=None, seed=None)
# → LLMResult(text, provider, model, usage, latency_ms, request_id, cached: bool)
```

**Provider**
- `museai`: mặc định cho toàn bộ project.
- `mock`: cho test; trả kết quả xác định, chạy offline.
- `local_llm/` (Qwen3 chạy local) giữ nguyên trong repo nhưng **không dùng mặc định**.
- Gemini trong `fb15k_demo/llm.py` được thay bằng lời gọi qua `llm_client`.

**Cấu hình** trong `.env` (không commit). Cập nhật `.env.example` chỉ với tên biến:
`LLM_PROVIDER=museai`, `MUSEAI_API_KEY=`, `MUSEAI_BASE_URL=`, `MUSEAI_MODEL=`, `MUSEAI_TIMEOUT_S=60`,
`LLM_MAX_CALLS_PER_RUN=`.

**Chưa có thông tin API MuseAI.** Người dùng sẽ gửi sau, gồm: base URL, cách xác thực, tên model,
định dạng request/response, giới hạn tần suất và giá. Cho tới khi có:
- **không đoán** endpoint hay định dạng;
- viết adapter khung, ném `LLMNotConfigured`;
- giao diện hiển thị "Chưa cấu hình MuseAI";
- mọi test dùng `mock`.

Nếu tài liệu MuseAI cho thấy API tương thích OpenAI, dùng client `openai` đã có trong `requirements.txt`
với `base_url`.

**Yêu cầu chung cho mọi lời gọi**
- **Cache** theo (purpose, provider, model, SHA-256 của prompt, tham số), lưu ở `data/private/llm_cache/`.
- **Audit log:** mỗi lời gọi ghi một sự kiện `llm_call` gồm purpose, provider, model, hash prompt,
  số token, độ trễ, trạng thái. **Không** ghi nội dung prompt hay câu trả lời, **không** ghi khóa API.
- **Lỗi:** retry có backoff với 429/5xx, tối đa 3 lần.
- **Giới hạn:** chặn cứng số lời gọi mỗi lần chạy.
- **Dry run:** in số lời gọi và kích thước prompt dự kiến, không gọi API.
- Kết quả chưa chạy thật thì hiện `pending`. **Không tạo kết quả LLM giả.**

### 6.2. Dữ liệu được phép gửi cho MuseAI (bên thứ ba)

- **Được gửi:** dữ liệu giả lập đã đổi mã (`IND_`, `EMP_`, `PUB_`, tên hư cấu trong KG công khai) và các
  dòng bằng chứng đã truy xuất.
- **Không bao giờ gửi:** bảng ánh xạ, answer key, bảng `evaluation`, dữ liệu vault, nội dung `.env`,
  dữ liệu `data/private` khác.
- Viết test chặn: quét prompt trước khi gửi và từ chối nếu thấy mã hoặc chuỗi thuộc vùng private.

### 6.3. Các chỗ dùng LLM

| Chỗ dùng | Bước | Yêu cầu |
|---|---|---|
| Gợi ý phân loại quan hệ | 2 | Đầu vào: tên quan hệ, mô tả, vài giá trị mẫu. Đầu ra: nhãn gợi ý và lý do. Steward quyết định. |
| Giải thích bằng chứng | 5 | Đầu vào: các dòng triple đã đánh số và điểm của các phương pháp. Đầu ra phải trích số dòng. Validator từ chối câu trả lời trích dòng không tồn tại hoặc khẳng định danh tính. Câu chữ là "rủi ro cần rà soát", không phải "đã xác định". |
| LLM agent tấn công | 4 (thí nghiệm) | Chuyển `fb15k_demo/llm.py` sang `llm_client`, giữ giao thức của bài báo: closed book, nhiệt độ 0, tối đa 5 vòng, 150 triple ban đầu, thêm ≤ 25 triple mỗi vòng, có derivation, cho phép từ chối trả lời. Chạy ca minh họa FB15k trước, sau đó một tập con v3. Gắn nhãn provider/model và ghi rõ **không so trực tiếp được** với số liệu `gemini-2.5-flash` của bài báo. Có bộ kiểm chứng xác định, tính lại mỗi hit từ chính bằng chứng đã lưu. |
| Diễn giải đề xuất giảm thiểu | 6 | Tùy chọn. |
| Gateway | Phase 6 | Chỉ khi làm Phase 6. |

**Test**
- Toàn bộ test dùng `mock`.
- Một smoke test thật, chỉ chạy khi có `MUSEAI_API_KEY` và đặt `LLM_LIVE=1`.

---

## 7. Ứng dụng web — 6 màn hình theo tài liệu demo

Giữ giao diện Mạch hiện có: React, Cytoscape, three.js, font Be Vietnam Pro, sidebar. Thay trang
Company RAG bằng các màn hình dưới đây.

| Màn hình | Bước | Chức năng tối thiểu |
|---|---|---|
| 01 Tổng quan | — | Dự án kiểm toán; trạng thái từng bước; số liệu chính của ô (x, e) đang chọn; cảnh báo. |
| 02 Quản lý dữ liệu | 1–2 | Chọn hoặc tải bộ CSV v3, chỉ nhận đúng schema; xem trước schema và số dòng; form mục đích chia sẻ và bên nhận; bảng phân loại quan hệ có gợi ý (luật, từ điển, LLM qua MuseAI); steward sửa và duyệt; lưu phiên bản policy. |
| 03 Knowledge Graph | 3 | Dựng R(x) theo policy đã duyệt, nạp vào Neo4j (một `graph_key` cho mỗi phiên bản và mỗi x). **Thanh "Mô phỏng lỗi gán nhãn x"** ghi rõ đây là mô phỏng. Chọn mức e để thêm KG công khai. Xem `c_v`, `m_v`, `PUB_`, anchor. |
| 04 Đánh giá rủi ro | 4 | Chạy hoặc đọc cache lưới; chọn ô (x, e, k); phân bố |A|; bảng hồ sơ cần rà soát; top theo từng phương pháp và mức đồng thuận giữa các phương pháp. Hai đường cong ρ theo x (e = `none` và e ≠ `none`). Mức High/Medium/Low **chỉ hiện khi đã hiệu chỉnh ngưỡng trên tập validation** (chia nhân viên dev/test, chốt trong plan); nếu chưa thì ghi "chưa hiệu chỉnh". |
| 05 Điều tra & giảm thiểu | 5–6 | Explorer: các đường ≤ k node trung gian, huy hiệu hub, tập ẩn danh, thuộc tính khớp và mâu thuẫn. Ô **"Thông tin nhạy cảm sẽ lộ nếu liên kết đúng"**, ví dụ `PUB_00042 Trần Văn Hùng ⇐ IND_00123: tiểu đường`. Giải thích LLM có trích dẫn. Đề xuất và duyệt biện pháp giảm thiểu. Giữ nút Hiện/Ẩn danh tính thật, chỉ chạy local. |
| 06 Báo cáo & phát hành | 7 | Kiểm toán lại; so sánh trước/sau; xuất **Privacy Risk Assessment Report** dạng HTML và PDF; danh sách thay đổi kèm lý do; audit log; thông tin phê duyệt; cổng phát hành. |

**Vai trò:** steward (duyệt), auditor (xem, chạy kiểm toán), evaluator (chấm offline, xem vi phạm),
partner (chỉ thấy bản phát hành). Đây là vai trò demo, không cần hệ thống đăng nhập phức tạp.

**Lưu trữ**
- PostgreSQL: policy, nhãn, phê duyệt, phiên bản, kết quả lưới, audit log.
- Neo4j: R(x) và P(e).
- Vault: ánh xạ mã ↔ nhân viên ↔ hồ sơ công khai.
- Web **không có quyền đọc vault**, giữ như hiện tại.

---

## 8. Dọn dẹp (thuộc Phase 0)

**Sao lưu trước, xóa sau**
- Thư mục hiện **không có `.git`**. Chạy `git init` và commit toàn bộ mã nguồn hiện tại.
- `data/` và `tmp/` bị `.gitignore` loại khỏi git, nên phải nén riêng ra **ngoài repo**:
  `..\DATN_backup_20261203\data.zip` và `tmp_selected.zip`.
- Kiểm tra mở được file nén và đủ số file rồi mới xóa.

**Xóa**
- Mã và tài liệu Company X:
  - `company_x/`;
  - `tests/test_company_x.py`, `tests/test_company_x_graph.py`, `tests/test_company_x_workflow.py`,
    `tests/test_company_x_experiments.py`;
  - `docs/company_x_schema.md`, `docs/company_x_workflow_results.md`;
  - `reports/company_x_workflow_comparison.json`.
- Dữ liệu lưu trữ: `data/archive/company_legacy_20261112/`, `data/archive/company_rag_demo_v1_20261112/`.
- Thư mục `data/demo/company_x*` nếu còn.
- Tệp tạm: `tmp/company_rag_expanded_7/`, `tmp/company_rag_expanded_preview.json`,
  `tmp/company_rag_expanded_seed7_metrics.json`, các file `tmp/*.log`, `tmp/setup_audit_node.py`,
  `tmp/update_company_readme.py`.
- Trong code:
  - mục `company_x` và `company_x_workflow_v2` trong `DATASET_SPECS` (`audit_demo/service.py`);
  - lựa chọn `--dataset` tương ứng trong `audit_storage/__main__.py`;
  - các ca Company X trong `data/presentation/audit_cases.json`.
- Trong database: snapshot Company X còn lại trong Neo4j/PostgreSQL, qua một lệnh `audit_storage` có
  bước xác nhận.
- Profile `demo` và `expanded` của `company_rag` sau khi v3 chạy ổn (Phase 1). Viết lại test hồi quy
  cho v3.

**Giữ nguyên:** `external/paper/`, `fb15k_demo/`, `data/demo/corpora/`, `data/private/` của FB15k,
`local_llm/`, model Qwen, runtime Neo4j và Node.

---

## 9. Các Phase và tiêu chí hoàn thành

| Phase | Nội dung | Hoàn thành khi |
|---|---|---|
| **0** | Sao lưu; `git init`; tách `risk_engine/` khỏi `company_x`; dọn dẹp theo mục 8 (trừ profile v1/v2 của `company_rag`); tạo khung `llm_client/` với provider `mock` và `museai` chưa cấu hình. | Bản sao lưu kiểm tra được; mọi test còn lại qua; hash các file `data/demo/corpora/*/summary.json` của FB15k **không đổi**; ứng dụng khởi động được; không còn import `company_x`. |
| **1** | Dữ liệu v3: `plan_v3.json`, `geo_vn_v3.json`, bộ sinh G_src, R(x), P(e), đáp án; import vào PostgreSQL/Neo4j; validator V1–V6. | Validator qua với seed 4242 và 7; sinh lại cho ra cùng byte; báo cáo phân bố đã sinh; bỏ profile v1/v2 và viết lại test. |
| **2** | Risk Engine v3: kiểm tra luật L_k, `qi_match`, `khop_path`, chín phương pháp trên H, lưới x × e × k, các chỉ số ở mục 2.3. | Có `grid_4242.json` và `grid_7.json`; test đơn vị cho luật (có ví dụ 1 và 2 node trung gian, ca qua hub), cho A(m_v) và cho cả hai phương pháp mới; báo cáo H1 trung thực. |
| **3** | Ứng dụng 6 màn hình (mục 7), API mới, vai trò, lưu trữ. | Chạy hết luồng 7 bước trên giao diện với dữ liệu v3; test API và React qua; API thường không trả vi phạm theo từng người, đáp án hay bảng ánh xạ. |
| **4** | Giảm thiểu A–D, utility, quy trình duyệt, kiểm toán lại, cổng phát hành, báo cáo HTML/PDF. | Ít nhất một chiến lược chạy được từ đầu đến cuối và có báo cáo trước/sau; utility và rủi ro hiện cùng lúc; cổng phát hành đọc ngưỡng từ policy. |
| **5** | Nối MuseAI khi người dùng gửi thông tin API: gợi ý phân loại, giải thích bằng chứng, LLM agent (FB15k ca minh họa và tập con v3). | Smoke test thật qua; cache và audit log hoạt động; validator trích dẫn hoạt động; kết quả agent có nhãn provider/model và có bộ kiểm chứng xác định. Nếu chưa có API thì dừng ở trạng thái `pending` và báo cáo. |
| **6** | (Chỉ khi được yêu cầu) RAG/chatbot và Gateway dùng alias theo phiên trong vault. | Theo yêu cầu bổ sung. |
| **7** | Viết lại README; `docs/v3_*.md`; sơ đồ use case, kiến trúc, tuần tự cho luồng kiểm toán và luồng giảm thiểu, thiết kế CSDL (Mermaid); cập nhật tài liệu demo (Minh Hòa, ví dụ L_2 có thật); kịch bản demo 12 phút; kiểm tra giao diện trên trình duyệt kèm ảnh chụp. | Tài liệu khớp với code; ảnh chụp các màn hình ở `reports/v3/screenshots/`; người dùng tự quay video dự phòng. |

---

## 10. Bất biến — không được làm

- Không chỉnh tham số sinh dữ liệu hay ngưỡng dựa trên kết quả chấm. Không chọn seed cho kết quả đẹp.
- Không đưa bảng ánh xạ, answer key hay bảng `evaluation` vào API web thông thường, Neo4j công khai,
  cache công khai, CSV xuất ra, hay prompt LLM.
- Không tạo kết quả LLM giả. Chưa chạy thì ghi `pending`.
- Không gắn nhãn High/Medium/Low khi chưa hiệu chỉnh trên tập validation.
- Không gọi score hay margin là xác suất. Không coi đường đi là bằng chứng chắc chắn.
- Không dùng dữ liệu cá nhân thật. Email chỉ dùng `example.test`. Tên người là hư cấu.
- Không đổi corpus, cache hay cách chấm của FB15k.
- Không xóa gì trước khi bản sao lưu được kiểm tra.
- Không commit `.env`, `.env.storage`, `data/`, khóa vault hay khóa API.
- Không tối ưu rủi ro bằng cách xóa hàng loạt cạnh mà không đo utility.

---

## Phụ lục A — Đơn vị hành chính cấp tỉnh (dùng cho `geo_vn_v3.json`)

Từ 12/6/2025 cả nước có 34 đơn vị hành chính cấp tỉnh (28 tỉnh, 6 thành phố). Chính quyền địa phương
hai cấp (tỉnh, xã) vận hành từ 1/7/2025; cấp huyện không còn. Người dùng sẽ đối chiếu bảng dưới với
văn bản chính thức trước Phase 1.

**11 đơn vị giữ nguyên:** Hà Nội, Huế, Cao Bằng, Điện Biên, Hà Tĩnh, Lai Châu, Lạng Sơn, Nghệ An,
Quảng Ninh, Thanh Hóa, Sơn La.

**23 đơn vị hình thành sau sắp xếp** (tên mới ← các tỉnh/thành cũ):

| Tên mới | Tỉnh/thành cũ (dùng làm `province_alias`) |
|---|---|
| Tuyên Quang | Hà Giang, Tuyên Quang |
| Lào Cai | Yên Bái, Lào Cai |
| Thái Nguyên | Bắc Kạn, Thái Nguyên |
| Phú Thọ | Vĩnh Phúc, Hòa Bình, Phú Thọ |
| Bắc Ninh | Bắc Giang, Bắc Ninh |
| Hưng Yên | Thái Bình, Hưng Yên |
| TP. Hải Phòng | Hải Phòng, Hải Dương |
| Ninh Bình | Hà Nam, Nam Định, Ninh Bình |
| Quảng Trị | Quảng Bình, Quảng Trị |
| TP. Đà Nẵng | Đà Nẵng, Quảng Nam |
| Quảng Ngãi | Kon Tum, Quảng Ngãi |
| Gia Lai | Bình Định, Gia Lai |
| Khánh Hòa | Ninh Thuận, Khánh Hòa |
| Lâm Đồng | Đắk Nông, Bình Thuận, Lâm Đồng |
| Đắk Lắk | Phú Yên, Đắk Lắk |
| TP. Hồ Chí Minh | TP. Hồ Chí Minh, Bà Rịa–Vũng Tàu, Bình Dương |
| Đồng Nai | Bình Phước, Đồng Nai |
| Tây Ninh | Long An, Tây Ninh |
| TP. Cần Thơ | Cần Thơ, Sóc Trăng, Hậu Giang |
| Vĩnh Long | Bến Tre, Trà Vinh, Vĩnh Long |
| Đồng Tháp | Tiền Giang, Đồng Tháp |
| Cà Mau | Bạc Liêu, Cà Mau |
| An Giang | Kiên Giang, An Giang |
