# src/graph: tầng hỏi đáp trên graph

## Đường đi của một câu hỏi

```
câu hỏi
  └─ nl.parse (mode: auto | rules | llm | pick | rank)
       ├─ rules : vn_nlp + lexicon.yaml ─> Plan (kèm Plan.risks)
       ├─ auto  : Plan của luật không có risks thì dùng luôn; còn lại hỏi LLM (--auto-llm llm | pick)
       ├─ rank  : ranker (hướng B, gồm chuỗi và intent overview/attribute) ─> [reranker, tùy chọn] ─> hướng E / LLM
                  ─> chốt chung (_finalize_plan); biên thấp khi chưa bật LLM thì từ chối tự quyết thay vì đoán top-1
       └─ llm/pick: schema_linker (gợi ý quan hệ) + vir2 (ví dụ few-shot) ─> LLM ─> Plan
                    ─> chốt của luật: người đã thôi chức, quan hệ bị phủ định, bộ lọc chức vụ
  └─ engine.answer: phân giải thực thể theo loại node (resolve.py), hỏi lại khi trùng tên
  └─ query.py: Cypher có tham số
```

**Ranh giới bảo mật.** LLM chỉ trả về một `Plan` (thực thể, chuỗi quan hệ, bộ lọc). Cypher do `query.py` dựng, tên quan hệ được kiểm
theo ontology, giá trị đi qua tham số. Neo4j bản Community không có phân quyền người dùng, nên đừng thêm đường nào cho LLM viết Cypher.

## Các module

| File | Việc |
|---|---|
| `lexicon.yaml`, `semantic.py` | Một nguồn cho từ vựng: quan hệ, cụm nói, phủ định, bị động, âm tiết nhiều nghĩa, cặp dễ nhầm. Lỗi trong file làm import thất bại |
| `vn_nlp.py` | Giữ riêng ba dạng chữ (gốc, tách từ, bỏ dấu). Câu có dấu: mỗi chữ chỉ khớp chính nó ("thay" không khớp "thầy"). Câu không dấu: âm tiết nhiều nghĩa đoán theo ngữ cảnh, không đoán được thì chặn |
| `nl.py` | Luật, prompt LLM, cổng tin cậy của `auto` (`_risks`) |
| `pick.py` | LLM chọn từng bước trong danh sách bước có chiều |
| `schema_linker.py` | Xếp hạng quan hệ theo câu hỏi (cụm nói, BM25, loại node, embedding nếu có; gộp bằng weighted RRF), mở rộng theo đồ thị lược đồ |
| `vir2.py`, `examples.yaml` | Chọn ví dụ few-shot: `fixed`, `semantic`, `vir2`, `graph_vir2`. Ví dụ không được trùng câu của bộ chấm (có test) |
| `embed.py` | `/embeddings` kiểu OpenAI, bộ nhớ đệm `out/cache/embeddings.json`. Lỗi hoặc chưa cấu hình thì chỉ dùng BM25 |
| `ranker.py` | Sinh và xếp hạng đường đi ứng viên, định tuyến theo biên; fusion điểm của tầng 1.5 và che tên thực thể |
| `rerank.py` | Cross-encoder tùy chọn (`/rerank` hoặc local), bộ nhớ đệm `out/cache/rerank.json`. Lỗi hoặc chưa cấu hình thì bỏ tầng 1.5 |
| `distill.py` | Log vết đã che tên cho hướng D, chỉ khi đặt `GRAPH_DISTILL_LOG` |
| `resolve.py`, `engine.py` | Khớp tên, lọc ứng viên theo loại node hợp với chuỗi, hỏi lại khi còn nhiều người |
| `retrieval.py` | Đo riêng phần truy hồi (ví dụ, quan hệ), không gọi LLM |

## Cấu hình

| Tùy chọn (`nl`, `nlbench`) | Mặc định | Ý nghĩa |
|---|---|---|
| `--selector` | `graph_vir2` | Bộ chọn ví dụ few-shot |
| `--subschema` | `hints` | `off`: không gợi ý; `hints`: gợi ý quan hệ khớp trong prompt; `prune`: thêm cắt lược đồ khi đủ chắc |
| `--auto-llm` | `llm` | Bộ phân tích mà `auto` dùng khi luật chưa chắc |

Biến môi trường (`.env`): `CLOUD_BASE_URL`, `CLOUD_API_KEY`, `CLOUD_MODEL`; `CLOUD_EMBED_MODEL` (tùy chọn, bật embedding);
`GRAPH_SEGMENTER=pyvi|underthesea` (tùy chọn, phải tự cài; mặc định tách từ theo từ vựng).

Chỉ cho `--mode rank`: `RERANK_BASE_URL`, `RERANK_MODEL`, `RERANK_API_KEY`, `RERANK_BACKEND=local` (tầng 1.5) và
`GRAPH_DISTILL_LOG`. Cấu hình, giới hạn và số đo: `docs/query-scope/tier15-reranker.md`.

Số đo để chọn các mặc định này: `eval/graph/bench/README.md`, mục "Bản nâng cấp 07/12/2026".

## `auto` hỏi LLM khi nào

- Luật không nhận ra câu hỏi.
- Câu không dấu có một trong `thay`, `ba`, `ban`, `vo`, `nam`, `ma` ngoài tên thực thể.
- Câu có phủ định, bị động nhiều bước, giới từ lồng nhau, hoặc còn từ có nghĩa mà luật chưa dùng.

Luật báo ngoài phạm vi thì dừng, LLM không được trả lời thay. LLM hỏng mà luật đã có kế hoạch thì dùng kế hoạch của luật kèm ghi chú.

## Giới hạn

- Đặc trưng cú pháp (từ loại, bị động) là heuristic trên từ vựng, không phải phân tích phụ thuộc.
- Embedding mới được kiểm bằng giả lập, chưa chạy với endpoint thật.
- `pyvi`, `underthesea` chưa cài và chưa được đo.
- Tầng 1.5 đã đo với `bge-reranker-v2-m3` ONNX INT8 nhưng tác động ròng trên tập cũ còn nhỏ (chưa đạt ý nghĩa thống kê); tắt mặc định khi chưa cấu hình `RERANK_*`.
- Ví dụ tĩnh trong prompt của `pick` còn dùng loại node `Company`.
- Không trả lời được câu phủ định ("chưa cưới ai"): graph chỉ ghi quan hệ đang có.

## Kiểm

```bash
python -m unittest discover -s src/graph/tests -t .
python -m unittest discover -s contract/tests -t .
python -m src.graph retrieval --questions eval/graph/bench/contract/questions.yaml --split dev --edges data/edges.jsonl
```

Test Neo4j (`NEO4J_TEST=1`) nạp đè database: trỏ `NEO4J_URI` sang một container tạm.
