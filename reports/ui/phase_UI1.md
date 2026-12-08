# Phase UI1 · Trace cho sáu ca FB15k-237

Ngày 08/12/2026, nhánh `ui-rebuild`, phạm vi theo mục 8.2. Lệnh `python code.py paper-flow` sinh schema `paper_flow_trace/1` cho ba ca corpus `05` và ba ca corpus `15`. Lần đầu cài phụ thuộc layout bằng `npm.cmd ci --prefix fb15k_demo/layout`. Manifest hiện tại có SHA-256 `7265e117c0475e88b9accddb6e75c50293907d6430b569777963fc430274bd99`.

## Kích thước và vùng hiển thị

Một KB bằng 1.000 byte. Cột kích thước đo tệp trace, tọa độ được lưu riêng theo hash của đồ thị. Cột ứng viên cấu trúc là số mã trong tập hiển thị chung. Hai cột tiếp theo đếm số ứng viên thực nhận delta. Đối chứng ngẫu nhiên phát lại một lựa chọn đã lưu. Mỗi khung PPR chứa khối lượng trên toàn bộ node hiển thị, bao gồm 30 IND đứng đầu PPR cuối và mọi anchor.

| Ca | Trace (KB) | Node | Cạnh | Ứng viên cấu trúc | Nhận delta CN, Jaccard, AA, RA, Weighted Anchor (mỗi phương pháp) | Nhận delta Relation Path | Top IND PPR |
|---|---:|---:|---:|---:|---:|---:|---:|
| high_margin_1 | 102,003 | 46 | 150 | 25 | 24 | 9 | 30 |
| high_margin_2 | 58,539 | 37 | 31 | 27 | 27 | 13 | 30 |
| high_margin_3 | 51,879 | 36 | 16 | 11 | 11 | 10 | 30 |
| ra_margin_1 | 66,677 | 39 | 46 | 31 | 31 | 25 | 30 |
| ra_margin_2 | 112,112 | 72 | 66 | 51 | 51 | 43 | 30 |
| ra_tie_max | 152,182 | 68 | 182 | 60 | 60 | 53 | 30 |

| Thuật toán | Số bước lớn nhất |
|---|---:|
| Common Neighbors | 10 |
| Jaccard (gồm chuẩn hóa) | 11 |
| Adamic–Adar | 10 |
| Resource Allocation | 10 |
| Weighted Anchor | 10 |
| Relation Path | 10 |
| PPR | 15 |
| Ngẫu nhiên toàn cục | 1 |
| Ngẫu nhiên hai bước | 1 |

Chỉ ca `high_margin_1` vượt 60 ứng viên CN dương (94). Ca này dùng hợp các top-10 của sáu phương pháp trong `STRUCTURAL`; một ứng viên thuộc top PPR có điểm CN bằng 0. Anchor có bậc trên 100 được đánh dấu hub. Trường `person_count` đếm láng giềng người phân biệt, kể cả node người đã che.

## Nguồn và kiểm chứng

- Corpus `05` dùng danh sách ca đã công bố. Corpus `15` lọc 15–60 ứng viên CN dương và 5–12 láng giềng phân biệt. Chọn hai ca RA có dự đoán duy nhất với relative margin cao nhất và một ca hòa hạng đầu có nhiều ứng viên dương nhất. Phá hòa theo mã MASK tăng dần. Nguồn chọn là `attacks.jsonl` và `triples.tsv` công khai.
- Bộ sinh dùng graph tái lập với thứ tự node của upstream để giữ chính xác số float32. Mã xuất được đối chiếu theo từng dòng triple tương ứng của bản phát hành. Đầu vào sinh trace không gồm đáp án, cờ hit hay nhật ký MOVE. Diễn biến của mỗi ca lấy trực tiếp từ năm corpus công khai.
- `score_subject` và trace dùng chung `structural_scores`. Mỗi bước ghi delta theo ứng viên hiển thị. Phần còn lại ghi số lượt cộng và tổng vào `hidden`. Với Jaccard, bước chuẩn hóa cộng phần chênh tới điểm cuối. Test đối chiếu riêng từng ứng viên và tổng ẩn với sai số tuyệt đối 1e-9. `attacks.jsonl` chỉ có top-5 nên các ứng viên ngoài bảng đó được so với toàn bộ điểm từ bộ chấm.
- Test đối chiếu cả 54 bản ghi cuối với bản công khai, khối lượng trên từng node ở cả 90 khung và SHA-256 của vector float32 đầy đủ ở vòng 15 với `compute_ppr_vector`. Hai lần sinh độc lập phải cho cùng hash trên từng tệp. Quét trường riêng tư, MID, mã IND gốc và tên trong danh mục offline trên toàn bộ JSON sinh ra, kể cả manifest.
- Mẫu toàn cảnh giữ nguyên số đo UI0b, 1.000 node và 4.014 cạnh. SHA-256 của mẫu là `d3783ee88a2ac50178dae1bd8c13f15bedd1ee356d797be9ba73075a0c2142b0`, của tọa độ 2D/3D là `10003ea611e12b292699b85f8550bb4f69b41e0f691a34500db1261478f6d769`. Ở lượt hồi quy corpus `00` trong UI1, cả 2.836 hồ sơ cho cùng hash `attacks.jsonl` trước và sau khi tách hàm chấm, `9ca380f72502171537dfd7cbb8b4c5f22bdbf6923f1372d97bf51f7e13cd474a`.

## Kết quả chạy toàn bộ

`STORAGE_INTEGRATION=1`, 120 test trong 72,515 giây. Có 119 test đạt, 0 lỗi và 1 test bỏ qua do thiếu gói tùy chọn `data/presentation/audit_cases.json` của màn trình diễn cũ. Cả năm test UI1 đều đạt. Một lượt sinh ở tiến trình riêng xác nhận 15/15 tệp giống từng byte với đầu ra của CLI. Driver Neo4j phát cảnh báo kết nối Bolt chưa đóng khi kết thúc bộ test.
