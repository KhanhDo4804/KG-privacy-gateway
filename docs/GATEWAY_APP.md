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

- **Chỉ che nhạy cảm.** Gateway dùng mô hình hai khóa của bài báo để đo rủi ro, kiểm tra chính sách phát hành và kiểm định lại sau Fix.
- **Che hết.** Nhân viên tải `ban_nhap.tsv` lên rồi chọn **Tạo bản chia sẻ**. Gateway tổng quát hóa kỹ năng, nhóm và địa danh theo danh mục của bản nháp, gộp năm thành khoảng ba năm. Khi đính kèm thêm `kg_cong_khai.tsv`, Gateway tiếp tục lọc giá trị hiếm. Nhân viên thấy số dòng đã xử lý ở từng bước và chọn **Tải xuống** để lưu `ban_chia_se.tsv`.

## 4. File đầu vào trong vùng tin cậy

| File | Nội dung | Ai tạo | Gateway dùng để |
|---|---|---|---|
| `ban_nhap.tsv` | Bản đã che. Mỗi dòng `đầu<TAB>quan_hệ<TAB>đuôi`. Bản chỉ che nhạy cảm giữ node tên của corpus. Bản che hết dùng `ANO_` cho nhân viên. | Pipeline che | Kiểm định hoặc Fix theo loại bản nháp |
| `kg_goc.tsv` | KG trước khi che, dùng node tên của corpus. Nhân viên nộp file này khi kiểm định bản chỉ che nhạy cảm. | Pipeline dựng KG | Đối chiếu với bản chỉ che nhạy cảm |
| `anh_xa.tsv` | Hai cột nối mã `ANO_` với khóa tên trong KG gốc. | Pipeline che | Chấm bản chỉ che nhạy cảm |
| `kg_cong_khai.tsv` | File tùy chọn cho bản che hết. Mỗi dòng gồm đầu, quan hệ, đuôi, phân cách bằng tab. Hồ sơ dùng mã `PUB_`. | Nhân viên đính kèm nếu có | Đếm số hồ sơ công khai phân biệt gắn với từng giá trị sau tổng quát hóa |
| `quan_he.csv` | `quan_he,loai,nguoi_ngoai_biet,kieu_dau,kieu_duoi,chieu_xuoi` (loai: thuong / nhay_cam / danh_muc; nguoi_ngoai_biet: co / khong; kiểu node ở đầu và đuôi; chieu_xuoi: tên chiều xuôi nếu là quan hệ chiều ngược) | **Bảo vệ dữ liệu** (chính sách) | Kiểm tra schema G và dựng đồ thị có kiểu node |

Luồng kiểm định chỉ che nhạy cảm nhận bản nháp, KG gốc và bảng ánh xạ. Luồng Fix che hết chỉ bắt buộc bản nháp. File `quan_he.csv` là chính sách hiện hành do admin quản lý,
người dùng chỉ xem; máy chủ tự ghép bản hiện hành vào lần kiểm định và từ chối nếu client gửi kèm. Cùng định dạng triple với corpus FB15k (`data/demo/corpora/`).

Dữ liệu công ty là giả lập. Bản chỉ che nhạy cảm v3.3 và v3.2 giữ họ tên giả lập cùng hậu tố phân biệt người trùng tên
theo corpus gốc. Fix đưa thông tin thường về khóa tên để bản TSV xuất ra dùng được cho tra cứu nội bộ.
Thông tin nhạy cảm trong bản phát hành gắn với `ANO_`. Bảng `anh_xa.tsv` và `kg_goc.tsv` dùng riêng ở máy chủ.
Người tải file xem được những người Gateway đoán đúng trong phản hồi ngay sau Kiểm định và Fix. Bảng ánh xạ nằm ở
máy chủ. Admin xem bằng chứng theo từng mã trong chi tiết kiểm định. Bản TSV chỉ che nhạy cảm sau Fix giữ khóa tên.
Bản che hết chỉ dùng `ANO_` cho nhân viên và không chứa họ tên.

Hai cột `kieu_dau`, `kieu_duoi` ghi kiểu node ở hai đầu của mỗi quan hệ. Cột `chieu_xuoi` cũng thêm ngày 12/12/2026, cho bản xuất quan hệ hai chiều (v3.3). Fact thường được đếm theo chiều
xuôi, nên Gateway cần biết quan hệ chiều ngược nào ứng với chiều xuôi nào. Bộ demo chính của bản chỉ che nhạy cảm là v3.3.
Bộ file demo xuất từ dữ liệu công ty giả lập và kết quả kiểm tra vòng lại: `reports/ui/phase_UI8.md`, mục "Bộ file demo".

## 5. Ba cổng

Đăng nhập (`/login`): PostgreSQL giữ tài khoản và mật khẩu đã băm. Khóa ký phiên đọc từ `.env` (không commit).
Máy chủ cấp cookie HttpOnly ký HMAC mang vai trò user/admin; tài khoản admin
vào cổng admin, tài khoản user vào cổng nhân viên. API: `reports/ui/phase_UI8.md`, mục "API màn nhân viên".
Cổng bài báo mở bằng đường dẫn `/paper`, không có trong menu admin.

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

Với bản chỉ che nhạy cảm, tệp TSV tải lên và tệp sau Fix nằm tại `data/private/gateway_runs/`. PostgreSQL giữ thông tin để mở đúng tệp
và cập nhật kết quả cùng nhật ký trong một giao dịch. Sao lưu cơ sở dữ liệu cùng thư mục tệp riêng tư.

**Cổng nhân viên** (`/user`), cho người ít rành kỹ thuật:
1. Chọn **Dữ liệu che hết** để Fix và tải TSV ngay theo mục 3. Các bước dưới đây dành cho **Dữ liệu chỉ che nhạy cảm**.
2. Tải 3 file; ô thứ 4 là chính sách hiện hành, có nút **Xem chính sách** (chỉ xem).
3. **Kiểm định dữ liệu** → kết luận đạt hay chưa đạt, tỷ lệ đoán đúng và danh sách **Nhân viên bị nhận ra**.
   Mỗi dòng hiện tên từ bảng ánh xạ của bộ file vừa gửi và các loại thông tin thường trùng với hồ sơ được đoán đúng.
   Khung **Kết quả từng cách tấn công** hiện số người và tỷ lệ đoán đúng của cả 9 phương pháp, gồm 3 đối chứng. Bấm một cách để xem danh sách người
   cách đó nhận ra. Mặc định là cách mạnh nhất. Khung này để tham khảo, không đổi kết luận Đạt / Chưa đạt.
4. **Fix** → kết quả kiểm định lại và danh sách người còn bị nhận ra trong bản đã sửa. Khi đạt mới bấm được
   **Xuất bản đã sửa** (`ban_nhap_da_sua.tsv`).
   Không đạt thì **Gửi yêu cầu ngoại lệ** (kèm lý do). Bảo vệ dữ liệu duyệt thì nhân viên **Xuất theo ngoại lệ**: file
   `ban_nhap_da_sua_ngoai_le.tsv`, dòng đầu ghi rõ bản này chưa đạt cổng phát hành và ai duyệt.
5. **Lịch sử kiểm định** (cuối trang): mọi lần kiểm định của chính nhân viên đó, lưu ở máy chủ nên đăng xuất không mất.
   Mỗi dòng có kết quả kiểm định và sau sửa, trạng thái ngoại lệ, số lần đã tải; nút **Mở** (xem lại, sửa, gửi ngoại lệ) và
   **Tải** khi được tải. Đăng nhập lại mà ngoại lệ đã có quyết định thì đầu trang hiện thông báo (duyệt: **Mở để tải**).
   Mở lại một lần cũ vẫn có tỷ lệ của từng cách tấn công nhưng không có danh sách tên người bị nhận ra, vì danh sách đó không được lưu; muốn xem thì kiểm định lại.
6. **Xem file:** bấm **Xem** ở file vừa chọn, hoặc bấm vào file trong chi tiết lần kiểm định cũ. Hộp thoại hiện nguyên văn nội dung, không che:
   tìm kiếm, phân trang, lọc theo quan hệ, số dòng theo quan hệ (tách dòng gắn mã `ANO_`), dòng lặp và dòng sai số cột.
   File vừa chọn được đọc trong trình duyệt. File cũ lấy qua `GET /api/gateway/runs/{id}/files/{field}`: chỉ tài khoản đã tải lên xem được
   (admin dùng đường dẫn riêng, xem mục Cổng quản trị), mỗi lần xem ghi nhật ký, `Cache-Control: no-store`.

Đã bỏ theo yêu cầu: khung Trợ lý giải thích (LLM), dòng thông báo đỏ/xanh dưới ba ô kết quả,
cột "Nguyên nhân" trong bảng mã.

**Cổng quản trị** (Bảo vệ dữ liệu):
- `/admin` Dashboard: các lần kiểm định của mọi người, ô số, ngoại lệ chờ duyệt, nhật ký.
- `/admin/run` Chi tiết kiểm định: mã `ANO_` bị nối đúng; bấm một mã → đồ thị bằng chứng ba cột
  (`ANO_` · giá trị chung · ứng viên top-5) và bảng điểm 9 phương pháp.
  - Mỗi giá trị chung ghi số node tên và số mã `ANO_` gắn với nó. Đồ thị hiện thêm tối đa 2 ứng viên khác và 2 mã `ANO_` khác cho mỗi giá trị
    (tổng tối đa 8 và 6), để thấy một giá trị riêng lẻ có nhiều người cùng mang. Ứng viên khác lấy theo điểm của phương pháp mạnh nhất,
    không bao giờ là ứng viên đúng. Rê chuột vào một node để làm nổi các cạnh của nó.
  - Bảng hiện người được từng phương pháp dự đoán và kết quả đúng hay sai khi mở chi tiết mã. Nút **Hiện đáp án trên đồ thị** đánh dấu ứng viên đúng trên đồ thị.
  - Ứng viên trong công ty hiện họ tên theo corpus và mã NV. Chi tiết bằng chứng chỉ dành cho quản trị viên.
    Mỗi lần xem ghi một dòng nhật ký. Phản hồi dùng `Cache-Control: no-store`.
  - **File đã tải lên:** ở đây và ở `/admin/policy-request`, admin bấm vào bản nháp, bảng ánh xạ hoặc KG gốc để xem nguyên văn và thống kê, cùng hộp thoại
    với cổng nhân viên. API: `GET /api/gateway/admin/runs/{id}/files/{field}`, chỉ admin, mỗi lần xem ghi `view_file`.
    Bản che hết không lưu file nên không có mục này.
- `/admin/log` Nhật ký: đăng nhập, kiểm định, Fix, xuất file, admin xem chi tiết người, đổi chính sách, gửi và duyệt
  ngoại lệ. Nhật ký được ghi thêm vào `gateway.audit_events` hoặc `data/private/gateway_log.jsonl` khi chạy bằng file.
- `/admin/policy` Chính sách: ngưỡng, cách Fix (chỉ đọc, đúng quy tắc của code), bảng loại quan hệ (sửa được `loai` và
  chỉ sửa được `loai`; `nguoi_ngoai_biet`, kiểu node và chiều xuôi chỉ xem). Từ 23/12/2026 chỉ có **một bảng** dùng chung cho
  dữ liệu chỉ che nhạy cảm và dữ liệu che hết, không còn tab theo loại dữ liệu. Quan hệ mới vào bảng khi duyệt yêu cầu bổ sung và có nhãn "Mới ở phiên bản N". Mỗi lần lưu tăng phiên bản và ghi nhật ký cũ → mới. Lần kiểm định
  lưu phiên bản đã dùng; chính sách đổi thì phải kiểm định lại mới Fix được.
  - `nguoi_ngoai_biet` là siêu dữ liệu chỉ đọc trong bảng chính sách.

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
- **Bộ file có thêm quan hệ mới so với miền đã có:** màn duyệt hiện mức trùng với từng miền (ví dụ 14/15 với Nhân sự) và admin chọn một hướng.
  - **Bổ sung vào miền:** quan hệ trùng giữ nhãn đã duyệt và bị khóa, LLM chỉ soạn quan hệ mới. Duyệt thì miền tăng phiên bản, kể cả Nhân sự.
    Nhân sự vẫn giữ điều kiện sai số truy vấn và bản che hết. Đổi nhãn cũ thì làm ở trang Chính sách.
  - **Tạo miền mới:** LLM soạn toàn bộ. Nhãn cùng tên ở miền khác chỉ để tham khảo, đề xuất khác thì có cờ "Khác miền".
  - Trùng đúng một miền thì Gateway soạn trước theo hướng bổ sung; trùng nhiều miền thì chờ admin chọn. Gateway không tự quyết theo ngưỡng.
  - Nhân viên chỉ thấy trạng thái. Bộ demo: `data_demo/nhan_su_them_truong`, kịch bản ở `reports/ui/phase_LP.md`.
- Miền Nhân sự (`nhan_su`) dùng một bảng `data/private/gateway_policy/quan_he.csv` cho cả hai loại dữ liệu (từ 23/12/2026).
  Trước đó mỗi loại một file `{nhay_cam,che_het}/quan_he.csv`. Khi khởi động, máy chủ gộp hai file cũ một lần thành bảng chung,
  tăng phiên bản và ghi nhật ký; hai file cũ để nguyên, không dùng nữa. Chính sách miền khác
  có phiên bản riêng ở `data/private/gateway_policy/domains/<mien>/<phien_ban>.json`. Hồ sơ kiểm định lưu miền,
  phiên bản và bản chính sách đã dùng. Yêu cầu lưu cùng hồ sơ, trong PostgreSQL khi có DSN hoặc `run.json` khi chạy bằng file.
- Miền mới có bản chỉ che nhạy cảm. Cổng kiểm tra 0 vi phạm luật một node trung gian, 0 cờ G, giữ ít nhất 85% fact thường
  và 0 fact nhạy cảm trên tên thật. Sai số truy vấn hiện **Không áp dụng** vì bộ truy vấn hiện dành cho Nhân sự.

## 6. Ngưỡng phát hành

Chỉ có hai trạng thái: **Đạt** / **Chưa đạt**. Không có ba mức xanh/vàng/đỏ.

| Loại dữ liệu | Đạt khi thỏa đủ | Chốt |
|---|---|---|
| Chỉ che nhạy cảm | Đúng `policy.release_gate` trong `company_rag/plan_v3_2.json`: 0 vi phạm luật một node trung gian; 0 cờ kiểm tra schema G; giữ ≥ 85% fact thường; sai số trung vị truy vấn ≤ 20%. Thêm: **0 fact nhạy cảm nằm trên tên thật** | 12/12/2026, dùng lại cổng đặt trước khi chấm; điều kiện thêm chốt 13/12/2026 |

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

- Ở bản chỉ che nhạy cảm, Gateway dò họ tên từ `anh_xa.tsv` trong giá trị của fact nhạy cảm. Ở bản che hết, Gateway dò tên trong mọi giá trị bằng danh bạ của công ty giả lập nếu có và bằng bảng ánh xạ nếu ứng dụng cũ gửi kèm. Cả hai luồng từ chối bản nháp khi tìm thấy tên đã biết. Phép so khớp bỏ qua khác biệt về hoa/thường, dấu, dấu câu, khoảng trắng và hậu tố trùng tên.
- Lời từ chối ghi số dòng và quan hệ, không in lại họ tên. Đây là kiểm tra đầu vào, không đổi cách chấm.
- **Hạn chế:** không nhận ra tên viết tắt, tên thiếu chữ hoặc sai chính tả, và tên người nằm ngoài danh sách dùng để dò. Ở miền mới, họ tên
  hai chữ trùng địa danh (ví dụ Khánh Hòa) có thể làm file bị từ chối nhầm.
- Còn fact nhạy cảm trên tên thật hoặc còn họ tên trong giá trị thì **không gửi được ngoại lệ**; nhân viên phải xuất lại bản nháp. Các
  trường hợp Chưa đạt khác vẫn gửi ngoại lệ như trước.

### Xuất bản chỉ che nhạy cảm

- **Chưa đạt** thì người dùng Fix hoặc gửi ngoại lệ cho Bảo vệ dữ liệu (admin) duyệt.
- **Steward duyệt (`requires_steward_approval: true`):** giữ nguyên trong file plan, nhưng trên Gateway được
  áp dụng như sau: **Đạt thì nhân viên tự xuất**; Bảo vệ dữ liệu (Steward) chỉ duyệt **ngoại lệ** cho bản
  Chưa đạt. Lý do: duyệt là bước của quy trình (ai được cho phát hành), không phải một điều kiện chấm.
  Nó không thêm hay bớt gì vào phép đo, nên không nằm trong cổng Đạt / Chưa đạt.

### API Fix bản che hết

`POST /api/gateway/fix-full-mask` nhận multipart gồm `kind=che_het`, `ban_nhap` và file tùy chọn `kg_cong_khai`. Máy chủ xác nhận các vị trí nhân viên dùng mã `ANO_` theo schema. Việc dò họ tên trong giá trị dựa vào danh bạ của công ty giả lập nếu có. API vẫn nhận `anh_xa` từ phiên bản cũ để kiểm tra thêm tên và mã. Khi thiếu danh bạ và bảng ánh xạ, Gateway chỉ kiểm tra được dạng mã ở vị trí nhân viên, không xác nhận được mọi tên lẫn trong giá trị tự do.

Bước lọc đếm mỗi mã `PUB_` một lần cho mỗi giá trị, xét cạnh theo cả hai chiều trong KG được tải lên. Gateway bỏ dòng có đầu là mã nhân viên, quan hệ thường theo chính sách và đuôi là giá trị gắn với đúng 1 hoặc 2 hồ sơ. Giá trị gắn với 0 hoặc ít nhất 3 hồ sơ được giữ. Các giá trị cần dùng cùng mã giữa hai file. KG công khai chỉ nằm trong lần xử lý hiện tại. Nhật ký lưu số dòng tổng quát hóa và số dòng đã bỏ.

Thành công trả `ban_nhap_da_sua.tsv` với `Cache-Control: no-store`. Header `X-Fix-Changed` đếm các dòng được tổng quát hóa trước khi gộp triple trùng. Khi có KG, header `X-Fix-Removed` đếm số dòng bị bỏ sau tổng quát hóa, kể cả khi bằng 0.

File demo `data_demo/che_het/kg_cong_khai.tsv` chứa các triple công khai của công ty giả lập seed 4242, mức vừa (`public_web/mid.json`), sắp xếp và xuất bằng `tsv_bytes`. Mục `optional_files` trong manifest demo ghi SHA-256 của nguồn và TSV. Với bản nháp đi kèm, Fix tổng quát hóa 4.451 dòng rồi còn 9.399 dòng sau gộp trùng. Khi có KG, bước lọc bỏ tiếp 192 dòng, còn 9.207 dòng.

## 7. Câu hỏi hội đồng hay hỏi

- *Sao không đặt over-masking = 0?* Không ai chọn mức đó; đó là lỗi pipeline chưa biết, phải ước lượng (G, H).
- *Nộp bản chưa che gì thì sao?* Cổng báo Chưa đạt và nêu số fact nhạy cảm nằm trên tên thật. Lỗ hổng này do nhóm tự tìm ra bằng kiểm thử
  đối kháng ngày 13/12/2026 và đã vá.
- *LLM sai thì sao?* Bảo vệ dữ liệu sửa các nhãn và kiểu node trước khi duyệt. Gateway kiểm tra tập quan hệ, căn cứ,
  tính nhất quán của kiểu node và chiều quan hệ. Các thuật toán kiểm định dùng chính sách đã duyệt để quyết định Đạt hay Chưa đạt.
- *Dữ liệu ngành khác?* Với bản chỉ che nhạy cảm, Bảo vệ dữ liệu có thể duyệt chính sách cho miền mới theo luồng Phase LP.
