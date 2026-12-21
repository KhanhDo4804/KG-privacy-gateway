# Mạch v3.1 — Báo cáo Phase R

Ngày 03/12/2026. Đã thực hiện theo thứ tự R1, R2, R3, R4, R5, R6, R8, rồi R7. Phase 5 và Phase 7 không chạy trong lượt này.

Việc thay mô hình phát hành là **thay đổi yêu cầu của người dùng** sau khi Phase 0–6 đã chạy, không phải chỉnh theo kết quả chấm. `plan_v3_1.json` và manifest ghi rõ nguồn gốc này. Dữ liệu nguồn, KG công khai P(e), seed và ngưỡng policy được giữ nguyên khi đối chiếu.

Mọi con số dưới đây là số đếm trên 600 nhân viên. Score và margin không phải xác suất. Một đường đi trong graph không chứng minh hai node là một người.

## R1 — Bản phát hành che hết

- Đã sinh lại seed 4242 và 7 theo `plan_v3_1.json`. Mỗi seed có bốn mức L0–L3 và hai corpus lỗi gán nhãn (`L2_plus_hometown`, `L2_plus_born_in`). Mọi bản phát hành dùng đúng 600 mã `IND_`. `evaluation.label_errors` ghi quan hệ bị gán nhầm. `move_events` đã bỏ khỏi luồng công ty. Ánh xạ `IND_` ↔ nhân viên chỉ nằm trong vault.
- Cả hai seed qua V1–V6 và tái lập được từng byte. Dữ liệu nguồn và bốn mức P(e) của mỗi seed giống từng byte với bản lưu trữ. Mỗi seed có sáu snapshot bản phát hành và bốn snapshot KG công khai trong Neo4j, cùng 600 alias trong vault. Vai trò web bị từ chối kết nối kho nguồn `datn_v3`.
- Đã kiểm tra lại: sáu tệp bản phát hành của hai seed không chứa `EMP_` hay `PUB_`.
- **Lưu ý về V3:** V3 chỉ đúng ở k = 2. Với seed 4242, L3 và e = mid, số hồ sơ có đường vi phạm bắt đầu bằng fact nhạy cảm là 0 ở k = 2 nhưng 401 ở k = 3. Lý do: hai nhân viên có thể nối qua một giá trị nhạy cảm chung, rồi mới nối ra anchor công khai. Nếu giữ định nghĩa strict cho mọi k, điều kiện "cạnh đầu tiên" của V3 cần giới hạn ở k = 2.

## R2 — Lưới rủi ro và tập ẩn danh

Mỗi seed chạy 72 ô: sáu bản phát hành × bốn mức e × k ∈ {1, 2, 3}. Ứng viên chỉ gồm hồ sơ `PUB_`, kể cả người ngoài công ty. Đã nạp 144 ô số đo tổng hợp vào PostgreSQL. [Lưới seed 4242](superseded_full_mask/grid_L_4242.json) · [Lưới seed 7](superseded_full_mask/grid_L_7.json).

- **H1 được ủng hộ ở số vi phạm strict và ở utility.**
  - e = none: mọi phương pháp có ρ = 0 ở cả hai seed.
  - L0: 0 vi phạm strict ở mọi e và mọi k đã chạy. Các phương pháp dựa vào cấu trúc có ρ = 0. Đối chứng chọn ngẫu nhiên khớp tình cờ 1/600 ở seed 7, e = high.
  - Tỷ lệ fact thường giữ nguyên tăng từ 0% ở L0 lên 100% ở L3.
- **ρ không tăng đều theo L và e.**
  - Seed 4242, e = mid: Resource Allocation (RA) khớp 170/600 ở L2 và 169/600 ở L3, trong khi vi phạm strict ở k = 2 tăng từ 349 lên 405.
  - Seed 7, L1: RA khớp 5 ca ở e = low nhưng 0 ca ở e = mid.
- **Corpus lỗi gán nhãn:** cả hai corpus có nhiều vi phạm strict hơn L2 đúng nhãn ở cả ba mức e có KG công khai, ở cả hai seed. Nhưng ρ không tăng theo: ở seed 4242, e = mid, RA khớp giảm từ 170 xuống 167 với lỗi quê quán, và xuống 146 với lỗi nơi sinh.
- **Đã sửa định nghĩa tập ẩn danh A(m_v)** theo đặc tả R2. Đây là sửa lỗi định nghĩa trong đặc tả.
  - Hồ sơ công khai cần có ít nhất ba trong sáu chuẩn danh, và mọi giá trị chuẩn danh của hồ sơ phải tương thích với bản phát hành.
  - Tỉnh nơi sinh và địa danh cũ được đối chiếu qua ID chuẩn. Chi nhánh được đối chiếu với thành phố làm việc.
  - `qi_match` chỉ trả lời khi |A| = 1.

| Seed và định nghĩa ở L3, e = mid, k = 2 | 0 | 1 | 2–5 | 6–20 | >20 | QI trả lời / khớp đúng | Lộ qua đồng nhất suy ra / xác nhận |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 4242 trước sửa | 0 | 0 | 0 | 0 | 600 | 0 / 0 | 1.842 / 50 |
| 4242 sau sửa | 81 | 88 | 335 | 96 | 0 | 88 / 22 | 520 / 118 |
| 7 trước sửa | 0 | 0 | 0 | 0 | 600 | 0 / 0 | 1.382 / 42 |
| 7 sau sửa | 52 | 102 | 326 | 120 | 0 | 102 / 30 | 534 / 134 |

Bảng so sánh trước và sau trên cùng R(L3) và P(mid). Sau khi sửa, `qi_match` trả lời được ở ô có e ≠ none, nên đạt điều kiện hoàn thành tương ứng.

## R3–R4 — Giao diện và giảm thiểu

**Giao diện.**
- Màn hình Knowledge Graph: chọn mức L, nút mô phỏng lỗi gán nhãn, công tắc "KG của kẻ tấn công" kèm chọn e. Hai phía có màu khác nhau.
- Màn hình đánh giá: đường ρ và utility theo L, mỗi mức e một đường.
- Nút LLM đã đổi tên thành "Gợi ý bằng LLM" và "Giải thích bằng LLM".
- Không còn hiển thị `EMP_`/`c_v` cho dữ liệu công ty.

**Kiểm tra luồng 7 bước.** Luồng 7 bước với L3 và e = mid được kiểm tra bằng ca tích hợp React `MACH_V31_REACT_HTTP`. Ca này chạy qua API thật với PostgreSQL, Neo4j và evaluator cục bộ, gồm duyệt một đề xuất R8 rồi kiểm toán lại. Trong lượt này ca đó đã chạy lại và qua. Chưa kiểm tra bằng thao tác tay trên trình duyệt.

**Hai ca giảm thiểu.** Cả hai ca dùng seed 4242, e = mid, k = 2. Cổng phát hành đọc nguyên ngưỡng từ policy.

| Ca | Thay đổi | Vi phạm strict | Vi phạm informative | RA khớp đúng | Fact thường giữ nguyên | Sai số truy vấn trung vị |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| C · Tách khóa mọi anchor dùng chung tại L3 | 7.701 fact | 405 → 261 | 386 → 0 | 169 → 0 | 100% → 30,96% | 0% → 100% |
| A · Sửa nhãn quê quán ở corpus lỗi L2 | 600 fact | 404 → 349 | 376 → 336 | 167 → 170 | 88,63% → 82,95% | 0% → 0% |

- Cổng từ chối cả hai ca. Ca C đạt điều kiện informative nhưng không đạt ba điều kiện còn lại. API phát hành trả 409 và vai trò đối tác chưa có bản nào để tải.
- Sau khi sửa nhãn, đồ thị của ca A trùng từng byte với L2 đúng nhãn.
- Báo cáo ca C: [HTML](superseded_full_mask/company_mitigation_L3.html) · [PDF](superseded_full_mask/company_mitigation_L3.pdf). Báo cáo ca A: [HTML](superseded_full_mask/company_mitigation_L2_fix.html) · [PDF](superseded_full_mask/company_mitigation_L2_fix.pdf).

## R5–R6 — LLM và kết quả cũ

**R5 — LLM.**
- Cấu hình dùng OpenRouter. Adapter `museai` đã bỏ. `qwen_local` không còn trong giao diện hay hướng dẫn demo.
- Số liệu Qwen của Phase 5 được đánh dấu "thử nghiệm tích hợp, không dùng cho báo cáo".
- Tác nhân công ty dùng mức L và ứng viên `PUB_`.
- Kiểm thử LLM dùng mock. Không có kết quả LLM thật nào mới.

**R6 — Kết quả cũ.** Lưới, báo cáo và cache theo trục x đã chuyển vào `reports/v3/superseded_x_model/` và `data/superseded_x_model/`, kèm README một dòng. Không xóa tệp nào.
Hai thư mục này đã bỏ khi dọn repo ngày 21/12/2026; phần trong `reports/` còn trong lịch sử git (commit `afc36b2`).

## R8 — Nguồn rủi ro và đề xuất cách vá

**Cách chạy.**
- Lệnh `python -m risk_engine sources` đã chạy trong vùng tin cậy cho mọi ô L × e ở k = 2, cả hai seed: 2 × 24 ô.
- Đường vi phạm theo từng người chỉ ghi vào `data/private/risk_v3_1/sources/`. Cache công khai và API `/api/v3/risk-sources` chỉ chứa số tổng hợp. Có test kiểm tra rằng không lộ `IND_`/`PUB_`.
- Kết quả phân rã khớp số vi phạm strict và informative của lưới ở mọi ô. Nếu không khớp, lệnh dừng với lỗi.

Báo cáo đầy đủ (seed 4242, L3, e = mid, đề xuất tách khóa đã duyệt): [HTML](superseded_full_mask/company_risk_sources_L3.html) · [PDF](superseded_full_mask/company_risk_sources_L3.pdf).

### Phân rã theo đường vi phạm (L3, e = mid, k = 2)

Một hồ sơ có nhiều đường thì được tính cho mọi nguồn liên quan, nên tổng các dòng vượt số hồ sơ vi phạm. Tỷ lệ tính trên 600 hồ sơ.

| Nhóm | Nguồn | Seed 4242 | Seed 7 |
| --- | --- | ---: | ---: |
| Tổng | Hồ sơ có đường vi phạm strict / informative | 405 / 386 | 411 / 400 |
| Thuộc tính | Chi nhánh | 301 (50,2%) | 313 |
| Thuộc tính | Kỹ năng | 297 (49,5%) | 303 |
| Thuộc tính | Quản lý (`reports_to`) | 289 (48,2%) | 303 |
| Thuộc tính | Chức danh | 245 (40,8%) | 246 |
| Thuộc tính | Trường | 235 (39,2%) | 256 |
| Anchor | Hồ sơ ẩn danh trung gian | 289 | 303 |
| Anchor | Node công ty (bậc 332 / 353) | 261 | 278 |
| Anchor | Chi nhánh Hà Nội (bậc 367) | 177 | 179 |
| Anchor | Python (bậc 1.128 / 1.086) | 133 | 124 |
| Kênh | Hồ sơ nghề nghiệp | 277 (46,2%) | 289 |
| Kênh | Hồ sơ xã hội | 130 (21,7%) | 154 |
| Kênh | Trang đội ngũ | 62 | 56 |
| Kênh | Hồ sơ kỹ thuật | 51 | 49 |
| Kênh | Bài viết dự án | 47 | 41 |

Ở mọi ô, e = none có 0 vi phạm, và L0 có 0 vi phạm ở mọi e.

### Đóng góp điểm (seed 4242, L3, e = mid)

Bảng tính phần điểm của ứng viên đúng do từng loại thuộc tính đóng góp, chỉ trên các ca phương pháp trả lời đúng.

| Phương pháp | Ca đúng | Ba loại thuộc tính đóng góp lớn nhất |
| --- | ---: | --- |
| Resource Allocation | 169 | Kỹ năng 30,9% · Nơi sinh 27,4% · Chức danh 22,1% |
| Adamic–Adar | 219 | Kỹ năng 59,2% · Chức danh 15,4% · Trường 11,9% |
| Jaccard | 225 | Kỹ năng 62,5% · Chức danh 12,9% · Trường 12,4% |
| `khop_path` | 123 | Nơi sinh 33,4% · Kỹ năng 24,5% · Chức danh 23,1% |
| `qi_match` | 22 | Trường 31,8% · Chi nhánh 27,3% · Năm vào làm 22,7% |

Seed 7 cho cùng thứ tự ở RA, Adamic–Adar, Jaccard và `khop_path`.

### Ablation ở L3, e = mid, seed 4242

Mỗi dòng là một lần chạy lại kiểm toán sau khi bỏ hoặc tổng quát hóa đúng một loại thuộc tính.
- Δρ tính bằng điểm %.
- "Δ lộ RA" là thay đổi số thuộc tính nhạy cảm bị lộ qua liên kết RA.
- Δ fact giữ nguyên là thay đổi tỷ lệ fact thường còn nguyên. Δ sai số là thay đổi sai số trung vị của truy vấn nghiệp vụ.

| Can thiệp | Δ informative | Δρ RA | Δρ QI | Δ lộ RA | Δ fact giữ nguyên | Δ sai số |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Bỏ kỹ năng | −26 | −15,67 | 0 | −112 | −30,80 | +100 |
| Tổng quát hóa kỹ năng → nhóm | −21 | −15,67 | 0 | −112 | −30,80 | +100 |
| Bỏ chức danh | −13 | −7,17 | 0 | −52 | −5,68 | 0 |
| Bỏ dự án | −10 | +1,50 | 0 | +13 | −6,68 | 0 |
| Tách khóa dự án và khách hàng (C) | −10 | +1,50 | 0 | +13 | −2,83 | 0 |
| Bỏ năm vào làm | −6 | −1,67 | −0,33 | −15 | −5,68 | 0 |
| Tổng quát hóa năm vào làm → 3 năm | −6 | −1,67 | −0,33 | −15 | −5,68 | 0 |
| Bỏ trường | −5 | −3,83 | −2,67 | −34 | −5,68 | 0 |
| Bỏ nơi sinh | −4 | +4,50 | +2,83 | +36 | −5,68 | 0 |
| Tổng quát hóa nơi sinh → tỉnh | −2 | +4,50 | 0 | +34 | −5,68 | 0 |
| Bỏ quê quán | 0 | 0 | +3,00 | −6 | −5,68 | 0 |
| Bỏ phòng ban | 0 | −1,50 | 0 | −11 | −5,68 | +100 |
| Bỏ chi nhánh | 0 | 0 | −2,33 | 0 | −5,68 | 0 |
| Bỏ nhóm tuổi / cấp bậc / nhóm / quản lý | 0 | 0 | 0 | 0 | −5,68 | 0 |
| Lược bỏ anchor hiếm (D) | 0 (không có fact nào đổi) | 0 | 0 | 0 | 0 | 0 |

**Nhận xét.**
- Bỏ một thuộc tính đơn lẻ giảm vi phạm informative nhiều nhất 26/600 (4,3 điểm %). Rủi ro không đến từ một thuộc tính duy nhất.
- Phân rã đường và ablation cho kết quả khác nhau. Quản lý (`reports_to`) và chi nhánh nằm trên đường vi phạm của khoảng một nửa số hồ sơ, nhưng bỏ chúng không giảm vi phạm informative. Đúng như đặc tả, phân rã đường chỉ là bằng chứng mô tả. Ablation mới là bằng chứng nhân quả.
- Bỏ hay tổng quát hóa nơi sinh làm **tăng** ρ RA: +4,50 điểm ở e = mid, và +17,33 / +18,00 điểm ở e = high (seed 4242). Bỏ dự án hay tách khóa dự án cũng làm tăng ρ RA và số thuộc tính nhạy cảm bị lộ. Seed 7 có cùng chiều.

### Đề xuất xếp hạng và chế độ tham lam

Danh sách đề xuất dùng mục đích "Phân tích nguồn nhân lực" với mọi truy vấn nghiệp vụ trong plan.
- Đề xuất bỏ hẳn bị loại nếu quan hệ đó cần cho một truy vấn đã chốt. Tổng quát hóa chỉ đề xuất cho quan hệ cần giữ.
- Thứ hạng là tỷ lệ Δ vi phạm informative / Δ fact giữ nguyên, lấy từ ablation:
  1. Tách khóa dự án và khách hàng (−10 vi phạm, −2,83% fact)
  2. Bỏ chức danh (−13, −5,68%)
  3. Tổng quát hóa năm vào làm (−6, −5,68%)
  4. Bỏ trường (−5, −5,68%)
  5. Bỏ nơi sinh (−4, −5,68%)
  6. Tổng quát hóa kỹ năng (−21, −30,80%)

**Duyệt trên giao diện.** Steward chọn đề xuất 1 ở màn hình 05, duyệt và kiểm toán lại. Kết quả trước → sau:

| Chỉ số | Trước | Sau |
| --- | ---: | ---: |
| Vi phạm strict | 405 | 397 |
| Vi phạm informative | 386 | 376 |
| ρ RA | 28,17% | 29,67% |
| Thuộc tính nhạy cảm lộ qua RA | 215 | 228 |
| Fact giữ nguyên | 100% | 97,17% |

Cổng từ chối vì chưa đạt hai điều kiện: vi phạm informative và tập ẩn danh nhỏ nhất. Số liệu khớp ablation.

**Chế độ tham lam (chạy offline, seed 4242).** Chế độ này nhận cả sáu đề xuất theo thứ tự, qua 9 lần kiểm toán trong 40 giây. Kết quả trước → sau:

| Chỉ số | Trước | Sau |
| --- | ---: | ---: |
| Vi phạm informative | 386 | 176 |
| Vi phạm strict | 405 | 395 |
| ρ RA | 28,17% | 0% |
| ρ QI | 3,67% | 0% |
| Thuộc tính nhạy cảm lộ qua RA | 215 | 0 |
| Fact giữ nguyên | 100% | 43,63% |
| Sai số truy vấn trung vị | 0% | 100% |

Cổng không đạt cả bốn điều kiện. Thuật toán dừng ở trạng thái "không còn đề xuất làm giảm rủi ro".

**Khuyến nghị ngoài hệ thống.** Hệ thống sinh khuyến nghị theo năm kênh mô phỏng, ví dụ "Hướng dẫn nhân viên rà soát thuộc tính trên hồ sơ nghề nghiệp (277 hồ sơ)". Đây là gợi ý quản trị dựa trên kênh mô phỏng, không phải thay đổi dữ liệu.

## R7 — Tài liệu

- Đã cập nhật `docs/company_v3.md`, `docs/audit_workflow_v3.md` và `README.md`, kể cả lệnh `risk_engine sources` và màn hình "Rủi ro theo nguồn". Tài liệu ghi rõ nghĩa của `IND_` theo từng dataset.
- Bộ test chatbot/Gateway của Phase 6 vẫn qua.

## Phát hiện cần người dùng quyết định

Các điểm dưới đây chưa sửa, vì sửa sẽ đổi ngữ nghĩa cổng phát hành, cách xếp hạng hoặc policy.

1. **Điều kiện tập ẩn danh của cổng không thể đạt sau khi sửa R2.**
   - Cổng lấy |A| nhỏ nhất trên mọi hồ sơ, kể cả |A| = 0. Theo định nghĩa mới, |A| = 0 nghĩa là không có hồ sơ công khai nào tương thích, tức là trường hợp an toàn nhất.
   - Bỏ hay tổng quát hóa chuẩn danh làm |A| nhỏ đi. Sau chế độ tham lam, cả 600 hồ sơ có |A| = 0, nên điều kiện tập ẩn danh trừng phạt chính việc che dữ liệu.
   - `mitigation.propose` đã bỏ qua |A| = 0, còn `release_gate` thì không. Hai chỗ đang không nhất quán.
   - Đề xuất: chỉ xét |A| ≥ 1, hoặc tính |A| = 0 là đạt.
2. **Thứ hạng chỉ dùng Δ vi phạm informative.** Thứ hạng bỏ qua Δρ và Δ lộ thuộc tính. Hệ quả: đề xuất đứng đầu (tách khóa dự án) và "Bỏ nơi sinh" đều làm tăng ρ RA và tăng số thuộc tính nhạy cảm bị lộ, mà đề xuất tách khóa là đề xuất đã được duyệt trên giao diện. Đề xuất: loại hoặc cảnh báo các đề xuất làm tăng ρ của bất kỳ phương pháp nào, hoặc tăng số thuộc tính bị lộ.
3. **Chế độ tham lam không có ràng buộc utility.** Nó nhận mọi bước giảm vi phạm informative, nên utility rơi xuống 43,63% và sai số truy vấn lên 100%. Đề xuất: dừng khi một bước làm hỏng điều kiện utility của cổng mà trước đó đang đạt.
4. **Policy chưa có ngưỡng anchor hiếm.** Code dùng mặc định bậc ≤ 2. Với ngưỡng này, chiến lược D không đổi fact nào ở e = mid và e = high. Thêm khóa vào policy sẽ đổi plan và hash manifest, nên chưa làm.
5. **Hai cách chia năm vào làm khác nhau.** Ablation R8 tổng quát hóa năm vào làm theo khoảng 3 năm, đúng đặc tả. Chiến lược B cũ của Phase 4 (`mitigation.propose`) vẫn dùng khoảng 5 năm.

## Việc làm thêm trong lượt hoàn tất

- Codex dừng sau khi viết xong code R8 và chạy phân tích nguồn, nhưng chưa in lại báo cáo và chưa cập nhật báo cáo này.
- Đã thêm nhãn tiếng Việt cho quan hệ v3 vào `risk_engine/reporting.py`. Trước đó báo cáo hiện ID thô như `remove-age_band` hay `has skill`.
- Đã in lại [HTML/PDF nguồn rủi ro](superseded_full_mask/company_risk_sources_L3.html) từ phiên bản đã kiểm toán lại.

## Kiểm tra lại

```powershell
.\.venv\Scripts\python.exe validate_data.py --seed 4242
.\.venv\Scripts\python.exe validate_data.py --seed 7
.\.venv\Scripts\python.exe -m risk_engine grid --seed 4242
.\.venv\Scripts\python.exe -m risk_engine grid --seed 7
.\.venv\Scripts\python.exe -m risk_engine sources --jobs 4
.\.venv\Scripts\python.exe -m risk_engine rules --seed 4242 --level L3 --exposure mid --k 2
$env:STORAGE_INTEGRATION = '1'
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
$env:MACH_V31_REACT_HTTP = '1'
.\.venv\Scripts\python.exe web/build.py --test
.\.venv\Scripts\python.exe -m risk_engine workflow --pdf
```

**Kết quả test.**
- Python: 100 ca, 99 qua, 1 bỏ qua vì thiếu fixture trình diễn FB15k.
- Frontend: 27/27 ca qua, kể cả ca tích hợp HTTP duyệt đề xuất R8 và kiểm toán lại. Build thành công.
- Ca `MACH_V31_REACT_HTTP` cần web và evaluator đang chạy. [Hướng dẫn khởi động](../../docs/audit_workflow_v3.md).

**FB15k.** Năm hash SHA-256 của `data/demo/corpora/*/summary.json` khớp bảng trong Phase 0.

**Đang dừng chờ xác nhận.**
