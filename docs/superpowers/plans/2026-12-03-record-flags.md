# Record Flags Implementation Plan

> **Cập nhật (04/12/2026).** Cột `node_type` của `record_flags.csv` nay chỉ còn rỗng hoặc `Other`; các giá trị `Organization`, `Company`, `Event` trong tài liệu này đã gộp vào `Other` (TASK_SPLIT.md mục 2.2, 2.12). Lý do từng dòng vẫn ở cột `reason`.

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Thêm `contract/record_flags.csv` (cờ lỗi và loại node theo từng bản ghi), được `contract.check` kiểm và `TASK_SPLIT.md` mô tả, không sửa data đầu vào.

**Architecture:** File CSV tĩnh trong `contract/`, sinh một lần từ CSV kiểm tra rồi sửa tay qua PR. `contract.check` báo lỗi khi `id_map.jsonl` thiếu cờ đã khai. `feat/entity` đọc file này khi build.

**Tech Stack:** Python 3, `unittest`, CSV, Markdown.

**Spec:** `docs/superpowers/specs/2026-12-03-record-flags-design.md`

## Global Constraints

- Cột đúng thứ tự: `record_id,flags,node_type,reason`; UTF-8; mỗi `record_id` một dòng, sắp theo `record_id`; nhiều cờ ngăn bằng `|`; mỗi dòng có ít nhất `flags` hoặc `node_type`.
- Cờ: `name_description_mismatch`, `name_noise`, `test_record`, `composite_name`. `node_type`: rỗng, `Event`, `Organization`, `Company`.
- Đợt đầu 480 dòng: mismatch 54 (bỏ `4234563a`, `95495f64`), `name_noise` 320, `test_record` 5, `composite_name` 21, `Organization` 48, `Company` 17, `Event` 15.
- Không sửa `data/`, `ontology/`, `contract/validate.py`, `contract/schemas/`, `fixtures/`.
- Không ép `node_type` trong `contract.check`.
- Nhánh `chore/record-flags`; không push, không mở PR.
- Commit kết thúc bằng `Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>`.

## Review Focus

- `record_flags.csv` bị lưu lại bằng Excel (UTF-8 có BOM): vẫn đọc được.
- File thiếu cột hoặc không tồn tại: `contract.check` báo lỗi, không văng exception.
- Dòng nhiều cờ `a|b` mà `id_map` chỉ có một: báo đúng cờ thiếu.
- Dòng chỉ có `node_type`: không đòi cờ nào.
- `record_id` trong file không có trong `id_map` (chạy trên `fixtures/`), hoặc `id_map` có thêm cờ khác: không lỗi.

---

### Task 1: Đưa báo cáo kiểm tra và thiết kế vào git

**Files:**
- Modify: `docs/report/branch_B_domain_audit.py`, `docs/report/branch_B_domain_audit.md`
- Add: `docs/report/branch_B_domain_audit.csv`, spec, plan

- [ ] **Step 1:** Mặc định `--batch-dir` đổi thành `data`; docstring và lệnh trong báo cáo ghi `--batch-dir <thư mục chứa branch_B/E/G.jsonl>`.
- [ ] **Step 2:** Báo cáo mục 7 ghi: danh sách đã chốt ở `contract/record_flags.csv`, không gắn cờ mô tả cho 2 dòng Trương Mỹ Lan.
- [ ] **Step 3:** Chạy `python3 docs/report/branch_B_domain_audit.py --batch-dir /home/tts/work/All_batch_POC`; `git diff --no-index` giữa CSV mới và bản trước khi chạy phải rỗng. `grep -n /home/` trên `docs/report/` không còn kết quả.
- [ ] **Step 4:** Commit `docs: audit branch_B for cross-domain mixing and design record flags`.

### Task 2: `contract/record_flags.csv`

**Files:**
- Create: `contract/record_flags.csv`
- Test: `contract/tests/test_record_flags.py`

**Interfaces:**
- Produces: file CSV theo Global Constraints.

- [ ] **Step 1: Test trước.** `RecordFlagsFile`:
  - `test_columns`: header == `["record_id", "flags", "node_type", "reason"]`.
  - `test_ids_unique_and_sorted`: id khác rỗng, không trùng, tăng dần.
  - `test_allowed_values`: cờ và `node_type` thuộc tập cho phép; không lặp cờ trong dòng; mỗi dòng có `flags` hoặc `node_type`; `reason` khác rỗng.
  - `test_ids_exist_in_data`: `skipUnless(data/branch_B.jsonl)`; mọi id có trong data.
- [ ] **Step 2:** `python3 -m unittest contract.tests.test_record_flags -v` → FAIL (không có file).
- [ ] **Step 3:** Sinh file bằng script một lần trong scratchpad từ CSV kiểm tra: mismatch = `MOTA_*` trừ 2 id đã nêu; `name_noise` = `TEN_LOI`; `test_record` = `BAN_GHI_TEST`; `composite_name` = `GHEP_CONGTY_NGUOI`; `node_type` theo cờ chính mức `cao` (`CO_QUAN_TO_CHUC`→`Organization`, `DOANH_NGHIEP`→`Company`, `SU_KIEN`/`CHUONG_TRINH`→`Event`). Script in số dòng từng loại, phải khớp Global Constraints.
- [ ] **Step 4:** Test PASS.
- [ ] **Step 5:** Commit `contract: add per-record flags for branch_B`.

### Task 3: `contract.check` kiểm cờ

**Files:**
- Modify: `contract/check.py`
- Test: `contract/tests/test_check.py`

**Interfaces:**
- Produces: `check_directory(directory, ontology_dir=None, data=None, record_flags=None) -> Result`; CLI `--record-flags`; mặc định `contract/record_flags.csv`.
- Chỉ đọc khi thư mục có `id_map.jsonl`. Lỗi dạng `id_map.jsonl:<dòng>: thiếu cờ <cờ> đã khai trong record_flags.csv`; file hỏng: `record_flags.csv: ...`.

- [ ] **Step 1: Test trước.** `RecordFlagLinks(Workspace)`, helper `flags_file(text, encoding="utf-8")`:
  - `test_missing_declared_flag`: `fx-0001,name_noise,,x` → lỗi chứa `id_map.jsonl:`, `name_noise`.
  - `test_only_the_absent_flag_is_named`: `fx-0002,name_description_mismatch|test_record,,x` → đúng một lỗi, chứa `test_record`, không chứa `name_description_mismatch`.
  - `test_present_flag_unknown_id_and_type_only_rows_pass`: dòng `fx-0002,name_description_mismatch,,x`, `khong-co,name_noise,,x`, `fx-0001,,Event,x` → `errors == []`.
  - `test_file_saved_with_bom`: như test đầu, `encoding="utf-8-sig"` → vẫn báo thiếu `name_noise`.
  - `test_broken_flags_file_is_reported`: header `id,flags` → lỗi `record_flags.csv`; đường dẫn không tồn tại → lỗi `record_flags.csv`.
  - `test_cli_option`: `--record-flags` với file thiếu cờ → exit 1.
- [ ] **Step 2:** Chạy `python3 -m unittest contract.tests.test_check -v` → các test mới FAIL.
- [ ] **Step 3:** Cài đặt; đọc CSV bằng `utf-8-sig`; cập nhật docstring đầu file.
- [ ] **Step 4:** `python3 -m unittest discover -s contract/tests -t .` → PASS toàn bộ.
- [ ] **Step 5:** Commit `contract: check that id_map carries declared record flags`.

### Task 4: `TASK_SPLIT.md`

**Files:**
- Modify: `TASK_SPLIT.md`

- [ ] **Step 1:** Cây repo và bảng "Phải có trên `main`": thêm `contract/record_flags.csv`.
- [ ] **Step 2:** Bảng pipeline bước 1 và dòng giá trị mặc định: `--record-flags contract/record_flags.csv`.
- [ ] **Step 3:** Mục 2.11: `[--record-flags <file>]` và việc kiểm cờ. Thêm mục 2.12: định dạng, bảng cờ, ai đọc, `node_type` thắng `path_groups.csv`, giới hạn ở bước 2 khi `path_groups.csv` được điền.
- [ ] **Step 4:** Mục 3.1: input, output `id_map`/`node_types.yaml`. Mục 3.2: bỏ qua mô tả lệch; `composite_name`.
- [ ] **Step 5:** `git diff TASK_SPLIT.md` chỉ có các thay đổi trên. Commit `docs: describe record flags in TASK_SPLIT`.

### Task 5: Kiểm toàn bộ

- [ ] **Step 1:** Unit test toàn bộ; `contract.check --dir` cho `fixtures`, `fixtures/update --ontology fixtures`, `ontology`, `queries` → exit 0.
- [ ] **Step 2:** `cmp data/branch_B.jsonl /home/tts/work/All_batch_POC/branch_B.jsonl`; `git diff --stat main..HEAD` không chạm file bị cấm.
- [ ] **Step 3:** Trong worktree tạm ở scratchpad: merge thử với `origin/feat/graph-query`, chạy test của `contract` và `src/graph`; xóa worktree.
