# Tài liệu kỹ thuật: Logic Graph Query hiện tại, kết quả kiểm thử và nhận xét

- **Nhánh / Commit**: `feat/graph-query` (`5ac541e`)
- **Ngày cập nhật**: 07/12/2026
- **Phạm vi**: Tầng hỏi đáp trên Knowledge Graph (`src/graph/`, giao diện `src/ui/app.py`), bao gồm chế độ xếp hạng nhiều tầng `rank` (Hướng B → Tầng 1.5 Cross-Encoder Reranker → Hướng E → LLM).

---

## 1. Kiến trúc tổng quan & Ranh giới bảo mật

Hệ thống chuyển câu hỏi tiếng Việt tự nhiên thành kế hoạch truy vấn có cấu trúc (`Plan`: thực thể xuất phát, chuỗi quan hệ có chiều theo ontology, bộ lọc cạnh/node), rồi sinh câu Cypher có tham số để chạy **chỉ đọc** trên Neo4j.

```mermaid
flowchart TD
    Q["Câu hỏi tiếng Việt"] --> Parse["nl.parse (mode: rules | auto | llm | pick | rank)"]
    Parse -->|mode=rules| Rules["nl.rule_parse (vn_nlp + lexicon.yaml)"]
    Parse -->|mode=auto| Auto["Luật trước; thiếu hoặc có risks -> LLM (graph_vir2 + hints)"]
    Parse -->|mode=llm / pick| LLMOnly["schema_linker + ViR2 -> LLM / pick_parse"]
    Parse -->|mode=rank| T1["Tầng 1: ranker.rank_candidates (Hướng B)"]

    T1 --> Gate1{"margin >= 0.45 và an toàn?"}
    Gate1 -->|Có| PlanOut["Plan (parser=ranker, 0 LLM)"]
    Gate1 -->|Không| Gate15{"Có RERANK_* và câu có dấu?"}
    Gate15 -->|Có| T15["Tầng 1.5: bge-reranker-v2-m3 ONNX (top-6, che thực thể)"]
    Gate15 -->|Không| DirE
    T15 --> Gate2{"max(score) >= 0.25 và margin >= 0.60 và an toàn?"}
    Gate2 -->|Có| PlanRerank["Plan (parser=ranker_rerank, 0 LLM)"]
    Gate2 -->|Không| DirE["Tầng 2: Hướng E (pick.choose_plan + logprobs)"]
    DirE -->|Chọn P1..P6| PlanE["Plan (parser=ranker_e, 1 LLM)"]
    DirE -->|Chọn NONE| FullLLM["Lùi về nl._parse_llm đầy đủ"]

    Rules --> Engine
    Auto --> Engine
    LLMOnly --> Engine
    PlanOut --> Engine
    PlanRerank --> Engine
    PlanE --> Engine
    FullLLM --> Engine

    Engine["engine.answer: resolve thực thể -> query.py sinh Cypher -> Neo4j (chỉ đọc)"] --> Distill["distill.record (tùy chọn, ẩn danh)"]
```

**Ranh giới bảo mật & toàn vẹn dữ liệu:**
- **Không cho LLM viết Cypher**: LLM chỉ trả về JSON `Plan`. Tên quan hệ phải hợp lệ theo ontology đang neo vào dữ liệu (`semantic.grounded`), mọi giá trị lọc đi qua tham số Cypher.
- **Bảo vệ tên thực thể ở Tầng 1.5 và log chưng cất**: `ranker.mask_entities()` thay thực thể xuất phát và tên riêng khác thành `[ENTITY]` (nhưng giữ nguyên các từ viết tắt miền như `CEO`, `CLB`, `GS`, `TP`...). Nếu không định vị được thực thể thì không gửi gì sang reranker và không ghi log `distill`.

---

## 2. Chi tiết logic từng tầng trong `src/graph`

### 2.1. Semantic layer & NLP tiếng Việt (`lexicon.yaml`, `semantic.py`, `vn_nlp.py`)
- **`lexicon.yaml` + `semantic.py`**: Nguồn từ vựng duy nhất cho toàn bộ pipeline (`relations`, `label`, `step`, `cues`, `not_cues`, `confusable`, `person_terms`, `org_nouns`, `org_verbs`, `attributes`, `type_heads`). Mọi lỗi cú pháp/tham chiếu bị chặn ngay lúc import.
- **`vn_nlp.py`**: Tách từ và giữ riêng 3 dạng chữ (gốc, tách từ, bỏ dấu). Câu có dấu khớp chính xác theo dấu; câu không dấu kiểm tra các âm tiết đa nghĩa (`thay`, `ba`, `ban`, `vo`, `nam`, `ma`) và phát hiện phủ định/bị động (`negated_before`).
- **`semantic.grounded()`**: Thu hẹp ontology theo các quan hệ và loại node **thật sự có cạnh** trong Neo4j đang nạp, tránh sinh kế hoạch trên quan hệ không có dữ liệu.

### 2.2. Schema Linking & chọn ví dụ (`schema_linker.py`, `vir2.py`)
- **`schema_linker.link()`**: Xếp hạng quan hệ bằng Weighted Reciprocal Rank Fusion (`RRF_K = 10`) từ 4 nguồn:
  - `alias` (trọng số `3.0`): khớp cụm từ trong `lexicon.yaml` (ưu tiên cụm dài hơn).
  - `lexical` (trọng số `1.0`): BM25 trên mô tả + `cues`, nhân `0.4` nếu gặp `not_cues`.
  - `type` (trọng số `0.5`): ưu tiên quan hệ tương thích `entity_types`.
  - `dense` (trọng số `1.0`, tùy chọn): cosine embedding nếu cấu hình `EMBED_*` / `CLOUD_EMBED_MODEL`.
- **`vir2.py`**: Chọn ví dụ few-shot cho nhánh LLM (`graph_vir2` là mặc định, bổ sung ví dụ tương phản ngược chiều).

### 2.3. Tầng 1 — Path Ranker không huấn luyện (`ranker.py`, Hướng B)
Thay vì để bộ luật quyết định nhị phân ("khớp hoặc gọi LLM"), Tầng 1 làm 3 việc:

1. **Sinh tập đường đi ứng viên hợp kiểu 1–2 bước (`generate_candidates`)**:
   - Đề cử chính và phương án phụ từ `nl.rule_parse` (nếu có).
   - Các bước ghép sẵn kiểu Pangu (`COMPOUND_SPECS`: đồng nghiệp `works_for → ^works_for`, người cùng tổ chức `member_of → ^member_of`, đồng hương `born_in → ^born_in`, bạn học `studied_at → ^studied_at`, đồng đội `plays_for → ^plays_for`).
   - Đường 1-hop từ `seeds` + top-6 `schema_linker`.
   - Đường 2-hop hợp kiểu từ top-4 quan hệ với 2 chốt chống ghép nhiễu:
     - Không ghép cặp nằm trong `competing_pairs` hoặc `semantic.CONFUSABLE_PAIRS` (tránh lỗi *"hội viên trực thuộc"* → `subsidiary_of → ^member_of`).
     - `_are_distinct_spans()`: chỉ ghép hai quan hệ khác nhau khi **mỗi bên đều có ít nhất một cụm khớp không chồng lấn** với bên kia (tránh lỗi *"đồng nghiệp cộng tác"* → `collaborates_with → ^works_for`).
   - Loại bỏ mọi chuỗi chứa quan hệ đang bị phủ định (`_negated_relations`).

2. **Chấm điểm đa đặc trưng minh bạch (`rank_candidates`)**:
   $$\text{score} = 0.55\,\text{rule} + 0.75\,\text{schema} + 0.55\,\text{step\_lex} + 0.50\,\text{dense} + \text{answer\_type} + \text{grammar\_dir} + \text{hop} + \text{graph}$$
   - `rule`: `0.90` (luật chắc), `0.45` (luật có rủi ro), `0.40` (phương án phụ).
   - `schema`: trung bình điểm RRF chuẩn hóa + thưởng bao phủ `seeds`.
   - `step_lex`: F1 từ vựng giữa câu hỏi đã che tên và mô tả bước có chiều.
   - `answer_type`: `+0.35` nếu khớp loại node đích từ từ hỏi (*ai, tổ chức nào, ở đâu...*), `-0.45` nếu lệch.
   - `grammar_dir` ∈ `[-0.5, +0.5]`: tín hiệu chiều từ từ vựng có chiều, vị trí từ hỏi và chủ/bị động cho quan hệ bất đối xứng cùng loại (Người–Người).
   - `hop`: ưu tiên 1-hop (`+0.10`) hoặc 2-hop (`+0.25` / `+0.22`) theo dấu hiệu câu (`_MULTIHOP_CUE` và số `seeds`).
   - `graph` *(khi có Neo4j & định vị được node duy nhất)*: `+0.30` nếu node có cạnh thật cho bước đầu, `-0.35` nếu có 0 cạnh.

3. **Chuẩn hóa & định tuyến**:
   - Softmax với `temperature = 0.30` cho top-10 ứng viên, tính `margin = p(top1) - p(top2)`.
   - Nếu `margin >= 0.45` và không có rủi ro (`_is_unsafe`: phủ định, không dấu có âm tiết rủi ro, bị động) → **tự quyết ngay (`parser=ranker`, 0 LLM)**.

### 2.4. Tầng 1.5 — Cross-Encoder Reranker (`rerank.py` + `ranker.py`)
Chỉ kích hoạt khi Tầng 1 chưa chắc (`margin < 0.45`) hoặc câu có rủi ro:

- **Điều kiện chạy**:
  - Đã cấu hình `RERANK_*` trong `.env` (nếu không cấu hình hoặc lỗi → trả nguyên kết quả Tầng 1).
  - **Chỉ chạy trên câu tiếng Việt có dấu** (`skip_unaccented=True`): thực nghiệm cho thấy cross-encoder đa ngữ `bge-reranker-v2-m3` sụp điểm về `0.001–0.15` trên câu không dấu, nên bỏ qua giúp tiết kiệm ~200 ms CPU và tránh nhiễu.
  - Định vị và che được tên thực thể bằng `locate_entity()` + `mask_entities()`.
- **Mô tả ứng viên (`_rerank_doc`)**:
  - Chuỗi 1-hop: `[ENTITY] → <nhãn bước> (đáp án là <loại>: <chủ ngữ> <động từ> <tân ngữ>; từ khóa: <tối đa 4 cues>)`.
  - Chuỗi ghép ngang hàng (`r → ^r`): diễn đạt gọn 1 mệnh đề (`[ENTITY] và đáp án cùng <động từ> một <loại>`) để tránh lặp từ khóa làm thiên lệch cross-encoder.
- **Backend & cache (`rerank.py`)**:
  - Hỗ trợ `RERANK_BACKEND=local` (ONNX batched với padding đúng `<pad>` của XLM-R, tự tìm `onnx/*.onnx` hoặc file `.onnx`, hỗ trợ cả output 1-logit và 2-logit; hoặc `sentence_transformers.CrossEncoder`) và HTTP endpoint `/rerank` (SiliconFlow, Jina, Cohere, vLLM, TEI).
  - Cache tại `out/cache/rerank.json` theo namespace tách biệt `backend:model` (tránh xung đột xác suất/logit giữa các backend).
  - `default_reranker()` có `retry_after = 60.0` giây (tự hồi phục sau lỗi mạng/timeout tạm thời trong server chạy dài).
- **Trộn điểm (`_fuse` & `rerank_if_needed`)**:
  1. **Cổng độ tin cậy tối thiểu**: nếu `max(scores) < 0.25` (model không nhận ra ứng viên nào) → bỏ qua, giữ nguyên Tầng 1.
  2. **Miền logit chuẩn hóa**: chuyển xác suất $p \in [0, 1]$ về log-odds giới hạn `[-6, 6]` chia cho `6.0` (về `[-1, 1]`) để không bị bão hòa sigmoid ở vùng đầu trên (ví dụ `0.986` vs `0.892` vẫn giữ chênh `+2.16` logit).
  3. **Chốt giữ chiều vô điều kiện**: mọi cặp quan hệ bất đối xứng cùng loại hai đầu (`superior_of`/`^superior_of`, `mentor_of`/`^mentor_of`...) nhận chung `max` chủ đề, nên reranker không lật được chiều (khi Tầng 1 hòa chiều với `grammar_dir == 0`, hai chiều giữ hòa để đẩy an toàn sang hướng E / LLM). `mean` tính trên từng nhóm chủ đề duy nhất để không bị đếm đôi.
  4. **Chốt bằng chứng đồ thị**: nếu trong top-6 có ứng viên có cạnh thật (`has_edge=True`), ứng viên 0 cạnh (`has_edge=False`) chỉ nhận `min(bonus, 0.0)`.
  5. **Trộn & sắp lại toàn bộ**: `score_new = score_tier1 + 0.90 * (topic_logit - mean)`, sắp xếp lại toàn bộ `head + tail` theo điểm giảm dần, tính lại softmax và `margin`.
  6. Nếu `margin >= 0.60` và an toàn → **tự quyết (`parser=ranker_rerank`, 0 LLM)**.

### 2.5. Tầng 2 — Hướng E & Lùi về LLM đầy đủ (`pick.py`, `nl.py`)
- Nếu sau Tầng 1 / Tầng 1.5 biên vẫn thấp hoặc câu không an toàn, `rank_parse` gửi top-6 ứng viên (đã xếp lại) sang `pick.choose_plan()` (Hướng E: 1 lượt gọi LLM chọn mã `P1..P6` hoặc `NONE`, đọc `logprobs` nếu endpoint hỗ trợ).
- Nếu Hướng E trả `NONE` (câu ngoài menu / thuộc tính / ngoài phạm vi) → lùi về `nl._parse_llm()` đầy đủ.

### 2.6. Giải quyết thực thể, thực thi Cypher & Log chưng cất (`engine.py`, `resolve.py`, `query.py`, `distill.py`)
- **`_start_node`**: Lọc ứng viên node theo loại tương thích bước đầu của `chain`; nếu còn nhiều node trùng tên (và người dùng chưa gõ phần phân biệt trong ngoặc), trả `status="choose"` kèm gợi ý các node có cạnh phù hợp xếp lên đầu.
- **`_run_plan`**: Chạy Cypher sinh từ `query.chain_to_path_cypher` với `min_confidence = 0.5` mặc định; nếu rỗng thì thử `plan.alternatives` (ghi cờ `used_alternative=true`); nếu vẫn rỗng thì kèm `context` (lân cận trực tiếp của node xuất phát) để UI hiển thị thay vì màn hình trống.
- **`distill.record`**: Tắt mặc định; khi bật `GRAPH_DISTILL_LOG=<file.jsonl>`, ghi vết ẩn danh (`masked_question`, `chain`, `parser`, `used_alternative`, top-6 `candidates`) phục vụ chưng cất Hướng D sau này.

---

## 3. Kết quả kiểm thử (tại commit `5ac541e`)

### 3.1. Unit tests
- `src/graph/tests`: **607/607 đạt** (34 skipped do không bật `NEO4J_TEST=1`).
- `contract/tests`: **148/148 đạt**.
- Tổng: **755/755 đạt**, 0 lỗi.

### 3.2. Đo truy hồi offline (`retrieval`, không LLM, không Neo4j) với model thật `bge-reranker-v2-m3` ONNX INT8 (CPU)
Cấu hình: `RERANK_BACKEND=local`, `RERANK_MODEL=out/models/bge-reranker-v2-m3-onnx` (~570 MB INT8), `use_rules=True` (sát luồng `rank_parse` thật), ngưỡng biên sau rerank `0.60`.

#### Tập dev (dùng để phát triển và hiệu chỉnh ngưỡng)

| Tập dev (chỉ câu **có dấu**, `rules=True`) | n | `path@6` | Tầng 1 `path@1` | Tầng 1.5 `path@1` | `auto_rate / auto_acc` (T1 → T1.5) |
|---|---:|---:|---:|---:|---|
| `dev_free` | 48 | `1.000` | `0.896` | **`0.938`** (`+0.042`) | `0.750 / 0.972` → **`0.854 / 0.951`** |
| `contract dev` | 190 | `1.000` | `0.968` | **`0.979`** (`+0.011`) | `0.947 / 1.000` → **`0.968 / 0.978`** |

#### Đánh giá mù (frozen) trên 7 bộ `test` và `fresh` đóng gói

| Bộ benchmark (`rules=True`, chỉ câu **có dấu**) | n | `path@6` | Tầng 1 `path@1` | Tầng 1.5 `path@1` | Chênh | `auto_rate / auto_acc` (T1 → T1.5) | `rerank_rate` |
|---|---:|---:|---:|---:|---:|---|---:|
| `contract [test]` | 154 | `1.000` | `0.961` | **`0.981`** | `+0.020` | `0.942 / 1.000` → `0.942 / 1.000` | `0.058` |
| `realb [test]` | 172 | `1.000` | `0.965` | **`1.000`** | `+0.035` | `0.965 / 1.000` → `0.965 / 1.000` | `0.035` |
| `realb [fresh/]` *(văn nói, câu hỏi, từ khóa)* | 34 | `1.000` | `0.912` | **`0.941`** | `+0.029` | `0.971 / 0.939` → `0.971 / 0.939` | `0.029` |
| `realb [fresh_questions]` | 33 | `0.970` | `0.909` | `0.909` | `0.000` | `0.879 / 0.966` → `0.879 / 0.966` | `0.061` |
| `mockb [test]` | 30 | `1.000` | `1.000` | `1.000` | `0.000` | `0.967 / 1.000` → `0.967 / 1.000` | `0.033` |
| `mockb [fresh]` | 18 | `0.944` | `0.889` | `0.889` | `0.000` | `0.833 / 0.933` → `0.833 / 0.933` | `0.056` |
| `multitype [fresh]` | 52 | `0.981` | `0.750` | `0.750` | `0.000` | `0.712 / 0.838` → `0.731 / 0.842` | `0.212` |

- Toàn bộ 7 bộ (tính cả câu không dấu, `rules=True`) **không có hồi quy** ở bất kỳ tập nào (`contract [test]` `+0.013`, `realb [test]` `+0.023`, `realb [fresh/]` `+0.019`, các tập còn lại giữ nguyên).
- Độ trễ ONNX INT8 CPU cho 1 lượt chấm batch 6 ứng viên: **~190–240 ms** (cold `p95 ≈ 270–300 ms`), khi trúng cache còn **~2–7 ms**.

### 3.3. Đo toàn luồng end-to-end (`nlbench --modes auto,rank`) với `gpt-4o-mini` + Neo4j thật
Bộ đo: `eval/graph/bench/multitype/questions.yaml` (104 câu `fresh`: 52 có dấu + 52 không dấu, dữ liệu `data/` nạp trên Neo4j, `selector=graph_vir2`, `subschema=hints`, `llm_model=gpt-4o-mini`).

| Cấu hình | Đạt | Tỉ lệ | Số câu gọi LLM | `p50` (ms) | `p95` (ms) | Phân bổ parser |
|---|---:|---:|---:|---:|---:|---|
| `auto` (2 lượt chạy đối chứng) | `85–87/104` | `81.7–83.7%` | **78/104** *(75%)* | `1,844–1,897` | `2,815–3,275` | `llm: 78`, `rules: 26` |
| `rank` **KHÔNG** tầng 1.5 | `91/104` | `87.5%` | **28/104** *(27%)* | `94.2` | `1,693.1` | `ranker: 74`, `ranker_e: 26`, `llm: 2`, `rules: 2` |
| `rank` **CÓ** tầng 1.5 | **`92/104`** | **`88.5%`** | **23/104** *(22%)* | **`89.9`** | `1,736.8` | `ranker: 74`, **`ranker_rerank: 5`**, `ranker_e: 21`, `llm: 2`, `rules: 2` |

**Kiểm định McNemar & bóc tách từng câu khác biệt:**
- `auto` vs `rank` (không rerank): `87/104` vs `91/104` (`+7/-11`, `p = 0.4807` — chưa đủ cỡ mẫu để đạt `p < 0.05` về accuracy, nhưng `rank` vượt trội hoàn toàn về chi phí LLM và độ trễ).
- `rank` (không rerank) vs `rank` (có rerank): `91/104` vs `92/104` (`+1/-2`, `p = 1.0000`). Bóc tách 6 câu khác biệt cho thấy:
  - **5/5 câu tầng 1.5 tự quyết (`ranker_rerank`) đều ĐÚNG 100%** (0 câu sai):
    - Tiết kiệm 3 lượt gọi LLM (cả 2 bản đều đúng): `M002-1`, `M013-1`, `M028-1`.
    - **Cứu đúng 2 câu mà chính `gpt-4o-mini` ở hướng E chọn sai**: `M033-1` (*"Vũ Hoán phục vụ dưới ai?"* → `^superior_of`) và `M055-1` (*"Những người nào có cùng nơi sinh với Liên Bạt?"* → `born_in → ^born_in`).
  - **1 câu `M018-2`** (*"tran truong giang thuoc ve co quan nao?"*) sai ở bản có rerank nhưng đúng ở bản không rerank: là câu **không dấu** nên tầng 1.5 không hề chạy; đây là nhiễu ngẫu nhiên của API `gpt-4o-mini` (tương tự `auto` dao động `85` vs `87`).

---

## 4. Nhận xét, hạn chế & khuyến nghị

### 4.1. Điểm mạnh đã được chứng minh bằng số liệu
1. **Hướng B + E (`mode=rank`) vượt trội rõ rệt `mode=auto` về chi phí LLM và độ trễ**:
   - **Giảm 70.5% số lượt gọi LLM** (`78 → 23` câu).
   - **Nhanh gấp ~20 lần ở `p50`** (`~1,850 ms → ~90 ms`) và gần **2 lần ở `p95`** (`~3,000 ms → ~1,700 ms`).
   - Độ chính xác đạt **`92/104` (88.5%)** so với `auto` `85–87/104` (82–84%), tuy nhiên chênh lệch accuracy chưa đạt ý nghĩa thống kê (`p = 0.4807` ở cỡ mẫu 104 câu) — phần thắng chắc chắn nhất hiện tại là chi phí và độ trễ.
   - `path@6` đạt **`0.981–1.000`** trên hầu hết các tập test/fresh có dấu, cho thấy khâu sinh ứng viên đã phủ gần như tuyệt đối đáp án.
2. **Tầng 1.5 (`bge-reranker-v2-m3` ONNX) an toàn nhưng quy mô tác động còn nhỏ**:
   - Đạt **100% precision (5/5)** trên mọi câu tự quyết ở `multitype`, cứu 2 câu LLM làm sai, giảm thêm ~18% số lượt gọi LLM còn lại (`28 → 23`), không gây hồi quy thật nào và không làm chậm `p50`.
   - Tuy nhiên lãi ròng tổng thể chỉ là `+1` câu (`91/104 → 92/104`, McNemar `p = 1.0000`), chưa chứng minh được lợi ích thống kê; nên giữ tắt mặc định cho tới khi đo lại trên tập giữ kín mới.
   - Cổng `skip_unaccented=True`, `min_score=0.25`, trộn điểm miền logit và chốt giữ chiều vô điều kiện giải quyết các lỗi lật kèo/bão hòa trước đó.

### 4.2. Hạn chế còn tồn tại
1. **Quy mô tác động của Tầng 1.5 còn nhỏ**: Chỉ kích hoạt tự quyết trên ~10% câu có dấu (`5/52`), chưa đạt ý nghĩa thống kê McNemar (`p = 1.0`). Nếu môi trường triển khai eo hẹp RAM/ổ cứng (~570 MB model), có thể tắt `RERANK_BACKEND` mà vẫn giữ `91/104` và `p50 = 94 ms`.
2. **Điểm yếu lớn nhất của `rank` trên `multitype` là nhóm câu chiều đi ngược (`34/40` ở `rank` vs `40/40` ở `auto`)**:
   - Các câu như `M045` (*"Diễn viên nào đã đóng vai Khuê?"* → chọn nhầm `portrays` thay vì `^portrays` kéo theo `wrong_node`), `M023` (*"Ai là người sở hữu tổ chức Công ty Cổ phần Vĩnh Hoàn?"* → sinh thừa `^owns → same_group_as`), `M044` (*"nhân vật mà diễn viên X từng thể hiện"* → nhầm `performs_work_of` với `portrays`). Lưu ý chốt giữ chiều ở Tầng 1.5 cũng ngăn reranker sửa chiều của các quan hệ cùng loại hai đầu như `portrays`.
3. **Tiếng Việt không dấu**: Tầng 1.5 bỏ ngỏ hoàn toàn (nhường Tầng 1 và Hướng E/LLM); `rank` không dấu trên `multitype` vẫn đạt `46/52` (cao hơn `auto` `43/52`) nhờ Tầng 1 + Hướng E.
4. **Tập `multitype` không còn là tập giữ kín sạch**: Câu hỏi do `gpt-4o-mini` sinh từ trước, lại đã chạy qua nhiều cấu hình và mổ xẻ lỗi từng câu, nên chỉ còn dùng làm tập tham chiếu lịch sử; cần dựng tập giữ kín mới hoàn toàn trước khi chốt kiến trúc.

### 4.2b. Các sửa lỗi đúng/sai & đo lường đã cập nhật sau báo cáo `5ac541e`
- **Chốt chung `_finalize_plan` & giữ trọn ngữ nghĩa luật (`ranker.py`, `pick.py`)**: gộp ứng viên trùng chuỗi (ưu tiên bản có bộ lọc, không sinh `alternatives` bỏ lọc), hiển thị bộ lọc/giới tính trong menu Hướng E, đồng bộ `check_former_holder` / `check_negated` / `reconcile_filters` / lọc giới tính / `attribute` / `notes` cho mọi nhánh của `rank_parse`, và chặn ranker bỏ bớt bước hoặc bộ lọc của luật chắc.
- **Ứng viên dạng intent (`overview` / `attribute`) & cửa từ chối offline**: bỏ nhánh thoát sớm cứng cho `overview`/`attribute` để các câu vị trí như `M009` (*"... ở đâu?"*) và `M010` (*"Địa chỉ của Trường ...?"*) cạnh tranh công bằng với `located_in`; khi chưa bật LLM mà biên thấp hoặc có rủi ro, `rank_parse` trả `ParseError` kèm gợi ý thay vì đoán ứng viên đầu.
- **Tín hiệu chiều mở rộng**: `_direction_signal` hỗ trợ thêm từ hỏi tổ chức/công ty và địa điểm (không chỉ từ hỏi người) cho các quan hệ bất đối xứng cùng loại như `subsidiary_of`, `located_in`.
- **Sửa bộ đo offline (`retrieval.py`)**: bỏ lộ `start_types` từ chuỗi đáp án (đọc từ `nodes.jsonl` qua `--nodes` hoặc `head_types`), chấm đủ `plan@1` / `plan_auto_acc` (chuỗi + bộ lọc + giới tính + thuộc tính) và chấm riêng nhóm câu `overview`/`attribute` (`intents`).

### 4.3. Khuyến nghị bước tiếp theo
1. **Dừng tinh chỉnh vi mô trên các tập cũ**: Không sửa luật/trọng số theo các câu sai của `multitype` để tránh overfit.
2. **Dựng một tập giữ kín mới hoàn toàn** (~60–100 câu do người viết hoặc model khác hẳn `gpt-4o-mini` viết, lấy đáp án thật từ `data/`), chạy lại đúng quy trình `nlbench --modes auto,rank` (có và không có tầng 1.5) kèm kiểm định McNemar để chốt quyết định kiến trúc cuối cùng.
3. **Hướng cải thiện dài hạn (nếu cần đẩy độ chính xác vượt 95% với ít LLM)**:
   - Bật `GRAPH_DISTILL_LOG=out/distill/traces.jsonl` khi chạy thực tế (lọc bỏ các dòng `used_alternative=true` và duyệt mẫu) để chưng cất cross-encoder chuyên miền (Hướng D).
   - Chỉ khi tập giữ kín mới xác nhận lặp lại lỗi chiều đi ngược (`^portrays`, `^owns`) hoặc `located_in` cho `Organization`, mới tiến hành sửa tổng quát ở Tầng 1.

---

## 5. Cấu hình & lệnh chạy kiểm chứng nhanh

### Cấu hình `.env` (chế độ `rank` + tầng 1.5 ONNX local + LLM hướng E)
```env
NEO4J_URI=bolt://localhost:7687
NEO4J_USER=neo4j
NEO4J_PASSWORD=pocgraph123

CLOUD_BASE_URL=<endpoint OpenAI-compatible>
CLOUD_API_KEY=<api-key>
CLOUD_MODEL=gpt-4o-mini

RERANK_BACKEND=local
RERANK_MODEL=out/models/bge-reranker-v2-m3-onnx
```

### Các lệnh thường dùng (PowerShell)
```powershell
# 1. Chạy toàn bộ unit tests
.\.venv\Scripts\python.exe -m unittest discover -s src/graph/tests -t .
.\.venv\Scripts\python.exe -m unittest discover -s contract/tests -t .

# 2. Đo truy hồi offline (không cần Neo4j / LLM)
.\.venv\Scripts\python.exe -m src.graph retrieval --questions eval/graph/bench/contract/questions.yaml --split test --edges data/edges.jsonl --rerank --with-rules

# 3. Đo end-to-end nlbench (cần Neo4j đã nạp data/ và CLOUD_* trong .env)
Remove-Item Env:RERANK_BACKEND -ErrorAction SilentlyContinue
.\.venv\Scripts\python.exe -m src.graph nlbench --questions eval/graph/bench/multitype/questions.yaml --modes auto,rank --save out/reports/heldout_with_rerank

# 4. Đo đối chứng tắt tầng 1.5 và so McNemar
$env:RERANK_BACKEND="off"
.\.venv\Scripts\python.exe -m src.graph nlbench --questions eval/graph/bench/multitype/questions.yaml --modes auto,rank --save out/reports/heldout_no_rerank --baseline out/reports/heldout_with_rerank/nlbench.json
Remove-Item Env:RERANK_BACKEND -ErrorAction SilentlyContinue

# 5. Mở giao diện Streamlit (chọn chế độ "Xếp hạng + Reranker (rank)" ở thanh bên)
.\.venv\Scripts\python.exe -m streamlit run src/ui/app.py
```
