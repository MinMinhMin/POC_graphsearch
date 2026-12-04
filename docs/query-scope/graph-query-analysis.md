# Graph query trên `branch_B`: hiện trạng, phân tích data và kế hoạch

Phạm vi: nhánh `feat/graph-query` (TASK_SPLIT.md mục 3.3), phần sinh truy vấn và truy vấn nhiều bước.
Ngày: 03/12/2026. Code tại commit `ec0f586` (gồm `a86ba43` và PR #2 kéo `main` vào).

## 1. Tóm tắt

- Baseline chạy đúng trên dữ liệu mẫu: 7/7 kịch bản supported đạt trên Neo4j 5.26 thật, 3,9–8,5 ms một truy vấn. Dữ liệu mẫu chỉ có 13 node, nên con số thời gian này **không dự báo được** tốc độ trên 111.335 bản ghi.
- Data **không có trường quan hệ**. Mọi cạnh phải trích từ mô tả (24.393/111.335 bản ghi có mô tả) và từ tên dạng chú thích ảnh. Graph thật sẽ có dạng hình sao: người nối tới đối tượng được nhắc đến. Đường đi nhiều bước giữa hai người chỉ có khi hai người cùng trỏ tới **một** node được nhắc đến (cùng câu lạc bộ, cùng trường…). Vì vậy chất lượng gộp mention quyết định khả năng multi-hop.
- Chuỗi ví dụ của POC (Vingroup → Vinhomes → Times City → sự kiện) sẽ **rỗng trên data thật**:
  - `subsidiary_of`, `develops`, `hosts` chỉ được khai báo, không nhánh nào trích (TASK_SPLIT 2.3);
  - Vinhomes và Times City không có bản ghi riêng. Chúng chỉ được nhắc trong tên ảnh và trong vài chục mô tả, chủ yếu là địa chỉ của trường Vinschool.
- Điểm yếu lớn nhất của truy vấn hiện tại là **xác định node xuất phát theo tên**: 59,6% bản ghi vùng người có tên (bỏ phần ngoặc) trùng bản ghi khác. Điểm yếu thứ hai: kết quả trả **tên** chứ không trả node, nên hai người trùng tên bị gộp thành một kết quả.
- Độ chính xác giảm theo số bước. Nếu mỗi cạnh đúng với xác suất p, đường k bước đúng xấp xỉ p^k. Với p = 0,9, đường 3 bước chỉ còn khoảng 0,73. Vì vậy báo cáo phải đo theo số bước, không gộp chung.

## 2. Logic đã làm (baseline)

### 2.1. Thành phần

| Thành phần | File | Việc làm |
|---|---|---|
| Sinh Cypher | `src/graph/query.py` `chain_to_cypher` | Chuỗi quan hệ thành một mẫu `MATCH` cố định độ dài |
| Bản đối chiếu | `src/graph/query.py` `traverse` | Duyệt `graph.json` bằng Python, cùng ngữ nghĩa với Cypher, để kiểm chéo database |
| Chạy kịch bản | `src/graph/query.py` `run_scenario`, `src/graph/cli.py` | Chạy kịch bản 5 lần, lấy trung vị thời gian, so Cypher, bản Python với `expected` |
| Lưu trữ | `src/graph/store.py`, `src/graph/build.py` | Nạp theo lô, gộp theo 2.10, `MERGE` theo `rel_key`, sổ cái `:_Ledger` để nạp thêm bằng dựng lại |
| Kịch bản | `queries/scenarios.yaml` | 10 kịch bản: 7 supported (1–4 bước), 3 unsupported có lý do |
| Xem graph | `src/graph/viewer.html` (chưa commit) | Trang HTML xem `graph.json`, chạy thử chuỗi quan hệ, xem bằng chứng từng cạnh |

### 2.2. Quy tắc sinh truy vấn

Đầu vào gồm hai phần:
- `relation_chain`, ví dụ `[works_for, ^subsidiary_of, develops]`;
- `params` có đúng một khóa: tên node xuất phát.

Quy tắc:

1. Bước không có dấu là đi xuôi `-[:r]->`. Bước có `^` là đi ngược `<-[:r]-`. Quan hệ khai `symmetric: true` trong ontology thì đi không hướng `-[:r]-`.
2. Nhãn node xuất phát: nếu bước đầu chỉ có một loại node hợp lệ (đọc từ `source.types` hoặc `target.types`), thêm nhãn đó, ví dụ `(s:Entity:Person)`. Nếu có nhiều loại thì để `(s:Entity)`.
3. Node xuất phát được khớp bằng `s.name = $p OR $p IN s.aliases`.
4. Kết quả là `RETURN DISTINCT t.name`, bỏ chính node xuất phát (`t <> s`).
5. Tên quan hệ và tên nhãn đi qua `identifier()`. Tên không an toàn bị từ chối, không ghép vào câu Cypher; có test chống chèn mã.
6. Giá trị luôn truyền qua tham số (`$person`), không ghép chuỗi.

Về ngữ nghĩa: trong một `MATCH`, Cypher không dùng lại cùng một quan hệ trong một đường đi. Bản Python cài đúng như vậy (`used` trong `traverse`). Nhờ đó `works_for, ^works_for` trả đồng nghiệp mà không quay về chính mình qua cùng một cạnh.

### 2.3. Lưu trong Neo4j (phần truy vấn dùng tới)

- Node mang nhãn `:Entity` cộng nhãn theo loại (`:Person`…). Có ràng buộc unique trên `node_id`. **Chưa có index nào khác.**
- Quan hệ mang các thuộc tính sau:
  - `rel_key`;
  - `attributes_json`, `provenance_json`;
  - `attr_<tên>` cho thuộc tính đơn (`attr_role`, `attr_start_date`…);
  - `n_evidence`, `max_confidence`.

  Các thuộc tính này đủ để lọc theo độ tin cậy và thời gian, nhưng bộ sinh truy vấn **chưa dùng tới**.

### 2.4. Đã kiểm chứng

| Kiểm tra | Kết quả |
|---|---|
| `python -m unittest discover -s src/graph/tests -t .` | 23 test đạt, 2 bỏ qua (test Neo4j cần `NEO4J_TEST=1`) |
| `docker compose up --build graph` | 7/7 kịch bản đạt trên Neo4j; 1 bước 3,9–6,5 ms, 3 bước 4,9 ms, 4 bước 8,5 ms |
| Test contract | 118 đạt khi đặt `PYTHONUTF8=1`. Không đặt thì 5 test lỗi encoding trên Windows, không phải lỗi logic |
| `contract.check --dir queries` | 0 lỗi |

Chưa kiểm chứng: dữ liệu thật, graph lớn, truy vấn ở cache lạnh, kế hoạch thực thi (`PROFILE`).

## 3. Data `branch_B` nói gì về truy vấn

Số đếm ở mục này đo bằng script tạm ngày 03/12/2026. Phần nhận diện tín hiệu dùng regex thô, **chưa gán nhãn**, nên chỉ dùng để định hướng.

### 3.1. Phân bố

| Nhóm | Bản ghi | Có mô tả |
|---|---:|---:|
| Người nổi tiếng & nhân vật công chúng | 44.946 | 19.441 |
| trong đó: ca sĩ & nhạc sĩ / vận động viên / hoa hậu, giải trí | 8.497 / 6.252 / 5.556 | 7.180 / 2.532 / 2.871 |
| trong đó: chính khách / doanh nhân | 4.345 / 2.618 | 1.750 / 1.392 |
| Trường phổ thông | 25.273 | 581 |
| Các nhóm còn lại (sinh hoạt, trang phục, nghề…) | khoảng 41.000 | rất ít |

Phần lớn bản ghi ngoài vùng người là cảnh, hoạt động hoặc vật phẩm, không có mô tả. Chúng thành node nhưng gần như không có cạnh.

### 3.2. Tín hiệu quan hệ trong 19.441 mô tả về người

| Tín hiệu (regex thô) | Số mô tả | Tỉ lệ | Quan hệ có thể trích |
|---|---:|---:|---|
| Có năm (19xx, 20xx) | 8.478 | 43,6% | thuộc tính thời gian của cạnh |
| Ngày, năm sinh | 5.682 | 29,2% | thuộc tính node, dùng để phân biệt người trùng tên |
| Sự kiện, cuộc thi, chương trình | 3.620 | 18,6% | `participates_in` |
| Tác phẩm, bài hát, phim | 3.238 | 16,7% | `created` / `performed_in` (chưa có) |
| Giải thưởng, danh hiệu | 2.342 | 12,0% | `received_award` (chưa có) |
| Chức vụ doanh nghiệp | 1.962 | 10,1% | `works_for` có `role` |
| Chức vụ chính trị | 1.703 | 8,8% | `holds_position` tại Organization (chưa có) |
| Câu lạc bộ, đội tuyển | 1.325 | 6,8% | `plays_for` / `member_of` (chưa có) |
| Quê, nơi sinh | 1.035 | 5,3% | `born_in` tới Place (chưa có) |
| Học vấn | 759 | 3,9% | `studied_at` tới School (chưa có) |
| Vợ, chồng, cha mẹ, con | 549 | 2,8% | `spouse_of`, `child_of` |

Hệ quả cho truy vấn:

- **Nhóm câu hỏi data thực sự trả lời được** là các câu quanh người:
  - đồng đội cùng câu lạc bộ;
  - người cùng giải thưởng;
  - người cùng cơ quan;
  - người cùng trường;
  - tác phẩm của ai.

  Câu hỏi về chuỗi công ty → dự án → sự kiện thì không có dữ liệu.
- `studied_at` có lợi thế riêng: `School` có sẵn 25.273 bản ghi. Tên trường thường kèm địa danh, ví dụ "Trường THCS Tam Thanh (Huyện Vụ Bản, Nam Định)". Từ đó trích được `located_in` tới Place gần như chắc chắn đúng, mở ra chuỗi người → trường → tỉnh.
- 7 quan hệ ví dụ của POC không phủ các tín hiệu nhiều nhất. Cần đề xuất với `feat/relation` qua PR theo quy tắc TASK_SPLIT mục 1.

### 3.3. Ví dụ của POC trên data thật

| Chuỗi tên | Số bản ghi có tên chứa chuỗi | Bản chất |
|---|---:|---|
| Phạm Nhật Vượng | 39 | Bản chính và nhiều ảnh chú thích ("… tại sự kiện VinFast", "… (Forbes)") |
| Vingroup | 16 | Ảnh, chương trình, chức vụ người khác ("Phạm Thúy Hằng - Phó Chủ tịch Vingroup") |
| Vinhomes | 85 | Cảnh công trường, căn hộ, trường học |
| Times City | 38 | Cảnh chung cư, trường Vinschool |

Trong mô tả (đếm chuỗi con, chữ thường):
- "vinhomes" có 60 mô tả, "times city" có 7;
- "thuộc tập đoàn" có 15, "công ty con" có 4;
- phần lớn là trường học, ví dụ "Vinschool … thuộc tập đoàn Vingroup, tọa lạc tại khu đô thị Vinhomes Riverside 2".

Kết luận:
- `works_for` (Vượng → Vingroup) trích được.
- Quan hệ giữa công ty với công ty và giữa công ty với dự án thì có, nhưng rất ít. TASK_SPLIT lại để `subsidiary_of`, `develops`, `hosts` "chỉ khai báo", không trích.
- Q02, Q03, Q07 phải chuyển sang `unsupported` với lý do này khi chạy trên data thật, hoặc phải có nguồn trích mới (ví dụ từ tên chú thích).

Ngược lại, tên chú thích là một nguồn quan hệ chưa ai dùng: "X - Phó Chủ tịch Vingroup", "X tại sự kiện Y".

### 3.4. Trùng tên và nhiễu

- **Trùng tên phổ biến:** trong 44.946 bản ghi vùng người, 26.779 bản ghi (59,6%) có tên gốc (bỏ phần ngoặc, chữ thường) trùng ít nhất một bản ghi khác; có 8.941 tên như vậy.
  - Phần lớn là ảnh chú thích của cùng một người. `feat/entity` sẽ gộp các bản ghi này (spec nhận diện node, mục 6.1).
  - Phần còn lại là người khác nhau cùng tên. Trong data, 20.687 tên có phần ngoặc phân biệt, ví dụ "(SCB cũ)", "(đại sứ)".
- **Mô tả sai đối tượng:** "Nguyễn Trung Kiên (đại sứ)" có mô tả về một cầu thủ; "Mỹ Hằng (cải lương)" có mô tả về một nhà hóa học. `record_flags.csv` mới gắn cờ 54 trường hợp. Cạnh trích từ những mô tả này sai ngay từ đầu.
- **Node trung tâm (hub):** các đối tượng như Đài Truyền hình Việt Nam, đội tuyển Việt Nam, Đại học Quốc gia, các câu lạc bộ lớn được nhắc trong hàng chục mô tả. Đi qua chúng ở bước giữa làm số đường đi bùng nổ và kết quả mất ý nghĩa ("người cùng xuất hiện trên VTV").

## 4. Điểm yếu của baseline khi chạy trên data thật

| # | Vấn đề | Chỗ trong code | Ảnh hưởng |
|---|---|---|---|
| 1 | Node xuất phát khớp theo tên đúng nguyên văn, không chuẩn hóa, không xử lý trùng tên | `query.py` `chain_to_cypher`, dòng `WHERE (s.name = …)` | Người dùng gõ "Sơn Tùng" không thấy "Sơn Tùng M-TP"; gõ "Nguyễn Văn Hùng" thì xuất phát từ mọi người cùng tên |
| 2 | `RETURN DISTINCT t.name` | `query.py` `chain_to_cypher` | Hai node khác nhau cùng tên thành một kết quả; không trả `node_id`, đường đi, bằng chứng |
| 3 | Node trung gian là `(:Entity)` không có nhãn loại | `query.py` `chain_to_cypher` | Không ép kiểu theo ontology ở bước giữa; planner lọc muộn |
| 4 | `$p IN s.aliases` không dùng được index; chưa có index trên `name` | `store.py` `_schema` | Range index chỉ giải `n.prop IN list`, không giải chiều ngược `giá trị IN n.list`, nên bước tìm node xuất phát quét toàn bộ nhãn (khoảng 46k node `Person`, hoặc 111k node `Entity` khi không suy được nhãn) |
| 5 | Không có `LIMIT`, không chặn hub | `query.py` | Số đường đi tăng theo tích bậc của các node đi qua |
| 6 | Không lọc theo độ tin cậy, thời gian, vai trò | `query.py`; dữ liệu đã có sẵn trong `store.py` `rel_props` | Không làm được Q09; không có chế độ "chỉ cạnh chắc chắn" |
| 7 | Bản đối chiếu Python quét toàn bộ danh sách quan hệ ở mỗi bước | `query.py` `traverse`, vòng `for index, rel in enumerate(graph["relationships"])` | Đúng nhưng chi phí xấp xỉ số quan hệ × số nhánh; trên graph thật sẽ rất chậm. Cần bảng kề |
| 8 | Cách đo thời gian | `query.py` `run_scenario`, `time_by_hops` | Trung vị 5 lần ở cache nóng, không có p95, không có `PROFILE` (db hits, số dòng) |

## 5. Xây câu Cypher: cần gì để tăng độ chính xác

Thứ tự theo tác động ước tính, cao trước.

### 5.1. Tách bước xác định node xuất phát

Truy vấn nhiều bước nên nhận `node_id`, không nhận tên. Việc tìm node xuất phát thành một bước riêng:

1. **Khóa tên:** khi nạp, lưu `name_keys` gồm tên và aliases đã chuẩn hóa: NFC, chữ thường, gộp khoảng trắng, bỏ phần ngoặc, bỏ chức danh đầu tên (NSND, GS, TS…). Quy tắc chuẩn hóa dùng chung với `feat/entity` (spec nhận diện node, mục 6.3) để hai bên khớp nhau.
2. **Tra cứu:** có hai cách.
   - Tra chính xác qua index. Ví dụ node phụ `(:NameKey {key})-[:NAMES]->(:Entity)` có range index trên `key`.
   - Tra gần đúng qua full-text index, phù hợp cho gõ thiếu hoặc sai dấu. Full-text index phân tích từng phần tử của list chuỗi riêng, nên dùng được cho `aliases`:

     ```cypher
     CREATE FULLTEXT INDEX entity_names IF NOT EXISTS FOR (n:Entity) ON EACH [n.name, n.aliases]
     CALL db.index.fulltext.queryNodes('entity_names', $q) YIELD node, score
     ```

     Analyzer cho tiếng Việt cần thử trước khi chốt: có giữ dấu hay không, cách tách từ.
3. **Nhiều ứng viên:** trả danh sách gồm loại, năm sinh, nhóm `path` cấp 2, số cạnh, rồi để người dùng chọn hoặc lọc thêm. Không tự chọn bừa. Đây là đường để chuyển Q10 sang `supported`.

### 5.2. Ép kiểu từng bước theo ontology

Mỗi node trên đường đi mang nhãn lấy từ `source.types` hoặc `target.types` của bước kề nó. Khi có nhiều loại thì dùng biểu thức nhãn `(:Company|Organization)`. Như vậy đường đi sai kiểu bị loại ngay trong truy vấn, và planner cũng lọc được sớm hơn.

### 5.3. Trả node và bằng chứng, không trả tên

```cypher
MATCH p = (s:Entity {node_id: $start})-[:works_for]->(:Company)<-[:works_for]-(t:Person)
WHERE t <> s AND all(r IN relationships(p) WHERE r.max_confidence >= $min_conf)
RETURN t.node_id AS node_id, t.name AS name, count(p) AS support,
       min(reduce(c = 1.0, r IN relationships(p) | c * r.max_confidence)) AS path_confidence
ORDER BY support DESC, path_confidence DESC
LIMIT $limit
```

Mỗi kết quả kèm số đường đi dẫn tới nó và độ tin cậy của đường. Đường đi và bằng chứng dùng để giải thích kết quả, cũng là thứ trang `viewer.html` và báo cáo demo cần.

Lưu ý: `min` ở trên lấy đường đi yếu nhất. Nên chọn và ghi rõ một trong hai cách: đường tốt nhất (`max`) hoặc đường yếu nhất (`min`).

### 5.4. Lọc theo chất lượng cạnh và thời gian

- Có hai chế độ:
  - `strict`: `max_confidence` từ ngưỡng trở lên, hoặc `n_evidence ≥ 2`, hoặc phương pháp `manual`/luật;
  - `lenient`: mọi cạnh được chấp nhận.

  Báo cáo số liệu cho cả hai chế độ.
- Thời gian dùng điều kiện `attr_start_date <= $at AND (attr_end_date IS NULL OR attr_end_date >= $at)`. Để làm được Q09, `feat/relation` phải phân biệt "hiện là", "nguyên", "từng" và ghi ra `start_date`/`end_date`. Đây là yêu cầu cần thống nhất với nhánh đó.

### 5.5. Xử lý hub

- Khi nạp, tính bậc theo loại quan hệ và lưu lên node (`deg_works_for`…).
- Ở bước giữa, bỏ qua node có bậc vượt ngưỡng, hoặc gắn nhãn `:Generic` cho các node quá chung (Việt Nam, đội tuyển quốc gia) và không cho đi xuyên qua chúng.
- Kết quả có đi qua hub thì ghi rõ trong output.

### 5.6. Đo độ chính xác theo số bước

Bản đối chiếu Python chỉ chứng minh Cypher đúng **với graph**. Nó không chứng minh graph đúng với thực tế. Vì vậy cần thêm một bộ câu hỏi trên data thật với đáp án do người đọc mô tả tự ghi (cùng tinh thần nhãn ở spec nhận diện node, mục 6.5), rồi đo precision và recall theo 1, 2, 3 bước.

Bảng p^k cho thấy cần đặt mục tiêu chất lượng cạnh cao đến mức nào:

| Độ đúng mỗi cạnh p | 1 bước | 2 bước | 3 bước | 4 bước |
|---:|---:|---:|---:|---:|
| 0,95 | 0,95 | 0,90 | 0,86 | 0,81 |
| 0,90 | 0,90 | 0,81 | 0,73 | 0,66 |
| 0,80 | 0,80 | 0,64 | 0,51 | 0,41 |

Bảng giả định lỗi các cạnh độc lập với nhau. Thực tế lỗi gộp mention làm sai nhiều cạnh cùng lúc.

### 5.7. Tên quan hệ nghịch đảo

Trường `inverse` trong ontology cho phép viết `employs` thay cho `^works_for`. Khi đó chuỗi quan hệ dễ đọc hơn, và khớp với cách người hỏi diễn đạt nếu sau này chuyển câu hỏi tự nhiên thành chuỗi.

## 6. Xây câu Cypher: cần gì để tăng tốc độ

| Việc | Lý do |
|---|---|
| Xuất phát bằng `node_id` (đã có ràng buộc unique, tức đã có index) | Bước đầu thành tra index một node, thay vì quét cả nhãn |
| Index cho bước tìm node xuất phát (mục 5.1) | Bỏ được việc quét `name`/`aliases` |
| Nhãn loại trên mọi node, hướng và loại quan hệ cụ thể | Bước mở rộng chỉ đi theo loại quan hệ cần; ít dòng trung gian |
| Gom tập node sau mỗi bước bằng `WITH DISTINCT` | Thay vì mang theo mọi đường đi (tăng theo cấp số nhân), chỉ mang tập node hiện tại (tăng tuyến tính). Đổi lại mất quy tắc "không dùng lại cạnh trong một đường"; bản Python phải đổi theo cho cùng ngữ nghĩa, và phải có test cho trường hợp quay lui |
| `LIMIT` và chặn hub (mục 5.5) | Giới hạn chi phí xấu nhất |
| Giữ tham số hóa (đã có) | Neo4j dùng lại kế hoạch thực thi đã lưu |
| Đo bằng `PROFILE` trên graph cỡ thật, ghi p50 và p95, cache lạnh và nóng, theo số bước | Số đo hiện tại (13 node) không dùng để kết luận được |
| Bản Python dùng bảng kề (`node_id` → danh sách cạnh) | Để chạy được trên graph thật làm bản đối chiếu |

Ví dụ dạng gom tập theo từng bước:

```cypher
MATCH (s:Entity {node_id: $start})
MATCH (s)-[r1:works_for]->(c:Company) WHERE r1.max_confidence >= $min_conf
WITH DISTINCT s, c
MATCH (c)<-[r2:works_for]-(t:Person) WHERE t <> s AND r2.max_confidence >= $min_conf
RETURN DISTINCT t.node_id, t.name LIMIT $limit
```

Chưa cần quantified path pattern (`(...){1,3}`) hay `SHORTEST k`: kịch bản hiện là chuỗi cố định. Hai công cụ này hợp với câu hỏi "A và B liên quan thế nào", có thể thêm thành một nhóm câu hỏi riêng ở giai đoạn sau.

## 7. Kế hoạch triển khai

| Giai đoạn | Việc | Phụ thuộc | Đầu ra kiểm được |
|---|---|---|---|
| P0. Sửa baseline | Trả `node_id` thay tên (mục 5.3); nhãn loại cho mọi bước (5.2); bảng kề cho bản Python; thêm test cho trùng tên trong kết quả | Không | Test mới đạt; 7/7 kịch bản vẫn đạt. **Đã làm** |
| P1. Tìm node xuất phát | `name_keys`, index, hàm trả ứng viên, truy vấn nhận `node_id` (5.1) | Quy tắc chuẩn hóa tên của `feat/entity` | Test cho tên có ngoặc, chức danh, sai dấu, trùng tên. **Đã làm một phần:** chỉ mục tên trong bộ nhớ (`resolve.py`), lệnh `find`/`ask`; chưa có index trong Neo4j; chưa dùng quy tắc chuẩn hóa của `feat/entity`; Q10 chưa chuyển `supported` vì định dạng kịch bản không biểu diễn được bước chọn |
| P2. Tốc độ trước khi có data thật | Sinh graph giả cỡ 111k node theo phân bố ở mục 3 (hình sao, có hub); benchmark bằng `PROFILE`; gom tập theo bước, chặn hub, `LIMIT` | Không | Bảng p50/p95 theo số bước, so trước và sau tối ưu |
| P3. Chạy data thật | Nạp `out/` của hai nhánh; viết lại kịch bản theo nhóm câu hỏi ở mục 3.2; chuyển Q02, Q03, Q07 sang `unsupported` nếu đúng như dự đoán; gán đáp án tay | `out/nodes.jsonl`, `edges.jsonl`, `mention_map.jsonl` | Precision, recall theo số bước, chế độ `strict`/`lenient` |
| P4. Thuộc tính và thời gian | Lọc theo `role`, thời gian, độ tin cậy (5.4) | `feat/relation` ghi `start_date`/`end_date` | Q09 thành `supported` |
| P5. Tài liệu bàn giao | `docs/query-scope/query-scope.md`, `docs/report/graph.md`, phần graph của `final.md`; dùng `viewer.html` cho demo | P3 | Đủ đầu ra ở TASK_SPLIT 3.3 |

Đề xuất gửi hai nhánh kia (qua PR vào `main` theo quy tắc TASK_SPLIT mục 1):

- **`feat/relation`:**
  - thêm các quan hệ có nhiều tín hiệu nhất: `plays_for`/`member_of`, `received_award`, `studied_at`, `holds_position`, `born_in`;
  - ghi `start_date`/`end_date`;
  - cân nhắc trích quan hệ từ tên chú thích ("X - Phó Chủ tịch Y", "X tại Y").
- **`feat/entity`:**
  - công khai hàm chuẩn hóa tên để dùng chung;
  - đảm bảo các ảnh chú thích của cùng một người được gộp, vì đây là điều kiện để truy vấn theo tên không trả hàng chục node;
  - `School` → `located_in` → `Place` trích từ tên trường.

## 8. Rủi ro còn mở

- Nạp 111k bản ghi qua sổ cái `:_Ledger`: mỗi lần nạp đọc và so lại toàn bộ sổ cái, và xóa quan hệ bằng `NOT r.rel_key IN $keys` với danh sách khóa rất dài. Chưa đo; có thể chậm.
- Analyzer của full-text index với tiếng Việt chưa thử.
- Số liệu tín hiệu ở mục 3.2 là regex thô. Số cạnh thật do `feat/relation` quyết định.
