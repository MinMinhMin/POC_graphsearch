# Nhiều loại node (Person, Organization, Location): kế hoạch triển khai

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Tách, gom và tìm quan hệ cho `Person`, `Organization`, `Location`; giao diện chọn loại node cho việc tách và gom; chạy đủ data và báo cáo như bản chỉ có người.

**Architecture:** Một bảng đăng ký loại (`src/entity/kinds.py`) đi qua cả ba luồng. Tách: NlpHUST chạy một lần cho cả ba nhãn. Gom: mỗi loại một mô hình dạy trên Wikipedia chia **sạch** (thực thể và bài nguồn rời nhau). Quan hệ: mỗi cặp loại một hồ sơ (nhãn model trên máy, quy tắc, đáp án Jev). Chọn riêng Person thì mọi output và cache **giống hệt** bản hiện tại.

**Tech Stack:** Python 3.12, `unittest`, `numpy`, `torch`, `transformers`, `gliner`, `streamlit` (AppTest); đều đã cài. Không thêm thư viện.

**Spec:** [docs/superpowers/specs/2026-12-06-multi-type-design.md](../specs/2026-12-06-multi-type-design.md)

## Global Constraints

- Chọn riêng Person: `build` ra `nodes.jsonl`, `id_map.jsonl` giống từng byte; `relation` dùng lại cache Jev và model trên máy đã có (cùng khóa cache), ra `edges.jsonl` giống từng byte.
- Không thêm luật tay trên data của ta ngoài **một** luật tên kèm chú thích (spec mục 4). Danh sách tên hộp thông tin chỉ chọn trang Wikipedia để dạy.
- Dữ liệu dạy/kiểm của loại mới: `wiki.build` dừng báo lỗi nếu tập val hoặc test chung thực thể, bài, đoạn hoặc câu với tập train.
- Ngưỡng gom: độ đúng cặp ≥ 95% (`evaluate.GOAL`), hơn mốc tên trùng ≥ 10 điểm độ phủ (`evaluate.RECALL_GAIN`). Ngưỡng quan hệ: 0,5 / 0,8 / 0,9.
- Máy: RTX 4050 6 GB; mã hóa đo trên CPU sau khi giải phóng GPU nếu hết VRAM.
- Chữ cho người dùng bằng tiếng Việt dễ hiểu, không mã nội bộ (theo lối `src/entity/`).
- Chỉ commit khi chủ repo yêu cầu (không có bước "Commit" trong kế hoạch này). Không đụng `out/` hiện có: chạy đủ ghi vào `out/multi/`.
- Test hiện có (contract 145, entity 259, relation 59) phải còn qua; test được cập nhật chỉ khi tên trường đổi theo Task 8.
- Chạy test: `.venv/bin/python -m unittest discover -s <thư mục tests> -t .` (`contract/tests`, `src/entity/tests`, `src/relation/tests`).

## Review Focus

- Một chuỗi tên cùng xuất hiện làm hai loại trên một dòng (ví dụ "Hà Nội" là địa điểm ở tên dòng, tổ chức ở mô tả): hai node khác loại, không lỗi, không trùng `node_id`. → Task 3.
- Tên kèm chú thích chỉ áp ở tên dòng và chỉ cho Organization, Location; mô tả không đổi; node chỉ có tên dòng là `name_only`. → Task 3.
- Chọn loại chưa có kết quả gom (hoặc chưa có mô hình đạt cổng): lỗi nêu cách sửa, không dừng giữa chừng và không ghi file dở. → Task 4, Task 8.
- Dữ liệu dạy có node của thực thể ở tập này nhưng bài nguồn ở tập khác: bị bỏ, không lọt vào hai tập. → Task 5.
- Cặp mà hai đầu cùng một nhóm, hoặc cùng loại nhưng chỉ một đầu có nhóm, hoặc một bản ghi có Location lặp nhiều tên: không sinh cặp tự nối hoặc cặp lặp. → Task 8.

---

### Task 1: Bảng loại node, mã node_id, ontology

**Files:**
- Create: `src/entity/kinds.py`, `src/entity/tests/test_kinds.py`
- Modify: `contract/ids.py`, `contract/check.py` (câu báo lỗi dòng 195–197 và `key.split("~p")[0]` dòng 256), `ontology/node_types.yaml`, `contract/tests/test_ids.py`

**Interfaces:**
- Produces (`contract/ids.py`): `ENTITY_SHORTS = "pol"`; `entity_node_id(record_id: str, short: str, number: int) -> str` (= `f"{record_id}~{short}{number}"`); `record_of_node(node_id: str) -> str` (bỏ đuôi `~[pol]\d+`); `is_node_id_of` nhận cả ba đuôi `~[pol][1-9]\d*`; `person_node_id` giữ nguyên.
- Produces (`kinds.py`): `@dataclass(frozen=True) NodeKind(name, short, ner, noun, title, local_entity)` với thuộc tính `id_key` (= `f"{noun}_id"`); `PERSON, ORGANIZATION, LOCATION` (tên chuỗi `"Person"`…); `KINDS: dict[str, NodeKind]`; `ORDER: tuple[str, ...]` = (Person, Organization, Location); `parse(names) -> tuple[str, ...]` (kiểm hợp lệ, sắp theo `ORDER`, không lặp; rỗng hoặc tên lạ thì `ValueError` nêu các loại có); `node_id(record_id, kind, number)`; `group_files(kind) -> tuple` (bốn tên file, Person giữ tên cũ); `model_dir(out, kind)`, `eval_report(out, kind)`, `preview_dir(out, kind)`, `wiki_dir(kind, root="data")` (Person: `out/entity/grouping-model`, `out/entity/grouping/eval.json`, `out/entity/grouping/preview`, `data/wiki`; loại khác `out/entity/grouping-<noun>/{model,eval.json,preview}`, `data/wiki-<noun>`).
- `local_entity`: `người`, `tổ chức`, `địa điểm`; `title`: `Người`, `Tổ chức`, `Địa điểm`; `ner`: `PERSON`, `ORGANIZATION`, `LOCATION`.

- [ ] **Step 1: Viết test.** `test_ids.py`: `is_node_id_of("r1~o2", ["r1"])`, `"r1~l1"` đúng; `"r1~x1"`, `"r1~o0"`, `"r1~o"` sai; `record_of_node("a-b~l12") == "a-b"`, `record_of_node("a-b") == "a-b"`. `test_kinds.py`: `parse(["Location","Person"]) == ("Person","Location")`; `parse([])` và `parse(["Event"])` raise `ValueError`; `node_id("r1", "Organization", 3) == "r1~o3"`; `group_files("Person")` là bốn tên cũ, `group_files("Organization")[0] == "organizations.jsonl"`; `model_dir("out","Person") == Path("out/entity/grouping-model")`; mỗi `NodeKind.short` thuộc `ids.ENTITY_SHORTS` và các `short` khác nhau.
- [ ] **Step 2: Chạy, thấy lỗi** (`kinds` chưa có, `entity_node_id` chưa có).
- [ ] **Step 3: Cài `ids.py` và `kinds.py`** như Interfaces; sửa `check.py` dùng `ids.record_of_node` và câu "`<record_id>~p<số>`" thành "`<record_id>~p|o|l<số>`".
- [ ] **Step 4: Thêm `Organization`, `Location` vào `ontology/node_types.yaml`** theo mẫu mục `Person` (`origin: data`, `domain: null`, `meaning` một câu, `attributes: [extracted_by, mentions, record, type_status]`, `path_groups: []`, `record_count: 0`, `example_record_ids: []`); sửa dòng chú thích đầu file thành "Người, tổ chức, địa điểm, và mọi thứ còn lại (chưa phân loại)".
- [ ] **Step 5: Chạy** ba bộ test; kỳ vọng contract 145+ qua, entity 259+ qua, relation 59 qua.

### Task 2: Tách đủ ba nhãn bằng NlpHUST

**Files:**
- Modify: `src/entity/models.py` (dòng 52 `cache_key`, 56 `person_spans`, 126–145 `_load_nlphust`), `src/entity/extract.py` (`run_one` thống kê, `summary`)
- Test: `src/entity/tests/test_models.py`, `src/entity/tests/test_extract.py` (xem tên file có sẵn bằng `ls src/entity/tests`)

**Interfaces:**
- Produces: `models.spans_of(name: str, raw: dict, kind: str) -> list[tuple]` — Person: `person_spans(name, raw)`; loại khác: `raw.get("typed", {}).get(KINDS[kind].ner, [])` lọc `MIN_SCORE`; `models.supports(name: str, kind: str) -> bool` (nlphust: cả ba; gliner: chỉ Person). Kết quả thô của NlpHUST: `{"spans": [...người], "typed": {"ORGANIZATION": [...], "LOCATION": [...]}}`. `cache_key("nlphust")` kết thúc bằng `|PERSON,ORGANIZATION,LOCATION|first` (đổi khóa nên phải chạy lại NlpHUST; khóa GLiNER không đổi). `extract.run_one` ghi thêm `stats["by_kind"] = {kind: số đoạn tên}` (gliner chỉ có Person), giữ `persons`.

- [ ] **Step 1: Viết test.** `spans_of("nlphust", {"spans":[[0,3,0.9]], "typed":{"ORGANIZATION":[[5,9,0.8]]}}, "Organization") == [(5,9,0.8)]`; `spans_of("nlphust", raw_không_có_typed, "Location") == []`; `spans_of("gliner", raw, "Organization") == []`; `supports("gliner","Location")` False; `cache_key("nlphust") != ` chuỗi cũ và chứa `ORGANIZATION`; khóa gliner không đổi (so với giá trị hiện tại ghi cứng trong test). Test của `_load_nlphust` dùng pipeline giả (xem test hiện có): đầu ra giả có `B-ORGANIZATION`+`I-ORGANIZATION` và hai `PERSON` liền nhau → một `typed["ORGANIZATION"]` và một `spans` người đã nối.
- [ ] **Step 2: Chạy, thấy lỗi.**
- [ ] **Step 3: Cài.** Trong `_load_nlphust` gom theo nhãn: với mỗi nhãn (`PERSON`, `ORGANIZATION`, `LOCATION`) nối đoạn liền nhau chỉ cách bằng khoảng trắng (đúng thuật toán hiện tại), `MISCELLANEOUS` bỏ. `entity_group.endswith(label)` như cũ.
- [ ] **Step 4: Chạy** test entity; kỳ vọng qua. Ghi số `by_kind` trong `summary` của extract nếu có.

### Task 3: Dựng node nhiều loại

**Files:**
- Modify: `src/entity/build.py`, `src/entity/__main__.py` (lệnh `build`), `src/entity/combine.py` chỉ nếu `Person` dataclass cần trường mới (tránh nếu được)
- Test: `src/entity/tests/test_build.py`

**Interfaces:**
- Consumes: `kinds.parse/node_id`, `models.spans_of/supports`.
- Produces: `build.mentions_of(record, flags, model, raws, kind: str) -> list[Person]` (cùng thuật toán `persons` hiện tại; `is_name` chỉ lọc cho Person; với Organization/Location và mention nằm ở tên dòng: nếu ngay sau vị trí cuối (chỉ cách khoảng trắng) là `(` … `)` không lồng, thì `Person.name = tên + " (" + nội dung + ")"` còn `mention["start"/"end"]` vẫn chỉ phần tên; khóa trùng trong bản ghi là tên **không** kèm chú thích đã chuẩn hóa); `persons(...)` giữ làm vỏ gọi `mentions_of(..., "Person")`; `build.assemble(records, flags, results, model, drop_gliner_roles=False, types=(PERSON,)) -> (nodes, id_map, summary)`; `summary["nodes_by_type"]` (mới), giữ `person_nodes`, `other_nodes`; `BuildError` khi `types` có loại ngoài Person mà `model` không `supports`.
- Lệnh: `build --types Person Organization Location` (mặc định `Person`), `--out` mặc định giữ.
- Id node mỗi loại đánh số riêng theo thứ tự xuất hiện (`~p1…`, `~o1…`, `~l1…`); `id_map` mỗi node `method: "rule"`, `role`: chủ theo spec mục 4; `reason` "tách từ <trường> bằng <model>".

- [ ] **Step 1: Viết test** (dùng `support.py` có sẵn để dựng bản ghi và kết quả thô giả):
  - `test_person_only_is_unchanged`: `assemble(..., types=(PERSON,))` == `assemble(...)` bản mặc định, trên fixture hiện có.
  - `test_organization_in_title_keeps_qualifier_in_name`: tên dòng "Trường THCS Tân Hà (Lâm Hà, Lâm Đồng)", NER giả: tổ chức [0,16), địa điểm "Lâm Hà", "Lâm Đồng" → node Organization có `name == "Trường THCS Tân Hà (Lâm Hà, Lâm Đồng)"`, `mentions[0]["end"] == 16`; hai node Location đúng tên; cả ba id `~o1`, `~l1`, `~l2`; `inputs.status` của node tổ chức (qua `grouping.inputs.items(nodes, id_map, "Organization")`) là `name_only`.
  - `test_qualifier_not_applied_in_description_or_person`: cùng tên ở trường mô tả có "(…)" → tên không đổi; Person trong tên dòng có "(…)" → không đổi.
  - `test_same_string_two_kinds_two_nodes`: "Hà Nội" nhãn LOCATION ở tên dòng và ORGANIZATION ở mô tả → hai node `~l1`, `~o1`.
  - `test_subject_rules`: (a) tên dòng có một Person + một Location → Person là chủ, không `Other`; (b) không Person, đúng một Organization trong tên → Organization là `subject`, không `Other`; (c) không Person, Organization + Location trong tên → có node `Other` là `subject`, hai node kia `mentioned`; (d) loại chỉ ở mô tả → `Other` là chủ.
  - `test_type_without_support_raises`: `assemble(..., "gliner", types=("Person","Location"))` raise `BuildError`.
- [ ] **Step 2: Chạy, thấy lỗi.**
- [ ] **Step 3: Cài** `mentions_of`, mở rộng `assemble` (vòng các loại theo `ORDER`, node `Person` dựng trước như cũ để Person-only không đổi), `summary`, `run`, tham số CLI. Thêm tham số `types` cho `load_or_extract` không cần (kết quả thô đã có cả ba nhãn).
- [ ] **Step 4: Chạy** test entity; kỳ vọng qua. Thêm vào `contract.check` một test: dựng `nodes.jsonl` có `~o1` và `~l1` rồi `check_directory` không báo lỗi `node_id` (dùng thư mục ontology tạm có cả hai loại).

### Task 4: Gom theo loại (đầu vào, kết quả, xem, mẫu)

**Files:**
- Modify: `src/entity/grouping/inputs.py` (`items`), `run.py`, `browse.py`, `sample.py`, `src/entity/__main__.py` (lệnh `group`, `group-sample`)
- Test: `src/entity/tests/test_group_inputs.py`, `test_group_run.py`, `test_group_browse.py`, `test_group_sample.py` (xem tên bằng `ls`)

**Interfaces:**
- Consumes: `kinds.KINDS/group_files/model_dir/eval_report/preview_dir`.
- Produces: `inputs.items(nodes, id_rows, kind=PERSON)` (lọc `node_type == kind`, "Cùng dòng" chỉ liệt kê node cùng loại); `run.files_of(kind) -> tuple` (= `kinds.group_files`); `run.FILES` giữ (Person); `run.group(out, model, report, device="auto", progress=print, to=None, kind=PERSON)`: ghi bốn file của loại, mỗi dòng `persons`-tương-đương có khóa `kinds.KINDS[kind].id_key` thay `person_id`, `suggestions` có `<id_key>_a/_b` (Person giữ `person_id_a/_b`); `summary` thêm `"kind"`; `browse.load_nodes(out, kind=PERSON)`, `browse.load_result(directory, kind=PERSON)` (`Result` thêm trường `kind` có mặc định Person; `Result.persons` giữ tên, khóa theo `id_key` của loại), `browse.search/identical/publish(…, kind=PERSON)`; `sample.py` nhận `kind`.
- Lệnh: `group --type Organization` (mặc định Person); `--model`, `--report` mặc định lấy từ `kinds.model_dir/eval_report` của `--out` khi không nêu; `group-sample --type`.
- Loại chưa có node trong `nodes.jsonl`: `GroupError` "chưa có node <loại>: chạy build --types ...". Mô hình chưa qua cổng: lỗi như cũ, **không ghi file**.

- [ ] **Step 1: Viết test.** `items(..., "Organization")` chỉ trả node tổ chức; `run.group(kind="Organization")` trên `tiny_model` có sẵn trong `support.py` ghi `organizations.jsonl` với khóa `organization_id`, `membership.organization.jsonl`; chạy hai lần ra giống từng byte; loại không có node raise `GroupError` và `to` không có file nào; Person-only ghi đúng bốn tên cũ và khóa `person_id` (giống hệt test hiện có).
- [ ] **Step 2: Chạy, thấy lỗi.**
- [ ] **Step 3: Cài** theo Interfaces; `assemble` trong `run.py` nhận `id_key`.
- [ ] **Step 4: Chạy** test entity; kỳ vọng qua.

### Task 5: Dữ liệu Wikipedia theo loại, chia sạch, tự kiểm

**Files:**
- Create: `src/entity/grouping/kinddata.py`, `src/entity/grouping/kind_templates.json`, `src/entity/tests/test_group_kinddata.py`
- Modify: `src/entity/grouping/wiki.py` (`build`, `main`), `src/entity/__main__.py` (lệnh `wiki --kind`, lệnh mới `wiki-audit`)
- Test: `src/entity/tests/test_group_wiki.py` (thêm)

**Interfaces:**
- Produces (`kinddata.py`): `first_infobox(content: str) -> str | None` (tên hộp đầu tiên trong 12000 ký tự đầu có từ `infobox`, `hộp thông tin`, `thông tin`, `bảng thông tin`; hạ chữ thường, `_`→khoảng trắng); `page_index(found, kind: str, share=0.2) -> tuple[set, dict]` — `found` là các `(tiêu đề, đích đổi hướng, wikitext)`; trang thuộc loại khi `first_infobox` nằm trong `kind_templates.json[kind]` và băm tên trang `< share`; trả `(trang, {trang đổi hướng: trang ở cuối chuỗi})` như `wiki.person_index`.
- Produces (`wiki.py`): `build(dump, out_dir, limit_pages=None, per_person=PER_PERSON, progress=None, index=None, clean=False)`: `index` là `(trang, đổi hướng)` có sẵn thay `person_index`; `clean=True` thì sau khi thu node **bỏ node có `split_of(thực thể) != split_of(bài nguồn)`** (bài nguồn = `record_id.rsplit("#", 1)[0]`), ghi `summary["clean"] = {"kept": n, "dropped": n}`; `leakage(by_split: dict[str, list[(item, entity, role)]]) -> dict` — với `val` và `test`: `{"entities", "articles", "paragraphs", "sentences"}` = số node của tập đó có thực thể / bài / đoạn (`record_id`) / ít nhất một câu trùng tập train, và `*_share`; `build` luôn ghi `summary["leakage"]`; `clean=True` mà có số khác 0 thì raise `LeakError` **trước khi ghi file**.
- Lệnh: `wiki --kind Organization --dump … [--share 0.2] [--per-page 30]` (`--out` mặc định `kinds.wiki_dir(kind)`; bật `clean`); `wiki-audit --data data/wiki` in số chung thực thể/bài/đoạn/câu của dữ liệu đã dựng (đọc lại `nodes.<tập>.jsonl`).

- [ ] **Step 1: Viết test.**
  - `first_infobox("{{Infobox company\n| name = X\n}}") == "infobox company"`; wikitext không hộp trả `None`; hộp nằm sau 12000 ký tự bị bỏ qua.
  - `page_index` với hai bài (hộp `infobox company` và `infobox person`) và một đổi hướng: chỉ bài công ty (khi `share=1.0`) vào `trang`, đổi hướng trỏ đúng.
  - `leakage` trên dữ liệu dựng tay: một node val có cùng câu với node train → `sentences == 1`; cùng bài → `articles == 1`; không gì chung → toàn 0.
  - `test_build_clean_has_no_leak`: dump giả nhỏ (viết bằng `bz2` như test `wiki.build` hiện có) với một bài nhắc hai thực thể ở hai tập khác nhau → `build(clean=True)` bỏ node có tập khác bài, `summary["leakage"]` toàn 0, `summary["clean"]["dropped"] > 0`.
  - `test_build_clean_raises_on_leak`: ép lọt (gọi `leakage` rồi kiểm lỗi qua hàm `_require_clean(leak)`) → `LeakError`, thư mục `out_dir` không có file.
  - `test_build_default_unchanged`: `build(...)` không `clean` ra file giống test hiện có.
- [ ] **Step 2: Chạy, thấy lỗi.**
- [ ] **Step 3: Cài.** `kind_templates.json` lấy từ `out/spike/multitype/type_templates.json` (hai khóa `Organization`, `Location`), **đọc lại danh sách và bỏ những hộp không đúng loại** (ví dụ `infobox award`, `infobox film awards`, `infobox airliner accident`, hộp đội tuyển thể thao); ghi trong `README` của mô-đun nguyên tắc: chỉ để chọn trang dạy. `wiki.build` hiện có hai lượt qua dump; lượt đầu thay bằng `index` khi có.
- [ ] **Step 4: Chạy** test entity; kỳ vọng qua. Chạy `wiki-audit --data data/wiki` trên dữ liệu người cũ, ghi lại số (kỳ vọng khoảng 30,2% câu, 45,3% đoạn, 82,0% bài) để dùng trong báo cáo.

### Task 6: Dạy và đo theo loại

**Files:**
- Modify: `src/entity/grouping/train.py` (`train`, `main`, `RATES`), `src/entity/grouping/evaluate.py` (`missing_share`, `run`, `main`), `src/entity/__main__.py` (`group-train --kind`, `group-eval --kind`)
- Test: `src/entity/tests/test_group_train.py`, `test_group_evaluate.py`

**Interfaces:**
- Produces: `train.rates_for(kind: str) -> dict` (Person: `RATES`; loại khác: `{**RATES, "shorten": 0.0, "honorific": 0.0}`); `train.train(..., rates=None)` dùng `rates or RATES` ở mọi chỗ gọi `varied/augment` và ghi vào `train.json` cùng `"kind"`; `evaluate.missing_share(out, kind=PERSON)`; `evaluate.run(data, modes, out, report, device="auto", limit=None, progress=print, trained=None, kind=PERSON)`.
- Lệnh: `group-train --kind Organization` (mặc định `--data` là `kinds.wiki_dir(kind)`, `--out` là `kinds.model_dir("out", kind)`); `group-eval --kind Organization` (mặc định `--data`, `--report`, `--trained` theo loại).

- [ ] **Step 1: Viết test.** `rates_for("Organization")["shorten"] == 0.0` và `["drop"] == RATES["drop"]`; `rates_for("Person") == RATES`; `train.train(..., rates=…)` ghi `rates` đã dùng vào `train.json` (mô hình nhỏ có sẵn trong `support.py`); `missing_share(out, "Organization")` tính trên node tổ chức; `evaluate.run(kind="Organization")` trên dữ liệu `wiki` giả nhỏ không lỗi và ghi `report`.
- [ ] **Step 2: Chạy, thấy lỗi.**
- [ ] **Step 3: Cài.** Không đổi cổng `gate`, `GOAL`, `RECALL_GAIN`. Nếu `rowtitle.variant` hoặc `metrics` giả định có "vai" (`role`), cho kết quả `None` thay vì lỗi (kiểm bằng test với `role=False` toàn bộ).
- [ ] **Step 4: Chạy** test entity; kỳ vọng qua.

### Task 7: Hồ sơ quan hệ theo cặp loại, ontology quan hệ

**Files:**
- Modify: `src/relation/relations.py`, `src/relation/local.py`, `ontology/relation_types.yaml`
- Test: `src/relation/tests/test_relations.py`, `src/relation/tests/test_local.py`, `contract/tests` (kiểm ontology thật)

**Interfaces:**
- Produces (`relations.py`): `KINDS` thêm `member_of`, `born_in`, `lives_in`, `located_in` (đối xứng `False`; `title`, `says` tiếng Việt); `@dataclass(frozen=True) Profile(ends: tuple, entities: tuple, local: dict, rule: str, options: tuple, negative: tuple)`; `PROFILES: dict[tuple[str, str], Profile]` có đủ sáu khóa theo thứ tự `kinds.ORDER` (`("Person","Person")`, `("Person","Organization")`, `("Person","Location")`, `("Organization","Organization")`, `("Organization","Location")`, `("Location","Location")`); `profile_for(kind_a, kind_b) -> Profile` (sắp hai loại theo `ORDER`); hồ sơ Person–Person dùng **đúng** `LOCAL_ENTITY`, `LOCAL_LABELS`, `RULE`, `OPTIONS`, `NEGATIVE` hiện có (không đổi một chữ). `type_question(passage, a, b, profile=PERSON_PERSON)`, `read_type(probabilities, profile=PERSON_PERSON)`; `profile.key -> "Person-Organization"` dạng chuỗi dùng làm khóa JSON; `gate_question` giữ.
- Đáp án mới (A là loại đứng trước): Person–Organization: `A làm việc cho B`→`works_for` (A), `A sở hữu B`→`owns` (A), `A là thành viên của B`→`member_of` (A). Person–Location: `A sinh ra tại B`→`born_in` (A), `A sống hoặc làm việc tại B`→`lives_in` (A). Organization–Organization: `A trực thuộc B`→`subsidiary_of` (A), `B trực thuộc A`→`subsidiary_of` (B), `hợp tác`→`collaborates_with` (đối xứng). Organization–Location: `A đặt tại B`→`located_in` (A). Location–Location: `A thuộc B`→`located_in` (A), `B thuộc A`→`located_in` (B). Đáp án chặn mọi cặp: `không quan hệ`, `cùng một thực thể`, `không đúng loại`. Câu quy tắc ngắn cho từng cặp, theo mẫu `RULE`, nêu hai bên là loại gì. Nhãn model trên máy lấy từ phiên thử (`spikes/multitype/relation_sample.py`, từ điển `LABELS`).
- Produces (`local.py`): `cache_key(profile=None) -> str` (None hoặc Person–Person: **đúng chuỗi hiện tại**); `load(device)` trả `score(items)` nhận phần tử `(text, spans)` hoặc `(text, spans, profile)`; với hồ sơ khác dùng `prepare_batch([text], list(profile.entities), [marked], list(profile.local))`.
- Ontology: thêm vào `relation_types.yaml` bốn quan hệ mới (`origin: data`, `source.types`/`target.types` đúng bảng spec mục 7, `extracted_by_team: true`, `evidence_count: 0`); mở `types` của `works_for` (target) `owns` (target) `subsidiary_of` (cả hai) `collaborates_with` (cả hai) thêm `Organization`, giữ `Company`; cập nhật dòng chú thích đầu file.

- [ ] **Step 1: Viết test.** Mọi `(option_kind)` của mọi hồ sơ có trong `KINDS` và trong `ontology/relation_types.yaml`; với mỗi đáp án có nguồn A hoặc B, `source.types` của quan hệ chứa loại bên nguồn và `target.types` chứa loại bên đích (đọc yaml thật, dùng `contract.validate.load_ontology`); `symmetric` của quan hệ yaml khớp `KINDS[k].symmetric`; `PROFILES[("Person","Person")].options is OPTIONS`; `local.cache_key()` == chuỗi hiện tại ghi cứng; `type_question(..., profile)["criteria"]` có đủ đáp án + chặn; `read_type` với hồ sơ Organization–Location trả `located_in`, nguồn `A`.
- [ ] **Step 2: Chạy, thấy lỗi.**
- [ ] **Step 3: Cài** Interfaces; dùng lại kiểu thân hàm hiện có cho `one()` trong `local.load`.
- [ ] **Step 4: Chạy** test relation và contract; kỳ vọng qua.

### Task 8: Cặp, luồng chạy, dòng lệnh, xem kết quả theo loại

**Files:**
- Modify: `src/relation/pairs.py`, `src/relation/pipeline.py`, `src/relation/browse.py`, `src/relation/__main__.py`, `src/relation/README.md`
- Test: `src/relation/tests/test_pairs.py`, `test_pipeline.py`, `test_browse.py`

**Interfaces:**
- Consumes: `relations.profile_for/PROFILES`, `kinds.*`.
- Produces (`pairs.py`): `candidates(records, nodes, membership, id_rows, kinds=(PERSON,))` — `membership` là danh sách dòng của mọi loại được chọn (mỗi dòng có `node_id` và khóa `id_key` của loại, suy loại từ node); node của loại được chọn thiếu trong `membership` thì `PairError` nêu "chạy group --type <loại>"; mỗi thực thể gom là `(loại, id nhóm)`; cặp là hai thực thể **khác nhóm** cùng có node trên một dòng; `A` là thực thể có loại đứng trước theo `ORDER`, cùng loại thì id nhóm nhỏ hơn (nhưng thực thể của dòng được đặt A như hiện nay chỉ trong cùng loại). `Pair` đổi `person_a/person_b` → `end_a/end_b`, thêm `kind_a/kind_b`, `profile` (khóa chuỗi); `pair_id` giữ dạng `"a|b"` sắp.
- Produces (`pipeline.py`): `run(data, out, ontology, load_scorer, send, limit=None, now=_now, progress=…, kinds=(PERSON,))`; vòng từng hồ sơ có cặp: model trên máy → Jev có/không → Jev loại, mỗi hồ sơ dùng `RULE` và `type_question` riêng; `summary["by_profile"][key] = {"pairs","local_passed","gate_passed","edges","tokens"}` (token là chênh của sổ gọi trước/sau hồ sơ); `summary["entities_with_relation"]` (thay `people_with_relation`); `estimate_usd(waiting: dict[str,int]) -> float` (cho từng hồ sơ: `GATE_TOKENS + TYPE_SHARE * round(TYPE_TOKENS * (n_đáp_án + 3) / 27)`); `membership_mark(membership)` giữ giá trị cũ khi chỉ Person; `_check` lấy loại thật của node từ `nodes`; dòng `pairs.jsonl`: `end_a/end_b/kind_a/kind_b/profile/source_end/target_end`.
- Lệnh: `extract --types Person Organization Location` (mặc định `Person`); in từng hồ sơ: số cặp, số cạnh, token, USD; thiếu file gom của loại nào được chọn thì nêu đúng lệnh `group --type`.
- `browse.py`: `ends`, `name`, `statement`, `edges(result, kind, query, profile="")` đọc tên từ file gom của từng loại; `stale` dùng `membership_mark` các loại có trong `summary`.

- [ ] **Step 1: Cập nhật test hiện có theo tên trường mới** (mọi `person_a/person_b/source_person/target_person/people_with_relation` → `end_a/end_b/source_end/target_end/entities_with_relation`), chạy: chỉ lỗi vì tên.
- [ ] **Step 2: Viết test mới** (dùng bộ dựng dữ liệu của test hiện có; `scorer` và `send` giả):
  - `test_person_person_unchanged`: `kinds=(PERSON,)` cho `edges.jsonl` và `pairs.jsonl` giống hệt dữ liệu vàng của test cũ; `local.cache_key()` không đổi nên điểm đọc từ cache cũ.
  - `test_person_organization_edge`: một dòng có người P và tổ chức O, Jev giả trả `A làm việc cho B` → một cạnh `works_for`, `source.node_id` là node người, `target` là node tổ chức, qua `_check` với ontology thật.
  - `test_cross_kind_order_and_skip_same_group`: hai node Location cùng nhóm trên một dòng không tạo cặp; Organization–Person luôn có A là người.
  - `test_unselected_kind_ignored`: `kinds=(PERSON,)` bỏ qua node tổ chức dù có trong `nodes.jsonl`, không yêu cầu `membership.organization.jsonl`.
  - `test_missing_membership_for_selected_kind_raises`: chọn `Organization` mà thiếu dòng nhóm → `PairError` có chữ `group --type Organization`; không file nào được ghi.
  - `test_by_profile_tokens_sum_to_total`: tổng token các hồ sơ bằng tổng sổ gọi.
  - `test_estimate_usd_by_profile`: P–P với 1 cặp bằng công thức cũ (`GATE_TOKENS + TYPE_SHARE * TYPE_TOKENS`) × giá.
- [ ] **Step 3: Chạy, thấy lỗi.**
- [ ] **Step 4: Cài** Interfaces. Đọc `src/relation/browse.py` và `jev.py` trước khi sửa; bảo toàn khóa cache Jev của Person–Person.
- [ ] **Step 5: Chạy** test relation, entity, contract; kỳ vọng qua. Cập nhật `src/relation/README.md` (lệnh `--types`, bảng hồ sơ, các ngưỡng chưa kiểm chứng cho cặp mới).

### Task 9: Giao diện chọn loại

**Files:**
- Modify: `src/entity/explore.py` (`run_model`, `person_rows`, `other_rows`, `record_view`), `src/entity/ui/find_page.py`, `group_page.py`, `relation_page.py`, `common.py`, `app.py`
- Test: `src/entity/tests/test_ui*.py` (kiểu `AppTest` và `UiCase` hiện có)

**Interfaces:**
- Produces: `explore.run_model(records, choice, paths, device="auto", on_line=None, drop_gliner_roles=False, types=(PERSON,))` (lệnh con `build --types`); `explore.node_rows(nodes, kind) -> list[dict]` (`person_rows` giữ làm vỏ cho Person); `common.nodes_of(out, kind)` và `common.grouping(directory, kind)` (đọc theo `run.files_of(kind)`); trang tìm: ô chọn nhiều **"Loại node cần tách"** (mặc định chỉ Person; loại không `models.supports` bởi model đang chọn thì tắt kèm lời giải thích), kết quả có số đếm và bảng từng loại, tải CSV từng loại; trang gom: ô chọn **một loại**, đường dẫn mô hình/báo cáo/bản xem trước/file theo loại, lời "người" đổi theo `NodeKind.title`; trang quan hệ: ô lọc **cặp loại** (từ `summary["by_profile"]`), cột "Bên A"/"Bên B" kèm loại, bảng số theo hồ sơ (cặp, qua lọc, cạnh, tiền).
- Trang "So sánh hai model" và "Gán nhãn" giữ cho người; ghi một dòng chú thích rõ.

- [ ] **Step 1: Viết test AppTest.** Trang tìm: chọn thêm Organization, bấm chạy (giả `explore.run_model`) → có bảng tổ chức; chọn model GLiNER thì mục Organization bị tắt. Trang gom: chọn Organization với mô hình `tiny_model` đã qua cổng → chạy ghi `preview/organizations.jsonl`; khi chưa có mô hình → thông báo "Chưa chạy được". Trang quan hệ: dữ liệu có hồ sơ Person–Organization → lọc cặp loại cho đúng số dòng; không lỗi khi `summary` cũ không có `by_profile` (file kết quả của bản chỉ người).
- [ ] **Step 2: Chạy, thấy lỗi.**
- [ ] **Step 3: Cài.** Đọc `explore.run_model`, `explore.person_rows`, các test UI hiện có trước khi sửa; không đổi khóa `key=` của widget cũ (test phụ thuộc).
- [ ] **Step 4: Chạy** test entity; kỳ vọng qua. Chạy thử `streamlit run src/entity/ui/app.py` bằng AppTest không đủ để xem giao diện thật: dùng skill `run` hoặc mở `streamlit` với data nhỏ và chụp bảng, ghi lại trong báo cáo cái gì đã nhìn thấy.

### Task 10: Chạy đủ data qua luồng mới (`out/multi/`)

**Files:** không sửa mã; ghi vào `out/multi/`, `data/wiki-organization/`, `data/wiki-location/`, log ở `out/multi/logs/`.

Lệnh dài chạy nền, chờ bằng `until [ -f … ]; do sleep 30; done` (không dùng `sleep` đơn).

- [ ] **Step 1: Tách.** `.venv/bin/python -m src.entity extract --model nlphust --out out/multi --cache-dir out/multi/entity/person` (khoảng 3 phút trên GPU). Kiểm `by_kind` trong `out/multi/entity/person/nlphust.stats.json`; số Person phải bằng số người của lần chạy cũ (`out/entity/person/nlphust.stats.json`), lệch thì dừng tìm nguyên nhân.
- [ ] **Step 2: Dựng node.** `build --model nlphust --types Person Organization Location --out out/multi --update-ontology` **ghi ontology vào bản sao** (`--ontology out/multi/ontology`, sao từ `ontology/` trước). Kiểm: số node Person bằng `out/nodes.jsonl` cũ; `contract.check` (`python -m contract.check` xem lệnh trong README) qua với `--out out/multi`.
- [ ] **Step 3: Dữ liệu Wikipedia sạch.** `wiki --kind Organization --dump data/external/viwiki-20261201/viwiki-20261201-pages-articles.xml.bz2` và `--kind Location`; `summary.json` phải có `leakage` toàn 0. Ghi số trước/sau lọc (`clean.kept/dropped`).
- [ ] **Step 4: Dạy và đo.** Với mỗi loại: `group-train --kind <loại>` (≈5–10 phút), rồi `group-eval --kind <loại> --modes mean span marked`. Đọc `gate.passed`. Loại không qua cổng thì **không gom** loại đó, ghi nguyên nhân và dừng ở mức báo cáo (không hạ ngưỡng, không thêm luật). *(Ngoại lệ do người dùng quyết sau khi chạy: tổ chức không qua cổng nhưng được chấp nhận gom bằng `group --accept-failed-gate`; sau khi Codex chấm trên data thật, người dùng bỏ gom (`group --no-merge`) và quan hệ được chạy lại; xem `docs/report/multi-type.md` mục 3.1.)*
- [ ] **Step 5: Gom.** Person: liên kết `out/entity/grouping-model` và `out/entity/grouping/eval.json` sang `out/multi/entity/` (liên kết mềm), `group --out out/multi`. Organization, Location: `group --type … --out out/multi`.
- [ ] **Step 6: Quan hệ.** `relation extract --out out/multi --types Person Organization Location --no-api --device cuda` rồi đọc số cặp và ước tính tiền; trong phạm vi chủ repo đã chấp nhận (khoảng 0,55 USD, trần 3,45 USD cho 1 triệu node) thì chạy không `--no-api`. Cache Jev của Person–Person chép từ `out/relation/cache/` vào `out/multi/relation/cache/` trước khi chạy để khỏi trả lại tiền câu đã hỏi.
- [ ] **Step 7: Kiểm.** `contract.check` với `out/multi` (có `edges.jsonl`); chạy lại bước 2 và bước 6 để xác nhận ra giống hệt từng byte.

### Task 11: Chấm bằng Codex, báo cáo, tài liệu, bộ nhớ

**Files:**
- Create: `docs/report/multi-type.md`, `tools/` hoặc `out/review/multi/` cho kịch bản chấm (xem cách làm của `docs/report/relation.md` mục 2 và `docs/report/person-grouping.md` mục 6; cùng mẫu: mù, không công cụ lệnh, lô, cặp kiểm có đáp án biết trước)
- Modify: `TASK_SPLIT.md` (mục loại node, mục id), `docs/handoff/graph-query.md` (loại node mới, khóa `*_id`, cạnh mới), `README.md` gốc nếu có mục chạy, `ontology/*.yaml` thật chỉ khi chủ repo bảo (mặc định để ở `out/multi/ontology`)

- [ ] **Step 1: Mẫu và chấm gom.** Mỗi loại mới rút cặp ví dụ từ `out/multi` (cùng nhóm; khác nhóm nhưng tên gần; trùng tên khác nhóm) cùng cặp kiểm giả có đáp án biết trước; chấm bằng `codex-cli` (`gpt-6-luna`, suy luận cao, thư mục rỗng, tắt công cụ lệnh). **Báo trước cho chủ repo** nội dung gửi ra ngoài (đoạn văn trong data) trước khi gửi. Đọc lại các cặp Codex khác kết quả của máy hoặc kiểm; kết quả ghi là "nhãn máy", không phải nhãn người.
- [ ] **Step 2: Mẫu và chấm cạnh.** Mỗi hồ sơ: mẫu cạnh và mẫu cặp bị bỏ ở từng bước, cặp kiểm; đo độ đúng cạnh và độ đúng loại/chiều, độ phủ trên mẫu; đọc lại bất đồng.
- [ ] **Step 3: Viết `docs/report/multi-type.md`** theo cùng cấu trúc `docs/report/person-grouping.md` và `relation.md`: dữ liệu và loại; tách (số đếm từng loại, mẫu Codex); gom (bảng train/val/test của từng loại, số kiểm rò rỉ trước/sau, so sánh với bản người lẫn, đối chiếu mốc tên trùng, chia sẻ cổng, mẫu Codex trên `out/multi`); quan hệ (bảng từng bước từng hồ sơ, tiền, ước tính 1 triệu node, mẫu Codex); luật duy nhất (tên kèm chú thích) và hệ quả; những gì **chưa** làm hoặc chưa đo; dữ liệu đã gửi ra ngoài (Jev, Codex) kèm số lượng.
- [ ] **Step 4: Cập nhật tài liệu và bộ nhớ** (`TASK_SPLIT.md`, `docs/handoff/graph-query.md`; ghi `memory/multi-type-spike.md` quyết định 06/12/2026 và kết quả).
- [ ] **Step 5: Chạy toàn bộ test** ba thư mục và `contract.check` trên `out/multi`; ghi số test và kết quả vào cuối báo cáo.
