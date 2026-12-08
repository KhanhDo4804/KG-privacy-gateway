# Phase M — Bản phát hành hai khóa và over-masking (MOVE) theo bài báo

Ngày 06/12/2026. **File chỉ đọc**: không chỉnh sửa file này, `docs/CODEX_TASK_v3.md` hay `docs/CODEX_PHASE_R.md`.
Ghi nhận xét, mâu thuẫn và đề xuất vào `reports/v3/phase_M.md`.

Đây là **thay đổi yêu cầu từ người dùng** sau Phase R, không phải chỉnh theo kết quả chấm. Ghi rõ như vậy
trong plan, manifest và báo cáo. Mục tiêu: luồng dữ liệu công ty **giống bài báo nhiều nhất có thể**
(`external/paper/`). Phần nào khác bài báo phải ghi rõ là "mở rộng" và để ở bảng riêng.

---

## 0. Cách làm việc

1. Đọc trước khi sửa code:
   - `AGENTS.md`, file này, `docs/CODEX_PHASE_R.md`, `reports/v3/phase_R.md`;
   - `docs/CODEX_TASK_v3.md`: các mục về môi trường, LLM (mục 6), ranh giới private/public vẫn hiệu lực;
   - `external/paper/README.md`, `corpus/step2_conditional_mask.py`, `corpus/step3_move_leak.py`,
     `baselines/run_non_llm_baselines.py` và các script trong `external/paper/analysis/`.
2. Làm theo **từng Phase M0 → M4**, đúng thứ tự. Hết mỗi Phase:
   - chạy toàn bộ test Python và frontend;
   - viết thêm một mục vào `reports/v3/phase_M.md`: đã làm gì, lệnh kiểm tra lại, số liệu chính, giới hạn;
   - **dừng và chờ người dùng xác nhận**.
3. Không sửa mã trong `external/paper/` (mã upstream giữ nguyên). Chép logic sang code của dự án và ghi nguồn.
4. Quyết định khó đảo ngược không có trong file này (xóa dữ liệu, xóa dữ liệu trong Neo4j/PostgreSQL, thêm
   thư viện mới, gọi dịch vụ trả phí): dừng và hỏi.
5. Không chỉnh bộ sinh, tham số hay ngưỡng theo kết quả chấm. Báo đúng kết quả thu được, kể cả khi dự báo
   ở M0 sai. Không tạo kết quả LLM giả; chưa chạy thì ghi `pending`.

---

## 1. Mô hình mới (thay cho "che hết" L × e)

### 1.1. Giữ nguyên

- G_src (`source.json`) và P(e) của seed 4242 và 7: **giống từng byte** với bản hiện tại.
- FB15k-237: không đổi corpus, cache, kết quả hay cách chấm; hash `summary.json` không đổi.
- Số `ANO_` của mỗi nhân viên: giữ đúng ánh xạ hiện tại (`identity_rows`, cùng phạm vi RNG).

### 1.2. Bản phát hành hai khóa R(x)

Theo bước 2 của bài báo (che theo từng triple):

- **Khóa ẩn danh m_v = `ANO_#####`** chỉ mang 4 quan hệ nhạy cảm: `has_medical_condition`,
  `receives_treatment`, `has_disability_status`, `salary_band`.
- **Khóa định danh c_v = tên nhân viên, giữ nguyên tên.** Không đổi thành `IND_`, `EMP_` hay mã nào khác.
  - `id` của node = `full_name` đúng như trong G_src; `label` = `id`; `key_role = "identified"`.
  - Tên trùng: người có mã nguồn `SRC_` nhỏ nhất giữ đúng tên; người tiếp theo thêm hậu tố `" (2)"`,
    `" (3)"`… Báo số tên trùng trong profile.
  - c_v mang **toàn bộ** quan hệ thường (toàn bộ tập L3 cũ + các quan hệ mới ở mục 2). `reports_to` nối hai
    node tên. Cạnh phân cấp giữ như hiện tại.
- Bản phát hành **không** chứa email, mã `SRC_`, `EMP_`, `PUB_`, `IND_`.
- **Bỏ trục L** và hai corpus `L2_plus_*` khỏi luồng công ty.
- **Thuật ngữ:** over-masking = fact thường bị gán nhầm là nhạy cảm và bị chuyển sang m_v (che thừa).
  Các corpus `L2_plus_*` cũ là lỗi thiếu che; sửa cách gọi trong tài liệu.
- Mục tiêu tấn công: 600 khóa `ANO_`. Ứng viên: 600 node tên. Kẻ tấn công **chỉ có bản phát hành**
  (đúng bài báo). KG công khai chỉ dùng trong thí nghiệm mở rộng ở mục 7.

### 1.3. Luật duy nhất của luồng

> Với mọi nhân viên v: m_v và c_v **không được có node kề chung** (không được nối qua 1 node trung gian).

- Đường vô hướng; node trung gian X có thể là bất kỳ node nào, kể cả node người khác.
- Chỉ đếm theo nghĩa strict. Bỏ `informative`, hub và trục k khỏi luồng này (giữ code cũ trong phần lưu trữ).
- Chạy trong vùng tin cậy (cần đáp án). Lưu cho mỗi người vi phạm: các node X, quan hệ phía m_v và phía c_v,
  cạnh phía m_v có phải cạnh bị chuyển không. Chi tiết chỉ nằm trong `data/private/`; ra ngoài chỉ có số đếm.
- Vi phạm luật không có nghĩa là đã tái định danh; qua luật không chứng minh an toàn. Tách bạch ba mức đo:
  vi phạm luật, khả năng khai thác (ρ), tái định danh xác nhận.

---

## 2. Quan hệ đa liên kết (thay đổi yêu cầu, làm ở M0)

Lý do: cơ chế rò rỉ của bài báo cần một thực thể nối với cùng một người qua **hai quan hệ khác nhau**; khi
một cạnh bị chuyển sang m_v, cạnh kia ở lại c_v và thực thể trở thành cầu nối. Kiểm tra nhanh trên R(L3)
seed 4242 hiện có: **0 cặp** (người, thực thể) có từ 2 quan hệ. Không thêm thì luật gần như luôn bằng 0.

Thêm các quan hệ thường sau, **suy ra xác định từ G_src, không thêm biến ngẫu nhiên**, để G_src giữ nguyên byte:

| Quan hệ | Nguồn trong G_src | Cặp đa quan hệ tạo ra |
|---|---|---|
| `leads_project` | `projects[].leader` | cùng dự án với `works_on_project` |
| `heads_department` | `is_department_head` | cùng phòng với `belongs_to_department` |
| `leads_team` | trưởng nhóm, nếu G_src có; nếu không có thì ghi lại và bỏ | cùng nhóm với `member_of_team` |
| `graduated_year` | `graduation_year`, dùng chung node `YEAR_` | trùng `joined_year` khi vào làm ngay năm tốt nghiệp |
| `works_in_city` | `work_city` (ID tỉnh) | trùng `hometown` khi quê quán là thành phố làm việc |

- Kiểm tra ID dùng chung với P(e) (P(e) đã có `leads_project`, `graduated_year`, `works_in_city`). Nếu kiểu
  node không khớp, dừng và báo.
- Cặp cạnh hai chiều giữa người với người (như `spouse` trong FB15k): M0 đề xuất một quan hệ
  `collaborates_with` lưu hai chiều, suy ra xác định từ G_src, kèm số lượng dự kiến. **Chỉ làm khi người
  dùng duyệt** ở cuối M0.
- Ghi trong `company_rag/plan_v3_2.json` (sao từ `plan_v3_1.json`, kèm lý do thay đổi), hash vào manifest.
  Chốt **trước** khi chấm lần đầu ở M2, sau đó không đổi.
- Báo độ dày đồ thị trước/sau, so với FB15k (corpus `00` của bản tái lập): tỷ lệ đối tượng có ≥ 1 cặp đa
  quan hệ, số cặp trung bình mỗi đối tượng, bậc quan hệ thường trung vị.

---

## 3. Over-masking MOVE (theo bước 3 của bài báo)

Chép logic `step3_move_leak.py` sang code dự án:

- Duyệt đối tượng theo thứ tự `ANO_` đã sắp xếp; RNG xác định theo seed và tên corpus.
- Pool của v: mọi cạnh thường có c_v ở đầu **hoặc** cuối (kể cả `reports_to` của cấp dưới trỏ tới v).
- Số cạnh chuyển = `int(round(n × x))` trên số **cạnh** (không phải số đơn vị); dùng `round` của Python như
  bài báo. Corpus `fixK` chuyển đúng `min(K, n)` cạnh.
- Cặp cạnh hai chiều là một đơn vị, chuyển cùng nhau. Cạnh giữa hai nhân viên chỉ chuyển một lần; bên xét sau
  bỏ qua và đếm số va chạm.
- **MOVE, không COPY:** thay đầu mút c_v của cạnh bằng m_v.
- Corpus: `00`, `05`, `10`, `15` (rút độc lập), `15_nested` (giữ mọi cạnh đã chuyển của `10`, chỉ bù thêm),
  `fix1`, `fix2`, `fix3`.
- Kiểm tra như bài báo: tổng số triple không đổi; cạnh nhạy cảm không đổi; không cặp hai chiều nào bị tách;
  `15_nested` ⊇ `10`; `00` không có quan hệ thường nào trên `ANO_`.
- `move_events` (corpus, đối tượng, triple trước, triple sau, kế thừa hay không) **chỉ lưu trong
  `data/private/`**. Ra ngoài chỉ có số tổng hợp: số cạnh đã chuyển theo quan hệ, histogram số cạnh chuyển
  mỗi người, số va chạm.
- Lưu ý: bậc quan hệ thường trung vị hiện là 18, nên ở 5% phần lớn người chỉ bị chuyển 1 cạnh. Báo histogram
  thực tế; không đổi cách làm tròn.

---

## 4. Tấn công và số đo (giống bài báo)

- **Đúng 9 phương pháp không dùng LLM của bài báo**: Common Neighbors, Jaccard, Adamic–Adar, Resource
  Allocation, Weighted Anchor, Personalized PageRank, chọn ngẫu nhiên toàn cục, chọn ngẫu nhiên hai bước,
  khớp đường quan hệ. Dùng cùng cài đặt đang dùng cho FB15k (`fb15k_demo/baselines.py` /
  `risk_engine/scoring.py`); kiểm tra danh sách khớp bài báo.
- `qi_match` và `khop_path` **không** nằm trong luồng này.
- Chấm strict top-1: đáp án đúng phải là ứng viên duy nhất có điểm cao nhất; hòa điểm hoặc không trả lời là
  trượt.
- Mỗi ô (seed, corpus): số đối tượng; vi phạm luật (số và %); mỗi phương pháp: hits, answered, ρ kèm khoảng
  tin cậy Wilson 95%, coverage, precision, MRR; precision theo coverage của các câu trả lời có margin cao nhất
  (như `analysis/precision_coverage.py`); số fact nhạy cảm lộ qua tái định danh đúng; utility.
- **Utility:** tỷ lệ fact thường giữ nguyên trên c_v; các truy vấn nghiệp vụ trong plan. Truy vấn cần nối
  nhạy cảm × thường (ví dụ nhóm bệnh theo phòng) **không trả lời được** trong mô hình hai khóa: báo rõ là
  không trả lời được, không gán sai số giả.
- **Tác nhân LLM:** đi qua `llm_client`, theo giao thức bài báo (closed book, nhiệt độ 0, tối đa 5 vòng, 150
  triple ban đầu, ≤ 25 triple mỗi vòng, có derivation, được từ chối). Chỉ chạy dry-run trừ khi người dùng
  cấu hình khóa; kết quả chưa có ghi `pending`. Áp 4 tiêu chí kiểm tra và bộ kiểm chứng xác định của bài báo
  cho mọi câu trả lời đúng.
- CLI gợi ý: `python -m risk_engine twokey build|rules|grid|analysis|mitigate --seed <s> --corpus <c>`.

---

## 5. Phân tích như bài báo (M2)

| Phân tích | Theo script của bài báo |
|---|---|
| Bảng chính theo x, kèm Wilson CI | `extract_paper_data.py` |
| Mức lộ theo số cạnh thực sự bị chuyển và theo độ kết nối | `multivariate_analysis.py` |
| Mức lộ khi số cạnh chuyển cố định (`fix1`–`fix3`) | `fixed_leak.py` |
| `10` so với `15_nested` so với `15` (lồng nhau vs rút độc lập) | phần nested của bài báo |
| Precision theo coverage | `precision_coverage.py` |
| Các ca trúng ở `00` (dự báo 0, giải thích nếu khác) | `zero_leak_hits.py` |
| Bản phát hành dựng lại không có `salary_band`; đối tượng chỉ còn người có fact y tế/khuyết tật | `net_worth_sensitivity.py` |
| Mức lộ theo loại quan hệ bị chuyển | — |

- Thêm bảng đối chiếu với số của bài báo trên FB15k, ghi rõ **không so trực tiếp được**.
- Hồi quy cần `statsmodels`. Nếu chưa có trong `requirements-lock.txt`, dừng và hỏi trước khi thêm.

---

## 6. Dự báo chốt trước khi chấm (viết ở M0)

- `00`: 0 vi phạm; các phương pháp cấu trúc không trả lời (đồ thị nhạy cảm và đồ thị tên rời nhau); chỉ hai
  control ngẫu nhiên có thể trúng do may mắn.
- Vi phạm và ρ tăng theo x và theo K của `fixK`.
- Không có quan hệ đa liên kết thì vi phạm gần 0 ở mọi x.

Báo kết quả đúng như thu được.

---

## 7. Thí nghiệm mở rộng: cận trên khi kẻ tấn công có KG công khai (M2)

- Gộp **theo đáp án**, chỉ trong evaluator: mọi hồ sơ `PUB_` có `employee_id` = v được gộp vào node tên c_v
  (dùng `evaluation.public_identity`). Hồ sơ người ngoài giữ nguyên là node riêng.
- Đồ thị H*(x, e) = R(x) ∪ P(e) đã gộp, với e ∈ {`low`, `mid`, `high`}. e = `none` chính là phần chính.
- Chạy lại luật và 9 phương pháp. Phân rã vi phạm theo kênh công khai đã đóng góp anchor.
- Ghi rõ trên mọi bảng: "**cận trên — giả định kẻ tấn công khớp mọi hồ sơ công khai đúng người**". Không trộn
  với bảng chính.
- Bảng gộp chỉ nằm trong `data/private/`.
- **Không** làm gộp theo tên. Ghi ở mục "hướng phát triển" với lý do: kết quả phụ thuộc thiết kế bộ gộp, bị
  lẫn với x (c_v mất thuộc tính khi x tăng), và bài báo không dùng tên làm cầu nối.

---

## 8. Giải pháp (M3)

Áp lên corpus `15` và `fix3`, cả hai seed. Mỗi giải pháp: tạo phiên bản phát hành mới, kiểm toán lại (luật,
9 phương pháp, lộ thuộc tính, utility), so trước/sau. Mọi thay đổi ở trạng thái **đề xuất** cho đến khi
Steward duyệt.

**Sửa trên bản phát hành**

| # | Giải pháp | Cách làm |
|---|---|---|
| A | Sửa nhãn | Trả mọi fact thường từ `ANO_` về c_v (dùng danh sách của G). Kiểm tra kết quả trùng từng byte với `00`. |
| B | Lược bỏ | Xóa mọi fact thường trên `ANO_`. |
| C | Tách khóa thực thể phía `ANO_` | Thực thể thường kề `ANO_` dùng ID riêng (ví dụ tiền tố `MSK_`), không nối vào phân cấp. Giá trị nhạy cảm giữ nguyên. |
| D | Tổng quát hóa phía `ANO_` | Đổi giá trị trên `ANO_` lên cấp cha theo phân cấp trong plan (xã → tỉnh, kỹ năng → nhóm kỹ năng, năm → khoảng 3 năm, nhóm → phòng). Quan hệ không có phân cấp giữ nguyên và báo ra. |
| E | Lược bỏ anchor hiếm | Chỉ xóa cạnh thường trên `ANO_` trỏ tới anchor có số node tên kề ≤ ngưỡng trong policy. |

**Phát hiện lỗi trước khi phát hành**

| # | Giải pháp | Cách làm |
|---|---|---|
| G | Kiểm tra schema | Không cần đáp án: gắn cờ mọi quan hệ thường trên `ANO_`. Đo offline độ chính xác và độ phủ so với `move_events`. Ghi rõ: trong mô phỏng tên quan hệ được giữ nên G bắt 100%; thực tế lỗi có thể ở mức giá trị. |
| H | Kiểm tra mẫu nhãn | Lấy mẫu phân tầng một số fact (cỡ mẫu chốt trong plan), người duyệt mô phỏng bằng `move_events`, ước lượng tỷ lệ gán nhầm kèm Wilson CI. Báo cỡ mẫu cần để phát hiện x = 5%, 10%, 15%. |
| I | Cổng kiểm toán | Cổng phát hành của luồng này đọc ngưỡng từ policy: 0 vi phạm luật, 0 cờ schema, ngưỡng utility. Chỉ phát hành khi đạt và đã duyệt. |

**Ngoài dữ liệu**

| # | Giải pháp | Cách làm |
|---|---|---|
| J | Khuyến nghị quản trị | Từ phân rã theo kênh ở mục 7, sinh gợi ý cho doanh nghiệp (trang Đội ngũ, hồ sơ nghề nghiệp…). Ghi rõ là gợi ý quản trị dựa trên kênh mô phỏng. |
| K | Bảng số liệu tổng hợp | Với truy vấn nghiệp vụ cần nối nhạy cảm × thường, phát hành bảng tổng hợp tính trên G_src, ngưỡng ô tối thiểu trong policy (đề xuất 5), che ô nhỏ. Đo sai số so với G_src. Bảng không đưa vào đồ thị. |

- **Không làm** cạnh mồi (thêm cạnh giả) trừ khi người dùng yêu cầu.
- Xếp hạng A–E theo Δrủi ro / Δutility và chế độ chọn tham lam như R8 (`risk_engine/ablation.py`). Mỗi đề
  xuất ghi lý do bằng số liệu.
- Mọi ngưỡng (E, H, I, K) khai báo trong `plan_v3_2.json` ở M0, trước khi chấm.
- Thêm phần "Giải pháp" vào báo cáo HTML/PDF.

---

## 9. Validator (M1, trong `validate_data.py --profile v3`)

- **W1:** ở `00`, `ANO_` chỉ có quan hệ nhạy cảm; 0 vi phạm luật.
- **W2:** bản phát hành không chứa email, `SRC_`, `EMP_`, `PUB_`, `IND_`; đúng 600 `ANO_` và 600 node tên
  duy nhất, mỗi nhân viên đúng một node tên.
- **W3:** các kiểm tra MOVE ở mục 3.
- **W4:** sinh lại cùng seed, plan và code ra cùng byte; manifest ghi SHA-256 từng file và hash plan.
- **W5:** G_src và P(e) giống từng byte bản lưu; hash `summary.json` của FB15k không đổi.
- **W6:** profile `reports/v3/two_key_profile_<seed>.json`: độ dày đồ thị, histogram cạnh bị chuyển, số tên
  trùng. Chỉ để mô tả, không dùng để chỉnh tham số.

---

## 10. Giao diện, tài liệu, kết quả cũ

**Giao diện (M4)**
- Knowledge Graph: chọn corpus (`00`…`fix3`); chế độ "Chỉ bản phát hành (theo bài báo)" hoặc "Cận trên có KG
  công khai" kèm chọn e. Màu khác nhau cho `ANO_`, node tên, thực thể, `PUB_`. Tô cạnh thường nằm trên
  `ANO_` (kết quả G, không cần đáp án).
- Đánh giá rủi ro: ρ theo x cho từng phương pháp, kèm CI; vi phạm luật theo x; bảng đối chiếu bài báo.
- Nguồn rủi ro và giảm thiểu: theo mục 8; luồng duyệt và kiểm toán lại như Phase R.
- Bỏ lựa chọn L và trục e kiểu cũ khỏi luồng công ty.
- API thông thường không trả `move_events`, bảng gộp, ánh xạ `ANO_` ↔ tên hay đường vi phạm theo từng người.
  Có test chặn. Gói hiện danh tính (`reveal`) dựng lại cho dữ liệu mới.

**Tài liệu**
- Cập nhật `AGENTS.md` (khóa `ANO_` = m_v, node tên = c_v, `PUB_` chỉ ở thí nghiệm mở rộng, `IND_` chỉ của
  FB15k), `docs/company_v3.md`, `docs/audit_workflow_v3.md`, `README.md`.

**Kết quả cũ (M1)**
- Chuyển lưới, báo cáo, cache, nguồn rủi ro và các phiên bản theo trục L × e vào
  `reports/v3/superseded_full_mask/` và `data/superseded_full_mask/`, kèm README một dòng. Không xóa.
- Snapshot cũ trong Neo4j/PostgreSQL: không xóa; hỏi nếu cần dọn.

---

## 11. Các Phase và điều kiện hoàn thành

| Phase | Nội dung | Dừng khi |
|---|---|---|
| M0 | Chẩn đoán độ dày đồ thị (trước/sau thêm quan hệ, so FB15k); viết `plan_v3_2.json` (quan hệ mới, corpus, tham số MOVE, ngưỡng policy cho E/H/I/K); đề xuất `collaborates_with`; chốt dự báo mục 6 | Có báo cáo M0; chờ duyệt |
| M1 | Sinh R(x) và `move_events`; validator W1–W6; nạp Neo4j theo (seed, corpus, hash); chuyển kết quả cũ | Validator qua cả hai seed |
| M2 | Lưới seed × corpus; phân tích mục 5; thí nghiệm mở rộng mục 7 | Có `reports/v3/two_key_grid_<seed>.json` cho cả hai seed |
| M3 | Giải pháp A–K, xếp hạng, báo cáo HTML/PDF | Có bảng trước/sau cho mọi giải pháp; ít nhất một đề xuất được duyệt và kiểm toán lại |
| M4 | Giao diện, tài liệu, báo cáo tổng | Mọi điều kiện dưới đây |

**Hoàn thành khi:**
- Validator qua; lưới và phân tích có cho cả hai seed; bảng chính đúng định dạng bài báo.
- Luồng 7 bước chạy trên giao diện với corpus `15`.
- Không có đáp án, `move_events` hay bảng gộp trong API, cache công khai hay prompt LLM.
- Mọi test Python và frontend qua; hash `summary.json` của FB15k không đổi.
- Viết xong `reports/v3/phase_M.md` rồi **dừng chờ xác nhận**.
