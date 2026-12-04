# Thiết kế: xác định node cho `feat/entity`

> **Đã thay thế (04/12/2026).** Phân loại 10 loại node, mức bằng chứng, luật, LLM và UI trong tài liệu này không còn dùng. Node của bản ghi nay chỉ có `Person` và `Other`; xem [thiết kế trích node người](2026-12-04-person-node-design.md). Giữ lại làm lịch sử.

Ngày: 03/12/2026. Trạng thái: **đã duyệt** ngày 03/12/2026. Căn cứ: [TASK_SPLIT.md](../../../TASK_SPLIT.md), [báo cáo kiểm tra data](../../report/branch_B_domain_audit.md).

Chỗ ghi "(đề xuất)" là quyết định do người viết đặt, đã được duyệt cùng bản thiết kế.

**Đã bổ sung** bằng [UI test, LLM qua 9router, model trên RTX 4050](2026-12-03-node-identification-ui-llm-design.md); chỗ khác nhau thì bản bổ sung thắng.

## 1. Mục đích

Xác định node từ `branch_B.jsonl` **chính xác nhất có thể trước khi làm relation**. Node sai loại làm cạnh bị loại nhầm ở bước kiểm; node gộp nhầm làm cạnh gắn sai đối tượng.

Mỗi bản ghi đã là một ứng viên node. Việc phải làm là xác định **loại** và **danh tính** (bản ghi nào là cùng một đối tượng). NER chỉ là một tín hiệu: vùng có khả năng là người chỉ chiếm 41,6% bản ghi.

Data được cấp chỉ là phần rất nhỏ của dữ liệu đầy đủ, nên không bước nào được gọi LLM cho từng bản ghi. Luật và model nhỏ vẫn tốn máy tăng theo số bản ghi; công gán nhãn thì tăng theo số tầng (6.5), không theo số bản ghi, miễn data mới có phân bố tương tự.

## 2. Mục tiêu và giới hạn

**Mục tiêu**
- Mọi bản ghi thuộc đúng một node, có loại.
- Node ghi **đã chốt** đạt độ đúng loại tối thiểu 98% (định nghĩa ở 6.5). Phép gộp đã áp dụng cũng đạt 98%.
- Hậu kiểm tự động: phân tầng, phát hiện mâu thuẫn, chặn gộp sai.
- Chạy được trên máy không GPU và máy có RTX 4050 6 GB.

**Không làm**
- Trích quan hệ.
- `entity link` (cần `edges.jsonl` của `feat/relation`, thiết kế riêng sau).
- Gộp với dữ liệu domain E, G.
- Bắt 100% node phải đạt mức đã chốt.
- Nhận phản hồi từ relation (cạnh vi phạm loại đưa bản ghi vào hàng chờ xét): làm cùng `entity link`.

**Phải tránh**
- Gộp hai đối tượng khác nhau. Thà để trùng còn hơn gộp nhầm.
- Gắn "đã chốt" khi chưa đo bằng nhãn. Các tín hiệu khớp nhau **chưa phải** bằng chứng là đúng.
- Sửa data đầu vào.

## 3. Ràng buộc

- `out/id_map.jsonl` đúng 111.335 dòng. `nodes.jsonl` không có loại `unknown`: mọi loại phải khai trong `ontology/node_types.yaml`, tổng `record_count` bằng 111.335.
- `node_id` là `record_id` nhỏ nhất trong nhóm gộp.
- Giữ giao diện `python3 -m src.entity build --data --path-groups --record-flags --ontology --out`; được thêm tùy chọn.
- Chạy lại cùng input ra cùng output.
- Sửa `contract/` qua PR riêng vào `main`, hai nhánh còn lại duyệt.
- (đề xuất) Phần node **không gửi dữ liệu ra API ngoài**: data có thông tin người thật và chưa có xác nhận được phép.

## 4. Số đo làm căn cứ

Đo bằng script thử tạm ngày 03/12/2026, luật còn thô. Đây là số để định hướng, không phải kết quả đánh giá.

| Đo gì | Kết quả |
|---|---|
| Vùng có khả năng là người (nhóm người nổi tiếng hoặc `dang = Danh nhân`) | 46.270 bản ghi |
| Trong đó: từ 2 tín hiệu rẻ cùng nói là người / chỉ 1 / mâu thuẫn | 32.727 / 13.046 / 497 |
| NER trên tên đồng ý là người (mẫu 1.500): tầng 2 tín hiệu / tầng 1 tín hiệu | 987/1.058 (93%) / 190/426 (45%) |
| 3 nhóm trường (26.267 bản ghi): có từ 2 tín hiệu rẻ | 26.187 |
| Tách tên người trên 20 câu, 29 tên, đáp án do người viết gán | NlpHUST electra 28/29; GLiNER multi 27/29 |
| Cặp `g500k_hold` có mô tả giống hệt | 9.842 |
| Gộp thô theo tên bỏ ngoặc trong cùng nhóm: cụm trường phổ thông khác nhau ở phần ngoặc | 4.923/4.948 |

Lỗi đã gặp khi thử, phải có test: "Đoàn", "Trường" vừa là họ hoặc tên người vừa là từ mở đầu tên tổ chức ("Trường Vũ", "Trường Giang" bị báo mâu thuẫn). Nhóm người nổi tiếng còn chứa ban nhạc, tổ chức, cảnh có nhiều người, vai trò chung.

## 5. Các hướng đã xét

| Hướng | Đánh đổi |
|---|---|
| A. Suy loại thẳng từ cây taxonomy | Rẻ nhất, nhưng nhóm bị lẫn loại và không có cách biết đúng bao nhiêu |
| B. Cho model đọc mọi bản ghi để định loại | Tốn máy theo số bản ghi; NER chỉ biết người, tổ chức, địa danh; ở tầng ít tín hiệu NER chỉ đồng ý 45% |
| **C. Nhiều tín hiệu rẻ, model chỉ cho phần chưa chắc, chứng nhận từng tầng bằng nhãn (đã chọn)** | Đo được độ đúng; đổi lại tốn công gán nhãn và một phần node chỉ ở mức tạm |

## 6. Thiết kế

### 6.1. Loại node (đề xuất)

| Loại | Là gì | Ví dụ trong data |
|---|---|---|
| `Person` | Một người cụ thể | Cao Thị Ngọc Dung; "Phạm Nhật Vượng tại sự kiện VinFast" |
| `PeopleGroup` | Cộng đồng, nhóm người, vai trò chung không chỉ ai cụ thể | Người Xtiêng Bù Đek; "Ca sĩ đờn ca tài tử" |
| `School` | Cơ sở giáo dục | Trường THPT Phù Cừ (Hưng Yên) |
| `Organization` | Ban nhạc, nhóm, đội, cơ quan, đơn vị, hội, quỹ | Bức Tường (ban nhạc rock) |
| `Company` | Doanh nghiệp | Các dòng trong `record_flags.csv` |
| `Event` | Sự kiện, vụ việc cụ thể có tên | Đám cưới Trấn Thành và Hari Won |
| `Activity` | Hoạt động, tập tục, nghi lễ, cảnh sinh hoạt | Phơi đồ ngoài ban công |
| `Artifact` | Vật phẩm, trang phục, dụng cụ, sản phẩm | Áo tơi (áo mưa lá) |
| `Work` | Tác phẩm, tiết mục, thể loại biểu diễn | Chèo Lưu Bình - Dương Lễ |
| `Place` | Địa điểm, công trình | Cầu bộ hành Ngã Tư Sở (Hà Nội) |

(đề xuất) Bản ghi nói về **đúng một người có tên**, kể cả dạng chú thích ảnh, là `Person`. Cảnh có nhiều người hoặc không có tên riêng là `Activity` (hoặc `PeopleGroup` nếu chỉ một nhóm người).

`Company`, `Event` chuyển vào `node_types.yaml`, giữ `domain` như đang khai ở `mention_types.yaml`; `feat/relation` bỏ hai loại này khỏi `mention_types.yaml`.

### 6.2. Luồng

```
bản ghi
  ▼ chuẩn hóa tên
  ▼ tín hiệu rẻ (mọi bản ghi)
  ▼ xếp mức bằng chứng
        ├─ đủ tín hiệu ─────────────────────┐
        └─ ít tín hiệu / mâu thuẫn ─▶ model ┤
  ▼ xếp tầng (loại, mức) ◀──────────────────┘
  ▼ tầng đã chứng nhận ≥98% ─▶ đã chốt;  còn lại ─▶ tạm + hàng chờ xét
  ▼ gộp trùng (chỉ luật gộp đã chứng nhận, có luật chặn)
  ▼ nodes.jsonl, id_map.jsonl
```

### 6.3. Chuẩn hóa tên

NFC, gộp khoảng trắng. Theo cờ `name_noise`: bỏ ghi chú biên tập, sửa ký tự Cyrillic, chữ lặp, mã số; tên gốc giữ trong `aliases`. Chức danh ở đầu tên (NSND, NSƯT, BTV, GS, TS, Thầy, Nghệ sĩ…) chỉ bỏ **khi so khớp**, không bỏ khỏi tên node.

### 6.4. Tín hiệu và mức bằng chứng

| Tín hiệu | Nguồn | Ghi chú |
|---|---|---|
| `override` | `record_flags.csv`: cột `node_type`; cờ `composite_name` → `Person` (mục 2.12 của TASK_SPLIT) | Thắng mọi tín hiệu khác |
| `group` | `path_groups.csv`, cột `node_type` | Loại mặc định; điền đủ 230 dòng, người duyệt |
| `dang` | `attrs.dang` | (đề xuất) Chỉ dùng Danh nhân → `Person`, Pháp nhân → `School`, Danh thức → `Artifact`. Hai giá trị còn lại lẫn loại |
| `name` | Mẫu tên | Từ mở đầu tổ chức, trường phải đi với từ chỉ loại để không bắt nhầm tên người |
| `desc` | Câu đầu mô tả | "(sinh …", "là một ca sĩ", "là một ban nhạc"… Không dùng mô tả của bản ghi cờ `name_description_mismatch` |
| `ner` (model) | Tên đã chuẩn hóa | Chỉ chạy cho bản ghi chưa đạt E2. Chỉ phát tín hiệu khi một thực thể phủ từ 80% tên: người → `Person`; tổ chức → hợp với `School`, `Organization`, `Company`; địa danh → `Place`. Không thấy thực thể thì không có tín hiệu |
| `cls` (model) | Tên và câu đầu mô tả; các lựa chọn đưa cho model là các loại ở 6.1 | Chỉ chạy cho bản ghi chưa đạt E2 |

| Mức | Điều kiện |
|---|---|
| E1 | Có `override` |
| E2 | `group` và ít nhất một tín hiệu rẻ khác cùng loại, không mâu thuẫn |
| E3 | `group` và ít nhất một tín hiệu model cùng loại, không mâu thuẫn |
| E4 | Chỉ có `group` |
| C | Có tín hiệu mâu thuẫn |

Mức C: (đề xuất) lấy loại của `group`, trừ khi `desc` và `name` cùng chỉ một loại khác. Kết quả model trên bản ghi mức C chỉ ghi vào `type_signals` để người xét tham khảo, không đổi loại hay mức. Bản ghi E4 mà model chỉ loại khác `group` thì chuyển thành C. Mức C **không bao giờ được chốt**; muốn chốt phải sửa luật để bản ghi chuyển mức, hoặc thêm vào `record_flags.csv`.

`path`, `dang` có thể sinh từ cùng một quy trình nhập liệu nên không độc lập. Vì vậy mức chỉ dùng để **chia tầng**, còn độ đúng do nhãn quyết định.

### 6.5. Chứng nhận 98%

**Nhãn** là đáp án đúng do một người ghi sau khi tự đọc bản ghi (tên, mô tả, `path`), dùng để đo máy làm đúng bao nhiêu. Có hai loại: nhãn loại (bản ghi này là loại node nào) và nhãn cặp (hai bản ghi có chỉ cùng một đối tượng không). Loại node do luật hay model gán **không phải** nhãn. Trong nhãn loại, `same_entity_as` chỉ ghi bản ghi người gán đã xem và xác nhận; để trống không có nghĩa là không có bản trùng.

- **Tầng** = (loại node, mức bằng chứng). Node đã chốt khi tầng của nó được chứng nhận. Không lấy trung bình giữa các tầng.
- (đề xuất) **Đạt** khi cận dưới một phía 95% (Clopper-Pearson) của độ đúng ≥ 98%. Cỡ mẫu tối thiểu:

| Số lỗi trong mẫu | 0 | 1 | 2 | 3 |
|---|---:|---:|---:|---:|
| Cỡ mẫu tối thiểu | 149 | 236 | 313 | 386 |

- (đề xuất) Cỡ mẫu **chốt trước khi chấm**; không chấm thêm cho đến khi đạt, vì làm vậy tăng khả năng đạt oan. Cỡ tối thiểu rất dễ trượt dù tầng thật sự tốt:

| Cỡ mẫu (số lỗi cho phép) | 149 (0) | 236 (1) | 313 (2) | 456 (4) |
|---|---:|---:|---:|---:|
| Khả năng đạt khi độ đúng thật là 99% | 22% | 32% | 39% | 52% |
| Khả năng đạt khi độ đúng thật là 99,5% | 47% | 67% | 79% | 92% |

  Mặc định lấy 313 nhãn cho mỗi tầng lớn.
- Tầng ít hơn 149 bản ghi: gán nhãn toàn bộ, đạt khi tỉ lệ đúng ≥ 98%.
- Tầng E1 (101 bản ghi) cũng phải chứng nhận.
- Mẫu lấy ngẫu nhiên có seed trong tầng. Nhãn do người trong team gán; model và LLM không được làm đáp án.
- **Tách mẫu sửa luật và mẫu chứng nhận.** `eval/entity/dev_labels.jsonl` để sửa luật; `eval/entity/labels.jsonl` để chứng nhận, và phải phủ mọi loại node kể cả loại chưa chốt. Sửa luật sau khi chấm thì phải lấy mẫu chứng nhận mới.
- Nhãn cặp cho luật gộp ghi ở `eval/entity/merge_labels.jsonl` (`record_id_a`, `record_id_b`, `same`, `labeler`) vì cần cả cặp "không cùng"; cặp cùng đối tượng chép thêm vào `same_entity_as`.
- Kết quả chứng nhận ghi ở `src/entity/certified.yaml`: tầng, cỡ mẫu, số lỗi, cận dưới, phiên bản luật và model. Đổi luật hoặc model của tầng nào thì tầng đó mất chứng nhận.

Với hai tầng lớn nhất (`School`-E2 và `Person`-E2, khoảng 59.000 bản ghi, 53%), cần tối thiểu khoảng 300 nhãn, theo mặc định trên là 626. Ngoài ra: bốn tầng E1 gán toàn bộ 101 bản ghi; mỗi tầng khác cần thêm ít nhất 149 (hoặc toàn bộ nếu nhỏ hơn); ba luật gộp cần ít nhất 447 cặp; chưa kể nhãn sửa luật. Team xác nhận gán được 626 nhãn cho hai tầng lớn. Tầng có đạt hay không **chưa biết** cho đến khi gán nhãn.

### 6.6. Gộp trùng

Mỗi luật gộp được chứng nhận riêng như một tầng, nhãn tính trên **cặp**. Luật chưa chứng nhận thì không gộp, cặp ứng viên đưa vào hàng chờ.

| Luật | Bằng chứng dương |
|---|---|
| M1 | Cặp `g500k_hold` và mô tả giống hệt |
| M2 | Cùng tên chuẩn hóa, cùng `path` đầy đủ, mô tả khác rỗng và giống hệt |
| M3 | Cùng tên gốc, cùng nhóm lá, phần ghi chú trong tên bản ghi này xuất hiện trong mô tả bản ghi kia (ví dụ "(Vingroup)") |

Trùng tên đơn thuần **không** đủ để gộp.

**Luật chặn, áp dụng trước mọi luật gộp** (kiểm cả nhóm sau khi gộp bắc cầu):
- khác loại node;
- khác năm sinh trích từ mô tả;
- trường có địa điểm trong tên khác nhau;
- một bên có cờ `test_record`;
- bản ghi mà `description` và `attrs.description` nói hai năm sinh khác nhau (ví dụ `9b7acd12`) không được gộp.

Mô tả của bản ghi cờ `name_description_mismatch` không dùng làm bằng chứng gộp.

(đề xuất) Node gộp lấy tên đã chuẩn hóa ngắn nhất trong các bản ghi có mô tả (không bản nào có thì trong cả nhóm; bằng nhau lấy `record_id` nhỏ hơn). Tên khác, `aliases` và `attrs.aka` vào `aliases`. Node gộp chỉ `confirmed` khi mọi thành viên đã chốt; `type_level` lấy mức yếu nhất.

### 6.7. Đầu ra

| File | Nội dung |
|---|---|
| `ontology/node_types.yaml` | `record_count` (tổng 111.335), `path_groups`, `example_record_ids` cập nhật theo output của `build` |
| `out/nodes.jsonl` | `attributes.type_status` = `confirmed` hoặc `tentative`; `attributes.type_level`; `attributes.type_signals` |
| `out/id_map.jsonl` | `method` = `identity` (bản ghi không gộp và bản ghi đại diện: `confidence` 1.0) hoặc `rule`. Dòng gộp: `confidence` là cận dưới của luật gộp, `reason` ghi mã luật và bằng chứng. `flags` gồm mọi cờ đã khai, thêm `type_conflict` cho mức C |
| `out/entity/review.jsonl` | Bản ghi mức C, cặp gộp chưa được áp dụng |
| `out/entity/strata.json` | Số bản ghi mỗi tầng, tỉ lệ đã chốt |

Không đổi schema nào trong `contract/`.

Lệnh thêm: `python3 -m src.entity sample` (lấy mẫu theo tầng) và `python3 -m src.entity score` (tính cận dưới, ghi `certified.yaml` và `out/reports/entity.json` với các chỉ số ở mục 3.1 của TASK_SPLIT; độ đúng nối mention bổ sung khi làm `entity link`). `build` thêm `--device auto|cpu|cuda`, `--cache`, `--no-model`.

### 6.8. Model và hai máy

| | Máy A | Máy B |
|---|---|---|
| Phần cứng | 16 nhân CPU, 15 GB RAM, không GPU | RTX 4050, 6 GB VRAM |
| Việc | Chạy luật toàn bộ, model cho phần cần | Chạy model theo lô, đo tốc độ và bộ nhớ |

- (đề xuất) Model mặc định cho `ner` và `cls`: `urchade/gliner_multi-v2.1` (Apache-2.0, revision `443d26d6`). `NlpHUST/ner-vietnamese-electra-base` (revision `0292941f`) chạy so sánh; trang model không ghi giấy phép nên chưa đưa vào bản bàn giao.
- Chỉ tải trọng số `safetensors`, không bật `trust_remote_code`. Ghim phiên bản thư viện. Bản đã chạy thử: torch 2.15.0 (CPU), transformers 5.22.2, gliner 0.2.30; GLiNER cần thêm `sentencepiece`, `tiktoken`, `protobuf`.
- Kết quả model lưu cache theo (model, revision, hash đầu vào), chép được giữa hai máy. Cùng cache thì hai máy phải ra `nodes.jsonl`, `id_map.jsonl` giống hệt.
- Cách dùng `cls` (phân loại theo tên loại) **chưa được thử**; 20 câu đã thử chỉ đo việc tách tên. Đợt 3 đo trên mẫu sửa luật trước khi chứng nhận E3.
- (đề xuất) Điểm model cách ngưỡng dưới 0,05 coi như không có tín hiệu, để giảm lệch giữa CPU và GPU. Đo số bản ghi lệch khi hai máy chạy không dùng chung cache.
- `--no-model` vẫn ra output hợp lệ (bản ghi cần model ở mức tạm), để Docker của `feat/graph-query` không bắt buộc tải model.
- Tốc độ đo trên máy A với câu văn: NlpHUST khoảng 0,05 giây, GLiNER khoảng 0,17 giây mỗi câu. Máy B chưa đo.
- LLM chạy cục bộ trên máy B để xử mức C: chỉ là thử nghiệm sau, không thuộc bản này.

## 7. Phụ thuộc và PR

1. PR `contract/`: `validate.py` đọc `node_type` trong `record_flags.csv` ở bước 2 (mục 2.12 của TASK_SPLIT). **Làm trước.**
2. PR `contract/` kèm `ontology/node_types.yaml`: điền `path_groups.csv`. Hai file phải vào cùng nhau vì test `contract/` yêu cầu.
3. `feat/relation`: bỏ `Company`, `Event` khỏi `mention_types.yaml`; thống nhất 10 tên loại trước khi khai quan hệ.
4. PR `contract/`: thêm cờ `name_description_mismatch` cho `851f68f2`, `b18fe317`, `92f9522e`, `a40418e2`, `f1573c48` (hồ sơ ca sĩ, nhà văn nhưng mô tả là đảo, sông).

## 8. Thứ tự làm

| Đợt | Nội dung | Xong khi |
|---|---|---|
| 0 | PR 1; chốt loại node; điền `path_groups.csv` | Test `contract/` đạt, đã vào `main` |
| 1 | Chuẩn hóa, tín hiệu rẻ, `build` ra output hợp lệ (mọi node tạm, chưa gộp), `sample`, `score` | `contract.check --dir out --data data/branch_B.jsonl` đạt; có báo cáo tầng. Giao sớm cho hai nhánh kia |
| 2 | Chứng nhận `School`-E2, `Person`-E2 | Có nhãn và kết quả đạt hoặc không đạt |
| 3 | Tín hiệu model, chạy trên cả hai máy, chứng nhận E3 | Số đo tốc độ, độ lệch giữa hai máy, độ đúng từng tầng |
| 4 | Gộp trùng, chứng nhận M1–M3 | Luật được áp dụng đều đạt 98% |
| 5 | Các tầng còn lại theo thứ tự số bản ghi; `docs/ontology/nodes.md`, `docs/report/entity.md` | Báo cáo ghi rõ tầng nào đã chốt, tầng nào còn tạm |

## 9. Tiêu chí nghiệm thu

- `id_map.jsonl` 111.335 dòng; các lệnh `contract.check` của `feat/entity` (mục 3 của TASK_SPLIT) không thoát 1.
- Mọi node `confirmed` thuộc tầng có trong `certified.yaml` với cận dưới ≥ 98% (hoặc đã gán nhãn toàn bộ).
- Mọi phép gộp thuộc luật đã chứng nhận và qua hết luật chặn.
- Chạy lại cùng input và cache ra output giống hệt, trên cả hai máy.
- Báo cáo tỉ lệ node đã chốt theo từng loại. Không đặt chỉ tiêu tối thiểu.

## 10. Để người lập trình quyết

Biểu thức cụ thể của tín hiệu `name`, `desc`; danh sách chức danh; cách diễn đạt tên loại khi đưa cho model; ngưỡng điểm của từng model (chọn trên mẫu sửa luật); kích thước lô; định dạng phiếu gán nhãn (miễn chuyển được sang schema `entity_label`); cách tính phiên bản luật; thuộc tính node ngoài ba trường trạng thái ở 6.7; tham số của `sample` và `score`; loại mặc định cho các nhóm taxonomy lẫn loại và nhóm không có `path` (người trong team duyệt cùng cả bảng).
