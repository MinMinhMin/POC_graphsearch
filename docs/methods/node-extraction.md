# Tách node: phương pháp

Luồng tách node từ `data/branch_B.jsonl`, trước bước gom. **Mặc định dùng model NlpHUST**; thiết kế ngày 04/12/2026 cho node người, sau đó mở rộng sang tổ chức và địa điểm ([multi-type.md](multi-type.md)). Số đo và so sánh model nằm ở [báo cáo](../reports/node-extraction.md); cách chạy ở [src/entity/README.md](../../src/entity/README.md); bước sau là [gom node](grouping.md).

> **05/12/2026:** data đã bỏ 10.182 bản ghi chép (còn 101.153 bản ghi) và `out/` đã tách lại: **49.866 node `Person`**, 61.127 node `Other`. Các số trong tài liệu này đo ngày 04/12/2026 trên data chưa lọc (111.335 bản ghi); node của các bản ghi được giữ lại không đổi.

## 1. Tóm tắt

| | Kết quả |
|---|--:|
| Bản ghi đầu vào | 111.335 |
| Node tạo ra | 126.338 |
| Node `Person` (mỗi người được nhắc trong một bản ghi) | 63.388 |
| Node `Other` (bản ghi mà tên không có người) | 62.950 |
| Bản ghi tách được ít nhất một người | 48.848 |
| `contract.check` trên `out/` và `ontology/` | 0 lỗi |

Độ đúng do LLM chấm mù (89% node người trỏ đúng người) ở [báo cáo](../reports/node-extraction.md#3-llm-chấm-mù); đó là **đáp án của LLM, không phải nhãn người**.

## 2. Bài toán và phạm vi

**Cần làm:** từ dữ liệu thô, tạo node cho từng **người** được nhắc, để bước gộp rồi bước quan hệ giữa người với người dùng tiếp.

Ví dụ: "Bà Trần Thị Mai 75 tuổi cầu lông Hồ Gươm" là một câu mô tả. Node cần có là người "Trần Thị Mai", không phải cả câu.

| Trong luồng này | Ở bước khác |
|---|---|
| Tách tên người từ tên bản ghi và mô tả | Gom node người trùng: [grouping.md](grouping.md) |
| Một node cho mỗi tên người trong mỗi bản ghi | Quan hệ giữa các node: [src/relation/README.md](../../src/relation/README.md) |
| Bản ghi không có người giữ một node `Other` | Tổ chức, địa điểm: [multi-type.md](multi-type.md) |
| Model chạy trên máy | LLM (chỉ để kiểm), luật phân loại: không dùng để tạo node |

## 3. Vì sao mặc định là NlpHUST

Bốn cách đã được LLM chấm mù trên 300 bản ghi ngẫu nhiên (131 người); bảng đầy đủ ở [báo cáo](../reports/node-extraction.md#32-kết-quả-trên-300-bản-ghi-ngẫu-nhiên-131-người). NlpHUST có ít node rác nhất (11 trên 161 node, so với 28 của GLiNER và 35 của bản kết hợp), tìm được nhiều người nhất (128 trên 131), chạy nhanh nhất (156 giây so với 632 giây của GLiNER, 787 giây của bản kết hợp), cần ít bộ nhớ nhất (VRAM đỉnh 1,5 GB) và đơn giản nhất. Mẫu nhỏ nên NlpHUST và bản kết hợp có lọc vai trò coi như gần ngang nhau.

**Điểm phải giải quyết:** trang model của NlpHUST **không ghi giấy phép**. Cần người quyết trước khi bàn giao hoặc dùng ngoài nghiên cứu.

## 4. Dữ liệu vào

`data/branch_B.jsonl`, mỗi dòng là một bản ghi.

| Trường | Dùng thế nào |
|---|---|
| `canonical_name` | model đọc để tìm người |
| `description`, `attrs.description` | model đọc từng câu; 24.393 bản ghi (21,9%) có mô tả |
| `aliases`, `attrs.aka` | tên khác của bản ghi, gắn vào node người chính |
| `attrs` còn lại (`path`, `dang`, …) | giữ nguyên làm thuộc tính node; model không đọc |
| cờ trong `contract/record_flags.csv` | `name_description_mismatch` (59 bản ghi): không đọc mô tả; `name_noise` (320): dọn tên node `Other` |

## 5. Toàn cảnh luồng

```text
data/branch_B.jsonl  (111.335 bản ghi)
        │  ① chuẩn chữ, cắt mô tả thành câu
        ▼
127.666 đoạn văn khác nhau
        │  ② NlpHUST tìm đoạn tên người
        ▼
83.999 đoạn tên
        │  ③ lọc rác            ④ cùng tên trong một bản ghi tính một người
        ▼
63.388 người
        │  ⑤ dựng node và id_map
        ▼
out/nodes.jsonl (126.338 node) + out/id_map.jsonl (126.338 dòng)
        │  ⑥ contract.check: 0 lỗi
        ▼
   [ bước gộp người trùng — chưa làm ]
```

## 6. Từng bước

### ① Chuẩn bị văn bản (`src/entity/text.py`)

1. Giải mã mã HTML, chuẩn Unicode NFC, gộp khoảng trắng.
2. Tên bản ghi là một đoạn.
3. Mô tả được cắt thành câu, không cắt sau chữ viết tắt (`TP.`, `GS.`, `NSƯT.`…). Câu dài hơn 400 ký tự thì cắt giữa các từ.
4. `attrs.description` giống hệt `description` thì không đọc lại.

| Loại đoạn | Số đoạn |
|---|--:|
| Tên bản ghi | 111.335 |
| Câu trong `description` | 47.148 |
| Câu trong `attrs.description` | 929 |
| Đoạn khác nhau (model chỉ đọc mỗi đoạn một lần) | 127.666 |

### ② NlpHUST tách tên người (`src/entity/models.py`)

| | |
|---|---|
| Model | `NlpHUST/ner-vietnamese-electra-base`, ghim revision `0292941f879a…` |
| Kiểu hoạt động | gán nhãn từng từ theo bộ nhãn cố định (người, tổ chức, địa điểm…) |
| Lấy gì | đoạn nhãn `PERSON`; các mảnh chỉ cách nhau khoảng trắng được nối lại, điểm lấy nhỏ nhất |
| Số đoạn mỗi lô | 32 |
| Trên RTX 4050 Laptop 6 GB | 156 giây, VRAM đỉnh 1.470 MB, RAM đỉnh 1.728 MB |

- Model chạy trong tiến trình riêng; thoát là trả hết VRAM.
- Chỉ tải trọng số `safetensors` và file cấu hình, không chạy code đi kèm model.
- Kết quả thô từng đoạn được lưu ở `out/entity/person/`, đổi luật ở các bước sau không phải chạy lại model.

### ③ Lọc đoạn tên (`src/entity/build.py`)

1. Bỏ dấu câu ở hai đầu.
2. Bỏ đoạn còn dưới 2 ký tự hoặc không có chữ cái.
3. Bỏ đoạn chỉ gồm đại từ, từ xưng hô (ông, bà, anh, chị, cô, chú, bác, em, cụ, bé, cậu, dì, mợ, thím, họ, người, ta, mình, nó, hắn, ngài, chàng, nàng, vị, thầy, ấy, này, đó, kia) hoặc đúng một chức danh trơn ("Hoa hậu", "Nghệ nhân", "NSND"…).

### ④ Gom trong một bản ghi

Cùng một chuỗi tên (không phân biệt hoa thường) gặp nhiều lần trong một bản ghi là **một người**, giữ lại mọi chỗ gặp. Hai cách viết khác nhau (tên và bút danh, tên và tên chữ Hán) vẫn là hai node: việc đó thuộc bước gộp.

| Số đoạn | |
|---|--:|
| NlpHUST trả về | 83.999 |
| Bỏ: chỉ dấu câu hoặc 1 ký tự | 136 |
| Bỏ: đại từ, xưng hô, chức danh trơn | 20 |
| Gom: tên lặp trong cùng bản ghi | 20.455 |
| **Còn lại: người** | **63.388** |

### ⑤ Dựng node và `id_map`

| Trường hợp | Node |
|---|---|
| Mỗi người tách được | một node `Person`, `node_id` = `<record_id>~p<số>`, đánh số theo thứ tự: tên bản ghi trước, rồi mô tả |
| Tên bản ghi **không** có người | thêm một node `Other`, `node_id` = `record_id` (kể cả khi mô tả nhắc người) |

| `role` trong `id_map` | Nghĩa | Số dòng |
|---|---|--:|
| `subject` (node `Other`) | bản ghi nói về thứ không phải người | 62.950 |
| `subject` (node `Person`) | tên bản ghi có đúng một người: bản ghi nói về người đó | 45.730 |
| `mentioned` | người được nhắc trong mô tả, hoặc một trong nhiều người ở tên | 17.658 |

- Tên bản ghi có từ hai người (2.655 bản ghi) thì không node nào là `subject`; quan hệ phải trỏ thẳng `node_id`.
- 62.487 bản ghi không có người nào; 463 bản ghi tên không có người nhưng mô tả có.
- Chỉ node `subject` nhận thêm `aliases`, `attrs.aka` của bản ghi.
- Node `Other` lấy tên bản ghi, có dọn ghi chú biên tập ở bản ghi `name_noise` và áp danh sách sửa chữ `src/entity/name_fixes.csv`.
- `confidence` của node người là điểm cao nhất của model trong các chỗ gặp.
- Mọi node có `type_status: tentative`.

### ⑥ Kiểm

- `contract.check --dir out --data data/branch_B.jsonl`: 0 lỗi, 0 cảnh báo. `contract.check --dir ontology`: 0 lỗi.
- Build lại cùng đầu vào ra file giống hệt từng byte.

## 7. Ba bản ghi đi qua luồng

### 7.1. "Bà Trần Thị Mai 75 tuổi cầu lông Hồ Gươm"

| Bước | Kết quả |
|---|---|
| ① | một đoạn (tên bản ghi); không có mô tả |
| ② | NlpHUST lấy "Trần Thị Mai", điểm 0,9994 |
| ③ ④ | qua lọc |
| ⑤ | một node `Person`, `subject` |

```json
{"node_id": "c87b2075-920b-445f-a12b-321a8d040b37~p1", "node_type": "Person",
 "name": "Trần Thị Mai", "aliases": [],
 "attributes": {"type_status": "tentative", "extracted_by": "nlphust",
   "mentions": [{"field": "canonical_name", "start": 3, "end": 15, "score": 0.9994,
                 "text": "Bà Trần Thị Mai 75 tuổi cầu lông Hồ Gươm"}],
   "record": {"canonical_name": "Bà Trần Thị Mai 75 tuổi cầu lông Hồ Gươm", "aliases": [], "branch": "B", "tier": "T1",
     "path": "B › Người nổi tiếng & nhân vật công chúng › Vận động viên & huấn luyện viên thể thao › VĐV cầu lông, quần vợt & bóng bàn"}},
 "source_ids": ["c87b2075-920b-445f-a12b-321a8d040b37"]}
```

### 7.2. "Đám cưới Trấn Thành và Hari Won"

NlpHUST thấy "Trấn Thành" và "Hari Won" ở tên và trong mô tả. Kết quả: hai node `Person` (`~p1`, `~p2`), mỗi node giữ hai chỗ gặp, cả hai là `mentioned` vì tên có hai người. Không có node cho "đám cưới".

### 7.3. "Trường THPT Cát Bà (Hải Phòng)"

Tên không có người → node `Other` của trường (`subject`). Mô tả có câu "…với thầy Vũ Xuân Nghìn làm quyền hiệu trưởng" → thêm node `Person` "Vũ Xuân Nghìn" (`mentioned`).

## 8. Chỗ sai đã thấy trong output

| Kiểu sai | Ví dụ và số lượng |
|---|---|
| Không phải người (11 trên 161 node trong mẫu LLM chấm) | làng "Đa Sỹ" (10 node trong toàn data), dòng họ "Nguyễn Phúc tộc" (8), hãng "Richard Mille", khoa thi "Tự Đức Kỷ Mão Ân Khoa" |
| Tên trường, công ty, trò chơi, dân tộc | "Trường Lê Lợi" (134 node bắt đầu bằng "Trường", một số là tên thật), "Thành Công Taxi", "Tốc Chiến" (11), "Vân Kiều" (19) |
| Sai ranh giới (6 trên 161 trong mẫu) | "Hoàng Luân Caster", "Vincent Vo bilingual", "Hari Won Trấn Thành" (hai người dính một) |
| Mảnh tên một chữ | 4.249 node một chữ (gồm cả nghệ danh thật) |
| Chữ Cyrillic giống chữ Latin (lỗi từ dữ liệu gốc) | 9 node |

## 9. Độ đúng: đã biết gì, chưa biết gì

**LLM chấm mù** (`python -m src.entity verify`): codex đọc đủ tên, mô tả, tên khác và nhãn phân nhóm của 400 bản ghi mẫu, không thấy kết quả model. Với NlpHUST trên 300 bản ghi ngẫu nhiên: 89% node người trỏ đúng người (cận dưới 95%: 84,6%), 128 trên 131 người được tìm thấy, 295 trên 300 bản ghi đúng loại. Bảng đầy đủ, giới hạn của cách chấm: [báo cáo](../reports/node-extraction.md#3-llm-chấm-mù).

**Nhãn người:** chưa bản ghi nào được gán, nên `eval/entity/labels.jsonl` mà [hợp đồng](../contract.md) yêu cầu chưa có. Đáp án của LLM không được ghi vào file đó.

## 10. Đầu vào cho bước gộp

| Bước gộp nhận | Ở đâu |
|---|---|
| 63.388 node người, khoảng 25.760 tên khác nhau sau khi bỏ chức danh và chữ hoa | `out/nodes.jsonl` |
| Tên khác của bản ghi (chỉ ở node `subject`) | `aliases` |
| Câu chứa tên và vị trí | `attributes.mentions` |
| Ngữ cảnh bản ghi (`canonical_name`, `path`, `dang`…) | `attributes.record` |
| Node nào cùng một bản ghi | `source_ids`, `id_map.jsonl` |

Những kiểu trùng bước gộp sẽ gặp:

- Một người ở nhiều bản ghi.
- Một người nhiều node **trong cùng bản ghi**: bút danh, thụy hiệu, tên chữ Hán ("Nguyễn Hoàng", "阮潢", "Nguyễn Thái Tổ"). Toàn data có 426 node người viết bằng chữ Hán.
- Hai người khác nhau trùng tên: không được gộp chỉ vì trùng chữ.

## 11. Những chỗ người đặt quy tắc

Output không sửa tay, nhưng cũng không phải đầu ra thô của model.

| Chỗ | Lựa chọn |
|---|---|
| Model | nối mảnh tên người liền nhau của NlpHUST |
| Đọc dữ liệu | cắt câu; không đọc mô tả bị cờ lệch tên |
| Lọc | dấu câu, độ dài, danh sách đại từ và chức danh (bước ③) |
| Gom | cùng chuỗi tên trong một bản ghi (bước ④) |
| Node | giữ node `Other` khi tên không có người; ai là `subject` |
| Tên `Other` | dọn ghi chú, danh sách sửa chữ |

Không dùng LLM để tạo node, không dùng luật phân loại theo `path`, không dùng các dòng kiểm tay trong `record_flags.csv` để quyết định loại.

## 12. Chạy lại

```bash
.venv/bin/python -m src.entity fetch-models --model nlphust               # tải model, một lần
.venv/bin/python -m src.entity extract                                    # bước ① ②, khoảng 3 phút
.venv/bin/python -m src.entity build --update-ontology                    # bước ③ đến ⑤, ghi out/
.venv/bin/python -m contract.check --dir out --data data/branch_B.jsonl   # bước ⑥
.venv/bin/python -m contract.check --dir ontology
```

`extract` và `build` mặc định dùng NlpHUST. UI: `.venv/bin/streamlit run src/entity/ui/app.py`.

## 13. Còn mở

1. Quyết về giấy phép của NlpHUST.
2. Sửa các kiểu sai ở mục 8 (đổi chữ Cyrillic giống Latin, lọc tên làng, dòng họ…), đo lại trên cùng mẫu.
3. Gán nhãn người khi cần số đo chính thức.

Đã làm sau tài liệu này: gom người ([grouping.md](grouping.md)), quan hệ giữa người, tổ chức và địa điểm ([multi-type.md](multi-type.md)).

## Phụ lục: cách khác đã thử

| Cách | Lệnh | Ghi chú |
|---|---|---|
| GLiNER (`urchade/gliner_multi-v2.1`, Apache-2.0) | `extract --model gliner`; `build --model gliner --no-publish` | 64.803 node người; nhiều vai trò chung |
| Kết hợp hai model | `build --model combined --no-publish` | 73.710 node người; phần thêm phần lớn không phải người mới |
| Kết hợp, bật lọc vai trò | thêm `--drop-gliner-roles` | 67.433 node người |

Luật kết hợp ở [README](../../src/entity/README.md#bản-kết-hợp). Luật gộp chồng đoạn còn lỗi đã biết (làm mất "Hari Won" trong một bản ghi; tách đôi tên nối gạch như "Jenny-Mai Nuyen"). Các bản này nằm ở `out/models/` để so, không dùng làm output chính.

### Thử nháp ba model (04/12/2026)

Trước khi chọn model, ba model chạy trên 5.535 bản ghi lấy mẫu theo seed (16.605 lượt đọc), đầu vào chỉ gồm tên và câu đầu mô tả, không dùng `path`, luật hay LLM:

| Model | Kiểu | VRAM đỉnh | RAM đỉnh | Thời gian | Giấy phép |
|---|---|--:|--:|--:|---|
| `urchade/gliner_multi-v2.1` | tìm đoạn theo nhãn tự đặt | 5.630 MB | 3.155 MB | 89 s | Apache-2.0 |
| `NlpHUST/ner-vietnamese-electra-base` | nhận tên riêng tiếng Việt | 1.556 MB | 1.463 MB | 31 s | không ghi |
| `MoritzLaurer/mDeBERTa-v3-base-xnli-multilingual-nli-2mil7` | xét câu "Đây là một người cụ thể." | 1.804 MB | 1.803 MB | 30 s | MIT |

Đo trên các nhóm đối chiếu chia bằng luật (không phải đáp án đúng): NlpHUST đọc tên kèm mô tả nhận 96% nhóm "luật chắc là người" và gần như không nhận nhầm trường (0%), đồ vật (1%), hoạt động (0,5%), nhóm người (3,5%); GLiNER nhận nhầm 18% nhóm người; mDeBERTa với câu hỏi này nhận nhầm 34% đồ vật, 39% hoạt động, 87% nhóm người nên bị bỏ. VRAM của GLiNER sát trần 6 GB, cần giảm lô.
