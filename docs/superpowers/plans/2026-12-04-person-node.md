# Trích node người — kế hoạch thực hiện

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** `python3 -m src.entity build` ra `nodes.jsonl`, `id_map.jsonl` cho 111.335 bản ghi, mỗi node `Person` hoặc `Other`, quyết định chỉ bằng model local; có UI và công cụ gán nhãn để đo từng model.

**Architecture:** Mỗi model chạy trong một tiến trình riêng (`extract --model`), ghi kết quả thô; `build` đọc kết quả thô và áp cách quyết định, nên đổi cách quyết định không phải chạy lại model. Chưa có luật phân loại, chưa có LLM.

**Tech Stack:** Python 3.12, `unittest`, PyYAML, jsonschema; model: torch, transformers, gliner; UI: streamlit.

**Spec:** [thiết kế trích node người](../specs/2026-12-04-person-node-design.md)

## Global Constraints

- Hai loại node, đúng tên: `Person`, `Other`.
- `out/id_map.jsonl` đúng 111.335 dòng; mỗi bản ghi một node; giữ `flags` của `record_flags.csv`.
- Giữ giao diện `python3 -m src.entity build --data --path-groups --record-flags --ontology --out` (`--path-groups` nhận nhưng chưa dùng).
- Giai đoạn A: đầu vào model chỉ gồm tên đã làm sạch (Unicode NFC, giải mã HTML, gộp khoảng trắng) và câu đầu mô tả, tối đa 400 ký tự; bỏ mô tả của bản ghi cờ `name_description_mismatch`. Không dùng path, không luật, không LLM.
- Model và revision: `NlpHUST/ner-vietnamese-electra-base` @ `0292941f879af923edf4acf5b082b41f7492b352`; `urchade/gliner_multi-v2.1` @ `443d26d654e0324125a96bebd8e796c14ff2efe6` (tokenizer `microsoft/mdeberta-v3-base` @ `a0484667b22365f84929a935b5e50a51f71f159d`); `MoritzLaurer/mDeBERTa-v3-base-xnli-multilingual-nli-2mil7` @ `b5113eb38ab63efdd7f280f8c144ea8b13f978ce`.
- Chỉ `safetensors`, không `trust_remote_code`. Mỗi model một tiến trình.
- Model tên riêng nói "người" khi có đoạn người bắt đầu trong 12 ký tự đầu, trong phần tên, phủ ≥ 30% tên. mDeBERTa: câu giả thuyết "Đây là một người cụ thể.", ngưỡng 0,5.
- Cách quyết định mặc định của `build`: `nlphust`. Mọi node `tentative`.
- Nhãn do người ghi; agent không điền. Không sửa `data/`; không commit `data/`, `out/`.
- `import torch`, `transformers`, `gliner` chỉ xảy ra trong `models.py` khi thật sự chạy model.
- Commit kết thúc bằng `Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>`. Không push.

## Review Focus

- GPU đang bị tiến trình khác chiếm hoặc hết bộ nhớ giữa chừng: báo thiếu bao nhiêu và cách xử lý, không traceback; phần đã tính còn trong cache.
- `extract` bị ngắt giữa chừng: `build` không dùng kết quả dở, báo thiếu bản ghi.
- Data đổi sau khi `extract`: kết quả cũ của bản ghi đã đổi không được dùng.
- Bản ghi tên rỗng hoặc không có mô tả: vẫn có node, tên khác rỗng.
- Người gán chọn "Không chắc": không tính là đúng hay sai, không vào `labels.jsonl`.

---

### Task 1: Hợp đồng `Person` / `Other`

**Files:** Modify `contract/validate.py`, `contract/check.py`, `contract/tests/test_validate.py`, `contract/tests/test_check.py`, `contract/tests/test_record_flags.py`, `contract/record_flags.csv`, `contract/path_groups.csv`, `ontology/node_types.yaml`, `TASK_SPLIT.md`.

**Interfaces:** Produces `validate.type_allowed(node_type: str, allowed: list[str]) -> bool` — `Other` là chưa phân loại: đúng khi `allowed` có ít nhất một loại khác `Person`; loại khác thì đúng khi nằm trong `allowed`.

- [ ] Test trước: `type_allowed("Other", ["Company"])` đúng; `type_allowed("Other", ["Person"])` sai; `validate_edge` nhận cạnh `works_for` có đích là bản ghi `Other`, bác cạnh có nguồn `Other`; `check` làm như vậy với `graph.json`. `record_flags.csv`: `node_type` chỉ gồm rỗng hoặc `Other`.
- [ ] Cài; đổi 80 dòng `node_type` trong `record_flags.csv`; `path_groups.csv` thành `Person`/`Other`; `node_types.yaml` còn hai loại; sửa `TASK_SPLIT.md` mục 1, 2.2, 2.12, 3.1.
- [ ] `python3 -m unittest discover -s contract/tests -t .` PASS. Commit `contract: record node types are Person or Other`.

### Task 2: Model local và lệnh `extract`

**Files:** Create `src/entity/text.py`, `src/entity/extract.py`, `src/entity/tests/test_text.py`, `src/entity/tests/test_extract.py`; rewrite `src/entity/models.py`, `src/entity/__main__.py`, `src/entity/tests/support.py`, `src/entity/tests/test_models.py`.

**Interfaces:**
- `text.clean(s) -> str`; `text.node_name(record) -> str` (không bao giờ rỗng); `text.description(record) -> str`; `text.first_sentence(s) -> str`; `text.model_input(record, flags: set) -> tuple[str, str]` (tên, văn bản "tên. câu đầu").
- `models.MODELS: dict[str, Spec]` khóa `nlphust`, `gliner`, `nli`; `Spec(key, title, repo, revision, kind, batch_size, vram_mb, license)`.
- `models.cache_key(name) -> str`; `models.is_person(name, node_name, raw) -> bool`; `models.segments(raw, text) -> list[str]`; `models.problem(name) -> str`; `models.fetch(name)`; `models.load(name, device, batch_size) -> Backend` với `Backend(texts) -> list[raw]`, `Backend.device`, `Backend.peak_mb()`. `raw` là `{"spans": [[đầu, cuối, điểm]]}` hoặc `{"score": s}`. Lỗi ném `models.ModelError`.
- `extract.run_one(name, records, flags, out_dir, cache_dir, device="auto", batch_size=None, progress=None) -> dict stats`; ghi `<out>/entity/person/<name>.jsonl` (`record_id`, `input` là mã băm của văn bản đưa model, `raw`) rồi `<name>.stats.json` sau cùng.
- `extract.load_results(out_dir, name, records, flags) -> dict[record_id, raw] | None`: `None` khi chưa có, thiếu bản ghi, văn bản đã đổi hoặc khác `cache_key`.
- `extract.spawn(argv: list[str], on_line=None) -> int`: chạy `python -m src.entity …` trong tiến trình mới. `extract.gpu_used_mb() -> int | None`.
- Lệnh: `extract --model {nlphust,gliner,nli,all} [--data --record-flags --out --cache-dir --device --batch-size]`; `all` gọi `spawn` lần lượt và in VRAM sau mỗi lượt. `fetch-models [--model]`.

- [ ] Test trước (backend giả thay `models.load`): tiêu chí người ở biên 12 ký tự và 30%; mô tả lệch tên không vào văn bản; tên rỗng vẫn có tên; chạy lần hai không gọi backend; kết quả thiếu dòng hoặc data đổi thì `load_results` trả `None`; backend ném `ModelError` thì lệnh thoát 1, không traceback; VRAM trống ít hơn `vram_mb` thì báo số MB.
- [ ] Cài, PASS, commit `entity: local person models, one process each`.

### Task 3: `build` ra `Person` / `Other`

**Files:** Rewrite `src/entity/build.py`, `src/entity/tests/test_build.py`.

**Interfaces:**
- `build.DECISIONS = ("nlphust", "gliner", "nli", "majority", "any", "all")`; `build.models_for(decision) -> tuple[str]`; `build.decide(decision, votes: dict[str, bool]) -> bool`.
- `build.votes(records, flags, results: dict[name, dict[id, raw]]) -> dict[id, dict[name, bool]]`; `build.assemble(records, flags, votes, decision) -> (nodes, id_map, disagreements, summary)`.
- Node: `aliases` lấy `canonical_name` gốc khác `name`, `aliases`, `attrs.aka`; `attributes = {"type_status": "tentative", "decided_by": decision, "votes": {...}}`.
- Lệnh `build [--decision nlphust] [--update-ontology]`: thiếu kết quả của model nào thì chạy model đó bằng `extract.spawn`. Ghi `out/nodes.jsonl`, `out/id_map.jsonl`, `out/entity/disagreements.jsonl`, `out/entity/summary.json`.

- [ ] Test trước: `contract.check` 0 lỗi; build lại giống từng byte; `majority`/`any`/`all` đúng; thiếu kết quả thì chạy extract; `--update-ontology` ghi `record_count`.
- [ ] Cài, PASS, commit `entity: build Person and Other nodes from local models`.

### Task 4: Bộ nhãn và chấm

**Files:** Create `src/entity/gold.py`, `src/entity/tests/test_gold.py`.

**Interfaces:**
- `gold.sample(votes, random_size=300, disagreement_size=100, seed=1) -> manifest`; `gold.write_manifest(eval_dir, manifest)` (đã có thì từ chối); `gold.read_manifest(eval_dir) -> dict | None`.
- `gold.save_label(eval_dir, record_id, answer: "Person"|"Other"|None, labeler)`: `labels.jsonl` theo schema `entity_label`; `None` ghi vào `unsure.jsonl`.
- `gold.answers(eval_dir) -> dict[record_id, str | None]`; `gold.score(manifest, answers, votes) -> list[dict]` (mỗi cách quyết định: `labeled`, `tp`, `fp`, `fn`, `tn`, `precision`, `recall`, `precision_low`, `recall_low`, `hard_correct`, `hard_total`); `gold.sentences(row) -> list[str]`.
- Lệnh `sample-labels [--random --disagreement --seed --eval]`, `score [--eval --out]` (ghi `out/reports/entity.json`).

- [ ] Test trước: cùng seed cùng mẫu, hai phần không giao; "Không chắc" không tính; số TP, FP, FN trên mẫu ngẫu nhiên; thiếu nhãn thì nói còn thiếu; báo cáo đúng schema.
- [ ] Cài, PASS, commit `entity: person gold set and scoring`.

### Task 5: UI ba trang, bỏ mã 10 loại

**Files:** Rewrite `src/entity/explore.py`, `src/entity/ui/*.py`, `src/entity/tests/test_explore.py`, `src/entity/tests/test_ui.py`; delete `src/entity/{signals,names,levels,dedup,certify,llm}.py`, `src/entity/name_fixes.csv`, `src/entity/tests/test_{names,signals,levels,dedup,certify,llm}.py`, old UI pages.

**Interfaces:**
- `explore.Paths` (`data, out, eval, ontology, path_groups, record_flags`; đổi bằng `ENTITY_<TÊN>`); `explore.load_raw`, `select`, `search`, `groups` giữ nguyên.
- `explore.run_subset(records, names, paths, device="auto", on_line=None) -> (results, stats, problems)` chạy từng model qua `extract.spawn`, ghi vào `out/entity/ui/`, dùng chung cache.
- `explore.rows(records, flags, results, decision) -> list[dict]` (tên, mô tả, kết luận, từng model, đoạn nhận ra, bất đồng).
- Trang: `Tìm người`, `So sánh model`, `Gán nhãn` (mục 6 của spec). Không trang nào hiện mã nội bộ.

- [ ] Test trước (AppTest, `extract.spawn` chạy trong tiến trình với backend giả): ba trang mở được khi chưa có `out/`; luồng chính ra số Người và Khác; lọc bất đồng; model chưa tải thì có lời nhắn; trang gán nhãn không hiện câu trả lời của model; ba nút ghi đúng file.
- [ ] Cài, xóa mã cũ, PASS toàn bộ, commit `entity: person test UI, drop ten-type pipeline`.

### Task 6: Chạy thật và tài liệu

- [ ] Chép `out/nodes.jsonl`, `out/id_map.jsonl` cũ vào `out/entity/legacy-10-types/`.
- [ ] `extract --model all` trên toàn data; ghi thời gian, VRAM đỉnh, VRAM sau mỗi lượt, RAM đỉnh.
- [ ] `build --update-ontology`; `contract.check --dir out --data data/branch_B.jsonl`, `--dir ontology` 0 lỗi; `wc -l out/id_map.jsonl` = 111335; build lần hai `cmp` giống hệt.
- [ ] `sample-labels` (400 bản ghi). Không điền nhãn.
- [ ] Khởi động UI, đi hết luồng trong trình duyệt headless trên data thật.
- [ ] Viết lại `src/entity/README.md`, `docs/ontology/nodes.md`, `docs/report/entity.md`; ghi "đã thay thế" ở thiết kế, kế hoạch 03/12 và phần loại node của tài liệu record flags. Commit `entity: person pipeline docs and report`.

## Ngoài kế hoạch này

Giai đoạn B (luật, thuộc tính, `birth_year`), C (LLM), gộp trùng và chứng nhận: làm sau khi có nhãn.
