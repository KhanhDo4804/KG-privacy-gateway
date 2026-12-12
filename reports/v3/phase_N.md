# Mạch v3.3 — Báo cáo Phase N · Xuất quan hệ tổ chức hai chiều

## N0 — Kế hoạch chốt trước khi sinh và chấm

Ngày 10/12/2026, người dùng yêu cầu mô phỏng một KG doanh nghiệp xuất quan hệ tổ chức theo cả hai chiều. Ví dụ: hồ sơ nhân viên ghi phòng ban, còn hồ sơ phòng ban giữ danh sách thành viên. v3.3 là **biến thể cấu trúc** của v3.2, không thay thế v3.2. Bản v3.2 được giữ nguyên làm bản "một chiều" để đối chứng. [Kế hoạch v3.3](../../company_rag/plan_v3_3.json)

SHA-256 của `plan_v3_3.json` là `43fe066757a49b85529d00c9d028cd1c545bb4e7cddb73e489db4be652e3eb33`. Mã băm được ghi trước lần sinh đầu tiên.

Bản nháp đầu của kế hoạch có cặp `reports_to` ↔ `manages`. Cặp này bị bỏ trước khi sinh, vì `plan_v3_2.json` hiện không phát hành `reports_to`. Việc bỏ là để khớp phạm vi v3.2, không dựa trên kết quả.

| Chiều xuôi (có trong v3.2) | Chiều ngược (thêm ở v3.3) |
| --- | --- |
| `belongs_to_department` | `department_has_member` |
| `member_of_team` | `team_has_member` |
| `works_on_project` | `project_has_member` |
| `leads_project` | `project_led_by` |
| `heads_department` | `department_headed_by` |
| `leads_team` | `team_led_by` |

- **Giữ nguyên:** nguồn và KG công khai (khớp mốc SHA-256 v3.1), thuật toán MOVE, các corpus, 10 truy vấn, cổng phát hành và ngưỡng. Cộng tác vẫn tắt như v3.2.
- **Không thêm chiều ngược** cho các thuộc tính (kỹ năng, cấp bậc, nhóm tuổi, quê quán, nơi sinh, trường, năm, chi nhánh, thành phố) và cho 4 quan hệ nhạy cảm.
- **Giả định cốt lõi:** pipeline gán nhãn xét từng triple. Chiều xuôi và chiều ngược khác tên quan hệ, nên là **hai đơn vị MOVE độc lập**. Chỉ hai triple đảo đầu mút **cùng tên** mới chuyển nguyên cặp như v3.2.
- **Đơn vị utility:** một fact tính theo chiều xuôi. Fact vẫn được giữ nếu còn chiều xuôi trên node tên, hoặc còn chiều ngược nối tới node tên. Truy vấn đếm trên fact đã quy về chiều xuôi. Khi bản phát hành không có chiều ngược, cách tính này trùng hoàn toàn với v3.2.
- **Hai giải pháp mới:**
  - **L · Xuất một chiều:** bỏ mọi triple chiều ngược.
  - **M · Gán nhãn theo cặp:** khi một chiều đã nằm trên `ANO_`, chiều kia của cùng fact cũng chuyển sang khóa đó.

**Dự báo ghi trong kế hoạch:**

1. Corpus 00 có 0 vi phạm, và 6 phương pháp cấu trúc không trả lời.
2. Ở mọi corpus có MOVE, số vi phạm của v3.3 lớn hơn v3.2 cùng seed.
3. Ở corpus 15, chỉ bản phát hành, phương pháp cấu trúc mạnh nhất khớp đúng nhiều hơn v3.2.
4. G bắt đủ cạnh MOVE. A khôi phục bản 00 từng byte. L và M đều làm giảm vi phạm.
5. Trước khi chấm, số cặp đa quan hệ trung bình mỗi người tăng so với v3.2.

## N1 — Sinh và kiểm tra

Validator W1–W6 đạt ở seed 4242 và 7, kể cả phép sinh lại so từng byte. Bản v3.2 sinh lại bằng mã mới cho manifest trùng với dữ liệu hiện có trên máy.

| Seed | Triple v3.2 → v3.3 | Cặp đa quan hệ trung bình mỗi người | Người có ≥ 1 cặp | Bậc thường trung vị |
| ---: | ---: | ---: | ---: | ---: |
| 4242 | 12.451 → 14.466 | 0,450 → 3,442 | 219 → 600 | 19 → 22 |
| 7 | 12.441 → 14.444 | 0,483 → 3,448 | 224 → 600 | 19 → 22 |

Để tham chiếu, FB15k corpus 00 có 4,889 cặp đa quan hệ mỗi người. **Dự báo P5 đúng.**

## N2 — Chấm 9 phương pháp

### Chỉ bản phát hành

v3.2 là số hiện có trên máy (sinh lại tối 09/12 với cộng tác tắt). Mỗi ô ghi giá trị v3.2 → v3.3. Phương pháp mạnh nhất ở mọi ô là PPR.

| Seed | Corpus | Vi phạm | PPR khớp đúng / 600 | Fact nhạy cảm lộ (cao nhất) | Fact thường giữ |
| ---: | --- | ---: | ---: | ---: | ---: |
| 4242 | 00 | 0 → 0 | 0 → 0 | 0 → 0 | 100% → 100% |
| 4242 | 05 | 24 → 198 | 4 → 25 | 4 → 27 | 94,7% → 96,3% |
| 4242 | 10 | 65 → 337 | 10 → 41 | 14 → 51 | 89,3% → 92,3% |
| 4242 | **15** | **54 → 448** | **8 → 61** | **13 → 84** | 84,7% → 87,9% |
| 4242 | fix3 | 80 → 405 | 10 → 69 | 18 → 83 | 84,0% → 88,7% |
| 7 | 05 | 27 → 208 | 4 → 21 | 10 → 24 | 94,7% → 96,4% |
| 7 | 10 | 54 → 334 | 7 → 44 | 7 → 57 | 89,3% → 92,3% |
| 7 | **15** | **80 → 427** | **9 → 68** | **11 → 86** | 84,8% → 87,7% |
| 7 | fix3 | 72 → 410 | 10 → 57 | 12 → 68 | 84,0% → 88,7% |

- Ở corpus 15, PPR đạt ρ 10,17% (Wilson 95%: 8,00–12,84) ở seed 4242 và 11,33% (9,04–14,12) ở seed 7. Ở v3.2, con số này là 1,33% và 1,50%.
- **Các dự báo P1, P2 và P3 đúng.** Ở corpus 00, chỉ đối chứng ngẫu nhiên toàn cục có câu trả lời.
- Ở 05 và fix1, đối chứng ngẫu nhiên hai bước đúng 12–15 người, gần mức các phương pháp cấu trúc. Lý do: khi mới chuyển ít cạnh, nhóm ứng viên hai bước còn nhỏ. PPR vẫn cao hơn. Cần đọc hai cột này cùng nhau.
- Fact thường giữ được **tăng** ở v3.3, vì fact có cạnh xuôi bị chuyển vẫn được giữ qua chiều ngược. Đây là hệ quả của đơn vị utility đã chốt ở N0.

### Cận trên: kẻ tấn công khớp đúng mọi hồ sơ công khai (corpus 15)

| Seed | Mức e | Vi phạm v3.2 → v3.3 | PPR khớp đúng v3.2 → v3.3 |
| ---: | --- | ---: | ---: |
| 4242 | low | 115 → 470 | 13 → 82 |
| 4242 | mid | 288 → 511 | 39 → 147 |
| 4242 | high | 421 → 557 | 68 → 197 |
| 7 | low | 155 → 459 | 16 → 98 |
| 7 | mid | 308 → 508 | 42 → 145 |
| 7 | high | 429 → 550 | 77 → 184 |

## N3 — Giảm thiểu

Kết quả corpus 15, chỉ bản phát hành. Mỗi ô ghi vi phạm / PPR khớp đúng / fact thường giữ.

| Seed | Trước | A | B | D | E | L | M |
| ---: | --- | --- | --- | --- | --- | --- | --- |
| 4242 | 448 / 61 / 87,9% | 0 / 0 / 100% | 0 / 0 / 87,9% | 466 / 67 | 440 / 52 | 77 / 5 / 85,5% | 89 / 10 / 82,9% |
| 7 | 427 / 68 / 87,7% | 0 / 0 / 100% | 0 / 0 / 87,7% | 455 / 77 | 419 / 61 | 73 / 4 / 85,1% | 86 / 9 / 82,8% |

- **G** bắt đủ 1.959 và 1.961 cạnh MOVE, precision và recall đều bằng 1.
- **A** khôi phục bản 00 từng byte. Chuỗi tham lam chọn A ở cả 8 ô.
- **L và M** giảm vi phạm khoảng 5–6 lần, nhưng chưa về 0. Lý do: chiều xuôi bị chuyển vẫn còn chung các giá trị khác với node tên, giống cơ chế của v3.2. **Dự báo P4 đúng.**
- **B** đạt cổng ở v3.3 nhưng không đạt ở v3.2. Lý do: fact bị lược bỏ ở chiều xuôi vẫn còn qua chiều ngược, nên sai số truy vấn giảm xuống dưới ngưỡng.
- **H** (rà 60 mẫu) có tỉ lệ lỗi thật là 14,75% (seed 4242) và 14,80% (seed 7):
  - seed 4242 bắt được 15/60, Wilson 95% 15,8–37,2%. Khoảng này **không chứa** tỉ lệ thật;
  - seed 7 bắt được 9/60, Wilson 95% 8,1–26,1%. Khoảng này chứa tỉ lệ thật.

## Ý nghĩa

Khi KG cho trợ lý AI lưu quan hệ tổ chức theo cả hai chiều, pipeline che nhầm một chiều thì chiều còn lại vẫn nối mã `ANO_` về đúng tên. Ở corpus 15, rủi ro khai thác tăng từ khoảng 1,4% lên khoảng 10–11%. Hai khuyến nghị cho doanh nghiệp:

- chỉ xuất một chiều (L);
- hoặc gán nhãn theo cặp (M).

Sửa nhãn (A) vẫn là giải pháp đầy đủ duy nhất.

## Tái lập trên máy dự án

```powershell
.\.venv\Scripts\python.exe generate_data.py --profile v3 --variant inverse --seed 4242
.\.venv\Scripts\python.exe generate_data.py --profile v3 --variant inverse --seed 7
.\.venv\Scripts\python.exe validate_data.py --profile v3 --variant inverse --seed 4242
.\.venv\Scripts\python.exe validate_data.py --profile v3 --variant inverse --seed 7
.\.venv\Scripts\python.exe -m risk_engine twokey grid --seed 4242 --variant inverse --with-public-upper
.\.venv\Scripts\python.exe -m risk_engine twokey grid --seed 7 --variant inverse --with-public-upper
.\.venv\Scripts\python.exe -m risk_engine twokey mitigate --seed 4242 --variant inverse
.\.venv\Scripts\python.exe -m risk_engine twokey mitigate --seed 7 --variant inverse
.\.venv\Scripts\python.exe -m risk_engine twokey prepare-web
```

- Dữ liệu riêng nằm ở `data/private/company_v3_3/<seed>/`.
- `prepare-web` thêm vào catalog hai bộ `4242_inverse` và `7_inverse`, cùng nhãn cho 6 quan hệ chiều ngược.
- Các báo cáo `two_key_*_inverse.json` trong thư mục này được tạo bằng đúng các lệnh trên. Chạy lại trên máy dự án sẽ ra cùng nội dung.

**Đã chạy ngoài máy dự án:**
- W1–W6;
- grid và giảm thiểu cho 2 seed;
- các test trong `tests/test_two_key_dataset.py` (7 ca) và `tests/test_two_key_mitigation.py` (7 ca).

**Chưa chạy:**
- các test cần FastAPI hoặc `llm_client`;
- `prepare-web`;
- màn web.
