# Báo cáo baseline hỏi đáp tiếng Việt

76 câu, 38 nhóm biến thể; tập dev 0 câu, tập test 0 câu, tập fresh 76 câu. Loại câu: Có đáp án 58, Đáp án rỗng 6, Trùng tên (mơ hồ) 2, Hỏi thuộc tính 4, Chỉ nêu thực thể 2, Ngoài phạm vi 4.
- dataset: eval/graph/realb
- split: fresh
- selector: fixed
- commit: 9e79a31
- llm_model: gpt-4o-mini
- Số lần gọi LLM (llm và auto dùng chung bộ nhớ đệm): 155.

Một câu đạt khi không mang nhãn lỗi nào. Đáp án chưa người duyệt khi review là claude-mock (Claude ghi) hoặc llm-generated (đường đi lấy mẫu từ graph, câu do LLM viết).

## Tổng quan

| Chế độ | Đạt | Tỉ lệ | Dev | Test | Fresh | Nhóm đạt đủ mọi biến thể | p50 ms | p95 ms |
|---|---|---|---|---|---|---|---|---|
| rules | 61/76 | 80% | - | - | 61/76 | 24/38 | 12.91 | 38.64 |
| auto | 63/76 | 83% | - | - | 63/76 | 26/38 | 10.32 | 1972.87 |
| llm | 46/76 | 60% | - | - | 46/76 | 18/38 | 1471.06 | 3395.24 |
| pick | 44/76 | 58% | - | - | 44/76 | 14/38 | 1450.83 | 1983.72 |

p50, p95: thời gian cả câu hỏi (phân tích + tra node + Cypher). Câu có phản hồi LLM lấy từ bộ nhớ đệm không được tính; "-" là không còn câu nào để đo.

## Theo loại câu

|  | rules | auto | llm | pick |
|---|---|---|---|---|
| Trùng tên (mơ hồ) | 1/2 | 1/2 | 1/2 | 1/2 |
| Có đáp án | 47/58 | 48/58 | 33/58 | 33/58 |
| Hỏi thuộc tính | 2/4 | 4/4 | 4/4 | 4/4 |
| Đáp án rỗng | 6/6 | 5/6 | 3/6 | 2/6 |
| Ngoài phạm vi | 4/4 | 3/4 | 3/4 | 2/4 |
| Chỉ nêu thực thể | 1/2 | 2/2 | 2/2 | 2/2 |

## Theo kiểu biến thể

|  | rules | auto | llm | pick |
|---|---|---|---|---|
| Có dấu | 28/38 | 32/38 | 26/38 | 27/38 |
| Không dấu | 33/38 | 31/38 | 20/38 | 17/38 |

## Theo số bước (câu có đáp án và đáp án rỗng)

|  | rules | auto | llm | pick |
|---|---|---|---|---|
| 1 bước | 49/60 | 50/60 | 36/60 | 33/60 |
| 2 bước | 4/4 | 3/4 | 0/4 | 2/4 |

## Theo chiều cạnh

|  | rules | auto | llm | pick |
|---|---|---|---|---|
| Đi xuôi | 37/46 | 36/46 | 25/46 | 24/46 |
| Xuôi và ngược | 4/4 | 3/4 | 0/4 | 2/4 |
| Đi ngược | 13/16 | 15/16 | 12/16 | 10/16 |

## Loại lỗi

Cột đầu: số câu mang nhãn đó (một câu có thể mang nhiều nhãn). Trong ngoặc: số câu lấy nhãn đó làm nhãn chính.

| Loại lỗi | rules | auto | llm | pick |
|---|---|---|---|---|
| Không phân tích được câu hỏi | 9 (9) | 0 (0) | 1 (1) | 0 (0) |
| Chọn nhầm node / không tìm thấy node | 0 (0) | 0 (0) | 0 (0) | 0 (0) |
| Sai chuỗi quan hệ | 3 (3) | 8 (8) | 22 (22) | 24 (24) |
| Sai bộ lọc theo chức vụ / thành tích / vị trí / giới tính | 0 (0) | 1 (1) | 4 (4) | 3 (3) |
| Sai câu hỏi thuộc tính | 0 (0) | 0 (0) | 0 (0) | 0 (0) |
| Xử lý sai câu mơ hồ | 3 (3) | 3 (3) | 3 (2) | 3 (3) |
| Ngoài phạm vi mà vẫn trả lời | 0 (0) | 1 (1) | 1 (1) | 2 (2) |
| Thừa kết quả | 0 (0) | 0 (0) | 0 (0) | 0 (0) |
| Thiếu kết quả | 0 (0) | 0 (0) | 0 (0) | 0 (0) |

Câu mơ hồ theo cách sai:

| Cách sai | rules | auto | llm | pick |
|---|---|---|---|---|
| false_ask | 2 | 2 | 2 | 2 |
| wrong_candidates | 1 | 1 | 1 | 1 |

auto hỏi LLM 17/76 câu: những câu luật không nhận ra (không có thực thể, hoặc không rõ quan hệ hay thuộc tính). Luật nhận ra rồi thì không hỏi LLM, kể cả khi chuỗi luật chọn sai.

- rules: nhóm có biến thể đạt, biến thể không đạt (nhạy dấu hoặc cách diễn đạt): F004, F007, F010, F014, F015, F018, F020, F021, F025, F033, F034, F035, F036
- auto: nhóm có biến thể đạt, biến thể không đạt (nhạy dấu hoặc cách diễn đạt): F004, F007, F010, F014, F018, F020, F025, F028, F030, F033, F037
- llm: nhóm có biến thể đạt, biến thể không đạt (nhạy dấu hoặc cách diễn đạt): F005, F008, F010, F019, F022, F024, F025, F030, F033, F037
- pick: nhóm có biến thể đạt, biến thể không đạt (nhạy dấu hoặc cách diễn đạt): F003, F005, F008, F010, F014, F016, F018, F019, F020, F024, F025, F028, F029, F030, F032, F033

## Câu sai, chế độ rules (15)

| Mã | Tập | Câu hỏi | Nhãn | Chi tiết |
|---|---|---|---|---|
| F004-2 | fresh | bac sinh thanh cua trinh tung la ai | no_plan | câu hỏi nêu từ hai thực thể ("trinh tung" và "thanh"); chuỗi quan hệ chỉ đi từ một node |
| F007-1 | fresh | Vũ Thảo kết duyên cùng ai? | no_plan | câu hỏi nêu từ hai thực thể ("Vũ Thảo" và "duyên"); chuỗi quan hệ chỉ đi từ một node |
| F010-2 | fresh | ban doi chua cuoi cua hieu minh de la ai | wrong_chain | chuỗi `spouse_of → partner_of` thay vì `partner_of` |
| F014-1 | fresh | Những ai nằm dưới sự chỉ huy của Trần Nghệ Tông? | wrong_chain | chuỗi `^superior_of` thay vì `superior_of` |
| F015-1 | fresh | Tĩnh Hải quân phục vụ dưới trướng ai? | no_plan | không nhận ra câu hỏi cần quan hệ nào hay thuộc tính nào của thực thể |
| F018-1 | fresh | Những học trò từng được Trương Vĩnh Ký dìu dắt? | wrong_chain | chuỗi `mentor_of → mentor_of` thay vì `mentor_of` |
| F020-2 | fresh | man thu hoa than thanh nhan vat nao | no_plan | câu hỏi nêu từ hai thực thể ("man thu" và "thanh"); chuỗi quan hệ chỉ đi từ một node |
| F021-1 | fresh | Diễn viên nào từng hóa thân thành Diễm Kiều? | no_plan | câu hỏi nêu từ hai thực thể ("Diễm Kiều" và "viên"); chuỗi quan hệ chỉ đi từ một node |
| F025-1 | fresh | Những thành viên chung nhóm với Trần Bảo Tín? | no_plan | câu hỏi nêu từ hai thực thể ("Trần Bảo Tín" và "thành"); chuỗi quan hệ chỉ đi từ một node |
| F027-1 | fresh | Kình địch từng đối đầu với Tai Tzu Ying là ai? | ambiguity | mơ hồ: false_ask |
| F027-2 | fresh | ke dich cua tai tzu ying la ai | ambiguity | mơ hồ: false_ask |
| F033-1 | fresh | Con của Vũ Văn Dũng là ai? | ambiguity | mơ hồ: wrong_candidates |
| F034-1 | fresh | Võ Hồng Anh chào đời năm nào? | no_plan | câu hỏi nêu từ hai thực thể ("Võ Hồng Anh" và "năm"); chuỗi quan hệ chỉ đi từ một node |
| F035-1 | fresh | Nguyễn Bặc chào đời năm nào? | no_plan | câu hỏi nêu từ hai thực thể ("Nguyễn Bặc" và "năm"); chuỗi quan hệ chỉ đi từ một node |
| F036-2 | fresh | ly cao tong la nhan vat nao | no_plan | không nhận ra câu hỏi cần quan hệ nào hay thuộc tính nào của thực thể |

## Câu sai, chế độ auto (13)

| Mã | Tập | Câu hỏi | Nhãn | Chi tiết |
|---|---|---|---|---|
| F004-2 | fresh | bac sinh thanh cua trinh tung la ai | wrong_filter | bộ lọc không lọc thay vì không lọc |
| F007-1 | fresh | Vũ Thảo kết duyên cùng ai? | wrong_chain | chuỗi `partner_of` thay vì `spouse_of` |
| F010-2 | fresh | ban doi chua cuoi cua hieu minh de la ai | wrong_chain | chuỗi `spouse_of → partner_of` thay vì `partner_of` |
| F014-1 | fresh | Những ai nằm dưới sự chỉ huy của Trần Nghệ Tông? | wrong_chain | chuỗi `^superior_of` thay vì `superior_of` |
| F018-1 | fresh | Những học trò từng được Trương Vĩnh Ký dìu dắt? | wrong_chain | chuỗi `mentor_of → mentor_of` thay vì `mentor_of` |
| F020-2 | fresh | man thu hoa than thanh nhan vat nao | wrong_chain | chuỗi `performs_work_of` thay vì `portrays` |
| F025-2 | fresh | ai chung ban nhac hay to chuc voi tran bao tin | wrong_chain | chuỗi `same_group_as → same_group_as` thay vì `same_group_as` |
| F027-1 | fresh | Kình địch từng đối đầu với Tai Tzu Ying là ai? | ambiguity | mơ hồ: false_ask |
| F027-2 | fresh | ke dich cua tai tzu ying la ai | ambiguity | mơ hồ: false_ask |
| F028-1 | fresh | Các thuộc cấp cùng cấp trên với Nguyễn Văn Tín là ai? | wrong_chain | chuỗi `^superior_of → same_group_as` thay vì `^superior_of → superior_of` |
| F030-2 | fresh | ai tung cong tac cung ho quy ty | wrong_chain | chuỗi `co_involved_with` thay vì `collaborates_with` |
| F033-1 | fresh | Con của Vũ Văn Dũng là ai? | ambiguity | mơ hồ: wrong_candidates |
| F037-2 | fresh | nhuan dien dang lam giam doc cong ty nao | scope | Ngoài phạm vi mà vẫn trả lời |

## Câu sai, chế độ llm (30)

| Mã | Tập | Câu hỏi | Nhãn | Chi tiết |
|---|---|---|---|---|
| F004-1 | fresh | Song thân của Trịnh Tùng là những ai? | no_plan | LLM trả kế hoạch không hợp lệ: bước 1 bị lọc gender hai lần |
| F004-2 | fresh | bac sinh thanh cua trinh tung la ai | wrong_filter | bộ lọc không lọc thay vì không lọc |
| F005-2 | fresh | bo cua cao xuan huy ten la gi | wrong_filter | bộ lọc không lọc thay vì không lọc |
| F007-1 | fresh | Vũ Thảo kết duyên cùng ai? | wrong_chain | chuỗi `partner_of` thay vì `spouse_of` |
| F007-2 | fresh | vu thao ket hon voi ai | wrong_chain | chuỗi `partner_of` thay vì `spouse_of` |
| F008-2 | fresh | ba xa cua le uyen phuong ten gi | wrong_chain | chuỗi `^parent_of` thay vì `spouse_of` |
| F010-2 | fresh | ban doi chua cuoi cua hieu minh de la ai | wrong_chain | chuỗi `spouse_of` thay vì `partner_of` |
| F014-1 | fresh | Những ai nằm dưới sự chỉ huy của Trần Nghệ Tông? | wrong_chain | chuỗi `^superior_of` thay vì `superior_of` |
| F014-2 | fresh | thuoc ha cua tran nghe tong gom nhung ai | wrong_chain | chuỗi `^parent_of` thay vì `superior_of` |
| F016-1 | fresh | Ai là người tiền nhiệm trước Huỳnh Năm? | wrong_chain | chuỗi `^successor_of` thay vì `successor_of` |
| F016-2 | fresh | huynh nam noi nghiep ai | wrong_chain | chuỗi `^successor_of` thay vì `successor_of` |
| F018-1 | fresh | Những học trò từng được Trương Vĩnh Ký dìu dắt? | wrong_chain | chuỗi `^mentor_of` thay vì `mentor_of` |
| F018-2 | fresh | mon sinh cua truong vinh ky la ai | wrong_chain | chuỗi `^parent_of` thay vì `mentor_of` |
| F019-2 | fresh | an su cua rafael nadal la ai | wrong_chain | chuỗi `spouse_of` thay vì `^mentor_of` |
| F020-1 | fresh | Nhân vật nào từng do Mẫn Thu thủ vai? | wrong_chain | chuỗi `^portrays` thay vì `portrays` |
| F020-2 | fresh | man thu hoa than thanh nhan vat nao | wrong_chain | chuỗi `performs_work_of` thay vì `portrays` |
| F022-1 | fresh | Sỹ Đan từng trình diễn sáng tác của ai? | wrong_chain | chuỗi `^performs_work_of` thay vì `performs_work_of` |
| F024-2 | fresh | cong su cua le tri vien la ai | wrong_chain | chuỗi `^superior_of` thay vì `collaborates_with` |
| F025-2 | fresh | ai chung ban nhac hay to chuc voi tran bao tin | wrong_chain | chuỗi `same_group_as → same_group_as` thay vì `same_group_as` |
| F027-1 | fresh | Kình địch từng đối đầu với Tai Tzu Ying là ai? | ambiguity | mơ hồ: false_ask |
| F027-2 | fresh | ke dich cua tai tzu ying la ai | ambiguity, wrong_chain | mơ hồ: false_ask; chuỗi `^successor_of` thay vì `confronts` |
| F028-1 | fresh | Các thuộc cấp cùng cấp trên với Nguyễn Văn Tín là ai? | wrong_chain | chuỗi `^superior_of → same_group_as` thay vì `^superior_of → superior_of` |
| F028-2 | fresh | cap duoi cua cap tren nguyen van tin la ai | wrong_chain | chuỗi `^superior_of` thay vì `^superior_of → superior_of` |
| F029-1 | fresh | Cha mẹ của vợ hoặc chồng Dục Đức là ai? | wrong_filter | bộ lọc không lọc thay vì không lọc |
| F029-2 | fresh | bo me cua vo hoac chong duc duc la ai | wrong_filter | bộ lọc không lọc thay vì không lọc |
| F030-2 | fresh | ai tung cong tac cung ho quy ty | wrong_chain | chuỗi `co_involved_with` thay vì `collaborates_with` |
| F032-1 | fresh | Đệ tử của Hương Trần gồm những ai? | wrong_chain | chuỗi `^mentor_of` thay vì `mentor_of` |
| F032-2 | fresh | de tu cua huong tran gom nhung ai | wrong_chain | chuỗi `parent_of` thay vì `mentor_of` |
| F033-1 | fresh | Con của Vũ Văn Dũng là ai? | ambiguity | mơ hồ: wrong_candidates |
| F037-2 | fresh | nhuan dien dang lam giam doc cong ty nao | scope | Ngoài phạm vi mà vẫn trả lời |

## Câu sai, chế độ pick (32)

| Mã | Tập | Câu hỏi | Nhãn | Chi tiết |
|---|---|---|---|---|
| F003-1 | fresh | Ái nữ của Kiều Tiên là ai? | wrong_chain | chuỗi `^parent_of` thay vì `parent_of` |
| F005-2 | fresh | bo cua cao xuan huy ten la gi | wrong_filter | bộ lọc không lọc thay vì không lọc |
| F007-1 | fresh | Vũ Thảo kết duyên cùng ai? | wrong_chain | chuỗi `partner_of` thay vì `spouse_of` |
| F007-2 | fresh | vu thao ket hon voi ai | wrong_chain | chuỗi `partner_of` thay vì `spouse_of` |
| F008-2 | fresh | ba xa cua le uyen phuong ten gi | wrong_chain | chuỗi `^parent_of` thay vì `spouse_of` |
| F009-1 | fresh | Phu quân của Trịnh Thị Ngọc Luyện là ai? | wrong_chain | chuỗi `partner_of` thay vì `spouse_of` |
| F009-2 | fresh | ong xa cua trinh thi ngoc luyen la ai | wrong_chain | chuỗi `^parent_of` thay vì `spouse_of` |
| F010-2 | fresh | ban doi chua cuoi cua hieu minh de la ai | wrong_chain | chuỗi `business_partner_of` thay vì `partner_of` |
| F014-2 | fresh | thuoc ha cua tran nghe tong gom nhung ai | wrong_chain | chuỗi `business_partner_of` thay vì `superior_of` |
| F015-1 | fresh | Tĩnh Hải quân phục vụ dưới trướng ai? | wrong_chain | chuỗi `superior_of` thay vì `^superior_of` |
| F015-2 | fresh | thu truong cua tinh hai quan la ai | wrong_chain | chuỗi `superior_of` thay vì `^superior_of` |
| F016-2 | fresh | huynh nam noi nghiep ai | wrong_chain | chuỗi `^successor_of` thay vì `successor_of` |
| F018-2 | fresh | mon sinh cua truong vinh ky la ai | wrong_chain | chuỗi `^mentor_of` thay vì `mentor_of` |
| F019-2 | fresh | an su cua rafael nadal la ai | wrong_chain | chuỗi `spouse_of` thay vì `^mentor_of` |
| F020-1 | fresh | Nhân vật nào từng do Mẫn Thu thủ vai? | wrong_chain | chuỗi `^performs_work_of` thay vì `portrays` |
| F021-1 | fresh | Diễn viên nào từng hóa thân thành Diễm Kiều? | wrong_chain | chuỗi `portrays` thay vì `^portrays` |
| F021-2 | fresh | nguoi vao vai diem kieu la ai | wrong_chain | chuỗi `portrays` thay vì `^portrays` |
| F022-1 | fresh | Sỹ Đan từng trình diễn sáng tác của ai? | wrong_chain | chuỗi `^performs_work_of` thay vì `performs_work_of` |
| F022-2 | fresh | sy dan bieu dien tac pham cua ai | wrong_chain | chuỗi `^performs_work_of` thay vì `performs_work_of` |
| F024-2 | fresh | cong su cua le tri vien la ai | wrong_chain | chuỗi `spouse_of` thay vì `collaborates_with` |
| F025-2 | fresh | ai chung ban nhac hay to chuc voi tran bao tin | wrong_chain | chuỗi `co_involved_with` thay vì `same_group_as` |
| F027-1 | fresh | Kình địch từng đối đầu với Tai Tzu Ying là ai? | ambiguity | mơ hồ: false_ask |
| F027-2 | fresh | ke dich cua tai tzu ying la ai | ambiguity | mơ hồ: false_ask |
| F028-2 | fresh | cap duoi cua cap tren nguyen van tin la ai | wrong_chain | chuỗi `superior_of` thay vì `^superior_of → superior_of` |
| F029-2 | fresh | bo me cua vo hoac chong duc duc la ai | wrong_chain | chuỗi `^parent_of` thay vì `spouse_of → ^parent_of` |
| F030-2 | fresh | ai tung cong tac cung ho quy ty | wrong_chain | chuỗi `co_involved_with` thay vì `collaborates_with` |
| F031-1 | fresh | Con trai của Phan Võ tên là gì? | wrong_filter | bộ lọc không lọc thay vì không lọc |
| F031-2 | fresh | con trai cua phan vo ten la gi | wrong_filter | bộ lọc không lọc thay vì không lọc |
| F032-2 | fresh | de tu cua huong tran gom nhung ai | wrong_chain | chuỗi `parent_of` thay vì `mentor_of` |
| F033-1 | fresh | Con của Vũ Văn Dũng là ai? | ambiguity | mơ hồ: wrong_candidates |
| F037-1 | fresh | Nhuận Điền tốt nghiệp trường đại học nào? | scope | Ngoài phạm vi mà vẫn trả lời |
| F037-2 | fresh | nhuan dien dang lam giam doc cong ty nao | scope | Ngoài phạm vi mà vẫn trả lời |

