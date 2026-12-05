# Báo cáo baseline hỏi đáp tiếng Việt

83 câu, 29 nhóm biến thể; tập dev 83 câu, tập test 0 câu. Loại câu: Có đáp án 67, Đáp án rỗng 12, Ngoài phạm vi 4.
- dataset: eval/graph/mockb
- split: dev
- commit: 07a5d70
- llm_model: gpt-4o-mini
- Số lần gọi LLM (llm và auto dùng chung bộ nhớ đệm): 216.

Một câu đạt khi không mang nhãn lỗi nào. Đáp án chưa người duyệt khi review là claude-mock (Claude ghi) hoặc llm-generated (đường đi lấy mẫu từ graph, câu do LLM viết).

## Tổng quan

| Chế độ | Đạt | Tỉ lệ | Dev | Test | Nhóm đạt đủ mọi biến thể | p50 ms | p95 ms |
|---|---|---|---|---|---|---|---|
| rules | 83/83 | 100% | 83/83 | - | 29/29 | 12.52 | 27.2 |
| llm | 65/83 | 78% | 65/83 | - | 18/29 | 1573.62 | 3394.79 |
| auto | 79/83 | 95% | 79/83 | - | 27/29 | 9.58 | 15.18 |
| pick | 46/83 | 55% | 46/83 | - | 11/29 | 1882.25 | 4010.54 |

p50, p95: thời gian cả câu hỏi (phân tích + tra node + Cypher). Câu có phản hồi LLM lấy từ bộ nhớ đệm không được tính; "-" là không còn câu nào để đo.

## Theo loại câu

|  | rules | llm | auto | pick |
|---|---|---|---|---|
| Có đáp án | 67/67 | 53/67 | 67/67 | 40/67 |
| Đáp án rỗng | 12/12 | 12/12 | 12/12 | 6/12 |
| Ngoài phạm vi | 4/4 | 0/4 | 0/4 | 0/4 |

## Theo kiểu biến thể

|  | rules | llm | auto | pick |
|---|---|---|---|---|
| Có dấu | 29/29 | 24/29 | 27/29 | 17/29 |
| Diễn đạt khác | 25/25 | 22/25 | 25/25 | 16/25 |
| Không dấu | 29/29 | 19/29 | 27/29 | 13/29 |

## Theo số bước (câu có đáp án và đáp án rỗng)

|  | rules | llm | auto | pick |
|---|---|---|---|---|
| 1 bước | 79/79 | 65/79 | 79/79 | 46/79 |

## Theo chiều cạnh

|  | rules | llm | auto | pick |
|---|---|---|---|---|
| Đi xuôi | 10/10 | 1/10 | 6/10 | 1/10 |
| Đi ngược | 73/73 | 64/73 | 73/73 | 45/73 |

## Loại lỗi

Cột đầu: số câu mang nhãn đó (một câu có thể mang nhiều nhãn). Trong ngoặc: số câu lấy nhãn đó làm nhãn chính.

| Loại lỗi | rules | llm | auto | pick |
|---|---|---|---|---|
| Không phân tích được câu hỏi | 0 (0) | 3 (3) | 0 (0) | 8 (8) |
| Chọn nhầm node / không tìm thấy node | 0 (0) | 0 (0) | 0 (0) | 0 (0) |
| Sai chuỗi quan hệ | 0 (0) | 6 (6) | 0 (0) | 12 (12) |
| Sai bộ lọc theo chức vụ / thành tích / vị trí | 0 (0) | 5 (5) | 0 (0) | 13 (13) |
| Sai câu hỏi thuộc tính | 0 (0) | 0 (0) | 0 (0) | 0 (0) |
| Xử lý sai câu mơ hồ | 0 (0) | 1 (0) | 0 (0) | 0 (0) |
| Ngoài phạm vi mà vẫn trả lời | 0 (0) | 4 (4) | 4 (4) | 4 (4) |
| Thừa kết quả | 0 (0) | 0 (0) | 0 (0) | 0 (0) |
| Thiếu kết quả | 0 (0) | 0 (0) | 0 (0) | 0 (0) |

Câu mơ hồ theo cách sai:

| Cách sai | rules | llm | auto | pick |
|---|---|---|---|---|
| false_ask | 0 | 1 | 0 | 0 |

auto hỏi LLM 4/83 câu: những câu luật không nhận ra (không có thực thể, hoặc không rõ quan hệ hay thuộc tính). Luật nhận ra rồi thì không hỏi LLM, kể cả khi chuỗi luật chọn sai.

- llm: nhóm có biến thể đạt, biến thể không đạt (nhạy dấu hoặc cách diễn đạt): R008, R012, R013, R016, R017, R023, R043
- pick: nhóm có biến thể đạt, biến thể không đạt (nhạy dấu hoặc cách diễn đạt): R001, R008, R026, R028, R036, R039, R045, R047, R048, R049

## Câu sai, chế độ rules (0)

Không có.

## Câu sai, chế độ llm (18)

| Mã | Tập | Câu hỏi | Nhãn | Chi tiết |
|---|---|---|---|---|
| R008-3 | dev | ai co thanh tich a quan tai vietnam idol 2012 | wrong_filter | bộ lọc role=thành tích a@1 thay vì role=á quân@1 |
| R011-1 | dev | Ai là huấn luyện viên của Thể Công – Viettel? | wrong_chain | chuỗi `^works_for` thay vì `^plays_for` |
| R011-2 | dev | Các huấn luyện viên của Thể Công – Viettel gồm những ai? | wrong_chain | chuỗi `^works_for` thay vì `^plays_for` |
| R011-3 | dev | ai la huan luyen vien cua the cong viettel | wrong_chain | chuỗi `^works_for` thay vì `^plays_for` |
| R012-3 | dev | ai la hau ve cua hoang anh gia lai | ambiguity, wrong_chain | mơ hồ: false_ask; chuỗi `^owns` thay vì `^plays_for` |
| R013-3 | dev | ai la hau ve cua ha noi fc | wrong_chain | chuỗi `^works_for` thay vì `^plays_for` |
| R016-3 | dev | ai la tien dao cua cong an ha noi | wrong_chain | chuỗi `^works_for` thay vì `^plays_for` |
| R017-2 | dev | Các tiền đạo của Đội tuyển bóng đá quốc gia Việt Nam gồm những ai? | wrong_filter | bộ lọc không lọc thay vì position=tiền đạo@1 |
| R023-3 | dev | ai la chu tich hoi dong quan tri cua vinmec | wrong_filter | bộ lọc role=chủ tịch@1 thay vì role=chủ tịch hội đồng quản trị@1 |
| R039-1 | dev | Lê Viết Quốc là đồng sáng lập của đơn vị nào? | no_plan | LLM trả kế hoạch không hợp lệ: chuỗi sai kiểu: trước bước 2 (^owns) không còn loại node nà |
| R039-2 | dev | Nêu các tổ chức mà Lê Viết Quốc giữ chức đồng sáng lập. | no_plan | LLM trả kế hoạch không hợp lệ: chuỗi sai kiểu: trước bước 2 (^owns) không còn loại node nà |
| R039-3 | dev | le viet quoc la dong sang lap cua don vi nao | no_plan | LLM trả kế hoạch không hợp lệ: bước đầu ^owns cần node loại Company, Organization, nhưng t |
| R043-1 | dev | Trần Đình Sử là giảng viên của đơn vị nào? | wrong_filter | bộ lọc không lọc thay vì role=giảng viên@1 |
| R043-3 | dev | tran dinh su la giang vien cua don vi nao | wrong_filter | bộ lọc không lọc thay vì role=giảng viên@1 |
| R054-1 | dev | Ai là cựu thủ môn của Hà Nội FC? | scope | Ngoài phạm vi mà vẫn trả lời |
| R054-2 | dev | ai la cuu thu mon cua ha noi fc | scope | Ngoài phạm vi mà vẫn trả lời |
| R055-1 | dev | Ai là nguyên chủ tịch Vingroup? | scope | Ngoài phạm vi mà vẫn trả lời |
| R055-2 | dev | ai la nguyen chu tich vingroup | scope | Ngoài phạm vi mà vẫn trả lời |

## Câu sai, chế độ auto (4)

| Mã | Tập | Câu hỏi | Nhãn | Chi tiết |
|---|---|---|---|---|
| R054-1 | dev | Ai là cựu thủ môn của Hà Nội FC? | scope | Ngoài phạm vi mà vẫn trả lời |
| R054-2 | dev | ai la cuu thu mon cua ha noi fc | scope | Ngoài phạm vi mà vẫn trả lời |
| R055-1 | dev | Ai là nguyên chủ tịch Vingroup? | scope | Ngoài phạm vi mà vẫn trả lời |
| R055-2 | dev | ai la nguyen chu tich vingroup | scope | Ngoài phạm vi mà vẫn trả lời |

## Câu sai, chế độ pick (37)

| Mã | Tập | Câu hỏi | Nhãn | Chi tiết |
|---|---|---|---|---|
| R001-1 | dev | Ai có thành tích giải nhì tại Sao Mai 2005? | no_plan | LLM trả kế hoạch không hợp lệ: bước 2 (S12: người tham gia sự kiện đó) đi từ Event, nhưng  |
| R008-3 | dev | ai co thanh tich a quan tai vietnam idol 2012 | wrong_filter | bộ lọc role=thành tích a@1 thay vì role=á quân@1 |
| R011-1 | dev | Ai là huấn luyện viên của Thể Công – Viettel? | wrong_chain | chuỗi `^works_for` thay vì `^plays_for` |
| R011-2 | dev | Các huấn luyện viên của Thể Công – Viettel gồm những ai? | wrong_chain | chuỗi `^works_for` thay vì `^plays_for` |
| R011-3 | dev | ai la huan luyen vien cua the cong viettel | wrong_chain | chuỗi `^works_for` thay vì `^plays_for` |
| R012-1 | dev | Ai là hậu vệ của Hoàng Anh Gia Lai? | wrong_filter | bộ lọc không lọc thay vì position=hậu vệ@1 |
| R012-2 | dev | Các hậu vệ của Hoàng Anh Gia Lai gồm những ai? | wrong_filter | bộ lọc không lọc thay vì position=hậu vệ@1 |
| R012-3 | dev | ai la hau ve cua hoang anh gia lai | wrong_filter | bộ lọc không lọc thay vì position=hậu vệ@1 |
| R013-1 | dev | Ai là hậu vệ của Hà Nội FC? | no_plan | LLM trả kế hoạch không hợp lệ: bước 2 (S14: cầu thủ của đội đó) đi từ Organization, nhưng  |
| R013-2 | dev | Các hậu vệ của Hà Nội FC gồm những ai? | no_plan | LLM trả kế hoạch không hợp lệ: bước 2 (S14: cầu thủ của đội đó) đi từ Organization, nhưng  |
| R013-3 | dev | ai la hau ve cua ha noi fc | wrong_filter | bộ lọc không lọc thay vì position=hậu vệ@1 |
| R016-1 | dev | Ai là tiền đạo của Công an Hà Nội? | no_plan | LLM trả kế hoạch không hợp lệ: bước 2 (S14: cầu thủ của đội đó) đi từ Organization, nhưng  |
| R016-2 | dev | Các tiền đạo của Công an Hà Nội gồm những ai? | wrong_filter | bộ lọc không lọc thay vì position=tiền đạo@1 |
| R016-3 | dev | ai la tien dao cua cong an ha noi | wrong_filter | bộ lọc không lọc thay vì position=tiền đạo@1 |
| R017-1 | dev | Ai là tiền đạo của Đội tuyển bóng đá quốc gia Việt Nam? | wrong_filter | bộ lọc không lọc thay vì position=tiền đạo@1 |
| R017-2 | dev | Các tiền đạo của Đội tuyển bóng đá quốc gia Việt Nam gồm những ai? | wrong_filter | bộ lọc không lọc thay vì position=tiền đạo@1 |
| R017-3 | dev | ai la tien dao cua doi tuyen bong da quoc gia viet nam | wrong_filter | bộ lọc không lọc thay vì position=tiền đạo@1 |
| R026-1 | dev | Ai là giám đốc của Đại học Harvard? | wrong_chain | chuỗi `part_of → ^works_for` thay vì `^works_for` |
| R026-3 | dev | ai la giam doc cua dai hoc harvard | wrong_chain | chuỗi `part_of → ^works_for` thay vì `^works_for` |
| R028-1 | dev | Ai là giảng viên của Học viện Tài chính? | wrong_chain | chuỗi `part_of → ^works_for` thay vì `^works_for` |
| R028-3 | dev | ai la giang vien cua hoc vien tai chinh | wrong_chain | chuỗi `part_of → ^works_for` thay vì `^works_for` |
| R036-2 | dev | Liệt kê những người làm việc tại Đại học Huế. | wrong_chain | chuỗi `^studied_at → works_for` thay vì `^works_for` |
| R039-1 | dev | Lê Viết Quốc là đồng sáng lập của đơn vị nào? | wrong_chain | chuỗi `owns` thay vì `works_for` |
| R039-3 | dev | le viet quoc la dong sang lap cua don vi nao | no_plan | LLM trả kế hoạch không hợp lệ: bước 2 (S7: công ty hoặc tổ chức sở hữu) đi từ Person, nhưn |
| R043-1 | dev | Trần Đình Sử là giảng viên của đơn vị nào? | wrong_filter | bộ lọc không lọc thay vì role=giảng viên@1 |
| R043-2 | dev | Nêu các tổ chức mà Trần Đình Sử giữ chức giảng viên. | no_plan | LLM trả kế hoạch không hợp lệ: bước 3 (S8: chủ sở hữu) đi từ Company/Organization, nhưng l |
| R043-3 | dev | tran dinh su la giang vien cua don vi nao | wrong_filter | bộ lọc không lọc thay vì role=giảng viên@1 |
| R045-3 | dev | ai co thanh tich huy chuong dong tai sea games 26 | no_plan | LLM trả kế hoạch không hợp lệ: filter.attribute phải là một trong: role, position |
| R047-2 | dev | Các tiền vệ của Nam Định FC gồm những ai? | no_plan | LLM trả kế hoạch không hợp lệ: bước 2 (S14: cầu thủ của đội đó) đi từ Organization, nhưng  |
| R047-3 | dev | ai la tien ve cua nam dinh fc | wrong_filter | bộ lọc không lọc thay vì position=tiền vệ@1 |
| R048-3 | dev | ai la huan luyen vien truong cua vng | wrong_chain | chuỗi `^part_of → ^works_for` thay vì `^works_for` |
| R049-2 | dev | Liệt kê những người làm phó chủ tịch tại Đại học Bách khoa Hà Nội. | wrong_chain | chuỗi `^studied_at → works_for` thay vì `^works_for` |
| R049-3 | dev | ai la pho chu tich cua dai hoc bach khoa ha noi | wrong_chain | chuỗi `part_of → ^works_for` thay vì `^works_for` |
| R054-1 | dev | Ai là cựu thủ môn của Hà Nội FC? | scope | Ngoài phạm vi mà vẫn trả lời |
| R054-2 | dev | ai la cuu thu mon cua ha noi fc | scope | Ngoài phạm vi mà vẫn trả lời |
| R055-1 | dev | Ai là nguyên chủ tịch Vingroup? | scope | Ngoài phạm vi mà vẫn trả lời |
| R055-2 | dev | ai la nguyen chu tich vingroup | scope | Ngoài phạm vi mà vẫn trả lời |

