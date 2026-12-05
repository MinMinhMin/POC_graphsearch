# Báo cáo baseline hỏi đáp tiếng Việt

55 câu, 35 nhóm biến thể; tập dev 30 câu, tập test 25 câu. Loại câu: Có đáp án 38, Đáp án rỗng 5, Trùng tên (mơ hồ) 6, Ngoài phạm vi 6.
- dataset: eval/graph/silver
- split: all
- commit: 07a5d70
- llm_model: gpt-4o-mini
- Số lần gọi LLM (llm và auto dùng chung bộ nhớ đệm): 62.

Một câu đạt khi không mang nhãn lỗi nào. Đáp án chưa người duyệt khi review là claude-mock (Claude ghi) hoặc llm-generated (đường đi lấy mẫu từ graph, câu do LLM viết).

## Tổng quan

| Chế độ | Đạt | Tỉ lệ | Dev | Test | Nhóm đạt đủ mọi biến thể | p50 ms | p95 ms |
|---|---|---|---|---|---|---|---|
| rules | 54/55 | 98% | 30/30 | 24/25 | 34/35 | 5.8 | 12.78 |
| llm | 42/55 | 76% | 23/30 | 19/25 | 25/35 | 1262.19 | 2524.31 |
| auto | 54/55 | 98% | 30/30 | 24/25 | 34/35 | 6.46 | 11.14 |

p50, p95: thời gian cả câu hỏi (phân tích + tra node + Cypher). Câu có phản hồi LLM lấy từ bộ nhớ đệm không được tính; "-" là không còn câu nào để đo.

## Theo loại câu

|  | rules | llm | auto |
|---|---|---|---|
| Trùng tên (mơ hồ) | 6/6 | 6/6 | 6/6 |
| Có đáp án | 37/38 | 27/38 | 37/38 |
| Đáp án rỗng | 5/5 | 3/5 | 5/5 |
| Ngoài phạm vi | 6/6 | 6/6 | 6/6 |

## Theo kiểu biến thể

|  | rules | llm | auto |
|---|---|---|---|
| Alias / tên khác | 4/4 | 4/4 | 4/4 |
| Có dấu | 32/33 | 25/33 | 32/33 |
| Diễn đạt khác | 2/2 | 2/2 | 2/2 |
| Không dấu | 16/16 | 11/16 | 16/16 |

## Theo số bước (câu có đáp án và đáp án rỗng)

|  | rules | llm | auto |
|---|---|---|---|
| 1 bước | 26/26 | 22/26 | 26/26 |
| 2 bước | 12/12 | 8/12 | 12/12 |
| 3 bước | 4/5 | 0/5 | 4/5 |

## Theo chiều cạnh

|  | rules | llm | auto |
|---|---|---|---|
| Đi xuôi | 24/24 | 20/24 | 24/24 |
| Xuôi và ngược | 10/11 | 5/11 | 10/11 |
| Đi ngược | 14/14 | 11/14 | 14/14 |

## Loại lỗi

Cột đầu: số câu mang nhãn đó (một câu có thể mang nhiều nhãn). Trong ngoặc: số câu lấy nhãn đó làm nhãn chính.

| Loại lỗi | rules | llm | auto |
|---|---|---|---|
| Không phân tích được câu hỏi | 0 (0) | 2 (2) | 0 (0) |
| Chọn nhầm node / không tìm thấy node | 0 (0) | 0 (0) | 0 (0) |
| Sai chuỗi quan hệ | 1 (1) | 10 (10) | 1 (1) |
| Sai câu hỏi thuộc tính | 0 (0) | 0 (0) | 0 (0) |
| Xử lý sai câu mơ hồ | 0 (0) | 1 (1) | 0 (0) |
| Ngoài phạm vi mà vẫn trả lời | 0 (0) | 0 (0) | 0 (0) |
| Thừa kết quả | 0 (0) | 0 (0) | 0 (0) |
| Thiếu kết quả | 0 (0) | 0 (0) | 0 (0) |

Câu mơ hồ theo cách sai:

| Cách sai | rules | llm | auto |
|---|---|---|---|
| false_ask | 0 | 1 | 0 |

auto hỏi LLM 4/55 câu: những câu luật không nhận ra (không có thực thể, hoặc không rõ quan hệ hay thuộc tính). Luật nhận ra rồi thì không hỏi LLM, kể cả khi chuỗi luật chọn sai.

- llm: nhóm có biến thể đạt, biến thể không đạt (nhạy dấu hoặc cách diễn đạt): B08, B11

## Câu sai, chế độ rules (1)

| Mã | Tập | Câu hỏi | Nhãn | Chi tiết |
|---|---|---|---|---|
| B22-1 | test | Những công ty nào cùng tập đoàn với công ty mà Phạm Thanh Thúy làm việc? | wrong_chain | chuỗi `works_for` thay vì `works_for → subsidiary_of → ^subsidiary_of` |

## Câu sai, chế độ llm (13)

| Mã | Tập | Câu hỏi | Nhãn | Chi tiết |
|---|---|---|---|---|
| B25-1 | dev | Nguyễn Thanh Thủy (nghệ sĩ đàn tranh) học ở trường nào? | ambiguity | mơ hồ: false_ask |
| B08-2 | test | truong nao thuoc he thong vinschool | no_plan | LLM trả kế hoạch không hợp lệ: bước đầu ^part_of cần node loại Company, Organization, nhưn |
| B09-1 | dev | Vingroup có những công ty con nào? | wrong_chain | chuỗi `subsidiary_of` thay vì `^subsidiary_of` |
| B09-2 | dev | cong ty con cua vingroup la nhung cong ty nao | wrong_chain | chuỗi `subsidiary_of` thay vì `^subsidiary_of` |
| B11-2 | test | dong doi cua huynh tan tai la ai | wrong_chain | chuỗi `^spouse_of` thay vì `plays_for → ^plays_for` |
| B15-1 | dev | Phạm Thanh Thúy làm việc ở công ty thuộc tập đoàn nào? | wrong_chain | chuỗi `works_for → ^subsidiary_of` thay vì `works_for → subsidiary_of` |
| B15-2 | dev | pham thanh thuy lam viec o cong ty thuoc tap doan nao | wrong_chain | chuỗi `works_for → ^subsidiary_of` thay vì `works_for → subsidiary_of` |
| B20-1 | test | Người học cùng trường với Nhạc sĩ Đặng An Nguyên đang làm việc ở đâu? | wrong_chain | chuỗi `studied_at → ^works_for` thay vì `studied_at → ^studied_at → works_for` |
| B20-2 | test | nguoi hoc cung truong voi nhac si dang an nguyen dang lam viec o dau | no_plan | LLM trả kế hoạch không hợp lệ: chuỗi sai kiểu: trước bước 2 (^studied_at) không còn loại n |
| B21-1 | test | Những người làm việc ở công ty con của Vingroup còn làm việc ở những tổ chức nào? | wrong_chain | chuỗi `^subsidiary_of → ^works_for` thay vì `^subsidiary_of → ^works_for → works_for` |
| B22-1 | test | Những công ty nào cùng tập đoàn với công ty mà Phạm Thanh Thúy làm việc? | wrong_chain | chuỗi `works_for → ^subsidiary_of` thay vì `works_for → subsidiary_of → ^subsidiary_of` |
| B16-1 | dev | Lê Thị Thu Thủy làm việc ở công ty thuộc tập đoàn nào? | wrong_chain | chuỗi `works_for → ^subsidiary_of` thay vì `works_for → subsidiary_of` |
| B18-1 | dev | Đồng đội của Huỳnh Tấn Tài còn thi đấu cho những câu lạc bộ nào? | wrong_chain | chuỗi `plays_for → ^plays_for` thay vì `plays_for → ^plays_for → plays_for` |

## Câu sai, chế độ auto (1)

| Mã | Tập | Câu hỏi | Nhãn | Chi tiết |
|---|---|---|---|---|
| B22-1 | test | Những công ty nào cùng tập đoàn với công ty mà Phạm Thanh Thúy làm việc? | wrong_chain | chuỗi `works_for` thay vì `works_for → subsidiary_of → ^subsidiary_of` |

