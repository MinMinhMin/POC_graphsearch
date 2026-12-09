# eval/graph/gold

Bộ dữ liệu có đáp án do người ghi, dùng để đo truy vấn nhiều bước trên data thật khi chưa có `out/` của `feat/entity` và `feat/relation`. Sau này dùng lại để so với output của hai nhánh đó.

Định dạng theo docs/contract.md mục 2 (cho phép theo mục 3: nhánh tự tạo bộ test trong `eval/<nhánh>/<tên bộ>/`). Sinh bằng `python -m src.graph.gold skeleton`.

Thư mục chứa bản ghi thật về người, giống `fixtures/`, nên repo phải để private.

## Nội dung

| File | Nội dung | Ai sửa |
|---|---|---|
| `records.jsonl` | 123 bản ghi chép nguyên từ `branch_B.jsonl`, gồm 3 cụm (`vingroup` 33, `football` 40, `music` 25) và 25 bản ghi trùng tên với người đã chọn | Không sửa |
| `nodes.jsonl`, `id_map.jsonl` | Mỗi bản ghi một node, chưa gộp; loại `Person` hoặc `School` | Người gán: gộp các bản ghi cùng một người |
| `drafts.jsonl` | 188 ứng viên cạnh: câu nguyên văn có nhắc một đối tượng của cụm, kèm quan hệ do luật đề xuất (148 có đề xuất). **Chưa phải nhãn** | Người gán: điền `accept`, sửa quan hệ |
| `edges.manual.jsonl` | Cạnh người gán tự thêm, đúng định dạng `edges.jsonl` | Người gán |
| `edges.jsonl` | Sinh bằng `promote`, không sửa tay | Lệnh |
| `*_types.yaml` | Ontology riêng của bộ: 7 quan hệ của POC, thêm `spouse_of`, `plays_for`, `studied_at`, `part_of`; `works_for` nhận cả `Organization` và `School` | Đề xuất cho `feat/relation`, không phải ontology dự án |
| `scenarios.yaml` | 11 kịch bản khung, 1 đến 3 bước, đều `unsupported` cho tới khi có đáp án | Người gán: ghi `expected` |

## Quy trình

```bash
# 1. Duyệt drafts.jsonl (mục "Quy tắc duyệt"), gộp node nếu cần, thêm cạnh vào edges.manual.jsonl
# 2. Sinh edges.jsonl từ ứng viên accept: true và edges.manual.jsonl
python -m src.graph.gold promote
# 3. Kiểm định dạng, evidence nguyên văn, liên kết file
python -m contract.check --dir eval/graph/gold
# 4. Nạp và chạy kịch bản (memory: không cần Neo4j; bỏ --backend để chạy Neo4j)
python -m src.graph load --backend memory --in eval/graph/gold --ontology eval/graph/gold --out out/gold --reset
python -m src.graph scenarios --backend memory --ontology eval/graph/gold --scenarios eval/graph/gold/scenarios.yaml --out out/gold
```

Trên Windows đặt `PYTHONUTF8=1` trước các lệnh trên.

Không chạy lại `skeleton` sau khi đã gán nhãn. Lệnh này từ chối ghi đè `drafts.jsonl`, `nodes.jsonl`, `id_map.jsonl`, `scenarios.yaml`, `edges*.jsonl` khi các file đã có, trừ khi thêm `--force`.

## Quy tắc duyệt `drafts.jsonl`

Mỗi dòng: `source` (bản ghi, hoặc đối tượng được nhắc đến), `target`, `relation_type` đề xuất, `role`, câu bằng chứng `evidence` lấy từ `field` của bản ghi `record_id`.

- `accept: true` khi chính câu `evidence` nói quan hệ đó **giữa đúng hai đầu này**. Kiến thức ngoài câu không được tính.
- `accept: false` khi câu không nói quan hệ, nói về người khác, hoặc chỉ là địa điểm chụp ảnh ("… tại Vinhomes"). Ghi lý do vào `note`.
- Đề xuất sai thì sửa `relation_type` rồi để `accept: true`. Đề xuất `null` mà câu có quan hệ thì điền `relation_type`. Luật hay nhầm:
  - huấn luyện viên bị đề xuất `plays_for`; đúng ra là `works_for`, `role: huấn luyện viên`;
  - chức vụ trong câu thuộc một tổ chức khác với `target`.
- `role`, `position`, `start_date`, `end_date`: chỉ điền khi câu ghi rõ. Năm ghi dạng `YYYY`.
- Bản ghi có cờ `name_description_mismatch` trong `id_map.jsonl` thì không dùng câu lấy từ mô tả.
- Một quan hệ có ở câu khác hoặc với đối tượng ngoài danh sách thì thêm vào `edges.manual.jsonl`, với `evidence` trích nguyên văn và `method: manual`. Mention tính bằng `contract.ids.mention_id`.

## Gộp node

Ảnh chú thích của cùng một người, ví dụ "Doanh nhân Phạm Nhật Vượng phát biểu tại sự kiện VinFast", là bản ghi riêng. Để gộp:

1. Đổi `node_id` của các dòng `id_map.jsonl` thành `record_id` nhỏ nhất của nhóm, `method: manual`.
2. Trong `nodes.jsonl`, giữ một dòng cho nhóm, `source_ids` gồm đủ các bản ghi; tên khác đưa vào `aliases`.

Hai người khác nhau trùng tên thì **không gộp**. Đây là dữ liệu để thử tìm node xuất phát (kịch bản `G-H01`).

## Ghi đáp án vào `scenarios.yaml`

- `expected`: danh sách node cuối chuỗi. Mỗi mục là `node_id` hoặc tên; khi có hai node cùng tên thì ghi `node_id`. Kết quả phải khớp một-một: thiếu hay thừa một node đều là sai.
- Đáp án tính từ `edges.jsonl` đã duyệt, tức là trả lời câu hỏi "graph đúng thì phải trả gì". Không tính bằng lệnh `scenarios`, vì như vậy là tự so với chính mình.
- Ghi xong thì đổi `status: supported` và xóa `reason`. Kịch bản đáp án rỗng (ví dụ `G-M03` nếu không có cạnh `works_for` nào) vẫn hợp lệ: nó kiểm trường hợp không có đường đi.

## Đo gì khi đã có output của hai nhánh kia

- Cạnh: precision, recall của `out/edges.jsonl` so với `edges.jsonl` ở đây, tính trên các bản ghi trong `records.jsonl`.
- Truy vấn: chạy `scenarios.yaml` này trên graph dựng từ `out/`. Số kịch bản đạt và số node thừa, thiếu theo số bước cho biết lỗi trích quan hệ ảnh hưởng tới multi-hop đến mức nào.
