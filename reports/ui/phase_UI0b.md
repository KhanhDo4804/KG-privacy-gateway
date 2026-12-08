# UI0b · Bố cục cố định và hiệu năng toàn cảnh

**Chọn cách B cho animation trên ca và 1.000 node cho bước toàn cảnh trên máy demo.** Với cách A, cả 64 bước giữ đúng tọa độ, nhưng hai bước trên vùng 150 node vượt 50 ms. Cách B đạt cả hai điều kiện ở 64/64 bước, với thời gian lớn nhất 15,3 ms. Điểm giới hạn của toàn cảnh là tốc độ xoay khi số cạnh hiển thị tăng.

Báo cáo UI0 đã duyệt nằm trong commit `5188b97` của nhánh `ui-rebuild`. Mốc trình diễn trên `main` là `4324e0d`, tag `web-v1-before-rebuild`. Các phép thử UI0b dùng ứng dụng tạm trong `tmp/ui0_spike/ui0b/`. [Báo cáo UI0](phase_UI0.md).

## Mẫu và phương pháp đo

- Mẫu 32 node, 45 cạnh dùng lại đúng danh sách node và cạnh của UI0 từ corpus công khai `15`. Mẫu 150 node, 297 cạnh lấy quanh `high_margin_1` trong corpus công khai `05`, gồm mã đích, 7 láng giềng ở khoảng cách một và 142 láng giềng ở khoảng cách hai. Khi chọn trong cùng một lớp, xáo thứ tự từ danh sách đã sắp bằng seed 4242.
- Ba mẫu toàn cảnh lồng nhau lấy từ corpus công khai `15`. Với ba ca trong `data/demo/cases.json`, chọn tối đa 24 láng giềng bước một và 48 láng giềng bước hai mỗi ca, thêm 16 thực thể có bậc cao rồi bổ sung node theo seed 4242. Giữ mọi cạnh công khai có cả hai đầu trong mẫu. Bậc để chọn thực thể tính theo số láng giềng phân biệt.
- Mỗi đồ thị có hai bộ tọa độ tính offline một lần bằng `d3-force-3d` 3.0.8. Chạy 45 vòng với lực đẩy, lực liên kết và phép đưa trọng tâm về gốc dùng cùng tham số cho mọi kích thước. Tệp tọa độ lưu theo SHA-256 của JSON đầu vào. Cách A và B dùng cùng `layoutType="custom"` và hàm `getNodePosition` tra tọa độ đã lưu.
- Mỗi ô chức năng có tám lần cập nhật riêng từng thuộc tính, bật/tắt luân phiên trên node đích. Giữ cố định hai node ở cực trị kích thước để thang chuẩn hóa của Reagraph không đổi khi node đích đổi cỡ. Bộ đo bắt đầu ngay trước cập nhật và kết thúc ở `scene.onAfterRender` đầu tiên mà material hoặc bán kính của mesh đã đạt giá trị yêu cầu. Thời gian gồm cả chờ khung hình. Đã đối chiếu cả bốn hash 2D/3D của A và B với tệp tọa độ offline. Hash lấy từ danh sách `[id,x,y,z]` thực tế do Reagraph trả về, ngay trước và sau mỗi bước, tính ngoài khoảng đo. Bộ đếm đặt ở đầu `layoutProvider`.
- Phép thử A và đối chứng force-directed đã chạy trước khi chọn B. A cập nhật mảng `nodes` bất biến theo quy ước React. B giữ nguyên mảng, lưu thuộc tính hiển thị theo ID trong store riêng và thông báo cho mesh của node đó đọc màu, bán kính mới. Phép đo bước chạy trên Iris Xe ở cả 2D và 3D. Lượt đối chứng 3D đầu tiên bị timeout, bảng dùng lượt chạy lại đủ 16 cập nhật.

Máy Lenovo 21DC002NUS, Core i7-12700H, RAM 31,71 GiB, Windows 11 Pro build 26300. Chrome 158.0.8127.108 mở cửa sổ thật, profile riêng. Canvas 960 × 620 CSS pixel, drawing buffer 1.200 × 775, DPR 1,25. React/React DOM 19.3.1, Reagraph 4.32.0, three.js 0.184.0, React Three Fiber 9.8.2, Vite 7.3.7 production, Node 22.23.4. Nhãn và nội suy animation của Reagraph tắt trong phép đo.

## Thời gian đổi màu và kích thước

Mỗi cặp số là **trung vị / lớn nhất**, đơn vị ms. Cột layout ghi số lần tạo lúc mở đồ thị, rồi số lần tạo thêm cho mỗi bước đổi màu hoặc kích thước.

| Cách | Node | Chế độ | Layout đầu + thêm/bước | Đổi màu | Đổi kích thước | Bước > 50 ms / 16 |
| --- | --- | --- | --- | --- | --- | --- |
| A | 32 | 2D | 1 + 1 | 12,2 / 17,8 | 14,2 / 15,7 | 0 |
| A | 32 | 3D | 1 + 1 | 13,6 / 15,7 | 14,4 / 17,4 | 0 |
| A | 150 | 2D | 1 + 1 | 43,9 / 53,1 | 37,8 / 42,2 | 1 |
| A | 150 | 3D | 1 + 1 | 41,7 / 48,7 | 42,4 / 53,7 | 1 |
| force | 150 | 2D | 1 + 1 | 164,2 / 188,7 | 156,0 / 180,5 | 16 |
| force | 150 | 3D | 1 + 1 | 196,8 / 212,2 | 191,7 / 210,0 | 16 |
| B | 32 | 2D | 1 + 0 | 14,9 / 15,3 | 14,8 / 15,1 | 0 |
| B | 32 | 3D | 1 + 0 | 14,4 / 14,5 | 14,5 / 14,7 | 0 |
| B | 150 | 2D | 1 + 0 | 14,3 / 14,9 | 14,5 / 15,0 | 0 |
| B | 150 | 3D | 1 + 0 | 14,7 / 15,2 | 14,2 / 14,7 | 0 |

A mất 53,1 ms ở một lượt đổi màu 2D và 53,7 ms ở một lượt đổi kích thước 3D. Mỗi lần tạo custom layout chỉ tra lại tọa độ, nhưng Reagraph vẫn dựng lại graph và cập nhật scene. Ở cách B, chỉ mesh đích cập nhật. Với force-directed, cả tám lần đổi kích thước ở mỗi chế độ đều thay đổi tọa độ.

## Toàn cảnh trong cửa sổ Chrome

Mỗi kích thước dùng cùng JSON và tọa độ trên cả hai GPU. Toàn cảnh dùng renderer mặc định của Reagraph với bố cục cố định. Đồng hồ hiển thị bắt đầu ngay trước khi mount React, sau khi nạp JSON, và dừng ở khung đầu có mesh đích. Sau khi ổn định, camera quay khoảng 0,55 radian/giây. Sau lượt làm nóng 0,75 giây, đo ba lượt ít nhất 4 giây. FPS tính từ số khung three.js hoàn tất render chia cho thời gian thực trong từng lượt. Kiểm tra vị trí camera thay đổi và tab hiển thị; đây là FPS render của ứng dụng. Các khoảng thời gian tính tọa độ ở bảng dưới đo trên CPU, tách khỏi cả thời gian hiển thị lẫn FPS.

| Node | Cạnh | CPU 2D (s) | CPU 3D (s) | SHA-256 đồ thị đầu vào |
| --- | --- | --- | --- | --- |
| 1000 | 4.014 | 0,216 | 0,560 | `d3783ee88a2ac50178dae1bd8c13f15bedd1ee356d797be9ba73075a0c2142b0` |
| 2500 | 12.916 | 0,668 | 1,814 | `a1d4868bd002895bb687f54edc4fb4c4f65f40b3a01c03830b27fba811b09a7e` |
| 5000 | 37.792 | 1,951 | 5,173 | `0d026812277106dba097f0d14d003b0f7e80d8f823512b98fc63065ae92fffee` |

| GPU đã xác nhận | Node | Mount đến khung đầu (s) | FPS lượt 1 | FPS lượt 2 | FPS lượt 3 | Trung vị FPS |
| --- | --- | --- | --- | --- | --- | --- |
| [Iris Xe](../../tmp/ui0_spike/ui0b/intel-overview-1000-gpu.txt) | 1000 | 1,407 | 32,25 | 34,36 | 39,47 | 34,36 |
| [Iris Xe](../../tmp/ui0_spike/ui0b/intel-overview-2500-gpu.txt) | 2500 | 4,545 | 12,20 | 11,84 | 12,17 | 12,17 |
| [Iris Xe](../../tmp/ui0_spike/ui0b/intel-overview-5000-gpu.txt) | 5000 | 15,421 | 5,16 | 4,73 | 4,99 | 4,99 |
| [RTX A2000](../../tmp/ui0_spike/ui0b/nvidia-overview-1000-gpu.txt) | 1000 | 1,849 | 37,31 | 32,62 | 34,32 | 34,32 |
| [RTX A2000](../../tmp/ui0_spike/ui0b/nvidia-overview-2500-gpu.txt) | 2500 | 4,599 | 11,59 | 9,75 | 10,71 | 10,71 |
| [RTX A2000](../../tmp/ui0_spike/ui0b/nvidia-overview-5000-gpu.txt) | 5000 | 16,769 | 4,81 | 4,82 | 4,82 | 4,82 |

Trong từng lượt, đối chiếu `chrome://gpu` và renderer của chính context WebGL. Các lượt Iris Xe dùng ANGLE Direct3D 11, driver 32.0.101.7085. Các lượt RTX A2000 8 GB Laptop dùng ANGLE Direct3D 11, driver 32.0.15.9647. Cả sáu lần mở profile đo chính thức đều báo WebGL tăng tốc phần cứng. Với NVIDIA, spike tạm đặt tùy chọn đồ họa **High performance** của Windows cho đúng đường dẫn Chrome qua `UserGpuPreferences` rồi khôi phục giá trị ban đầu. Đã loại các lượt NVIDIA bị ẩn tab ở 2.500 và 5.000 node, trong đó 2.500 node cần mở lại cửa sổ độc lập. Bảng dùng các lượt chạy lại trong cửa sổ hiển thị.

**Lựa chọn cho demo.** Dùng 1.000 node, 4.014 cạnh cho toàn cảnh và nạp tọa độ từ cache. Đây là mức lớn nhất trong ba mức vượt 30 FPS ở cả ba lượt trên từng GPU. Dùng B cho bước phát lại thuật toán với tọa độ cố định. Các số đo bước là kết quả đổi một node mỗi lần. Một bước trace tác động đồng thời nhiều node hoặc cạnh cần được đo riêng khi có trace thật.

## Phụ lục số đo từng lần và hash tọa độ

Đơn vị ms, theo thứ tự bật/tắt. Mỗi dòng gồm tám lần đổi màu và tám lần đổi kích thước.

| Cách | Node | Chế độ | Đổi màu · 8 lần | Đổi kích thước · 8 lần |
| --- | --- | --- | --- | --- |
| A | 32 | 2D | 14,7 · 12,6 · 11,8 · 10,1 · 17,8 · 11,8 · 11,1 · 13,9 | 14,5 · 14,2 · 14,3 · 13,9 · 14,7 · 13,8 · 15,7 · 13,7 |
| A | 32 | 3D | 13,6 · 10,8 · 11,0 · 13,1 · 15,7 · 13,5 · 14,7 · 14,9 | 15,4 · 13,1 · 14,6 · 14,3 · 14,1 · 12,5 · 14,4 · 17,4 |
| A | 150 | 2D | 46,7 · 46,4 · 41,5 · 43,0 · 40,1 · 43,2 · 44,5 · 53,1 | 37,5 · 41,5 · 42,2 · 38,1 · 37,0 · 36,0 · 35,5 · 40,2 |
| A | 150 | 3D | 48,7 · 44,8 · 44,2 · 40,6 · 38,5 · 41,1 · 42,3 · 41,2 | 53,7 · 40,7 · 44,3 · 41,7 · 39,3 · 43,0 · 43,5 · 40,9 |
| force | 150 | 2D | 188,7 · 161,9 · 148,8 · 166,5 · 179,3 · 161,9 · 175,5 · 158,3 | 180,5 · 167,2 · 153,0 · 145,7 · 149,3 · 147,3 · 159,0 · 159,3 |
| force | 150 | 3D | 212,2 · 202,4 · 200,1 · 182,9 · 189,3 · 180,7 · 204,0 · 193,5 | 210,0 · 183,0 · 191,4 · 194,5 · 197,5 · 192,0 · 185,3 · 186,1 |
| B | 32 | 2D | 8,1 · 14,9 · 15,1 · 15,0 · 14,6 · 15,3 · 14,9 · 14,5 | 14,9 · 14,6 · 14,9 · 14,8 · 14,4 · 15,1 · 14,6 · 14,8 |
| B | 32 | 3D | 13,7 · 14,4 · 14,5 · 13,2 · 14,3 · 14,5 · 13,1 · 14,4 | 14,2 · 14,6 · 14,7 · 14,6 · 14,5 · 13,5 · 14,0 · 14,6 |
| B | 150 | 2D | 6,6 · 13,7 · 13,9 · 14,2 · 14,8 · 14,6 · 14,4 · 14,9 | 12,5 · 14,3 · 14,6 · 14,3 · 14,4 · 14,8 · 15,0 · 14,8 |
| B | 150 | 3D | 9,9 · 14,9 · 14,2 · 14,8 · 14,6 · 15,2 · 14,0 · 14,8 | 14,4 · 14,7 · 14,0 · 14,2 · 14,2 · 14,1 · 14,3 · 11,9 |

Với A và B, hash trước và sau của mọi bước bằng đúng giá trị tương ứng dưới đây. Với force-directed, đổi màu giữ hash gốc, tăng kích thước chuyển sang hash thứ hai, trả kích thước cũ khôi phục hash gốc.

| Cách | Node | Chế độ | SHA-256 trước / sau khi trả về kích thước cũ | SHA-256 sau khi tăng kích thước |
| --- | --- | --- | --- | --- |
| A, B | 32 | 2D | `b94ff438ca909750953f1f8bba8bbf83d57d012d545eebd90e8ed4ba60c05d3a` | Bằng cột trước |
| A, B | 32 | 3D | `625627da0f6ca84e218dfc4be0412d23a0cb45cbe41cd132d24d9dd37aa97f2c` | Bằng cột trước |
| A, B | 150 | 2D | `1130d9fc6b2acc3af0a50dd0d9aad1d54fceb78af7cd647c2f2f133cf858ec4c` | Bằng cột trước |
| A, B | 150 | 3D | `be9f66c88646135c51074b847f91466be4b65322b83c390e376f57d56983f6c7` | Bằng cột trước |
| force | 150 | 2D | `a46a7d572d4d227818fb7519df41ba5144b4447659f0d66c903de62815092c90` | `a800d628a3db853fd4e00e98e51d2ac45c06c5a340e6304be14fd4f35294a8fa` |
| force | 150 | 3D | `fb58aad8fd8326e700c7e3a169730c9229104986aedb257706bcdde3e0eb66dc` | `9bebcd53b606132d59e40d60703505e5dfa855a24d0a527ed80cf861f2f22349` |

Mã đo và tệp số liệu thô nằm trong thư mục spike trên máy demo. [Tạo mẫu](../../tmp/ui0_spike/ui0b/samples.py) · [Tính tọa độ](../../tmp/ui0_spike/ui0b/coords.mjs) · [Renderer và đồng hồ đo](../../tmp/ui0_spike/ui0b/app.jsx) · [Kịch bản Chrome](../../tmp/ui0_spike/ui0b/bench.mjs).

UI0b dừng chờ xác nhận.
