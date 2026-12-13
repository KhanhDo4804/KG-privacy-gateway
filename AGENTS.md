# AGENTS.md — Gateway (đồ án DATN)

Gateway là hệ thống kiểm toán rủi ro tái định danh trên Knowledge Graph doanh nghiệp trước khi chia sẻ
dữ liệu. Nền khoa học là bài báo về over-masking (`external/paper/`).

**Việc đang giao:** Phase LP — backend yêu cầu kiểm định và LLM soạn nháp chính sách cho miền mới. Đặc tả ở
`docs/TASK_LLM_POLICY.md`. Hợp đồng API, kết quả kiểm tra và phần giao diện còn lại ở `reports/ui/phase_LP.md`.
Thiết kế Gateway ở `docs/GATEWAY_APP.md`. Cổng nhân viên, cổng quản trị và cổng bài báo hiện có thuộc Phase UI8
(`reports/ui/phase_UI8.md`).
Giao diện cũ `/company`, `/deal` và các tài liệu giao việc Codex cũ đã xóa ở UI8 (còn trong lịch sử git).
Backend Gateway ở `audit_demo/`, `risk_engine/` và `audit_storage/`.

## Môi trường

- Windows + PowerShell. Python: `.\.venv\Scripts\python.exe`. Node portable ở `tmp/node-runtime`.
- PostgreSQL `127.0.0.1:55432`, Neo4j Bolt `127.0.0.1:17687`. Khởi động bằng
  `python -m audit_storage start-local`.
- Chạy web: `python -m audit_demo --host 127.0.0.1 --port 8080`.
- Lưu trữ Gateway: chạy `audit_storage/sql/setup_gateway.sql` bằng `psql` để tạo schema, bảng và quyền truy cập.
  Đặt `GATEWAY_POSTGRES_DSN` trong `.env.storage` rồi chạy `python -m audit_storage import-gateway` khi đã dừng web
  để nhập dữ liệu cũ. Xem lệnh thiết lập trong `docs/GATEWAY_APP.md` mục 5. Các file TSV vẫn nằm trong kho riêng tư.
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
  - Hai loại demo Minh Hòa dùng họ tên giả lập làm khóa tên trong `kg_goc.tsv` và `anh_xa.tsv`, gồm hậu tố trùng tên
    của corpus. Hai file này chỉ dùng để kiểm định nội bộ. Bản chỉ che nhạy cảm giữ khóa tên trong `ban_nhap.tsv` và TSV
    xuất sau Fix. Bản che hết chỉ dùng `ANO_` cho nhân viên trong bản nháp và TSV đã sửa, không chứa họ tên.
  - `POST /api/gateway/audit` và `POST /api/gateway/runs/{id}/fix` trả cho tài khoản gửi file tên theo bảng ánh xạ
    của những người Gateway đoán đúng ở bước tương ứng, kèm các loại thông tin thường trùng với hồ sơ dự đoán.
    Áp dụng cho mọi bộ file hợp lệ ở cả hai loại dữ liệu. Phản hồi dùng `Cache-Control: no-store`.
    Danh sách chỉ có trong các phản hồi này, không thêm vào nhật ký,
    hồ sơ lần chạy hay file xuất. Bảng ánh xạ đầy đủ và giá trị nhạy cảm vẫn ở máy chủ.
  - `GET /api/gateway/admin/runs/{id}/people/{ano}` là ngoại lệ để xem chi tiết từng người qua API.
    Endpoint trả bằng chứng một mã, ứng viên kèm họ tên và mã NV, điểm và bảng 9 phương pháp. Chỉ admin (user nhận 404),
    mỗi lần xem ghi nhật ký, `Cache-Control: no-store`, không có `PUB_`/`SRC_` hay chức năng xuất CSV.
- Không chỉnh bộ sinh hay ngưỡng theo kết quả chấm. Không tạo kết quả LLM giả; chưa chạy thì ghi
  `pending`.
  - Ngoại lệ thứ nhất, ngày 12/12/2026, sau khi đã xem kết quả: cổng bản che hết đổi sang ngưỡng %
    (cận trên Wilson 95% của tỉ lệ đoán đúng top-1 ≤ 9%, không truy vấn nào mất). Lý do và cổng cũ:
    `reports/v3/phase_FM.md`. Quy tắc trên vẫn áp dụng cho mọi thứ khác, kể cả ngưỡng 9% này từ nay về sau.
  - Ngoại lệ thứ hai, ngày 13/12/2026, cũng sau khi đã có kết quả: cổng bản chỉ che nhạy cảm trên Gateway có thêm điều kiện
    **0 fact nhạy cảm nằm trên tên thật**, cho mọi miền. Lý do: kiểm thử đối kháng nộp `kg_goc.tsv` (chưa che gì) làm bản nháp mà
    cổng vẫn báo Đạt. Điều kiện này chỉ làm cổng chặt hơn; các điều kiện và mốc cũ giữ nguyên. Chi tiết: `reports/ui/phase_LP.md`.
- Mọi lời gọi LLM đi qua `llm_client/` (đang dùng yonsepo, xem dưới; mặc định trong code: OpenRouter; không dùng model local). Không gọi trực tiếp SDK của nhà
  cung cấp ở chỗ khác.
  - Ngoại lệ thứ nhất, người dùng đồng ý ngày 12/12/2026: provider `qwen_local` (Qwen3-8B Q4_K_M qua `python -m local_llm serve`,
    chỉ địa chỉ loopback) cho thí nghiệm tác nhân đoán danh tính closed-book theo bài báo trên bản hai khóa
    (`python -m risk_engine twokey llm-run`). Chạy offline, kết quả báo riêng với 9 phương pháp, không đổi cổng phát hành
    hay cách chấm. Prompt chỉ có fact của bản phát hành với mã `PERS_`/`VALUE_`, không có họ tên, bảng ánh xạ hay đáp án.
  - Ngoại lệ thứ hai, người dùng đồng ý ngày 13/12/2026: provider `yonsepo` (cổng trung gian tương thích OpenAI,
    `https://yonsepo.tech/v1`) chỉ cho mục đích soạn nháp chính sách (`policy_draft`, Phase LP).
    Báo cáo ghi provider và `served_model`. Prompt không có triple, giá trị node, họ tên, mã `ANO_`, bảng ánh xạ hay đáp án.
  - **Cấu hình LLM đang dùng (chốt 13/12/2026): yonsepo, model gpt-6.**
    - `.env` đặt `LLM_PROVIDER=yonsepo`, `LLM_BASE_URL=https://yonsepo.tech/v1`, `LLM_MODEL=gpt-6`.
    - Dùng cho cả demo soạn nháp và thí nghiệm mục 10 của `docs/TASK_LLM_POLICY.md`. Không hỏi lại việc chọn nhà cung cấp.
    - "Mặc định OpenRouter" chỉ là giá trị mặc định trong code khi `.env` không đặt provider.
    - Các lệnh LLM offline cũ báo "Chưa cấu hình LLM" khi `.env` đặt yonsepo. Đây là điều chấp nhận được.
    - Ba hạn chế phải ghi trong mọi báo cáo dùng yonsepo: cổng chèn khoảng 4.120 token chỉ dẫn ẩn mỗi lần gọi;
      `temperature` và `seed` không có tác dụng (cùng prompt, `temperature=0`, cùng seed vẫn ra kết quả khác nhau);
      không có cờ yêu cầu không lưu dữ liệu.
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
- API Gateway giữ nội dung `anh_xa.tsv`, `kg_goc.tsv`, bảng gộp hồ sơ `PUB_` và đáp án ở máy chủ. Ngưỡng và KG công khai
  cũng lấy ở máy chủ. Kết quả kiểm định và kết quả sau Fix của nhân viên có danh sách người được đoán đúng theo ngoại lệ trên.
  File TSV đính kèm sau Fix là bản dữ liệu đã sửa và giữ tên ở bản chỉ che nhạy cảm.
- Đồ thị bằng chứng và "Hiện đáp án cục bộ" chỉ ở cổng admin. Ứng viên là nhân viên hiện họ tên kèm mã NV,
  theo ngoại lệ chi tiết một người ở trên.
- Gateway không tự che dữ liệu: nhận bản nháp do pipeline của công ty xuất ra (4 file, xem
  `docs/GATEWAY_APP.md` mục 4), đo, đề xuất Fix; Bảo vệ dữ liệu duyệt.
- Đồ thị: Cytoscape.js cho đồ thị bằng chứng (bố cục cố định ba cột), Sigma.js + graphology cho KG lớn,
  Reagraph cho cổng bài báo.
