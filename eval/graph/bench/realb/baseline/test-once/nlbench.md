# Báo cáo baseline hỏi đáp tiếng Việt

285 câu, 100 nhóm biến thể; tập dev 0 câu, tập test 285 câu. Loại câu: Có đáp án 252, Hỏi thuộc tính 14, Trùng tên (mơ hồ) 4, Ngoài phạm vi 3, Chỉ nêu thực thể 12.
- dataset: eval/graph/realb
- split: test
- commit: 949180d
- llm_model: gpt-4o-mini
- Số lần gọi LLM (llm và auto dùng chung bộ nhớ đệm): 581.

Một câu đạt khi không mang nhãn lỗi nào. Đáp án chưa người duyệt khi review là claude-mock (Claude ghi) hoặc llm-generated (đường đi lấy mẫu từ graph, câu do LLM viết).

## Tổng quan

| Chế độ | Đạt | Tỉ lệ | Dev | Test | Nhóm đạt đủ mọi biến thể | p50 ms | p95 ms |
|---|---|---|---|---|---|---|---|
| rules | 284/285 | 100% | - | 284/285 | 99/100 | 8.86 | 15.01 |
| llm | 222/285 | 78% | - | 222/285 | 56/100 | 1489.72 | 2069.52 |
| auto | 283/285 | 99% | - | 283/285 | 98/100 | 8.5 | 12.79 |
| pick | 220/285 | 77% | - | 220/285 | 53/100 | 1660.26 | 2156.76 |

p50, p95: thời gian cả câu hỏi (phân tích + tra node + Cypher). Câu có phản hồi LLM lấy từ bộ nhớ đệm không được tính; "-" là không còn câu nào để đo.

## Theo loại câu

|  | rules | llm | auto | pick |
|---|---|---|---|---|
| Trùng tên (mơ hồ) | 4/4 | 4/4 | 4/4 | 4/4 |
| Có đáp án | 251/252 | 191/252 | 251/252 | 191/252 |
| Hỏi thuộc tính | 14/14 | 14/14 | 14/14 | 14/14 |
| Ngoài phạm vi | 3/3 | 2/3 | 2/3 | 0/3 |
| Chỉ nêu thực thể | 12/12 | 11/12 | 12/12 | 11/12 |

## Theo kiểu biến thể

|  | rules | llm | auto | pick |
|---|---|---|---|---|
| Có dấu | 100/100 | 85/100 | 99/100 | 84/100 |
| Diễn đạt khác | 92/92 | 78/92 | 92/92 | 76/92 |
| Không dấu | 92/93 | 59/93 | 92/93 | 60/93 |

## Theo số bước (câu có đáp án và đáp án rỗng)

|  | rules | llm | auto | pick |
|---|---|---|---|---|
| 1 bước | 242/243 | 185/243 | 242/243 | 182/243 |
| 2 bước | 9/9 | 6/9 | 9/9 | 9/9 |

## Theo chiều cạnh

|  | rules | llm | auto | pick |
|---|---|---|---|---|
| Đi xuôi | 174/175 | 135/175 | 174/175 | 136/175 |
| Xuôi và ngược | 9/9 | 6/9 | 9/9 | 9/9 |
| Đi ngược | 72/72 | 54/72 | 72/72 | 50/72 |

## Loại lỗi

Cột đầu: số câu mang nhãn đó (một câu có thể mang nhiều nhãn). Trong ngoặc: số câu lấy nhãn đó làm nhãn chính.

| Loại lỗi | rules | llm | auto | pick |
|---|---|---|---|---|
| Không phân tích được câu hỏi | 0 (0) | 2 (2) | 0 (0) | 3 (3) |
| Chọn nhầm node / không tìm thấy node | 1 (1) | 7 (7) | 1 (1) | 7 (7) |
| Sai chuỗi quan hệ | 0 (0) | 42 (40) | 0 (0) | 45 (42) |
| Sai bộ lọc theo chức vụ / thành tích / vị trí / giới tính | 0 (0) | 13 (12) | 0 (0) | 9 (8) |
| Sai câu hỏi thuộc tính | 0 (0) | 0 (0) | 0 (0) | 0 (0) |
| Xử lý sai câu mơ hồ | 0 (0) | 1 (1) | 0 (0) | 3 (2) |
| Ngoài phạm vi mà vẫn trả lời | 0 (0) | 1 (1) | 1 (1) | 3 (3) |
| Thừa kết quả | 0 (0) | 0 (0) | 0 (0) | 0 (0) |
| Thiếu kết quả | 0 (0) | 0 (0) | 0 (0) | 0 (0) |

Câu mơ hồ theo cách sai:

| Cách sai | rules | llm | auto | pick |
|---|---|---|---|---|
| false_ask | 0 | 1 | 0 | 3 |

auto hỏi LLM 3/285 câu: những câu luật không nhận ra (không có thực thể, hoặc không rõ quan hệ hay thuộc tính). Luật nhận ra rồi thì không hỏi LLM, kể cả khi chuỗi luật chọn sai.

- rules: nhóm có biến thể đạt, biến thể không đạt (nhạy dấu hoặc cách diễn đạt): P110
- llm: nhóm có biến thể đạt, biến thể không đạt (nhạy dấu hoặc cách diễn đạt): P019, P020, P021, P038, P040, P041, P049, P050, P052, P055, P058, P059, P067, P093, P097, P098, P099, P106, P111, P124, P125, P126, P132, P134, P135, P139, P143, P144, P146, P152, P155, P156, P159, P161, P162, P165, P216
- auto: nhóm có biến thể đạt, biến thể không đạt (nhạy dấu hoặc cách diễn đạt): P110
- pick: nhóm có biến thể đạt, biến thể không đạt (nhạy dấu hoặc cách diễn đạt): P016, P025, P030, P033, P034, P036, P038, P041, P049, P050, P052, P058, P067, P070, P071, P093, P096, P099, P120, P124, P125, P126, P132, P134, P135, P137, P139, P143, P144, P152, P155, P156, P159, P161, P162, P163, P165, P166, P216

## Câu sai, chế độ rules (1)

| Mã | Tập | Câu hỏi | Nhãn | Chi tiết |
|---|---|---|---|---|
| P110-2 | test | ho hang cua le si la nhung ai | wrong_node | Chọn nhầm node / không tìm thấy node |

## Câu sai, chế độ llm (63)

| Mã | Tập | Câu hỏi | Nhãn | Chi tiết |
|---|---|---|---|---|
| P015-1 | test | Cấp dưới của An Dương Vương là những ai? | wrong_chain | chuỗi `^superior_of` thay vì `superior_of` |
| P015-2 | test | cap duoi cua an duong vuong la nhung ai | wrong_chain | chuỗi `^successor_of` thay vì `superior_of` |
| P015-3 | test | An Dương Vương chỉ huy những ai? | wrong_chain | chuỗi `^superior_of` thay vì `superior_of` |
| P016-1 | test | Cấp dưới của Lê Dụ Tông là những ai? | wrong_chain | chuỗi `^superior_of` thay vì `superior_of` |
| P016-2 | test | cap duoi cua le du tong la nhung ai | wrong_node, wrong_chain | Chọn nhầm node / không tìm thấy node; chuỗi `^successor_of` thay vì `superior_of` |
| P016-3 | test | Lê Dụ Tông chỉ huy những ai? | wrong_chain | chuỗi `^superior_of` thay vì `superior_of` |
| P018-1 | test | Cấp dưới của Nguyễn Phương Vinh là những ai? | wrong_chain | chuỗi `^superior_of` thay vì `superior_of` |
| P018-2 | test | cap duoi cua nguyen phuong vinh la nhung ai | wrong_chain | chuỗi `^parent_of` thay vì `superior_of` |
| P018-3 | test | Nguyễn Phương Vinh chỉ huy những ai? | wrong_chain | chuỗi `^superior_of` thay vì `superior_of` |
| P019-2 | test | cap duoi cua cap tren cua le van le la ai | wrong_chain | chuỗi `^parent_of → ^parent_of` thay vì `^superior_of → superior_of` |
| P020-2 | test | cap duoi cua cap tren cua le ly la ai | wrong_chain | chuỗi `^parent_of → ^parent_of` thay vì `^superior_of → superior_of` |
| P021-2 | test | cap duoi cua cap tren cua ly tu tan la ai | wrong_chain | chuỗi `^parent_of → ^parent_of` thay vì `^superior_of → superior_of` |
| P038-1 | test | Cha mẹ của Cao Ngọc Anh là ai? | wrong_filter | bộ lọc không lọc thay vì không lọc |
| P038-2 | test | cha me cua cao ngoc anh la ai | no_plan | LLM trả kế hoạch không hợp lệ: bộ lọc node nhắm vào bước 1 nhưng chuỗi chỉ có 1 bước |
| P040-1 | test | Cha mẹ của Nguyễn Hữu Bản là ai? | wrong_filter | bộ lọc không lọc thay vì không lọc |
| P040-2 | test | cha me cua nguyen huu ban la ai | wrong_filter | bộ lọc không lọc thay vì không lọc |
| P041-1 | test | Cha mẹ của Carter Thicke là ai? | wrong_filter | bộ lọc không lọc thay vì không lọc |
| P041-2 | test | cha me cua carter thicke la ai | wrong_filter | bộ lọc không lọc thay vì không lọc |
| P049-2 | test | chong cua thanh kim hue la ai | wrong_filter | bộ lọc không lọc thay vì không lọc |
| P050-2 | test | chong cua ha nhu la ai | wrong_node | Chọn nhầm node / không tìm thấy node |
| P052-2 | test | chong cua y thanh la ai | wrong_filter | bộ lọc không lọc thay vì không lọc |
| P055-2 | test | con cua minh phung la ai | wrong_chain | chuỗi `^parent_of` thay vì `parent_of` |
| P058-2 | test | con cua to ngoc van la ai | wrong_chain | chuỗi `` thay vì `parent_of` |
| P058-3 | test | Tô Ngọc Vân có những người con nào? | wrong_filter | bộ lọc không lọc thay vì không lọc |
| P059-2 | test | con cua gina marie tolleson la ai | wrong_chain | chuỗi `^parent_of` thay vì `parent_of` |
| P067-1 | test | Con trai của Đức Quốc Công Phạm Đăng Hưng là ai? | wrong_chain | chuỗi `^parent_of` thay vì `parent_of` |
| P093-2 | test | tu suong dong vai ai | wrong_chain | chuỗi `` thay vì `portrays` |
| P097-1 | test | Ai đóng vai Bàng Quý Phi? | wrong_chain | chuỗi `portrays` thay vì `^portrays` |
| P097-3 | test | Ai thủ vai Bàng Quý Phi? | wrong_chain | chuỗi `portrays` thay vì `^portrays` |
| P098-1 | test | Ai đóng vai Khuê? | wrong_chain | chuỗi `portrays` thay vì `^portrays` |
| P099-1 | test | Ai đóng vai Chí Cùa? | wrong_chain | chuỗi `portrays` thay vì `^portrays` |
| P099-2 | test | ai dong vai chi cua | wrong_node | Chọn nhầm node / không tìm thấy node |
| P106-2 | test | ai the hien tac pham cua bac ho chi minh | wrong_chain | chuỗi `performs_work_of` thay vì `^performs_work_of` |
| P111-2 | test | ho hang cua phan thi dai la nhung ai | wrong_chain | chuỗi `parent_of` thay vì `relative_of` |
| P118-1 | test | Học trò của Hồ Mộ La là những ai? | wrong_chain | chuỗi `^mentor_of` thay vì `mentor_of` |
| P118-2 | test | hoc tro cua ho mo la la nhung ai | wrong_chain | chuỗi `^mentor_of` thay vì `mentor_of` |
| P118-3 | test | Hồ Mộ La dạy những ai? | wrong_chain | chuỗi `^mentor_of` thay vì `mentor_of` |
| P119-1 | test | Học trò của Ngũ Tổ Pháp Diễn là những ai? | wrong_chain | chuỗi `^mentor_of` thay vì `mentor_of` |
| P119-2 | test | hoc tro cua ngu to phap dien la nhung ai | wrong_chain | chuỗi `^mentor_of` thay vì `mentor_of` |
| P119-3 | test | Ngũ Tổ Pháp Diễn dạy những ai? | wrong_chain | chuỗi `^mentor_of` thay vì `mentor_of` |
| P120-1 | test | Học trò của Minh Lương là những ai? | wrong_chain | chuỗi `^mentor_of` thay vì `mentor_of` |
| P120-2 | test | hoc tro cua minh luong la nhung ai | wrong_chain | chuỗi `^mentor_of` thay vì `mentor_of` |
| P120-3 | test | Minh Lương dạy những ai? | wrong_chain | chuỗi `^mentor_of` thay vì `mentor_of` |
| P124-3 | test | Đồng nghiệp của Pigneau de Behaine là ai? | wrong_chain | chuỗi `same_group_as` thay vì `collaborates_with` |
| P125-3 | test | Đồng nghiệp của Andrew Ng là ai? | wrong_chain | chuỗi `same_group_as` thay vì `collaborates_with` |
| P126-3 | test | Đồng nghiệp của Carla Bley là ai? | wrong_chain | chuỗi `same_group_as` thay vì `collaborates_with` |
| P132-2 | test | ai ke nhiem hien nguyen phuc tan | wrong_node | Chọn nhầm node / không tìm thấy node |
| P134-2 | test | me cua dang thai son la ai | wrong_filter | bộ lọc không lọc thay vì không lọc |
| P135-2 | test | me cua nsut ai van la ai | wrong_node, wrong_filter | Chọn nhầm node / không tìm thấy node; bộ lọc không lọc thay vì không lọc |
| P139-2 | test | thay cua bo bap la ai | wrong_chain | chuỗi `^parent_of` thay vì `^mentor_of` |
| P143-2 | test | thay cua le quoc dung la ai | wrong_chain | chuỗi `^successor_of` thay vì `^mentor_of` |
| P144-2 | test | thay cua vien ngo khac can la ai | no_plan | LLM trả kế hoạch không hợp lệ: không có node nào tên "viện ngọc khác"; chép đúng tên riêng |
| P146-2 | test | hoang chi bao the hien tac pham cua ai | ambiguity | mơ hồ: false_ask |
| P152-3 | test | Người tiền nhiệm của Trịnh Văn Ngân là ai? | wrong_chain | chuỗi `^successor_of` thay vì `successor_of` |
| P155-3 | test | Người tiền nhiệm của Dương Nhật Lễ là ai? | wrong_chain | chuỗi `^successor_of` thay vì `successor_of` |
| P156-3 | test | Người tiền nhiệm của Phạm Văn Thọ là ai? | wrong_chain | chuỗi `^successor_of` thay vì `successor_of` |
| P159-2 | test | vo cua minh mang la ai | wrong_node, wrong_chain | Chọn nhầm node / không tìm thấy node; chuỗi `^parent_of` thay vì `spouse_of` |
| P161-2 | test | vo cua luu quang vu la ai | wrong_filter | bộ lọc không lọc thay vì không lọc |
| P162-2 | test | vo cua che man la ai | wrong_chain | chuỗi `^parent_of` thay vì `spouse_of` |
| P165-1 | test | Vợ hoặc chồng của Đặng Bích Hà là ai? | wrong_filter | bộ lọc không lọc thay vì không lọc |
| P165-2 | test | vo hoac chong cua dang bich ha la ai | wrong_filter | bộ lọc không lọc thay vì không lọc |
| P206-1 | test | Trúc Lâm Trần Nhân Tông học ở trường nào? | scope | Ngoài phạm vi mà vẫn trả lời |
| P216-2 | test | nam anh la ai | wrong_node | Chọn nhầm node / không tìm thấy node |

## Câu sai, chế độ auto (2)

| Mã | Tập | Câu hỏi | Nhãn | Chi tiết |
|---|---|---|---|---|
| P110-2 | test | ho hang cua le si la nhung ai | wrong_node | Chọn nhầm node / không tìm thấy node |
| P206-1 | test | Trúc Lâm Trần Nhân Tông học ở trường nào? | scope | Ngoài phạm vi mà vẫn trả lời |

## Câu sai, chế độ pick (65)

| Mã | Tập | Câu hỏi | Nhãn | Chi tiết |
|---|---|---|---|---|
| P016-2 | test | cap duoi cua le du tong la nhung ai | no_plan | LLM trả kế hoạch không hợp lệ: không có node nào tên "Lê Du Tôn"; chép đúng tên riêng như  |
| P025-3 | test | Ai chỉ huy Vũ Giới? | wrong_chain | chuỗi `superior_of` thay vì `^superior_of` |
| P030-3 | test | Ai chỉ huy Bao Chửng Đại Việt? | wrong_node, wrong_chain | Chọn nhầm node / không tìm thấy node; chuỗi `co_involved_with` thay vì `^superior_of` |
| P033-2 | test | cha cua pham nhat minh hoang la ai | wrong_filter | bộ lọc không lọc thay vì không lọc |
| P034-2 | test | cha cua le kien la ai | wrong_filter | bộ lọc không lọc thay vì không lọc |
| P036-2 | test | cha cua axie la ai | wrong_filter | bộ lọc không lọc thay vì không lọc |
| P038-3 | test | Cao Ngọc Anh là con của ai? | wrong_chain | chuỗi `parent_of` thay vì `^parent_of` |
| P041-3 | test | Carter Thicke là con của ai? | wrong_chain | chuỗi `parent_of` thay vì `^parent_of` |
| P049-2 | test | chong cua thanh kim hue la ai | wrong_filter | bộ lọc không lọc thay vì không lọc |
| P050-2 | test | chong cua ha nhu la ai | wrong_node | Chọn nhầm node / không tìm thấy node |
| P052-2 | test | chong cua y thanh la ai | wrong_filter | bộ lọc không lọc thay vì không lọc |
| P058-2 | test | con cua to ngoc van la ai | ambiguity | mơ hồ: false_ask |
| P067-1 | test | Con trai của Đức Quốc Công Phạm Đăng Hưng là ai? | wrong_filter | bộ lọc không lọc thay vì không lọc |
| P070-1 | test | Con trai của Phan Quán là ai? | wrong_chain | chuỗi `^parent_of` thay vì `parent_of` |
| P070-2 | test | con trai cua phan quan la ai | wrong_chain | chuỗi `^parent_of → parent_of` thay vì `parent_of` |
| P071-1 | test | Con trai của Tuyên Từ Hoàng là ai? | wrong_chain | chuỗi `^parent_of` thay vì `parent_of` |
| P071-2 | test | con trai cua tuyen tu hoang la ai | wrong_chain | chuỗi `^parent_of` thay vì `parent_of` |
| P093-1 | test | Tú Sương đóng vai ai? | no_plan | không gọi được endpoint https://api.openai.com/v1/chat/completions: The read operation tim |
| P093-2 | test | tu suong dong vai ai | wrong_chain | chuỗi `^portrays` thay vì `portrays` |
| P096-2 | test | bang di dong vai ai | wrong_node, wrong_chain | Chọn nhầm node / không tìm thấy node; chuỗi `^portrays` thay vì `portrays` |
| P097-1 | test | Ai đóng vai Bàng Quý Phi? | wrong_chain | chuỗi `portrays` thay vì `^portrays` |
| P097-2 | test | ai dong vai bang quy phi | wrong_chain | chuỗi `portrays` thay vì `^portrays` |
| P097-3 | test | Ai thủ vai Bàng Quý Phi? | wrong_chain | chuỗi `portrays` thay vì `^portrays` |
| P098-1 | test | Ai đóng vai Khuê? | wrong_chain | chuỗi `portrays` thay vì `^portrays` |
| P098-2 | test | ai dong vai khue | wrong_chain | chuỗi `portrays` thay vì `^portrays` |
| P098-3 | test | Ai thủ vai Khuê? | wrong_chain | chuỗi `portrays` thay vì `^portrays` |
| P099-1 | test | Ai đóng vai Chí Cùa? | wrong_chain | chuỗi `portrays` thay vì `^portrays` |
| P099-2 | test | ai dong vai chi cua | wrong_node, wrong_chain | Chọn nhầm node / không tìm thấy node; chuỗi `portrays` thay vì `^portrays` |
| P120-3 | test | Minh Lương dạy những ai? | wrong_chain | chuỗi `^mentor_of → mentor_of` thay vì `mentor_of` |
| P124-3 | test | Đồng nghiệp của Pigneau de Behaine là ai? | wrong_chain | chuỗi `business_partner_of` thay vì `collaborates_with` |
| P125-2 | test | andrew ng hop tac voi nhung ai | ambiguity | mơ hồ: false_ask |
| P125-3 | test | Đồng nghiệp của Andrew Ng là ai? | wrong_chain | chuỗi `business_partner_of` thay vì `collaborates_with` |
| P126-3 | test | Đồng nghiệp của Carla Bley là ai? | wrong_chain | chuỗi `business_partner_of` thay vì `collaborates_with` |
| P132-2 | test | ai ke nhiem hien nguyen phuc tan | wrong_node | Chọn nhầm node / không tìm thấy node |
| P134-2 | test | me cua dang thai son la ai | wrong_filter | bộ lọc không lọc thay vì không lọc |
| P135-2 | test | me cua nsut ai van la ai | wrong_filter | bộ lọc không lọc thay vì không lọc |
| P137-2 | test | me cua carter thicke la ai | wrong_chain | chuỗi `partner_of` thay vì `^parent_of` |
| P139-2 | test | thay cua bo bap la ai | wrong_chain | chuỗi `^parent_of` thay vì `^mentor_of` |
| P143-2 | test | thay cua le quoc dung la ai | wrong_chain | chuỗi `business_partner_of` thay vì `^mentor_of` |
| P144-2 | test | thay cua vien ngo khac can la ai | no_plan | LLM trả kế hoạch không hợp lệ: không có node nào tên "cua vien ngo khac"; chép đúng tên ri |
| P145-1 | test | Lê Duy Ứng thể hiện tác phẩm của ai? | wrong_chain | chuỗi `^performs_work_of` thay vì `performs_work_of` |
| P145-2 | test | le duy ung the hien tac pham cua ai | wrong_chain | chuỗi `^performs_work_of` thay vì `performs_work_of` |
| P145-3 | test | Lê Duy Ứng hát nhạc của ai? | wrong_chain | chuỗi `^performs_work_of` thay vì `performs_work_of` |
| P146-1 | test | Hoàng Chí Bảo thể hiện tác phẩm của ai? | wrong_chain | chuỗi `^performs_work_of` thay vì `performs_work_of` |
| P146-2 | test | hoang chi bao the hien tac pham cua ai | ambiguity, wrong_chain | mơ hồ: false_ask; chuỗi `^performs_work_of` thay vì `performs_work_of` |
| P146-3 | test | Hoàng Chí Bảo hát nhạc của ai? | wrong_chain | chuỗi `^performs_work_of` thay vì `performs_work_of` |
| P147-1 | test | Y Vũ thể hiện tác phẩm của ai? | wrong_chain | chuỗi `^performs_work_of` thay vì `performs_work_of` |
| P147-2 | test | y vu the hien tac pham cua ai | wrong_chain | chuỗi `^performs_work_of` thay vì `performs_work_of` |
| P147-3 | test | Y Vũ hát nhạc của ai? | wrong_chain | chuỗi `^performs_work_of` thay vì `performs_work_of` |
| P152-1 | test | Trịnh Văn Ngân kế nhiệm ai? | wrong_chain | chuỗi `^successor_of` thay vì `successor_of` |
| P152-2 | test | trinh van ngan ke nhiem ai | wrong_chain | chuỗi `^successor_of` thay vì `successor_of` |
| P155-1 | test | Dương Nhật Lễ kế nhiệm ai? | wrong_chain | chuỗi `^successor_of` thay vì `successor_of` |
| P155-2 | test | duong nhat le ke nhiem ai | wrong_chain | chuỗi `^successor_of` thay vì `successor_of` |
| P156-1 | test | Phạm Văn Thọ kế nhiệm ai? | wrong_chain | chuỗi `^successor_of` thay vì `successor_of` |
| P156-2 | test | pham van tho ke nhiem ai | wrong_chain | chuỗi `^successor_of` thay vì `successor_of` |
| P159-2 | test | vo cua minh mang la ai | wrong_node, wrong_filter | Chọn nhầm node / không tìm thấy node; bộ lọc không lọc thay vì không lọc |
| P161-2 | test | vo cua luu quang vu la ai | wrong_chain | chuỗi `partner_of` thay vì `spouse_of` |
| P162-2 | test | vo cua che man la ai | wrong_chain | chuỗi `business_partner_of` thay vì `spouse_of` |
| P163-3 | test | Nguyễn Phú Trọng kết hôn với ai? | wrong_chain | chuỗi `partner_of` thay vì `spouse_of` |
| P165-3 | test | Đặng Bích Hà kết hôn với ai? | wrong_chain | chuỗi `partner_of` thay vì `spouse_of` |
| P166-3 | test | Bửu Lộc kết hôn với ai? | wrong_chain | chuỗi `partner_of` thay vì `spouse_of` |
| P204-1 | test | Trần Hoài Linh làm việc ở đâu? | scope | Ngoài phạm vi mà vẫn trả lời |
| P206-1 | test | Trúc Lâm Trần Nhân Tông học ở trường nào? | scope | Ngoài phạm vi mà vẫn trả lời |
| P208-1 | test | Công ty nào do Lý Anh Tông sở hữu? | scope | Ngoài phạm vi mà vẫn trả lời |
| P216-2 | test | nam anh la ai | wrong_node | Chọn nhầm node / không tìm thấy node |

