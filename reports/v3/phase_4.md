# Mạch v3 — Báo cáo Phase 4

Ngày 03/12/2026. Đã triển khai sửa nhãn, tổng quát hóa, tách khóa thực thể và
lược bỏ anchor hiếm. Cả bốn biện pháp có kiểm thử áp dụng trên đồ thị nhỏ.
Ca chạy từ đầu đến cuối dùng **sửa nhãn gán nhầm**, seed 4242, x = 15%, e = `mid`,
k = 2. Báo cáo HTML của ca đã bỏ ngày 21/12/2026, còn trong lịch sử git (commit `afc36b2`).

| Chỉ số cho 600 subject | Trước | Sau |
| --- | ---: | ---: |
| Vi phạm strict | 535 | 0 |
| Vi phạm informative | 432 | 0 |
| Hồ sơ có dự đoán RA | 190 | 0 |
| Tái định danh xác nhận ρ với RA | 1,17% | 0,00% |
| Thuộc tính lộ qua liên kết RA đúng | 10 | 0 |
| Thuộc tính lộ qua đồng nhất xác nhận | 23 | 0 |
| Fact thường còn đúng giá trị | 100,00% | 100,00% |
| Trung vị sai số trên các ô truy vấn | 25,00% | 0,00% |

Steward duyệt đề xuất hoàn lại **1.687 fact MOVE**. Evaluator tạo snapshot mới
`ec75104e4bd2c501070fbfafd6b1980500fea2fe3644227a1cdbe0db20e53064` và kiểm toán lại
cùng ô. Kết quả được đối chiếu trên PostgreSQL và Neo4j thật. Biểu mẫu trên
trình duyệt đã tải HTML và PDF. PDF có hai trang, được render để kiểm tra chữ
tiếng Việt, ngắt trang, bảng và đánh số trang.

**Cổng phát hành chặn ca này.** Policy yêu cầu tập ẩn danh tối thiểu là 5 và
quan sát được một số hồ sơ có tập rỗng. Các điều kiện informative và utility
đạt ngưỡng. API partner trả 404 và nút phát hành bị khóa.

Chạy lại theo [luồng kiểm toán và phát hành](../../docs/audit_workflow_v3.md).
Để chạy evaluator một lượt và in lại báo cáo hiện tại, dùng các lệnh dưới đây.

```powershell
.\.venv\Scripts\python.exe -m risk_engine workflow
.\.venv\Scripts\python.exe -m risk_engine workflow --pdf
$env:STORAGE_INTEGRATION = '1'
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
Remove-Item Env:STORAGE_INTEGRATION
.\.venv\Scripts\python.exe web/build.py --test
```

Python **80 bài đạt**, một bài bỏ qua do gói ca minh họa FB15k vắng mặt.
Frontend **25/25 đạt**, TypeScript và Vite build thành công. Lần chạy
end-to-end dùng chiến lược A. Ba chiến lược còn lại có kiểm thử đơn vị.
MuseAI và thí nghiệm trực tiếp với LLM chờ Phase 5.
