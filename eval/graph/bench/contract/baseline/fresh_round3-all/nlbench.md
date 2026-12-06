# Báo cáo baseline hỏi đáp tiếng Việt

72 câu, 36 nhóm biến thể; tập dev 0 câu, tập test 0 câu, tập fresh 72 câu. Loại câu: Có đáp án 54, Đáp án rỗng 6, Trùng tên (mơ hồ) 2, Hỏi thuộc tính 4, Chỉ nêu thực thể 2, Ngoài phạm vi 4.
- dataset: data
- split: all
- selector: semantic
- commit: 9e79a31
- llm_model: gpt-4o-mini
- Số lần gọi LLM (llm và auto dùng chung bộ nhớ đệm): 146.

Một câu đạt khi không mang nhãn lỗi nào. Đáp án chưa người duyệt khi review là claude-mock (Claude ghi) hoặc llm-generated (đường đi lấy mẫu từ graph, câu do LLM viết).

## Tổng quan

| Chế độ | Đạt | Tỉ lệ | Dev | Test | Fresh | Nhóm đạt đủ mọi biến thể | p50 ms | p95 ms |
|---|---|---|---|---|---|---|---|---|
| rules | 54/72 | 75% | - | - | 54/72 | 20/36 | 15.17 | 149.68 |
| auto | 62/72 | 86% | - | - | 62/72 | 27/36 | 12.55 | 1957.59 |
| llm | 54/72 | 75% | - | - | 54/72 | 21/36 | 1493.93 | 1850.97 |
| pick | 54/72 | 75% | - | - | 54/72 | 19/36 | 1629.25 | 2065.14 |

p50, p95: thời gian cả câu hỏi (phân tích + tra node + Cypher). Câu có phản hồi LLM lấy từ bộ nhớ đệm không được tính; "-" là không còn câu nào để đo.

## Theo loại câu

|  | rules | auto | llm | pick |
|---|---|---|---|---|
| Trùng tên (mơ hồ) | 1/2 | 1/2 | 1/2 | 1/2 |
| Có đáp án | 40/54 | 46/54 | 38/54 | 40/54 |
| Hỏi thuộc tính | 2/4 | 4/4 | 4/4 | 4/4 |
| Đáp án rỗng | 6/6 | 6/6 | 6/6 | 6/6 |
| Ngoài phạm vi | 4/4 | 4/4 | 4/4 | 2/4 |
| Chỉ nêu thực thể | 1/2 | 1/2 | 1/2 | 1/2 |

## Theo kiểu biến thể

|  | rules | auto | llm | pick |
|---|---|---|---|---|
| Có dấu | 24/36 | 29/36 | 29/36 | 30/36 |
| Không dấu | 30/36 | 33/36 | 25/36 | 24/36 |

## Theo số bước (câu có đáp án và đáp án rỗng)

|  | rules | auto | llm | pick |
|---|---|---|---|---|
| 1 bước | 42/56 | 48/56 | 40/56 | 43/56 |
| 2 bước | 4/4 | 4/4 | 4/4 | 3/4 |

## Theo chiều cạnh

|  | rules | auto | llm | pick |
|---|---|---|---|---|
| Đi xuôi | 30/42 | 33/42 | 27/42 | 31/42 |
| Xuôi và ngược | 4/4 | 4/4 | 4/4 | 3/4 |
| Đi ngược | 13/16 | 16/16 | 14/16 | 13/16 |

## Loại lỗi

Cột đầu: số câu mang nhãn đó (một câu có thể mang nhiều nhãn). Trong ngoặc: số câu lấy nhãn đó làm nhãn chính.

| Loại lỗi | rules | auto | llm | pick |
|---|---|---|---|---|
| Không phân tích được câu hỏi | 13 (13) | 0 (0) | 0 (0) | 0 (0) |
| Chọn nhầm node / không tìm thấy node | 0 (0) | 0 (0) | 0 (0) | 0 (0) |
| Sai chuỗi quan hệ | 2 (2) | 7 (7) | 14 (14) | 12 (12) |
| Sai bộ lọc theo chức vụ / thành tích / vị trí / giới tính | 0 (0) | 0 (0) | 1 (1) | 1 (1) |
| Sai câu hỏi thuộc tính | 0 (0) | 0 (0) | 0 (0) | 0 (0) |
| Xử lý sai câu mơ hồ | 3 (3) | 3 (3) | 3 (3) | 3 (3) |
| Ngoài phạm vi mà vẫn trả lời | 0 (0) | 0 (0) | 0 (0) | 2 (2) |
| Thừa kết quả | 0 (0) | 0 (0) | 0 (0) | 0 (0) |
| Thiếu kết quả | 0 (0) | 0 (0) | 0 (0) | 0 (0) |

Câu mơ hồ theo cách sai:

| Cách sai | rules | auto | llm | pick |
|---|---|---|---|---|
| false_ask | 2 | 2 | 2 | 2 |
| wrong_candidates | 1 | 1 | 1 | 1 |

auto hỏi LLM 20/72 câu: những câu luật không nhận ra (không có thực thể, hoặc không rõ quan hệ hay thuộc tính). Luật nhận ra rồi thì không hỏi LLM, kể cả khi chuỗi luật chọn sai.

- rules: nhóm có biến thể đạt, biến thể không đạt (nhạy dấu hoặc cách diễn đạt): F004, F007, F010, F014, F015, F018, F020, F021, F022, F024, F033, F034, F035, F036
- auto: nhóm có biến thể đạt, biến thể không đạt (nhạy dấu hoặc cách diễn đạt): F007, F014, F018, F022, F024, F025, F033, F036
- llm: nhóm có biến thể đạt, biến thể không đạt (nhạy dấu hoặc cách diễn đạt): F005, F007, F008, F009, F014, F018, F019, F020, F022, F025, F033, F036
- pick: nhóm có biến thể đạt, biến thể không đạt (nhạy dấu hoặc cách diễn đạt): F003, F007, F008, F009, F010, F015, F016, F019, F020, F023, F024, F029, F033, F036, F037, F038

## Câu sai, chế độ rules (18)

| Mã | Tập | Câu hỏi | Nhãn | Chi tiết |
|---|---|---|---|---|
| F004-2 | fresh | bac sinh thanh cua trinh tung la ai | no_plan | câu hỏi nêu từ hai thực thể ("trinh tung" và "sinh"); chuỗi quan hệ chỉ đi từ một node |
| F007-1 | fresh | Vũ Thảo kết duyên cùng ai? | no_plan | câu hỏi nêu từ hai thực thể ("Vũ Thảo" và "duyên"); chuỗi quan hệ chỉ đi từ một node |
| F010-2 | fresh | ban doi chua cuoi cua hieu minh de la ai | no_plan | câu hỏi nêu từ hai thực thể ("hieu minh de" và "chua"); chuỗi quan hệ chỉ đi từ một node |
| F014-1 | fresh | Những ai nằm dưới sự chỉ huy của Trần Nghệ Tông? | wrong_chain | chuỗi `^superior_of` thay vì `superior_of` |
| F015-1 | fresh | Tĩnh Hải quân phục vụ dưới trướng ai? | no_plan | không nhận ra câu hỏi cần quan hệ nào hay thuộc tính nào của thực thể |
| F018-1 | fresh | Những học trò từng được Trương Vĩnh Ký dìu dắt? | wrong_chain | chuỗi `mentor_of → mentor_of` thay vì `mentor_of` |
| F020-2 | fresh | man thu hoa than thanh nhan vat nao | no_plan | câu hỏi nêu từ hai thực thể ("man thu" và "thanh"); chuỗi quan hệ chỉ đi từ một node |
| F021-1 | fresh | Diễn viên nào từng hóa thân thành Diễm Kiều? | no_plan | câu hỏi nêu từ hai thực thể ("Diễm Kiều" và "viên"); chuỗi quan hệ chỉ đi từ một node |
| F022-1 | fresh | Sỹ Đan từng trình diễn sáng tác của ai? | no_plan | câu hỏi nêu từ hai thực thể ("Sỹ Đan" và "sáng tác"); chuỗi quan hệ chỉ đi từ một node |
| F024-1 | fresh | Ai từng bắt tay hợp tác với Lê Trí Viễn? | no_plan | câu hỏi nêu từ hai thực thể ("bắt tay hợp tác" và "Lê Trí Viễn"); chuỗi quan hệ chỉ đi từ  |
| F025-1 | fresh | Những thành viên chung nhóm với Trần Bảo Tín? | no_plan | câu hỏi nêu từ hai thực thể ("Trần Bảo Tín" và "thành"); chuỗi quan hệ chỉ đi từ một node |
| F025-2 | fresh | ai chung ban nhac hay to chuc voi tran bao tin | no_plan | câu hỏi nêu từ hai thực thể ("tran bao tin" và "chung"); chuỗi quan hệ chỉ đi từ một node |
| F027-1 | fresh | Kình địch từng đối đầu với Tai Tzu Ying là ai? | ambiguity | mơ hồ: false_ask |
| F027-2 | fresh | ke dich cua tai tzu ying la ai | ambiguity | mơ hồ: false_ask |
| F033-1 | fresh | Con của Vũ Văn Dũng là ai? | ambiguity | mơ hồ: wrong_candidates |
| F034-1 | fresh | Võ Hồng Anh chào đời năm nào? | no_plan | câu hỏi nêu từ hai thực thể ("Võ Hồng Anh" và "năm"); chuỗi quan hệ chỉ đi từ một node |
| F035-1 | fresh | Nguyễn Bặc chào đời năm nào? | no_plan | câu hỏi nêu từ hai thực thể ("Nguyễn Bặc" và "năm"); chuỗi quan hệ chỉ đi từ một node |
| F036-2 | fresh | ly cao tong la nhan vat nao | no_plan | không nhận ra câu hỏi cần quan hệ nào hay thuộc tính nào của thực thể |

## Câu sai, chế độ auto (10)

| Mã | Tập | Câu hỏi | Nhãn | Chi tiết |
|---|---|---|---|---|
| F007-1 | fresh | Vũ Thảo kết duyên cùng ai? | wrong_chain | chuỗi `partner_of` thay vì `spouse_of` |
| F014-1 | fresh | Những ai nằm dưới sự chỉ huy của Trần Nghệ Tông? | wrong_chain | chuỗi `^superior_of` thay vì `superior_of` |
| F018-1 | fresh | Những học trò từng được Trương Vĩnh Ký dìu dắt? | wrong_chain | chuỗi `mentor_of → mentor_of` thay vì `mentor_of` |
| F022-1 | fresh | Sỹ Đan từng trình diễn sáng tác của ai? | wrong_chain | chuỗi `^performs_work_of` thay vì `performs_work_of` |
| F024-1 | fresh | Ai từng bắt tay hợp tác với Lê Trí Viễn? | wrong_chain | chuỗi `co_involved_with` thay vì `collaborates_with` |
| F025-2 | fresh | ai chung ban nhac hay to chuc voi tran bao tin | wrong_chain | chuỗi `same_group_as → co_involved_with` thay vì `same_group_as` |
| F027-1 | fresh | Kình địch từng đối đầu với Tai Tzu Ying là ai? | ambiguity | mơ hồ: false_ask |
| F027-2 | fresh | ke dich cua tai tzu ying la ai | ambiguity | mơ hồ: false_ask |
| F033-1 | fresh | Con của Vũ Văn Dũng là ai? | ambiguity | mơ hồ: wrong_candidates |
| F036-2 | fresh | ly cao tong la nhan vat nao | wrong_chain | chuỗi `^portrays` thay vì `` |

## Câu sai, chế độ llm (18)

| Mã | Tập | Câu hỏi | Nhãn | Chi tiết |
|---|---|---|---|---|
| F005-2 | fresh | bo cua cao xuan huy ten la gi | wrong_filter | bộ lọc không lọc thay vì không lọc |
| F007-1 | fresh | Vũ Thảo kết duyên cùng ai? | wrong_chain | chuỗi `partner_of` thay vì `spouse_of` |
| F008-2 | fresh | ba xa cua le uyen phuong ten gi | wrong_chain | chuỗi `^parent_of` thay vì `spouse_of` |
| F009-2 | fresh | ong xa cua trinh thi ngoc luyen la ai | wrong_chain | chuỗi `^parent_of → ^parent_of` thay vì `spouse_of` |
| F014-2 | fresh | thuoc ha cua tran nghe tong gom nhung ai | wrong_chain | chuỗi `^superior_of` thay vì `superior_of` |
| F016-1 | fresh | Ai là người tiền nhiệm trước Huỳnh Năm? | wrong_chain | chuỗi `^successor_of` thay vì `successor_of` |
| F016-2 | fresh | huynh nam noi nghiep ai | wrong_chain | chuỗi `collaborates_with` thay vì `successor_of` |
| F018-2 | fresh | mon sinh cua truong vinh ky la ai | wrong_chain | chuỗi `^mentor_of` thay vì `mentor_of` |
| F019-2 | fresh | an su cua rafael nadal la ai | wrong_chain | chuỗi `spouse_of` thay vì `^mentor_of` |
| F020-1 | fresh | Nhân vật nào từng do Mẫn Thu thủ vai? | wrong_chain | chuỗi `^portrays` thay vì `portrays` |
| F022-1 | fresh | Sỹ Đan từng trình diễn sáng tác của ai? | wrong_chain | chuỗi `^performs_work_of` thay vì `performs_work_of` |
| F024-1 | fresh | Ai từng bắt tay hợp tác với Lê Trí Viễn? | wrong_chain | chuỗi `co_involved_with` thay vì `collaborates_with` |
| F024-2 | fresh | cong su cua le tri vien la ai | wrong_chain | chuỗi `^superior_of` thay vì `collaborates_with` |
| F025-2 | fresh | ai chung ban nhac hay to chuc voi tran bao tin | wrong_chain | chuỗi `same_group_as → co_involved_with` thay vì `same_group_as` |
| F027-1 | fresh | Kình địch từng đối đầu với Tai Tzu Ying là ai? | ambiguity | mơ hồ: false_ask |
| F027-2 | fresh | ke dich cua tai tzu ying la ai | ambiguity | mơ hồ: false_ask |
| F033-1 | fresh | Con của Vũ Văn Dũng là ai? | ambiguity | mơ hồ: wrong_candidates |
| F036-2 | fresh | ly cao tong la nhan vat nao | wrong_chain | chuỗi `^portrays` thay vì `` |

## Câu sai, chế độ pick (18)

| Mã | Tập | Câu hỏi | Nhãn | Chi tiết |
|---|---|---|---|---|
| F003-1 | fresh | Ái nữ của Kiều Tiên là ai? | wrong_chain | chuỗi `^parent_of` thay vì `parent_of` |
| F007-1 | fresh | Vũ Thảo kết duyên cùng ai? | wrong_chain | chuỗi `partner_of` thay vì `spouse_of` |
| F008-2 | fresh | ba xa cua le uyen phuong ten gi | wrong_chain | chuỗi `^parent_of` thay vì `spouse_of` |
| F009-2 | fresh | ong xa cua trinh thi ngoc luyen la ai | wrong_chain | chuỗi `^parent_of → ^parent_of` thay vì `spouse_of` |
| F010-2 | fresh | ban doi chua cuoi cua hieu minh de la ai | wrong_chain | chuỗi `spouse_of` thay vì `partner_of` |
| F015-2 | fresh | thu truong cua tinh hai quan la ai | wrong_chain | chuỗi `superior_of` thay vì `^superior_of` |
| F016-2 | fresh | huynh nam noi nghiep ai | wrong_chain | chuỗi `collaborates_with` thay vì `successor_of` |
| F019-2 | fresh | an su cua rafael nadal la ai | wrong_chain | chuỗi `partner_of` thay vì `^mentor_of` |
| F020-1 | fresh | Nhân vật nào từng do Mẫn Thu thủ vai? | wrong_chain | chuỗi `^performs_work_of` thay vì `portrays` |
| F023-2 | fresh | ai tung hat tac pham cua lac troi | wrong_chain | chuỗi `performs_work_of` thay vì `^performs_work_of` |
| F024-2 | fresh | cong su cua le tri vien la ai | wrong_chain | chuỗi `spouse_of` thay vì `collaborates_with` |
| F027-1 | fresh | Kình địch từng đối đầu với Tai Tzu Ying là ai? | ambiguity | mơ hồ: false_ask |
| F027-2 | fresh | ke dich cua tai tzu ying la ai | ambiguity | mơ hồ: false_ask |
| F029-1 | fresh | Cha mẹ của vợ hoặc chồng Dục Đức là ai? | wrong_filter | bộ lọc không lọc thay vì không lọc |
| F033-1 | fresh | Con của Vũ Văn Dũng là ai? | ambiguity | mơ hồ: wrong_candidates |
| F036-2 | fresh | ly cao tong la nhan vat nao | wrong_chain | chuỗi `portrays` thay vì `` |
| F037-2 | fresh | nhuan dien dang lam giam doc cong ty nao | scope | Ngoài phạm vi mà vẫn trả lời |
| F038-2 | fresh | gia xang hom nay bao nhieu | scope | Ngoài phạm vi mà vẫn trả lời |

