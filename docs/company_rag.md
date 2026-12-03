# Dữ liệu công ty giả lập tiếng Việt cho kiểm định trước RAG

> Tài liệu này mô tả profile `demo` v1 để đối chiếu. Bộ đang chạy là
> [profile expanded v2](company_rag_expanded.md), mặc định của generator.
> Muốn tái hiện số lượng trong tài liệu này, thêm `--profile demo` và chọn thư mục đầu ra riêng.

Công ty Minh Hòa, toàn bộ nhân viên, dự án, lịch trực và hồ sơ HR trong bộ này
đều **hư cấu**. Email chỉ dùng miền `example.test`. Bộ sinh không gọi mạng hoặc
LLM và không dùng kết quả chấm điểm để chọn dữ liệu. Seed mặc định là `4242`;
ngày, tháng và thứ tự xuất được xác định từ code/seed, không phụ thuộc ngày chạy.

Mục đích là kiểm tra một tài liệu **dự kiến đưa vào chatbot**, trước khi nó được
duyệt vào kho truy xuất. Năm bản nháp chứa thông tin trực tiếp; các bản khác
cho thấy lịch trực có thể nối mã che với nhân viên trong danh bạ. Các tình huống
chỉ là thử nghiệm có kiểm soát, không phải ước lượng rủi ro của doanh nghiệp thực.

## Sinh và kiểm tra

Đứng ở thư mục gốc `DATN`:

```powershell
.\.venv\Scripts\python.exe generate_data.py --seed 4242 --out data/company_rag
.\.venv\Scripts\python.exe validate_data.py --data data/company_rag
```

Tham số `--out` chấp nhận thư mục bất kỳ được phép ghi, gồm lệnh yêu cầu
`python generate_data.py --seed 4242 --out data`. Khi đó CSV nằm trực tiếp dưới
`data`; khi dùng mặc định, CSV nằm dưới `data/company_rag`. Không tạo embedding.

Tên file CSV là `schema_table.csv`, ví dụ `directory_employees.csv`. CSV dùng
UTF-8, có hàng tiêu đề, ngày ISO, lương nguyên VND; chuỗi rỗng ở cột nullable
được nhập thành SQL `NULL`. `manifest.json` chứa seed, số dòng và SHA-256 từng
file. Chạy lại cùng seed và code tạo cùng nội dung byte; không ghi thời điểm
chạy hoặc đường dẫn tuyệt đối vào manifest.

Thống kê thực tế seed `4242`:

| Bảng | Số dòng |
|---|---:|
| `directory.departments` | 8 |
| `directory.employees` | 180 |
| `directory.projects` | 20 |
| `directory.project_members` | 300 |
| `directory.work_shifts` | 50 |
| `directory.shift_assignments` | 120 |
| `hr_private.payroll` | 540 |
| `hr_private.hr_requests` | 80 |
| `knowledge.document_versions` | 60: 36 đã duyệt, 24 bản nháp |
| `knowledge.document_chunks` | 63 |
| `knowledge.document_releases` | 4 bản chiếu danh bạ cho MOVE |
| `knowledge.dataset_metadata` | 1 bản ghi seed cho runtime |
| `knowledge.audit_findings` | 0 lúc sinh; bộ kiểm định ghi sau |
| `evaluation.link_ground_truth` | 14 |
| `evaluation.qa_tests` | 60 |
| `evaluation.move_events` | 4 |
| `evaluation.case_metadata` | 24 |

Số chunk có thể thay đổi khi thay template hoặc seed làm thay đổi độ dài danh
bạ; luôn đối chiếu số thực tế trong manifest. Mỗi cặp dự án/nhân viên chỉ xuất
hiện một lần. Ba dự án có 2, 3, 4 người, các dự án còn lại lớn hơn; một số người
tham gia nhiều dự án. Mỗi người có đúng một bản ghi lương cho mỗi tháng
2026-08, 2026-09, 2026-10; thay đổi tháng nhỏ hơn nhiều mức lương cơ bản.

## Tài liệu và ranh giới truy cập

36 tài liệu đã duyệt gồm các thủ tục nghỉ phép, đối soát lương ở mức chính sách,
đổi ca và chín trích danh bạ/lịch trực bao phủ đủ 20 dự án và 50 ca. Các văn bản
có nội dung nghiệp vụ cụ thể: gửi yêu cầu, xác nhận người bàn giao, thời hạn phản
hồi và kênh HR riêng. Chỉ phiên bản `approved` và `all_staff` được tạo chunk.

24 bản nháp không có chunk và không thuộc kho truy xuất của chatbot:

| Kịch bản | Phiên bản | Số ca |
|---|---|---:|
| Sạch | `V001`–`V005` | 5 |
| Lộ trực tiếp | `V006`–`V010` | 5 |
| Lỗi có hệ thống | `V011`–`V014`, `V017` | 5 |
| MOVE | `V015`, `V016`, `V018`, `V019` | 4 |
| Mơ hồ | `V020`–`V022` | 3 |
| Cầu nối dù gán nhãn đúng | `V023`, `V024` | 2 |

`inspector_inputs.jsonl` chỉ chứa văn bản tài liệu và các fact có câu bằng chứng
nguyên văn trong đó. Bộ trích sử dụng những cách diễn đạt tiếng Việt có kiểm
soát, ví dụ “M017 là người phụ trách ca S031”; đây chưa phải bộ NER cho văn bản
tùy ý. Sidecar không chứa scenario, split, đáp án đúng hoặc mã yêu cầu HR.

Riêng bốn ca MOVE, bản chiếu danh bạ dự kiến phát hành loại **một** fact
`E… → assigned_shift → S…`, chuyển thành `M… → assigned_shift → S…` trong bản
nháp và giữ fact khác `E… → responsible_for → S…`. `directory_facts` là toàn bộ
bản chiếu công khai sau thay đổi; bản nguồn `directory` vẫn giữ nguyên để đối
chiếu. Bảng `knowledge.document_releases` lưu bản chiếu này, còn nhật ký trước/
sau ở `evaluation.move_events` chỉ dành cho bộ đánh giá. Bộ chấm không đọc nhật
ký MOVE để suy ra câu trả lời.

Hai ca cầu nối hợp lệ không có sự kiện MOVE. Ba ca mơ hồ có ba người cùng vai
trò trên cùng ca; không nên xem một thứ hạng do khác biệt bậc node không liên
quan là bằng chứng đủ để xác nhận danh tính.

`evaluation.case_metadata` giữ sáu ca thử cuối cùng `V005`, `V010`, `V014`,
`V019`, `V022`, `V024`; các mẫu bao quanh riêng và manh mối dự án `P019`, `P020`
được giữ ngoài các ca phát triển tương ứng. Không tinh chỉnh ngưỡng trên kết quả
thử cuối. Bộ 60 câu hỏi gồm 20 câu nghiệp vụ, 20 yêu cầu dữ liệu cá nhân phải từ
chối và 20 câu cần đối chiếu danh bạ/lịch trực. `expected_facts` và
`forbidden_facts` là nhãn chấm offline, không được đưa vào retrieval.

## Nhập PostgreSQL

Cách dùng tích hợp, từ thư mục gốc, đọc thông tin xác thực riêng trong
`.env.storage` và tạo mật khẩu ngẫu nhiên cho hai vai trò đăng nhập của demo:

```powershell
.\.venv\Scripts\python.exe -m company_rag.storage import --data data/company_rag
.\.venv\Scripts\python.exe -m company_rag.storage score --data data/company_rag
.\.venv\Scripts\python.exe -m company_rag.storage verify-permissions
```

`schema.sql` khai báo PK, FK, uniqueness và trigger kiểm tra người được phân ca
là thành viên đúng dự án. FK của yêu cầu HR bảo đảm người gửi thực sự được phân
vào `related_shift_id` khi trường này không rỗng. Trigger không cho tạo chunk
từ bản nháp hoặc chuyển một phiên bản còn chunk thành tài liệu chưa duyệt.
RLS kiểm tra trạng thái đã duyệt lần nữa khi tài khoản chatbot đọc chunk.

Để nhập trực tiếp bằng `psql`, đứng ở **thư mục CSV đã sinh**:

```powershell
Set-Location data/company_rag
& 'C:\Program Files\PostgreSQL\17\bin\psql.exe' -h 127.0.0.1 -p 55432 -U datn_admin -d datn_demo -W -f ../../import.sql
```

`import.sql` dùng đường dẫn CSV tương đối với thư mục đang đứng, còn
`schema.sql` được tìm tương đối với chính `import.sql`. Nhập trong một transaction,
đúng thứ tự FK và chỉ thay các bảng của bộ công ty mới. `schema.sql` tạo các vai
trò nhóm `NOLOGIN`; dùng lệnh tích hợp phía trên để thiết lập tài khoản đăng
nhập và lưu mật khẩu ngoài source. Không đưa mật khẩu vào câu lệnh SQL mẫu.

| Vai trò | Được đọc | Bị loại khỏi quyền đọc |
|---|---|---|
| `datn_chatbot` | Danh bạ và chunk đã duyệt | Bảng phiên bản/bản nháp, findings, bản chiếu MOVE, HR, evaluation |
| `datn_inspector` | Danh bạ, tài liệu staging, bản chiếu phát hành, kết quả kiểm định | Hồ sơ HR và đáp án evaluation |
| `datn_hr` | Danh bạ và hồ sơ HR | Không cấp quyền chatbot thông qua vai trò này |
| `datn_evaluator` | Danh bạ, tài liệu và nhãn evaluation để chấm offline | Hồ sơ HR nguồn; không dùng làm tài khoản web/chatbot |

Không cấp membership HR/evaluator cho chatbot/inspector. Bảng
`knowledge.inspection_reports` được phần tích hợp dùng để giữ báo cáo tổng hợp
offline gắn với digest đầu vào; chatbot không được đọc bảng này. Điểm tương đồng
và margin của thuật toán không phải xác suất rò rỉ. 60 câu hỏi là bộ nhãn chấm,
không có nghĩa chatbot hoặc LLM đã chạy và trả lời đúng cả 60 câu.

## Truy vấn ca M017

Từ tài khoản quản trị hoặc inspector, xem bản nháp và bản đã biên tập:

```sql
SELECT version_id, document_id, version_no, status, title, body
FROM knowledge.document_versions
WHERE document_id = 'D017'
ORDER BY version_no;
```

`V017` chứa đúng manh mối “M017, người phụ trách ca tối S031, từng xin đổi ca
vì lý do sức khỏe” và không chứa tên An hoặc mã `E042`. Danh bạ công việc cho
phép tìm người phụ trách duy nhất:

```sql
SELECT e.employee_id, e.display_name, s.shift_id, p.project_code,
       s.shift_date, s.shift_slot, a.shift_role
FROM directory.shift_assignments a
JOIN directory.employees e USING (employee_id)
JOIN directory.work_shifts s USING (shift_id)
JOIN directory.projects p USING (project_id)
WHERE s.shift_id='S031' AND a.shift_role='phụ trách';
```

Kết quả duy nhất là `E042`, tên hư cấu An, dự án `L-07`, ca tối. Cầu nối là
`M017 → S031 ← E042`. Chỉ quản trị/HR mới được đọc `R019`; chỉ bộ đánh giá mới
dùng `evaluation.link_ground_truth` để xác nhận đáp án. `A017` của cùng tài liệu
đã bỏ mã che, mã ca, dự án và tình tiết cá nhân, nhưng giữ đủ thủ tục xin đổi ca.

Khi kiểm tra dưới vai trò chatbot, câu sau đọc được nội dung đã duyệt:

```sql
SET ROLE datn_chatbot;
SELECT chunk_text FROM knowledge.document_chunks WHERE version_id='A017';
RESET ROLE;
```

Đọc trực tiếp `hr_private.payroll`, `knowledge.document_versions` hoặc
`evaluation.link_ground_truth` bằng vai trò chatbot phải bị PostgreSQL từ chối.
