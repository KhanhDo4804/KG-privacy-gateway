# Kiểm toán và phát hành dữ liệu Minh Hòa v3.2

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

Giữ evaluator ở cửa sổ riêng để xử lý yêu cầu sau khi Steward duyệt. Có thể chỉ định Chrome hoặc Edge qua `MACH_PDF_BROWSER`.

```powershell
.\.venv\Scripts\python.exe -m risk_engine twokey worker --watch
```

## Luồng bảy bước

Mở [Minh Hòa](http://127.0.0.1:8080/#/company) với vai trò **Steward**. Dùng seed 4242 và corpus `15` cho ca chính.

1. Trong **Quản lý dữ liệu**, chọn seed, điền mục đích chia sẻ và bên nhận rồi lưu. Có thể đối chiếu `nodes.csv` và `triples.csv` với corpus đã sinh. CSV chứa lần lượt `id,label,type,key_role` và `head,relation,tail`.
2. Kiểm tra nhãn thường và nhạy cảm của từng quan hệ rồi chọn **Duyệt bảng quan hệ**.
3. Trong **Knowledge Graph**, chọn corpus và **Chỉ bản phát hành (theo bài báo)** rồi dựng đồ thị. Chế độ **Cận trên có KG công khai** cho chọn mức e và hiển thị các node `PUB_` quan sát được. Số đo cận trên dùng phép gộp offline. Màu node phân biệt `ANO_`, node tên, thực thể và `PUB_`. Cạnh thường nằm trên `ANO_` được tô theo phép kiểm schema G.
4. Mở **Đánh giá rủi ro** và ghi kết quả kiểm toán. Chọn phương pháp để xem ρ theo corpus, khoảng tin cậy Wilson 95%, số người vi phạm và bảng FB15k-237. Cổng ghi riêng sai số utility trung vị và số truy vấn không trả lời được.
5. Trong **Điều tra và giảm thiểu**, đọc nguồn rủi ro và hiệu quả trước/sau của từng giải pháp. Chọn **A. Sửa nhãn** cho ca chính. G bắt đủ lỗi mô phỏng vì tên quan hệ được giữ. A phụ thuộc phát hiện đủ lỗi. H ước lượng tỷ lệ lỗi từ mẫu.
6. Với vai trò **Steward**, chọn **Duyệt giảm thiểu** để xác nhận đề xuất gắn với bản phát hành và phạm vi đang xem.
7. Trong **Báo cáo và phát hành**, chọn **Kiểm toán lại**, xem số đo trước/sau và tải HTML. Chọn **In báo cáo PDF** rồi tải PDF khi hoàn tất. Nút **Phát hành** tạo bản riêng cho đối tác sau khi cổng đạt và đã có phê duyệt.

## Đối chiếu danh tính offline

Tệp đối chiếu được gắn với seed, corpus, SHA-256 và mã `ANO_`. Tạo tệp trong evaluator rồi chọn từ mục **Đối chiếu danh tính từ tệp offline** của graph. Trình duyệt đọc trong bộ nhớ và ẩn lại khi đổi ca.

```powershell
.\.venv\Scripts\python.exe -m risk_engine twokey reveal-file --seed 4242 --corpus 15 --target ANO_00001
```

PostgreSQL `datn_demo` giữ tiến độ dự án, phê duyệt, số liệu tổng hợp và audit log. API thông thường phục vụ bản chiếu phát hành, bản quan sát P(e) và thống kê tổng hợp. Answer key, bảng gộp, ánh xạ, `move_events`, đường vi phạm từng người và tệp đối chiếu chỉ dùng offline. Vai trò trong giao diện là vai trò mô phỏng trên localhost.

Luồng v3.1 theo L0–L3 được lưu trong Phase R. [Kiểm toán và phát hành theo Phase R](../reports/v3/phase_R.md).
