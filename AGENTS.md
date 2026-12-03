# AGENTS.md — Mạch (đồ án DATN)

Mạch là hệ thống kiểm toán rủi ro tái định danh trên Knowledge Graph doanh nghiệp trước khi chia sẻ
dữ liệu. Nền khoa học là bài báo về over-masking (`external/paper/`).

**Việc đang giao:** `docs/CODEX_TASK_v3.md`. Đọc file đó trước, làm theo từng Phase, và dừng chờ
xác nhận sau mỗi Phase.

## Môi trường

- Windows + PowerShell. Python: `.\.venv\Scripts\python.exe`. Node portable ở `tmp/node-runtime`.
- PostgreSQL `127.0.0.1:55432`, Neo4j Bolt `127.0.0.1:17687`. Khởi động bằng
  `python -m audit_storage start-local`.
- Chạy web: `python -m audit_demo --host 127.0.0.1 --port 8080`.
- Test Python: `python -m unittest discover -s tests -v`.
- Test và build frontend: `python web/build.py --test`.

## Quy tắc cố định

- Dữ liệu sinh theo seed phải tái lập được từng byte; manifest ghi SHA-256.
- Answer key, bảng ánh xạ, vault và `data/private/` chỉ dùng offline. Không đưa ra API web thông
  thường, cache công khai, CSV xuất ra hay prompt LLM.
- Không chỉnh bộ sinh hay ngưỡng theo kết quả chấm. Không tạo kết quả LLM giả; chưa chạy thì ghi
  `pending`.
- Mọi lời gọi LLM đi qua `llm_client/` (provider mặc định: MuseAI). Không gọi trực tiếp SDK của nhà
  cung cấp ở chỗ khác.
- FB15k-237 (`fb15k_demo/`, `data/demo/corpora/`) là phần đối chiếu bài báo. Không đổi kết quả hay
  cách chấm của nó.
- Không commit `.env`, `.env.storage`, `data/`, khóa vault hay khóa API.
- Giao diện, tài liệu, báo cáo bằng tiếng Việt; định danh trong code bằng tiếng Anh.
- Score và margin không phải xác suất. Một đường đi trong graph không chứng minh hai node là một người.
