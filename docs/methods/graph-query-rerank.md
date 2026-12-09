# Tầng 1.5: cross-encoder reranker giữa hướng B và hướng E

Chỉ áp dụng cho `--mode rank`. Các chế độ `auto`, `rules`, `llm`, `pick` không đổi.

**Trạng thái: đã cài đặt và đo với model thật `BAAI/bge-reranker-v2-m3` ONNX INT8 trên CPU** (số đo ở mục *Số đo* bên dưới; đối chiếu trên bộ 497 câu ở [báo cáo mục 4.6](../reports/graph-query.md#46-hai-thành-phần-đã-đánh-giá-riêng)). Trên `multitype`, tầng 1.5 tự quyết 5/52 câu có dấu (đúng 5/5, lãi ròng +1 tổng thể, McNemar `p = 1,0`, chưa đủ cỡ mẫu để kết luận có ý nghĩa thống kê), nên chỉ bật khi cấu hình `RERANK_*`.

## Luồng

1. Tầng 1 (`ranker.rank_candidates`): biên >= 0,45 và an toàn thì trả luôn (`parser=ranker`), không gọi reranker.
2. Tầng 1.5: chỉ chạy trên câu tiếng Việt có dấu (`skip_unaccented=True`), chấm lại top-6 trên câu hỏi đã che tên. Bỏ qua nếu `max(score) < 0,25`. Biên mới >= 0,60 và an toàn thì trả (`parser=ranker_rerank`).
3. Còn lại: nếu có LLM thì hướng E chọn trên top-6 đã xếp lại (E trả NONE thì lùi về LLM đầy đủ); nếu chưa cấu hình LLM thì từ chối tự quyết (`ParseError` kèm các cách hiểu gần nhất) thay vì đoán ứng viên đầu.

## Trộn điểm

`điểm = điểm tầng 1 + 0,90 × (logit_chuẩn_hóa(điểm rerank) − trung bình nhóm chủ đề top-6)` (logit kẹp trong `[-6, 6]` rồi chia `6,0` về `[-1, 1]`). Mọi đặc trưng tầng 1 giữ nguyên; reranker cho điểm bằng nhau thì kết quả trùng tầng 1. Hai chốt:

- Quan hệ bất đối xứng có hai đầu cùng loại: hai chiều nhận chung điểm chủ đề (lấy max), nên reranker không đổi được chiều.
  Mặt trái: nó cũng không sửa được câu tầng 1 chọn sai chiều.
- Đường không có cạnh thật không được cộng điểm khi đường khác trong top-6 có cạnh.

Trọng số `0,90` (`RERANK_WEIGHT`), cổng `min_score=0,25` (`DEFAULT_RERANK_MIN_SCORE`) và ngưỡng biên `0,60` (`DEFAULT_RERANK_MARGIN_THRESHOLD`) được hiệu chỉnh trên `dev_free` (câu có dấu).

## Dữ liệu gửi ra ngoài

Reranker nhận: câu hỏi đã che tên và mô tả bước sinh từ ontology và `lexicon.yaml`. Thực thể xuất phát và mọi cụm viết hoa khác
thành `[ENTITY]`. Không định vị được thực thể thì không gọi. Giới hạn: tên thứ hai gõ toàn chữ thường không bị che.
Hướng E (có sẵn từ trước, không đổi) vẫn gửi câu hỏi nguyên văn cho LLM.

## Cấu hình (`.env`)

Endpoint đám mây (tài liệu SiliconFlow bản `.cn` có `BAAI/bge-reranker-v2-m3`; bản `.com` lúc tra chỉ liệt kê Qwen3-Reranker):

```
RERANK_BASE_URL=https://api.siliconflow.cn/v1
RERANK_MODEL=BAAI/bge-reranker-v2-m3
RERANK_API_KEY=<khóa>
```

TEI hoặc vLLM chạy local (không cần khóa):

```
RERANK_BASE_URL=http://localhost:8080
RERANK_MODEL=BAAI/bge-reranker-v2-m3
```

ONNX trong tiến trình, không cần torch (`pip install onnxruntime tokenizers numpy`). Thư mục chứa `tokenizer.json` và
`model.onnx` (kèm file trọng số ngoài nếu bản export tách ra):

```
RERANK_BACKEND=local
RERANK_MODEL=D:/models/bge-reranker-v2-m3-onnx
```

`RERANK_MODEL` không phải thư mục có `.onnx` thì dùng `sentence_transformers.CrossEncoder` (cần torch).

Backend ONNX đã chạy thử với `onnxruntime` 1.32.0, `tokenizers` 0.23.3 và một model ONNX tí hon tự dựng, chưa chạy với model thật.
Đường `sentence_transformers` chỉ được test bằng module giả. Chưa đo RAM và độ trễ của model thật trên máy chỉ có CPU.

## Số đo (07/12/2026, offline, không LLM, không embedding, không bằng chứng cạnh)

Tầng 1:

| bộ | n | path@1 | path@3 | path@6 | auto_rate | auto_acc | rerank_rate nếu bật |
|---|---|---|---|---|---|---|---|
| dev_free | 94 | 0,734 | 0,862 | 0,936 | 0,553 | 0,942 | 0,447 |
| contract dev | 283 | 0,954 | 0,968 | 0,968 | 0,951 | 0,952 | 0,049 |

### Giới hạn của phép trộn (reranker GIẢ, không phải số của model)

Chạy lại: `python eval/graph/bench/dev_free/ablate_rerank.py`. Trọng số 0,8, bộ dev_free:

| biến thể | path@1 | auto_rate | auto_acc | coworker | org_variant | multihop | empty | direction_pair |
|---|---|---|---|---|---|---|---|---|
| tầng 1 | 0,734 | 0,553 | 0,942 | 0,625 | 0,611 | 0,583 | 0,75 | 0,917 |
| phẳng | 0,734 | 0,553 | 0,942 | 0,625 | 0,611 | 0,583 | 0,75 | 0,917 |
| hoàn hảo (trần) | 0,904 | 0,840 | 0,949 | 0,938 | 0,889 | 0,833 | 0,90 | 0,917 |
| ngẫu nhiên (5 seed) | 0,681 | 0,647 | 0,856 | 0,562 | 0,589 | 0,566 | 0,62 | 0,883 |
| cố tình sai (sàn) | 0,585 | 0,649 | 0,803 | 0,375 | 0,500 | 0,417 | 0,45 | 0,917 |

Trên contract dev chỉ 4,9% câu tới tầng 1.5: path@1 giữ 0,954 với reranker hoàn hảo, xuống 0,919 khi cố tình sai.

Đọc bảng:

- Trần của path@1 trên dev_free là 0,904. Đạt được bao nhiêu phụ thuộc model thật.
- **Reranker kém làm hại**: với điểm ngẫu nhiên, auto_rate tăng nhưng auto_acc giảm từ 0,942 xuống 0,856. Phải hiệu chỉnh
  `--rerank-margin` với model thật trước khi dùng.
- `direction_pair` không lên được là do chốt giữ chiều.

### Độ trễ phần pipeline (không tính model)

Với server HTTP giả trên localhost, dev_free: p50 tăng từ 2,8 ms lên 4,2 ms, p95 từ 4,2 ms lên 25,8 ms khi cache lạnh (43 request);
cache ấm: p50 3,0 ms, p95 4,5 ms, 0 request. Độ trễ thật = số này cộng thời gian model chấm 6 cặp.

## Việc cần làm khi có endpoint

```bash
python -m src.graph retrieval --questions eval/graph/bench/dev_free/questions.yaml --edges data/edges.jsonl --rerank
python -m src.graph retrieval --questions eval/graph/bench/dev_free/questions.yaml --edges data/edges.jsonl --rerank --rerank-margin 0.6
python -m src.graph retrieval --questions eval/graph/bench/contract/questions.yaml --split dev --edges data/edges.jsonl --rerank
```

Giữ tầng 1.5 chỉ khi path@1 của `org_variant`, `multihop` tăng, `direction_pair` không giảm và auto_acc không dưới mức tầng 1.
Xóa `out/cache/rerank.json` trước khi đo độ trễ. Không chỉnh gì trên `eval/graph/bench/multitype/`.

## Log chưng cất cho hướng D

`GRAPH_DISTILL_LOG=out/distill/traces.jsonl` (tắt mặc định). Mỗi câu trả lời có kết quả ghi một dòng: câu đã che tên, loại node
xuất phát, chuỗi đã chạy, parser, `used_alternative`, top ứng viên kèm mô tả có chiều, số quan hệ của ontology.

**Nhãn này chưa duyệt.** Thử trên Neo4j (chỉ đọc) với các câu dev_free, `--mode rank` không LLM: trong các dòng đối chiếu được,
dòng đi theo kế hoạch chính đúng 59/61, dòng `used_alternative=true` chỉ đúng 1/3 (engine chọn phương án phụ vì nó có dữ liệu,
không phải vì đúng nghĩa). Loại các dòng `used_alternative` khi lấy ví dụ dương.
