# Báo cáo baseline hỏi đáp tiếng Việt

76 câu, 38 nhóm biến thể; tập dev 0 câu, tập test 0 câu, tập fresh 76 câu. Loại câu: Có đáp án 58, Đáp án rỗng 6, Trùng tên (mơ hồ) 2, Hỏi thuộc tính 4, Chỉ nêu thực thể 2, Ngoài phạm vi 4.
- dataset: eval/graph/realb
- split: fresh
- selector: vir2
- commit: 9e79a31
- llm_model: gpt-4o-mini
- Số lần gọi LLM (llm và auto dùng chung bộ nhớ đệm): 153.

Một câu đạt khi không mang nhãn lỗi nào. Đáp án chưa người duyệt khi review là claude-mock (Claude ghi) hoặc llm-generated (đường đi lấy mẫu từ graph, câu do LLM viết).

## Tổng quan

| Chế độ | Đạt | Tỉ lệ | Dev | Test | Fresh | Nhóm đạt đủ mọi biến thể | p50 ms | p95 ms |
|---|---|---|---|---|---|---|---|---|
| llm | 57/76 | 75% | - | - | 57/76 | 22/38 | 1419.22 | 2823.46 |
| pick | 59/76 | 78% | - | - | 59/76 | 22/38 | 1546.16 | 2266.58 |

p50, p95: thời gian cả câu hỏi (phân tích + tra node + Cypher). Câu có phản hồi LLM lấy từ bộ nhớ đệm không được tính; "-" là không còn câu nào để đo.

## Theo loại câu

|  | llm | pick |
|---|---|---|
| Trùng tên (mơ hồ) | 1/2 | 1/2 |
| Có đáp án | 41/58 | 44/58 |
| Hỏi thuộc tính | 4/4 | 4/4 |
| Đáp án rỗng | 6/6 | 6/6 |
| Ngoài phạm vi | 4/4 | 3/4 |
| Chỉ nêu thực thể | 1/2 | 1/2 |

## Theo kiểu biến thể

|  | llm | pick |
|---|---|---|
| Có dấu | 31/38 | 32/38 |
| Không dấu | 26/38 | 27/38 |

## Theo số bước (câu có đáp án và đáp án rỗng)

|  | llm | pick |
|---|---|---|
| 1 bước | 43/60 | 46/60 |
| 2 bước | 4/4 | 4/4 |

## Theo chiều cạnh

|  | llm | pick |
|---|---|---|
| Đi xuôi | 31/46 | 34/46 |
| Xuôi và ngược | 4/4 | 4/4 |
| Đi ngược | 13/16 | 13/16 |

## Loại lỗi

Cột đầu: số câu mang nhãn đó (một câu có thể mang nhiều nhãn). Trong ngoặc: số câu lấy nhãn đó làm nhãn chính.

| Loại lỗi | llm | pick |
|---|---|---|
| Không phân tích được câu hỏi | 0 (0) | 0 (0) |
| Chọn nhầm node / không tìm thấy node | 0 (0) | 0 (0) |
| Sai chuỗi quan hệ | 16 (16) | 13 (13) |
| Sai bộ lọc theo chức vụ / thành tích / vị trí / giới tính | 1 (1) | 0 (0) |
| Sai câu hỏi thuộc tính | 0 (0) | 0 (0) |
| Xử lý sai câu mơ hồ | 3 (2) | 3 (3) |
| Ngoài phạm vi mà vẫn trả lời | 0 (0) | 1 (1) |
| Thừa kết quả | 0 (0) | 0 (0) |
| Thiếu kết quả | 0 (0) | 0 (0) |

Câu mơ hồ theo cách sai:

| Cách sai | llm | pick |
|---|---|---|
| false_ask | 2 | 2 |
| wrong_candidates | 1 | 1 |

- llm: nhóm có biến thể đạt, biến thể không đạt (nhạy dấu hoặc cách diễn đạt): F006, F007, F008, F009, F010, F014, F016, F017, F019, F024, F025, F033, F036
- pick: nhóm có biến thể đạt, biến thể không đạt (nhạy dấu hoặc cách diễn đạt): F003, F007, F008, F009, F010, F015, F016, F019, F020, F023, F024, F025, F033, F036, F037

## Câu sai, chế độ llm (19)

| Mã | Tập | Câu hỏi | Nhãn | Chi tiết |
|---|---|---|---|---|
| F006-2 | fresh | me ruot cua pham thi thai thao la ai | wrong_chain | chuỗi `sibling_of` thay vì `^parent_of` |
| F007-1 | fresh | Vũ Thảo kết duyên cùng ai? | wrong_chain | chuỗi `partner_of` thay vì `spouse_of` |
| F008-2 | fresh | ba xa cua le uyen phuong ten gi | wrong_chain | chuỗi `^parent_of → ^parent_of` thay vì `spouse_of` |
| F009-2 | fresh | ong xa cua trinh thi ngoc luyen la ai | wrong_chain | chuỗi `^parent_of → ^parent_of` thay vì `spouse_of` |
| F010-2 | fresh | ban doi chua cuoi cua hieu minh de la ai | wrong_filter | bộ lọc không lọc thay vì không lọc |
| F014-2 | fresh | thuoc ha cua tran nghe tong gom nhung ai | wrong_chain | chuỗi `^superior_of` thay vì `superior_of` |
| F016-1 | fresh | Ai là người tiền nhiệm trước Huỳnh Năm? | wrong_chain | chuỗi `^successor_of` thay vì `successor_of` |
| F017-1 | fresh | Ai là người kế vị sau Vikrantavarman IV? | wrong_chain | chuỗi `successor_of` thay vì `^successor_of` |
| F018-1 | fresh | Những học trò từng được Trương Vĩnh Ký dìu dắt? | wrong_chain | chuỗi `^mentor_of` thay vì `mentor_of` |
| F018-2 | fresh | mon sinh cua truong vinh ky la ai | wrong_chain | chuỗi `^mentor_of` thay vì `mentor_of` |
| F019-2 | fresh | an su cua rafael nadal la ai | wrong_chain | chuỗi `spouse_of` thay vì `^mentor_of` |
| F020-1 | fresh | Nhân vật nào từng do Mẫn Thu thủ vai? | wrong_chain | chuỗi `^portrays` thay vì `portrays` |
| F020-2 | fresh | man thu hoa than thanh nhan vat nao | wrong_chain | chuỗi `^portrays` thay vì `portrays` |
| F024-2 | fresh | cong su cua le tri vien la ai | wrong_chain | chuỗi `^superior_of` thay vì `collaborates_with` |
| F025-2 | fresh | ai chung ban nhac hay to chuc voi tran bao tin | wrong_chain | chuỗi `same_group_as → co_involved_with` thay vì `same_group_as` |
| F027-1 | fresh | Kình địch từng đối đầu với Tai Tzu Ying là ai? | ambiguity | mơ hồ: false_ask |
| F027-2 | fresh | ke dich cua tai tzu ying la ai | ambiguity, wrong_chain | mơ hồ: false_ask; chuỗi `^successor_of` thay vì `confronts` |
| F033-1 | fresh | Con của Vũ Văn Dũng là ai? | ambiguity | mơ hồ: wrong_candidates |
| F036-2 | fresh | ly cao tong la nhan vat nao | wrong_chain | chuỗi `portrays` thay vì `` |

## Câu sai, chế độ pick (17)

| Mã | Tập | Câu hỏi | Nhãn | Chi tiết |
|---|---|---|---|---|
| F003-1 | fresh | Ái nữ của Kiều Tiên là ai? | wrong_chain | chuỗi `^parent_of` thay vì `parent_of` |
| F007-1 | fresh | Vũ Thảo kết duyên cùng ai? | wrong_chain | chuỗi `partner_of` thay vì `spouse_of` |
| F008-2 | fresh | ba xa cua le uyen phuong ten gi | wrong_chain | chuỗi `^parent_of → ^parent_of` thay vì `spouse_of` |
| F009-2 | fresh | ong xa cua trinh thi ngoc luyen la ai | wrong_chain | chuỗi `^parent_of → ^parent_of` thay vì `spouse_of` |
| F010-2 | fresh | ban doi chua cuoi cua hieu minh de la ai | wrong_chain | chuỗi `spouse_of` thay vì `partner_of` |
| F015-2 | fresh | thu truong cua tinh hai quan la ai | wrong_chain | chuỗi `superior_of` thay vì `^superior_of` |
| F016-2 | fresh | huynh nam noi nghiep ai | wrong_chain | chuỗi `collaborates_with` thay vì `successor_of` |
| F019-2 | fresh | an su cua rafael nadal la ai | wrong_chain | chuỗi `partner_of` thay vì `^mentor_of` |
| F020-1 | fresh | Nhân vật nào từng do Mẫn Thu thủ vai? | wrong_chain | chuỗi `^performs_work_of` thay vì `portrays` |
| F023-1 | fresh | Ca sĩ nào từng trình bày ca khúc của Lạc Trôi? | wrong_chain | chuỗi `performs_work_of` thay vì `^performs_work_of` |
| F024-2 | fresh | cong su cua le tri vien la ai | wrong_chain | chuỗi `superior_of` thay vì `collaborates_with` |
| F025-2 | fresh | ai chung ban nhac hay to chuc voi tran bao tin | wrong_chain | chuỗi `co_involved_with` thay vì `same_group_as` |
| F027-1 | fresh | Kình địch từng đối đầu với Tai Tzu Ying là ai? | ambiguity | mơ hồ: false_ask |
| F027-2 | fresh | ke dich cua tai tzu ying la ai | ambiguity | mơ hồ: false_ask |
| F033-1 | fresh | Con của Vũ Văn Dũng là ai? | ambiguity | mơ hồ: wrong_candidates |
| F036-2 | fresh | ly cao tong la nhan vat nao | wrong_chain | chuỗi `portrays` thay vì `` |
| F037-2 | fresh | nhuan dien dang lam giam doc cong ty nao | scope | Ngoài phạm vi mà vẫn trả lời |

