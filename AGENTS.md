# AGENTS.md — Gateway (đồ án DATN)

Gateway là hệ thống kiểm toán rủi ro tái định danh trên Knowledge Graph doanh nghiệp trước khi chia sẻ
dữ liệu. Nền khoa học là bài báo về over-masking (`external/paper/`).

**Việc đang giao:** Phase UI8 — giao diện Gateway mới gồm cổng nhân viên (`/user`), cổng quản trị
(`/admin`, `/admin/run`, `/admin/public-kg`, `/admin/policy`) và cổng bài báo (`/paper`). Thiết kế và lý do:
`docs/GATEWAY_APP.md`. Đã làm gì, số liệu lấy từ đâu, việc tiếp theo: `reports/ui/phase_UI8.md`.
Giao diện cũ `/company`, `/deal` và các tài liệu giao việc Codex cũ đã xóa ở UI8 (còn trong lịch sử git).
Backend (`audit_demo/`, `risk_engine/`, `company_rag/`) giữ nguyên để làm API cho cổng mới.

## Môi trường

- Windows + PowerShell. Python: `.\.venv\Scripts\python.exe`. Node portable ở `tmp/node-runtime`.
- PostgreSQL `127.0.0.1:55432`, Neo4j Bolt `127.0.0.1:17687`. Khởi động bằng
  `python -m audit_storage start-local`.
- Chạy web: `python -m audit_demo --host 127.0.0.1 --port 8080`.
- Worker kiểm toán lại và in PDF: `python -m risk_engine twokey worker --watch`.
- Test Python: `python -m unittest discover -s tests -v`.
- Test và build frontend: `python web/build.py --test`.
- Có gói npm mới trong `web/package.json`: `python web/build.py --sync` (cập nhật lockfile).
- Sửa giao diện có tự cập nhật: `python web/build.py --dev`, mở `http://127.0.0.1:5173/login`
  (Vite chuyển `/api` sang máy chủ 8080). Sửa backend Python thì phải chạy lại `python -m audit_demo`.

## Quy tắc cố định

- Dữ liệu sinh theo seed phải tái lập được từng byte; manifest ghi SHA-256.
- Answer key, `move_events`, bảng ánh xạ, bảng gộp hồ sơ công khai, đường vi phạm theo từng người,
  vault và `data/private/` chỉ dùng offline. Không đưa ra API web thông thường, cache công khai,
  CSV xuất ra hay prompt LLM.
  - Ngoại lệ duy nhất cho bảng ánh xạ, người dùng đồng ý ngày 12/12/2026: `GET /api/gateway/admin/runs/{id}/people/{ano}`
    trả bằng chứng của một mã `ANO_` (giá trị chung, ứng viên top-5 kèm điểm, ứng viên đúng, bảng 9 phương pháp) bằng
    mã NV, không có họ tên, không có `PUB_`/`SRC_`. Chỉ vai trò admin (user nhận 404), mỗi lần xem ghi một dòng
    nhật ký, `Cache-Control: no-store`, không có chức năng xuất CSV. Mọi API khác vẫn không trả mã NV.
- Không chỉnh bộ sinh hay ngưỡng theo kết quả chấm. Không tạo kết quả LLM giả; chưa chạy thì ghi
  `pending`.
  - Ngoại lệ duy nhất, ngày 12/12/2026, sau khi đã xem kết quả: cổng bản che hết đổi sang ngưỡng %
    (cận trên Wilson 95% của tỉ lệ đoán đúng top-1 ≤ 9%, không truy vấn nào mất). Lý do và cổng cũ:
    `reports/v3/phase_FM.md`. Quy tắc trên vẫn áp dụng cho mọi thứ khác, kể cả ngưỡng 9% này từ nay về sau.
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

## Giao diện Gateway (từ UI8)

- Code ở `web/src/gateway/`: React + `gateway.css` (mọi lớp có tiền tố `gw-`), không dùng Mantine.
  `Root.tsx` định tuyến; đường dẫn khác vẫn do `App.tsx` cũ xử lý. Cổng bài báo giữ Mantine + Reagraph.
- Cổng nhân viên đã nối API thật (`audit_demo/gateway.py`, `risk_engine/gateway_audit.py`, `web/src/gateway/api.ts`).
  Mọi màn admin (Dashboard, Chi tiết kiểm định, Nhật ký, Chính sách, KG công khai) và ngoại lệ đã nối API
  (`/api/gateway/admin/*`, chỉ vai trò admin). Chính sách đã duyệt ở `data/private/gateway_policy/`, có số phiên bản;
  `data.ts` chỉ còn phần mô tả tĩnh. Giữ giao diện đã duyệt (bản mẫu: https://claude.ai/artifact/Hbk6ztQjmcnSMzWnskkygs).
- API Gateway không bao giờ trả nội dung `anh_xa.tsv`, `kg_goc.tsv`, mã NV ứng với `ANO_`, hồ sơ `PUB_`, đường vi
  phạm hay đáp án, trừ endpoint chi tiết người của admin ở dòng ngoại lệ trên. Ngưỡng và KG công khai lấy ở máy
  chủ, client không gửi.
- Cổng nhân viên chỉ hiện mã `ANO_`, không bao giờ hiện tên thật. Đồ thị bằng chứng và "Hiện đáp án cục bộ" chỉ ở
  cổng admin, hiện bằng mã NV (không có họ tên), mỗi lần xem ghi nhật ký.
- Gateway không tự che dữ liệu: nhận bản nháp do pipeline của công ty xuất ra (4 file, xem
  `docs/GATEWAY_APP.md` mục 4), đo, đề xuất Fix; Bảo vệ dữ liệu duyệt.
- Đồ thị: Cytoscape.js cho đồ thị bằng chứng (bố cục cố định ba cột), Sigma.js + graphology cho KG lớn,
  Reagraph cho cổng bài báo.
