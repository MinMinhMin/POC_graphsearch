# Tách node người từ văn bản — kế hoạch thực hiện

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** `build --model nlphust|gliner` tạo một node cho mỗi người tách được từ `canonical_name` và mô tả, node `Other` cho bản ghi mà tên không có người, và UI so hai bộ output.

**Architecture:** Model đọc từng đoạn (tên, từng câu mô tả) trong tiến trình riêng và lưu đoạn tên người; `build` biến đoạn thành node; `contract/` cho phép nhiều node một bản ghi.

**Tech Stack:** Python 3.12, `unittest`; torch, transformers, gliner; streamlit.

**Spec:** [tách node người từ văn bản](../specs/2026-12-04-person-entity-design.md)

## Global Constraints

- Hai model: `nlphust` (`NlpHUST/ner-vietnamese-electra-base` @ `0292941f879af923edf4acf5b082b41f7492b352`), `gliner` (`urchade/gliner_multi-v2.1` @ `443d26d654e0324125a96bebd8e796c14ff2efe6`, nhãn `tên người`, `địa điểm`, `tổ chức`, nhận `tên người` ≥ 0,55). Không mDeBERTa, không cách kết hợp.
- Mỗi model một tiến trình; lô mặc định 32 và 8; ngưỡng VRAM trống 2000 và 4000 MB.
- Đoạn đưa model: `canonical_name`; từng câu của `description`, `attrs.description` (tối đa 400 ký tự); chỉ chuẩn chữ; bỏ mô tả của bản ghi `name_description_mismatch`.
- `node_id` người: `<record_id>~p<n>`, đánh số theo thứ tự trường (`canonical_name` trước) rồi vị trí. `role`: `subject` | `mentioned`.
- Mọi bản ghi có ít nhất một dòng `id_map`; giữ `flags`.
- Cùng data và cùng kết quả model ra output giống từng byte.
- Nhãn do người ghi. Không sửa `data/`; không commit `data/`, `out/`. Không push.
- Commit kết thúc bằng `Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>`.

## Review Focus

- Mô tả dài nhiều câu: mọi câu được đọc, vị trí tô đậm khớp đúng câu.
- Đoạn model trả về chỉ gồm dấu câu hoặc một ký tự: không thành node.
- Bản ghi `canonical_name` có hai người: không có `subject`; cạnh trỏ `record_id` bị báo rõ.
- Đổi data sau khi `extract`: kết quả cũ không dùng.
- Người gán gõ tên kèm chức danh hay khác hoa thường: vẫn khớp.

---

### Task 1: Hợp đồng nhiều node một bản ghi

**Files:** `contract/ids.py`, `contract/check.py`, `contract/validate.py`, `contract/schemas/id_map.schema.json`, `contract/tests/test_ids.py`, `test_check.py`, `test_validate.py`, `TASK_SPLIT.md`.

**Interfaces:** `ids.person_node_id(record_id, n) -> str`; `ids.record_map(id_rows) -> dict[record_id, node_id | None]` (subject; hoặc dòng duy nhất; `None` khi mơ hồ); `ids.resolve_endpoint` ném `ValueError` khi bản ghi mơ hồ; endpoint ghi thẳng `node_id` giữ nguyên.

- [ ] Test trước (mục 3 của spec), cài, `python3 -m unittest discover -s contract/tests -t .` PASS, `contract.check --dir fixtures` 0 lỗi. Commit `contract: several person nodes per record`.

### Task 2: Tách người và build

**Files:** `src/entity/text.py`, `models.py`, `extract.py`, `build.py`, `__main__.py`, tests `test_text.py`, `test_models.py`, `test_extract.py`, `test_build.py`, `support.py`.

**Interfaces:**
- `text.sentences(value) -> list[str]`; `text.segments(record, flags) -> list[tuple[field, str]]`.
- `models.MODELS` còn `nlphust`, `gliner`; `models.person_spans(name, raw) -> list[(start, end, score)]`; `raw = {"spans": [[s, e, score]]}` cho một đoạn.
- `extract` ghi mỗi bản ghi `{"record_id", "input", "segments": [raw, …]}`; `load_results(...) -> dict[record_id, list[raw]] | None`.
- `build.persons(record, flags, name, raws) -> list[Person]` (`name`, `field`, `mentions`, `score`); `build.assemble(records, flags, results, model) -> (nodes, id_map, summary)`; `build.model_directory(out, model) -> Path`.
- Lệnh `build --model {nlphust,gliner} [--no-publish] [--update-ontology]`.

- [ ] Test trước: hai người trong tên ra hai node không `subject`; một người trong tên ra `subject`; tên không người giữ `Other` cộng người trong mô tả; tên lặp trong bản ghi một node; đoạn rác bị bỏ; `contract.check` 0 lỗi; build lại giống byte; thiếu kết quả thì tự `extract`.
- [ ] Cài, PASS, commit `entity: one node per person found in name and description`.

### Task 3: So hai model và nhãn tên

**Files:** `src/entity/compare.py` (mới), `gold.py`, tests `test_compare.py`, `test_gold.py`.

**Interfaces:**
- `compare.match_key(name) -> str`; `compare.record_difference(nodes_a, nodes_b) -> "same" | "wording" | "different" | "none"`; `compare.differences(nodes_a, nodes_b) -> dict[record_id, kind]`.
- `gold.sample(record_ids, differing, random_size=300, disagreement_size=100, seed=1)`; `gold.save_answer(eval_dir, record_id, persons: list[str] | None, labeler)` ghi `person_names.jsonl`, `labels.jsonl` (`Person` nếu có tên, `Other` nếu rỗng), `None` vào `unsure.jsonl`; `gold.score(manifest, answers, outputs: dict[model, dict[record_id, list[str]]])`; `gold.sentences(row)`.
- Lệnh `sample-labels` (cần output cả hai model trong `out/models/`), `score`.

- [ ] Test trước, cài, PASS, commit `entity: compare two models and score by person names`.

### Task 4: UI

**Files:** `src/entity/explore.py`, `src/entity/ui/*`, tests `test_explore.py`, `test_ui.py`.

- [ ] Test trước (AppTest, model giả) theo mục 6 của spec; cài, PASS, commit `entity: person extraction UI`.

### Task 5: Chạy thật và tài liệu

- [ ] `extract --model all`; `build --model gliner --no-publish`; `build --model nlphust --update-ontology`; `contract.check --dir out --data data/branch_B.jsonl` và `--dir ontology` 0 lỗi; build lại giống byte; rút lại bộ nhãn; đi UI bằng trình duyệt headless; viết lại README, `nodes.md`, `entity.md`. Commit `entity: person entity docs and report`.
