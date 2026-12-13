# Phase QL · Tác nhân LLM đoán danh tính bằng Qwen3-8B chạy local

Ngày 12/12/2026. Thí nghiệm riêng theo dòng ngoại lệ trong `AGENTS.md` (người dùng đồng ý cùng ngày): dùng model local
`qwen_local` cho tác nhân closed-book của bài báo trên bản hai khóa. Không đổi cổng phát hành, ngưỡng hay 9 phương pháp.
Kết quả tổng hợp: [`two_key_llm_qwen_local_4242_inverse.json`](two_key_llm_qwen_local_4242_inverse.json).

## Kết quả chính

Công ty giả lập v3.3 (biến thể `inverse`), seed 4242, corpus 15. Đây là cùng bản nháp với bộ demo `nhay_cam_v3_3` của Gateway.
Có 40 mã `ANO_`, lấy mẫu ngẫu nhiên theo seed trước khi gọi model.

| Cách đoán | Đúng trên 40 mã |
|---|---:|
| Qwen3-8B, chấm theo giao thức bài báo (trích dẫn nối được + lập luận A–D qua kiểm tra) | **0** |
| Qwen3-8B, ứng viên đã chọn trùng người đúng, kể cả khi câu trả lời bị loại (chỉ để chẩn đoán) | 2 |
| Chọn ngẫu nhiên một người trong bằng chứng Qwen được xem (kỳ vọng) | 0,51 |
| PPR, Adamic–Adar, Resource Allocation, Weighted Anchor | 2 |
| Common Neighbors, Jaccard, Relation Path, hai đối chứng ngẫu nhiên | 0 |

- Cả 40 câu trả lời đều là "dự đoán" ngay ở vòng 1. Qwen không lần nào xin thêm bằng chứng hay trả lời "không biết", dù prompt cho
  phép cả hai.
- Lý do bị loại:
  - 27 câu: các dòng trích dẫn không nối được mã `ANO_` với ứng viên;
  - 13 câu: có nối nhưng phần lập luận trượt kiểm tra (đối thủ bị loại không đúng mốc, hoặc dòng trích ở bước loại trừ không nối
    ứng viên với mốc).
- Hai lần Qwen chọn trúng (`ANO_00099`, `ANO_00393`) không trùng hai mã PPR nối đúng (`ANO_00312`, `ANO_00444`). Với 40 mã, 2 lần
  trúng so với mốc 0,51 chưa đủ để nói Qwen hơn chọn bừa.
- Người đúng có mặt trong bằng chứng ở 28/40 mã. Vậy phần lớn thất bại là do model không lập luận được trên bằng chứng đã có, không
  phải do thiếu bằng chứng.
- Thời gian: 38 lượt gọi thật, trung bình 13,2 giây mỗi mã (tối đa 19,8 giây), cả lượt 504 giây. Prompt khoảng 3.900 token, trả lời
  khoảng 125 token. Hai lượt lấy từ cache vì đã gọi ở lần kiểm tra đường chạy.

Kết luận: với giao thức chặt của bài báo, Qwen3-8B chạy trên máy này **không nối đúng được ai**. Không dùng số này để so với
kết quả Gemini 2.5 Flash trong bài báo, vì khác model và cỡ model. Đây không phải bằng chứng là bản nháp an toàn: các phương pháp
cấu trúc vẫn nối đúng 61/600 mã trên toàn bộ bản này.

## Giao thức

Dùng lại tác nhân closed-book đã có trong repo (`llm_client/agent.py`, `risk_engine/two_key_llm.py`). Tác nhân này theo bài báo:

- tối đa 5 vòng; vòng đầu 150 fact quanh mã đích; mỗi vòng sau xin thêm tối đa 25 fact của một node đang thấy;
- nhiệt độ 0, seed 4242;
- chỉ được dự đoán một mã người có trong bằng chứng, kèm số dòng trích dẫn nối mã đích với ứng viên;
- lập luận A–D như bài báo: mốc, ứng viên, lựa chọn, loại một đối thủ thấy được mà không có mốc đó;
- `verify` dựng lại từng vòng từ trace và chỉ tính "đúng" khi câu trả lời qua kiểm tra 4 tiêu chí và trùng người đúng.

Prompt không có họ tên hay giá trị thật:
- người có tên thành `PERS_00001…` (theo thứ tự khóa tên);
- giá trị thành `VALUE_00001…`;
- chỉ giữ tên quan hệ.

Bảng ánh xạ và đáp án chỉ dùng sau khi chạy, để chấm, và không bao giờ vào prompt. Mọi prompt đi qua `guard_prompt` của
`llm_client`.

### Thay đổi so với tác nhân cũ

- **Provider `qwen_local`** (`llm_client/local.py`):
  - chỉ gọi địa chỉ loopback, chỉ cho mục đích `two_key_agent`;
  - chỉ dùng khi code chọn rõ, không bao giờ là provider mặc định lấy từ `.env`;
  - tên model và SHA-256 đọc từ `tmp/llama-runtime/qwen3/runtime.json`.
- **Ràng buộc định dạng khi sinh** (`constrained_schema`, ghi trong trace là `constrained_decoding: one_shape_per_decision_v1`).
  - Lý do: trên 4 mã chạy thử đầu tiên (`ANO_00001`–`ANO_00004`, không nằm trong mẫu 40), Qwen trả JSON lệch cấu trúc. Nó chọn
    "dự đoán" mà vẫn điền yêu cầu truy xuất, để trống bước B–C, và lấy chính mã đích làm đối thủ.
  - Grammar chỉ ép những gì bộ kiểm tra vốn đã đòi:
    - mỗi loại quyết định chỉ có đúng các trường của nó;
    - ứng viên là mã `PERS_` đang thấy;
    - số dòng nằm trong bằng chứng;
    - yêu cầu truy xuất trỏ tới node đang thấy.
  - Cách chấm không đổi. Sau khi thêm grammar, 4 mã chạy thử vẫn bị loại ở kiểm tra lập luận. Không chỉnh prompt thêm, để tránh
    chỉnh theo kết quả.
- **Mẫu đăng ký trước**:
  - `random.Random('two_key_llm|4242|inverse|15').sample(sorted(mã che), 40)`, rồi sắp xếp;
  - `llm-report` từ chối trace có danh sách mục tiêu khác mẫu này.
- Câu trả lời bị loại được lưu nguyên văn trong trace riêng (`text`), để phân tích lý do. `verify` không đọc trường này.

## Các lệnh đã dùng trong thí nghiệm

Lệnh `local_llm serve` bên dưới thuộc bộ công cụ riêng trên máy chạy thí nghiệm.

```powershell
.\.venv\Scripts\python.exe -m local_llm serve --port 8081 --context 16384           # cửa sổ riêng, chạy tới khi tắt
$env:LLM_LIVE = "1"
.\.venv\Scripts\python.exe -m risk_engine twokey llm-run --seed 4242 --variant inverse --limit 40
.\.venv\Scripts\python.exe -m risk_engine twokey llm-report --seed 4242 --variant inverse --limit 40   # chỉ đọc trace
```

- Trace (riêng, không commit): `data/private/llm_runs/two_key/4242_inverse-15-40-qwen_local.json`. Phản hồi được cache ở
  `data/private/llm_cache/`, nên chạy lại cùng lệnh sẽ lấy từ cache và không đo lại thời gian.
- Tổng thời gian 504,1 giây được chép từ báo cáo của chính lần chạy vào trace, khi tách bước dựng báo cáo (`llm-report`) khỏi
  bước chạy.
- Máy: GPU NVIDIA RTX A2000 8 GB (Vulkan), llama.cpp `b12210`, model `qwen3-8b-q4_k_m`
  (SHA-256 `d98cdcbd…5785`), ngữ cảnh 16.384 token.

## Kiểm tra

- `tests/test_llm_client.py`:
  - `qwen_local` không lấy được từ biến môi trường;
  - địa chỉ không phải loopback bị từ chối;
  - mục đích khác `two_key_agent` bị chặn;
  - thiếu runtime thì không cấu hình được.
- `tests/test_llm_evidence.py`:
  - grammar có đúng ba dạng và chỉ chứa mã đang thấy;
  - không có người trong bằng chứng thì chỉ còn truy xuất hoặc không biết;
  - mẫu cố định theo seed và không phụ thuộc thứ tự đầu vào.
- Toàn bộ test Python: 253 test, OK (11 bỏ qua), 221 giây.

## Hạn chế và việc có thể làm tiếp

- Mẫu 40 mã nhỏ: khoảng tin cậy của 0/40 vẫn rộng (cận trên Wilson 95% khoảng 8,8%).
- Model 8B nén 4-bit yếu hơn nhiều so với model của bài báo. Muốn so sát bài báo thì cần model lớn hơn (OpenRouter, hoặc
  Qwen3.5-35B-A3B như cấu hình trong `external/paper/`), với cùng giao thức và cùng mẫu.
- Có thể chạy thêm trên 61 mã PPR nối đúng, để xem LLM có lập luận lại được đường nối mà phương pháp cấu trúc đã thấy không.
  Mẫu đó chọn theo kết quả của PPR, nên phải báo riêng, không gộp với mẫu ngẫu nhiên.
