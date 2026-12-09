# Chọn Graph Database và cấu trúc lưu trữ

Phạm vi: chọn database và cấu trúc lưu trữ, thiết kế trên lô mẫu `fixtures/` (12 node, 13 quan hệ, thêm lô `fixtures/update`). Nạp và truy vấn trên dữ liệu thật: [graph-query-real-data.md](graph-query-real-data.md).

## Lựa chọn: Neo4j 5.26 Community + Cypher

| Tiêu chí | Neo4j Community | Memgraph | Cơ sở dữ liệu nhúng |
|---|---|---|---|
| Ngôn ngữ truy vấn | Cypher | Cypher | Tùy sản phẩm |
| Chạy bằng docker-compose một lệnh | Có (image chính thức) | Có | Không cần server, nhưng không khớp yêu cầu docker-compose của D4 |
| Nạp lại không sinh trùng | `MERGE` + ràng buộc unique | `MERGE` | Tùy sản phẩm |
| Công cụ xem dữ liệu | Neo4j Browser có sẵn (cổng 7474) | Memgraph Lab | Ít |
| Rủi ro | Community không có một số tính năng Enterprise (không dùng ở đây) | Cộng đồng nhỏ hơn | Phải kiểm tra dự án còn được bảo trì |

Neo4j được chọn vì Cypher phổ biến, có Browser để kiểm tra bằng mắt, và `MERGE` khớp yêu cầu nạp lại không sinh trùng. Quyết định này do người phụ trách nhánh chốt.

## Cấu trúc trong database

Node: nhãn `:Entity` cộng nhãn theo `node_type` (đọc từ ontology, ví dụ `:Person`, `:Company`). Node chỉ được nhắc đến thêm nhãn `:External`.

| Thuộc tính node | Ý nghĩa |
|---|---|
| `node_id` | Khóa, có ràng buộc unique |
| `node_type`, `name`, `aliases`, `source_ids`, `external` | Theo docs/contract.md mục 2.7 |
| `attributes_json` | Thuộc tính node dạng JSON (Neo4j không lưu map lồng nhau) |

Quan hệ: loại quan hệ lấy từ ontology và là kiểu quan hệ của Neo4j (ví dụ `[:works_for]`). Tên không phải định danh an toàn thì bị từ chối, không đưa vào câu Cypher.

| Thuộc tính quan hệ | Ý nghĩa |
|---|---|
| `rel_key` | Khóa quan hệ theo mục 2.9, dùng để `MERGE` |
| `attributes_json`, `provenance_json` | Đầy đủ thuộc tính và bằng chứng đã gộp theo mục 2.10 |
| `attr_<tên>` | Thuộc tính đơn (ví dụ `attr_role`) để lọc trực tiếp bằng Cypher |
| `n_evidence`, `max_confidence` | Tóm tắt bằng chứng |

Sổ cái: node `:_Ledger` giữ toàn bộ đầu vào đã nạp (nodes, id_map, mention_map, edges). Mỗi lần nạp, loader gộp lô mới vào sổ cái, dựng lại graph theo mục 2.10 rồi đồng bộ database (thêm, cập nhật, xóa phần không còn). Nhờ vậy nạp thêm lô luôn bằng dựng một lần từ hợp mọi lô, và nạp lại cùng lô không đổi gì.

## Quy ước và giới hạn đã biết

- Nạp lô cũ sau lô mới thì node có chung `source_ids` quay về bản cũ (lô nạp sau thay lô nạp trước, đúng mục 2.10).
- `out/rejected_edges.jsonl` chỉ chứa cạnh bị loại của lô vừa nạp.
- Truy vấn nhận đúng một tham số chỉ node xuất phát: khóa `node_id` thì so đúng `node_id`, khóa khác thì so theo tên hoặc cách viết khác (khi đó mọi người trùng tên đều là điểm xuất phát). Kết quả trả `node_id` và `name`, hai node trùng tên là hai kết quả. Tìm node theo tên người dùng gõ là bước riêng (`src/graph/resolve.py`, lệnh `find` và `ask`): khớp theo ba mức chặt dần (nguyên văn, bỏ ngoặc và chức danh, bỏ dấu), lấy mức chặt nhất có kết quả. Nhiều ứng viên thì dừng và in danh sách để chọn `node_id`, không tự chọn. Chỉ mục tên dựng trong bộ nhớ từ graph đã đọc, chưa có index trong Neo4j; kịch bản Q10 vẫn `unsupported` vì định dạng kịch bản không biểu diễn được bước chọn ứng viên.
- Mọi node trên đường đi mang nhãn loại suy từ ontology; chuỗi quan hệ sai kiểu bị từ chối trước khi chạy.
- Sổ cái lưu cả đầu vào lẫn graph, nên với 111k bản ghi dung lượng database sẽ lớn hơn graph thuần. Chưa đo.
- Test `src/graph/tests/test_neo4j.py` cần Neo4j thật, chạy khi đặt `NEO4J_TEST=1` (bật Neo4j bằng `./run.sh neo4j`). Số đo hỏi đáp trên Neo4j: [graph-query.md](graph-query.md).
