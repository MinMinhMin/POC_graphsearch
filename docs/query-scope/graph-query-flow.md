# Luồng hoạt động của Graph Query

Câu hỏi tiếng Việt được chuyển thành một **kế hoạch** (thực thể, chuỗi quan hệ, bộ lọc). Cypher được sinh từ kế hoạch đó và chạy chỉ đọc trên Neo4j. LLM không viết Cypher, chỉ giúp hiểu câu hỏi.

![Sơ đồ luồng Graph Query](graph-query-flow.png)

Điểm vào: `engine.answer` trong `src/graph/engine.py`. Sơ đồ mô tả chế độ **Cân bằng**.

## 1. Hiểu câu hỏi

Đi lần lượt từ trên xuống, tầng nào đủ chắc thì dừng (`ranker.rank_parse`).

| Tầng | Làm gì | Dừng ở đây khi | Gọi LLM |
|---|---|---|---|
| Bộ luật | Tìm tên thực thể có trong graph, đề xuất cách đọc | Câu ngoài phạm vi thì từ chối | Không |
| Xếp hạng | Chấm mọi chuỗi quan hệ hợp kiểu, có xét node đó có cạnh nào | Biên ≥ 0,45 và câu không có rủi ro đảo nghĩa | Không |
| Reranker (tùy chọn) | Model chấm lại 6 cách đọc đầu; chỉ câu có dấu, chỉ khi cấu hình `RERANK_*` | Biên mới ≥ 0,60 và an toàn | Không |
| Câu ví dụ gần nhất | So câu đã che tên với ngân hàng câu đã biết (5 câu gần nhất) | ≥ 90% phiếu và độ giống ≥ 0,6, hoặc gần như trùng một câu đã biết | Không |
| LLM chọn cách đọc | Chọn trong danh sách ứng viên; không chọn được thì mở danh sách đầy đủ | LLM chọn được | Có |
| LLM tự lập kế hoạch | Phương án cuối, và cho câu không tìm ra tên | Luôn là tầng cuối | Có |

Các chốt an toàn:

- **Rủi ro đảo nghĩa** (phủ định, từ không dấu nhiều nghĩa): xếp hạng và ngân hàng ví dụ không được tự quyết.
- **Luật đã đọc rõ nhiều ý hơn** (thêm một bước hoặc một bộ lọc) so với cách xếp đầu: giữ cách của luật.
- **Không bật LLM mà chưa chắc:** từ chối và gợi ý các cách hiểu gần nhất, không đoán.
- Kế hoạch được kiểm lại trước khi chạy (chức vụ đã thôi, quan hệ bị phủ định, bộ lọc).

## 2. Chạy trên graph

Không gọi LLM.

1. **Tìm node xuất phát** theo tên. Trùng tên thì hỏi lại người dùng; không thấy thì báo.
2. **Câu hỏi thuộc tính** (năm sinh, tuổi…): đọc từ node rồi trả luôn. Graph không có thì nói không có.
3. **Câu hỏi chung** ("X là ai?"): lấy các quan hệ quanh node.
4. **Câu hỏi quan hệ:** sinh Cypher có tham số (`query.py`), bỏ cạnh có độ tin cậy dưới 0,5 và ghi số kết quả bị ẩn.
5. **Kết quả rỗng:** thử cách đọc dự phòng; vẫn rỗng thì kèm các quan hệ quanh node để người dùng thấy graph có gì.
6. **Cấp trên / cấp dưới:** suy thêm qua chức vụ ở cùng tổ chức (`infer.py`). Phần này hiện riêng, ghi rõ là suy luận.

## 3. Trả lời

Giao diện hiện kết quả, đồ thị nút–cạnh, nguồn trích của cạnh, câu Cypher đã chạy, tầng đã hiểu câu hỏi và thời gian từng bước.

## 4. Học dần

Một mẫu câu được thêm vào ngân hàng ví dụ khi: LLM chọn với độ chắc cao, truy vấn có kết quả, và ít nhất 2 thực thể khác nhau cho cùng một cách đọc (`qbank.py`). Lần sau câu tương tự không cần gọi LLM.

## Ba chế độ trên giao diện

| Chế độ | Luồng |
|---|---|
| Cân bằng | Toàn bộ sơ đồ |
| Không dùng LLM | Dừng trước hai tầng LLM; chưa chắc thì từ chối |
| Chỉ LLM | LLM lập kế hoạch cho mọi câu (để so sánh), rồi chạy phần 2 |

Số node và quan hệ trong sơ đồ lấy từ Neo4j ngày 09/12/2026.
