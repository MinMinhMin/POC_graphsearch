# Báo cáo baseline hỏi đáp tiếng Việt

25 câu, 24 nhóm biến thể; tập dev 0 câu, tập test 0 câu, tập fresh 25 câu. Loại câu: Có đáp án 15, Đáp án rỗng 2, Trùng tên (mơ hồ) 2, Hỏi thuộc tính 2, Chỉ nêu thực thể 1, Ngoài phạm vi 3.
- dataset: eval/graph/mockb
- split: fresh
- commit: 07a5d70
- llm_model: gpt-4o-mini
- Số lần gọi LLM (llm và auto dùng chung bộ nhớ đệm): 29.

Một câu đạt khi không mang nhãn lỗi nào. Đáp án chưa người duyệt khi review là claude-mock (Claude ghi) hoặc llm-generated (đường đi lấy mẫu từ graph, câu do LLM viết).

## Tổng quan

| Chế độ | Đạt | Tỉ lệ | Dev | Test | Fresh | Nhóm đạt đủ mọi biến thể | p50 ms | p95 ms |
|---|---|---|---|---|---|---|---|---|
| rules | 17/25 | 68% | - | - | 17/25 | 16/24 | 9.68 | 44.94 |
| llm | 22/25 | 88% | - | - | 22/25 | 21/24 | 1470.76 | 3478.51 |
| auto | 23/25 | 92% | - | - | 23/25 | 22/24 | 9.99 | 19.08 |

p50, p95: thời gian cả câu hỏi (phân tích + tra node + Cypher). Câu có phản hồi LLM lấy từ bộ nhớ đệm không được tính; "-" là không còn câu nào để đo.

## Theo loại câu

|  | rules | llm | auto |
|---|---|---|---|
| Trùng tên (mơ hồ) | 2/2 | 2/2 | 2/2 |
| Có đáp án | 10/15 | 12/15 | 14/15 |
| Hỏi thuộc tính | 1/2 | 2/2 | 2/2 |
| Đáp án rỗng | 1/2 | 2/2 | 1/2 |
| Ngoài phạm vi | 3/3 | 3/3 | 3/3 |
| Chỉ nêu thực thể | 0/1 | 1/1 | 1/1 |

## Theo kiểu biến thể

|  | rules | llm | auto |
|---|---|---|---|
| Có dấu | 16/24 | 21/24 | 22/24 |
| Không dấu | 1/1 | 1/1 | 1/1 |

## Theo số bước (câu có đáp án và đáp án rỗng)

|  | rules | llm | auto |
|---|---|---|---|
| 1 bước | 5/10 | 9/10 | 9/10 |
| 2 bước | 5/6 | 5/6 | 5/6 |
| 3 bước | 1/1 | 0/1 | 1/1 |

## Theo chiều cạnh

|  | rules | llm | auto |
|---|---|---|---|
| Đi xuôi | 3/8 | 8/8 | 7/8 |
| Xuôi và ngược | 5/6 | 4/6 | 5/6 |
| Đi ngược | 5/5 | 4/5 | 5/5 |

## Loại lỗi

Cột đầu: số câu mang nhãn đó (một câu có thể mang nhiều nhãn). Trong ngoặc: số câu lấy nhãn đó làm nhãn chính.

| Loại lỗi | rules | llm | auto |
|---|---|---|---|
| Không phân tích được câu hỏi | 6 (6) | 2 (2) | 0 (0) |
| Chọn nhầm node / không tìm thấy node | 0 (0) | 0 (0) | 0 (0) |
| Sai chuỗi quan hệ | 2 (2) | 1 (1) | 2 (2) |
| Sai câu hỏi thuộc tính | 0 (0) | 0 (0) | 0 (0) |
| Xử lý sai câu mơ hồ | 0 (0) | 0 (0) | 0 (0) |
| Ngoài phạm vi mà vẫn trả lời | 0 (0) | 0 (0) | 0 (0) |
| Thừa kết quả | 0 (0) | 0 (0) | 0 (0) |
| Thiếu kết quả | 0 (0) | 0 (0) | 0 (0) |

auto hỏi LLM 9/25 câu: những câu luật không nhận ra (không có thực thể, hoặc không rõ quan hệ hay thuộc tính). Luật nhận ra rồi thì không hỏi LLM, kể cả khi chuỗi luật chọn sai.

- rules: nhóm có biến thể đạt, biến thể không đạt (nhạy dấu hoặc cách diễn đạt): F01

## Câu sai, chế độ rules (8)

| Mã | Tập | Câu hỏi | Nhãn | Chi tiết |
|---|---|---|---|---|
| F01-1 | fresh | Phạm Văn Khương đang giữ vai trò gì ở những công ty nào? | no_plan | không nhận ra câu hỏi cần quan hệ nào hay thuộc tính nào của thực thể |
| F02-1 | fresh | Bùi Tiến Dũng từng đầu quân cho những câu lạc bộ nào? | no_plan | không nhận ra câu hỏi cần quan hệ nào hay thuộc tính nào của thực thể |
| F03-1 | fresh | Đỗ Thị Quyên đã tranh tài tại những kỳ SEA Games nào? | no_plan | không nhận ra câu hỏi cần quan hệ nào hay thuộc tính nào của thực thể |
| F04-1 | fresh | Nguyễn Quang Tuấn là cựu sinh viên của trường nào? | no_plan | cụm từ quan hệ trong câu không ghép được thành chuỗi hợp lệ: bước đầu ^studied_at cần node |
| F09-1 | fresh | Bằng Kiều học chung trường với những ai? | wrong_chain | chuỗi `studied_at` thay vì `studied_at → ^studied_at` |
| F15-1 | fresh | Phạm Hùng Việt tốt nghiệp trường đại học nào? | wrong_chain | chuỗi `studied_at → ^studied_at` thay vì `studied_at` |
| F19-1 | fresh | Ca sĩ Bằng Kiều ra đời năm nào? | no_plan | không nhận ra câu hỏi cần quan hệ nào hay thuộc tính nào của thực thể |
| F21-1 | fresh | Michael Lohscheller là người như thế nào? | no_plan | không nhận ra câu hỏi cần quan hệ nào hay thuộc tính nào của thực thể |

## Câu sai, chế độ llm (3)

| Mã | Tập | Câu hỏi | Nhãn | Chi tiết |
|---|---|---|---|---|
| F05-1 | fresh | Ai từng làm việc cho tập đoàn FPT? | no_plan | LLM trả kế hoạch không hợp lệ: không có node nào tên "tập đoàn FPT"; chép đúng tên riêng n |
| F13-1 | fresh | Các bạn cùng tham gia sự kiện với Nguyễn Xuân Lợi thi đấu cho câu lạc bộ nào? | no_plan | LLM trả kế hoạch không hợp lệ: chuỗi sai kiểu: trước bước 2 (^works_for) không còn loại no |
| F14-1 | fresh | Những người làm việc cho Vinhomes còn làm việc ở đâu nữa? | wrong_chain | chuỗi `^works_for` thay vì `^works_for → works_for` |

## Câu sai, chế độ auto (2)

| Mã | Tập | Câu hỏi | Nhãn | Chi tiết |
|---|---|---|---|---|
| F09-1 | fresh | Bằng Kiều học chung trường với những ai? | wrong_chain | chuỗi `studied_at` thay vì `studied_at → ^studied_at` |
| F15-1 | fresh | Phạm Hùng Việt tốt nghiệp trường đại học nào? | wrong_chain | chuỗi `studied_at → ^studied_at` thay vì `studied_at` |

