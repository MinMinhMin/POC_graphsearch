# Gom node người: kế hoạch triển khai

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Gom node `Person` trong `out/` thành "người" bằng bộ mã hóa đánh dấu tên tinh chỉnh trên Wikipedia tiếng Việt, rồi gom cụm.

**Architecture:** Mỗi node được viết thành một đoạn có đánh dấu tên; bộ mã hóa cho một vector; cặp ứng viên là hàng xóm gần nhất và cùng dòng; gom average linkage. Wikipedia chỉ để dạy và đo, được đổi sang đúng dạng node của `out/`.

**Tech Stack:** Python 3.12, `numpy 2.5.5`, `torch 2.15.0`, `transformers 5.22.2`, `huggingface_hub` (đều đã cài); thư viện chuẩn cho XML, bz2. Không thêm thư viện.

**Spec:** [docs/superpowers/specs/2026-12-05-person-grouping-design.md](../specs/2026-12-05-person-grouping-design.md)

## Global Constraints

- Khi gom chỉ đọc `out/nodes.jsonl`, `out/id_map.jsonl`. Không LLM. Không ghi thông tin về người ngoài tên.
- Không có luật nối tên, luật cấm theo họ tên hay năm sinh. Chỉ hai trường hợp không đem so (`name_only`, `test_record`).
- Từ khóa vai diễn chỉ dùng khi chuẩn bị dữ liệu dạy.
- Cùng input, cùng mô hình thì output giống hệt từng byte.
- Mô hình: `intfloat/multilingual-e5-base`, revision `d128750597153bb5987e10b1c3493a34e5a4502a`, chỉ `model.safetensors`, `local_files_only=True`, `trust_remote_code=False`.
- Dump: `https://dumps.wikimedia.org/viwiki/20261201/viwiki-20261201-pages-articles.xml.bz2`, 1.172.940.880 byte, SHA-1 `d0b4849bfc788fb144d90d95a09858eb7940dc7e`. Để trong thư mục riêng `data/external/viwiki-20261201/` (`data/` không vào git). Request không kèm thông tin cá nhân.
- Máy: RTX 4050 6 GB.
- Chữ cho người dùng bằng tiếng Việt dễ hiểu, theo lối `src/entity/`.
- Chỉ commit khi chủ repo yêu cầu (bước "Commit" trong kế hoạch này được bỏ).

## Review Focus

- Một tên xuất hiện hai lần trong một câu, hoặc hai vị trí chồng nhau: đánh dấu không làm hỏng câu.
- Người có hàng nghìn lần nhắc (như "Hồ Chí Minh"): không lấn át dữ liệu dạy và đo.
- Liên kết qua trang đổi hướng, có `#mục`, chữ đầu viết thường: vẫn về đúng một người.
- Một chuỗi tên trong một đoạn trỏ tới hai người: bỏ node đó, không gán nhầm.
- Input rỗng, một node, toàn `name_only`: gom cụm trả về từng node đứng một mình, không lỗi.

## Cấu trúc file

| File | Việc |
|---|---|
| `src/entity/grouping/inputs.py` | Node `out/` thành `Item` và đoạn văn đánh dấu (spec 8.1, 8.5) |
| `src/entity/grouping/cluster.py` | Hàng xóm, cặp ứng viên, gom cụm, gợi ý (8.3, 8.4) |
| `src/entity/grouping/metrics.py` | Số đo (13.1) |
| `src/entity/grouping/wikitext.py` | Một trang wikitext thành đoạn văn, liên kết, tên in đậm (11) |
| `src/entity/grouping/wiki.py` | Đọc dump, dựng "dòng", node, nhãn, chia tập, mẫu 50 cặp; lệnh `wiki` |
| `src/entity/grouping/encoder.py` | Bộ mã hóa có `[M] … [/M]` (8.2) |
| `src/entity/grouping/train.py`, `evaluate.py` | Dạy, đo, cổng (12, 13) |
| `src/entity/grouping/run.py` | Gom `out/`, ghi 4 file (9) |
| `src/entity/tests/test_group_*.py`, `test_wikitext.py`, `test_wiki.py` | Test |

Test chạy bằng `.venv/bin/python -m unittest discover -s src/entity/tests -t .`; mỗi task chạy riêng file của mình trước rồi chạy cả bộ.

---

### Task 1: Đầu vào bộ mã hóa

**Files:** Create `src/entity/grouping/__init__.py`, `src/entity/grouping/inputs.py`; Test `src/entity/tests/test_group_inputs.py`

**Interfaces — Produces:**
- `Item(node_id: str, record_id: str, name: str, title: str, others: tuple[str, ...], sentences: tuple[tuple[str, tuple[tuple[int, int], ...]], ...], status: str)`; `status` là `""`, `"name_only"` hoặc `"test_record"`.
- `items(nodes: list[dict], id_rows: list[dict]) -> list[Item]`: chỉ node `Person`, sắp theo `node_id`.
- `render(item: Item) -> str`; hằng `OPEN = "[M]"`, `CLOSE = "[/M]"`.
- `marked(sentence: str, spans) -> str`.

- [ ] **Step 1: Test.** Các ca:
  - `render` của node "Trần Nhân Tông" trong dòng "Huyền Quang" (cùng dòng "Huyền Quang", "Lý Tái Đạo") bằng đúng `[M] Trần Nhân Tông [/M] | Tiêu đề: Huyền Quang | Cùng dòng: Huyền Quang, Lý Tái Đạo | Sau này từ chức đi tu, theo [M] Trần Nhân Tông [/M] lên Trúc Lâm.`
  - Node không có câu, không có người cùng dòng: `[M] A [/M] | Tiêu đề: B`.
  - Hai lần nhắc trong một câu được đánh dấu cả hai, câu chỉ viết một lần; hai vị trí chồng nhau chỉ giữ vị trí đầu.
  - Mention `field == "canonical_name"` không thành câu; `attrs.description` có thành câu.
  - `name_only` khi không câu, không người khác, `ids.normalize_name(title) == ids.normalize_name(name)`; có người khác hoặc tiêu đề khác thì `""`; cờ `test_record` thì `"test_record"`.
  - Node `Other` không có mặt; người cùng dòng không gồm chính nó, đã sắp, không lặp.
- [ ] **Step 2: Chạy, thấy fail** (`ImportError`).
- [ ] **Step 3: Viết `inputs.py`.**
- [ ] **Step 4: Chạy, thấy pass.**
- [ ] **Step 5: Kiểm trên `out/`:** `items(...)` cho 49.866 item, 8.054 `name_only`, 0 `test_record`.

### Task 2: Cặp ứng viên và gom cụm

**Files:** Create `src/entity/grouping/cluster.py`; Test `src/entity/tests/test_group_cluster.py`

**Interfaces — Produces** (vector đã chuẩn hóa độ dài 1, `np.ndarray (n, d)`; nhãn cụm là chỉ số nhỏ nhất trong cụm):
- `neighbours(vectors, k: int, device: str = "cpu", block: int = 2048) -> np.ndarray (n, min(k, n-1))`, không gồm chính nó, bằng điểm lấy chỉ số nhỏ.
- `candidate_pairs(vectors, records: list[str], k: int = 50, device="cpu") -> np.ndarray (m, 2)`, `i < j`, đã sắp, không lặp.
- `agglomerate(vectors, pairs, threshold: float) -> np.ndarray (n,)`.
- `suggestions(vectors, pairs, labels, low: float, threshold: float) -> list[tuple[int, int, float]]`.
- `member_scores(vectors, labels) -> list[float | None]`.

- [ ] **Step 1: Test.** Vector 2 chiều dựng bằng góc:
  - Chuỗi bắc cầu A–B 0°–30°, B–C 30°–60°, ngưỡng 0,8: chỉ hai node gộp, node thứ ba riêng (trung bình với cặp đã gộp dưới ngưỡng).
  - Hai nhóm giống hệt nhưng không có cặp ứng viên nối: không gộp.
  - Điểm trung bình tính cả cặp không phải ứng viên (dựng ví dụ cặp ứng duy nhất đạt ngưỡng nhưng trung bình không đạt).
  - Đảo thứ tự mảng `pairs` cho cùng nhãn; bằng điểm gộp cặp chỉ số nhỏ trước.
  - `suggestions`: hai cụm cuối có cặp ứng viên, trung bình trong `[low, threshold)`.
  - `n = 0`, `n = 1`, `pairs` rỗng: từng node một cụm, `member_scores` là `None`.
  - `candidate_pairs`: cặp cùng dòng có mặt dù ngoài `k` hàng xóm.
- [ ] **Step 2: Chạy, thấy fail.**
- [ ] **Step 3: Viết `cluster.py`.** Heap các cặp nhóm kề nhau có điểm ≥ ngưỡng; điểm = `S_a·S_b / (n_a n_b)` với `S` là tổng vector (float64); mục cũ trong heap bỏ bằng số phiên bản; sau khi gộp tính lại điểm với mọi nhóm kề.
- [ ] **Step 4: Chạy, thấy pass.**
- [ ] **Step 5: Đo thời gian** với 50.000 vector ngẫu nhiên 768 chiều, `k = 50`, trên GPU; ghi số.

### Task 3: Số đo

**Files:** Create `src/entity/grouping/metrics.py`; Test `src/entity/tests/test_group_metrics.py`

**Interfaces — Consumes:** `Item`. **Produces** (`truth[i] = (người: str, vai: bool)`):
- `same(truth_a, truth_b) -> bool | None`: cùng người và cùng không phải vai → `True`; hai vai → `None` (không tính); còn lại `False`.
- `pair_groups(a: Item, b: Item) -> set[str]`: một trong `same_record`, `same_name_other_record`, `different_name` (theo `ids.normalize_name`), thêm `missing_sentence` nếu một bên không có câu.
- `pair_report(items, truth, labels) -> dict[str, dict]` khóa `all` và từng nhóm: `precision`, `recall`, `true_positive`, `predicted`, `actual`; mẫu số 0 thì `None`.
- `bcubed(truth, labels) -> tuple[float, float]`.
- `candidate_ceiling(truth, pairs: np.ndarray) -> float | None`: phần cặp cùng người nối trực tiếp bằng cặp ứng viên.
- `role_merge_rate(truth, labels) -> float | None`: trong các cặp (vai, không vai) của cùng người, phần bị gộp.

- [ ] **Step 1: Test** bằng ví dụ 5 node tính tay: đúng, phủ, B³, nhóm, vai.
- [ ] **Step 2–4:** fail → viết → pass.

### Task 4: Đọc wikitext

**Files:** Create `src/entity/grouping/wikitext.py`; Test `src/entity/tests/test_wikitext.py`

**Interfaces — Produces:**
- `Paragraph(text: str, links: tuple[tuple[int, int, str], ...], bold: tuple[tuple[int, int], ...])`; `links` là `(đầu, cuối, tiêu đề đích đã chuẩn)`.
- `paragraphs(wikitext: str) -> list[Paragraph]`: chữ thường, đã bỏ chú thích, `<ref>`, bản mẫu `{{…}}` lồng nhau, bảng `{|…|}`, tập tin, thể loại, tiêu đề mục, dòng danh sách (`* # : ;`), thẻ HTML; giải mã thực thể HTML; NFC.
- `target_title(raw: str) -> str`: bỏ `#mục`, `_` thành khoảng trắng, viết hoa chữ đầu, NFC.
- `redirect_target(wikitext: str) -> str | None` (`#REDIRECT`, `#đổi`).
- `is_person(wikitext: str) -> bool`: có thể loại năm sinh, năm mất hoặc người còn sống, hoặc mẫu `{{Thời gian sống}}`.

- [ ] **Step 1: Test:** liên kết có và không có nhãn; bản mẫu lồng nhau chứa liên kết bị bỏ; `[[Tập tin:…|chú thích [[A]]]]` bị bỏ; bảng bị bỏ; vị trí liên kết trỏ đúng chữ trong `text`; in đậm `'''A'''` cho vị trí đúng, dấu nháy biến mất; `[[nguyễn A#Tiểu sử|ông]]` cho đích `Nguyễn A`; thể loại "Sinh năm 1990", "Mất năm 1969", "Nhân vật còn sống" là người, "Sinh vật" không.
- [ ] **Step 2–4:** fail → viết → pass.

### Task 5: Node Wikipedia, nhãn, chia tập, mẫu 50 cặp

**Files:** Create `src/entity/grouping/wiki.py`; Modify `src/entity/__main__.py`; Test `src/entity/tests/test_wiki.py`

**Interfaces — Consumes:** `wikitext.*`, `inputs.Item`, `src.entity.text.sentences`. **Produces:**
- `pages(path) -> Iterator[tuple[str, str | None, str]]` (tiêu đề, đích đổi hướng, wikitext), chỉ namespace 0, đọc bz2 theo dòng.
- `person_index(pages) -> tuple[set[str], dict[str, str]]` (trang người, đổi hướng đã theo hết chuỗi).
- `rows(title, wikitext, persons, redirects) -> list[list[tuple[Item, str, bool]]]` (item, người đích, là vai). Mỗi đoạn là một dòng: mọi liên kết tới người; đoạn đầu của trang người thêm tên in đậm và tiêu đề (bỏ phần trong ngoặc) với đích là chính trang. Các lần nhắc cùng chuỗi tên là một node; câu của node là mọi câu trong đoạn có chuỗi đó theo ranh giới từ; chuỗi trỏ tới hai người thì bỏ node. `record_id = "<tiêu đề>#<số đoạn>"`, `node_id = record_id + "~p<n>"`, tiêu đề dòng = tiêu đề trang.
- `is_role(paragraph_text: str, start: int) -> bool`: ngay trước vị trí là "vai", "vai diễn", "đóng vai", "thủ vai", "trong vai", "vào vai", "hóa thân (thành)", cho phép chen tối đa hai từ xưng hô (vua, chúa, bà, ông, cô, chị, anh, nàng, chàng, công chúa, hoàng hậu, thái hậu, nhân vật); "vai trò" không tính.
- `split_of(person: str) -> str`: băm SHA-1 của tiêu đề bỏ ngoặc, `ids.normalize_name`; `train` 80, `val` 10, `test` 10.
- Mỗi người giữ tối đa `PER_PERSON = 50` node (chọn theo băm của `node_id`).
- `build(dump, out_dir) -> dict` ghi `<out_dir>/nodes.{train,val,test}.jsonl` và `summary.json`: số trang người, đổi hướng, node, người, người có ≥ 2 dòng, số cặp mỗi loại ở spec 11.
- `sample_pairs(nodes, seed=1) -> list[...]` 50 cặp: 15 cùng người khác dòng, 10 trùng tên khác người, 10 tên gần khác người, 5 cùng đoạn khác người, 10 vai và người thật; ghi `out/review/wiki_pairs_sample.md`.
- Lệnh `python -m src.entity wiki --dump <file> --out data/wiki [--limit-pages N]`.

- [ ] **Step 1: Test** trên một dump giả vài trang (nén bz2 trong thư mục tạm): đổi hướng theo chuỗi; đoạn đầu cho cặp tên thật, nghệ danh; chuỗi tên trỏ hai người bị bỏ; vai được đánh dấu; "vai trò" không; một người luôn cùng một tập; giới hạn số node mỗi người; hai lần chạy cho file giống hệt.
- [ ] **Step 2–4:** fail → viết → pass.

### Task 6: Chạy trên dump thật — **dừng chờ chủ repo**

- [ ] **Step 1:** Tải dump vào `data/external/viwiki-20261201/`, so SHA-1.
- [ ] **Step 2:** Chạy `wiki --limit-pages 20000`; đọc 20 node, sửa lỗi làm sạch nếu có (thêm test cho mỗi lỗi).
- [ ] **Step 3:** Chạy toàn bộ; ghi thời gian, số liệu `summary.json`.
- [ ] **Step 4:** Kiểm nhận trang người: 30 trang được nhận và 30 trang có bản mẫu thông tin nhân vật nhưng không được nhận; nếu bỏ sót nhiều, báo chủ repo về dump `categorylinks`.
- [ ] **Step 5:** Ghi mẫu 50 cặp. **Cổng 1: chủ repo xem mẫu và đồng ý tin nhãn Wikipedia.** Không làm Task 8 trước đó.

### Task 7: Bộ mã hóa và đo A, B

**Files:** Create `src/entity/grouping/encoder.py`, `evaluate.py`; Modify `__main__.py`; Test `src/entity/tests/test_group_encoder.py` (bộ mã hóa giả)

**Interfaces — Produces:**
- `fetch() -> Path` (revision ghim, chỉ safetensors và file tokenizer).
- `Encoder(mode, directory, device="auto", max_length=256, batch=64)` với `mode` là `mean` (A: trung bình cả đoạn, bỏ dấu đánh dấu), `span` (B: trung bình token của tên), `marked` (C); `encode(items) -> np.ndarray`. Đoạn quá dài cắt bớt câu cuối, luôn giữ câu có đánh dấu đầu tiên.
- `evaluate(items, truth, vectors, k=50) -> dict`: chọn ngưỡng gộp trên `val` (thấp nhất đạt ≥ 95% ở `all` và mọi nhóm), ngưỡng gợi ý (F1 cao nhất, thấp hơn ngưỡng gộp); báo mọi số 13.1 trên `test` khoảng 60.000 node; trần ứng viên của hai cách ở spec 8.3.

- [ ] Test ngưỡng bằng số dựng tay; chạy A, B trên `val`, `test`; ghi bảng vào `docs/report/person-grouping.md`.

### Task 8: Tinh chỉnh C và cổng

**Files:** Create `src/entity/grouping/train.py`; Test `src/entity/tests/test_group_train.py`

- [ ] `batches(nodes, seed)`: mỗi lô có cặp cùng người và cặp khó (trùng tên, tên gần, cùng đoạn, vai); biến thể spec 11 (bỏ câu, rút tên còn tên gọi, thêm bỏ kính ngữ, đổi vị trí dấu thanh, gạch nối, dấu chấm), có test từng biến thể giữ đúng vị trí đánh dấu.
- [ ] Dạy contrastive, 16 bit, tích lũy gradient; lưu `safetensors` kèm revision gốc, ngày dump, seed, tham số vào `out/entity/grouping-model/`.
- [ ] **Cổng 2 (spec 13.3):** C hơn A, B ít nhất 10 điểm độ phủ ở độ đúng ≥ 95%; gộp nhầm vai ≤ 5%. Không đạt 95% thì dừng, báo số.

### Task 9: Gom `out/` và mẫu chấm tay

**Files:** Create `src/entity/grouping/run.py`; Modify `__main__.py`; Test `src/entity/tests/test_group_run.py`

- [ ] Lệnh `group`: ghi `out/persons.jsonl`, `out/membership.jsonl`, `out/suggestions.jsonl`, `out/grouping_summary.json` đúng cột ở spec 9 (`person_id` là `node_id` nhỏ nhất; `name` cách viết nhiều nhất, bằng nhau lấy chuỗi nhỏ nhất; `status` `grouped|single|name_only|test_record`). Test: mỗi node `Person` đúng một dòng; hai lần chạy giống hệt từng byte.
- [ ] Mẫu ~100 cặp (spec 13.4) vào `out/review/`. **Cổng 3: chủ repo chấm**; nhãn người lưu `eval/entity/group_pairs.jsonl`.

### Task 11: Sửa dữ liệu dạy sau cổng 3, dạy lại

Chủ repo chọn hướng này ở cổng 3 (05/12/2026). Làm trước Task 10.

**Files:** Create `src/entity/grouping/rowtitle.py`; Modify `wiki.py`, `metrics.py`, `evaluate.py`, `train.py`; Test `src/entity/tests/`

- [x] `wiki`: tên viết hoa sau từ chỉ vai, không liên kết, không trùng trang người, thành lần nhắc vai (người `vai:<tên chuẩn hóa>`).
- [x] `metrics.same`: hai vai của hai người khác nhau là `False`; thêm phần gộp nhầm vai với vai và phần gộp nhầm cùng dòng.
- [x] `rowtitle`: tiêu đề từ khúc câu thật chứa từ hai tên của đoạn; đổi cả đoạn thành dòng chỉ có tiêu đề.
- [x] `train`: biến thể dòng chỉ có tiêu đề, đổi cả đoạn cùng lúc.
- [x] `evaluate`: đo thêm trên bản dòng chỉ có tiêu đề; ngưỡng gộp và cổng thỏa điều kiện mới (spec 13.3).
- [x] Dựng lại dữ liệu; đo mô hình cũ trên dữ liệu mới (phải thấy lỗi); dạy lại hai biến thể; đo; gom `out/`; so trước và sau trong báo cáo; mẫu chấm mới.

### Task 10: Đổi hợp đồng (spec 10.2)

**Files:** Modify `contract/schemas/edge.schema.json`, `contract/ids.py`, `contract/check.py`, `contract/schemas/` (3 schema mới), `fixtures/`, `TASK_SPLIT.md`; Test `contract/tests/`

- [ ] Đầu quan hệ `{"node_id": ""}`; `resolve_endpoint(endpoint, id_map, mention_map, membership)` đổi node người sang `person_id`; node người trong `graph.json` lấy từ `persons.jsonl` với `attributes` chỉ có `node_ids`; kiểm `node_id` graph bằng `ids.is_node_id_of`; kiểm ba file mới. Mỗi thay đổi một test trước.
