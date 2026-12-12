# Phase UI5 · Demo một ca over-masking

Ngày 09/12/2026. Màn trình chiếu mở thẳng vào ca `MASK_F0465947E6986F3F` đã công bố của FB15k-237. Ca có 7 cạnh quanh mã đích ở corpus 00 và 10 cạnh ở corpus 15. Ba cạnh thêm được tô đỏ. Bước 3 giữ 10 quan hệ quanh mã đích và mở rộng đến 4 ứng viên, tổng cộng 19 cạnh có nhãn.

Common Neighbors, Jaccard, Resource Allocation và Relation Path cho phép quan sát lần lượt ảnh hưởng của số láng giềng chung, bước chuẩn hóa, trọng số theo bậc và điều kiện cùng quan hệ, cùng chiều. Bốn ứng viên trong hình gồm ba mã đứng đầu theo các cách chấm khác nhau và ứng viên thứ hai theo Resource Allocation. Bản vẽ mặc định là 2D để đọc nhãn trên máy chiếu, có thể chuyển 3D ngay trong cùng bước.

Khi bấm Phát, FastAPI xác minh SHA-256 của corpus 15 và chạy lại bộ chấm Python trên toàn bộ đồ thị công khai. Trình duyệt dùng các đóng góp trả về để tô cạnh và cập nhật điểm của bốn ứng viên trên hình. Dự đoán và chênh lệch điểm cuối lấy từ kết quả tính trên toàn corpus.

## Kiểm tra

- Vitest 12/12, TypeScript và Vite build đều đạt.
- Bộ test Python chạy 126 ca. 115 đạt và 11 bỏ qua theo điều kiện tích hợp. Cả bốn thuật toán trả cùng dự đoán, số ứng viên dương, số đồng hạng đầu và chênh lệch điểm với kết quả công bố.
- Chrome headless ở 1440 × 900 đi qua ba bước, chạy Common Neighbors đến kết quả cuối và chuyển 3D. Trong góc nhìn mặc định, kiểm tra hình chữ nhật của các nhãn không ghi nhận chồng lấn. Chưa đo FPS trên máy chiếu vật lý.

## Ảnh trình chiếu

![Bước 1, corpus 00 với bảy cạnh](ui5/step-1.png)

![Bước 2, corpus 15 với ba cạnh thêm màu đỏ](ui5/step-2.png)

![Bước 3, Common Neighbors đang cộng điểm](ui5/step-3.png)
