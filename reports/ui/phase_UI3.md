# Phase UI3 · Bốn bước đầu của Luồng bài báo

**Cổng cạnh đạt.** Trên mẫu UI0b 150 node, 297 cạnh, cả 72 lần cập nhật hoàn tất trong 50 ms, giữ nguyên tọa độ và không tạo thêm layout. Bản web dùng lớp phủ three.js cho đồ thị ca. Cùng một bộ đệm đoạn thẳng có thể vừa giới hạn cạnh theo corpus, vừa tô màu từng quan hệ. Toàn cảnh dùng bộ vẽ cạnh gộp của Reagraph.

## Phép đo trước khi thay web

Đo trong Chrome có cửa sổ thật, tab hiển thị, WebGL dùng Intel Iris Xe qua ANGLE D3D11, canvas 960 × 620 CSS pixel. Spike nằm trong `tmp/ui0_spike/ui3edges/`. Đầu vào là mẫu công khai quanh `high_margin_1`, corpus 05, SHA-256 `9dd1a40fc7767d68291caede20d2d15ada1a53cbe7535c0aebbaa958b8e8ea65`. Cả hai cách dùng cùng tọa độ cố định của UI0b, tắt nhãn và nội suy. Đo props trước, lớp phủ sau; mỗi tổ hợp có sáu lần đổi tập cạnh.

Đồng hồ bắt đầu trước cập nhật và kết thúc tại callback sau khi renderer vẽ scene. Với props, bộ quan sát kiểm tra tập ID đang hoạt động trong hình học cạnh gộp của Reagraph. Với lớp phủ, kiểm tra lần vẽ của `LineSegments` sau khi ghi tọa độ và đổi draw range. Đây là thời gian tới khung vẽ của ứng dụng, bao gồm chờ khung hình. Hash tọa độ tính ngoài khoảng đo, trên dãy `[id,x,y,z]` do layout trả về. Bộ đếm đặt ngay trong `layoutProvider`.

| Cách | Chiều | Số cạnh | Sáu lần cập nhật (ms) | Layout đầu / thêm |
|---|---:|---:|---|---|
| props | 2D | 1 | 28,1 · 13,4 · 16,9 · 14,7 · 16,2 · 13,2 | 1 / 0 |
| props | 2D | 20 | 11,6 · 14,2 · 21,5 · 14,2 · 10,7 · 14,3 | 1 / 0 |
| props | 2D | 100 | 17,5 · 15,5 · 10,8 · 15,4 · 10,9 · 17,0 | 1 / 0 |
| props | 3D | 1 | 26,4 · 17,4 · 13,1 · 22,1 · 14,5 · 11,6 | 1 / 0 |
| props | 3D | 20 | 14,6 · 12,0 · 17,1 · 13,1 · 16,9 · 11,6 | 1 / 0 |
| props | 3D | 100 | 17,1 · 12,3 · 16,8 · 13,6 · 10,7 · 12,2 | 1 / 0 |
| overlay | 2D | 1 | 13,1 · 5,3 · 13,0 · 5,2 · 14,5 · 6,6 | 1 / 0 |
| overlay | 2D | 20 | 15,2 · 10,9 · 16,2 · 11,7 · 16,4 · 12,7 | 1 / 0 |
| overlay | 2D | 100 | 4,4 · 13,2 · 7,5 · 15,7 · 11,3 · 5,9 | 1 / 0 |
| overlay | 3D | 1 | 11,3 · 16,0 · 13,1 · 4,6 · 14,9 · 7,4 | 1 / 0 |
| overlay | 3D | 20 | 14,8 · 6,6 · 15,9 · 7,1 · 15,4 · 12,6 | 1 / 0 |
| overlay | 3D | 100 | 16,1 · 11,1 · 16,4 · 11,6 · 16,5 · 12,5 | 1 / 0 |

| Chiều | SHA-256 trước và sau mỗi lần cập nhật |
|---|---|
| 2D | `1130d9fc6b2acc3af0a50dd0d9aad1d54fceb78af7cd647c2f2f133cf858ec4c` |
| 3D | `be9f66c88646135c51074b847f91466be4b65322b83c390e376f57d56983f6c7` |

## Bản dựng

`/paper` phục vụ React 19, Mantine AppShell và Stepper, Reagraph với layout custom, font Be Vietnam Pro đóng gói cùng web. Bước 1 tải mẫu 1.000 node, 4.014 cạnh; bước 2 lấy vùng công khai corpus 00; bước 3 lấy từng tập cạnh từ `evolution`, hỗ trợ kéo thanh trượt và phát lại. Bước 4 hiển thị mã đích, anchor và ứng viên của trace đã chọn. Mỗi trace gắn với một corpus. Khi đổi corpus ở bước 4, giao diện chọn một ca đã phát hành thuộc corpus đó và cập nhật bộ chọn ca. Bốn route cũ có trang chuyển tiếp sang `/paper`.

Màu, kích thước và trạng thái hiện của mesh node đọc từ store riêng. Khi đổi corpus trong bước 3, mảng node của ca giữ nguyên tham chiếu, bộ đệm cạnh cập nhật trong một lần. Hai bộ tọa độ có sẵn cho mỗi ca. Trong sáu ca có tổng cộng 16 vị trí đầu mút chỉ xuất hiện ở corpus khác và thiếu tọa độ trong bố cục trace chính. Để vẽ đủ cạnh công khai, `web/prepare_positions.py` tính trước các vị trí này trên vòng quanh mã đích, lưu theo SHA-256 của từng trace. Quy ước này chỉ phục vụ trình bày. Khoảng cách đến mã đích không biểu thị điểm số. Build thường dùng luôn tệp tọa độ đã lưu.

## Ảnh chụp giao diện

Chrome, viewport 1920 × 1080 CSS pixel, DPR 1, PNG từ ứng dụng FastAPI phục vụ bản build. Bước 2–4 dùng ca `high_margin_1`; thanh trượt bước 3 đặt ở corpus 15.

| Bước | 2D | 3D |
|---|---|---|
| 1 · Toàn cảnh | ![Toàn cảnh 2D](ui3/step-1-2d.png) | ![Toàn cảnh 3D](ui3/step-1-3d.png) |
| 2 · Hai khóa | ![Hai khóa 2D](ui3/step-2-2d.png) | ![Hai khóa 3D](ui3/step-2-3d.png) |
| 3 · Over-masking | ![Corpus 15 ở 2D](ui3/step-3-2d.png) | ![Corpus 15 ở 3D](ui3/step-3-3d.png) |
| 4 · Vùng ứng viên | ![Vùng ứng viên 2D](ui3/step-4-2d.png) | ![Vùng ứng viên 3D](ui3/step-4-3d.png) |

## Kiểm thử bản cuối

- `python web/build.py --test` đạt 5/5 ca Vitest với Reagraph mock. Test đi qua bốn bước, đổi ca, kéo corpus, chuyển 2D/3D và kiểm tra bốn route cũ. TypeScript và Vite build thành công. Vite báo chunk JavaScript chính vượt 900 KB trước gzip.
- Với `STORAGE_INTEGRATION=1`, toàn bộ 124 test Python kết thúc trong 75,799 giây: 123 đạt, 0 lỗi, 1 bỏ qua vì thiếu gói trình diễn cũ đã duyệt. Driver Neo4j vẫn báo cảnh báo đóng kết nối khi bộ test kết thúc.
- Gọi HTTP trực tiếp cả năm route trên FastAPI trả 200 và đúng byte của `web/dist/index.html`. Đã kiểm tra kích thước cả tám ảnh. Ảnh cuối bước 4 ở 2D được chụp lại trên cùng bản build bằng một phiên Chrome mới sau khi phiên chụp đầu mất kết nối DevTools.
