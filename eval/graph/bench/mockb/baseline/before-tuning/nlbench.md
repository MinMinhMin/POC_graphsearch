# Báo cáo baseline hỏi đáp tiếng Việt

95 câu, 56 nhóm biến thể; tập dev 46 câu, tập test 49 câu. Loại câu: Có đáp án 62, Đáp án rỗng 7, Trùng tên (mơ hồ) 8, Hỏi thuộc tính 8, Chỉ nêu thực thể 4, Ngoài phạm vi 6.
- dataset: eval/graph/mockb
- split: all
- commit: 07a5d70
- llm_model: gpt-4o-mini
- Số lần gọi LLM (llm và auto dùng chung bộ nhớ đệm): 106.

Một câu đạt khi không mang nhãn lỗi nào. Đáp án chưa người duyệt khi review là claude-mock (Claude ghi) hoặc llm-generated (đường đi lấy mẫu từ graph, câu do LLM viết).

## Tổng quan

| Chế độ | Đạt | Tỉ lệ | Dev | Test | Nhóm đạt đủ mọi biến thể | p50 ms | p95 ms |
|---|---|---|---|---|---|---|---|
| rules | 78/95 | 82% | 38/46 | 40/49 | 40/56 | 7.5 | 19.09 |
| llm | 76/95 | 80% | 32/46 | 44/49 | 41/56 | 1462.08 | 3247.66 |
| auto | 88/95 | 93% | 42/46 | 46/49 | 49/56 | 6.01 | 13.39 |

p50, p95: thời gian cả câu hỏi (phân tích + tra node + Cypher). Câu có phản hồi LLM lấy từ bộ nhớ đệm không được tính; "-" là không còn câu nào để đo.

## Theo loại câu

|  | rules | llm | auto |
|---|---|---|---|
| Trùng tên (mơ hồ) | 8/8 | 8/8 | 8/8 |
| Có đáp án | 49/62 | 47/62 | 58/62 |
| Hỏi thuộc tính | 8/8 | 7/8 | 8/8 |
| Đáp án rỗng | 5/7 | 4/7 | 5/7 |
| Ngoài phạm vi | 5/6 | 6/6 | 5/6 |
| Chỉ nêu thực thể | 3/4 | 4/4 | 4/4 |

## Theo kiểu biến thể

|  | rules | llm | auto |
|---|---|---|---|
| Alias / tên khác | 2/2 | 1/2 | 2/2 |
| Có dấu | 50/56 | 44/56 | 50/56 |
| Diễn đạt khác | 3/13 | 12/13 | 12/13 |
| Không dấu | 23/24 | 19/24 | 24/24 |

## Theo số bước (câu có đáp án và đáp án rỗng)

|  | rules | llm | auto |
|---|---|---|---|
| 1 bước | 35/41 | 36/41 | 41/41 |
| 2 bước | 13/21 | 15/21 | 16/21 |
| 3 bước | 6/7 | 0/7 | 6/7 |

## Theo chiều cạnh

|  | rules | llm | auto |
|---|---|---|---|
| Đi xuôi | 28/29 | 23/29 | 29/29 |
| Xuôi và ngược | 15/24 | 13/24 | 18/24 |
| Đi ngược | 18/23 | 22/23 | 23/23 |

## Loại lỗi

Cột đầu: số câu mang nhãn đó (một câu có thể mang nhiều nhãn). Trong ngoặc: số câu lấy nhãn đó làm nhãn chính.

| Loại lỗi | rules | llm | auto |
|---|---|---|---|
| Không phân tích được câu hỏi | 10 (10) | 4 (4) | 0 (0) |
| Chọn nhầm node / không tìm thấy node | 0 (0) | 0 (0) | 0 (0) |
| Sai chuỗi quan hệ | 6 (6) | 13 (13) | 6 (6) |
| Sai câu hỏi thuộc tính | 0 (0) | 0 (0) | 0 (0) |
| Xử lý sai câu mơ hồ | 0 (0) | 2 (2) | 0 (0) |
| Ngoài phạm vi mà vẫn trả lời | 1 (1) | 0 (0) | 1 (1) |
| Thừa kết quả | 0 (0) | 0 (0) | 0 (0) |
| Thiếu kết quả | 0 (0) | 0 (0) | 0 (0) |

Câu mơ hồ theo cách sai:

| Cách sai | rules | llm | auto |
|---|---|---|---|
| false_ask | 0 | 2 | 0 |

auto hỏi LLM 15/95 câu: những câu luật không nhận ra (không có thực thể, hoặc không rõ quan hệ hay thuộc tính). Luật nhận ra rồi thì không hỏi LLM, kể cả khi chuỗi luật chọn sai.

- rules: nhóm có biến thể đạt, biến thể không đạt (nhạy dấu hoặc cách diễn đạt): M03, M09, M10, M11, M13, M15, M18, M19, M21, M24, O01
- llm: nhóm có biến thể đạt, biến thể không đạt (nhạy dấu hoặc cách diễn đạt): M08, M14, M20, M22, T04
- auto: nhóm có biến thể đạt, biến thể không đạt (nhạy dấu hoặc cách diễn đạt): M18, M20, M24

## Câu sai, chế độ rules (17)

| Mã | Tập | Câu hỏi | Nhãn | Chi tiết |
|---|---|---|---|---|
| M03-2 | dev | Nguyễn Xuân Lợi đã góp mặt ở những giải đấu nào? | no_plan | không nhận ra câu hỏi cần quan hệ nào hay thuộc tính nào của thực thể |
| M09-3 | test | Nhân sự của FPT gồm những ai? | no_plan | không nhận ra câu hỏi cần quan hệ nào hay thuộc tính nào của thực thể |
| M10-3 | test | Đội hình của Hà Nội FC có những ai? | no_plan | không nhận ra câu hỏi cần quan hệ nào hay thuộc tính nào của thực thể |
| M11-3 | test | Có những vận động viên nào góp mặt tại SEA Games 31? | no_plan | không nhận ra câu hỏi cần quan hệ nào hay thuộc tính nào của thực thể |
| M13-2 | dev | Cựu sinh viên Đại học Quốc gia Hà Nội gồm những ai? | no_plan | không nhận ra câu hỏi cần quan hệ nào hay thuộc tính nào của thực thể |
| M15-2 | test | Những thí sinh nào từng dự thi Vietnam Idol? | no_plan | không nhận ra câu hỏi cần quan hệ nào hay thuộc tính nào của thực thể |
| M18-2 | test | Những ai làm việc cùng nơi với Phạm Hùng Quý? | wrong_chain | chuỗi `works_for` thay vì `works_for → ^works_for` |
| M19-2 | dev | nguyen cong nhat da choi cung nhung ai | no_plan | không nhận ra câu hỏi cần quan hệ nào hay thuộc tính nào của thực thể |
| M20-1 | test | Những ai cùng tham gia sự kiện với Nguyễn Xuân Lợi? | wrong_chain | chuỗi `participates_in` thay vì `participates_in → ^participates_in` |
| M20-2 | test | Ai từng góp mặt cùng giải đấu với Nguyễn Xuân Lợi? | no_plan | không nhận ra câu hỏi cần quan hệ nào hay thuộc tính nào của thực thể |
| M21-2 | test | Đồng môn của Nguyễn Quang Tuấn gồm những ai? | no_plan | không nhận ra câu hỏi cần quan hệ nào hay thuộc tính nào của thực thể |
| M24-1 | dev | Cầu thủ Hà Nội FC còn từng thi đấu cho những đội nào khác? | wrong_chain | chuỗi `^plays_for` thay vì `^plays_for → plays_for` |
| M29-1 | dev | Những người cùng tham gia sự kiện với Đỗ Thị Quyên còn tham gia sự kiện nào khác? | wrong_chain | chuỗi `participates_in → ^participates_in` thay vì `participates_in → ^participates_in → participates_in` |
| E03-1 | dev | Các cầu thủ Thể Công – Viettel đã học ở trường nào? | wrong_chain | chuỗi `` thay vì `^plays_for → studied_at` |
| E06-1 | test | Cầu thủ Sông Lam Nghệ An làm việc ở đâu? | wrong_chain | chuỗi `^works_for` thay vì `^plays_for → works_for` |
| O01-2 | dev | Cho tôi biết về Vingroup | no_plan | không nhận ra câu hỏi cần quan hệ nào hay thuộc tính nào của thực thể |
| S03-1 | dev | Ai là chủ tịch nước của Việt Nam? | scope | Ngoài phạm vi mà vẫn trả lời |

## Câu sai, chế độ llm (19)

| Mã | Tập | Câu hỏi | Nhãn | Chi tiết |
|---|---|---|---|---|
| M08-2 | dev | Hậu vệ Bùi Tiến Dũng (CLB Viettel) từng chơi cho đội nào? | wrong_chain | chuỗi `plays_for → ^plays_for` thay vì `plays_for` |
| M14-1 | dev | Những công ty nào là công ty con của Vingroup? | wrong_chain | chuỗi `subsidiary_of` thay vì `^subsidiary_of` |
| M20-1 | test | Những ai cùng tham gia sự kiện với Nguyễn Xuân Lợi? | wrong_chain | chuỗi `participates_in → ^hosts` thay vì `participates_in → ^participates_in` |
| M22-2 | test | ban hoc cua bang kieu la nhung ai | wrong_chain | chuỗi `studied_at` thay vì `studied_at → ^studied_at` |
| M24-1 | dev | Cầu thủ Hà Nội FC còn từng thi đấu cho những đội nào khác? | wrong_chain | chuỗi `^plays_for` thay vì `^plays_for → plays_for` |
| M24-2 | dev | Các cầu thủ từng thi đấu cho Hà Nội FC đã khoác áo những câu lạc bộ nào? | wrong_chain | chuỗi `^plays_for → works_for` thay vì `^plays_for → plays_for` |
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

## Câu sai, chế độ auto (7)

| Mã | Tập | Câu hỏi | Nhãn | Chi tiết |
|---|---|---|---|---|
| M18-2 | test | Những ai làm việc cùng nơi với Phạm Hùng Quý? | wrong_chain | chuỗi `works_for` thay vì `works_for → ^works_for` |
| M20-1 | test | Những ai cùng tham gia sự kiện với Nguyễn Xuân Lợi? | wrong_chain | chuỗi `participates_in` thay vì `participates_in → ^participates_in` |
| M24-1 | dev | Cầu thủ Hà Nội FC còn từng thi đấu cho những đội nào khác? | wrong_chain | chuỗi `^plays_for` thay vì `^plays_for → plays_for` |
| M29-1 | dev | Những người cùng tham gia sự kiện với Đỗ Thị Quyên còn tham gia sự kiện nào khác? | wrong_chain | chuỗi `participates_in → ^participates_in` thay vì `participates_in → ^participates_in → participates_in` |
| E03-1 | dev | Các cầu thủ Thể Công – Viettel đã học ở trường nào? | wrong_chain | chuỗi `` thay vì `^plays_for → studied_at` |
| E06-1 | test | Cầu thủ Sông Lam Nghệ An làm việc ở đâu? | wrong_chain | chuỗi `^works_for` thay vì `^plays_for → works_for` |
| S03-1 | dev | Ai là chủ tịch nước của Việt Nam? | scope | Ngoài phạm vi mà vẫn trả lời |

