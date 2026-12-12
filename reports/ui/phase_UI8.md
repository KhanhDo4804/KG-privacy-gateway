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

Cổng nhân viên lấy số từ API (mục "API màn nhân viên"). Cổng admin chưa nối API: mọi số lấy từ `data.ts` và `gates.ts`.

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
```

`.env` (không commit) cần `GATEWAY_SESSION_KEY` (ít nhất 32 ký tự) và `GATEWAY_PASSWORD_LAN`, `GATEWAY_PASSWORD_QUAN`,
`GATEWAY_PASSWORD_HOA`. Tên biến có trong `.env.example`. Thiếu khóa ký thì mọi API trả 503.

- `init-policy` chép `quan_he.csv` của bộ demo seed 4242 (v3.3 cho `nhay_cam`, `che_het`) thành chính sách đã duyệt.
  Nó cũng ghi `policy.json` với `full_mask_threshold` 0,09. Lệnh không ghi đè nếu file đã có (trừ khi có `--force`).
- KG công khai lấy theo `gateway_config.json` (seed 4242, mức vừa) và được dựng trong bộ nhớ ở máy chủ.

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
- **Khoảng trống:** màn admin `/admin/policy` vẫn lưu ngưỡng trong `localStorage`, còn máy chủ đọc `policy.json`. Đổi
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
- Chưa có: test vitest cho các màn admin.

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
2. API cho cổng admin: lưu lần kiểm định vào PostgreSQL, chi tiết người bị lộ (chỉ admin, ghi nhật ký),
   lưu chính sách (thay `localStorage` bằng `policy.json` của máy chủ), duyệt ngoại lệ. Nút "Gửi yêu cầu ngoại lệ"
   trên cổng nhân viên hiện chỉ đổi trạng thái trên màn, chưa gửi lên máy chủ.
3. Test vitest cho các màn admin.

Đã xong (12/12/2026):
- Fix theo thang cho bản che hết (Phase FM). Theo cổng đặt trước: **Chưa đạt** ở cả hai seed.
- Cổng theo % cho bản che hết, chốt sau khi xem kết quả: bản sau bước 1 **Đạt** ở cả hai seed.
- Thang có chức danh là thí nghiệm mới, phải đặt trước (`phase_FM.md`, mục Hướng phát triển).
- Lệnh xuất 4 file từ Minh Hòa, có kiểm tra vòng lại (mục "Bộ file demo"). Bộ chính cho bản chỉ che nhạy cảm là
  v3.3: Fix về Đạt ở cả hai seed.
