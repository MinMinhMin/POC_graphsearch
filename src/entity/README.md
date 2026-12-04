# entity: trích node người

Mỗi bản ghi của `data/branch_B.jsonl` thành một node: `Person` (nói về đúng một người cụ thể, có tên) hoặc `Other` (mọi thứ còn lại, phân loại sau). Thiết kế: [trích node người](../../docs/superpowers/specs/2026-12-04-person-node-design.md).

Hiện là **giai đoạn chỉ model local**: chưa có luật phân loại, chưa có LLM. Mọi node là `tentative`.

Mọi lệnh chạy từ gốc repo.

## Cài đặt

```bash
python3 -m venv .venv
.venv/bin/pip install -r src/entity/requirements-model.txt -r src/entity/requirements-ui.txt
.venv/bin/python -m src.entity fetch-models        # ba model đã ghim revision, chỉ safetensors; một lần
```

Đã đo trên RTX 4050 Laptop 6 GB với `torch 2.15.0+cu132`. Máy CPU thêm `--extra-index-url https://download.pytorch.org/whl/cpu` khi cài và chạy với `--device cpu`.

## Ba model

| Tên trong lệnh | Model | Cách đọc | Giấy phép |
|---|---|---|---|
| `nlphust` | `NlpHUST/ner-vietnamese-electra-base` | nhận tên riêng tiếng Việt | trang model không ghi |
| `gliner` | `urchade/gliner_multi-v2.1` | tìm đoạn theo nhãn "person" | Apache-2.0 |
| `nli` | `MoritzLaurer/mDeBERTa-v3-base-xnli-multilingual-nli-2mil7` | xét câu "Đây là một người cụ thể." | MIT |

Model chỉ đọc **tên và câu đầu mô tả**. Hai model tên riêng được tính là "người" khi có đoạn người bắt đầu ở đầu tên (trong 12 ký tự đầu) và phủ ít nhất 30% tên.

## Chạy

```bash
.venv/bin/python -m src.entity extract --model all     # ba model lần lượt, mỗi model một tiến trình
.venv/bin/python -m src.entity build                   # nodes.jsonl, id_map.jsonl (mặc định theo nlphust)
.venv/bin/python -m contract.check --dir out --data data/branch_B.jsonl
```

- Mỗi model chạy trong tiến trình riêng; thoát là trả hết VRAM và RAM. Lệnh in VRAM sau mỗi lượt.
- Model không bao giờ được nạp khi VRAM trống ít hơn mức cần; lệnh nói thiếu bao nhiêu. Hết VRAM thì giảm `--batch-size`.
- Kết quả thô ở `out/entity/person/`. Chạy lại không tính lại; bị ngắt giữa chừng thì phần đã tính vẫn còn.
- `build --decision` chọn ai quyết định: `nlphust`, `gliner`, `nli`, `majority` (2 trong 3), `any`, `all`. Đổi cách quyết định không phải chạy lại model. Thiếu kết quả thì `build` tự chạy `extract`.
- Cùng data và cùng kết quả model thì `nodes.jsonl`, `id_map.jsonl` giống hệt từng byte.

## Đo xem model nào đúng

```bash
.venv/bin/python -m src.entity sample-labels      # 300 bản ghi ngẫu nhiên + 100 bản ghi các model bất đồng
# gán ở trang "Gán nhãn" của UI
.venv/bin/python -m src.entity score              # độ đúng của từng cách, ghi out/reports/entity.json
```

Số đo tính trên phần ngẫu nhiên; phần bất đồng để xem lỗi. "Không chắc" không tính. Bộ đã rút thì không rút lại. Nhãn chỉ do người ghi: `eval/entity/labels.jsonl`.

## UI

```bash
.venv/bin/streamlit run src/entity/ui/app.py      # http://127.0.0.1:8501
```

| Trang | Dùng để |
|---|---|
| Tìm người | chọn bản ghi (data, file tải lên, JSON dán) → chạy model → xem ai là người, model nhận ra đoạn nào → tải danh sách |
| So sánh model | chạy trên toàn data, so thời gian, VRAM, RAM, số người, độ đúng theo nhãn; xem ví dụ node sẽ ghi (và file đang có trong `out/`), rồi ghi `nodes.jsonl` |
| Gán nhãn | đọc từng bản ghi và bấm Người, Không phải người, hoặc Không chắc |

UI chỉ nghe ở `127.0.0.1`. Sửa code xong phải khởi động lại UI.

## File sinh ra

| File | Nội dung |
|---|---|
| `out/nodes.jsonl`, `out/id_map.jsonl` | hợp đồng với các nhánh khác; `attributes` có `type_status`, `decided_by`, `votes` |
| `out/entity/person/<model>.jsonl`, `.stats.json`, `.cache.jsonl` | kết quả thô, số liệu chạy, cache |
| `out/entity/disagreements.jsonl` | bản ghi các model nói khác nhau |
| `out/entity/summary.json` | số `Person`, `Other` của lần build gần nhất |

## Test

```bash
python3 -m unittest discover -s contract/tests -t .
python3 -m unittest discover -s src/entity/tests -t .        # test UI bỏ qua nếu không có streamlit
.venv/bin/python -m unittest discover -s src/entity/tests -t .
```

Phân loại 10 loại, luật, LLM và gộp trùng của bản trước nằm ở commit `85009d9`.
