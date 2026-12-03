# Lưu trữ graph và dữ liệu định danh của Mạch

Neo4j giữ các graph đã phát hành. PostgreSQL giữ cache công khai, PII vault,
mapping và audit log. Các bản JSON/JSONL gốc tiếp tục là đầu vào có version để
import và đối chiếu; không chỉnh sửa những bản đó khi tạo database.

```mermaid
flowchart LR
    Public["Graph và cache public"] --> Import["Bộ import offline"]
    Private["PII và alias private"] --> Import
    Import --> Neo["Neo4j · graph có mã giả"]
    Import --> PG["PostgreSQL · cache / vault / log"]
    Neo --> API["Audit và Explorer"]
    PG -->|"Cache công khai"| API
    API -->|"Số đếm và hành động"| PG
```

## Graph trong Neo4j

Mỗi snapshot có `graph_key` riêng, gắn với dataset, release, corpus và hash graph.
Các node của hai corpus không bị gộp dù có cùng mã hiển thị. Graph dùng:

- `GraphSnapshot`: phiên bản graph, hash, số node/cạnh và trạng thái import.
- `ReleaseEntity`: `id`, `label`, `type`, `key_role`, khóa snapshot và thứ tự xuất.
- `FACT`: cạnh có hướng, predicate gốc, ID cạnh và thứ tự xuất.

Một nhân viên vẫn có hai node identified/masked. Các candidate không còn cạnh
vẫn được giữ trong registry. Graph không có tên người nguồn, UUID nguồn,
mapping đáp án hay nhãn đúng/sai theo từng subject.

Importer ghi snapshot ở trạng thái đang tải, kiểm tra đủ số lượng/nội dung rồi
mới đánh dấu sẵn sàng. Nhập lại cùng snapshot không nhân đôi node hoặc cạnh.
Snapshot đã hoàn thành có nội dung khác sẽ bị từ chối thay đổi âm thầm.
Các dòng triple trùng sẵn trong corpus FB15k được giữ nguyên theo thứ tự;
không gộp chúng chỉ vì head, predicate và tail giống nhau.

## Các schema PostgreSQL

| Bảng | Nội dung |
|---|---|
| `app.releases` | Phiên bản dataset và hash manifest |
| `app.corpora` | Metadata công khai của từng snapshot |
| `app.active_corpora` | Snapshot đang được sử dụng cho dataset/corpus |
| `app.predictions` | Dự đoán, ranking, điểm và margin; không có đáp án cá nhân |
| `app.audit_log` | Thời điểm, hành động, dataset/corpus/hash, kết quả thao tác và số đếm |
| `vault.pii_entities` | PII được mã hóa theo thực thể và release |
| `vault.release_aliases` | UUID nguồn → mã identified |
| `vault.session_aliases` | Alias theo phiên, theo trường và thời hạn |

`vault.pii_entities` dùng Fernet để mã hóa và kiểm tra tính toàn vẹn của payload.
Tên, email, điện thoại và địa chỉ không được lưu dạng plaintext trong bảng này.
Khóa mã hóa nằm trong cấu hình riêng, không lưu vào bảng hoặc audit log.

Mapping trong vault phục vụ dữ liệu định danh nguồn và mã identified. Cặp đáp án
masked → identified không được nhập vào database phục vụ web; nó tiếp tục nằm
trong bộ đánh giá offline. FB15k chỉ nhập graph/cache public, không nạp danh tính
Freebase hoặc Wikidata vào vault.

Alias theo phiên được sinh bằng nguồn ngẫu nhiên mật mã, ổn định trong cùng
phiên/thực thể/trường và khác nhau giữa hai trường. Alias hết hạn hoặc được hỏi
từ phiên khác không khôi phục ra giá trị. Đây là nền lưu trữ cho Gateway; luồng
Gateway gửi và khôi phục câu trả lời LLM vẫn là công việc riêng.

## Quyền truy cập

| Tài khoản | Quyền được dùng |
|---|---|
| `datn_admin` | Khởi tạo schema, migration và import |
| `mach_audit` | Đọc dữ liệu công khai của app; thêm audit event |
| `mach_vault` | Đọc/ghi vault và alias theo phiên; thêm audit event |

Ứng dụng Audit không được đọc schema vault và không được sửa/xóa audit log.
Các truy vấn dùng tham số. API không nhận SQL, Cypher hoặc đường dẫn dữ liệu tùy ý.
Khi chọn backend database mà database lỗi, ứng dụng báo lỗi kết nối; không âm
thầm chuyển về file làm người dùng tưởng đang xem database.

Audit log chỉ nhận hành động và các số đếm được cho phép. Nó không ghi nội dung
PII, từ khóa tìm kiếm, văn bản ticket, password, DSN hoặc khóa mã hóa. Các số đo
đúng/sai vẫn chỉ hiện tổng hợp từ chấm offline, không phát hành answer key.

## Cấu hình và dữ liệu trên máy

Cấu hình database nằm trong `.env.storage`, tách khỏi cấu hình LLM. File này
được bỏ qua trong Git. Dùng `.env.storage.example` để xem tên biến, không chép
thông tin xác thực vào tài liệu, ảnh chụp hoặc câu trả lời trên chat.

Trên máy demo Windows, dữ liệu PostgreSQL riêng của dự án và dữ liệu Neo4j được
đặt dưới `data/private/storage/`. Database PostgreSQL có tên `datn_demo` và lắng nghe loopback port `55432`;
Neo4j dùng Bolt `17687` và HTTP `17474`. Các cổng riêng giúp tránh ảnh hưởng đến
database hiện có của máy.

Sao lưu dữ liệu PostgreSQL/Neo4j cùng thông tin version và hash release. Sao lưu
khóa vault riêng biệt với bản sao database, ở nơi có quyền truy cập phù hợp.
Mất khóa đồng nghĩa không thể giải mã PII đã lưu, dù vẫn còn bản sao ciphertext.

## Khởi tạo và sử dụng

Chạy từ thư mục gốc của dự án. Lần đầu chuẩn bị dịch vụ, schema và dữ liệu:

```powershell
.\.venv\Scripts\python.exe -m audit_storage setup-local
.\.venv\Scripts\python.exe -m audit_storage migrate
.\.venv\Scripts\python.exe -m audit_storage import --dataset all
.\.venv\Scripts\python.exe -m audit_storage verify --dataset all
.\.venv\Scripts\python.exe -m audit_storage status
```

`all` gồm Công ty X bản gốc, workflow v2 và FB15k-237: tổng cộng 17 corpus.
Importer dùng bản phát hành hiện có, giữ nguyên hai khóa, quan hệ, tập ứng viên
và kết quả đã cache. Public snapshot chỉ được kích hoạt sau khi import hoàn tất
và đối chiếu thành công. Mỗi corpus vẫn được chọn riêng trên giao diện.

Những lần sau, khởi động hai database và ứng dụng:

```powershell
.\.venv\Scripts\python.exe -m audit_storage start-local
.\.venv\Scripts\python.exe -m audit_demo --host 127.0.0.1 --port 8080
```

Mở `http://127.0.0.1:8080`. API đọc graph từ Neo4j, đọc metadata/dự đoán bằng tài
khoản PostgreSQL `mach_audit` và ghi audit event cho các thao tác đã hỗ trợ.
Risk Engine không được cấp khóa vault hoặc tài khoản PostgreSQL của vault.

### Hiện danh tính khi trình diễn

Chạy `python -m audit_storage migrate` để thêm loại sự kiện `identity_reveal` vào
audit log của database đã có. Không thay đổi graph, cache hay quyền vault.
`python -m audit_demo.reveal` chuẩn bị một gói tên và đáp án trong vùng private,
đối chiếu mapping nguồn với bản phát hành và hash đồ thị trước khi ghi. Gói này
không nhập vào Neo4j hoặc các bảng public PostgreSQL. Endpoint POST
`/api/explorer/reveal` chỉ phục vụ yêu cầu từ máy local và cùng origin; nó kiểm tra
snapshot rồi trả tên của các nút liên quan cùng đáp án của đối tượng đang xem.
Phản hồi đặt `Cache-Control: no-store`. Đổi phạm vi trên UI sẽ ẩn lại danh tính.

Audit và CSV nhận `correctness=all|correct|incorrect`. Hai lựa chọn correct/incorrect
đọc cùng gói mapping đã kiểm tra snapshot, lọc các đối tượng có dự đoán trước khi
phân trang; các trường hợp không dự đoán không thuộc nhóm sai. Mặc định all không
đọc mapping. Việc lọc không bổ sung tên hoặc khóa đáp án vào bảng/CSV và không đổi
các thẻ thống kê tổng hợp. Luồng đối chiếu này chỉ dùng tại máy local.

Đây là ngoại lệ chủ động cho phần trình diễn: API Audit/Explorer thông thường và
Risk Engine vẫn chỉ dùng graph/cache public. Web không được cấp thêm quyền vault.
Audit log ghi hành động `identity_reveal`, dataset/corpus/hash và số đếm; không ghi
tên, mã đối tượng hoặc đáp án. Khi đổi release, chuẩn bị lại gói mapping.

Dừng các database riêng của dự án khi không còn sử dụng:

```powershell
.\.venv\Scripts\python.exe -m audit_storage stop-local
```

Dừng dịch vụ không xóa dữ liệu. Thay backend về `files` trong `.env.storage` nếu
muốn dùng lại bản chỉ đọc cache file; đây là lựa chọn cấu hình chủ động.

## Kiểm tra

Kiểm tra cấu hình và ranh giới đầu vào không cần server:

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -p test_storage.py -v
```

Sau khi hai database đã được khởi tạo và migration, bật kiểm tra tích hợp thật:

```powershell
$env:STORAGE_INTEGRATION = '1'
.\.venv\Scripts\python.exe -m unittest discover -s tests -p test_storage.py -v
Remove-Item Env:STORAGE_INTEGRATION
```

Bộ kiểm tra dùng namespace UUID riêng và chỉ dọn các bản ghi/node thuộc namespace
đó. Nó kiểm tra mã hóa/giải mã, ciphertext bị sửa, quyền chặn vault, alias hết
hạn, import lặp lại, tách corpus, giữ node cô lập và API đọc database mà không
đọc lại dataset public/private trên ổ đĩa.

Phiên triển khai đã chạy thành công 9 kiểm tra cấu hình/đầu vào/log lỗi và 9 kiểm tra
tích hợp với PostgreSQL/Neo4j thật. Kiểm tra tích hợp sử dụng fixture nhỏ có số
đếm và điểm RA tính được độc lập; không dựa vào việc tăng điểm nhận dạng của demo.

Đã đối chiếu đủ 17 corpus với các bản phát hành gốc, gồm 100.015 node,
1.583.562 dòng cạnh và 17.780 bản ghi dự đoán theo subject/corpus. Cả 800 bản ghi
vault mã hóa và 1.386 alias theo release vẫn giữ nguyên sau một vòng tắt–bật.
Neo4j được dừng qua shutdown hook của đúng JVM thuộc dự án; không dừng các tiến
trình Java khác. Bootstrap này cần JDK đầy đủ có `jcmd`, `javac` và `jar`.

Kết quả nghiệm thu chỉ có số liệu tổng hợp tại
[reports/storage_validation.json](../reports/storage_validation.json).
