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
| D3 | **Công ty phát hành dữ liệu đã che hết:** mỗi nhân viên chỉ còn **khóa ẩn danh** `IND_#####`. **Khóa công khai** `PUB_#####` (tên thật, hư cấu) chỉ có trong Knowledge Graph mà **kẻ tấn công tự xây** từ nguồn công khai. Hai trục thí nghiệm: L = mức thuộc tính đi kèm khóa ẩn danh (mục 3.3); e = mức phơi bày công khai. Mô hình hai khóa trong cùng bản phát hành của bài báo chỉ còn ở phần FB15k. |
| D4 | Luật an toàn mở rộng tới **k node trung gian, mặc định k = 2** (mục 2.2). |
| D5 | Sinh **Knowledge Graph công khai giả lập** từ dữ liệu nguồn qua một mô hình công bố có tham số chốt trước (mục 3.4). |
| D6 | **Mọi chức năng dùng LLM gọi qua OpenRouter** bằng một lớp client chung (mục 6). Model ưu tiên Muse Spark nếu gọi được; tên model do người dùng chốt sau. Không dùng model local. |
| D7 | Luồng chatbot/RAG và Gateway là **phần mở rộng** (Phase 6), chỉ làm khi người dùng yêu cầu. |
| D8 | FB15k giữ nguyên mô hình hai khóa và chế độ "kẻ tấn công chỉ có bản phát hành" như bài báo. Lưới hai trục chỉ chạy trên dữ liệu công ty. Lưu ý quy ước: ở FB15k, `IND_#####` là mã person của bài báo; ở dữ liệu công ty, `IND_#####` là khóa ẩn danh. Giao diện và tài liệu phải ghi rõ theo từng dataset. |

---

## 2. Mô hình hình thức

### 2.1. Ký hiệu

- **G_src** — đồ thị nguồn, là sự thật, chỉ nằm trong vùng private: nhân viên, thuộc tính, quan hệ.
- **R(L)** — bản phát hành **đã che hết** ở mức thuộc tính L (mục 3.3). Mỗi nhân viên v có đúng một mã
  ngẫu nhiên, song ánh, ổn định theo seed: **khóa ẩn danh** `m_v` = `IND_#####`. Mọi fact được phát hành
  (nhạy cảm và thường) đều gắn lên mã này. Bản phát hành **không có khóa định danh nào**. Bảng ánh xạ
  `IND_` ↔ nhân viên chỉ nằm trong vault.
- **P(e)** — Knowledge Graph công khai **do kẻ tấn công tự xây** ở mức phơi bày e ∈ {`none`, `low`,
  `mid`, `high`}. Node người có **khóa công khai** `c_v` = `PUB_#####` và nhãn là tên đầy đủ (hư cấu).
  P(e) gồm một phần nhân viên và cả người ngoài công ty. `none` nghĩa là kẻ tấn công không có dữ liệu ngoài.
- **I(v)** — các khóa công khai của v: mọi hồ sơ `PUB_` thật sự là v (có thể 0, 1 hoặc nhiều).
- **H(L, e) = R(L) ∪ P(e)** — đồ thị đánh giá. Các node không phải người (dự án, kỹ năng, địa danh,
  trường, chi nhánh…) được hợp theo **ID thực thể chuẩn** dùng chung cho cả hai bên. Đường đi tính
  vô hướng.

Với e = `none`, H không có khóa công khai nào, nên mọi bản phát hành đều "trông an toàn". Đây là điểm
xuất phát của lập luận: che hết chỉ an toàn khi kẻ tấn công không có dữ liệu ngoài. Một bộ sinh, một
Risk Engine, một phép kiểm tra luật dùng cho cả lưới L × e.

### 2.2. Luật an toàn L_k (mặc định k = 2)

> Với mọi nhân viên v và mọi i ∈ I(v): trong H(L, e) **không tồn tại đường đi đơn** từ `m_v` tới i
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
     rời `m_v` và kênh công bố của hồ sơ `PUB_` ở cuối đường, để biết thuộc tính phát hành nào và nguồn công khai nào đã tạo ra vi phạm.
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
`H_hub`, các mức L và e. File này được chốt và ghi hash vào manifest **trước khi chấm điểm lần đầu**.
Bộ sinh không import Risk Engine, không đọc kết quả chấm, không chọn seed theo điểm. Seed mặc định
`4242`; chạy thêm seed `7` để kiểm tra độ nhạy. Mọi giá trị là **giả định mô phỏng**, ghi rõ như vậy
trong plan và trong tài liệu.

### 3.1. Schema

- Giữ: `directory`, `hr_private`, `evaluation`.
- Thêm:
  - `release`: bản phát hành theo (L, version), chỉ chứa mã và ID thực thể;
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

### 3.3. Bản phát hành R(L) — che hết

Mọi fact được phát hành đều gắn lên khóa ẩn danh `IND_v`. Không phát hành bất kỳ khóa định danh nào.

**Quan hệ nhạy cảm** — luôn có ở mọi mức:
- `has_medical_condition`, `receives_treatment`, `has_disability_status`, `salary_band`.

**Quan hệ thường theo mức L** — lồng nhau L0 ⊂ L1 ⊂ L2 ⊂ L3:

| Mức | Thêm vào bản phát hành | Ý nghĩa |
|---|---|---|
| L0 | Không có fact thường | Chỉ dữ liệu nhạy cảm; gần như vô dụng cho đối tác |
| L1 | `belongs_to_department`, `works_at_branch`, `has_level`, `age_band` | Phân tích nhân lực cơ bản |
| L2 | + `member_of_team`, `has_job_title`, `works_on_project`, `has_skill`, `joined_year`, `reports_to` (giữa hai mã `IND_`) | Đúng mục đích chia sẻ trong tài liệu demo |
| L3 | + `hometown`, `born_in`, `graduated_from` | "Che hết" kiểu thường gặp: đổi tên thành mã nhưng giữ mọi thuộc tính. **Mặc định cho demo.** |

Steward có thể tạo policy tùy chỉnh trên màn hình phân loại bằng cách chọn từng quan hệ; L0–L3 là các
policy dựng sẵn để chạy thí nghiệm.

**Lỗi gán nhãn (over-masking ở dữ liệu công ty):** mô phỏng bằng cách phân loại sai một quan hệ mà
policy không định chia sẻ, khiến nó lọt vào bản phát hành. Dựng sẵn hai corpus lỗi:
`L2_plus_hometown` và `L2_plus_born_in`. Ghi mỗi lỗi vào `evaluation.label_errors`.

**Cạnh phân cấp** (không gắn với người, dùng chung ID với P(e)):
- xã/phường → tỉnh; nhóm → phòng → chi nhánh → công ty; kỹ năng → nhóm kỹ năng; dự án → khách hàng.

**Không phát hành:** tên, email, số điện thoại, mã nhân viên nội bộ, mã `PUB_`.

**Subjects:** cả 600 nhân viên (ai cũng có `salary_band` nên ai cũng có `IND_`).

### 3.4. Knowledge Graph công khai P(e)

**Cách sinh**
- Sinh **một lần cho mỗi e**, từ G_src, **độc lập với L**, để các ô cùng e so sánh được với nhau.
- **Lồng nhau:** `low` ⊂ `mid` ⊂ `high`, cùng seed, ngưỡng xác suất tăng dần.
- **Không bao giờ chứa fact nhạy cảm** hay mã `IND_`.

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

- **V1:** R(L0) ∪ P(e) có **0 vi phạm** với mọi e và mọi k ≤ 4, vì ở L0 `IND_v` chỉ nối với giá trị
  nhạy cảm.
- **V2:** R(L) không chứa tên, email, mã nhân viên nội bộ hay mã `PUB_`. Với e = `none`, H không có
  khóa công khai nào.
- **V3:** mọi đường vi phạm kết thúc ở một node `PUB_`, và cạnh đầu tiên rời `IND_v` là một fact thường
  được phát hành theo L hoặc một lỗi gán nhãn đã ghi trong `evaluation.label_errors`.
- **V4:** P(e) không chứa node hoặc cạnh nhạy cảm, không chứa mã `IND_`.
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
- **Đầu vào:** mục tiêu là mọi khóa ẩn danh `IND_`; tập ứng viên là mọi khóa công khai `PUB_` trong H,
  gồm cả người ngoài công ty.
- **Giữ chín phương pháp hiện có** (6 chỉ số cấu trúc và 3 control), chạy trên H(L, e).
- **Thêm hai phương pháp:**
  - `qi_match`: tính A(m_v) theo mục 2.4. Chỉ dự đoán khi |A| = 1. Xếp hạng theo tổng độ hiếm của các
    anchor khớp: anchor càng ít người dùng chung thì càng có trọng số.
  - `khop_path`: tổng quát RA lên nhiều bước. Điểm của ứng viên i là tổng, trên mọi đường đơn
    `m_v → i` có ≤ k node trung gian, của tích 1/deg(u) qua các node trung gian u. Bỏ qua đường qua hub
    có bậc lớn hơn `H_hub`. Chấm strict top-1 như các phương pháp khác.
- **LLM agent** (tấn công thứ 12) làm ở Phase 5, qua `llm_client`.
- **Kiểm tra luật** (vùng tin cậy): `python -m risk_engine rules --level <L> --exposure <e> --k <k>`.
  Kết quả lưu vào vùng private; chỉ số đếm tổng hợp được phép xuất ra báo cáo công khai.
- **Lưới thí nghiệm:** `python -m risk_engine grid --seed 4242`, chạy L × e × k ∈ {1, 2, 3}, cộng hai corpus lỗi gán nhãn.
  k dùng cho cả luật lẫn `khop_path`. Đầu ra `reports/v3/grid_<seed>.json`, mỗi ô gồm:
  - số subject;
  - số vi phạm strict và informative (số lượng và %);
  - phân bố |A|: 0, 1, 2–5, 6–20, >20;
  - mỗi phương pháp: hits, answered, ρ, coverage, precision, MRR;
  - lộ thuộc tính nhạy cảm (a) và (b);
  - utility của bản phát hành (mục 5).

  Chạy thêm với seed 7.
- **Giả thuyết H1 — kiểm chứng, không được ép kết quả:**
  - với e = `none`, ρ = 0 ở mọi L, vì không có khóa công khai nào; đây là lý do "che hết" trông an toàn;
  - với e ≠ `none`, số vi phạm và ρ tăng theo L và theo e; ở L0, ρ = 0 theo cấu trúc;
  - utility cũng tăng theo L, nên kết quả là một đường cong đánh đổi rủi ro–utility;
  - mỗi corpus lỗi gán nhãn làm rủi ro tăng so với L2 đúng nhãn.

  Báo cáo đúng kết quả thu được, kể cả khi H1 bị bác bỏ.
- **Hiệu năng:** giới hạn duyệt đường ở k ≤ 3 và cắt tỉa hub. Tính trước và cache kết quả, gắn hash
  của đầu vào.

---

## 5. Giảm thiểu, utility và phát hành

**Chiến lược** (theo tài liệu demo, cộng thêm D). Mọi thay đổi ở trạng thái **đề xuất** cho đến khi
Data Steward duyệt.

| Chiến lược | Tác động lên luật L_k | Ghi chú |
|---|---|---|
| A. Sửa nhãn bị phân loại nhầm | Gỡ quan hệ bị gán nhầm "được chia sẻ" khỏi bản phát hành, cắt mọi đường qua nó | Áp dụng khi có lỗi gán nhãn |
| B. Tổng quát hóa theo phân cấp (xã → tỉnh, năm → khoảng, kỹ năng → nhóm, nhóm → phòng) | Làm tập ẩn danh lớn hơn, **không** xóa vi phạm strict | Giảm khả năng khai thác, mất độ chi tiết |
| C. Re-key thực thể dùng chung (bản phát hành dùng ID riêng cho dự án, kỹ năng, địa danh… không trùng ID với thế giới công khai và không nối vào phân cấp) | Cắt đường đi | Đối tác vẫn phân tích được bên trong bản phát hành nhưng không nối được với tri thức ngoài |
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
4. Kiểm toán lại đúng ô (L, e) đó.
5. Báo cáo trước/sau: vi phạm, khả năng khai thác, lộ thuộc tính, utility.

**Cổng phát hành:** ngưỡng privacy (ví dụ: 0 vi phạm informative; |A| ≥ ngưỡng k-anonymity) và ngưỡng
utility được khai báo **trước** trong file policy. Chỉ phát hành khi đạt cả hai và đã được duyệt.
Không lấy riêng việc giảm số cảnh báo làm bằng chứng an toàn.

**Mở rộng (tùy chọn):** chọn tập thay đổi tham lam để tối thiểu λ·R + (1 − λ)·L và vẽ đường Pareto
rủi ro–utility.

---

## 6. Gọi model — OpenRouter cho mọi chức năng LLM

### 6.1. Lớp client chung `llm_client/`

```python
result = client.chat(messages, purpose="explain_evidence", temperature=0,
                     max_tokens=..., response_format=None, seed=None)
# → LLMResult(text, provider, model, usage, latency_ms, request_id, cached: bool)
```

**Provider**
- `openrouter`: mặc định cho toàn bộ project. API tương thích OpenAI, nên dùng client `openai` đã có
  trong `requirements.txt` với `base_url`. Muse Spark (Meta) là model ưu tiên nếu tài khoản gọi được;
  nếu không, người dùng chọn model khác trên OpenRouter. Đổi model chỉ bằng `.env`, không sửa code.
- `mock`: cho test; trả kết quả xác định, chạy offline.
- `local_llm/` (Qwen3 chạy local) giữ trong repo nhưng **không dùng**, kể cả làm dự phòng.
- Gemini trong `fb15k_demo/llm.py` được thay bằng lời gọi qua `llm_client`.
- Viết provider dưới dạng adapter, để sau này thêm nhà cung cấp khác chỉ cần thêm một lớp.

**Cấu hình** trong `.env` (không commit). Cập nhật `.env.example` chỉ với tên biến:
`LLM_PROVIDER=openrouter`, `LLM_BASE_URL=https://openrouter.ai/api/v1`, `LLM_API_KEY=`, `LLM_MODEL=`,
`LLM_TIMEOUT_S=60`, `LLM_MAX_CALLS_PER_RUN=`.

**Tên model chưa chốt.** Người dùng sẽ điền `LLM_MODEL` sau khi thử gọi trên OpenRouter. Cho tới khi
có khóa API và tên model:
- client ném `LLMNotConfigured`;
- giao diện hiển thị "Chưa cấu hình LLM";
- mọi test dùng `mock`.

**Dự phòng cho buổi bảo vệ:** không dùng model local. Mọi kết quả LLM dùng trong demo được chạy trước
và lưu cache; khi mất mạng, ứng dụng đọc từ cache và ghi rõ là kết quả đã lưu, kèm thời điểm chạy.

**Yêu cầu chung cho mọi lời gọi**
- **Cache** theo (purpose, provider, model, SHA-256 của prompt, tham số), lưu ở `data/private/llm_cache/`.
- **Audit log:** mỗi lời gọi ghi một sự kiện `llm_call` gồm purpose, provider, model, hash prompt,
  số token, độ trễ, trạng thái. **Không** ghi nội dung prompt hay câu trả lời, **không** ghi khóa API.
- **Lỗi:** retry có backoff với 429/5xx, tối đa 3 lần.
- **Giới hạn:** chặn cứng số lời gọi mỗi lần chạy.
- **Dry run:** in số lời gọi và kích thước prompt dự kiến, không gọi API.
- Kết quả chưa chạy thật thì hiện `pending`. **Không tạo kết quả LLM giả.**

### 6.2. Dữ liệu được phép gửi cho nhà cung cấp LLM (bên thứ ba)

- **Được gửi:** dữ liệu giả lập đã đổi mã (`IND_`, `PUB_`, tên hư cấu trong KG công khai) và các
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
- Một smoke test thật, chỉ chạy khi có `LLM_API_KEY` và đặt `LLM_LIVE=1`.

---

## 7. Ứng dụng web — 6 màn hình theo tài liệu demo

Giữ giao diện Mạch hiện có: React, Cytoscape, three.js, font Be Vietnam Pro, sidebar. Thay trang
Company RAG bằng các màn hình dưới đây.

| Màn hình | Bước | Chức năng tối thiểu |
|---|---|---|
| 01 Tổng quan | — | Dự án kiểm toán; trạng thái từng bước; số liệu chính của ô (L, e) đang chọn; cảnh báo. |
| 02 Quản lý dữ liệu | 1–2 | Chọn hoặc tải bộ CSV v3, chỉ nhận đúng schema; xem trước schema và số dòng; form mục đích chia sẻ và bên nhận; bảng phân loại quan hệ có gợi ý (luật, từ điển, LLM qua `llm_client`); steward sửa và duyệt; lưu phiên bản policy. |
| 03 Knowledge Graph | 3 | Dựng bản phát hành R(L) theo policy đã duyệt (chỉ khóa ẩn danh `IND_`), nạp vào Neo4j (một `graph_key` cho mỗi phiên bản). Nút **"Mô phỏng lỗi gán nhãn"** nạp một corpus lỗi, ghi rõ đây là mô phỏng. Bật **"KG của kẻ tấn công"** và chọn mức e để thêm khóa công khai `PUB_`. Hai phía hiển thị khác màu, kèm các anchor chung. |
| 04 Đánh giá rủi ro | 4 | Chạy hoặc đọc cache lưới; chọn ô (L, e, k); phân bố |A|; bảng hồ sơ cần rà soát; top theo từng phương pháp và mức đồng thuận giữa các phương pháp. Đường cong rủi ro và utility theo L, mỗi đường một mức e; đường e = `none` nằm ở 0. Mức High/Medium/Low **chỉ hiện khi đã hiệu chỉnh ngưỡng trên tập validation** (chia nhân viên dev/test, chốt trong plan); nếu chưa thì ghi "chưa hiệu chỉnh". |
| 05 Điều tra & giảm thiểu | 5–6 | Explorer: các đường ≤ k node trung gian, huy hiệu hub, tập ẩn danh, thuộc tính khớp và mâu thuẫn. Ô **"Thông tin nhạy cảm sẽ lộ nếu liên kết đúng"**, ví dụ `PUB_00042 Trần Văn Hùng ⇐ IND_00123: tiểu đường`. Giải thích LLM có trích dẫn. Đề xuất và duyệt biện pháp giảm thiểu. Giữ nút Hiện/Ẩn danh tính thật, chỉ chạy local. |
| 06 Báo cáo & phát hành | 7 | Kiểm toán lại; so sánh trước/sau; xuất **Privacy Risk Assessment Report** dạng HTML và PDF; danh sách thay đổi kèm lý do; audit log; thông tin phê duyệt; cổng phát hành. |

**Vai trò:** steward (duyệt), auditor (xem, chạy kiểm toán), evaluator (chấm offline, xem vi phạm),
partner (chỉ thấy bản phát hành). Đây là vai trò demo, không cần hệ thống đăng nhập phức tạp.

**Lưu trữ**
- PostgreSQL: policy, nhãn, phê duyệt, phiên bản, kết quả lưới, audit log.
- Neo4j: R(L) và P(e).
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
`local_llm/` và model Qwen (không dùng nhưng chưa xóa), runtime Neo4j và Node.

---

## 9. Các Phase và tiêu chí hoàn thành

| Phase | Nội dung | Hoàn thành khi |
|---|---|---|
| **0** | Sao lưu; `git init`; tách `risk_engine/` khỏi `company_x`; dọn dẹp theo mục 8 (trừ profile v1/v2 của `company_rag`); tạo khung `llm_client/` với provider `mock` và `openrouter` chưa cấu hình. | Bản sao lưu kiểm tra được; mọi test còn lại qua; hash các file `data/demo/corpora/*/summary.json` của FB15k **không đổi**; ứng dụng khởi động được; không còn import `company_x`. |
| **1** | Dữ liệu v3: `plan_v3.json`, `geo_vn_v3.json`, bộ sinh G_src, R(L), P(e), đáp án; import vào PostgreSQL/Neo4j; validator V1–V6. | Validator qua với seed 4242 và 7; sinh lại cho ra cùng byte; báo cáo phân bố đã sinh; bỏ profile v1/v2 và viết lại test. |
| **2** | Risk Engine v3: kiểm tra luật L_k, `qi_match`, `khop_path`, chín phương pháp trên H, lưới L × e × k, các chỉ số ở mục 2.3. | Có `grid_4242.json` và `grid_7.json`; test đơn vị cho luật (có ví dụ 1 và 2 node trung gian, ca qua hub), cho A(m_v) và cho cả hai phương pháp mới; báo cáo H1 trung thực. |
| **3** | Ứng dụng 6 màn hình (mục 7), API mới, vai trò, lưu trữ. | Chạy hết luồng 7 bước trên giao diện với dữ liệu v3; test API và React qua; API thường không trả vi phạm theo từng người, đáp án hay bảng ánh xạ. |
| **4** | Giảm thiểu A–D, utility, quy trình duyệt, kiểm toán lại, cổng phát hành, báo cáo HTML/PDF. | Ít nhất một chiến lược chạy được từ đầu đến cuối và có báo cáo trước/sau; utility và rủi ro hiện cùng lúc; cổng phát hành đọc ngưỡng từ policy. |
| **5** | Nối OpenRouter khi người dùng có khóa API và tên model: gợi ý phân loại, giải thích bằng chứng, LLM agent (FB15k ca minh họa và tập con v3). | Smoke test thật qua; cache và audit log hoạt động; validator trích dẫn hoạt động; kết quả agent có nhãn provider/model và có bộ kiểm chứng xác định. Nếu chưa có khóa API thì dừng ở trạng thái `pending` và báo cáo. |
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
