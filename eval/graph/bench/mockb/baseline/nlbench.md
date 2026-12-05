# Báo cáo baseline hỏi đáp tiếng Việt

120 câu, 80 nhóm biến thể; tập dev 46 câu, tập test 49 câu, tập fresh 25 câu. Loại câu: Có đáp án 77, Đáp án rỗng 9, Trùng tên (mơ hồ) 10, Hỏi thuộc tính 10, Chỉ nêu thực thể 5, Ngoài phạm vi 9.
- dataset: eval/graph/mockb
- split: all
- commit: 07a5d70
- llm_model: gpt-4o-mini
- Số lần gọi LLM (llm và auto dùng chung bộ nhớ đệm): 137.

Một câu đạt khi không mang nhãn lỗi nào. Đáp án chưa người duyệt khi review là claude-mock (Claude ghi) hoặc llm-generated (đường đi lấy mẫu từ graph, câu do LLM viết).

## Tổng quan

| Chế độ | Đạt | Tỉ lệ | Dev | Test | Fresh | Nhóm đạt đủ mọi biến thể | p50 ms | p95 ms |
|---|---|---|---|---|---|---|---|---|
| rules | 113/120 | 94% | 46/46 | 49/49 | 18/25 | 73/80 | 10.24 | 18.34 |
| llm | 97/120 | 81% | 32/46 | 44/49 | 21/25 | 61/80 | 1496.47 | 3205.16 |
| auto | 119/120 | 99% | 46/46 | 49/49 | 24/25 | 79/80 | 7.21 | 12.37 |

p50, p95: thời gian cả câu hỏi (phân tích + tra node + Cypher). Câu có phản hồi LLM lấy từ bộ nhớ đệm không được tính; "-" là không còn câu nào để đo.

## Theo loại câu

|  | rules | llm | auto |
|---|---|---|---|
| Trùng tên (mơ hồ) | 10/10 | 10/10 | 10/10 |
| Có đáp án | 72/77 | 58/77 | 76/77 |
| Hỏi thuộc tính | 9/10 | 9/10 | 10/10 |
| Đáp án rỗng | 9/9 | 6/9 | 9/9 |
| Ngoài phạm vi | 9/9 | 9/9 | 9/9 |
| Chỉ nêu thực thể | 4/5 | 5/5 | 5/5 |

## Theo kiểu biến thể

|  | rules | llm | auto |
|---|---|---|---|
| Alias / tên khác | 2/2 | 1/2 | 2/2 |
| Có dấu | 73/80 | 65/80 | 79/80 |
| Diễn đạt khác | 13/13 | 12/13 | 13/13 |
| Không dấu | 25/25 | 19/25 | 25/25 |

## Theo số bước (câu có đáp án và đáp án rỗng)

|  | rules | llm | auto |
|---|---|---|---|
| 1 bước | 47/51 | 43/51 | 50/51 |
| 2 bước | 26/27 | 21/27 | 27/27 |
| 3 bước | 8/8 | 0/8 | 8/8 |

## Theo chiều cạnh

|  | rules | llm | auto |
|---|---|---|---|
| Đi xuôi | 33/37 | 29/37 | 36/37 |
| Xuôi và ngược | 29/30 | 18/30 | 30/30 |
| Đi ngược | 28/28 | 26/28 | 28/28 |

## Loại lỗi

Cột đầu: số câu mang nhãn đó (một câu có thể mang nhiều nhãn). Trong ngoặc: số câu lấy nhãn đó làm nhãn chính.

| Loại lỗi | rules | llm | auto |
|---|---|---|---|
| Không phân tích được câu hỏi | 6 (6) | 7 (7) | 0 (0) |
| Chọn nhầm node / không tìm thấy node | 0 (0) | 0 (0) | 0 (0) |
| Sai chuỗi quan hệ | 1 (1) | 14 (14) | 1 (1) |
| Sai câu hỏi thuộc tính | 0 (0) | 0 (0) | 0 (0) |
| Xử lý sai câu mơ hồ | 0 (0) | 2 (2) | 0 (0) |
| Ngoài phạm vi mà vẫn trả lời | 0 (0) | 0 (0) | 0 (0) |
| Thừa kết quả | 0 (0) | 0 (0) | 0 (0) |
| Thiếu kết quả | 0 (0) | 0 (0) | 0 (0) |

Câu mơ hồ theo cách sai:

| Cách sai | rules | llm | auto |
|---|---|---|---|
| false_ask | 0 | 2 | 0 |

auto hỏi LLM 19/120 câu: những câu luật không nhận ra (không có thực thể, hoặc không rõ quan hệ hay thuộc tính). Luật nhận ra rồi thì không hỏi LLM, kể cả khi chuỗi luật chọn sai.

- rules: nhóm có biến thể đạt, biến thể không đạt (nhạy dấu hoặc cách diễn đạt): F01
- llm: nhóm có biến thể đạt, biến thể không đạt (nhạy dấu hoặc cách diễn đạt): M02, M08, M14, M22, T04

## Câu sai, chế độ rules (7)

| Mã | Tập | Câu hỏi | Nhãn | Chi tiết |
|---|---|---|---|---|
| F01-1 | fresh | Phạm Văn Khương đang giữ vai trò gì ở những công ty nào? | no_plan | không nhận ra câu hỏi cần quan hệ nào hay thuộc tính nào của thực thể |
| F02-1 | fresh | Bùi Tiến Dũng từng đầu quân cho những câu lạc bộ nào? | no_plan | không nhận ra câu hỏi cần quan hệ nào hay thuộc tính nào của thực thể |
| F03-1 | fresh | Đỗ Thị Quyên đã tranh tài tại những kỳ SEA Games nào? | no_plan | không nhận ra câu hỏi cần quan hệ nào hay thuộc tính nào của thực thể |
| F04-1 | fresh | Nguyễn Quang Tuấn là cựu sinh viên của trường nào? | no_plan | cụm từ quan hệ trong câu không ghép được thành chuỗi hợp lệ: bước đầu ^studied_at cần node |
| F09-1 | fresh | Bằng Kiều học chung trường với những ai? | wrong_chain | chuỗi `studied_at` thay vì `studied_at → ^studied_at` |
| F19-1 | fresh | Ca sĩ Bằng Kiều ra đời năm nào? | no_plan | không nhận ra câu hỏi cần quan hệ nào hay thuộc tính nào của thực thể |
| F21-1 | fresh | Michael Lohscheller là người như thế nào? | no_plan | không nhận ra câu hỏi cần quan hệ nào hay thuộc tính nào của thực thể |

## Câu sai, chế độ llm (23)

| Mã | Tập | Câu hỏi | Nhãn | Chi tiết |
|---|---|---|---|---|
| M02-2 | test | nguyen cong nhat tung da cho clb nao | no_plan | LLM trả kế hoạch không hợp lệ: chuỗi sai kiểu: trước bước 2 (^plays_for) không còn loại no |
| M08-2 | dev | Hậu vệ Bùi Tiến Dũng (CLB Viettel) từng chơi cho đội nào? | wrong_chain | chuỗi `plays_for → ^plays_for` thay vì `plays_for` |
| M14-1 | dev | Những công ty nào là công ty con của Vingroup? | wrong_chain | chuỗi `subsidiary_of` thay vì `^subsidiary_of` |
| M22-2 | test | ban hoc cua bang kieu la nhung ai | wrong_chain | chuỗi `studied_at` thay vì `studied_at → ^studied_at` |
| M24-1 | dev | Cầu thủ Hà Nội FC còn từng thi đấu cho những đội nào khác? | wrong_chain | chuỗi `^plays_for` thay vì `^plays_for → plays_for` |
| M24-2 | dev | Các cầu thủ từng thi đấu cho Hà Nội FC đã khoác áo những câu lạc bộ nào? | no_plan | LLM trả kế hoạch không hợp lệ: chuỗi sai kiểu: trước bước 2 (^works_for) không còn loại no |
| M25-1 | test | Phạm Văn Khương làm việc ở công ty thuộc tập đoàn nào? | wrong_chain | chuỗi `works_for → ^subsidiary_of` thay vì `works_for → subsidiary_of` |
| M25-2 | test | pham van khuong lam viec o cong ty thuoc tap doan nao | wrong_chain | chuỗi `works_for → ^part_of` thay vì `works_for → subsidiary_of` |
| M27-1 | dev | Đồng đội của Nguyễn Công Nhật còn thi đấu cho những câu lạc bộ nào? | wrong_chain | chuỗi `plays_for → ^plays_for` thay vì `plays_for → ^plays_for → plays_for` |
| M28-1 | dev | Người học cùng trường với Nguyễn Quang Tuấn làm việc ở đâu? | wrong_chain | chuỗi `studied_at → ^works_for` thay vì `studied_at → ^studied_at → works_for` |
| M28-2 | dev | ban hoc cua nguyen quang tuan dang lam viec o dau | wrong_chain | chuỗi `works_for → ^studied_at` thay vì `studied_at → ^studied_at → works_for` |
| M29-1 | dev | Những người cùng tham gia sự kiện với Đỗ Thị Quyên còn tham gia sự kiện nào khác? | wrong_chain | chuỗi `participates_in → ^participates_in` thay vì `participates_in → ^participates_in → participates_in` |
| M30-1 | dev | Bạn học của Bằng Kiều từng tham gia những sự kiện nào? | no_plan | LLM trả kế hoạch không hợp lệ: chuỗi sai kiểu: trước bước 2 (participates_in) không còn lo |
| M30-2 | dev | nhung nguoi hoc cung truong voi bang kieu tung tham gia su kien nao | no_plan | LLM trả kế hoạch không hợp lệ: chuỗi sai kiểu: trước bước 2 (works_for) không còn loại nod |
| E01-1 | dev | Đồng nghiệp của Phạm Hùng Quý đã học ở trường nào? | no_plan | LLM trả kế hoạch không hợp lệ: bước đầu ^works_for cần node loại Company, Organization, Sc |
| E05-1 | dev | Vợ của Michael Lohscheller là ai? | wrong_chain | chuỗi `^spouse_of` thay vì `spouse_of` |
| Q01-1 | test | Lê Hồng Hạnh (nhà báo) làm việc ở đâu? | ambiguity | mơ hồ: false_ask |
| Q02-1 | dev | Nguyễn Thị Nga (thể dục) đã tham gia sự kiện nào? | ambiguity | mơ hồ: false_ask |
| T04-2 | dev | nguyen nang an sinh nam nao | no_plan | không liên quan tới graph |
| F03-1 | fresh | Đỗ Thị Quyên đã tranh tài tại những kỳ SEA Games nào? | wrong_chain | chuỗi `participates_in → ^hosts` thay vì `participates_in` |
| F05-1 | fresh | Ai từng làm việc cho tập đoàn FPT? | no_plan | LLM trả kế hoạch không hợp lệ: không có node nào tên "tập đoàn FPT"; chép đúng tên riêng n |
| F13-1 | fresh | Các bạn cùng tham gia sự kiện với Nguyễn Xuân Lợi thi đấu cho câu lạc bộ nào? | wrong_chain | chuỗi `participates_in → ^organizes → ^plays_for` thay vì `participates_in → ^participates_in → plays_for` |
| F14-1 | fresh | Những người làm việc cho Vinhomes còn làm việc ở đâu nữa? | wrong_chain | chuỗi `^works_for` thay vì `^works_for → works_for` |

## Câu sai, chế độ auto (1)

| Mã | Tập | Câu hỏi | Nhãn | Chi tiết |
|---|---|---|---|---|
| F03-1 | fresh | Đỗ Thị Quyên đã tranh tài tại những kỳ SEA Games nào? | wrong_chain | chuỗi `participates_in → ^hosts` thay vì `participates_in` |

