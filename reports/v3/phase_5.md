# Mạch v3 — Báo cáo Phase 5

**Phân loại sau Phase R** — Các số liệu Qwen dưới đây là thử nghiệm tích hợp, không dùng cho báo cáo đánh giá v3.1.

Ngày 03/12/2026. Nghiệm thu bản chạy cục bộ với provider `qwen_local`, model
`qwen3-8b-q4_k_m`, runtime llama.cpp `b12210`. MuseAI ở trạng thái `pending`
trong khi chờ thông tin kết nối. Model Qwen dùng SHA-256
`d98cdcbd03e17ce47681435b5150e34c1417f50b5c0019dd560e4882c5745785`.

## Kết quả chạy thật

- Gọi API gợi ý qua evaluator và PostgreSQL thật. Qwen gợi ý `salary_band`
  là nhạy cảm. Lượt đầu mất khoảng 1,85 giây và dùng 160 token. Lượt lặp lại
  đọc từ cache. Thao tác duyệt policy tiếp tục thuộc Steward.
- Gọi API giải thích một cặp trong ô công ty giả lập seed 4242, x = 15%, e = `mid`,
  k = 2. Qwen chọn 8 dòng trích dẫn. Validator xác nhận các dòng có thật và
  tạo đường nối. Lượt gọi mất khoảng 2,10 giây và dùng 566 token.
- Chạy ca minh họa đầu tiên FB15k-237 corpus 05 rồi ba mã che đầu tiên theo
  thứ tự mã ở công ty giả lập seed 4242, x = 15%, e = `mid`. Đã phát lại bằng chứng
  và chấm từ trace ở cả hai bộ. Hai dry run có 0 lượt gửi đến model.

| Thí nghiệm Qwen | Số ca | Dự đoán hợp lệ | Xác nhận đúng | Từ chối trả lời | Phản hồi bị validator loại |
| --- | ---: | ---: | ---: | ---: | ---: |
| FB15k-237 · corpus 05 | 1 | 0 | 0 | 0 | 1 |
| Công ty giả lập · seed 4242 | 3 | 0 | 0 | 1 | 2 |

Số liệu mô tả tập mẫu chạy kiểm tra Phase 5. Mỗi ca hoàn thành có một lượt
trả lời trong ngân sách tối đa 5 vòng. Lần thử transport đầu của FB15k bị
loại do phản hồi không hợp lệ. Kết quả trong bảng là lần chạy hoàn thành sau
khi siết schema và cấp đủ token cho JSON. Cách lấy mẫu giữ nguyên. Kết quả
Qwen được báo riêng với kết quả Gemini 2.5 Flash trong bài báo vì khác model
và bộ truy xuất. Cả 25 tệp corpus FB15k khớp từng byte với bản sao Phase 0.

## Thiết kế và xác minh

- Evaluator nối Qwen qua `llm_client/` và chỉ gọi HTTP loopback khi có
  `LLM_LIVE=1`. Cache và nhật ký `llm_call` nằm trong SQLite offline. Nhật ký
  ghi hash prompt, token, độ trễ, trạng thái và metadata model. Bộ kiểm thử
  xác minh retry, ngân sách lượt gọi, cache, địa chỉ loopback và chặn dấu
  hiệu dữ liệu riêng trước khi gửi.
- API nhận yêu cầu theo mã đã có trong đồ thị công khai. Worker ghi kết quả
  theo cấu trúc đã kiểm tra. Phần giải thích hiển thị câu tiếng Việt từ các
  dẫn chứng model chọn. Kiểm thử chặn dòng không tồn tại, dẫn chứng rời rạc
  và đầu ra thêm trường khẳng định danh tính.
- Python **86 bài đạt**, 1 bài bỏ qua vì gói ca minh họa FB15k riêng chưa có.
  Frontend **26/26 đạt**, TypeScript và Vite build thành công.

Lệnh khởi động model, chạy lại thí nghiệm và kiểm chứng trace nằm trong
[hướng dẫn Phase 5](../../docs/llm_v3.md).
