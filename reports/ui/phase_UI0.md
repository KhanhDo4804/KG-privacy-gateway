# UI0 · Kiểm tra Reagraph cho màn Luồng bài báo

## Mốc giao diện trước khi làm lại

Commit `4324e0dceef40133c149173d49e3956fdd1e637d` trên `main` chứa các thay đổi đã duyệt từ Phase 1 đến M4. Trước khi stage, đã kiểm 179 tệp có nội dung và 40 đường dẫn bị xóa. Tệp lớn nhất là `reports/v3/two_key_public_upper_11.json` (1.939.439 byte). `.env.example` để trống giá trị khóa. Các chuỗi xác thực trong fixture là giá trị mô phỏng. Đã kiểm tra cả nội dung trích từ 8 PDF. Không phát hiện bí mật vận hành, tệp `.env` thật hay đường dẫn thuộc `data/` trong tập stage.

| Kiểm tra trên commit mốc | Kết quả |
| --- | --- |
| Python, `python -m unittest discover -s tests -v`, `STORAGE_INTEGRATION=1` | 114 ca qua, 1 ca thiếu fixture trình diễn offline, tổng 115 ca trong 53,322 giây. Driver Neo4j phát cảnh báo đóng kết nối khi thoát |
| Frontend, `python web/build.py --test`, Node 22.23.4 | 26 ca qua, 2 ca HTTP tùy chọn bỏ qua. TypeScript và Vite build thành công |

Tag `web-v1-before-rebuild` và nhánh `main` cùng trỏ tới commit trên. Spike chạy trên nhánh `ui-rebuild`, trong `tmp/ui0_spike/`. Đối chiếu `git diff web-v1-before-rebuild -- web` cho kết quả rỗng.

## Kết quả quyết định UI0

**Dừng khi thử đổi màu.** Với Reagraph 4.32.0, cập nhật riêng `fill` của một node bằng props React làm Reagraph tạo thêm một force layout và thực hiện 200 vòng `sim.tick()`. Tọa độ cuối của cả 32 node có cùng SHA-256 trước và sau. Quan sát vị trí trên màn hình sẽ bỏ sót lần tính lại này.

### Môi trường và dữ liệu đo

| Thành phần | Phiên bản hoặc cấu hình |
| --- | --- |
| React và React DOM | 19.3.1 |
| Reagraph | 4.32.0 |
| Mantine Core và Hooks | 9.9.0 |
| three.js, React Three Fiber, Drei | 0.184.0, 9.8.2, 10.7.9 |
| Node.js và Vite | 22.23.4 và 7.3.7, bản build production |
| Máy | Lenovo 21DC002NUS, Intel Core i7-12700H, 31,71 GiB RAM vật lý, Windows 11 Pro build 26300 |
| Chrome | 158.0.8127.108, headless mới, hồ sơ tạm riêng, cửa sổ 1280 × 900, khung đồ thị 960 × 620 CSS pixel |
| GPU của Chrome | ANGLE dùng Intel Iris Xe qua Direct3D 11, driver 32.0.101.7085. Máy còn có NVIDIA RTX A2000 8 GB Laptop, driver 32.0.15.9647 |
| `chrome://gpu` | WebGL, rasterization và compositing đều báo *Hardware accelerated*. OpenGL bật, Skia Graphite tắt |

Mẫu kiểm tra chức năng dùng 32 node và 45 cạnh công khai từ `data/demo/corpora/15/triples.tsv`. Chọn mã của ca đầu trong `data/demo/cases.json`, lấy tối đa 8 láng giềng ở bước đầu theo thứ tự mã, bổ sung láng giềng bước hai rồi lấy các cạnh giữa các node đã chọn. SHA-256 của corpus TSV là `aeca4898bcaf4d7149b6acd17939c6afb6bdbfd53762ecba86c8428ec4d0f6db`. SHA-256 của mẫu là `e7f763ef3da41779f8345cdcf11bde4336d274df69621e7a72752e2d9b0e6cca`.

### Kiểm tra tính năng trong Chrome

| Tính năng | Cách kiểm tra | Kết quả |
| --- | --- | --- |
| React 19 + Mantine + Reagraph | Build production, mở qua HTTP cục bộ, dùng nút Mantine để đổi props của `GraphCanvas` và chờ render | Chạy được, không ghi nhận exception hoặc console error trong lượt đo |
| Chuyển 2D ↔ 3D | Đổi `layoutType` và chế độ camera rồi chuyển về 2D trên cùng mẫu | Đạt. Số giá trị tọa độ z phân biệt lần lượt là 1 → 32 → 1. Khi về 2D, hash tọa độ khớp lần đầu |
| Hover và `onNodeClick` | Chiếu tọa độ node ra màn hình, gửi sự kiện di chuột, nhấn và nhả chuột thật qua Chrome DevTools Protocol | Cả hai callback cùng báo đúng ID node đích |
| Đối tượng three.js | Thêm một mesh có tên làm con của `GraphCanvas`, truy vấn `scene.getObjectByName(...).isMesh` | Có, tìm thấy mesh trong scene |
| Đổi riêng `fill` qua `nodes` | Giữ nguyên cạnh, thứ tự ID, kích thước và chế độ 2D. Chỉ tạo object mới cho node đích, cập nhật màu từ `#57afda` sang `#ed3861` | Màu đã đổi, số lần tạo force layout tăng 3 → 4. Trượt điều kiện UI0 |
| Đổi riêng `size` | Có nút riêng trong spike | Chưa đo độc lập do đã chạm điều kiện dừng ở `fill` |

Bản build thử gắn bộ đếm vào hàm `forceDirected`, vòng `sim.tick()` và chỗ trả ra tọa độ. Lượt đối chứng dùng nút Mantine để render lại component với cùng tham chiếu `nodes` và `edges`. Số lần tạo layout vẫn là 3 và số lần hoàn tất cập nhật vẫn là 5. Sau khi chỉ đổi màu, hai bộ đếm lần lượt lên 4 và 6. Từ lúc tạo force layout đến lúc kết thúc các vòng mô phỏng mất **25,8 ms** ở lần dựng đầu và **24,9 ms** sau khi đổi màu. Đây là một lượt trên mẫu nhỏ. Trong mã phát hành của Reagraph, effect phụ thuộc `visibleNodes` và `visibleEdges`, dựng lại graph rồi gọi `updateLayout()`. [Mã đo](../../tmp/ui0_spike/vite.config.mjs) · [Quan sát trong Chrome](../../tmp/ui0_spike/observed.json) · [Kết quả chrome://gpu](../../tmp/ui0_spike/chrome-gpu.txt).

### Hiệu năng toàn cảnh và đề xuất chỉnh đặc tả

| Số node | FPS khi xoay 3D | Thời gian layout ban đầu |
| ---: | --- | --- |
| 1.000 | Chưa đo | Chưa đo |
| 2.500 | Chưa đo | Chưa đo |
| 5.000 | Chưa đo | Chưa đo |

Phép thử màu kích hoạt điều kiện dừng trước loạt benchmark toàn cảnh. **Chưa chốt số node cho bước 1.** Nếu được duyệt tiếp tục, đề xuất bắt đầu ở 1.000 node, sau đó đo 2.500 và 5.000 trên cùng máy. Chọn mức lớn nhất đo được đồng thời đạt ≥ 30 FPS khi xoay và ≤ 5 giây cho layout ban đầu.

Mục 5 mô tả truyền `fill/size` qua props đồng thời yêu cầu không chạy lại layout. Cách truyền mảng `nodes` mới đã trượt trên phiên bản thử. Đề xuất cho phép thử giữ nguyên dữ liệu đồ thị và dùng mesh tùy biến để cập nhật màu hoặc tỉ lệ hiển thị. Cách này cần một phép đo riêng cho cả màu và kích thước, với bộ đếm layout và ngưỡng 50 ms cho mỗi bước animation. UI0 dừng chờ xác nhận.

### Tái lập phép thử chức năng

Trong `tmp/ui0_spike/`, dùng Node 22.23.4, chạy `npm ci`, `node node_modules/vite/bin/vite.js build --configLoader native`, rồi `node probe.mjs`. Script mở Chrome với hồ sơ riêng và tự dừng ở thuộc tính đầu tiên tạo thêm force layout. SHA-256 của lockfile là `57fbf2e6b18629e7040b8ec87e8ac3ad904d25e0bf12753d15fefe250a0aba88`. [Ứng dụng thử](../../tmp/ui0_spike/app.jsx) · [Kịch bản kiểm tra](../../tmp/ui0_spike/probe.mjs).
