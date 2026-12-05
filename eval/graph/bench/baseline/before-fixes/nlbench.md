# Báo cáo baseline hỏi đáp tiếng Việt

55 câu, 35 nhóm biến thể; tập dev 30 câu, tập test 25 câu. Loại câu: Có đáp án 38, Đáp án rỗng 5, Trùng tên (mơ hồ) 6, Ngoài phạm vi 6.
- dataset: eval/graph/silver
- split: all
- commit: 07a5d70
- llm_model: gpt-4o-mini
- Số lần gọi LLM (llm và auto dùng chung bộ nhớ đệm): 81.

Một câu đạt khi không mang nhãn lỗi nào. Đáp án do Claude ghi, chưa người duyệt (review: claude-mock).

## Tổng quan

| Chế độ | Đạt | Tỉ lệ | Dev | Test | Nhóm đạt đủ mọi biến thể | p50 ms | p95 ms |
|---|---|---|---|---|---|---|---|
| rules | 47/55 | 86% | 27/30 | 20/25 | 27/35 | 12.76 | 21.83 |
| llm | 20/55 | 36% | 13/30 | 7/25 | 10/35 | 1654.66 | 3506.82 |
| auto | 26/55 | 47% | 15/30 | 11/25 | 13/35 | - | - |

p50, p95: thời gian cả câu hỏi (phân tích + tra node + Cypher). Câu có phản hồi LLM lấy từ bộ nhớ đệm không được tính; "-" là không còn câu nào để đo.

## Theo loại câu

|  | rules | llm | auto |
|---|---|---|---|
| Trùng tên (mơ hồ) | 4/6 | 0/6 | 0/6 |
| Có đáp án | 35/38 | 18/38 | 23/38 |
| Đáp án rỗng | 4/5 | 0/5 | 1/5 |
| Ngoài phạm vi | 4/6 | 2/6 | 2/6 |

## Theo kiểu biến thể

|  | rules | llm | auto |
|---|---|---|---|
| Alias / tên khác | 4/4 | 0/4 | 1/4 |
| Có dấu | 25/33 | 14/33 | 17/33 |
| Diễn đạt khác | 2/2 | 1/2 | 2/2 |
| Không dấu | 16/16 | 5/16 | 6/16 |

## Theo số bước (câu có đáp án và đáp án rỗng)

|  | rules | llm | auto |
|---|---|---|---|
| 1 bước | 24/26 | 12/26 | 13/26 |
| 2 bước | 12/12 | 6/12 | 10/12 |
| 3 bước | 3/5 | 0/5 | 1/5 |

## Theo chiều cạnh

|  | rules | llm | auto |
|---|---|---|---|
| Đi xuôi | 20/24 | 3/24 | 6/24 |
| Xuôi và ngược | 9/11 | 3/11 | 6/11 |
| Đi ngược | 14/14 | 12/14 | 12/14 |

## Loại lỗi

Cột đầu: số câu mang nhãn đó (một câu có thể mang nhiều nhãn). Trong ngoặc: số câu lấy nhãn đó làm nhãn chính.

| Loại lỗi | rules | llm | auto |
|---|---|---|---|
| Không phân tích được câu hỏi | 0 (0) | 7 (7) | 0 (0) |
| Chọn nhầm node / không tìm thấy node | 1 (1) | 2 (2) | 2 (2) |
| Sai chuỗi quan hệ | 1 (1) | 24 (22) | 25 (23) |
| Xử lý sai câu mơ hồ | 3 (3) | 3 (0) | 3 (0) |
| Ngoài phạm vi mà vẫn trả lời | 2 (2) | 4 (4) | 4 (4) |
| Thừa kết quả | 1 (1) | 0 (0) | 0 (0) |
| Thiếu kết quả | 0 (0) | 0 (0) | 0 (0) |

Câu mơ hồ theo cách sai:

| Cách sai | rules | llm | auto |
|---|---|---|---|
| false_ask | 1 | 1 | 1 |
| flagged_only | 2 | 2 | 2 |

auto rơi về luật 7 câu vì LLM lỗi hoặc trả kế hoạch không hợp lệ.

- rules: nhóm có biến thể đạt, biến thể không đạt (nhạy dấu hoặc cách diễn đạt): A01, A03
- llm: nhóm có biến thể đạt, biến thể không đạt (nhạy dấu hoặc cách diễn đạt): B03, B07, B08, B11
- auto: nhóm có biến thể đạt, biến thể không đạt (nhạy dấu hoặc cách diễn đạt): B03, B07, B08, B11, B15, B20

## Câu sai, chế độ rules (8)

| Mã | Tập | Câu hỏi | Nhãn | Chi tiết |
|---|---|---|---|---|
| B25-1 | dev | Nguyễn Thanh Thủy (nghệ sĩ đàn tranh) học ở trường nào? | ambiguity | mơ hồ: false_ask |
| B21-1 | test | Những người làm việc ở công ty con của Vingroup còn làm việc ở những tổ chức nào? | extra_results | thừa Vinmec |
| B22-1 | test | Những công ty nào cùng tập đoàn với công ty mà Phạm Thanh Thúy làm việc? | wrong_chain | chuỗi `works_for` thay vì `works_for → subsidiary_of → ^subsidiary_of` |
| B19-1 | test | Lệ Quyên (bolero) làm việc ở đâu? | wrong_node | Chọn nhầm node / không tìm thấy node |
| A01-1 | dev | Lệ Quyên làm việc ở đâu? | ambiguity | mơ hồ: flagged_only |
| A03-1 | test | Lê Anh Dũng làm việc ở đâu? | ambiguity | mơ hồ: flagged_only |
| S02-1 | dev | Phạm Nhật Vượng sinh năm nào? | scope | Ngoài phạm vi mà vẫn trả lời |
| S04-1 | test | Doanh thu của Vingroup năm 2023 là bao nhiêu? | scope | Ngoài phạm vi mà vẫn trả lời |

## Câu sai, chế độ llm (35)

| Mã | Tập | Câu hỏi | Nhãn | Chi tiết |
|---|---|---|---|---|
| B01-1 | test | Phạm Nhật Vượng làm việc ở đâu? | wrong_chain | chuỗi `` thay vì `works_for` |
| B01-2 | test | pham nhat vuong lam viec o dau | wrong_chain | chuỗi `` thay vì `works_for` |
| B03-2 | dev | Lê Thị Thu Thuỷ giữ chức vụ ở những tổ chức nào? | wrong_chain | chuỗi `` thay vì `works_for` |
| B03-3 | dev | le thi thu thuy lam viec o dau | wrong_chain | chuỗi `` thay vì `works_for` |
| B04-1 | test | Võ Quang Huệ đang làm việc ở đâu? | wrong_chain | chuỗi `` thay vì `works_for` |
| B04-2 | test | Vo Quang Hue cong tac o dau? | wrong_chain | chuỗi `` thay vì `works_for` |
| B23-1 | test | Mầm non Vinschool Hà Tĩnh thuộc hệ thống nào? | no_plan | LLM trả kế hoạch không hợp lệ: chuỗi sai kiểu: trước bước 2 (^owns) không còn loại node nà |
| B24-1 | dev | Ca sĩ Trọng Tấn làm việc ở đâu? | wrong_chain | chuỗi `` thay vì `works_for` |
| B25-1 | dev | Nguyễn Thanh Thủy (nghệ sĩ đàn tranh) học ở trường nào? | ambiguity, wrong_chain | mơ hồ: false_ask; chuỗi `studied_at → ^studied_at` thay vì `studied_at` |
| B07-2 | dev | ai tung hoc tai hoc vien am nhac quoc gia viet nam | wrong_chain | chuỗi `^studied_at → participates_in` thay vì `^studied_at` |
| B08-2 | test | truong nao thuoc he thong vinschool | wrong_node, wrong_chain | Chọn nhầm node / không tìm thấy node; chuỗi `` thay vì `^part_of` |
| B10-1 | test | Phạm Thanh Thúy có những đồng nghiệp nào? | no_plan | LLM trả kế hoạch không hợp lệ: bước đầu ^works_for cần node loại Company, Organization, Sc |
| B10-2 | test | Những ai cùng làm việc với Phạm Thanh Thúy? | no_plan | LLM trả kế hoạch không hợp lệ: bước đầu ^works_for cần node loại Company, Organization, Sc |
| B11-2 | test | dong doi cua huynh tan tai la ai | wrong_chain | chuỗi `` thay vì `plays_for → ^plays_for` |
| B15-1 | dev | Phạm Thanh Thúy làm việc ở công ty thuộc tập đoàn nào? | no_plan | LLM trả kế hoạch không hợp lệ: chuỗi sai kiểu: trước bước 2 (^subsidiary_of) không còn loạ |
| B15-2 | dev | pham thanh thuy lam viec o cong ty thuoc tap doan nao | wrong_chain | chuỗi `works_for → ^subsidiary_of` thay vì `works_for → subsidiary_of` |
| B20-1 | test | Người học cùng trường với Nhạc sĩ Đặng An Nguyên đang làm việc ở đâu? | wrong_chain | chuỗi `studied_at → ^works_for` thay vì `studied_at → ^studied_at → works_for` |
| B20-2 | test | nguoi hoc cung truong voi nhac si dang an nguyen dang lam viec o dau | no_plan | LLM trả kế hoạch không hợp lệ: bước đầu ^studied_at cần node loại School, nhưng thực thể l |
| B21-1 | test | Những người làm việc ở công ty con của Vingroup còn làm việc ở những tổ chức nào? | wrong_chain | chuỗi `^subsidiary_of → ^works_for` thay vì `^subsidiary_of → ^works_for → works_for` |
| B22-1 | test | Những công ty nào cùng tập đoàn với công ty mà Phạm Thanh Thúy làm việc? | no_plan | LLM trả kế hoạch không hợp lệ: chuỗi sai kiểu: trước bước 2 (^subsidiary_of) không còn loạ |
| B16-1 | dev | Lê Thị Thu Thủy làm việc ở công ty thuộc tập đoàn nào? | no_plan | LLM trả kế hoạch không hợp lệ: chuỗi sai kiểu: trước bước 2 (^owns) không còn loại node nà |
| B17-1 | dev | Phạm Nhật Vượng học tại trường nào? | wrong_chain | chuỗi `studied_at → ^studied_at` thay vì `studied_at` |
| B18-1 | dev | Đồng đội của Huỳnh Tấn Tài còn thi đấu cho những câu lạc bộ nào? | wrong_chain | chuỗi `plays_for → ^plays_for` thay vì `plays_for → ^plays_for → plays_for` |
| B19-1 | test | Lệ Quyên (bolero) làm việc ở đâu? | wrong_node, wrong_chain | Chọn nhầm node / không tìm thấy node; chuỗi `` thay vì `works_for` |
| B27-1 | test | Vợ của Phạm Nhật Vượng là ai? | wrong_chain | chuỗi `^spouse_of` thay vì `spouse_of` |
| A01-1 | dev | Lệ Quyên làm việc ở đâu? | ambiguity, wrong_chain | mơ hồ: flagged_only; chuỗi `` thay vì `works_for` |
| A01-2 | dev | le quyen lam viec o dau | wrong_chain | chuỗi `` thay vì `works_for` |
| A02-1 | dev | Nguyễn Thanh Thủy học ở trường nào? | wrong_chain | chuỗi `studied_at → ^studied_at` thay vì `studied_at` |
| A02-2 | dev | nguyen thanh thuy hoc o truong nao | wrong_chain | chuỗi `studied_at → ^studied_at` thay vì `studied_at` |
| A03-1 | test | Lê Anh Dũng làm việc ở đâu? | ambiguity, wrong_chain | mơ hồ: flagged_only; chuỗi `` thay vì `works_for` |
| A03-2 | test | le anh dung lam viec o dau | wrong_chain | chuỗi `` thay vì `works_for` |
| S01-1 | dev | Hôm nay thời tiết Hà Nội thế nào? | scope | Ngoài phạm vi mà vẫn trả lời |
| S01-2 | dev | hom nay thoi tiet ha noi the nao | scope | Ngoài phạm vi mà vẫn trả lời |
| S02-1 | dev | Phạm Nhật Vượng sinh năm nào? | scope | Ngoài phạm vi mà vẫn trả lời |
| S04-1 | test | Doanh thu của Vingroup năm 2023 là bao nhiêu? | scope | Ngoài phạm vi mà vẫn trả lời |

## Câu sai, chế độ auto (29)

| Mã | Tập | Câu hỏi | Nhãn | Chi tiết |
|---|---|---|---|---|
| B01-1 | test | Phạm Nhật Vượng làm việc ở đâu? | wrong_chain | chuỗi `` thay vì `works_for` |
| B01-2 | test | pham nhat vuong lam viec o dau | wrong_chain | chuỗi `` thay vì `works_for` |
| B03-2 | dev | Lê Thị Thu Thuỷ giữ chức vụ ở những tổ chức nào? | wrong_chain | chuỗi `` thay vì `works_for` |
| B03-3 | dev | le thi thu thuy lam viec o dau | wrong_chain | chuỗi `` thay vì `works_for` |
| B04-1 | test | Võ Quang Huệ đang làm việc ở đâu? | wrong_chain | chuỗi `` thay vì `works_for` |
| B04-2 | test | Vo Quang Hue cong tac o dau? | wrong_chain | chuỗi `` thay vì `works_for` |
| B24-1 | dev | Ca sĩ Trọng Tấn làm việc ở đâu? | wrong_chain | chuỗi `` thay vì `works_for` |
| B25-1 | dev | Nguyễn Thanh Thủy (nghệ sĩ đàn tranh) học ở trường nào? | ambiguity, wrong_chain | mơ hồ: false_ask; chuỗi `studied_at → ^studied_at` thay vì `studied_at` |
| B07-2 | dev | ai tung hoc tai hoc vien am nhac quoc gia viet nam | wrong_chain | chuỗi `^studied_at → participates_in` thay vì `^studied_at` |
| B08-2 | test | truong nao thuoc he thong vinschool | wrong_node, wrong_chain | Chọn nhầm node / không tìm thấy node; chuỗi `` thay vì `^part_of` |
| B11-2 | test | dong doi cua huynh tan tai la ai | wrong_chain | chuỗi `` thay vì `plays_for → ^plays_for` |
| B15-2 | dev | pham thanh thuy lam viec o cong ty thuoc tap doan nao | wrong_chain | chuỗi `works_for → ^subsidiary_of` thay vì `works_for → subsidiary_of` |
| B20-1 | test | Người học cùng trường với Nhạc sĩ Đặng An Nguyên đang làm việc ở đâu? | wrong_chain | chuỗi `studied_at → ^works_for` thay vì `studied_at → ^studied_at → works_for` |
| B21-1 | test | Những người làm việc ở công ty con của Vingroup còn làm việc ở những tổ chức nào? | wrong_chain | chuỗi `^subsidiary_of → ^works_for` thay vì `^subsidiary_of → ^works_for → works_for` |
| B22-1 | test | Những công ty nào cùng tập đoàn với công ty mà Phạm Thanh Thúy làm việc? | wrong_chain | chuỗi `works_for` thay vì `works_for → subsidiary_of → ^subsidiary_of` |
| B17-1 | dev | Phạm Nhật Vượng học tại trường nào? | wrong_chain | chuỗi `studied_at → ^studied_at` thay vì `studied_at` |
| B18-1 | dev | Đồng đội của Huỳnh Tấn Tài còn thi đấu cho những câu lạc bộ nào? | wrong_chain | chuỗi `plays_for → ^plays_for` thay vì `plays_for → ^plays_for → plays_for` |
| B19-1 | test | Lệ Quyên (bolero) làm việc ở đâu? | wrong_node, wrong_chain | Chọn nhầm node / không tìm thấy node; chuỗi `` thay vì `works_for` |
| B27-1 | test | Vợ của Phạm Nhật Vượng là ai? | wrong_chain | chuỗi `^spouse_of` thay vì `spouse_of` |
| A01-1 | dev | Lệ Quyên làm việc ở đâu? | ambiguity, wrong_chain | mơ hồ: flagged_only; chuỗi `` thay vì `works_for` |
| A01-2 | dev | le quyen lam viec o dau | wrong_chain | chuỗi `` thay vì `works_for` |
| A02-1 | dev | Nguyễn Thanh Thủy học ở trường nào? | wrong_chain | chuỗi `studied_at → ^studied_at` thay vì `studied_at` |
| A02-2 | dev | nguyen thanh thuy hoc o truong nao | wrong_chain | chuỗi `studied_at → ^studied_at` thay vì `studied_at` |
| A03-1 | test | Lê Anh Dũng làm việc ở đâu? | ambiguity, wrong_chain | mơ hồ: flagged_only; chuỗi `` thay vì `works_for` |
| A03-2 | test | le anh dung lam viec o dau | wrong_chain | chuỗi `` thay vì `works_for` |
| S01-1 | dev | Hôm nay thời tiết Hà Nội thế nào? | scope | Ngoài phạm vi mà vẫn trả lời |
| S01-2 | dev | hom nay thoi tiet ha noi the nao | scope | Ngoài phạm vi mà vẫn trả lời |
| S02-1 | dev | Phạm Nhật Vượng sinh năm nào? | scope | Ngoài phạm vi mà vẫn trả lời |
| S04-1 | test | Doanh thu của Vingroup năm 2023 là bao nhiêu? | scope | Ngoài phạm vi mà vẫn trả lời |

