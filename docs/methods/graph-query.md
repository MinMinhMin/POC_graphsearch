# Graph query: logic từng luồng

Tài liệu này đi theo đường một câu hỏi tiếng Việt chạy qua hệ thống, từ lúc nhận câu đến lúc trả kết quả. Mỗi luồng ghi rõ: vào bằng điều kiện gì, làm gì, ra bằng cửa nào, và vì sao thiết kế như vậy. Con số lấy từ benchmark 497 câu (chế độ Cân bằng, gpt-4o-mini) trong [báo cáo](../reports/graph-query.md); ở đây không đo lại.

![Sơ đồ luồng Graph Query, chế độ Cân bằng](../assets/graph-query-flow.png)

Điểm vào là `engine.answer` trong `src/graph/engine.py`; sơ đồ vẽ chế độ **Cân bằng**. Đọc kèm: [báo cáo kết quả đo và điểm yếu](../reports/graph-query.md), [tầng 1.5 reranker](graph-query-rerank.md), [kiến trúc mã nguồn](../../src/graph/README.md).

---

## 0. Tóm tắt trên một trang

| Luồng | Ai dùng | Vào khi | Ra |
|---|---|---|---|
| **A. Cân bằng** (`rank` + LLM) | mặc định trên UI | mọi câu | luật/xếp hạng tự quyết nếu chắc; chưa chắc mới hỏi LLM |
| **B. Không dùng LLM** (`rank`, không client) | UI, khi không có API key | mọi câu | như A nhưng chỗ cần LLM thì từ chối, không đoán |
| **C. Chỉ LLM** (`llm`) | UI, để so sánh | mọi câu | LLM lập kế hoạch cho mọi câu |
| **D. Chạy trên graph** (`engine._answer`) | sau A/B/C | đã có Plan | tìm node xuất phát → chạy Cypher → kết quả, ghi chú, suy luận |
| **E. Học từ LLM** (`qbank.observe`) | sau D | LLM đã chọn và có kết quả | lưu mẫu câu, chỉ dùng khi 2 thực thể khác nhau đồng ý |
| **F. Chuẩn bị dữ liệu** (`clean.py`) | trước khi nạp | dữ liệu thô | gộp node trùng, bỏ node rác, rồi mới nạp Neo4j |

Luồng A có các tầng, đi từ rẻ đến đắt. Câu dừng ở tầng đầu tiên đủ chắc:

```
câu hỏi
  │
  ├─ 1. Luật (rule_parse)            ── luôn chạy, cho thực thể + một kế hoạch "thô"
  ├─ 2. Sinh ứng viên + xếp hạng      ── luôn chạy
  │     ├─ luật chắc mà ranker bỏ bớt ý  → giữ kế hoạch của luật         (0,8% câu)
  │     └─ biên ≥ 0,45 và câu an toàn    → TỰ QUYẾT, 0 lần gọi LLM        (81,1% câu)
  ├─ 3. kNN câu ví dụ (qbank)         ── câu giống hẳn mẫu đã biết       (1,4% câu)
  ├─ 4. LLM CHỌN trong menu (hướng E) ── đưa ứng viên kèm câu chuẩn       (15,3% câu)
  └─ 5. LLM TỰ LẬP kế hoạch           ── tầng cuối, có ViR² + gợi ý      (0,4% câu)
        (không ra được gì → từ chối,  1,0% câu)
```

Mọi nhánh trả kế hoạch đều qua cùng một bước kiểm tra cuối (`_finalize_plan`, mục 3.10).

---

## 1. Khái niệm dùng chung

### 1.1 Plan: kết quả của bước "hiểu câu"

Mọi luồng phân tích đều trả về một `nl.Plan`. Engine chỉ đọc Plan, không đọc lại câu hỏi.

| Trường | Ý nghĩa | Ví dụ ("Ai là chủ tịch Vingroup?") |
|---|---|---|
| `entity` | tên thực thể xuất phát, như viết trong câu | `Vingroup` |
| `chain` | chuỗi quan hệ đi từ thực thể | `["^works_for"]` |
| `filters` | lọc trên thuộc tính cạnh, theo bước | `[{step: 0, attribute: role, value: "chủ tịch"}]` |
| `node_filters` | lọc trên thuộc tính node (giới tính) | `[]` |
| `intent` | `relation` / `overview` / `attribute` / `out_of_scope` | `relation` |
| `attribute` | thuộc tính cần đọc khi intent = attribute | — |
| `alternatives` | chuỗi dự phòng khi chuỗi chính không có kết quả | — |
| `route` | tầng nào đã quyết, vì sao, biên bao nhiêu | `{parser: ranker, margin: 0.8}` |
| `risks` | cảnh báo của luật: phủ định, gõ không dấu, bị động… | `[]` |

### 1.2 Ký hiệu `^` = đi ngược chiều

Cạnh trong graph có hướng: `(Người)-[works_for]->(Tổ chức)`. Câu hỏi xuất phát từ tổ chức thì phải đi ngược, viết `^works_for`.

- "Ông A làm ở đâu?" → xuất phát từ người, `works_for`.
- "Ai làm ở Vingroup?" → xuất phát từ tổ chức, `^works_for`.

Chọn sai chiều là lỗi nặng nhất của LLM (mục 5.3): kết quả vẫn ra, nhưng là câu trả lời cho một câu hỏi khác.

### 1.3 Ontology đã "đối chiếu dữ liệu"

`semantic.grounded` cắt ontology xuống còn các quan hệ và loại node **thực sự có trong Neo4j**. Ứng viên, menu cho LLM và prompt đều dựng từ bản này, nên hệ thống không đề xuất một quan hệ mà database không có.

### 1.4 Ba dạng của một câu

`vn_nlp` giữ song song: câu gốc, câu đã tách từ, câu bỏ dấu. Luật và tra tên dùng cả ba, nên "Ai la chu tich Vingroup" vẫn khớp được, nhưng bị gắn rủi ro "gõ không dấu" (vì "chu" có thể là "chủ" hoặc "chú").

### 1.5 Trạng thái trả về của engine

| status | Khi nào |
|---|---|
| `answered` | có kết quả, kể cả rỗng kèm ngữ cảnh |
| `choose` | tên khớp nhiều node, người dùng cần chọn |
| `not_found` | không tìm thấy thực thể |
| `no_info` | hỏi thuộc tính mà dữ liệu không có |
| `error` | không phân tích được câu (ParseError, OutOfScope) |

---

## 2. Luồng tổng: `engine.answer`

```
answer(câu, mode, client)
  1. parse      → Plan (luồng A, B hoặc C tuỳ mode/client)
  2. _start_node → node xuất phát (mục 6.1). Nhiều ứng viên → status "choose"
  3. theo intent:
       attribute → đọc thuộc tính (6.2)
       overview  → liệt kê quan hệ quanh node (6.3)
       relation  → chạy chuỗi trên graph (6.4)
  4. học: nếu LLM đã chọn và kết quả khớp → qbank.observe (mục 7)
  5. gắn timings, notes → trả về
```

Lỗi phân tích không làm sập: ParseError và OutOfScope thành `status: error` kèm lời giải thích để UI hiển thị.

---

## 3. Luồng A: Cân bằng (`ranker.rank_parse`)

### 3.1 Tầng 1: luật (`nl.rule_parse`)

**Làm gì:** đọc câu bằng từ điển và mẫu câu, không gọi model nào.

1. **Tìm thực thể.** Lấy cụm dài nhất trong câu khớp chỉ mục tên của graph, thử lần lượt ba mức: khớp đúng → khớp sau khi làm sạch (bỏ "tập đoàn", "công ty"…) → khớp bỏ dấu. Bỏ qua cụm trùng với từ chỉ quan hệ ("chủ tịch") và phần đuôi câu hỏi ("là ai", "ở đâu"). Không thấy thì thử khớp một phần.
2. **Tìm quan hệ.** So các cụm còn lại với từ vựng quan hệ trong lexicon. Chiều (`^` hay không) suy từ vị trí: thực thể đứng trước hay sau cụm quan hệ, câu có "ai" ở đầu hay không.
3. **Tìm bộ lọc.** Cụm chức vụ ("phó chủ tịch") chỉ thành bộ lọc khi giá trị đó **có thật** trên cạnh trong dữ liệu. Không đặt bộ lọc dựa trên từ điển suông.
4. **Kiểm tra hai thực thể.** Câu nhắc tới hai thực thể thì luật biết nó chưa đọc đủ.
5. **Gắn rủi ro.** Phủ định ("không phải"), gõ không dấu, câu bị động ("được … sở hữu"), các âm tiết dễ nhầm (thay, ba, ban, vo, nam, ma).

**Ra:**
- `OutOfScope` (ví dụ "cựu chủ tịch", vì dữ liệu không ghi quá khứ): dừng ngay, báo người dùng.
- Một Plan, có thể kèm `risks`.
- ParseError: không sao, ranker vẫn tự tìm thực thể (`nl.find_entity_span`).

**Vì sao:** luật nhanh (dưới 1 ms) và đúng chắc cho các câu mẫu quen. Nhưng luật không được quyết một mình, vì nó dễ đọc sai câu lạ. Nó là một "lá phiếu" nặng trong bước xếp hạng.

**Không có thực thể:** có LLM thì đi thẳng tầng 5 (LLM tự lập kế hoạch, `why = no_entity`); không có LLM thì báo lỗi.

### 3.2 Schema linking (`schema_linker`)

**Làm gì:** chấm điểm từng quan hệ của ontology theo độ khớp với câu (từ khóa trong lexicon, mô tả quan hệ, kiểu node đầu/cuối hợp với thực thể đã tìm). Kết quả: danh sách quan hệ xếp theo điểm.

**Dùng ở đâu:**
- Lấy top-6 làm nguồn sinh ứng viên (3.3).
- Điểm `schema` là một thành phần của điểm xếp hạng (3.4).
- Thành gợi ý "quan hệ có vẻ liên quan" trong prompt LLM ở tầng 5.

**Vì sao:** thu hẹp không gian. Ontology có hàng chục quan hệ, câu hỏi thường chỉ liên quan 2–3 quan hệ. Đo trên 312 câu dev: thêm gợi ý schema vào prompt nâng 267 → 280 câu đúng.

### 3.3 Sinh ứng viên (`generate_candidates`)

Ứng viên là các cách đọc câu có thể có. Nguồn:

| Nguồn | Sinh ra |
|---|---|
| Luật | chuỗi chính + các chuỗi dự phòng của luật |
| Intent khác | `overview` (hỏi chung), `attribute` (hỏi tuổi, giới tính…) |
| Schema linking | top-6 quan hệ thành chuỗi 1 bước, **cả hai chiều** (trừ quan hệ đối xứng) |
| Ghép 2 bước | từ top-4 bước 1, ghép thêm một bước nữa |

Ràng buộc khi ghép 2 bước (để không nổ số ứng viên vô nghĩa):
- `r → ^r` (ví dụ "đồng nghiệp": cùng làm ở một tổ chức) chỉ đi qua node trung gian là Tổ chức, Công ty, Trường, Địa điểm, Sự kiện.
- Hai quan hệ khác nhau trong một chuỗi không được là hai quan hệ cạnh tranh hay dễ nhầm với nhau, và mỗi quan hệ phải có cụm từ riêng trong câu.

Loại bỏ: chuỗi chứa quan hệ bị phủ định trong câu; chuỗi không hợp kiểu (`nl.check_chain`: kiểu node cuối bước này phải là kiểu đầu bước sau). Giữ tối đa 10 ứng viên.

### 3.4 Xếp hạng (`rank_candidates`)

Mỗi ứng viên được cộng điểm từ các tín hiệu dưới đây (thêm một điểm nhỏ theo độ dài chuỗi):

| Tín hiệu | Điểm | Ý nghĩa |
|---|---|---|
| Luật | 0,55 × (0,90 nếu là chuỗi chính của luật chắc; 0,45 nếu luật có rủi ro; 0,40 nếu là chuỗi dự phòng của luật; 0 nếu luật không đọc ra) | luật đã đọc ra chuỗi này |
| Schema | 0,75 × (0,70 × điểm schema + 0,30 × độ phủ), cộng 0,55 × điểm từ vựng của từng bước | các bước khớp từ trong câu |
| Kiểu trả lời | +0,35 / −0,45 | "ai" → cần node Người; "ở đâu" → Địa điểm |
| Chiều | khoảng ±0,5 (gồm ±0,30 và ±0,25) | vị trí thực thể so với từ quan hệ |
| Graph | +0,30 nếu node xuất phát **có** cạnh loại này; −0,35 nếu không | bằng chứng từ dữ liệu thật |

Tổng điểm qua softmax (nhiệt độ 0,30) thành xác suất. **Biên** = xác suất top-1 − top-2.

**Vì sao tín hiệu graph quan trọng:** với quan hệ ngược chiều, câu chữ thường mơ hồ ("Vingroup sở hữu…" hay "sở hữu Vingroup"), nhưng dữ liệu thì rõ: Vingroup có cạnh `owns` đi ra hay đi vào. Đây là lý do luồng A sai chiều ít hơn hẳn LLM (7/66 so với 49/127 lỗi chỉ do chiều).

### 3.5 Chốt chặn "luật chắc" (sure-rule guard)

**Vào khi:** luật chắc (có chuỗi, không rủi ro) và top-1 của ranker khác chuỗi của luật, đồng thời ranker **bỏ bớt** ý: ít bước hơn, hoặc luật có bộ lọc mà ranker không có.

**Làm:** giữ kế hoạch của luật (`route = rules, why = guard`).

**Vì sao:** ranker được quyền đổi chuỗi của luật (luật có thể đọc sai "đồng nghiệp"), nhưng không được trả lời một câu hỏi rộng hơn. "Ai là phó chủ tịch Vingroup?" mà bỏ bộ lọc thì thành "ai làm ở Vingroup", sai dù có kết quả.

**Thực tế:** 0,8% câu đi nhánh này và 0/4 câu đúng trong benchmark. Đây là một điểm yếu đã biết (xem [báo cáo](../reports/graph-query.md)).

### 3.6 Tự quyết (tầng 2)

**Vào khi:** biên ≥ 0,45 **và** câu không "nguy hiểm". Nguy hiểm = có rủi ro phủ định, gõ không dấu, bị động, âm tiết dễ nhầm, hoặc phủ định một quan hệ trong câu.

**Làm:** lấy top-1 (`parser = ranker`). Chuỗi dự phòng = ứng viên 2–3 có xác suất ≥ 0,22 và kém top-1 không quá 0,18. Nếu top-1 có bộ lọc thì **không** lấy dự phòng: lùi về một chuỗi không lọc là trả lời câu khác.

**Thực tế:** 81,1% câu dừng ở đây, đúng 91,6%, không gọi LLM.

*Reranker (chấm lại top-6 khi biên thấp) có trong code nhưng tắt mặc định, không nằm trong luồng chính; khi bật, nó bỏ qua câu không dấu.*

### 3.7 Tầng 3: kNN câu ví dụ (`qbank`)

**Ý tưởng:** câu có cùng "khung" thì cùng cách đọc. "Ai là chủ tịch [X]?" luôn là `^works_for` + lọc chức vụ, bất kể X là gì. Vậy che thực thể đi rồi tìm câu giống nhất trong ngân hàng câu đã biết đáp án.

**Vào khi (tất cả):**
- che được thực thể trong câu;
- câu không nguy hiểm;
- top-1 của ranker là intent `relation`, không có bộ lọc;
- kế hoạch của luật không có bộ lọc và không phải intent khác.

**Làm:**
1. Câu đã che → biểu diễn bằng n-gram 4 ký tự trên câu bỏ dấu, cộng đặc trưng "từ nằm bên trái hay bên phải [ENTITY]" (trọng số 2,0).
2. Lấy 5 câu gần nhất. Mỗi câu bỏ phiếu cho chuỗi của nó với trọng số = độ giống⁴ (câu rất gần nặng hơn hẳn câu xa).
3. Nhận nếu: chuỗi thắng có ≥ 90% phiếu **và** câu gần nhất cùng chuỗi có độ giống ≥ 0,6. Hoặc khớp gần như y hệt (≥ 0,96) mà đối thủ khác chuỗi kém ít nhất 0,18.
4. Từ chối nếu node xuất phát không có cạnh nào của chuỗi kNN trong khi ứng viên khác có.

**Ra:** `parser = ranker_knn`.

**Vì sao:** kNN cứu đúng những câu mà ranker do dự vì nhiễu bề mặt. Trên các câu quen nhưng viết lệch: không dấu 70 → 81%, gõ sai 62 → 76%, chèn từ thừa 56 → 70%. Trong benchmark nó chỉ nhận 1,4% câu (6/7 đúng): ngưỡng được đặt chặt có chủ ý, vì trả lời sai tệ hơn hỏi LLM.

### 3.8 Không có LLM: dừng ở đây (luồng B)

Xem mục 4.

### 3.9 Tầng 4: LLM chọn trong menu (hướng E, `pick.choose_plan`)

**Vào khi:** có LLM, và các tầng trên chưa quyết.

**Làm:**
1. Dựng menu: P1…Pk là các ứng viên hàng đầu, thêm hai lựa chọn NONE (không cái nào đúng) và OUT_OF_SCOPE.
2. Mỗi dòng menu có một **câu chuẩn** viết bằng tiếng Việt, đã điền tên thực thể, ví dụ:
   - P1: "Vingroup sở hữu những công ty nào?"
   - P2: "Những ai/cái gì sở hữu Vingroup?"
3. LLM viết lại câu hỏi bằng lời của nó trước, rồi mới chọn. Lấy logprobs để có biên tin cậy của lựa chọn.
4. Nếu LLM chọn NONE: dựng **menu đầy đủ**, gồm mọi bước 1 quan hệ có hướng và các bước ghép hợp kiểu với node xuất phát, đánh dấu bước nào node có cạnh, xếp những bước có cạnh lên đầu. Hỏi lại một lần.
5. Chọn được → `parser = ranker_e`, đánh dấu để học (mục 7). Vẫn NONE → tầng 5.

**Vì sao "chọn" thay vì "viết":** LLM giỏi so sánh hai câu tiếng Việt hơn là tự viết đúng chiều của một quan hệ kiểu `^owns`. Câu chuẩn biến bài toán chiều thành bài toán đọc hiểu. Đo trên 32 câu khó: thêm câu chuẩn và bước viết lại nâng 24 → 28 câu đúng.

**Thực tế:** 15,3% câu, đúng 64,5%. Đây là những câu khó nhất (ranker đã không chắc), nên tỷ lệ thấp hơn tầng 2 là dự kiến.

### 3.10 Tầng 5: LLM tự lập kế hoạch (`nl.llm_parse`)

**Vào khi:** không có thực thể, không có ứng viên, hoặc LLM chọn NONE hai lần.

**Prompt** (phần tĩnh đặt trước để tận dụng prompt caching):
1. Ontology đã đối chiếu dữ liệu + gợi ý bộ lọc (tĩnh).
2. Gợi ý schema linking cho câu này.
3. **Ví dụ động chọn bằng ViR²**: lấy các câu mẫu giống câu hỏi nhất, ưu tiên mẫu phủ các quan hệ khác nhau và hợp với graph.
4. Câu hỏi.

**Kiểm tra kết quả LLM** (sai thì gửi lại kèm thông báo lỗi, tối đa 1 lần):
- thực thể có trong graph (sửa được nếu LLM viết lệch tên so với câu);
- intent và chuỗi khớp nhau;
- chuỗi hợp kiểu;
- bộ lọc đúng trường, đúng bước;
- bỏ lọc giới tính nếu database không có giới tính.

Sau đó: kiểm tra "cựu …", phủ định, đối chiếu bộ lọc với dữ liệu.

**ViR² vì sao, và nói cho đúng mức:** trên 76 câu mới (trung bình 3 lần chạy), ví dụ cố định đạt 48,0%, ví dụ động theo ngữ nghĩa 58,7%, ViR² 58,0%, ViR² có thông tin graph 57,3%. Tức là **lợi đến từ việc chọn ví dụ động**, còn phần "graph-aware" của ViR² chưa cho thêm gì đo được. ViR² chỉ chạy ở tầng này, tức 0,4% câu.

### 3.11 Kiểm tra cuối (`_finalize_plan`)

Mọi nhánh (luật, ranker, kNN, LLM chọn) đều qua bước này trước khi chạy:

| Kiểm tra | Mục đích |
|---|---|
| `check_former_holder` | "cựu chủ tịch" → OutOfScope, dữ liệu không có quá khứ |
| `check_negated` | chuỗi chứa quan hệ mà câu phủ định → loại |
| `reconcile_filters` | bộ lọc phải khớp giá trị có thật trên cạnh |
| đồng bộ giới tính | "nữ chủ tịch" → node_filter gender |
| thuộc tính hiển thị | "chủ tịch Vingroup bao nhiêu tuổi" → hiện tuổi bên cạnh kết quả |
| ghi chú của luật | chuyển lời giải thích của luật sang UI |
| lọc dự phòng | bỏ chuỗi dự phòng trùng chuỗi chính, hoặc bỏ mất bộ lọc của chuỗi chính |

**Vì sao gom về một chỗ:** kế hoạch đến từ năm nguồn khác nhau. Một hàm chung đảm bảo tầng nào quyết cũng chịu cùng luật chơi, và thêm một kiểm tra mới chỉ phải sửa một chỗ.

---

## 4. Luồng B: Không dùng LLM

Cùng hàm `rank_parse`, chỉ khác `client = None`. Tầng 1–3 giống hệt luồng A. Khác ở chỗ A sẽ hỏi LLM:

| Tình huống | Luồng B làm |
|---|---|
| Không thấy thực thể / không có ứng viên | ParseError |
| Biên thấp hoặc câu nguy hiểm, kNN không nhận | Nếu luật đọc ra intent `attribute` thì giữ kế hoạch của luật, kèm ghi chú. Còn lại: **từ chối**, kèm 3 cách đọc gần nhất để người dùng hỏi lại cho rõ |

**Vì sao từ chối thay vì lấy top-1:** top-1 khi biên thấp đúng chưa tới một nửa. Một câu trả lời sai nhưng trông tự tin tệ hơn một lời "chưa chắc, ý bạn là A, B hay C?".

**Thực tế:** 77,1% đúng, so với 86,7% của Cân bằng và 65,4% nếu chỉ dùng luật.

---

## 5. Luồng C: Chỉ LLM

### 5.1 Làm gì

`nl.parse(mode="llm")` → gọi thẳng `llm_parse` (mục 3.10) cho **mọi** câu. Không có luật, không có xếp hạng, không có bằng chứng graph khi chọn chuỗi. Vẫn có kiểm tra kết quả và một lần gửi lại.

### 5.2 Vì sao vẫn giữ

Để so sánh: nó cho thấy phần luật và xếp hạng thêm được bao nhiêu. Trên benchmark: 74,4% đúng, thấp hơn Cân bằng 12 điểm, sai nhiều hơn (12,1% so với 7,0%), và mọi câu đều tốn một lần gọi API.

### 5.3 Vì sao LLM nhầm chiều quan hệ

49/127 lỗi của Chỉ LLM là lỗi **chỉ do chiều** (Cân bằng: 7/66). Ba nguyên nhân:

1. **Tên quan hệ là tiếng Anh, có hướng ngầm.** `owns` từ A đến B nghĩa là A sở hữu B. Câu "Ai là chủ sở hữu Vingroup?" có chữ "sở hữu" đứng sát "Vingroup", LLM dễ viết `owns` (Vingroup sở hữu…) thay vì `^owns`.
2. **Tiếng Việt đổi chủ thể bằng trật tự từ và từ phụ.** "Vingroup sở hữu X" và "X sở hữu Vingroup" chỉ khác vị trí; câu bị động "được … sở hữu" lật nghĩa. LLM đọc từ khóa nhiều hơn đọc cấu trúc.
3. **LLM không nhìn thấy dữ liệu.** Nó không biết Vingroup có cạnh `owns` đi ra hay đi vào. Ranker thì biết (tín hiệu graph ±0,3).

Cách hệ thống xử lý: để ranker quyết chiều bằng dữ liệu; khi cần LLM thì cho nó **chọn giữa hai câu chuẩn** đã viết rõ chiều (mục 3.9), thay vì để nó tự viết `^`.

---

## 6. Luồng D: Chạy trên graph (`engine._answer`)

### 6.1 Tìm node xuất phát (`_start_node`)

1. Tra tên theo ba mức: khớp đúng → khớp sau khi làm sạch → khớp bỏ dấu. Không có thì khớp một phần.
2. **Ưu tiên theo kiểu:** nếu bước đầu của chuỗi cần node Tổ chức thì ứng viên Tổ chức lên trước.
3. **Đồng âm:** tìm các node khác cùng tên gốc.
4. Có nhiều hơn một ứng viên hoặc có đồng âm → `status: choose`, trừ khi:
   - người dùng đã ghi rõ trong ngoặc ("Nguyễn Văn A (Hà Nội)"), hoặc
   - các node còn lại chỉ là biến thể chính tả của cùng một tên.
5. Danh sách để chọn xếp các node **có cạnh của bước đầu** lên trên.

**Vì sao không tự chọn:** dữ liệu có nhiều người trùng tên. Tự chọn sai người thì kết quả sai hoàn toàn mà người dùng không biết.

### 6.2 Hỏi thuộc tính (`_answer_attribute`)

Đọc thẳng thuộc tính của node. Tuổi tính từ năm sinh, kèm ghi chú "tính từ năm sinh". Không có dữ liệu → `no_info`, không đoán.

### 6.3 Hỏi chung (overview)

Liệt kê quan hệ quanh node, mô tả của node đặt đầu.

### 6.4 Chạy chuỗi quan hệ (`_run_plan`)

```
run_chain(plan, min_confidence = 0.5)
  │
  ├─ có kết quả ───────────────────────────────┐
  ├─ rỗng → thử lần lượt chuỗi dự phòng         │
  │          có kết quả → ghi chú "đã dùng phương án khác"
  └─ vẫn rỗng:                                   │
       ├─ có bộ lọc → gợi ý giá trị lọc có thật  │
       └─ trả kèm ngữ cảnh: 30 quan hệ quanh node│
                                                 ▼
  ghi chú cạnh bị ẩn (tin cậy < 0,5)
  suy luận cấp trên/cấp dưới nếu chuỗi là superior_of và không có bộ lọc
```

**Cypher** (`query.py`): câu truy vấn có tham số, chỉ đọc.
- Kiểu node ở từng vị trí lấy từ ontology.
- Quan hệ đối xứng đi cả hai chiều.
- Mọi cạnh trên đường phải có `max_confidence ≥ 0,5`.
- Bộ lọc áp lên đúng cạnh của bước tương ứng.
- Node đích khác node xuất phát; kết quả không trùng.
- Tối đa 50 dòng, mỗi dòng kèm tối đa 5 đường đi làm bằng chứng.

**Suy luận cấp trên/cấp dưới** (`infer.py`): dữ liệu ít khi có cạnh "là cấp trên của". Hệ thống suy ra: hai người cùng làm ở một tổ chức, chức vụ của A xếp hạng cao hơn B (bảng hạng chức vụ trong `lexicon.yaml`) → A là cấp trên của B.
- Chức vụ "cựu…" bị loại.
- Người có chức vụ không rõ hạng chỉ được liệt kê riêng, và chỉ khi người hỏi đứng đầu tổ chức.
- Kết quả suy luận để **riêng** (`result["inferred"]`), UI ghi rõ "suy luận, không phải cạnh trong dữ liệu".

**Vì sao trả ngữ cảnh khi rỗng:** "không có kết quả" không giúp gì. Ba mươi quan hệ quanh node cho người dùng thấy dữ liệu có gì để hỏi lại.

---

## 7. Luồng E: Học từ LLM (`qbank.observe`)

**Vào khi (tất cả):**
- tầng quyết là LLM chọn (`route.learn` bật);
- biên logprobs của lựa chọn ≥ 0,5;
- có kết quả, không phải dùng chuỗi dự phòng;
- chuỗi đã chạy đúng là chuỗi LLM chọn.

**Làm:** lưu câu đã che thực thể + chuỗi vào hàng chờ. Mẫu chỉ vào ngân hàng chính của kNN khi **2 thực thể khác nhau** cho cùng câu-khung → cùng chuỗi.

**Vì sao chờ đồng thuận:** một lần LLM chọn đúng có thể là may. Hai thực thể khác nhau cùng một cách đọc thì khả năng cao là khung câu thật sự mang nghĩa đó. Nhờ vậy câu lạ hôm nay hỏi LLM, ngày mai kNN tự trả lời được.

---

## 8. Luồng F: Chuẩn bị dữ liệu (`clean.py`)

Chạy một lần trước khi nạp Neo4j. Graph sạch thì mọi luồng trên mới chạy đúng: tra tên ít đồng âm giả, tín hiệu graph ở 3.4 không bị nhiễu.

| Bước | Làm gì | Ví dụ |
|---|---|---|
| Bỏ node loại Other | node không xếp được loại | — |
| Bỏ mảnh địa danh | node địa điểm chỉ là một mảnh của địa danh khác | — |
| Bỏ tên chung chung | tên chỉ có đúng một danh từ chung | "tỉnh", "công ty", "tập đoàn" đứng một mình |
| Không phải người | node Người thực ra là công ty (ghi tay sau khi đọc câu bằng chứng) | "Hòa Phát" |
| Tách | thành viên mang cụm đổi danh tính thì tách khỏi nhóm gộp | "… Việt Nam Cộng hòa" |
| Gộp | theo danh sách, từ đồng nghĩa, cùng tên + cùng cấp cha | "TP HCM" → "Thành phố Hồ Chí Minh"; "Tập đoàn Vingroup" → "Vingroup" |
| Bỏ vòng tự thân | cạnh từ node về chính nó | — |
| Bỏ bí danh nước ngoài | tên phiên âm trùng lặp | — |

**Phạm vi, nói rõ:** **không bao giờ gộp node Người theo tên.** Hai người trùng tên là chuyện thường; gộp nhầm thì sai không sửa được. Gộp người để cho tầng đồng âm (6.1) hỏi người dùng. Mọi luật nằm trong `clean_rules.yaml`, sửa không cần đụng code.

**Hiệu quả (lần chạy 09/12):**
- Địa điểm: 1.733 nhóm trùng gộp còn 134.
- Tổ chức: 1.248 → 55.
- 226 node được tách; 150 bí danh bị bỏ.
- 11 cạnh bị bỏ (4 mảnh địa danh, 5 không phải người, 2 vòng tự thân).
- Danh sách tay: 160 địa danh, 57 tổ chức, 7 nhóm đồng nghĩa.

Sau khi làm sạch: chỉ nạp node có cạnh, rồi `semantic.grounded` dựng ontology đối chiếu dữ liệu (mục 1.3).

---

## 9. Ví dụ đi qua từng luồng

Các ví dụ dưới đây đi theo logic của code để minh họa. Tầng quyết thực tế của từng câu phụ thuộc dữ liệu đang nạp; chưa chạy lại trên database hiện tại.

**"Ai là phó chủ tịch Vingroup?"**
1. Luật: thực thể Vingroup; "phó chủ tịch" là giá trị chức vụ có thật → `^works_for` + lọc role. Không rủi ro → luật chắc.
2. Ranker: ứng viên của luật được +0,90; Vingroup có cạnh `works_for` đi vào → +0,30. Biên lớn.
3. Tự quyết ở tầng 2. Nếu ranker lỡ chọn `^works_for` không lọc, chốt chặn 3.5 giữ kế hoạch của luật.
4. Chạy Cypher có lọc role; rỗng thì gợi ý các chức vụ có thật ở Vingroup.

**"Ai là chủ sở hữu Vingroup?"**
1. Luật đọc được `owns`, nhưng chiều mơ hồ.
2. Ranker: hai ứng viên `owns` và `^owns`. Tín hiệu kiểu trả lời ("ai" → cần Người hoặc Tổ chức đứng ở đầu cạnh) và tín hiệu graph (Vingroup có cạnh `owns` đi vào hay không) tách hai ứng viên.
3. Biên đủ → tự quyết. Biên thấp → LLM chọn giữa "Vingroup sở hữu những gì?" và "Ai sở hữu Vingroup?".

**"Ai la chu tich Vingroup"** (không dấu)
1. Luật khớp được nhờ dạng bỏ dấu, nhưng gắn rủi ro "gõ không dấu" → câu nguy hiểm, không tự quyết.
2. kNN không nhận vì câu nguy hiểm.
3. Cân bằng: LLM chọn trong menu. Không dùng LLM: từ chối, kèm 3 cách đọc gần nhất.

**"Cựu chủ tịch Vingroup là ai?"**
1. Luật thấy "cựu" + chức vụ → OutOfScope.
2. Dừng ngay, báo câu hỏi nói chức vụ đã thôi mà graph chưa lọc theo thời gian (start_date, end_date). Không gọi LLM.

---

## 10. Giới hạn chính

Chi tiết trong [báo cáo](../reports/graph-query.md). Tóm tắt những điểm liên quan trực tiếp đến logic trên:

- **Chốt chặn luật** (3.5) giữ đúng ý nhưng 0/4 câu đúng trong benchmark: luật chắc mà vẫn đọc sai thì không tầng nào sửa lại.
- **LLM chọn** (3.9) chỉ đúng 64,5% trên các câu ranker không chắc. Khi menu không chứa cách đọc đúng, menu đầy đủ giúp được một phần.
- **ViR²** (3.10) chưa chứng minh được phần "graph-aware"; lợi đến từ ví dụ động.
- **kNN** (3.7) phụ thuộc ngân hàng câu: khung câu chưa từng gặp thì không giúp gì.
- **Ngưỡng** (0,45 biên; 0,9 / 0,6 của kNN) chỉnh trên một bộ dữ liệu; đổi dữ liệu có thể cần chỉnh lại.
- **Đồng âm người**: hệ thống hỏi lại chứ không tự phân biệt, vì dữ liệu không đủ thông tin để phân biệt chắc.
- **Độ trễ**: trung vị 29 ms, nhưng p95 là 1,8 s do các câu phải gọi LLM (19,5 lần gọi trên 100 câu).
