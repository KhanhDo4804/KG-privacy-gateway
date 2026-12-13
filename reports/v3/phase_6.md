# Mạch v3 — Báo cáo Phase 6

Đây là báo cáo lịch sử. CLI nội bộ của Phase 6 đã được gỡ khỏi Gateway.

Ngày 03/12/2026. Đã triển khai chatbot RAG và Gateway alias theo phiên dưới dạng CLI nội bộ. Đã kiểm thử với PostgreSQL thật và phản hồi model mô phỏng trong bộ test. Smoke test OpenRouter thật đang `pending` vì máy chưa có `LLM_API_KEY` và `LLM_MODEL`.

## Kết quả triển khai

- Nạp tri thức từ dữ liệu nguồn công ty giả lập v3. Chatbot truy xuất theo từ khóa tiếng Việt, xác thực mã trích dẫn và trả đoạn nguồn đã duyệt. Khi LLM chưa sẵn sàng, CLI vẫn hiển thị tài liệu phù hợp.
- Danh bạ gồm họ tên và email mô phỏng, mã hóa trong vault. Gateway chỉ cấp alias cho một trường của hồ sơ đã gán vào phiên. Sau khi model trả đúng alias, Gateway xác minh phạm vi và thời hạn trước khi hiển thị giá trị ở terminal nội bộ.
- Tài khoản web bị từ chối truy vấn kho tri thức và vault. Test xác nhận role Gateway chỉ đọc được kho tri thức, alias giữa hai trường khác nhau và alias hết hạn hoặc lấy từ phiên khác bị từ chối.
- Các luồng LLM dùng adapter OpenRouter trong `llm_client/`. Cache riêng có nhãn model và thời điểm tạo. Audit log chỉ lưu metadata. Lượt liên hệ qua Gateway bỏ qua cache. Bản ghi Qwen lịch sử của FB15k và công ty giả lập đã được kiểm chứng lại offline.

| Seed | Tài liệu | Liên hệ mã hóa | SHA-256 kho tri thức |
| --- | ---: | ---: | --- |
| 4242 | 6 | 600 | `556aa2f6ddb753a16973004a89badccab172dab12818a4ab48d72270cc52ae51` |
| 7 | 6 | 600 | `e9dd049a237d20e7e062e93b262055a35479bf59b2c6e13447c0adde4f953f4e` |

CLI đã truy xuất tài liệu `MH-04` với 60 dự án, gồm 52 đang hoạt động và 8 đã hoàn thành. Dry run của Gateway dự kiến một lượt gọi với 249 byte prompt và ghi nhận 0 lượt gửi. Dry run tác nhân FB15k và công ty giả lập cũng ghi nhận 0 lượt gửi.

## Các lệnh đã chạy trong Phase 6

```powershell
.\.venv\Scripts\python.exe -m audit_storage start-local
.\.venv\Scripts\python.exe -m audit_storage migrate
.\.venv\Scripts\python.exe -m company_rag.chat prepare --seed 4242
.\.venv\Scripts\python.exe -m company_rag.chat prepare --seed 7
.\.venv\Scripts\python.exe -m company_rag.chat ask --seed 4242 "Công ty có bao nhiêu dự án?"
.\.venv\Scripts\python.exe -m company_rag.chat ask --seed 7 --employee SRC_00001 --dry-run "Email của tôi"
$env:STORAGE_INTEGRATION = '1'
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\python.exe web/build.py --test
```

Python chạy 94 ca, 93 đạt và 1 bỏ qua vì thiếu fixture chú thích demo FB15k. Frontend đạt 26 ca và build thành công.

## Phạm vi và việc còn lại

- CLI dành cho người vận hành cục bộ có quyền đọc vault. `--employee` chọn hồ sơ mô phỏng do người vận hành gán. Truy xuất dựa trên từ khóa và phạm vi tài liệu đã nạp.
- D6 trong đặc tả hiện tại chuyển provider mặc định từ bản thử Qwen của Phase 5 sang OpenRouter. Smoke test thật chờ model được chọn, khóa API và quyền gọi.
- D3 hiện mô tả `R(L)` chỉ dùng `IND_`. Bộ phát hành, lưới và báo cáo các Phase trước đang dùng `R(x)` với `EMP_` và `IND_`. Phase 6 xây tri thức trực tiếp từ nguồn v3 và dùng alias riêng cho danh bạ, độc lập với định dạng bản phát hành.

[Cấu hình OpenRouter](../../docs/llm_v3.md).
