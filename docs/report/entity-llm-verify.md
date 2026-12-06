# Kiểm các bản output bằng LLM (codex qua 9router)

Ngày 04/12/2026. Đây là **đáp án của LLM, không phải nhãn người**: không ghi vào `eval/entity/labels.jsonl`. Số liệu máy đọc: `out/entity/verify/`. Lệnh: `python -m src.entity verify --second cx/gpt-6.1-terra`.

**Đã quyết (04/12/2026):** luồng mặc định dùng NlpHUST và `out/` đã đổi sang NlpHUST. Phần dưới ghi lại lần kiểm, lúc `out/` còn là bản kết hợp.

## Kết luận

- **Bản kết hợp không lọc (lúc kiểm đang ở `out/`) kém nhất về độ đúng trong ba bản dùng NlpHUST.** Trên mẫu ngẫu nhiên, khoảng 1 trong 5 node người của nó không phải người.
- **Kết hợp không tìm thêm được người nào so với riêng NlpHUST trên 300 bản ghi ngẫu nhiên** (và làm mất 1 người do một luật gộp). Trên 100 bản ghi hai model khác nhau, nó tìm thêm 3 người, đổi lại thêm nhiều node rác.
- **Bộ lọc vai trò chung có lợi rõ:** bỏ 46 node không phải người trên 400 bản ghi, không mất người nào.
- NlpHUST và bản kết hợp có lọc gần ngang nhau; mẫu quá nhỏ để phân hơn kém.

## Cách kiểm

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

## Kết quả trên 300 bản ghi ngẫu nhiên (131 người)

| Bản | Node người | Trỏ đúng người (đúng + thừa) | trong đó thừa | Sai ranh giới | Không phải người | Người tìm được | Đúng loại bản ghi |
|---|--:|--:|--:|--:|--:|--:|--:|
| NlpHUST | 161 | 144 (89%) | 16 | 6 | **11** | 128 (98%) | 295/300 |
| GLiNER | 160 | 129 (81%) | 10 | 3 | 28 | 119 (91%) | 274/300 |
| Kết hợp | 183 | 142 (78%) | 15 | 6 | **35** | 127 (97%) | 283/300 |
| Kết hợp, bật lọc | 164 | 142 (87%) | 15 | 6 | 16 | 127 (97%) | 294/300 |

Cận dưới 95% của tỉ lệ "trỏ đúng người": NlpHUST 84,6%, GLiNER 74,8%, kết hợp 71,9%, kết hợp có lọc 81,4%. Của tỉ lệ tìm được người: 94,2%, 85,6%, 93,2%, 93,2%.

"Đúng loại bản ghi": tên bản ghi có người hay không, khớp với việc bản đó có giữ node `Other` hay không.

## Trên 100 bản ghi hai model khác nhau (70 người)

Phần này chọn riêng ca khó, không đại diện cho toàn data.

| Bản | Node người | Không phải người | Người tìm được | Bản ghi đúng hoàn toàn |
|---|--:|--:|--:|--:|
| NlpHUST | 119 | 26 | 64 | 64/100 |
| GLiNER | 136 | 64 | 55 | 35/100 |
| Kết hợp | 177 | 78 | 67 | 32/100 |
| Kết hợp, bật lọc | 150 | 51 | 67 | 52/100 |

Ba người kết hợp tìm thêm so với NlpHUST: "Quan Lớn Đệ Nhị", "Chầu Lục Cung Nương" (nhân vật thờ cúng), "Độ Mixi".

## Lỗi thấy được

| Loại | Ví dụ |
|---|---|
| NlpHUST: không phải người | "Đa Sỹ" (làng), "Richard Mille" (hãng đồng hồ), "Nguyễn Phúc tộc" (dòng họ), "Tự Đức Kỷ Mão Ân Khoa" (khoa thi) |
| Thêm vào ở bản kết hợp | "Tài xế công nghệ", "cô giáo", "Đàn ông", "Hòa thượng", "Học sinh", "Ông nguyên", "Phụ nữ", "Ê Đê" |
| Sai ranh giới | "Hoàng Luân Caster", "Vincent Vo bilingual" |
| Node thừa | "阮潢", "Nguyễn Thái Tổ" cạnh "Nguyễn Hoàng" |
| **Luật gộp làm mất người** | "Hari Won Trấn Thành và con Nori": NlpHUST lấy cả cụm "Hari Won Trấn Thành"; bước gộp chồng đoạn nuốt "Hari Won" (cả hai model đã thấy) vào cụm đó |

## Tin được đến đâu

- Hai LLM đồng ý gần như hoàn toàn: trên mẫu ngẫu nhiên khớp 130 người trên 131; chỉ 2 trong 400 bản ghi lệch nhau. Nhưng hai model cùng họ, cùng câu hỏi, nên đây là **nhất quán, chưa phải đúng**.
- Soát tay khoảng 30 bản ghi: đáp án hợp lý, có hai ca còn tranh cãi: "Sơn Tùng MTP" trong tên cộng đồng người hâm mộ (LLM chính không tính, LLM thứ hai tính), và "Trần Thu Hà (trùng)" (LLM không tính vì mô tả nói đó là tên chung nhiều người).
- Kết quả phụ thuộc định nghĩa "người" ở trên. Đổi định nghĩa thì số đổi.
- 131 người là mẫu nhỏ: chênh vài phần trăm (NlpHUST so với kết hợp có lọc) không có ý nghĩa.
- Muốn có số đo chính thức cho `TASK_SPLIT.md` vẫn cần nhãn người.

## Việc đã làm sau lần kiểm

Chủ repo chọn NlpHUST làm mặc định. Lệnh đã chạy:

```bash
.venv/bin/python -m src.entity build --model nlphust --update-ontology
```
