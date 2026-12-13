# Phase LP · Yêu cầu kiểm định có LLM soạn nháp chính sách

Bắt đầu ngày 13/12/2026. Đặc tả: [`docs/TASK_LLM_POLICY.md`](../../docs/TASK_LLM_POLICY.md).

## Cập nhật luồng che hết

Bản che hết trên Gateway hiện chỉ cần `ban_nhap.tsv` để Fix. Nhân viên có thể đính kèm `kg_cong_khai.tsv` để lọc giá trị hiếm sau tổng quát hóa. Những số liệu kiểm định che hết trong các lần bàn giao bên dưới thuộc phiên bản cũ. Hợp đồng API hiện hành ở mục 6 của `docs/GATEWAY_APP.md`.

## Trạng thái

| Bước (mục 13 của đặc tả) | Trạng thái |
|---|---|
| 0. Provider `yonsepo` và kiểm tra khả năng | Xong, đã gọi thật ngày 13/12/2026 |
| Cổng phát hành (mục 7) | Đã triển khai 1A, 2A, 3A |
| Backend | Đã có API gửi, duyệt và kiểm định theo miền |
| Giao diện (mục 9) | Xong, xem mục "Giao diện" |
| Rà lại backend, prompt `lp-policy-v2` | Xong, xem mục "Rà lại phần backend" và "Prompt lp-policy-v2" |
| Kiểm tra giới hạn token và thời gian | Đạt, gọi thật một lần ngày 13/12/2026 |
| Thí nghiệm (mục 10) | Xong, 15/15 lượt ngày 13/12/2026. Xem mục "Kết quả thí nghiệm" |
| Bổ sung quan hệ vào miền đã có | Xong phần code và kiểm thử với LLM mock, xem mục cuối. Prompt `lp-policy-v3-bo-sung` chưa gọi LLM thật: `pending` |

## Bước 0: provider và kiểm tra khả năng

- `YonsepoAdapter` (`llm_client/openrouter.py`) dùng lại toàn bộ phần gọi của OpenRouter, chỉ chấp nhận đúng địa chỉ
  `https://yonsepo.tech/v1` và không gửi các cờ định tuyến riêng của OpenRouter.
- **Giới hạn đã chấp nhận:** không có yêu cầu `data_collection: deny` với cổng này. Phải coi mọi thứ trong prompt là bên thứ ba đọc và
  lưu được. Prompt chỉ có tên quan hệ, thống kê và lời mô tả.
- **Chỉ cho mục đích `policy_draft`**, theo ngoại lệ trong `AGENTS.md` (xem mục dưới).
- `tmp/llm_capability_check.py` (không commit) gọi qua `LLMClient().chat(...)`, 5 đến 11 lần. Nội dung prompt là bịa.
  - **Schema:** JSON schema strict, `temperature=0`, `seed=4242`, `max_tokens=1024`. Prompt không nhắc tới JSON hay nhãn được phép, nên
    phản hồi đúng cấu trúc là dấu hiệu cổng có áp dụng schema.
  - **Token phụ trội:** gọi thêm với nội dung nhân đôi. Phần `prompt_tokens` tăng thêm ước lượng số token của prompt; phần còn lại là
    token không do mình gửi. Cách này không cần biết bộ tách token của model.
  - **`temperature` và `seed`:** cùng một prompt viết tự do, 3 lần ở `temperature=0`, `seed=4242`. Nếu 3 lần khác nhau thì không tái lập
    được. Nếu giống hệt nhau thì chạy thêm đối chứng `temperature=1` có seed (3 lần) và không seed (3 lần), vì chỉ riêng 3 lần giống
    nhau không cho biết tham số nào có tác dụng.

### Các lệnh LLM khác khi `.env` đặt `yonsepo`

Người dùng đồng ý ngày 13/12/2026: web Gateway không có chức năng LLM nào khác, nên các lệnh offline ngừng chạy là chấp nhận được.

- Tác nhân `fb15k_agent`, `v3_agent`, `two_key_agent`, kể cả dry-run, dừng với "Chưa cấu hình LLM" và không ghi file nào.
- `company_rag` trả trạng thái `pending` kèm "Chưa cấu hình LLM" và danh sách tài liệu tìm được. Worker `workflow` ghi `pending`.
- **Đã sửa thêm:** trước đó dry-run vẫn chạy và `twokey llm-dry-run` sẽ ghi đè báo cáo đã commit
  `reports/v3/two_key_llm_dry_run_<seed>.json` với provider `yonsepo`, còn lượt chạy thật ghi mọi mã thành `incomplete`. Nay `run()` kiểm
  tra mục đích ngay từ đầu.
- **Chạy lại các lệnh đó:** đổi `.env` về OpenRouter, rồi đổi lại khi demo phần soạn nháp.

  ```
  LLM_PROVIDER=openrouter
  LLM_BASE_URL=https://openrouter.ai/api/v1
  LLM_API_KEY=<khóa OpenRouter, không phải khóa yonsepo>
  LLM_MODEL=<model trên OpenRouter có structured outputs>
  ```

  Phải đổi cả bốn dòng. Sai địa chỉ thì client báo lỗi ngay; sai khóa thì khóa của cổng này bị gửi sang cổng kia.
- `twokey llm-run` dùng `qwen_local` chạy trên máy, không phụ thuộc `LLM_PROVIDER`.

### Có dùng lại `classify_relation` không

Không dùng lại hàm này, chỉ dùng lại các hàm phụ cùng file (`messages`, `schema`, `response_object`, `provenance`).

| `classify_relation` hiện có | Phase LP cần |
|---|---|
| Gửi `samples`, tức giá trị lấy từ dữ liệu | Không được gửi giá trị nào |
| Hai nhãn: thường, nhạy cảm | Ba nhãn, thêm kiểu node, căn cứ, độ chắc chắn |
| Prompt viết riêng cho nhân sự (sức khỏe, khuyết tật, lương) | Miền bất kỳ |
| Mỗi lần gọi một quan hệ | Cả bảng trong một lần, để các kiểu node nhất quán |

Hàm cũ giữ nguyên vì worker `workflow` và `tests/test_llm_evidence.py` còn dùng. Yonsepo chặn mục đích của nó nên giá trị mẫu không đi qua
cổng này.

### Kết quả gọi thật

Chạy lúc 08:16 UTC ngày 13/12/2026, `LLM_MODEL=gpt-6`, 5 yêu cầu, không có lần nào lỗi. Người dùng đồng ý dùng khóa của mình; khóa chỉ
truyền qua biến môi trường của lần chạy, không ghi vào `.env` hay file nào.

| Mục | Kết quả |
|---|---|
| Tham số được nhận | `response_format` (JSON schema strict), `temperature`, `seed`, `max_tokens`: cổng không từ chối tham số nào |
| JSON schema strict được áp dụng | Có, trong 1 lần gọi: đúng cấu trúc, đúng nhãn, đủ 3 quan hệ, dù prompt không nhắc tới JSON hay nhãn |
| `served_model` | `gpt-6` (cả 5 lần) |
| `finish_reason` | `stop` (adapter chỉ nhận `stop`) |
| `usage` của lần gọi schema | 4.317 token vào, 93 token ra |
| Token phụ trội | Cổng báo 4.186 token cho prompt khoảng 66 token: **thừa khoảng 4.120 token** mỗi lần gọi |
| `temperature=0` và `seed=4242` | **Không tái lập được**: 3 lần cùng prompt ra 3 câu chuyện khác nhau |
| Thời gian | 5,5 giây (schema); 7,8–11,5 giây (viết tự do, khoảng 200 token ra) |

- **Chỉ dẫn ẩn:** khoảng 4.120 token không do Gateway gửi, không biết nội dung. Phần này có thể ảnh hưởng đến nháp.
- **Không tái lập:** cổng nhận `temperature` và `seed` mà không báo lỗi, nhưng hai tham số không làm đầu ra cố định. Vì 3 lần đã khác nhau
  nên không chạy đối chứng; chưa biết từng tham số có tác dụng một phần hay bị bỏ qua hẳn.
- **Hệ quả cho thiết kế:** nháp phải được lưu nguyên vào yêu cầu cùng `served_model`, mã băm prompt và thời điểm. Chạy lại LLM có thể ra
  nháp khác. Thí nghiệm mục 10 cần chạy nhiều lần mỗi điều kiện và báo cả mức dao động, nếu nhà cung cấp được chọn cũng không tái lập.

Giới hạn của phép kiểm tra: schema mới thử một lần với bảng 3 quan hệ, nên code vẫn phải tự kiểm tra mọi phản hồi. `served_model` là
tên do cổng trung gian tự báo, không xác minh được độc lập.

## Cổng phát hành cho miền mới (mục 7)

Đọc `release_gate`, `release_utility`, `rule_witnesses` (`risk_engine/two_key_policy.py`), `two_key_result`
(`risk_engine/gateway_audit.py`) và `parse_inputs` (`risk_engine/export_gateway.py`). Chạy thử trong bộ nhớ với bộ demo v3.3 seed 4242 và
một bộ bệnh viện 6 người dựng tay. Bảng dưới là kết quả của cổng **trước** khi sửa.

| Điều kiện | Miền bất kỳ | Lý do |
|---|---|---|
| 0 vi phạm luật một node trung gian | Áp dụng được | Chỉ dùng đồ thị và `anh_xa.tsv` |
| 0 cờ schema G | Áp dụng được | Chỉ dùng nhãn `loai` và mã `ANO_` |
| Giữ ≥ 85% fact thường | Có điều kiện | Chỉ đếm fact có **người ở đầu** theo chiều xuôi |
| Sai số trung vị truy vấn ≤ 20% | Không | 10 truy vấn viết riêng cho nhân sự (phòng ban, kỹ năng, dự án…). Miền khác không có ô đếm nào, sai số là `None`, code coi là trượt |

Kết quả chạy thử trước khi sửa:

| Bản nháp | Kết quả cổng hiện tại |
|---|---|
| Bệnh viện, che đúng hoàn toàn | **Chưa đạt**, chỉ vì không tính được sai số truy vấn |
| Bệnh viện, quan hệ thường có người ở đuôi (`khoa_tiep_nhan`) | Giữ 50% fact thường dù không mất fact nào |
| Bệnh viện, `kieu_dau` của người là `benh_nhan` | Lỗi định dạng: code cố định kiểu của người là `employee` |
| **Nhân sự giả lập, `ban_nhap.tsv` là `kg_goc.tsv` (chưa che gì)** | **Đạt**: 0 vi phạm, 0 cờ, giữ 100%, sai số 0% |
| **Nhân sự giả lập sau Fix, một fact lương nằm trên tên thật** | **Đạt** |

Hai dòng cuối là lỗ hổng có sẵn của cổng, ở cả miền Nhân sự: không điều kiện nào kiểm tra fact **nhạy cảm** nằm trên **tên thật**. Bộ demo
không gặp, vì lỗi mô phỏng chỉ chuyển fact thường sang `ANO_`.

### Quyết định của người dùng (13/12/2026)

- **1A.** Miền mới không xét sai số truy vấn, màn hình hiện "Không áp dụng". Hệ quả: điều kiện về độ dùng được của miền mới chỉ còn mốc
  giữ ≥ 85% fact thường (giữ nguyên mốc này).
- **2A.** Quan hệ thường có người ở đuôi bị phát hiện ở bước thống kê schema, trước khi gọi LLM, và gắn cờ trên màn duyệt. Còn cờ thì
  không duyệt được. Lời từ chối nêu rõ quan hệ nào cần xuất lại với người ở đầu. Không đổi cách chấm.
- **3A.** Thêm điều kiện "0 fact nhạy cảm nằm trên tên thật" cho mọi miền.

### 3A: đã làm

- **Lý do:** kiểm thử đối kháng nộp `kg_goc.tsv` (chưa che gì) làm bản nháp mà cổng vẫn báo Đạt. Điều kiện được thêm **sau khi đã có kết
  quả**, nhưng chỉ làm cổng chặt hơn. Đã ghi thành ngoại lệ trong `AGENTS.md`.
- **Cách tính** (`exposed_sensitive_facts` trong `risk_engine/gateway_audit.py`): đếm fact nhạy cảm có một đầu là người không nằm sau mã
  `ANO_`. Tính cả tên không có trong `anh_xa.tsv`, vì tên viết khác một chút vẫn là tên thật.
- **Phạm vi:** chỉ ở cổng của Gateway. `release_gate` của plan và các báo cáo trong `reports/v3/` không đổi.
- **Fix** không sửa lỗi này. Lý do Chưa đạt yêu cầu xuất lại bản nháp.
- **Lần kiểm định cũ** không có số này; màn admin ghi "chưa đo". Bản đã Đạt sau Fix từ trước vẫn tải được.

So trước và sau khi thêm điều kiện (kiểm định và Fix, mọi chỉ số, 9 phương pháp, danh sách mã và SHA-256 bản đã sửa):

| Seed | Bộ | So với số cũ | Trước Fix → sau Fix | Fact nhạy cảm trên tên thật |
|---:|---|---|---|---:|
| 4242 | nhay_cam v3.3 | Giống hệt | Chưa đạt 61/600 → Đạt 0/600 | 0 → 0 |
| 4242 | nhay_cam v3.2 | Giống hệt | Chưa đạt 8/600 → Đạt 0/600 | 0 → 0 |
| 4242 | che_het | Giống hệt | Chưa đạt 196/600 → Đạt 25/600 | không áp dụng |
| 7 | nhay_cam v3.3 | Giống hệt | Chưa đạt 68/600 → Đạt 0/600 | 0 → 0 |
| 7 | nhay_cam v3.2 | Giống hệt | Chưa đạt 9/600 → Đạt 0/600 | 0 → 0 |
| 7 | che_het | Giống hệt | Chưa đạt 195/600 → Đạt 27/600 | không áp dụng |

### Họ tên nằm trong giá trị: lỗ hổng và cách vá (13/12/2026)

**Lý do:** kiểm thử đối kháng đặt họ tên vào cột giá trị của bản che hết. Ở tầng chấm, cả 600 họ tên viết HOA lọt qua, sau Fix vẫn Đạt và
file xuất còn đủ 600 họ tên. Kiểm tra được thêm **sau khi đã có kết quả**, nhưng chỉ từ chối thêm file, không đổi cách chấm.

**Đính chính:** lần thử đầu gọi thẳng tầng chấm, không qua API. Trên web, API đã có sẵn bộ lọc chặn tên viết HOA, nhưng bộ lọc đó chỉ biết
họ tên của corpus demo và so nguyên dấu, nguyên khoảng trắng. Thử lại qua API trước khi vá:

| Họ tên trong cột giá trị | Trước khi vá (API) | Sau khi vá |
|---|---|---|
| Đúng nguyên văn, viết HOA, viết thường | Từ chối | Từ chối |
| **Bỏ dấu** | **Lọt** | Từ chối |
| **Thừa khoảng trắng** | **Lọt** | Từ chối |
| Miền khác, họ tên không có trong corpus demo | Chỉ chặn khi khớp nguyên văn `anh_xa.tsv` | Từ chối |

**Cách làm** (`name_lines` trong `risk_engine/gateway_audit.py`):

- Lấy họ tên từ `anh_xa.tsv` của chính bộ file. Tìm cả dạng có hậu tố và đã bỏ hậu tố trùng tên, chỉ xét họ tên từ 2 chữ trở lên.
- Chuẩn hóa hoa/thường, dấu, dấu câu và khoảng trắng. Tính cả khi họ tên chỉ là một phần của giá trị ("Kỹ năng Nguyễn Văn A").
- Phạm vi: mọi giá trị của bản che hết; giá trị của fact nhạy cảm ở bản chỉ che nhạy cảm.
- Lời từ chối ghi số dòng và quan hệ, không in họ tên. Nhật ký chỉ ghi loại lỗi `names`.

**Hạn chế:** không nhận ra tên viết tắt, thiếu chữ, sai chính tả, hay người không có trong `anh_xa.tsv`. Ở miền mới, họ tên hai chữ trùng
địa danh có thể gây từ chối nhầm.

**Chạy lại 6 bộ demo** (v3.3, v3.2, che hết; seed 4242 và 7): không bộ nào bị từ chối, kết quả kiểm định và Fix không đổi. Thêm khoảng
0,05 giây mỗi lần nhận file, gồm cả đọc file.

### Chặn gửi ngoại lệ khi phải xuất lại bản nháp (13/12/2026)

- Chặn khi bản nháp còn fact nhạy cảm trên tên thật, hoặc còn họ tên trong giá trị. Máy chủ đọc lại file của lần kiểm định nên áp dụng cả
  với lần kiểm định cũ.
- Màn nhân viên ẩn khung gửi ngoại lệ và ghi rõ phải xuất lại bản nháp. Các trường hợp Chưa đạt khác không đổi.

### Bộ file khớp nhiều miền (chốt 13/12/2026)

- Các miền khớp được coi là giống nhau khi mọi thứ ảnh hưởng đến chấm đều giống: `loai`, `kieu_dau`, `kieu_duoi`, `chieu_xuoi`, ngưỡng và
  cổng của miền. Giống hết thì kiểm định ngay.
- Khác bất kỳ chỗ nào thì chuyển yêu cầu cho admin chọn miền. Nhật ký ghi miền được chọn và ai chọn.
- Miền Nhân sự giữ nguyên đường dẫn. Miền mới nằm trong thư mục riêng.

## Quyết định của người dùng cho các bước sau (13/12/2026)

- **Giao diện (mục 9):** dưới ô mô tả dữ liệu của nhân viên có dòng "Không ghi họ tên hay giá trị cụ thể của dữ liệu". Đã làm.
- **Thí nghiệm (mục 10):** chạy bằng yonsepo, model `gpt-6`, như demo. Quyết định này thay cho ý định trước đó là dùng nhà cung cấp chính chủ.
  - **Đặt trước, chưa chạy:** 5 lần cho mỗi điều kiện (a), (b), (c), prompt `lp-policy-v2`. Xem mục "Thiết kế thí nghiệm, đặt trước khi chạy".

## Backend Phase LP

- `risk_engine/policy_schema.py` thống kê fact phân biệt theo từng file, số đuôi, tỉ lệ đuôi riêng của một đầu và số đầu `ANO_`.
  Dò chiều ngược trên KG gốc. `INVERSE_MATCH = 0.95` là số cặp cạnh đảo khớp chia số cạnh của phía lớn hơn.
  Đề xuất chiều xuôi khi mỗi quan hệ chỉ có một đối ứng, ưu tiên phía có nhiều node người ở đầu hơn. Nếu vẫn bằng nhau,
  thứ tự tên tạo đề xuất ổn định để admin xác nhận. Cờ 2A giữ cả quan hệ có người ở đuôi và lý do chặn nếu quan hệ thường
  theo chiều xuôi vẫn đặt người ở đuôi. Chiều ngược đã xác nhận được xét theo chiều xuôi. Cả KG gốc và bản nháp dùng chung hàm
  kiểm tra kiểu node ở `risk_engine/export_gateway.py`. Kiểu người của miền lấy từ các khóa trong bảng ánh xạ và dùng kiểu
  nội bộ của bộ chấm khi dựng đồ thị.
- `risk_engine/policy_draft_prompt.py` và `risk_engine/policy_draft.py` dùng prompt `lp-policy-v2`, JSON schema strict và
  purpose `policy_draft`. Mô tả tối đa 2.000 ký tự và được mã hóa trong khối dữ liệu tham khảo. Mỗi lần chạy lại lấy phản hồi
  mới, tối đa hai lần sau lần đầu. Nháp chứa nhãn gốc, nhãn áp dụng, căn cứ đã kiểm tra và cờ. Nếu đã sửa bảng thì chạy lại
  chỉ cập nhật phần đề xuất của LLM. Hồ sơ riêng giữ nguyên phản hồi và nguồn gốc mỗi lần. `llm_client/__init__.py` tắt cache
  cho purpose này để chạy lại và hai điều kiện thí nghiệm nhận mẫu riêng.
- `audit_demo/gateway_policy.py` giữ nguyên đường dẫn Nhân sự và lưu từng phiên bản miền mới dưới
  `gateway_policy/domains/<mien>/<phien_ban>.json`. Lần chạy lưu miền, phiên bản và SHA-256. So khớp nhiều miền xét toàn bộ
  các cột ảnh hưởng chấm, kiểu người dùng để dựng graph, ngưỡng áp dụng và cổng phát hành. Miền khớp khác nhau đưa danh sách
  lựa chọn lên admin. Nếu chính sách trong danh sách đã đổi phiên bản, API trả 409 để yêu cầu được xem lại theo chính sách mới.
- `risk_engine/gateway_audit.py` dùng bốn điều kiện đã chốt cho bản miền mới. Sai số truy vấn có
  `metrics.checks.relative_error = "khong_ap_dung"` và `metrics.median_relative_error = null`. Lần chạy có bản che hết dùng
  chính sách Nhân sự còn miền chưa có KG công khai chỉ nhận bản chỉ che nhạy cảm. Luật, thang Fix và chín phương pháp giữ
  cùng hàm tính. `risk_engine/gateway_people.py` dựng bằng chứng theo kiểu người và miền đang dùng.
- `audit_demo/gateway.py`, `audit_demo/gateway_requests.py`, `audit_storage/gateway.py` dùng lại ID của hồ sơ lần kiểm định
  cho yêu cầu. PostgreSQL lưu yêu cầu trong `gateway.runs.record.policy_request`; chế độ file lưu trong `run.json`.
  TSV và bản chính sách dùng để chấm nằm trong thư mục riêng của ID. Yêu cầu đang chờ hoặc bị từ chối xuất hiện trong
  `policy_requests`. Khi duyệt, chính ID đó có kết quả trong `runs`. Nhật ký có các hành động `policy_request`,
  `policy_draft`, `policy_draft_start`, `policy_draft_resume`, `policy_draft_failed`, `policy_edit`, `policy_approve`, `policy_reject`, `policy_domain_select`. Sự kiện LP ghi tên đăng nhập,
  mã yêu cầu và thông tin thao tác; lời mô tả, tên người trong đồ thị và phản hồi thô ở hồ sơ riêng.
- Bước duyệt ngoại lệ và tải theo ngoại lệ kiểm tra lại **bản đã nộp và bản sau Fix** bằng chính sách lưu với lần chạy.
  Phát hiện fact nhạy cảm trên tên thật hoặc họ tên trong giá trị trả 409 kèm lý do. Cách này áp dụng cả với ngoại lệ cũ.
- `risk_engine/policy_experiment.py` là lệnh thí nghiệm. `tests/test_gateway_lp.py` kiểm tra thống kê, prompt, LLM mock,
  xét miền, người ở đuôi, quyền và ngoại lệ cũ. `tests/test_gateway_storage.py` kiểm tra luồng lưu và mở lại trên PostgreSQL.

### Hợp đồng API cho giao diện

Các đường dẫn dưới tiền tố `/api/gateway`. Phản hồi dùng `Cache-Control: no-store`. Mọi thao tác duyệt cần phiên admin.
Tài khoản nhân viên gọi API quản trị nhận 404. Chỉ người gửi xem được yêu cầu trong lịch sử của mình. Các endpoint yêu cầu
không trả triple, bảng ánh xạ, đáp án hoặc phản hồi LLM thô.

| Phương thức và đường dẫn | Dữ liệu gửi | Phản hồi thành công |
|---|---|---|
| `POST /audit` | Multipart `kind`, `ban_nhap`, `kg_goc`, `anh_xa`, `description` | 200 như kết quả Kiểm định hiện tại, thêm `mien`, `policy_version`; hoặc 202 `{status, request}`, trả về ngay với `dang_soan_nhap` (cần LLM), `cho_chon_mien` (trùng quan hệ với nhiều miền, admin phải chọn) hoặc `cho_duyet` (khớp trọn nhiều miền, chỉ cần chọn miền). Máy khách cũ chưa gửi trường `description` đi qua luồng Nhân sự cũ. Gửi chuỗi rỗng để dùng luồng khớp miền mà chưa có mô tả. |
| `GET /runs` | Không có | `{runs, total, policy_requests}`. `runs` chỉ gồm lần đã kiểm định. `policy_requests` có tối đa 100 yêu cầu gần nhất theo thời điểm gửi hoặc quyết định. Dùng mục này để hiện thông báo khi đăng nhập lại. |
| `GET /runs/{id}` | Không có | `{policy_request}` khi đang soạn, chờ hoặc bị từ chối. Lần đã kiểm định trả cấu trúc cũ thêm `mien` và phiên bản miền. |
| `GET /admin/policy-requests` | Không có | `{pending, drafting, requests}` (`pending` gồm cả `loi_soan_nhap`, `cho_chon_mien`), danh sách tóm tắt kèm `account`, `account_name`, `choice`. |
| `GET /admin/policy-requests/{id}` | Không có | Chi tiết yêu cầu, mô tả, thống kê, đề xuất đã kiểm tra, bảng đang sửa, các cờ, `account_name`, `draft_started_at`, `reruns_remaining`, `overlaps`, `choice`, `added`. |
| `POST /admin/policy-requests/{id}/choice` | `{kieu: "bo_sung", mien}` hoặc `{kieu: "mien_moi"}` | Chi tiết yêu cầu theo lựa chọn mới, LLM soạn lại ở nền. Xem mục "Bổ sung quan hệ vào miền đã có". |
| `POST /admin/policy-requests/{id}/draft` | Không có | Trả về ngay với `status: "dang_soan_nhap"`; hỏi lại endpoint chi tiết để biết khi nào xong. 409 khi đang có lượt soạn, hết lượt, yêu cầu đã được xử lý hoặc chỉ cần chọn miền. |
| `PUT /admin/policy-requests/{id}/relations` | `{relations: [{quan_he, loai?, kieu_dau?, kieu_duoi?, chieu_xuoi?}]}` | Chi tiết và cờ đã cập nhật. Gửi `chieu_xuoi: ""` để đặt quan hệ theo chiều xuôi. |
| `POST /admin/policy-requests/{id}/approve` | `{mien, policy_version?}` | Khi bổ sung phải gửi `policy_version` của các dòng khóa đang xem. Chi tiết có `status: "da_kiem_dinh"` và phiên bản. Yêu cầu có `choices` chỉ nhận một miền trong danh sách. Khi thiếu chính sách, dùng định danh miền mới hoặc miền đã tạo trước đó. 422 nếu bảng chính sách hoặc dữ liệu sai; 409 nếu miền đã đổi. |
| `POST /admin/policy-requests/{id}/reject` | `{reason}`, từ 1 đến 1.000 ký tự | Chi tiết có `status: "bi_tu_choi"` và lý do để hiện trong lịch sử. |
| `GET /policy` | Không có | Thêm `known_relations`: tên quan hệ của từng chính sách đã duyệt, theo loại dữ liệu. Trình duyệt dùng để biết bộ file đã có chính sách chưa. |
| `GET /admin/policy?mien=nhan_su` | Tham số `mien` tùy chọn | Thêm `mien`, `domains`, `allowed_kinds`, `added` (quan hệ → phiên bản đã thêm). Miền mới có `threshold: null` và chỉ có `nhay_cam`. |

Ví dụ nhân viên nộp file ở chế độ Phase LP và nhận yêu cầu đang chờ.

```text
POST /api/gateway/audit
Content-Type: multipart/form-data

kind=nhay_cam
ban_nhap=@ban_nhap.tsv
kg_goc=@kg_goc.tsv
anh_xa=@anh_xa.tsv
description=Hồ sơ công việc, mô tả theo loại thông tin.
```

```json
{
  "status": "dang_soan_nhap",
  "request": {
    "run_id": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
    "kind": "nhay_cam",
    "created_at": "2026-12-13T05:00:00+00:00",
    "status": "dang_soan_nhap",
    "reason": null,
    "decided_at": null,
    "mien": null,
    "policy_version": null
  }
}
```

Khi yêu cầu là `dang_soan_nhap`, các thao tác sửa, duyệt, từ chối và chạy lại trả 409 "LLM đang soạn nháp cho yêu cầu này. Chờ soạn xong rồi
thao tác."

Trích các trường dùng để dựng màn chi tiết admin. Các trường của yêu cầu ở ví dụ trên vẫn có trong phản hồi đầy đủ.

```json
{
  "account": "nv1",
  "description": "Hồ sơ công việc, mô tả theo loại thông tin.",
  "stats": [{
    "quan_he": "co_vai_tro",
    "kg_goc": {"facts": 2, "distinct_tails": 2, "unique_tail_ratio": 1, "ano_heads": 0, "ano_tails": 0, "person_heads": 2, "person_tails": 0},
    "ban_nhap": {"facts": 2, "distinct_tails": 2, "unique_tail_ratio": 1, "ano_heads": 0, "ano_tails": 0, "person_heads": 2, "person_tails": 0},
    "chieu_xuoi": "",
    "person_tail": false
  }],
  "choices": [],
  "attempts": 1,
  "reruns_remaining": 2,
  "draft": {
    "meta": {"status": "LLM chưa chạy", "provider": null, "model": null, "served_model": null, "ly_do": "Chưa cấu hình LLM", "usage": {}, "prompt_version": "lp-policy-v2", "prompt_sha256": "<sha256>"},
    "rows": [{"quan_he": "co_vai_tro", "loai": "nhay_cam", "kieu_dau": "", "kieu_duoi": "", "nguoi_ngoai_biet": "khong", "chieu_xuoi": "", "can_cu": null, "chac_chan": null, "mo_ta_noi": null, "trich_mo_ta": null, "loai_de_xuat": null, "flags": []}]
  },
  "rows": [{"quan_he": "co_vai_tro", "loai": "nhay_cam", "kieu_dau": "", "kieu_duoi": "", "nguoi_ngoai_biet": "khong", "chieu_xuoi": "", "can_cu": null, "chac_chan": null, "mo_ta_noi": null, "trich_mo_ta": null, "loai_de_xuat": null, "flags": []}],
  "flags": [{"message": "Cần điền kiểu đầu và kiểu đuôi.", "blocking": true}],
  "decided_by": null
}
```

Các trường cho phần LLM, mới từ `lp-policy-v2`. Một dòng `draft.rows` khi LLM đã chạy (số minh họa, không phải kết quả LLM thật):

```json
{"quan_he": "nam_sinh", "loai": "nhay_cam", "kieu_dau": "nguoi", "kieu_duoi": "nam", "nguoi_ngoai_biet": "co", "chieu_xuoi": "",
 "can_cu": "ten_quan_he", "chac_chan": "cao", "mo_ta_noi": "thuong", "trich_mo_ta": "năm sinh không nhạy cảm",
 "loai_de_xuat": "nhay_cam", "flags": ["Mâu thuẫn"]}
```

- `mo_ta_noi`: `nhay_cam`, `thuong`, `khong_nhac`, hoặc `null` khi LLM chưa chạy. `trich_mo_ta` là chuỗi rỗng khi `khong_nhac`.
- `can_cu`: đoạn trích, `ten_quan_he`, hoặc `null` khi trích dẫn không có thật.
- `flags` của một dòng gồm: `Không có căn cứ`, `Chắc chắn thấp`, `Mâu thuẫn`, `Có thể che thừa hoặc che sót`, `Có thể quên che`,
  `Có thể che thừa`. Khi admin đổi `loai`, máy chủ tính lại bốn cờ sau theo loại mới trong `rows`; `draft.rows` giữ nguyên.
- `draft.meta.ly_do`: lý do LLM chưa soạn được nháp, `null` khi soạn được.

`draft.rows` là đề xuất để đối chiếu, `rows` là bảng admin lưu và duyệt. Ví dụ thao tác lần lượt gửi
`{"relations":[{"quan_he":"co_vai_tro","loai":"thuong","kieu_dau":"nguoi","kieu_duoi":"vai_tro","chieu_xuoi":""}]}`,
rồi `{"mien":"van_hanh"}`. Nếu cần từ chối, gửi `{"reason":"Cần xuất lại dữ liệu theo cấu trúc đã thống nhất."}`.
Khi `choices` có dữ liệu, mỗi phần tử có `mien` và `policy_version`, ví dụ
`[{"mien":"nhan_su","policy_version":1},{"mien":"van_hanh","policy_version":2}]`. Mở lại lần đã kiểm định cùng ID để xem
`audit_result`, chạy Fix và tải file theo quyền hiện có. Dùng `run_id` để ghép bản ghi `da_kiem_dinh` vào dòng kết quả hiện có
và giữ quyết định trong chuông thông báo.

### Kiểm tra lại sáu bộ Nhân sự giả lập

Cả sáu bộ được dựng trong bộ nhớ và kiểm tra vòng lại với báo cáo M3 hoặc thang che hết, gồm đối chứng ngẫu nhiên.
Hàm Kiểm định/Fix của Gateway cũng chạy trên sáu bộ. Bảng ghi 12 ký tự đầu của SHA-256 file TSV sau Fix để đối chiếu lần chạy này.

| Seed | Bộ | Kết quả trước → sau Fix | So với số đã lưu | SHA-256 TSV sau Fix |
|---:|---|---|---|---|
| 4242 | Chỉ che nhạy cảm v3.3 | Chưa đạt 61/600 → Đạt 0/600 | Khớp | `a9b8bf03d666` |
| 4242 | Chỉ che nhạy cảm v3.2 | Chưa đạt 8/600 → Đạt 0/600 | Khớp | `bcbd5531e456` |
| 4242 | Che hết | Chưa đạt 196/600 → Đạt 25/600 | Khớp | `2c1e3d45f24c` |
| 7 | Chỉ che nhạy cảm v3.3 | Chưa đạt 68/600 → Đạt 0/600 | Khớp | `bb75782d2f89` |
| 7 | Chỉ che nhạy cảm v3.2 | Chưa đạt 9/600 → Đạt 0/600 | Khớp | `03242af0d1d9` |
| 7 | Che hết | Chưa đạt 195/600 → Đạt 27/600 | Khớp | `88b3ad2d55bb` |

### Kết quả kiểm thử (lần bàn giao backend đầu tiên; số mới nhất ở cuối báo cáo)

- `python -m unittest discover -s tests -v` với `GATEWAY_STORAGE_INTEGRATION=1` thu thập 265 bài.
  254 đạt và 11 bỏ qua theo điều kiện sẵn có. Bài PostgreSQL của Gateway chạy trên cơ sở dữ liệu kiểm thử riêng, gồm
  gửi yêu cầu, mở lại, duyệt và lưu chính sách từ nháp dự phòng.
- `python web/build.py --test` có 53 bài đạt và build thành công. Hợp đồng API ở trên dùng để nối phần giao diện sau.
- CLI thí nghiệm đã kiểm tra `--help` trên PowerShell và chạy cả hai điều kiện trong test bằng provider mock.
- Đã chạy lại Gateway cục bộ và xác nhận endpoint yêu cầu Phase LP đang phục vụ trên cổng 8080.

### Thí nghiệm, hạn chế và việc tiếp theo

- Kết quả LLM thật xem mục "Kết quả thí nghiệm". Lệnh `python -m risk_engine.policy_experiment --help` liệt kê tham số. CLI nhận
  `--provider`, đường dẫn `--approved` tới `quan_he.csv` Nhân sự v3.3 và `--out` tới file JSON mới dưới `reports/`.
  Điều kiện: xem mục "Thiết kế thí nghiệm, đặt trước khi chạy". Mỗi điều kiện lưu đủ năm lần,
  mã băm prompt, provider, model, served model, cách phân loại và số cờ. Recall chính đo nhãn đề xuất gốc, đồng thời lưu
  recall sau quy tắc đổi nhãn độ chắc chắn thấp. Lượt lỗi có số đo trống và được giữ để theo dõi.
- Bộ lọc mô tả so với các giá trị của bộ file sau chuẩn hóa. Tên ngoài bộ file, viết tắt hoặc sai chính tả có thể lọt.
  Cờ **Mâu thuẫn** dựa trên `mo_ta_noi` do LLM đọc; code chỉ kiểm tra trích dẫn có thật. LLM đọc sai ý câu trích thì cờ cũng sai.
  `yonsepo` có thể đưa ra nháp khác ở lượt sau.
- **Đáp án lộ một phần qua thống kê:** ở bản nháp Nhân sự giả lập, cả 4 quan hệ nhạy cảm có 100% fact nằm trên mã `ANO_`, 23 quan hệ thường chỉ
  khoảng 12–25%. LLM thấy các số này. Prompt cấm dùng chúng, nhưng recall của (a) và (b) vẫn có thể cao hơn khả năng thật. Điều kiện (c) được
  thêm để đo phần này.

### Nhà cung cấp LLM đã chốt (13/12/2026)

Yonsepo, model `gpt-6`, cho cả demo soạn nháp và thí nghiệm mục 10. Mọi báo cáo dùng yonsepo phải ghi ba hạn chế:

1. Cổng chèn khoảng 4.120 token chỉ dẫn ẩn mỗi lần gọi, không biết nội dung.
2. `temperature` và `seed` không có tác dụng: cùng prompt, `temperature=0`, cùng seed, 3 lần ra 3 kết quả khác nhau. Không chạy đối chứng
   nên chưa loại trừ tác dụng một phần.
3. Không có cờ yêu cầu không lưu dữ liệu. Coi mọi thứ trong prompt là bên thứ ba đọc và lưu được.

Cấu hình ghi ở `AGENTS.md` và `.env.example`. Lệnh thí nghiệm tự ghi ba hạn chế vào file kết quả.

## Rà lại phần backend (13/12/2026)

**Số test.** Không có bài nào bị xóa, gộp hay đổi điều kiện bỏ qua trong Phase LP. Con số 270 là do cộng nhầm: lần chạy trước báo
`Ran 258 tests … OK (skipped=12)`, nên 258 đã gồm 12 bài bỏ qua (246 đạt). Thêm 7 bài của `tests/test_gateway_lp.py` thành 265. Số bỏ qua giảm
từ 12 còn 11 vì bài PostgreSQL được bật bằng `GATEWAY_STORAGE_INTEGRATION=1`. Vài tên bài khác với commit gần nhất là do các phase trước đổi
tên hoặc thay bài khi khôi phục khóa tên và khi nhân viên chỉ còn tải 3 file.

**Đã sửa:**

| Chỗ lệch | Cách sửa |
|---|---|
| Duyệt một bảng giống hệt chính sách hiện hành của miền vẫn tăng phiên bản, làm các lần kiểm định cũ của miền phải chạy lại mới Fix được | Không đổi gì thì giữ phiên bản, như chính sách Nhân sự |
| Một tên kiểu node trùng giá trị trong file làm mất cả bản nháp | Để trống riêng ô đó cho admin điền |
| Bản nháp lỗi chỉ ghi "LLM chưa chạy", không biết vì sao | Thêm `meta.ly_do` |
| Giới hạn 4.096 token đầu ra và 60 giây quá sát cho bảng 33 quan hệ (ước tính 3.000–4.000 token, 1–2 phút) | Nâng lên 8.192 token và 300 giây, chỉ cho bước soạn nháp. Chưa kiểm chứng bằng lời gọi thật |

**Đã báo người dùng và chốt ngày 13/12/2026:**

- Quyết định 2A chỉ nêu chặn **gửi** ngoại lệ. Backend còn chặn cả **duyệt** và **tải** theo ngoại lệ cũ khi bản dữ liệu còn fact nhạy cảm trên
  tên thật hoặc họ tên trong giá trị. **Giữ nguyên**: người dùng đã yêu cầu làm như vậy.
- Trước đây máy chủ chờ LLM xong mới trả lời nhân viên, và admin chạy lại LLM thì các thao tác duyệt khác phải chờ. **Đã đổi** sang soạn
  nháp chạy nền, xem mục "Soạn nháp chạy nền".

## Prompt lp-policy-v2 (13/12/2026, trước khi chạy thí nghiệm)

Chưa có lần gọi thật nào bằng v1, nên thay đổi này không dựa trên kết quả LLM.

| Thay đổi | Lý do |
|---|---|
| Thêm danh mục dữ liệu cá nhân nhạy cảm theo Điều 4 Nghị định 356/2025/NĐ-CP | Có chuẩn tham chiếu bên ngoài thay cho hiểu biết riêng của model |
| Căn cứ chính là nghĩa của tên quan hệ, đối chiếu danh mục và lời mô tả. Cấm dùng số fact đã che của bản nháp để quyết `loai` | Bản nháp có thể che thừa hoặc che sót, và đó là lỗi Gateway cần phát hiện |
| Code gắn cờ theo tỉ lệ fact đã che | Admin thấy chỗ đáng nghi mà LLM không được tự đổi loại theo bản nháp |
| `mo_ta_noi` và `trich_mo_ta` thay cho cờ Mâu thuẫn dựa trên mẫu câu | Mẫu câu cũ chỉ bắt được câu ghi đúng tên quan hệ, ví dụ `co_bao_cao là nhạy cảm` |

- **Điều 4, đã thay bằng nguyên văn (13/12/2026, trước mọi lần gọi thật).** Bản đầu của v2 dùng bản tóm lược đọc từ ketoananpha.vn. Nay prompt chứa
  nguyên văn khoản 1 Điều 4: câu mở đầu và 12 điểm (a, b, c, d, đ, e, g, h, i, k, l, m). Đã bỏ TODO. Giữ tên `lp-policy-v2` vì chưa có lần chạy
  thật nào dùng bản tóm lược.
  - Văn bản do người dùng dán. Người dùng nêu nguồn chính thức là
    https://vbpl.moj.gov.vn/TW/Lists/vbpq/Attachments/187276/ND.356.2025.doc; máy làm việc không mở được link này nên chưa tự đối chiếu với file gốc.
  - Chỉ bỏ dấu vết sao chép: số trang chen giữa, chỗ ngắt dòng, và "1)" trả về "l)".
  - Danh mục không nêu đích danh lương của nhân viên. LLM có thể xếp `salary_band` là thường khi không có lời mô tả. Giữ nguyên prompt,
    không thêm gợi ý về lương, vì như vậy là chỉnh prompt theo đáp án.
- **Cờ do code tính:** `MASKED_SHARE_LOW = 0.05`, `MASKED_SHARE_HIGH = 0.90` (không tính hai mốc). Cờ không đổi cách chấm.
  - Tính theo loại LLM đề xuất (`loai_de_xuat`), không theo loại đã bị đổi thành nhạy cảm do chắc chắn thấp.
  - Quan hệ chiều ngược có người ở đuôi, nên đếm mã `ANO_` ở đuôi (`ano_tails`, thống kê mới). Đếm ở đầu thì luôn ra 0.
  - Thử với nhãn đã duyệt của bộ v3.3 seed 4242: cả 23 quan hệ thường có hai cờ che thừa, khớp với lỗi gán nhãn của bộ này; 4 quan hệ nhạy cảm
    và 6 quan hệ danh mục không có cờ.
- **Trích dẫn:** so không phân biệt hoa/thường và khoảng trắng, giữ dấu. Áp dụng cho `can_cu` và `trich_mo_ta`.

### Bộ lọc lời mô tả: đã nới (người dùng chốt 13/12/2026)

**Lý do:** thử 12 lời mô tả tự nhiên với hai bản của bộ v3.3 seed 4242. Bản thứ hai thay mã bằng chữ thường gặp ("Python", "2015", "Kế toán"…),
phần chữ thay vào là dựng tay.

| Bộ | Bộ lọc cũ chặn | Bộ lọc mới chặn |
|---|---:|---:|
| Nhân sự giả lập gốc (giá trị là mã như `SKILL_25`) | 0/12 | 0/12 |
| Giá trị viết bằng chữ thường | 10/12 | 0/12 |

**Quy tắc mới** (`_private_values` trong `risk_engine/policy_schema.py`):

- Luôn chặn họ tên và mã nhận dạng. Tính cả người không có trong `anh_xa.tsv` nếu nhận ra được từ đồ thị.
- Giá trị khác chỉ chặn khi gắn với **1 hoặc 2 người** (`RARE_HOLDERS = 2`). Mã `ANO_` và tên thật của cùng một người tính là một.

**Đánh đổi:** tên phòng, tỉnh, kỹ năng và các giá trị từ 3 người trở lên cùng có sẽ **được gửi tới yonsepo** nếu nhân viên tự ghi trong lời mô tả.
Yonsepo là bên thứ ba, có thể đọc và lưu. Màn nhân viên nhắc không ghi giá trị cụ thể và nói rõ lời mô tả được gửi ra dịch vụ LLM bên ngoài.

**Test:** 12 câu trên chạy với một bộ dựng tay có giá trị chữ thường và với bộ Nhân sự giả lập v3.3; thêm các trường hợp phải chặn (giá trị 2 người có, họ
tên, người ngoài `anh_xa.tsv`, mã `ANO_`).

### Kiểm tra sau prompt v2 (số mới nhất ở cuối báo cáo)

- Python, có `GATEWAY_STORAGE_INTEGRATION=1`: 271 bài, 260 đạt, 11 bỏ qua. Thêm 6 bài so với lần trước.
- `python web/build.py --test`: 53 bài đạt, build OK.
- 6 bộ demo Nhân sự giả lập: kết quả trước và sau Fix giống hệt file đối chiếu của lần trước, so từng byte.
- Lúc kiểm tra này chưa gọi LLM thật bằng v2. Kết quả sau đó: mục "Kết quả thí nghiệm".

## Soạn nháp chạy nền (13/12/2026)

- **Trạng thái mới `dang_soan_nhap`** ("Đang soạn nháp"). Nhân viên gửi xong nhận phản hồi ngay; LLM chạy nền rồi yêu cầu chuyển sang
  `cho_duyet`. LLM lỗi hay hết thời gian thì vẫn sang `cho_duyet`, bảng dự phòng là mọi quan hệ đều nhạy cảm.
- **Một lượt cho mỗi yêu cầu.** Mỗi lượt giữ một mã riêng (`draft_job.token`). Đang có lượt chạy thì bấm chạy lại nhận 409. Kết quả về trễ với mã
  cũ bị bỏ. Toàn máy chủ chạy tối đa 2 lượt cùng lúc.
- **Máy chủ khởi động lại giữa chừng:** các yêu cầu đang soạn được tự chạy lại, không trừ vào số lần chạy lại của admin. Nếu luồng nền chết mà
  máy chủ còn chạy, màn admin hiện nút Chạy lại LLM.
  - Tự chạy lại **tối đa 1 lần** trong cả đời một yêu cầu (`MAX_RESUMES`), vì lượt bị cắt ngang có thể đã được yonsepo tính phí.
  - Bị ngắt thêm lần nữa thì yêu cầu sang trạng thái `loi_soan_nhap` ("Lỗi soạn nháp") và Gateway không gọi LLM nữa. Admin bấm Chạy lại LLM,
    tự điền bảng hoặc từ chối. Nhật ký ghi `policy_draft_failed`.
- **Giả định:** một tiến trình web. Chạy nhiều tiến trình `audit_demo` trên cùng dữ liệu thì việc khóa một lượt không còn bảo đảm.
- **Test** (`tests/test_gateway_lp.py`): gửi nhận `dang_soan_nhap`; mọi thao tác khác bị chặn lúc đang soạn và LLM chỉ được gọi một lần; khởi
  động lại thì tự chạy lại và bỏ kết quả cũ; khởi động lại lần hai, lần ba thì không gọi LLM nữa và admin chạy lại được; luồng chết thì admin chạy lại được.

## Giao diện (mục 9, 13/12/2026)

| Màn | Có gì |
|---|---|
| `/user` | Ô **Mô tả dữ liệu** (tối đa 2.000 ký tự). Trình duyệt đọc tên quan hệ trong `ban_nhap.tsv` và `kg_goc.tsv`: đã có chính sách thì nút là **Kiểm định dữ liệu**, chưa có thì **Gửi yêu cầu kiểm định** kèm lời giải thích. Bản che hết chưa có chính sách thì khóa nút và nêu lý do. |
| `/user`, Lịch sử và chuông | Nhãn Đang soạn nháp, Chờ duyệt chính sách, Lỗi soạn nháp, Bị từ chối (kèm lý do). Chuông báo khi yêu cầu đã có quyết định. Cập nhật mỗi 15 giây. |
| `/admin` | Thẻ **Yêu cầu chính sách chờ duyệt** |
| `/admin/policy-request` | Danh sách, và màn duyệt: lời mô tả, đề xuất và căn cứ của LLM, dòng có cờ tô nền vàng, sửa loại, kiểu node, chiều xuôi; Duyệt và kiểm định, Từ chối, Chạy lại LLM. Khớp nhiều miền thì chọn miền. |
| `/admin/policy` | Ô **Miền dữ liệu**. Miền mới chỉ xem; bảng chỉ đổi qua việc duyệt yêu cầu. |
| `/admin/run` | Sai số truy vấn hiện "Không áp dụng" ở miền mới; hiện tên miền và phiên bản |

- **Máy chủ vẫn là nơi quyết định.** Nhãn nút do trình duyệt đoán từ tên quan hệ. Nếu không đọc được chính sách hoặc bộ file khớp nhiều miền
  khác cách chấm, nút vẫn ghi Kiểm định dữ liệu và máy chủ trả về yêu cầu chờ duyệt.
- Bấm Duyệt thì bản sửa trên màn được lưu trước. Nếu còn lỗi phải xử lý thì không gửi duyệt.

**Đi thử trên trình duyệt** (Edge headless, máy chủ riêng, dữ liệu bệnh viện 6 người dựng tay, **LLM giả lập, không gọi yonsepo**): gửi yêu cầu →
đang soạn → admin sửa một nhãn và duyệt miền `benh_vien` → kiểm định Chưa đạt → Fix Đạt → nộp lại cùng bộ file thì kiểm định ngay. Không có lỗi
JavaScript. Hai lỗi tìm thấy và đã sửa: nháp không có `served_model` bị hiện là LLM lỗi; cột cờ bị cắt ở mép phải.

## Kiểm tra giới hạn: đạt

Một lần gọi thật với bảng 33 quan hệ của bộ Nhân sự giả lập v3.3 seed 4242, kèm mô tả trung tính. **Đây là kiểm tra giới hạn, không tính vào thí nghiệm
mục 10.** File kết quả không lưu nhãn LLM chọn, để không ai chỉnh prompt theo nó.

```powershell
.\.venv\Scripts\python.exe -m risk_engine.policy_experiment --limit-check --out reports/ui/lp_limit_check.json
```

Đạt khi `passed` là `true`: trả lời trong 300 giây, không bị cắt ở 8.192 token, JSON đúng schema và đủ 33 quan hệ. Không đạt thì `reason` ghi lý do.

| Mục | Kết quả |
|---|---|
| `passed` | `true`: đủ 33 quan hệ, JSON đúng schema, không bị cắt |
| Thời gian | 102,1 giây (giới hạn 300) |
| Token ra | 3.317 (giới hạn 8.192) |
| Token vào | 8.721, gồm khoảng 4.120 token chỉ dẫn ẩn của cổng |
| `served_model` | `gpt-6` (tên do cổng tự báo) |
| Mã băm prompt | `ecb7298d96d9…` |

Người dùng chạy lúc 12:06 UTC ngày 13/12/2026, kết quả ở `reports/ui/lp_limit_check.json`. Mới một lần gọi, nên lượt khác vẫn có thể chậm hơn.

## Thiết kế thí nghiệm, đặt trước khi chạy (13/12/2026)

Viết **trước** mọi lời gọi thật bằng `lp-policy-v2`. Điều kiện (c) do người dùng yêu cầu thêm.

| Điều kiện | LLM thấy gì |
|---|---|
| (a) | Tên quan hệ, thống kê của `kg_goc` và `ban_nhap` |
| (b) | Như (a), thêm lời mô tả trung tính viết sẵn trong code |
| (c) | Chỉ tên quan hệ và thống kê của `kg_goc`. Ẩn toàn bộ số liệu `ban_nhap` |

- **Phiên bản code của thí nghiệm:** commit `4db3c73ffc8628a5a4d5f7101207b5e2d336732f`, nhánh `phase-lp`. Dùng cho cả kiểm tra giới hạn và
  thí nghiệm. Commit ghi dòng này chỉ sửa báo cáo, không đổi code.
- **Số lần:** 5 lần mỗi điều kiện, tổng 15 lời gọi. Chạy xen kẽ từng vòng a, b, c, để thay đổi ở nhà cung cấp trong lúc chạy ảnh hưởng đều cả ba.
- **Số đo chính:** recall `nhay_cam` theo nhãn LLM đề xuất, báo trung bình, thấp nhất và cao nhất. Đáp án là chính sách Nhân sự v3.3 đã duyệt, có
  4 quan hệ nhạy cảm, nên mỗi quan hệ ứng với 25 điểm %.
- **Danh mục pháp lý không nêu lương** do người sử dụng lao động trả. `salary_band` là nhạy cảm theo **chính sách riêng của công ty, chặt hơn
  luật**. Ba quan hệ nhạy cảm còn lại (`has_medical_condition`, `has_disability_status`, `receives_treatment`) ứng với điểm về tình trạng sức khỏe.
- **Tách lỗi thành hai loại khi báo kết quả** (`split_errors` trong `risk_engine/policy_experiment.py`, chốt trước khi chạy):
  - **(i) Khác danh mục pháp lý** (`khac_luat`): nhầm giữa thường và nhạy cảm ở quan hệ mà luật và chính sách công ty cùng một nhãn.
  - **(ii) Khác chính sách công ty nhưng đúng theo luật** (`khac_chinh_sach`): `salary_band` bị xếp là thường.
  - Nhầm với nhãn `danh_muc` (`nham_danh_muc`) không thuộc hai loại trên, vì nhãn này nói quan hệ có gắn với người hay không. Báo riêng.
  - Recall vẫn tính trên cả 4 quan hệ. Một lượt chỉ sai `salary_band` có recall 75% và 0 lỗi loại (i).
- **Số đo phụ:** số quan hệ có loại khác đáp án trên 33; recall sau khi đổi nhãn chắc chắn thấp thành nhạy cảm; số quan hệ không có căn cứ.
- **Mục đích của (c):** đo LLM có dựa vào số liệu che hay không. (a) cao hơn (c) là dấu hiệu có dựa. (a) và (c) gần nhau thì chưa thấy dấu hiệu,
  nhưng 5 lần và 4 quan hệ là quá ít để kết luận là không dựa.
- **Lượt lỗi** được giữ lại, không có số đo và không chạy bù. Điều kiện thiếu lượt thì không có recall tổng và báo cáo ghi `pending`.
- Không đổi prompt, đáp án hay số đo sau khi xem kết quả. Báo cáo ghi ba hạn chế của yonsepo.

```powershell
.\.venv\Scripts\python.exe -m risk_engine.policy_experiment --out reports/ui/lp_experiment_v2.json
```

## Kết quả thí nghiệm (13/12/2026)

Người dùng chạy bằng yonsepo, code `4db3c73`. Đủ 15/15 lượt, không lượt nào lỗi. File: `reports/ui/lp_experiment_v2.json`.

| Điều kiện | Recall `nhay_cam`: trung bình (thấp nhất – cao nhất) | Lỗi (i) khác luật | Lỗi (ii) khác chính sách công ty | Nhầm danh mục | Quan hệ bị gắn "Không có căn cứ" |
|---|---:|---:|---:|---:|---:|
| (a) tên, thống kê hai file | 100% (100–100) | 0 | 0 | 0 | 0/33 |
| (b) thêm mô tả trung tính | 100% (100–100) | 0 | 0 | 0 | **33/33** |
| (c) ẩn số liệu `ban_nhap` | 100% (100–100) | 0 | 0 | 0 | 0/33 |

- **(a) và (c) bằng nhau**, nên chưa thấy dấu hiệu LLM dựa vào số liệu che. Nhưng (c) đã đạt mức cao nhất có thể, nên phép so này **không đủ sức
  phát hiện** nếu có dựa.
- **Điểm tuyệt đối không có nghĩa là LLM luôn đúng.** Tên quan hệ của bộ này là tiếng Anh, rõ nghĩa (`salary_band`, `has_medical_condition`).
  Chưa đo với tên khó hiểu, tên viết tắt hay miền khác.
- **`salary_band` không có trong danh mục pháp lý** nhưng cả 15 lượt đều xếp là nhạy cảm, và 9/10 lượt ở (a) và (c) tự ghi chắc chắn thấp. Kết quả này
  đúng theo chính sách công ty; căn cứ LLM ghi chỉ là tên quan hệ.
- **Lỗi thiết kế tìm thấy ở (b):** khi có lời mô tả, LLM ghi chính tên quan hệ vào `can_cu` thay cho `ten_quan_he`. Code coi đó là trích dẫn không có
  thật nên gắn cờ cả 33 dòng, làm cờ này mất tác dụng. Không sửa prompt hay cách tính sau khi đã xem kết quả; muốn sửa thì cần phiên bản prompt mới.
- **Ba hạn chế của yonsepo** vẫn áp dụng: chỉ dẫn ẩn khoảng 4.120 token; không tái lập được; không có cờ yêu cầu không lưu dữ liệu. `served_model` là tên
  do cổng tự báo.

## Kiểm tra cuối (13/12/2026)

- Python, có `GATEWAY_STORAGE_INTEGRATION=1`: 281 bài, 270 đạt, 11 bỏ qua. Chạy sau khi thay nguyên văn Điều 4.
- `python web/build.py --test`: 66 bài đạt, build OK.
- 6 bộ demo Nhân sự giả lập: kết quả trước và sau Fix giống hệt file đối chiếu, so từng byte.
- Đã gọi LLM thật bằng v2: một lần kiểm tra giới hạn và 15 lượt thí nghiệm.

## Bổ sung quan hệ vào miền đã có (13/12/2026)

Trước đây file Nhân sự có thêm một quan hệ mới thì không khớp miền nào. LLM phải soạn lại toàn bộ, và admin chỉ có thể tạo miền mới,
mất điều kiện sai số truy vấn. Nay admin chọn **bổ sung vào miền đã có** hoặc **tạo miền mới**.

### Cách hoạt động

- **Mức trùng** = số quan hệ của file đã có trong miền / số quan hệ của file. Tính cho mọi miền trùng ít nhất một tên, không dùng ngưỡng
  để tự quyết. Không trùng miền nào thì chạy luồng miền mới như trước.
- **Khi nào LLM chạy:**
  - trùng đúng một miền: soạn trước theo hướng bổ sung, admin vẫn đổi được;
  - trùng từ hai miền: trạng thái `cho_chon_mien`, LLM chờ admin chọn.
- **Bổ sung vào miền:**
  - quan hệ trùng lấy nhãn đã duyệt và bị khóa, API từ chối sửa (422). Muốn đổi nhãn cũ thì sửa ở trang Chính sách;
  - LLM chỉ soạn quan hệ còn lại, prompt vẫn có thống kê toàn bộ file;
  - cờ chỉ tính trên quan hệ mới, kiểm tra kiểu node chạy trên toàn bộ;
  - duyệt thì miền tăng một phiên bản. Với Nhân sự, quan hệ mới chỉ vào `nhay_cam/quan_he.csv`; bộ truy vấn, ngưỡng và bản che hết giữ nguyên.
- **Tạo miền mới:** LLM soạn toàn bộ. Quan hệ trùng tên có nhãn tham khảo của miền khác, không tự chép. Đề xuất khác thì có cờ "Khác miền …".
- **Đổi lựa chọn:** bỏ bảng hiện tại cùng các chỗ đã sửa rồi soạn lại, tính vào giới hạn 3 lượt (một lượt đầu, hai lượt chạy lại).

### Hợp đồng API

```json
{
  "status": "cho_duyet",
  "overlaps": [{"mien": "nhan_su", "policy_version": 2, "trung": 14, "tong": 15}],
  "choice": {"kieu": "bo_sung", "mien": "nhan_su", "policy_version": 2, "tu_dong": true},
  "rows": [
    {"quan_he": "age_band", "loai": "thuong", "kieu_dau": "employee", "kieu_duoi": "age_band", "khoa": true, "flags": []},
    {"quan_he": "has_blood_type", "loai": "nhay_cam", "kieu_dau": "employee", "kieu_duoi": "blood_type", "flags": []}
  ]
}
```

- `overlaps`: mức trùng từng miền, nhiều nhất trước.
- `choice`: `null` khi chưa chọn. `tu_dong: true` là Gateway soạn trước, admin chưa chọn. `policy_version` là phiên bản của các dòng khóa.
- `rows[].khoa`: dòng lấy từ miền đã duyệt.
- `rows[].nhan_tham_khao`: `[{mien, loai}]`, chỉ có khi tạo miền mới. Cờ `Khác miền <tên>` tính lại khi admin đổi `loai`.
- `added`: các quan hệ miền nhận thêm khi duyệt.
- `POST …/choice`: 409 khi LLM đang soạn, khi chọn lại đúng lựa chọn hiện tại hoặc yêu cầu đã có quyết định; 422 khi miền không trùng quan hệ nào.
- `POST …/approve` khi bổ sung: 409 nếu `policy_version` khác phiên bản hiện hành của miền; tải lại yêu cầu thì thấy các dòng khóa mới.
- Nhân viên chỉ nhận `status`, không có mức trùng, lựa chọn hay tên miền khác trước khi kiểm định.
- Nhật ký: `policy_request` và `policy_choice` ghi lựa chọn, mức trùng; `policy_approve` ghi thêm `added`. Bổ sung vào Nhân sự có thêm
  một dòng `policy_change` để hiện trong lịch sử của trang Chính sách.

### Chỗ phải tự quyết

- **Hết lượt LLM vẫn đổi được lựa chọn.** Khi đó LLM không chạy, admin tự điền bảng. Nếu chặn thì yêu cầu sẽ kẹt ở lựa chọn sai.
- **LLM đang soạn thì chưa đổi được lựa chọn**, giống các thao tác khác, để không tốn thêm một lượt gọi.
- **Kiểu node người của quan hệ mới tự lấy theo miền** (Nhân sự là `employee`), vì kiểu khác chắc chắn bị chặn khi duyệt.
- **Miền đổi phiên bản trong lúc chờ duyệt:** các dòng khóa theo bản hiện hành, admin phải xem lại trước khi duyệt.
- **Tạo miền mới không nhận tên miền đã có và trùng quan hệ với file**, vì cách đó sẽ đổi nhãn cũ qua đường vòng.
- **Prompt có phiên bản riêng** `lp-policy-v3-bo-sung`: nội dung v2, thêm một đoạn yêu cầu chỉ soạn các quan hệ trong danh sách. Luồng miền mới vẫn
  dùng đúng v2, nên kết quả thí nghiệm không bị ảnh hưởng.
- **Nhân sự dùng chung một số phiên bản cho hai loại dữ liệu.** Sau khi bổ sung, mọi lần kiểm định Nhân sự chưa Fix, kể cả bản che hết,
  phải kiểm định lại. Màn duyệt có ghi điều này.

### Bộ demo `data_demo/nhan_su_them_truong`

```powershell
.\.venv\Scripts\python.exe -m risk_engine.gateway_extra_demo
```

- Lọc từ bộ chỉ che nhạy cảm v3.3 seed 4242, giữ nguyên các lỗi gán nhãn của bản nháp: 10 quan hệ thường, 4 quan hệ nhạy cảm, thêm `has_blood_type`.
  10 quan hệ thường gồm mọi quan hệ mà bộ truy vấn Nhân sự cần, nên sai số truy vấn vẫn đo được.
- `has_blood_type` là dữ liệu giả lập theo seed, mỗi người một giá trị. Tỉ lệ O 43%, B 30%, A 21%, AB 6% là giả định, có ghi trong manifest.
- File sinh lại giống từng byte, manifest ghi SHA-256. Thư mục không commit. `quan_he.csv` là đáp án để đối chiếu, không tải lên.

| | Kết quả | Cờ G | Vi phạm | Đoán đúng | Giữ fact thường | Sai số trung vị |
|---|---|---:|---:|---:|---:|---:|
| Trước Fix | Chưa đạt | 1.245 | 0 | 0/600 | 85,8% | 25,0% (tối đa 20%) |
| Sau Fix | Đạt | 0 | 0 | 0/600 | 100% | 0% |

Không ai bị nối đúng ngay cả trước Fix, khác bộ v3.3 đầy đủ (61/600). Bộ này không có các quan hệ chiều ngược, quan hệ nhóm và vai trò
trưởng. Nó dùng để trình bày luồng bổ sung, không thay bộ demo chính.

**Kịch bản demo**

1. Nhân viên chọn Chỉ che nhạy cảm, tải ba file của bộ này, ghi mô tả rồi bấm **Gửi yêu cầu kiểm định**. Trạng thái là "Đang soạn nháp".
2. Admin mở yêu cầu: "Trùng 14/15 quan hệ với Nhân sự", 14 dòng khóa, chỉ `has_blood_type` cần xem.
3. Tùy chọn: bấm **Tạo miền mới** để cho thấy cột "Nhãn ở miền Nhân sự", rồi đổi lại. Mỗi lần đổi tốn một lượt LLM.
4. Bấm **Duyệt và kiểm định**. Trang Chính sách hiện phiên bản mới và nhãn "Mới ở phiên bản N" cạnh `has_blood_type`.
5. Nhân viên tải lại đúng bộ file: kiểm định ngay, không cần yêu cầu. Bấm Fix thì Đạt.

Chạy `reset-demo` sau buổi demo để chính sách Nhân sự trở về bản đầu.

### Kiểm tra

- `tests/test_gateway_supplement.py`, 8 bài: năm trường hợp (a)–(e) của yêu cầu, nhiều miền trùng, miền đổi phiên bản khi đang chờ, không trùng miền nào,
  nội dung prompt bổ sung.
- Python, có `GATEWAY_STORAGE_INTEGRATION=1`: 294 bài, 283 đạt, 11 bỏ qua.
- `python web/build.py --test`: 70 bài đạt, build OK.
- 6 bộ demo cũ: kết quả trước và sau Fix giống hệt file đối chiếu, so từng byte.
- **Đi thử trên trình duyệt** (Edge headless, máy chủ thử cổng 8099, LLM mock trễ 5 giây, dữ liệu tạm): đi hết kịch bản trên, gồm đổi sang miền mới rồi
  đổi lại. Số khớp bảng trên. Duyệt và kiểm định 1,3 giây, nộp lại 1,1 giây, Fix 0,8 giây. Không có lỗi JavaScript. Trang nhân viên không hiện mức trùng.
  Sau lượt này có sửa thêm một chỗ: ẩn khung "Phải xử lý trước khi duyệt" khi LLM đang soạn.
- Chưa gọi LLM thật cho luồng bổ sung: `pending`.
