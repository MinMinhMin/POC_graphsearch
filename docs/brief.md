# Đề bài: Knowledge Graph POC

Nguồn yêu cầu của dự án. Phần 5 ghi vị trí hiện tại của từng sản phẩm bàn giao.

## 1. Mục tiêu

Nghiên cứu, thiết kế Relationship Ontology và xây dựng Knowledge Graph từ nguồn dữ liệu Entity hiện có.

Mục tiêu là xác định các mối quan hệ giữa các Entity, chuẩn hóa cấu trúc Graph và xây dựng hệ thống có khả năng truy vấn thông tin qua nhiều bước quan hệ (Multi-hop Query).

## 2. Phạm vi thực hiện

Dữ liệu hiện tại đã có Entity và được phân loại theo Domain. Phạm vi nghiên cứu tập trung vào 3 Domain:

- **People & Lifestyle:** cá nhân và các thông tin liên quan đến con người.
- **Economy & Production:** doanh nghiệp, tập đoàn và hoạt động kinh doanh, sản xuất.
- **Society & Events:** sự kiện, chương trình và hoạt động xã hội.

Các nội dung cần thực hiện:

### 2.1. Nghiên cứu và xây dựng Relationship Ontology

- Xác định các loại Relationship giữa các Entity trong cùng Domain và giữa các Domain.
- Phân loại Relationship theo nhóm ngữ nghĩa như Social, Organizational, Business, Production, Event và Ownership.
- Định nghĩa ý nghĩa, chiều quan hệ (Direction), quan hệ nghịch đảo (Inverse Relationship) và các ràng buộc của từng Relationship.
- Xác định điều kiện kết nối giữa Entity nguồn (Source) và Entity đích (Target).
- Xác định các thuộc tính bổ sung của Relationship như thời gian, vai trò, nguồn thông tin và độ tin cậy.
- Xây dựng bộ Ontology có cấu trúc thống nhất, hạn chế trùng lặp và có khả năng mở rộng.

Ví dụ:

| Source Entity | Relationship | Target Entity |
|---|---|---|
| Person | works_for | Company |
| Person | owns | Company |
| Person | participates_in | Event |
| Company | subsidiary_of | Company |
| Company | develops | Project |
| Company | organizes | Event |
| Project | hosts | Event |

### 2.2. Thiết kế cấu trúc và xây dựng Knowledge Graph

- Nghiên cứu, lựa chọn Graph Database phù hợp.
- Thiết kế cấu trúc Graph dựa trên Relationship Ontology đã xây dựng, bao gồm Node, Relationship và Attributes.
- Xây dựng cơ chế ánh xạ Entity hiện có thành các Node trong Graph.
- Xây dựng cơ chế xác định và tạo Relationship giữa các Entity, tận dụng Metadata và LLM khi phù hợp.
- Nghiên cứu hạn chế khi sử dụng LLM để xác định Relationship như Hallucination, quan hệ không chính xác, thiếu thông tin, trùng lặp và chi phí xử lý.
- Xây dựng cơ chế Validate Relationship dựa trên Ontology, Domain và các điều kiện kết nối.
- Đảm bảo dữ liệu Graph có thể cập nhật, mở rộng và hạn chế trùng lặp.

### 2.3. Xác định phạm vi truy vấn (Graph Query Scope)

Xác định những nhóm câu hỏi mà Knowledge Graph có thể hỗ trợ, đặc biệt là các câu hỏi cần truy xuất thông tin qua nhiều bước quan hệ.

Người dùng có thể truy vấn, ví dụ:

- Ông A đang làm việc hoặc giữ chức vụ tại công ty nào?
- Công ty đó đã phát triển hoặc thực hiện những dự án nào?
- Các dự án đó có những hoạt động hoặc sự kiện gì?

Ví dụ về chuỗi quan hệ:

> Phạm Nhật Vượng → Chủ tịch → Vingroup → Có Vinhomes → Phát triển dự án Times City → Có các hoạt động như nhạc nước, hội chợ,...

Cần xác định:

- Các nhóm câu hỏi có thể hỗ trợ.
- Các chuỗi Relationship cần thiết để trả lời từng câu hỏi.
- Khả năng truy vấn nhiều bước (Multi-hop Query).
- Những trường hợp Graph chưa thể hỗ trợ và nguyên nhân.

### 2.4. Triển khai và đánh giá

- Xây dựng chương trình ingest Entity và Relationship vào Graph Database.
- Hỗ trợ tạo mới, cập nhật và xử lý dữ liệu trùng lặp.
- Kiểm thử tính chính xác và nhất quán của các Relationship.
- Đánh giá khả năng truy vấn Graph theo các kịch bản thực tế.
- Tổng hợp các hạn chế và đề xuất hướng cải thiện.

## 3. Sản phẩm bàn giao (Deliverables)

1. **Graph Ontology Document** (D1)
   - Định nghĩa các loại Node, Relationship và Attributes.
   - Mô tả ý nghĩa, chiều quan hệ, quan hệ nghịch đảo và các ràng buộc.
   - Mapping Relationship trong cùng Domain và giữa 3 Domain.
   - Có ví dụ minh họa cụ thể.
2. **Graph Query Scope Document** (D2)
   - Danh sách các nhóm câu hỏi mà Graph có thể hỗ trợ.
   - Các kịch bản truy vấn thực tế và chuỗi Relationship tương ứng.
   - Mô tả khả năng truy vấn nhiều bước và các giới hạn hiện tại.
3. **Exported Graph Data** (D3)
   - File export dữ liệu Graph dưới định dạng JSON.
   - Bao gồm đầy đủ Node, Relationship và Attributes.
4. **Graph Ingestion Source Code** (D4)
   - Code ingest Entity hiện có vào Graph Database.
   - Hỗ trợ tạo Node, Relationship và cập nhật dữ liệu.
   - Có cơ chế xử lý trùng lặp và validate Relationship.
   - Đóng gói bằng Docker để thuận tiện triển khai và kiểm thử.
5. **Demo & Evaluation Report** (D5)
   - Demo quá trình ingest dữ liệu và truy vấn Graph.
   - Đánh giá chất lượng Relationship và tính nhất quán của Graph.
   - Đánh giá khả năng đáp ứng các kịch bản truy vấn đã xác định.
   - Tổng hợp hạn chế và đề xuất hướng phát triển tiếp theo.

## 4. Kết quả kỳ vọng

Hoàn thành một Knowledge Graph POC từ dữ liệu Entity hiện có, bao gồm:

- Bộ Relationship Ontology cho 3 Domain.
- Graph Database với các Node và Relationship tương ứng.
- Khả năng truy vấn thông tin qua nhiều bước quan hệ.
- Source code ingest có thể triển khai bằng Docker.
- Dữ liệu Graph có thể export dưới dạng JSON.
- Báo cáo đánh giá chất lượng và khả năng mở rộng của hệ thống.

## 5. Sản phẩm bàn giao nằm ở đâu

Domain đang làm: People & Lifestyle, dữ liệu `data/branch_B.jsonl`. Hợp đồng dữ liệu giữa các bước: [contract.md](contract.md).

| Sản phẩm | Vị trí | Trạng thái |
|---|---|---|
| D1 Ontology | [ontology/nodes.md](ontology/nodes.md), [ontology/relations.md](ontology/relations.md); máy đọc: `ontology/*.yaml` | có cho người, tổ chức, địa điểm; chưa quét mở các loại quan hệ ngoài danh sách |
| D2 Phạm vi truy vấn | `queries/scenarios.yaml` (mẫu từ mục 2.3); [methods/graph-query.md](methods/graph-query.md) (các dạng câu và luồng xử lý), [reports/graph-query.md](reports/graph-query.md) (loại câu, giới hạn) | có; câu hỏi bị giới hạn ở quan hệ và thuộc tính có trong graph, chưa lọc theo thời gian |
| D3 Graph xuất ra | `python -m src.relation export` dựng `graph.json` từ file kết quả, không cần database; `python -m src.graph export` xuất từ Neo4j; graph mẫu ở `fixtures/graph.json` | có |
| D4 Mã ingest | `src/entity/` (tách node, gom), `src/relation/` (quan hệ), `contract/` (kiểm, dựng graph), `src/graph/` (nạp Neo4j, hỏi đáp), `src/ui/` (giao diện); chạy bằng `docker-compose.yml` hoặc `run.sh` | tách node, gom, quan hệ, nạp Neo4j và hỏi đáp xong; `run.sh` chọn Docker hoặc Podman |
| D5 Báo cáo | [reports/](reports/), [handoff/graph-query.md](handoff/graph-query.md), [slides/graph-query.md](slides/graph-query.md) | có phần tách node, gom, quan hệ, chọn graph database, hỏi đáp; phần tổng hợp cuối (final) chưa viết |
