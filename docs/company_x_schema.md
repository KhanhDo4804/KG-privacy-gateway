# Schema Công ty X phiên bản 1

Trạng thái: đã chốt thiết kế ngày 03/11/2026. Ngày 04/11/2026 triển khai bộ sinh
và kiểm tra 11 bảng nguồn có cấu trúc. Đã có phép chiếu graph two-key và bản xuất
corpus `00`, đủ 6 corpus Công ty X và kết quả chín phương pháp offline.
Đã có lưu trữ Neo4j/PostgreSQL, vault mã hóa và audit log; xem
[storage.md](storage.md). Chưa tạo văn bản hoặc kết quả LLM agent.

Mục đích: tạo doanh nghiệp giả lập tiếng Việt để trình diễn Audit, Explorer,
Mitigation và Gateway. Nhóm đánh giá chính là 200 nhân viên. Giá trị hợp đồng là
bí mật kinh doanh, được bảo vệ trên khóa hợp đồng và đánh giá riêng. Đây là dữ
liệu tự sinh cho phần ứng dụng, không phải dữ liệu hoặc thí nghiệm của paper.

Cấu hình cố định để viết bộ sinh nằm tại
[`../company_x/schema_config.json`](../company_x/schema_config.json).
Các thay đổi về quan hệ nhạy cảm, quy mô hoặc phép chiếu đồ thị phải tăng phiên
bản và sinh lại corpus cùng cache tương ứng.

## 1. Quy mô và phạm vi

| Thành phần | Số lượng | Quy tắc |
|---|---:|---|
| Chi nhánh | 3 | Hà Nội, Đà Nẵng, TP. Hồ Chí Minh |
| Phòng ban | 10 | Mỗi phòng ban thuộc một chi nhánh |
| Nhân viên | 200 | Mỗi người thuộc một phòng ban; chi nhánh suy ra từ phòng ban |
| Dự án | 30 | 6 dự án nhỏ có 2–4 thành viên; 24 dự án còn lại có 5–20 thành viên |
| Khách hàng | 100 | Tổ chức giả lập, không phải 100 cá nhân |
| Người liên hệ khách hàng | 100 | Một người liên hệ chính trên mỗi khách hàng trong v1 |
| Hợp đồng | 100 | Một hợp đồng trên mỗi khách hàng trong v1 |
| Bản ghi lương | 200 | Mỗi nhân viên một mức lương tháng tại thời điểm chốt |
| Bản ghi sức khỏe | 40 | 40 nhân viên khác nhau; tối đa một bản ghi mỗi người |
| Bản ghi kỷ luật | 20 | 20 nhân viên khác nhau; có thể trùng nhóm sức khỏe |
| Văn bản | 300 | 180 ticket, 90 email, 30 biên bản họp |

Seed là `4242`, locale `vi_VN`, ngày chốt dữ liệu `2026-10-01`. Không dùng ngày
hiện tại trong bộ sinh. V1 không có lịch sử thay đổi nhân sự/lương và không mô
phỏng toàn bộ nghiệp vụ HR hay CRM.

## 2. Các bảng dữ liệu nguồn

Đây là dữ liệu nguyên bản của doanh nghiệp giả lập, chỉ lưu trong vùng private.
Kiểu dưới đây là kiểu logic tương thích PostgreSQL; chưa phải migration SQL.
`PK` là khóa chính, `FK` là khóa tham chiếu, `?` là trường được phép rỗng.
ID nguồn dùng UUID; văn bản dùng UTF-8. Tên người không được dùng làm khóa.

| Bảng | Trường và kiểu dữ liệu |
|---|---|
| `branches` | `branch_id uuid PK`, `name text`, `city text` |
| `departments` | `department_id uuid PK`, `branch_id uuid FK`, `name text` |
| `employees` | `employee_id uuid PK`, `full_name text`, `email text UNIQUE`, `phone text UNIQUE`, `address text`, `department_id uuid FK`, `manager_id uuid FK employees ?`, `job_title text` |
| `customers` | `customer_id uuid PK`, `organization_name text`, `industry text` |
| `customer_contacts` | `contact_id uuid PK`, `customer_id uuid FK UNIQUE`, `full_name text`, `email text UNIQUE`, `phone text UNIQUE` |
| `contracts` | `contract_id uuid PK`, `customer_id uuid FK UNIQUE`, `account_manager_id uuid FK employees`, `contract_type text`, `start_date date`, `end_date date`, `value_vnd bigint` |
| `projects` | `project_id uuid PK`, `name text`, `department_id uuid FK`, `contract_id uuid FK`, `lead_employee_id uuid FK employees` |
| `project_memberships` | `project_id uuid FK`, `employee_id uuid FK`; PK là cặp hai trường |
| `employee_compensation` | `employee_id uuid PK FK`, `monthly_salary_vnd bigint` |
| `employee_health` | `employee_id uuid PK FK`, `condition_category text` |
| `employee_discipline` | `employee_id uuid PK FK`, `action_category text` |
| `documents` | `document_id uuid PK`, `kind text`, `author_employee_id uuid FK`, `title text`, `body text`, `created_at timestamptz` |
| `document_contexts` | `document_id uuid FK`, `entity_type text`, `source_entity_id uuid`; PK là cả ba trường |
| `document_annotations` | `annotation_id uuid PK`, `document_id uuid FK`, `field text`, `start integer`, `end integer`, `label_kind text`, `label text`, `source_table text`, `source_id uuid`, `source_field text`, `surface_text text` |

Ràng buộc bộ sinh phải kiểm tra:

- Mọi FK tồn tại. `document_contexts` và tham chiếu đa bảng trong annotations
  phải được kiểm tra bằng registry loại thực thể/bảng, không chỉ kiểm tra UUID.
- Cây quản lý có một gốc, không có chu trình hoặc người tự quản lý mình. Chọn
  10 nhân viên làm quản lý; mỗi quản lý có ít nhất 3 cấp dưới trực tiếp.
- Mỗi nhân viên tham gia 1–3 dự án. Trưởng dự án phải có mặt trong membership
  của chính dự án đó. Các giới hạn số thành viên phải cùng được thỏa mãn.
- Lương và giá trị hợp đồng là số nguyên VND dương, không dùng float. Lương nằm
  trong 8–100 triệu/tháng, bước 1 triệu. Hợp đồng nằm trong 50 triệu–5 tỷ,
  bước 10 triệu. Các giá trị được phép lặp, không sinh duy nhất cho từng người.
- `start_date <= end_date`; không đưa thông tin nhận dạng vào ID, tên file hoặc
  các trường nhãn. Các mốc thời gian được sinh theo ngày chốt đã cố định.
- `kind` chỉ nhận `ticket`, `email`, `meeting_minutes`. Nội dung, tiêu đề và
  metadata nguồn đều là dữ liệu private, kể cả khi chỉ một phần có nhãn PII.

`employee_health` dùng các nhóm giả lập: `respiratory`, `musculoskeletal`,
`digestive`, `mental_health`. `employee_discipline` dùng `written_warning`,
`temporary_suspension`. Nhãn tiếng Việt chỉ là cách hiển thị các mã này.
Không suy diễn quan hệ giữa bệnh, kỷ luật và đặc điểm nhân khẩu học.

## 3. Quan hệ nhạy cảm đã chốt

| Predicate trong graph | Nguồn | Subject được bảo vệ | Endpoint dùng khóa masked |
|---|---|---|---|
| `monthly_salary` | `employee_compensation.monthly_salary_vnd` | Nhân viên | Head |
| `health_condition` | `employee_health.condition_category` | Nhân viên | Head |
| `disciplinary_action` | `employee_discipline.action_category` | Nhân viên | Head |
| `contract_value` | `contracts.value_vnd` | Hợp đồng | Head |

V1 có đúng **4 predicate nhạy cảm**, cố định trước khi sinh dữ liệu và chạy
tấn công. Đây là chính sách của kịch bản giả lập, không phải bộ phân loại pháp lý.
Thêm thuộc tính nhạy cảm mới là thay đổi schema, không tự suy đoán theo giá trị.

Tên, email, số điện thoại, địa chỉ của nhân viên/người liên hệ là PII trực tiếp:
chúng ở nguồn và vault, không trở thành fact hoặc label của graph phát hành.
Giá trị nhạy cảm trong bảng trên vẫn tồn tại trên nhánh masked để đo khả năng
liên kết lại; two-key không đồng nghĩa với việc xóa nội dung nhạy cảm.

## 4. Phép chiếu từ bảng nguồn sang graph

Graph phát hành là tập triple duy nhất `(head, relation, tail)`, có hướng và có
loại node. Mọi node định danh dùng khóa phát hành độc lập với UUID nguồn.
Thuật toán nào bỏ hướng hoặc bỏ loại cạnh phải ghi rõ trong kết quả của nó.

| Quan hệ bình thường | Head → tail | Nguồn |
|---|---|---|
| `member_of_department` | Employee → Department | `employees.department_id` |
| `works_at_branch` | Employee → Branch | Join employee → department → branch |
| `reports_to` | Employee → Employee | `employees.manager_id`, bỏ qua gốc |
| `has_job_title` | Employee → JobTitle | `employees.job_title` |
| `works_on_project` | Employee → Project | `project_memberships` |
| `leads_project` | Employee → Project | `projects.lead_employee_id` |
| `department_at_branch` | Department → Branch | `departments.branch_id` |
| `project_in_department` | Project → Department | `projects.department_id` |
| `project_under_contract` | Project → Contract | `projects.contract_id` |
| `contract_for_customer` | Contract → Customer | `contracts.customer_id` |
| `managed_by_employee` | Contract → Employee | `contracts.account_manager_id` |
| `has_contract_type` | Contract → ContractType | `contracts.contract_type` |
| `contact_for_customer` | Contact → Customer | `customer_contacts.customer_id` |
| `customer_in_industry` | Customer → Industry | `customers.industry` |

Các quan hệ nhạy cảm ở mục 3 nối masked subject đến node giá trị có kiểu.
Ví dụ `Money:VND:20000000`, `HealthCategory:respiratory`; cùng loại và cùng giá
trị dùng chung node. Không thêm mã bản ghi HR, ngày sự kiện hoặc mã hợp đồng
gốc vào nhánh masked để tránh một phép join định danh ngoài dự kiến.

Các nhãn mô tả phòng ban, chi nhánh, dự án, ngành nghề được phép hiển thị nhưng
không được chứa tên/email/số điện thoại của người. Nhãn tổ chức khách hàng dùng
mã giả trong v1. Không xuất tên dự án hoặc mô tả bằng cách ghép tên nhân viên.

Ngày hợp đồng, timestamp văn bản và văn bản không được chiếu thành graph Audit
v1. Không đưa trực tiếp `documents`, `document_contexts` hoặc annotations vào
graph. Gateway dựng đồ thị ngữ cảnh từ các fact cho phép sau bước xử lý văn bản.

## 5. Hai khóa và phạm vi ứng viên

| Loại thực thể | Khóa identified | Khóa masked | Vai trò đánh giá |
|---|---|---|---|
| Employee | `EMP_I_<token>` | `EMP_M_<token>` | 200 subject chính; ứng viên là 200 Employee identified |
| Contract | `CON_I_<token>` | `CON_M_<token>` | 100 subject phụ; ứng viên là 100 Contract identified |
| Contact | `PER_I_<token>` | Không tạo trong v1 | Có PII cần thay mã; không nằm trong mẫu đánh giá tấn công |
| Customer | `ORG_<token>` | Không tạo trong v1 | Tổ chức đã thay mã |
| Department, Branch, Project | `DEP_`, `BR_`, `PRJ_` + token | Không tạo | Anchor của đồ thị |

Token gồm 16 ký tự hex, được sinh bằng các luồng ngẫu nhiên riêng theo seed,
loại thực thể và vai trò khóa; kiểm tra trùng trên toàn bộ node. Hai khóa cùng
subject không được cùng hậu tố hoặc suy ra từ số thứ tự. Thứ tự xuất node và
subject được xáo trộn độc lập, không để hai danh sách ghép được theo vị trí.

Khóa có seed phục vụ tái lập dữ liệu giả lập, không phải cơ chế mật mã bảo vệ
dữ liệu thật. Gateway sản xuất phải có khóa/bí mật riêng; không dùng seed công
khai này để bảo vệ PII thực.

Ở corpus 0%, fact bình thường dùng identified endpoint; fact nhạy cảm dùng
masked endpoint ở vị trí đã quy định. Không có cạnh `same_as`, map ID, label,
mã HR hoặc metadata nào công khai nối hai khóa. Bất kỳ kết quả tái định danh
nào đều phải được đo từ graph; không mặc định rằng rủi ro ở 0% bằng 0.

Tách kết quả `employee` và `contract`, không cộng cả hai vào tỷ lệ tái định
danh nhân viên. Trong graph có thể có cả hai loại, nhưng candidate pool luôn
được giới hạn theo loại công khai của target, không theo đáp án thật.

Registry node và candidate được tạo từ toàn bộ nguồn trước MOVE, dùng chung
cho mọi corpus trong release. Giữ cả identified node bị cô lập sau MOVE trong
`entities.jsonl`; không suy ra candidate pool chỉ từ node còn thấy trong triples.
Số ứng viên luôn là 200 Employee và 100 Contract, kể cả khi một hợp đồng bị
chuyển cả 3 cạnh ra khỏi identified key.

## 6. Sinh corpus và tiêm lỗi MOVE

Sinh 6 corpus Công ty X: `00`, `05`, `10`, `15`, `15_nested`, `systematic_project`.
Chúng độc lập với 5 corpus FB15k đang có. Không gọi đây là tái lập số liệu paper.

- `00`: chỉ tách nhạy cảm đúng theo mục 3.
- `05`, `10`, `15`: rút độc lập với seed cố định, trên tập cạnh đủ điều kiện của
  từng loại subject (`employee` và `contract`).
- `15_nested`: giữ nguyên tập chuyển ở `10`, bổ sung đến quota 15%.
- `systematic_project`: chỉ chuyển mọi fact `works_on_project` sang khóa masked
  của employee; không cộng thêm MOVE ngẫu nhiên và không chuyển các predicate khác.

Đơn vị rút là một triple bình thường có subject được bảo vệ ở **head**. Employee
có thể MOVE 6 predicate đầu của bảng quan hệ; Contract có thể MOVE
`contract_for_customer`, `managed_by_employee`, `has_contract_type`. Không chọn
fact nhạy cảm, không xử lý tail, không thêm cạnh ngược tự động. Vì vậy một
triple có đúng một chủ sở hữu cho việc rút; `reports_to` không bị chuyển hai lần.

Quota `k = floor(rate * eligible_count + 0.5)` tính trên graph 0% cho toàn bộ
tập cạnh của **từng loại subject**, không tính riêng mỗi người. Graph Công ty X
nhỏ: hợp đồng chỉ có 3 cạnh đủ điều kiện, nên làm tròn 15% riêng từng hợp đồng
sẽ luôn được 0 cạnh. Rút theo loại tránh làm mất toàn bộ lỗi do làm tròn.
Đây là lựa chọn riêng cho Công ty X, khác cách phân quota từng subject của
pipeline FB15k; không sửa thuật toán tái lập FB15k đang có.

Sắp xếp triple trước khi rút; luồng RNG tách theo corpus và subject type.
Nested bắt đầu bằng tập 10% của từng loại, rồi chọn từ phần còn lại đến `k15`.
Không ép mỗi subject có lỗi. Ghi cả tỷ lệ yêu cầu, tỷ lệ cạnh thực sự chuyển
và số cạnh lỗi trên từng subject; 5% không có nghĩa mỗi người đều bị lỗi 5%.

MOVE thay head identified bằng head masked và xóa triple cũ, không COPY.
Số triple của cả 6 corpus phải bằng nhau. Nhật ký private ghi chính xác before,
after, subject, corpus và nguyên nhân `random`/`systematic`.

`works_on_project` và `leads_project` là hai fact nghiệp vụ khác nhau. Nếu chuyển
fact tham gia dự án, tuyệt đối không giữ một bản sao của chính fact đó ở khóa
identified để làm bằng chứng. Một vai trò trưởng dự án còn tồn tại có thể tạo
đường nối thật, nhưng phải được kiểm tra trên graph sau MOVE.
Không ưu tiên giữ cạnh trưởng dự án trong draw ngẫu nhiên; có cạnh đó cũng
chưa bảo đảm một ứng viên thắng duy nhất khi các thành viên khác cùng nối dự án.

## 7. Văn bản và nhãn phục vụ Gateway

Văn bản nguồn sinh từ bản ghi có cấu trúc và template. Có thể dùng LLM để diễn
đạt, nhưng phải lưu kết quả cùng template/model/prompt hash; seed không đảm bảo
LLM sinh lại cùng câu chữ. Chỉ chấp nhận văn bản sau khi đối chiếu lại các giá
trị đã chèn, không tự coi mọi đầu ra LLM là nhãn đúng.

Annotations dùng chỉ số Unicode code point của Python, khoảng `[start, end)`,
trên chính trường `title` hoặc `body` đã lưu, chuẩn hóa NFC trước khi gán nhãn.
Luôn kiểm tra `field_text[start:end] == surface_text`. Frontend JavaScript phải
chuyển offset phù hợp, không mặc định Unicode code point là UTF-16 code unit.

| `label_kind` | `label` được dùng |
|---|---|
| `pii` | `PERSON_NAME`, `EMAIL`, `PHONE`, `ADDRESS` |
| `sensitive_personal` | `SALARY`, `HEALTH_CONDITION`, `DISCIPLINARY_ACTION` |
| `business_secret` | `CONTRACT_VALUE` |

Span trùng được gộp; v1 không chấp nhận span chồng lấn chưa được giải quyết.
Các span khác nhau có thể tham chiếu cùng thực thể/thuộc tính. Không dùng tên
hiển thị để phân biệt hai người cùng tên. Số tiền chỉ được thay hoặc khôi phục
theo đúng record và field, không dựa trên việc hai giá trị tiền bằng nhau.

Gateway dùng alias theo phiên và vault để khôi phục những giá trị được phép.
Chỉ văn bản đã xử lý mới được gửi tới LLM; risk engine vẫn không đọc vault.
Không tự ghép named employee trong văn bản vào masked node dựa trên answer key.
V1 cần một ticket chạy xuyên suốt và vài ví dụ cache để dự phòng.

## 8. Kho ánh xạ, đánh giá và đầu ra

Thiết kế logic cho các kho riêng (có thể triển khai thành các schema PostgreSQL
với quyền truy cập khác nhau):

| Bảng/kho | Trường chính | Bên được đọc |
|---|---|---|
| `vault.pii_entities` | `entity_type`, `source_id`, `pii_fields` | Backend Gateway có quyền |
| `vault.release_aliases` | `release_id`, `entity_type`, `source_id`, `identified_key` | Bộ xuất dữ liệu và backend được cấp quyền |
| `vault.session_aliases` | `session_id`, `alias`, `entity_type`, `source_id`, `source_field`, `expires_at` | Gateway trong phiên tương ứng |
| `evaluation.answer_keys` | `release_id`, `subject_type`, `masked_key`, `identified_key` | Bộ chấm offline |
| `evaluation.move_events` | `release_id`, `corpus_id`, `subject_type`, `masked_key`, `before_triple`, `after_triple`, `reason` | Bộ sinh và bộ đánh giá offline |
| `app.audit_log` | `event_id`, `timestamp`, `session_id?`, `action`, `dataset_hash`, `outcome`, `counts` | Backend quản trị; không ghi PII hoặc văn bản nguồn |

Mỗi release có khóa identified và masked duy nhất; answer key là song ánh theo
subject type. Cặp alias theo phiên là duy nhất trong phiên; mỗi cặp thực thể và
field được thay bằng cùng alias khi xuất hiện nhiều lần trong phiên đó.

Đường dẫn dự kiến khi triển khai bộ sinh:

```text
data/private/company_x/
  source/                  # Các bảng nguồn và văn bản nguyên bản
  vault/                   # Ánh xạ phục vụ import vault
  evaluation/              # Answer key và MOVE log; chỉ chấm offline
  manifest.json            # Seed, version, config hash, file hashes, counts

data/demo/company_x/
  manifest.json
  corpora/<corpus_id>/
    triples.tsv
    entities.jsonl         # id, type, key_role, label đã lọc
    subjects.json          # masked key + subject type; không có đáp án
    attacks.jsonl          # dự đoán, top ứng viên, margin; không có đúng/sai cá nhân
    summary.json           # số đo tổng hợp tách employee/contract
  cases.json               # bằng chứng minh họa đã chọn offline, không có identity map
```

`private/company_x/source/` được tạo bằng lệnh `python -m company_x generate`,
gồm 11 file JSONL cho các bảng có cấu trúc. `source_config.json` là bản chụp cấu
hình; `validation_report.json` lưu kiểm tra PK/FK và phân bố. Lệnh
`python -m company_x graph` tạo `vault/release_aliases.jsonl`,
`evaluation/answer_keys.jsonl` và `data/demo/company_x/corpora/00/`.
`graph_manifest.json` ghi trạng thái bước graph, độc lập với manifest nguồn.
File vault là đầu vào offline cho các bảng PostgreSQL và alias theo phiên đã
triển khai trong `audit_storage/`. Luồng Gateway chưa có. MOVE log nằm tại `evaluation/move_events/`;
`baseline_cache/` chứa dự đoán cùng đáp án và nhãn đúng/sai offline. Các bảng
văn bản chưa sinh.
Các cấu hình seed dùng cho bộ sinh ở private; gói phục vụ demo chỉ cần version,
hash và nguồn gốc. Không phục vụ cả thư mục `data/` qua HTTP.

Explorer có thể có nhãn `misfiled` trên các cạnh của ca minh họa đã chuẩn bị
offline để tô đỏ. Đó là chú thích trình diễn, không phải đầu vào chấm điểm.
Graph và evidence đưa cho attacker không có nhãn lỗi, nhãn đúng/sai, mapping
hay source ID. Các alias trong evidence phải tham chiếu node của chính release.

## 9. Điều kiện nghiệm thu khi triển khai

1. Đúng số bản ghi, FK, giới hạn membership, seed và hash tái lập cho phần sinh
   bằng code. Văn bản LLM đã cache phải có provenance riêng.
2. Đổi alias giữ nguyên cấu trúc; hai nhánh không nối được qua ID, nhãn, thứ tự
   xuất, event ID hoặc một mapping bị phát hành nhầm.
3. Không có PII trực tiếp, source ID, answer key hoặc metadata nguồn trong bản
   xuất. Kiểm tra cả label, evidence, derivation, tên file và nội dung lỗi.
4. MOVE bảo toàn số triple; nested chứa nguyên tập MOVE 10%; systematic chỉ đổi
   predicate đã chỉ định. Không dùng chung cache khác graph hash.
5. Có cả ca rủi ro cao và ca không kết luận được. Dự án 4 người chỉ thu hẹp tập
   ứng viên; chỉ chọn ca liên kết được sau khi tính điểm trên graph thực.
6. Bộ chấm offline tính `rho = số dự đoán top-1 đúng / tổng số subject` theo
   từng loại. Điểm hòa hoặc không có điểm dương dẫn đến abstain; không biến
   margin thành xác suất. Coverage và precision báo riêng.
7. Ca trình diễn không dùng làm mẫu ước lượng rủi ro toàn bộ dataset. Muốn dùng
   nhãn cao/trung bình/thấp phải công bố ngưỡng theo phương pháp; chưa chốt
   các ngưỡng này khi chưa có dữ liệu và phân bố điểm.
8. Adapter Risk Engine phải nhận entity type và candidate pool từ schema này.
   Code FB15k hiện gắn với dữ liệu/khóa của paper; cần adapter trước khi chạy
   Công ty X, không chỉ đưa file mới vào lệnh FB15k hiện có.

Generator bảng nguồn và validator nằm ở `company_x/generator.py` và
`company_x/validation.py`. Các thư viện và Python được ghi vào manifest; không
ghi timestamp hiện tại để cùng seed/config/môi trường cho kết quả giống từng byte.
Chạy `python -m company_x verify` để đọc lại và kiểm tra dữ liệu trên đĩa.

Phép chiếu nằm ở `company_x/projection.py`, phần xuất và kiểm tra độc lập ở
`company_x/graph.py`. Corpus `00` có `triples.tsv`, `entities.jsonl`,
`subjects.json`, `candidates.json`, `summary.json`. `candidates.json` giữ đủ
identified key theo loại, không đòi hỏi node phải còn cạnh. Chạy
`python -m company_x verify-graph` để kiểm tra nguồn, privacy và phép chiếu.

`company_x/corpora.py` tạo các corpus MOVE bằng lệnh `python -m company_x corpora`.
`company_x/scoring.py` và `company_x/attacks.py` chấm chín phương pháp offline bằng
`python -m company_x attacks`. Dự đoán public không chứa truth/evaluation; số đo
tổng hợp theo từng loại subject nằm ở `corpora/<id>/attacks_summary.json`.
Snapshot `summary.json` của bước graph không phải trạng thái cache mới nhất.

Audit/Explorer đã có API/giao diện và adapter Neo4j/PostgreSQL. Profile workflow
v2 cùng so sánh 5 seed được ghi riêng trong `company_x_workflow_results.md`.
Các bước còn lại gồm sinh văn bản/nhãn, Mitigation/Gateway và chạy/import LLM thật.
