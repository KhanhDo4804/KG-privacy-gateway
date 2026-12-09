# Phase UI4 · Bước 5–6 của Luồng bài báo

Ngày 08/12/2026, nhánh `ui-rebuild`. Phần này do Claude viết sau khi Codex hết quota, nối tiếp UI3. Mục "Chạy trên máy demo" ở cuối ghi kết quả chạy thật; các mục khác ghi kiểm tra trong môi trường riêng của Claude.

## Thay đổi

| Tệp | Nội dung |
|---|---|
| `web/src/player.ts` (mới) | Bộ phát trace dạng hàm thuần: số bước, điểm tích lũy theo tổng tiền tố delta, phần ẩn, xếp hạng (điểm giảm dần, hòa theo mã tăng dần), khung hình cho bước 5–6 |
| `web/src/Algorithms.tsx` (mới) | Bảng điều khiển bước 5 (chọn thuật toán, công thức, phát/dừng, tiến/lùi, tốc độ 0,5×–4×, thanh kéo, thẻ bước hiện tại, bảng xếp hạng, kết quả chính thức) và bước 6 (bảng 9 thuật toán, ρ toàn corpus, nút hiện đáp án) |
| `web/src/App.tsx` | Thêm bước 5–6, trạng thái phát, gọi `/api/paper-flow/metrics` lấy ρ cho 9 thuật toán (một lần gọi), gọi `POST /api/explorer/reveal` (không sửa endpoint), xóa đáp án khi đổi ca |
| `audit_demo/paper_flow.py` | Endpoint mới `GET /api/paper-flow/metrics?corpus=`: đọc `data/demo/corpora/<corpus>/summary.json` đã ghim SHA-256, chỉ trả `rho`, `hits`, `subjects` cho corpus có ca trong manifest |
| `tests/test_paper_flow_api.py` | Test endpoint trên: đúng số liệu, không lộ trường thừa, 404 với corpus ngoài bản phát hành, 503 khi tệp bị sửa |
| `web/src/model.ts` | Kiểu dữ liệu cho `methods` của trace và kiểu `Frame` chung |
| `web/src/Scene.tsx` | Node đọc màu, kích thước từ `Frame` (vẫn là cách B). Camera chỉ căn lại khi tập node hiển thị đổi, nên bước animation không làm mất góc xoay của người xem |
| `web/src/styles.css` | Giao diện bước 5–6; cột phải cuộn riêng trên màn rộng; Stepper di động 6 cột |
| `web/src/player.test.tsx` (mới), `web/src/App.test.tsx` | 5 test cho bộ phát, 1 test luồng bước 5–6 với Reagraph mock |

Bước 6 xử lý đáp án nằm ngoài vùng hiển thị theo mục 8.3 của đặc tả. Giao diện ghi "Score và margin không phải xác suất" ở cả hai bước.

## Đã kiểm tra trong môi trường của Claude

- Phát lại trên **6 trace thật × 9 thuật toán**: ở bước cuối, điểm của mọi ứng viên trong top-5 chính thức khớp `final.ranking` (sai số 1e-9, PPR 1e-6). Dự đoán duy nhất khớp `final.prediction`. Mọi ứng viên trong top-5 chính thức đều nằm trong vùng hiển thị. Mỗi khung hình có đúng một màu cho mỗi cạnh.
- 5 test của `player.test.tsx` đạt (chạy bằng bộ giả lập `describe/it/expect` tối giản, không phải Vitest).
- Kiểm tra kiểu TypeScript với type thật của React 19 và khai báo tạm cho Mantine, Reagraph, three, Vitest. Chỉ còn hai lỗi do khai báo tạm gán `any`.
- Chạy giao diện trong Chromium với Mantine, Reagraph giả lập và dữ liệu trace thật: đi qua bước 5–6, tiến/lùi, đổi thuật toán, phát PPR, bảng 9 dòng, hiện đáp án trong và ngoài vùng hiển thị, đổi ca xóa đáp án. Không có lỗi console.

## Chạy trên máy demo (lần 1)

- `python web/build.py --test`: `tsc --noEmit` và `vite build` qua; Vitest 11/11 test đạt (6 của `App.test.tsx`, 5 của `player.test.tsx`).
- `python -m unittest discover -s tests -v` với `STORAGE_INTEGRATION=1`: 124 test, đạt, 1 bỏ qua.
- Mở `/paper` trong trình duyệt tích hợp, khung 1600 × 900, ca `high_margin_1`:
  - Bước 5, RA và PPR ở cả 2D và 3D: anchor, ứng viên vừa được cộng, người dẫn đầu và cạnh PPR tô đúng; kéo xoay 3D được.
  - Ở bước cuối, người dẫn đầu khớp dòng "Kết quả chính thức" với RA, PPR, Jaccard, WA. Rel. Path hiện "Không dự đoán: 5 ứng viên hòa".
  - Thời gian JavaScript cho một lần bấm "Tiến một bước" (React cập nhật xong, chưa tính khung WebGL): trung vị 1,4–3,7 ms, lớn nhất 8,3 ms (RA). Khung trình duyệt đang ẩn nên chưa đo được thời gian vẽ.

**Lỗi tìm thấy và đã sửa:**

1. **Bước 6 làm treo máy chủ.** Bản đầu gọi `/api/audit` chín lần song song để lấy ρ. Mỗi lần gọi nạp lại cả corpus từ Neo4j và PostgreSQL rồi tính lại mọi dòng (2.836 subject), nên chín lần gọi cùng lúc chiếm hết máy chủ: cột ρ hiện "…" mãi, sau đó cả `/api/paper-flow/cases` cũng không trả lời. Sửa bằng endpoint `/api/paper-flow/metrics` ở trên. Số liệu lấy từ cùng tệp `summary.json` mà `/api/audit` dùng làm `metrics.rho`.
2. **Cột phải quá hẹp ở bước 5–6** (272 px ở khung 1600 px; bảng 9 thuật toán bị cắt chữ ở hầu hết các ô). Ở bước 5–6, trên màn rộng hơn 1080 px, cột phải giờ rộng `clamp(300px, 24vw, 420px)`. Các bố cục hẹp giữ nguyên.

## Chạy trên máy demo (lần 2, sau khi sửa)

- `python web/build.py --test`: qua; Vitest 11/11.
- `python -m unittest tests.test_paper_flow_api tests.test_paper_flow -v`: 10/10 đạt, gồm test mới của `/api/paper-flow/metrics`.
- Bước 6 ở khung 1920 × 1080: `/api/paper-flow/metrics` trả trong 6 ms; cột ρ có số cho cả corpus 05 và 15; cột phải rộng 420 px, không ô nào bị cắt chữ, kể cả khi có thêm cột "Đúng?".
- Nút "Hiện đáp án": ca `high_margin_1` cho AA, RA, WA đúng; Jaccard, PPR, hai phương pháp ngẫu nhiên sai; CN và Rel. Path hòa nên để "—". Đổi sang ca `ra_tie_max` thì đáp án cũ bị xóa, bảng quay về 4 cột. Không có lỗi console.

**Lỗi thứ ba: lần hiện đáp án đầu tiên của mỗi corpus chờ khoảng 30–60 giây.** `POST /api/explorer/reveal` gọi `service.explorer`, và lần đầu dùng một corpus máy chủ phải nạp cả đồ thị FB15k từ Neo4j. Đã đo: nạp nguội corpus 15 qua `/api/explorer` mất 30 giây; sau đó hiện đáp án cho ca `ra_tie_max` mất 0,8 giây, và cho một ca khác cùng corpus 05 mất 0,65 giây. Không sửa endpoint. Thay vào đó thêm `python -m audit_demo.warm` (`audit_demo/warm.py`): chạy sau khi bật máy chủ để nạp sẵn mọi corpus có trong manifest (hiện là 05 và 15). Lệnh chỉ gọi endpoint công khai và bỏ qua nội dung trả về. Bộ đệm của dịch vụ giữ tối đa 3 corpus, đủ cho 2 corpus này nếu không mở màn khác trong lúc trình chiếu.

## Còn lại cho UI5

1. Đo thời gian vẽ một bước khi khung trình duyệt đang hiện (≤ 50 ms theo mục 8.1). Phần JavaScript đã đo ở trên.
2. Chụp ảnh bước 5–6 ở 1920 × 1080, nhãn khi rê chuột, rà lại toàn màn hình.
3. Thêm `python -m audit_demo.warm` vào danh sách chuẩn bị trước buổi demo.
