# Kiểm toán và phát hành dữ liệu công ty giả lập v3.2

> **Từ UI8:** giao diện hiện tại là ba cổng `/login`, `/user`, `/admin/...`, `/paper` (xem [web/README.md](../web/README.md) và [docs/GATEWAY_APP.md](GATEWAY_APP.md)). Tài liệu lịch sử: giao diện `/company`, `/deal` đã xóa ở UI8, backend và các lệnh `twokey prepare-web`, `twokey worker`, `twokey reveal-file` đã xóa ngày 21/12/2026. Lệnh `risk_engine deal` vẫn dùng được.

Sau khi sinh dữ liệu và có kết quả đánh giá M2–M3, chạy các lệnh sau từ thư mục gốc DATN. [Hướng dẫn dữ liệu](company_v3.md) · [Lệnh chạy lưới và giảm thiểu](../reports/v3/phase_M.md).

```powershell
.\.venv\Scripts\python.exe -m audit_storage start-local
.\.venv\Scripts\python.exe -m audit_storage migrate
.\.venv\Scripts\python.exe -m risk_engine twokey prepare-web
$phaseMNode = (Get-Content -Raw -Encoding UTF8 tmp/node-runtime/runtime.json | ConvertFrom-Json).directory
$env:Path = $phaseMNode + [IO.Path]::PathSeparator + $env:Path
.\.venv\Scripts\python.exe web/build.py --test
.\.venv\Scripts\python.exe -m audit_demo --host 127.0.0.1 --port 8080
```

Giữ evaluator ở cửa sổ riêng để xử lý yêu cầu sau khi Steward duyệt. Mở `http://127.0.0.1:8080/company?mode=work`. Có thể chỉ định Chrome hoặc Edge qua `MACH_PDF_BROWSER`.

```powershell
.\.venv\Scripts\python.exe -m risk_engine twokey worker --watch
```

## Luồng sáu bước trên web

Mở **Hồ sơ kiểm toán** và chọn vai trò **Steward**. Dùng seed 4242. Bản nháp của pipeline gán nhãn là corpus `15` trong mô phỏng. Vai trò chọn ở góc trên được gửi qua header `X-Mach-Role`. [Mở hồ sơ kiểm toán](http://127.0.0.1:8080/company?mode=work)

1. **Tổng quan dữ liệu.** Chọn bộ dữ liệu, điền mục đích sử dụng và bên dùng rồi lưu. Lưu lại cấu hình sẽ bắt đầu phiên kiểm toán từ đầu.
2. **Bản nháp hai khóa.** Steward duyệt bảng quan hệ thường và nhạy cảm. Màn hiện bản nháp do pipeline gán nhãn tạo ra; doanh nghiệp không biết trước pipeline gán nhầm bao nhiêu. Chọn dữ liệu kẻ tấn công có (chỉ bản phát hành hoặc cận trên có KG công khai), rồi **Chốt bản cần kiểm toán**.
3. **Kiểm toán rủi ro.** Khối **Ước lượng lỗi gán nhãn** đặt kiểm tra schema G (số fact thường nằm trên `ANO_`) cạnh rà mẫu H (tỉ lệ gán nhầm trong mẫu và Wilson 95%). Ba mức đo đặt cạnh nhau: vi phạm luật, khả năng khai thác (ρ và Wilson 95% của 9 phương pháp) và số fact nhạy cảm lộ qua liên kết đúng. Kèm bảng FB15k-237 cùng corpus, **phân tích độ nhạy** (vi phạm và ρ khi pipeline gán nhầm 0/5/10/15%), số cạnh bị chuyển theo quan hệ, utility và cổng phát hành. Chọn **Ghi kết quả kiểm toán**.
4. **Điều tra một mã.** Đồ thị vùng lân cận: mã `ANO_` bên trái, láng giềng ở giữa, nhân viên mang tên kề các láng giềng đó bên phải. Cạnh thường bị chuyển sang `ANO_` tô đỏ, láng giềng qua cạnh đó tô vàng. Danh sách mã sắp theo số fact thường nằm trên mã (phép kiểm schema G). Có thể nạp tệp đối chiếu danh tính offline (mục dưới).
5. **Giảm thiểu.** Bảng so sánh A–E với bản hiện tại: vi phạm luật, ρ cao nhất, fact lộ, fact thường giữ nguyên, sai số trung vị. Giải pháp làm rủi ro tăng được gắn nhãn **Tăng rủi ro** (D và E ở ca chính). Thẻ G, H, J, K tóm tắt lớp phát hiện và quản trị. Auditor hoặc Steward đề xuất; chỉ Steward duyệt.
6. **Kiểm toán lại và phát hành.** Chọn **Kiểm toán lại**; evaluator (`twokey worker --watch`) chấm lại bản đề xuất và màn hình tự cập nhật. Sau giải pháp A, khối **Đối chiếu với bản gán nhãn đúng (00)** đặt số của hai bản cạnh nhau và mở đồ thị bản 00 cho cùng mã `ANO_`. Bảng trước/sau, cổng phát hành, mở báo cáo HTML, in PDF, **Phát hành** (Steward, khi cổng đạt) và **Xem như bên nhận** (đọc `GET /api/two-key/release` với vai trò `partner`). Nhật ký thao tác lấy từ audit log.

## Đối chiếu danh tính offline

Tệp đối chiếu được gắn với seed, corpus, SHA-256 và mã `ANO_`. Tạo tệp trong evaluator rồi chọn **Chọn tệp đối chiếu** ở bước 4. Trình duyệt kiểm tra seed, corpus, SHA-256 bản phát hành và mã `ANO_` đang xem, chỉ đọc trong bộ nhớ và ẩn lại khi đổi mã.

```powershell
.\.venv\Scripts\python.exe -m risk_engine twokey reveal-file --seed 4242 --corpus 15 --target ANO_00001
```

PostgreSQL `datn_demo` giữ tiến độ dự án, phê duyệt, số liệu tổng hợp và audit log. API thông thường phục vụ bản chiếu phát hành, bản quan sát P(e) và thống kê tổng hợp. Answer key, bảng gộp, ánh xạ, `move_events`, đường vi phạm từng người và tệp đối chiếu chỉ dùng offline. Vai trò trong giao diện là vai trò mô phỏng trên localhost.

Luồng v3.1 theo L0–L3 được lưu trong Phase R. [Kiểm toán và phát hành theo Phase R](../reports/v3/phase_R.md).

## Thẩm định M&A: bản che hết tên (`/deal`)

Công ty gửi bên mua bản L2 của v3.1, mỗi người chỉ còn mã `ANO_`. Bên mua tự thu thập KG công khai P(e); mức vừa là mức chính, chốt trước khi chấm. Chấm offline trong vùng tin cậy:

```powershell
.\.venv\Scripts\python.exe -m risk_engine deal --seed 4242
.\.venv\Scripts\python.exe -m risk_engine deal --seed 7
```

1. **Thương vụ và trường gửi.** Lý do bên mua cần từng trường, truy vấn thẩm định dùng trường đó, và so sánh L1/L2/L3.
2. **Bản gửi và KG công khai.** Đồ thị một mã `ANO_`, các giá trị gửi kèm và hồ sơ công khai có chung giá trị.
3. **Kiểm toán rủi ro.** Luật một node trung gian, 9 phương pháp, kỳ vọng của đối chứng ngẫu nhiên hai bước và 9 truy vấn thẩm định.
4. **Nguồn rủi ro.** Số người nối theo trường, giá trị và kênh công khai.
5. **Giảm thiểu.** 15 thay đổi chấm riêng ở mức vừa, xếp hạng và gói tham lam. Steward duyệt khi gói đạt cổng kỹ thuật.
6. **Kiểm toán lại và gửi.** Trước/sau, độ bền ở ba mức công khai, truy vấn sau gói, biện pháp quản trị theo kênh.

Cổng kỹ thuật: phương pháp cấu trúc mạnh nhất không đúng nhiều hơn kỳ vọng ngẫu nhiên hai bước, và mọi truy vấn thẩm định còn trả lời được (đúng với sai số trung vị ≤ 20% hoặc ở mức gộp). [Kết quả và lưu ý](../reports/ui/phase_UI7.md).
