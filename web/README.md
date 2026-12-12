# Gateway · Giao diện web

## Ba cổng (từ UI8)

| Đường dẫn | Cổng | Ghi chú |
|---|---|---|
| `/login` | Đăng nhập | Email bắt đầu bằng `hoa` hoặc `admin` vào cổng admin, email khác vào cổng nhân viên |
| `/user` | Nhân viên | Chọn loại dữ liệu, tải file, Kiểm định, Fix, Xuất bản đã sửa, xem chính sách |
| `/admin`, `/admin/run`, `/admin/public-kg`, `/admin/policy` | Bảo vệ dữ liệu | Dashboard, chi tiết người bị lộ, KG công khai, chính sách |
| `/paper` | Luồng bài báo | Màn Reagraph bên dưới |

Code ở `src/gateway/`; dữ liệu mẫu ở `src/gateway/data.ts` (chưa nối API). Thiết kế:
[`docs/GATEWAY_APP.md`](../docs/GATEWAY_APP.md). Báo cáo: [UI8](../reports/ui/phase_UI8.md).

```powershell
.\.venv\Scripts\python.exe web/build.py --sync     # khi có gói npm mới
.\.venv\Scripts\python.exe -m audit_demo --host 127.0.0.1 --port 8080
.\.venv\Scripts\python.exe web/build.py --dev      # sửa giao diện, mở http://127.0.0.1:5173/login
```


## Luồng bài báo (`/paper`)

Màn `/paper` dùng Reagraph để trình chiếu các ca FB15k-237 qua ba bước. Trong bộ chọn **Ca minh họa**, ca **Học vấn và sức khỏe** minh họa cách một địa điểm chung có thể nối hồ sơ công khai với nhóm thuộc tính nhạy cảm trên mã MASK.

1. **Chưa over-masking** hiện các cạnh quanh mã đã che ở corpus 00 và thuộc tính của 4 ứng viên minh họa.
2. **Over-masking** tô đỏ các cạnh thêm ở corpus được chọn. Vị trí mã đích, ứng viên và các láng giềng được giữ giữa hai bước.
3. **Chạy thuật toán** mở phần sáu chỉ số cấu trúc. Bấm **Phát** để xem phép tính theo láng giềng hoặc 15 vòng lan truyền PageRank. Có thể tạm dừng, kéo thanh bước hoặc đổi tốc độ. Mở **3 baseline đối chứng** để xem quy trình bốc toàn corpus, đồ thị các đường hai bước hoặc kiểm tra từng cạnh với Relation Path. Hai baseline ngẫu nhiên phát mẫu đã ghi với seed 4242.

Nút **So sánh 9 phương pháp** hiện điểm cuối của từng ứng viên trên hình và lựa chọn theo toàn corpus. Hai baseline ngẫu nhiên hiện mẫu bốc cùng kích thước tập chọn. Khi chạy web trên máy trình diễn, bấm **Hiện đáp án cục bộ** để xem mã ứng viên đúng và đối chiếu từng lựa chọn.

Tên công khai hoặc mã rút gọn của thực thể và nhãn tiếng Việt của quan hệ luôn hiện trên hình. Rê chuột lên nhãn để xem định danh đầy đủ hoặc đường dẫn quan hệ Freebase.

Từ thư mục gốc, build web và chạy máy chủ cục bộ. Thêm `--install` vào lệnh build nếu chưa cài các gói Node.

```powershell
.\.venv\Scripts\python.exe web/build.py --test
.\.venv\Scripts\python.exe -m audit_demo --host 127.0.0.1 --port 8080
```

Mở `http://127.0.0.1:8080/paper`. Ca minh họa dùng bản phát hành có kiểm tra SHA-256 và chỉ đọc dữ liệu ở `data/demo/`.
