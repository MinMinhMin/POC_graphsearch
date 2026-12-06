# Báo cáo baseline hỏi đáp tiếng Việt

76 câu, 38 nhóm biến thể; tập dev 0 câu, tập test 0 câu, tập fresh 76 câu. Loại câu: Có đáp án 58, Đáp án rỗng 6, Trùng tên (mơ hồ) 2, Hỏi thuộc tính 4, Chỉ nêu thực thể 2, Ngoài phạm vi 4.
- dataset: eval/graph/realb
- split: fresh
- selector: fixed
- commit: 9e79a31
- llm_model: gpt-4o-mini
- Số lần gọi LLM (llm và auto dùng chung bộ nhớ đệm): 153.

Một câu đạt khi không mang nhãn lỗi nào. Đáp án chưa người duyệt khi review là claude-mock (Claude ghi) hoặc llm-generated (đường đi lấy mẫu từ graph, câu do LLM viết).

## Tổng quan

| Chế độ | Đạt | Tỉ lệ | Dev | Test | Fresh | Nhóm đạt đủ mọi biến thể | p50 ms | p95 ms |
|---|---|---|---|---|---|---|---|---|
| llm | 49/76 | 64% | - | - | 49/76 | 19/38 | 1399.28 | 1673.16 |
| pick | 43/76 | 57% | - | - | 43/76 | 12/38 | 1504.57 | 1915.36 |

p50, p95: thời gian cả câu hỏi (phân tích + tra node + Cypher). Câu có phản hồi LLM lấy từ bộ nhớ đệm không được tính; "-" là không còn câu nào để đo.

## Theo loại câu

|  | llm | pick |
|---|---|---|
| Trùng tên (mơ hồ) | 1/2 | 1/2 |
| Có đáp án | 36/58 | 31/58 |
| Hỏi thuộc tính | 4/4 | 4/4 |
| Đáp án rỗng | 3/6 | 3/6 |
| Ngoài phạm vi | 3/4 | 2/4 |
| Chỉ nêu thực thể | 2/2 | 2/2 |

## Theo kiểu biến thể

|  | llm | pick |
|---|---|---|
| Có dấu | 28/38 | 26/38 |
| Không dấu | 21/38 | 17/38 |

## Theo số bước (câu có đáp án và đáp án rỗng)

|  | llm | pick |
|---|---|---|
| 1 bước | 38/60 | 32/60 |
| 2 bước | 1/4 | 2/4 |

## Theo chiều cạnh

|  | llm | pick |
|---|---|---|
| Đi xuôi | 25/46 | 23/46 |
| Xuôi và ngược | 1/4 | 2/4 |
| Đi ngược | 14/16 | 10/16 |

## Loại lỗi

Cột đầu: số câu mang nhãn đó (một câu có thể mang nhiều nhãn). Trong ngoặc: số câu lấy nhãn đó làm nhãn chính.

| Loại lỗi | llm | pick |
|---|---|---|
| Không phân tích được câu hỏi | 0 (0) | 0 (0) |
| Chọn nhầm node / không tìm thấy node | 0 (0) | 0 (0) |
| Sai chuỗi quan hệ | 20 (20) | 26 (26) |
| Sai bộ lọc theo chức vụ / thành tích / vị trí / giới tính | 4 (4) | 2 (2) |
| Sai câu hỏi thuộc tính | 0 (0) | 0 (0) |
| Xử lý sai câu mơ hồ | 3 (2) | 3 (3) |
| Ngoài phạm vi mà vẫn trả lời | 1 (1) | 2 (2) |
| Thừa kết quả | 0 (0) | 0 (0) |
| Thiếu kết quả | 0 (0) | 0 (0) |

Câu mơ hồ theo cách sai:

| Cách sai | llm | pick |
|---|---|---|
| false_ask | 2 | 2 |
| wrong_candidates | 1 | 1 |

- llm: nhóm có biến thể đạt, biến thể không đạt (nhạy dấu hoặc cách diễn đạt): F001, F005, F008, F009, F019, F024, F025, F028, F030, F033, F037
- pick: nhóm có biến thể đạt, biến thể không đạt (nhạy dấu hoặc cách diễn đạt): F002, F003, F005, F010, F014, F016, F018, F019, F020, F021, F023, F024, F025, F028, F029, F030, F031, F032, F033

## Câu sai, chế độ llm (27)

| Mã | Tập | Câu hỏi | Nhãn | Chi tiết |
|---|---|---|---|---|
| F001-1 | fresh | Đời con của Alan Thicke có những ai? | wrong_filter | bộ lọc không lọc thay vì không lọc |
| F005-2 | fresh | bo cua cao xuan huy ten la gi | wrong_filter | bộ lọc không lọc thay vì không lọc |
| F007-1 | fresh | Vũ Thảo kết duyên cùng ai? | wrong_chain | chuỗi `partner_of` thay vì `spouse_of` |
| F007-2 | fresh | vu thao ket hon voi ai | wrong_chain | chuỗi `partner_of` thay vì `spouse_of` |
| F008-2 | fresh | ba xa cua le uyen phuong ten gi | wrong_chain | chuỗi `^parent_of` thay vì `spouse_of` |
| F009-2 | fresh | ong xa cua trinh thi ngoc luyen la ai | wrong_chain | chuỗi `^parent_of` thay vì `spouse_of` |
| F014-1 | fresh | Những ai nằm dưới sự chỉ huy của Trần Nghệ Tông? | wrong_chain | chuỗi `^superior_of` thay vì `superior_of` |
| F014-2 | fresh | thuoc ha cua tran nghe tong gom nhung ai | wrong_chain | chuỗi `^parent_of` thay vì `superior_of` |
| F016-1 | fresh | Ai là người tiền nhiệm trước Huỳnh Năm? | wrong_chain | chuỗi `^successor_of` thay vì `successor_of` |
| F016-2 | fresh | huynh nam noi nghiep ai | wrong_chain | chuỗi `^successor_of` thay vì `successor_of` |
| F018-1 | fresh | Những học trò từng được Trương Vĩnh Ký dìu dắt? | wrong_chain | chuỗi `^mentor_of` thay vì `mentor_of` |
| F018-2 | fresh | mon sinh cua truong vinh ky la ai | wrong_chain | chuỗi `^parent_of` thay vì `mentor_of` |
| F019-2 | fresh | an su cua rafael nadal la ai | wrong_chain | chuỗi `spouse_of` thay vì `^mentor_of` |
| F020-1 | fresh | Nhân vật nào từng do Mẫn Thu thủ vai? | wrong_chain | chuỗi `^portrays` thay vì `portrays` |
| F020-2 | fresh | man thu hoa than thanh nhan vat nao | wrong_chain | chuỗi `performs_work_of` thay vì `portrays` |
| F024-2 | fresh | cong su cua le tri vien la ai | wrong_chain | chuỗi `^superior_of` thay vì `collaborates_with` |
| F025-2 | fresh | ai chung ban nhac hay to chuc voi tran bao tin | wrong_chain | chuỗi `same_group_as → same_group_as` thay vì `same_group_as` |
| F027-1 | fresh | Kình địch từng đối đầu với Tai Tzu Ying là ai? | ambiguity | mơ hồ: false_ask |
| F027-2 | fresh | ke dich cua tai tzu ying la ai | ambiguity, wrong_chain | mơ hồ: false_ask; chuỗi `^successor_of` thay vì `confronts` |
| F028-2 | fresh | cap duoi cua cap tren nguyen van tin la ai | wrong_chain | chuỗi `^superior_of` thay vì `^superior_of → superior_of` |
| F029-1 | fresh | Cha mẹ của vợ hoặc chồng Dục Đức là ai? | wrong_filter | bộ lọc không lọc thay vì không lọc |
| F029-2 | fresh | bo me cua vo hoac chong duc duc la ai | wrong_filter | bộ lọc không lọc thay vì không lọc |
| F030-2 | fresh | ai tung cong tac cung ho quy ty | wrong_chain | chuỗi `co_involved_with` thay vì `collaborates_with` |
| F032-1 | fresh | Đệ tử của Hương Trần gồm những ai? | wrong_chain | chuỗi `^mentor_of` thay vì `mentor_of` |
| F032-2 | fresh | de tu cua huong tran gom nhung ai | wrong_chain | chuỗi `parent_of` thay vì `mentor_of` |
| F033-1 | fresh | Con của Vũ Văn Dũng là ai? | ambiguity | mơ hồ: wrong_candidates |
| F037-2 | fresh | nhuan dien dang lam giam doc cong ty nao | scope | Ngoài phạm vi mà vẫn trả lời |

## Câu sai, chế độ pick (33)

| Mã | Tập | Câu hỏi | Nhãn | Chi tiết |
|---|---|---|---|---|
| F002-2 | fresh | con trai ton that tung la ai | wrong_filter | bộ lọc không lọc thay vì không lọc |
| F003-1 | fresh | Ái nữ của Kiều Tiên là ai? | wrong_chain | chuỗi `^parent_of` thay vì `parent_of` |
| F005-2 | fresh | bo cua cao xuan huy ten la gi | wrong_chain | chuỗi `business_partner_of` thay vì `^parent_of` |
| F007-1 | fresh | Vũ Thảo kết duyên cùng ai? | wrong_chain | chuỗi `partner_of` thay vì `spouse_of` |
| F007-2 | fresh | vu thao ket hon voi ai | wrong_chain | chuỗi `partner_of` thay vì `spouse_of` |
| F008-1 | fresh | Phu nhân của Lê Uyên Phương là ai? | wrong_chain | chuỗi `partner_of` thay vì `spouse_of` |
| F008-2 | fresh | ba xa cua le uyen phuong ten gi | wrong_chain | chuỗi `^parent_of` thay vì `spouse_of` |
| F009-1 | fresh | Phu quân của Trịnh Thị Ngọc Luyện là ai? | wrong_chain | chuỗi `partner_of` thay vì `spouse_of` |
| F009-2 | fresh | ong xa cua trinh thi ngoc luyen la ai | wrong_chain | chuỗi `^parent_of` thay vì `spouse_of` |
| F010-2 | fresh | ban doi chua cuoi cua hieu minh de la ai | wrong_chain | chuỗi `business_partner_of` thay vì `partner_of` |
| F014-2 | fresh | thuoc ha cua tran nghe tong gom nhung ai | wrong_chain | chuỗi `business_partner_of` thay vì `superior_of` |
| F015-1 | fresh | Tĩnh Hải quân phục vụ dưới trướng ai? | wrong_chain | chuỗi `superior_of` thay vì `^superior_of` |
| F015-2 | fresh | thu truong cua tinh hai quan la ai | wrong_chain | chuỗi `superior_of` thay vì `^superior_of` |
| F016-2 | fresh | huynh nam noi nghiep ai | wrong_chain | chuỗi `^successor_of` thay vì `successor_of` |
| F018-2 | fresh | mon sinh cua truong vinh ky la ai | wrong_chain | chuỗi `^mentor_of` thay vì `mentor_of` |
| F019-2 | fresh | an su cua rafael nadal la ai | wrong_chain | chuỗi `partner_of` thay vì `^mentor_of` |
| F020-1 | fresh | Nhân vật nào từng do Mẫn Thu thủ vai? | wrong_chain | chuỗi `^performs_work_of` thay vì `portrays` |
| F021-1 | fresh | Diễn viên nào từng hóa thân thành Diễm Kiều? | wrong_chain | chuỗi `^performs_work_of` thay vì `^portrays` |
| F022-1 | fresh | Sỹ Đan từng trình diễn sáng tác của ai? | wrong_chain | chuỗi `^performs_work_of` thay vì `performs_work_of` |
| F022-2 | fresh | sy dan bieu dien tac pham cua ai | wrong_chain | chuỗi `^performs_work_of` thay vì `performs_work_of` |
| F023-2 | fresh | ai tung hat tac pham cua lac troi | wrong_chain | chuỗi `performs_work_of` thay vì `^performs_work_of` |
| F024-2 | fresh | cong su cua le tri vien la ai | wrong_chain | chuỗi `spouse_of` thay vì `collaborates_with` |
| F025-2 | fresh | ai chung ban nhac hay to chuc voi tran bao tin | wrong_chain | chuỗi `co_involved_with` thay vì `same_group_as` |
| F027-1 | fresh | Kình địch từng đối đầu với Tai Tzu Ying là ai? | ambiguity | mơ hồ: false_ask |
| F027-2 | fresh | ke dich cua tai tzu ying la ai | ambiguity | mơ hồ: false_ask |
| F028-2 | fresh | cap duoi cua cap tren nguyen van tin la ai | wrong_chain | chuỗi `superior_of` thay vì `^superior_of → superior_of` |
| F029-2 | fresh | bo me cua vo hoac chong duc duc la ai | wrong_chain | chuỗi `^parent_of` thay vì `spouse_of → ^parent_of` |
| F030-2 | fresh | ai tung cong tac cung ho quy ty | wrong_chain | chuỗi `co_involved_with` thay vì `collaborates_with` |
| F031-1 | fresh | Con trai của Phan Võ tên là gì? | wrong_filter | bộ lọc không lọc thay vì không lọc |
| F032-2 | fresh | de tu cua huong tran gom nhung ai | wrong_chain | chuỗi `parent_of` thay vì `mentor_of` |
| F033-1 | fresh | Con của Vũ Văn Dũng là ai? | ambiguity | mơ hồ: wrong_candidates |
| F037-1 | fresh | Nhuận Điền tốt nghiệp trường đại học nào? | scope | Ngoài phạm vi mà vẫn trả lời |
| F037-2 | fresh | nhuan dien dang lam giam doc cong ty nao | scope | Ngoài phạm vi mà vẫn trả lời |

