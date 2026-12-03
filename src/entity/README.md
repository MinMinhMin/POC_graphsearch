# entity: trích node từ data raw

Mỗi bản ghi của `data/branch_B.jsonl` thành đúng một node có loại. Thiết kế:
[thiết kế gốc](../../docs/superpowers/specs/2026-12-03-node-identification-design.md) và
[bổ sung UI, LLM](../../docs/superpowers/specs/2026-12-03-node-identification-ui-llm-design.md).

Mọi lệnh chạy từ gốc repo.

## Cài đặt

Chỉ chạy luật (không model, không UI), Python 3.12 là đủ:

```bash
pip install -r src/entity/requirements.txt
python3 -m src.entity build --no-model --llm off
```

Đủ model và UI:

```bash
python3 -m venv .venv
.venv/bin/pip install -r src/entity/requirements-model.txt -r src/entity/requirements-ui.txt
.venv/bin/python -m src.entity fetch-models      # tải GLiNER đã ghim revision, một lần
```

Máy chạy CPU thêm `--extra-index-url https://download.pytorch.org/whl/cpu` khi cài. Model đã đo trên RTX 4050 6 GB với `torch 2.15.0+cu132`.

LLM đi qua 9router. Tạo `.env` ở gốc repo, không commit file này:

```
CLOUD_BASE_URL=http://127.0.0.1:20128/v1
CLOUD_API_KEY=<khóa của 9router>
```

Đổi model hoặc mức suy luận bằng `ENTITY_LLM_MODEL` (mặc định `cx/gpt-6.1-terra`), `ENTITY_LLM_TYPE_EFFORT` (`medium`), `ENTITY_LLM_MERGE_EFFORT` (`high`).

## UI thử

```bash
.venv/bin/streamlit run src/entity/ui/app.py     # http://127.0.0.1:8501
```

| Trang | Dùng để |
|---|---|
| Trích node từ data raw | ① chọn bản ghi raw (data, file tải lên, JSON dán) → ② chạy → ③ xem từng chặng → ④ xem node, dấu vết, `contract.check`. Không ghi kết quả vào `out/` |
| Chạy toàn bộ và kết quả | gọi `build` trên toàn data, xem `out/` |
| Gán nhãn và chứng nhận | rút mẫu, gán nhãn, chấm |

UI chỉ nghe ở `127.0.0.1`. Sửa code xong phải khởi động lại UI.

## Build

```bash
.venv/bin/python -m src.entity build                                  # model trên GPU nếu có, LLM chỉ dùng cache
.venv/bin/python -m src.entity build --llm on --llm-max-calls 40      # hỏi thêm LLM, tối đa 40 lượt
.venv/bin/python -m contract.check --dir out --data data/branch_B.jsonl
```

Câu trả lời của model và LLM được lưu ở `out/entity/*_cache.jsonl`; chạy lại không tính lại, không gọi lại. Cùng input và cùng cache thì `nodes.jsonl`, `id_map.jsonl` giống hệt từng byte. Chép hai file cache sang máy khác để không phải tính lại.

Một lượt gọi LLM xét 25 bản ghi mức C hoặc 12 cặp trùng tên. Bản ghi mức C được hỏi trước, cặp trùng tên sau.

**Dữ liệu gửi ra ngoài** khi `--llm on`: tên, path, `dang` và tối đa 400 ký tự đầu mô tả của bản ghi mức C và của cặp trùng tên, qua 9router tới Codex. Không gửi record id. Phần lớn là người thật.

## Mức bằng chứng

| Mức | Nghĩa |
|---|---|
| E1 | loại đã kiểm tay trong `contract/record_flags.csv` |
| E2 | nhóm path, được `dang`, tên hoặc câu đầu mô tả ủng hộ, không tín hiệu nào cãi |
| E3 | như E2 nhưng chỉ model cục bộ ủng hộ |
| E4 | chỉ có nhóm path |
| L | các tín hiệu mâu thuẫn, LLM chắc chắn và có ít nhất một tín hiệu khác cùng ý |
| C | còn mâu thuẫn; không bao giờ được chốt |

Mọi node là `tentative` cho tới khi tầng `Loại/Mức` của nó được chứng nhận bằng nhãn người. Cặp trùng chỉ được gộp khi luật M1–M4 đã được chứng nhận.

## Chứng nhận (người làm)

```bash
python3 -m src.entity sample --stratum Person/E2        # hoặc --merge M1
# điền phiếu out/entity/sheets/*.csv: expected_node_type (hoặc same: true/false) và labeler
python3 -m src.entity import-labels --sheet <phiếu>     # thêm --pairs cho phiếu cặp
python3 -m src.entity score                             # ghi src/entity/certified.yaml, out/reports/entity.json
.venv/bin/python -m src.entity build                    # áp kết quả
```

Tầng `L` và luật `M4` chỉ rút mẫu chứng nhận được khi LLM đã trả lời hết câu hỏi tương ứng (dòng "LLM còn chờ" của `build` về 0), để phần hỏi sau không được duyệt theo một mẫu chưa hề chứa nó.

Một tầng đạt khi cận dưới một phía 95% của tỉ lệ đúng ≥ 0,98 (cần ít nhất 149 nhãn không sai; mẫu mặc định 313), hoặc tầng nhỏ được gán toàn bộ và đúng ≥ 98% (khi đó chứng nhận mất nếu tầng hay luật sau này có thêm phần tử). Đổi luật, `path_groups.csv`, `record_flags.csv`, model hoặc prompt LLM thì tầng liên quan mất chứng nhận. Nhãn trong `eval/entity/` chỉ do người ghi.

## File sinh ra

| File | Nội dung |
|---|---|
| `out/nodes.jsonl`, `out/id_map.jsonl` | hợp đồng với các nhánh khác |
| `out/entity/records.jsonl` | loại và mức của từng bản ghi |
| `out/entity/review.jsonl` | mâu thuẫn loại và cặp nghi trùng đang chờ |
| `out/entity/merge_candidates.jsonl` | cặp theo từng luật gộp, kèm lý do chặn |
| `out/entity/strata.json` | số bản ghi mỗi tầng và phiên bản luật |

## Test

```bash
python3 -m unittest discover -s contract/tests -t .
python3 -m unittest discover -s src/entity/tests -t .       # test UI bỏ qua nếu không có streamlit
.venv/bin/python -m unittest discover -s src/entity/tests -t .
```
