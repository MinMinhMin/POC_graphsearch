# TASK_SPLIT: Knowledge Graph POC, domain People & Lifestyle

Nguồn yêu cầu: `POC.md`. Nguồn dữ liệu: `branch_B.jsonl`. Domain Economy & Production và Society & Events do team khác làm.

3 nhánh: `feat/entity` (node), `feat/relation` (quan hệ), `feat/graph-query` (graph và truy vấn).

## 1. Cấu trúc repo `main` ban đầu

```
.
├── POC.md
├── TASK_SPLIT.md
├── .gitignore                  # data/  out/
├── requirements.txt            # [chung] thư viện Python của contract/
├── docker-compose.yml          # [graph-query]
├── data/branch_B.jsonl         # không commit
├── contract/                   # [chung]
│   ├── schemas/                # JSON Schema cho các file ở mục 2
│   ├── ids.py                  # quy tắc ID (mục 2.9)
│   ├── validate.py             # quy tắc kiểm cạnh (mục 2.9)
│   ├── path_groups.csv         # nhóm attrs.path và loại node sơ bộ
│   ├── make_path_groups.py     # script sinh path_groups.csv
│   └── tests/                  # test cho contract/, ontology và fixtures
├── ontology/
│   ├── node_types.yaml         # [entity]   loại node của bản ghi trong data
│   ├── mention_types.yaml      # [relation] loại node chỉ được nhắc đến
│   └── relation_types.yaml     # [relation]
├── fixtures/                   # [chung] dữ liệu mẫu và đầu ra mong đợi
├── src/entity/                 # [entity]
├── src/relation/               # [relation]
├── src/graph/                  # [graph-query]
├── queries/scenarios.yaml      # [graph-query]
├── eval/{entity,relation,graph}/
├── docs/{ontology,query-scope,report}/
└── out/                        # file sinh ra, không commit
```

Cài và kiểm tra, chạy từ gốc repo:

```bash
pip install -r requirements.txt
python3 -m unittest discover -s contract/tests -t .
python3 -m contract.make_path_groups      # sinh lại path_groups.csv, giữ node_type đã điền
python3 -m contract.validate --help       # kiểm edges.jsonl ở bước 2 và bước 4
```

### Phải có trên `main` trước khi tách nhánh

| Thành phần | Nội dung ban đầu |
|---|---|
| `contract/schemas/`, `ids.py`, `validate.py` | Theo mục 2 |
| `contract/path_groups.csv` | Sinh bằng script từ **toàn bộ** file. Cột: `level1, level2, record_count, with_description, node_type`. Team điền `node_type`; chưa xác định được thì ghi `unknown` |
| `ontology/node_types.yaml` | `Person` và các loại team gán trong `path_groups.csv` |
| `ontology/mention_types.yaml` | `Company`, `Event`, `Project` (ví dụ của `POC.md`), trừ loại đã có trong `node_types.yaml` |
| `ontology/relation_types.yaml` | Chỉ 7 quan hệ ví dụ của `POC.md` (bảng ở 2.3 bên dưới) |
| `fixtures/` | Cùng định dạng mục 2. Gồm các bản ghi "Phạm Nhật Vượng" lấy từ data và chuỗi ví dụ ở `POC.md` mục 2.3. Dùng để test và để nhánh này chạy được khi nhánh kia chưa xong |
| `queries/scenarios.yaml` | Các câu hỏi và chuỗi quan hệ ví dụ trong `POC.md` mục 2.3 |

Mỗi nhánh chỉ sửa thư mục và file của mình. Sửa `contract/`, `fixtures/`, hoặc đổi tên, bỏ một loại node đã có trên `main` phải qua PR riêng vào `main`, hai nhánh còn lại duyệt.

### Thứ tự chạy pipeline

| Bước | Lệnh | Input | Output |
|---|---|---|---|
| 1 | `entity build` | data | `nodes.jsonl`, `id_map.jsonl` |
| 2 | `relation extract` | data, `path_groups.csv`, ontology | `edges.jsonl` |
| 3 | `entity link` | `nodes.jsonl`, `edges.jsonl` | `mention_map.jsonl` |
| 4 | `graph load` | 4 file trên, ontology | graph database, `rejected_edges.jsonl` |
| 5 | `graph export` | graph database | `graph.json` |

## 2. Định dạng

### 2.1. Input: `data/branch_B.jsonl`

111.335 dòng, mỗi dòng một bản ghi.

| Trường | Kiểu | Ghi chú |
|---|---|---|
| `id` | string | Duy nhất |
| `canonical_name` | string | 20.453 dòng có tên trùng với dòng khác |
| `description` | string hoặc null | 24.288 dòng có giá trị |
| `attrs` | object | 31 khóa, xem dưới |
| `aliases` | list string | 785 dòng khác rỗng |

Khóa trong `attrs` (số dòng có khóa): `tier`, `branch` (111.335, luôn là `B`); `path` (111.332); `dang` (32.676); `source`, `import_batch` (32.563); `refresh`, `g500k_hold` (9.844, object); `category`, `description` (1.887); `where` (1.885); `visual_cues` (1.446, list); `aka` (1.219, list); `describe_source`, `describe_status` (428); `brand` (168, có null); các khóa còn lại dưới 160 dòng.

Gộp `description` và `attrs.description`: 24.393 dòng có mô tả. Data **không có trường quan hệ**.

`attrs.path` có dạng `B › cấp1 › cấp2 › cấp3` (cấp3 có thể thiếu): 24 nhóm cấp 1, 229 nhóm cấp 2.

| Nhóm cấp 1 | Bản ghi (có mô tả) | Nhóm cấp 1 | Bản ghi (có mô tả) |
|---|---|---|---|
| Người nổi tiếng & nhân vật công chúng | 44.946 (19.441) | Đời sống số & công nghệ cá nhân | 1.666 (4) |
| Học tập & Giáo dục | 27.501 (926) | Ẩm thực & ăn uống của con người | 1.648 (99) |
| Quân sự, an ninh & bảo vệ trật tự | 4.712 (45) | Thể thao & vận động | 1.232 (192) |
| Trang phục & diện mạo | 3.960 (1.881) | Biểu diễn nghệ thuật & văn nghệ | 1.051 (580) |
| Thủ công mỹ nghệ & nghề truyền thống | 3.111 (403) | Đời sống tâm linh & tín ngưỡng cá nhân | 867 (61) |
| Chân dung & nhóm người | 2.865 (448) | Thiện nguyện & hoạt động cộng đồng | 837 (23) |
| Sức khỏe & chăm sóc bản thân | 2.771 (11) | Vòng đời & nghi lễ | 727 (169) |
| Nông nghiệp & sinh kế nông thôn | 2.414 (26) | Quan hệ & cộng đồng | 710 (0) |
| Nghề nghiệp & lao động | 2.317 (23) | Chăm sóc & nuôi dưỡng người thân | 621 (29) |
| Giải trí & đời sống tinh thần | 2.180 (5) | Di cư & đời sống xa xứ | 535 (2) |
| Sinh hoạt & gia đình | 2.063 (2) | Tệ nạn, vi phạm & khủng hoảng cá nhân | 317 (1) |
| Giao thông & đi lại thường nhật | 1.979 (20) | Đời sống công sở & lao động trí óc | 302 (2) |

Ngoài ra có 3 bản ghi không có `path`.

### 2.2. `ontology/node_types.yaml` và `mention_types.yaml`

Hai file cùng định dạng. Trong `mention_types.yaml`, `path_groups` để trống và `record_count` bằng 0.

```yaml
- name: Person
  origin: poc              # poc | data
  domain: People & Lifestyle
  meaning: ""
  attributes: []
  path_groups: []          # nhóm attrs.path chứa loại này
  record_count: 0          # đếm trên toàn bộ data
  example_record_ids: []
```

### 2.3. `ontology/relation_types.yaml`

```yaml
- name: works_for
  origin: poc              # poc | data
  group: null              # Social | Organizational | Business | Production | Event | Ownership
  meaning: ""
  source: {types: [Person], domain: People & Lifestyle}
  target: {types: [Company], domain: Economy & Production}
  inverse: ""
  symmetric: false
  constraints: []
  attributes: [role, start_date, end_date]
  extracted_by_team: true
  evidence_count: 0        # số ứng viên trên toàn bộ data
  example_record_ids: []
```

7 quan hệ ban đầu, lấy từ ví dụ trong `POC.md`:

| Quan hệ | Source → Target | Team trích xuất |
|---|---|---|
| `works_for` | Person → Company | Có |
| `owns` | Person → Company | Có |
| `participates_in` | Person → Event | Có |
| `subsidiary_of` | Company → Company | Không, chỉ khai báo |
| `develops` | Company → Project | Không, chỉ khai báo |
| `organizes` | Company → Event | Không, chỉ khai báo |
| `hosts` | Project → Event | Không, chỉ khai báo |

Danh sách đầy đủ và số lượng loại node, loại quan hệ **không chốt trước**: là kết quả của nhánh tương ứng sau khi quét toàn bộ data. Team trích xuất quan hệ có ít nhất một đầu là bản ghi trong data. Các nhóm quan hệ lấy theo `POC.md`; thêm nhóm mới phải có bằng chứng từ data.

### 2.4. `out/nodes.jsonl` và `out/id_map.jsonl`

```json
{"node_id": "", "node_type": "Person", "name": "", "aliases": [], "attributes": {}, "source_ids": [""]}
```

```json
{"record_id": "", "node_id": "", "method": "identity|rule|llm|manual", "confidence": 1.0, "reason": "", "flags": []}
```

`flags` ghi lỗi dữ liệu, ví dụ `name_description_mismatch` (mô tả nói về đối tượng khác với tên).

### 2.5. `eval/relation/candidates.jsonl` (quan hệ ứng viên từ bước quét mở)

```json
{"record_id": "", "field": "description", "subject": "", "phrase": "", "object": "", "evidence": "",
 "method": "metadata|llm|manual", "relation_type": null, "drop_reason": null}
```

### 2.6. `out/edges.jsonl` và `out/mention_map.jsonl`

Mỗi dòng của `edges.jsonl` là một lần quan sát. Đầu quan hệ là bản ghi trong data (`record_id`) hoặc tên được nhắc đến (`mention_id`).

```json
{"relation_type": "works_for",
 "source": {"record_id": ""},
 "target": {"mention_id": "", "name": "Vingroup", "node_type": "Company"},
 "attributes": {"role": "Chủ tịch", "start_date": null, "end_date": null},
 "provenance": {"record_id": "", "field": "description", "evidence": "", "method": "metadata|llm|manual",
                "confidence": 0.9, "extracted_at": ""}}
```

```json
{"mention_id": "", "target_id": "<node_id hoặc mention_id đại diện>", "method": "rule|llm|manual", "confidence": 0.9, "reason": ""}
```

### 2.7. `out/graph.json` và `out/rejected_edges.jsonl`

```json
{"ontology_version": "",
 "nodes": [{"node_id": "", "node_type": "", "name": "", "aliases": [], "attributes": {}, "source_ids": [], "external": false}],
 "relationships": [{"relation_type": "", "source_id": "", "target_id": "", "attributes": {}, "provenance": []}]}
```

`external: true` là node chỉ được nhắc đến, không có bản ghi trong data.

```json
{"edge": {}, "reason": ""}
```

### 2.8. Truy vấn, nhãn và báo cáo

```yaml
# queries/scenarios.yaml   ("^" trước tên quan hệ: đi ngược chiều)
- id: Q01
  group: ""
  question: "Ông A đang làm việc hoặc giữ chức vụ tại công ty nào?"
  relation_chain: [works_for]
  params: {}
  query: ""
  expected: []
  status: supported        # supported | unsupported
  reason: ""               # bắt buộc khi unsupported
```

```json
{"record_id": "", "expected_node_type": "", "same_entity_as": [], "labeler": ""}
```
↑ `eval/entity/labels.jsonl`

```json
{"record_id": "", "expected": [{"relation_type": "", "target": ""}], "labeler": ""}
```
↑ `eval/relation/labels.jsonl`

```json
{"branch": "", "commit": "", "metrics": [{"name": "", "value": 0, "sample_size": 0, "how": ""}]}
```
↑ `out/reports/<nhánh>.json`

### 2.9. Quy tắc ID và kiểm cạnh

- `node_id`: `record_id` nhỏ nhất (theo thứ tự chuỗi) trong nhóm gộp; không gộp thì bằng `record_id`.
- `mention_id`: hash của `node_type` và tên chuẩn hóa (Unicode NFC, chữ thường, gộp khoảng trắng, giữ dấu). Với người, hash thêm `record_id` nguồn để người trùng tên không tự gộp.
- Khóa quan hệ: (`relation_type`, source, target, `start_date`) sau khi áp hai bảng map; quan hệ đối xứng thì sắp xếp hai đầu.
- Cạnh hợp lệ khi: loại có trong ontology; loại node hai đầu đúng khai báo; không tự nối chính mình; đủ `provenance`. Bước 2 dùng loại node sơ bộ trong `path_groups.csv` (`unknown` thì chưa kiểm loại), bước 4 dùng loại node trong `nodes.jsonl`.

## 3. Input và output từng nhánh

Khi phát triển, input do nhánh khác tạo được thay bằng file cùng tên trong `fixtures/`.

### 3.1. `feat/entity`

| Input | Từ |
|---|---|
| `data/branch_B.jsonl`, `contract/path_groups.csv` | `main` |
| `out/edges.jsonl` (cho `entity link`) | `feat/relation` |

| Output | Yêu cầu | POC.md |
|---|---|---|
| `ontology/node_types.yaml` | Loại node xác định từ toàn bộ 111.335 bản ghi; tổng `record_count` bằng 111.335 | 2.2, D1 |
| `out/nodes.jsonl` | Mọi `node_type` có trong `node_types.yaml` | 2.2, D3 |
| `out/id_map.jsonl` | Đúng 111.335 dòng, mỗi bản ghi thuộc đúng một node; dòng gộp có `reason`; gắn `flags` cho bản ghi lỗi | 2.2, 2.4, D3 |
| `out/mention_map.jsonl` | Mọi `target_id` tồn tại; không đủ căn cứ thì không gộp | 2.2 |
| `src/entity/` | Lệnh `entity build`, `entity link`; chạy lại cùng input ra cùng output | 2.4, D4 |
| `docs/ontology/nodes.md` | Loại node, thuộc tính, ví dụ | D1 |
| `eval/entity/labels.jsonl` | Nhãn tay, lấy mẫu ngẫu nhiên phủ mọi loại node | 2.4 |
| `out/reports/entity.json`, `docs/report/entity.md` | Chỉ số: số bản ghi được ánh xạ; số node theo loại; độ đúng loại node; độ đúng khi gộp; độ đúng khi nối mention; số bản ghi gắn cờ; hạn chế | 2.4, D5 |

### 3.2. `feat/relation`

| Input | Từ |
|---|---|
| `data/branch_B.jsonl`, `contract/path_groups.csv` | `main` |
| `ontology/node_types.yaml` | `main` (bản ban đầu), sau đó bản của `feat/entity` |

| Output | Yêu cầu | POC.md |
|---|---|---|
| `eval/relation/candidates.jsonl` | Quét **mở** (không giới hạn danh sách quan hệ) trên toàn bộ 111.335 bản ghi: mô tả của 24.393 bản ghi, tên và `attrs` của tất cả | 2.1, 2.2 |
| `ontology/relation_types.yaml` | Gom từ toàn bộ ứng viên; mỗi loại đủ trường ở 2.3, có `evidence_count` và ví dụ; không có hai loại trùng nghĩa; gồm quan hệ trong domain và giữa 3 domain. Merge bản đầu vào `main` ngay khi có, không đợi trích xong | 2.1, D1 |
| `ontology/mention_types.yaml` | Mọi loại node của đầu quan hệ không có trong `node_types.yaml` | 2.1, D1 |
| `out/edges.jsonl` | 100% qua `validate.py`; cạnh từ văn bản có `evidence` trích nguyên văn; cạnh từ metadata ghi rõ trường nguồn | 2.2, D3 |
| `src/relation/` | Lệnh `relation extract`; trích bằng metadata và LLM khi phù hợp; kiểm bằng chứng | 2.2, D4 |
| `docs/ontology/relations.md` | Nhóm, ý nghĩa, chiều, nghịch đảo, ràng buộc, điều kiện Source/Target, thuộc tính, mapping giữa các domain, ví dụ | 2.1, D1 |
| `eval/relation/labels.jsonl` | Nhãn tay, lấy mẫu ngẫu nhiên phủ mọi loại quan hệ | 2.4 |
| `out/reports/relation.json`, `docs/report/relation.md` | Chỉ số: số bản ghi đã quét; số ứng viên và số bị bỏ; số loại; số cạnh mỗi loại; precision, recall; số cạnh bị loại khi validate; chi phí LLM. Phân tích hạn chế của LLM: hallucination, sai, thiếu, trùng, chi phí | 2.2, 2.4, D5 |

### 3.3. `feat/graph-query`

| Input | Từ |
|---|---|
| `fixtures/` | `main` |
| `out/nodes.jsonl`, `id_map.jsonl`, `mention_map.jsonl` | `feat/entity` |
| `out/edges.jsonl` | `feat/relation` |
| `ontology/*.yaml` | `feat/entity`, `feat/relation` |

| Output | Yêu cầu | POC.md |
|---|---|---|
| `docs/report/graph_db.md` | So sánh, chọn Graph Database; cấu trúc Node, Relationship, Attributes trong database | 2.2 |
| `src/graph/` | Lệnh `graph load`, `graph export`. Đọc loại node, loại quan hệ từ ontology, **không viết cứng**. Tạo mới, cập nhật; nạp lại cùng input không sinh trùng; gộp bằng chứng cùng khóa; gọi `validate.py`; loại cạnh lấy từ mô tả của bản ghi bị cờ `name_description_mismatch` | 2.2, 2.4, D4 |
| `docker-compose.yml` | Từ bản checkout sạch, một lệnh chạy database và pipeline | D4 |
| `out/graph.json` | Đủ node, quan hệ, thuộc tính; nạp lại vào database trống cho cùng số lượng | D3 |
| `out/rejected_edges.jsonl` | Mọi cạnh bị loại kèm lý do | 2.2 |
| `queries/scenarios.yaml` | Các nhóm câu hỏi và kịch bản thực tế, có chuỗi quan hệ, truy vấn nhiều bước, đáp án mong đợi; trường hợp chưa hỗ trợ kèm nguyên nhân | 2.3 |
| `docs/query-scope/query-scope.md` | Nhóm câu hỏi, kịch bản, chuỗi quan hệ, khả năng multi-hop và giới hạn | 2.3, D2 |
| `out/reports/graph.json`, `docs/report/graph.md` | Chỉ số: số node, quan hệ nạp được; cạnh bị loại theo lý do; kết quả test nạp lại, cập nhật, export; lỗi nhất quán; kịch bản đạt trên tổng số; thời gian truy vấn theo số bước | 2.4, D5 |
| `docs/report/final.md` | Demo ingest và truy vấn; ghép 3 báo cáo; hạn chế và hướng phát triển | 2.4, D5 |

`D1`–`D5` là 5 sản phẩm bàn giao ở mục 3 của `POC.md`: Ontology Document, Query Scope Document, Exported Graph Data, Ingestion Source Code, Demo & Evaluation Report.
