# Phase UI8 · Giao diện Gateway mới: cổng nhân viên, cổng quản trị, cổng bài báo

Ngày: 11–12/12/2026. Thiết kế và lý do: [`docs/GATEWAY_APP.md`](../../docs/GATEWAY_APP.md).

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
| `data.ts` | **Toàn bộ dữ liệu mẫu** (chưa nối API) và hàm `evaluatePerson` tính điểm minh họa cho 9 phương pháp |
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

Chưa nối API: mọi số lấy từ `data.ts` và `gates.ts`.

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
- **Minh họa:** tên người, 8 lần kiểm định trên dashboard, điểm 9 phương pháp của từng người ở
  `/admin/run`, đồ thị KG công khai thu nhỏ.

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
    Canada. Lưu thì ghi vào nhật ký. Bản mẫu lưu ngưỡng và nhật ký trong `localStorage` của trình duyệt, chưa
    có API chính sách.
  - `/admin` và `/admin/run` có bảng thang Fix bản che hết: kết quả theo cổng mới, kèm cổng cũ làm số tham khảo.

## Kiểm tra

- Đã chạy: `tsc --noEmit` cho các file mới, với khai báo giả cho Cytoscape/Sigma/graphology (máy làm việc
  không cài được gói thật); dựng tĩnh từng màn bằng `react-dom/server`, kể cả các trạng thái sau Kiểm định
  và sau Fix của cổng nhân viên. Không lỗi.
- Bạn đã chạy `web/build.py --sync` (lockfile đã cập nhật).
- Vitest cho cổng bản che hết (`web/src/gateway/gates.test.tsx`, 10 test): biên đúng ngưỡng, truy vấn mất thì
  Chưa đạt, thang dừng ở bước đầu tiên Đạt, ngưỡng chỉ ≤ 9% và có ghi nhật ký, cổng nhân viên không có tên thật
  và không chỉnh được ngưỡng, màn chính sách chặn ngưỡng lỏng hơn 9%.
- Chưa có: test vitest cho các màn gateway còn lại.

## Cách chạy

```powershell
.\.venv\Scripts\python.exe web/build.py --sync          # lần đầu sau khi thêm gói
.\.venv\Scripts\python.exe -m audit_demo --host 127.0.0.1 --port 8080
.\.venv\Scripts\python.exe web/build.py --dev           # cửa sổ khác; mở http://127.0.0.1:5173/login
```

Bản build để trình diễn: `web/build.py --test`, rồi mở `http://127.0.0.1:8080/login`.
Sửa backend Python thì phải tắt và chạy lại `python -m audit_demo` (không tự nạp lại).

## Việc tiếp theo

1. Lệnh xuất 4 file từ Minh Hòa (`ban_nhap.tsv`, `kg_goc.tsv`, `anh_xa.tsv`, `quan_he.csv`).
2. API cho cổng nhân viên: kiểm định (kiểm tra file, 9 phương pháp, trả số tổng hợp và mã `ANO_`), Fix, xuất.
   Tên thật không bao giờ trả về cổng nhân viên.
3. API cho cổng admin: lưu lần kiểm định vào PostgreSQL, chi tiết người bị lộ (chỉ admin, ghi nhật ký),
   lưu chính sách, duyệt ngoại lệ.
4. Test vitest cho các màn gateway còn lại.

Đã xong (12/12/2026):
- Fix theo thang cho bản che hết (Phase FM). Theo cổng đặt trước: **Chưa đạt** ở cả hai seed.
- Cổng theo % cho bản che hết, chốt sau khi xem kết quả: bản sau bước 1 **Đạt** ở cả hai seed.
- Thang có chức danh là thí nghiệm mới, phải đặt trước (`phase_FM.md`, mục Hướng phát triển).
