# Báo cáo baseline hỏi đáp tiếng Việt

54 câu, 54 nhóm biến thể; tập dev 0 câu, tập test 0 câu, tập fresh 54 câu. Loại câu: Có đáp án 51, Đáp án rỗng 3.
- dataset: eval/graph/realb
- split: fresh
- commit: 9e79a31
- llm_model: gpt-4o-mini
- Số lần gọi LLM (llm và auto dùng chung bộ nhớ đệm): 108.

Một câu đạt khi không mang nhãn lỗi nào. Đáp án chưa người duyệt khi review là claude-mock (Claude ghi) hoặc llm-generated (đường đi lấy mẫu từ graph, câu do LLM viết).

## Tổng quan

| Chế độ | Đạt | Tỉ lệ | Dev | Test | Fresh | Nhóm đạt đủ mọi biến thể | p50 ms | p95 ms |
|---|---|---|---|---|---|---|---|---|
| rules | 42/54 | 78% | - | - | 42/54 | 42/54 | 11.92 | 28.99 |
| llm | 40/54 | 74% | - | - | 40/54 | 40/54 | 1386.49 | 1691.39 |
| auto | 46/54 | 85% | - | - | 46/54 | 46/54 | 7.29 | 12.01 |
| pick | 41/54 | 76% | - | - | 41/54 | 41/54 | 1480.85 | 1786.76 |

p50, p95: thời gian cả câu hỏi (phân tích + tra node + Cypher). Câu có phản hồi LLM lấy từ bộ nhớ đệm không được tính; "-" là không còn câu nào để đo.

## Theo loại câu

|  | rules | llm | auto | pick |
|---|---|---|---|---|
| Có đáp án | 40/51 | 38/51 | 44/51 | 39/51 |
| Đáp án rỗng | 2/3 | 2/3 | 2/3 | 2/3 |

## Theo kiểu biến thể

|  | rules | llm | auto | pick |
|---|---|---|---|---|
| cau_hoi | 8/12 | 10/12 | 10/12 | 10/12 |
| Không dấu | 11/13 | 8/13 | 11/13 | 9/13 |
| khong_dau_tu_khoa | 4/7 | 5/7 | 5/7 | 6/7 |
| tu_khoa | 6/7 | 5/7 | 6/7 | 4/7 |
| van_noi | 13/15 | 12/15 | 14/15 | 12/15 |

## Theo số bước (câu có đáp án và đáp án rỗng)

|  | rules | llm | auto | pick |
|---|---|---|---|---|
| 1 bước | 42/54 | 40/54 | 46/54 | 41/54 |

## Theo chiều cạnh

|  | rules | llm | auto | pick |
|---|---|---|---|---|
| Đi xuôi | 29/37 | 23/37 | 31/37 | 27/37 |
| Đi ngược | 13/17 | 17/17 | 15/17 | 14/17 |

## Loại lỗi

Cột đầu: số câu mang nhãn đó (một câu có thể mang nhiều nhãn). Trong ngoặc: số câu lấy nhãn đó làm nhãn chính.

| Loại lỗi | rules | llm | auto | pick |
|---|---|---|---|---|
| Không phân tích được câu hỏi | 7 (7) | 0 (0) | 0 (0) | 0 (0) |
| Chọn nhầm node / không tìm thấy node | 0 (0) | 0 (0) | 0 (0) | 0 (0) |
| Sai chuỗi quan hệ | 4 (4) | 9 (9) | 7 (7) | 8 (8) |
| Sai bộ lọc theo chức vụ / thành tích / vị trí / giới tính | 0 (0) | 4 (4) | 0 (0) | 4 (4) |
| Sai câu hỏi thuộc tính | 0 (0) | 0 (0) | 0 (0) | 0 (0) |
| Xử lý sai câu mơ hồ | 1 (1) | 1 (1) | 1 (1) | 1 (1) |
| Ngoài phạm vi mà vẫn trả lời | 0 (0) | 0 (0) | 0 (0) | 0 (0) |
| Thừa kết quả | 0 (0) | 0 (0) | 0 (0) | 0 (0) |
| Thiếu kết quả | 0 (0) | 0 (0) | 0 (0) | 0 (0) |

Câu mơ hồ theo cách sai:

| Cách sai | rules | llm | auto | pick |
|---|---|---|---|---|
| false_ask | 1 | 1 | 1 | 1 |

auto hỏi LLM 7/54 câu: những câu luật không nhận ra (không có thực thể, hoặc không rõ quan hệ hay thuộc tính). Luật nhận ra rồi thì không hỏi LLM, kể cả khi chuỗi luật chọn sai.


## Câu sai, chế độ rules (12)

| Mã | Tập | Câu hỏi | Nhãn | Chi tiết |
|---|---|---|---|---|
| F026-1 | fresh | ha van my phuc vu duoi quyen ai | no_plan | câu hỏi nêu từ hai thực thể ("ha van my" và "phuc"); chuỗi quan hệ chỉ đi từ một node |
| F028-1 | fresh | Vua Phế Đế từng có những ai dưới quyền vậy? | wrong_chain | chuỗi `^superior_of` thay vì `superior_of` |
| F030-1 | fresh | Ai là người đã dạy dỗ, truyền nghề cho Chúa Sãi? | no_plan | câu hỏi nêu từ hai thực thể ("Chúa Sãi" và "truyền"); chuỗi quan hệ chỉ đi từ một node |
| F034-1 | fresh | ai thay dang thanh thuy | wrong_chain | chuỗi `^mentor_of` thay vì `^successor_of` |
| F035-1 | fresh | huynh nam thay ai | wrong_chain | chuỗi `^mentor_of` thay vì `successor_of` |
| F036-1 | fresh | Mẫn Thu đã đóng những nhân vật nào vậy nhỉ? | no_plan | không nhận ra câu hỏi cần quan hệ nào hay thuộc tính nào của thực thể |
| F037-1 | fresh | Mợ Ba đã có ai đóng vai trong phim hay sân khấu vậy nhỉ? | wrong_chain | chuỗi `portrays` thay vì `^portrays` |
| F042-1 | fresh | KraziNoyze đã từng làm chung với những ai vậy? | no_plan | câu hỏi nêu từ hai thực thể ("từng làm" và "KraziNoyze"); chuỗi quan hệ chỉ đi từ một node |
| F043-1 | fresh | kewtiie lam chung voi ai | no_plan | câu hỏi nêu từ hai thực thể ("kewtiie" và "lam"); chuỗi quan hệ chỉ đi từ một node |
| F046-1 | fresh | Tai Tzu Ying doi dau voi ai | ambiguity | mơ hồ: false_ask |
| F049-1 | fresh | Lê Vũ Anh từng yêu ai vậy? | no_plan | không nhận ra câu hỏi cần quan hệ nào hay thuộc tính nào của thực thể |
| F056-1 | fresh | vu thanh tu anh lam chung voi ai | no_plan | câu hỏi nêu từ hai thực thể ("vu thanh tu anh" và "lam"); chuỗi quan hệ chỉ đi từ một node |

## Câu sai, chế độ llm (14)

| Mã | Tập | Câu hỏi | Nhãn | Chi tiết |
|---|---|---|---|---|
| F001-1 | fresh | hun sen co nhung nguoi con nao | wrong_filter | bộ lọc không lọc thay vì không lọc |
| F003-1 | fresh | Trần Thừa có những người con nào vậy nhỉ? | wrong_filter | bộ lọc không lọc thay vì không lọc |
| F005-1 | fresh | con trai cua ngo kinh la ai | wrong_chain | chuỗi `^parent_of` thay vì `parent_of` |
| F016-1 | fresh | ky han ket hon voi ai | wrong_chain | chuỗi `partner_of` thay vì `spouse_of` |
| F017-1 | fresh | Vậy Nam Hùng có vợ là ai nhỉ? | wrong_filter | bộ lọc không lọc thay vì không lọc |
| F019-1 | fresh | Trung Trac chong la ai | wrong_filter | bộ lọc không lọc thay vì không lọc |
| F023-1 | fresh | Phạm Nhật Vũ có mấy thằng em trai nhỉ? | wrong_chain | chuỗi `parent_of → sibling_of` thay vì `sibling_of` |
| F028-1 | fresh | Vua Phế Đế từng có những ai dưới quyền vậy? | wrong_chain | chuỗi `^superior_of` thay vì `superior_of` |
| F029-1 | fresh | nhung ai duoi quyen la thai hau | wrong_chain | chuỗi `^superior_of` thay vì `superior_of` |
| F035-1 | fresh | huynh nam thay ai | wrong_chain | chuỗi `^mentor_of` thay vì `successor_of` |
| F042-1 | fresh | KraziNoyze đã từng làm chung với những ai vậy? | wrong_chain | chuỗi `co_involved_with` thay vì `collaborates_with` |
| F043-1 | fresh | kewtiie lam chung voi ai | wrong_chain | chuỗi `co_involved_with` thay vì `collaborates_with` |
| F046-1 | fresh | Tai Tzu Ying doi dau voi ai | ambiguity | mơ hồ: false_ask |
| F056-1 | fresh | vu thanh tu anh lam chung voi ai | wrong_chain | chuỗi `co_involved_with` thay vì `collaborates_with` |

## Câu sai, chế độ auto (8)

| Mã | Tập | Câu hỏi | Nhãn | Chi tiết |
|---|---|---|---|---|
| F028-1 | fresh | Vua Phế Đế từng có những ai dưới quyền vậy? | wrong_chain | chuỗi `^superior_of` thay vì `superior_of` |
| F034-1 | fresh | ai thay dang thanh thuy | wrong_chain | chuỗi `^mentor_of` thay vì `^successor_of` |
| F035-1 | fresh | huynh nam thay ai | wrong_chain | chuỗi `^mentor_of` thay vì `successor_of` |
| F037-1 | fresh | Mợ Ba đã có ai đóng vai trong phim hay sân khấu vậy nhỉ? | wrong_chain | chuỗi `portrays` thay vì `^portrays` |
| F042-1 | fresh | KraziNoyze đã từng làm chung với những ai vậy? | wrong_chain | chuỗi `co_involved_with` thay vì `collaborates_with` |
| F043-1 | fresh | kewtiie lam chung voi ai | wrong_chain | chuỗi `co_involved_with` thay vì `collaborates_with` |
| F046-1 | fresh | Tai Tzu Ying doi dau voi ai | ambiguity | mơ hồ: false_ask |
| F056-1 | fresh | vu thanh tu anh lam chung voi ai | wrong_chain | chuỗi `co_involved_with` thay vì `collaborates_with` |

## Câu sai, chế độ pick (13)

| Mã | Tập | Câu hỏi | Nhãn | Chi tiết |
|---|---|---|---|---|
| F004-1 | fresh | Đoàn Đức Ban có những con trai nào vậy nhỉ? | wrong_filter | bộ lọc không lọc thay vì không lọc |
| F012-1 | fresh | cha cua Cao Xuan Huy | wrong_filter | bộ lọc không lọc thay vì không lọc |
| F013-1 | fresh | me cua pham thi thai thao la ai | wrong_filter | bộ lọc không lọc thay vì không lọc |
| F014-1 | fresh | Đăng Khôi kết hôn với ai vậy nhỉ? | wrong_chain | chuỗi `partner_of` thay vì `spouse_of` |
| F016-1 | fresh | ky han ket hon voi ai | wrong_chain | chuỗi `partner_of` thay vì `spouse_of` |
| F019-1 | fresh | Trung Trac chong la ai | wrong_filter | bộ lọc không lọc thay vì không lọc |
| F035-1 | fresh | huynh nam thay ai | wrong_chain | chuỗi `^mentor_of` thay vì `successor_of` |
| F037-1 | fresh | Mợ Ba đã có ai đóng vai trong phim hay sân khấu vậy nhỉ? | wrong_chain | chuỗi `^performs_work_of` thay vì `^portrays` |
| F039-1 | fresh | Minh Huệ đã hát hoặc trình diễn tác phẩm của tác giả nào? | wrong_chain | chuỗi `^performs_work_of` thay vì `performs_work_of` |
| F042-1 | fresh | KraziNoyze đã từng làm chung với những ai vậy? | wrong_chain | chuỗi `business_partner_of` thay vì `collaborates_with` |
| F043-1 | fresh | kewtiie lam chung voi ai | wrong_chain | chuỗi `business_partner_of` thay vì `collaborates_with` |
| F046-1 | fresh | Tai Tzu Ying doi dau voi ai | ambiguity | mơ hồ: false_ask |
| F056-1 | fresh | vu thanh tu anh lam chung voi ai | wrong_chain | chuỗi `business_partner_of` thay vì `collaborates_with` |

