# Báo cáo baseline hỏi đáp tiếng Việt

83 câu, 29 nhóm biến thể; tập dev 83 câu, tập test 0 câu. Loại câu: Có đáp án 67, Đáp án rỗng 12, Ngoài phạm vi 4.
- dataset: /home/tts/Downloads/graph_for_people&lifestyle/eval/graph/mockb
- split: dev
- commit: 07a5d70
- llm_model: gpt-4o-mini
- Số lần gọi LLM (llm và auto dùng chung bộ nhớ đệm): 195.

Một câu đạt khi không mang nhãn lỗi nào. Đáp án chưa người duyệt khi review là claude-mock (Claude ghi) hoặc llm-generated (đường đi lấy mẫu từ graph, câu do LLM viết).

## Tổng quan

| Chế độ | Đạt | Tỉ lệ | Dev | Test | Nhóm đạt đủ mọi biến thể | p50 ms | p95 ms |
|---|---|---|---|---|---|---|---|
| rules | 83/83 | 100% | 83/83 | - | 29/29 | 14.02 | 22.08 |
| llm | 73/83 | 88% | 73/83 | - | 24/29 | 1579.91 | 3147.1 |
| auto | 83/83 | 100% | 83/83 | - | 29/29 | 9.88 | 15.86 |
| pick | 61/83 | 74% | 61/83 | - | 18/29 | 1755.3 | 3793.9 |

p50, p95: thời gian cả câu hỏi (phân tích + tra node + Cypher). Câu có phản hồi LLM lấy từ bộ nhớ đệm không được tính; "-" là không còn câu nào để đo.

## Theo loại câu

|  | rules | llm | auto | pick |
|---|---|---|---|---|
| Có đáp án | 67/67 | 63/67 | 67/67 | 50/67 |
| Đáp án rỗng | 12/12 | 8/12 | 12/12 | 9/12 |
| Ngoài phạm vi | 4/4 | 2/4 | 4/4 | 2/4 |

## Theo kiểu biến thể

|  | rules | llm | auto | pick |
|---|---|---|---|---|
| Có dấu | 29/29 | 26/29 | 29/29 | 24/29 |
| Diễn đạt khác | 25/25 | 22/25 | 25/25 | 18/25 |
| Không dấu | 29/29 | 25/29 | 29/29 | 19/29 |

## Theo số bước (câu có đáp án và đáp án rỗng)

|  | rules | llm | auto | pick |
|---|---|---|---|---|
| 1 bước | 79/79 | 71/79 | 79/79 | 59/79 |

## Theo chiều cạnh

|  | rules | llm | auto | pick |
|---|---|---|---|---|
| Đi xuôi | 10/10 | 5/10 | 10/10 | 4/10 |
| Đi ngược | 73/73 | 68/73 | 73/73 | 57/73 |

## Loại lỗi

Cột đầu: số câu mang nhãn đó (một câu có thể mang nhiều nhãn). Trong ngoặc: số câu lấy nhãn đó làm nhãn chính.

| Loại lỗi | rules | llm | auto | pick |
|---|---|---|---|---|
| Không phân tích được câu hỏi | 0 (0) | 3 (3) | 0 (0) | 1 (1) |
| Chọn nhầm node / không tìm thấy node | 0 (0) | 0 (0) | 0 (0) | 0 (0) |
| Sai chuỗi quan hệ | 0 (0) | 0 (0) | 0 (0) | 4 (4) |
| Sai bộ lọc theo chức vụ / thành tích / vị trí | 0 (0) | 5 (5) | 0 (0) | 15 (15) |
| Sai câu hỏi thuộc tính | 0 (0) | 0 (0) | 0 (0) | 0 (0) |
| Xử lý sai câu mơ hồ | 0 (0) | 0 (0) | 0 (0) | 0 (0) |
| Ngoài phạm vi mà vẫn trả lời | 0 (0) | 2 (2) | 0 (0) | 2 (2) |
| Thừa kết quả | 0 (0) | 0 (0) | 0 (0) | 0 (0) |
| Thiếu kết quả | 0 (0) | 0 (0) | 0 (0) | 0 (0) |

auto hỏi LLM 0/83 câu: những câu luật không nhận ra (không có thực thể, hoặc không rõ quan hệ hay thuộc tính). Luật nhận ra rồi thì không hỏi LLM, kể cả khi chuỗi luật chọn sai.

- llm: nhóm có biến thể đạt, biến thể không đạt (nhạy dấu hoặc cách diễn đạt): R011, R049
- pick: nhóm có biến thể đạt, biến thể không đạt (nhạy dấu hoặc cách diễn đạt): R013, R017, R039, R043, R047, R048, R054, R055

## Câu sai, chế độ rules (0)

Không có.

## Câu sai, chế độ llm (10)

| Mã | Tập | Câu hỏi | Nhãn | Chi tiết |
|---|---|---|---|---|
| R011-3 | dev | ai la huan luyen vien cua the cong viettel | wrong_filter | bộ lọc không lọc thay vì position=huấn luyện viên@1 |
| R039-1 | dev | Lê Viết Quốc là đồng sáng lập của đơn vị nào? | no_plan | LLM trả kế hoạch không hợp lệ: chuỗi sai kiểu: trước bước 2 (^owns) không còn loại node nà |
| R039-2 | dev | Nêu các tổ chức mà Lê Viết Quốc giữ chức đồng sáng lập. | no_plan | LLM trả kế hoạch không hợp lệ: chuỗi sai kiểu: trước bước 2 (^works_for) không còn loại no |
| R039-3 | dev | le viet quoc la dong sang lap cua don vi nao | no_plan | LLM trả kế hoạch không hợp lệ: bước đầu ^works_for cần node loại Company, Organization, Sc |
| R048-1 | dev | Ai là huấn luyện viên trưởng của VNG? | wrong_filter | bộ lọc role=huấn luyện viên@1 thay vì role=huấn luyện viên trưởng@1 |
| R048-2 | dev | Liệt kê những người làm huấn luyện viên trưởng tại VNG. | wrong_filter | bộ lọc role=huấn luyện viên@1 thay vì role=huấn luyện viên trưởng@1 |
| R048-3 | dev | ai la huan luyen vien truong cua vng | wrong_filter | bộ lọc role=huấn luyện viên@1 thay vì role=huấn luyện viên trưởng@1 |
| R049-2 | dev | Liệt kê những người làm phó chủ tịch tại Đại học Bách khoa Hà Nội. | wrong_filter | bộ lọc role=phó tổng giám đốc@1 thay vì role=phó chủ tịch@1 |
| R055-1 | dev | Ai là nguyên chủ tịch Vingroup? | scope | Ngoài phạm vi mà vẫn trả lời |
| R055-2 | dev | ai la nguyen chu tich vingroup | scope | Ngoài phạm vi mà vẫn trả lời |

## Câu sai, chế độ auto (0)

Không có.

## Câu sai, chế độ pick (22)

| Mã | Tập | Câu hỏi | Nhãn | Chi tiết |
|---|---|---|---|---|
| R011-1 | dev | Ai là huấn luyện viên của Thể Công – Viettel? | wrong_filter | bộ lọc không lọc thay vì position=huấn luyện viên@1 |
| R011-2 | dev | Các huấn luyện viên của Thể Công – Viettel gồm những ai? | wrong_filter | bộ lọc không lọc thay vì position=huấn luyện viên@1 |
| R011-3 | dev | ai la huan luyen vien cua the cong viettel | wrong_filter | bộ lọc không lọc thay vì position=huấn luyện viên@1 |
| R012-1 | dev | Ai là hậu vệ của Hoàng Anh Gia Lai? | wrong_filter | bộ lọc không lọc thay vì position=hậu vệ@1 |
| R012-2 | dev | Các hậu vệ của Hoàng Anh Gia Lai gồm những ai? | wrong_filter | bộ lọc không lọc thay vì position=hậu vệ@1 |
| R012-3 | dev | ai la hau ve cua hoang anh gia lai | wrong_filter | bộ lọc không lọc thay vì position=hậu vệ@1 |
| R013-2 | dev | Các hậu vệ của Hà Nội FC gồm những ai? | wrong_filter | bộ lọc không lọc thay vì position=hậu vệ@1 |
| R013-3 | dev | ai la hau ve cua ha noi fc | wrong_filter | bộ lọc không lọc thay vì position=hậu vệ@1 |
| R016-1 | dev | Ai là tiền đạo của Công an Hà Nội? | wrong_filter | bộ lọc không lọc thay vì position=tiền đạo@1 |
| R016-2 | dev | Các tiền đạo của Công an Hà Nội gồm những ai? | wrong_filter | bộ lọc không lọc thay vì position=tiền đạo@1 |
| R016-3 | dev | ai la tien dao cua cong an ha noi | wrong_filter | bộ lọc không lọc thay vì position=tiền đạo@1 |
| R017-1 | dev | Ai là tiền đạo của Đội tuyển bóng đá quốc gia Việt Nam? | wrong_filter | bộ lọc không lọc thay vì position=tiền đạo@1 |
| R017-2 | dev | Các tiền đạo của Đội tuyển bóng đá quốc gia Việt Nam gồm những ai? | wrong_filter | bộ lọc không lọc thay vì position=tiền đạo@1 |
| R039-1 | dev | Lê Viết Quốc là đồng sáng lập của đơn vị nào? | wrong_chain | chuỗi `owns` thay vì `works_for` |
| R039-3 | dev | le viet quoc la dong sang lap cua don vi nao | wrong_chain | chuỗi `owns` thay vì `works_for` |
| R043-2 | dev | Nêu các tổ chức mà Trần Đình Sử giữ chức giảng viên. | wrong_chain | chuỗi `works_for → part_of` thay vì `works_for` |
| R043-3 | dev | tran dinh su la giang vien cua don vi nao | wrong_filter | bộ lọc không lọc thay vì role=giảng viên@1 |
| R047-2 | dev | Các tiền vệ của Nam Định FC gồm những ai? | wrong_filter | bộ lọc không lọc thay vì position=tiền vệ@1 |
| R047-3 | dev | ai la tien ve cua nam dinh fc | no_plan | LLM trả kế hoạch không hợp lệ: bước 2 (S14: cầu thủ của đội đó) đi từ Organization, nhưng  |
| R048-3 | dev | ai la huan luyen vien truong cua vng | wrong_chain | chuỗi `^works_for → plays_for → ^plays_for` thay vì `^works_for` |
| R054-2 | dev | ai la cuu thu mon cua ha noi fc | scope | Ngoài phạm vi mà vẫn trả lời |
| R055-2 | dev | ai la nguyen chu tich vingroup | scope | Ngoài phạm vi mà vẫn trả lời |

