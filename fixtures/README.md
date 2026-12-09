# fixtures

Dữ liệu mẫu để test và để một nhánh chạy được khi nhánh khác chưa xong. Đây không phải ontology hay kết quả của dự án. Định dạng theo `docs/contract.md` mục 2. Sửa thư mục này phải qua PR riêng; nhánh cần thêm trường hợp thì tạo trong `eval/<nhánh>/`.

| File | Nội dung |
|---|---|
| `records.jsonl` | 5 bản ghi chép nguyên từ `branch_B.jsonl` (4 biến thể "Phạm Nhật Vượng", 1 bản ghi "Phạm Thu Hương" có tên ông trong tên bản ghi, không được gộp) và 2 bản ghi giả `fx-0001`, `fx-0002` |
| `nodes.jsonl`, `id_map.jsonl` | 7 bản ghi gộp thành 4 node; `fx-0002` bị cờ `name_description_mismatch` |
| `edges.jsonl` | Cạnh từ các bản ghi trên, chuỗi ví dụ ở `docs/brief.md` mục 2.3 (`record_id: POC.md`, tên cũ của đề bài; `mention_id` của người hash cả `record_id` nên đổi nhãn này thì mọi `mention_id` trong fixtures đổi theo) và 1 cạnh sai cố ý (`record_id: fixture`) |
| `mention_map.jsonl` | Nối mention người vào node có bản ghi; gộp "Tập đoàn Vingroup" với "Vingroup" |
| `graph.json` | Kết quả mong đợi sau khi nạp: 12 node, 13 quan hệ |
| `rejected_edges.jsonl` | 2 cạnh bị loại ở bước 4 |
| `update/` | Lô nạp thứ hai; `update/graph.json` là graph sau khi nạp cả hai lô: 13 node, 14 quan hệ |
| `scenarios.yaml` | Câu hỏi và đáp án cố định trên `graph.json` |
| `path_groups.csv` | Loại node sơ bộ cho bản ghi mẫu, tách khỏi `contract/path_groups.csv` |
| `*.yaml` còn lại | Ontology dùng cho fixtures, thêm `spouse_of` để test quan hệ đối xứng |

| Trường hợp | Ở đâu |
|---|---|
| Đủ mọi quan hệ trong ontology của fixtures | `graph.json` |
| Quan hệ đối xứng quan sát từ hai chiều | `spouse_of` giữa hai bản ghi thật |
| `start_date` tách thành hai quan hệ | `works_for` của `fx-0001` |
| Thuộc tính xung đột (`attributes.conflicts`) | `works_for` của `fx-0001` |
| Cạnh bị loại vì cờ; mention chỉ có ở cạnh bị loại thì không thành node | `fx-0002`, "Công ty Mẫu B" |
| Cạnh bị loại vì tự nối chính mình sau `mention_map` | cạnh `record_id: fixture` |
| Nạp lại cạnh trùng, thêm bằng chứng, đổi thuộc tính, cập nhật node, thêm node, thêm cách viết | `update/` |

Chưa có trong fixtures: `node_id` đổi khi nhóm gộp nhận thêm bản ghi có ID nhỏ hơn.

Các cạnh từ `docs/brief.md` chỉ minh họa multi-hop, chưa được kiểm chứng là đúng trong thực tế. Thư mục chứa thông tin người thật nên repo cần để private.
