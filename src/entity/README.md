# entity: tách node người

Đọc `canonical_name` và mô tả của từng bản ghi trong `data/branch_B.jsonl`, tách ra **từng người được nhắc**. Mỗi người là một node `Person` mang đúng cụm tên của họ. Thiết kế: [tách node người từ văn bản](../../docs/superpowers/specs/2026-12-04-person-entity-design.md).

Node được tạo bằng model local, **mặc định NlpHUST**; LLM chỉ dùng để kiểm (`verify`). Chưa có luật phân loại, **chưa gộp người trùng** (bước sau). Mọi node là `tentative`.

Mọi lệnh chạy từ gốc repo.

## Node được tạo thế nào

| Bản ghi | Node |
|---|---|
| "Bà Trần Thị Mai 75 tuổi cầu lông Hồ Gươm" | một `Person` "Trần Thị Mai" (NlpHUST) hoặc "Bà Trần Thị Mai" (GLiNER) |
| "Đám cưới Trấn Thành và Hari Won" | hai `Person` |
| Tên không có người, ví dụ một trường học | một `Other` của bản ghi, cộng các `Person` được nhắc trong mô tả |

- `node_id`: node của bản ghi là `record_id`; node người là `<record_id>~p<số>`.
- `id_map.jsonl` có ít nhất một dòng mỗi bản ghi; `role` là `subject` hoặc `mentioned` (TASK_SPLIT.md mục 2.4).
- Đoạn model trả về mà chỉ gồm đại từ, danh xưng hoặc chức danh trơn ("Ông", "cô", "Hoa hậu") không thành node.
- Cùng một chuỗi tên lặp lại trong một bản ghi tính một node. Tên thật, hiệu của cùng một người vẫn là các node riêng cho tới khi có bước gộp.

## Cài đặt

```bash
python3 -m venv .venv
.venv/bin/pip install -r src/entity/requirements-model.txt -r src/entity/requirements-ui.txt
.venv/bin/python -m src.entity fetch-models        # hai model đã ghim revision, chỉ safetensors; một lần
```

Đã đo trên RTX 4050 Laptop 6 GB với `torch 2.15.0+cu132`. Máy CPU thêm `--extra-index-url https://download.pytorch.org/whl/cpu` khi cài và chạy với `--device cpu`.

## Hai model

| Tên trong lệnh | Model | Lấy gì | Giấy phép |
|---|---|---|---|
| `nlphust` | `NlpHUST/ner-vietnamese-electra-base` | đoạn `PERSON` | trang model không ghi |
| `gliner` | `urchade/gliner_multi-v2.1` | đoạn nhãn `tên người` (cạnh `địa điểm`, `tổ chức`), điểm ≥ 0,55 | Apache-2.0 |

**Luồng mặc định dùng NlpHUST** (tách node người, trước bước gộp). `gliner` và `combined` (kết hợp cả hai) giữ lại để so; lý do chọn ở [entity-llm-verify.md](../../docs/report/entity-llm-verify.md).

## Bản kết hợp

Lấy người của cả hai model, gộp **trong cùng một bản ghi** (không gộp giữa các bản ghi):

| Trường hợp | Kết quả |
|---|---|
| Cùng chuỗi tên, hoặc chỉ hơn kém chức danh ("NSND Mỹ Uyên", "Mỹ Uyên") | một node; tên là bản không chức danh |
| Hai đoạn chồng nhau một đối một | một node; tên theo NlpHUST (một chữ thì nhường tên dài hơn) |
| Đoạn dài chứa trọn hai tên ("Khang Vy & Hồng Thanh") | giữ hai tên |
| Chỉ một model thấy | vẫn là node |

Cách viết còn lại nằm trong `aliases`; `attributes.found_by` ghi model nào thấy. `--drop-gliner-roles` (mặc định tắt) bỏ cụm vai trò chung mà chỉ GLiNER thấy ("Phụ nữ", "Học sinh").

## Chạy

Luồng mặc định (NlpHUST):

```bash
.venv/bin/python -m src.entity extract                    # model đọc data, ghi kết quả thô
.venv/bin/python -m src.entity build --update-ontology    # ghi out/nodes.jsonl, id_map.jsonl
.venv/bin/python -m contract.check --dir out --data data/branch_B.jsonl
```

Các bản để so, không đụng `out/`:

```bash
.venv/bin/python -m src.entity extract --model all                 # hai model lần lượt, mỗi model một tiến trình
.venv/bin/python -m src.entity build --model gliner --no-publish
.venv/bin/python -m src.entity build --model combined --no-publish
```

- Mỗi model chạy trong tiến trình riêng; thoát là trả hết VRAM. Dừng giữa chừng thì tiến trình model cũng dừng; phần đã tính còn trong cache.
- Thiếu VRAM thì lệnh nói thiếu bao nhiêu; hết VRAM thì giảm `--batch-size`.
- `build` tự chạy `extract` nếu chưa có kết quả cho data hiện tại. Cùng data và cùng kết quả model thì output giống hệt từng byte.

## Đo xem model nào tách đúng

```bash
.venv/bin/python -m src.entity sample-labels      # 300 bản ghi ngẫu nhiên + 100 bản ghi hai model khác nhau
# gán ở trang "Gán nhãn": gõ mỗi tên người một dòng, "Không có người", hoặc "Không chắc"
.venv/bin/python -m src.entity score              # mỗi model: bao nhiêu tên đúng, tìm được bao nhiêu người
```

Tên được so sau khi bỏ chức danh, danh xưng ("Bà", "Cụ"), phần trong ngoặc và chữ hoa. Số đo tính trên phần ngẫu nhiên. Nhãn chỉ do người ghi (`eval/entity/person_names.jsonl`, `labels.jsonl`).

## Kiểm bằng LLM (codex qua 9router)

```bash
.venv/bin/python -m src.entity verify --second cx/gpt-6.1-terra
```

- Đọc bộ bản ghi mẫu (`eval/entity/person_gold.json`). LLM nhận đủ tên, mô tả, tên khác, `path`, `dang`; **không** nhận id và **không thấy** model tách ra gì.
- Chấm bốn bản: `nlphust`, `gliner`, `combined`, `combined_filtered` (cần đã `build` ba bản đầu). `--second` cho một model LLM thứ hai chấm cùng bộ để xem hai LLM đồng ý tới đâu.
- Cần `CLOUD_BASE_URL`, `CLOUD_API_KEY` trong `.env`. Mô hình mặc định `cx/gpt-6.2-sol`, reasoning `medium`. Câu đã hỏi nằm trong cache.
- Kết quả ở `out/entity/verify/`. Đây là **đáp án của LLM, không phải nhãn người**: không ghi vào `eval/entity/labels.jsonl`.

## UI

```bash
.venv/bin/streamlit run src/entity/ui/app.py      # http://127.0.0.1:8501
```

| Trang | Dùng để |
|---|---|
| Tìm người | chọn bản ghi, chọn một model hoặc bản kết hợp, xem từng người tách được, tô đậm trong văn bản, tải CSV |
| So sánh hai model | chạy cả hai trên toàn data, xem bản ghi khác nhau, độ đúng theo nhãn, xem trước rồi ghi `out/` (một model hoặc bản kết hợp) |
| Gán nhãn | liệt kê tên người của từng bản ghi |

UI chỉ nghe ở `127.0.0.1`. Sửa code xong phải khởi động lại UI.

## File sinh ra

| File | Nội dung |
|---|---|
| `out/nodes.jsonl`, `out/id_map.jsonl` | hợp đồng với các nhánh khác, theo bản được ghi ra |
| `out/models/<model>/` | nodes, id_map, summary của `nlphust`, `gliner`, `combined` để so |
| `out/entity/person/<model>.*` | kết quả thô, số liệu chạy, cache |

Node người có `attributes.mentions` (trường, câu, vị trí, điểm) và `attributes.record` (metadata của bản ghi).

## Test

```bash
python3 -m unittest discover -s contract/tests -t .
python3 -m unittest discover -s src/entity/tests -t .        # test UI bỏ qua nếu không có streamlit
.venv/bin/python -m unittest discover -s src/entity/tests -t .
```

Bản phân loại cả bản ghi nằm ở commit `b212aca`; bản 10 loại, luật và LLM ở commit `85009d9`.
