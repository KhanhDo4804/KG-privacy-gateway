# Enterprise Knowledge Graph Privacy Auditing and Risk Mitigation Platform — Demo Flow

> Bản chữ trích từ `Enterprise_KG_Privacy_Auditing_Demo_Flow.docx` (cùng thư mục) để agent đọc được. Hình nằm trong `demo_flow_images/`. Các hình là minh họa ý tưởng, không phải ảnh hệ thống đã triển khai.

DEMO FLOW

**Enterprise Knowledge Graph
Privacy Auditing and Risk Mitigation Platform**

Luồng trình diễn sản phẩm và định hướng triển khai

> Kịch bản demo:  Một doanh nghiệp muốn chia sẻ dữ liệu nhân sự với đối tác nghiên cứu AI. Nền tảng hỗ trợ phân loại dữ liệu, giả danh hóa có chọn lọc, kiểm toán nguy cơ tái định danh, điều tra nguyên nhân, giảm thiểu rủi ro và đánh giá lại trước khi phát hành dữ liệu.

Tài liệu thiết kế demo – phiên bản đề xuất

## 1. Mục tiêu và phạm vi demo

Demo mô phỏng một quy trình chia sẻ dữ liệu doanh nghiệp có chọn lọc. Các quan hệ thông thường được giữ lại để phục vụ nghiệp vụ; các quan hệ nhạy cảm được gắn với khóa giả danh. Nền tảng kiểm tra xem cấu trúc Knowledge Graph còn tạo điều kiện liên kết khóa giả danh với khóa định danh hay không.

### 1.1. Mục tiêu cần chứng minh

- Duy trì khả năng khai thác các quan hệ thông thường sau khi xử lý dữ liệu.
- Phát hiện nguy cơ liên kết giữa khóa định danh c_v và khóa giả danh m_v thông qua cấu trúc đồ thị.
- Giải thích các cảnh báo bằng bằng chứng là node, edge và đường liên kết có thật trong Knowledge Graph.
- Đề xuất biện pháp giảm thiểu, sau đó chạy kiểm toán lại để đánh giá đồng thời rủi ro và utility.
### 1.2. Bối cảnh nghiệp vụ giả lập

ABC Technology Corporation muốn chia sẻ một tập dữ liệu nhân sự cho đối tác nghiên cứu AI. Đối tác cần phân tích phân bố nhân lực, kỹ năng và dự án; doanh nghiệp không muốn tiết lộ trực tiếp thông tin sức khỏe nghề nghiệp của từng nhân viên.

| Thành phần | Mô tả |
|---|---|
| Doanh nghiệp dữ liệu | ABC Technology Corporation (giả lập) |
| Bên nhận dữ liệu | Đối tác nghiên cứu AI (giả lập) |
| Mục đích chia sẻ | Phân tích nguồn nhân lực và nghiên cứu sức khỏe nghề nghiệp |
| Dữ liệu đầu vào | Nhân viên, phòng ban, dự án, kỹ năng, quan hệ sức khỏe giả lập |
| Nguyên tắc | Chỉ chia sẻ dữ liệu cần thiết theo mục đích đã khai báo |

## 2. Mô hình dữ liệu và giả định

Mỗi cá nhân được biểu diễn bằng hai khóa trong phiên bản dữ liệu chia sẻ: c_v cho các quan hệ thông thường và m_v cho các quan hệ nhạy cảm. Bảng ánh xạ giữa hai khóa được giữ riêng trong vùng quản lý định danh tin cậy và không được phát hành cho đối tác nhận dữ liệu.

| Quan hệ ví dụ | Phân loại | Cách biểu diễn |
|---|---|---|
| Employee → belongs_to → Department | Thông thường | Giữ c_v |
| Employee → works_on → Project | Thông thường | Giữ c_v |
| Employee → has_skill → Skill | Thông thường | Giữ c_v |
| Employee → has_medical_condition → Condition | Nhạy cảm | Dùng m_v |
| Employee → receives_treatment → Treatment | Nhạy cảm | Dùng m_v |

> Lưu ý mô hình:  Việc dùng hai khóa là cách biểu diễn phục vụ demo và đánh giá. Không mặc định rằng mọi tiêu chuẩn dữ liệu hoặc hệ thống pseudonymization đều bắt buộc triển khai theo cấu trúc hai node này.

## 3. Tổng quan luồng demo end-to-end

![Hình 1](demo_flow_images/fig01.png)

Hình 1. Luồng demo tổng thể gồm bảy bước.

| Bước | Module | Kết quả đầu ra |
|---|---|---|
| 1 | Data Upload & Configuration | Dataset, schema và mục đích chia sẻ được khai báo |
| 2 | Sensitive Data Classification | Nhãn thông thường/nhạy cảm cho từng loại quan hệ |
| 3 | Selective Anonymization | Knowledge Graph có khóa c_v và m_v |
| 4 | Privacy Risk Auditing | Điểm rủi ro và danh sách hồ sơ cần rà soát |
| 5 | Risk Investigation | Bằng chứng đồ thị và giải thích cảnh báo |
| 6 | Risk Mitigation | Các thay đổi dữ liệu được đề xuất/duyệt |
| 7 | Re-audit & Secure Release | Báo cáo sau xử lý và dataset được phê duyệt |

## 4. Chi tiết từng bước demo

### Bước 1 – Data Upload & Configuration

Vai trò: Quản trị viên dữ liệu / Data Steward.

Thao tác demo:

- Tạo dự án kiểm toán: ABC Employee Data Sharing Audit.
- Tải lên các file CSV giả lập: employees.csv, projects.csv, departments.csv, employee_skills.csv, employee_health.csv và employee_relations.csv.
- Xem trước schema, số lượng bản ghi, loại thực thể và loại quan hệ.
- Khai báo mục đích chia sẻ, bên nhận dữ liệu và các trường hợp sử dụng được phép.
Giao diện cần có:

- Dataset overview và trạng thái upload.
- Schema/data preview.
- Form khai báo mục đích chia sẻ và recipient.
- Danh sách trường/quan hệ dự kiến được phép chia sẻ.
> Kết quả bước 1:  Hệ thống có dữ liệu đầu vào và ngữ cảnh nghiệp vụ để áp dụng chính sách xử lý phù hợp.

### Bước 2 – Sensitive Data Classification

Hệ thống phân loại từng loại quan hệ thành thông thường hoặc nhạy cảm. Có thể kết hợp luật (rule-based), từ điển, NER/PII detection và LLM hỗ trợ gợi ý nhãn. Quản trị viên phải có khả năng xem, chỉnh sửa và phê duyệt nhãn.

| Relation | Nhãn gợi ý | Hành động |
|---|---|---|
| belongs_to_department | Thông thường | Keep |
| works_on_project | Thông thường | Keep |
| has_skill | Thông thường | Keep |
| has_medical_condition | Nhạy cảm | Mask |
| receives_treatment | Nhạy cảm | Mask |
| has_disability_status | Nhạy cảm | Mask |

> Điểm kiểm soát:  Over-masking xảy ra khi quan hệ thông thường bị chuyển nhầm sang nhóm cần masking. Under-masking là tình huống ngược lại: quan hệ nhạy cảm không được bảo vệ đúng mức. Demo tập trung vào over-masking theo paper, nhưng có thể mở rộng để kiểm tra cả hai.

### Bước 3 – Selective Anonymization & Knowledge Graph Construction

![Hình 2](demo_flow_images/fig02.png)

Hình 2. Minh họa tách khóa đúng và tình huống quan hệ thông thường bị over-mask.

Sau khi nhãn được duyệt, hệ thống tạo khóa giả danh cho phần quan hệ nhạy cảm, đồng thời giữ khóa định danh trong phần quan hệ thông thường theo chính sách demo.

Ví dụ dữ liệu gốc giả lập của một nhân viên:

| Thuộc tính | Giá trị | Phân loại |
|---|---|---|
| Employee ID | EMP001 | Định danh |
| Department | AI Research | Thông thường |
| Project | Project Alpha | Thông thường |
| Skill | Machine Learning | Thông thường |
| Medical condition | Condition X | Nhạy cảm |
| Treatment | Treatment Y | Nhạy cảm |

Các triple sau xử lý (minh họa):

(EMP001, belongs_to, AI_Research)  
(EMP001, works_on, Project_Alpha)  
(EMP001, has_skill, Machine_Learning)  
  
(MASK_001, has_condition, Condition_X)  
(MASK_001, receives_treatment, Treatment_Y)

> Kết quả bước 3:  Knowledge Graph đã được tạo trong Neo4j hoặc graph database tương đương. Bảng ánh xạ EMP001 ↔ MASK_001 nằm trong vùng lưu trữ riêng, có kiểm soát truy cập.

### Bước 4 – Privacy Risk Auditing

Đây là module kế thừa trực tiếp đóng góp nghiên cứu trong paper. Risk Engine kiểm tra khả năng liên kết giữa các khóa định danh và giả danh thông qua cấu trúc đồ thị, đặc biệt là các anchor chung và quan hệ bị phân loại sai.

#### 4.1. Kịch bản lỗi over-masking

Trong dữ liệu giả lập, quan hệ thông thường works_on → Project Alpha bị chuyển nhầm sang khóa giả danh. Một thực thể dự án hoặc thực thể tổ chức có thể xuất hiện trong nhiều quan hệ, từ đó tạo ra bằng chứng cấu trúc có thể hỗ trợ việc liên kết các khóa.

(MASK_001, works_on, Project_Alpha)  # quan hệ bị chuyển nhầm  
(Project_Alpha, managed_by, Manager_01)  
(EMP001, belongs_to, AI_Research)  
(Manager_01, manages, AI_Research)

Ví dụ trên chỉ minh họa cấu trúc dữ liệu để kiểm thử. Một đường đi trong graph không tự động chứng minh hai khóa thuộc cùng một người; hệ thống phải đánh giá độ tin cậy và kiểm tra bằng chứng.

#### 4.2. Thuật toán đánh giá

| Phương pháp | Vai trò trong demo |
|---|---|
| Common Neighbors | Đếm số anchor/láng giềng chung |
| Jaccard | Đo độ tương đồng tập láng giềng |
| Adamic–Adar | Điều chỉnh trọng số theo độ hiếm của anchor |
| Resource Allocation | Đánh giá liên kết qua các anchor chung |
| Weighted Anchor | Kết hợp độ hiếm quan hệ và đặc điểm anchor |
| Personalized PageRank | Đánh giá khả năng liên kết theo cấu trúc đường đi |
| LLM Evidence Analysis | Tóm tắt và giải thích bằng chứng đã trích xuất |

Đề xuất kiến trúc hai tầng: (1) các thuật toán graph-based sàng lọc và xếp hạng hồ sơ; (2) LLM phân tích các trường hợp được chọn, chỉ sử dụng bằng chứng đồ thị do hệ thống cung cấp.

#### 4.3. Dashboard kết quả

Các chỉ số có thể hiển thị:

- Số cá nhân/hồ sơ được kiểm toán.
- Số hồ sơ được gắn cờ cần điều tra.
- Số quan hệ có dấu hiệu phân loại sai.
- Phân bố mức rủi ro High / Medium / Low.
- Top hồ sơ theo từng thuật toán và mức độ đồng thuận giữa các phương pháp.
> Cảnh báo diễn giải:  Hồ sơ bị gắn cờ là hồ sơ cần rà soát, không đồng nghĩa đã tái định danh thành công. Cần phân biệt risk score, candidate linkage và confirmed re-identification.

### Bước 5 – Risk Investigation & Explainability

Quản trị viên chọn một hồ sơ bị gắn cờ để xem chi tiết. Graph Explorer hiển thị các node, edge và anchor liên quan; các cạnh nghi vấn được làm nổi bật. Phần giải thích AI tóm tắt vì sao hồ sơ được đánh giá có rủi ro.

Thông tin nên có trong màn hình điều tra:

- Pseudonymous subject và mức rủi ro.
- Các edge/anchor góp phần vào điểm số.
- Tên thuật toán, điểm số và ngưỡng cảnh báo.
- Đường liên kết hoặc tập bằng chứng được sử dụng.
- Giải thích ngắn gọn, có trích dẫn triple/edge nguồn.
> Nguyên tắc LLM:  LLM không được tự tạo edge hoặc khẳng định danh tính nếu không có bằng chứng. Mọi giải thích phải truy xuất được về các triple/edge trong graph. Không đưa bảng ánh xạ định danh cho LLM hoặc người dùng không có thẩm quyền.

### Bước 6 – Risk Mitigation

![Hình 3](demo_flow_images/fig03.png)

Hình 3. Ba nhóm biện pháp giảm thiểu rủi ro được đề xuất.

Hệ thống đề xuất biện pháp xử lý dựa trên nguyên nhân rủi ro và mục đích chia sẻ. Mọi thay đổi nên ở trạng thái đề xuất cho đến khi Data Steward hoặc người có thẩm quyền phê duyệt.

| Chiến lược | Mô tả | Đánh đổi cần đánh giá |
|---|---|---|
| A. Correct misclassification | Sửa nhãn quan hệ bị phân loại nhầm sau khi xác minh; tái tạo graph theo policy đúng. | Có thể thay đổi khả năng liên kết giữa các phần dữ liệu. |
| B. Selective generalization | Tổng quát hóa giá trị quá chi tiết nếu mức chi tiết đó không cần cho mục đích chia sẻ. | Có thể giảm độ chính xác và utility. |
| C. Re-key shared entity | Dùng định danh riêng cho thực thể trung gian trong bản chia sẻ giả danh. | Giảm khả năng liên thông giữa các phần graph. |

Ví dụ minh họa sửa nhãn:

Before: (MASK_001, works_on, Project_Alpha)  
After:  (EMP001, works_on, Project_Alpha)

Chỉ thực hiện thay đổi này trong vùng xử lý nội bộ sau khi xác minh nhãn và chính sách. Không mặc định chuyển một quan hệ sang định danh thật trong bản chia sẻ công khai; bản phát hành cuối phải tiếp tục tuân thủ chính sách bảo vệ dữ liệu.

Hướng nghiên cứu mở rộng: lựa chọn tập thay đổi nhằm giảm rủi ro tái định danh trong khi hạn chế utility loss. Có thể mô hình hóa mục tiêu tổng quát như sau:

min  λ · R(G′) + (1 − λ) · L(G, G′)

Trong đó R(G′) là rủi ro trên graph sau xử lý; L(G,G′) là mức mất mát utility; λ là trọng số cân bằng giữa quyền riêng tư và khả năng sử dụng dữ liệu. Đây là định hướng mô hình hóa cần được cụ thể hóa bằng metric và thực nghiệm.

### Bước 7 – Re-audit & Secure Release

Sau khi mitigation được phê duyệt, hệ thống tạo phiên bản graph mới và chạy lại toàn bộ quy trình kiểm toán. Báo cáo trước/sau cần trình bày đồng thời rủi ro và utility.

| Nhóm chỉ số | Ví dụ chỉ số |
|---|---|
| Privacy risk | Số candidate links, tỷ lệ hồ sơ bị gắn cờ, attack success rate trên tập kiểm thử |
| Data utility | Tỷ lệ quan hệ thông thường được giữ, độ chính xác truy vấn nghiệp vụ, chất lượng tác vụ downstream |
| Data changes | Số edge được sửa nhãn, tổng quát hóa hoặc re-key |
| Governance | Người phê duyệt, thời gian, phiên bản policy và dataset |

Đầu ra khi phát hành:

- Dataset đã được xử lý theo policy.
- Privacy Risk Assessment Report.
- Danh sách thay đổi và lý do thay đổi.
- Kết quả so sánh trước/sau mitigation.
- Audit log và thông tin phê duyệt.
> Điều kiện phát hành:  Chỉ phát hành khi các tiêu chí privacy và utility đã được xác định trước, kiểm tra đạt yêu cầu và được người có thẩm quyền phê duyệt. Không dùng riêng việc giảm số cảnh báo làm bằng chứng dữ liệu an toàn.

## 5. Các màn hình chính của sản phẩm

| Màn hình | Chức năng chính |
|---|---|
| 01. Dashboard | Tổng quan dự án, trạng thái kiểm toán và cảnh báo. |
| 02. Data Management | Upload dữ liệu, xem schema, cấu hình mục đích chia sẻ và phân loại. |
| 03. Knowledge Graph Explorer | Trực quan hóa node, edge, c_v, m_v và anchor. |
| 04. Risk Assessment | Chạy thuật toán, xếp hạng hồ sơ và xem phân bố rủi ro. |
| 05. Investigation & Mitigation | Điều tra bằng chứng, xem giải thích và duyệt biện pháp xử lý. |
| 06. Reports & Release | Re-audit, xuất báo cáo và phê duyệt phát hành. |

![Hình 4](demo_flow_images/fig04.jpeg)

![Hình 5](demo_flow_images/fig05.jpeg)

![Hình 6](demo_flow_images/fig06.jpeg)

![Hình 7](demo_flow_images/fig07.jpeg)

![Hình 8](demo_flow_images/fig08.jpeg)

![Hình 9](demo_flow_images/fig09.jpeg)

## 6. Kiến trúc kỹ thuật đề xuất

![Hình 10](demo_flow_images/fig10.png)

Hình 4. Kiến trúc tham chiếu cho phiên bản demo.

| Layer | Công nghệ / thành phần | Trách nhiệm |
|---|---|---|
| Frontend | React | Dashboard, data preview, graph explorer, reports. |
| Backend API | FastAPI | Authentication, project management, orchestration. |
| Relational storage | PostgreSQL | Metadata, policies, audit logs, user roles. |
| Graph storage | Neo4j | Knowledge Graph, traversal và graph algorithms. |
| Data processing | Python / Pandas | ETL, validation, schema mapping, graph construction. |
| Classification | Rules, NER, optional LLM | Gợi ý phân loại quan hệ và trường dữ liệu. |
| Risk engine | NetworkX / Neo4j GDS / Python | Graph similarity, ranking và risk scoring. |
| LLM analysis | LLM API hoặc model nội bộ | Giải thích dựa trên bằng chứng đã truy xuất. |
| Mitigation engine | Python policy engine | Đề xuất thay đổi, tạo graph version mới và re-audit. |

Lưu ý bảo mật kiến trúc: bảng ánh xạ c_v ↔ m_v cần được tách khỏi graph chia sẻ, mã hóa khi lưu trữ, kiểm soát truy cập theo vai trò và ghi log truy cập. Môi trường kiểm toán, môi trường quản lý định danh và môi trường phát hành dữ liệu cần được phân tách rõ.

## 7. Kế hoạch demo trực tiếp 12 phút

| Thời lượng | Nội dung trình bày | Điểm cần nhấn mạnh |
|---|---|---|
| 0–2 phút | Business problem | Doanh nghiệp cần chia sẻ dữ liệu hữu ích nhưng bảo vệ thông tin nhạy cảm. |
| 2–4 phút | Classification & anonymization | Phân biệt quan hệ thông thường/nhạy cảm và hai khóa c_v/m_v. |
| 4–7 phút | Risk discovery | Một quan hệ bị over-mask; Risk Engine phát hiện tín hiệu liên kết. |
| 7–9 phút | AI investigation | Giải thích có bằng chứng từ graph, không suy diễn tùy tiện. |
| 9–11 phút | Mitigation & re-audit | Điều chỉnh dữ liệu, đo lại privacy risk và utility. |
| 11–12 phút | Secure release | Xuất báo cáo, audit log và bản dữ liệu được phê duyệt. |

## 8. Thực nghiệm để chứng minh giá trị nghiên cứu

| Thực nghiệm | Câu hỏi nghiên cứu | Đánh giá |
|---|---|---|
| Experiment 1 – Detection | Risk Engine có phát hiện được over-masking trong dữ liệu doanh nghiệp không? | Precision, Recall, F1, attack success rate, false positive rate. |
| Experiment 2 – Mitigation | Các chiến lược mitigation làm thay đổi rủi ro như thế nào? | Risk reduction, số edge thay đổi, residual risk. |
| Experiment 3 – Utility | Có thể giảm rủi ro mà vẫn giữ giá trị nghiệp vụ không? | Query utility, task performance, utility loss. |
| Experiment 4 – Robustness | Kết quả thay đổi thế nào theo tỷ lệ lỗi và cấu trúc graph? | Nhiều mức lỗi, graph density, degree và các nhóm quan hệ. |

Cần tách bạch các kết quả mô phỏng với kết quả trên dữ liệu thật. Nếu sử dụng dữ liệu tổng hợp, báo cáo phải nêu rõ các giả định tạo dữ liệu và giới hạn khả năng khái quát hóa.

## 9. Lộ trình phát triển

| Giai đoạn | Phạm vi | Tiêu chí hoàn thành |
|---|---|---|
| Phase 1 – MVP | Dataset nhân sự giả lập, classification cơ bản, selective anonymization, Neo4j và graph visualization. | Tạo được graph có c_v/m_v và tái hiện được kịch bản over-masking. |
| Phase 2 – Auditing | Tích hợp thuật toán trong paper, risk dashboard, investigation và LLM explanation. | Phát hiện, xếp hạng và giải thích được các hồ sơ rủi ro. |
| Phase 3 – Mitigation | Correct classification, generalization, re-keying, utility evaluation và re-audit. | Hoàn tất quy trình từ upload đến báo cáo phát hành. |

## 10. Phạm vi MVP được khuyến nghị

Để tránh dàn trải, phiên bản đầu tiên nên tập trung vào một vertical slice hoàn chỉnh thay vì xây dựng đầy đủ nền tảng data security doanh nghiệp.

- Một bộ dữ liệu nhân sự giả lập, có tài liệu mô tả schema và cách sinh dữ liệu.
- Khoảng 5–10 loại quan hệ, bao gồm quan hệ thông thường và nhạy cảm.
- Cơ chế tạo hai khóa c_v và m_v, với mapping lưu tách biệt.
- Ba thuật toán ban đầu: Adamic–Adar, Resource Allocation và Weighted Anchor.
- Một kịch bản over-masking có ground truth để đo khả năng phát hiện.
- Graph Explorer hiển thị hồ sơ bị gắn cờ và bằng chứng.
- Một biện pháp mitigation có thể áp dụng và chạy re-audit.
- Báo cáo trước/sau gồm privacy risk và utility.
## 11. Thông điệp kết luận khi giới thiệu sản phẩm

> Product positioning:  Enterprise Knowledge Graph Privacy Auditing and Risk Mitigation Platform là nền tảng hỗ trợ doanh nghiệp kiểm toán quyền riêng tư trước khi chia sẻ dữ liệu có cấu trúc. Hệ thống không chỉ kiểm tra thông tin nhạy cảm đã được giả danh hóa hay chưa, mà còn đánh giá liệu cấu trúc liên kết của Knowledge Graph có tạo ra nguy cơ tái định danh hay không; từ đó đề xuất biện pháp giảm thiểu và đánh giá lại mức độ bảo toàn utility.

Đóng góp nghiên cứu hiện tại đóng vai trò Risk Assessment Engine. Các module classification, policy management, mitigation, utility evaluation và secure release là các phần mở rộng để chuyển kết quả nghiên cứu thành một quy trình sản phẩm end-to-end.

## Phụ lục – Các lưu ý khi triển khai demo

- Dùng dữ liệu tổng hợp hoặc dữ liệu đã được cấp phép; không đưa dữ liệu nhân sự/sức khỏe thật vào demo công khai.
- Không hiển thị bảng ánh xạ c_v ↔ m_v trong giao diện dành cho đối tác.
- Không coi một đường đi trong graph là bằng chứng chắc chắn hai node thuộc cùng một cá nhân.
- Phân biệt rõ risk score, candidate linkage và confirmed re-identification.
- Đặt ngưỡng cảnh báo dựa trên tập validation; không tự gán nhãn High/Medium/Low tùy ý.
- Đánh giá privacy và utility đồng thời; không tối ưu bằng cách xóa hàng loạt edge.
- LLM chỉ giải thích bằng chứng được truy xuất, không tự suy đoán danh tính.
- Lưu version của dataset, policy, thuật toán, ngưỡng và quyết định phê duyệt để có thể tái lập kiểm toán.
Ghi chú hình minh họa: Các sơ đồ trong tài liệu được tạo để minh họa kiến trúc và luồng xử lý đề xuất; không phải ảnh chụp một hệ thống đã triển khai.

