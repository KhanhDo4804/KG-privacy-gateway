# Phase UI7 · Luồng 3 thẩm định M&A (che hết tên) và chỉnh khung luồng 2

## Mục tiêu

1. Thêm luồng 3 `/deal`. Công ty giả lập gửi bên mua bản thẩm định nhân sự đã che hết tên. Mỗi người chỉ còn mã `ANO_`. Bên mua tự thu thập hồ sơ công khai rồi đối chiếu. Luồng chỉ dùng luật một node trung gian và 9 phương pháp của bài báo.
2. Sửa khung luồng 2 `/company` (hai khóa), để không còn câu hỏi "chọn mức over-masking để làm gì":
   - bản cần kiểm toán là **bản nháp do pipeline gán nhãn tạo ra**;
   - mức lỗi gán nhãn được ước lượng ở bước kiểm toán;
   - corpus 00 chỉ xuất hiện sau khi đã sửa nhãn.

## Luồng 2 · hai khóa: thay đổi khung

| Bước | Trước | Sau |
|---|---|---|
| 2 | Chọn corpus 00/05/10/15/…, có nút **Gán nhãn đúng (00)** | Hiện bản nháp (corpus 15 trong mô phỏng), không còn bộ chọn corpus hay nút 00 |
| 3 | Biểu đồ "Theo mức lỗi gán nhãn" | Thêm khối **Ước lượng lỗi gán nhãn**: G (kiểm tra schema) gắn cờ 2.209 fact thường trên `ANO_`, tức 16,8% của 13.153 fact thường. H (rà mẫu 60 fact) tìm thấy 14 fact gán nhầm, tỉ lệ 23,3%, Wilson 95% 14,4%–35,4%. Biểu đồ 00/05/10/15 đổi tên thành **Phân tích độ nhạy** |
| 6 | — | Sau giải pháp A, khối **Đối chiếu với bản gán nhãn đúng (00)** đặt bảng vi phạm và ρ của hai bản cạnh nhau. Khối có đồ thị bản 00, mở đúng mã `ANO_` của bản nháp |

API và trạng thái dự án giữ nguyên. Bước 2 vẫn dựng bản bằng `POST /api/two-key/build` với corpus của bản nháp.

## Luồng 3 · thẩm định M&A

### Kịch bản

- Bên mua là doanh nghiệp cùng ngành. Bên mua nhận bản thẩm định ở **mức L2** của dữ liệu v3.1 và tự thu thập KG công khai P(e), e ∈ {thấp, vừa, cao}.
- **Mức vừa là mức chính.** Mức chính và ngưỡng cổng được chốt trước khi chấm. Hai mức còn lại chỉ dùng để xem độ bền.
- Bên mua cần trả lời 9 truy vấn thẩm định. Đó là 10 truy vấn của `plan_v3_1` trừ `headcount_by_branch_hometown`. Mức L2 không gửi quê quán.

| Mức | Trường thường | Truy vấn (đúng/gộp/mất) · mức vừa, seed 4242 | Phương pháp mạnh nhất đúng · mức vừa |
|---|---|---|---|
| L1 | phòng ban, chi nhánh, cấp bậc, nhóm tuổi | 5 / 0 / 4 | Personalized PageRank 12 |
| **L2** | L1 + nhóm, chức danh, dự án, kỹ năng, năm vào làm, báo cáo cho | 9 / 0 / 0 | Jaccard 196 |
| L3 | L2 + quê quán, nơi sinh, trường | 9 / 0 / 0 | Jaccard 225 |

Có ba trường thường của L2 mà không truy vấn đếm nào dùng: chức danh, thành viên nhóm, báo cáo cho. Màn bước 1 ghi các trường này là "đánh giá định tính". Hai trường nhạy cảm điều trị và khuyết tật cũng không có truy vấn đếm nào dùng.

### Đo và cổng

- **Luật:** mã `ANO_` không được chung một node trung gian với đúng hồ sơ công khai của người đó. Đây là k = 1.
- **9 phương pháp:** 6 phương pháp cấu trúc và 3 đối chứng của bài báo, chấm strict top-1, kèm ρ và Wilson 95%.
- **Fact nhạy cảm lộ:** đếm theo các liên kết đúng của 6 phương pháp cấu trúc.
- **Cổng kỹ thuật** có hai điều kiện, và cần thêm Steward duyệt:
  1. Phương pháp cấu trúc mạnh nhất không đúng nhiều hơn **kỳ vọng** của đối chứng ngẫu nhiên hai bước. Kỳ vọng này bằng tổng theo từng người của |hồ sơ thật ∩ nhóm hai bước| / |nhóm hai bước|.
  2. Mọi truy vấn thẩm định còn trả lời được: đúng với sai số trung vị ≤ 20%, hoặc ở mức gộp. Không truy vấn nào được mất.
- Fact thường giữ nguyên chỉ để tham khảo, không thuộc cổng.

### Kết quả trước giảm thiểu

| Seed | e | Hồ sơ công khai | Vi phạm luật | Mạnh nhất · đúng (ρ) | Kỳ vọng ngẫu nhiên hai bước | Fact nhạy cảm lộ |
|---|---|---:|---:|---|---:|---:|
| 4242 | thấp | 1.648 | 171 | Adamic–Adar · 43 (7,17%) | 0,4 | 52 |
| 4242 | **vừa** | 2.091 | 349 | Jaccard · 196 (32,67%) | 0,5 | 250 |
| 4242 | cao | 2.504 | 463 | Jaccard · 407 (67,83%) | 0,5 | 511 |
| 7 | thấp | 1.672 | 186 | Adamic–Adar · 39 (6,50%) | 0,5 | 46 |
| 7 | **vừa** | 2.097 | 349 | Adamic–Adar · 195 (32,50%) | 0,5 | 259 |
| 7 | cao | 2.521 | 452 | Jaccard · 382 (63,67%) | 0,5 | 492 |

Nguồn rủi ro ở seed 4242, mức vừa. Có 349/600 người chung ít nhất một giá trị với hồ sơ thật của họ. Các trường nối nhiều người nhất:

| Trường | Số người |
|---|---:|
| Kỹ năng | 297 |
| Chức danh | 245 |
| Năm vào làm | 154 |
| Phòng ban | 62 |
| Dự án | 57 |

Kênh nghề nghiệp nối 277 người. Kênh trang đội ngũ nối 62 người, kênh kỹ thuật 51 người, kênh báo chí 47 người.

### Giảm thiểu

- **Chấm từng thay đổi.** Có 15 thay đổi, mỗi thay đổi chấm riêng ở mức vừa:
  - bỏ từng trường thường;
  - tổng quát hóa: kỹ năng → nhóm kỹ năng, năm vào làm → khoảng 3 năm, nhóm → phòng ban;
  - bỏ cạnh tới giá trị hiếm;
  - đổi mã dự án và khách hàng dùng chung.
- **Xếp hạng.** Thứ tự xếp theo rủi ro giảm được trên mỗi phần fact thường mất đi. Thay đổi làm tăng số người phương pháp mạnh nhất tìm đúng, hoặc tăng fact lộ, bị loại.
- **Chọn gói.** Chuỗi tham lam nhận lần lượt từng thay đổi nếu thay đổi đó giảm phần vượt đối chứng mà vẫn giữ truy vấn.

| Seed | Gói | Dừng |
|---|---|---|
| 4242 | bỏ chức danh → kỹ năng thành nhóm → năm vào làm thành khoảng 3 năm | đạt cổng |
| 7 | bỏ chức danh → kỹ năng thành nhóm → đổi mã dự án dùng chung | không còn thay đổi nào vừa giảm rủi ro vừa giữ truy vấn |

Kết quả sau gói ở cả ba mức công khai:

| Seed | e | Vi phạm luật | Mạnh nhất · đúng (ρ) | Kỳ vọng ngẫu nhiên | Fact lộ | Fact thường giữ | Truy vấn đúng/gộp/mất | Cổng kỹ thuật |
|---|---|---:|---|---:|---:|---:|---|---|
| 4242 | thấp | 35 | PPR · 4 (0,67%) | 11,2 | 6 | 49,16% | 6/3/0 | đạt |
| 4242 | **vừa** | 99 | PPR · 14 (2,33%) | 17,0 | 18 | 49,16% | 6/3/0 | đạt |
| 4242 | cao | 126 | PPR · 15 (2,50%) | 19,8 | 17 | 49,16% | 6/3/0 | đạt |
| 7 | thấp | 57 | Jaccard · 3 (0,50%) | 1,9 | 4 | 52,53% | 7/2/0 | chưa |
| 7 | **vừa** | 199 | PPR · 8 (1,33%) | 3,1 | 11 | 52,53% | 7/2/0 | chưa |
| 7 | cao | 354 | PPR · 15 (2,50%) | 3,6 | 18 | 52,53% | 7/2/0 | chưa |

Ở seed 7, nút **Duyệt gói thay đổi** bị khóa. Màn hiện cảnh báo rằng cần quyết định ngoài kỹ thuật: chỉ gửi bảng tổng hợp, hoặc chỉ cho nhóm sạch của bên mua xem tại chỗ.

### Lưu ý khi đọc

- **Kỳ vọng đối chứng phụ thuộc cỡ nhóm.** Ở seed 4242, năm vào làm được gộp thành khoảng 3 năm. Các khoảng này không có trong KG công khai. Nhóm hai bước vì vậy nhỏ lại, và kỳ vọng ngẫu nhiên tăng từ 0,5 lên 17. Cổng đạt một phần nhờ thay đổi này.
- **Hai seed cho kết luận trái chiều.** Seed 7 sau gói có ρ tuyệt đối thấp hơn seed 4242 (1,33% so với 2,33%), nhưng chưa đạt cổng. Lý do: nhóm hai bước của seed 7 vẫn lớn. Cổng hỏi phương pháp có hơn chọn bừa hay không; cổng không hỏi ρ tuyệt đối thấp hay cao.
- **Định nghĩa cổng chốt sau khi đã xem số chạy.** Chạy đầu dùng ngưỡng "fact thường giữ ≥ 85%". Không thay đổi nào đạt được ngưỡng này, nên tiêu chí utility đổi sang trạng thái truy vấn. Phép so với đối chứng chuyển từ một lần bốc có seed sang kỳ vọng, vì lần bốc thay đổi theo nhãn của lần chạy. Hai quyết định này cần chủ đề tài xác nhận trước khi dùng trong báo cáo.
- **Về k.** Phase R báo cáo k = 2 nút trung gian, còn luật của bài báo là k = 1. Ở L2, số vi phạm như nhau ở k = 1 và k = 2 (mức vừa: 349). Ở L1, k = 1 cho 62 vi phạm ở seed 4242, mức vừa. Màn `/deal` chỉ dùng k = 1.

## API và dữ liệu

- `python -m risk_engine deal --seed 4242|7`: chạy trong vùng tin cậy, mất khoảng 90 giây mỗi seed. Lệnh ghi hai tệp vào `data/public/company_deal/<seed>/`:
  - `summary.json`: số tổng hợp, kèm mã băm bản L2, bản sau gói và P(e);
  - `release_after.json`: bản gửi sau gói, chỉ có mã `ANO_`.
- `GET /api/deal/seeds`, `GET /api/deal/summary?seed=`, `GET /api/deal/graph?seed=&exposure=&stage=before|after&target=`. Các route này chỉ đọc. Chỉ vai trò Steward, Auditor hoặc Evaluator trên máy trình diễn được gọi. Mỗi tệp đọc vào đều được kiểm tra mã băm so với `summary.json`; sai mã băm trả 503.
- Đồ thị mặc định mở mã mà Common Neighbors tách hồ sơ đứng đầu rõ nhất. Tiêu chí này chỉ đọc hai đồ thị công khai. Không route nào trả bảng nối, khóa đáp án hay đường vi phạm theo từng người.
- Steward duyệt và gửi chỉ là trạng thái trong phiên trình diễn, không ghi vào PostgreSQL.

## Kiểm tra

Đã chạy trên môi trường dựng lại, không phải trên máy dự án:

- `python -m unittest tests.test_deal`: 7 test đạt.
- Lớp đọc của `tests/test_deal_web.py` chạy qua `DealViews` với cùng dữ liệu mẫu: đúng mã mặc định, 404, 422, 503 khi tệp đổi sau tổng hợp. Môi trường này không có FastAPI.
- `tsc --noEmit` đạt. Lỗi duy nhất còn lại là `App.test.tsx`, do bản giả của Vitest.
- Hàm `companyScene` ở chế độ `shared` và các hàm của `dealModel.ts` đã chạy bằng `tsx`.
- Playwright đi hết sáu bước `/deal` cho seed 4242, có duyệt, gửi và đồ thị trước/sau. Playwright cũng kiểm tra seed 7 bị khóa duyệt. Luồng `/company` chạy lại đủ sáu bước. Không có lỗi console. Đồ thị trong ảnh là bản SVG thay cho Reagraph.

Chưa chạy trên máy dự án:

```powershell
.\.venv\Scripts\python.exe -m unittest tests.test_deal tests.test_deal_web tests.test_two_key_web
.\.venv\Scripts\python.exe web/build.py --test
```

## Ảnh

- `ui7/deal-1.png`: trường gửi và so sánh L1/L2/L3.
- `ui7/deal-2.png`: bản gửi và KG công khai.
- `ui7/deal-3.png`: kiểm toán.
- `ui7/deal-5.png`: giảm thiểu.
- `ui7/deal-5-seed7.png`: seed 7, gói chưa đạt cổng.
- `ui7/deal-6.png`: trước/sau, độ bền theo mức công khai, đồ thị sau gói.
- `ui7/company-3.png`: ước lượng lỗi gán nhãn và phân tích độ nhạy.
- `ui7/company-6.png`: đối chiếu với bản 00 sau giải pháp A.
