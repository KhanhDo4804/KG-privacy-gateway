# Bộ dữ liệu công ty mở rộng — profile expanded v2

> Tài liệu lịch sử của profile `expanded` v2 và các lệnh ở mốc `726c1cd`.
> Phase 1 lưu bản CSV vào `data/archive/company_rag_v2_20261203/` và chuyển sang
> [dữ liệu v3](company_v3.md).

Bộ cũ chạy ở `data/company_rag/` với seed **4242**, gồm nhân viên, dự án,
lịch trực, hồ sơ HR và tài liệu tiếng Việt hoàn toàn **hư cấu**. Miền email là
`example.test`. Không sử dụng dữ liệu doanh nghiệp thật hoặc gọi LLM khi sinh.

## Vì sao thay bộ minh họa nhỏ?

Profile cũ có 14 ca nối danh tính, phần lớn chứa ca trực chỉ một người. Vì vậy
ngay cả Random 2-hop cũng nối đúng 11/14. Các tỷ lệ đó chủ yếu phản ánh việc
các ví dụ có cầu nối rất rõ, chưa đánh giá được tình huống nhiều ứng viên.

Profile v2 dùng kế hoạch `company_rag/expanded_plan.json` ở mốc `726c1cd`.
Nguồn được sinh trước rồi mới lấy mẫu hồ sơ và render tài liệu. Generator không
import bộ chấm điểm, không nhận mục tiêu accuracy và không tìm seed có điểm đẹp.
Giữ nguyên công thức chín phương pháp. Các trường hợp sau được bổ sung:

- Nhân viên tham gia nhiều dự án, dự án có quy mô khác nhau và nhóm nhân sự trùng nhau.
- Ca có nhiều nhân viên, có cả đồng phụ trách và nhiều người cùng chức danh.
- Bản nháp chỉ giữ dự án, chỉ giữ ca, giữ vài chi tiết công việc, hoặc không còn
  manh mối công việc. Mỗi chi tiết được lấy từ đúng bản ghi nguồn của nhân vật.
- Có ca MOVE thực sự thay head, giữ nguyên anchor và giữ quan hệ phụ trách gốc.
- Các tài liệu được kiểm định độc lập; không lấy bằng chứng từ bản nháp khác.

24 bản nháp cũ, gồm M017, là **ca minh họa riêng**. Chúng không đóng góp vào
coverage, precision hay tỷ lệ nối đúng của bộ đánh giá chính.

## Số lượng thực tế, seed 4242

| Nội dung | Số lượng |
|---|---:|
| Phòng ban / nhân viên / dự án | 12 / 600 / 60 |
| Lượt tham gia dự án | 1.800 |
| Ca trực / lượt phân công | 360 / 2.400 |
| Bảng lương, 3 tháng | 1.800 |
| Yêu cầu HR | 600 |
| Tài liệu đã duyệt / chunk đã duyệt | 120 / 322 |
| Bản nháp mới dùng đánh giá chính | 360 |
| Bản nháp minh họa riêng | 24 |
| Ca nối danh tính mới / nhãn tham chiếu | 260 / 14 |
| MOVE mới / MOVE tham chiếu | 30 / 4 |
| Câu hỏi QA đã sinh | 240 |

260 ca mới liên quan đến **113 nhân viên**, có người xuất hiện trong nhiều
hồ sơ. Đơn vị chấm là cặp tài liệu–mã che; không coi các ca hoàn toàn độc lập.
Hai nhóm không thể so sánh chỉ bằng phần trăm nối đúng vì phân bố bằng chứng khác nhau.

| Nhóm bản nháp mới | Số lượng |
|---|---:|
| Nội dung dùng chung | 60 |
| Lộ trực tiếp | 40 |
| Chỉ giữ dự án chung | 70 |
| Chỉ giữ ca chung | 60 |
| Nhiều chi tiết công việc | 50 |
| Không còn manh mối công việc | 30 |
| MOVE | 30 |
| Cầu nối hợp lệ, không MOVE | 20 |

Các dự án P049–P060 được dành cho việc lấy mẫu ca kiểm thử cuối; ca phát triển
không lấy hồ sơ từ các dự án này. Không phải mọi dự án giữ lại đều nhất thiết
có hồ sơ sức khỏe được lấy mẫu ở một seed cụ thể. Người có thể tham gia nhiều
dự án; đây không phải phép chia bảo đảm khác nhân viên giữa hai tập.

## Sinh, kiểm tra và chạy

Chạy từ thư mục gốc DATN:

```powershell
.\.venv\Scripts\python.exe generate_data.py --seed 4242 --profile expanded --out data/company_rag
.\.venv\Scripts\python.exe validate_data.py --data data/company_rag
.\.venv\Scripts\python.exe -m company_rag.storage import --data data/company_rag
.\.venv\Scripts\python.exe -m company_rag.storage score --data data/company_rag
.\.venv\Scripts\python.exe -m company_rag.storage verify-permissions
.\.venv\Scripts\python.exe web/build.py --test
.\.venv\Scripts\python.exe -m audit_demo --host 127.0.0.1 --port 8080
```

`expanded` là mặc định. Dùng `--profile demo` cùng một `--out` khác để tái hiện
bộ nhỏ phục vụ kiểm tra hồi quy. Cùng seed/profile/code tạo cùng byte. Các tệp
CSV dùng UTF-8, ngày ISO, tiền nguyên VND; manifest lưu kế hoạch, số lượng và hash.

Trên web `http://127.0.0.1:8080/#/company`, bộ mới được chọn mặc định. Chọn
**Ca minh họa cũ** để xem M017; chọn **Tập kiểm thử cuối** trong báo cáo offline
để xem số đo riêng. Điểm số và đáp án không tham gia quá trình sinh dữ liệu.

Nạp trực tiếp bằng psql: đứng tại thư mục CSV rồi chạy `../../import.sql`:

```powershell
cd data/company_rag
& 'C:\Program Files\PostgreSQL\17\bin\psql.exe' -h 127.0.0.1 -p 55432 -U datn_admin -d datn_demo -W -f ../../import.sql
```

Script psql thay đúng các bảng của bộ này trong một transaction. Sau đó đứng
lại ở gốc DATN và chạy `company_rag.storage score` để tạo findings và cache.
CSV `knowledge_audit_findings.csv` trống ở đầu ra generator, sau chấm SQL có kết quả.

## Kết quả và cách đọc

Seed 4242, chỉ tính 260 ca nối danh tính mới:

| Phương pháp | Nối đúng | Có trả lời | Tỷ lệ nối đúng |
|---|---:|---:|---:|
| Common Neighbors | 4 | 4 | 1,54% |
| Jaccard | 9 | 189 | 3,46% |
| Adamic–Adar | 4 | 4 | 1,54% |
| Resource Allocation | 4 | 4 | 1,54% |
| Weighted Anchor | 4 | 4 | 1,54% |
| Personalized PageRank | 23 | 230 | 8,85% |
| Random Global | 0 | 260 | 0% |
| Random 2-hop | 12 | 230 | 4,62% |
| Relation-path Matching | 4 | 4 | 1,54% |

RA đúng 4/4 lần trả lời, nhưng coverage chỉ 4/260. Precision 100% trong trường
hợp này không có nghĩa giải được toàn bộ tập. Các ca mơ hồ được giữ là abstain.
Không tìm thấy liên kết cũng không chứng minh tài liệu an toàn.

Trong 260 ca: 30 không có ứng viên qua hàng xóm chung; 9 có 2–5 ứng viên, 107
có 6–20, và 114 có trên 20. Có thêm nhiều người cùng ngữ cảnh là nguyên nhân
bài toán khó hơn. Điểm thấp không tự chứng minh bộ dữ liệu giống doanh nghiệp thật.

Seed 7 được chạy thêm, không thay seed mặc định hay chọn kết quả tốt nhất.
Đó vẫn là kiểm tra độ nhạy trong một mô hình giả lập, không phải xác nhận ngoài đời.
Báo cáo máy đọc: `reports/company_rag_inspection.json` và
`reports/company_rag_expanded_study.json`.

## Ranh giới truy cập và giới hạn

- `datn_chatbot`: danh bạ và chunk của phiên bản approved/all_staff; không được
  đọc staging, HR, nhãn evaluation hoặc findings.
- `datn_inspector`: danh bạ, staging và bản chiếu phát hành; không đọc hồ sơ HR
  hoặc đáp án. Chỉ bộ chấm offline mới đối chiếu ground truth sau dự đoán.
- Cache trên web gắn với digest của đầu vào được phép đọc. Thay dữ liệu mà chưa
  chấm lại sẽ không được phục vụ bằng điểm cũ.
- Bộ trích xuất chỉ nhận các mẫu tiếng Việt có kiểm soát được mô tả trong code;
  chưa phải NER hoặc bộ kiểm định cho văn bản bất kỳ.
- 240 QA là nhãn câu hỏi, chưa có kết quả trả lời chatbot. Chưa tạo embedding,
  chạy tác nhân LLM, hay đo tác dụng của kiểm định trên chatbot thật.

Bộ nhỏ và báo cáo cũ nằm tại `data/archive/company_rag_demo_v1_20261112/`
trong bản sao `..\DATN_backup_20261203\data.zip`.
Tài liệu profile nhỏ: [company_rag.md](company_rag.md).
