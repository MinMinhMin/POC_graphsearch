# eval/graph/realb

Dataset dựng từ **cạnh thật** (`data/edges.jsonl`, 1.403 cạnh do nhóm relation trích bằng model), không phải mock. Đây là bộ nạp mặc định của
`./run.sh load` và của giao diện; `mockb` và `silver` giữ lại làm bộ hồi quy từ vựng người–tổ chức.

```bash
python eval/graph/realb/make_realb.py            # cần data/ (gitignore): ghi lại *.jsonl và *.yaml ở thư mục này
python -m contract.check --dir eval/graph/realb  # 0 lỗi
./run.sh load realb --reset                      # nạp vào Neo4j (27.353 node, 1.403 quan hệ)
```

Các file `*.jsonl` không nằm trong git (sinh lại được từ `data/`); ba file `*.yaml` (ontology đọc theo cạnh thật) thì có.

## Khác mock ở đâu

| | mockb | realb |
|---|---|---|
| Node | người, tổ chức, trường... dựng từ `branch_B` | **người**; một node là một `person_id` của nhóm entity (gộp các lần nhắc `record~pN`) |
| Cạnh | người–tổ chức, do luật của nhánh này trích (`metadata`) | **người–người**, 16 quan hệ, do model trích (`llm` trong contract), độ tin cậy 0,2 đến 1,0 |
| Thuộc tính cạnh | có `role`, `position`, `achievement` | không có |
| Thuộc tính node | `birth_year` | `birth_year`, **`gender`** (kèm `gender_evidence`), `description` (câu đầu) |

## Chuyển sang contract hiện hành (không sửa `contract/`)

- Người có bản ghi riêng: `node_id` = `record_id` nhỏ nhất trong các bản ghi đó, `source_ids` = các bản ghi đó.
- Người chỉ được nhắc tới (không có bản ghi riêng): không có node, thành node ngoài qua `mention_map` như tổ chức ở mockb.
- Đầu cạnh `{"node_id": "record~pN"}` thành `{"mention_id", "name", "node_type"}` kèm dòng `mention_map`; `method: model` thành `llm`.
- `records.jsonl` không ghi: bằng chứng của cạnh được kiểm trùng văn bản `branch_B` ngay trong bộ chuyển đổi.
- Điểm lệch contract còn lại và việc nhờ nhóm khác: `docs/query-scope/real-data-audit-and-plan.md` mục 3.4.

## Giới tính (`src/graph/gender.py`)

Suy bằng luật từ mô tả của chính bản ghi người đó, **không đoán**: không đủ bằng chứng thì không có khóa `gender`.
Bằng chứng mạnh: câu đầu nói thẳng ("là nữ ca sĩ", "là con trai của", "ái nữ"); thường: đại từ đầu câu ("Ông", "Bà"); yếu (1 điểm): chức danh "vua", "hoàng đế".
Một bên phải hơn bên kia gấp đôi điểm mới kết luận. Bằng chứng ghi nguyên văn trong `gender_evidence`.

Số đo (06/12/2026): 4.284/26.714 node có giới tính (nam 3.035, nữ 1.249); trong số người có cạnh, 41% có giới tính, **59% chưa rõ**. Với những cặp có cả bằng chứng mạnh lẫn đại từ,
99% khớp nhau. Chưa có mẫu người chấm nên **độ chính xác tuyệt đối chưa biết**. 29 node chỉ dựa vào chức danh "vua", "hoàng đế" (đọc tên cả 29 đều là nam, nhưng có chỗ "vua" chỉ là danh xưng như "vua chuối"; chưa kiểm từng người).
Hệ quả cho câu hỏi: "con trai của X" chỉ trả những người đã rõ là nam; những người chưa rõ giới tính bị đếm trong ghi chú của câu trả lời, không bị đoán.

## Giới hạn đã biết

- Cạnh do model trích nên có cạnh sai. Đọc tay 27 cạnh (không phải gold): dưới 0,5 khoảng nửa sai hoặc yếu, 0,5 đến 0,8 phần lớn đúng. **Ngưỡng 0,5 mặc định là tạm**; chưa có mẫu người chấm.
- `sibling_of` không ghi anh hay em; `relative_of` mơ hồ.
- Năm sinh trước 1800 không được ghi (cùng luật với mockb; 124 node bị bỏ), nên "Lê Văn Hưu sinh năm nào" trả không có thông tin.
- Mô tả của bản ghi bị cờ `name_description_mismatch` không dùng để suy thuộc tính.
