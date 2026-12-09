# Nội dung 4 slide: Graph Query hoạt động thế nào

Mỗi slide gồm phần **trên slide** (chép vào slide) và phần **lời nói** (cho người trình bày). Số đo lấy ngày 09/12/2026.

---

## Slide 1. Hỏi bằng tiếng Việt, trả lời từ đồ thị tri thức

**Trên slide**

- Dữ liệu: 12.452 thực thể (người, tổ chức, địa điểm), 14.418 quan hệ thuộc 23 loại, lưu trên Neo4j
- Bốn bước: **Câu hỏi → Kế hoạch → Cypher → Câu trả lời kèm bằng chứng**
- **LLM không viết Cypher.** LLM chỉ giúp hiểu câu hỏi khi cần

Ví dụ: *"Ai là chủ tịch tập đoàn Vingroup?"*

| Bước | Kết quả |
|---|---|
| Kế hoạch | Thực thể: tập đoàn Vingroup · Quan hệ: ai sở hữu · Lọc: chức vụ = chủ tịch |
| Cypher (rút gọn) | `MATCH (s)<-[r:owns]-(t:Person) WHERE s.node_id = $node_id AND r.key_role STARTS WITH $role RETURN t.name` |
| Trả lời | Phạm Nhật Vượng, kèm câu trích nguồn ghi chức vụ |

**Lời nói**

"Người dùng hỏi bằng tiếng Việt bình thường. Hệ thống không để AI tự trả lời từ trí nhớ, mà đổi câu hỏi thành một kế hoạch gồm ba thứ: hỏi về ai, đi theo quan hệ nào, lọc điều kiện gì. Từ kế hoạch đó, chương trình sinh truy vấn và đọc dữ liệu thật trong graph. Ở ví dụ này, hệ thống thử đọc là 'ai làm việc ở đó với chức vụ chủ tịch' trước, không có kết quả nên tự chuyển sang cách đọc 'ai sở hữu', và ghi chú rõ việc đó trên màn hình."

---

## Slide 2. Tầng rẻ làm trước, LLM chỉ vào khi chưa chắc (chế độ Cân bằng)

**Trên slide**

| Thứ tự | Tầng | Làm gì | Số câu dừng ở đây | Đúng |
|---|---|---|---|---|
| 1 | Luật + xếp hạng | Liệt kê các cách đọc hợp lệ, chấm điểm, xét graph có cạnh nào | **81%** | 92% |
| 2 | Câu ví dụ gần nhất | So với các câu đã biết cách đọc | 1% | 6/7 |
| 3 | LLM chọn | Chọn một trong các cách đọc đã liệt kê | **15%** | 65% |
| 4 | Còn lại | LLM tự lập kế hoạch, từ chối, hoặc giữ cách đọc của luật | 2% | |

- **83% câu hỏi không cần gọi LLM**
- Thời gian trả lời trung vị 29 ms; câu cần LLM khoảng 1,5 giây

**Lời nói**

"Đây là ý chính của chế độ Cân bằng. Phần lớn câu hỏi có cách hiểu rõ ràng, luật và bộ xếp hạng tự quyết được ngay. 'Đủ chắc' nghĩa là cách đọc đứng đầu hơn hẳn cách thứ hai và câu không có dấu hiệu đảo nghĩa, ví dụ phủ định. Chỉ khi chưa chắc mới hỏi LLM, và LLM được đưa sẵn các lựa chọn hợp lệ để chọn, không phải tự nghĩ ra. Tỉ lệ đúng ở tầng 3 thấp hơn vì đó là những câu khó nhất."

**Hình:** chuỗi 4 ô từ trên xuống. Sơ đồ đầy đủ [graph-query-flow.png](../assets/graph-query-flow.png) để làm slide dự phòng khi có người hỏi sâu.

---

## Slide 3. Trả lời từ dữ liệu, có bằng chứng, chưa chắc thì không đoán

**Trên slide**

| Tình huống | Hệ thống làm gì | Ví dụ |
|---|---|---|
| Trùng tên | Hỏi lại người dùng | "Nguyễn Văn Hưởng làm việc ở đâu?" |
| Graph không có cạnh cần hỏi | Suy qua chức vụ, **ghi rõ là suy luận** | "Ai là cấp dưới của Trương Gia Bình?" |
| Câu graph không trả lời được | Từ chối, nói lý do | "Ai không làm việc tại Vingroup?" |
| Mọi câu trả lời | Kèm đồ thị, câu trích nguồn, Cypher đã chạy | |

- Truy vấn **chỉ đọc**, dùng tham số
- Cạnh có độ tin cậy dưới 0,5 bị ẩn và được đếm trong ghi chú

**Lời nói**

"Dữ liệu quan hệ được model trích từ văn bản nên có thể sai. Vì vậy mỗi cạnh mang độ tin cậy và câu trích nguồn để người dùng tự kiểm. Cái gì hệ thống suy ra thì hiện riêng, không trộn với dữ liệu thật."

---

## Slide 4. Kết quả đo và việc còn lại

**Trên slide**

| Chế độ | Đúng | Trả lời sai | Từ chối hoặc hỏi lại không đúng chỗ | Câu có gọi LLM |
|---|---|---|---|---|
| Chỉ luật | 65,4% | 10,1% | 24,5% | 0% |
| Không dùng LLM | 77,1% | 7,0% | 15,9% | 0% |
| **Cân bằng** | **86,7%** | 12,1% | 1,2% | 17% |
| Chỉ LLM | 74,4% | 23,7% | 1,8% | 100% |

*497 câu, chấm đầu–cuối: đúng thực thể, quan hệ, bộ lọc và danh sách kết quả. Chưa phải tập kiểm tra giữ kín.*

- **Còn yếu:** câu không dấu (78%, có dấu 91%); câu hai bước (75%); câu ngoài phạm vi (từ chối đúng 7/12)
- **Việc tiếp theo:** thu câu hỏi thật làm tập kiểm tra; sửa lỗi thêm bộ lọc thừa và bắt nhầm tên (28 trong 66 câu sai)

**Lời nói**

"Dùng LLM cho mọi câu chỉ đúng 74%, chủ yếu vì hay đảo chiều quan hệ. Chế độ Cân bằng đúng 87% mà số lần gọi LLM chỉ bằng khoảng một phần năm. So với không dùng LLM, nó đúng thêm khoảng 10 điểm. Đổi lại, vì ít từ chối hơn nên tỉ lệ trả lời sai tăng từ 7% lên 12%. Nơi nào cần an toàn tuyệt đối thì dùng chế độ Không dùng LLM. Các số này đo trên câu hỏi do nhóm và công cụ AI soạn, phần lớn đã dùng trong lúc phát triển, nên con số trên câu hỏi người dùng thật có thể thấp hơn."

---

## Kịch bản demo

Đã chạy mỗi câu 6 lần, kết quả giống nhau.

| # | Gõ câu này | Cho thấy | Kết quả | Mất mạng |
|---|---|---|---|---|
| 1 | Ai làm việc tại Vingroup? | Trả lời nhanh, không LLM | 13 người | Chạy được |
| 2 | Ai là chủ tịch tập đoàn Vingroup? | Lọc chức vụ, cách đọc dự phòng, bằng chứng | Phạm Nhật Vượng | Chạy được |
| 3 | Nguyễn Văn Khoa trực thuộc cơ quan nào? | Tầng câu ví dụ | FPT | Chạy được |
| 4 | vu anh tu truc thuoc co quan nao | Gõ không dấu | FPT | Chạy được |
| 5 | Nơi chôn nhau cắt rốn của Phạm Nhật Vượng? | LLM hiểu thành ngữ | Hà Nội | Bị từ chối |
| 6 | Phạm Nhật Vượng đang cầm trịch những doanh nghiệp nào? | LLM hiểu cách nói đời thường | V-Green, Vingroup, Vinpearl | Bị từ chối |
| 7 | Nguyễn Văn Hưởng làm việc ở đâu? | Trùng tên thì hỏi lại | Chọn 1 trong 2 | Chạy được |
| 8 | Ai là cấp dưới của Trương Gia Bình? | Suy luận có ghi rõ | 9 người (suy luận) | Chạy được |
| 9 | Ai không làm việc tại Vingroup? | Từ chối thay vì đoán | Từ chối | Chạy được |

**Tránh khi demo** (đã thấy trả lời sai hoặc rỗng):

- "Ai là người sáng lập ra Vingroup vậy?"
- "Doanh nghiệp nào nằm dưới quyền sở hữu của Phạm Nhật Vượng?"
- Câu phủ định kiểu "… chưa bao giờ …": hệ thống chưa chặn được
- "Các cơ quan đặt trụ sở tại địa bàn Hungary…": hỏi cơ quan nhưng trả về địa danh, vì chưa lọc theo loại được hỏi

**Trước giờ trình bày**

1. `./run.sh neo4j` rồi `./run.sh ui-bg`, mở http://127.0.0.1:8501, chọn chế độ Cân bằng.
2. Kiểm tra mạng (câu 5 và 6 cần LLM).
3. Chạy thử cả 9 câu một lần để khởi động.

## Câu hỏi có thể gặp

| Câu hỏi | Trả lời ngắn |
|---|---|
| Sao không để LLM trả lời thẳng? | Câu trả lời phải lấy từ dữ liệu của mình và kiểm được. LLM chỉ giúp hiểu câu hỏi. |
| Sao không dùng LLM cho mọi câu? | Đã đo: đúng 74% so với 87%, gọi LLM nhiều hơn khoảng 5 lần. Lỗi hay gặp nhất là đảo chiều quan hệ. Model đo là gpt-4o-mini, model mạnh hơn có thể khác. |
| Không có mạng thì sao? | Chế độ Không dùng LLM vẫn đúng 77%; chưa chắc thì từ chối. |
| Có gửi dữ liệu ra ngoài không? | Khi cần LLM, câu hỏi (kèm tên trong câu) và mô tả các quan hệ được gửi cho gpt-4o-mini. |
| Dữ liệu đúng tới đâu? | Do model trích từ văn bản, chưa được duyệt toàn bộ. Vì vậy có độ tin cậy và câu trích nguồn. |
| Sao không dùng reranker? | Đã thử với model thật: tỉ lệ đúng không đổi (86,7%), tốn thêm khoảng 1 GB RAM. |
