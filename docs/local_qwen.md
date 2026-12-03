# Chạy thử Qwen3 8B tại máy

Model thử nghiệm chạy riêng bằng llama.cpp tại `http://127.0.0.1:8081`.
Web Audit/Explorer tiếp tục dùng cổng `8080`. Việc chạy thử này chưa tạo kết quả
LLM cho bộ đánh giá đồ thị hoặc thay đổi các cache đang có.

## Chuẩn bị

Chạy từ thư mục gốc project:

```powershell
.\.venv\Scripts\python.exe -m local_llm setup
```

Lệnh tải và kiểm tra SHA-256 của model chính thức
[Qwen3-8B-Q4_K_M.gguf](https://huggingface.co/Qwen/Qwen3-8B-GGUF)
(5.027.783.488 byte), cùng llama.cpp `b12210` cho Windows x64 Vulkan.
Model nằm tại `data/models/qwen3-8b/`; runtime và manifest nằm tại
`tmp/llama-runtime/qwen3/`. Hai thư mục dữ liệu/runtime đã được bỏ qua trong Git.
File `.part` cho phép tiếp tục một lần tải bị gián đoạn.

## Chạy server

```powershell
.\.venv\Scripts\python.exe -m local_llm serve
```

Giữ terminal mở. Nhấn `Ctrl+C` để dừng. Cấu hình ban đầu: một yêu cầu cùng lúc,
context 4.096 token, offload model lên GPU, Flash Attention và tắt thinking.
Có thể chọn cổng khác bằng `--port 8082`, hoặc thử CPU bằng `--cpu`.
Máy demo có hai GPU Vulkan; cấu hình chọn `Vulkan1` (RTX A2000) thay cho đồ họa Intel.
Tham số `--device` cho phép chọn lại nếu thứ tự thiết bị trên máy thay đổi.

Thông tin kết nối:

- Địa chỉ server: `http://127.0.0.1:8081`.
- API tương thích OpenAI: `http://127.0.0.1:8081/v1`.
- Tên model: `qwen3-8b-q4_k_m`.
- Kiểm tra sẵn sàng: `GET /health` và `GET /v1/models`.
- Gửi hội thoại: `POST /v1/chat/completions`.

## Kiểm tra

Mở terminal thứ hai:

```powershell
.\.venv\Scripts\python.exe -m local_llm status
.\.venv\Scripts\python.exe -m local_llm test
```

Lệnh `test` gửi hai câu hỏi thật bằng tiếng Việt và lưu đầu ra, độ trễ, số token,
thông tin thời gian server cùng nguồn model vào `reports/qwen3_local_validation.json`.
Đây là kiểm tra server hoạt động; không phải đánh giá năng lực nhận dạng trên graph.

Nguồn: [model Qwen](https://huggingface.co/Qwen/Qwen3-8B-GGUF),
[llama.cpp release b12210](https://github.com/ggml-org/llama.cpp/releases/tag/b12210),
[tài liệu server](https://github.com/ggml-org/llama.cpp/tree/master/tools/server).
