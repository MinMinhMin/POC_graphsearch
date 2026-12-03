# fixtures

Dữ liệu mẫu viết tay để test và để một nhánh chạy được khi nhánh khác chưa xong. Đây không phải ontology hay kết quả của dự án. Định dạng theo `TASK_SPLIT.md` mục 2.

| File | Nội dung |
|---|---|
| `records.jsonl` | 5 bản ghi chép nguyên từ `branch_B.jsonl`: 4 biến thể "Phạm Nhật Vượng" và 1 bản ghi "Phạm Thu Hương" (có tên ông trong tên bản ghi, không được gộp) |
| `nodes.jsonl`, `id_map.jsonl` | 5 bản ghi gộp thành 2 node |
| `edges.jsonl` | Cạnh lấy từ 3 bản ghi trên, chuỗi ví dụ ở `POC.md` mục 2.3 (`record_id: POC.md`), và 1 cạnh sai cố ý (`record_id: fixture`) |
| `mention_map.jsonl` | Nối mention người vào node có thật; gộp "Tập đoàn Vingroup" với "Vingroup" |
| `graph.json` | Kết quả mong đợi sau khi áp map, kiểm cạnh và gộp theo khóa: 7 node, 6 quan hệ |
| `rejected_edges.jsonl` | Cạnh bị loại ở bước 4 |
| `*.yaml` | Ontology dùng cho fixtures |

Các cạnh từ `POC.md` chỉ minh họa multi-hop, chưa được kiểm chứng là đúng trong thực tế. File chứa thông tin người thật nên repo cần để private.
