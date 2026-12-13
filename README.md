# Gateway · Kiểm tra rủi ro tái định danh của Knowledge Graph trước khi chia sẻ

Gateway là công cụ nội bộ giúp doanh nghiệp kiểm tra một Knowledge Graph (KG) đã che danh tính trước khi gửi ra ngoài.
Hệ thống dùng chính các phép tấn công trong bài báo về *over-masking* để thử nối mã ẩn danh trở lại người thật, báo kết quả,
sửa bản dữ liệu rồi kiểm tra lại.

Đây là đồ án tốt nghiệp. Dữ liệu nhân sự trong repo là của **một công ty giả lập**; mọi họ tên cũng là giả lập.

**Mục lục**

1. [Bài toán](#1-bài-toán)
2. [Ứng dụng: dùng nội bộ và chia sẻ ra ngoài](#2-ứng-dụng-dùng-nội-bộ-và-chia-sẻ-ra-ngoài)
3. [Luồng hoạt động](#3-luồng-hoạt-động)
4. [Cài đặt và chạy](#4-cài-đặt-và-chạy)
5. [Đường đi demo](#5-đường-đi-demo)
6. [Các màn giao diện](#6-các-màn-giao-diện)
7. [File đầu vào](#7-file-đầu-vào)
8. [Cổng phát hành và cách đo](#8-cổng-phát-hành-và-cách-đo)
9. [Bản che hết: tạo thẳng bản chia sẻ](#9-bản-che-hết-tạo-thẳng-bản-chia-sẻ)
10. [LLM soạn nháp chính sách](#10-llm-soạn-nháp-chính-sách)
11. [PostgreSQL và Neo4j (tùy chọn)](#11-postgresql-và-neo4j-tùy-chọn)
12. [Luồng bài báo trên FB15k-237](#12-luồng-bài-báo-trên-fb15k-237)
13. [API chính](#13-api-chính)
14. [Cấu trúc thư mục](#14-cấu-trúc-thư-mục)
15. [Kiểm thử](#15-kiểm-thử)
16. [Dữ liệu riêng tư](#16-dữ-liệu-riêng-tư)
17. [Giới hạn](#17-giới-hạn)
18. [Tài liệu và nguồn](#18-tài-liệu-và-nguồn)

## 1. Bài toán

KG lưu dữ liệu thành các dòng `đầu – quan hệ – đuôi`, ví dụ `Nguyễn Minh An – has_skill – Python`. Trong tài liệu này, mỗi dòng
như vậy gọi là một *fact*.

Cách che phổ biến là tách mỗi người thành hai node:

- node **tên thật**, giữ các fact thường như phòng ban, kỹ năng;
- node **mã `ANO_`**, giữ các fact nhạy cảm như lương, tình trạng sức khỏe.

Bản này an toàn khi không có gì nối hai node với nhau. *Over-masking* (che thừa) là lỗi gán nhầm một fact thường sang mã `ANO_`.
Fact đó không nhạy cảm nên khó bị phát hiện, nhưng nó tạo ra một node chung giữa mã `ANO_` và tên thật. Kẻ tấn công lần theo node
chung là có thể biết mức lương hay bệnh đó của ai.

```mermaid
flowchart LR
    Name["Nguyễn Minh An"] -->|"has_skill"| Skill["Python"]
    Code["ANO_00001"] -->|"has_skill (gán nhầm)"| Skill
    Code -->|"salary_band"| Salary["Dải lương"]
```

Gateway coi việc này như *pentest cho dữ liệu*: doanh nghiệp tự tấn công bản dữ liệu của mình trước khi người khác làm.

**Gateway không tự che dữ liệu.** Quy trình của doanh nghiệp dựng KG và che trước. Gateway nhận bản nháp đã che, kiểm tra và sửa lỗi
che thừa. Vai trò **Bảo vệ dữ liệu** (admin) quản lý chính sách và duyệt ngoại lệ.

## 2. Ứng dụng: dùng nội bộ và chia sẻ ra ngoài

Cùng một KG nhân sự có hai nơi đến, và mỗi nơi cần một cách che khác nhau.

| | Dùng nội bộ, ví dụ cho chatbot | Chia sẻ ra bên ngoài |
|---|---|---|
| Loại dữ liệu | Chỉ che nhạy cảm (hai khóa) | Che hết |
| Vì sao chọn loại này | Chatbot cần tên thật để trả lời "An thuộc phòng nào" | Bên nhận cần số liệu, không cần biết ai là ai |
| Rủi ro chính | Fact gán nhầm nối tên thật với mã `ANO_` | Tổ hợp thông tin thường trùng với hồ sơ công khai |
| Gateway làm gì | Kiểm định, sửa, kiểm định lại | Tổng quát hóa, bỏ giá trị hiếm |

Chatbot ở đây là một trường hợp sử dụng của file đầu ra. Repo không có chatbot.

### Vì sao phải sửa bản hai khóa trước khi đưa lên chatbot

Bản hai khóa có cả tên thật lẫn mã `ANO_` trong cùng một KG. Nếu đưa thẳng bản nháp lên chatbot thì có hai vấn đề.

**Lộ thông tin nhạy cảm.** Chatbot trả lời bằng cách truy xuất các fact nối với nhau. Ví dụ minh họa:

1. Dự án X có thành viên là Nguyễn Minh An. Một fact gán nhầm ghi `ANO_00001` cũng làm dự án X.
2. Hai node còn chung phòng ban và kỹ năng, nên người hỏi đoán được `ANO_00001` là An.
3. `ANO_00001` giữ dải lương và bệnh. Người hỏi biết luôn lương và bệnh của An, dù không fact nào ghi thẳng điều đó.

Người hỏi không cần quyền đọc file KG, chỉ cần hỏi đủ câu. KG dùng cho trợ lý AI còn thường lưu quan hệ theo cả hai chiều. Che nhầm một
chiều thì chiều còn lại vẫn nối về tên thật. Trong dữ liệu giả lập, lưu hai chiều làm số người bị nối đúng tăng từ 8 lên 61
([Phase N](reports/v3/phase_N.md)).

**Trả lời thiếu.** Fact thường bị chuyển sang mã `ANO_` thì không còn gắn với tên. Hỏi kỹ năng của An, chatbot sẽ bỏ sót kỹ năng đã bị gán nhầm.

Sửa đưa các fact thường về đúng node tên, nên xử lý được cả hai vấn đề. Kết quả trên bộ demo (seed 4242):

| | Bản nháp | Sau khi sửa |
|---|---:|---:|
| Fact thường nằm nhầm trên mã `ANO_` | 1.959 | 0 |
| Số người bị phương pháp mạnh nhất nối đúng | 61/600 (10,2%) | 0/600 |
| Fact nhạy cảm bị lộ theo các lần nối đúng | 84 | 0 |
| Fact thường được giữ | 87,9% | 100% |

Ba điểm cần nhớ khi dùng:

- Bản sau khi sửa **vẫn có họ tên**, nên vẫn là dữ liệu cá nhân và chỉ dùng trong công ty. Nếu chatbot gọi LLM của nhà cung cấp bên ngoài, dữ liệu
  đã rời công ty và phải xử lý như chia sẻ ra ngoài.
- Gateway kiểm tra dữ liệu, không thay cho phân quyền của chatbot. Ai được hỏi gì vẫn phải quản lý riêng.
- Các số trên đo bằng chín phương pháp tấn công trên đồ thị. Đồ án chưa thử tấn công qua một chatbot đang chạy.

### Vì sao dữ liệu chia sẻ ra ngoài nên che hết

Từ ngày 01/01/2026, việc này chịu sự điều chỉnh của
[Luật Bảo vệ dữ liệu cá nhân số 91/2025/QH15](https://hethongphapluat.com/luat-bao-ve-du-lieu-ca-nhan-2025/dieu-2) và
[Nghị định 356/2025/NĐ-CP](https://hethongphapluat.com/nghi-dinh-356-2025-nd-cp-huong-dan-luat-bao-ve-du-lieu-ca-nhan.html)
(thay Nghị định 13/2023/NĐ-CP).

| Quy định | Nội dung liên quan | Ý nghĩa với KG nhân sự |
|---|---|---|
| Nghị định, Điều 4 khoản 1 điểm d | Tình trạng sức khỏe là dữ liệu cá nhân nhạy cảm | Bệnh, điều trị, khuyết tật trong KG thuộc nhóm này |
| Luật, [Điều 17](https://hethongphapluat.com/luat-bao-ve-du-lieu-ca-nhan-2025/dieu-17) khoản 1 | Chỉ chuyển giao dữ liệu cá nhân trong các trường hợp luật liệt kê, ví dụ khi người đó đồng ý | Không thể tự ý gửi KG có tên nhân viên cho đối tác |
| Nghị định, Điều 7 khoản 1 | Khi chuyển giao theo sự đồng ý hoặc cho bên xử lý, bên thứ ba, phải có thỏa thuận với bên nhận | Phải ghi rõ mục đích, loại dữ liệu, thời hạn, trách nhiệm bảo vệ |
| Nghị định, Điều 7 khoản 2 | Chuyển giao dữ liệu nhạy cảm phải có biện pháp mã hóa, ẩn danh và bảo mật khác | Không nên gửi bản còn tên thật như bản dùng nội bộ |
| Nghị định, Điều 7 khoản 5 | Dữ liệu cá nhân phải được khử nhận dạng trước khi giao dịch trên sàn dữ liệu | Áp dụng nếu công ty đưa dữ liệu lên sàn |
| Luật, [Điều 2](https://hethongphapluat.com/luat-bao-ve-du-lieu-ca-nhan-2025/dieu-2) khoản 1 và 11 | Dữ liệu đã khử nhận dạng, tức là không còn xác định được một người cụ thể, thì không còn là dữ liệu cá nhân | Đây là đích cần tới khi chia sẻ |

**Luật không ghi nguyên văn "phải che hết".** Che hết là lựa chọn của đồ án để đáp ứng yêu cầu ẩn danh. Bản hai khóa còn họ tên nên không
thể coi là đã ẩn danh. Bên nhận thường chỉ cần thống kê, nên bỏ tên không làm mất mục đích sử dụng.

Dải lương không có tên trong danh mục nhạy cảm ở Điều 4. Đồ án xếp lương vào nhóm nhạy cảm theo chính sách của công ty giả lập, chặt hơn luật.

**Che hết chưa chắc là khử nhận dạng.** Định nghĩa của luật xét việc còn xác định được người hay không, không xét việc đã xóa tên hay chưa.
Trên bộ demo, bản đã xóa hết tên vẫn bị nối đúng 196/600 người. Vì vậy, khi chưa đánh giá được rủi ro còn lại, công ty vẫn nên coi bản che hết
là dữ liệu cá nhân: có căn cứ chuyển giao, có thỏa thuận và có mã hóa khi gửi. Lý do và số đo ở
[mục 9](#9-bản-che-hết-tạo-thẳng-bản-chia-sẻ).

Phần này là cách hiểu của nhóm làm đồ án, không phải tư vấn pháp lý. Nội dung điều luật đọc từ trang tra cứu văn bản, cần đối chiếu Công báo trước khi trích
dẫn chính thức.

## 3. Luồng hoạt động

Nhân viên chọn một trong hai loại dữ liệu. Hai loại đi theo hai đường khác nhau.

| | Chỉ che nhạy cảm | Che hết |
|---|---|---|
| Bản nháp trông thế nào | Giữ tên thật cho fact thường, dùng `ANO_` cho fact nhạy cảm | Mọi nhân viên chỉ còn mã `ANO_` |
| File cần tải | `ban_nhap.tsv`, `kg_goc.tsv`, `anh_xa.tsv` | `ban_nhap.tsv`, thêm `kg_cong_khai.tsv` nếu có |
| Gateway làm gì | Kiểm định, sửa, kiểm định lại | Tạo thẳng bản chia sẻ |
| Có kết luận Đạt / Chưa đạt | Có | **Không** |
| Có lưu lịch sử và yêu cầu ngoại lệ | Có | Không, chỉ ghi một dòng nhật ký |

```mermaid
flowchart TD
    Start["Nhân viên chọn loại dữ liệu"] --> Two["Chỉ che nhạy cảm<br/>tải 3 file"]
    Start --> Full["Che hết<br/>tải bản nháp, kèm KG công khai nếu có"]

    Two --> Known{"Mọi quan hệ đã có<br/>trong chính sách?"}
    Known -->|"Có"| Audit["Kiểm định"]
    Known -->|"Chưa"| Draft["LLM soạn nháp chính sách"]
    Draft --> Review["Bảo vệ dữ liệu sửa và duyệt"]
    Review --> Audit

    Audit --> Fix["Sửa rồi kiểm định lại"]
    Fix --> Pass{"Đạt?"}
    Pass -->|"Đạt"| Export["Tải bản đã sửa"]
    Pass -->|"Chưa đạt"| Exception["Gửi yêu cầu ngoại lệ"]
    Exception -->|"Được duyệt"| ExportEx["Tải bản ngoại lệ<br/>dòng đầu ghi rõ chưa đạt"]

    Full --> General["Tổng quát hóa giá trị chi tiết"]
    General --> Rare["Bỏ giá trị hiếm<br/>khi có KG công khai"]
    Rare --> Share["Tải bản chia sẻ"]
```

Hai điểm cần biết ở đường *chỉ che nhạy cảm*:

- **Sửa** chuyển các fact thường đang nằm trên mã `ANO_` về đúng node tên, dựa vào chính sách và bảng ánh xạ.
- Nếu bản nháp còn fact nhạy cảm nằm trên tên thật, Gateway báo Chưa đạt, không sửa thay và không cho gửi ngoại lệ. Nhân viên phải
  xuất lại bản nháp từ quy trình che.

## 4. Cài đặt và chạy

Các lệnh dưới đây chạy trong PowerShell, từ thư mục gốc của repo. Toàn bộ chuỗi lệnh ở mục này đã được chạy thử ngày 14/12/2026 trên
một bản chép sạch, không có sẵn `data/`.

**Cần có:** Windows, Python 3.10, Node.js 22.12 trở lên. Không cần database để chạy demo.

### Bước 1. Cài gói và build giao diện

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-lock.txt
.\.venv\Scripts\python.exe web/build.py --install --test
```

### Bước 2. Tạo `.env`

Chép `.env.example` thành `.env`, rồi điền khóa ký phiên và thêm ba mật khẩu:

```dotenv
GATEWAY_SESSION_KEY=<ít nhất 32 ký tự ngẫu nhiên>
GATEWAY_PASSWORD_NV1=<mật khẩu của nv1>
GATEWAY_PASSWORD_NV2=<mật khẩu của nv2>
GATEWAY_PASSWORD_ADMIN=<mật khẩu của admin>
```

Tạo khóa ngẫu nhiên:

```powershell
.\.venv\Scripts\python.exe -c "import secrets; print(secrets.token_hex(32))"
```

Thiếu khóa ký thì API trả lỗi 503. Thiếu mật khẩu thì không đăng nhập được tài khoản đó. File `.env` không được commit.

### Bước 3. Sinh dữ liệu demo

Thư mục `data/` và `data_demo/` không có trong repo vì chứa bảng ánh xạ. Dữ liệu sinh theo seed nên máy nào cũng ra đúng cùng nội dung.

```powershell
# Dữ liệu nguồn: v3.3 cho bản chỉ che nhạy cảm, v3.1 cho bản che hết
.\.venv\Scripts\python.exe generate_data.py --profile v3 --variant inverse --seed 4242
.\.venv\Scripts\python.exe generate_data.py --profile v3.1 --seed 4242

# Xuất bộ file để tải lên Gateway, kèm đối chiếu với kết quả đã lưu trong reports/
.\.venv\Scripts\python.exe -m risk_engine.export_gateway --seed 4242 --kind nhay_cam --kind che_het --check

# Bộ demo có thêm một quan hệ chưa nằm trong chính sách
.\.venv\Scripts\python.exe -m risk_engine.gateway_extra_demo

# Tạo chính sách ban đầu
.\.venv\Scripts\python.exe -m risk_engine.gateway_audit init-policy
```

File KG công khai cho bản che hết là tùy chọn và chưa có lệnh riêng. Tạo nó bằng đoạn sau:

```powershell
@'
import json
from pathlib import Path
from risk_engine.export_gateway import tsv_bytes
source = Path("data/private/company_v3_1/4242/public_web/mid.json")
triples = sorted(map(tuple, json.loads(source.read_bytes())["triples"]))
Path("data/private/gateway_demo/4242/che_het/kg_cong_khai.tsv").write_bytes(tsv_bytes(triples))
'@ | .\.venv\Scripts\python.exe -
```

### Bước 4. Chạy

```powershell
.\.venv\Scripts\python.exe -m audit_demo --host 127.0.0.1 --port 8080
```

Mở `http://127.0.0.1:8080/login`. Những lần sau chỉ cần lệnh này.

### Lệnh hay dùng

| Việc | Lệnh (sau `.\.venv\Scripts\python.exe`) |
|---|---|
| Đưa demo về trạng thái ban đầu | `-m risk_engine.gateway_audit reset-demo` |
| Sửa giao diện có tự cập nhật | `web/build.py --dev`, mở `http://127.0.0.1:5173/login` |
| Thêm gói npm và cập nhật lockfile | `web/build.py --sync` |

- Tắt máy chủ trước khi chạy `reset-demo`. Lệnh này chuyển các lần kiểm định, nhật ký và chính sách cũ vào
  `data/private/gateway_archive/`, không xóa.
- Sửa code Python thì phải chạy lại máy chủ.

## 5. Đường đi demo

| Tài khoản | Vai trò | Biến mật khẩu trong `.env` |
|---|---|---|
| `nv1` | Nhân viên, Phòng CNTT | `GATEWAY_PASSWORD_NV1` |
| `nv2` | Nhân viên, Tài chính | `GATEWAY_PASSWORD_NV2` |
| `admin` | Bảo vệ dữ liệu | `GATEWAY_PASSWORD_ADMIN` |

Nên mở hai cửa sổ trình duyệt riêng (một cửa sổ thường, một cửa sổ ẩn danh) để đăng nhập hai vai cùng lúc.

### Kịch bản 1. Kiểm định bản chỉ che nhạy cảm

Dùng ba file trong `data/private/gateway_demo/4242/nhay_cam_v3_3/`.

| Bước | Kết quả |
|---|---|
| Nhân viên bấm **Kiểm định dữ liệu** | Chưa đạt: 448 vi phạm luật một node trung gian, 1.959 cờ schema G. Phương pháp mạnh nhất (Personalized PageRank) nối đúng 61/600 người |
| Bấm **Sửa** | Đạt: 0 vi phạm, 0 cờ, 0/600 người, giữ 100% fact thường. 1.959 fact được chuyển về node tên |
| Bấm **Tải bản đã sửa** | `ban_nhap_da_sua.tsv`, 14.466 dòng |
| Admin mở **Chi tiết kiểm định**, chọn một mã `ANO_` | Đồ thị bằng chứng và điểm của 9 phương pháp cho mã đó |

### Kịch bản 2. Tạo bản chia sẻ từ bản che hết

Dùng `ban_nhap.tsv` trong `data/private/gateway_demo/4242/che_het/`.

| File tải lên | Kết quả sau khi bấm **Fix dữ liệu** |
|---|---|
| Chỉ `ban_nhap.tsv` | Tổng quát hóa 4.451 dòng, còn 9.399 dòng sau khi gộp dòng trùng |
| Thêm `kg_cong_khai.tsv` | Bỏ tiếp 192 dòng có giá trị hiếm, còn 9.207 dòng |

Màn này không đưa ra kết luận an toàn hay không. Xem [mục 9](#9-bản-che-hết-tạo-thẳng-bản-chia-sẻ) để biết rủi ro còn lại.

### Kịch bản 3. Dữ liệu có quan hệ chưa nằm trong chính sách

Dùng ba file trong `data_demo/nhan_su_them_truong/`. Bộ này có 15 quan hệ, trong đó `has_blood_type` (nhóm máu, giả lập) là mới.

1. Nhân viên tải ba file, ghi mô tả, bấm **Gửi yêu cầu kiểm định**.
2. Admin mở **Yêu cầu chính sách**: màn báo trùng 14/15 quan hệ với miền Nhân sự. 14 dòng cũ bị khóa, chỉ `has_blood_type` cần xem.
3. Admin bấm **Duyệt và kiểm định**. Chính sách Nhân sự tăng một phiên bản. Kết quả: Chưa đạt vì có 1.245 cờ schema G và sai số truy vấn 25%.
4. Nhân viên mở kết quả và bấm **Sửa**: Đạt. Lần sau nộp bộ file cùng cấu trúc thì được kiểm định ngay.

Kịch bản này chạy được cả khi chưa cấu hình LLM: bảng chính sách để mặc định là nhạy cảm và admin tự điền.

## 6. Các màn giao diện

| Đường dẫn | Ai dùng | Nội dung |
|---|---|---|
| `/login` | Mọi người | Đăng nhập. Vai trò do máy chủ quyết định |
| `/user` | Nhân viên | Tải file, kiểm định, sửa, tải kết quả, gửi ngoại lệ, xem chính sách, lịch sử và thông báo |
| `/admin` | Admin | Tổng quan, ngoại lệ chờ duyệt |
| `/admin/run` | Admin | Chi tiết một lần kiểm định và bằng chứng của từng mã `ANO_` |
| `/admin/policy-request` | Admin | Yêu cầu chính sách: xem bản nháp của LLM, sửa, duyệt hoặc từ chối |
| `/admin/policy` | Admin | Chính sách hiện hành. Chỉ sửa được loại của quan hệ; mỗi lần lưu tăng phiên bản |
| `/admin/accounts` | Admin | Tài khoản nhân viên. Thêm và sửa cần PostgreSQL |
| `/admin/log` | Admin | Nhật ký |
| `/paper` | Mọi người | Luồng bài báo trên FB15k-237 |

Chính sách đổi sau khi kiểm định thì phải kiểm định lại mới sửa được, vì kết quả cũ tính theo chính sách cũ.

## 7. File đầu vào

Các file `.tsv` dùng UTF-8, các cột cách nhau bằng tab, không có dòng tiêu đề. Mỗi file tối đa 8 MB.

| File | Mỗi dòng | Ghi chú |
|---|---|---|
| `ban_nhap.tsv` | `đầu ⇥ quan_hệ ⇥ đuôi` | Bản đã che, cần kiểm tra |
| `kg_goc.tsv` | `đầu ⇥ quan_hệ ⇥ đuôi` | KG trước khi che. Chỉ cần cho bản chỉ che nhạy cảm |
| `anh_xa.tsv` | `ANO_… ⇥ khóa tên` | Đáp án để chấm đúng sai. Chỉ cần cho bản chỉ che nhạy cảm |
| `kg_cong_khai.tsv` | `đầu ⇥ quan_hệ ⇥ đuôi` | Tùy chọn cho bản che hết. Hồ sơ dùng mã `PUB_`, giá trị dùng cùng mã với bản nháp |

**Chính sách `quan_he.csv`** nằm ở máy chủ và do admin quản lý; nhân viên chỉ xem. Gateway từ chối yêu cầu có gửi kèm file này.

| Cột | Ý nghĩa |
|---|---|
| `quan_he` | Tên quan hệ |
| `loai` | `thuong`, `nhay_cam` hoặc `danh_muc` (quan hệ giữa các giá trị, không gắn với người) |
| `nguoi_ngoai_biet` | `co` hoặc `khong`. Chỉ để mô tả, không phép chấm nào dùng |
| `kieu_dau`, `kieu_duoi` | Kiểu node ở hai đầu |
| `chieu_xuoi` | Tên quan hệ chiều xuôi, nếu đây là quan hệ chiều ngược |

Gateway kiểm tra họ tên còn sót trong giá trị và từ chối file nếu tìm thấy. Lời báo lỗi nêu số dòng và quan hệ, không in lại họ tên.

## 8. Cổng phát hành và cách đo

Phần này chỉ áp dụng cho bản **chỉ che nhạy cảm**. Bản dữ liệu **Đạt** khi thỏa mọi điều kiện:

| Điều kiện | Mốc |
|---|---|
| Vi phạm luật một node trung gian: mã `ANO_` và node tên của cùng một người cùng nối tới một node | 0 |
| Cờ schema G: fact thường nằm trên mã `ANO_` | 0 |
| Fact nhạy cảm nằm trên tên thật | 0 |
| Fact thường được giữ lại | ≥ 85% |
| Sai số trung vị của bộ truy vấn nghiệp vụ | ≤ 20% |

- Điều kiện thứ ba được thêm ngày 13/12/2026, **sau khi đã có kết quả**. Nhóm thử nộp bản chưa che gì và cổng cũ vẫn báo Đạt.
  Điều kiện này chỉ làm cổng chặt hơn.
- Bốn điều kiện còn lại lấy từ [`company_rag/plan_v3_2.json`](company_rag/plan_v3_2.json), chốt trước khi chấm.
- Bộ truy vấn viết riêng cho Nhân sự. Với miền khác, sai số truy vấn hiện **Không áp dụng**.

**Chín phương pháp tấn công** của bài báo được chạy để đếm số người bị nối đúng:

- sáu phương pháp cấu trúc: Common Neighbors, Jaccard, Adamic–Adar, Resource Allocation, Weighted Anchor, Personalized PageRank;
- ba đối chứng: ngẫu nhiên toàn cục, ngẫu nhiên hai bước, đường quan hệ.

Tỷ lệ người bị nhận ra chỉ để tham khảo, không quyết định Đạt hay Chưa đạt. Nếu nhiều ứng viên hòa điểm cao nhất thì coi là không đoán
được. Điểm số không phải xác suất, và một đường nối trong đồ thị không chứng minh hai node là cùng một người.

Bản Chưa đạt sau khi sửa vẫn có thể phát hành nếu admin duyệt ngoại lệ. File khi đó tên `ban_nhap_da_sua_ngoai_le.tsv`, dòng đầu ghi rõ
bản này chưa đạt và ai đã duyệt.

## 9. Bản che hết: tạo thẳng bản chia sẻ

Gateway xử lý theo hai bước rồi trả file ngay:

1. **Tổng quát hóa** theo danh mục có trong chính bản nháp: kỹ năng thành nhóm kỹ năng, nhóm làm việc thành phòng ban, quê quán và nơi
   sinh thành tỉnh, năm thành khoảng ba năm.
2. **Bỏ giá trị hiếm**, chỉ khi có `kg_cong_khai.tsv`: bỏ fact thường có giá trị gắn với đúng 1 hoặc 2 hồ sơ công khai.

**Bản chia sẻ này chưa được đo rủi ro.** Trên web, Gateway chỉ báo số dòng đã sửa và không kết luận Đạt hay Chưa đạt. Rủi ro của cách làm này
được đo riêng trong phần nghiên cứu dưới đây.

### Nghiên cứu mở rộng: rủi ro theo ba mức KG công khai

Bài báo xét các đường nối nằm trong chính bản phát hành. Bản che hết không còn tên thật, nên đồ án mở rộng câu hỏi: kẻ tấn công có thêm hồ sơ công khai thì
nối được bao nhiêu người?

KG công khai được mô phỏng từ các kênh như mạng nghề nghiệp, trang đội ngũ của công ty và báo chí. Ba mức thể hiện lượng thông tin nhân viên để lộ
trên mạng:

| Mức | Hệ số lộ thông tin | Số hồ sơ (seed 4242) |
|---|---:|---:|
| Thấp | × 0,5 | 1.648 |
| Vừa (mức chính) | × 1 | 2.091 |
| Cao | × 1,5 | 2.504 |

Mỗi ô là số người trên 600 mà phương pháp cấu trúc mạnh nhất nối đúng, kèm tỷ lệ và khoảng tin cậy 95%.

**Seed 4242** (bộ demo)

| Bản dữ liệu | Thấp | Vừa | Cao |
|---|---:|---:|---:|
| Bản nháp ban đầu | 43 (7,2%; 5,4–9,5%) | 196 (32,7%; 29,0–36,5%) | 407 (67,8%; 64,0–71,4%) |
| Sau tổng quát hóa | 5 (0,8%; 0,4–1,9%) | 25 (4,2%; 2,8–6,1%) | 27 (4,5%; 3,1–6,5%) |
| Bỏ thêm giá trị hiếm | 6 (1,0%; 0,5–2,2%) | 22 (3,7%; 2,4–5,5%) | 25 (4,2%; 2,8–6,1%) |

**Seed 7** (bộ dữ liệu thứ hai, để kiểm tra độ bền)

| Bản dữ liệu | Thấp | Vừa | Cao |
|---|---:|---:|---:|
| Bản nháp ban đầu | 39 (6,5%; 4,8–8,8%) | 195 (32,5%; 28,9–36,3%) | 382 (63,7%; 59,7–67,4%) |
| Sau tổng quát hóa | 10 (1,7%; 0,9–3,0%) | 27 (4,5%; 3,1–6,5%) | 30 (5,0%; 3,5–7,0%) |
| Bỏ thêm giá trị hiếm | 10 (1,7%; 0,9–3,0%) | 23 (3,8%; 2,6–5,7%) | 26 (4,3%; 3,0–6,3%) |

Bản đã sửa chỉ được dựng một lần theo KG công khai mức vừa, rồi chấm ở cả ba mức. Hai bản Gateway trả ra ở kịch bản 2 trùng từng byte với hai bản đã
chấm ở seed 4242.

Nhận xét:

- **Càng nhiều thông tin công khai, rủi ro càng cao.** Ở seed 4242, bản nháp bị nối đúng 43, 196 rồi 407 người, dù file không đổi.
- **Tổng quát hóa là bước có tác dụng chính.** Ở mức vừa, số người bị nối đúng giảm từ 196 xuống 25. Bỏ thêm giá trị hiếm chỉ giảm tiếp còn 22.
- **Đổi lại, dữ liệu kém chi tiết hơn.** Sau tổng quát hóa, khoảng 49% fact thường giữ đúng giá trị gốc. Trong 9 truy vấn nghiệp vụ, 6 truy vấn vẫn trả lời
  đúng và 3 truy vấn chỉ trả lời được ở mức gộp.
- **Rủi ro không về 0.** Ở mức vừa của seed 4242, các lần nối đúng còn làm lộ 37 fact nhạy cảm sau tổng quát hóa, so với 250 ở bản nháp.

**Kết luận Đạt hay không phụ thuộc vào cổng.**

- Theo cổng đặt trước khi chấm (không được đúng nhiều hơn đoán ngẫu nhiên trong nhóm ứng viên có chung giá trị), bản sau khi sửa **Chưa đạt** ở cả hai seed.
- Ngày 12/12/2026, **sau khi đã xem kết quả**, cổng được đổi sang: cận trên của khoảng tin cậy ≤ 9% và không mất truy vấn nào. Theo cổng này, bản sau tổng quát
  hóa Đạt ở cả ba mức. Kết quả Đạt này không có giá trị như một phép thử đặt trước.

Cách chấm đầy đủ: [Phase FM](reports/v3/phase_FM.md). Chấm lại bằng lệnh:

```powershell
.\.venv\Scripts\python.exe -m risk_engine.export_gateway --seed 4242 --kind che_het --check
```

### Vì sao bản che hết vẫn có thể không an toàn

1. **Tổ hợp thông tin thường vẫn chỉ ra một người.** Kỹ năng, chức danh, năm vào làm, phòng ban và dự án đều có thể nằm trên hồ sơ công khai. Từng thông tin
   thì nhiều người có, nhưng cả tổ hợp có thể chỉ khớp một người. Việc này không cần lỗi che nào.
2. **Nối được mã là lộ cả phần nhạy cảm.** File vẫn giữ dải lương, bệnh, điều trị và khuyết tật trên mã `ANO_` để bên nhận phân tích.
3. **Công ty không kiểm soát được thông tin bên ngoài.** Hồ sơ công khai tăng dần theo thời gian, còn file đã gửi thì không thu hồi được.
4. **Chức danh, phòng ban và dự án chưa được làm thô.** Sau tổng quát hóa, đây là các giá trị còn nối trực tiếp mã với hồ sơ công khai.
5. **Kẻ tấn công có thể tự làm thô hồ sơ công khai.** Số người bị nối đúng giảm mạnh một phần vì hồ sơ ghi "Python", còn file ghi tên nhóm kỹ năng. Nếu họ gộp hồ
   sơ theo cùng danh mục, vốn nằm sẵn trong file, thì hai bên lại khớp nhau. Đồ án chưa đo trường hợp này.
6. **Bước bỏ giá trị hiếm phụ thuộc vào KG công khai được đính kèm.** Không đính kèm thì bước này không chạy. Đính kèm bản thiếu thì bỏ sót.
7. **Số đo là cận dưới.** Chỉ chín phương pháp được thử, trên dữ liệu giả lập. Các con số không suy ra được cho file khác.

Trước khi gửi ra ngoài, nên chỉ gửi những trường bên nhận cần, đính kèm KG công khai đầy đủ nhất có thể, và ghi trong thỏa thuận rằng bên nhận không được
tìm cách nhận dạng lại. [Điều 14](https://hethongphapluat.com/luat-bao-ve-du-lieu-ca-nhan-2025/dieu-14) khoản 6 của Luật cũng cấm tái nhận dạng dữ liệu đã khử nhận
dạng, trừ khi pháp luật có quy định khác.

## 10. LLM soạn nháp chính sách

Khi bộ file chỉ che nhạy cảm có quan hệ chưa nằm trong chính sách, LLM soạn bản nháp phân loại (thường, nhạy cảm, danh mục) kèm lý do. Bảo
vệ dữ liệu sửa và duyệt. **LLM không quyết định Đạt hay Chưa đạt**; việc chấm do thuật toán làm theo chính sách đã duyệt.

Nếu bộ file trùng một phần với miền đã có, admin chọn một trong hai hướng:

- **Bổ sung vào miền đã có:** giữ nguyên nhãn cũ, LLM chỉ soạn quan hệ mới.
- **Tạo miền mới:** LLM soạn toàn bộ, nhãn của miền khác chỉ để tham khảo.

**LLM nhận được gì:** tên quan hệ, số liệu thống kê và lời mô tả của nhân viên. Prompt không có dòng dữ liệu, họ tên, mã `ANO_` hay bảng
ánh xạ. Máy chủ chặn họ tên và mã nhận dạng trong lời mô tả, nhưng bộ lọc không nhận ra tên người nằm ngoài bộ file.

**Cấu hình** trong `.env`. Để `LLM_LIVE=0` thì Gateway không gọi LLM và admin tự điền bảng.

```dotenv
LLM_PROVIDER=yonsepo
LLM_BASE_URL=https://yonsepo.tech/v1
LLM_API_KEY=<khóa API>
LLM_MODEL=gpt-6
LLM_LIVE=1
```

**Kết quả đo** trên 33 quan hệ của bộ Nhân sự giả lập, 5 lượt cho mỗi điều kiện:

| LLM thấy gì | Tìm đúng quan hệ nhạy cảm |
|---|---:|
| Tên quan hệ và thống kê | 100% |
| Thêm lời mô tả trung tính | 100% |
| Ẩn toàn bộ số liệu của bản nháp | 100% |

Điểm tuyệt đối không có nghĩa là LLM luôn đúng: chỉ có 4 quan hệ nhạy cảm và tên của chúng đều rõ nghĩa. Phần soạn bổ sung vào miền đã có
chưa được đo với LLM thật (`pending`).

**Ba hạn chế của yonsepo**, một cổng trung gian:

- cổng chèn khoảng 4.120 token chỉ dẫn ẩn vào mỗi lần gọi;
- `temperature` và `seed` không có tác dụng, nên kết quả không tái lập được;
- không có cách yêu cầu cổng không lưu dữ liệu đã gửi.

Chi tiết: [đặc tả](docs/TASK_LLM_POLICY.md) và [báo cáo Phase LP](reports/ui/phase_LP.md).

## 11. PostgreSQL và Neo4j (tùy chọn)

Mặc định, Gateway lưu mọi thứ bằng file trong `data/private/`. Dùng PostgreSQL khi cần thêm hoặc sửa tài khoản trên giao diện, lưu mật khẩu
đã băm, và cập nhật kết quả cùng nhật ký trong một giao dịch. Neo4j chỉ phục vụ các công cụ nghiên cứu cũ.

| Dịch vụ | Địa chỉ |
|---|---|
| PostgreSQL 17 | `127.0.0.1:55432` |
| Neo4j Bolt / Browser | `127.0.0.1:17687` / `http://127.0.0.1:17474` |

1. Khởi tạo dịch vụ cục bộ theo [`docs/storage.md`](docs/storage.md). Những lần sau dùng `python -m audit_storage start-local`.
2. Chạy `audit_storage/sql/setup_gateway.sql` bằng `psql`. Lệnh đầy đủ ở [`docs/GATEWAY_APP.md`](docs/GATEWAY_APP.md) mục 5.
3. Đặt `GATEWAY_POSTGRES_DSN` trong `.env.storage` (mẫu: `.env.storage.example`).
4. Tắt máy chủ web rồi chạy `python -m audit_storage import-gateway` để nhập tài khoản và lịch sử đang có.

File TSV tải lên vẫn nằm ở `data/private/gateway_runs/`, nên phải sao lưu cùng database.

## 12. Luồng bài báo trên FB15k-237

Phần này tái lập bài báo trên bộ dữ liệu công khai FB15k-237 (310.116 fact, 14.541 thực thể, 237 quan hệ) bằng mã nguồn gốc của tác giả ở
`external/paper/`. Có năm bản dữ liệu với tỷ lệ che thừa khác nhau: `00`, `05`, `10`, `15` và `15_nested`, mỗi bản 2.836 người.

```powershell
.\.venv\Scripts\python.exe code.py all          # tải dữ liệu, dựng 5 bản, chạy 9 phương pháp, xuất kết quả
.\.venv\Scripts\python.exe code.py paper-flow   # tạo dữ liệu cho màn /paper
.\.venv\Scripts\python.exe code.py status       # xem đã làm đến bước nào
```

Lệnh `all` cần mạng để tải dữ liệu. Chưa chạy hai lệnh đầu thì màn `/paper` không có dữ liệu; phần còn lại của Gateway vẫn chạy bình thường.

- Ở mức 15%, Resource Allocation nối đúng 355/2.836 người (12,52%), khớp số trong bài báo.
- Khớp kết quả không chứng minh dữ liệu giống từng byte, vì tác giả không công bố mã băm của dữ liệu gốc.
- Tác nhân LLM trong bài báo chưa có kết quả trên FB15k-237 ở repo này (`pending`).

## 13. API chính

Mọi đường dẫn nằm dưới `/api/gateway`. Trừ `login`, tất cả đều cần phiên đăng nhập (cookie HttpOnly, hạn 8 giờ).

| API | Việc |
|---|---|
| `POST /login`, `POST /logout`, `GET /me` | Phiên đăng nhập |
| `POST /audit` | Kiểm định bản chỉ che nhạy cảm. Trả 202 nếu phải chờ duyệt chính sách |
| `POST /runs/{id}/fix` | Sửa và kiểm định lại |
| `GET /runs/{id}/export` | Tải bản đã sửa khi Đạt hoặc có ngoại lệ được duyệt |
| `POST /runs/{id}/exception` | Gửi yêu cầu ngoại lệ |
| `GET /runs`, `GET /runs/{id}` | Lịch sử của chính tài khoản |
| `POST /fix-full-mask` | Tạo bản chia sẻ từ bản che hết, trả thẳng file TSV |
| `GET /policy` | Chính sách hiện hành |
| `/admin/*` | Tổng quan, chi tiết kiểm định, chính sách, yêu cầu chính sách, ngoại lệ, tài khoản, nhật ký. Nhân viên gọi sẽ nhận 404 |

`POST /fix-full-mask` ghi số dòng đã tổng quát hóa ở header `X-Fix-Changed` và số dòng đã bỏ ở `X-Fix-Removed`.

## 14. Cấu trúc thư mục

```text
audit_demo/       Máy chủ web FastAPI
  gateway.py            API của Gateway: đăng nhập, kiểm định, sửa, xuất, ngoại lệ, admin
  gateway_policy.py     Lưu chính sách theo miền và phiên bản
  gateway_requests.py   Yêu cầu chính sách và lượt soạn nháp của LLM
  paper_flow.py         API của màn /paper
risk_engine/      Đo rủi ro
  gateway_audit.py      Kiểm định, sửa, tạo bản chia sẻ, init-policy, reset-demo
  gateway_people.py     Bằng chứng cho từng mã ANO_
  export_gateway.py     Xuất và đọc bộ file demo
  policy_*.py           Thống kê quan hệ, prompt, soạn nháp và thí nghiệm LLM
  full_mask_*.py        Nghiên cứu bản che hết
  two_key_*.py          Nghiên cứu bản chỉ che nhạy cảm
company_rag/      Sinh dữ liệu công ty giả lập
fb15k_demo/       Tái lập bài báo trên FB15k-237
external/paper/   Mã nguồn gốc của bài báo, giữ nguyên
audit_storage/    PostgreSQL và Neo4j
llm_client/       Lối duy nhất để gọi LLM
local_llm/        Chạy Qwen3-8B trên máy cho một thí nghiệm
web/              Giao diện React; src/gateway/ là cổng nhân viên và admin
tests/            Test Python
docs/, reports/   Tài liệu thiết kế và báo cáo kết quả
```

Công nghệ: Python, FastAPI, NumPy, SciPy; React 19, TypeScript, Vite; Cytoscape.js cho đồ thị bằng chứng, Reagraph cho màn bài báo.

## 15. Kiểm thử

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests   # Python
.\.venv\Scripts\python.exe web/build.py --test             # giao diện, rồi build
```

Lần chạy ngày 14/12/2026 trên bản chép sạch chỉ có dữ liệu demo ở mục 4: 288 test Python, 0 lỗi, 79 test được bỏ qua; 65 test giao diện đạt.
Test Python tự bỏ qua khi máy thiếu dữ liệu hoặc dịch vụ mà nó cần. Đặt `GATEWAY_STORAGE_INTEGRATION=1` để chạy thêm test với PostgreSQL.

Test không gọi LLM thật.

## 16. Dữ liệu riêng tư

- Không commit `.env`, `.env.storage`, `data/`, `data_demo/`, khóa API hay khóa mã hóa.
- `anh_xa.tsv` và `kg_goc.tsv` là đáp án. Chúng chỉ nằm ở máy chủ, không có trong phản hồi API, nhật ký hay prompt LLM.
- Ngay sau khi kiểm định hoặc sửa, người tải file thấy tên những nhân viên bị nhận ra trong chính bộ file của mình. Danh sách này không
  được lưu lại.
- Chỉ admin xem được bằng chứng theo từng mã `ANO_`. Mỗi lần xem ghi một dòng nhật ký.
- Nhân viên không mở được lần kiểm định của người khác.

## 17. Giới hạn

- **Kết quả kiểm định là cận dưới của rủi ro.** Không phương pháp nào nối được không có nghĩa là không ai nối được.
- **Bản che hết không được đo** trước khi tải về. Xem [mục 9](#9-bản-che-hết-tạo-thẳng-bản-chia-sẻ).
- **Dữ liệu công ty là giả lập**, nên các con số không đại diện cho một công ty thật.
- **Bộ lọc họ tên** không nhận ra tên viết tắt, sai chính tả hoặc người nằm ngoài danh sách đã biết. Tên người trùng địa danh có thể làm file
  bị từ chối nhầm.
- **Ở bản che hết, danh sách tên để dò là danh bạ của công ty giả lập.** Với dữ liệu của công ty khác, Gateway chỉ kiểm tra được rằng vị trí nhân viên dùng
  mã `ANO_`, không phát hiện được họ tên nằm lẫn trong giá trị.
- **Miền ngoài Nhân sự** không có điều kiện sai số truy vấn và chỉ nhận bản chỉ che nhạy cảm.
- **Bản demo chạy trên máy cục bộ qua http.** Chưa giới hạn số lần đăng nhập sai. Khi chạy https phải đặt `cookie_secure: true` trong
  [`audit_demo/gateway_config.json`](audit_demo/gateway_config.json).

## 18. Tài liệu và nguồn

| Tài liệu | Nội dung |
|---|---|
| [`docs/GATEWAY_APP.md`](docs/GATEWAY_APP.md) | Thiết kế Gateway và lý do của từng quyết định |
| [`docs/TASK_LLM_POLICY.md`](docs/TASK_LLM_POLICY.md) | Đặc tả phần LLM soạn nháp chính sách |
| [`docs/company_v3.md`](docs/company_v3.md) | Dữ liệu công ty giả lập và lệnh tái lập |
| [`docs/storage.md`](docs/storage.md) | PostgreSQL, Neo4j, quyền truy cập và sao lưu |
| [`reports/ui/phase_LP.md`](reports/ui/phase_LP.md) | Yêu cầu chính sách: hợp đồng API, thí nghiệm, kịch bản demo |
| [`reports/ui/phase_UI8.md`](reports/ui/phase_UI8.md) | Báo cáo xây dựng giao diện. Phần che hết mô tả bản cũ |
| [`reports/v3/phase_M.md`](reports/v3/phase_M.md), [`phase_N.md`](reports/v3/phase_N.md) | Kết quả nghiên cứu bản chỉ che nhạy cảm (v3.2, v3.3) |
| [`reports/v3/phase_FM.md`](reports/v3/phase_FM.md) | Kết quả nghiên cứu bản che hết |
| [`reports/v3/phase_QL.md`](reports/v3/phase_QL.md) | Thử tác nhân LLM chạy trên máy (Qwen3-8B) |

**Nguồn**

- Bài báo: *Field-Level Anonymisation Leaks: Quantifying Re-identification Risk from Over-Masking in Knowledge Graphs*,
  [mã nguồn](https://github.com/kienng1608/Field-Level-Anonymisation-Leaks-Quantifying-Re-identification-Risk-from-Over-Masking-in-KG).
  Phiên bản dùng trong repo ghi ở [`external/paper/SOURCE.json`](external/paper/SOURCE.json).
- [FB15k-237](https://www.microsoft.com/en-gb/download/details.aspx?id=52312).
- [Bảng ánh xạ Freebase–Wikidata](https://huggingface.co/datasets/kdm-daiict/freebase-wikidata-mapping), commit
  `5665c3757aa68ff4b0cf618a11a4cd79ff14838a`, SHA-256 `61bb1b3349a8af111179de654c3b2b4d44e3c82ed43390b6b6eec9fa1eac4692`.
