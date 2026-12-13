# Mạch v3 — Báo cáo Phase 2

Ngày 03/12/2026. Lưới offline chạy đủ 84 ô cho mỗi seed. Mỗi ô có 600 subject,
11 phương pháp, phân bố tập ẩn danh, số vi phạm, số đo xác nhận và utility.
Xem [seed 4242](grid_4242.json) và [seed 7](grid_7.json).

## Kết quả H1

Bảng ghi số dự đoán đúng của Resource Allocation trong 600 subject theo thứ
tự x = 0, 5, 10, 15, 30, 50, 100. Các phương pháp còn lại có số liệu riêng trong lưới.

| Phơi bày | Seed 4242 | Seed 7 |
| --- | --- | --- |
| `none` | 0, 0, 0, 0, 0, 0, 0 | 0, 0, 0, 0, 0, 0, 0 |
| `low` | 0, 0, 0, 0, 1, 2, 42 | 0, 0, 0, 1, 4, 6, 43 |
| `mid` | 0, 0, 2, 7, 17, 13, 169 | 0, 0, 1, 2, 10, 16, 161 |
| `high` | 0, 0, 3, 10, 33, 27, 222 | 0, 0, 6, 9, 27, 35, 214 |

H1 chỉ được ủng hộ một phần. Tại x = 100 và `none`, tập ứng viên rỗng nên
mọi phương pháp đều có ρ = 0. Với dữ liệu công khai, Resource Allocation có
điểm xác nhận cao nhất ở x = 100 cho cả hai seed. Seed 4242 có các đoạn giảm
ở `mid` và `high`. `khop_path` cũng có các đoạn giảm trước x = 100. Giả thuyết
tăng đơn điệu trên lưới bị bác bỏ.

## Phương pháp và giới hạn

- `qi_match` dùng ID trùng hoặc quan hệ tổ tiên trực tiếp theo phân cấp và
  loại mâu thuẫn đơn trị. Điểm là tổng nghịch đảo độ phủ của anchor khớp.
  Phương pháp chỉ trả lời khi tập ẩn danh có đúng một ứng viên.
- `khop_path` cộng trọng số của các đường đơn theo dãy node. Hai quan hệ
  trùng cặp node dùng chung một bước trong đồ thị vô hướng. Hub chỉ bị loại
  ở vị trí trung gian. MRR lấy rank trung bình khi hòa điểm và bằng 0 khi
  không có ứng viên đúng điểm dương. Hai control ngẫu nhiên trả một dự đoán.
- Số đo đồng nhất tính theo cặp ứng viên và loại thuộc tính. Phần xác nhận
  đối chiếu giá trị suy ra với đáp án offline. Bản cache công khai chỉ ghi
  bảng xếp hạng và kết quả tổng hợp, tách khỏi vùng đánh giá theo từng subject.
- Utility đo fact chính xác theo khóa nguồn trong vùng offline. Các truy vấn
  nghiệp vụ trên bản phát hành dùng khóa đang nhìn thấy, kể cả khi fact của
  cùng một người ở hai phía. Ô có số đếm gốc bằng 0 báo sai số tuyệt đối.
- Cache của công ty giả lập nằm ở `data/public/company_v3/` để phạm vi kiểm tra bản
  xuất FB15k tiếp tục giới hạn vào dữ liệu của bài báo. Cache gắn hash manifest,
  mức x, e và k. `systematic_project` có cache riêng ngoài lưới 84 ô.

## Kiểm tra lại

```powershell
.\.venv\Scripts\python.exe -m risk_engine grid --seed 4242
.\.venv\Scripts\python.exe -m risk_engine grid --seed 7
.\.venv\Scripts\python.exe -m risk_engine rules --seed 4242 --x 15 --exposure mid --k 2
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\python.exe web/build.py --test
```

Python có 76 bài đạt và 1 bài bỏ qua vì thiếu gói ca minh họa FB15k, với kiểm
tra storage bật. Frontend có 25 bài đạt và build thành công. Lệnh kiểm tra
luật minh họa tìm được 535 vi phạm strict và 432 vi phạm informative.
Đường và lý do theo từng subject nằm trong `data/private/risk_v3/rules/`.
