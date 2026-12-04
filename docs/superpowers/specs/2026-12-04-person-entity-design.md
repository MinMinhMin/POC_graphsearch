# Thiết kế: tách node người từ văn bản

Ngày: 04/12/2026. Trạng thái: **đã duyệt** (chủ repo chọn "mỗi người một node" và "tách từ canonical_name và mô tả"). Thay thế cách quyết định Person/Other theo cả bản ghi trong [thiết kế trích node người](2026-12-04-person-node-design.md).

## 1. Mục đích

Node người là **từng người được nhắc**, tên là đúng cụm chỉ người đó, để sau này tạo quan hệ giữa người với người. Câu "Đám cưới Trấn Thành và Hari Won" cho hai node `Trấn Thành`, `Hari Won`.

**Không làm lần này:** gộp node trùng (chủ repo sẽ thiết kế riêng); quan hệ với tổ chức, địa điểm; luật phân loại; LLM.

## 2. Chốt

- Model: `NlpHUST`, `GLiNER`, hoặc bản **kết hợp** hai model (mục 7, thêm sau khi chủ repo so hai output). **Bỏ mDeBERTa**. Output mỗi cách nằm riêng để so.
- Nguồn tách: `canonical_name`, `description`, `attrs.description` (khác nhau thì đọc cả hai). Bỏ mô tả của bản ghi cờ `name_description_mismatch`.
- Đoạn chỉ gồm đại từ, danh xưng hoặc chức danh trơn không phải tên, không thành node (thêm sau lần chạy thật: GLiNER coi "Ông", "cô" trong mô tả là người).
- Mỗi tên tìm được là một node `Person`. Cùng một chuỗi tên lặp lại **trong một bản ghi** tính một node. Không gộp giữa các bản ghi.
- Bản ghi mà `canonical_name` **không có người** giữ một node `Other` của chính nó, kể cả khi mô tả có nhắc người, để không mất bản thân bản ghi.
- `aliases`, `attrs.aka` thuộc về node "chủ" của bản ghi (xem 3). Metadata còn lại (`path`, `dang`, …) đi kèm trong `attributes.record`.
- GLiNER dùng nhãn tiếng Việt `tên người`, `địa điểm`, `tổ chức`; chỉ lấy `tên người` có điểm ≥ 0,55. NlpHUST lấy mọi đoạn `PERSON`.

## 3. Hợp đồng

| Thứ | Quy tắc |
|---|---|
| `node_id` | node của bản ghi: `record_id`; node người tách ra: `<record_id>~p<số>` |
| `id_map.jsonl` | mỗi bản ghi **ít nhất** một dòng; thêm `role`: `subject` (node nói về chính bản ghi) hoặc `mentioned` (người được nhắc) |
| `subject` | node `Other` của bản ghi; hoặc node người duy nhất trong `canonical_name`. `canonical_name` có từ hai người thì không có `subject` |
| Đầu quan hệ `{"record_id": …}` | trỏ tới node `subject`; bản ghi có nhiều node mà không có `subject` thì cạnh phải ghi thẳng `node_id` |
| Thiếu `role` | hiểu là `subject` (dữ liệu cũ, `fixtures/`) |

`contract.check` báo lỗi: `node_id` sai dạng; trùng cặp (`record_id`, `node_id`); hơn một `subject` một bản ghi; cạnh trỏ `record_id` mơ hồ.

## 4. Output

```
out/models/<model>/nodes.jsonl, id_map.jsonl, summary.json     mỗi model một bộ, để so
out/nodes.jsonl, out/id_map.jsonl                              bản của model được chọn ghi ra
```

Node người: `attributes = {type_status: tentative, extracted_by, mentions: [{field, text, start, end, score}], record: {canonical_name, …}}`, `confidence` trong `id_map` là điểm cao nhất, `method: rule`, `reason` nêu trường và model.

## 5. Đo và so

- So hai model theo từng bản ghi: giống nhau; cùng người nhưng khác cách viết (chồng vị trí, ví dụ "Bà Trần Thị Mai" và "Trần Thị Mai"); chỉ một model thấy.
- Nhãn người: với mỗi bản ghi, **liệt kê các tên người** có trong tên và mô tả. Bộ gồm 300 bản ghi ngẫu nhiên và 100 bản ghi hai model khác nhau. So khớp tên sau khi bỏ chức danh, phần trong ngoặc, chữ hoa.
- Số đo mỗi model: trong số node người model tạo, bao nhiêu có trong nhãn; trong số người trong nhãn, model tìm được bao nhiêu.
- Bộ 400 bản ghi trước chưa ai gán nên được rút lại theo định nghĩa mới.

## 6. UI

| Trang | Hiện gì |
|---|---|
| Tìm người | chọn dữ liệu, chọn **một** model, xem danh sách người tách được (kèm trường và câu), bản ghi không có người, tô đậm trong văn bản, tải CSV |
| So sánh hai model | chạy cả hai trên toàn data (lần lượt), số node, thời gian, VRAM; bản ghi khác nhau theo từng loại; xem trước rồi chọn model ghi ra `out/` |
| Gán nhãn | gõ mỗi tên một dòng, hoặc "Không có người", hoặc "Không chắc"; không hiện model nói gì |

## 7. Bản kết hợp (`build --model combined`)

Chỉ gộp **trong cùng một bản ghi**; gộp giữa các bản ghi vẫn chưa làm.

| Trường hợp | Kết quả |
|---|---|
| Hai chuỗi tên giống nhau, hoặc chuỗi này là chuỗi kia thêm chức danh, danh xưng ("NSND Mỹ Uyên", "Mỹ Uyên"), kể cả trong cùng một model | một node |
| Hai model đánh dấu chồng nhau trong cùng một câu, và mỗi bên chỉ chồng đúng một tên bên kia | một node |
| Một đoạn dài chứa trọn từ hai tên khác nhau của model kia | giữ hai tên, bỏ đúng chỗ đoạn dài. Không áp dụng khi ngoài các tên bên trong còn chữ viết hoa mà có tên chỉ một chữ ("Nguyễn Phúc (Phước) Vĩnh Thụy") |
| Chỉ một model thấy | vẫn thành node |

- Tên node: bản của NlpHUST, đã bỏ chức danh nếu model kia cho bản trơn. Nếu NlpHUST chỉ lấy một chữ mà GLiNER lấy tên dài hơn chứa chữ đó thì dùng tên dài. Cách viết còn lại vào `aliases`.
- `attributes.found_by` ghi model nào thấy; mỗi mention ghi `by`.
- Tùy chọn `--drop-gliner-roles` (mặc định tắt): bỏ node **chỉ GLiNER thấy** mà từ chữ thứ hai không có chữ hoa nào, hoặc viết thường toàn bộ ("Người vô gia cư", "phi tần").

## 8. Model mặc định

Quyết ngày 04/12/2026, sau khi kiểm bằng LLM ([entity-llm-verify.md](../../report/entity-llm-verify.md)): luồng tách node người trước bước gộp **mặc định dùng NlpHUST** (`extract`, `build` không cần `--model`). `gliner` và `combined` giữ lại để so.
