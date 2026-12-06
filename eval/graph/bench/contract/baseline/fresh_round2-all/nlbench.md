# Báo cáo baseline hỏi đáp tiếng Việt

50 câu, 50 nhóm biến thể; tập dev 0 câu, tập test 0 câu, tập fresh 50 câu. Loại câu: Có đáp án 47, Đáp án rỗng 3.
- dataset: data
- split: all
- selector: semantic
- commit: 9e79a31
- llm_model: gpt-4o-mini
- Số lần gọi LLM (llm và auto dùng chung bộ nhớ đệm): 100.

Một câu đạt khi không mang nhãn lỗi nào. Đáp án chưa người duyệt khi review là claude-mock (Claude ghi) hoặc llm-generated (đường đi lấy mẫu từ graph, câu do LLM viết).

## Tổng quan

| Chế độ | Đạt | Tỉ lệ | Dev | Test | Fresh | Nhóm đạt đủ mọi biến thể | p50 ms | p95 ms |
|---|---|---|---|---|---|---|---|---|
| rules | 39/50 | 78% | - | - | 39/50 | 39/50 | 13.29 | 35.22 |
| auto | 43/50 | 86% | - | - | 43/50 | 43/50 | 14.32 | 1433.2 |
| llm | 41/50 | 82% | - | - | 41/50 | 41/50 | 1411.43 | 1749.41 |
| pick | 43/50 | 86% | - | - | 43/50 | 43/50 | 1516.39 | 1956.17 |

p50, p95: thời gian cả câu hỏi (phân tích + tra node + Cypher). Câu có phản hồi LLM lấy từ bộ nhớ đệm không được tính; "-" là không còn câu nào để đo.

## Theo loại câu

|  | rules | auto | llm | pick |
|---|---|---|---|---|
| Có đáp án | 37/47 | 41/47 | 39/47 | 41/47 |
| Đáp án rỗng | 2/3 | 2/3 | 2/3 | 2/3 |

## Theo kiểu biến thể

|  | rules | auto | llm | pick |
|---|---|---|---|---|
| cau_hoi | 8/12 | 10/12 | 10/12 | 11/12 |
| Không dấu | 10/12 | 10/12 | 10/12 | 10/12 |
| khong_dau_tu_khoa | 4/6 | 4/6 | 4/6 | 4/6 |
| tu_khoa | 4/5 | 4/5 | 3/5 | 4/5 |
| van_noi | 13/15 | 15/15 | 14/15 | 14/15 |

## Theo số bước (câu có đáp án và đáp án rỗng)

|  | rules | auto | llm | pick |
|---|---|---|---|---|
| 1 bước | 39/50 | 43/50 | 41/50 | 43/50 |

## Theo chiều cạnh

|  | rules | auto | llm | pick |
|---|---|---|---|---|
| Đi xuôi | 27/35 | 29/35 | 26/35 | 30/35 |
| Đi ngược | 12/15 | 14/15 | 15/15 | 13/15 |

## Loại lỗi

Cột đầu: số câu mang nhãn đó (một câu có thể mang nhiều nhãn). Trong ngoặc: số câu lấy nhãn đó làm nhãn chính.

| Loại lỗi | rules | auto | llm | pick |
|---|---|---|---|---|
| Không phân tích được câu hỏi | 7 (7) | 0 (0) | 0 (0) | 0 (0) |
| Chọn nhầm node / không tìm thấy node | 0 (0) | 0 (0) | 0 (0) | 0 (0) |
| Sai chuỗi quan hệ | 3 (3) | 6 (6) | 7 (7) | 6 (6) |
| Sai bộ lọc theo chức vụ / thành tích / vị trí / giới tính | 0 (0) | 0 (0) | 1 (1) | 0 (0) |
| Sai câu hỏi thuộc tính | 0 (0) | 0 (0) | 0 (0) | 0 (0) |
| Xử lý sai câu mơ hồ | 1 (1) | 1 (1) | 1 (1) | 1 (1) |
| Ngoài phạm vi mà vẫn trả lời | 0 (0) | 0 (0) | 0 (0) | 0 (0) |
| Thừa kết quả | 0 (0) | 0 (0) | 0 (0) | 0 (0) |
| Thiếu kết quả | 0 (0) | 0 (0) | 0 (0) | 0 (0) |

Câu mơ hồ theo cách sai:

| Cách sai | rules | auto | llm | pick |
|---|---|---|---|---|
| false_ask | 1 | 1 | 1 | 1 |

auto hỏi LLM 7/50 câu: những câu luật không nhận ra (không có thực thể, hoặc không rõ quan hệ hay thuộc tính). Luật nhận ra rồi thì không hỏi LLM, kể cả khi chuỗi luật chọn sai.


## Câu sai, chế độ rules (11)

| Mã | Tập | Câu hỏi | Nhãn | Chi tiết |
|---|---|---|---|---|
| F028-1 | fresh | Vua Phế Đế từng có những ai dưới quyền vậy? | wrong_chain | chuỗi `^superior_of` thay vì `superior_of` |
| F030-1 | fresh | Ai là người đã dạy dỗ, truyền nghề cho Chúa Sãi? | no_plan | câu hỏi nêu từ hai thực thể ("Chúa Sãi" và "truyền"); chuỗi quan hệ chỉ đi từ một node |
| F034-1 | fresh | ai thay dang thanh thuy | wrong_chain | chuỗi `^mentor_of` thay vì `^successor_of` |
| F035-1 | fresh | huynh nam thay ai | wrong_chain | chuỗi `^mentor_of` thay vì `successor_of` |
| F036-1 | fresh | Mẫn Thu đã đóng những nhân vật nào vậy nhỉ? | no_plan | không nhận ra câu hỏi cần quan hệ nào hay thuộc tính nào của thực thể |
| F037-1 | fresh | Mợ Ba đã có ai đóng vai trong phim hay sân khấu vậy nhỉ? | no_plan | câu hỏi nêu từ hai thực thể ("Mợ Ba" và "phim hay"); chuỗi quan hệ chỉ đi từ một node |
| F042-1 | fresh | KraziNoyze đã từng làm chung với những ai vậy? | no_plan | câu hỏi nêu từ hai thực thể ("từng làm" và "KraziNoyze"); chuỗi quan hệ chỉ đi từ một node |
| F043-1 | fresh | kewtiie lam chung voi ai | no_plan | câu hỏi nêu từ hai thực thể ("kewtiie" và "lam"); chuỗi quan hệ chỉ đi từ một node |
| F046-1 | fresh | Tai Tzu Ying doi dau voi ai | ambiguity | mơ hồ: false_ask |
| F049-1 | fresh | Lê Vũ Anh từng yêu ai vậy? | no_plan | không nhận ra câu hỏi cần quan hệ nào hay thuộc tính nào của thực thể |
| F056-1 | fresh | vu thanh tu anh lam chung voi ai | no_plan | câu hỏi nêu từ hai thực thể ("vu thanh tu anh" và "lam"); chuỗi quan hệ chỉ đi từ một node |

## Câu sai, chế độ auto (7)

| Mã | Tập | Câu hỏi | Nhãn | Chi tiết |
|---|---|---|---|---|
| F028-1 | fresh | Vua Phế Đế từng có những ai dưới quyền vậy? | wrong_chain | chuỗi `^superior_of` thay vì `superior_of` |
| F034-1 | fresh | ai thay dang thanh thuy | wrong_chain | chuỗi `^mentor_of` thay vì `^successor_of` |
| F035-1 | fresh | huynh nam thay ai | wrong_chain | chuỗi `^mentor_of` thay vì `successor_of` |
| F042-1 | fresh | KraziNoyze đã từng làm chung với những ai vậy? | wrong_chain | chuỗi `co_involved_with` thay vì `collaborates_with` |
| F043-1 | fresh | kewtiie lam chung voi ai | wrong_chain | chuỗi `co_involved_with` thay vì `collaborates_with` |
| F046-1 | fresh | Tai Tzu Ying doi dau voi ai | ambiguity | mơ hồ: false_ask |
| F056-1 | fresh | vu thanh tu anh lam chung voi ai | wrong_chain | chuỗi `business_partner_of` thay vì `collaborates_with` |

## Câu sai, chế độ llm (9)

| Mã | Tập | Câu hỏi | Nhãn | Chi tiết |
|---|---|---|---|---|
| F019-1 | fresh | Trung Trac chong la ai | wrong_filter | bộ lọc không lọc thay vì không lọc |
| F023-1 | fresh | Phạm Nhật Vũ có mấy thằng em trai nhỉ? | wrong_chain | chuỗi `^parent_of → sibling_of` thay vì `sibling_of` |
| F028-1 | fresh | Vua Phế Đế từng có những ai dưới quyền vậy? | wrong_chain | chuỗi `^superior_of` thay vì `superior_of` |
| F029-1 | fresh | nhung ai duoi quyen la thai hau | wrong_chain | chuỗi `^superior_of` thay vì `superior_of` |
| F035-1 | fresh | huynh nam thay ai | wrong_chain | chuỗi `mentor_of` thay vì `successor_of` |
| F042-1 | fresh | KraziNoyze đã từng làm chung với những ai vậy? | wrong_chain | chuỗi `co_involved_with` thay vì `collaborates_with` |
| F043-1 | fresh | kewtiie lam chung voi ai | wrong_chain | chuỗi `co_involved_with` thay vì `collaborates_with` |
| F046-1 | fresh | Tai Tzu Ying doi dau voi ai | ambiguity | mơ hồ: false_ask |
| F056-1 | fresh | vu thanh tu anh lam chung voi ai | wrong_chain | chuỗi `business_partner_of` thay vì `collaborates_with` |

## Câu sai, chế độ pick (7)

| Mã | Tập | Câu hỏi | Nhãn | Chi tiết |
|---|---|---|---|---|
| F034-1 | fresh | ai thay dang thanh thuy | wrong_chain | chuỗi `^mentor_of` thay vì `^successor_of` |
| F035-1 | fresh | huynh nam thay ai | wrong_chain | chuỗi `^mentor_of` thay vì `successor_of` |
| F037-1 | fresh | Mợ Ba đã có ai đóng vai trong phim hay sân khấu vậy nhỉ? | wrong_chain | chuỗi `^performs_work_of` thay vì `^portrays` |
| F042-1 | fresh | KraziNoyze đã từng làm chung với những ai vậy? | wrong_chain | chuỗi `business_partner_of` thay vì `collaborates_with` |
| F043-1 | fresh | kewtiie lam chung voi ai | wrong_chain | chuỗi `business_partner_of` thay vì `collaborates_with` |
| F046-1 | fresh | Tai Tzu Ying doi dau voi ai | ambiguity | mơ hồ: false_ask |
| F056-1 | fresh | vu thanh tu anh lam chung voi ai | wrong_chain | chuỗi `business_partner_of` thay vì `collaborates_with` |

