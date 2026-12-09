# Gateway · Luồng bài báo

Màn `/paper` trình bày sáu bước của luồng FB15k-237: toàn cảnh dữ liệu, bản phát hành hai khóa, over-masking, góc nhìn kẻ tấn công, chạy thuật toán và kết quả. React 19, Mantine và Reagraph dùng bộ dữ liệu cố định từ ba API `/api/paper-flow/`. Bước 6 lấy ρ toàn corpus từ `/api/audit` và chỉ hiện đáp án qua `POST /api/explorer/reveal` trên máy trình diễn. Các đường dẫn cũ dẫn sang màn này.

Từ thư mục gốc, chạy các lệnh sau để cài đúng lockfile, kiểm thử, build và phục vụ web cục bộ.

```powershell
.\.venv\Scripts\python.exe web/build.py --install --test
.\.venv\Scripts\python.exe -m audit_demo --host 127.0.0.1 --port 8080
```

Mở `http://127.0.0.1:8080/paper`. Nút "Hiện đáp án" cần gói trình diễn offline (`python -m audit_demo.reveal`). Cách sinh dữ liệu và yêu cầu dịch vụ lưu trữ xem tại [báo cáo UI1](../reports/ui/phase_UI1.md) và [README của dự án](../README.md).
