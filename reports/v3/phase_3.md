# Mạch v3 — Báo cáo Phase 3

Ngày 03/12/2026. Sáu màn hình của công ty giả lập dùng luồng v3. Giao diện đối chiếu
FB15k-237 vẫn dùng bản xuất của bài báo. [Hướng dẫn khởi động](../../docs/audit_workflow_v3.md).

- **Tổng quan** theo dõi tiến độ và kết quả tổng hợp theo ô (x, e, k).
- **Quản lý dữ liệu** chọn seed, kiểm tra schema và số dòng CSV của bản phát
  hành, lưu mục đích chia sẻ và bên nhận. Steward duyệt bảng phân loại có phiên bản.
- **Knowledge Graph** chọn x, e, k. Snapshot R và P nằm trong Neo4j. Với nhãn
  bổ sung do Steward duyệt, evaluator dựng snapshot riêng trước khi kích hoạt.
- **Đánh giá rủi ro** đọc cache, ghi kết quả theo snapshot, vẽ đường ρ theo x
  và xếp hồ sơ theo phương pháp. Nhãn mức rủi ro chờ hiệu chỉnh trên tập dev.
- **Điều tra và giảm thiểu** hiển thị ứng viên, đường đi, hub, tập ẩn danh,
  thuộc tính khớp và mâu thuẫn. Bản đối chiếu danh tính hư cấu được chọn bằng
  tệp cục bộ trên trình duyệt. MuseAI đang chờ cấu hình.
- **Báo cáo và phát hành** hiển thị trạng thái kiểm toán lại, cho tải báo cáo
  và kiểm tra quyền phát hành theo policy.

Quy trình lưu trong PostgreSQL với kiểm tra revision và audit log chỉ thêm.
Đã đồng bộ **192 ô đo tổng hợp**, gồm 168 ô của hai lưới và 24 ô
`systematic_project`. Đáp án, danh tính nguồn và MOVE theo hồ sơ chỉ được đọc
trong tiến trình evaluator. API thường phục vụ dự đoán, bằng chứng quan sát
được và kết quả chấm tổng hợp.

Kiểm tra trên Chrome cục bộ với PostgreSQL và Neo4j thật. Đã thao tác qua cả
sáu màn hình, lưu cấu hình, duyệt nhãn, dựng KG, ghi kiểm toán, mở Explorer,
duyệt giảm thiểu, kiểm toán lại và tải HTML/PDF. Vai trò partner bị chặn đọc
phiên bản chưa qua cổng phát hành. Bộ kiểm thử Phase 3–4 có **80 bài Python đạt**,
1 bỏ qua do gói ca minh họa FB15k vắng mặt và **25 bài frontend đạt**. Build
TypeScript và Vite hoàn tất.

Vai trò dùng để trình diễn trên localhost. CSV tiếp nhận theo bản chiếu R(0)
của seed đã đăng ký. Chi tiết ngưỡng và ca kiểm toán lại nằm trong
[báo cáo Phase 4](phase_4.md).
