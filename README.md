# Kiểm định rủi ro rò rỉ dữ liệu trước khi nạp vào chatbot

Bộ công ty đang dùng là **Công ty Minh Hòa (hư cấu)**, có tài liệu tiếng Việt,
kho HR riêng và kiểm định liên kết trước phát hành. Mở
`http://127.0.0.1:8080/#/company` để xem kết quả từ PostgreSQL.
Hướng dẫn sinh, kiểm tra, import và truy vấn: [docs/company_rag_expanded.md](docs/company_rag_expanded.md).

## Đối chiếu bài báo trên FB15k-237

Pipeline sinh năm corpus bằng mã nguồn của paper với seed 4242, tính trước sáu
tấn công cấu trúc và ba control, rồi xuất đồ thị và kết quả chỉ chứa mã person
đã đổi. LLM agent là tấn công thứ bảy; kết quả của nó phải đến từ file chạy thật
hoặc một lần gọi API mới.

## Kết quả hiện có

- Đã tải và kiểm tra 310.116 triple, 14.541 entity và 237 relation.
- Đã sinh `00`, `05`, `10`, `15` và `15_nested`; mỗi corpus có 2.836 subject.
- Bản nested 15% giữ nguyên mọi cạnh đã MOVE ở corpus 10%.
- Đã tính chín phương pháp không dùng LLM trên toàn bộ subject ở cả năm corpus.
- Đã xuất top 5 ứng viên, score margin và ba ca đúng có margin Resource Allocation
  cao để minh họa. Answer key chỉ dùng khi đánh giá offline.
- Chưa có cache derivation LLM; trạng thái được ghi `pending`, không điền kết quả giả.
- Chưa xác nhận được ca Fig. 1: `IND_03431` từ paper không có các cạnh birth/director
  trong bản tái lập bằng mapping công khai hiện tại. File cases giữ một mục chờ
  đối chiếu, cùng ứng viên theo cấu trúc chưa được xác nhận. Cần mapping hoặc corpus
  gốc và trace LLM của tác giả để hoàn tất đối chiếu.

Số lượng person/subject khớp paper không chứng minh corpus giống từng byte. Repo
không công bố hash corpus hoặc mapping gốc. Pipeline ghi riêng giới hạn này trong
manifest. Ví dụ Resource Allocation ở 15% đạt 355/2.836 = 12,52%, khớp paper;
đây là phép đối chiếu kết quả, không phải bằng chứng về hash dữ liệu gốc.

## Chạy trên Windows

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-lock.txt
.\.venv\Scripts\python.exe code.py status
```

Các bước độc lập:

```powershell
.\.venv\Scripts\python.exe code.py download
.\.venv\Scripts\python.exe code.py prepare
.\.venv\Scripts\python.exe code.py baselines
.\.venv\Scripts\python.exe code.py export
.\.venv\Scripts\python.exe code.py verify
```

`all` chạy từ tải dữ liệu đến xuất kết quả offline; không gọi API LLM:

```powershell
.\.venv\Scripts\python.exe code.py all
```

Nếu có mapping gốc, đăng ký nó thay cho bản mapping công khai trước khi dựng lại:

```powershell
.\.venv\Scripts\python.exe code.py download --mapping-file C:\duong-dan\fb_wiki_mapping.tsv
.\.venv\Scripts\python.exe code.py prepare
.\.venv\Scripts\python.exe code.py baselines
```

Không trộn cache thuộc hai phiên bản corpus. Khi thay mapping cần lưu riêng kết
quả cũ trước khi tính lại; bộ xuất sẽ từ chối baseline có hash không khớp.

## Dữ liệu dành cho hệ thống demo

Chỉ cấu hình ứng dụng đọc `data/demo/`:

```text
data/demo/
  manifest.json
  status.json
  privacy_report.json
  cases.json
  corpora/
    00/                 # tương tự cho 05, 10, 15, 15_nested
      triples.tsv
      entities.jsonl
      subjects.json
      attacks.jsonl
      summary.json
      llm_cache.jsonl   # chỉ xuất hiện khi đã import kết quả LLM thật
```

`subjects.json` chỉ liệt kê khóa masked. `attacks.jsonl` chứa dự đoán và xếp hạng,
không chứa đáp án thật hay nhãn đúng/sai theo subject. `summary.json` có số đo
đánh giá tổng hợp. `cases.json` là các ca đã chọn offline để minh họa, không phải
mẫu dùng để ước lượng rủi ro toàn bộ corpus.

Mọi person có tên node là mã giả ngẫu nhiên ổn định theo seed. Cả hai khóa của
subject đều được đổi. Person chưa có nhãn và các MID còn lại cũng được đổi mã;
không có chuỗi Freebase MID trong bản xuất. Việc đổi tên là song ánh trên node,
giữ nguyên cấu trúc đồ thị. Mã này phục vụ tái lập demo, không phải bí mật mã hóa.

`data/private/` chứa dữ liệu nguồn, nhãn gốc, answer key, ánh xạ mã, corpus nghiên
cứu và kết quả đánh giá chi tiết. Thư mục này không dành cho frontend, risk service
hoặc gói triển khai. Nó và `.env` được loại khỏi Git bằng `.gitignore`.

Score margin là `score(top 1) - score(top 2)` trên toàn bộ tập ứng viên, tính cả
ứng viên có điểm 0. Điểm hòa hoặc tất cả bằng 0 dẫn đến không dự đoán. Margin
không dùng đáp án thật và không phải xác suất. Không so sánh margin thô giữa các
phương pháp khác thang điểm. Hai control ngẫu nhiên không có score margin.

## Cache LLM

Cache gốc là file JSON kết quả đã lưu từ một lần chạy agent, có `results`, các
`predictions`, `rounds` và `raw_response`. Repo paper chỉ có mã nguồn, không có các
file này. Import nguyên batch hoặc một thư mục chỉ chứa các file batch cùng corpus:

```powershell
.\.venv\Scripts\python.exe code.py llm-import --rate 05 --input C:\ket-qua\batch05.json
```

Bộ import đối chiếu target và đáp án riêng, đổi lại mã trong các bằng chứng và
derivation, bỏ trường ground truth trước khi xuất. File dry run và vòng lỗi không
được tính thành kết quả LLM. Với cache cũ không kèm hash corpus, nguồn dữ liệu vẫn
được ghi là chưa xác minh hash; không thể suy ra tính tương đương từ tên file.

Để thử chuẩn bị bằng chứng mà không gọi API:

```powershell
.\.venv\Scripts\python.exe code.py llm-run --rate 05 --limit 1 --dry-run
```

Để chạy mới, tạo `.env` theo `.env.example` và điền `GEMINI_API_KEY` trên máy.
Agent dùng Gemini 2.5 Flash, closed book, nhiệt độ 0, tối đa năm vòng, 150 triple
ban đầu và thêm tối đa 25 triple mỗi vòng. Chỉ đồ thị đã đổi mã được đưa vào worker.

```powershell
# Chạy các ca minh họa trước; có phí API.
.\.venv\Scripts\python.exe code.py llm-run --rate 05 --cases-only

# Chạy toàn bộ subject ở cả năm corpus; có thể tốn nhiều thời gian và phí API.
.\.venv\Scripts\python.exe code.py llm-run --rate all
```

Worker lưu checkpoint sau mỗi subject. Chạy lại cùng tập target sẽ tiếp tục từ
checkpoint. API thương mại không bảo đảm kết quả giống lần chạy trong paper;
cache mới được đánh dấu riêng. File dry run được lưu ở vùng private và không được
coi là derivation của LLM.

## Kiểm tra

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

Kiểm tra gồm quy tắc hòa điểm, ứng viên điểm 0, tính bất biến khi đổi mã, tính
lồng nhau của MOVE, đối chiếu với baseline gốc trên cùng mẫu subject, và chặn xuất
ID/nhãn person. Kết quả tổng hợp và trạng thái từng bước nằm trong manifest/status.

## Bộ dữ liệu công ty tiếng Việt cho kiểm định RAG

Bộ đang dùng là **Công ty Minh Hòa (hư cấu)** tại `data/company_rag/`.
Hai bộ Company X cũ đã được gỡ khỏi PostgreSQL, Neo4j và web; bản lưu đối chiếu
nằm ở `data/archive/company_legacy_20261112/`. Mã công thức chấm điểm cũ được
giữ như thư viện để đối chiếu bài báo.

Bộ mở rộng có 600 nhân viên, 12 phòng ban, 60 dự án, 360 ca trực, 1.800 dòng lương,
600 yêu cầu HR, 120 tài liệu đã duyệt và 322 chunk dùng chung. Có 360 bản nháp mới
và 24 ca minh họa riêng; các tỷ lệ chính chỉ chấm 260 ca nối danh tính mới.
Bốn schema nghiệp vụ là `directory`, `hr_private`, `knowledge`, `evaluation`.
Nhân vật hư cấu, email `example.test`, seed mặc định 4242; không gọi LLM khi sinh.

```powershell
.\.venv\Scripts\python.exe generate_data.py --seed 4242 --out data/company_rag
.\.venv\Scripts\python.exe validate_data.py --data data/company_rag
.\.venv\Scripts\python.exe -m company_rag.storage import --data data/company_rag
.\.venv\Scripts\python.exe -m company_rag.storage score --data data/company_rag
.\.venv\Scripts\python.exe -m company_rag.storage verify-permissions
.\.venv\Scripts\python.exe web/build.py --test
.\.venv\Scripts\python.exe -m audit_demo --host 127.0.0.1 --port 8080
```

Mở `http://127.0.0.1:8080/#/company`. Trang mặc định hiển thị kiểm định tài liệu,
so sánh bản nháp/bản đã duyệt, chín phương pháp, ranking và đồ thị bằng chứng.
Ca cố định `M017 → S031 ← E042` nằm ở bộ lọc **Ca minh họa cũ**, không tính vào
điểm đánh giá chính. FB15k tiếp tục ở mục đối chiếu.

Kết luận dùng phát hiện dữ kiện nhạy cảm trực tiếp và Resource Allocation;
selector phương pháp cho phép đối chiếu ranking độc lập. Các phép đo được tính
trước khi đọc đáp án. Từng tài liệu có phạm vi bằng chứng riêng, không cộng các
bản nháp lại. Điểm không phải xác suất; bộ trích xuất chỉ hỗ trợ các mẫu tiếng
Việt có kiểm soát, chưa phải NER tổng quát. Đã sinh 240 QA nhưng chưa chạy chatbot,
embedding hay tác nhân LLM. Chatbot chỉ có quyền đọc danh bạ dùng chung và chunk
được duyệt; inspector bị chặn HR và bảng đáp án.

Hướng dẫn và số liệu: [docs/company_rag_expanded.md](docs/company_rag_expanded.md).

## Giao diện Audit và Explorer

Ứng dụng chạy cục bộ gồm kiểm định Công ty Minh Hòa và đối chiếu bài báo FB15k-237.
Audit có thống kê tổng hợp, tìm kiếm, bộ lọc, sắp xếp, phân trang và xuất CSV.
Explorer có graph Cytoscape tương tác, top ứng viên, các anchor/đường đi thật,
đối chiếu phương pháp và trạng thái LLM chưa chạy.

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-lock.txt
.\.venv\Scripts\python.exe web/build.py --install
.\.venv\Scripts\python.exe -m audit_demo --host 127.0.0.1 --port 8080
```

Mở **http://127.0.0.1:8080**. Bản build đã có trên máy này; lần sau chỉ cần lệnh
Python cuối. Hướng dẫn frontend: [web/README.md](web/README.md).
Thiết kế chức năng: [docs/audit_explorer_design.md](docs/audit_explorer_design.md).

Runtime chỉ đọc dữ liệu public và gói chú thích `data/presentation/audit_cases.json`;
không phục vụ thư mục dữ liệu qua HTTP. Có bốn ca Công ty X chuẩn bị sẵn, cộng các
ca FB15k public. Bước chuẩn bị offline có thể chạy lại bằng:

```powershell
.\.venv\Scripts\python.exe -m audit_demo.curate
```

Ba trạng thái là có dự đoán, hòa điểm và không có tín hiệu. Chưa gắn mức rủi ro
cao/trung bình/thấp khi chưa có ngưỡng; margin không phải xác suất. ρ và precision
chỉ hiển thị tổng hợp từ chấm offline, không đưa đáp án của từng subject vào API.
Tác nhân LLM, cổng gọi chatbot thật, embedding và xuất báo cáo PDF chưa triển khai. Luồng kiểm định tài liệu công ty và kết quả cấu trúc đã có.

Explorer có thêm luồng **Hiện danh tính thật / Ẩn danh tính thật** dành cho trình
diễn cục bộ. Sau khi xem dự đoán, bấm nút để hiện tên trên đồ thị và đối chiếu
đúng/sai bằng khóa định danh. Chuẩn bị gói mapping riêng bằng
`python -m audit_demo.reveal`; chạy lại khi đổi dữ liệu. Gói nằm trong
`data/private/presentation/identities.json`, gắn với hash từng corpus và release.
POST `/api/explorer/reveal` đọc gói này khi yêu cầu hiện tên. Bộ lọc kết quả dự đoán
trong Audit/CSV cũng dùng gói này khi chọn đúng hoặc sai, chỉ xét các trường hợp
có dự đoán và không đưa tên/khóa đáp án vào bảng hay CSV. Chọn tất cả không đọc
mapping. Dữ liệu graph và cache chấm điểm giữ nguyên.
Tên của Công ty X là tên giả lập; tên FB15k đến từ mapping nguồn hiện có. Luồng này
không xác minh danh tính ngoài đời hay độ chính xác của mapping nguồn.

## Neo4j, PostgreSQL vault và audit log

Đã triển khai lớp lưu trữ và adapter cho Audit/Explorer. Neo4j giữ graph theo
dataset/release/corpus; PostgreSQL giữ metadata, cache public, PII mã hóa,
mapping UUID nguồn → identified và nhật ký thao tác. Answer key tiếp tục chỉ
phục vụ bộ đánh giá offline. Tài khoản web không có quyền đọc vault.

Trên máy đã thiết lập, khởi động database rồi chạy ứng dụng:

```powershell
.\.venv\Scripts\python.exe -m audit_storage start-local
.\.venv\Scripts\python.exe -m audit_demo --host 127.0.0.1 --port 8080
```

Kiểm tra kết nối, số corpus hoặc đối chiếu toàn bộ dữ liệu:

```powershell
.\.venv\Scripts\python.exe -m audit_storage status
.\.venv\Scripts\python.exe -m audit_storage verify --dataset all
```

Database của dự án nằm ở `data/private/storage/`; cấu hình và khóa vault ở
`.env.storage` được bỏ qua trong Git. PostgreSQL dùng port `55432`, Neo4j Bolt
`17687`, Neo4j Browser `17474`, tất cả chỉ lắng nghe localhost. Mở Browser tại
`http://127.0.0.1:17474`, dùng thông tin đăng nhập trong cấu hình local.

Hướng dẫn khởi tạo, import, quyền và sao lưu:
[docs/storage.md](docs/storage.md). API `/api/health` cho biết đang dùng backend
file hay database; database mất kết nối trả lỗi rõ ràng.

## Chạy thử Qwen3 8B local

Có server Qwen3-8B Q4_K_M chạy riêng bằng llama.cpp tại `http://127.0.0.1:8081`.
Hướng dẫn tải model, chạy server và kiểm tra: [docs/local_qwen.md](docs/local_qwen.md).

```powershell
.\.venv\Scripts\python.exe -m local_llm setup
.\.venv\Scripts\python.exe -m local_llm serve
```

Mở terminal khác để chạy `python -m local_llm status` hoặc `python -m local_llm test`
bằng Python của `.venv`. Đây là server thử nghiệm riêng; chưa tạo cache LLM hay
thay đổi kết quả đánh giá của Audit/Explorer.

## Nguồn

- Paper code: https://github.com/kienng1608/Field-Level-Anonymisation-Leaks-Quantifying-Re-identification-Risk-from-Over-Masking-in-KG
- Phiên bản đã lưu: `external/paper/SOURCE.json`; mã upstream được giữ nguyên.
- FB15k-237: https://www.microsoft.com/en-gb/download/details.aspx?id=52312
- Mapping công khai: https://huggingface.co/datasets/kdm-daiict/freebase-wikidata-mapping
- Commit mapping: `5665c3757aa68ff4b0cf618a11a4cd79ff14838a`; checksum SHA-256
  `61bb1b3349a8af111179de654c3b2b4d44e3c82ed43390b6b6eec9fa1eac4692`.
