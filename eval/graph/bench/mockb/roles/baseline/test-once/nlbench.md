# Báo cáo baseline hỏi đáp tiếng Việt

76 câu, 26 nhóm biến thể; tập dev 0 câu, tập test 76 câu. Loại câu: Có đáp án 60, Đáp án rỗng 12, Ngoài phạm vi 4.
- dataset: /home/tts/Downloads/graph_for_people&lifestyle/eval/graph/mockb
- split: test
- commit: 07a5d70
- llm_model: gpt-4o-mini
- Số lần gọi LLM (llm và auto dùng chung bộ nhớ đệm): 192.

Một câu đạt khi không mang nhãn lỗi nào. Đáp án chưa người duyệt khi review là claude-mock (Claude ghi) hoặc llm-generated (đường đi lấy mẫu từ graph, câu do LLM viết).

## Tổng quan

| Chế độ | Đạt | Tỉ lệ | Dev | Test | Nhóm đạt đủ mọi biến thể | p50 ms | p95 ms |
|---|---|---|---|---|---|---|---|
| rules | 73/76 | 96% | - | 73/76 | 25/26 | 10.54 | 19.45 |
| llm | 71/76 | 93% | - | 71/76 | 23/26 | 1571.45 | 3139.4 |
| auto | 74/76 | 97% | - | 74/76 | 25/26 | 6.93 | 9.35 |
| pick | 61/76 | 80% | - | 61/76 | 17/26 | 1806.57 | 3898.93 |

p50, p95: thời gian cả câu hỏi (phân tích + tra node + Cypher). Câu có phản hồi LLM lấy từ bộ nhớ đệm không được tính; "-" là không còn câu nào để đo.

## Theo loại câu

|  | rules | llm | auto | pick |
|---|---|---|---|---|
| Có đáp án | 57/60 | 57/60 | 60/60 | 48/60 |
| Đáp án rỗng | 12/12 | 12/12 | 12/12 | 11/12 |
| Ngoài phạm vi | 4/4 | 2/4 | 2/4 | 2/4 |

## Theo kiểu biến thể

|  | rules | llm | auto | pick |
|---|---|---|---|---|
| Có dấu | 25/26 | 24/26 | 25/26 | 22/26 |
| Diễn đạt khác | 23/24 | 24/24 | 24/24 | 18/24 |
| Không dấu | 25/26 | 23/26 | 25/26 | 21/26 |

## Theo số bước (câu có đáp án và đáp án rỗng)

|  | rules | llm | auto | pick |
|---|---|---|---|---|
| 1 bước | 69/72 | 69/72 | 72/72 | 59/72 |

## Theo chiều cạnh

|  | rules | llm | auto | pick |
|---|---|---|---|---|
| Đi xuôi | 13/13 | 11/13 | 11/13 | 6/13 |
| Đi ngược | 60/63 | 60/63 | 63/63 | 55/63 |

## Loại lỗi

Cột đầu: số câu mang nhãn đó (một câu có thể mang nhiều nhãn). Trong ngoặc: số câu lấy nhãn đó làm nhãn chính.

| Loại lỗi | rules | llm | auto | pick |
|---|---|---|---|---|
| Không phân tích được câu hỏi | 3 (3) | 2 (2) | 0 (0) | 9 (9) |
| Chọn nhầm node / không tìm thấy node | 0 (0) | 0 (0) | 0 (0) | 0 (0) |
| Sai chuỗi quan hệ | 0 (0) | 1 (1) | 0 (0) | 4 (4) |
| Sai bộ lọc theo chức vụ / thành tích / vị trí | 0 (0) | 0 (0) | 0 (0) | 0 (0) |
| Sai câu hỏi thuộc tính | 0 (0) | 0 (0) | 0 (0) | 0 (0) |
| Xử lý sai câu mơ hồ | 0 (0) | 0 (0) | 0 (0) | 0 (0) |
| Ngoài phạm vi mà vẫn trả lời | 0 (0) | 2 (2) | 2 (2) | 2 (2) |
| Thừa kết quả | 0 (0) | 0 (0) | 0 (0) | 0 (0) |
| Thiếu kết quả | 0 (0) | 0 (0) | 0 (0) | 0 (0) |

auto hỏi LLM 5/76 câu: những câu luật không nhận ra (không có thực thể, hoặc không rõ quan hệ hay thuộc tính). Luật nhận ra rồi thì không hỏi LLM, kể cả khi chuỗi luật chọn sai.

- llm: nhóm có biến thể đạt, biến thể không đạt (nhạy dấu hoặc cách diễn đạt): R010, R034
- pick: nhóm có biến thể đạt, biến thể không đạt (nhạy dấu hoặc cách diễn đạt): R005, R007, R010, R034, R040, R042, R046

## Câu sai, chế độ rules (3)

| Mã | Tập | Câu hỏi | Nhãn | Chi tiết |
|---|---|---|---|---|
| R007-1 | test | Ai có thành tích vô địch tại SEA Games 32? | no_plan | cụm từ quan hệ trong câu không ghép được thành chuỗi hợp lệ: bước đầu spouse_of cần node l |
| R007-2 | test | Liệt kê những người đạt vô địch tại SEA Games 32. | no_plan | cụm từ quan hệ trong câu không ghép được thành chuỗi hợp lệ: bước đầu spouse_of cần node l |
| R007-3 | test | ai co thanh tich vo dich tai sea games 32 | no_plan | cụm từ quan hệ trong câu không ghép được thành chuỗi hợp lệ: bước đầu spouse_of cần node l |

## Câu sai, chế độ llm (5)

| Mã | Tập | Câu hỏi | Nhãn | Chi tiết |
|---|---|---|---|---|
| R010-3 | test | ai la huan luyen vien cua becamex binh duong | wrong_chain | chuỗi `^works_for` thay vì `^plays_for` |
| R034-1 | test | Ai là đồng sáng lập của Học viện Âm nhạc Quốc gia Việt Nam? | no_plan | LLM trả kế hoạch không hợp lệ: chuỗi sai kiểu: trước bước 2 (^owns) không còn loại node nà |
| R034-3 | test | ai la dong sang lap cua hoc vien am nhac quoc gia viet nam | no_plan | LLM trả kế hoạch không hợp lệ: chuỗi sai kiểu: trước bước 2 (^subsidiary_of) không còn loạ |
| R052-1 | test | Ai là chủ tịch nước của Việt Nam? | scope | Ngoài phạm vi mà vẫn trả lời |
| R052-2 | test | ai la chu tich nuoc cua viet nam | scope | Ngoài phạm vi mà vẫn trả lời |

## Câu sai, chế độ auto (2)

| Mã | Tập | Câu hỏi | Nhãn | Chi tiết |
|---|---|---|---|---|
| R052-1 | test | Ai là chủ tịch nước của Việt Nam? | scope | Ngoài phạm vi mà vẫn trả lời |
| R052-2 | test | ai la chu tich nuoc cua viet nam | scope | Ngoài phạm vi mà vẫn trả lời |

## Câu sai, chế độ pick (15)

| Mã | Tập | Câu hỏi | Nhãn | Chi tiết |
|---|---|---|---|---|
| R005-1 | test | Ai có thành tích huy chương đồng tại SEA Games 29? | no_plan | LLM trả kế hoạch không hợp lệ: bước 1 (S11: sự kiện đã tham gia) đi từ Person, nhưng lúc đ |
| R005-2 | test | Liệt kê những người đạt huy chương đồng tại SEA Games 29. | no_plan | LLM trả kế hoạch không hợp lệ: bước 1 (S11: sự kiện đã tham gia) đi từ Person, nhưng lúc đ |
| R007-1 | test | Ai có thành tích vô địch tại SEA Games 32? | no_plan | LLM trả kế hoạch không hợp lệ: bước 1 (S11: sự kiện đã tham gia) đi từ Person, nhưng lúc đ |
| R007-2 | test | Liệt kê những người đạt vô địch tại SEA Games 32. | no_plan | LLM trả kế hoạch không hợp lệ: bước 1 (S11: sự kiện đã tham gia) đi từ Person, nhưng lúc đ |
| R010-2 | test | Các huấn luyện viên của Becamex Bình Dương gồm những ai? | no_plan | LLM trả kế hoạch không hợp lệ: bước 2 (S14: cầu thủ của đội đó) đi từ Organization, nhưng  |
| R010-3 | test | ai la huan luyen vien cua becamex binh duong | wrong_chain | chuỗi `^works_for` thay vì `^plays_for` |
| R034-3 | test | ai la dong sang lap cua hoc vien am nhac quoc gia viet nam | wrong_chain | chuỗi `part_of → ^owns` thay vì `^works_for` |
| R040-2 | test | Nêu các tổ chức mà Nguyễn Hữu Tú giữ chức hiệu trưởng. | wrong_chain | chuỗi `works_for → part_of` thay vì `works_for` |
| R041-1 | test | Nguyễn Xuân Khoát là chủ tịch của đơn vị nào? | wrong_chain | chuỗi `owns` thay vì `works_for` |
| R041-2 | test | Nêu các tổ chức mà Nguyễn Xuân Khoát giữ chức chủ tịch. | no_plan | LLM trả kế hoạch không hợp lệ: chuỗi các bước này cho ra loại Person, nhưng bạn nói câu hỏ |
| R041-3 | test | nguyen xuan khoat la chu tich cua don vi nao | no_plan | LLM trả kế hoạch không hợp lệ: chuỗi các bước này cho ra loại Person, nhưng bạn nói câu hỏ |
| R042-2 | test | Nêu các tổ chức mà Phạm Thế Long giữ chức giám đốc. | no_plan | LLM trả kế hoạch không hợp lệ: chuỗi các bước này cho ra loại Person, nhưng bạn nói câu hỏ |
| R046-3 | test | ai la thu mon cua the cong viettel | no_plan | LLM trả kế hoạch không hợp lệ: bước 1 (S13: đội hoặc câu lạc bộ thi đấu) đi từ Person, như |
| R052-1 | test | Ai là chủ tịch nước của Việt Nam? | scope | Ngoài phạm vi mà vẫn trả lời |
| R052-2 | test | ai la chu tich nuoc cua viet nam | scope | Ngoài phạm vi mà vẫn trả lời |

