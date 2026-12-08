# OpenRouter cho kiểm toán và chatbot Minh Hòa v3

Dùng `.env.example` làm mẫu để điền `LLM_API_KEY` và `LLM_MODEL` vào `.env`.
Model do người vận hành chọn trên OpenRouter và cần hỗ trợ structured outputs.
Chỉ đặt `LLM_LIVE=1` trong lần chạy được phép gọi API. Thiếu cấu hình hoặc chưa
có kết quả chạy thật thì chức năng hiển thị **Chưa cấu hình LLM** hoặc `pending`.
[Tài liệu structured outputs của OpenRouter](https://openrouter.ai/docs/guides/features/structured-outputs).

## Gợi ý và giải thích trên giao diện

Khởi động PostgreSQL, Neo4j và web theo [luồng kiểm toán](audit_workflow_v3.md).
Chạy evaluator trong terminal riêng.

```powershell
.\.venv\Scripts\python.exe -m risk_engine workflow --watch
```

Trong **Quản lý dữ liệu**, Data Steward bấm **Gợi ý bằng LLM** và chọn nhãn trước
khi duyệt policy. Trong **Điều tra và giảm thiểu**, chọn ứng viên rồi bấm **Giải
thích bằng LLM**. Evaluator kiểm tra số dòng trích dẫn và đường nối trước khi
hiển thị nhận định về rủi ro cần rà soát.

## Thí nghiệm và kiểm chứng

Dry run báo số lượt tối đa, số byte prompt và số lời gọi đã gửi. Bỏ `--dry-run`
khi có cấu hình và quyền chạy OpenRouter. Giao thức giữ nhiệt độ 0, tối đa 5 vòng,
150 dòng đầu và tối đa 25 dòng mới mỗi vòng. Model có thể dự đoán, yêu cầu lấy
thêm bằng chứng hoặc báo thiếu bằng chứng.

```powershell
.\.venv\Scripts\python.exe code.py llm-run --rate 05 --cases-only --limit 1 --dry-run
.\.venv\Scripts\python.exe -m risk_engine llm-agent --seed 4242 --level L3 --exposure mid --limit 3 --dry-run
```

Bộ kiểm chứng phát lại truy xuất, kiểm tra trích dẫn và đối chiếu nhãn offline.
Dùng đường dẫn do lần chạy OpenRouter in ra với `llm-verify` cho FB15k hoặc
`llm-agent --verify` cho Minh Hòa. Tác nhân Minh Hòa nhận hồ sơ `PUB_` làm ứng viên.

## Cache và quyền riêng tư

SQLite tại `data/private/llm_cache/requests.sqlite3` lưu phản hồi theo mục đích,
provider, model, SHA-256 của prompt và tham số. Kết quả đã lưu có thời điểm chạy
gốc và dùng được khi tắt `LLM_LIVE` nếu cấu hình cùng model. Audit log chỉ ghi
metadata của lời gọi. Client thử lại tối đa ba lần với HTTP 429 hoặc 5xx.
Mỗi lần thử tính vào `LLM_MAX_CALLS_PER_RUN`.

Prompt được quét trước khi gửi. Luồng chatbot chỉ gửi tài liệu đã duyệt, còn
Gateway gửi alias có hiệu lực một phiên và bỏ qua cache phản hồi liên hệ.
[Hướng dẫn chatbot và Gateway](company_chat_v3.md).
