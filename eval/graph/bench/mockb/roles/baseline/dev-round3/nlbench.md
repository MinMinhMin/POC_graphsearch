# Báo cáo baseline hỏi đáp tiếng Việt

83 câu, 29 nhóm biến thể; tập dev 83 câu, tập test 0 câu. Loại câu: Có đáp án 67, Đáp án rỗng 12, Ngoài phạm vi 4.
- dataset: /home/tts/Downloads/graph_for_people&lifestyle/eval/graph/mockb
- split: dev
- commit: 07a5d70
- llm_model: gpt-4o-mini
- Số lần gọi LLM (llm và auto dùng chung bộ nhớ đệm): 197.

Một câu đạt khi không mang nhãn lỗi nào. Đáp án chưa người duyệt khi review là claude-mock (Claude ghi) hoặc llm-generated (đường đi lấy mẫu từ graph, câu do LLM viết).

## Tổng quan

| Chế độ | Đạt | Tỉ lệ | Dev | Test | Nhóm đạt đủ mọi biến thể | p50 ms | p95 ms |
|---|---|---|---|---|---|---|---|
| rules | 83/83 | 100% | 83/83 | - | 29/29 | 9.96 | 23.66 |
| llm | 79/83 | 95% | 79/83 | - | 27/29 | 1570.04 | 3311.09 |
| auto | 83/83 | 100% | 83/83 | - | 29/29 | 9.18 | 15.39 |
| pick | 75/83 | 90% | 75/83 | - | 23/29 | 1752.12 | 3481.98 |

p50, p95: thời gian cả câu hỏi (phân tích + tra node + Cypher). Câu có phản hồi LLM lấy từ bộ nhớ đệm không được tính; "-" là không còn câu nào để đo.

## Theo loại câu

|  | rules | llm | auto | pick |
|---|---|---|---|---|
| Có đáp án | 67/67 | 63/67 | 67/67 | 60/67 |
| Đáp án rỗng | 12/12 | 12/12 | 12/12 | 11/12 |
| Ngoài phạm vi | 4/4 | 4/4 | 4/4 | 4/4 |

## Theo kiểu biến thể

|  | rules | llm | auto | pick |
|---|---|---|---|---|
| Có dấu | 29/29 | 28/29 | 29/29 | 25/29 |
| Diễn đạt khác | 25/25 | 23/25 | 25/25 | 23/25 |
| Không dấu | 29/29 | 28/29 | 29/29 | 27/29 |

## Theo số bước (câu có đáp án và đáp án rỗng)

|  | rules | llm | auto | pick |
|---|---|---|---|---|
| 1 bước | 79/79 | 75/79 | 79/79 | 71/79 |

## Theo chiều cạnh

|  | rules | llm | auto | pick |
|---|---|---|---|---|
| Đi xuôi | 10/10 | 7/10 | 10/10 | 7/10 |
| Đi ngược | 73/73 | 72/73 | 73/73 | 68/73 |

## Loại lỗi

Cột đầu: số câu mang nhãn đó (một câu có thể mang nhiều nhãn). Trong ngoặc: số câu lấy nhãn đó làm nhãn chính.

| Loại lỗi | rules | llm | auto | pick |
|---|---|---|---|---|
| Không phân tích được câu hỏi | 0 (0) | 4 (4) | 0 (0) | 4 (4) |
| Chọn nhầm node / không tìm thấy node | 0 (0) | 0 (0) | 0 (0) | 0 (0) |
| Sai chuỗi quan hệ | 0 (0) | 0 (0) | 0 (0) | 4 (4) |
| Sai bộ lọc theo chức vụ / thành tích / vị trí | 0 (0) | 0 (0) | 0 (0) | 0 (0) |
| Sai câu hỏi thuộc tính | 0 (0) | 0 (0) | 0 (0) | 0 (0) |
| Xử lý sai câu mơ hồ | 0 (0) | 0 (0) | 0 (0) | 0 (0) |
| Ngoài phạm vi mà vẫn trả lời | 0 (0) | 0 (0) | 0 (0) | 0 (0) |
| Thừa kết quả | 0 (0) | 0 (0) | 0 (0) | 0 (0) |
| Thiếu kết quả | 0 (0) | 0 (0) | 0 (0) | 0 (0) |

auto hỏi LLM 0/83 câu: những câu luật không nhận ra (không có thực thể, hoặc không rõ quan hệ hay thuộc tính). Luật nhận ra rồi thì không hỏi LLM, kể cả khi chuỗi luật chọn sai.

- llm: nhóm có biến thể đạt, biến thể không đạt (nhạy dấu hoặc cách diễn đạt): R001
- pick: nhóm có biến thể đạt, biến thể không đạt (nhạy dấu hoặc cách diễn đạt): R002, R011, R013, R039, R043, R045

## Câu sai, chế độ rules (0)

Không có.

## Câu sai, chế độ llm (4)

| Mã | Tập | Câu hỏi | Nhãn | Chi tiết |
|---|---|---|---|---|
| R001-2 | dev | Liệt kê những người đạt giải nhì tại Sao Mai 2005. | no_plan | LLM trả kế hoạch không hợp lệ: chuỗi sai kiểu: trước bước 2 (participates_in) không còn lo |
| R039-1 | dev | Lê Viết Quốc là đồng sáng lập của đơn vị nào? | no_plan | LLM trả kế hoạch không hợp lệ: chuỗi sai kiểu: trước bước 2 (^owns) không còn loại node nà |
| R039-2 | dev | Nêu các tổ chức mà Lê Viết Quốc giữ chức đồng sáng lập. | no_plan | LLM trả kế hoạch không hợp lệ: chuỗi sai kiểu: trước bước 2 (^works_for) không còn loại no |
| R039-3 | dev | le viet quoc la dong sang lap cua don vi nao | no_plan | LLM trả kế hoạch không hợp lệ: chuỗi sai kiểu: trước bước 2 (^subsidiary_of) không còn loạ |

## Câu sai, chế độ auto (0)

Không có.

## Câu sai, chế độ pick (8)

| Mã | Tập | Câu hỏi | Nhãn | Chi tiết |
|---|---|---|---|---|
| R002-1 | dev | Ai có thành tích huy chương bạc tại SEA Games 2003? | no_plan | LLM trả kế hoạch không hợp lệ: bước 1 (S11: sự kiện đã tham gia) đi từ Person, nhưng lúc đ |
| R002-2 | dev | Liệt kê những người đạt huy chương bạc tại SEA Games 2003. | no_plan | LLM trả kế hoạch không hợp lệ: bước 1 (S11: sự kiện đã tham gia) đi từ Person, nhưng lúc đ |
| R011-3 | dev | ai la huan luyen vien cua the cong viettel | wrong_chain | chuỗi `^works_for` thay vì `^plays_for` |
| R013-1 | dev | Ai là hậu vệ của Hà Nội FC? | no_plan | LLM trả kế hoạch không hợp lệ: bước 2 (S14: cầu thủ của đội đó) đi từ Organization, nhưng  |
| R039-1 | dev | Lê Viết Quốc là đồng sáng lập của đơn vị nào? | wrong_chain | chuỗi `owns` thay vì `works_for` |
| R039-3 | dev | le viet quoc la dong sang lap cua don vi nao | wrong_chain | chuỗi `owns` thay vì `works_for` |
| R043-2 | dev | Nêu các tổ chức mà Trần Đình Sử giữ chức giảng viên. | wrong_chain | chuỗi `works_for → part_of` thay vì `works_for` |
| R045-1 | dev | Ai có thành tích huy chương đồng tại SEA Games 26? | no_plan | LLM trả kế hoạch không hợp lệ: bước 1 (S11: sự kiện đã tham gia) đi từ Person, nhưng lúc đ |

