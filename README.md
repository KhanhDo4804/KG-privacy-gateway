# Graph Privacy Gateway — Re-identification Risk Auditing for Knowledge Graphs

> **Từ UI8:** giao diện hiện tại là ba cổng `/login`, `/user`, `/admin/...`, `/paper` (xem [web/README.md](web/README.md) và [docs/GATEWAY_APP.md](docs/GATEWAY_APP.md)). Các mục nhắc tới màn `/company`, `/deal` mô tả giao diện cũ đã xóa; lệnh backend trong đó vẫn dùng được.

Gateway đánh giá rủi ro tái định danh trước khi chia sẻ dữ liệu của **Công ty Minh
Hòa (hư cấu)**. Ứng dụng chạy cục bộ cùng PostgreSQL và Neo4j. Xem
[dữ liệu Minh Hòa v3](docs/company_v3.md) và [luồng kiểm toán và phát hành](docs/audit_workflow_v3.md).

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

Client chung `llm_client` dùng OpenRouter và báo `pending` khi chưa cấu hình
model hoặc chưa có kết quả đã lưu. Bản ghi thử nghiệm Phase 5 vẫn kiểm chứng
được trong vùng offline. [Cấu hình LLM và lệnh kiểm tra](docs/llm_v3.md).

## Kiểm tra

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

Kiểm tra gồm quy tắc hòa điểm, ứng viên điểm 0, tính bất biến khi đổi mã, tính
lồng nhau của MOVE, đối chiếu với baseline gốc trên cùng mẫu subject, và chặn xuất
ID/nhãn person. Kết quả tổng hợp và trạng thái từng bước nằm trong manifest/status.

## Dữ liệu mô phỏng Công ty Minh Hòa

Màn **Dữ liệu công ty giả định** (`/company`) giới thiệu cấu trúc hồ sơ nguồn Minh Hòa. Profile `v3` sinh bản hai khóa v3.2, với node tên giữ quan hệ thường và `ANO_` giữ bốn quan hệ nhạy cảm. **Hồ sơ kiểm toán** (`/company?mode=work`) mở quy trình duyệt, kiểm toán lại và phát hành. [Dữ liệu và lệnh tái lập](docs/company_v3.md) · [Kết quả Phase M](reports/v3/phase_M.md).

```powershell
.\.venv\Scripts\python.exe -m audit_storage start-local
.\.venv\Scripts\python.exe -m audit_storage migrate
.\.venv\Scripts\python.exe -m risk_engine twokey prepare-web
.\.venv\Scripts\python.exe web/build.py --test
.\.venv\Scripts\python.exe -m audit_demo --host 127.0.0.1 --port 8080
```

Chạy `.\.venv\Scripts\python.exe -m risk_engine twokey worker --watch` ở cửa sổ riêng để evaluator kiểm toán lại và in PDF theo yêu cầu trên giao diện. Chọn seed 4242, corpus `15` và chế độ **Chỉ bản phát hành** để xem ca chính. [Luồng kiểm toán Minh Hòa](docs/audit_workflow_v3.md).

Profile `v3.1` tái lập bản L0–L3 của Phase R. Dữ liệu và kết quả lưu trong `data/superseded_full_mask/` và `reports/v3/superseded_full_mask/`. [Kết quả Phase R](reports/v3/phase_R.md).

Hồ sơ tại `/deal?mode=work` mô phỏng thẩm định M&A với bản v3.1 mức L2. Công ty gửi bên mua bản chỉ có mã `ANO_`. Bên mua tự thu thập KG công khai. Luồng dùng luật một node trung gian và 9 phương pháp của bài báo. Chạy phần chấm offline trước khi mở màn.

```powershell
.\.venv\Scripts\python.exe -m risk_engine deal --seed 4242
.\.venv\Scripts\python.exe -m risk_engine deal --seed 7
```

Kết quả tổng hợp nằm trong `data/public/company_deal/<seed>/`. [Báo cáo UI7](reports/ui/phase_UI7.md).

## Giao diện Audit và Explorer

Mục **Đối chiếu bài báo** chạy trên dữ liệu FB15k-237.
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

Các ca trình diễn FB15k lấy từ bản xuất public. Runtime có thể đọc thêm gói chú
thích `data/presentation/audit_cases.json` khi gói có trên máy. HTTP chỉ phục vụ
dữ liệu được chọn qua API.

Ba trạng thái là có dự đoán, hòa điểm và không có tín hiệu. Chưa gắn mức rủi ro
cao/trung bình/thấp khi chưa có ngưỡng; margin không phải xác suất. ρ và precision
chỉ hiển thị tổng hợp từ chấm offline, không đưa đáp án của từng subject vào API.
Báo cáo kiểm toán lại HTML và PDF của Minh Hòa nằm ở bước **Kiểm toán lại và phát hành** trong **Hồ sơ kiểm toán** (`/company?mode=work`).

Explorer có thêm luồng **Hiện danh tính thật / Ẩn danh tính thật** dành cho trình
diễn cục bộ. Sau khi xem dự đoán, bấm nút để hiện tên trên đồ thị và đối chiếu
đúng/sai bằng khóa định danh. Chuẩn bị gói mapping riêng bằng
`python -m audit_demo.reveal`; chạy lại khi đổi dữ liệu. Gói nằm trong
`data/private/presentation/identities.json`, gắn với hash từng corpus và release.
POST `/api/explorer/reveal` đọc gói này khi yêu cầu hiện tên. Bộ lọc kết quả dự đoán
trong Audit/CSV cũng dùng gói này khi chọn đúng hoặc sai, chỉ xét các trường hợp
có dự đoán và không đưa tên/khóa đáp án vào bảng hay CSV. Chọn tất cả không đọc
mapping. Dữ liệu graph và cache chấm điểm giữ nguyên.
Tên FB15k đến từ mapping nguồn hiện có và phản ánh phạm vi đối chiếu trong demo.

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

## Chatbot và Gateway Minh Hòa v3

Sau khi khởi động và chạy migration PostgreSQL, nạp kho tri thức cho seed rồi mở chatbot nội bộ.

```powershell
.\.venv\Scripts\python.exe -m company_rag.chat prepare --seed 4242
.\.venv\Scripts\python.exe -m company_rag.chat chat --seed 4242
```

CLI có chế độ truy xuất tài liệu khi chưa cấu hình LLM và Gateway dùng alias theo phiên
cho danh bạ mô phỏng. [Hướng dẫn và ví dụ](docs/company_chat_v3.md).

## Nguồn

- Paper code: https://github.com/kienng1608/Field-Level-Anonymisation-Leaks-Quantifying-Re-identification-Risk-from-Over-Masking-in-KG
- Phiên bản đã lưu: `external/paper/SOURCE.json`; mã upstream được giữ nguyên.
- FB15k-237: https://www.microsoft.com/en-gb/download/details.aspx?id=52312
- Mapping công khai: https://huggingface.co/datasets/kdm-daiict/freebase-wikidata-mapping
- Commit mapping: `5665c3757aa68ff4b0cf618a11a4cd79ff14838a`; checksum SHA-256
  `61bb1b3349a8af111179de654c3b2b4d44e3c82ed43390b6b6eec9fa1eac4692`.
