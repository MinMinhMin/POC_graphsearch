# Tách node người: báo cáo đo

Đo ngày 04/12/2026 trên toàn data. Phương pháp và cách chạy: [node-extraction.md](../methods/node-extraction.md), [src/entity/README.md](../../src/entity/README.md). Chỉ số máy đọc: `out/reports/entity.json`, `out/entity/verify/`.

> **Đã đổi từ 05/12/2026.** Data bỏ 10.182 bản ghi chép (còn 101.153 bản ghi) và `out/` tách lại: **49.866 node `Person`**, 61.127 node `Other`; node của các bản ghi được giữ lại không đổi. Các số dưới đây đo trên data chưa lọc (111.335 bản ghi). Phần sau đó: gom người ở [grouping-person.md](grouping-person.md); thêm tổ chức, địa điểm ở [multi-type.md](multi-type.md) (số node và độ đúng loại node cho ba loại nằm ở đó).

## 1. Kết luận

- Luồng tách node người **mặc định dùng NlpHUST**. Trên data chưa lọc: **63.388 node `Person`** và 62.950 node `Other`.
- `contract.check` trên `out/` và `ontology/`: 0 lỗi, 0 cảnh báo. Build lại giống hệt từng byte.
- LLM chấm mù 300 bản ghi ngẫu nhiên: 89% node người trỏ đúng người, tìm được 128 trên 131 người (mục 3). **Chưa có số đo theo nhãn người.**
- LLM chỉ dùng để kiểm, không tạo node.

## 2. Hai model trên toàn data

RTX 4050 Laptop 6 GB. Mỗi model một tiến trình, đọc 127.666 đoạn văn khác nhau.

| | NlpHUST (mặc định) | GLiNER |
|---|--:|--:|
| Node `Person` | 63.388 | 64.803 |
| Node `Other` | 62.950 | 64.405 |
| Bản ghi có người | 48.848 | 51.698 |
| Tên bản ghi có từ 2 người | 2.655 | 1.141 |
| Thời gian chạy model | 156 s | 632 s |
| VRAM đỉnh (lô 32 / 8) | 1.470 MB | 3.400 MB |
| RAM đỉnh | 1.728 MB | 3.615 MB |
| Giấy phép | **trang model không ghi** | Apache-2.0 |

Theo bản ghi: hai model giống hệt 35.626; cùng người nhưng viết khác 3.021; khác người 16.988; cả hai không thấy ai 55.700.

**Bản kết hợp.** Đã thử hợp người của hai model trong từng bản ghi (73.710 node người; 67.433 khi lọc vai trò chung). Trên mẫu ngẫu nhiên, bản kết hợp không tìm thêm được người nào so với NlpHUST và thêm nhiều node không phải người (35 so với 11; bật lọc còn 16). Luật gộp còn lỗi: làm mất "Hari Won" trong một bản ghi, tách đôi tên nối gạch. Bản này vẫn chạy được để so (`build --model combined --no-publish`).

## 3. LLM chấm mù

Đây là **đáp án của LLM, không phải nhãn người**: không ghi vào `eval/entity/labels.jsonl`. Lệnh: `python -m src.entity verify --second cx/gpt-6.1-terra`.

### 3.1. Cách kiểm

| | |
|---|---|
| Mẫu | `eval/entity/person_gold.json`: 300 bản ghi ngẫu nhiên và 100 bản ghi NlpHUST, GLiNER tách khác nhau |
| LLM chấm | `cx/gpt-6.2-sol`, reasoning `medium`, 5 bản ghi mỗi lần gọi |
| LLM chấm lại | `cx/gpt-6.1-terra`, cùng câu hỏi |
| LLM nhìn thấy | tên bản ghi, mô tả, tên khác, `path`, `dang` |
| LLM **không** thấy | mã bản ghi, kết quả của model local |
| Kiểm câu trả lời | tên không có trong văn bản thì bỏ (lần này không phải bỏ tên nào); đủ 400/400 bản ghi |

**Thế nào là người** (đã ghi trong câu hỏi): cá nhân gọi bằng tên riêng, kể cả bút danh, thụy hiệu, nhân vật truyền thuyết. Không tính vai trò chung, nhóm người, dân tộc, gia đình; tên người chỉ nằm trong tên trường, đường, giải thưởng.

**So khớp:** bỏ chức danh, xưng hô, phần trong ngoặc, chữ hoa. Một node là:

| Loại | Nghĩa |
|---|---|
| đúng | trỏ đúng một người |
| thừa | người đó đã có node khác trong cùng bản ghi (tên chữ Hán, bút danh…) |
| sai ranh giới | tên bị cụt hoặc dư chữ ("Vincent Vo bilingual") |
| không phải người | không khớp người nào |

### 3.2. Kết quả trên 300 bản ghi ngẫu nhiên (131 người)

| Bản | Node người | Trỏ đúng người (đúng + thừa) | trong đó thừa | Sai ranh giới | Không phải người | Người tìm được | Đúng loại bản ghi |
|---|--:|--:|--:|--:|--:|--:|--:|
| NlpHUST | 161 | 144 (89%) | 16 | 6 | **11** | 128 (98%) | 295/300 |
| GLiNER | 160 | 129 (81%) | 10 | 3 | 28 | 119 (91%) | 274/300 |
| Kết hợp | 183 | 142 (78%) | 15 | 6 | **35** | 127 (97%) | 283/300 |
| Kết hợp, bật lọc | 164 | 142 (87%) | 15 | 6 | 16 | 127 (97%) | 294/300 |

Cận dưới 95% của tỉ lệ "trỏ đúng người": NlpHUST 84,6%, GLiNER 74,8%, kết hợp 71,9%, kết hợp có lọc 81,4%. Của tỉ lệ tìm được người: 94,2%, 85,6%, 93,2%, 93,2%.

"Đúng loại bản ghi": tên bản ghi có người hay không, khớp với việc bản đó có giữ node `Other` hay không.

### 3.3. Trên 100 bản ghi hai model khác nhau (70 người)

Phần này chọn riêng ca khó, không đại diện cho toàn data.

| Bản | Node người | Không phải người | Người tìm được | Bản ghi đúng hoàn toàn |
|---|--:|--:|--:|--:|
| NlpHUST | 119 | 26 | 64 | 64/100 |
| GLiNER | 136 | 64 | 55 | 35/100 |
| Kết hợp | 177 | 78 | 67 | 32/100 |
| Kết hợp, bật lọc | 150 | 51 | 67 | 52/100 |

Ba người kết hợp tìm thêm so với NlpHUST: "Quan Lớn Đệ Nhị", "Chầu Lục Cung Nương" (nhân vật thờ cúng), "Độ Mixi".

### 3.4. Nhận xét

- **Bản kết hợp không lọc kém nhất về độ đúng**: khoảng 1 trong 5 node người của nó không phải người.
- **Kết hợp không tìm thêm được người nào so với riêng NlpHUST** trên 300 bản ghi ngẫu nhiên (và làm mất 1 người do một luật gộp). Trên 100 bản ghi hai model khác nhau, nó tìm thêm 3 người, đổi lại thêm nhiều node rác.
- **Bộ lọc vai trò chung có lợi rõ:** bỏ 46 node không phải người trên 400 bản ghi, không mất người nào.
- NlpHUST và bản kết hợp có lọc gần ngang nhau; mẫu quá nhỏ để phân hơn kém. NlpHUST được chọn vì ít node rác nhất, chạy nhanh nhất và đơn giản nhất (quyết ngày 04/12/2026; `out/` đã chạy lại bằng `build --model nlphust --update-ontology`).

### 3.5. Tin được đến đâu

- Hai LLM đồng ý gần như hoàn toàn: trên mẫu ngẫu nhiên khớp 130 người trên 131; chỉ 2 trong 400 bản ghi lệch nhau. Nhưng hai model cùng họ, cùng câu hỏi, nên đây là **nhất quán, chưa phải đúng**.
- Soát tay khoảng 30 bản ghi: đáp án hợp lý, có hai ca còn tranh cãi: "Sơn Tùng MTP" trong tên cộng đồng người hâm mộ (LLM chính không tính, LLM thứ hai tính), và "Trần Thu Hà (trùng)" (LLM không tính vì mô tả nói đó là tên chung nhiều người).
- Kết quả phụ thuộc định nghĩa "người" ở mục 3.1. Đổi định nghĩa thì số đổi.
- 131 người là mẫu nhỏ: chênh vài phần trăm (NlpHUST so với kết hợp có lọc) không có ý nghĩa.
- Muốn có số đo chính thức theo [hợp đồng](../contract.md) vẫn cần nhãn người.

## 4. Lỗi thấy trong output NlpHUST

| Kiểu sai | Ví dụ |
|---|---|
| Không phải người: làng, hãng, dòng họ, khoa thi | "Đa Sỹ" (làng), "Richard Mille" (hãng đồng hồ), "Nguyễn Phúc tộc" (dòng họ), "Tự Đức Kỷ Mão Ân Khoa" (khoa thi) |
| Nhận tên trong tên trường, công ty, trò chơi, dân tộc | "Trường Lê Lợi", "Thành Công Taxi", "Tốc Chiến", "Vân Kiều" |
| Sai ranh giới | "Hoàng Luân Caster", "Vincent Vo bilingual", "Hari Won Trấn Thành" |
| Mảnh tên một chữ | 4.249 node một chữ, gồm cả nghệ danh thật |
| Một người nhiều node trong một bản ghi (việc của bước gom) | "Nguyễn Hoàng", "阮潢", "Nguyễn Thái Tổ" |
| Chữ Cyrillic giống Latin từ dữ liệu gốc | 9 node |
| Luật gộp của bản kết hợp làm mất người | "Hari Won Trấn Thành và con Nori": NlpHUST lấy cả cụm "Hari Won Trấn Thành"; bước gộp chồng đoạn nuốt "Hari Won" vào cụm đó |

Bản kết hợp còn thêm các vai trò chung: "Tài xế công nghệ", "cô giáo", "Đàn ông", "Hòa thượng", "Học sinh", "Phụ nữ", "Ê Đê".

## 5. Hạn chế và việc còn mở

- Đáp án của LLM không phải nhãn người; `eval/entity/labels.jsonl` mà hợp đồng yêu cầu chưa có.
- Chưa đo sót ở bước tách (tên có trong văn bản nhưng NlpHUST không tách).
- NlpHUST không ghi giấy phép; cần người quyết trước khi bàn giao.
- 15 dòng sửa chữ Cyrillic trong `src/entity/name_fixes.csv` do agent soạn, chưa người soát; chỉ áp cho node `Other`.
- 101 dòng đã kiểm tay trong `contract/record_flags.csv` chưa được dùng để quyết định.
- Các kiểu sai ở mục 4 chưa sửa.

Đã làm sau báo cáo này: gom người trùng ([grouping-person.md](grouping-person.md)), quan hệ giữa người ([relation.md](relation.md)), tổ chức và địa điểm ([multi-type.md](multi-type.md)). Output của hai bản trước nằm ở `out/entity/legacy-record-level/` và `out/entity/legacy-10-types/`.
