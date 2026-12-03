# Audit và Explorer

Hai màn hình phục vụ một luồng: người kiểm định chọn tập dữ liệu và phương pháp,
tìm subject cần xem, rồi mở graph để giải thích bằng chứng và giới hạn của dự đoán.
Ứng dụng đọc kết quả đã tính sẵn; thao tác trên giao diện không chạy lại pipeline.

## Audit

Phạm vi kiểm định được xác định bởi dataset, corpus, loại subject và phương pháp.
Nhân viên và hợp đồng được xem riêng vì có các tập ứng viên khác nhau. FB15k dùng
các khóa người đã được thay mã trong bản phát hành.

Phần tổng hợp hiển thị số subject, số dự đoán, số trường hợp chưa kết luận, coverage
và các kết quả chấm offline nếu cache có sẵn. Bộ lọc và phân trang chỉ thay danh
sách; số đo tổng hợp vẫn mô tả toàn bộ phạm vi kiểm định đang chọn.

Bảng subject gồm mã masked, ứng viên, trạng thái, margin, độ kết nối và số anchor
chung. Trạng thái có ba ý nghĩa rõ ràng:

| Trạng thái | Điều kiện |
|---|---|
| Có dự đoán | Điểm cao nhất dương và có đúng một ứng viên đứng đầu |
| Hòa điểm | Có điểm dương nhưng nhiều ứng viên cùng đứng đầu |
| Không có tín hiệu | Không có ứng viên điểm dương |

Không dùng margin như xác suất. Chưa gắn nhãn rủi ro cao/trung bình/thấp khi chưa
có ngưỡng được hiệu chỉnh và kiểm chứng. Các control ngẫu nhiên có quy tắc lấy mẫu
riêng, không được diễn giải như điểm tấn công cấu trúc.

Người dùng có thể tìm mã subject/ứng viên, lọc trạng thái, thuộc tính nhạy cảm,
độ kết nối và sắp xếp kết quả. Chọn một dòng để mở Explorer. Xuất CSV lấy toàn bộ
các dòng khớp bộ lọc, không chỉ trang đang hiển thị.

## Explorer

Explorer giữ cùng dataset, corpus và target với Audit. Người dùng có thể đổi
phương pháp hoặc chọn ứng viên khác để đối chiếu mà không thay subject.

Graph con hiển thị các khóa masked, ứng viên, giá trị nhạy cảm, anchor chung và
ngữ cảnh cần cho đường đi. Các cạnh có hướng và nhãn quan hệ; chỉ vẽ những fact
thực sự tồn tại trong corpus. Giới hạn kích thước graph và thông báo khi đã cắt
bớt ngữ cảnh để tránh vẽ toàn bộ đồ thị lớn.

Graph đi kèm bảng top ứng viên, điểm, margin, số ứng viên hòa điểm và giải thích
anchor. Với RA, mỗi anchor đóng góp `1 / số hàng xóm khác nhau của anchor`.
Đường đi nhiều bước giúp giải thích kết nối trong graph; không được gọi đó là
derivation của LLM hoặc khẳng định người ở cuối đường đi là đáp án thật.

Nếu không có dự đoán, màn hình vẫn cho xem các ứng viên điểm cao và lý do chưa
kết luận. Một ứng viên có thể được giữ trong registry dù không có cạnh; trường
hợp đó không được thay bằng người khác để làm hình minh họa đẹp hơn.

## Ca trình diễn và ranh giới dữ liệu

Bốn ca Công ty X được chuẩn bị offline: cầu nối qua dự án, đường liên hệ nhiều
bước của PPR, hòa điểm RA và không có tín hiệu ở corpus 0%. Đây là ví dụ giải
thích, không phải mẫu đại diện để tính tỷ lệ rủi ro toàn hệ thống.

Cạnh MOVE màu đỏ chỉ là chú thích cho ca đã chuẩn bị. Gói trình diễn chứa các
triple sau MOVE và hash corpus; không chứa cạnh trước MOVE, khóa đáp án, tên
thật hoặc UUID nguồn. Chú thích không tham gia tính điểm.

Backend khi phục vụ giao diện chỉ đọc các bản xuất public và gói trình diễn.
Vault, answer key, source tables và nhật ký MOVE private chỉ dùng ở bước chuẩn
bị/chấm offline. API không trả nhãn đúng/sai theo từng người. Số đo đúng/sai tổng
hợp có thể được đọc từ cache chấm offline đã công bố.

Ngoại lệ khi trình diễn: nút **Hiện danh tính thật** gửi POST tới
`/api/explorer/reveal` sau khi đã tải kết quả Explorer. Endpoint riêng này đọc gói
mapping private được chuẩn bị bằng `python -m audit_demo.reveal`, kiểm tra hash
corpus và manifest release, rồi trả tên các nút liên quan và kết quả đối chiếu
của đối tượng đang xem. Gói không phải đầu vào chấm điểm, không có trong public
cache/CSV và không cấp thêm quyền PostgreSQL vault cho web. Phản hồi không cache.
Nút **Ẩn danh tính thật** hoặc thay phạm vi sẽ trả UI về mã ẩn danh; dữ liệu graph
gốc và điểm số giữ nguyên. Tên Công ty X được ghi rõ là giả lập.

LLM hiện chưa có kết quả thật; giao diện cần thể hiện trạng thái chưa có cache.
Không tạo derivation giả hoặc hiển thị nút như thể thao tác đã gọi model thành công.

## API và cách chạy

FastAPI cung cấp các route `/api/datasets`, `/api/audit`, `/api/explorer`,
`/api/cases` và `/api/audit/export.csv`. Dataset/corpus phải thuộc registry cố
định; request không được chọn đường dẫn tùy ý trên máy.

Frontend React và Cytoscape.js nằm trong `web/`. Sau khi cài dependency và build
frontend, chạy backend từ thư mục gốc:

```powershell
.\.venv\Scripts\python.exe -m audit_demo --host 127.0.0.1 --port 8080
```

Mở `http://127.0.0.1:8080`. Bản này dùng file cache để hoàn thiện luồng Audit và
Explorer. Neo4j và PostgreSQL vault đã có adapter trong `audit_storage/`; xem
[storage.md](storage.md). Gateway và Mitigation là các bước tiếp theo.

## Bố cục và tương tác đã dựng

Tên giao diện là Mạch. Sidebar xanh đậm chứa Audit, Explorer, bộ dữ liệu và hướng
dẫn. Vùng làm việc nền sáng dùng chữ tối, màu xanh cho thao tác chính; masked màu
coral, candidate màu xanh lá, anchor màu xanh lam và giá trị nhạy cảm màu tím.
Màu đi kèm nhãn và hình node để không phụ thuộc hoàn toàn vào khả năng phân biệt màu.

Audit đặt thanh chọn phạm vi phía trên, tiếp theo là bốn thẻ số đo, bảng lọc và
các ca trình diễn. Các số đo là toàn bộ loại subject đang chọn; tìm kiếm/bộ lọc
chỉ thu hẹp bảng và CSV. Không biểu diễn margin như thanh xác suất.

Explorer đặt thông tin subject trước graph. Cột bên cạnh là top ứng viên, thuộc
tính nhạy cảm và giải thích cạnh tô đỏ. Bên dưới graph có tab bằng chứng, đối
chiếu phương pháp và LLM chưa chạy. Ứng viên đang xem có biểu tượng con mắt;
không dùng dấu đúng để ngụ ý đã biết danh tính.

Graph hỗ trợ kéo node, phóng to/thu nhỏ, vừa khung, bật/tắt nhãn, chỉ xem bằng
chứng chính và tải PNG. Có bảng bằng chứng bằng văn bản để đọc mà không thao tác
canvas. Liên kết Explorer giữ dataset, corpus, target, phương pháp và ứng viên.

Màn hình hẹp thu gọn sidebar, xếp các panel theo chiều dọc và cho cuộn ngang bảng.
Có trạng thái tải, rỗng, lỗi và thử lại; những request cũ bị hủy khi đổi phạm vi.

## Xác minh phiên bản đầu

- 15 kiểm tra API/data/evidence/cache/CSV đã qua.
- 6 kiểm tra tương tác React đã qua; chỉ mock canvas Graph.
- TypeScript và bản build Vite đã qua.
- Đọc được ba dataset thật; kiểm tra cả bảy ca trình diễn và file static production.
- Chưa kiểm tra trực quan trong trình duyệt vì công cụ trình duyệt của phiên làm
  việc không khả dụng. Các kiểm tra DOM không xác nhận bố cục, canvas, tải PNG
  hoặc responsive hiển thị thực tế.

Xuất CSV đã có; xuất báo cáo PDF, hiệu chỉnh ngưỡng rủi ro và chạy LLM chưa có
trong phiên bản đầu này.
