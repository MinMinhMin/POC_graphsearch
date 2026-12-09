# src/graph: tầng hỏi đáp trên graph

## Đường đi của một câu hỏi

```
câu hỏi
  └─ nl.parse (mode: rank | rules | llm; mặc định rank)
       ├─ rank  : luật đề cử ─> ranker (hướng B, gồm chuỗi và intent overview/attribute) ─> [reranker, tùy chọn]
                  ─> câu ví dụ gần nhất (qbank.py, kNN, không gọi LLM)
                  ─> hướng E (LLM chọn trong top-K) / LLM đầy đủ ─> chốt chung (_finalize_plan);
                  biên thấp khi chưa bật LLM thì từ chối tự quyết thay vì đoán top-1
       ├─ rules : vn_nlp + lexicon.yaml ─> Plan (kèm Plan.risks); chỉ để đo và tìm lỗi luật
       └─ llm   : schema_linker (gợi ý quan hệ) + vir2 (ví dụ few-shot) ─> LLM ─> Plan
                  ─> chốt của luật: người đã thôi chức, quan hệ bị phủ định, bộ lọc chức vụ
  └─ engine.answer: phân giải thực thể theo loại node (resolve.py), hỏi lại khi trùng tên
  └─ query.py: Cypher có tham số
  └─ infer.py: câu một bước superior_of / ^superior_of còn được SUY cấp dưới / cấp trên qua chức vụ ở cùng tổ chức
               (result["inferred"], tách khỏi kết quả theo cạnh)
```

**Ranh giới bảo mật.** LLM chỉ trả về một `Plan` (thực thể, chuỗi quan hệ, bộ lọc). Cypher do `query.py` dựng, tên quan hệ được kiểm
theo ontology, giá trị đi qua tham số. Neo4j bản Community không có phân quyền người dùng, nên đừng thêm đường nào cho LLM viết Cypher.

## Các module

| File | Việc |
|---|---|
| `lexicon.yaml`, `semantic.py` | Một nguồn cho từ vựng: quan hệ, cụm nói, phủ định, bị động, âm tiết nhiều nghĩa, cặp dễ nhầm. Lỗi trong file làm import thất bại |
| `vn_nlp.py` | Giữ riêng ba dạng chữ (gốc, tách từ, bỏ dấu). Câu có dấu: mỗi chữ chỉ khớp chính nó ("thay" không khớp "thầy"). Câu không dấu: âm tiết nhiều nghĩa đoán theo ngữ cảnh, không đoán được thì chặn |
| `nl.py` | Luật, prompt LLM, dấu hiệu chưa chắc của luật (`Plan.risks`) |
| `pick.py` | Hướng E: menu bước có chiều và LLM chọn một kế hoạch trong top-K (`choose_plan`) |
| `schema_linker.py` | Xếp hạng quan hệ theo câu hỏi (cụm nói, BM25, loại node, embedding nếu có; gộp bằng weighted RRF), mở rộng theo đồ thị lược đồ |
| `vir2.py`, `examples.yaml` | Chọn ví dụ few-shot: `fixed`, `semantic`, `vir2`, `graph_vir2`. Ví dụ không được trùng câu của bộ chấm (có test) |
| `embed.py` | `/embeddings` kiểu OpenAI, bộ nhớ đệm `out/cache/embeddings.json`. Lỗi hoặc chưa cấu hình thì chỉ dùng BM25 |
| `ranker.py` | Sinh và xếp hạng đường đi ứng viên, định tuyến theo biên; fusion điểm của tầng 1.5 và che tên thực thể |
| `rerank.py` | Cross-encoder tùy chọn (`/rerank` hoặc local), bộ nhớ đệm `out/cache/rerank.json`. Lỗi hoặc chưa cấu hình thì bỏ tầng 1.5 |
| `distill.py` | Log vết đã che tên cho hướng D, chỉ khi đặt `GRAPH_DISTILL_LOG` |
| `resolve.py`, `engine.py` | Khớp tên, lọc ứng viên theo loại node hợp với chuỗi, hỏi lại khi còn nhiều người |
| `retrieval.py` | Đo riêng phần truy hồi (ví dụ, quan hệ), không gọi LLM |
| `qbank.py`, `qbank_seed.yaml` | Ngân hàng câu ví dụ đã che tên: khi ranker chưa chắc, k câu gần nhất (n-gram ký tự bỏ dấu + từ đánh dấu đứng trước/sau [ENTITY]) bỏ phiếu, không gọi LLM. Lựa chọn chắc của LLM được học khi truy vấn có kết quả và đủ 2 thực thể đồng thuận. Câu viết tay ở `qbank_seed.yaml` là dữ liệu, không phải luật. File chạy: `out/cache/qbank.jsonl` (không commit), dựng bằng `python -m src.graph.qbank build` |
| `infer.py` | Suy cấp trên / cấp dưới qua tổ chức: bậc chức vụ ở `lexicon.yaml` (`role_ranks`), bỏ chức đã thôi, chưa rõ chức vụ thì ghi riêng |

## Cấu hình

| Tùy chọn (`nl`, `nlbench`) | Mặc định | Ý nghĩa |
|---|---|---|
| `--selector` | `graph_vir2` | Bộ chọn ví dụ few-shot |
| `--subschema` | `hints` | `off`: không gợi ý; `hints`: gợi ý quan hệ khớp trong prompt; `prune`: thêm cắt lược đồ khi đủ chắc |

Biến môi trường (`.env`): `CLOUD_BASE_URL`, `CLOUD_API_KEY`, `CLOUD_MODEL`; `CLOUD_EMBED_MODEL` (tùy chọn, bật embedding);
`GRAPH_SEGMENTER=pyvi|underthesea` (tùy chọn, phải tự cài; mặc định tách từ theo từ vựng).

Chỉ cho `--mode rank`: `RERANK_BASE_URL`, `RERANK_MODEL`, `RERANK_API_KEY`, `RERANK_BACKEND=local` (tầng 1.5) và
`GRAPH_DISTILL_LOG`. Cấu hình, giới hạn và số đo: `docs/query-scope/tier15-reranker.md`.

Số đo để chọn các mặc định này: `eval/graph/bench/README.md`, mục "Bản nâng cấp 07/12/2026".

## `rank` hỏi LLM khi nào

Trước khi hỏi LLM, câu chưa chắc được tra ngân hàng câu ví dụ (`qbank.py`, công tắc `rk_qbank`; học thêm: `rk_qbank_learn`).

- Chốt khi chuỗi thắng có ≥ 90% phiếu (phiếu = độ giống⁴) và câu gần nhất giống ≥ 0,6, hoặc khi câu gần như trùng hẳn một mẫu mà
  không mẫu khác chuỗi nào ở gần. Chuỗi không có cạnh nào ở thực thể đang hỏi (trong khi cách đọc khác có) thì không chốt.
- Bỏ qua câu có phủ định / từ không dấu nhiều nghĩa, câu có bộ lọc và câu hỏi thuộc tính.
- Học: LLM chọn chắc (hướng E, biên ≥ 0,5) và chính chuỗi đó có kết quả thì vào hàng chờ (`out/cache/qbank_pending.jsonl`); đủ 2
  thực thể khác nhau cùng một cách đọc mới vào ngân hàng. Cùng mẫu câu mà ra hai chuỗi khác nhau thì khóa mẫu đó. Bộ đo gọi
  `engine.answer(learn=False)`. Xem hàng chờ: `python -m src.graph.qbank pending`.

Đo 08/12 qua `engine.answer` (có bằng chứng cạnh Neo4j), không LLM:

- Cách nói ĐÃ CÓ trong ngân hàng nhưng bị nhiễu (286 câu viết tay, hỏi về thực thể có cạnh thật), không kNN -> có kNN: bỏ dấu
  70 -> 81%, gõ sai một chữ 62 -> 76%, thêm từ đệm 56 -> 70%, không dấu kèm viết tắt 69 -> 80%, không câu nào sai thêm.
- Cách nói MỚI (289 câu của dev_free, multitype, fresh_r2, fresh_r3, đều đã dùng để chỉnh hoặc đã mổ lỗi): 75,1 -> 75,8% không
  LLM; có LLM thì 92,0% cả hai, số lượt gọi LLM 22 -> 21 trên 100 câu. Gần như không giúp.

Số kNN ghi trong lời commit 945daeb (multitype 54 -> 58%...) đo thiếu bằng chứng cạnh, không phải luồng chạy thật: bỏ.

- Không tìm thấy thực thể, hoặc không sinh được đường đi ứng viên hợp kiểu nào: LLM lập kế hoạch đầy đủ.
- Biên giữa hai ứng viên đầu dưới ngưỡng, hoặc câu có rủi ro đảo nghĩa (phủ định, âm tiết không dấu nhiều nghĩa): hướng E cho
  LLM chọn trong top-K. LLM trả NONE thì được chọn lại trên MỌI bước 1 bước hợp kiểu và bước ghép của ontology (`ranker.full_menu`,
  công tắc `rk_e_full_menu`); vẫn NONE mới lùi về LLM đầy đủ.
- Mỗi dòng menu kèm **câu chuẩn** (`pick.canonical_sentence`): chuỗi viết thành mệnh đề có chủ thể và đối tượng rõ ràng, sinh từ
  nhãn quan hệ, có tên thực thể ("\"X\" là cấp trên của [đáp án]"). LLM viết lại câu hỏi thành câu khẳng định (`restate`) rồi mới
  chọn. Cách làm theo Pangu ("Don't Generate, Discriminate", ACL 2023) và "semantic parsing via paraphrasing" (Berant & Liang 2014):
  không thêm luật theo cụm từ, phủ mọi quan hệ trong ontology. Đo 08/12 trên 32 câu tự viết nhiều kiểu: 24 -> 28 đúng, không câu nào
  tụt; số không LLM không đổi vì chỉ nhánh có LLM thay đổi.

Chưa cấu hình LLM thì các trường hợp trên bị từ chối kèm các cách hiểu gần nhất, không đoán. Luật báo ngoài phạm vi
("cựu chủ tịch") thì dừng, LLM không được trả lời thay.

## Đã gỡ

- `auto` (luật trước, chưa chắc mới hỏi LLM) và `pick` (LLM chọn từng bước): `rank` thay cả hai. Còn trong lịch sử git.
- `frame` (LLM trích cụm, code gắn và điền cạnh): kém `rank` cả độ đúng lẫn chi phí; giữ ở nhánh `research/frame-parser`.

## Giới hạn

- Đặc trưng cú pháp (từ loại, bị động) là heuristic trên từ vựng, không phải phân tích phụ thuộc.
- Embedding mới được kiểm bằng giả lập, chưa chạy với endpoint thật.
- `pyvi`, `underthesea` chưa cài và chưa được đo.
- Tầng 1.5 đã đo với `bge-reranker-v2-m3` ONNX INT8 nhưng tác động ròng trên tập cũ còn nhỏ (chưa đạt ý nghĩa thống kê); tắt mặc định khi chưa cấu hình `RERANK_*`.
- Không trả lời được câu phủ định ("chưa cưới ai"): graph chỉ ghi quan hệ đang có.

## Kiểm

```bash
python -m unittest discover -s src/graph/tests -t .
python -m unittest discover -s contract/tests -t .
python -m src.graph retrieval --questions eval/graph/bench/contract/questions.yaml --split dev --edges data/edges.jsonl
```

Test Neo4j (`NEO4J_TEST=1`) nạp đè database: trỏ `NEO4J_URI` sang một container tạm.
