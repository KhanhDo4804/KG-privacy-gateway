# Mạch v3 — Báo cáo Phase 0

Ngày 03/12/2026. Phạm vi theo `docs/CODEX_TASK_v3.md`, được `AGENTS.md` chỉ định.
Bản trong thư mục Downloads có cùng SHA-256 với bản trong repo.

## Kết quả

- Tạo commit mốc `726c1cd9c5955e6fd880451208fb5ba1ef0dbac4` từ 174 tệp nguồn.
  Dữ liệu, runtime, cấu hình riêng và khóa nằm ngoài commit.
- Chuyển bộ chấm điểm công ty sang `risk_engine/`, gồm chín phương pháp, xếp
  hạng, margin, quy tắc hòa điểm và đánh giá offline. Kết quả trước và sau
  chuyển có cùng SHA-256 `afa8a6cf8eeb5028013c1dbb87bb35f078021a6220713014fa7086ec1d900207`
  trên dữ liệu kiểm thử với seed 4242 và 7, gồm ca hòa điểm và ca có ứng viên đứng đầu duy nhất.
- Gỡ mã, mục chọn dataset, tài liệu và tài sản lưu trữ Company X sau khi xác
  minh hai bản ZIP. Gỡ trình tạo ca trình diễn cũ và cập nhật trình chuẩn bị
  đối chiếu danh tính còn phục vụ FB15k. Tệp `data/presentation/audit_cases.json`
  và thư mục `data/demo/company_x*` đã vắng mặt khi kiểm kê.
- Thêm `audit_storage purge-company-x`. Lệnh mặc định kiểm kê chỉ đọc và dùng
  `--confirm` để xác nhận xóa. Cả PostgreSQL và Neo4j trả về **0 snapshot
  Company X**. Đã kiểm tra nhánh xác nhận trên dữ liệu thử nghiệm có namespace
  UUID riêng. Hai snapshot thử nghiệm ở mỗi kho được dọn, và kiểm tra lại xác
  nhận số lượng về 0 cùng bản ghi vault thử nghiệm còn đọc được.
- Thêm giao diện Python `llm_client` với MuseAI là provider mặc định và `mock`
  cho kiểm thử offline. MuseAI ở trạng thái `pending`. Màn hình Công ty hiển thị
  **Chưa cấu hình MuseAI**.

## Sao lưu trước khi dọn dữ liệu

Hai dịch vụ lưu trữ đã dừng khi sao lưu. Bản ZIP lưu ở thư mục cùng cấp
`..\DATN_backup_20261203\`. Đã mở lại cả hai bản, đối chiếu danh sách thành
viên, số tệp, kích thước và SHA-256 của từng tệp với nguồn trước khi dọn.

| Bản sao | Số tệp | Số byte | SHA-256 |
| --- | ---: | ---: | --- |
| `data.zip` | 2.439 | 5.886.089.565 | `ef988131574b8eaedfabc0a4e8e18608c2334154d4fc44fe9f91966fa0859cf4` |
| `tmp_selected.zip` | 29 | 4.038.684 | `f8ed8bbbf76db88c0fe7a2078f6a3619afd8da575014445f57802994ec806688` |

## Kiểm tra

- Python với kiểm tra tích hợp PostgreSQL, Neo4j và dữ liệu công ty bật đầy đủ.
  **91 đạt, 1 bỏ qua** trong 92 bài. Bài bỏ qua cần gói ca trình diễn riêng
  `data/presentation/audit_cases.json`. Suite chạy với `mock` cho client LLM.
- Frontend **29/29 đạt**. TypeScript và Vite build thành công.
- Web khởi động trên localhost. `/`, `/api/health`, `/api/datasets` và
  `/api/company-rag/inspection` đều trả HTTP 200. Catalog có năm corpus FB15k.
- `audit_storage verify --dataset fb15k_237` khớp đồ thị, tập ứng viên và dự
  đoán ở cả năm corpus. Tổng số là 85.555 node, 1.550.580 cạnh và 14.180 bản
  ghi dự đoán theo subject/corpus. Tất cả 25 tệp bản xuất corpus có cùng byte
  với bản sao trước Phase 0.

| Corpus FB15k | SHA-256 của `summary.json` trước và sau |
| --- | --- |
| `00` | `9605822140f3f207f4ecf147146ae927d5fb8f14015a4b385756d375ce56a0ae` |
| `05` | `4c8903608e91c6995067d4f184072fa79b648560cf1702ddb02a1262d8428ecd` |
| `10` | `70d39ebb6b3907e5c4cb59200dc08d49adf2f252e3b1019493d184541726b04c` |
| `15` | `7481e67c6cfbecc4d7ce46c5b9383f71d2a377721d25d97d0b3f5ffedc9c6420` |
| `15_nested` | `d7f0abf482794c6d6d80b3b2945ae2e1e3942f348a53efb163b75367a8cf0405` |

Chạy lại từ thư mục gốc DATN.

```powershell
Get-FileHash -LiteralPath '..\DATN_backup_20261203\data.zip','..\DATN_backup_20261203\tmp_selected.zip'
.\.venv\Scripts\python.exe -m zipfile -t ..\DATN_backup_20261203\data.zip
.\.venv\Scripts\python.exe -m zipfile -t ..\DATN_backup_20261203\tmp_selected.zip
Get-ChildItem data\demo\corpora -Recurse -File -Filter summary.json | Get-FileHash
rg -n '^\s*(from|import) company_x\b' -g '*.py' audit_demo audit_storage company_rag risk_engine tests

.\.venv\Scripts\python.exe -m audit_storage start-local
.\.venv\Scripts\python.exe -m audit_storage purge-company-x
.\.venv\Scripts\python.exe -m audit_storage verify --dataset fb15k_237
$env:STORAGE_INTEGRATION = '1'
$env:COMPANY_RAG_INTEGRATION = '1'
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
Remove-Item Env:STORAGE_INTEGRATION,Env:COMPANY_RAG_INTEGRATION
.\.venv\Scripts\python.exe web/build.py --test
.\.venv\Scripts\python.exe -m audit_demo --host 127.0.0.1 --port 8080
```

## Mâu thuẫn và phần chờ

- Tài liệu lưu trữ cũ mô tả 17 corpus. Database thực tế đã gỡ hai dataset
  Company X trước Phase 0 và hiện còn năm corpus FB15k.
- Profile `demo` và `expanded` phục vụ luồng công ty hiện tại trong khi chờ dữ
  liệu và validator `v3` ở Phase 1. Dừng tại Phase 0 để chờ chủ đồ án xác nhận.
- Chuyển worker Gemini cũ của FB15k và kết nối MuseAI thuộc Phase 5. Kết quả
  MuseAI chờ thông tin API và chạy thật.
