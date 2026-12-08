# Phase UI2 · API công khai cho luồng bài báo

Nhánh `ui-rebuild`, dữ liệu từ UI1 tại commit `d6c1979`. Ba route phục vụ sáu ca cố định của mục 8.2.

| Route | Dữ liệu trả về | Tệp kiểm tra SHA-256 mỗi yêu cầu |
|---|---|---|
| `GET /api/paper-flow/cases` | Danh sách ca, seed, quy tắc chọn và ghi chú lấy mẫu | Manifest |
| `GET /api/paper-flow/overview` | Đồ thị 1.000 node và tọa độ trong `layout.positions` | Manifest, toàn cảnh, tọa độ |
| `GET /api/paper-flow/trace?corpus=&target=` | Trace của đúng cặp corpus–target và tọa độ trong `subgraph.layout.positions` | Manifest, trace, tọa độ |

Tọa độ nhúng có hai khóa `"2"` và `"3"`, mỗi khóa ánh xạ ID node sang `{x,y,z}`. Một lần GET cung cấp đồ thị và cả hai bố cục đã kiểm tra, nên frontend có thể chuyển chiều ngay cả khi kết nối gián đoạn sau lần tải đầu. Hash trong manifest ứng với byte của tệp trên đĩa trước khi nhúng tọa độ.

API ghim SHA-256 của manifest UI1 là `7265e117c0475e88b9accddb6e75c50293907d6430b569777963fc430274bd99`. Khi phát hành bộ dữ liệu mới cần cập nhật giá trị này cùng bản phát hành. Manifest đã xác thực cung cấp hash đồ thị; đồ thị đã xác thực cung cấp hash tọa độ. API kiểm tra chính các byte dùng để tạo phản hồi. Thiếu tệp hoặc sai hash ở bất kỳ mắt xích nào đang đọc đều trả 503 kèm thông báo tiếng Việt. Cặp corpus–target ngoài danh sách trả 404.

## Đối chiếu cục bộ cho bước 6

Gọi ứng dụng FastAPI bằng TestClient với IP khách `127.0.0.1` và host `127.0.0.1`, dùng dữ liệu thật và phương pháp RA. Với mỗi ca, gọi trace và `POST /api/explorer/reveal` hiện có, rồi kiểm tra mã trong `identified` có thuộc tập ID tọa độ của trace hay không. Cả sáu phản hồi reveal đều có `Cache-Control: no-store`.

| Corpus | Ca | HTTP reveal | Có trường identified chứa mã | Có node để tô |
|---|---|---:|---|---|
| 05 | high_margin_1 | 200 | Có | Có |
| 05 | high_margin_2 | 200 | Có | Có |
| 05 | high_margin_3 | 200 | Có | Có |
| 15 | ra_margin_1 | 200 | Có | Ngoài vùng hiển thị |
| 15 | ra_margin_2 | 200 | Có | Ngoài vùng hiển thị |
| 15 | ra_tie_max | 200 | Có | Có |

**Đề xuất cho bước 6.** Sau thao tác hiện đáp án tại máy trình diễn, tra `identified` theo ID trong đồ thị. Nếu tìm thấy thì tô node. Với hai ca ngoài vùng, hiển thị “Ứng viên đúng nằm ngoài vùng đồ thị đang hiển thị” trong bảng kết quả. Cách này giữ nguyên quy tắc chọn vùng công khai và tọa độ đã duyệt. Đề xuất dành cho phase giao diện.

## Kiểm thử

Với `STORAGE_INTEGRATION=1`, lệnh `python -m unittest discover -s tests -v` chạy 124 test trong 56,749 giây. Có **123 đạt, 0 lỗi, 1 bỏ qua**. Đó là ca trình diễn cũ thiếu `data/presentation/audit_cases.json` đã được duyệt. Driver Neo4j vẫn phát cảnh báo đóng kết nối Bolt khi bộ test kết thúc.

Test kiểm tra 503 khi đổi byte hoặc thiếu tệp ở từng mắt xích, 404 với corpus hoặc target lạ, và 403 khi client ngoài loopback gọi reveal. Test HTTP còn đối chiếu nguyên nội dung của cả sáu trace thật và tọa độ nhúng với tệp UI1, đồng thời quét trường đáp án trong phản hồi.
