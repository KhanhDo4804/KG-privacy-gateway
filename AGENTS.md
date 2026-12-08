# AGENTS.md — Gateway (đồ án DATN)

Gateway là hệ thống kiểm toán rủi ro tái định danh trên Knowledge Graph doanh nghiệp trước khi chia sẻ
dữ liệu. Nền khoa học là bài báo về over-masking (`external/paper/`).

**Việc đang giao:** Thực hiện `docs/CODEX_PHASE_UI.md` (làm lại web, màn "Luồng bài báo" với Reagraph)
theo từng Phase con UI0–UI5 và dừng chờ xác nhận sau mỗi Phase. Phase M đã xong; nền dự án ở
`docs/CODEX_TASK_v3.md` và `docs/CODEX_PHASE_M.md`.

## Môi trường

- Windows + PowerShell. Python: `.\.venv\Scripts\python.exe`. Node portable ở `tmp/node-runtime`.
- PostgreSQL `127.0.0.1:55432`, Neo4j Bolt `127.0.0.1:17687`. Khởi động bằng
  `python -m audit_storage start-local`.
- Chạy web: `python -m audit_demo --host 127.0.0.1 --port 8080`.
- Worker kiểm toán lại và in PDF: `python -m risk_engine twokey worker --watch`.
- Test Python: `python -m unittest discover -s tests -v`.
- Test và build frontend: `python web/build.py --test`.

## Quy tắc cố định

- Dữ liệu sinh theo seed phải tái lập được từng byte; manifest ghi SHA-256.
- Answer key, `move_events`, bảng ánh xạ, bảng gộp hồ sơ công khai, đường vi phạm theo từng người,
  vault và `data/private/` chỉ dùng offline. Không đưa ra API web thông thường, cache công khai,
  CSV xuất ra hay prompt LLM.
- Không chỉnh bộ sinh hay ngưỡng theo kết quả chấm. Không tạo kết quả LLM giả; chưa chạy thì ghi
  `pending`.
- Mọi lời gọi LLM đi qua `llm_client/` (provider mặc định: OpenRouter; không dùng model local). Không gọi trực tiếp SDK của nhà
  cung cấp ở chỗ khác.
- Minh Hòa v3.2 phát hành theo corpus hai khóa. `ANO_` là khóa nhạy cảm `m_v`, node tên là
  `c_v`. `PUB_` chỉ dùng cho KG công khai trong thí nghiệm mở rộng. `IND_` chỉ dùng cho mã người
  của FB15k-237. Kết quả Minh Hòa v3.1 theo L0–L3 được lưu để đối chiếu Phase R.
- FB15k-237 (`fb15k_demo/`, `data/demo/corpora/`) là phần đối chiếu bài báo. Không đổi kết quả hay
  cách chấm của nó.
- Không commit `.env`, `.env.storage`, `data/`, khóa vault hay khóa API.
- Giao diện, tài liệu, báo cáo bằng tiếng Việt; định danh trong code bằng tiếng Anh.
- Score và margin không phải xác suất. Một đường đi trong graph không chứng minh hai node là một người.
