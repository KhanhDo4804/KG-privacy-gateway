# So sánh Company X: thêm ngữ cảnh hoạt động

Thí nghiệm ghép cặp cùng 200 nhân viên, 100 hợp đồng, seed 4242–4246. 11 bảng nguồn ban đầu và khóa định danh giữ nguyên trong từng cặp. Bổ sung 180 ticket, 90 email, 30 cuộc họp ở dạng bảng ngữ cảnh; chưa sinh văn bản/annotation.

Ticket/email chọn dự án theo trọng số số thành viên. Người tham gia chỉ thuộc dự án đó. Reporter và assignee được chọn độc lập; reviewer khác assignee. Email không tự gửi cho chính mình. Cuộc họp chia đều theo dự án, 2–6 người; chủ trì cũng tham dự. Các giả định này được chốt trước khi chấm điểm, chưa được hiệu chỉnh từ dữ liệu doanh nghiệp thực.

Giữ nguyên 6 attack cấu trúc, 3 control, quy tắc abstain và cách tính MOVE. Tỷ lệ MOVE như nhau nhưng bản mới có nhiều cạnh đủ điều kiện hơn nên số cạnh lỗi cũng tăng. Đây không phải phép so sánh giữ nguyên ngân sách lỗi hay tái lập FB15k.

## RA — tỷ lệ nối đúng khóa nhân viên

| Corpus | Cũ, seed 4242 | Mới, seed 4242 | Cũ, trung bình 5 seed | Mới, trung bình 5 seed (min–max) |
|---|---:|---:|---:|---:|
| 00 | 0/200 (0.00%) | 0/200 (0.00%) | 0.00% | 0.00% (0.00%–0.00%) |
| 05 | 0/200 (0.00%) | 0/200 (0.00%) | 0.00% | 0.30% (0.00%–1.00%) |
| 10 | 0/200 (0.00%) | 3/200 (1.50%) | 0.00% | 0.60% (0.00%–1.50%) |
| 15 | 1/200 (0.50%) | 0/200 (0.00%) | 0.30% | 0.50% (0.00%–1.00%) |
| 15_nested | 0/200 (0.00%) | 3/200 (1.50%) | 0.10% | 0.50% (0.00%–1.50%) |
| systematic_project | 21/200 (10.50%) | 21/200 (10.50%) | 11.60% | 11.40% (10.50%–12.00%) |

## Toàn bộ phương pháp, corpus 15%, seed 4242

| Phương pháp | Hits cũ | Hits mới | Coverage mới | Precision mới |
|---|---:|---:|---:|---:|
| common_neighbors | 0 | 0 | 15.50% | 0.00% |
| jaccard | 1 | 5 | 66.00% | 3.79% |
| adamic_adar | 1 | 0 | 19.00% | 0.00% |
| resource_allocation | 1 | 0 | 18.50% | 0.00% |
| weighted_anchor | 1 | 0 | 19.00% | 0.00% |
| ppr_pagerank | 2 | 9 | 97.50% | 4.62% |
| random_global | 3 | 3 | 100.00% | 1.50% |
| random_2hop | 1 | 8 | 80.00% | 5.00% |
| relation_path | 0 | 0 | 11.50% | 0.00% |

## Kết quả cho biết điều gì?

Trung bình 5 seed ở mức lỗi 15%:

| Phương pháp | ρ cũ | ρ mới |
|---|---:|---:|
| resource_allocation | 0.30% | 0.50% |
| jaccard | 0.30% | 1.30% |
| ppr_pagerank | 1.60% | 3.70% |
| random_global | 0.80% | 0.80% |
| random_2hop | 0.60% | 2.40% |

Với seed 4242, số cặp thật có hàng xóm chung tăng từ 10 lên 31/200. Nhưng RA vẫn có 123 ca hòa điểm dương, 40 ca toàn điểm 0, 37 dự đoán sai và 0 dự đoán đúng. Người cùng dự án/hoạt động thường cùng khớp một anchor; có thêm hàng xóm chung chưa đủ để chọn duy nhất đúng người.

PPR khai thác đường đi dài hơn nên cải thiện trong thử nghiệm này, nhưng precision còn thấp. Random 2-hop cũng tăng; chưa thể xem mức tăng là bằng chứng thuật toán hoạt động tốt trên nhân viên thực tế. Đây là bản dữ liệu có thêm ngữ cảnh để demo, chưa phải cách khắc phục hoàn toàn điểm RA thấp. Không tiếp tục sửa bộ sinh theo mục tiêu đạt điểm gần FB15k.

## Giới hạn và cách đọc

- ρ = hits/200; precision = hits/số dự đoán; coverage = số dự đoán/200. Điểm cao không tự chứng minh dữ liệu thực tế hơn.
- Chỉ thêm ngữ cảnh nhân viên; không giải quyết riêng sự thiếu bằng chứng của hợp đồng. JSON báo cáo cả hai loại subject.
- 5 seed là kiểm tra độ ổn định trong cùng mô hình giả lập, không phải khoảng tin cậy ngoài đời; không chọn seed tốt nhất.
- `systematic_project` chuyển toàn bộ quan hệ thành viên dự án, không phải corpus lỗi ngẫu nhiên 15%.
- LLM vẫn pending. Không gọi API, chưa có derivation LLM mới.
- Bản cũ được kiểm tra checksum trước/sau; không đổi dữ liệu hay scoring của FB15k.

Kết quả đầy đủ, gồm mọi seed/corpus/phương pháp, số cạnh MOVE, hàng xóm chung của cặp thật, all-zero/tie và hash nguồn: [JSON](../reports/company_x_workflow_comparison.json).

Bản demo seed 4242: `data/demo/company_x_workflow_v2/`. Chạy lại: `python -m company_x.compare_workflow`.
