# Phase FM · Thang Fix hai bước cho bản che hết

Ngày 12/12/2026. Thang Fix được chấm theo cổng che hết đã chốt trước khi chạy. Lần chạy không đổi bộ sinh dữ
liệu hay KG công khai.

> **Cổng đã đổi sau khi xem kết quả.** Cùng ngày, **sau khi đã thấy kết quả dưới đây**, người dùng chốt một cổng
> mới cho bản che hết: cổng theo % (mục [Cổng theo %](#cổng-theo-)). Theo cổng mới, cả hai seed **Đạt sau bước 1**.
> Vì cổng mới được chọn sau khi đã thấy số, kết quả Đạt **không phải** kết quả của một phép thử đặt trước. Mục
> "Kết luận" ngay dưới đây là kết luận theo cổng đặt trước, giữ nguyên để đối chiếu.

## Kết luận theo cổng đặt trước

**Chưa đạt ở cả hai seed.** Ở mức vừa (mức chính), sau bước 1 và sau bước 2, phương pháp cấu trúc mạnh nhất
(PPR) vẫn đoán đúng nhiều hơn kỳ vọng đoán ngẫu nhiên hai bước khoảng 2,7–3,2 lần. Phần truy vấn của cổng
thì đạt ở mọi bản. Theo quy tắc đã chốt, bản che hết sau Fix ghi **Chưa đạt** và không nới ngưỡng.

Fix vẫn giảm rủi ro rất nhiều. Ở seed 4242 mức vừa, số người bị nối đúng giảm từ 196 xuống 25 sau bước 1,
rồi xuống 22 sau bước 2. Cái giá là chỉ còn khoảng 47–49% fact thường giữ đúng giá trị gốc.

## Dữ liệu và cách làm

- **Bản che hết** là bản L2 của dữ liệu công ty giả lập v3.1 (`release/L2.json`), bản `risk_engine/deal.py` đang
  kiểm toán. Số 196/600 trên Gateway lấy từ bản này. Bản này chỉ có mã `ANO_`, mỗi seed 600 người.
  - Không dùng bản "Masking hết" v3.2 của `full_mask_auditoring.py`. Bản đó chỉ có seed 4242, chưa có cổng
    và truy vấn. Lựa chọn này do người dùng chốt ngày 12/12/2026, trước khi chạy.
- **Bước 1 · Tổng quát hóa** dùng lại `full_mask_auditoring.generalize()`:
  - kỹ năng → nhóm kỹ năng, nhóm → phòng ban, năm vào làm → khoảng 3 năm;
  - xã → tỉnh và năm tốt nghiệp **không đổi gì**, vì bản L2 không có quê quán, nơi sinh hay năm tốt nghiệp
    (đó là trường của L3).
- **Bước 2 · Lược bỏ giá trị hiếm:** làm trên bản đã tổng quát hóa.
  - Bỏ cạnh thường từ mã `ANO_` tới giá trị chỉ có **1–2 hồ sơ `PUB_`** nối tới. Số hồ sơ đếm trên KG công
    khai mức vừa.
  - Giá trị không có hồ sơ công khai nào thì giữ lại, vì nó không nối được tới ai.
  - Ngưỡng 1–2 do người dùng chốt trước khi chạy, khớp với chữ trên Gateway.
- **Chấm:** dùng `deal.Evaluator` có sẵn, gồm luật một node trung gian, 9 phương pháp, kỳ vọng ngẫu nhiên hai
  bước và 9 truy vấn thẩm định.
  - Bản sửa chỉ dựng một lần, theo mức vừa, rồi chấm ở cả ba mức thấp, vừa, cao.
  - Thang dừng ở bước đầu tiên đạt cổng **ở mức vừa**.
- **Cổng che hết:** đạt khi có đủ hai điều kiện.
  1. Số người phương pháp cấu trúc mạnh nhất đoán đúng không lớn hơn kỳ vọng ngẫu nhiên hai bước, **tính
     trên chính bản đang chấm**.
  2. Mọi truy vấn có sai số trung vị ≤ 20%, hoặc trả lời ở mức gộp.

## Bảng chính · mức vừa

ρ là tỉ lệ người bị nối đúng trên 600, kèm khoảng Wilson 95%. Score và ρ không phải xác suất tái định danh
của một người cụ thể.

| Seed | Bản | Mạnh nhất | Đúng / 600 | ρ (Wilson 95%) | Kỳ vọng ngẫu nhiên | Truy vấn đúng/gộp/mất | Cạnh thường còn | Fact thường giữ đúng | Cổng |
|---|---|---|---:|---|---:|---|---:|---:|---|
| 4242 | Gốc | Jaccard | 196 | 32,67% (29,03–36,52%) | 0,51 | 9/0/0 | 8.755 | 100% | Chưa đạt |
| 4242 | Sau bước 1 | PPR | 25 | 4,17% (2,84–6,08%) | 8,43 | 6/3/0 | 8.214 | 49,16% | Chưa đạt |
| 4242 | Sau bước 2 | PPR | 22 | 3,67% (2,43–5,49%) | 8,16 | 6/3/0 | 8.022 | 47,48% | Chưa đạt |
| 7 | Gốc | Adamic–Adar | 195 | 32,50% (28,87–36,35%) | 0,50 | 9/0/0 | 8.734 | 100% | Chưa đạt |
| 7 | Sau bước 1 | PPR | 27 | 4,50% (3,11–6,47%) | 8,54 | 6/3/0 | 8.206 | 49,12% | Chưa đạt |
| 7 | Sau bước 2 | PPR | 23 | 3,83% (2,57–5,69%) | 8,24 | 6/3/0 | 7.934 | 46,69% | Chưa đạt |

Cách đọc hai cột cuối:
- **Cạnh thường còn:** số cạnh quan hệ thường đi ra từ mã `ANO_` trong bản phát hành.
- **Fact thường giữ đúng:** phần fact thường trong phạm vi L2 còn giữ đúng giá trị gốc. Fact đã tổng quát
  hóa vẫn trả lời được truy vấn ở mức gộp, nhưng không được tính là giữ đúng.

Ở mọi bản, cổng hỏng vì điều kiện thứ nhất. Điều kiện truy vấn luôn đạt.

## Độ bền · mức thấp và cao

Bản sửa vẫn là bản dựng theo mức vừa. Mức thấp và cao chỉ để xem độ bền, không quyết định cổng.

| Seed | Bản | Mức | Mạnh nhất | Đúng / 600 | ρ (Wilson 95%) | Kỳ vọng ngẫu nhiên | Truy vấn | Đạt cổng ở mức này |
|---|---|---|---|---:|---|---:|---|---|
| 4242 | Gốc | thấp | Adamic–Adar | 43 | 7,17% (5,36–9,51%) | 0,43 | 9/0/0 | không |
| 4242 | Gốc | cao | Jaccard | 407 | 67,83% (63,99–71,45%) | 0,51 | 9/0/0 | không |
| 4242 | Sau bước 1 | thấp | Jaccard | 5 | 0,83% (0,36–1,94%) | 5,45 | 6/3/0 | **có** |
| 4242 | Sau bước 1 | cao | PPR | 27 | 4,50% (3,11–6,47%) | 10,73 | 6/3/0 | không |
| 4242 | Sau bước 2 | thấp | PPR | 6 | 1,00% (0,46–2,16%) | 5,18 | 6/3/0 | không |
| 4242 | Sau bước 2 | cao | PPR | 25 | 4,17% (2,84–6,08%) | 10,28 | 6/3/0 | không |
| 7 | Gốc | thấp | Adamic–Adar | 39 | 6,50% (4,79–8,76%) | 0,45 | 9/0/0 | không |
| 7 | Gốc | cao | Jaccard | 382 | 63,67% (59,74–67,42%) | 0,51 | 9/0/0 | không |
| 7 | Sau bước 1 | thấp | Jaccard | 10 | 1,67% (0,91–3,04%) | 6,09 | 6/3/0 | không |
| 7 | Sau bước 1 | cao | PPR | 30 | 5,00% (3,52–7,05%) | 10,38 | 6/3/0 | không |
| 7 | Sau bước 2 | thấp | Jaccard | 10 | 1,67% (0,91–3,04%) | 5,69 | 6/3/0 | không |
| 7 | Sau bước 2 | cao | PPR | 26 | 4,33% (2,97–6,27%) | 10,17 | 6/3/0 | không |

Seed 4242 sau bước 1 đạt cổng ở mức thấp (5 ≤ 5,45). Mức thấp không phải mức chính nên kết quả vẫn là Chưa đạt.

Fact nhạy cảm lộ qua các liên kết đúng của 6 phương pháp cấu trúc, lấy phương pháp lộ nhiều nhất, ở mức vừa:

| Seed | Gốc | Sau bước 1 | Sau bước 2 |
|---|---:|---:|---:|
| 4242 | 250 | 37 | 32 |
| 7 | 259 | 40 | 30 |

## Thay đổi của từng bước

| Seed | Bước | Cạnh đổi | Theo quan hệ |
|---|---|---:|---|
| 4242 | 1 | 4.451 | kỹ năng 3.251, năm vào làm 600, nhóm 600 |
| 4242 | 2 | 192 bỏ | dự án 102, phòng ban 45, nhóm (đã thành phòng ban) 45 |
| 7 | 1 | 4.444 | kỹ năng 3.244, năm vào làm 600, nhóm 600 |
| 7 | 2 | 272 bỏ | dự án 151, phòng ban 60, nhóm (đã thành phòng ban) 60, chức danh 1 |

Bước 1 giảm số cạnh thường từ 8.755 xuống 8.214 ở seed 4242. Lý do: nhiều kỹ năng của cùng một người gộp về
cùng một nhóm kỹ năng.

## 9 truy vấn thẩm định

- Cả 9 truy vấn đều áp dụng được cho L2. `deal.py` đã loại `headcount_by_branch_hometown` vì L2 không gửi
  quê quán. Không đặt truy vấn mới.
- Sau bước 1, ba truy vấn chuyển sang mức **gộp**:
  - `headcount_by_department_skill`, `headcount_by_branch_skill`: đếm theo nhóm kỹ năng thay vì từng kỹ năng;
  - `headcount_by_branch_joined_year`: đếm theo khoảng 3 năm.
- Sáu truy vấn còn lại trả lời **đúng**, với sai số trung vị 0. Bước 2 không làm mất truy vấn nào.
- **Lưu ý:** bước 2 bỏ 45–60 cạnh phòng ban và 102–151 cạnh dự án, nên một số ô của
  `headcount_by_department` và `headcount_by_project` bị đếm thiếu. Sai số **trung vị** vẫn bằng 0 vì phần
  lớn các ô không đổi. Cổng chỉ xét trung vị, đúng như đã chốt.

## Vì sao kỳ vọng ngẫu nhiên tăng từ 0,5 lên khoảng 8

Đối chứng ngẫu nhiên hai bước chọn đều một hồ sơ trong **nhóm hai bước** của mỗi mã. Nhóm này gồm các hồ sơ
`PUB_` có chung ít nhất một node giá trị với mã đó. Kỳ vọng bằng tổng, theo từng mã, của
|hồ sơ đúng ∩ nhóm hai bước| / |nhóm hai bước|. Số dưới đây tính trên KG công khai mức vừa và chỉ là số tổng hợp.

| Seed | Bản | Mã có hồ sơ `PUB_` đúng trong KG | Mã có hồ sơ đúng nằm trong nhóm hai bước | Nhóm hai bước: trung bình (trung vị) | Kỳ vọng |
|---|---|---:|---:|---:|---:|
| 4242 | Gốc | 408 | 349 | 932,8 (1.005) | 0,51 |
| 4242 | Sau bước 1 | 408 | 271 | 43,5 (42,5) | 8,43 |
| 7 | Gốc | 415 | 349 | 934,0 (971) | 0,50 |
| 7 | Sau bước 1 | 415 | 273 | 43,5 (42) | 8,54 |

Nhóm hai bước **thu nhỏ** khoảng 21 lần. Bản trước của mục này ghi rằng nhóm lớn ra; ghi như vậy là sai, nay
đã sửa theo số đo ở trên.

**Lý do.** Số hồ sơ `PUB_` nối thẳng tới mỗi node giá trị mà mã `ANO_` chạm tới, tính trung bình, đo ở seed 4242:

| Loại giá trị | Gốc | Sau bước 1 |
|---|---:|---:|
| Kỹ năng → nhóm kỹ năng | 222,2 | 0 |
| Năm vào làm → khoảng 3 năm | 69,6 | 0 |
| Chức danh | 37,8 | 37,8 |
| Phòng ban | 5,5 | 5,5 |
| Dự án | 1,4 | 1,4 |

Seed 7 cho số gần như trùng: kỹ năng 222,1, năm 70,1, chức danh 38,5, phòng ban 4,9, dự án 1,3.

- **Trước bước 1:** mỗi kỹ năng chung với hàng trăm hồ sơ, nên nhóm hai bước chiếm gần nửa KG công khai
  (2.091 hồ sơ). Một lần chọn ngẫu nhiên hầu như không trúng.
- **Sau bước 1:** KG công khai mức vừa ghi kỹ năng cụ thể và năm cụ thể. **Không hồ sơ `PUB_` nào nối thẳng tới
  nhóm kỹ năng hay khoảng năm.** KG có cạnh `skill_in_group`, nhưng đó là đường hai node trung gian, không
  thuộc luật một node.
- Vì vậy, chỉ còn chức danh, phòng ban và dự án nối mã với hồ sơ. Nhóm hai bước còn khoảng 43 hồ sơ, nên chọn
  ngẫu nhiên dễ trúng hơn.
- Số mã có hồ sơ đúng nằm trong nhóm giảm từ 349 xuống 271–273. Đây là những người vẫn chung chức danh, phòng
  ban hoặc dự án với hồ sơ thật của mình.

**Hệ quả.** Với KG công khai này, bước 1 tác động gần như **bỏ hẳn** kỹ năng và năm vào làm khỏi tầm của kẻ tấn
công, chứ không chỉ làm các giá trị thô hơn. Cổng so với kỳ vọng tính trên chính bản đang chấm, nên mốc so sánh
tăng cùng lúc với việc phương pháp mạnh nhất giảm. Đây là một lý do để đổi sang cổng theo % (mục dưới).

## Cổng theo %

### Quyết định

- Ngày **12/12/2026**, **sau khi đã xem kết quả Phase FM ở trên**, người dùng chốt cổng mới cho bản che hết.
  Bản che hết **Đạt** khi cả hai điều kiện đều đúng:
  1. **Cận trên Wilson 95%** của tỉ lệ đoán đúng top-1 của phương pháp cấu trúc mạnh nhất **≤ ngưỡng**. Ngưỡng
     mặc định là 9%. Bảo vệ dữ liệu chỉ được đặt chặt hơn, tức ≤ 9%.
  2. **Không truy vấn nào trong 9 truy vấn bị mất.** Trả lời đúng hoặc ở mức gộp đều được.
- Không đạt một trong hai thì **Chưa đạt**. Phương pháp mạnh nhất là phương pháp đoán đúng nhiều người nhất
  trong 6 phương pháp cấu trúc; cùng mẫu 600 người nên cũng là phương pháp có cận trên lớn nhất.
- **Cổng cũ** (không đúng nhiều hơn kỳ vọng đoán ngẫu nhiên hai bước) **không còn là cổng**. Nó vẫn hiện thành
  số tham khảo trong báo cáo này và trên màn admin.
- **Giữ nguyên:**
  - cổng của bản chỉ che nhạy cảm (`release_gate` của plan v3.2) và mọi ngưỡng khác;
  - thang Fix; không chạy thêm biến thể nào;
  - số liệu: cổng mới được xét lại trên `full_mask_ladder_<seed>.json` có sẵn, **không chấm lại**.

### Lý do đổi cổng

Cổng cũ so số người bị đoán đúng với kỳ vọng của một lần đoán ngẫu nhiên trên **chính bản đang chấm**. Như mục
trên cho thấy, mốc này thay đổi theo cách sửa: bước 1 làm nhóm hai bước nhỏ đi, nên mốc tăng từ 0,5 lên khoảng 8.
Mốc không cố định thì khó giải thích cho người dùng và khó so sánh giữa các bản. Cổng mới dùng một mốc cố định do
Bảo vệ dữ liệu đặt, và xét cận trên của khoảng tin cậy để tính đến sai số do mẫu chỉ có 600 người.

### Nguồn mốc 9% và hạn chế

- EMA Policy 0070 và Health Canada PRCI (Public Release of Clinical Information) khuyến nghị ngưỡng rủi ro
  **0,09** khi công bố công khai dữ liệu lâm sàng. Mốc này tương đương mỗi người lẫn trong một nhóm khoảng 11
  người (1 / 0,09).
- **Hạn chế:** EMA đo rủi ro theo kích thước nhóm người trùng thông tin. Đồ án đo tỉ lệ đoán đúng top-1 trên đồ
  thị bằng 9 phương pháp của bài báo. Hai cách đo khác nhau, nên 9% ở đây chỉ là **mốc tham chiếu**, không phải
  chuẩn bắt buộc, và không có nghĩa là bản dữ liệu đạt yêu cầu của EMA hay Health Canada.
- Tỉ lệ đoán đúng của 9 phương pháp là **cận dưới** của rủi ro: kẻ tấn công có thể dùng cách khác mạnh hơn. Score
  và tỉ lệ không phải xác suất tái định danh của một người cụ thể.
- **Nhạy với seed quanh mốc 9%:** ở mức thấp, bản gốc seed 7 đạt (cận trên 8,76%) nhưng bản gốc seed 4242 không
  đạt (9,51%). Hai seed sinh từ cùng một bộ sinh và cùng một cách che, nhưng cho kết luận ngược nhau. Vì vậy một
  kết quả có cận trên gần 9% không đủ để kết luận chắc chắn; nên chạy thêm seed trước khi dựa vào nó.

### Kết quả theo cổng mới

Ngưỡng 9%. Nguồn: [`full_mask_gate_percent.json`](full_mask_gate_percent.json), xét lại từ hai báo cáo thang Fix.
"Cổng cũ" là kết quả theo cổng đặt trước, chỉ để tham khảo.

| Seed | Bản | Mức | Mạnh nhất · đúng | Cận trên Wilson 95% | Truy vấn đúng/gộp/mất | Cổng mới (≤ 9%) | Cổng cũ (tham khảo) |
|---|---|---|---|---:|---|---|---|
| 4242 | Gốc | thấp | Adamic–Adar · 43 | 9,51% | 9/0/0 | Chưa đạt | Chưa đạt |
| 4242 | Gốc | **vừa** | Jaccard · 196 | 36,52% | 9/0/0 | Chưa đạt | Chưa đạt |
| 4242 | Gốc | cao | Jaccard · 407 | 71,45% | 9/0/0 | Chưa đạt | Chưa đạt |
| 4242 | Sau bước 1 | thấp | Jaccard · 5 | 1,94% | 6/3/0 | Đạt | Đạt |
| 4242 | Sau bước 1 | **vừa** | PPR · 25 | 6,08% | 6/3/0 | **Đạt** | Chưa đạt |
| 4242 | Sau bước 1 | cao | PPR · 27 | 6,47% | 6/3/0 | Đạt | Chưa đạt |
| 4242 | Sau bước 2 | thấp | PPR · 6 | 2,16% | 6/3/0 | Đạt | Chưa đạt |
| 4242 | Sau bước 2 | **vừa** | PPR · 22 | 5,49% | 6/3/0 | Đạt | Chưa đạt |
| 4242 | Sau bước 2 | cao | PPR · 25 | 6,08% | 6/3/0 | Đạt | Chưa đạt |
| 7 | Gốc | thấp | Adamic–Adar · 39 | 8,76% | 9/0/0 | Đạt | Chưa đạt |
| 7 | Gốc | **vừa** | Adamic–Adar · 195 | 36,35% | 9/0/0 | Chưa đạt | Chưa đạt |
| 7 | Gốc | cao | Jaccard · 382 | 67,42% | 9/0/0 | Chưa đạt | Chưa đạt |
| 7 | Sau bước 1 | thấp | Jaccard · 10 | 3,04% | 6/3/0 | Đạt | Chưa đạt |
| 7 | Sau bước 1 | **vừa** | PPR · 27 | 6,47% | 6/3/0 | **Đạt** | Chưa đạt |
| 7 | Sau bước 1 | cao | PPR · 30 | 7,05% | 6/3/0 | Đạt | Chưa đạt |
| 7 | Sau bước 2 | thấp | Jaccard · 10 | 3,04% | 6/3/0 | Đạt | Chưa đạt |
| 7 | Sau bước 2 | **vừa** | PPR · 23 | 5,69% | 6/3/0 | Đạt | Chưa đạt |
| 7 | Sau bước 2 | cao | PPR · 26 | 6,27% | 6/3/0 | Đạt | Chưa đạt |

- **Thang dừng ở bước 1 ở cả hai seed** (mức vừa là mức chính). Bước 2 không cần chạy.
- Bản sau bước 1 đạt cổng mới ở cả ba mức KG công khai của cả hai seed. Ở mức cao, seed 7 có cận trên 7,05%, sát
  mốc 9% nhất.
- **Bản gốc seed 7 ở mức thấp đạt cổng mới** (8,76%), còn seed 4242 ở mức thấp thì không (9,51%). Mức thấp không
  phải mức chính, nên không đổi kết luận. Nhưng hai số này cho thấy kết quả gần mốc 9% có thể đổi chiều chỉ vì
  seed.
- Nếu Bảo vệ dữ liệu đặt ngưỡng chặt hơn: ở ngưỡng 6% thì bước 1 của seed 4242 Chưa đạt (6,08%) và thang đi tiếp
  sang bước 2 (5,49%, Đạt). Ở ngưỡng 5% thì không bước nào Đạt.

## Lưu ý

- **Đáp án chỉ dùng trong vùng tin cậy.** `deal.Evaluator` đọc bảng ánh xạ và `public_identity` từ
  `data/private/`. Báo cáo `full_mask_ladder_<seed>.json` chỉ có số tổng hợp. Test kiểm tra báo cáo không chứa
  `ANO_`, `PUB_` hay mã nhân viên.
- **Bản phát hành sau từng bước** (chỉ có mã `ANO_`, như bản L2) nằm ở
  `data/public/company_deal/<seed>/fix_generalize.json` và `fix_rare_values.json`, ngoài git. SHA-256 của
  từng bản ghi trong báo cáo JSON.
- **Tái lập:** chạy lại vào thư mục khác cho ra báo cáo trùng từng byte, ở cả hai seed.

## Kết quả và tệp

| Tệp | Nội dung |
|---|---|
| `risk_engine/full_mask_ladder.py` | Thang Fix, lệnh chạy, hàm `percent_gate` và lệnh `--regate` (xét cổng theo % trên báo cáo có sẵn) |
| `tests/test_full_mask_ladder.py` | 14 test: đếm hồ sơ `PUB_`, chỉ bỏ giá trị có 1–2 hồ sơ, giữ quan hệ nhạy cảm và cạnh danh mục, bước 2 chạy trên bản bước 1, dừng ở bước đầu tiên đạt cổng tại mức vừa; cổng theo %: biên đúng 9%, có truy vấn mất thì Chưa đạt, chỉ cho ngưỡng ≤ 9%, `regate` khớp tệp đã lưu; báo cáo không có mã |
| `reports/v3/full_mask_ladder_4242.json` | SHA-256 `2dc8ccf7430fabbf9cb4f0f231dd8189bcf5cbba10ef4d23758e8acceb41fc57` |
| `reports/v3/full_mask_ladder_7.json` | SHA-256 `784d0180da13f7fac6331c9400c3e9081b4f8910daca38a365511c7f84759ddc` |
| `reports/v3/full_mask_gate_percent.json` | Cổng theo % (9%) xét lại trên hai tệp trên; ghi SHA-256 nội dung của từng tệp thang Fix. SHA-256 `ff50bdafc20a246a5f3ce2898a329bfdbf167b68949b3ca82f0fcaecb91847e8` |

## Lệnh tái lập

```powershell
.\.venv\Scripts\python.exe -m risk_engine.full_mask_ladder --seed 4242 --seed 7
.\.venv\Scripts\python.exe -m risk_engine.full_mask_ladder --regate --seed 4242 --seed 7   # cổng theo %, không chấm lại
.\.venv\Scripts\python.exe -m unittest tests.test_full_mask_ladder -v
```

Cần dữ liệu v3.1 của seed 4242 và 7 trong `data/private/company_v3_1/`, đúng dữ liệu mà `deal.py` dùng.

## Hướng phát triển

- **Chức danh chưa được tổng quát hóa, dù nối 245 người** ở seed 4242 mức vừa (báo cáo UI7). Sau bước 1, chức
  danh là giá trị còn lại nối mã với nhiều hồ sơ nhất (trung bình 38 hồ sơ mỗi chức danh).
- Một thang có chức danh (ví dụ chức danh → nhóm chức danh hoặc → cấp bậc) phải được **đặt trước**: ghi rõ
  bước, danh mục cha, thứ tự và cổng trước khi chấm. Sau đó chạy như **một thí nghiệm mới** với báo cáo riêng.
- Kết luận theo cổng đặt trước **không đổi**: bản che hết sau Fix là **Chưa đạt** ở cả hai seed. Theo cổng theo %
  chốt sau, bản sau bước 1 Đạt. Thang có chức danh không cần cho cổng mới, nhưng vẫn là hướng giảm rủi ro thêm.

## Giao diện

Cổng nhân viên và màn admin cập nhật ngày 12/12/2026 theo cổng theo % (`web/src/gateway/gates.ts`):
- bản che hết hiện tỉ lệ đoán đúng kèm khoảng tin cậy 95% và mốc "cận trên ≤ 9%"; trước Fix **Chưa đạt**, sau Fix
  **Đạt** ở bước 1 (4,2%, khoảng 2,8–6,1%), nút Xuất mở;
- số lấy từ mức vừa, seed 4242;
- ngưỡng do Bảo vệ dữ liệu đặt ở `/admin/policy` (chỉ ≤ 9%, mỗi lần đổi ghi nhật ký); nhân viên chỉ xem;
- dashboard và chi tiết kiểm định có bảng thang Fix theo cổng mới, kèm cổng cũ làm số tham khảo.
