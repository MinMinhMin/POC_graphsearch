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
│   ├── merge.py                # quy tắc dựng graph (mục 2.10)
│   ├── check.py                # kiểm cấu trúc và liên kết file (mục 2.11)
│   ├── path_groups.csv         # nhóm attrs.path và loại node sơ bộ
│   ├── record_flags.csv        # cờ lỗi và loại node theo từng bản ghi (mục 2.12)
│   ├── make_path_groups.py     # script sinh path_groups.csv
│   └── tests/                  # test cho contract/, ontology và fixtures
├── ontology/
│   ├── node_types.yaml         # [entity]   loại node của bản ghi trong data
│   ├── mention_types.yaml      # [relation] loại node chỉ được nhắc đến
│   └── relation_types.yaml     # [relation]
├── fixtures/                   # [chung] dữ liệu mẫu và đầu ra mong đợi
│   └── update/                 # lô nạp thứ hai và graph mong đợi sau khi nạp
├── src/entity/                 # [entity]       mỗi thư mục src có requirements.txt riêng
├── src/relation/               # [relation]
├── src/graph/                  # [graph-query]
├── queries/scenarios.yaml      # [graph-query]
├── eval/{entity,relation,graph}/   # nhãn và dữ liệu test của từng nhánh
├── docs/{ontology,query-scope,report}/
└── out/                        # file sinh ra, không commit
```

Cài và kiểm tra, chạy từ gốc repo:

```bash
pip install -r src/<nhánh>/requirements.txt      # <nhánh>: entity | relation | graph; đã gồm requirements.txt chung
python3 -m unittest discover -s contract/tests -t .
python3 -m contract.make_path_groups             # sinh lại path_groups.csv, giữ node_type đã điền
python3 -m contract.validate --help              # kiểm cạnh ở bước 2 và bước 4
python3 -m contract.check --dir fixtures         # kiểm cấu trúc và liên kết file
```

### Phải có trên `main` trước khi tách nhánh

| Thành phần | Nội dung ban đầu |
|---|---|
| `contract/schemas/`, `ids.py`, `validate.py`, `merge.py`, `check.py` | Theo mục 2 |
| `contract/path_groups.csv` | Sinh bằng script từ **toàn bộ** file. Cột: `level1, level2, record_count, with_description, node_type`. `node_type` là `Person` hoặc `Other` (mục 2.2), chỉ dùng để kiểm sơ bộ; chưa xác định được thì ghi `unknown` |
| `contract/record_flags.csv` | Cờ lỗi dữ liệu và loại node cho từng bản ghi đã kiểm tra, theo mục 2.12 |
| `ontology/node_types.yaml` | `Person` và `Other` |
| `ontology/mention_types.yaml` | `Company`, `Event`, `Project` (ví dụ của `POC.md`), trừ loại đã có trong `node_types.yaml` |
| `ontology/relation_types.yaml` | Chỉ 7 quan hệ ví dụ của `POC.md` (bảng ở 2.3 bên dưới) |
| `fixtures/` | Cùng định dạng mục 2. Gồm các bản ghi "Phạm Nhật Vượng" lấy từ data, chuỗi ví dụ ở `POC.md` mục 2.3 và bản ghi giả (ID `fx-`) cho các trường hợp còn lại. Dùng để test và để nhánh này chạy được khi nhánh kia chưa xong |
| `queries/scenarios.yaml` | Các câu hỏi và chuỗi quan hệ ví dụ trong `POC.md` mục 2.3 |

Mỗi nhánh chỉ sửa thư mục và file của mình; thêm loại node, loại quan hệ, kịch bản truy vấn thì không cần sửa `contract/` hay `fixtures/`. Sửa `contract/`, `fixtures/`, hoặc đổi tên, bỏ một loại node hay loại quan hệ đã có trên `main` phải qua PR riêng vào `main`, hai nhánh còn lại duyệt.

### Thứ tự chạy pipeline

| Bước | Lệnh | Đọc | Ghi vào `--out` |
|---|---|---|---|
| 1 | `python3 -m src.entity build` | `--data`, `--record-flags`, `--ontology` | `nodes.jsonl`, `id_map.jsonl` |
| 2 | `python3 -m src.entity group` | `nodes.jsonl`, `id_map.jsonl` trong `--out`; mô hình gom (`--model`) | `membership.jsonl`, `persons.jsonl`, `suggestions.jsonl`, `grouping_summary.json` |
| 3 | `python3 -m src.relation extract` | `--data`, `--ontology`; `nodes.jsonl`, `id_map.jsonl`, `membership.jsonl` trong `--out` | `edges.jsonl` |
| 4 | `python3 -m src.entity link` (**chưa có lệnh này**; cạnh hiện tại không dùng `mention_id` nên không cần) | `--in` (`nodes.jsonl`, `edges.jsonl`), `--data`, `--ontology` | `mention_map.jsonl` |
| 5 | `python3 -m src.graph load [--reset]` | `--in` (`nodes.jsonl`, `id_map.jsonl`, `edges.jsonl`; thêm `mention_map.jsonl`, `membership.jsonl`, `persons.jsonl` nếu có, theo mục 2.10), `--ontology` | graph database, `rejected_edges.jsonl` |
| 6 | `python3 -m src.graph export` | graph database, `--ontology` | `graph.json` |

Giá trị mặc định: `--data data/branch_B.jsonl`, `--record-flags contract/record_flags.csv`, `--ontology ontology`, `--in out`, `--out out`. Mã thoát 0 là thành công. `load` tạo mới và cập nhật vào database hiện có; `--reset` xóa database trước khi nạp. Thông tin kết nối database do `feat/graph-query` quy định.

Chạy bước nạp và xuất trên dữ liệu mẫu (`fixtures/` có sẵn kết quả các bước trước; nó chưa có `membership.jsonl`, `persons.jsonl` nên không chạy được bước 2, 3 và không kiểm được phần người đã gom ở 2.10):

```bash
python3 -m src.graph load --in fixtures --ontology fixtures --reset
python3 -m src.graph load --in fixtures/update --ontology fixtures
python3 -m src.graph export --ontology fixtures      # out/graph.json phải khớp fixtures/update/graph.json
                                                     # (không so ontology_version và thứ tự node, quan hệ, bằng chứng)
```

## 2. Định dạng

### 2.1. Input: `data/branch_B.jsonl`

101.153 dòng, mỗi dòng một bản ghi.

Đây là data **đã bỏ 10.182 bản ghi chép** (giống nhau mọi thứ trừ `id`, `g500k_hold`, `refresh`). Ai nhận file gốc 111.335 dòng thì chạy `python3 -m src.entity dedup` một lần: lệnh giữ bản gốc ở `data/branch_B.original.jsonl`, lọc `data/branch_B.jsonl` tại chỗ và ghi id bị bỏ cùng id được giữ vào `contract/duplicate_records.csv`. Còn đúng một cặp chép được giữ vì `fixtures/` dùng cả hai bản.

| Trường | Kiểu | Ghi chú |
|---|---|---|
| `id` | string | Duy nhất |
| `canonical_name` | string | 627 dòng có tên trùng với dòng khác |
| `description` | string hoặc null | 14.432 dòng có giá trị |
| `attrs` | object | 31 khóa, xem dưới |
| `aliases` | list string | 718 dòng khác rỗng |

Khóa trong `attrs` (số dòng có khóa): `tier`, `branch` (101.153, luôn là `B`); `path` (101.150); `dang` (28.755); `source`, `import_batch` (28.658); `refresh`, `g500k_hold` (2, object); `category`, `description` (1.684); `where` (1.683); `visual_cues` (1.259, list); `aka` (1.062, list); `describe_source`, `describe_status` (372); `brand` (142, có null); các khóa còn lại dưới 160 dòng.

Gộp `description` và `attrs.description`: 14.537 dòng có mô tả. Data **không có trường quan hệ**.

`attrs.path` có dạng `B › cấp1 › cấp2 › cấp3` (cấp3 có thể thiếu): 24 nhóm cấp 1, 229 nhóm cấp 2.

| Nhóm cấp 1 | Bản ghi (có mô tả) | Nhóm cấp 1 | Bản ghi (có mô tả) |
|---|---|---|---|
| Người nổi tiếng & nhân vật công chúng | 36.562 (11.339) | Đời sống số & công nghệ cá nhân | 1.666 (4) |
| Học tập & Giáo dục | 27.499 (926) | Ẩm thực & ăn uống của con người | 1.600 (54) |
| Quân sự, an ninh & bảo vệ trật tự | 4.682 (34) | Thể thao & vận động | 1.167 (127) |
| Trang phục & diện mạo | 3.085 (1.008) | Biểu diễn nghệ thuật & văn nghệ | 795 (324) |
| Thủ công mỹ nghệ & nghề truyền thống | 2.926 (218) | Đời sống tâm linh & tín ngưỡng cá nhân | 836 (32) |
| Chân dung & nhóm người | 2.710 (294) | Thiện nguyện & hoạt động cộng đồng | 835 (21) |
| Sức khỏe & chăm sóc bản thân | 2.765 (6) | Vòng đời & nghi lễ | 646 (88) |
| Nông nghiệp & sinh kế nông thôn | 2.401 (13) | Quan hệ & cộng đồng | 710 (0) |
| Nghề nghiệp & lao động | 2.303 (13) | Chăm sóc & nuôi dưỡng người thân | 607 (16) |
| Giải trí & đời sống tinh thần | 2.178 (3) | Di cư & đời sống xa xứ | 535 (2) |
| Sinh hoạt & gia đình | 2.058 (1) | Tệ nạn, vi phạm & khủng hoảng cá nhân | 317 (1) |
| Giao thông & đi lại thường nhật | 1.966 (12) | Đời sống công sở & lao động trí óc | 301 (1) |

Ngoài ra có 3 bản ghi không có `path`.

### 2.2. `ontology/node_types.yaml` và `mention_types.yaml`

Hai file cùng định dạng. Trong `mention_types.yaml`, `path_groups` để trống và `record_count` bằng 0. Mọi `node_type` ghi trong `path_groups.csv` (trừ `unknown`) phải có trong `node_types.yaml`. Khi một loại đã vào `node_types.yaml`, `feat/relation` bỏ nó khỏi `mention_types.yaml`.

Node tạo từ bản ghi chỉ có hai loại: `Person` (một người cụ thể) và `Other` (mọi thứ còn lại, **chưa phân loại**, sẽ chia sau). Khi kiểm cạnh, `Other` đứng được ở mọi đầu quan hệ nhận ít nhất một loại khác `Person` (ví dụ đích `Company` của `works_for`), và không bao giờ đứng được ở đầu chỉ nhận `Person`. Loại của đối tượng chỉ được nhắc đến (`mention_types.yaml`) không đổi.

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
{"record_id": "", "node_id": "", "method": "identity|rule|llm|manual", "confidence": 1.0, "reason": "", "flags": [], "role": "subject|mentioned"}
```

Một bản ghi có thể ứng với **nhiều node**: mỗi người tách được từ `canonical_name` hoặc mô tả là một node `Person` có `node_id` dạng `<record_id>~p<số>` (tổ chức `~o<số>`, địa điểm `~l<số>`, xem mục "Tổ chức và địa điểm đã gom" dưới đây). Node của chính bản ghi có `node_id` là `record_id`. Mỗi bản ghi có ít nhất một dòng `id_map`. `role` cho biết node đó nói về chính bản ghi (`subject`) hay là người được nhắc (`mentioned`); thiếu `role` nghĩa là `subject`. Một bản ghi có nhiều nhất một `subject`: node `Other` của nó, hoặc người duy nhất trong `canonical_name`; `canonical_name` có từ hai người thì không có.

`flags` ghi lỗi dữ liệu, ví dụ `name_description_mismatch` (mô tả nói về đối tượng khác với tên). Các cờ đã kiểm tra trước nằm ở mục 2.12.

Khóa của một dòng `id_map` là cặp (`record_id`, `node_id`), **không phải riêng `record_id`**. Bảng record → node dựng bằng `contract.ids.record_map`; cờ của một bản ghi là gộp cờ của mọi dòng cùng `record_id`.

#### Người đã gom: `out/membership.jsonl`, `out/persons.jsonl`, `out/suggestions.jsonl`

Bước gom tìm các node `Person` cùng chỉ một người. `nodes.jsonl` và `id_map.jsonl` **không đổi**: một người xuất hiện ở năm bản ghi vẫn là năm node.

`membership.jsonl`, mỗi node `Person` đúng một dòng:

```json
{"node_id": "", "person_id": "", "status": "grouped|single|name_only|test_record", "score": 0.99}
```

`persons.jsonl`, mỗi người một dòng:

```json
{"person_id": "", "name": "", "aliases": [], "node_ids": [""], "source_ids": [""]}
```

`suggestions.jsonl`, cặp người **có thể** là một nhưng chưa gộp (không dùng khi dựng graph):

```json
{"person_id_a": "", "person_id_b": "", "score": 0.75}
```

- `person_id` là `node_id` nhỏ nhất (theo thứ tự chuỗi) trong `node_ids`, nên trông giống một `node_id`. Trong `nodes.jsonl`, `id_map.jsonl`, `edges.jsonl` chuỗi đó chỉ **một node**; trong `persons.jsonl` và `graph.json` nó chỉ **cả người**.
- `node_ids` của một người khớp đúng các dòng `membership` cùng `person_id`; `source_ids` là hợp `source_ids` của các node đó.
- `status`: `grouped` người có từ hai node; `single` có đem so nhưng không gộp với ai; `name_only` node chỉ có cái tên nên không đem so; `test_record` node của bản ghi thử. `score` chỉ có ở `grouped`, còn lại là `null`.
- Tên người **không duy nhất**. Không gộp theo tên.
- Ba file này chưa có schema trong `contract/`, `contract.check` chưa kiểm.

#### Tổ chức và địa điểm đã gom (nhánh `spike/multi-type`, chưa vào `main`)

`entity build --types Person Organization Location` tách thêm node `Organization` (`<record_id>~o<số>`) và `Location` (`<record_id>~l<số>`); `node_types.yaml` có đủ ba loại cộng `Other`. Mỗi loại gom riêng bằng mô hình riêng (`entity group --type <loại>`), cùng ý nghĩa và cùng cách đọc như phần Người ở trên, chỉ đổi tên file và khóa:

| Loại | File trong thư mục ra | Khóa nhóm |
|---|---|---|
| `Person` | `membership.jsonl`, `persons.jsonl`, `suggestions.jsonl`, `grouping_summary.json` | `person_id` |
| `Organization` | `membership.organization.jsonl`, `organizations.jsonl`, `suggestions.organization.jsonl`, `grouping_summary.organization.json` | `organization_id` |
| `Location` | `membership.location.jsonl`, `locations.jsonl`, `suggestions.location.jsonl`, `grouping_summary.location.json` | `location_id` |

- Mã nhóm cũng là `node_id` nhỏ nhất của nhóm. Một loại chỉ có bốn file khi đã được gom; lệnh `group` chỉ chạy khi mô hình qua cổng đo, hoặc khi người dùng chấp nhận mô hình chưa qua cổng bằng `--accept-failed-gate`. `Organization` từng thuộc trường hợp sau (nhóm “tên khác nhau” đúng khoảng 92% trên test Wikipedia, thấp hơn mốc 95%), rồi người dùng bỏ gom vì Codex chấm trên data thật cho cặp gộp chỉ đúng 57,5% (`docs/report/multi-type.md` mục 3.1 và 4.5). Lệnh `group --type <loại> --no-merge` ghi đủ bốn file nhưng không gộp gì (mỗi node một nhóm, `grouping_summary.<loại>.json` ghi `merged: false`): `Organization` trên `out/multi` hiện ở dạng này, nên `organization_id` bằng `node_id` và không có tổ chức nào có hai node. Trên `out/multi-update` (08/12) `Organization` được gom lại bằng mô hình đã dạy thêm và qua cổng đo theo mức người dùng chọn (mỗi nhóm cặp đúng trên 85%, `docs/report/organization-grouping.md`). Loại không có file gom nào thì mỗi node của nó đứng riêng.
- Tên địa điểm và tổ chức **không duy nhất**, và mô hình gom địa điểm còn để cùng một nơi ở nhiều nhóm (tên "Việt Nam" nằm ở 2.915 nhóm, tổ chức "Bộ Giáo dục và Đào tạo" ở 11 nhóm trên data hiện tại). Truy vấn theo tên phải lấy hợp mọi nhóm cùng tên, không giả định một tên là một nhóm. Số đo: `docs/report/multi-type.md`.
- `edges.jsonl` có thêm cạnh người – địa điểm (`born_in`, `lives_in`), địa điểm – địa điểm và tổ chức – địa điểm (`located_in`), người – tổ chức (`works_for`, `owns`, `member_of`) và tổ chức – tổ chức (`subsidiary_of`, `collaborates_with`); Trên `out/multi` hiện có 16.974 cạnh (người – tổ chức 7.884, tổ chức – tổ chức 623, tổ chức – địa điểm 2.877); cạnh có tổ chức lặp theo từng bản ghi vì tổ chức chưa gom. Codex chấm cạnh có tổ chức của lần chạy đầu (tổ chức còn gom): đúng 97,5% (người – tổ chức), 90,0% (tổ chức – tổ chức), 95,0% (tổ chức – địa điểm), nhưng tổ chức – địa điểm chỉ bắt được khoảng 5% cặp có quan hệ; 4.459 cạnh của lần chạy sau chưa chấm; số ở `docs/report/multi-type.md` mục 5. Đầu cạnh vẫn là `{"node_id": …}`; đổi sang mã nhóm theo bảng trên (tra file `membership` của loại đầu cạnh) lúc dựng graph, giống người ở mục 2.10. Loader của `feat/graph-query` cần làm bước này cho tổ chức và địa điểm; hướng dẫn hiện chỉ viết cho người (`docs/handoff/graph-query.md`).

### 2.5. `eval/relation/candidates.jsonl` (quan hệ ứng viên từ bước quét mở)

```json
{"record_id": "", "field": "description", "subject": "", "phrase": "", "object": "", "evidence": "",
 "method": "metadata|llm|manual", "relation_type": null, "drop_reason": null}
```

### 2.6. `out/edges.jsonl` và `out/mention_map.jsonl`

Mỗi dòng của `edges.jsonl` là một lần quan sát. Đầu quan hệ là bản ghi trong data (`record_id`), một node có sẵn trong `nodes.jsonl` (`{"node_id": ""}`, dùng cho node người tách ra từ dòng; người sau khi gom tra qua `membership.jsonl`) hoặc tên được nhắc đến (`mention_id`).

```json
{"relation_type": "works_for",
 "source": {"record_id": ""},
 "target": {"mention_id": "", "name": "Vingroup", "node_type": "Company"},
 "attributes": {"role": "Chủ tịch", "start_date": null, "end_date": null},
 "provenance": {"record_id": "", "field": "description", "evidence": "", "method": "metadata|llm|model|manual",
                "confidence": 0.9, "extracted_at": ""}}
```

```json
{"mention_id": "", "target_id": "<node_id hoặc mention_id đại diện>", "method": "rule|llm|manual", "confidence": 0.9, "reason": ""}
```

- `method: model` là cạnh do mô hình phân loại tìm ra (feat/relation dùng model lọc trên máy và dịch vụ Jev).
- `provenance.record_id` là bản ghi chứa bằng chứng. `provenance.field` là tên trường, trường trong `attrs` viết dạng chấm: `canonical_name`, `description`, `attrs.description`, `attrs.where`.
- Cạnh có `method` khác `metadata`: `evidence` là đoạn trích nguyên văn từ trường đó.
- `attributes` không dùng khóa `conflicts` (dành cho mục 2.10).
- `mention_map` chỉ nối hai mention cùng `node_type`.

Cạnh `Person`–`Person` hiện có của `feat/relation`:

- Hai đầu là `{"node_id": …}` của hai node **cùng đứng trong bản ghi bằng chứng**. Đầu quan hệ không ghi `person_id`.
- Mỗi cặp người (hai `person_id`) chỉ được xét một lần, từ một bản ghi được chọn; cặp có quan hệ ra đúng một cạnh. Cạnh đó là quan hệ giữa hai **người**: đổi đầu qua `membership.jsonl` theo mục 2.10. Cặp đứng chung ở nhiều bản ghi vẫn chỉ có một bằng chứng.
- `attributes` của cạnh `Person`–`Person` là `{}`. Cạnh người – tổ chức (`works_for`, `member_of`, `owns`, có khi chạy nhiều loại node) có đủ ba khóa `role`, `start_date`, `end_date`, giá trị `null` khi câu bằng chứng không nêu hoặc chưa đủ chắc; `role` chép nguyên chữ trong câu, ngày dạng `YYYY`, `YYYY-MM` hoặc `YYYY-MM-DD`. `start_date` nằm trong khóa quan hệ ở mục 2.10. `method` là `model`; `confidence` là xác suất mô hình trả cho loại quan hệ đã chọn.
- Không có đầu `mention_id`, nên chưa có `mention_map.jsonl`.
- Quan hệ đối xứng: thứ tự `source`, `target` trong `edges.jsonl` không mang nghĩa.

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
# queries/scenarios.yaml   ("^" trước tên quan hệ: đi ngược chiều; quan hệ đối xứng đi được cả hai chiều)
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

Kịch bản `supported` phải có `relation_chain` gồm các quan hệ có trong ontology. Kịch bản `unsupported` được để chuỗi rỗng hoặc nêu quan hệ chưa có. `fixtures/scenarios.yaml` là đáp án cố định trên `fixtures/graph.json`.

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

- `node_id`: `record_id` nhỏ nhất (theo thứ tự chuỗi) trong nhóm gộp; không gộp thì bằng `record_id`. Node người tách ra từ bản ghi đó: thêm hậu tố `~p<số>` (mục 2.4).
- Đầu quan hệ `{"record_id": …}` trỏ tới node `subject` của bản ghi (hoặc node duy nhất của nó). Bản ghi có nhiều node mà không có `subject` thì đầu quan hệ ghi thẳng `node_id`. Đầu `{"node_id": …}` giữ nguyên node đó, không áp `id_map` hay `mention_map`.
- `mention_id`: hash của `node_type` và tên chuẩn hóa (Unicode NFC, chữ thường, gộp khoảng trắng, giữ dấu). Với người, hash thêm `record_id` nguồn để người trùng tên không tự gộp.
- Khóa quan hệ: (`relation_type`, source, target, `start_date`) sau khi áp hai bảng map; quan hệ đối xứng thì sắp xếp hai đầu. Khi dựng graph, hai đầu được đổi tiếp sang `person_id` trước khi lập khóa (mục 2.10).
- Cạnh hợp lệ khi: loại có trong ontology; loại node hai đầu đúng khai báo (hoặc là `Other` theo mục 2.2); không tự nối chính mình; đủ `provenance`. Bước 2 dùng loại node sơ bộ trong `path_groups.csv` (`unknown` thì chưa kiểm loại), bước 4 dùng loại node trong `nodes.jsonl`.
- Bước 4 còn loại cạnh lấy từ `description` hoặc `attrs.description` của bản ghi bị cờ `name_description_mismatch`.

### 2.10. Dựng graph từ cạnh được chấp nhận

Quy ước của team (`POC.md` không quy định chi tiết). `merge.py` cài đặt phần gộp; `graph.json` trong `fixtures/` là kết quả mong đợi.

| Đối tượng | Quy tắc |
|---|---|
| Node có bản ghi | Mọi dòng của `nodes.jsonl` **không có trong `membership.jsonl`**, giữ nguyên trường, thêm `external: false` |
| Node người đã gom | Mỗi dòng `persons.jsonl` một node: `node_id` là `person_id`; `node_type` là `Person`; `name`, `aliases`, `source_ids` lấy từ dòng đó; `attributes` là `{"members": {<node_id>: <attributes của node đó trong nodes.jsonl>}}`; `external: false`. Node thành viên không thành node riêng (node trùng chữ với `person_id` cũng được thay bằng node người) |
| Node ngoài | Chỉ tạo khi có ít nhất một cạnh được chấp nhận trỏ tới. `node_id` là `mention_id` đại diện (cuối chuỗi `mention_map`). `name` là cách viết của mention đại diện có nhiều quan sát khác nhau nhất (bằng nhau lấy chuỗi nhỏ nhất); `aliases` là các cách viết khác của mọi mention trỏ về nó, đã sắp xếp. Tính trên mọi cạnh trong `edges.jsonl`, kể cả cạnh bị loại. `attributes: {}`, `source_ids: []` (`merge.external_node`) |
| Quan hệ | Một quan hệ cho mỗi khóa ở 2.9. Quan hệ đối xứng lưu `source_id` nhỏ hơn `target_id` |
| Bằng chứng | Trùng (`record_id`, `field`, `evidence`, `method`) thì giữ một bản: `confidence` cao hơn, rồi `extracted_at` mới hơn (`merge.merge_provenance`) |
| Thuộc tính | Lấy giá trị khác rỗng của cạnh có `confidence` cao nhất (bằng nhau: `extracted_at` mới hơn, rồi cạnh đọc trước). Giá trị khác ghi vào `attributes.conflicts.<tên>` (`merge.merge_attributes`) |

#### Người đã gom: thứ tự xử lý một cạnh

1. Phân giải hai đầu theo 2.9, được hai `node_id`.
2. Kiểm cạnh (`validate.py`) trên hai `node_id` đó, với loại node trong `nodes.jsonl` và cờ của bản ghi.
3. Đổi mỗi đầu có trong `membership.jsonl` sang `person_id`.
4. Hai đầu thành cùng một người thì cạnh bị loại, vào `rejected_edges.jsonl`.
5. Quan hệ đối xứng: sắp hai đầu **sau** bước 3 (thứ tự theo `person_id` có thể ngược với thứ tự theo `node_id`).
6. Gộp theo khóa, bằng chứng, thuộc tính như bảng trên. `provenance` giữ nguyên: `record_id` vẫn là bản ghi chứa câu bằng chứng.

`membership.jsonl` và `persons.jsonl` đi cùng nhau. Thiếu một trong hai, `membership` trỏ tới node không có hoặc không phải `Person`, hoặc hai file không khớp nhau thì loader báo lỗi và không nạp. Node `Person` không có trong `membership` đứng thành node riêng; không có hai file này thì mọi node đứng riêng, nên `fixtures/` giữ nguyên kết quả.

#### Cập nhật (nạp thêm lô)

Kết quả phải bằng dựng một lần từ hợp mọi cạnh đã nạp, nên loader giữ đủ thuộc tính của từng cạnh và giữ cạnh ở dạng gốc (đầu `node_id`), chỉ đổi sang `person_id` lúc dựng.

| File trong lô | Thay dữ liệu cũ thế nào |
|---|---|
| `nodes.jsonl` | Gom `source_ids` của **cả lô** trước, xóa mọi node cũ có chung `source_ids`, rồi mới thêm mọi node của lô. Không xóa từng node một: nhiều node của một bản ghi có chung `source_ids`. Lô phải liệt kê đủ node và đủ `source_ids` của những bản ghi nó đụng tới |
| `id_map.jsonl` | Bản ghi nào có trong lô thì mọi dòng cũ của bản ghi đó bị thay; khóa dòng là (`record_id`, `node_id`) |
| `mention_map.jsonl` | Dòng mới thay dòng cũ cùng `mention_id` |
| `membership.jsonl`, `persons.jsonl` | Luôn là bản đầy đủ của cả graph: lô có hai file này thì thay toàn bộ bản cũ, không có thì giữ bản cũ |
| `edges.jsonl` | Cộng thêm; dòng giống hệt chỉ tính một lần |

Tách một nhóm gộp ở `nodes.jsonl`, hoặc chạy lại pipeline trên cả data (cạnh cũ không tự mất), thì nạp lại bằng `--reset`. `rejected_edges.jsonl` chứa cạnh bị loại của lô vừa nạp, chép nguyên cạnh gốc vào `edge`.

### 2.11. Kiểm file: `contract.check`

```bash
python3 -m contract.check --dir <thư mục> [--ontology <thư mục>] [--data <records.jsonl>] [--record-flags <file>]
```

Kiểm các file có trong thư mục theo schema và liên kết giữa chúng: `id_map` khớp `nodes`, phủ đủ data và có đủ cờ đã khai ở `record_flags.csv` (mục 2.12); `mention_id` đúng quy tắc; `evidence` có trong trường nguồn; `mention_map` trỏ đúng, không vòng; `graph.json` khớp ontology, không trùng khóa, không thiếu cạnh được chấp nhận. Loại node hai đầu của từng cạnh do `validate.py` kiểm. Mã thoát: 0 đạt, 1 có lỗi, 2 không có file nào để kiểm. Chỉ file có mặt mới được kiểm, nên xem dòng `đã kiểm:`.

**Chưa sửa:** phần kiểm `graph.json` chưa hiểu node người đã gom ở 2.10. Nó đòi `node_id` là `record_id` nhỏ nhất trong `source_ids`, đòi mọi dòng `nodes.jsonl` có mặt trong graph, và đối chiếu cạnh mà không qua `membership`. Vì vậy một `graph.json` dựng **đúng** 2.10 từ dữ liệu hiện tại vẫn bị báo hàng chục nghìn lỗi. Các file đầu vào kiểm bình thường. Cho tới khi `contract/check.py` được sửa, đừng đổi cách dựng graph để làm vừa lệnh kiểm này.

### 2.12. `contract/record_flags.csv`

Việc bỏ bản chép (2.1) là thay đổi duy nhất trên `branch_B.jsonl`. Lỗi dữ liệu và loại node đã kiểm tra theo từng bản ghi nằm ở file này; căn cứ và cách lọc ở `docs/report/branch_B_domain_audit.md`.

```csv
record_id,flags,node_type,reason
```

UTF-8, mỗi `record_id` một dòng, sắp theo `record_id`; nhiều cờ ngăn bằng `|`; mỗi dòng có ít nhất `flags` hoặc `node_type`.

| Giá trị | Số dòng | Nghĩa | Cách xử lý |
|---|---:|---|---|
| `name_description_mismatch` | 42 | Mô tả nói về đối tượng khác hoặc là rác wiki | Không dùng mô tả để gộp hay làm thuộc tính; bước 4 loại cạnh lấy từ mô tả (2.9) |
| `name_noise` | 257 | Tên có ghi chú biên tập, ký tự Cyrillic, lặp chữ hoặc mã số | Dọn tên cho node, giữ tên gốc trong `aliases` |
| `test_record` | 5 | Bản ghi thử hoặc placeholder | Không gộp với bản ghi thật |
| `composite_name` | 11 | Tên ghép công ty và người | Node là `Person`; công ty là đối tượng được nhắc đến |
| `node_type` = `Other` | 77 | Bản ghi đã kiểm tay là không phải một người cụ thể (tổ chức, công ty, sự kiện) | Dùng thay loại suy từ `path_groups.csv` |

- Có cờ vẫn không xóa: mọi bản ghi vào `id_map`.
- `feat/entity` chép `flags` vào `id_map`; `contract.check` báo lỗi nếu thiếu. `node_type` không bị `contract.check` ép; muốn đổi thì sửa file này.
- Sửa file này theo quy tắc sửa `contract/` (mục 1). Không sinh lại tự động.
- `contract.validate` ở bước 2 đọc file này (`--record-flags`): cột `node_type` của bản ghi thay loại của nhóm; bản ghi cờ `composite_name` là `Person`.

## 3. Input và output từng nhánh

Khi phát triển, input do nhánh khác tạo được thay bằng file cùng tên trong `fixtures/`. Cần thêm trường hợp test thì nhánh tự tạo trong `eval/<nhánh>/<tên bộ>/`, cùng định dạng mục 2. Thư viện riêng khai trong `src/<nhánh>/requirements.txt`.

Trước khi merge vào `main`: chạy `python3 -m unittest discover -s contract/tests -t .` và các lệnh dưới đây. Không lệnh nào được thoát 1. Thoát 2 (chưa có file) chỉ chấp nhận khi nhánh chưa làm tới phần đó. Mỗi bộ test trong `eval/<nhánh>/<tên bộ>/` cũng kiểm bằng `contract.check --dir`.

| Nhánh | Lệnh |
|---|---|
| `feat/entity` | `contract.check --dir out --data data/branch_B.jsonl`; `contract.check --dir ontology`; `contract.check --dir eval/entity` |
| `feat/relation` | `contract.validate` ở bước 2; `contract.check --dir out --data data/branch_B.jsonl`; `contract.check --dir ontology`; `contract.check --dir eval/relation` |
| `feat/graph-query` | `contract.check --dir out --data data/branch_B.jsonl`; `contract.check --dir queries` |

### 3.1. `feat/entity`

| Input | Từ |
|---|---|
| `data/branch_B.jsonl`, `contract/path_groups.csv`, `contract/record_flags.csv` | `main` |
| `out/edges.jsonl` (cho `entity link`) | `feat/relation` |

| Output | Yêu cầu | POC.md |
|---|---|---|
| `ontology/node_types.yaml` | Hai loại `Person`, `Other` xác định từ toàn bộ 101.153 bản ghi; `record_count` là số node mỗi loại | 2.2, D1 |
| `out/nodes.jsonl` | Mọi `node_type` có trong `node_types.yaml` | 2.2, D3 |
| `out/id_map.jsonl` | Cả 101.153 bản ghi đều có mặt, mỗi bản ghi ít nhất một dòng (mục 2.4); dòng gộp có `reason`; gắn `flags` cho bản ghi lỗi, gồm mọi cờ đã khai ở 2.12 | 2.2, 2.4, D3 |
| `out/membership.jsonl`, `persons.jsonl`, `suggestions.jsonl` | Mỗi node `Person` đúng một dòng `membership`; định dạng ở mục 2.4 | 2.2, D3 |
| `out/mention_map.jsonl` | Mọi `target_id` tồn tại; không đủ căn cứ thì không gộp | 2.2 |
| `src/entity/` | Lệnh `entity build`, `entity link`; chạy lại cùng input ra cùng output | 2.4, D4 |
| `docs/ontology/nodes.md` | Loại node, thuộc tính, ví dụ | D1 |
| `eval/entity/labels.jsonl` | Nhãn tay, lấy mẫu ngẫu nhiên phủ mọi loại node | 2.4 |
| `out/reports/entity.json`, `docs/report/entity.md` | Chỉ số: số bản ghi được ánh xạ; số node theo loại; độ đúng loại node; độ đúng khi gộp; độ đúng khi nối mention; số bản ghi gắn cờ; hạn chế | 2.4, D5 |

### 3.2. `feat/relation`

| Input | Từ |
|---|---|
| `data/branch_B.jsonl`, `contract/path_groups.csv`, `contract/record_flags.csv` | `main` |
| `ontology/node_types.yaml` | `main` (bản ban đầu), sau đó bản của `feat/entity` |
| `out/nodes.jsonl`, `id_map.jsonl`, `membership.jsonl` | `feat/entity` |

Bản ghi cờ `name_description_mismatch`: nên bỏ qua mô tả khi trích, vì bước 4 sẽ loại. Bản ghi cờ `composite_name`: tên là nguồn cạnh `works_for` hoặc `owns` khi đủ bằng chứng.

| Output | Yêu cầu | POC.md |
|---|---|---|
| `eval/relation/candidates.jsonl` | Quét **mở** (không giới hạn danh sách quan hệ) trên toàn bộ 101.153 bản ghi: mô tả của 14.537 bản ghi, tên và `attrs` của tất cả | 2.1, 2.2 |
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
| `data/branch_B.jsonl` (bản đã bỏ chép, mục 2.1; dùng cho `contract.check --data`) | `feat/entity` |
| `out/nodes.jsonl`, `id_map.jsonl`, `membership.jsonl`, `persons.jsonl` | `feat/entity` |
| `out/mention_map.jsonl` | `feat/entity`, chưa có |
| `out/edges.jsonl` | `feat/relation` |
| `ontology/*.yaml` | `feat/entity`, `feat/relation` |

Các thay đổi `contract/` đi cùng định dạng này đang nằm ở `feat/relation`, chưa vào `main`. Hướng dẫn đọc dữ liệu hiện tại, chỗ cần sửa trong `src/graph/` và con số mong đợi: `docs/handoff/graph-query.md`.

| Output | Yêu cầu | POC.md |
|---|---|---|
| `docs/report/graph_db.md` | So sánh, chọn Graph Database; cấu trúc Node, Relationship, Attributes trong database | 2.2 |
| `src/graph/` | Lệnh `graph load`, `graph export`. Đọc loại node, loại quan hệ từ ontology, **không viết cứng**. Tạo mới, cập nhật; nạp lại cùng input không sinh trùng; gộp theo mục 2.10; gọi `validate.py` (truyền cả `flags` từ `id_map`); nạp `fixtures` rồi `fixtures/update` ra đúng `fixtures/update/graph.json` | 2.2, 2.4, D4 |
| `docker-compose.yml` | Từ bản checkout sạch, một lệnh chạy database và pipeline | D4 |
| `out/graph.json` | Đủ node, quan hệ, thuộc tính; nạp lại vào database trống cho cùng số lượng | D3 |
| `out/rejected_edges.jsonl` | Mọi cạnh bị loại kèm lý do | 2.2 |
| `queries/scenarios.yaml` | Các nhóm câu hỏi và kịch bản thực tế, có chuỗi quan hệ, truy vấn nhiều bước, đáp án mong đợi; trường hợp chưa hỗ trợ kèm nguyên nhân | 2.3 |
| `docs/query-scope/query-scope.md` | Nhóm câu hỏi, kịch bản, chuỗi quan hệ, khả năng multi-hop và giới hạn | 2.3, D2 |
| `out/reports/graph.json`, `docs/report/graph.md` | Chỉ số: số node, quan hệ nạp được; cạnh bị loại theo lý do; kết quả test nạp lại, cập nhật, export; lỗi nhất quán; kịch bản đạt trên tổng số; thời gian truy vấn theo số bước | 2.4, D5 |
| `docs/report/final.md` | Demo ingest và truy vấn; ghép 3 báo cáo; hạn chế và hướng phát triển | 2.4, D5 |

`D1`–`D5` là 5 sản phẩm bàn giao ở mục 3 của `POC.md`: Ontology Document, Query Scope Document, Exported Graph Data, Ingestion Source Code, Demo & Evaluation Report.
