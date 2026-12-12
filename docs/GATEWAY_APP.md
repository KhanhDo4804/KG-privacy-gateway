# Gateway · Thiết kế ứng dụng (cổng nhân viên và cổng quản trị)

Tài liệu này ghi các quyết định thiết kế cho phần **ứng dụng thực tế của bài báo** trong buổi bảo vệ.
Báo cáo những gì đã làm nằm ở [`reports/ui/phase_UI8.md`](../reports/ui/phase_UI8.md).
Bản mẫu giao diện đã duyệt: https://claude.ai/artifact/Hbk6ztQjmcnSMzWnskkygs

## 1. Cách trình bày khi bảo vệ

- Một bạn trình bày bài báo trước (cổng **Luồng bài báo**, `/paper`).
- Sau đó trình bày ứng dụng. Ý chính: **"pentest cho dữ liệu"**. Doanh nghiệp dùng chính phép tấn công
  của bài báo (luật một node trung gian và 9 phương pháp) để tự kiểm tra bản dữ liệu đã che trước khi
  gửi đi.
- Thông điệp chốt: không có cách che nào tự an toàn, phải đo trước khi dữ liệu rời khỏi công ty.

## 2. Mô hình triển khai

- Gateway là **công cụ nội bộ** chạy trong vùng tin cậy của doanh nghiệp, không phải dịch vụ bên ngoài.
  Lý do: muốn chấm đúng/sai phải có bảng ánh xạ `ANO_` → mã nhân viên, chỉ chủ dữ liệu có.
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
| `ban_nhap.tsv` | Bản đã che, sắp gửi đi. Mỗi dòng `đầu<TAB>quan_hệ<TAB>đuôi` | Pipeline che | Kiểm toán |
| `kg_goc.tsv` | KG trước khi che, gắn mã nhân viên; có cả quan hệ danh mục (`skill_in_group`, `commune_in_province`…) | Pipeline dựng KG | Đáp án; danh mục để tổng quát hóa |
| `anh_xa.tsv` | `ANO_xxxxx<TAB>NVxxxx` | Pipeline che | Chấm đúng/sai |
| `quan_he.csv` | `quan_he,loai,nguoi_ngoai_biet,kieu_dau,kieu_duoi,chieu_xuoi` (loai: thuong / nhay_cam / danh_muc; nguoi_ngoai_biet: co / khong; kiểu node ở đầu và đuôi; chieu_xuoi: tên chiều xuôi nếu là quan hệ chiều ngược) | **Bảo vệ dữ liệu** (chính sách) | Kiểm tra schema G; chọn trường cho KG công khai; dựng lại đồ thị có kiểu node |

Trên cổng nhân viên, người dùng chỉ tải 3 file đầu. File 4 là chính sách hiện hành do admin quản lý,
người dùng chỉ xem. Cùng định dạng triple với corpus FB15k (`data/demo/corpora/`).

Hai cột `kieu_dau`, `kieu_duoi` thêm ngày 12/12/2026. File triple không ghi kiểu node, mà bước ghép với KG công khai
cần biết kiểu (kỹ năng hay nhóm kỹ năng, xã hay tỉnh). Mỗi quan hệ nối đúng một kiểu đầu với một kiểu đuôi.
Cột `chieu_xuoi` cũng thêm ngày 12/12/2026, cho bản xuất quan hệ hai chiều (v3.3). Fact thường được đếm theo chiều
xuôi, nên Gateway cần biết quan hệ chiều ngược nào ứng với chiều xuôi nào. Bộ demo chính của bản chỉ che nhạy cảm là v3.3.
Bộ file demo xuất từ Minh Hòa và kết quả kiểm tra vòng lại: `reports/ui/phase_UI8.md`, mục "Bộ file demo".

## 5. Ba cổng

Đăng nhập (`/login`): tài khoản trình diễn khai báo trong `audit_demo/gateway_config.json`, mật khẩu và khóa ký
phiên đọc từ `.env` (không commit). Máy chủ cấp cookie HttpOnly ký HMAC mang vai trò user/admin; tài khoản admin
vào cổng admin, tài khoản user vào cổng nhân viên. API: `reports/ui/phase_UI8.md`, mục "API màn nhân viên".
Cổng bài báo vào từ menu admin hoặc `/paper`.

**Cổng nhân viên** (`/user`), cho người ít rành kỹ thuật:
1. Chọn loại dữ liệu: chỉ che nhạy cảm / che hết.
2. Tải 3 file; ô thứ 4 là chính sách hiện hành, có nút **Xem chính sách** (chỉ xem).
3. **Kiểm định dữ liệu** → ô "Dữ liệu đầu vào" (đủ, khớp loại), ô "Mức phát hành" (đạt / chưa đạt),
   ô "% người có thể bị nhận ra"; bảng mã `ANO_` bị nhận ra và thuộc tính gây lộ (**không hiện tên thật**).
4. **Fix** → kết quả sau Fix; khi đạt mới bấm được **Xuất bản đã sửa** (`ban_nhap_da_sua.tsv`).
   Không đạt thì **Gửi yêu cầu ngoại lệ** (kèm lý do). Bảo vệ dữ liệu duyệt thì nhân viên **Xuất theo ngoại lệ**: file
   `ban_nhap_da_sua_ngoai_le.tsv`, dòng đầu ghi rõ bản này chưa đạt cổng phát hành và ai duyệt.

Đã bỏ theo yêu cầu: khung Trợ lý giải thích (LLM), dòng thông báo đỏ/xanh dưới ba ô kết quả,
cột "Nguyên nhân" trong bảng mã.

**Cổng quản trị** (Bảo vệ dữ liệu):
- `/admin` Dashboard: các lần kiểm định của mọi người, ô số, ngoại lệ chờ duyệt, nhật ký.
- `/admin/run` Chi tiết kiểm định: mã `ANO_` bị nối đúng; bấm một mã → đồ thị bằng chứng ba cột
  (`ANO_` · giá trị chung · ứng viên top-5 theo **mã NV**) và bảng điểm 9 phương pháp; nút **Hiện đáp án cục bộ**.
  - Từ phần API admin (A), ứng viên hiện bằng mã NV, không hiện họ tên.
  - Đây là ngoại lệ duy nhất cho quy tắc "bảng ánh xạ không đưa ra API web" (AGENTS.md), người dùng đồng ý ngày
    12/12/2026: chỉ vai trò admin (user nhận 404), mỗi lần xem ghi một dòng nhật ký, `Cache-Control: no-store`,
    không có chức năng xuất CSV.
- `/admin/log` Nhật ký: đăng nhập, kiểm định, Fix, xuất file, admin xem chi tiết người, đổi chính sách, gửi và duyệt
  ngoại lệ (`data/private/gateway_log.jsonl`, chỉ ghi thêm).
- `/admin/public-kg` KG công khai: mức thấp/vừa/cao, số node và cạnh theo kiểu, quan hệ và kênh, đồ thị con quanh một node
  (Sigma), mô hình kênh, nhiễu. Hồ sơ chỉ hiện bằng `PUB_`; không có liên kết `PUB_` → mã NV hay `SRC_`.
- `/admin/policy` Chính sách: ngưỡng, cách Fix (chỉ đọc, đúng quy tắc của code), bảng loại quan hệ (sửa được `loai` và
  chỉ sửa được `loai`; `nguoi_ngoai_biet`, kiểu node và chiều xuôi chỉ xem). Mỗi lần lưu tăng phiên bản và ghi nhật ký cũ → mới. Lần kiểm định
  lưu phiên bản đã dùng; chính sách đổi thì phải kiểm định lại mới Fix được.
  - `nguoi_ngoai_biet` chỉ xem: mô tả kênh công khai; KG demo dựng sẵn theo mô hình kênh, chưa đổi theo cột này. Không phép
    chấm nào đọc cột này; file tải lên vẫn phải khớp chính sách.

## 6. Ngưỡng phát hành

Chỉ có hai trạng thái: **Đạt** / **Chưa đạt**. Không có ba mức xanh/vàng/đỏ.

| Loại dữ liệu | Đạt khi thỏa đủ | Chốt |
|---|---|---|
| Chỉ che nhạy cảm | Đúng `policy.release_gate` trong `company_rag/plan_v3_2.json`: 0 vi phạm luật một node trung gian; 0 cờ kiểm tra schema G; giữ ≥ 85% fact thường; sai số trung vị truy vấn ≤ 20% | 12/12/2026, dùng lại cổng đặt trước khi chấm |
| Che hết | (1) Cận trên Wilson 95% của tỉ lệ đoán đúng top-1 của phương pháp cấu trúc mạnh nhất ≤ ngưỡng, mặc định **9%**; (2) không truy vấn nào trong 9 truy vấn bị mất (đúng hoặc gộp đều được) | 12/12/2026, **sau khi đã thấy kết quả Phase FM** |

### Bản chỉ che nhạy cảm

- Dùng lại cổng đặt **trước khi chấm**, không sửa `plan_v3_2.json`.
- **% người bị nhận ra** hiện để tham khảo, không quyết định Đạt.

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
- *Không biết hacker biết gì?* Giả định kẻ tấn công mạnh (biết mọi trường người ngoài có thể biết);
  hacker không biết nhiều hơn sự thật, mà sự thật công ty đã có.
- *Dữ liệu ngành khác?* Đầu vào chỉ là KG + nhãn quan hệ + nguồn công khai; đã chạy trên hai KG khác hẳn
  nhau (FB15k-237 và Minh Hòa).
