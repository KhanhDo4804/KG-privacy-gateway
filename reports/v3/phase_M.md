# Mạch v3.2 — Báo cáo Phase M

## M0 — Cấu trúc đồ thị và kế hoạch trước khi chấm

Ngày 06/12/2026. Phase M là thay đổi yêu cầu của người dùng sau Phase R, được ghi vào kế hoạch trước khi chấm và không dựa trên kết quả chấm. Dữ liệu công ty giả lập sẽ dùng bản phát hành hai khóa theo từng triple. Node tên giữ toàn bộ quan hệ thường trước MOVE. Khóa `ANO_` giữ bốn quan hệ nhạy cảm. Over-masking là **che thừa**, tức chuyển nhầm fact thường sang `ANO_`. Hai corpus `L2_plus_*` của Phase R mô phỏng **thiếu che**. [Đặc tả Phase M](../../docs/CODEX_PHASE_M.md)

M0 bổ sung phép suy ra năm quan hệ thường từ nguồn và đo trên đồ thị trong bộ nhớ. Kết quả chẩn đoán chỉ có số đếm tổng hợp. Việc dựng `R(x)`, sinh `move_events`, nạp snapshot và ghi hash kế hoạch vào manifest của bản phát hành thuộc M1. [Mã chẩn đoán](../../company_rag/two_key_profile.py) · [Kế hoạch v3.2](../../company_rag/plan_v3_2.json)

### Độ dày đồ thị

Một cặp là `(đối tượng, node kề)` có ít nhất hai tên quan hệ thường khác nhau, xét cả hai hướng. Hai triple đảo chiều có cùng tên quan hệ góp hai vào bậc triple và một vào số loại quan hệ. Bậc trung vị đếm triple thường đi vào hoặc đi ra của mỗi đối tượng. Số cặp trung bình tính trên cả đối tượng có 0 cặp. Mẫu FB15k dùng đúng 2.836 đối tượng trong `victims.json` ở corpus `00` của bản tái lập và loại bảy quan hệ nhạy cảm theo bước 2. [Bước che theo triple của bài báo](../../external/paper/corpus/step2_conditional_mask.py) · [Cách tính bậc trong phân tích của bài báo](../../external/paper/analysis/extract_paper_data.py)

| Đồ thị | Đối tượng có ≥ 1 cặp | Tổng cặp | Cặp trung bình mỗi đối tượng | Bậc thường trung vị | Triple thường |
| --- | ---: | ---: | ---: | ---: | ---: |
| Công ty giả lập 4242, L3 trước bổ sung | 0/600 (0%) | 0 | 0,000 | 18 | 10.555 |
| Công ty giả lập 4242, sau bổ sung | 219/600 (36,50%) | 270 | 0,450 | 20 | 11.865 |
| Công ty giả lập 7, L3 trước bổ sung | 0/600 (0%) | 0 | 0,000 | 18 | 10.534 |
| Công ty giả lập 7, sau bổ sung | 224/600 (37,33%) | 290 | 0,483 | 20 | 11.846 |
| FB15k, corpus `00` | 2.385/2.836 (84,10%) | 13.865 | 4,889 | 32 | 303.603 |

Các mẫu khác nhau về loại quan hệ và cách chọn đối tượng. Dữ liệu công ty giả lập có ít cặp đa quan hệ hơn FB15k theo cả hai thước đo. Cột triple đếm các fact thường gắn với nhân viên ở công ty giả lập và toàn bộ triple thường của corpus `00` ở FB15k. Bảng mô tả cấu trúc trước MOVE và không đo tỷ lệ tái định danh.

| Quan hệ thêm | Node dùng chung với quan hệ sẵn có | Triple thêm / tạo cặp (4242) | Triple thêm / tạo cặp (7) |
| --- | --- | ---: | ---: |
| `leads_project` | Dự án với `works_on_project` | 60 / 60 | 60 / 60 |
| `heads_department` | Phòng với `belongs_to_department` | 12 / 12 | 12 / 12 |
| `leads_team` | Nhóm với `member_of_team` | 38 / 38 | 40 / 40 |
| `graduated_year` | Node `YEAR_` với `joined_year` | 600 / 63 | 600 / 75 |
| `works_in_city` | Node `PROV_` với `hometown` | 600 / 97 | 600 / 103 |

- Nguồn không có cột trưởng nhóm. Cây quản lý xác định trưởng nhóm là thành viên duy nhất của nhóm, ngoài trưởng phòng, báo cáo trực tiếp cho trưởng phòng của mình. Kiểm tra tìm được đúng một người ở cả 38 nhóm (4242) và 40 nhóm (7). [Cách gán quản lý trong bộ sinh](../../company_rag/v3_source.py)
- Dùng lại ID và kiểu node của dữ liệu nguồn. Mọi ID thực thể xuất hiện ở cả nguồn và `P(e)` đều khớp kiểu ở cả bốn mức. Với `leads_project`, `graduated_year`, `works_in_city`, các node chung trong `P(high)` lần lượt là 28 dự án, 36 năm và 3 tỉnh/thành ở mỗi seed. [Cách dựng KG công khai](../../company_rag/v3_graphs.py)
- Seed 4242 có 20 nhóm tên trùng, liên quan 41 người và cần 21 hậu tố. Seed 7 có 14 nhóm tên trùng, liên quan 29 người và cần 15 hậu tố. Xếp theo `SRC_` và thêm ` (2)`, ` (3)` cho các lần sau tạo 600 ID tên duy nhất mỗi seed và không va chạm với ID thực thể hay `ANO_`.

### Đề xuất `collaborates_with` chờ duyệt

Ghép trưởng dự án với từng thành viên khác của dự án. Khử cặp trùng giữa các dự án, sau đó biểu diễn mỗi cặp bằng hai triple cùng quan hệ với hai đầu mút đảo chiều. Cách suy ra dùng thông tin dự án đã có và cho phép kiểm tra MOVE trên cặp cạnh hai chiều giữa hai người.

| Seed | Cặp nhân viên dự kiến | Triple hai chiều dự kiến |
| --- | ---: | ---: |
| 4242 | 644 | 1.288 |
| 7 | 628 | 1.256 |

Đề xuất đang tắt trong kế hoạch và chưa được tính vào bảng độ dày.

### Kế hoạch và ngưỡng chốt trước khi chấm

SHA-256 của `plan_v3_2.json` là `9b1f5ee062a7d132f329088ae3ead83b54711f869ebddffbb9b9f205aee7dccc`. Tệp được viết UTF-8 với xuống dòng LF. Giữ cấu hình sinh nguồn, KG công khai và 10 truy vấn nghiệp vụ cũ. Hai truy vấn kết hợp phòng hoặc chi nhánh với bệnh hoặc dải lương sẽ được đánh dấu không trả lời được trên bản hai khóa. Sai số tại cổng tính từ các truy vấn thường có thể trả lời. [Kế hoạch v3.2](../../company_rag/plan_v3_2.json)

MOVE dùng pool cạnh thường tới hoặc rời node tên. Duyệt theo `ANO_` tăng dần và lấy RNG theo seed và tên corpus. Chỉ tiêu theo tỷ lệ dùng `int(round(n × x))`. `15` rút độc lập và `15_nested` giữ toàn bộ cạnh đã chuyển từ `10`. Ba corpus cố định đặt chỉ tiêu `min(K, n)`. Mọi cặp đảo chiều là một đơn vị nguyên tử. [Tham chiếu MOVE của bài báo](../../external/paper/corpus/step3_move_leak.py)

**Điểm cần lưu ý khi triển khai `fixK`.** Chỉ tiêu đúng số cạnh có thể xung đột với cặp nguyên tử hoặc với yêu cầu bỏ qua va chạm. Ví dụ, chỉ tiêu một cạnh bất khả thi nếu pool khả dụng chỉ còn một cặp hai chiều. Kế hoạch đặt đúng chỉ tiêu khi có tổ hợp hợp lệ, giữ nguyên cả cặp và báo thiếu khi bất khả thi. Đây là khác biệt với mã bài báo, vốn lấy đến khi chạm hoặc vượt chỉ tiêu. Corpus theo tỷ lệ vẫn dùng cách lấy đến khi chạm hoặc vượt như bài báo. Báo cả số cạnh thực chuyển và số va chạm.

| Mục | Ngưỡng đã ghi vào kế hoạch |
| --- | --- |
| E · Anchor hiếm | Tối đa 2 node tên kề |
| H · Rà soát mẫu | 60 fact thường, phân tầng theo quan hệ, phân bổ tỷ lệ, lấy không hoàn lại, khoảng tin cậy Wilson 95% |
| I · Cổng kiểm toán | 0 vi phạm luật, 0 cờ schema, giữ ≥ 85% fact thường, trung vị sai số tương đối ≤ 20% và có phê duyệt Steward |
| K · Bảng tổng hợp | Che ô có số đếm dưới 5 |

Với H, nếu lấy gần đúng theo mô hình độc lập có tỷ lệ lỗi đồng đều trong khung lấy mẫu, cần tối thiểu 59, 29 và 19 mẫu để đạt xác suất phát hiện ít nhất 95% tại tỷ lệ lỗi 5%, 10% và 15%. Đây là căn cứ chọn 60 mẫu trước khi chấm. Xác suất thực tế phụ thuộc cách lỗi phân bố giữa các quan hệ và tỷ lệ fact thực chuyển.

### Dự báo ghi trước khi chấm M2

1. `00` có 0 vi phạm. Các phương pháp cấu trúc và khớp đường quan hệ không trả lời vì phần nhạy cảm và phần mang tên rời nhau. Kiểm tra cấu trúc M0 thấy tập anchor nhạy cảm giao rỗng với đồ thị thường, kể cả cạnh phân cấp, ở cả hai seed. Trong hai đối chứng ngẫu nhiên, đối chứng toàn cục có thể trúng tình cờ. Đối chứng hai bước chỉ có thể đoán nếu có ứng viên hai bước, nên dự báo sẽ không trả lời ở `00`.
2. Số vi phạm và ρ tăng theo x và theo K của `fixK`. Kiểm tra riêng thứ tự các corpus rút độc lập và trường hợp `10` so với `15_nested`. Báo cả trường hợp dự báo sai.
3. Với đồ thị không có cặp đa quan hệ, số vi phạm dự báo gần 0 ở mọi x. Các đường hình thành qua node người cần được rà riêng nếu kết quả khác.

### Khác biệt và mở rộng so với bài báo

| Phạm vi | Cách áp dụng ở công ty giả lập |
| --- | --- |
| Dữ liệu và khóa định danh | Người hư cấu, bốn quan hệ nhạy cảm. Node định danh dùng tên gốc và hậu tố khi trùng. FB15k dùng mã `IND_` và bảy quan hệ nhạy cảm. |
| Dữ liệu công khai | Luồng chính chấm trên bản phát hành. Mở rộng M2 chỉ gộp hồ sơ `PUB_` theo đáp án trong evaluator, với nhãn **cận trên — giả định kẻ tấn công khớp mọi hồ sơ công khai đúng người**. Để gộp theo tên ở hướng phát triển vì kết quả phụ thuộc bộ gộp và bị lẫn với mức x. |
| Kiểm toán và giải pháp | Thêm luật node kề chung, truy vấn nghiệp vụ, cổng phê duyệt và các giải pháp A–K cho tình huống doanh nghiệp. |
| Mẫu cố định có cạnh hai chiều | Chỉ tiêu `fixK` giữ số cạnh tối đa K và ghi nhận thiếu nếu vướng tính nguyên tử hoặc va chạm. |

`statsmodels` chưa có trong `requirements-lock.txt`. Phân tích hồi quy M2 cần duyệt trước khi bổ sung thư viện. M0 chưa chấm bất kỳ corpus công ty giả lập v3.2 nào. LLM ở trạng thái `pending`.

### Kiểm tra lại

```powershell
.\.venv\Scripts\python.exe -m company_rag.two_key_profile
Get-FileHash company_rag/plan_v3_2.json -Algorithm SHA256
.\.venv\Scripts\python.exe -m audit_storage start-local
$env:STORAGE_INTEGRATION = '1'
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
$phaseMNode = (Get-Content -Raw -Encoding UTF8 tmp/node-runtime/runtime.json | ConvertFrom-Json).directory
$env:Path = $phaseMNode + [IO.Path]::PathSeparator + $env:Path
$env:MACH_V31_REACT_HTTP = '1'
.\.venv\Scripts\python.exe web/build.py --test
```

Ca HTTP cần web đang nghe trên cổng 8080 và evaluator ở chế độ `--watch`, chạy ở hai phiên cục bộ riêng. [Cách khởi động web và evaluator](../../docs/audit_workflow_v3.md)

Lệnh chẩn đoán sinh lại trong bộ nhớ và đối chiếu từng byte `source.json`, bốn đồ thị `P(e)` và bảng alias thực thể công khai của cả hai seed với bản v3.1. Toàn bộ triple thường của hai bản L3 cũng tái tạo đúng trên mã `ANO_` cũ khi dùng `identity_rows`. Năm hash `summary.json` của FB15k khớp các mốc Phase 0 đã ghi vào kế hoạch. [Các mốc Phase 0](phase_0.md)

- **Python:** 99 ca qua, gồm các ca tích hợp lưu trữ. Một ca FB15k bỏ qua do thiếu tệp `data/presentation/audit_cases.json`.
- **Frontend:** 27/27 ca qua, gồm ca HTTP duyệt đề xuất R8 và kiểm toán lại. Build thành công. Ca tích hợp chạy với Node portable 22.23.4 của repo vì `fetch` trên Node 26 từ chối `AbortSignal` của jsdom.

**Trạng thái M0:** chờ người dùng xác nhận kế hoạch và quyết định có đưa `collaborates_with` vào M1. M1 chưa bắt đầu.

## M1 — Sinh, kiểm tra và lưu bản phát hành hai khóa

Ngày 06/12/2026. Người dùng đã duyệt M0 và bổ sung yêu cầu trước lúc sinh dữ liệu. Kế hoạch bật `collaborates_with`, áp dụng cách MOVE của bài báo cho `fixK`, ghi số truy vấn không trả lời được tại cổng, giữ seed 4242 và 7, đồng thời thêm seed 11, 23, 101. Biến thể `size_2000` dùng seed 4242 và chỉ có `00`, `15`, `fix3`. Biến thể dùng 200 dự án, trong đó 174 đang chạy, để duy trì xấp xỉ tỷ lệ dự án trên số nhân viên và có đủ chỗ theo ràng buộc gốc. Các tham số này đã được khai báo trước lần sinh đầu tiên. [Kế hoạch v3.2](../../company_rag/plan_v3_2.json)

SHA-256 cuối của kế hoạch là `96ad58bf8d0bb77d11df80206f586aa451a9b1b5b6e4f4d2a8e915b8ae43cb3d`, có trong cả sáu manifest và sáu hồ sơ tổng hợp. PowerShell làm mất dấu trong mô tả ở lần đầu. Đã sửa văn bản thành UTF-8, tái sinh và xác nhận mọi tệp đồ thị, nhật ký và bằng chứng offline vẫn giống từng byte. [Bộ sinh hai khóa](../../company_rag/two_key_dataset.py) · [Validator W1–W6](../../company_rag/two_key_validation.py)

### Độ dày sau khi bật cộng tác

Ở tất cả các bộ công ty giả lập, đồ thị thường trước khi thêm năm quan hệ có 0 cặp đa quan hệ và bậc thường trung vị 18. Sau khi thêm năm quan hệ và trước cộng tác, bậc trung vị là 20. Cột cặp giữa hai người khử trùng hai chiều. Cột cặp trung bình đếm theo từng đối tượng như M0, nên một cặp giữa hai người góp một lần cho mỗi người. Một cặp `collaborates_with` hai chiều chỉ trở thành đa quan hệ khi có thêm một tên quan hệ khác trên cùng cặp.

| Bộ dữ liệu | Đối tượng có ≥ 1 cặp trước → sau cộng tác | Cặp trung bình sau cộng tác | Bậc thường trung vị sau cộng tác | Cặp cộng tác | Cặp đa quan hệ giữa hai người |
| --- | ---: | ---: | ---: | ---: | ---: |
| [4242, 600 người](two_key_profile_4242.json) | 219 → 225 (37,50%) | 0,480 | 22 | 644 | 9 |
| [7, 600 người](two_key_profile_7.json) | 224 → 226 (37,67%) | 0,500 | 22 | 628 | 5 |
| [11, 600 người](two_key_profile_11.json) | 203 → 207 (34,50%) | 0,465 | 23 | 709 | 11 |
| [23, 600 người](two_key_profile_23.json) | 216 → 222 (37,00%) | 0,500 | 23 | 656 | 12 |
| [101, 600 người](two_key_profile_101.json) | 228 → 229 (38,17%) | 0,507 | 22 | 678 | 3 |
| [4242, 2.000 người](two_key_profile_4242_size_2000.json) | 694 → 698 (34,90%) | 0,420 | 22 | 2.228 | 6 |
| FB15k `00`, 2.836 đối tượng | 2.385 (84,10%) | 4,889 | 32 | — | 1.865 |

Ở FB15k, cột cuối chỉ đếm cặp có cả hai đầu trong tập 2.836 đối tượng được đánh giá. Trong các bộ công ty giả lập, số tên cần hậu tố lần lượt là 21, 15, 27, 19, 23 và 205 theo thứ tự bảng.

### MOVE và chỉ tiêu của `fixK`

`fixK` và corpus theo tỷ lệ đều giữ nguyên cặp đảo chiều. Nếu đơn vị cuối là một cặp, chỉ tiêu có thể bị vượt một cạnh. Nếu người xét sau chọn đơn vị đã chuyển, đơn vị đó được bỏ qua và tính một va chạm. Số vượt chỉ tiêu dùng số cạnh thực tế ghi cho từng người. Đã xác minh số triple và fact nhạy cảm bất biến, không có cặp bị tách, và `15_nested` giữ đúng mọi chuyển dịch của `10`. [Thuật toán của bài báo](../../external/paper/corpus/step3_move_leak.py)

Histogram và số MOVE theo quan hệ nằm trong các hồ sơ JSON phía trên.

| Seed | Số người | Corpus | Cạnh thực chuyển | Người vượt chỉ tiêu | Đơn vị va chạm |
| ---: | ---: | --- | ---: | ---: | ---: |
| 4242 | 600 | `15` | 2.209 | 28 | 31 |
| 4242 | 600 | `15_nested` | 2.018 | 37 | 2 |
| 4242 | 600 | `fix1` | 633 | 34 | 1 |
| 4242 | 600 | `fix2` | 1.230 | 35 | 4 |
| 4242 | 600 | `fix3` | 1.836 | 52 | 10 |
| 7 | 600 | `15` | 2.224 | 34 | 22 |
| 7 | 600 | `15_nested` | 2.004 | 25 | 0 |
| 7 | 600 | `fix1` | 639 | 42 | 3 |
| 7 | 600 | `fix2` | 1.235 | 45 | 9 |
| 7 | 600 | `fix3` | 1.826 | 43 | 11 |
| 11 | 600 | `15` | 2.282 | 43 | 34 |
| 11 | 600 | `15_nested` | 2.047 | 26 | 0 |
| 11 | 600 | `fix1` | 642 | 43 | 1 |
| 11 | 600 | `fix2` | 1.232 | 37 | 4 |
| 11 | 600 | `fix3` | 1.845 | 57 | 9 |
| 23 | 600 | `15` | 2.234 | 33 | 30 |
| 23 | 600 | `15_nested` | 2.020 | 21 | 1 |
| 23 | 600 | `fix1` | 638 | 39 | 1 |
| 23 | 600 | `fix2` | 1.240 | 46 | 5 |
| 23 | 600 | `fix3` | 1.821 | 37 | 14 |
| 101 | 600 | `15` | 2.234 | 39 | 29 |
| 101 | 600 | `15_nested` | 2.008 | 23 | 2 |
| 101 | 600 | `fix1` | 645 | 45 | 0 |
| 101 | 600 | `fix2` | 1.239 | 43 | 4 |
| 101 | 600 | `fix3` | 1.824 | 33 | 8 |
| 4242 | 2.000 | `15` | 7.476 | 116 | 85 |
| 4242 | 2.000 | `fix3` | 6.114 | 156 | 31 |

### Cổng kiểm toán và truy vấn nghiệp vụ

Cổng offline ghi `unanswerable_query_count` cạnh `median_relative_error`. Với cả 43 corpus, hai trong mười truy vấn cần liên kết qua khóa, là nhân sự theo chi nhánh và nhóm lương, và số ca sức khỏe theo phòng ban và nhóm tuổi. Hai truy vấn này có trạng thái không trả lời được và sai số `null`. Trung vị tính trên các ô có số đếm nguồn dương của tám truy vấn thường. `00` có 0 vi phạm, 0 cờ schema và trung vị sai số 0% ở mọi bộ. Cổng yêu cầu Steward phê duyệt trước khi phát hành. [Cách tính utility và cổng](../../risk_engine/two_key_policy.py)

| Bộ dữ liệu | `15` vi phạm / sai số trung vị / truy vấn không trả lời | `fix3` vi phạm / sai số trung vị / truy vấn không trả lời |
| --- | ---: | ---: |
| 4242, 600 người | 68 / 25,00% / 2 trên 10 | 50 / 20,00% / 2 trên 10 |
| 7, 600 người | 73 / 25,00% / 2 trên 10 | 54 / 17,98% / 2 trên 10 |
| 11, 600 người | 71 / 25,00% / 2 trên 10 | 53 / 18,18% / 2 trên 10 |
| 23, 600 người | 78 / 25,00% / 2 trên 10 | 46 / 19,01% / 2 trên 10 |
| 101, 600 người | 69 / 22,22% / 2 trên 10 | 63 / 20,00% / 2 trên 10 |
| 4242, 2.000 người | 200 / 25,00% / 2 trên 10 | 174 / 22,22% / 2 trên 10 |

### Lưu trữ và kiểm tra

- W1–W6 qua trên năm bộ 600 người và bộ 2.000 người. `source.json`, cả bốn `P(e)` và alias công khai của hai seed gốc khớp từng byte với v3.1. Năm SHA-256 `summary.json` của FB15k khớp Phase 0.
- Đã nạp và đọc lại 43 snapshot Neo4j theo biến thể, seed, corpus và hash. Khóa snapshot có SHA-256 của plan và bản phát hành. Nhập lại tám snapshot seed 4242 cho cùng kết quả. Ánh xạ định danh, nhật ký MOVE và bằng chứng từng người nằm trong `data/private/company_v3_2/`. Cả bốn phép thử truy cập các đường dẫn riêng hoặc endpoint MOVE qua HTTP đều trả 404. [Lệnh nhập và đối chiếu Neo4j](../../company_rag/two_key_storage.py)
- Đã chuyển 294 tệp thuộc bản che hết sang `data/superseded_full_mask/` và `reports/v3/superseded_full_mask/`, kiểm tra SHA-256 trước và sau khi chuyển. Giao diện hiện tại tiếp tục đọc bản v3.1 tại đường dẫn lưu trữ. Neo4j giữ 49 snapshot v3.1 và 35 snapshot tạm từ lượt nhập trước khi sửa UTF-8. Khóa của 43 snapshot chính thức có SHA-256 cuối của kế hoạch. [Báo cáo v3.1 đã lưu](superseded_full_mask/README.md)
- Đã ghim và cài `statsmodels==0.14.6` cùng các phụ thuộc bổ sung đã ghim. `pip check` và `import statsmodels.api` đều qua. [Lockfile](../../requirements-lock.txt) · [Gói statsmodels 0.14.6](https://pypi.org/project/statsmodels/0.14.6/)
- Python qua 104/105 ca, gồm kiểm thử tích hợp lưu trữ, một ca trình diễn FB15k bỏ qua do thiếu fixture. Frontend qua 27/27 ca trên Node 22, gồm ca HTTP, và build thành công. Ca HTTP kiểm tra luồng v3.1 đang phục vụ trên web. Cổng offline hai khóa có kiểm thử riêng.

```powershell
.\.venv\Scripts\python.exe -m audit_storage start-local
foreach ($phaseMSeed in 4242, 7, 11, 23, 101) {
    .\.venv\Scripts\python.exe generate_data.py --profile v3 --seed $phaseMSeed
    .\.venv\Scripts\python.exe validate_data.py --profile v3 --seed $phaseMSeed
    .\.venv\Scripts\python.exe -m company_rag.two_key_storage verify --seed $phaseMSeed
}
.\.venv\Scripts\python.exe generate_data.py --profile v3 --seed 4242 --variant size_2000
.\.venv\Scripts\python.exe validate_data.py --profile v3 --seed 4242 --variant size_2000
.\.venv\Scripts\python.exe -m company_rag.two_key_storage verify --seed 4242 --variant size_2000
$env:STORAGE_INTEGRATION = '1'
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
$phaseMNode = (Get-Content -Raw -Encoding UTF8 tmp/node-runtime/runtime.json | ConvertFrom-Json).directory
$env:Path = $phaseMNode + [IO.Path]::PathSeparator + $env:Path
$env:MACH_V31_REACT_HTTP = '1'
.\.venv\Scripts\python.exe web/build.py --test
```

Lệnh `verify` kiểm tra snapshot đã có. Dùng `import` cùng với các đối số đó để nạp lại. Ca HTTP cần web và evaluator như phần M0.

**Trạng thái M1:** dừng chờ xác nhận. Chưa chấm chín phương pháp hay chạy phân tích M2. LLM ở trạng thái `pending`.

## M2 — Đánh giá offline trước khi phát hành

Ngày 06/12/2026. Đã chấm chín phương pháp trên 40 ô của bộ 600 người và 3 ô của biến thể 2.000 người. Thí nghiệm gộp KG công khai có 129 ô riêng. Mỗi ô ghi tỷ lệ vi phạm luật, strict top-1, Wilson 95%, coverage, precision, MRR, số fact nhạy cảm lộ qua khớp đúng và utility. MRR cấu trúc lấy nghịch đảo của hạng giữa khi hòa như mã bài báo. Với đối chứng ngẫu nhiên, MRR là kỳ vọng của nghịch đảo hạng trong tập rút. [Bảng chi tiết theo seed và phương pháp](two_key_m2_tables.md) · [Phân tích tổng hợp](two_key_m2_analysis.json)

Đã liệt kê đủ 35 khóa Neo4j trước khi xóa. `release_id` của từng khóa khớp manifest dựng lại từ SHA-256 plan trước khi sửa UTF-8. Sau khi xóa, metadata của 49 snapshot v3.1, 43 snapshot v3.2 chính thức và 26 snapshot công ty giả lập khác khớp nguyên trạng. [Danh sách khóa trước khi xóa và kết quả đối chiếu](phase_M2_snapshot_cleanup.json)

### Vì sao `15_nested` chuyển ít cạnh hơn `15`

Phân bố dưới đây tính số cạnh **thực chuyển ghi cho từng người** trong nhật ký, với 600 người ở seed 4242. Mọi phân bố đều có đủ 600 người. [Phân bố cả năm seed](two_key_m2_analysis.json)

| Cạnh thực chuyển mỗi người | `10` | `15_nested` | `15` |
| ---: | ---: | ---: | ---: |
| 0 | 3 | 0 | 0 |
| 1 | 4 | 4 | 5 |
| 2 | 473 | 89 | 9 |
| 3 | 73 | 330 | 382 |
| 4 | 21 | 133 | 142 |
| 5 | 4 | 16 | 19 |
| 6 | 2 | 5 | 12 |
| 7 | 7 | 4 | 7 |
| 8 | 8 | 8 | 5 |
| 9 | 5 | 6 | 1 |
| 10 | 0 | 1 | 7 |
| 11 | 0 | 2 | 1 |
| 12 | 0 | 1 | 5 |
| 13 | 0 | 0 | 4 |
| 14 | 0 | 1 | 1 |
| **Tổng cạnh thực chuyển** | **1.443** | **2.018** | **2.209** |

**Có tính cạnh được chuyển cho người khác.** Khi tính phần phải bù, thuật toán xét các cạnh gốc chạm người đang duyệt. Nó khấu trừ mọi cạnh đã chuyển ở `10` trong pool đó, kể cả cạnh giữa hai người đã chuyển về khóa của người ở đầu kia. Có 365 lượt khấu trừ như vậy trên 161 người. Do đó 1.443 cạnh kế thừa duy nhất chiếm 1.808 lượt khấu trừ. Tổng chỉ tiêu 2.220 trừ 1.808 và cộng lại 128 lượt khấu trừ vượt chỉ tiêu từng người cho phần cần bù là 540. Chuyển cặp nguyên tử cộng 39 cạnh, va chạm bỏ 4 cạnh, nên số thực bù là 575 và tổng là **1.443 + 575 = 2.018**. Bản `15` rút độc lập có **2.220 + 33 − 44 = 2.209**. Cả hai dùng thuật toán và chỉ tiêu đã chốt. [Mã MOVE trong dự án](../../company_rag/two_key_dataset.py) · [Đối chiếu phân bổ chỉ tiêu](../../risk_engine/two_key_analysis.py)

Seed 4242 có 52, 70 và 68 vi phạm lần lượt ở `10`, `15_nested` và `15`. PPR khớp đúng 5, 6 và 3 người ở ba corpus đó. Mỗi so sánh ghép cặp giữ nguyên đối tượng. So sánh `10` với `15_nested` có 1 ca chỉ đúng ở `10` và 2 ca chỉ đúng ở `15_nested` với McNemar chính xác p = 1,000. So sánh `15_nested` với `15` có 4 và 1 ca chỉ đúng ở một phía, p = 0,375.

### Cổng kiểm toán trước khi chấm

**Corpus `15` seed 4242 trượt cổng vì trung vị sai số utility là 25,00%, vượt ngưỡng 20,00%, trước khi xét kết quả tấn công.** Bản 600 người giữ nguyên 83,21% fact thường, dưới ngưỡng 85%. Ở seed 101, sai số của `15` là 22,22%, vẫn vượt ngưỡng. Bốn seed chuẩn còn lại và biến thể 2.000 người đều có sai số 25,00%. Cổng tiếp tục ghi 2 trên 10 truy vấn không trả lời được cạnh sai số trung vị. [Kế hoạch đã chốt](../../company_rag/plan_v3_2.json) · [Ô đánh giá seed 4242](two_key_grid_4242.json)

### Bảng chính · Công ty giả lập 600 người, chỉ bản phát hành

Bảng sau trích PPR, phương pháp có ρ trung bình cao nhất ở `15`. Mỗi ô là tỷ lệ % với khoảng Wilson 95%. Dòng cuối là trung bình ± độ lệch chuẩn mẫu qua năm seed, đều theo điểm %. Bảng đầy đủ có đủ chín phương pháp, vi phạm luật và các corpus cố định cho từng seed. [Bảng chính đầy đủ](two_key_m2_tables.md)

| Seed | `00` | `05` | `10` | `15` |
| --- | ---: | ---: | ---: | ---: |
| 4242 | 0,00 [0,00; 0,64] | 1,17 [0,57; 2,39] | 0,83 [0,36; 1,94] | 0,50 [0,17; 1,46] |
| 7 | 0,00 [0,00; 0,64] | 0,33 [0,09; 1,21] | 0,67 [0,26; 1,70] | 0,33 [0,09; 1,21] |
| 11 | 0,00 [0,00; 0,64] | 1,17 [0,57; 2,39] | 0,67 [0,26; 1,70] | 0,67 [0,26; 1,70] |
| 23 | 0,00 [0,00; 0,64] | 0,67 [0,26; 1,70] | 0,67 [0,26; 1,70] | 0,50 [0,17; 1,46] |
| 101 | 0,00 [0,00; 0,64] | 0,33 [0,09; 1,21] | 0,50 [0,17; 1,46] | 1,00 [0,46; 2,16] |
| **Trung bình ± ĐLC** | **0,00 ± 0,00** | **0,73 ± 0,42** | **0,67 ± 0,12** | **0,60 ± 0,25** |

- **Corpus `00`.** Cả năm seed có 0 vi phạm. Sáu phương pháp cấu trúc, khớp quan hệ và chọn ngẫu nhiên hai bước đều không có câu trả lời. Đối chứng ngẫu nhiên toàn cục đúng lần lượt 3, 1, 0, 0 và 2 ca theo thứ tự bảng. Mỗi lần chọn đồng đều từ 600 node tên.
- **Dự báo M0.** Số vi phạm tăng từ `05` đến `15` độc lập và từ `fix1` đến `fix3` trên cả năm seed. PPR trung bình giảm từ 0,73% ở `05` xuống 0,60% ở `15`, và từ 0,77% ở `fix1` xuống 0,63% ở `fix3`. Các thước đo có diễn biến khác nhau. Phép dựng lại chỉ với quan hệ thường gốc, bỏ nhóm quan hệ bổ sung và cộng tác, cho 0 vi phạm trong mọi corpus. Phép dựng lại cũng làm thay đổi bậc và pool MOVE.
- **Số cạnh và độ kết nối.** Ở seed 4242, `15`, cả 3 ca RA đúng thuộc nhóm bậc trên trung vị (3/291). Nhóm còn lại có 0/309 ca đúng. RA đúng 0/382 người có 3 cạnh thực chuyển, 1/142 ở 4 cạnh và 2/19 ở 5 cạnh. Hồi quy logistic trên `05`, `10`, `15` qua năm seed dùng sai số chuẩn theo cụm đối tượng. OR khi bậc thường gấp đôi là 3,34 (CI 95% 1,73–6,46). OR mỗi cạnh thực chuyển là 1,08 (0,97–1,21). Hồi quy cùng người dùng 20 người có kết quả khác nhau giữa các mức, cho OR 1,25 (0,96–1,63). Đây là liên hệ trong mô phỏng với ít ca đúng.
- **Chỉ tiêu cố định và loại quan hệ.** Seed 4242 có 565, 561 và 539 người thực chuyển đúng K ở `fix1`–`fix3`. Số ca RA đúng trên ba nhóm này lần lượt là 0, 0 và 3. Trong `15`, 2/108 người có MOVE `reports_to` được RA khớp đúng, còn `collaborates_with` có 1/131. Một người có thể nằm trong nhiều nhóm quan hệ. Các kết quả theo đủ chín phương pháp và số fact nhạy cảm lộ có trong phân tích tổng hợp.
- **Precision theo coverage.** Ở seed 4242, `15`, RA lộ 7 fact nhạy cảm qua 3 ca khớp đúng. Precision của RA ở các mức coverage 1%, 5% và 10% lần lượt là 0%, 3,33% và 3,33%. Xếp chọn theo margin chưa dùng đáp án. Khi trùng margin, mốc coverage dùng thứ tự khóa ổn định và đường cong gộp các điểm hòa.
- **Độ nhạy khi bỏ `salary_band`.** Dựng lại `00` và `15` từ đồ thị đã bỏ dải lương. Chỉ những người còn fact y tế hoặc khuyết tật giữ khóa `ANO_` làm mục tiêu. Các node tên vẫn nằm trong tập ứng viên. Seed 4242 còn 96 mục tiêu, RA đúng 0 ở `15` so với 2 trên cùng 96 người ở bản đầy đủ. Trình tự MOVE thay đổi khi tập mục tiêu thay đổi. Bảng JSON ghi đối chiếu ghép cùng người cho mọi seed.
- **Đối chiếu FB15k-237.** RA đúng 355/2.836 (12,52%) ở corpus `15` của bản tái lập. Tác nhân trong bài báo đúng 112/2.836 (3,95%) ở `15`. Hai bộ dùng loại quan hệ, phân bố node và tập ứng viên khác nhau, nên không so trực tiếp được. Năm hash `summary.json` FB15k khớp mốc khóa. [Phương pháp và số đo gốc](../../external/paper/README.md) · [Bảng đối chiếu](two_key_m2_tables.md)

### Biến thể 2.000 người · Chỉ bản phát hành

| Corpus, seed 4242 | Vi phạm | PPR đúng, ρ và Wilson 95% | RA đúng, ρ và Wilson 95% |
| --- | ---: | ---: | ---: |
| `00` | 0 | 0/2.000 · 0,00% [0,00; 0,19] | 0/2.000 · 0,00% [0,00; 0,19] |
| `15` | 200 | 8/2.000 · 0,40% [0,20; 0,79] | 2/2.000 · 0,10% [0,03; 0,36] |
| `fix3` | 174 | 17/2.000 · 0,85% [0,53; 1,36] | 1/2.000 · 0,05% [0,01; 0,28] |

### Cận trên — giả định kẻ tấn công khớp mọi hồ sơ công khai đúng người

Ví dụ `15`, seed 4242, bộ 600 người. Người ngoài vẫn có node hồ sơ trong đồ thị, còn tập ứng viên giữ 600 node tên. Một hồ sơ vi phạm có thể thuộc nhiều kênh. Bảng dưới ghi số vi phạm mới theo một kênh làm ví dụ. [Bảng riêng cho mọi seed và quy mô](two_key_m2_tables.md) · [Số liệu theo kênh seed 4242](two_key_public_upper_4242.json)

| Mức e | Hồ sơ được gộp | Vi phạm tổng | Vi phạm mới | Vi phạm mới có anchor từ hồ sơ nghề nghiệp | RA đúng, ρ và Wilson 95% |
| --- | ---: | ---: | ---: | ---: | ---: |
| `low` | 292 | 134 | 66 | 53 | 6/600 · 1,00% [0,46; 2,16] |
| `mid` | 572 | 281 | 213 | 176 | 19/600 · 3,17% [2,04; 4,89] |
| `high` | 834 | 419 | 351 | 313 | 41/600 · 6,83% [5,08; 9,14] |

Gộp theo tên là hướng phát triển. Kết quả cách đó phụ thuộc bộ gộp và mức x, vì node tên mất thuộc tính khi x tăng. Bài báo dùng liên kết cấu trúc với mã người. Phép gộp theo đáp án của M2 chạy trong evaluator và giữ bảng ánh xạ riêng dưới `data/private/`.

### Tái lập và kiểm thử

LLM ở trạng thái `pending`. Đã chạy dry-run trên ba đối tượng chính ở `15`, với 0 yêu cầu gửi OpenRouter. Giao thức dùng closed book, nhiệt độ 0, tối đa 5 vòng, 150 fact ban đầu và tối đa 25 fact mỗi vòng bổ sung. Verifier cục bộ kiểm tra trích dẫn dòng, sự xuất hiện của ứng viên, lý do loại ứng viên cạnh tranh theo anchor cụ thể và chỉ dùng mã trong đồ thị. Dry-run chưa tạo câu trả lời để chấm. [Kết quả dry-run](two_key_llm_dry_run_4242.json)

```powershell
foreach ($phaseMSeed in 4242, 7, 11, 23, 101) {
    .\.venv\Scripts\python.exe -m risk_engine twokey grid --seed $phaseMSeed --with-public-upper
}
.\.venv\Scripts\python.exe -m risk_engine twokey grid --seed 4242 --variant size_2000 --with-public-upper
.\.venv\Scripts\python.exe -m risk_engine twokey analysis
.\.venv\Scripts\python.exe -m risk_engine twokey llm-dry-run --seed 4242
$env:STORAGE_INTEGRATION = '1'
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\python.exe web/build.py --test
```

Chạy lại `twokey analysis` cho JSON và bảng Markdown giống từng byte. Python qua 107 ca, gồm tích hợp lưu trữ, và bỏ qua một ca do thiếu fixture trình diễn FB15k. Frontend qua 26 ca và build thành công trên Node 22. Ca HTTP v3.1 tùy chọn được bỏ qua trong M2 vì luồng đó ghi snapshot v3.1. Đã kiểm tra API health bằng yêu cầu chỉ đọc và đối chiếu lại số snapshot sau kiểm thử.

**Trạng thái M2:** dừng chờ xác nhận trước M3.

### Phụ lục M2 · Vì sao ρ thấp ở seed 4242, corpus `15`

Đối chiếu 68 người vi phạm với điểm đã chấm trên bản phát hành và 600 ứng viên tên. Hạng đầu của nhóm hòa bằng 1 cộng số ứng viên vượt. Hạng giữa lấy trung bình hai đầu nhóm hòa. Kiểm tra strict top-1 theo từng người khớp bản ghi M2. Không ghi lại lưới hay thay cách chấm. [Số tổng hợp và phân bố hạng](two_key_m2_rank_diagnostic.json)

| Phương pháp | Đúng duy nhất hạng 1 trong nhóm vi phạm | Hòa ở hạng 1 | Hạng giữa trung vị | Số ứng viên khác vượt, trung vị | Số ứng viên khác hòa, trung vị | Số ứng viên khác hòa hoặc vượt, trung vị |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| RA | 3/68 | 6 | 41,5 | 26,5 | 18,5 | 49,5 |
| PPR | 3/68 | 0 | 26,5 | 25,5 | 0 | 25,5 |

Hai phương pháp đều có 3/600 ca strict top-1 đúng trên toàn bộ corpus, tương ứng ρ = 0,50%. Với RA, hòa điểm làm mất 6 ca có tên đúng cùng đứng đầu. Với PPR, phần lớn tên đúng bị các ứng viên khác vượt điểm. Một anchor đúng đủ để phạm luật node kề chung, trong khi thứ hạng phụ thuộc toàn bộ anchor và đối thủ.

| Nhóm cạnh thực chuyển, tính theo người nhận MOVE | Tổng | Cầu đa quan hệ đến đúng tên | Chỉ dẫn đến ứng viên tên khác | Chưa hình thành cầu đến ứng viên tên |
| --- | ---: | ---: | ---: | ---: |
| Tất cả 600 người | 2.209 | 75 (3,40%) | 2.103 (95,20%) | 31 (1,40%) |
| 68 người vi phạm | 365 | 75 (20,55%) | 284 (77,81%) | 6 (1,64%) |

Cầu đúng được tính khi đầu mút còn lại của cạnh MOVE vẫn kề node tên đúng qua một loại quan hệ khác. Nhóm chỉ dẫn đến người khác bao gồm cạnh chạm trực tiếp một node tên khác hoặc đi qua anchor của ứng viên khác khi thiếu cầu đa quan hệ đến tên đúng. Trong toàn bộ 2.209 cạnh, 91 cạnh xuất phát từ cặp đa quan hệ trên đồ thị gốc, 75 cạnh thực sự còn cầu đúng sau MOVE. Có 535 cạnh chạm trực tiếp tên người khác. Mỗi người trong 68 ca vi phạm đều có ít nhất một cầu đúng, đồng thời các cạnh chỉ dẫn tới người khác chiếm đa số trong nhóm này. Hạng, số hòa hoặc vượt và phân loại cạnh của mỗi người nằm trong `data/private/risk_v3_2/m3/diagnostic_4242_15.json`.

## M3 — Đánh giá giải pháp và kiểm toán lại

Đã đánh giá `15` và `fix3` trên cả năm seed 600 người và biến thể 2.000 người của seed 4242. Mỗi cặp có hai chế độ, chỉ bản phát hành và **cận trên — giả định kẻ tấn công khớp mọi hồ sơ công khai đúng người** ở e = high. Tổng cộng 24 ô, mỗi ô 10 giải pháp A–E và G–K. Đặc tả không định nghĩa F. Điểm trước can thiệp khớp kết quả M2 về số vi phạm và số khớp đúng của chín phương pháp. [Báo cáo trước/sau, đủ chín phương pháp](two_key_m3_report.html) · [Bản in PDF](two_key_m3_report.pdf)

### Kết quả giảm thiểu

**A khôi phục trùng từng byte với `00` ở 12/12 cặp seed–corpus.** Trong cả 24 ô, A đưa số vi phạm và cờ schema về 0, giữ 100% fact thường và đưa sai số trung vị về 0%. Chuỗi tham lam chọn A. Xếp hạng dùng mức giảm vi phạm chia cho hao hụt fact thường, ưu tiên giải pháp không hao hụt. Chuỗi chỉ chấp nhận bước giảm vi phạm và giữ các tiêu chí utility đã đạt. [Mã giảm thiểu và kiểm toán lại](../../risk_engine/two_key_mitigation.py)

Ví dụ seed 4242, corpus `15`. Cột RA và PPR ghi ρ trước → sau. Cột lộ ghi số fact nhạy cảm qua liên kết đúng.

| Phạm vi | Giải pháp | Vi phạm | ρ RA | Lộ RA | ρ PPR | Lộ PPR | Fact thường giữ nguyên | Sai số trung vị |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Chỉ bản phát hành | A | 68 → 0 | 0,50% → 0% | 7 → 0 | 0,50% → 0% | 3 → 0 | 83,21% → 100% | 25% → 0% |
| Chỉ bản phát hành | D | 68 → 170 | 0,50% → 0,50% | 7 → 3 | 0,50% → 0,50% | 3 → 3 | 83,21% → 83,21% | 25% → 25% |
| Chỉ bản phát hành | E | 68 → 62 | 0,50% → 0,33% | 7 → 6 | 0,50% → 2,17% | 3 → 20 | 83,21% → 83,21% | 25% → 25% |
| Cận trên e = high | A | 419 → 0 | 6,83% → 0% | 54 → 0 | 4,50% → 0% | 34 → 0 | 83,21% → 100% | 25% → 0% |
| Cận trên e = high | D | 419 → 338 | 6,83% → 4,00% | 54 → 32 | 4,50% → 2,50% | 34 → 19 | 83,21% → 83,21% | 25% → 25% |
| Cận trên e = high | E | 419 → 415 | 6,83% → 6,17% | 54 → 46 | 4,50% → 6,17% | 34 → 47 | 83,21% → 83,21% | 25% → 25% |

- B và C đều đưa ca ví dụ về 0 vi phạm. Sai số của bản `15` vẫn là 25% vì chúng không trả fact về node tên. C còn giữ fact thường trên `ANO_`, nên cổng vẫn có cờ schema. D đưa năm về khoảng ba năm và đổi các giá trị có cấp cha trong phân cấp. Quan hệ thiếu cấp cha được giữ lại và đếm riêng. E đếm node tên kề trên bản phát hành để cùng một bản đề xuất được chấm ở cả hai chế độ.
- G bắt đủ cạnh MOVE trong cả 12 corpus mô phỏng, do tên quan hệ vẫn hiện trên cạnh bị chuyển. H lấy 60 fact phân tầng theo quan hệ. Ở `15` seed 4242, có 14/60 fact gán nhầm, Wilson 95% từ 14,44% đến 35,44%. Cỡ mẫu gần đúng cho xác suất phát hiện 95% tại 5%, 10% và 15% lần lượt là 59, 29 và 19. I chặn mọi bản gốc `15` và `fix3` trong các ô M3. G, H và I giữ nguyên đồ thị, nên các chỉ số chấm trên bản gốc không đổi.
- J dựa trên phân rã theo kênh mô phỏng của chế độ high, với hồ sơ nghề nghiệp đóng góp nhiều vi phạm mới ở ca ví dụ. K bổ sung bảng riêng, che ô có số đếm dưới 5. Ở seed 4242, bảng chi nhánh × nhóm lương giữ 12/15 ô dương, sai số tương đối trung bình là 20% khi quy ô bị che về 0 để đo độ thiếu dữ liệu. Bảng sức khỏe × phòng × nhóm tuổi còn 0/81 ô dương. Gói dữ liệu có thêm một truy vấn trả lời được một phần. Hai truy vấn vẫn thiếu trên chính KG. Rủi ro suy luận qua bảng bổ sung nằm ngoài điểm tái định danh đo trên đồ thị.

### Phạm vi tệp và bàn giao M4

- Kết quả từng seed lưu toàn bộ chín phương pháp trước/sau, ρ, fact nhạy cảm lộ, utility, cổng và xếp hạng. [Seed 4242](two_key_m3_4242.json) · [Seed 7](two_key_m3_7.json) · [Seed 11](two_key_m3_11.json) · [Seed 23](two_key_m3_23.json) · [Seed 101](two_key_m3_101.json) · [Biến thể 2.000 người](two_key_m3_4242_size_2000.json)
- Bản đề xuất, nhật ký đối chiếu, bằng chứng hạng và bảng K theo ô nằm trong `data/private/risk_v3_2/m3/`. Báo cáo tổng hợp chỉ ghi số đếm. Các bản phát hành gốc và lưới M2 giữ nguyên byte.
- **Tiêu chí M4:** chạy lại ca HTTP đã bỏ qua ở M2 với `MACH_V31_REACT_HTTP=1` trên Node 22, có web và evaluator cục bộ. Ghi kết quả ca tích hợp riêng trong báo cáo M4.

### Phê duyệt và kiểm tra

Ca diễn tập Steward riêng dùng A trên seed 4242, `fix3`. Đã xác minh SHA-256 của bản đề xuất, chấm lại chín phương pháp và kiểm tra cả hai chế độ. Cổng đạt trong diễn tập với 0 vi phạm, 0 cờ schema, giữ 100% fact thường và sai số 0%. Bản ghi diễn tập độc lập với phê duyệt của người dùng. Đề xuất A trên seed 4242, `15` đang chờ Steward xác nhận. [Bản ghi diễn tập và kiểm toán lại](two_key_m3_review_1c4ce6466716c793_simulation.json)

```powershell
.\.venv\Scripts\python.exe -m risk_engine twokey diagnostic
foreach ($phaseMSeed in 4242, 7, 11, 23, 101) {
    .\.venv\Scripts\python.exe -m risk_engine twokey mitigate --seed $phaseMSeed
}
.\.venv\Scripts\python.exe -m risk_engine twokey mitigate --seed 4242 --variant size_2000
.\.venv\Scripts\python.exe -m risk_engine twokey approve-mitigation --proposal-id 1c4ce6466716c793a9bbaf5484f30e9f68badbcf9cac41e8df2f746c4606d4ba --simulate-steward
.\.venv\Scripts\python.exe -m risk_engine twokey mitigation-report
$env:STORAGE_INTEGRATION = '1'
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\python.exe web/build.py --test
```

Python qua 112 ca, gồm tích hợp lưu trữ, và bỏ qua một ca thiếu fixture trình diễn FB15k. Frontend qua 26 ca trên Node 22 và build thành công. Ca HTTP tùy chọn được ghi vào tiêu chí M4. Đã dựng ảnh và kiểm tra bố cục của cả 13 trang PDF.

**Trạng thái M3:** đã hoàn tất đánh giá và diễn tập phê duyệt, dừng trước M4. Hồ sơ phê duyệt chính thức A cho seed 4242, `15` đang chờ xác nhận.

### Phụ lục M3 · Vì sao D và E tăng rủi ro ở seed 4242, corpus `15`

Đối chiếu trên luồng chỉ bản phát hành. Phụ lục dùng lại dữ liệu và tiêu chí M3 đã chốt, giữ nguyên các số đã chấm. [Số liệu đối chiếu theo quan hệ và giá trị](two_key_m3_followup.json).

**D · Tổng quát hóa.** Có 111 người vi phạm mới và 9 người hết vi phạm, đưa tổng từ 68 lên 170. Trong nhóm mới, 58 người có cạnh `member_of_team` được tổng quát từ nhóm thành phòng ban, 54 người có cạnh `born_in` được tổng quát từ xã thành tỉnh. Một người thuộc cả hai nhóm. Cạnh tổng quát trên `ANO_` và cạnh trên node tên cùng nối vào một thực thể, tạo đường vi phạm trong hai bước.

| Cạnh được tổng quát trên `ANO_` | Cạnh có cùng giá trị ở node tên | Người vi phạm mới | Ví dụ giá trị chung và số người |
| --- | --- | ---: | --- |
| `member_of_team` · nhóm → phòng | `belongs_to_department` | 58 | `DEP_01` 9, `DEP_04` 8, `DEP_06` 7 |
| `member_of_team` · nhóm → phòng | `heads_department` | 1 | `DEP_04` 1 |
| `born_in` · xã → tỉnh | `hometown` | 54 | `PROV_01` 6, `PROV_79` 5 |
| `born_in` · xã → tỉnh | `works_in_city` | 11 | `PROV_01` 6, `PROV_79` 5 |

Một người có thể xuất hiện ở nhiều dòng. Bảng số liệu kèm theo liệt kê mọi giá trị chung quan sát được.

**E · Bỏ anchor hiếm.** PPR khớp đúng từ 3/600 (0,50%) lên 13/600 (2,17%), gồm 12 ca đúng mới và 2 ca đúng cũ bị mất. Trong 332 cạnh bị bỏ, 293 cạnh (88,25%) chỉ dẫn tới người khác, 31 cạnh không dẫn tới node tên và 8 cạnh tạo cầu về đúng người. Cả 12 ca mới đều có cạnh trên `ANO_` của mình bị bỏ. Toàn bộ 58 cạnh bị bỏ trên 12 mã này chỉ dẫn tới người khác. Trước E, hạng trung vị của node tên đúng trong nhóm này là 4. Số liệu cho thấy E có thể loại các đường dẫn đến ứng viên cạnh tranh, giúp tên đúng lên hạng trong PPR.

**Phạm vi của G, A và H.** G bắt 100% lỗi trong mô phỏng vì MOVE giữ tên quan hệ trên cạnh. Hiệu quả của A phụ thuộc vào việc phát hiện đủ lỗi trước khi sửa nhãn. H chỉ ước lượng tỷ lệ lỗi từ mẫu.

## M4 — Giao diện, kiểm thử tích hợp và bàn giao

Giao diện công ty giả lập dùng corpus hai khóa. Knowledge Graph có chế độ chỉ bản phát hành và chế độ cận trên có KG công khai theo e, phân biệt bốn vai trò node và tô cạnh thường trên `ANO_`. Đồ thị mở rộng hiển thị `PUB_` quan sát được. Số đo cận trên dùng phép gộp offline. Màn hình đánh giá có ρ theo corpus và phương pháp, khoảng Wilson 95%, số vi phạm và bảng FB15k-237. Màn hình điều tra có số vi phạm theo nguồn và đề xuất theo M3. [Hướng dẫn giao diện](../../docs/audit_workflow_v3.md) · [Hướng dẫn dữ liệu](../../docs/company_v3.md).

Bản chiếu dùng cho web có 43 đồ thị phát hành, 18 đồ thị P(e) quan sát được và các số đo tổng hợp. Kiểm thử chặn API cho `move_events`, bảng gộp, ánh xạ và đường vi phạm theo từng người. Tệp hiện danh tính dựng offline, gắn với seed, corpus, hash bản phát hành và mã `ANO_`, được đọc trực tiếp trong bộ nhớ trình duyệt. M4 dùng số liệu chấm offline và không gọi LLM.

| Kiểm tra | Kết quả |
| --- | --- |
| Validator W1–W6 và số liệu lưới | Qua trên 5 seed chuẩn và biến thể 2.000 người. Bảng chính M2 có Wilson 95% theo seed và trung bình ± độ lệch chuẩn. Biến thể lớn và cận trên có bảng riêng |
| Neo4j | Đọc lại và đối chiếu đủ 43 snapshot chính thức theo seed, corpus và hash |
| FB15k-237 | Cả 5 SHA-256 `summary.json` khớp Phase 0 |
| Python với tích hợp lưu trữ | 114 ca qua. Một ca chú thích FB15k bỏ qua do thiếu `data/presentation/audit_cases.json` |
| Frontend trên Node 22 | 28/28 ca qua, build thành công |
| HTTP v3.1 từng bỏ qua ở M2 | Chạy với `MACH_V31_REACT_HTTP=1` và evaluator cục bộ, duyệt và kiểm toán lại L3 trên dự án thử riêng |
| HTTP hai khóa | Chạy luồng bảy bước với `MACH_V32_REACT_HTTP=1`, seed 7, `15`, trên dự án thử riêng. Có kiểm tra cả hai chế độ đồ thị, duyệt A, kiểm toán lại 73 → 0 vi phạm, tải HTML/PDF, kiểm tra quyền đối tác và phát hành thử sau khi đạt cổng. Đã dựng ảnh và kiểm tra trang PDF xuất ra |

**Trạng thái M4.** Web và evaluator chạy cục bộ. Dự án chính v3.2 đang chờ bạn thực hiện luồng bảy bước với seed 4242, corpus `15`. Phê duyệt A, kiểm toán lại và in báo cáo của ca chính chưa được thực hiện. Dừng chờ xác nhận. [Mở giao diện công ty giả lập](http://127.0.0.1:8080/#/company).
