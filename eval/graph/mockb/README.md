# eval/graph/mockb

Dataset mock lớn hơn silver, dựng từ `data/branch_B.jsonl` (bản ghi người thật) để thử tầng hỏi đáp trên dữ liệu có hình dạng giống thật và để xem graph trên giao diện web của Neo4j. Không phải gold: cạnh do luật trích, chưa người duyệt.

## Nội dung

| | |
|---|---|
| Node | 898 trong Neo4j: 750 người và 8 trường (bản ghi), 140 node tên tổ chức, trường, sự kiện được nhắc tới (`external`, không có bản ghi) |
| Quan hệ | 976 trong Neo4j (1.018 dòng `edges.jsonl`, các dòng cùng loại, nguồn, đích, `start_date` gộp thành một): `works_for` 381, `plays_for` 269, `participates_in` 231, `studied_at` 81, `part_of` 8, `subsidiary_of` 4, `spouse_of` 2 |
| Thuộc tính | `birth_year` ở 523 trong 750 người (trích từ ngoặc đầu mô tả, ví dụ "(sinh ngày 2 tháng 4 năm 1981)"); người còn lại để trống |
| Hub (số cạnh đi vào) | Đội tuyển bóng đá quốc gia Việt Nam 57, Thể Công – Viettel 41, Vingroup 39, Hoàng Anh Gia Lai 29, Hà Nội FC 28, Học viện Âm nhạc Quốc gia Việt Nam 48 (học và làm việc) |
| Trùng tên | 200 tên gốc có từ hai node, kể cả bản ghi trùng hẳn tên (cùng người, chưa gộp; `id_map` để `identity`) |

Gồm hai phần:

1. **Nền** = toàn bộ `eval/graph/silver` (cạnh do Claude gán từng câu, `method: manual`, `confidence: 1.0`).
2. **Phần mở rộng**: 673 bản ghi người thêm từ branch_B. Chọn theo số tổ chức khác nhau mà mô tả nhắc tới (người nối được nhiều hub đứng trước), mỗi tổ chức tối đa 28 người; thêm cặp vợ chồng có bản ghi của cả hai; thêm người trùng tên với người đã chọn (không có cạnh). Cạnh trích bằng luật trong `make_mockb.py` (danh sách tổ chức, động từ, chức vụ; `method: metadata`, `confidence: 0.7`, `evidence` là câu nguyên văn của bản ghi). Hợp đồng chỉ cho `metadata | llm | manual`; `metadata` là giá trị gần nhất cho "luật, không LLM, không người".

## Chất lượng cạnh

Luật trích sai ở nhiều chỗ, và đây là cố ý giữ lại (dữ liệu thật cũng bẩn). Ví dụ đã thấy:

- câu nhắc nhiều tổ chức thì cạnh gắn tất cả, dù chức vụ chỉ của một ("Chủ tịch HĐQT Công ty Vinhomes ... hệ sinh thái Vingroup" thành `works_for` cả hai);
- vận động viên môn khác được gắn `plays_for` đội tuyển bóng đá khi câu nói "đội tuyển Việt Nam";
- `SEA Games 21, 22, 23` chỉ tạo cạnh tới `SEA Games 21`;
- chỉ 2 cạnh `spouse_of` (hai bản ghi trùng của cùng một người): dữ liệu ít có cả hai vợ chồng cùng có bản ghi;
- tên node có thể là chú thích ảnh hoặc tiêu đề dài ("Headshot cầu thủ Văn Hậu", "Phạm Thiếu Hoa — Chủ tịch HĐQT Vinhomes ...") vì bản ghi gốc đặt tên như vậy.

Vì thế đáp án của bộ câu hỏi (`eval/graph/bench/mockb`) là "graph đúng thì trả gì", đo tầng truy vấn, không đo chất lượng trích quan hệ.

## Dựng lại và nạp

```bash
python eval/graph/mockb/make_mockb.py                  # ghi lại mọi file trong thư mục này (cần data/branch_B.jsonl)
python -m contract.check --dir eval/graph/mockb        # 0 lỗi
python -m src.graph load --in eval/graph/mockb --ontology eval/graph/mockb --reset
```

Community Edition chỉ có một database nên `--reset` xóa dữ liệu đang có (silver hoặc fixtures). Nạp lại silver: `python -m src.graph load --in eval/graph/silver --ontology eval/graph/silver --reset`. Chạy test với `NEO4J_TEST=1` cũng nạp đè (fixtures, silver, mockb); nạp lại bộ cần dùng sau đó.

## Xem trên web Neo4j

Mở http://localhost:7474, đăng nhập bằng `NEO4J_USER` và `NEO4J_PASSWORD` trong `.env` (mặc định `neo4j` / `pocgraph123` theo `.env.example`), chọn database mặc định. Database còn có node phụ `:NameKey` (chỉ mục tên, rất nhiều), `:_Ledger` và `:_Meta`; lọc theo `:Entity` để chỉ thấy graph:

```cypher
// tổng quan: 100 quan hệ đầu
MATCH (a:Entity)-[r]->(b:Entity) RETURN a, r, b LIMIT 100

// một hub: ai thi đấu cho Hà Nội FC
MATCH (o:Entity {name: 'Hà Nội FC'})<-[r:plays_for]-(p:Entity) RETURN o, r, p

// hai bước: đồng đội của một cầu thủ
MATCH path = (a:Entity {name: 'Nguyễn Công Nhật'})-[:plays_for]->(c)<-[:plays_for]-(b:Entity) RETURN path

// công ty con và người làm ở đó
MATCH path = (g:Entity {name: 'Vingroup'})<-[:subsidiary_of]-(c)<-[:works_for]-(p) RETURN path

// người nối nhiều tổ chức (cầu nối giữa các hub)
MATCH (p:Person)-[r]->(o:Entity) WITH p, count(DISTINCT o) AS n WHERE n >= 3 RETURN p.name, n ORDER BY n DESC

// các quan hệ song song giữa hai node (khác start_date hoặc role)
MATCH (a:Entity)-[r]->(b:Entity) WITH a, b, type(r) AS t, count(*) AS n WHERE n > 1 RETURN a.name, t, b.name, n

// lược đồ
CALL db.schema.visualization()
```

Giao diện hỏi đáp: `streamlit run src/ui/app.py` (cần `.env` có `CLOUD_*` nếu dùng LLM).

Dữ liệu chứa tên và mô tả của người thật lấy từ bản ghi: giữ cục bộ, không đăng lên nơi công khai.
