# Giao diện kiểm tra rủi ro và xem bằng chứng

Ứng dụng React, TypeScript, Three.js và Cytoscape.js đọc API FastAPI ở cùng origin. Mọi
dataset/corpus và dự đoán lấy từ cache public; không chấm lại hoặc gọi LLM trong UI.
Trang Công ty Minh Hòa chạy sáu màn hình kiểm toán v3. **Đối chiếu bài báo**
mở phần FB15k-237. [Luồng Minh Hòa](../docs/audit_workflow_v3.md).

Từ thư mục gốc, build bản giao diện:

```powershell
.\.venv\Scripts\python.exe web/build.py --install
.\.venv\Scripts\python.exe -m audit_storage start-local
.\.venv\Scripts\python.exe -m audit_demo --host 127.0.0.1 --port 8080
```

Mở `http://127.0.0.1:8080`. Sau khi đã build, chỉ cần lệnh Python để chạy lại.
Khi `.env.storage` chọn backend database, cần giữ PostgreSQL/Neo4j đang chạy;
`start-local` tái sử dụng các dịch vụ của dự án nếu chúng đã hoạt động.
Script build dùng Node trong PATH; trên máy đã chuẩn bị demo này, có thể dùng
runtime Node 22 đã tải và kiểm tra checksum dưới `tmp/node-runtime/`.

Nếu dùng npm trực tiếp, cài Node.js LTS 22.12 trở lên, rồi chạy trong thư mục `web`:

```powershell
npm ci
npm run build
```

Phát triển: giữ backend ở port 8080 và chạy `npm run dev`. Vite chuyển tiếp
`/api` sang backend; production không phụ thuộc dev server hay CDN.

## Luồng sử dụng

- Kiểm tra rủi ro: chọn dữ liệu, mức lỗi, phương pháp và nhóm đối tượng. Tìm mã,
  lọc trạng thái, thông tin nhạy cảm, số kết nối; sắp xếp và xuất CSV các dòng khớp bộ lọc.
- Chọn một dòng để xem bằng chứng; đổi ứng viên, so sánh phương pháp và quay lại danh sách.
- Bộ lọc **Kết quả dự đoán** có Tất cả / Dự đoán đúng / Dự đoán sai, đối chiếu
  bằng mapping trình diễn cùng release. Hai lựa chọn đúng/sai chỉ xét đối tượng
  có dự đoán, áp dụng trước phân trang và cho cả CSV; các thẻ thống kê vẫn tính
  toàn bộ nhóm. Nếu chưa có mapping hoặc mapping cũ, giao diện báo lỗi cần chuẩn bị lại.
- Trong màn hình bằng chứng, bấm **Hiện danh tính thật** để tải tên gốc từ mapping,
  thay nhãn trên đồ thị và đối chiếu dự đoán đúng/sai. **Ẩn danh tính thật** trả về
  mã ẩn danh. Đổi đối tượng, dữ liệu, mức lỗi, phương pháp hoặc ứng viên sẽ ẩn lại.
  FB15k dùng tên trong mapping nguồn hiện có.
  Nguồn không có tên thì giao diện thông báo thiếu tên, không tự tạo tên thay thế.
  Với database đã có, chạy `python -m audit_storage migrate` để cập nhật audit log.
  Chuẩn bị mapping một lần từ thư mục gốc bằng `python -m audit_demo.reveal`;
  chạy lại khi thay release. Gói này nằm ở vùng private, được dùng khi hiện tên
  hoặc chủ động lọc dự đoán đúng/sai. Kết quả đối chiếu không được cache trình duyệt.
- Đồ thị mặc định mở ở 3D: kéo chuột trái để xoay, cuộn để phóng to, kéo chuột phải
  để di chuyển. Có nút vừa khung, bật/tắt tên quan hệ, chỉ xem kết nối chính và tải PNG.
  Bấm vào nút ứng viên để chọn trực tiếp. Có bảng bằng chứng bằng văn bản.
- Nút 3D/2D đổi cách hiển thị cùng một đồ thị. Nếu không khởi tạo được WebGL,
  giao diện báo trạng thái và tự chuyển về 2D. Tọa độ 3D chỉ để trình bày, không tham gia tính điểm.
- Mở bằng chứng bằng cách chọn một đối tượng trong bảng kết quả. Mục Xem bằng chứng
  trên thanh điều hướng khả dụng sau khi đã chọn đối tượng. Chú thích MOVE chỉ là dữ liệu trình diễn offline.
- Tab LLM chưa có kết quả được ẩn. Giao diện không gọi LLM.
- Hướng dẫn chứa giải thích thuật ngữ, cách đọc số đo và giới hạn của các ca trình diễn.
  Công thức điểm nằm trong mục có thể mở rộng ở phần bằng chứng.

Mọi số đo trên thẻ thống kê tính cho toàn bộ loại subject đang chọn; bộ lọc chỉ
áp dụng cho bảng và CSV. Margin không phải xác suất; ρ được chấm offline.

## Kiểm tra

```powershell
# Từ thư mục web
npm test
npm run build

# Từ thư mục gốc
.\.venv\Scripts\python.exe -m unittest discover -s tests -p test_audit_demo.py -v
```

Kiểm tra React chạy bằng jsdom: App mock canvas Graph; các kiểm tra Graph mock từng
renderer để kiểm tra chọn ứng viên, điều khiển, dọn tài nguyên và fallback. Kiểm tra API dùng graph
nhỏ có đáp án tính tay và dữ liệu chuẩn bị thật. Các kiểm tra này không thay cho
kiểm tra trực quan trong trình duyệt, đặc biệt layout graph và responsive.

Kiểm tra cảnh 3D dùng đối tượng, hình học và phép toán Three.js thật, nhưng mô phỏng
WebGLRenderer. Chúng kiểm tra tọa độ không gian, hướng cạnh, dữ liệu không bị sửa,
thứ tự xuất PNG và việc giải phóng tài nguyên; không xác nhận kết quả vẽ của GPU.

## Font giao diện

Giao diện dùng Be Vietnam Pro, gồm cả subset Vietnamese, latin-ext và latin,
đóng gói tại chỗ qua @fontsource/be-vietnam-pro. Khởi động đợi font sẵn sàng trước
khi vẽ canvas để nhãn graph không đo sai chiều rộng bằng font fallback. Mã node
vẫn dùng monospace. Giấy phép OFL nằm tại public/assets/licenses/BeVietnamPro-OFL.txt.
