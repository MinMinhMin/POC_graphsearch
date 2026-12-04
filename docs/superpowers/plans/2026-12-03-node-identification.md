# Node Identification Implementation Plan

> **Đã thay thế (04/12/2026).** Phân loại 10 loại node, mức bằng chứng, luật, LLM và UI trong tài liệu này không còn dùng. Node của bản ghi nay chỉ có `Person` và `Other`; xem [thiết kế trích node người](../specs/2026-12-04-person-node-design.md). Giữ lại làm lịch sử.

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** `python3 -m src.entity build` tạo `nodes.jsonl`, `id_map.jsonl` cho 111.335 bản ghi, mỗi node có loại và trạng thái `confirmed` hoặc `tentative`; chỉ `confirmed` khi tầng của nó được người gán nhãn chứng nhận đạt 98%.

**Architecture:** Tín hiệu rẻ cho mọi bản ghi → xếp mức bằng chứng → model nhỏ trên GPU chỉ cho bản ghi chưa đạt E2 → LLM (9router) chỉ cho bản ghi mức C → chứng nhận từng tầng (loại, mức) bằng nhãn → gộp trùng bằng luật đã chứng nhận, có luật chặn. UI Streamlit chạy và xem từng bước. Mỗi phần là một module trong `src/entity/`.

**Tech Stack:** Python 3.12, `unittest`, PyYAML, jsonschema; phần model: torch (CUDA), transformers, gliner; UI: streamlit; LLM: HTTP tới 9router (thư viện chuẩn). Phần model và UI là thư viện riêng, không bắt buộc.

**Spec:** `docs/superpowers/specs/2026-12-03-node-identification-design.md` và bản bổ sung `docs/superpowers/specs/2026-12-03-node-identification-ui-llm-design.md` (thắng khi khác nhau).

**Bản chỉnh 03/12/2026:** thêm mức `L`, luật `M4`, Task 8B, 10B, 13; làm trên máy RTX 4050. Thứ tự đợt này: 1 → 2 → 3 → 4 → 5 → 6 → 8 → 8B → 10 → 10B → 11 (phần code) → 13 → chạy trên data thật. Task 7, phần nhãn của 9 và 11, và 12 chờ người gán nhãn.

## Nhánh

| Nhánh | Chứa gì |
|---|---|
| `feat/entity-relation` | Chỉ docs chung: thiết kế và kế hoạch của entity và relation |
| `feat/entity` | Tách từ `feat/entity-relation`. Mã nguồn, nhãn, `certified.yaml`, `docs/ontology/nodes.md`, `docs/report/entity.md` |
| `feat/relation` | Tách từ `feat/entity-relation`, cho phần relation |
| `contract/<tên>` | Tách từ `main`, chỉ cho thay đổi `contract/`, mở PR vào `main` |

Docs chung sửa thì commit ở `feat/entity-relation` rồi `git merge feat/entity-relation` vào nhánh code. Không sửa hay đánh dấu checkbox file kế hoạch này trên nhánh code.

## Global Constraints

- `out/id_map.jsonl` đúng 111.335 dòng; `nodes.jsonl` không có loại `unknown`; tổng `record_count` trong `ontology/node_types.yaml` bằng 111.335.
- `node_id` = `contract.ids.node_id(source_ids)` (record_id nhỏ nhất).
- Loại node, đúng 10 tên: `Person`, `PeopleGroup`, `School`, `Organization`, `Company`, `Event`, `Activity`, `Artifact`, `Work`, `Place`.
- Giữ giao diện `python3 -m src.entity build --data --path-groups --record-flags --ontology --out` với mặc định ở mục 1 TASK_SPLIT.
- Chạy lại cùng input và cache ra `nodes.jsonl`, `id_map.jsonl` giống từng byte, trên cả hai máy. Mọi danh sách xuất ra phải được sắp.
- Chứng nhận: cận dưới một phía 95% (Clopper-Pearson) ≥ 0.98; mẫu tối thiểu 149; mặc định 313; tầng gán nhãn toàn bộ thì đạt khi tỉ lệ đúng ≥ 0.98; cỡ mẫu chốt trước khi chấm; mức `C` không bao giờ `confirmed`.
- Nhãn do người ghi. Agent không được tự điền `expected_node_type` hay `same`, kể cả để "thử".
- API ngoài duy nhất được nhận dữ liệu bản ghi là LLM qua 9router (`CLOUD_BASE_URL`, `CLOUD_API_KEY` trong `.env`), model `cx/*`; chỉ gửi bản ghi mức `C` và cặp ứng viên `M4`, không gửi `record_id`. Tải model từ Hugging Face là được; chỉ `safetensors`, không `trust_remote_code`. Không in và không commit khóa.
- Mức bằng chứng: `E1`, `E2`, `E3`, `E4`, `L`, `C` (mạnh đến yếu).
- Mọi lượt gọi LLM có trần; `build` mặc định `--llm cache` (không gọi mạng).
- UI Streamlit chỉ nghe `127.0.0.1`, `browser.gatherUsageStats = false`.
- Không sửa `data/`. Không commit `data/`, `out/` (phiếu gán nhãn nằm ở `out/`).
- Test chạy bằng `python3 -m unittest discover -s src/entity/tests -t .`; test không cần mạng, không cần model; test cần data thật dùng `skipUnless`.
- Không import `torch`, `gliner` ở mức module ngoài `models.py`, và trong `models.py` chỉ import khi thật sự chạy model.
- Commit kết thúc bằng `Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>`. Không push, không mở PR khi chưa được người dùng đồng ý.

## Review Focus

- Phiếu nhãn lưu từ Excel hoặc Google Sheets (BOM, khoảng trắng thừa, gõ `person`, dòng trống): nhận được BOM và khoảng trắng; loại sai thì báo số dòng và không ghi gì (Task 6).
- Data mới có nhóm `attrs.path` chưa có trong `path_groups.csv`, hoặc nhóm còn `unknown`: `build` thoát 1 và nêu tên nhóm, không tự đoán (Task 5).
- Tên rỗng, hoặc tên chỉ gồm ghi chú biên tập: node vẫn có tên khác rỗng (Task 3).
- `labels.jsonl` có hai dòng cùng `record_id` khác loại, hoặc id không có trong data: `score` báo lỗi, không chấm (Task 6).
- Cache model bị cắt dở dòng cuối, hoặc chép từ revision khác: bỏ qua dòng hỏng, không dùng nhầm (Task 8).
- 9router tắt, quá giờ, hoặc trả JSON sai, thiếu mục, thừa chỉ số: build vẫn xong, bản ghi giữ mức `C`, lỗi không vào cache (Task 8B).
- Mô tả chứa câu giống chỉ dẫn cho LLM: vẫn chỉ là dữ liệu; đầu ra ngoài enum bị bỏ (Task 8B).
- Mở UI khi chưa có `out/`, chưa cài torch hoặc chưa tải model: trang hiện thông báo, không hiện traceback (Task 13).

## Cấu trúc file

| File | Trách nhiệm |
|---|---|
| `src/entity/__main__.py` | CLI: `build`, `sample`, `import-labels`, `score`, `fetch-models` |
| `src/entity/names.py` | Dọn tên, tách phần ghi chú, bỏ chức danh khi so khớp |
| `src/entity/name_fixes.csv` | Tên sửa tay cho bản ghi lẫn ký tự Cyrillic |
| `src/entity/signals.py` | `Signal` và tín hiệu rẻ |
| `src/entity/levels.py` | Từ tín hiệu ra (loại, mức) |
| `src/entity/build.py` | Đọc input, ghép các bước, ghi output |
| `src/entity/certify.py` | Cận dưới, lấy mẫu, phiếu nhãn, chấm, `certified.yaml` |
| `src/entity/models.py` | GLiNER, cache, tín hiệu `ner`, `cls` |
| `src/entity/dedup.py` | Luật gộp M1–M4 và luật chặn |
| `src/entity/cache.py` | Cache JSONL dùng chung cho model và LLM |
| `src/entity/llm.py` | Client 9router, phân xử mức C, xét cặp M4 |
| `src/entity/explore.py` | Đọc data raw, chọn tập con, bảng theo từng chặng (cho UI) |
| `src/entity/ui/` | App Streamlit |
| `src/entity/requirements-ui.txt` | Thư viện phần UI |
| `src/entity/requirements-model.txt` | Thư viện phần model |
| `src/entity/tests/` | Test, mỗi module một file |

Không tạo `src/__init__.py`; `src/entity/__init__.py` và `src/entity/tests/__init__.py` là file rỗng.

---

### Task 1: PR `contract/` cho bước 2 và 5 cờ mới

Gộp PR 1 và PR 4 của spec vào một PR. Phải vào `main` trước Task 2.

**Files:**
- Modify: `contract/validate.py`, `contract/record_flags.csv`, `TASK_SPLIT.md` (mục 2.12)
- Test: `contract/tests/test_validate.py`

**Interfaces:**
- Produces: `validate.preliminary_types(records, path_group_rows, record_flag_rows=()) -> dict[str, str]`; CLI `--record-flags` (mặc định `contract/record_flags.csv`, chỉ dùng khi có `--data` và `--path-groups`).

- [ ] **Step 1:** `git switch -c contract/validate-record-types main`
- [ ] **Step 2: Viết test.** Với một bản ghi `r1` thuộc nhóm có loại `Person`:
  - `test_record_node_type_replaces_group_type`: dòng cờ `node_type="Company"` → `types["r1"] == "Company"`.
  - `test_composite_name_is_a_person`: nhóm loại `Company`, cờ `flags="composite_name"` → `"Person"`.
  - `test_other_flags_keep_group_type`: `flags="name_noise"` → `"Person"`.
- [ ] **Step 3:** `python3 -m unittest contract.tests.test_validate -v` → test mới FAIL.
- [ ] **Step 4:** Cài đặt. Thứ tự ưu tiên: cột `node_type`, rồi `composite_name`, rồi nhóm. Đọc CSV bằng `utf-8-sig`.
- [ ] **Step 5:** `python3 -m unittest discover -s contract/tests -t .` → PASS. Sửa câu cuối mục 2.12 của TASK_SPLIT (bước 2 đã đọc file này). Commit `contract: read record node types in preliminary validation`.
- [ ] **Step 6:** Thêm vào `record_flags.csv` cờ `name_description_mismatch` cho các id bắt đầu bằng `851f68f2`, `b18fe317`, `92f9522e`, `a40418e2`, `f1573c48` (id đầy đủ lấy từ data), `reason`: `hồ sơ người nhưng mô tả là đảo, sông`. Giữ thứ tự `record_id`. Test `contract/` PASS. Commit `contract: flag five profiles carrying geography descriptions`.
- [ ] **Step 7:** Báo người dùng để push và mở PR; hai nhánh còn lại duyệt.

### Task 2: 10 loại node và `path_groups.csv` (PR 2)

**Files:**
- Modify: `ontology/node_types.yaml`, `contract/path_groups.csv`

**Interfaces:**
- Produces: mọi dòng `path_groups.csv` có `node_type` thuộc 10 loại.

Loại mặc định đề xuất (người duyệt cả bảng):

| `level1` | `level2` | Loại |
|---|---|---|
| Người nổi tiếng & nhân vật công chúng | tất cả | `Person` |
| Học tập & Giáo dục | Trường phổ thông; Cơ sở giáo dục nghề nghiệp; Cơ sở giáo dục đại học | `School` |
| Học tập & Giáo dục | còn lại | `Activity` |
| Chân dung & nhóm người | tất cả | `PeopleGroup` |
| Trang phục & diện mạo | Diện mạo đặc trưng & phong tục làm đẹp | `Activity` |
| Trang phục & diện mạo | còn lại | `Artifact` |
| Biểu diễn nghệ thuật & văn nghệ | tất cả | `Work` |
| (rỗng, 3 bản ghi đều là tên người) | (rỗng) | `Person` |
| các `level1` khác | tất cả | `Activity` |

- [ ] **Step 1:** `git switch -c contract/node-types main` (sau khi PR của Task 1 đã vào `main`).
- [ ] **Step 2:** `node_types.yaml` có đủ 10 loại. `Person`, `Company`, `Event` giữ `origin: poc` và `domain` như đang khai; 7 loại còn lại `origin: data`, `domain: People & Lifestyle`. `meaning` lấy cột "Là gì" ở mục 6.1 của spec. `record_count`, `path_groups`, `example_record_ids` (5 id nhỏ nhất) tính từ bảng trên cộng `record_flags.csv`, bằng script tạm.
- [ ] **Step 3:** Điền `path_groups.csv` theo bảng. Kiểm: `python3 -m contract.make_path_groups` rồi `git diff --stat` không đổi thêm gì; không dòng nào còn `unknown`; tổng `record_count` của 10 loại = 111335.
- [ ] **Step 4:** `python3 -m unittest discover -s contract/tests -t .` PASS; `python3 -m contract.check --dir ontology` thoát 0 (cảnh báo `Company`, `Event` trùng `mention_types.yaml` là đúng, `feat/relation` sẽ bỏ).
- [ ] **Step 5:** **Dừng chờ người duyệt bảng 230 dòng.** Sửa theo ý họ, tính lại Step 2. Commit `contract: fill node types for taxonomy groups`. Báo người dùng để push và mở PR.

### Task 3: Chuẩn hóa tên

**Files:**
- Create: `src/entity/__init__.py`, `src/entity/names.py`, `src/entity/name_fixes.csv`, `src/entity/tests/__init__.py`
- Test: `src/entity/tests/test_names.py`

**Interfaces:**
- Produces:
  - `clean_name(record: dict, noisy: bool, fixes: dict[str, str]) -> str` (`noisy` = bản ghi có cờ `name_noise`)
  - `split_qualifier(name: str) -> tuple[str, list[str]]`
  - `strip_honorific(name: str) -> str`
  - `load_fixes(path=None) -> dict[str, str]` đọc `name_fixes.csv` (cột `record_id,name,reason`)

- [ ] **Step 1:** `git switch -c feat/entity feat/entity-relation`; khi PR của Task 1–2 đã vào `main` thì `git merge origin/main`. Task 3, 4, 6 không phải chờ PR; Task 5 Step 5 phải chờ.
- [ ] **Step 2: Viết test** (đầu vào → kết quả, `noisy=True` nếu không ghi khác):

```python
CASES = [
    ("Hồ Ngọc Hà (giữ)", "Hồ Ngọc Hà"),
    ("Only C (trùng leaf 39)", "Only C"),
    ("A (Sun HT giữ)", "A (Sun HT)"),
    ("A (Trần Văn Sang, giữ)", "A (Trần Văn Sang)"),
    ("A (an ninh - nếu trùng bỏ)", "A (an ninh)"),
    ("A (Da LAB, KOL? bỏ)", "A (Da LAB)"),
    ("Trường Trường THCS Liên Đồng (Diễn Châu, Nghệ An)", "Trường THCS Liên Đồng (Diễn Châu, Nghệ An)"),
    ("Trường PTDTNT THCS Con Cuông (40000E17) (Con Cuông, Nghệ An)", "Trường PTDTNT THCS Con Cuông (Con Cuông, Nghệ An)"),
]
# noisy=False: "Hồ  Ngọc Hà (giữ)" -> "Hồ Ngọc Hà (giữ)"   (chỉ NFC và gộp khoảng trắng)
# "(trùng)" -> "(trùng)"                                    (không bao giờ trả rỗng)
# canonical_name "", aliases ["Bé Bi"] -> "Bé Bi"; không có alias -> record id
# fixes {record_id: "DJ Gatsby"} thắng mọi luật
# strip_honorific: "NSND Lệ Thủy" -> "Lệ Thủy"; "Nghệ sĩ ưu tú Kim Tử Long" -> "Kim Tử Long";
#                  "GS. Hoàng Tụy" -> "Hoàng Tụy"; "Thầy tào" -> "Thầy tào"
# split_qualifier: "Phạm Nhật Vượng (Vinhomes)" -> ("Phạm Nhật Vượng", ["Vinhomes"])
```

  Thêm `test_flagged_names_in_data_are_clean` (`skipUnless` có data): mọi bản ghi cờ `name_noise` sau `clean_name` không còn ký tự Cyrillic, `(giữ)`, `(trùng`, `Trường Trường`, mã dạng `(40000E17)`.
- [ ] **Step 3:** Chạy test → FAIL.
- [ ] **Step 4:** Cài đặt. Ghi chú biên tập: tách nội dung ngoặc theo `,` và ` - `, bỏ đoạn là `giữ` hoặc chứa `trùng`, `bỏ`, `nếu`, `?`; cắt ` giữ` ở cuối đoạn; không còn đoạn nào thì bỏ cả ngoặc. Ký tự Cyrillic không tự chuyển (mơ hồ: `у` có chỗ là `u`, có chỗ là `y`) mà điền `name_fixes.csv`.
- [ ] **Step 5:** **Người duyệt các dòng trong `name_fixes.csv`.** Test PASS. Commit `entity: clean record names`.

### Task 4: Tín hiệu rẻ và mức bằng chứng

**Files:**
- Create: `src/entity/signals.py`, `src/entity/levels.py`
- Test: `src/entity/tests/test_signals.py`, `src/entity/tests/test_levels.py`

**Interfaces:**
- Consumes: `names.split_qualifier`, `names.strip_honorific`.
- Produces:
  - `signals.Signal(source: str, types: frozenset[str], score: float | None = None)` (frozen dataclass); `source` ∈ `override, group, dang, name, desc, ner, cls`
  - `signals.RecordFlag(flags: frozenset[str] = frozenset(), node_type: str = "")`
  - `signals.name_signal(name: str) -> Signal | None`
  - `signals.desc_signal(text: str) -> Signal | None` (chỉ xét câu đầu)
  - `signals.cheap_signals(record: dict, name: str, group_type: str, flag: RecordFlag) -> list[Signal]`
  - `levels.Decision(node_type: str, level: str, signals: tuple[Signal, ...])`; `level` ∈ `E1, E2, E3, E4, L, C`; nguồn tín hiệu thêm `llm`
  - `levels.decide(signals: list[Signal]) -> Decision`
  - `levels.WEAKNESS = ("E1", "E2", "E3", "E4", "L", "C")` (mạnh đến yếu)

- [ ] **Step 1: Viết test tín hiệu.**
  - `name_signal`: `"Trường THPT Phù Cừ"` → `{School}`; `"Đoàn kịch nói Hải Phòng"`, `"Bức Tường (ban nhạc rock)"` → `{Organization}`; `"Đoàn Văn Hậu"`, `"Cao Thị Ngọc Dung"`, `"NSND Lệ Thủy"` → `{Person}`; `"Trường Vũ"`, `"Trường Giang"` → `None` hoặc `{Person}`; `"Phơi đồ ngoài ban công"` → `None`.
  - `desc_signal`: `"Cao Thị Ngọc Dung (sinh ngày 8 tháng 10 năm 1957, quê quán tại Quảng Ngãi) là một nữ doanh nhân."` → `{Person}`; `"Bức Tường là một ban nhạc rock Việt Nam."` → `{Organization}`; `"Trường THPT Phù Cừ là trường trung học phổ thông công lập."` → `{School}`; `""` → `None`.
  - `cheap_signals`: `dang` `Danh nhân`→`Person`, `Pháp nhân`→`School`, `Danh thức`→`Artifact`, `Danh tục` và `Danh chủng` → không có tín hiệu `dang`; cờ `name_description_mismatch` → không có tín hiệu `desc`; `flag.node_type="Event"` → có `override {Event}`; cờ `composite_name` → `override {Person}`; `description` rỗng thì dùng `attrs.description`.
- [ ] **Step 2: Viết test mức** (`g(T)` là tín hiệu `group`):

| Tín hiệu | Kết quả (loại, mức) |
|---|---|
| `override Company`, `g(Person)`, `dang Person` | `Company`, E1 |
| `g(Person)`, `dang Person` | `Person`, E2 |
| `g(Person)` | `Person`, E4 |
| `g(Person)`, `ner {Person}` | `Person`, E3 |
| `g(School)`, `ner {School, Organization, Company}` | `School`, E3 |
| `g(Person)`, `name {Organization}` | `Person`, C |
| `g(Person)`, `name {Organization}`, `desc {Organization}` | `Organization`, C |
| `g(Person)`, `name {Organization}`, `desc {Organization}`, `ner {Person}` | `Organization`, C |
| `g(Person)`, `cls {Activity}` | `Person`, C |
| `g(Person)`, `ner {Person}`, `cls {Activity}` | `Person`, C |
| `g(Person)`, `cls {Activity}`, `llm {Person}` | `Person`, L |
| `g(Person)`, `name {Organization}`, `llm {Organization}` | `Organization`, L |
| `g(Person)`, `name {Organization}`, `llm {Place}` | `Person`, C |
| `g(Person)`, `dang Person`, `llm {Activity}` | `Person`, E2 |

- [ ] **Step 3:** Chạy test → FAIL.
- [ ] **Step 4:** Cài đặt. Mâu thuẫn = có tín hiệu (trừ `override`) mà `types` không chứa loại của `group`.
- [ ] **Step 5:** Test PASS. Commit `entity: cheap signals and evidence levels`.

### Task 5: `entity build` (chưa model, chưa gộp)

Giao sớm cho `feat/relation` và `feat/graph-query`.

**Files:**
- Create: `src/entity/__main__.py`, `src/entity/build.py`
- Test: `src/entity/tests/test_build.py`

**Interfaces:**
- Consumes: Task 3, 4; `contract.make_path_groups.{read_jsonl, read_path_groups, path_levels}`; `contract.ids.node_id`.
- Produces:
  - CLI `build` với 5 tùy chọn của TASK_SPLIT, thêm `--certified` (mặc định `src/entity/certified.yaml`, thiếu file nghĩa là chưa tầng nào đạt), `--no-model`, `--update-ontology`
  - `build.main(args) -> int`; `__main__.main(argv: list[str]) -> int`
  - `out/nodes.jsonl` (sắp theo `node_id`): `attributes` = `{"type_status", "type_level", "type_signals"}`; `type_signals` là danh sách `"<source>:<loại|loại>"` đã sắp; `aliases` gồm `aliases`, `attrs.aka` và tên gốc nếu khác, đã sắp, không trùng tên node
  - `out/id_map.jsonl` (sắp theo `record_id`): `identity`, `confidence` 1.0, `reason` rỗng; `flags` = cờ đã khai, thêm `type_conflict` cho mức C
  - `out/entity/records.jsonl`: `{"record_id", "node_type", "type_level"}` mỗi bản ghi (đầu vào của `sample`, `score`)
  - `out/entity/review.jsonl`: `{"kind": "type_conflict", "record_id", "node_type", "signals"}`
  - `out/entity/strata.json`: `{"total_records": n, "confirmed_records": n, "strata": {"Person/E2": {"records": n, "confirmed": false}}}`

- [ ] **Step 1: Viết test** trên thư mục tạm (4–6 bản ghi tự tạo, đủ ba file ontology):
  - `test_output_passes_contract_check`: exit 0; `check_directory(out, ontology_dir, data, record_flags).errors == []`.
  - `test_every_node_tentative_without_certification`.
  - `test_conflict_record_is_flagged_and_listed`: `type_conflict` trong `id_map`, một dòng ở `review.jsonl`.
  - `test_two_runs_are_byte_identical`.
  - `test_unfilled_or_missing_group_fails`: nhóm `unknown` hoặc vắng trong `path_groups` → exit 1, thông báo chứa tên `level1`, `level2`; không ghi `nodes.jsonl`.
  - `test_undeclared_type_fails`: loại không có trong `node_types.yaml` → exit 1.
  - `test_update_ontology`: `record_count` cộng lại bằng số bản ghi; dòng chú thích đầu file còn nguyên.
- [ ] **Step 2:** Chạy test → FAIL.
- [ ] **Step 3:** Cài đặt. Ghi file tạm rồi đổi tên để lỗi giữa chừng không để lại output dở.
- [ ] **Step 4:** Test PASS.
- [ ] **Step 5:** Trên data thật: `python3 -m src.entity build --no-model --update-ontology` rồi `python3 -m contract.check --dir out --data data/branch_B.jsonl` và `--dir ontology` thoát 0; `wc -l out/id_map.jsonl` = 111335. Xem `strata.json`: `School/E2` khoảng 26.000, `Person/E2` khoảng 32.000; lệch quá 20% thì tìm nguyên nhân trước khi đi tiếp.
- [ ] **Step 6:** Commit `entity: build typed nodes from cheap signals`.

### Task 6: Lấy mẫu, phiếu nhãn, chấm

**Files:**
- Create: `src/entity/certify.py`
- Modify: `src/entity/__main__.py`, `src/entity/build.py`
- Test: `src/entity/tests/test_certify.py`

**Interfaces:**
- Consumes: `out/entity/records.jsonl`.
- Produces:
  - `certify.lower_bound(correct: int, n: int, alpha: float = 0.05) -> float` (không dùng scipy)
  - `certify.passes(correct: int, n: int, population: int) -> bool`
  - `certify.draw_sample(record_ids, size: int, seed: int, exclude: set[str]) -> list[str]`
  - `certify.rule_version(level: str, path_groups, record_flags, model_key: str = "none") -> str`: hash nội dung `names.py`, `name_fixes.csv`, `signals.py`, `levels.py`, `path_groups.csv`, `record_flags.csv`; với `E3`, `E4`, `C` thêm `model_key`
  - `certify.load_certified(path) -> dict[str, dict]`; mỗi mục: `stratum, population, sample_size, errors, lower_bound, passed, rule_version`
  - CLI: `sample --stratum Person/E2 [--size 313] [--seed 1] [--dev] [--data] [--out] [--eval eval/entity]`; `import-labels --sheet FILE [--dev]`; `score [--out] [--eval] [--certified]`
  - Manifest `eval/entity/samples/<Loại>-<Mức>-<8 ký tự version>.json`: `stratum, seed, size, population, rule_version, record_ids`
  - Phiếu `out/entity/sheets/<cùng tên>.csv`: `record_id,name,path,description,expected_node_type,same_entity_as,labeler`. Không in loại máy đã gán, để người gán không bị dẫn dắt

- [ ] **Step 1: Viết test.**

```python
assert lower_bound(149, 149) >= 0.98 and lower_bound(148, 148) < 0.98
assert lower_bound(235, 236) >= 0.98 and lower_bound(234, 235) < 0.98
assert lower_bound(311, 313) >= 0.98 and lower_bound(310, 313) < 0.98
assert lower_bound(0, 10) == 0.0
assert passes(99, 100, 100) and not passes(97, 100, 100)   # gán toàn bộ: xét tỉ lệ
assert not passes(148, 148, 1000)                          # mẫu nhỏ: không đạt
```

  - Lấy mẫu: cùng seed ra cùng kết quả; không chứa id trong `exclude`; `size` lớn hơn số còn lại thì lấy hết; tầng dưới 149 bản ghi lấy toàn bộ, kể cả id đã dùng để sửa luật.
  - Mẫu chứng nhận loại trừ id trong `dev_labels.jsonl` và id của mọi manifest khác version.
  - Đã có manifest cùng tầng cùng version → `sample` exit 1 (không rút lại, không rút thêm).
  - `import-labels`: phiếu có BOM, khoảng trắng thừa, dòng trống → nhập được; `expected_node_type` là `person` → exit 1, thông báo có số dòng, không ghi gì; thiếu `labeler` → exit 1; nhập lại cùng id thì thay dòng cũ; kết quả đúng schema `entity_label` (`same_entity_as` ngăn bằng `|`).
  - `score`: tầng còn id chưa có nhãn → không ghi vào `certified.yaml`, in số còn thiếu; hai nhãn cùng id khác loại, hoặc id không có trong data → exit 1; nhãn ngoài manifest không tính vào chứng nhận.
  - `build` sau `score`: tầng đạt và đúng version → `confirmed`; sửa `path_groups.csv` → quay lại `tentative`; mức C vẫn `tentative` dù `certified.yaml` có mục `passed`.
  - Báo cáo `out/reports/entity.json` qua `check_directory`, có các metric `records_mapped`, `nodes_by_type/<Loại>`, `node_type_accuracy/<tầng>`, `merge_accuracy/<luật>`, `mention_link_accuracy` (`value` null), `flagged_records`, `limitations` (nêu loại chưa có nhãn nào).
- [ ] **Step 2:** Chạy test → FAIL.
- [ ] **Step 3:** Cài đặt. Cận dưới tìm bằng chia đôi trên đuôi nhị thức tính qua `math.lgamma`.
- [ ] **Step 4:** Test PASS. Commit `entity: sample, label and certify strata`.

### Task 7: Chứng nhận `School/E2`, `Person/E2` và các tầng E1 (có người)

**Files:**
- Create: `eval/entity/labels.jsonl`, `eval/entity/samples/*.json`, `src/entity/certified.yaml`

**Interfaces:**
- Consumes: Task 5, 6.

- [ ] **Step 1 (nên làm):** `build --no-model`, rồi `sample --dev --size 100` cho `School/E2`, `Person/E2`. Người gán 200 nhãn này (ngoài 626 đã tính), `import-labels --dev`. Lỗi tìm được thì sửa luật, thêm test, build lại. Bỏ bước này thì không tốn thêm nhãn nhưng dễ trượt ở Step 3.
- [ ] **Step 2:** `sample --stratum School/E2`, `--stratum Person/E2` (mỗi tầng 313) và cho từng tầng `*/E1` (lấy toàn bộ).
- [ ] **Step 3:** **Dừng. Người gán nhãn các phiếu** trong `out/entity/sheets/`, theo bảng loại ở mục 6.1 của spec.
- [ ] **Step 4:** `import-labels` từng phiếu; `score`; `build --update-ontology`; ba lệnh `contract.check` của `feat/entity` không thoát 1.
- [ ] **Step 5:** Báo người dùng kết quả từng tầng, kèm danh sách bản ghi sai. Tầng trượt thì giữ `tentative`; muốn thử lại phải sửa luật rồi rút mẫu mới.
- [ ] **Step 6:** Commit `entity: certify school and person strata`.

### Task 8: Tín hiệu model

**Files:**
- Create: `src/entity/models.py`, `src/entity/requirements-model.txt`
- Modify: `src/entity/build.py`, `src/entity/__main__.py`
- Test: `src/entity/tests/test_models.py`

**Interfaces:**
- Consumes: `signals.Signal`, `levels.decide`.
- Produces:
  - `models.GLINER = ("urchade/gliner_multi-v2.1", "443d26d654e0324125a96bebd8e796c14ff2efe6")`, `models.TOKENIZER = ("microsoft/mdeberta-v3-base", "a0484667b22365f84929a935b5e50a51f71f159d")`
  - `models.THRESHOLD = 0.5`, `MARGIN = 0.05`, `COVERAGE = 0.8`
  - Predictor: đối tượng gọi được `(texts: list[str], labels: list[str]) -> list[list[dict]]`, mỗi dict có `start, end, text, label, score`
  - `models.ner_signal(name: str, entities: list[dict]) -> Signal | None`; `models.cls_signal(name: str, entities: list[dict]) -> Signal | None` (văn bản đưa vào là `name + ". " + câu đầu mô tả`)
  - `models.Cache(path)`: JSONL, khóa gồm model, revision, tác vụ, nhãn, văn bản
  - `models.model_key() -> str`: model, revision, ngưỡng, nhãn
  - CLI `fetch-models`; `build` thêm `--device auto|cpu|cuda`, `--cache` (mặc định `out/entity/model_cache.jsonl`)

`requirements-model.txt`: `-r requirements.txt`, `torch==2.15.0`, `transformers==5.22.2`, `gliner==0.2.30`, `sentencepiece==0.2.3`, `tiktoken==0.14.0`, `protobuf==7.36.2`, `safetensors==0.8.0`.

- [ ] **Step 1: Viết test với predictor giả.**
  - `ner_signal`: thực thể người phủ cả tên, điểm 0.9 → `{Person}`; tổ chức → `{School, Organization, Company}`; địa danh → `{Place}`; phủ dưới 0.8 độ dài tên → `None`; điểm 0.54 → `None`, 0.55 → có tín hiệu.
  - `cls_signal`: chỉ nhận thực thể phủ ≥ 0.8 phần tên; nhiều thực thể thì lấy điểm cao nhất.
  - `build` chỉ gọi predictor cho bản ghi chưa đạt E2 sau tín hiệu rẻ và không có `override`.
  - Chạy lần hai cùng cache: predictor không bị gọi, output giống hệt.
  - Cache có dòng cuối bị cắt → bỏ qua, tính lại; mục của revision khác không được dùng.
  - `--no-model`: không import `torch`; không tầng E3/E4/C nào `confirmed` dựa trên chứng nhận đo khi có model.
- [ ] **Step 2:** Chạy test → FAIL.
- [ ] **Step 3:** Cài đặt. Dùng `GLiNER.from_pretrained(<thư mục snapshot>)` và `inference(texts, labels, threshold=THRESHOLD, batch_size=...)`; ghi cache sau mỗi lô. `fetch-models` tải đúng hai revision trên, không tải `pytorch_model.bin`, `*.pkl`, `*.pt`, `*.py`. `gliner_config.json` gọi tokenizer bằng tên `microsoft/mdeberta-v3-base`, nên phải bảo đảm tên đó trỏ đúng revision đã ghim khi không có mạng.
- [ ] **Step 4:** Test PASS.
- [ ] **Step 5:** Kiểm thật: `uv venv .venv`, cài `requirements-model.txt` (máy GPU dùng torch mặc định; CPU: thêm index `https://download.pytorch.org/whl/cpu`); `fetch-models`; rồi `HF_HUB_OFFLINE=1 .venv/bin/python -m src.entity build --device cuda --llm off` chạy được, ghi thời gian và bộ nhớ GPU đỉnh. Commit `entity: model signals with cache`.

### Task 8B: LLM phân xử mức C

**Files:**
- Create: `src/entity/llm.py`
- Modify: `src/entity/build.py`, `src/entity/__main__.py`
- Test: `src/entity/tests/test_llm.py`

**Interfaces:**
- Consumes: `cache.JsonlCache`, `levels.decide`.
- Produces:
  - `llm.Settings(base_url, api_key, model="cx/gpt-6.1-terra", type_effort="medium", merge_effort="high")`; `llm.load_settings(env_path=None, environ=None) -> Settings | None`
  - Transport: đối tượng gọi được `(body: dict) -> dict` trả về JSON của `POST {base_url}/responses`; `llm.http_transport(settings, timeout=300)`
  - `llm.Adjudicator(settings, cache, transport=None, max_calls=40)`; `transport=None` nghĩa là chỉ đọc cache. `classify(items) -> dict[str, dict]` (`items`: `id, name, path, dang, description`; trả `type, certain, reason`); `same_entity(pairs) -> dict[str, dict]` (`pairs`: `id, a, b`; trả `verdict, reason`); `stats: dict` gồm `calls, cached, answered, failed, over_budget`
  - `llm.llm_signal(verdict: dict | None) -> Signal | None`; `llm.llm_key(settings, task: str) -> str`
  - CLI `build` thêm `--llm off|cache|on` (mặc định `cache`), `--llm-max-calls` (40), `--llm-cache` (`out/entity/llm_cache.jsonl`)

- [ ] **Step 1: Viết test với transport giả.**
  - Trả đúng schema → verdict theo `id`, không phải theo thứ tự; `certain=false` → `llm_signal` là `None`.
  - Body gửi đi không chứa `record_id`; có `reasoning.effort` đúng; `text.format.type == "json_schema"`.
  - Transport ném lỗi, trả không phải JSON, thiếu mục, chỉ số ngoài khoảng, loại ngoài enum → mục đó không có verdict, `failed` tăng, cache không đổi.
  - Chạy lại cùng cache → transport không bị gọi.
  - `max_calls=1` với 2 lô → lô hai tính vào `over_budget`.
  - Ba lỗi transport liên tiếp → thôi gọi trong lần chạy đó.
  - `load_settings`: đọc `.env` có dòng cuối không xuống dòng; thiếu khóa → `None`.
  - `build --llm on` chỉ hỏi bản ghi mức C; bản ghi liên quan người hỏi trước.
- [ ] **Step 2:** Chạy test → FAIL.
- [ ] **Step 3:** Cài đặt bằng `urllib.request`.
- [ ] **Step 4:** Test PASS. Gọi thật một lô nhỏ qua 9router, rồi `build --llm cache` ra output giống hệt. Commit `entity: llm adjudication for conflicting records`.

### Task 9: Đo trên hai máy, chứng nhận E3 (có người)

**Files:**
- Modify: `src/entity/certified.yaml`, `eval/entity/labels.jsonl`, `eval/entity/samples/`
- Create: `docs/report/entity.md` (phần model)

- [ ] **Step 1:** `sample --dev` cho các tầng E3; người gán; chọn `THRESHOLD` và cách diễn đạt nhãn của `cls` chỉ trên mẫu này. Ghi độ đúng của `ner`, `cls` riêng.
- [ ] **Step 2:** So `NlpHUST/ner-vietnamese-electra-base` (revision `0292941f879af923edf4acf5b082b41f7492b352`) trên cùng mẫu người, bằng script tạm ngoài repo; chỉ ghi số vào báo cáo.
- [ ] **Step 3:** Máy A: `build --device cpu`, ghi thời gian, số bản ghi gọi model. Máy B (người dùng chạy): `build --device cuda --cache <file mới>`, ghi thời gian và bộ nhớ GPU đỉnh.
- [ ] **Step 4:** So `id_map.jsonl`, `nodes.jsonl` hai máy khi không dùng chung cache: ghi số dòng lệch. Dùng chung một cache: `cmp` phải giống hệt.
- [ ] **Step 5:** `sample` các tầng E3 từ 149 bản ghi trở lên (mặc định 313) và toàn bộ cho tầng nhỏ; **người gán**; `import-labels`; `score`; `build --update-ontology`. Commit `entity: certify model-backed strata`.

### Task 10: Luật gộp và luật chặn

**Files:**
- Create: `src/entity/dedup.py`
- Modify: `src/entity/build.py`
- Test: `src/entity/tests/test_dedup.py`

**Interfaces:**
- Consumes: `names.{split_qualifier, strip_honorific}`, `levels.{Decision, WEAKNESS}`, `contract.ids.normalize_name`.
- Produces:
  - `dedup.birth_year(text: str) -> int | None`
  - `dedup.candidate_pairs(records: dict, names: dict[str, str], flags: dict) -> dict[str, list[tuple[str, str]]]` khóa `M1, M2, M3`, cặp và danh sách đã sắp
  - `dedup.blockers(group: list[str], records, names, flags, decisions) -> list[str]`
  - `dedup.merge_groups(pairs, certified: dict[str, float], records, names, flags, decisions) -> tuple[list[dict], list[dict]]` (nhóm gộp, mục chờ xét); mỗi nhóm có `record_ids`, và cho mỗi thành viên `rule`, `confidence`, `reason`
  - `certify.rule_version("merge", ...)`: hash `dedup.py`, `names.py`, `name_fixes.csv`, `record_flags.csv`

- [ ] **Step 1: Viết test.**
  - `birth_year`: `"(sinh ngày 8 tháng 10 năm 1957, quê quán"` → 1957; `"(sinh năm 1952 tại Phú Thọ)"` → 1952; `"Trường thành lập năm 1975"` → `None`.
  - M1: bản ghi có `attrs.g500k_hold.source_entity_id` trỏ tới bản ghi cùng mô tả → có cặp; mô tả khác → không; id trỏ không tồn tại → không.
  - M2: cùng tên chuẩn hóa, cùng `path` đầy đủ, mô tả giống và khác rỗng → có cặp; mô tả rỗng → không.
  - M3: `"Phạm Nhật Vượng (Vinhomes)"` và `"Phạm Nhật Vượng"` có mô tả chứa `Vinhomes`, cùng nhóm lá → có cặp; mô tả không chứa → không.
  - Mô tả của bản ghi cờ `name_description_mismatch` không tạo cặp ở M1–M3.
  - Chặn: khác loại; khác năm sinh; `"Trường THPT Chu Văn An (Thái Nguyên)"` với `"(An Giang)"`; một bên `test_record`; bản ghi có `description` và `attrs.description` khác năm sinh.
  - Bắc cầu: A–B và B–C hợp lệ nhưng A, C khác năm sinh → C không vào nhóm, cặp B–C ở hàng chờ với lý do.
  - Luật chưa chứng nhận → không gộp, mọi cặp vào hàng chờ.
  - Cặp chưa áp dụng ghi vào `review.jsonl` dạng `{"kind": "merge_candidate", "rule", "record_ids", "reason"}`.
  - Node gộp: tên là tên ngắn nhất trong các bản có mô tả (không bản nào có thì trong cả nhóm; bằng nhau lấy `record_id` nhỏ); tên còn lại vào `aliases`; `confirmed` chỉ khi mọi thành viên đã chốt; `type_level` yếu nhất; dòng đại diện `identity` 1.0, dòng khác `rule` với `confidence` của luật; `check_directory` không lỗi.
- [ ] **Step 2:** Chạy test → FAIL.
- [ ] **Step 3:** Cài đặt. Hợp nhóm lần lượt theo cặp đã sắp, từ chối phép hợp làm nhóm vi phạm luật chặn. Gom ứng viên theo khóa (tên, `path`), không so mọi cặp.
- [ ] **Step 4:** Test PASS; build trên data thật chạy xong và `contract.check` thoát 0. Commit `entity: merge rules and blockers`.

### Task 10B: Luật M4

**Files:**
- Modify: `src/entity/dedup.py`, `src/entity/build.py`
- Test: `src/entity/tests/test_dedup.py`

**Interfaces:**
- Consumes: `llm.Adjudicator.same_entity`.
- Produces: `dedup.llm_candidates(records, names, flags, decisions, taken) -> list[tuple[str, str]]`; khóa `M4` trong `pairs`; dòng `id_map` của M4 có `method` = `llm`.

- [ ] **Step 1: Viết test.** Cùng tên so khớp, cùng loại, cùng nhóm cấp 2, mô tả khác nhau → ứng viên; thiếu mô tả, cờ `name_description_mismatch`, khác loại, khác năm sinh, đã thuộc M1–M3 → không. Chỉ cặp LLM trả `same` vào `M4`; `unsure` và cặp chưa hỏi vào `review.jsonl`; `different` thì bỏ. M4 chưa chứng nhận → không gộp. Đã chứng nhận → gộp, `method` = `llm`.
- [ ] **Step 2:** Chạy FAIL, cài đặt, PASS. Commit `entity: llm merge candidates`.

### Task 11: Chứng nhận luật gộp (có người)

**Files:**
- Modify: `src/entity/certify.py`, `src/entity/__main__.py`
- Create: `eval/entity/merge_labels.jsonl`
- Test: `src/entity/tests/test_certify.py`

**Interfaces:**
- Consumes: `dedup.candidate_pairs`, `dedup.blockers`.
- Produces: `sample --merge M1`; phiếu có `record_id_a, record_id_b`, tên, `path`, mô tả hai bên, `same`, `labeler`; `import-labels --pairs`; `score` ghi mục `merge/M1`.

- [ ] **Step 1: Viết test.** Quần thể là cặp ứng viên không bị chặn; `same` chỉ nhận `true`/`false`; cặp `same: true` được chép vào `same_entity_as` của dòng đã có trong `labels.jsonl`; thiếu nhãn thì không chứng nhận.
- [ ] **Step 2:** Chạy FAIL, cài đặt, PASS. Commit `entity: certify merge rules`.
- [ ] **Step 3:** `sample --merge` cho M1, M2, M3; **người gán**; `import-labels --pairs`; `score`; `build --update-ontology`. Commit `entity: merge label results`.

### Task 12: Các tầng còn lại, tài liệu, nghiệm thu

**Files:**
- Create: `docs/ontology/nodes.md`
- Modify: `docs/report/entity.md`, `ontology/node_types.yaml`, `eval/entity/`, `src/entity/certified.yaml`

- [ ] **Step 1:** Lấy các tầng chưa chấm theo số bản ghi giảm dần; mỗi đợt hỏi người dùng còn gán được bao nhiêu nhãn rồi `sample`, gán, `score`. Bảo đảm `labels.jsonl` có ít nhất một nhãn cho mỗi loại node.
- [ ] **Step 2:** `docs/ontology/nodes.md`: mỗi loại có nghĩa, thuộc tính, 3 ví dụ lấy từ output. `docs/report/entity.md`: chỉ số của `out/reports/entity.json`, bảng tầng đã chốt và còn tạm, tỉ lệ `confirmed` theo loại, số đo hai máy, hạn chế.
- [ ] **Step 3: Nghiệm thu.**
  - `python3 -m unittest discover -s contract/tests -t .` và `-s src/entity/tests` PASS.
  - `python3 -m src.entity build --update-ontology`; `contract.check --dir out --data data/branch_B.jsonl`, `--dir ontology`, `--dir eval/entity` đều thoát 0.
  - `wc -l out/id_map.jsonl` = 111335.
  - Build lần hai, `cmp` `nodes.jsonl` và `id_map.jsonl` giống hệt.
  - Script tạm: mọi node `confirmed` thuộc tầng có `passed` đúng version trong `certified.yaml`; mọi dòng `rule` thuộc luật `merge/*` đã đạt.
- [ ] **Step 4:** Commit `entity: node ontology and report`. Báo người dùng để push và mở PR.

### Task 13: UI Streamlit

**Files:**
- Create: `src/entity/explore.py`, `src/entity/ui/__init__.py`, `src/entity/ui/app.py` và các module trang trong `src/entity/ui/`, `src/entity/requirements-ui.txt`, `.streamlit/config.toml`
- Modify: `src/entity/certify.py` (lưu một nhãn)
- Test: `src/entity/tests/test_explore.py`, `src/entity/tests/test_ui.py` (`skipUnless` có streamlit)

**Interfaces:**
- Consumes: `build.analyze`, `build.assemble`, `dedup`, `certify`, `models`, `llm`.
- Produces:
  - `explore.load_raw(lines) -> list[dict]` (JSONL hoặc một JSON/mảng JSON; bản ghi thiếu `id` hay `canonical_name` thì báo số dòng)
  - `explore.search(records, query: str, limit: int = 50) -> list[str]`
  - `explore.select(records, level1: str = "", level2: str = "", query: str = "", size: int = 200, seed: int = 1) -> list[dict]`
  - `explore.stage_rows(result, stage: str) -> list[dict]` (`stage` ∈ `name, cheap, model, llm, merge`)
  - `explore.check_subset(result, records, ontology_dir, record_flags) -> list[str]` (lỗi của `contract.check`)
  - `certify.save_label(row: dict, path) -> None`, `certify.save_pair_label(row: dict, path) -> None`
  - Đường dẫn của app đổi bằng biến môi trường `ENTITY_DATA`, `ENTITY_OUT`, `ENTITY_EVAL`, `ENTITY_ONTOLOGY`, `ENTITY_PATH_GROUPS`, `ENTITY_RECORD_FLAGS`, `ENTITY_CERTIFIED`
  - Chạy: `.venv/bin/streamlit run src/entity/ui/app.py`

- [ ] **Step 1: Viết test.** `explore`: `load_raw` nhận JSONL và mảng JSON, báo số dòng khi thiếu `id`; `select` cùng seed ra cùng tập; `stage_rows` nêu mức trước và sau; `check_subset` trả danh sách rỗng. `AppTest`: mỗi trang mở được khi chưa có `out/` (không `exception`); luồng chính chạy từ chọn dữ liệu đến bảng node `Person`; trang gán nhãn không hiển thị loại máy gán; lưu nhãn ghi đúng schema `entity_label`.
- [ ] **Step 2:** Chạy FAIL, cài đặt theo mục 5.5 của spec bổ sung, PASS.
- [ ] **Step 3:** Khởi động thật, kiểm HTTP 200, đi hết luồng chính trên data thật với model GPU. Commit `entity: streamlit test UI`.

## Ngoài kế hoạch này

- `entity link` (cần `edges.jsonl`), phản hồi từ relation: thiết kế riêng.
- Thiết kế và kế hoạch của `feat/relation`. Việc `feat/relation` cần làm trước: bỏ `Company`, `Event` khỏi `mention_types.yaml` và dùng đúng 10 tên loại.
- LLM chạy cục bộ để xử mức C.
