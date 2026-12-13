# Gateway · Thiết kế ứng dụng (cổng nhân viên và cổng quản trị)

Tài liệu này ghi các quyết định thiết kế cho phần **ứng dụng thực tế của bài báo** trong buổi bảo vệ.
Báo cáo giao diện ở [`reports/ui/phase_UI8.md`](../reports/ui/phase_UI8.md). Hợp đồng API yêu cầu kiểm định ở
[`reports/ui/phase_LP.md`](../reports/ui/phase_LP.md).
Bản mẫu giao diện đã duyệt: https://claude.ai/artifact/Hbk6ztQjmcnSMzWnskkygs

## 1. Cách trình bày khi bảo vệ

- Một bạn trình bày bài báo trước (cổng **Luồng bài báo**, `/paper`).
- Sau đó trình bày ứng dụng. Ý chính: **"pentest cho dữ liệu"**. Doanh nghiệp dùng chính phép tấn công
  của bài báo (luật một node trung gian và 9 phương pháp) để tự kiểm tra bản dữ liệu đã che trước khi
  gửi đi.
- Thông điệp chốt: không có cách che nào tự an toàn, phải đo trước khi dữ liệu rời khỏi công ty.

## 2. Mô hình triển khai

- Gateway là **công cụ nội bộ** chạy trong vùng tin cậy của doanh nghiệp, không phải dịch vụ bên ngoài.
  Muốn chấm đúng/sai cần bảng ánh xạ `ANO_` → khóa hồ sơ do chủ dữ liệu giữ.
- **Gateway không che dữ liệu.** Pipeline của doanh nghiệp (ETL, công cụ gán nhãn tự động) dựng KG và
  che. Gateway nhận bản nháp, đo rủi ro, đề xuất cách sửa; Bảo vệ dữ liệu (Steward) duyệt. Giống kế toán
  lập sổ, kiểm toán viên kiểm tra.
- Over-masking là **lỗi của pipeline**, doanh nghiệp không biết trước tỉ lệ. Không ai "chọn" mức
  over-masking. Các mức 5/10/15% chỉ dùng trong **phân tích độ nhạy** (nghiên cứu), không nằm trong
  luồng chính.

## 3. Hai loại dữ liệu

| | Dữ liệu chỉ che nhạy cảm (hai khóa) | Dữ liệu che hết |
|---|---|---|
| Quan hệ với bài báo | Đúng mô hình bài báo (`c_v` = node tên, `m_v` = `ANO_`) | Phần mở rộng của nhóm |
| Node có tên nằm ở đâu | Trong chính bản phát hành | Bên ngoài: KG công khai do admin quản lý |
| Rủi ro đến từ | Pipeline gán nhầm cạnh thường sang `ANO_`; quan hệ hai chiều quên che chiều ngược | Tổ hợp giá trị thường (kỹ năng, chức danh, năm vào làm…) trùng với hồ sơ công khai |
| Fix | Chuyển fact thường nằm trên `ANO_` về node tên theo chính sách (giải pháp A) | Theo thang: bước 1 tổng quát hóa; chưa đạt thì bước 2 lược bỏ giá trị còn hiếm (≤ 2 hồ sơ công khai). Dừng ở bước đầu tiên đạt |

KG công khai: **admin giữ một bản dùng chung**, người dùng không phải thu thập. Bản demo là P(e) mô phỏng
(sinh từ hồ sơ nguồn theo mô hình kênh trong `company_rag/plan_v3_2.json`, mục `public_web`), mức vừa
mặc định. Phương án thay thế đã bàn nhưng chưa chốt: thay KG công khai bằng "kiến thức giả định của kẻ
tấn công" dựng từ `kg_goc.tsv` theo tập trường được đánh dấu "người ngoài biết được".

## 4. Đầu vào của Gateway (4 file, đều ở vùng tin cậy)

| File | Nội dung | Ai tạo | Gateway dùng để |
|---|---|---|---|
| `ban_nhap.tsv` | Bản đã che. Mỗi dòng `đầu<TAB>quan_hệ<TAB>đuôi`. Bản chỉ che nhạy cảm giữ node tên của corpus. Bản che hết dùng `ANO_` cho nhân viên. | Pipeline che | Kiểm toán |
| `kg_goc.tsv` | KG trước khi che, có quan hệ danh mục. Cả hai loại dùng node tên của corpus. | Pipeline dựng KG | Đáp án và danh mục để tổng quát hóa |
| `anh_xa.tsv` | Hai cột nối mã `ANO_` với khóa tên trong KG gốc. | Pipeline che | Chấm đúng/sai trong vùng tin cậy |
| `quan_he.csv` | `quan_he,loai,nguoi_ngoai_biet,kieu_dau,kieu_duoi,chieu_xuoi` (loai: thuong / nhay_cam / danh_muc; nguoi_ngoai_biet: co / khong; kiểu node ở đầu và đuôi; chieu_xuoi: tên chiều xuôi nếu là quan hệ chiều ngược) | **Bảo vệ dữ liệu** (chính sách) | Kiểm tra schema G; chọn trường cho KG công khai; dựng lại đồ thị có kiểu node |

Trên cổng nhân viên, người dùng chỉ tải 3 file đầu. File 4 là chính sách hiện hành do admin quản lý,
người dùng chỉ xem; máy chủ tự ghép bản hiện hành vào lần kiểm định và từ chối nếu client gửi kèm. Cùng định dạng triple với corpus FB15k (`data/demo/corpora/`).

Minh Hòa là dữ liệu giả lập. Bản chỉ che nhạy cảm v3.3 và v3.2 giữ họ tên giả lập cùng hậu tố phân biệt người trùng tên
theo corpus gốc. Fix đưa thông tin thường về khóa tên để bản TSV xuất ra dùng được cho chatbot và tra cứu nội bộ.
Thông tin nhạy cảm trong bản phát hành gắn với `ANO_`. Bảng `anh_xa.tsv` và `kg_goc.tsv` dùng riêng ở máy chủ.
Người tải file xem được những người Gateway đoán đúng trong phản hồi ngay sau Kiểm định và Fix. Bảng ánh xạ nằm ở
máy chủ. Admin xem bằng chứng theo từng mã trong chi tiết kiểm định. Bản TSV chỉ che nhạy cảm sau Fix giữ khóa tên.
Bản che hết chỉ dùng `ANO_` cho nhân viên và không chứa họ tên.

Hai cột `kieu_dau`, `kieu_duoi` thêm ngày 12/12/2026. File triple không ghi kiểu node, mà bước ghép với KG công khai
cần biết kiểu (kỹ năng hay nhóm kỹ năng, xã hay tỉnh). Mỗi quan hệ nối đúng một kiểu đầu với một kiểu đuôi.
Cột `chieu_xuoi` cũng thêm ngày 12/12/2026, cho bản xuất quan hệ hai chiều (v3.3). Fact thường được đếm theo chiều
xuôi, nên Gateway cần biết quan hệ chiều ngược nào ứng với chiều xuôi nào. Bộ demo chính của bản chỉ che nhạy cảm là v3.3.
Bộ file demo xuất từ Minh Hòa và kết quả kiểm tra vòng lại: `reports/ui/phase_UI8.md`, mục "Bộ file demo".

## 5. Ba cổng

Đăng nhập (`/login`): PostgreSQL giữ tài khoản và mật khẩu đã băm. Khóa ký phiên đọc từ `.env` (không commit).
Máy chủ cấp cookie HttpOnly ký HMAC mang vai trò user/admin; tài khoản admin
vào cổng admin, tài khoản user vào cổng nhân viên. API: `reports/ui/phase_UI8.md`, mục "API màn nhân viên".
Cổng bài báo vào từ menu admin hoặc `/paper`.

**Lưu trữ Gateway** dùng schema `gateway` trong cơ sở dữ liệu PostgreSQL `datn_demo` của dự án.
Từ thư mục gốc dự án, chạy script SQL bằng tài khoản quản trị PostgreSQL.

```powershell
$gatewayDbAdmin = Read-Host "Tài khoản quản trị PostgreSQL"
$gatewayPsql = "C:/Program Files/PostgreSQL/17/bin/psql.exe"
& $gatewayPsql -X -h 127.0.0.1 -p 55432 -U $gatewayDbAdmin -d datn_demo -f audit_storage/sql/setup_gateway.sql
```

Lần đầu tạo tài khoản PostgreSQL `mach_gateway`, đặt mật khẩu trong biến môi trường `GATEWAY_ROLE_PASSWORD`
của phiên PowerShell trước khi chạy script. Sau khi chạy, xóa biến đó khỏi phiên hiện tại. Script có thể chạy lại
trên database đã thiết lập và giữ dữ liệu đang có. Nếu cần database riêng tên `gateway`, đổi `-d datn_demo` thành
`-d postgres -v gateway_database=gateway`.

Đặt `GATEWAY_POSTGRES_DSN` trong `.env.storage` để Gateway kết nối với PostgreSQL bằng `mach_gateway`. Với
database riêng, đặt thêm `GATEWAY_POSTGRES_ADMIN_DSN` trỏ đến cùng database bằng tài khoản quản trị. Chạy
`python -m audit_storage import-gateway` khi web đã dừng để nhập tài khoản demo, lần kiểm định, yêu cầu ngoại lệ
và nhật ký từ các file cũ. Lệnh nhập giữ nguyên mã lần kiểm định và có thể chạy lại. Khi chưa đặt
`GATEWAY_POSTGRES_DSN`, Gateway dùng cấu hình tài khoản và lịch sử dạng file như trước.

Tệp TSV tải lên và tệp sau Fix nằm tại `data/private/gateway_runs/`. PostgreSQL giữ thông tin để mở đúng tệp
và cập nhật kết quả cùng nhật ký trong một giao dịch. Sao lưu cơ sở dữ liệu cùng thư mục tệp riêng tư.

**Cổng nhân viên** (`/user`), cho người ít rành kỹ thuật:
1. Chọn loại dữ liệu: chỉ che nhạy cảm / che hết.
2. Tải 3 file; ô thứ 4 là chính sách hiện hành, có nút **Xem chính sách** (chỉ xem).
3. **Kiểm định dữ liệu** → kết luận đạt hay chưa đạt, tỷ lệ đoán đúng và danh sách **Nhân viên bị nhận ra**.
   Mỗi dòng hiện tên từ bảng ánh xạ của bộ file vừa gửi và các loại thông tin thường trùng với hồ sơ được đoán đúng.
   Người gửi xem danh sách này ở cả hai loại dữ liệu.
4. **Fix** → kết quả kiểm định lại và danh sách người còn bị nhận ra trong bản đã sửa. Khi đạt mới bấm được
   **Xuất bản đã sửa** (`ban_nhap_da_sua.tsv`).
   Không đạt thì **Gửi yêu cầu ngoại lệ** (kèm lý do). Bảo vệ dữ liệu duyệt thì nhân viên **Xuất theo ngoại lệ**: file
   `ban_nhap_da_sua_ngoai_le.tsv`, dòng đầu ghi rõ bản này chưa đạt cổng phát hành và ai duyệt.
5. **Lịch sử kiểm định** (cuối trang): mọi lần kiểm định của chính nhân viên đó, lưu ở máy chủ nên đăng xuất không mất.
   Mỗi dòng có kết quả kiểm định và sau sửa, trạng thái ngoại lệ, số lần đã tải; nút **Mở** (xem lại, sửa, gửi ngoại lệ) và
   **Tải** khi được tải. Đăng nhập lại mà ngoại lệ đã có quyết định thì đầu trang hiện thông báo (duyệt: **Mở để tải**).
   Mở lại một lần cũ không có danh sách tên người bị nhận ra, vì danh sách đó không được lưu; muốn xem thì kiểm định lại.

Đã bỏ theo yêu cầu: khung Trợ lý giải thích (LLM), dòng thông báo đỏ/xanh dưới ba ô kết quả,
cột "Nguyên nhân" trong bảng mã.

**Cổng quản trị** (Bảo vệ dữ liệu):
- `/admin` Dashboard: các lần kiểm định của mọi người, ô số, ngoại lệ chờ duyệt, nhật ký.
- `/admin/run` Chi tiết kiểm định: mã `ANO_` bị nối đúng; bấm một mã → đồ thị bằng chứng ba cột
  (`ANO_` · giá trị chung · ứng viên top-5) và bảng điểm 9 phương pháp.
  - Bảng hiện người được từng phương pháp dự đoán và kết quả đúng hay sai khi mở chi tiết mã. Nút **Hiện đáp án trên đồ thị** đánh dấu ứng viên đúng trên đồ thị.
  - Ứng viên trong công ty hiện họ tên theo corpus và mã NV. Chi tiết bằng chứng chỉ dành cho quản trị viên.
    Mỗi lần xem ghi một dòng nhật ký. Phản hồi dùng `Cache-Control: no-store`.
- `/admin/log` Nhật ký: đăng nhập, kiểm định, Fix, xuất file, admin xem chi tiết người, đổi chính sách, gửi và duyệt
  ngoại lệ. Nhật ký được ghi thêm vào `gateway.audit_events` hoặc `data/private/gateway_log.jsonl` khi chạy bằng file.
- `/admin/public-kg` KG công khai: mức thấp/vừa/cao, số node và cạnh theo kiểu, quan hệ và kênh, đồ thị con quanh một node
  (Sigma), mô hình kênh, nhiễu. Hồ sơ chỉ hiện bằng `PUB_`; không có liên kết `PUB_` → mã NV hay `SRC_`.
- `/admin/policy` Chính sách: ngưỡng, cách Fix (chỉ đọc, đúng quy tắc của code), bảng loại quan hệ (sửa được `loai` và
  chỉ sửa được `loai`; `nguoi_ngoai_biet`, kiểu node và chiều xuôi chỉ xem). Mỗi lần lưu tăng phiên bản và ghi nhật ký cũ → mới. Lần kiểm định
  lưu phiên bản đã dùng; chính sách đổi thì phải kiểm định lại mới Fix được.
  - `nguoi_ngoai_biet` chỉ xem: mô tả kênh công khai; KG demo dựng sẵn theo mô hình kênh, chưa đổi theo cột này. Không phép
    chấm nào đọc cột này.

### LLM soạn nháp chính sách (Phase LP)

Đặc tả: [`TASK_LLM_POLICY.md`](TASK_LLM_POLICY.md). Tiến độ: [`reports/ui/phase_LP.md`](../reports/ui/phase_LP.md).

- Nhân viên gửi ba file và mô tả. Gateway kiểm định ngay khi đã có chính sách phù hợp. Khi thiếu chính sách hoặc các miền
  khớp cho cách chấm khác nhau, Gateway lưu yêu cầu để admin xử lý. Trạng thái trả qua API lịch sử.
- LLM chỉ soạn nháp từ tên quan hệ, thống kê và mô tả. Máy chủ luôn chặn họ tên và mã nhận dạng trong lời mô tả; giá trị khác chỉ chặn khi
  gắn với 1–2 người. Vì vậy tên phòng hay tỉnh do nhân viên tự ghi sẽ được gửi tới LLM. Bảng ánh xạ giữ tại máy chủ. Cần nhắc nhân viên tránh ghi họ tên hoặc giá trị cụ thể vì bộ lọc có giới hạn
  với tên nằm ngoài bộ file. LLM đang dùng là `yonsepo`, model `gpt-6`. Đây là cổng trung gian và có thể đọc hoặc lưu nội dung đã gửi.
- Prompt `lp-policy-v2` lấy danh mục dữ liệu cá nhân nhạy cảm ở **Điều 4 Nghị định 356/2025/NĐ-CP** (hiệu lực 01/01/2026, thay Nghị định
  13/2023/NĐ-CP) làm chuẩn tham chiếu. Prompt chứa nguyên văn khoản 1 Điều 4 (12 điểm, từ a đến m), do người dùng cung cấp ngày 13/12/2026.
  - Danh mục không nêu đích danh lương của nhân viên. Điểm k về thông tin tài chính nói về khách hàng của tổ chức tín dụng và các tổ chức được phép. Vì vậy `salary_band` là nhạy cảm theo
    chính sách riêng của công ty, chặt hơn luật.
- LLM chọn loại theo nghĩa của tên quan hệ, danh mục và lời mô tả. Số fact đã che trong bản nháp chỉ dùng để code gắn cờ
  ("Có thể che thừa hoặc che sót", "Có thể quên che", "Có thể che thừa"), vì bản nháp có thể che sai.
- Admin chỉnh bản nháp, duyệt rồi Gateway chấm. Nếu LLM lỗi, admin có thể tự điền bảng. Nhật ký lưu người sửa, quyết định và
  phiên bản chính sách. Màn duyệt ở `/admin/policy-request`.
- LLM soạn nháp ở nền, yêu cầu có trạng thái "Đang soạn nháp". Mỗi yêu cầu chỉ có một lượt chạy cùng lúc; máy chủ khởi động lại thì
  tự chạy lại lượt bị cắt ngang, tối đa 1 lần mỗi yêu cầu. Quá số đó thì yêu cầu ở trạng thái "Lỗi soạn nháp" để admin xử lý.
- Miền Nhân sự (`nhan_su`) vẫn dùng `data/private/gateway_policy/{nhay_cam,che_het}/quan_he.csv`. Chính sách miền khác
  có phiên bản riêng ở `data/private/gateway_policy/domains/<mien>/<phien_ban>.json`. Hồ sơ kiểm định lưu miền,
  phiên bản và bản chính sách đã dùng. Yêu cầu lưu cùng hồ sơ, trong PostgreSQL khi có DSN hoặc `run.json` khi chạy bằng file.
- Miền mới có bản chỉ che nhạy cảm. Cổng kiểm tra 0 vi phạm luật một node trung gian, 0 cờ G, giữ ít nhất 85% fact thường
  và 0 fact nhạy cảm trên tên thật. Sai số truy vấn hiện **Không áp dụng** vì bộ truy vấn hiện dành cho Nhân sự.

## 6. Ngưỡng phát hành

Chỉ có hai trạng thái: **Đạt** / **Chưa đạt**. Không có ba mức xanh/vàng/đỏ.

| Loại dữ liệu | Đạt khi thỏa đủ | Chốt |
|---|---|---|
| Chỉ che nhạy cảm | Đúng `policy.release_gate` trong `company_rag/plan_v3_2.json`: 0 vi phạm luật một node trung gian; 0 cờ kiểm tra schema G; giữ ≥ 85% fact thường; sai số trung vị truy vấn ≤ 20%. Thêm: **0 fact nhạy cảm nằm trên tên thật** | 12/12/2026, dùng lại cổng đặt trước khi chấm; điều kiện thêm chốt 13/12/2026 |
| Che hết | (1) Cận trên Wilson 95% của tỉ lệ đoán đúng top-1 của phương pháp cấu trúc mạnh nhất ≤ ngưỡng, mặc định **9%**; (2) không truy vấn nào trong 9 truy vấn bị mất (đúng hoặc gộp đều được) | 12/12/2026, **sau khi đã thấy kết quả Phase FM** |

### Bản chỉ che nhạy cảm

- Dùng lại cổng đặt **trước khi chấm**, không sửa `plan_v3_2.json`.
- **% người bị nhận ra** hiện để tham khảo, không quyết định Đạt.

- **0 fact nhạy cảm nằm trên tên thật**, thêm ngày 13/12/2026 cho mọi miền, sau khi đã có kết quả.
  - Lý do: kiểm thử đối kháng nộp `kg_goc.tsv` (chưa che gì) làm bản nháp mà cổng cũ báo Đạt. Điều kiện này chỉ làm cổng chặt hơn.
  - Fact tính là lỗi khi một đầu là người không nằm sau mã `ANO_`, kể cả tên không có trong `anh_xa.tsv`.
  - Fix không sửa lỗi này, vì Gateway không che thay pipeline. Nhân viên phải xuất lại bản nháp.
  - Điều kiện nằm ở cổng của Gateway (`risk_engine/gateway_audit.py`). `release_gate` của plan và các báo cáo nghiên cứu không đổi.

**Miền mới (ngoài Nhân sự), chốt 13/12/2026:**

- Sai số truy vấn hiện "Không áp dụng", vì bộ truy vấn viết riêng cho nhân sự. Các điều kiện còn lại giữ nguyên.
- **Hạn chế:** điều kiện về độ dùng được của dữ liệu chỉ còn mốc giữ ≥ 85% fact thường. Cổng không đo được các phép thống kê của miền
  mới có lệch hay không.
- Quan hệ thường phải có người ở đầu, vì cách đếm fact được giữ chỉ tính chiều đó. Quan hệ có người ở đuôi bị gắn cờ từ bước thống kê
  schema và không được duyệt; nhân viên nhận lời từ chối nêu rõ quan hệ cần xuất lại.

### Kiểm tra họ tên khi nhận file (13/12/2026)

- Gateway từ chối bản nháp có họ tên trong `anh_xa.tsv` nằm trong giá trị: mọi giá trị của bản che hết, và giá trị của fact nhạy cảm ở
  bản chỉ che nhạy cảm. So không phân biệt hoa/thường, dấu, dấu câu và khoảng trắng, có hay không có hậu tố trùng tên.
- Lời từ chối ghi số dòng và quan hệ, không in lại họ tên. Đây là kiểm tra đầu vào, không đổi cách chấm.
- **Hạn chế:** không nhận ra tên viết tắt, tên thiếu chữ hoặc sai chính tả, và tên người không có trong `anh_xa.tsv`. Ở miền mới, họ tên
  hai chữ trùng địa danh (ví dụ Khánh Hòa) có thể làm file bị từ chối nhầm.
- Còn fact nhạy cảm trên tên thật hoặc còn họ tên trong giá trị thì **không gửi được ngoại lệ**; nhân viên phải xuất lại bản nháp. Các
  trường hợp Chưa đạt khác vẫn gửi ngoại lệ như trước.

### Bản che hết: cổng theo %

- **Thời điểm chốt.** Cổng này thay cho cổng cũ (không đoán đúng nhiều hơn kỳ vọng đoán ngẫu nhiên hai bước).
  Người dùng chốt nó ngày 12/12/2026, **sau khi** thang Fix đã cho kết quả Chưa đạt theo cổng cũ.
  - Theo cổng mới, bản sau bước 1 **Đạt** ở cả hai seed.
  - Vì vậy kết quả Đạt **không phải** kết quả của một phép thử đặt trước. Điều này trái với quy tắc
    "không chỉnh ngưỡng theo kết quả chấm" trong `AGENTS.md`; đây là quyết định có chủ ý của người dùng, được
    ghi rõ ở đây, trong `reports/v3/phase_FM.md` và thành dòng ngoại lệ trong `AGENTS.md`. Từ nay ngưỡng 9% này
    cũng không được chỉnh theo kết quả chấm.
- **Lý do đổi:** mốc của cổng cũ là kỳ vọng tính trên chính bản đang chấm, nên đổi theo cách sửa (0,5 → khoảng 8
  sau bước 1). Cổng mới dùng mốc cố định, và xét cận trên của khoảng tin cậy để tính sai số do mẫu 600 người.
- **Nguồn mốc 9%:** EMA Policy 0070 và Health Canada PRCI khuyến nghị ngưỡng rủi ro 0,09 khi công bố công khai
  dữ liệu lâm sàng, tương đương mỗi người lẫn trong nhóm khoảng 11 người (1 / 0,09).
- **Hạn chế:** EMA đo theo kích thước nhóm trùng thông tin; Gateway đo tỉ lệ đoán đúng top-1 trên đồ thị. Hai
  cách đo khác nhau, nên 9% chỉ là mốc tham chiếu, không phải chuẩn bắt buộc. Số của Gateway là cận dưới của rủi ro.
- **Ai đặt ngưỡng:** Bảo vệ dữ liệu chỉnh ngưỡng ở `/admin/policy`, chỉ được đặt chặt hơn (≤ 9%). Máy chủ lưu ở
  `policy.json`, mỗi lần đổi tăng phiên bản chính sách và ghi vào nhật ký. Nhân viên chỉ xem ngưỡng đang áp dụng.
  - Ví dụ (mức vừa, seed 4242): ngưỡng 6% thì thang phải sang bước 2 (bước 1 cận trên 6,1%; bước 2 cận trên 5,5%, Đạt);
    ngưỡng 5% thì cả hai bước Chưa đạt, chỉ còn đường ngoại lệ.
- **Cổng cũ** vẫn hiện thành số tham khảo trong báo cáo và trên màn admin, không quyết định phát hành.
- **Kết quả hiện tại** (mức vừa, ngưỡng 9%): gốc Chưa đạt (cận trên 36,5%); thang dừng ở bước 1 với 25/600,
  cận trên 6,1%, truy vấn 6 đúng · 3 gộp · 0 mất: **Đạt**. Seed 7: 27/600, cận trên 6,5%, Đạt.

### Chung cho hai loại

- **Chưa đạt** thì người dùng Fix hoặc gửi ngoại lệ cho Bảo vệ dữ liệu (admin) duyệt.
- **Steward duyệt (`requires_steward_approval: true`):** giữ nguyên trong file plan, nhưng trên Gateway được
  áp dụng như sau: **Đạt thì nhân viên tự xuất**; Bảo vệ dữ liệu (Steward) chỉ duyệt **ngoại lệ** cho bản
  Chưa đạt. Lý do: duyệt là bước của quy trình (ai được cho phát hành), không phải một điều kiện chấm.
  Nó không thêm hay bớt gì vào phép đo, nên không nằm trong cổng Đạt / Chưa đạt.

Định nghĩa dùng chung trên giao diện: `releaseGates` và số thang Fix trong `web/src/gateway/gates.ts`.
Phía Python: `percent_gate` trong `risk_engine/full_mask_ladder.py`.

## 7. Câu hỏi hội đồng hay hỏi

- *Sao không đặt over-masking = 0?* Không ai chọn mức đó; đó là lỗi pipeline chưa biết, phải ước lượng (G, H).
- *Sao không làm web nhận Excel rồi xuất bản không lỗi?* Bản che hết không có lỗi nào vẫn lộ khoảng 1/3
  (196/600). Không lỗi ≠ an toàn. Và dữ liệu đi qua nhiều pipeline; chốt kiểm tra ở cửa ra phủ được tất cả.
- *Nộp bản chưa che gì thì sao?* Cổng báo Chưa đạt và nêu số fact nhạy cảm nằm trên tên thật. Lỗ hổng này do nhóm tự tìm ra bằng kiểm thử
  đối kháng ngày 13/12/2026 và đã vá.
- *LLM sai thì sao?* Bảo vệ dữ liệu sửa các nhãn và kiểu node trước khi duyệt. Gateway kiểm tra tập quan hệ, căn cứ,
  tính nhất quán của kiểu node và chiều quan hệ. Các thuật toán kiểm định dùng chính sách đã duyệt để quyết định Đạt hay Chưa đạt.
- *Không biết hacker biết gì?* Giả định kẻ tấn công mạnh (biết mọi trường người ngoài có thể biết);
  hacker không biết nhiều hơn sự thật, mà sự thật công ty đã có.
- *Dữ liệu ngành khác?* Đầu vào chỉ là KG + nhãn quan hệ + nguồn công khai; đã chạy trên hai KG khác hẳn
  nhau (FB15k-237 và Minh Hòa).
