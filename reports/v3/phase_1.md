# Mạch v3 — Báo cáo Phase 1

Ngày 03/12/2026. Hai seed `4242` và `7` đã sinh, qua V1–V6 và được đối chiếu
với bản nạp PostgreSQL và Neo4j. Tài liệu và lệnh chạy lại nằm ở
[hướng dẫn dữ liệu công ty giả lập v3](../../docs/company_v3.md).

## Dữ liệu và kiểm tra

| Chỉ số | Seed 4242 | Seed 7 |
| --- | ---: | ---: |
| Nhân viên / người ngoài | 600 / 1.200 | 600 / 1.200 |
| Dự án / trung vị quy mô | 60 / 7,5 | 60 / 7,5 |
| Nhân viên trùng họ tên với ít nhất một người | 41 (6,83%) | 29 (4,83%) |
| Sinh trong cùng tỉnh với quê quán | 492 | 496 |
| Cạnh mỗi R(x) | 11.740 | 11.728 |
| Node P(none), P(low), P(mid), P(high) | 0, 1.904, 2.407, 2.877 | 0, 1.931, 2.415, 2.899 |
| Sự kiện MOVE | 24.334 | 24.265 |
| Snapshot nạp Neo4j | 12 | 12 |

Các histogram và độ phủ kênh nằm trong [báo cáo seed 4242](superseded_full_mask/data_profile_4242.json)
và [báo cáo seed 7](superseded_full_mask/data_profile_7.json). Bộ sinh dùng danh mục 34 đơn vị cấp
tỉnh và 272 xã, phường hư cấu. [Nghị quyết 202/2025/QH15](https://xaydungchinhsach.chinhphu.vn/toan-van-nghi-quyet-so-202-2025-qh15-ve-sap-xep-don-vi-hanh-chinh-cap-tinh-119250612174148722.htm), [Quyết định 19/2025/QĐ-TTg](https://congbao.chinhphu.vn/van-ban/quyet-dinh-so-19-2025-qd-ttg-45430/57438.htm).

- SHA-256 của kế hoạch là `00896cf193c50fba5e52626fa44152bd1ad4b921bbb072ad34eb4c3e5c3ba692`.
  SHA-256 của danh mục địa lý là `068aa2fa572c8ccbab0326acd2691f72b46efc8c2257ac9adce5b8ff543411ce`.
- Mỗi manifest ghi hash của 20 tệp. Sinh lại trong tiến trình với hai giá trị
  `PYTHONHASHSEED` khác nhau cho cùng byte. Hash manifest của seed 4242 là
  `5780158f79c3a6e9f875c5a7392c2f18cc8a771cd8f027488c28c3c3830a734b`.
  Hash manifest của seed 7 là `20bd1478569c6cb2b66615390a69e85c0812f0740af2c2ff9a8032d7aa4cdbb9`.
- PostgreSQL `datn_v3` lưu nguồn và đáp án. Tài khoản web bị từ chối kết nối.
  Neo4j dùng key riêng cho từng seed, mức x, mức e và hash manifest. Nạp lại
  seed 4242 tái sử dụng phiên bản đã nạp.
- Gỡ hai profile cũ khỏi CLI và ứng dụng. Đối chiếu 19 tệp CSV gốc với bản
  sao Phase 0 rồi chuyển chúng vào `data/archive/company_rag_v2_20261203/`
  (thư mục này đã bỏ khi dọn repo ngày 21/12/2026).
  Các bảng cũ trong `datn_demo` được giữ làm dữ liệu lịch sử.
- Python có **72 bài đạt**, 1 bài bỏ qua vì thiếu gói ca minh họa FB15k. Bật
  `STORAGE_INTEGRATION=1` khi chạy. Frontend **25/25 đạt**, TypeScript và Vite
  build thành công. Năm hash `summary.json` của FB15k khớp báo cáo Phase 0.

## Quyết định triển khai

- Dùng PostgreSQL `datn_v3` độc lập trên cùng dịch vụ loopback để khai báo đúng
  các schema v3 và giữ các bảng lịch sử trong `datn_demo` phục vụ đối chiếu offline.
- Lấy mẫu lognormal đã làm tròn và chặn ở 2–25 người, với điều kiện đủ chỗ
  đang chạy cho 600 nhân viên. Các điều kiện, xác suất và ngưỡng được khai báo
  trước khi chấm điểm. Mức x chọn đầu mút `reports_to` theo từng người và ghi
  sự kiện riêng cho mỗi đầu mút được chuyển.
- Các kết quả Phase 1 mô tả dữ liệu và kiểm tra tính đúng đắn phép chiếu. Lưới
  điểm, diễn giải và quy trình phát hành thuộc các Phase tiếp theo.
