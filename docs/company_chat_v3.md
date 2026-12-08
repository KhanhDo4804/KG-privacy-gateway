# Chatbot và Gateway Minh Hòa v3

Chatbot chạy trong CLI nội bộ. Kho tri thức gồm số nhân sự, quy mô theo chi nhánh và phòng ban, tình trạng dự án, kỹ năng và quy trình chia sẻ dữ liệu. Các nhóm nhân sự hoặc kỹ năng có ít hơn 10 người được lược bỏ. Mỗi phiên bản có SHA-256 của tài liệu và của manifest nguồn.

## Chuẩn bị và chạy

```powershell
.\.venv\Scripts\python.exe -m audit_storage start-local
.\.venv\Scripts\python.exe -m audit_storage migrate
.\.venv\Scripts\python.exe -m company_rag.chat prepare --seed 4242
.\.venv\Scripts\python.exe -m company_rag.chat ask --seed 4242 "Công ty có bao nhiêu dự án?"
.\.venv\Scripts\python.exe -m company_rag.chat chat --seed 4242
```

`prepare` đọc `manifest.json` và `source.json` của seed, xác minh SHA-256 rồi nạp tài liệu vào PostgreSQL. Danh bạ mô phỏng chỉ chứa họ tên và email ở dạng mã hóa. Có thể chạy lại cùng seed để kiểm tra hash. Gõ `/thoát` để kết thúc phiên.

Khi hỏi về công ty, CLI dò từ khóa tại chỗ và chọn tối đa ba đoạn tri thức. OpenRouter chỉ nhận những đoạn đã chọn để trả về mã trích dẫn. CLI xác thực từng mã và hiển thị nguyên văn đoạn nguồn. Câu hỏi gốc và lịch sử phiên ở trong CLI. Khi chưa cấu hình LLM, CLI vẫn hiển thị đoạn truy xuất và báo `pending`.

## Kiểm tra Gateway

Người vận hành cục bộ có quyền đọc vault có thể gán một hồ sơ mô phỏng khi mở phiên. CLI này dành cho demo có kiểm soát. Việc chọn hồ sơ qua tham số dòng lệnh là thao tác của người vận hành.

```powershell
.\.venv\Scripts\python.exe -m company_rag.chat chat --seed 4242 --employee SRC_00001 --ttl 300
.\.venv\Scripts\python.exe -m company_rag.chat ask --seed 4242 --employee SRC_00001 --dry-run "Email của tôi"
```

Hỏi **Email của tôi** hoặc **Họ tên của tôi** để yêu cầu đúng một trường của hồ sơ đã gán. Vault cấp alias ngẫu nhiên có thời hạn. OpenRouter nhận nhãn trường và alias. Gateway chỉ giải mã sau khi model trả chính xác alias vừa cấp và phiên, hồ sơ, trường đều còn hiệu lực. Giá trị hiển thị ở terminal nội bộ. Audit log lưu hành động và số đếm. Phản hồi liên hệ bỏ qua cache.

Chế độ `--dry-run` đếm lời gọi dự kiến và số byte của prompt. Chế độ gọi thật cần model OpenRouter có hỗ trợ structured outputs, cấu hình khóa và `LLM_LIVE=1`. [Cấu hình OpenRouter](llm_v3.md).
