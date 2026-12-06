# Báo cáo baseline hỏi đáp tiếng Việt

567 câu, 199 nhóm biến thể; tập dev 312 câu, tập test 255 câu. Loại câu: Có đáp án 453, Hỏi thuộc tính 28, Đáp án rỗng 51, Trùng tên (mơ hồ) 8, Ngoài phạm vi 6, Chỉ nêu thực thể 21.
- dataset: data
- split: all
- selector: semantic
- commit: 9e79a31
- llm_model: gpt-4o-mini
- Số lần gọi LLM (llm và auto dùng chung bộ nhớ đệm): 6.

Một câu đạt khi không mang nhãn lỗi nào. Đáp án chưa người duyệt khi review là claude-mock (Claude ghi) hoặc llm-generated (đường đi lấy mẫu từ graph, câu do LLM viết).

## Tổng quan

| Chế độ | Đạt | Tỉ lệ | Dev | Test | Nhóm đạt đủ mọi biến thể | p50 ms | p95 ms |
|---|---|---|---|---|---|---|---|
| rules | 567/567 | 100% | 312/312 | 255/255 | 199/199 | 11.93 | 22.49 |
| auto | 566/567 | 100% | 312/312 | 254/255 | 198/199 | 9.93 | 15.06 |

p50, p95: thời gian cả câu hỏi (phân tích + tra node + Cypher). Câu có phản hồi LLM lấy từ bộ nhớ đệm không được tính; "-" là không còn câu nào để đo.

## Theo loại câu

|  | rules | auto |
|---|---|---|
| Trùng tên (mơ hồ) | 8/8 | 8/8 |
| Có đáp án | 453/453 | 453/453 |
| Hỏi thuộc tính | 28/28 | 28/28 |
| Đáp án rỗng | 51/51 | 51/51 |
| Ngoài phạm vi | 6/6 | 5/6 |
| Chỉ nêu thực thể | 21/21 | 21/21 |

## Theo kiểu biến thể

|  | rules | auto |
|---|---|---|
| Có dấu | 199/199 | 198/199 |
| Diễn đạt khác | 183/183 | 183/183 |
| Không dấu | 185/185 | 185/185 |

## Theo số bước (câu có đáp án và đáp án rỗng)

|  | rules | auto |
|---|---|---|
| 1 bước | 486/486 | 486/486 |
| 2 bước | 18/18 | 18/18 |

## Theo chiều cạnh

|  | rules | auto |
|---|---|---|
| Đi xuôi | 344/344 | 344/344 |
| Xuôi và ngược | 18/18 | 18/18 |
| Đi ngược | 150/150 | 150/150 |

## Loại lỗi

Cột đầu: số câu mang nhãn đó (một câu có thể mang nhiều nhãn). Trong ngoặc: số câu lấy nhãn đó làm nhãn chính.

| Loại lỗi | rules | auto |
|---|---|---|
| Không phân tích được câu hỏi | 0 (0) | 0 (0) |
| Chọn nhầm node / không tìm thấy node | 0 (0) | 0 (0) |
| Sai chuỗi quan hệ | 0 (0) | 0 (0) |
| Sai bộ lọc theo chức vụ / thành tích / vị trí / giới tính | 0 (0) | 0 (0) |
| Sai câu hỏi thuộc tính | 0 (0) | 0 (0) |
| Xử lý sai câu mơ hồ | 0 (0) | 0 (0) |
| Ngoài phạm vi mà vẫn trả lời | 0 (0) | 1 (1) |
| Thừa kết quả | 0 (0) | 0 (0) |
| Thiếu kết quả | 0 (0) | 0 (0) |

auto hỏi LLM 6/567 câu: những câu luật không nhận ra (không có thực thể, hoặc không rõ quan hệ hay thuộc tính). Luật nhận ra rồi thì không hỏi LLM, kể cả khi chuỗi luật chọn sai.


## Câu sai, chế độ rules (0)

Không có.

## Câu sai, chế độ auto (1)

| Mã | Tập | Câu hỏi | Nhãn | Chi tiết |
|---|---|---|---|---|
| P208-1 | test | Công ty nào do Lý Anh Tông sở hữu? | scope | Ngoài phạm vi mà vẫn trả lời |

