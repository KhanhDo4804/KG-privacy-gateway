# Dữ liệu mô phỏng Minh Hòa v3.2

Minh Hòa mô phỏng 600 nhân viên và 60 dự án. Seed chính là 4242 và 7. Ba seed 11, 23, 101 kiểm tra độ nhạy. Biến thể 2.000 người ở seed 4242 có corpus `00`, `15`, `fix3`. Email mô phỏng dùng miền `example.test`. [Kế hoạch đã chốt](../company_rag/plan_v3_2.json).

## Bản hai khóa và các corpus

| Node | Vai trò |
| --- | --- |
| `ANO_` | Khóa `m_v` giữ bốn quan hệ nhạy cảm về bệnh, điều trị, khuyết tật và dải lương |
| Node tên | Khóa `c_v` giữ quan hệ thường, gồm quan hệ cộng tác |
| `PUB_` | Hồ sơ quan sát được trong KG công khai P(e) của thí nghiệm mở rộng |
| `IND_` | Mã người trong bộ FB15k-237 đối chiếu |

`00` là bản phát hành đúng nhãn. `05`, `10` và `15` tăng tỷ lệ người bị MOVE. `15_nested` tiếp nối từ `10`. Các corpus `fix1` đến `fix3` đặt chỉ tiêu số cạnh chuyển cho mỗi người được chọn. Một cặp cạnh hai chiều được giữ nguyên khi chuyển, nên có thể vượt chỉ tiêu một cạnh. Cổng báo số vi phạm, cờ schema, fact thường được giữ, sai số utility trung vị và số truy vấn không trả lời được. Hai truy vấn cần nối fact nhạy cảm với fact thường không trả lời được trên bản phát hành hai khóa.

## Tái lập và lưu trữ

Chạy từ thư mục gốc DATN. Lặp lại với các seed còn lại. Với bộ 2.000 người, thêm `--variant size_2000` và giữ seed 4242.

```powershell
.\.venv\Scripts\python.exe -m audit_storage start-local
.\.venv\Scripts\python.exe -m audit_storage migrate
.\.venv\Scripts\python.exe generate_data.py --profile v3 --seed 4242
.\.venv\Scripts\python.exe validate_data.py --profile v3 --seed 4242
.\.venv\Scripts\python.exe -m company_rag.two_key_storage import --seed 4242
.\.venv\Scripts\python.exe -m company_rag.two_key_storage verify --seed 4242
```

Manifest ghi SHA-256 của kế hoạch và từng tệp. Validator W1–W6 kiểm tra tái lập từng byte, bản hai khóa và các corpus MOVE. Neo4j gắn snapshot với biến thể, seed, corpus và hash. Ánh xạ định danh, `move_events`, bảng gộp P(e) và bằng chứng từng hồ sơ nằm trong vùng offline. `prepare-web` chỉ xuất bản chiếu đồ thị và số liệu tổng hợp cho giao diện. [Luồng kiểm toán](audit_workflow_v3.md) · [Kết quả Phase M](../reports/v3/phase_M.md).

## Biến thể v3.3 · xuất quan hệ tổ chức hai chiều

v3.3 giữ nguyên nguồn, KG công khai, MOVE, các corpus và cổng của v3.2, chỉ thêm chiều ngược cho sáu quan hệ tổ chức. Ví dụ `belongs_to_department` có thêm `department_has_member`, `works_on_project` có thêm `project_has_member`. Chiều xuôi và chiều ngược là hai đơn vị MOVE độc lập. Bộ dữ liệu là biến thể `inverse`, nằm ở `data/private/company_v3_3/` và chỉ có seed 4242 và 7. [Kế hoạch v3.3](../company_rag/plan_v3_3.json) · [Kết quả Phase N](../reports/v3/phase_N.md)

```powershell
.\.venv\Scripts\python.exe generate_data.py --profile v3 --variant inverse --seed 4242
.\.venv\Scripts\python.exe validate_data.py --profile v3 --variant inverse --seed 4242
.\.venv\Scripts\python.exe -m risk_engine twokey grid --seed 4242 --variant inverse --with-public-upper
.\.venv\Scripts\python.exe -m risk_engine twokey mitigate --seed 4242 --variant inverse
```

## Bản v3.1 lưu trữ theo Phase R

Minh Hòa là công ty hư cấu với 600 nhân viên và 60 dự án. [Kế hoạch v3.1](../company_rag/plan_v3_1.json) ghi lại thay đổi do người dùng yêu cầu sau Phase 0–6. Dữ liệu nguồn và KG công khai của seed 4242 và 7 giữ nguyên từng byte. Email mô phỏng dùng miền `example.test`.

## Sinh, kiểm tra và nạp dữ liệu

Chạy từ thư mục gốc DATN. Thực hiện các lệnh theo seed 4242 bên dưới và lặp lại với seed 7.

```powershell
.\.venv\Scripts\python.exe generate_data.py --profile v3.1 --seed 4242
.\.venv\Scripts\python.exe validate_data.py --profile v3.1 --seed 4242
.\.venv\Scripts\python.exe -m audit_storage start-local
.\.venv\Scripts\python.exe -m audit_storage migrate
.\.venv\Scripts\python.exe -m company_rag.v3_storage import --data data/superseded_full_mask/private/company_v3_1/4242
.\.venv\Scripts\python.exe -m company_rag.v3_storage verify --data data/superseded_full_mask/private/company_v3_1/4242
.\.venv\Scripts\python.exe -m risk_engine grid --seed 4242
.\.venv\Scripts\python.exe -m risk_engine rules --seed 4242 --level L3 --exposure mid --k 2
```

Manifest ghi SHA-256 của kế hoạch, địa danh và từng tệp. Validator tái sinh bộ dữ liệu để đối chiếu từng byte. `generate_data.py --out` chỉ định thư mục khác nếu muốn giữ thêm phiên bản.

## Bản phát hành và KG công khai

| Mức | Fact thường cộng dồn vào bản phát hành |
| --- | --- |
| L0 | Chỉ có fact nhạy cảm và cạnh phân cấp |
| L1 | Phòng ban, chi nhánh, cấp bậc, nhóm tuổi |
| L2 | Nhóm, chức danh, dự án, kỹ năng, năm vào làm, quản lý |
| L3 | Quê quán, nơi sinh, trường. Đây là mức demo mặc định |

Mỗi nhân viên có đúng một khóa ẩn danh `ANO_` trong mọi bản phát hành. Hai đầu mút của `reports_to` đều dùng `ANO_`. Các corpus mô phỏng `L2_plus_hometown` và `L2_plus_born_in` thêm một quan hệ ngoài phạm vi L2 và ghi tại `evaluation/label_errors.json`.

KG công khai P(e) gồm hồ sơ `PUB_` của nhân viên và người ngoài, với e từ `none` đến `high`. Bản phát hành và KG công khai nối qua ID thực thể chuẩn. Trong FB15k-237, `IND_` là mã người của bài báo. Dữ liệu Minh Hòa dùng tiền tố riêng `ANO_` cho khóa ẩn danh, nên hai dataset không dùng chung tiền tố.

Neo4j lưu riêng snapshot release và public theo seed, hash manifest và mức tương ứng. PostgreSQL `datn_v3` giữ nguồn, policy và dữ liệu đánh giá riêng. Vault giữ ánh xạ khóa ẩn danh tới hồ sơ. Web đọc bản chiếu và cache của lưới, với số liệu xác nhận được tổng hợp offline.

## Kiểm tra luật và đọc lưới

L0 không có đường tới danh tính công khai với k ≤ 4. Ở k mặc định bằng 2, đường vi phạm mở đầu bằng fact thường của mức L hoặc quan hệ được ghi trong corpus lỗi. Với k lớn hơn, luật strict vẫn tính đường vô hướng qua các node trung gian. Nếu đường bắt đầu bằng fact nhạy cảm, lệnh `rules` báo số hồ sơ riêng trong kết quả offline.

Lưới gồm 72 ô mỗi seed. Tỷ lệ ρ của từng phương pháp và số vi phạm strict/informative có thể thay đổi khác nhau khi tăng L và e. [Báo cáo Phase R](../reports/v3/phase_R.md) · [Luồng kiểm toán](audit_workflow_v3.md).

Tập ẩn danh dùng sáu chuẩn danh gồm quê quán, tỉnh nơi sinh, chi nhánh hoặc thành phố làm việc, nhóm tuổi, trường và năm vào làm. Hồ sơ công khai phải có ít nhất ba chuẩn danh, và mọi giá trị công khai trong bộ này phải khớp dữ liệu phát hành. Địa danh quy về ID chuẩn, có xét phân cấp xã → tỉnh và chi nhánh → thành phố. `qi_match` trả lời khi tập ẩn danh có đúng một hồ sơ.

Lệnh `python -m risk_engine sources` phân rã nguồn ở k = 2 sau khi đã sinh lưới.
Kết quả xuất bản chứa số hồ sơ theo nguồn, đóng góp điểm và bảng so sánh
can thiệp. Đường vi phạm chi tiết được lưu riêng dưới
`data/superseded_full_mask/private/risk_v3_1/sources/`. Khi đếm, mỗi hồ sơ được tính một lần cho
từng nguồn mà đường vi phạm của hồ sơ đi qua. Mẫu số của tỷ lệ nguồn là tổng
số hồ sơ của ô. R8 dùng bậc tối đa 2 để gọi một anchor là hiếm khi policy
chưa khai báo ngưỡng. Cổng phát hành tiếp tục dùng tiêu chí trong policy.

Ngày hiệu lực, tên và mã cấp tỉnh được đối chiếu với hai văn bản chính thức.
Các xã, phường trong bộ sinh là hư cấu. [Nghị quyết 202/2025/QH15](https://xaydungchinhsach.chinhphu.vn/toan-van-nghi-quyet-so-202-2025-qh15-ve-sap-xep-don-vi-hanh-chinh-cap-tinh-119250612174148722.htm), [Quyết định 19/2025/QĐ-TTg](https://congbao.chinhphu.vn/van-ban/quyet-dinh-so-19-2025-qd-ttg-45430/57438.htm).

Tỷ trọng họ trong kế hoạch là giả định có tham khảo nghiên cứu về họ người Việt.
[Nguyen, Toward an Onomastic Account of Vietnamese Surnames](https://www.mdpi.com/2313-5778/8/1/16).

