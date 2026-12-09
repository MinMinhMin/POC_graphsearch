# Báo cáo POC: Hỏi đáp tiếng Việt trên đồ thị tri thức People & Lifestyle

Ngày 09/12/2026. Phạm vi: phần truy vấn (Graph Query), từ câu hỏi đến câu trả lời. Phần xây dựng dữ liệu không nằm trong báo cáo này.

## 1. Tóm tắt

- Người dùng hỏi bằng tiếng Việt, hệ thống đổi câu hỏi thành kế hoạch truy vấn và trả lời từ dữ liệu trong Neo4j, kèm bằng chứng. **LLM không viết Cypher và không trả lời từ trí nhớ.**
- Chế độ **Cân bằng** đúng **86,7%** trên 497 câu, chấm đầu–cuối. Dùng LLM cho mọi câu đúng 74,4%; không dùng LLM đúng 77,1%.
- **83%** số câu không cần gọi LLM. Thời gian trả lời trung vị 29 ms; p95 khoảng 1,8 giây.
- Đổi lại, Cân bằng trả lời sai nhiều hơn chế độ không dùng LLM (12,1% so với 7,0%) vì ít từ chối hơn.
- Các bộ câu hỏi **không phải tập kiểm tra giữ kín**, nên chưa thể coi đây là độ chính xác trên câu hỏi của người dùng thật.

## 2. Hệ thống

**Dữ liệu** (Neo4j, bản đã làm sạch): 12.452 thực thể (5.737 người, 4.219 tổ chức, 2.496 địa điểm), 14.418 quan hệ thuộc 23 loại. Quan hệ do model trích từ văn bản; mỗi cạnh có độ tin cậy và câu trích nguồn.

**Bốn bước:** câu hỏi → kế hoạch (thực thể, chuỗi quan hệ, bộ lọc) → Cypher có tham số, chỉ đọc → câu trả lời.

![Sơ đồ luồng Graph Query](../assets/graph-query-flow.png)

## 3. Chế độ Cân bằng làm gì

"Cân bằng" là chế độ mặc định trên giao diện. Nó cân giữa **tốc độ, chi phí** và **khả năng hiểu câu**: cách rẻ làm trước, LLM chỉ được gọi khi cách rẻ chưa chắc.

### 3.1. Trình tự xử lý một câu hỏi

1. **Đọc câu.** Bộ luật tìm tên thực thể có trong graph và đề xuất cách đọc.
2. **Xếp hạng.** Hệ thống liệt kê mọi chuỗi quan hệ hợp với loại thực thể, chấm điểm từng chuỗi, có xét thực thể đó thật sự có cạnh nào.
3. **Tự quyết nếu đủ chắc.** Đủ chắc nghĩa là xác suất của cách đọc đầu hơn cách thứ hai từ 0,45 trở lên, và câu không có dấu hiệu đảo nghĩa (phủ định, từ không dấu nhiều nghĩa).
4. **Hỏi ngân hàng câu ví dụ.** Câu được che tên rồi so với 5 câu giống nhất đã biết cách đọc. Nhận khi ít nhất 90% phiếu cùng một cách đọc và độ giống từ 0,6, hoặc câu gần như trùng một câu đã biết.
5. **LLM chọn cách đọc.** LLM (gpt-4o-mini) nhận câu hỏi và danh sách cách đọc hợp lệ, mỗi cách kèm một câu diễn giải. Nó diễn đạt lại ý câu hỏi rồi chọn một cách, hoặc báo không có cách nào đúng. Khi đó hệ thống đưa danh sách đầy đủ hơn để chọn lại.
6. **LLM tự lập kế hoạch.** Phương án cuối, kể cả khi không tìm ra tên trong câu.
7. **Kiểm lại kế hoạch** (chức vụ đã thôi, quan hệ bị phủ định, bộ lọc) rồi chạy.

Một mẫu câu mới được thêm vào ngân hàng ví dụ khi LLM chọn với độ chắc cao, truy vấn có kết quả, và ít nhất 2 thực thể khác nhau cho cùng một cách đọc. Các phép đo trong báo cáo tắt phần học này.

### 3.2. Sau khi có kế hoạch (giống nhau ở mọi chế độ)

| Tình huống | Hệ thống làm gì |
|---|---|
| Trùng tên | Hỏi lại người dùng chọn thực thể |
| Hỏi thuộc tính (năm sinh, tuổi…) | Đọc từ node; không có thì nói không có |
| Hỏi quan hệ | Chạy Cypher; ẩn cạnh có độ tin cậy dưới 0,5 và ghi số bị ẩn |
| Kết quả rỗng | Thử cách đọc dự phòng; vẫn rỗng thì cho xem các quan hệ quanh thực thể |
| Hỏi cấp trên, cấp dưới | Suy thêm qua chức vụ ở cùng tổ chức, hiện riêng và ghi là suy luận |

### 3.3. Ví dụ

| Câu hỏi | Tầng quyết định | Kết quả | LLM |
|---|---|---|---|
| Ai làm việc tại Vingroup? | Xếp hạng | 13 người | Không |
| «Người A» trực thuộc cơ quan nào? | Câu ví dụ | 1 tổ chức | Không |
| Nơi chôn nhau cắt rốn của «Người B»? | LLM chọn | Nơi sinh | 1 lượt |
| Ai không làm việc tại Vingroup? | Chốt phủ định | Từ chối, nói lý do | Có gọi, rồi từ chối |

### 3.4. Mỗi tầng giải quyết bao nhiêu câu

Đo trên 497 câu ở chế độ Cân bằng.

| Tầng quyết định | Số câu | Tỉ lệ | Đúng | Thời gian trung vị |
|---|---|---|---|---|
| Xếp hạng tự quyết | 403 | 81,1% | 91,6% | 27 ms |
| LLM chọn cách đọc | 76 | 15,3% | 64,5% | 1,5 s |
| Câu ví dụ gần nhất | 7 | 1,4% | 6/7 | 31 ms |
| Từ chối, không lập kế hoạch | 5 | 1,0% | 5/5 | 2,7 s |
| Giữ cách đọc của luật | 4 | 0,8% | 0/4 | 77 ms |
| LLM tự lập kế hoạch | 2 | 0,4% | 2/2 | 4,2 s |

Tầng LLM chọn đúng thấp hơn vì nó nhận những câu khó nhất. "Giữ cách đọc của luật" là chốt dùng khi cách xếp đầu bỏ mất ý mà luật đã đọc được; cả 4 câu rơi vào đây đều sai nên cần xem lại.

### 3.5. Khác hai chế độ còn lại

| Chế độ | Cách hiểu câu | Khi chưa chắc |
|---|---|---|
| Cân bằng | Bước 1 đến 7 | Hỏi LLM |
| Không dùng LLM | Bước 1 đến 4 | Từ chối, gợi ý các cách hiểu gần nhất |
| Chỉ LLM | LLM lập kế hoạch cho mọi câu | Theo LLM |

## 4. Kết quả đánh giá

### 4.1. Cách đo

- **Chấm đầu–cuối:** câu được tính đúng khi đúng thực thể, đúng chuỗi quan hệ, đúng bộ lọc và đúng danh sách kết quả; câu ngoài phạm vi phải bị từ chối.
- **497 câu** từ 5 bộ. Đã bỏ 47 câu: 23 câu dự án đã đánh dấu loại và 24 câu có đáp án nhắc tới thực thể không còn trong dữ liệu đã làm sạch.
- Mỗi cấu hình chạy **một lượt**, không ghi vào ngân hàng ví dụ, reranker tắt (trừ dòng ghi rõ). LLM: gpt-4o-mini.
- Chưa đo được việc hỏi lại khi trùng tên: không còn câu loại này trong 497 câu.

### 4.2. So sánh các chế độ

| Chế độ | Đúng | Trả lời sai | Từ chối hoặc hỏi lại không đúng chỗ | Lượt gọi LLM / 100 câu | Trung vị | p95 |
|---|---|---|---|---|---|---|
| Chỉ luật (để đối chiếu) | 65,4% | 10,1% | 24,5% | 0 | 22 ms | 115 ms |
| Không dùng LLM | 77,1% | 7,0% | 15,9% | 0 | 35 ms | 71 ms |
| **Cân bằng** | **86,7%** | **12,1%** | **1,2%** | **19,5** | **29 ms** | **1,8 s** |
| Chỉ LLM | 74,4% | 23,7% | 1,8% | 103,8 | 1,4 s | 2,1 s |

- Cân bằng so với Không dùng LLM: thêm 50 câu đúng, mất 2 câu.
- Cân bằng so với Chỉ LLM: thêm 86 câu đúng, mất 25 câu; số lượt gọi LLM bằng khoảng một phần năm.
- Cả hai chênh lệch đều có ý nghĩa thống kê (McNemar, p < 0,001).

### 4.3. Theo bộ câu hỏi

| Bộ | Số câu | Chỉ luật | Không LLM | Cân bằng | Chỉ LLM | Ghi chú |
|---|---|---|---|---|---|---|
| diverse200 | 200 | 71,5% | 83,0% | 90,0% | 80,0% | Soạn thêm đêm 08/12; đáp án lấy từ Neo4j, chưa ghi nhận người duyệt |
| dev_free | 93 | 46,2% | 64,5% | 80,6% | 61,3% | Đã dùng để chỉnh ngưỡng |
| multitype | 84 | 52,4% | 70,2% | 83,3% | 66,7% | Đã chạy và mổ lỗi trước đây |
| fresh_r2 | 50 | 76,0% | 90,0% | 92,0% | 88,0% | Đã chạy và mổ lỗi trước đây |
| fresh_r3 | 70 | 81,4% | 75,7% | 85,7% | 75,7% | Đã chạy và mổ lỗi trước đây |

Trong diverse200, 37 trên 185 khung câu trùng với ngân hàng ví dụ, có lợi cho tầng câu ví dụ.

### 4.4. Theo loại câu (chế độ Cân bằng)

| Loại | Số câu | Đúng |
|---|---|---|
| Có dấu | 175 | 90,9% |
| Diễn đạt khác | 119 | 91,6% |
| Không dấu | 165 | 77,6% |
| Một bước quan hệ | 439 | 88,8% |
| Hai bước quan hệ | 40 | 75,0% |
| Đáp án rỗng | 29 | 75,9% |
| Ngoài phạm vi (phải từ chối) | 12 | 58,3% |

Ở câu ngoài phạm vi, Chỉ LLM làm tốt hơn (83,3%), Không dùng LLM đạt 75,0%.

### 4.5. Lỗi còn lại

| Loại lỗi | Cân bằng (66 câu sai) | Chỉ LLM (127 câu sai) |
|---|---|---|
| Sai chuỗi quan hệ | 23 | 84 |
| – trong đó chỉ đảo chiều | 7 | 49 |
| Sai bộ lọc (thường là thêm lọc chức vụ thừa) | 18 | 20 |
| Bắt nhầm thực thể | 10 | 9 |
| Thừa hoặc thiếu kết quả | 8 | 8 |
| Ngoài phạm vi mà vẫn trả lời | 5 | 2 |
| Khác (không phân tích được, hỏi lại thừa) | 2 | 4 |

Khoảng cách giữa hai chế độ chủ yếu nằm ở **chiều quan hệ** (ví dụ "ai là cha của X" và "X là cha của ai"). Ở Cân bằng, phần lớn câu được luật và bộ xếp hạng quyết định, ít đảo chiều hơn.

Ví dụ lỗi của Cân bằng: câu "chưa bao giờ hợp tác cùng…" không được nhận là phủ định; câu "Diễn viên nào đã đóng vai…" bắt chữ "viên" làm tên.

### 4.6. Hai thành phần đã đánh giá riêng

**Câu ví dụ gần nhất.** Đo ngày 08/12, không LLM, chỉ chấm chuỗi quan hệ, trên 286 cách nói đã có trong ngân hàng nay thêm nhiễu (nên có lợi cho thành phần này):

| Dạng câu | Không có | Có |
|---|---|---|
| Bỏ dấu | 70% | 81% |
| Gõ sai một chữ | 62% | 76% |
| Thêm từ đệm | 56% | 70% |
| Không dấu kèm viết tắt | 69% | 80% |

Với cách nói mới, thành phần này gần như không giúp.

**Reranker** (bge-reranker-v2-m3 chạy trên máy): **không đưa vào cấu hình đề xuất.**

| Cân bằng | Đúng | Lượt gọi LLM / 100 câu | Trung vị |
|---|---|---|---|
| Không reranker | 86,7% | 19,5 | 29 ms |
| Có reranker | 86,7% | 17,9 | 36 ms |

Nó sửa được 2 câu và làm hỏng 2 câu, tốn thêm khoảng 1 GB RAM.

### 4.7. Kiểm thử mã

644 test đạt, 33 test bỏ qua (chạy tối 08/12; mã trong `src/` không đổi từ đó).

## 5. Hạn chế

- **Chưa có tập giữ kín.** Câu hỏi do nhóm và công cụ AI soạn; 297 trong 497 câu đã dùng khi phát triển.
- **Một lượt đo mỗi cấu hình.** LLM trả lời không hoàn toàn ổn định, chênh một đến hai điểm có thể là dao động.
- **Chỉ so với một model nhỏ.** Model mạnh hơn có thể làm Chỉ LLM tốt hơn.
- **Chất lượng dữ liệu.** Đáp án tính trên chính graph, nên số đo không nói quan hệ trong graph đúng hay sai ngoài đời.
- **Câu hỏi bị giới hạn** ở quan hệ và thuộc tính có trong graph; chưa lọc theo thời gian; có câu hỏi "cơ quan nào" nhưng kết quả gồm cả địa danh.
- **Dữ liệu gửi ra ngoài.** Khi cần LLM, câu hỏi (kèm tên trong câu) được gửi tới dịch vụ bên ngoài.

## 6. Đề xuất việc tiếp theo

1. Thu câu hỏi thật từ người dùng, giữ riêng làm tập kiểm tra.
2. Sửa lỗi thêm bộ lọc thừa và bắt nhầm thực thể (28 trong 66 câu sai).
3. Xem lại chốt "giữ cách đọc của luật" (4/4 sai).
4. Chặn thêm các dạng phủ định và câu ngoài phạm vi.
5. Duyệt chất lượng cạnh trên một mẫu đủ lớn.
6. Khi đã có dữ liệu câu hỏi thật: cân nhắc huấn luyện một bộ chấm cách đọc thay cho phần lớn luật.

## Phụ lục: chạy lại số đo

```bash
./run.sh neo4j
PYTHONPATH=. PYTHONUTF8=1 .venv/bin/python eval/graph/bench/report_eval.py rules,no_llm,balanced,balanced_rr,llm
```

Kết quả từng câu ghi ở `out/reports/report_eval.json`. Hai bộ `dev_free` và `diverse200` nằm trong `out/` (không có trong git) nên chỉ chạy lại được trên máy này.
