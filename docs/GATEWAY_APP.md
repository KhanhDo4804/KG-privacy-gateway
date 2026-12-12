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
| `anh_xa.tsv` | `ANO_xxxxx<TAB>NVxxx` | Pipeline che | Chấm đúng/sai |
| `quan_he.csv` | `quan_he,loai,nguoi_ngoai_biet` (loai: thuong / nhay_cam / danh_muc) | **Bảo vệ dữ liệu** (chính sách) | Kiểm tra schema G; chọn trường cho KG công khai |

Trên cổng nhân viên, người dùng chỉ tải 3 file đầu. File 4 là chính sách hiện hành do admin quản lý,
người dùng chỉ xem. Cùng định dạng triple với corpus FB15k (`data/demo/corpora/`).

## 5. Ba cổng

Đăng nhập (`/login`): email bắt đầu bằng `hoa` hoặc `admin` vào cổng admin, email khác vào cổng nhân
viên (bản demo, chưa có xác thực thật). Cổng bài báo vào từ menu admin hoặc `/paper`.

**Cổng nhân viên** (`/user`), cho người ít rành kỹ thuật:
1. Chọn loại dữ liệu: chỉ che nhạy cảm / che hết.
2. Tải 3 file; ô thứ 4 là chính sách hiện hành, có nút **Xem chính sách** (chỉ xem).
3. **Kiểm định dữ liệu** → ô "Dữ liệu đầu vào" (đủ, khớp loại), ô "Mức phát hành" (đạt / chưa đạt),
   ô "% người có thể bị nhận ra"; bảng mã `ANO_` bị nhận ra và thuộc tính gây lộ (**không hiện tên thật**).
4. **Fix** → kết quả sau Fix; khi đạt mới bấm được **Xuất bản đã sửa** (`ban_nhap_da_sua.tsv`).
   Không đạt thì **Gửi yêu cầu ngoại lệ**.

Đã bỏ theo yêu cầu: khung Trợ lý giải thích (LLM), dòng thông báo đỏ/xanh dưới ba ô kết quả,
cột "Nguyên nhân" trong bảng mã.

**Cổng quản trị** (Bảo vệ dữ liệu):
- `/admin` Dashboard: các lần kiểm định của mọi người, ô số, ngoại lệ chờ duyệt, nhật ký.
- `/admin/run` Chi tiết kiểm định: **tên thật** người bị lộ; bấm một người → đồ thị bằng chứng ba cột
  (`ANO_` · giá trị chung · ứng viên có tên) và bảng điểm 9 phương pháp; nút **Hiện đáp án cục bộ**.
- `/admin/public-kg` KG công khai: mức thấp/vừa/cao, mô hình kênh, nhiễu, đồ thị toàn cảnh.
- `/admin/policy` Chính sách: ngưỡng, cách Fix, bảng loại quan hệ.

## 6. Ngưỡng phát hành (chốt ngày 12/12/2026)

Chỉ có hai trạng thái: **Đạt** / **Chưa đạt**. Không có ngưỡng %, không có ba mức xanh/vàng/đỏ
(đề xuất cũ trong bản trước của mục này đã bỏ).

| Loại dữ liệu | Đạt khi thỏa đủ |
|---|---|
| Chỉ che nhạy cảm | Đúng `policy.release_gate` trong `company_rag/plan_v3_2.json`: 0 vi phạm luật một node trung gian; 0 cờ kiểm tra schema G; giữ ≥ 85% fact thường; sai số trung vị truy vấn ≤ 20% |
| Che hết | Phương pháp cấu trúc mạnh nhất không đoán đúng nhiều hơn kỳ vọng đoán ngẫu nhiên hai bước; mọi truy vấn nghiệp vụ còn trả lời được (sai số trung vị ≤ 20% hoặc trả lời ở mức gộp) |

- **% người bị nhận ra** vẫn hiện trên màn hình để tham khảo, nhưng **không quyết định** Đạt.
- **Chưa đạt** thì người dùng Fix hoặc gửi ngoại lệ cho Bảo vệ dữ liệu (admin) duyệt.
- **Lý do:** dùng lại các cổng đã đặt **trước khi chấm**: `release_gate` của v3.2, và cổng kỹ thuật
  của luồng che hết (báo cáo UI7). Không đặt con số mới, đúng quy tắc trong `AGENTS.md`: không chỉnh
  ngưỡng theo kết quả chấm. Không sửa `plan_v3_2.json`.
- Nếu sau này Fix cho bản che hết vẫn không đạt thì ghi **Chưa đạt**, không nới ngưỡng.
- **Steward duyệt (`requires_steward_approval: true`):** giữ nguyên trong file plan, nhưng trên Gateway được
  áp dụng như sau: **Đạt thì nhân viên tự xuất**; Bảo vệ dữ liệu (Steward) chỉ duyệt **ngoại lệ** cho bản
  Chưa đạt. Lý do: duyệt là bước của quy trình (ai được cho phát hành), không phải một điều kiện chấm.
  Nó không thêm hay bớt gì vào phép đo, nên không nằm trong cổng Đạt / Chưa đạt.
- **Chưa có số thì không kết luận:** khi Fix chưa chạy trên dữ liệu thật, màn hình hiện **Chưa có kết quả**
  và khóa nút Xuất (`gateAfterFix: "pending"` trong `web/src/gateway/data.ts`).
- **Bản che hết đã có số** từ `reports/v3/phase_FM.md` (12/12/2026). Thang Fix hai bước **Chưa đạt** ở cả hai
  seed, vì PPR vẫn đúng 22/600, nhiều hơn kỳ vọng ngẫu nhiên khoảng 8. Cổng nhân viên hiện Chưa đạt
  (`"fail"`).
- **Tham chiếu khi trình bày, không thuộc cổng:** ngưỡng 0,09 của EMA Policy 0070 và Health Canada (xác
  suất tái định danh trung bình khi công bố báo cáo lâm sàng). Số của Gateway là cận dưới của rủi ro.

Định nghĩa dùng chung trên giao diện: `RELEASE_GATES` trong `web/src/gateway/data.ts`.

## 7. Câu hỏi hội đồng hay hỏi

- *Sao không đặt over-masking = 0?* Không ai chọn mức đó; đó là lỗi pipeline chưa biết, phải ước lượng (G, H).
- *Sao không làm web nhận Excel rồi xuất bản không lỗi?* Bản che hết không có lỗi nào vẫn lộ khoảng 1/3
  (196/600). Không lỗi ≠ an toàn. Và dữ liệu đi qua nhiều pipeline; chốt kiểm tra ở cửa ra phủ được tất cả.
- *Không biết hacker biết gì?* Giả định kẻ tấn công mạnh (biết mọi trường người ngoài có thể biết);
  hacker không biết nhiều hơn sự thật, mà sự thật công ty đã có.
- *Dữ liệu ngành khác?* Đầu vào chỉ là KG + nhãn quan hệ + nguồn công khai; đã chạy trên hai KG khác hẳn
  nhau (FB15k-237 và Minh Hòa).
