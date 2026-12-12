# Phase UI6 · Luồng 2 · Ứng dụng doanh nghiệp

Ngày 09/12/2026. Phần này do Claude viết theo yêu cầu của người dùng: dựng lại màn Minh Hòa trên web mới, đặt sau luồng bài báo. Màn mới ở `/company`, dùng API `/api/two-key/*` có sẵn từ Phase M4.

## Thay đổi

| Tệp | Nội dung |
|---|---|
| `web/src/Company.tsx` (mới) | Sáu bước: dữ liệu và mục đích, bản phát hành hai khóa, kiểm toán rủi ro, điều tra một mã, giảm thiểu, kiểm toán lại và phát hành. Chọn vai trò mô phỏng Steward/Auditor; tự hỏi lại trạng thái khi evaluator đang kiểm toán lại hoặc in PDF |
| `web/src/companyModel.ts` (mới) | Kiểu dữ liệu của API hai khóa, nhãn tiếng Việt, bố cục đồ thị cố định cho `Scene` (mã `ANO_` trái, láng giềng giữa, node tên phải), đọc tệp đối chiếu danh tính offline |
| `web/src/Header.tsx` (mới) | Thanh đầu dùng chung, có liên kết giữa luồng 1 và luồng 2 |
| `web/src/App.tsx` | Route `/company`; trang chuyển tiếp có thêm liên kết sang luồng 2 |
| `web/src/model.ts`, `web/src/Scene.tsx` | Thêm cờ `quiet` cho cạnh: vẽ cạnh nhưng không vẽ nhãn quan hệ. Luồng bài báo không dùng cờ này nên không đổi |
| `web/src/styles.css` | Kiểu cho luồng 2 |
| `web/src/company.test.tsx` (mới), `web/src/App.test.tsx` | 5 test cho luồng 2; bỏ `/company` khỏi test trang chuyển tiếp |
| `audit_demo/two_key.py` | `GET /api/two-key/graph` nhận thêm `corpus`, `exposure` để xem trước một bản chiếu khác mà không đổi trạng thái dự án (cần đã duyệt bảng quan hệ). Phản hồi có thêm `corpus`, `exposure` |
| `tests/test_two_key_web.py` | Test cho phần xem trước ở trên |
| `README.md`, `web/README.md`, `docs/audit_workflow_v3.md` | Cập nhật đường dẫn và luồng sáu bước |

Không đổi dữ liệu, cách chấm, bản chiếu public hay worker. Màn hình chỉ hiển thị số tổng hợp đã chấm offline; không tính lại thuật toán bằng JavaScript. Bố cục đồ thị chỉ sắp xếp các node mà API trả về.

## Điểm cần biết khi trình diễn

- Bước 2 mặc định mở mã `ANO_` có nhiều fact thường nằm trên mã nhất theo phép kiểm schema G (seed 4242, corpus 15: `ANO_00058`, 14 cạnh). Nút **Gán nhãn đúng (00)** cho thấy cùng mã đó chỉ còn cạnh nhạy cảm.
- Bước 5 gắn nhãn **Tăng rủi ro** khi số vi phạm hoặc ρ cao nhất của 6 phương pháp cấu trúc tăng so với bản hiện tại: ở ca chính là D (68 → 170 vi phạm) và E (ρ 0,5% → 2,17%).
- Giải pháp chỉ có cho corpus 15 và fix3 (phạm vi M3). Với corpus khác, bước 5 báo chưa có đánh giá.
- Dựng lại bản ở bước 2 xóa kết quả kiểm toán và đề xuất của bản trước, như API hiện có.
- Fact nhạy cảm lộ và ρ cao nhất trên màn hình tính theo 6 phương pháp cấu trúc; hai đối chứng ngẫu nhiên vẫn có trong bảng 9 phương pháp.

## Đã kiểm tra trong môi trường của Claude

Môi trường của Claude không có mạng nên không cài được Mantine, Reagraph và Vitest.

- `tsc --noEmit` với type thật của React 19 và lucide-react, khai báo tạm cho Mantine, Reagraph, three, Vitest: không lỗi ở các tệp mới.
- Gói bằng esbuild với `Scene` thay bằng bản vẽ SVG dùng đúng `model` và `frame`, Mantine giả lập, rồi chạy trong Chromium với một máy chủ giả lập `/api/two-key/*` đọc bản chiếu thật của seed 4242 (`data/public/company_v3_2`). Đi hết sáu bước với Steward; thử thêm Auditor không lưu cấu hình và không duyệt được, cận trên e = high, corpus 00, giải pháp D không qua cổng và nút Phát hành bị khóa, tệp đối chiếu sai mã bị từ chối. Không có lỗi console.
- Chưa chạy: Vitest, `tsc` với type thật của Mantine/Reagraph, bộ test Python, đồ thị WebGL thật.

## Chạy trên máy demo

```powershell
.\.venv\Scripts\python.exe -m unittest tests.test_two_key_web -v
.\.venv\Scripts\python.exe web/build.py --test
.\.venv\Scripts\python.exe -m audit_demo --host 127.0.0.1 --port 8080
.\.venv\Scripts\python.exe -m risk_engine twokey worker --watch
```

Mở `http://127.0.0.1:8080/company`. Máy chủ dùng dự án `minh_hoa_v32` trong PostgreSQL; nếu muốn chạy thử mà không đụng dự án chính, đặt `MACH_TWO_KEY_PROJECT` thành tên khác trước khi bật máy chủ và worker.

## Ảnh từ bản chạy thử (máy chủ giả lập, đồ thị vẽ SVG)

![Bước 3 · Kiểm toán rủi ro](ui6/step-3.png)

![Bước 5 · Giảm thiểu](ui6/step-5.png)

![Bước 6 · Kiểm toán lại và phát hành](ui6/step-6.png)
