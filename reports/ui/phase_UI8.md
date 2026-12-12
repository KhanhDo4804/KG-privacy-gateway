# Phase UI8 · Giao diện Gateway mới: cổng nhân viên, cổng quản trị, cổng bài báo

Ngày: 11–12/12/2026. Thiết kế và lý do: [`docs/GATEWAY_APP.md`](../../docs/GATEWAY_APP.md).

## Chạy demo

Mọi lệnh chạy trong PowerShell, từ thư mục gốc của repo. Đã đi lại toàn bộ đường demo ngày 12/12/2026 (Edge 159 headless,
bản build, máy chủ cổng 8080) ngay sau `reset-demo`; thời gian dưới đây lấy từ lần đó, tính từ lúc bấm đến khi màn hiện kết quả.

### Khởi động từ máy vừa bật

```powershell
.\.venv\Scripts\python.exe web/build.py --test                      # test và build web/dist (khoảng 30 giây)
.\.venv\Scripts\python.exe -m risk_engine.gateway_audit reset-demo  # đưa demo về trạng thái sạch
.\.venv\Scripts\python.exe -m audit_demo --host 127.0.0.1 --port 8080
```

Mở `http://127.0.0.1:8080/login`.

- **Database:** không cần. Gateway (`/login`, `/user`, `/admin…`) chỉ dùng file trong `data/private/`. Lần đi thử chạy với
  PostgreSQL và Neo4j đang tắt, cổng bài báo `/paper` vẫn hiện đủ. `python -m audit_storage start-local` chỉ cần cho các
  công cụ cũ đọc database.
- **Lần đầu trên máy mới:** xem "Cài đặt một lần" ở mục "API màn nhân viên" (`.env` và chính sách đã duyệt). Bộ 4 file demo
  phải có sẵn ở `data/private/gateway_demo/4242/` (lệnh ở mục "Bộ file demo").
- `reset-demo` chuyển các lần kiểm định, nhật ký và chính sách hiện có vào `data/private/gateway_archive/<thời điểm>/` (không
  xóa), rồi tạo lại chính sách v1, ngưỡng 9%. Nên tắt máy chủ trước khi chạy.

### Tài khoản

Mật khẩu nằm trong `.env` (`GATEWAY_PASSWORD_LAN`, `GATEWAY_PASSWORD_QUAN`, `GATEWAY_PASSWORD_HOA`), không ghi ở đây.

| Vai | Tài khoản | Dùng để |
|---|---|---|
| Nhân viên | `lan.tran@minhhoa.test` (Lan Trần, Phòng CNTT) | Tải file, kiểm định, Fix, xuất, gửi ngoại lệ |
| Nhân viên thứ hai | `quan.le@minhhoa.test` (Quân Lê, Tài chính) | Cho thấy không mở được lần kiểm định của người khác (không bắt buộc) |
| Bảo vệ dữ liệu (admin) | `hoa.nguyen@minhhoa.test` (Hoa Nguyễn) | Dashboard, chi tiết người, chính sách, ngoại lệ, KG công khai, nhật ký |

Nên mở hai cửa sổ trình duyệt riêng (ví dụ một cửa sổ thường, một cửa sổ InPrivate) để đăng nhập hai vai cùng lúc. Đăng nhập
lại trong cùng cửa sổ sẽ mất màn kết quả đang mở của nhân viên.

### Đường đi demo

File demo ở `data/private/gateway_demo/4242/nhay_cam_v3_3/` và `.../che_het/`; chọn 4 file ở bước "Tải file".

| # | Vai | Thao tác | Thấy gì | Thời gian |
|---|---|---|---|---:|
| 1 | Nhân viên | Chỉ che nhạy cảm → Kiểm định | Chưa đạt: 448 vi phạm, 1.959 cờ G; 61/600 mã bị PPR nối đúng (10,2%) | 1,6 s |
| | | Fix | Đạt: 0 vi phạm, 0 mã nối đúng, 1.959 cạnh đã chuyển, giữ 100% fact thường | 0,8 s |
| | | Xuất bản đã sửa | `ban_nhap_da_sua.tsv`, 455.011 B, 14.466 dòng | 0,1 s |
| 2 | Nhân viên | Che hết → Kiểm định | Chưa đạt: Jaccard 196/600 (32,7%), cận trên 36,5% > 9% | 4,5 s |
| | | Fix | Đạt ở bước 1: 25/600, cận trên 6,1%; bước 2 "Không cần chạy"; giữ 49% giá trị chi tiết | 2,4 s |
| | | Xuất bản đã sửa | `ban_nhap_da_sua.tsv`, 351.872 B, 9.399 dòng | 0,1 s |
| 3 | Admin | Dashboard | 2 lần kiểm định, 2 Đạt, 2 đã xuất; bảng thang Fix tham khảo | 0,1 s |
| | | Mở lần chạy chỉ che nhạy cảm, bấm `ANO_00022` | Đồ thị ba cột; PPR chọn đúng NV0028 (hạng 1), Jaccard chọn sai (người đúng hạng 32); "Hiện đáp án cục bộ" | 0,1 s + 0,2 s |
| | | Mở lần chạy che hết, bấm `ANO_00003` | Jaccard và PPR cùng chọn "Hồ sơ công khai của NV0340" | 0,1 s + 0,5 s |
| 4 | Admin | Chính sách → ngưỡng 6 → Lưu thành v2 | "Ngưỡng bản che hết 9,0% → 6,0%" | 0,3 s |
| | Nhân viên | Che hết → Kiểm định lại → Fix | Bước 1 cận trên 6,1%: Chưa đạt; **bước 2** 22/600, cận trên 5,5%: Đạt | 4,3 s + 4,3 s |
| | | Xuất | `ban_nhap_da_sua.tsv`, 345.107 B, 9.207 dòng | 0,1 s |
| 5 | Admin | Ngưỡng 5 → Lưu thành v3 | "6,0% → 5,0%" | 0,3 s |
| | Nhân viên | Kiểm định lại → Fix | Cả hai bước Chưa đạt (bước 2 cận trên 5,5% > 5%); nút Xuất khóa; hiện khung "Yêu cầu ngoại lệ" | 4,3 s + 4,2 s |
| | | Ghi lý do → Gửi yêu cầu ngoại lệ | "Đang chờ Bảo vệ dữ liệu duyệt" | 0,05 s |
| | Admin | Dashboard → Ngoại lệ chờ duyệt → ghi chú → Duyệt ngoại lệ | Hết yêu cầu chờ | 0,2 s + 0,03 s |
| | Nhân viên | Kiểm tra trạng thái → Xuất theo ngoại lệ | "Đã được duyệt"; `ban_nhap_da_sua_ngoai_le.tsv`, 345.304 B, dòng đầu `# XUẤT THEO NGOẠI LỆ: bản này CHƯA ĐẠT cổng phát hành…` | 0,03 s + 0,03 s |
| (thêm) | Admin | KG công khai; Nhật ký; Cổng bài báo | Đồ thị con quanh Hà Nội 150 node, 541 cạnh; nhật ký đủ các bước trên; `/paper` | 0,3 s; 0,2 s |

- Đăng nhập mất 0,4 s.
- Sau demo, chạy lại `reset-demo` để trả ngưỡng về 9% và chính sách về v1. Các lần kiểm định của buổi demo nằm trong
  `data/private/gateway_archive/`.
- Ảnh chụp của lần đi thử: `data/private/screens/2026-12-12_demo_walk/` (không commit, vì ảnh admin có mã NV ứng với `ANO_`).
  Ảnh của lần chạy thử phần B: `data/private/screens/2026-12-12_api_admin_B/`.

## Mục tiêu

Theo gợi ý của thầy hướng dẫn: làm lại phần ứng dụng thành **hai giao diện có phân quyền**:
- **user** (nhân viên, ít rành kỹ thuật): tải file, kiểm định, Fix, xuất bản đã sửa;
- **admin** (Bảo vệ dữ liệu): dashboard, chi tiết người bị lộ, chính sách, KG công khai.

Thêm một cổng cho **luồng bài báo** giữ nguyên màn Reagraph hiện có. Giao diện cũ `/company`, `/deal`
không dùng cho demo nữa và được xóa ở mục 5.

## Đã làm

### 1. Bản mẫu giao diện (đã duyệt)

https://claude.ai/artifact/Hbk6ztQjmcnSMzWnskkygs — 7 màn bấm qua lại được: Đăng nhập, Cổng nhân viên,
Admin (Dashboard, Chi tiết kiểm định, KG công khai, Chính sách), Cổng bài báo. Code trong `web/` làm
theo đúng bản mẫu này.

### 2. Code (`web/src/gateway/`, React + CSS riêng, không dùng Mantine)

| File | Vai trò |
|---|---|
| `Root.tsx` | Định tuyến theo `window.location.pathname`. Đường dẫn khác (`/paper`, `/company`, `/deal`) vẫn do `App.tsx` cũ xử lý |
| `Login.tsx`, `Logo.tsx` | Đăng nhập; phân vai theo email (`hoa…`/`admin…` → admin), lưu `sessionStorage` khóa `gateway.account`. Chưa chặn truy cập giữa hai cổng |
| `UserPortal.tsx` | Cổng nhân viên `/user` |
| `PolicyView.tsx` | Khung xem chính sách (chỉ đọc) trong cổng nhân viên |
| `AdminLayout.tsx` | Thanh trái của cổng admin |
| `AdminDashboard.tsx` | `/admin` |
| `AdminRun.tsx`, `EvidenceGraph.tsx` | `/admin/run`; đồ thị bằng chứng vẽ bằng **Cytoscape.js**, bố cục cố định ba cột, xuất PNG |
| `AdminPublicKG.tsx`, `PublicKgGraph.tsx` | `/admin/public-kg`; đồ thị toàn cảnh vẽ bằng **Sigma.js + graphology**, bố cục ForceAtlas2 |
| `AdminPolicy.tsx` | `/admin/policy` |
| `data.ts` | Dữ liệu mẫu của cổng admin (chưa nối API) và hàm `evaluatePerson` tính điểm minh họa cho 9 phương pháp. Cổng nhân viên không dùng nữa (mục "API màn nhân viên") |
| `gates.ts` | Cổng phát hành của hai loại dữ liệu, số thật của thang Fix bản che hết, ngưỡng và nhật ký đổi ngưỡng |
| `FullMaskGateTable.tsx` | Bảng thang Fix bản che hết theo cổng mới và cổng cũ, dùng ở `/admin` và `/admin/run` |
| `gateway.css` | Kiểu dáng; mọi lớp có tiền tố `gw-` để không đụng `styles.css` cũ |

### 3. Sửa file có sẵn

| File | Thay đổi |
|---|---|
| `web/src/main.tsx` | Render `Root` thay cho `App` |
| `web/src/Header.tsx` | Ở `/paper`, liên kết thứ hai là "Đăng nhập Gateway" (`/login`); ở luồng công ty cũ giữ nguyên |
| `web/package.json` | Thêm `cytoscape`, `graphology`, `graphology-layout-forceatlas2`, `sigma`; dev: `@types/cytoscape`, `graphology-types` |
| `web/build.py` | Thêm `--sync` (`npm install`, cập nhật lockfile khi có gói mới) và `--dev` (chạy Vite dev, tự cập nhật khi sửa code) |
| `web/index.html` | Tiêu đề trang: "Gateway" |
| `audit_demo/app.py` | Phục vụ SPA cho `/login`, `/user`, `/admin`, `/admin/run`, `/admin/public-kg`, `/admin/policy` |

### 4. Chỉnh theo yêu cầu sau khi xem

- Trang đăng nhập: bỏ khối giới thiệu bên trái và ba thẻ tài khoản trình diễn.
- Cổng nhân viên: thêm nút **Xem chính sách**; bỏ chữ "· do Bảo vệ dữ liệu quản lý"; bỏ khung
  **Trợ lý giải thích**, bỏ dòng thông báo đỏ/xanh dưới ba ô kết quả, bỏ cột **Nguyên nhân**.
- Trong `data.ts` vẫn còn `ASSISTANT_CHIPS`, `explainBefore/After` và trường `cause` nhưng màn hình không
  dùng nữa. Có thể xóa khi dọn dẹp.

### 5. Dọn những thứ không thuộc luồng hiện tại

Bạn chọn xóa 4 nhóm, commit git trước khi xóa. Chạy một lần từ thư mục gốc:

```powershell
powershell -ExecutionPolicy Bypass -File tmp\cleanup_ui8.ps1
```

Script: (1) `git add -A` và commit trạng thái hiện tại; (2) đưa vào **Thùng rác** của Windows (khôi phục được):
giao diện cũ `/company`, `/deal` trong `web/src` (26 file, gồm `company.test.tsx`, `deal.test.tsx`),
`docs/CODEX_*.md`, `reports/ui/phase_UI0–UI7` và thư mục ảnh `ui3`, `ui5`, `ui6`, `ui7`, mọi thứ trong
`tmp/` trừ `node-runtime`, `storage-runtime`, `npm-cache`, `llama-runtime`, `pdfs`, `research`;
(3) commit lần hai cho phần đã xóa. `tmp/` nằm trong `.gitignore` nên phần xóa trong `tmp/` chỉ còn ở
Thùng rác.

Giữ lại: toàn bộ backend, `reports/v3/` (kết quả nghiên cứu, có Phase N), các tài liệu dữ liệu trong
`docs/`. `App.tsx` chỉ còn `/paper` và trang chuyển tiếp; `Header.tsx` chỉ còn cho cổng bài báo.
`web/README.md` bỏ phần mô tả màn cũ; `README.md` và `docs/audit_workflow_v3.md` có ghi chú UI8 ở đầu.

## Dữ liệu trên màn hình

Từ phần API admin (B), mọi màn đều lấy số từ API. `data.ts` chỉ còn phần mô tả tĩnh: tên hiển thị của quan hệ, quy tắc Fix,
mô hình kênh và nhiễu của KG công khai. Danh sách dưới đây là các số nghiên cứu mà màn hình phải khớp.

- **Số nghiên cứu thật** (seed 4242):
  - Hai khóa v3.3 corpus 15 (Phase N): PPR nối đúng 61/600 (10,17%), 448 vi phạm, 84 fact nhạy cảm
    lộ, G gắn cờ 1.959 cạnh, H 15/60.
  - Che hết L2 mức vừa (báo cáo UI7, nay xem trong lịch sử git): Jaccard 196/600 (32,7%); số người nối theo
    trường (kỹ năng 297, chức danh 245, năm vào làm 154, phòng ban 62, dự án 57).
  - Che hết sau Fix theo thang (Phase FM, [`reports/v3/phase_FM.md`](../v3/phase_FM.md), mức vừa), trong
    `gates.ts` (`FULL_MASK_MID_4242`):
    - gốc 196/600, khoảng tin cậy 95% 29,0–36,5%;
    - bước 1 25/600 (4,2%; 2,8–6,1%), bước 2 22/600 (3,7%; 2,4–5,5%);
    - truy vấn 6 đúng, 3 gộp, 0 mất sau Fix; giữ nguyên giá trị chi tiết 49% sau bước 1, 47% sau bước 2.
  - KG công khai: 1.648 / 2.091 / 2.504 hồ sơ ở mức thấp/vừa/cao (báo cáo UI7). Mô hình kênh và nhiễu lấy từ
    `plan_v3_2.json`.

## Cổng phát hành

- **Ngưỡng đã chốt** ngày 12/12/2026, chỉ Đạt / Chưa đạt (`docs/GATEWAY_APP.md` mục 6, `releaseGates` trong
  `gates.ts`). Đạt thì nhân viên tự xuất; Steward chỉ duyệt ngoại lệ.
  - **Chỉ che nhạy cảm:** `release_gate` của plan v3.2, đặt trước khi chấm.
  - **Che hết:** cổng theo %, chốt ngày 12/12/2026 **sau khi đã thấy kết quả Phase FM**. Đạt khi cận trên
    Wilson 95% của tỉ lệ đoán đúng top-1 (phương pháp cấu trúc mạnh nhất) ≤ ngưỡng (mặc định 9%, theo mốc 0,09
    của EMA Policy 0070 / Health Canada PRCI, chỉ là mốc tham chiếu) và không truy vấn nào bị mất.
    Cổng cũ (so với kỳ vọng đoán ngẫu nhiên hai bước) chỉ còn là số tham khảo.
- **Cổng nhân viên, bản che hết:**
  - hiện tỉ lệ đoán đúng, khoảng tin cậy 95%, mốc "cận trên ≤ 9%" và Đạt / Chưa đạt;
  - trước Fix **Chưa đạt** (cận trên 36,5%); sau Fix thang dừng ở bước 1, **Đạt** (cận trên 6,1%), nút Xuất mở;
  - nhân viên không chỉnh được ngưỡng; chính sách (chỉ xem) hiện ngưỡng đang áp dụng;
  - nếu ngưỡng chặt hơn làm bản sau Fix Chưa đạt: nút Xuất khóa, có nút Gửi yêu cầu ngoại lệ và gợi ý
    "Có thể bớt trường gửi đi, chuyển sang dữ liệu chỉ che nhạy cảm, hoặc gửi yêu cầu ngoại lệ."
  - Trạng thái "Chưa có kết quả" (`pending`) đã bỏ, vì cả hai loại dữ liệu đều đã có số.
- **Admin:**
  - `/admin/policy` có ô chỉnh ngưỡng bản che hết: chỉ nhận giá trị > 0 và ≤ 9%, kèm dòng nguồn EMA / Health
    Canada. Từ phần B, ngưỡng lưu ở máy chủ (`policy.json`), mỗi lần đổi tăng phiên bản chính sách và ghi nhật ký.
  - `/admin` và `/admin/run` có bảng thang Fix bản che hết: kết quả theo cổng mới, kèm cổng cũ làm số tham khảo.

## Bộ file demo

Ngày 12/12/2026. Bộ 4 file đầu vào thật cho Gateway, xuất từ dữ liệu Minh Hòa (định dạng: `docs/GATEWAY_APP.md`
mục 4). Chưa sửa giao diện, chưa làm API.

```powershell
.\.venv\Scripts\python.exe generate_data.py --profile v3 --variant inverse --seed 4242   # khi máy chưa có v3.3
.\.venv\Scripts\python.exe -m risk_engine.export_gateway --seed 4242 --seed 7 --kind nhay_cam --two-key v3_3 --two-key v3_2 --kind che_het --check
```

- **Lệnh:** `risk_engine/export_gateway.py`.
  - `--two-key` chọn phiên bản bản hai khóa (mặc định `v3_3`).
  - `--corpus` chọn corpus của bản hai khóa (mặc định 15).
  - `--check` đọc lại 4 file, chấm, so với kết quả đã lưu và in thời gian.
- **Nơi ghi:** `data/private/gateway_demo/<seed>/<thư mục>/`, gồm 4 file và `manifest.json` (SHA-256, số byte, số
  dòng từng file). Thư mục: `nhay_cam_v3_3`, `nhay_cam` (bản v3.2) và `che_het`.
  - Không ghi vào `data/public/` như đề xuất ban đầu, vì `anh_xa.tsv` là bảng ánh xạ, và cùng với `kg_goc.tsv` nó tạo
    thành đáp án. Lệnh từ chối mọi thư mục dưới `data/public/`.
  - `data/` không commit.
- **Hai loại:**
  - `nhay_cam`, corpus 15 (bản nháp có lỗi gán nhãn MOVE):
    - **v3.3** (xuất quan hệ tổ chức hai chiều, Phase N) là **bộ demo chính** từ 12/12/2026. Bộ này khớp số trên màn
      nhân viên và luồng bài báo.
    - v3.2 (một chiều) giữ trong thư mục `nhay_cam` để tham khảo.
  - `che_het`: bản L2 của v3.1, chính là bản mà `deal.py` và thang Fix chấm.
- **Chuyển sang v3.3:**
  - Máy làm việc chưa có `data/private/company_v3_3`, nên tôi sinh lại bằng lệnh của Phase N.
  - Manifest sinh lại khớp `manifest_sha256` trong `two_key_grid_<seed>_inverse.json`, và các báo cáo profile không đổi
    byte nào.
  - Điều kiện bạn đặt trước: Fix trên v3.3 phải về 0 vi phạm, 0 cờ thì mới dùng làm bộ chính. Kết quả đã thỏa ở cả
    hai seed (bảng dưới).
- **Mã nhân viên `NV0001…NV0600`:** đánh số theo thứ tự khóa tên của bản hai khóa (họ tên, kèm hậu tố khi trùng tên).
  - Ở bản `nhay_cam`, node tên `c_v` được thay bằng mã này, nên không file nào chứa họ tên.
  - Vì mã giữ đúng thứ tự sắp xếp của tên, cả 9 phương pháp cho cùng kết quả với bản có tên. Đã thử trên cả 8
    corpus v3.2 seed 4242: số đúng và MRR trùng khít. Nếu dùng mã `SRC_` theo thứ tự khác thì đối chứng ngẫu nhiên
    toàn cục lệch 1 người.
- **`quan_he.csv`** có thêm 3 cột so với thiết kế ban đầu.
  - `kieu_dau`, `kieu_duoi` (bạn chọn): file triple không ghi kiểu node, mà phải có kiểu mới dựng lại được đồ thị và
    ghép được với KG công khai.
  - `chieu_xuoi` (thêm khi chuyển sang v3.3): với quan hệ chiều ngược như `department_has_member`, ghi tên quan hệ chiều
    xuôi; các quan hệ khác để trống.
    - Lý do: cổng đếm fact thường theo chiều xuôi (quy ước của Phase N). Thiếu cột này, Gateway sẽ đếm chiều ngược như
      một fact riêng, và tỉ lệ giữ fact sẽ sai.
    - Cột này chỉ ghi lại quy ước đã có. Nó không đổi ngưỡng hay cách chấm.
    - Bản v3.3 có 6 cặp. Bản v3.2 và bản che hết để trống cột này.
  - `nguoi_ngoai_biet` = `co` khi KG công khai mức cao có quan hệ đó gắn trên hồ sơ `PUB_`.
  - `loai`: quan hệ thường của kế hoạch là `thuong`, 4 quan hệ nhạy cảm là `nhay_cam`, quan hệ phân cấp là `danh_muc`.
- **Không có trong 4 file:** họ tên, mã `SRC_`, hồ sơ `PUB_`, email, `move_events`, answer key, bảng gộp hồ sơ công khai.
  KG công khai và bảng định danh hồ sơ công khai là phần admin giữ. Khi kiểm tra vòng lại, phần này được dựng trong bộ
  nhớ (đổi mã nguồn sang mã NV) và không ghi ra file.

### Kích thước

| Seed | Thư mục | `ban_nhap.tsv` | `kg_goc.tsv` | `anh_xa.tsv` | `quan_he.csv` |
|---:|---|---:|---:|---:|---:|
| 4242 | nhay_cam_v3_3 | 460.888 B · 14.466 dòng | 452.725 B · 14.466 dòng | 10.200 B · 600 dòng | 1.710 B · 33 quan hệ |
| 4242 | nhay_cam (v3.2) | 388.286 B · 12.451 dòng | 380.843 B · 12.451 dòng | 10.200 B · 600 dòng | 1.329 B · 27 quan hệ |
| 4242 | che_het | 335.200 B · 9.940 dòng | 355.852 B · 11.740 dòng | 10.200 B · 600 dòng | 1.157 B · 23 quan hệ |
| 7 | nhay_cam_v3_3 | 460.246 B · 14.444 dòng | 452.050 B · 14.444 dòng | 10.200 B · 600 dòng | 1.710 B · 33 quan hệ |
| 7 | nhay_cam (v3.2) | 388.031 B · 12.441 dòng | 380.576 B · 12.441 dòng | 10.200 B · 600 dòng | 1.329 B · 27 quan hệ |
| 7 | che_het | 334.831 B · 9.928 dòng | 355.519 B · 11.728 dòng | 10.200 B · 600 dòng | 1.157 B · 23 quan hệ |

Hai phiên bản hai khóa dùng chung mã NV, nên `anh_xa.tsv` của chúng giống hệt nhau. Cả thư mục khoảng 4,7 MB. Xuất lại ra đúng từng byte: lần xuất thứ hai báo `unchanged`, và có test so hai lần dựng.

### Kiểm tra vòng lại

Đọc lại 4 file (kiểm tra SHA-256 theo manifest, số cột, quan hệ có trong `quan_he.csv`, mỗi `ANO_` có trong
`anh_xa.tsv`, mỗi node chỉ một kiểu), dựng lại đồ thị, chấm, rồi so với kết quả đã lưu.

- **Bản che hết:**
  - Cách làm: chạy `deal.Evaluator` với KG công khai ở ba mức, cùng thang Fix (tổng quát hóa, rồi bỏ giá trị hiếm).
  - So với: `reports/v3/full_mask_ladder_<seed>.json` (cả 9 ô và thông tin từng bước, gồm SHA-256 của từng bản) và
    `reports/v3/full_mask_gate_percent.json`.
  - Kết quả: **khớp hoàn toàn ở cả hai seed.** Bản đọc lại có cùng SHA-256 với bản L2 gốc.
- **Bản chỉ che nhạy cảm:**
  - Cách làm: chấm bản nháp và bản sau Fix ở mức chỉ bản phát hành.
  - Fix trên Gateway là giải pháp A không cần nhật ký MOVE. Cờ G (quan hệ thường nằm trên `ANO_`) chỉ ra cạnh cần sửa;
    `anh_xa.tsv` cho biết node tên của cạnh đó.
  - So với: `reports/v3/two_key_m3_<seed>_inverse.json` (v3.3) và `two_key_m3_<seed>.json` (v3.2), ô "trước" và
    đề xuất A.
  - Kết quả: **khớp hoàn toàn ở cả hai phiên bản và hai seed.** Bản sau Fix trùng từng byte với corpus 00 (đã đổi
    sang mã NV).

**Bộ chính, chỉ che nhạy cảm v3.3** (chấm trên bản phát hành, corpus 15):

| Seed | | Vi phạm | Cờ G | PPR đúng | Giữ fact thường | Sai số trung vị | Cổng |
|---:|---|---:|---:|---:|---:|---:|---|
| 4242 | Trước Fix | 448 | 1.959 | 61/600 | 87,9% | 7,1% | **Chưa đạt** (vi phạm, cờ G) |
| 4242 | Sau Fix | 0 | 0 | 0/600 | 100% | 0% | **Đạt** |
| 7 | Trước Fix | 427 | 1.961 | 68/600 | 87,7% | 6,0% | **Chưa đạt** (vi phạm, cờ G) |
| 7 | Sau Fix | 0 | 0 | 0/600 | 100% | 0% | **Đạt** |

Trước Fix, v3.3 đã đạt hai điều kiện giữ ≥ 85% fact và sai số ≤ 20%; chỉ trượt ở vi phạm và cờ G. Sau Fix, cả 6
phương pháp cấu trúc đều không nối đúng ai. Đối chứng ngẫu nhiên vẫn có thể trúng vài người do may rủi.

**Các bộ còn lại:**

| Seed | Loại | Trước Fix | Sau Fix | Cổng |
|---:|---|---|---|---|
| 4242 | nhay_cam v3.2 | 54 vi phạm, 1.719 cờ G, PPR đúng 8/600, giữ 84,7% fact thường, sai số trung vị 25% | 0 vi phạm, 0 cờ, giữ 100%, sai số 0 | Chưa đạt → **Đạt** |
| 7 | nhay_cam v3.2 | 80 vi phạm, 1.714 cờ G, PPR 9/600, giữ 84,8%, sai số 25% | 0 vi phạm, 0 cờ, giữ 100%, sai số 0 | Chưa đạt → **Đạt** |
| 4242 | che_het | Jaccard 196/600, cận trên 36,5%, truy vấn 9/0/0 | Bước 1: PPR 25/600, cận trên 6,1%, truy vấn 6/3/0 | Chưa đạt → **Đạt**, dừng ở bước 1 |
| 7 | che_het | Adamic–Adar 195/600, cận trên 36,4% | Bước 1: PPR 27/600, cận trên 6,5% | Chưa đạt → **Đạt**, dừng ở bước 1 |

- Với bản hai khóa, "Đạt" chỉ xét 4 điều kiện kỹ thuật. Bước duyệt của Steward (`approval`) để ngoài, theo mục 6.
- Màn nhân viên đang hiện số v3.3 (448 vi phạm, PPR 61/600), nay khớp với bộ demo chính. Với v3.2 corpus 15, PPR chỉ
  đúng 8/600.

### Thời gian chạy

Một lần chạy trên máy làm việc, một tiến trình Python; đơn vị là giây, ghi seed 4242 / seed 7.

| Bước | Chỉ che nhạy cảm v3.3 | Chỉ che nhạy cảm v3.2 | Che hết |
|---|---:|---:|---:|
| Đọc và kiểm tra 4 file | 0,08 / 0,08 | 0,07 / 0,05 | 0,06 / 0,07 |
| Kiểm định (che hết: mức vừa) | 1,0 / 0,9 | 1,1 / 1,0 | 3,7 / 3,8 |
| Fix (che hết: bước 1, dựng bản và chấm ở mức vừa) | 0,5 / 0,5 | 0,5 / 0,4 | 1,8 / 2,0 |
| Che hết, bước 2 ở mức vừa | – | – | 1,9 / 1,7 |
| Che hết, chấm thêm mức thấp và cao cho 3 bản | – | – | 14,6 / 14,5 |

Số của v3.2 và bản che hết lấy từ lần chạy trước; lần chạy lại cho kết quả trong cùng khoảng.

- Luồng demo chỉ cần mức vừa: kiểm định cộng Fix mất khoảng **1,5 giây** (chỉ che nhạy cảm, cả v3.3 lẫn v3.2) và
  **khoảng 6 giây** (che hết). Chạy trực tiếp được, chỉ cần một dòng "Đang kiểm định…".
- Nếu màn admin hiện cả ba mức của thang (`FullMaskGateTable`), cả lượt mất khoảng 22 giây. Phần này nên tính sẵn.
- Xuất 4 file mất 0,2–0,9 giây mỗi loại.

## API màn nhân viên

Ngày 12/12/2026. Cổng nhân viên `/user` gọi máy chủ thật. Cổng admin chưa nối và vẫn lấy số từ `data.ts`.
Cách chấm, ngưỡng và thang Fix giữ nguyên: API gọi đúng các hàm đã dùng cho kiểm tra vòng lại ở mục "Bộ file demo".

### Code

| File | Vai trò |
|---|---|
| `audit_demo/gateway.py` | Router `/api/gateway`: đăng nhập, phiên, tải file, lưu lần kiểm định, Fix, xuất |
| `audit_demo/gateway_config.json` | Tài khoản trình diễn, tên biến `.env` của mật khẩu và khóa ký, KG công khai, giới hạn dung lượng |
| `risk_engine/gateway_audit.py` | Đọc file tải lên, so với chính sách đã duyệt, chấm, Fix. Lệnh `init-policy` tạo chính sách đã duyệt |
| `risk_engine/export_gateway.py` | Bộ đọc tách thành `parse_inputs` (nhận nội dung file) và `read_inputs` (đọc thư mục, kiểm tra manifest) |
| `web/src/gateway/api.ts` | Gọi API từ trình duyệt |
| `web/src/gateway/UserPortal.tsx`, `Login.tsx` | Gọi API thay cho số mẫu |

`gates.ts` chỉ còn phần mô tả cổng. Số thang Fix mẫu cho màn admin (`FULL_MASK_MID_4242`) chuyển sang `data.ts`.

### Cài đặt một lần

```powershell
.\.venv\Scripts\python.exe -m pip install python-multipart==0.0.32   # đã thêm vào requirements
.\.venv\Scripts\python.exe -m risk_engine.gateway_audit init-policy   # ghi data/private/gateway_policy/
.\.venv\Scripts\python.exe -m risk_engine.gateway_audit reset-demo    # trước mỗi buổi demo: đưa về trạng thái sạch
```

`.env` (không commit) cần `GATEWAY_SESSION_KEY` (ít nhất 32 ký tự) và `GATEWAY_PASSWORD_LAN`, `GATEWAY_PASSWORD_QUAN`,
`GATEWAY_PASSWORD_HOA`. Tên biến có trong `.env.example`. Thiếu khóa ký thì mọi API trả 503.

- `init-policy` chép `quan_he.csv` của bộ demo seed 4242 (v3.3 cho `nhay_cam`, `che_het`) thành chính sách đã duyệt.
  Nó cũng ghi `policy.json` với `full_mask_threshold` 0,09. Lệnh không ghi đè nếu file đã có (trừ khi có `--force`).
- KG công khai lấy theo `gateway_config.json` (seed 4242, mức vừa) và được dựng trong bộ nhớ ở máy chủ.
- `reset-demo` (thêm ngày 12/12/2026) không xóa gì:
  - chuyển `gateway_runs/`, `gateway_log.jsonl` và chính sách đang có (`policy.json` và hai `quan_he.csv`) vào
    `data/private/gateway_archive/<thời điểm UTC>/`, kèm `reset.json` ghi những gì đã chuyển;
  - nếu đã có thư mục cùng thời điểm thì thêm hậu tố `-2`, `-3`…;
  - rồi tạo lại chính sách như `init-policy --force`: ngưỡng 9%, phiên bản 1;
  - in ra đã chuyển những gì, ví dụ:
    ```
    Đã chuyển vào …\data\private\gateway_archive\20261212T084508Z:
      - gateway_runs (6 lần kiểm định)
      - gateway_log.jsonl (22 dòng nhật ký)
      - gateway_policy/policy.json (phiên bản 4, ngưỡng 0.09)
      - gateway_policy/che_het/quan_he.csv (1157 B)
      - gateway_policy/nhay_cam/quan_he.csv (1710 B)
    Đã tạo lại chính sách đã duyệt ở …\data\private\gateway_policy: ngưỡng 9%, phiên bản 1 (…).
    ```
  - Chuyển cả hai `quan_he.csv` (đề bài chỉ nêu `policy.json`), vì tạo lại chính sách sẽ ghi đè chúng; nếu admin đã sửa loại
    quan hệ thì bản đã sửa vẫn còn trong kho lưu.
  - Test: `tests/test_gateway_reset.py` (2 test: mọi file cũ có trong kho lưu đúng từng byte, chính sách mới v1 9% khớp bộ demo,
    API thấy 0 lần chạy; chạy hai lần trong cùng một giây thì ra hai thư mục).

### Endpoint

Tất cả dưới `/api/gateway`, phản hồi có `Cache-Control: no-store`. Mọi API trừ `login` đều cần phiên. Các yêu cầu
POST bị chặn (403) nếu đến từ trang khác: `Origin` khác `Host`, hoặc `Sec-Fetch-Site: cross-site`.

| Endpoint | Việc | Lỗi |
|---|---|---|
| `POST /login` `{email, password}` | So với tài khoản trong `gateway_config.json` (so sánh thời gian hằng). Trả `{email, name, dept, role}` và cookie `gw_session`: HttpOnly, SameSite=Strict, ký HMAC-SHA256, hạn 8 giờ | 401 sai email hoặc mật khẩu |
| `GET /me` | Tài khoản của phiên | 401 |
| `POST /logout` | Xóa cookie | |
| `POST /audit` (multipart: `kind`, `ban_nhap`, `kg_goc`, `anh_xa`, `quan_he`) | Kiểm tra file, so `quan_he.csv` với chính sách đã duyệt, chấm, lưu lần kiểm định | 411 thiếu Content-Length; 413 một file > 8 MB hoặc cả yêu cầu > 32 MB; 422 `error: "format"` (lỗi định dạng, kèm dòng) hoặc `error: "policy"` (kèm bảng `differences`: quan hệ, cột, đã duyệt, tải lên) |
| `POST /runs/{run_id}/fix` | `nhay_cam`: chuyển fact thường trên `ANO_` về node tên (cờ G và `anh_xa.tsv`). `che_het`: thang mức vừa, chạy bước 1, chỉ chạy bước 2 khi bước 1 Chưa đạt | 404 không có hoặc không phải của mình; 409 chính sách đã đổi từ lúc kiểm định |
| `GET /runs/{run_id}/export` | Trả đúng một file `ban_nhap_da_sua.tsv`, ghi lần xuất vào `run.json` | 404 như trên; 409 chưa Fix hoặc sau Fix Chưa đạt |

Phản hồi của `audit` và `fix` cùng một dạng:
- `run_id`, `kind`, `stage`, `passed`, `result` (Đạt / Chưa đạt), `reasons` (lý do Chưa đạt, tiếng Việt);
- `metrics`:
  - `nhay_cam`: vi phạm, cờ G, phương pháp mạnh nhất và số người nối đúng, tỉ lệ giữ fact thường, sai số trung vị;
  - `che_het`: phương pháp mạnh nhất, số người nối đúng, khoảng Wilson 95%, ngưỡng, truy vấn đúng / gộp / mất;
- `exposed`: danh sách mã `ANO_` bị phương pháp mạnh nhất nối đúng; `seconds`. Riêng `fix` có thêm `steps`.

Mỗi lần kiểm định được lưu ở `data/private/gateway_runs/<run_id>/`: 4 file tải lên (`input/`), `run.json` (tài khoản,
thời điểm, loại, cài đặt, SHA-256 từng file và của chính sách, kết quả kiểm định, Fix, các lần xuất) và bản đã sửa.
`run_id` là 32 ký tự hex ngẫu nhiên.

### Không bao giờ trả về

- nội dung `anh_xa.tsv`, `kg_goc.tsv`;
- mã NV ứng với `ANO_`, hồ sơ `PUB_`, mã `SRC_`, họ tên;
- đường vi phạm, thuộc tính gây lộ của từng người, đáp án.

Test `test_responses_never_carry_codes_profiles_source_ids_or_mapping_rows` quét mọi phản hồi JSON tìm `NV\d{4}`, `PUB_`, `SRC_` và dòng của `anh_xa.tsv`.

Hai ngoại lệ:
- File xuất bản `nhay_cam` có node tên dạng `NV…`. Đây là bản nháp đã sửa của chính nhân viên đó, cùng định dạng với
  `ban_nhap.tsv` họ tải lên, nên đúng là thứ phải xuất ra.
- Ngưỡng, KG công khai, nhãn và seed của đối chứng ngẫu nhiên đều lấy ở máy chủ. Client không gửi các giá trị này,
  và máy chủ không nhận nếu client gửi.

### Chỗ phải tự quyết

- **So chính sách trên cả 5 cột** (`loai`, `nguoi_ngoai_biet`, `kieu_dau`, `kieu_duoi`, `chieu_xuoi`), không chỉ 2 cột
  như đề bài. Phép chấm đọc cả ba cột sau: kiểu node để ghép KG công khai, chiều xuôi để đếm fact thường. Nếu cho
  người tải lên tự sửa các cột này thì họ đổi được kết quả chấm.
- **"Mã bị nhận ra"** là mã `ANO_` bị phương pháp cấu trúc mạnh nhất nối đúng top-1, cùng cách đếm với số % trên màn.
  Với `nhay_cam` đó là 61 mã PPR nối đúng, không phải 448 vi phạm: đường vi phạm là thông tin theo từng người.
- **Bỏ cột "Thuộc tính gây lộ"** trên màn nhân viên. Thuộc tính gây lộ của từng người chính là đường vi phạm, thuộc
  danh sách không trả về. Màn chỉ hiện danh sách mã.
- **Nhãn và seed của đối chứng ngẫu nhiên** lấy theo cài đặt máy chủ (`corpus_label` "15"; `L2:ladder:<bước>` cho bản
  che hết), để kết quả tái lập đúng số đã lưu. Không ảnh hưởng phương pháp mạnh nhất.
- **Fix đọc lại chính sách và ngưỡng hiện hành.** Nếu chính sách đã đổi từ lúc kiểm định, Fix trả 409 và yêu cầu kiểm
  định lại.
- **Tài khoản khác nhận 404**, không phải 403, để không lộ `run_id` nào tồn tại.
- **Thêm tài khoản thứ ba** `quan.le@minhhoa.test` (user) để test chặn tải lần kiểm định của người khác.
- **Bắt buộc Content-Length**, để chặn tệp quá lớn trước khi đọc.
- Cookie không có cờ `Secure` vì bản demo chạy http cục bộ. Khi chạy https thì đặt `cookie_secure: true` trong
  `gateway_config.json`. Chưa có giới hạn số lần đăng nhập sai.
- Vite đã có proxy `/api` sang 8080 từ trước, không cần sửa.
- **Khoảng trống (đã xử lý ở phần B):** màn admin `/admin/policy` vẫn lưu ngưỡng trong `localStorage`, còn máy chủ đọc `policy.json`. Đổi
  ngưỡng trên màn admin chưa ảnh hưởng tới API. Việc này thuộc phần API admin.

### Chạy thử trên trình duyệt

Ngày 12/12/2026, Edge 159 headless, điều khiển qua DevTools Protocol bằng một script Node (không commit). Bản build
`web/build.py --test`, máy chủ `python -m audit_demo` cổng 8080, tài khoản `lan.tran`. Các bước: đăng nhập qua form,
chọn 4 file của bộ demo seed 4242, Kiểm định, Fix, Xuất. Thời gian tính từ lúc bấm nút đến khi màn hiện kết quả.

| Bộ | Kiểm định | Fix | Xuất | Trước Fix | Sau Fix | File xuất |
|---|---:|---:|---:|---|---|---|
| `nhay_cam_v3_3` | 0,96 s | 0,51 s | 0,18 s | Chưa đạt: 448 vi phạm, 1.959 cờ G; PPR 61/600 (10,2%); giữ 87,9%; sai số 7,1% | Đạt: 0 vi phạm, 0 cờ, 0/600, giữ 100%, sai số 0%; 1.959 cạnh đã chuyển | 455.011 B, 14.466 dòng |
| `che_het` | 3,34 s | 1,57 s | 0,12 s | Chưa đạt: Jaccard 196/600 (32,7%), 29,0–36,5%; truy vấn 9/0/0 | Đạt, dừng ở bước 1: PPR 25/600 (4,2%), 2,8–6,1%; truy vấn 6/3/0; 4.451 cạnh đã đổi; giữ 49% giá trị chi tiết | 351.872 B, 9.399 dòng |

- Số khớp các bảng ở mục "Bộ file demo".
- Lúc đang chạy, nút hiện "Đang kiểm định…" và bị khóa.
- Trang không chứa `NV\d{4}`, `PUB_` hay `SRC_` ở cả hai bộ.
- Hai lần kiểm định này được lưu trong `data/private/gateway_runs/`.

## API admin (A)

Ngày 12/12/2026. Lưu trữ vẫn là file trong `data/private/`, chưa dùng PostgreSQL. Cách chấm, ngưỡng và thang Fix không
đổi: điểm từng người được tính lại bằng đúng hàm của lần kiểm định (`predict_subject`, cùng đồ thị, seed và nhãn đối chứng).

### Code

| File | Vai trò |
|---|---|
| `audit_demo/gateway.py` | Nhật ký JSONL, các endpoint `/api/gateway/admin/*`, bộ nhớ đệm 4 chỉ mục chấm (theo lần chạy và bước) |
| `risk_engine/gateway_people.py` | Bằng chứng của một mã `ANO_`: giá trị chung, top-5 của phương pháp mạnh nhất, ứng viên đúng, bảng 9 phương pháp |
| `risk_engine/gateway_audit.py` | Kết quả lưu thêm điểm tổng 9 phương pháp và cổng cũ (chỉ trong `run.json`, không trả cho nhân viên) |
| `web/src/gateway/AdminDashboard.tsx`, `AdminRun.tsx`, `AdminLog.tsx`, `EvidenceGraph.tsx`, `FullMaskGateTable.tsx`, `AdminLayout.tsx`, `adminFormat.ts` | Màn admin gọi API |

`data.ts` bỏ các lần kiểm định, người và điểm mẫu; chỉ còn dữ liệu của trang Chính sách và KG công khai.

### Nhật ký

`data/private/gateway_log.jsonl`, chỉ ghi thêm, mỗi dòng một JSON: `at`, `account`, `role`, `action`, `run_id` và vài trường
mô tả (`kind`, `result`, `steps`, `target` là mã `ANO_`, `stage`, `error`).
- Hành động: `login`, `login_failed`, `logout`, `audit`, `audit_rejected` (lỗi chính sách hoặc định dạng), `fix`, `export`,
  `view_person`.
- Không ghi mã NV, `PUB_`, `SRC_`, nội dung file hay đáp án. Test quét cả file nhật ký.

### Endpoint

Mọi endpoint dưới `/api/gateway/admin/` cần phiên của vai trò admin. Tài khoản user nhận 404 "Không tìm thấy.", chưa đăng
nhập nhận 401. Phản hồi có `Cache-Control: no-store`.

| Endpoint | Trả về |
|---|---|
| `GET /admin/summary` | Số lần chạy, số tài khoản, theo loại dữ liệu: Đạt / Chưa đạt (kết quả cuối, sau Fix nếu đã Fix), số đã Fix, đã xuất, đếm theo trạng thái; 8 lần chạy gần nhất; ngưỡng và KG công khai đang dùng |
| `GET /admin/runs` | Mọi lần chạy của mọi tài khoản: người gửi, loại, trạng thái, số của cổng trước và sau Fix, số lần xuất |
| `GET /admin/runs/{id}` | Thêm: lý do Chưa đạt, mọi số của cổng, điểm tổng 9 phương pháp (đúng, tỉ lệ, Wilson, MRR) trước và sau Fix, các bước Fix, danh sách mã `ANO_` bị nối đúng, kích thước file |
| `GET /admin/runs/{id}/people/{ano}?stage=audit\|fix` | Bằng chứng một mã (mục dưới) |
| `GET /admin/log?offset=&limit=` | Nhật ký, mới nhất trước; `limit` từ 1 đến 200 |
| `GET /admin/reference/full-mask-ladder` | `reports/v3/full_mask_gate_percent.json` nguyên văn, kèm ghi chú "số tính sẵn của bộ demo, chỉ để tham khảo" |

### Chi tiết từng người (ngoại lệ)

`GET /admin/runs/{id}/people/{ano}` là ngoại lệ duy nhất cho quy tắc "bảng ánh xạ không đưa ra API web". Bạn đã đồng ý; dòng
ngoại lệ nằm trong `AGENTS.md` ngay dưới quy tắc gốc và trong `docs/GATEWAY_APP.md` mục 5.
- Chỉ vai trò admin. Mỗi lần xem thành công ghi đúng một dòng `view_person`. Mã không có trong lần chạy trả 404, không ghi.
- Ứng viên chỉ hiện bằng mã NV. Bản che hết hiện "Hồ sơ công khai của NV…" hoặc "Người ngoài công ty", không có `PUB_`,
  `SRC_` hay họ tên. Không có chức năng xuất CSV.
- Nội dung:
  - đồ thị: mã `ANO_`, fact nhạy cảm của mã đó, tối đa 12 giá trị chung với các ứng viên được hiện, top-5 của phương pháp
    mạnh nhất kèm điểm và hạng, đánh dấu ứng viên đúng; nếu ứng viên đúng ngoài top-5 thì thêm vào kèm hạng thật;
  - bảng 9 phương pháp: ứng viên top-1 (hoặc hòa điểm và số ứng viên hòa), điểm, độ chênh với top-2, hạng của ứng viên đúng
    (1 + số ứng viên điểm cao hơn, kèm số hòa), đúng hay sai. Hai phương pháp ngẫu nhiên hiện cỡ quần thể bốc thăm.
- Kiểm tra khớp: với mọi mã trong danh sách bị lộ của cả hai bộ demo, top-1 của phương pháp mạnh nhất là đúng người
  (61/61, 196/196). Sau Fix bản che hết, đếm lại trên 600 mã ra đúng 25.
- Thời gian: dựng chỉ mục 0,05 giây (chỉ che nhạy cảm) đến 0,2 giây (che hết); mỗi người 1–4 ms.

### Giao diện

- `/admin`: ô số, thanh theo loại dữ liệu và trạng thái, ngưỡng đang áp dụng, 8 lần chạy gần nhất (liên kết tới chi tiết),
  bảng thang Fix tham khảo ở ba mức KG công khai, 8 dòng nhật ký mới nhất.
- `/admin/run`: không có `id` thì hiện danh sách lần chạy để chọn; có `?id=` thì hiện:
  - số của cổng trước hoặc sau Fix (nút chuyển);
  - danh sách mã bị nối đúng, có ô tìm;
  - bấm một mã mới tải bằng chứng, không tự tải khi mở trang, để mỗi dòng nhật ký ứng với một lần bấm;
  - đồ thị Cytoscape ba cột; đáp án (dấu ✓, hạng của ứng viên đúng, cột Đúng người) ẩn tới khi bấm "Hiện đáp án cục bộ";
  - bảng điểm tổng 9 phương pháp; bảng thang Fix tham khảo nếu là bản che hết.
- `/admin/log`: bảng nhật ký, 50 dòng mỗi trang.
- `AdminLayout` lấy vai trò từ `GET /me`: chưa đăng nhập về `/login`, tài khoản user về `/user`. Đăng xuất gọi API.
- Màn nhân viên (sửa nhỏ): bản chỉ che nhạy cảm tách hai con số. "61 mã bị phương pháp mạnh nhất nối đúng" ở ô % và danh
  sách mã; "Quy tắc phát hành (lý do Chưa đạt): 448 vi phạm luật một node trung gian · 1.959 cờ schema G …" thành dòng riêng,
  kèm câu giải thích hai số khác nhau.

### Chỗ phải tự quyết

- **Đáp án ẩn trên màn tới khi bấm**, dù API đã trả: giữ đúng hành vi "Hiện đáp án cục bộ" của bản mẫu. Nhật ký ghi theo lần
  tải, không theo lần bấm hiện.
- **Ứng viên của bản che hết là hồ sơ công khai**, nên hiện "Hồ sơ công khai của NV…" thay cho `PUB_`. Hồ sơ của người ngoài
  ghi "Người ngoài công ty".
- **Giá trị chung giới hạn 12**, xếp theo số ứng viên cùng nối rồi bậc tăng dần; còn lại ghi "còn N giá trị khác".
- **Trang chi tiết đọc file đã lưu của lần chạy**, với cài đặt của chính lần đó (seed, mức, ngưỡng), không theo cài đặt hiện tại.
  Bản sau Fix được dựng lại bằng đúng các bước đã chạy.
- **Nút "Tải ảnh đồ thị" (PNG) vẫn giữ** như bản mẫu đã duyệt. Ảnh có mã NV; nút này chạy trong trình duyệt nên không ghi nhật
  ký riêng. Đề bài chỉ cấm xuất CSV; nếu muốn chặt hơn thì bỏ nút này.
- **Ngoại lệ chờ duyệt** chưa có API ở phần A nên bỏ khỏi dashboard. Phần B đã thêm lại.
- **Điểm tổng 9 phương pháp** chỉ có ở lần chạy mới; lần chạy cũ (trước phần A) hiện thiếu bảng này.

### Chạy thử trên trình duyệt

Edge 159 headless qua DevTools Protocol, bản build, máy chủ cổng 8080. Lan Trần kiểm định và Fix bộ demo seed 4242 (cả hai
loại), rồi Hoa Nguyễn mở từng lần chạy từ dashboard và bấm mã bị lộ đầu tiên.

| Bước | Chỉ che nhạy cảm v3.3 | Che hết |
|---|---:|---:|
| Nhân viên: kiểm định / Fix | 1,57 s / 0,89 s | 4,93 s / 2,68 s |
| Admin: mở chi tiết lần chạy | 0,09 s | 0,09 s |
| Admin: bấm một mã đến khi có đồ thị | 0,18 s (`ANO_00022`) | 0,42 s (`ANO_00003`) |

- Dashboard hiện đúng 61/600 → 0/600 và 196/600 → 25/600. Bảng thang Fix ở mức vừa: "thang dừng ở đây" ở bước 1.
- `ANO_00022`: PPR chọn đúng NV0028 (hạng 1); Jaccard chọn sai, hạng của người đúng là 32. `ANO_00003`: Jaccard, Adamic–Adar,
  Resource Allocation và PPR chọn đúng; Common Neighbors hòa 3 ứng viên.
- Nhật ký có đủ các dòng đăng nhập, kiểm định, Fix và hai dòng "xem chi tiết người" ứng với hai lần bấm.
- Thời gian kiểm định trên trình duyệt chậm hơn lần đo trước (0,96 s và 3,34 s) vì máy chạy song song việc khác.

## API admin (B)

Ngày 12/12/2026. Chính sách, ngoại lệ và KG công khai nối API; lưu trữ vẫn là file trong `data/private/`. Cách chấm, ngưỡng
mặc định và thang Fix không đổi.

### Code

| File | Vai trò |
|---|---|
| `audit_demo/gateway_policy.py` | `PolicyStore`: đọc và ghi chính sách đã duyệt (`policy.json` và `quan_he.csv` của từng loại), số phiên bản, kiểm tra thay đổi |
| `audit_demo/gateway.py` | Endpoint chính sách, ngoại lệ, KG công khai; lần kiểm định lưu phiên bản chính sách; xuất theo ngoại lệ |
| `risk_engine/gateway_public_kg.py` | Tổng số và đồ thị con của KG công khai, không có liên kết tới công ty |
| `risk_engine/export_gateway.py` | Phần admin giữ trả thêm `public_web/entity_aliases.json`, chỉ để đếm hồ sơ theo kênh |
| `web/src/gateway/AdminPolicy.tsx`, `PolicyView.tsx` | Màn chính sách (admin sửa) và khung chính sách (nhân viên chỉ xem) |
| `web/src/gateway/ExceptionReview.tsx`, `AdminDashboard.tsx`, `AdminRun.tsx`, `UserPortal.tsx` | Gửi, xem và duyệt ngoại lệ |
| `web/src/gateway/AdminPublicKG.tsx`, `PublicKgGraph.tsx` | KG công khai, vẽ bằng Sigma |

`gates.ts` bỏ các hàm lưu ngưỡng và nhật ký trong `localStorage`. `data.ts` bỏ bảng quan hệ mẫu, nhật ký mẫu và đồ thị KG mẫu.

### Chính sách

| Endpoint | Ai | Việc |
|---|---|---|
| `GET /policy` | mọi phiên | Phiên bản, ngưỡng, ai sửa lần cuối và lúc nào, bảng quan hệ của hai loại (đủ 5 cột) |
| `GET /policy/{kind}/quan_he.csv` | mọi phiên | `quan_he.csv` hiện hành, để pipeline và nhân viên lấy bản mới sau khi chính sách đổi |
| `GET /admin/policy` | admin | Như trên, thêm giá trị được sửa của từng cột và 20 lần đổi gần nhất (từ nhật ký) |
| `PUT /admin/policy` `{version, threshold?, relations?}` | admin | Ghi thay đổi, trả danh sách cũ → mới |

- Ngưỡng chỉ nhận 0 < t ≤ 0,09. Mọi giá trị khác trả 422.
- Bảng quan hệ chỉ sửa được `loai`. Sửa `nguoi_ngoai_biet`, `kieu_dau`, `kieu_duoi`, `chieu_xuoi` hay tên quan hệ đều trả 422
  (`nguoi_ngoai_biet` khóa từ ngày 12/12/2026, xem "Chỗ phải tự quyết").
- `version` là phiên bản admin đang sửa. Nếu chính sách đã đổi trong lúc đó, máy chủ trả 409.
- Mỗi lần lưu có thay đổi thì tăng phiên bản thêm 1 và ghi một dòng `policy_change` (`version_from`, `version_to`, danh sách
  "cũ → mới"). Lưu mà không đổi gì thì giữ phiên bản và không ghi nhật ký.
- File được ghi qua file tạm rồi đổi tên. `quan_he.csv` ghi lại đúng định dạng của lệnh xuất, nên chỉ ô bị sửa thay đổi. Đã
  kiểm tra: đọc rồi ghi lại hai bản đã duyệt ra đúng từng byte.
- Mỗi lần kiểm định lưu `policy_version`. Fix trả 409 nếu phiên bản đã khác ("Chính sách đã đổi từ phiên bản X sang Y từ lúc kiểm
  định, hãy kiểm định lại.").
- Màn admin: ô ngưỡng; bảng quan hệ theo loại dữ liệu (thường, nhạy cảm, danh mục), có ô chọn cho hai cột sửa được; khung
  "thay đổi chưa lưu"; nút "Lưu thành v{n+1}"; lịch sử thay đổi; tải `quan_he.csv`.
- Màn nhân viên: "Xem chính sách" đọc `GET /policy` theo loại dữ liệu đang chọn, không có ô sửa nào. Ngưỡng ghi trên màn lấy
  từ kết quả kiểm định hoặc từ chính sách hiện hành.

### Ngoại lệ

| Endpoint | Ai | Việc |
|---|---|---|
| `POST /runs/{id}/exception` `{reason}` | nhân viên của lần chạy | Gửi yêu cầu. Chỉ khi sau Fix vẫn Chưa đạt; lý do 10–1.000 ký tự |
| `GET /runs/{id}/exception` | nhân viên của lần chạy | Trạng thái, ghi chú của Bảo vệ dữ liệu |
| `GET /admin/exceptions` | admin | Mọi yêu cầu, đang chờ trước |
| `POST /admin/exceptions/{id}` `{decision: approve\|reject, note}` | admin | Duyệt hoặc từ chối, kèm ghi chú |

- Trạng thái lần chạy thêm `exception_pending`, `exception_approved`, `exception_rejected`. Tổng hợp dashboard có số ngoại lệ đang chờ.
- Được duyệt thì `GET /runs/{id}/export` cho tải dù sau Fix Chưa đạt. Khi đó:
  - file tên `ban_nhap_da_sua_ngoai_le.tsv`;
  - dòng đầu là `# XUẤT THEO NGOẠI LỆ: bản này CHƯA ĐẠT cổng phát hành. Lần kiểm định <run_id>, duyệt bởi <email> lúc <thời điểm>.`;
  - lần xuất lưu `exception: true` trong `run.json` và nhật ký.
- Nhật ký: `exception_request`, `exception_approve`, `exception_reject` (kèm ghi chú, cắt ở 300 ký tự), `export` (kèm tên file
  và `exception`).
- Giao diện:
  - nhân viên chỉ thấy khung "Yêu cầu ngoại lệ" sau khi Fix mà vẫn Chưa đạt. Trước Fix không còn nút gửi ngoại lệ;
  - nhân viên có nút "Kiểm tra trạng thái"; khi được duyệt, nút chính đổi thành "Xuất theo ngoại lệ";
  - dashboard có mục "Ngoại lệ chờ duyệt" (ô ghi chú, nút Duyệt / Từ chối) và các yêu cầu đã quyết gần đây;
  - trang chi tiết lần chạy có cùng khối duyệt và ghi phiên bản chính sách của lần chạy.

### KG công khai

`GET /admin/public-kg?exposure=low|mid|high&focus=<node>&limit=10..300` (chỉ admin; mặc định mức của máy chủ, 150 node).

- `totals`: số node, cạnh, hồ sơ; node theo kiểu; cạnh theo quan hệ; hồ sơ và fact theo kênh công khai; số hồ sơ ở ba mức
  (1.648 / 2.091 / 2.504, khớp báo cáo UI7).
- `suggestions`: 20 giá trị chung nối nhiều nhất, để chọn node trung tâm.
- `subgraph`: đồ thị con quanh node trung tâm, mặc định là giá trị nối nhiều nhất (Hà Nội).
  - Vòng 1 là các hàng xóm nối nhiều nhất, tối đa 1/3 số node.
  - Phần còn lại là vòng 2: các node mà vòng 1 cùng nối, xếp theo số lần được nối chung.
  - Mức vừa, quanh Hà Nội: 150 node, 541 cạnh (49 hồ sơ, 101 giá trị).
- Không có bảng định danh hồ sơ công khai, bảng gộp hồ sơ, mã NV hay `SRC_`. Hồ sơ chỉ hiện bằng mã `PUB_`, không hiện tên
  ghi trên hồ sơ. `focus` không có trong KG trả 404.
- Màn `/admin/public-kg`: nút ba mức, 4 ô số, ô chọn node trung tâm, đồ thị Sigma (bấm một node để xem bậc và chuyển
  sang xem quanh node đó), ba bảng đếm, bảng mô hình kênh và nhiễu (mô tả theo `plan_v3_2.json`).

### Chỗ phải tự quyết

- **Fix trả 409 khi phiên bản chính sách khác, kể cả khi chỉ đổi ngưỡng.** Lần kiểm định đã chấm theo ngưỡng cũ, nên kết quả
  "Đạt / Chưa đạt" trên màn không còn đúng.
- **`loai` của quan hệ chiều ngược đi theo chiều xuôi**, vì bộ đọc `quan_he.csv` bắt buộc hai chiều cùng loại. Màn admin không
  có ô chọn loại ở dòng chiều ngược; máy chủ tự sửa theo và ghi cả hai dòng vào danh sách thay đổi.
- **`nguoi_ngoai_biet` khóa thành chỉ xem** (theo yêu cầu, sau khi kiểm tra ngày 12/12/2026). Cột này không ảnh hưởng phép chấm nào:
  - lệnh xuất ghi cột này theo KG công khai mức cao;
  - bộ đọc chỉ kiểm tra giá trị là `co` hoặc `khong`;
  - Gateway so cột này giữa file tải lên và chính sách đã duyệt (lệch thì từ chối file), nhưng không dùng nó để chấm;
  - cổng hai khóa dùng `loai`, `chieu_xuoi` và kiểu node; cổng che hết dùng KG công khai dựng sẵn ở máy chủ.

  Vì vậy `PUT /admin/policy` từ chối sửa cột này (422, "mô tả kênh công khai; KG demo dựng sẵn theo mô hình kênh, chưa đổi theo
  cột này"). Màn chính sách hiện cột này dạng chữ, kèm cùng ghi chú. Cách chấm không đổi.
- **Đổi `loai` chỉ đổi một phần cách chấm.** Tập quan hệ nhạy cảm và thường lấy theo chính sách. Còn bước 1 và bước 2 của thang
  Fix bản che hết dùng quy tắc cố định trong code (`PARENT_EDGES`, `REGULAR_RELATIONS`). Phần "Cách Fix" trên màn chính sách
  vì vậy chỉ để đọc, và hiện đúng quy tắc của code: kỹ năng → nhóm kỹ năng, nhóm → phòng ban, quê quán và nơi sinh → tỉnh, năm
  → khoảng 3 năm. Bản mẫu cũ ghi "Chức danh → Cấp bậc", "Thành phố → Vùng", và có ô bật tắt từng bước, ô ngưỡng hiếm; code không
  làm như vậy.
- **Mức KG công khai** vẫn đặt trong `gateway_config.json`, không sửa trên màn (đề bài không yêu cầu). Màn chỉ ghi mức đang dùng.
- **Bản xuất theo ngoại lệ có tên riêng và một dòng chú thích `#` ở đầu**, nên file không còn là TSV thuần. Chọn vậy để file
  tự nói nó là ngoại lệ, kể cả khi bị đổi tên.
- **Bị từ chối thì gửi lại được**, với lý do mới. Yêu cầu cũ chuyển vào `exception_history` trong `run.json`.
- **Nhật ký không ghi lý do của nhân viên**, chỉ ghi hành động. Ghi chú của admin được ghi (tối đa 300 ký tự), vì đó là căn cứ
  duyệt. Lý do đầy đủ nằm trong `run.json`.
- **Thêm `GET /policy/{kind}/quan_he.csv`**, để sau khi chính sách đổi, nhân viên tải được file khớp chính sách mới.
- **Bỏ hai nút "Tải phiên bản mới" và "Lịch sử phiên bản"** ở trang KG công khai của bản mẫu, vì không có API nào làm việc đó.
- **Đồ thị con hai vòng** thay cho tìm theo chiều rộng thuần. Với Hà Nội (893 hàng xóm), tìm theo chiều rộng chỉ cho một hình
  sao 150 node, 149 cạnh, không thấy hồ sơ nào nối hai giá trị.

### Chạy thử trên trình duyệt

Edge 159 headless qua DevTools Protocol, bản build, máy chủ cổng 8080. Hai ngữ cảnh trình duyệt có cookie riêng: Hoa Nguyễn
(admin) và Lan Trần (nhân viên), để màn của nhân viên giữ nguyên trong lúc admin duyệt. Bộ demo che hết seed 4242.

| Bước | Kết quả | Thời gian |
|---|---|---:|
| Admin đặt ngưỡng 6% | "Đã lưu chính sách v2", "Ngưỡng bản che hết 9,0% → 6,0%" | lưu 0,05 s |
| Nhân viên kiểm định / Fix | Bước 1: 25/600, cận trên 6,1%, **Chưa đạt**. Bước 2: 22/600 (3,7%), 2,4–5,5%, 192 cạnh bỏ, **Đạt**; truy vấn 6/3/0; giữ 47% giá trị chi tiết | 4,8 s / 4,3 s |
| Nhân viên xuất | `ban_nhap_da_sua.tsv`, 345.107 B, 9.207 dòng | |
| Admin đặt 5% (v3), nhân viên kiểm định và Fix lại | Bước 2 cận trên 5,5%, **Chưa đạt** ("vượt ngưỡng 5,0%"); nút Xuất khóa | 4,4 s / 4,0 s |
| Nhân viên gửi ngoại lệ | "Đang chờ Bảo vệ dữ liệu duyệt" | 0,04 s |
| Admin mở dashboard, duyệt kèm ghi chú | Mục "Ngoại lệ chờ duyệt" hiện yêu cầu; sau khi duyệt: "Không có yêu cầu nào đang chờ." | 0,19 s / 0,04 s |
| Nhân viên kiểm tra trạng thái, xuất theo ngoại lệ | `ban_nhap_da_sua_ngoai_le.tsv`, 345.304 B, dòng đầu `# XUẤT THEO NGOẠI LỆ: bản này CHƯA ĐẠT cổng phát hành…` | |
| Admin trả ngưỡng về 9% | v4; lịch sử có ba dòng v1 → v2 → v3 → v4 | |
| KG công khai | Mức vừa: 2.091 hồ sơ, 2.407 node, 13.239 cạnh; đổi sang mức cao 2.504 hồ sơ; quanh Python 150 node, 634 cạnh | tải 0,33 s |

- Số của thang ở ngưỡng 6% khớp `reports/v3/full_mask_gate_percent.json`, nay chạy trực tiếp: bước 1 cận trên 6,08% > 6%, bước 2
  5,49% ≤ 6%.
- Nhật ký có đủ các dòng: đổi chính sách (ba lần), kiểm định, Fix, gửi ngoại lệ, duyệt ngoại lệ kèm ghi chú, xuất (tên file
  ngoại lệ).
- Trang của nhân viên không chứa `NV\d{4}`, `PUB_`, `SRC_`. Trang KG công khai không chứa `NV\d{4}`, `SRC_`.
- **Chính sách thật đã đổi phiên bản:** lần chạy thử ghi vào `data/private/gateway_policy/policy.json`. Ngưỡng đã trả về 9%,
  `quan_he.csv` không đổi (SHA-256 như cũ), nhưng phiên bản nay là 4. Các lần kiểm định làm trước đó (chính sách v1) phải kiểm
  định lại mới Fix được. Bốn lần chạy thử và các dòng nhật ký vẫn nằm trong `data/private/`.

## Kiểm tra

- Đã chạy: `tsc --noEmit` cho các file mới, với khai báo giả cho Cytoscape/Sigma/graphology (máy làm việc
  không cài được gói thật); dựng tĩnh từng màn bằng `react-dom/server`, kể cả các trạng thái sau Kiểm định
  và sau Fix của cổng nhân viên. Không lỗi.
- Bạn đã chạy `web/build.py --sync` (lockfile đã cập nhật).
- Vitest cho cổng bản che hết (`web/src/gateway/gates.test.tsx`, 10 test): biên đúng ngưỡng, truy vấn mất thì
  Chưa đạt, thang dừng ở bước đầu tiên Đạt, ngưỡng chỉ ≤ 9% và có ghi nhật ký, cổng nhân viên không có tên thật
  và không chỉnh được ngưỡng, màn chính sách chặn ngưỡng lỏng hơn 9%.
- Test Python cho bộ file demo (`tests/test_export_gateway.py`, 22 test, chạy trên v3.3, v3.2 và bản che hết):
  - định dạng 4 file và manifest;
  - không có họ tên, `SRC_`, `PUB_` hay email;
  - dựng lại ra đúng từng byte, và lệnh từ chối ghi vào `data/public/`;
  - đọc lại thì từ chối file sai SHA-256, quan hệ lạ, `ANO_` không có trong `anh_xa.tsv`, dòng thiếu cột hoặc
    `anh_xa.tsv` có cột thứ ba;
  - cột `chieu_xuoi`: chỉ v3.3 có, đúng 6 cặp, và đọc lại thì từ chối chiều xuôi không hợp lệ;
  - kiểm tra vòng lại seed 4242 khớp cho cả ba bộ.

  Các test cần dữ liệu sẽ bỏ qua nếu máy không có bộ Minh Hòa. Toàn bộ: 198 test, OK (11 bỏ qua).
- `deal.Evaluator` nhận thêm `identities` và `facts` (tùy chọn), để chấm từ file Gateway thay cho `source.json`.
  Khi không truyền hai tham số này, kết quả như cũ (`test_deal`, `test_full_mask_ladder` vẫn đạt).
- API màn nhân viên (12/12/2026):
  - `tests/test_gateway_api.py`, 20 test với TestClient:
    - đăng nhập: sai mật khẩu, cookie HttpOnly, cookie bị sửa, đăng xuất, API cần phiên, thiếu khóa ký, yêu cầu từ trang khác;
    - tải bộ demo v3.3 và che hết seed 4242 ra đúng số ở mục "Bộ file demo", trước và sau Fix;
    - nội dung file xuất;
    - không lộ NV, `PUB_`, `SRC_` hay `anh_xa`;
    - `quan_he.csv` sửa `loai` hoặc sai loại dữ liệu bị từ chối kèm tên quan hệ;
    - lỗi định dạng; file quá lớn;
    - chặn xuất trước Fix và khi Chưa đạt (ngưỡng 5%); tài khoản khác không tải được.
  - `web/src/gateway/UserPortal.test.tsx`, 5 test với fetch giả: chuyển về `/login` khi chưa đăng nhập; luồng kiểm định → Fix
    → xuất, không gửi ngưỡng; sau Fix Chưa đạt thì khóa Xuất; lỗi chính sách có bảng; lỗi định dạng và trạng thái đang chạy.
  - Toàn bộ Python: 218 test, OK (11 bỏ qua), 115 giây. `web/build.py --test`: 38 test vitest OK, build OK.
- API admin (A):
  - `tests/test_gateway_admin.py`, 12 test: user nhận 404 ở mọi endpoint admin, chưa đăng nhập 401; đăng nhập và đăng xuất ghi
    nhật ký; nhật ký phân trang; số tham khảo đúng file báo cáo; tổng hợp và danh sách lần chạy; điểm tổng 9 phương pháp; bằng
    chứng đánh dấu đúng người bằng mã NV, phản hồi `no-store`; mỗi lần admin xem là đúng một dòng nhật ký; mã lạ trả 404 và
    không ghi; nhật ký và các endpoint admin khác không chứa mã NV, `PUB_`, `SRC_`; phản hồi của nhân viên không có điểm tổng.
  - Vitest: `AdminScreens.test.tsx` (5 test: chuyển tài khoản user về `/user`, dashboard, chi tiết lần chạy với bấm mã và hiện
    đáp án, nhật ký phân trang, đổi số tham khảo thành thang) và thêm 1 test màn nhân viên cho hai con số tách riêng.
  - Toàn bộ Python: 230 test, OK (11 bỏ qua). `web/build.py --test`: 44 test vitest OK, build OK.
- API admin (B):
  - `tests/test_gateway_policy.py`, 8 test:
    - nhân viên xem được chính sách nhưng `PUT` và mọi endpoint admin trả 404; yêu cầu từ trang khác bị chặn;
    - đổi ngưỡng tăng phiên bản và ghi nhật ký cũ → mới; ngưỡng ngoài (0; 9%] và cột chỉ để xem bị từ chối; phiên bản cũ trả 409;
    - sửa `loai` của chiều xuôi thì chiều ngược đi theo;
    - ngưỡng 6%: thang chạy hai bước, bước 1 Chưa đạt, bước 2 Đạt với 22/600, lần chạy lưu phiên bản 2;
    - Fix trả 409 sau khi chính sách đổi; `quan_he.csv` cũ bị từ chối kèm bảng khác biệt;
    - ngoại lệ: chỉ gửi được sau Fix Chưa đạt; từ chối, gửi lại, duyệt; bản xuất có tên và dòng đầu ngoại lệ; mỗi bước một dòng nhật ký;
    - KG công khai: số hồ sơ ba mức đúng báo cáo UI7, đồ thị con không quá `limit`, không có mã NV, `SRC_`, `employee_id`, `pub_id`.
  - Vitest: `AdminPolicyKg.test.tsx` (5 test: lưu chính sách gửi đúng thay đổi và không dùng `localStorage`, chiều ngược theo
    chiều xuôi, nhân viên chỉ xem, duyệt ngoại lệ trên dashboard, KG công khai đổi mức và node trung tâm); test màn nhân viên thêm
    luồng gửi ngoại lệ → được duyệt → xuất theo ngoại lệ; `gates.test.tsx` bỏ hai test `localStorage`, thêm test ngưỡng hợp lệ.
  - Toàn bộ Python: 238 test, OK (11 bỏ qua), 173 giây. Sau đó sửa cách cắt đồ thị con KG công khai và chạy lại `test_gateway_policy`: 8 test OK. `web/build.py --test`: 47 test vitest OK, build OK.
- Khóa `nguoi_ngoai_biet`, `reset-demo`, mục "Chạy demo" (12/12/2026):
  - `tests/test_gateway_policy.py` sửa theo: `PUT` sửa `nguoi_ngoai_biet` trả 422 kèm ghi chú và không tăng phiên bản; test 409
    sau khi đổi chính sách dùng thay đổi `loai`. `tests/test_gateway_reset.py`: 2 test mới.
  - Vitest: test màn chính sách kiểm tra cột người ngoài biết không có ô chọn và có ghi chú.
  - Toàn bộ Python: 240 test, OK (11 bỏ qua), 198 giây. `web/build.py --test`: 47 test vitest OK, build OK.
  - Chạy `reset-demo` rồi đi lại toàn bộ đường demo trên trình duyệt: mọi bước ra đúng số ở bảng "Đường đi demo". Trang của nhân
    viên không có `NV\d{4}`, `PUB_`, `SRC_`. Nhật ký có 20 dòng cho cả lượt. Sau đó chạy `reset-demo` thêm một lần để máy
    sẵn sàng cho buổi demo; dữ liệu của lượt đi thử nằm trong `data/private/gateway_archive/20261212T084624Z/`.

## Cách chạy

```powershell
.\.venv\Scripts\python.exe web/build.py --sync          # lần đầu sau khi thêm gói
.\.venv\Scripts\python.exe -m audit_demo --host 127.0.0.1 --port 8080
.\.venv\Scripts\python.exe web/build.py --dev           # cửa sổ khác; mở http://127.0.0.1:5173/login
```

Bản build để trình diễn: `web/build.py --test`, rồi mở `http://127.0.0.1:8080/login`. Lần đầu cần thêm phần
"Cài đặt một lần" ở mục "API màn nhân viên" (`init-policy` và `.env`).
Sửa backend Python thì phải tắt và chạy lại `python -m audit_demo` (không tự nạp lại).

## Việc tiếp theo

1. Đã chọn v3.3 làm bản hai khóa của bộ demo, khớp màn nhân viên và luồng bài báo. Việc còn lại: khi nối API,
   đọc `nhay_cam_v3_3`; v3.2 chỉ để tham khảo.
2. Lưu lần kiểm định, chính sách và nhật ký vào PostgreSQL (hiện là file trong `data/private/`).
3. Nếu muốn `nguoi_ngoai_biet` có tác dụng thật: dựng lại KG công khai theo chính sách (phương án "kiến thức giả định của
   kẻ tấn công" ở `docs/GATEWAY_APP.md` mục 3), rồi mở lại quyền sửa cột này. Đây là thay đổi cách chấm, cần bạn quyết trước.
4. Giới hạn số lần đăng nhập sai; cookie `Secure` khi chạy https.

Đã xong (12/12/2026):
- API admin phần A (dashboard, chi tiết lần chạy, chi tiết người, nhật ký) và phần B (chính sách, ngoại lệ, KG công khai), có
  test Vitest cho các màn admin.
- Fix theo thang cho bản che hết (Phase FM). Theo cổng đặt trước: **Chưa đạt** ở cả hai seed.
- Cổng theo % cho bản che hết, chốt sau khi xem kết quả: bản sau bước 1 **Đạt** ở cả hai seed.
- Thang có chức danh là thí nghiệm mới, phải đặt trước (`phase_FM.md`, mục Hướng phát triển).
- Lệnh xuất 4 file từ Minh Hòa, có kiểm tra vòng lại (mục "Bộ file demo"). Bộ chính cho bản chỉ che nhạy cảm là
  v3.3: Fix về Đạt ở cả hai seed.
