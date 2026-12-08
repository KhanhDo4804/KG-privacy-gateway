# Phase UI — Làm lại web từ đầu, màn đầu tiên: "Luồng bài báo" (FB15k-237) với Reagraph

Ngày 08/12/2026. **File chỉ đọc**: không chỉnh sửa file này. Ghi nhận xét, mâu thuẫn và đề xuất vào
`reports/ui/phase_UI<n>.md` (một file cho mỗi Phase con).

Đây là **thay đổi yêu cầu từ người dùng** về giao diện. Không đổi dữ liệu, kết quả hay cách chấm của
FB15k-237 (`fb15k_demo/`, `data/demo/corpora/`). Mọi số trên màn hình phải đến từ chính code chấm hiện có.

Làm **lần lượt UI0 → UI0b → UI1 → … → UI5, dừng chờ xác nhận sau mỗi Phase con**. Xem mục 8 (bổ sung sau UI0).

## 1. Quyết định đã chốt với người dùng

| Mục | Quyết định |
|---|---|
| Thư viện đồ thị | **Reagraph** (WebGL, 2D và 3D), chuyển 2D ↔ 3D ngay trên màn hình |
| Giao diện ngoài đồ thị | **Mantine** (AppShell, Stepper, Table, Card, Badge, SegmentedControl…) |
| Vị trí | **Thay hẳn `web/`**. Trước khi xóa, tạo git tag `web-v1-before-rebuild` để lấy lại giao diện cũ khi cần |
| Phạm vi lần này | **Chỉ một màn: "Luồng bài báo"** trên FB15k-237. Các màn Audit, Explorer, Công ty Minh Hòa chưa làm lại |
| Nguồn số liệu cho animation | **Trace do Python tính sẵn** bằng đúng logic `fb15k_demo/baselines.py`; frontend chỉ phát lại |
| Toàn cảnh dữ liệu | **Có**: đồ thị 3D mẫu vài nghìn node, cần đo hiệu năng |

## 2. Luồng màn hình (6 bước)

Bố cục: Stepper dọc bên trái; khung đồ thị lớn ở giữa (nền tối); bảng điều khiển bên phải (giải thích
ngắn, bảng xếp hạng trực tiếp, nút điều khiển); thanh thời gian (scrubber) dưới khung đồ thị ở bước 5.

| Bước | Trên đồ thị | Tương tác |
|---|---|---|
| 1. Toàn cảnh dữ liệu | Mẫu FB15k-237 dạng 3D, màu theo loại node (`masked_person`, `person`, `entity`); nhãn ghi rõ "mẫu N node, không phải toàn bộ" | Xoay, phóng to; chọn một ca để vào bước 2 |
| 2. Bản phát hành hai khóa (corpus `00`) | Vùng lân cận của mã `MASK_` đã chọn: chỉ có cạnh nhạy cảm | Di chuột lên cạnh xem tên quan hệ; nút "Góc nhìn bên phát hành" (mục 4.3) hiện thêm node `IND_` thật và vùng fact thường của người đó |
| 3. Over-masking | Thanh trượt `00 → 05 → 10 → 15` (và `15_nested`): cạnh thường xuất hiện thêm trên `MASK_` theo đúng dữ liệu công khai của từng corpus, tô đỏ. Ở góc nhìn bên phát hành: cạnh "bay" từ `IND_` sang `MASK_`, anchor chung sáng lên thành cầu nối | Kéo thanh trượt, phát lại |
| 4. Góc nhìn kẻ tấn công | Chỉ còn `MASK_`, các anchor và ứng viên `IND_`; không có đáp án | Chọn corpus |
| 5. Chạy thuật toán | Chọn 1 trong 9 thuật toán; animation chạy trên đồ thị theo trace (mục 3.2), bảng xếp hạng cập nhật theo từng bước | Phát/dừng, bước tới/lùi, tốc độ 0,5×–4×, kéo scrubber; bấm anchor xem đóng góp; di chuột lên ứng viên xem điểm và phần đóng góp |
| 6. Kết quả | Top-1, margin, số ứng viên hòa điểm; hòa hoặc không có điểm dương thì ghi "không dự đoán"; nút "Hiện đáp án" (mục 4.3); bảng ρ của 9 thuật toán trên corpus đang xem lấy từ `summary.json` | So sánh 9 thuật toán trên cùng ca |

Animation từng thuật toán (bước 5):

- **Common Neighbors**: duyệt anchor theo đúng thứ tự `sorted(neighbors)`; anchor nhấp nháy, cạnh tới ứng viên
  sáng, ứng viên +1.
- **Jaccard**: như CN, sau đó bước chuẩn hóa: kích thước ứng viên co theo mẫu số
  `|N(target)| + deg(candidate) − shared`.
- **Adamic–Adar / Resource Allocation**: kích thước và độ sáng anchor theo trọng số `aa_weights` / `ra_weights`.
  Anchor bậc cao mờ, anchor hiếm sáng. Đây là điểm cần nhìn thấy rõ nhất.
- **Weighted Anchor / Relation Path**: duyệt `incident_edges` theo đúng thứ tự; tô theo quan hệ, hiện `idf`.
- **PPR**: 15 khung hình, mỗi khung là vector sau một vòng lặp; độ sáng node theo khối lượng PPR. Nếu
  Reagraph cho phép thêm đối tượng three.js, có thể thêm hạt chạy dọc cạnh; nếu không, chỉ dùng độ sáng.
- **Ngẫu nhiên toàn cục / 2 bước**: hiệu ứng quay số, dừng đúng `prediction` đã ghi trong `attacks.jsonl`.
  Ghi rõ xác suất chọn trúng `1/population`.

Ngôn ngữ hình ảnh: nền khung đồ thị tối; `MASK_` tím, `IND_` xanh lơ, entity xám xanh, cạnh nhạy cảm hổ phách,
cạnh bị MOVE đỏ, anchor đang xét vàng. Một bảng chú giải cố định góc khung đồ thị. Giao diện tiếng Việt.

## 3. Dữ liệu trace (offline, Python)

### 3.1 Lệnh và đầu ra

Thêm lệnh `paper-flow` vào `code.py` (gọi module mới `fb15k_demo/paper_flow.py`):

```powershell
.\.venv\Scripts\python.exe code.py paper-flow            # ca chọn sẵn + toàn cảnh
.\.venv\Scripts\python.exe code.py paper-flow --corpus 15 --target MASK_xxxx   # thêm một ca
```

| Đầu ra | Vùng | Nội dung |
|---|---|---|
| `data/demo/paper_flow/manifest.json` | public | Danh sách ca, quy tắc chọn, SHA-256 của từng trace và của corpus/attacks dùng để sinh |
| `data/demo/paper_flow/overview.json` | public | Mẫu toàn cảnh (mục 3.4) |
| `data/demo/paper_flow/<corpus>/<target>.json` | public | Trace của một ca (mục 3.2) |
| `data/private/paper_flow/<corpus>/<target>.json` | private | Góc nhìn bên phát hành và đáp án (mục 3.3) |

Sinh theo seed 4242, tái lập từng byte (chạy hai lần cho cùng hash).

### 3.2 Trace công khai

Tính trên corpus private (`data/private/reproduction/...`) bằng `build_graph_structures` của upstream như
`baselines.py`, rồi đổi mã bằng bảng alias như `fb15k_demo/export.py`. Không tự viết lại công thức; tách
phần lặp của `score_subject` thành hàm có ghi lại từng đóng góp, và **`score_subject` hiện tại phải dùng
lại hàm đó** để hai đường tính không thể lệch nhau (kiểm tra bằng cách chạy lại `baselines` cho một corpus
và so hash `attacks.jsonl`).

Khung JSON (Codex có thể đề xuất chỉnh, ghi lý do vào báo cáo):

```json
{
  "schema": "paper_flow_trace/1", "corpus": "15", "target": "MASK_…",
  "demo_corpus_sha256": "…", "attacks_sha256": "…",
  "subgraph": {"nodes": [{"id": "…", "label": "…", "kind": "masked_person|person|entity",
                          "degree": 0, "hub": false}],
               "edges": [{"id": "…", "source": "…", "target": "…", "relation": "…", "sensitive": true}]},
  "evolution": {"00": ["edge ids quanh MASK"], "05": [], "10": [], "15": [], "15_nested": []},
  "methods": {
    "common_neighbors": {"steps": [{"anchor": "…", "weight": 1.0,
                                    "contributions": [{"candidate": "IND_…", "delta": 1.0}],
                                    "hidden": {"count": 0, "total": 0.0}}],
                         "final": {"…": "đúng bản ghi của attacks.jsonl"}},
    "jaccard": {"steps": [], "normalization": [], "final": {}},
    "adamic_adar": {}, "resource_allocation": {}, "weighted_anchor": {}, "relation_path": {},
    "ppr_pagerank": {"alpha": 0.85, "iterations": 15, "frames": [{"iteration": 1, "mass": {}}], "final": {}},
    "random_global": {"population": 4699, "final": {}}, "random_2hop": {"population": 0, "final": {}}
  },
  "display": {"candidate_limit": 0, "hub_degree_threshold": 0}
}
```

- `evolution` lấy từ **dữ liệu công khai** của các corpus (cạnh quanh `MASK_` ở từng corpus), không dùng
  `move_events`.
- **Giới hạn hiển thị**: hiện tất cả ứng viên có điểm nếu ≤ 60; nếu nhiều hơn, hiện hợp các top-10 của
  từng thuật toán cấu trúc. Phần đóng góp cho ứng viên không hiện được gom vào `hidden` (số lượng, tổng).
  Anchor có bậc vượt ngưỡng hiện thành node "hub" kèm số người nối tới. PPR: hiện top-30 `IND_` cùng các
  anchor.
- PPR: lặp đúng như `compute_ppr_vector` (float32, `alpha` 0,85, 15 vòng) và ghi vector sau mỗi vòng cho
  các node hiển thị.
- Trace **không** có đáp án, cờ hit, `move_events`, MID Freebase, mã `IND_#####` gốc hay tên người.

### 3.3 Góc nhìn bên phát hành (private)

Với từng ca: mã `IND_` thật (alias), các cạnh fact thường của người đó ở corpus `00`, và với từng corpus,
cạnh nào được MOVE từ `IND_` sang `MASK_`. Gắn với hash của trace công khai tương ứng.

### 3.4 Mẫu toàn cảnh

Mẫu tất định (seed 4242): vùng lân cận 2 bước của các ca chọn sẵn, các entity bậc cao nhất, rồi bổ sung
ngẫu nhiên tới N node (mặc định 2.500, cấu hình được). Chỉ dùng dữ liệu công khai corpus `15`. Nếu đo ở
UI0 cho thấy Reagraph không đạt ngưỡng hiệu năng (mục 6), tính sẵn tọa độ offline với seed cố định và
giảm N; ghi số đo vào báo cáo.

### 3.5 Chọn ca

Giữ 3 ca của `data/demo/cases.json` (corpus `05`). Thêm 3 ca corpus `15` theo quy tắc cố định ghi trong
manifest. Ghi rõ trên giao diện: "Ca chọn có chủ đích để minh họa, không phải mẫu đại diện".

**Sửa ngày 08/12/2026 (sau UI1):** quy tắc chọn **không được dùng đáp án**. Bản trước ghi "dự đoán đúng";
nếu manifest công khai ghi một ca được chọn vì RA đoán đúng thì dự đoán RA công khai của ca đó trở thành
đáp án, tức là lộ đáp án qua API. Quy tắc mới, chỉ dùng `attacks.jsonl` công khai:

- Chỉ xét ca có 15–60 ứng viên có điểm dương theo Common Neighbors và mã đích có 5–12 láng giềng, để đồ thị
  đủ nội dung mà vẫn đọc được.
- 2 ca Resource Allocation có dự đoán duy nhất với relative margin cao nhất.
- 1 ca Resource Allocation hòa điểm ở top-1 có nhiều ứng viên có điểm nhất.
- Hòa thì lấy mã nhỏ hơn theo thứ tự từ điển.

Ca đó đúng hay sai chỉ biết qua nút "Hiện đáp án" (endpoint trình chiếu cục bộ).

## 4. API (FastAPI, `audit_demo/`)

| Endpoint | Ghi chú |
|---|---|
| `GET /api/paper-flow/cases` | Danh sách ca từ manifest |
| `GET /api/paper-flow/overview` | Mẫu toàn cảnh |
| `GET /api/paper-flow/trace?corpus=&target=` | Trace công khai; kiểm tra hash với manifest, sai thì 503 |
| `POST /api/paper-flow/publisher-view` | Đọc bundle private (mục 3.3). **Chỉ cho trình chiếu cục bộ**: dùng `ensure_local_presentation` như `/api/explorer/reveal`, header `no-store`, ghi audit log không kèm mã ca |

Mục 4.3 trên giao diện (góc nhìn bên phát hành, hiện đáp án) chỉ gọi endpoint cuối. `app.py` phục vụ
web mới; các route `/audit`, `/explorer`, `/company` hiện trang "Màn này đang được làm lại".

## 5. Frontend (`web/` mới)

- React 19 + Vite + TypeScript, Reagraph, Mantine (bản mới nhất tương thích React 19), font Be Vietnam Pro.
  Giữ `web/build.py` và cách build hiện tại.
- **Bộ phát trace** là hàm thuần (reducer): trạng thái tại bước `i` được dựng lại từ `steps[0..i]`, nên
  bước lùi và kéo scrubber luôn đúng. Từ trạng thái sinh ra props cho Reagraph (`actives`, `selections`,
  `fill`/`size` của node và cạnh). Khi đổi màu, kích thước: **vị trí node không được đổi** và mỗi lần
  cập nhật một bước animation ≤ 50 ms trên đồ thị cỡ thật. Cách làm đã chốt sau UI0 ở mục 8.
- Bảng xếp hạng: điểm tích lũy của các ứng viên hiển thị; ở bước cuối phải khớp `final.ranking`.
- Chuyển 2D/3D giữ ca và bước đang xem.

## 6. Các Phase con

| Phase | Việc | Điều kiện xong |
|---|---|---|
| **UI0** | Tạo tag `web-v1-before-rebuild`. Spike nhỏ trong thư mục tạm: Reagraph + Mantine + React 19 cài được; chuyển 2D/3D; đổi `fill`/`size` không chạy lại layout; `onNodeClick`, hover; khả năng thêm đối tượng three.js; đo hiệu năng toàn cảnh 1.000 / 2.500 / 5.000 node | Báo cáo: phiên bản thư viện, tính năng có/không, số đo (FPS khi xoay, thời gian layout, máy đo). Chưa xóa web cũ |
| **UI1** | `fb15k_demo/paper_flow.py`, lệnh `paper-flow`, dữ liệu mục 3 | Test Python: trace khớp `attacks.jsonl` cho mọi ca và mọi thuật toán; khung PPR cuối khớp `compute_ppr_vector`; chạy lại `baselines` cho ra cùng hash; quét riêng tư trace công khai; sinh hai lần cùng hash |
| **UI2** | API mục 4 | Test: hash sai → 503; `publisher-view` từ địa chỉ không cục bộ → bị chặn; trace không có trường đáp án |
| **UI3** | Xóa web cũ, dựng web mới: AppShell, route, bước 1–4 | Build và test frontend chạy được; route cũ hiện trang "đang làm lại" |
| **UI4** | Bước 5–6: bộ phát trace, 9 animation, bảng xếp hạng, kết quả, hiện đáp án | Vitest cho reducer: điểm tích lũy ở mọi bước bằng tổng tiền tố, bước cuối khớp `final`; test component với Reagraph được mock (jsdom không có WebGL) |
| **UI5** | Hoàn thiện: màu, chú giải, chữ trên máy chiếu, đo hiệu năng lại trên máy demo, cập nhật `README.md` và `web/README.md` | Báo cáo có ảnh chụp từng bước và số đo |

Ngưỡng hiệu năng trên máy demo: xoay 3D ≥ 30 FPS; layout ban đầu bước 1 ≤ 5 giây; cập nhật một bước animation
≤ 50 ms. Reagraph dùng WebGL; nếu FPS thấp, kiểm tra `chrome://gpu` (tăng tốc phần cứng) trước khi giảm số node.

## 7. Không được làm

- Không đổi `score_subject`, `rank_scores`, corpus hay `attacks.jsonl` theo hướng làm thay đổi kết quả.
- Không đưa đáp án, `move_events`, bảng alias hay dữ liệu private vào trace công khai, API thường, bundle
  frontend hoặc test fixture công khai.
- Không tự tính lại thuật toán bằng JavaScript; frontend chỉ phát lại trace.
- Score và margin không phải xác suất; giao diện không được gọi chúng là "xác suất".

## 8. Bổ sung sau UI0 (08/12/2026)

UI0 cho thấy Reagraph 4.32.0 dựng lại force layout (200 vòng) mỗi khi mảng `nodes` đổi, kể cả chỉ đổi
`fill`; tọa độ cuối giống hệt nhưng tốn khoảng 25 ms trên 32 node. Từ nay:

- **Bố cục tính một lần rồi cố định.** Mỗi đồ thị (vùng lân cận một ca, mẫu toàn cảnh) có tọa độ 2D và 3D
  tính một lần, lưu theo hash dữ liệu. Khi hiển thị dùng `layoutType="custom"` với
  `layoutOverrides.getNodePosition` trả về tọa độ đã lưu. Đổi màu, kích thước chỉ còn là tra tọa độ.
- **Nếu cách trên vẫn trượt** (vị trí đổi hoặc > 50 ms mỗi bước): chuyển sang giữ nguyên mảng `nodes` và
  vẽ node bằng mesh tùy biến đọc trạng thái animation từ store riêng.
- **UI0b** chèn trước UI1: thử hai cách trên theo thứ tự, đo riêng `fill` và `size` trên đồ thị 32 node và
  khoảng 150 node, rồi mới chạy benchmark toàn cảnh 1.000 / 2.500 / 5.000 node với tọa độ cố định. Đo trong
  cửa sổ Chrome thật (không headless), trên cả GPU Intel Iris Xe và NVIDIA RTX A2000. Thời gian tính tọa độ
  ban đầu ghi riêng với FPS khi xoay.

### 8.1 Quyết định sau UI0b (08/12/2026)

Theo `reports/ui/phase_UI0b.md`:

- **Animation dùng cách B**: mảng `nodes`/`edges` giữ nguyên tham chiếu suốt phiên xem một ca; màu, kích
  thước đọc từ store riêng; tọa độ cố định qua `layoutType="custom"`. Cách A và force-directed bị loại
  (A vượt 50 ms trên 150 node; force-directed 150–210 ms và đổi tọa độ khi đổi kích thước).
- **Toàn cảnh 1.000 node** với tọa độ tính sẵn (khoảng 34 FPS trên cả Iris Xe và RTX A2000). FPS gần như
  không đổi giữa hai GPU, nên giới hạn nằm ở CPU và số lượng mesh, không phải GPU. Không tăng số node nếu
  chưa có phép đo mới.
- **Cạnh chưa được kiểm tra.** UI0b mới đo đổi màu, kích thước của node. Việc đầu tiên của UI3 (trước khi
  dựng màn hình): thử làm sáng cạnh mà không dựng lại graph, theo thứ tự (1) props `actives`/`selections`
  của Reagraph trên ID cạnh, (2) lớp phủ three.js vẽ cạnh đang sáng bằng tọa độ cố định. Đo trên vùng 150
  node, đổi đồng thời 1, 20 và 100 cạnh; ngưỡng như node. Nếu cả hai trượt thì dừng và báo.
- **Một bước trace đổi nhiều node và cạnh cùng lúc** (ví dụ anchor phổ biến nối nhiều ứng viên): mọi thay
  đổi của một bước phải được gom vào cùng một khung hình. UI4 đo lại với trace thật: bước lớn nhất của mỗi
  ca ≤ 50 ms.
- UI5 đo lại toàn cảnh ở chế độ toàn màn hình trên máy chiếu hoặc màn hình 1920 × 1080, có bật nhãn khi di chuột.

### 8.2 Thu hẹp phạm vi sau UI1 (08/12/2026)

Các phần sau **bỏ khỏi Phase UI**. Mục này thay cho các chỗ tương ứng ở mục 2, 3.1, 3.3, 4 và 6:

- Không có tùy chọn `--target` cho mã bất kỳ. Chỉ sinh trace cho tập ca cố định ở mục 3.5.
- Không có bundle private ở mục 3.3 và không có endpoint `POST /api/paper-flow/publisher-view`.
- Bước 2–3 chỉ dùng dữ liệu công khai: các cạnh quanh `MASK_` qua từng corpus (trường `evolution`). Không có
  cảnh cạnh "bay" từ node `IND_` thật sang `MASK_`.
- Nút "Hiện đáp án" ở bước 6 gọi **endpoint đã có** `POST /api/explorer/reveal` (chỉ trình chiếu cục bộ),
  không sửa endpoint đó và không thêm đường đọc đáp án mới.

Phần còn lại của trace (đóng góp theo cặp anchor–ứng viên, khối lượng PPR theo node, vùng hiển thị) chỉ là
các tổng trung gian của chính phép tính mà `baselines.py` đã chạy cho cả 2.836 hồ sơ, tính trên dữ liệu
công khai và **không dùng đáp án**. Nó không thêm khả năng tấn công nào so với `attacks.jsonl` hiện có, chỉ
cho phép vẽ lại phép tính từng bước cho sáu ca minh họa.

### 8.3 Bước 6 khi đáp án nằm ngoài vùng hiển thị (08/12/2026, sau UI2)

UI2 cho thấy ở 2/6 ca (`ra_margin_1`, `ra_margin_2`), mã trong `identified` của reveal không thuộc vùng
hiển thị. Không mở rộng vùng hiển thị và không thêm node theo đáp án. Bước 6 xử lý như sau:

- Nếu mã đúng có trong đồ thị: tô node đó và đánh dấu trên bảng xếp hạng của từng thuật toán.
- Nếu không: bảng kết quả ghi "Ứng viên đúng nằm ngoài vùng đang hiển thị: không nằm trong các ứng viên có
  anchor chung được hiển thị, cũng không thuộc top-30 PPR". Kèm một dòng giải thích: điểm cao và margin lớn
  không phải xác suất đúng; thuật toán có thể rất chắc chắn mà vẫn sai.
- Giao diện không tự kết luận lý do cụ thể (ví dụ "không có anchor chung") nếu chưa kiểm tra được bằng dữ
  liệu công khai trong trace.
