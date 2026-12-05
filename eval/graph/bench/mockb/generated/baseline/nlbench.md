# Báo cáo baseline hỏi đáp tiếng Việt

159 câu, 53 nhóm biến thể; tập dev 0 câu, tập test 159 câu. Loại câu: Có đáp án 144, Đáp án rỗng 15.
- dataset: eval/graph/mockb
- split: test
- commit: 07a5d70
- llm_model: gpt-4o-mini
- Số lần gọi LLM (llm và auto dùng chung bộ nhớ đệm): 437.

Một câu đạt khi không mang nhãn lỗi nào. Đáp án chưa người duyệt khi review là claude-mock (Claude ghi) hoặc llm-generated (đường đi lấy mẫu từ graph, câu do LLM viết).

## Tổng quan

| Chế độ | Đạt | Tỉ lệ | Dev | Test | Nhóm đạt đủ mọi biến thể | p50 ms | p95 ms |
|---|---|---|---|---|---|---|---|
| rules | 62/159 | 39% | - | 62/159 | 7/53 | 12.76 | 25.82 |
| llm | 63/159 | 40% | - | 63/159 | 14/53 | 1950.43 | 3812.86 |
| auto | 78/159 | 49% | - | 78/159 | 14/53 | 8.84 | 16.55 |
| pick | 86/159 | 54% | - | 86/159 | 18/53 | 1879.02 | 4075.06 |

p50, p95: thời gian cả câu hỏi (phân tích + tra node + Cypher). Câu có phản hồi LLM lấy từ bộ nhớ đệm không được tính; "-" là không còn câu nào để đo.

## Theo loại câu

|  | rules | llm | auto | pick |
|---|---|---|---|---|
| Có đáp án | 54/144 | 57/144 | 67/144 | 80/144 |
| Đáp án rỗng | 8/15 | 6/15 | 11/15 | 6/15 |

## Theo kiểu biến thể

|  | rules | llm | auto | pick |
|---|---|---|---|---|
| Có dấu | 18/53 | 21/53 | 22/53 | 30/53 |
| Diễn đạt khác | 24/53 | 23/53 | 30/53 | 30/53 |
| Không dấu | 20/53 | 19/53 | 26/53 | 26/53 |

## Theo số bước (câu có đáp án và đáp án rỗng)

|  | rules | llm | auto | pick |
|---|---|---|---|---|
| 1 bước | 30/45 | 33/45 | 38/45 | 29/45 |
| 2 bước | 27/69 | 30/69 | 35/69 | 46/69 |
| 3 bước | 5/45 | 0/45 | 5/45 | 11/45 |

## Theo chiều cạnh

|  | rules | llm | auto | pick |
|---|---|---|---|---|
| Đi xuôi | 18/27 | 14/27 | 18/27 | 19/27 |
| Xuôi và ngược | 30/108 | 30/108 | 38/108 | 55/108 |
| Đi ngược | 14/24 | 19/24 | 22/24 | 12/24 |

## Loại lỗi

Cột đầu: số câu mang nhãn đó (một câu có thể mang nhiều nhãn). Trong ngoặc: số câu lấy nhãn đó làm nhãn chính.

| Loại lỗi | rules | llm | auto | pick |
|---|---|---|---|---|
| Không phân tích được câu hỏi | 42 (42) | 52 (52) | 19 (19) | 25 (25) |
| Chọn nhầm node / không tìm thấy node | 0 (0) | 0 (0) | 0 (0) | 3 (3) |
| Sai chuỗi quan hệ | 55 (55) | 44 (44) | 62 (62) | 46 (45) |
| Sai câu hỏi thuộc tính | 0 (0) | 0 (0) | 0 (0) | 0 (0) |
| Xử lý sai câu mơ hồ | 0 (0) | 0 (0) | 0 (0) | 0 (0) |
| Ngoài phạm vi mà vẫn trả lời | 0 (0) | 0 (0) | 0 (0) | 0 (0) |
| Thừa kết quả | 0 (0) | 0 (0) | 0 (0) | 0 (0) |
| Thiếu kết quả | 0 (0) | 0 (0) | 0 (0) | 0 (0) |

auto hỏi LLM 42/159 câu: những câu luật không nhận ra (không có thực thể, hoặc không rõ quan hệ hay thuộc tính). Luật nhận ra rồi thì không hỏi LLM, kể cả khi chuỗi luật chọn sai.

- rules: nhóm có biến thể đạt, biến thể không đạt (nhạy dấu hoặc cách diễn đạt): G003, G005, G006, G007, G009, G016, G020, G027, G029, G035, G037, G038, G039, G043, G044, G046, G048, G049, G055, G057, G064, G067, G068, G071, G074, G078, G086, G091, G098, G102, G106
- llm: nhóm có biến thể đạt, biến thể không đạt (nhạy dấu hoặc cách diễn đạt): G001, G016, G020, G027, G029, G037, G039, G047, G049, G060, G064, G067, G068
- auto: nhóm có biến thể đạt, biến thể không đạt (nhạy dấu hoặc cách diễn đạt): G016, G020, G027, G029, G035, G037, G038, G039, G043, G044, G048, G049, G055, G057, G064, G067, G068, G071, G078, G086, G091, G098, G102, G106
- pick: nhóm có biến thể đạt, biến thể không đạt (nhạy dấu hoặc cách diễn đạt): G001, G019, G027, G032, G043, G044, G046, G048, G049, G052, G071, G077, G083, G086, G091, G095, G098, G102, G106

## Câu sai, chế độ rules (97)

| Mã | Tập | Câu hỏi | Nhãn | Chi tiết |
|---|---|---|---|---|
| G003-1 | test | Cho biết những người tranh tài Sao Mai 2005. | no_plan | không nhận ra câu hỏi cần quan hệ nào hay thuộc tính nào của thực thể |
| G003-3 | test | nhung nguoi di thi sao mai 2005 | no_plan | không nhận ra câu hỏi cần quan hệ nào hay thuộc tính nào của thực thể |
| G005-2 | test | Hãy liệt kê những người đi thi Hoa hậu Việt Nam 2018. | no_plan | không nhận ra câu hỏi cần quan hệ nào hay thuộc tính nào của thực thể |
| G006-1 | test | Cho biết những người đầu quân cho Quảng Nam FC. | no_plan | không nhận ra câu hỏi cần quan hệ nào hay thuộc tính nào của thực thể |
| G006-3 | test | nhung nguoi dai dien cho quang nam fc | no_plan | không nhận ra câu hỏi cần quan hệ nào hay thuộc tính nào của thực thể |
| G007-3 | test | nhung nguoi phuc vu tai dai hoc fpt | no_plan | không nhận ra câu hỏi cần quan hệ nào hay thuộc tính nào của thực thể |
| G009-2 | test | Hãy liệt kê những người phục vụ tại Bệnh viện Bạch Mai. | no_plan | không nhận ra câu hỏi cần quan hệ nào hay thuộc tính nào của thực thể |
| G014-1 | test | Cho biết cuộc tranh tài của Lan Quỳnh. | no_plan | không nhận ra câu hỏi cần quan hệ nào hay thuộc tính nào của thực thể |
| G014-2 | test | Hãy liệt kê giải đấu của Lan Quỳnh. | no_plan | không nhận ra câu hỏi cần quan hệ nào hay thuộc tính nào của thực thể |
| G014-3 | test | cuoc thi cua lan quynh | no_plan | không nhận ra câu hỏi cần quan hệ nào hay thuộc tính nào của thực thể |
| G016-1 | test | Cho biết đội tuyển của Đức Thắng (Nguyễn Đức Thắng HLV). | no_plan | không nhận ra câu hỏi cần quan hệ nào hay thuộc tính nào của thực thể |
| G020-1 | test | Cho biết nơi đào tạo của Phạm Huy Hoàng (Tôi đi code dạo). | no_plan | không nhận ra câu hỏi cần quan hệ nào hay thuộc tính nào của thực thể |
| G027-2 | test | Hãy liệt kê cơ sở giáo dục được sở hữu bởi Liên đoàn Bóng đá Việt Nam. | wrong_chain | chuỗi `^owns` thay vì `^part_of` |
| G029-1 | test | Cho biết những người góp mặt trong Hội Nhà báo Việt Nam. | no_plan | cụm từ quan hệ trong câu không ghép được thành chuỗi hợp lệ: bước đầu participates_in cần  |
| G029-2 | test | Hãy liệt kê những người đầu quân cho Hội Nhà báo Việt Nam. | no_plan | không nhận ra câu hỏi cần quan hệ nào hay thuộc tính nào của thực thể |
| G032-1 | test | Cho biết cuộc thi của những người tham dự SEA Games 29. | wrong_chain | chuỗi `^participates_in` thay vì `^participates_in → participates_in` |
| G032-2 | test | Hãy liệt kê cuộc tranh tài của những người tranh tài SEA Games 29. | no_plan | không nhận ra câu hỏi cần quan hệ nào hay thuộc tính nào của thực thể |
| G032-3 | test | giai dau cua nhung nguoi tham gia sea games 29 | wrong_chain | chuỗi `^participates_in` thay vì `^participates_in → participates_in` |
| G035-1 | test | Cho biết đội tuyển của những người tham dự SEA Games 19. | wrong_chain | chuỗi `^participates_in` thay vì `^participates_in → plays_for` |
| G035-2 | test | Hãy liệt kê đội thi đấu của những người tranh tài SEA Games 19. | no_plan | cụm từ quan hệ trong câu không ghép được thành chuỗi hợp lệ: bước đầu plays_for cần node l |
| G037-1 | test | Cho biết đội thi đấu của những người tranh tài Asian Games 2014. | no_plan | cụm từ quan hệ trong câu không ghép được thành chuỗi hợp lệ: bước đầu plays_for cần node l |
| G037-3 | test | nhom thi dau cua nhung nguoi di thi asian games 2014 | no_plan | cụm từ quan hệ trong câu không ghép được thành chuỗi hợp lệ: bước đầu plays_for cần node l |
| G038-1 | test | Cho biết nơi đào tạo của những người tham dự Sao Mai 2015. | wrong_chain | chuỗi `^participates_in` thay vì `^participates_in → studied_at` |
| G038-2 | test | Hãy liệt kê nơi học tập của những người tranh tài Sao Mai 2015. | no_plan | cụm từ quan hệ trong câu không ghép được thành chuỗi hợp lệ: bước đầu studied_at cần node  |
| G039-2 | test | Hãy liệt kê địa điểm học của những người đi thi Sao Mai 2011. | no_plan | cụm từ quan hệ trong câu không ghép được thành chuỗi hợp lệ: bước đầu studied_at cần node  |
| G039-3 | test | truong dao tao cua nhung nguoi tham du sao mai 2011 | wrong_chain | chuỗi `^participates_in` thay vì `^participates_in → studied_at` |
| G043-1 | test | Cho biết nơi đào tạo của những người được đào tạo tại Nhạc viện Tchaikovsky. | wrong_chain | chuỗi `^studied_at` thay vì `^studied_at → studied_at` |
| G043-2 | test | Hãy liệt kê nơi học tập của những người tiếp nhận giáo dục tại Nhạc viện Tchaikovsky. | wrong_chain | chuỗi `^studied_at` thay vì `^studied_at → studied_at` |
| G044-2 | test | Hãy liệt kê nơi đào tạo của những người được đào tạo tại Đại học Khoa học Tự nhiên. | wrong_chain | chuỗi `^studied_at` thay vì `^studied_at → studied_at` |
| G044-3 | test | noi hoc tap cua nhung nguoi tiep nhan giao duc tai dai hoc khoa hoc tu nhien | wrong_chain | chuỗi `^studied_at` thay vì `^studied_at → studied_at` |
| G046-1 | test | Cho biết nơi làm việc của những người tham gia học Nhạc viện Tchaikovsky. | no_plan | câu hỏi gộp hai quan hệ khác nhau ("tham gia", "học"); chuỗi quan hệ chỉ đi một đường, hãy |
| G048-2 | test | Hãy liệt kê nơi đào tạo của những người làm việc cho Nhà hát Ca múa nhạc Việt Nam. | wrong_chain | chuỗi `^works_for` thay vì `^works_for → studied_at` |
| G048-3 | test | noi hoc tap cua nhung nguoi phuc vu tai nha hat ca mua nhac viet nam | no_plan | cụm từ quan hệ trong câu không ghép được thành chuỗi hợp lệ: bước đầu studied_at cần node  |
| G049-2 | test | Hãy liệt kê nơi công tác của những người phục vụ tại VinFast. | wrong_chain | chuỗi `^works_for` thay vì `^works_for → works_for` |
| G052-1 | test | Cho biết những người tranh tài giải đấu của Đỗ Thị Hà. | no_plan | không nhận ra câu hỏi cần quan hệ nào hay thuộc tính nào của thực thể |
| G052-2 | test | Hãy liệt kê những người tham gia cuộc thi của Đỗ Thị Hà. | wrong_chain | chuỗi `participates_in` thay vì `participates_in → ^participates_in` |
| G052-3 | test | nhung nguoi di thi cuoc tranh tai cua do thi ha | no_plan | không nhận ra câu hỏi cần quan hệ nào hay thuộc tính nào của thực thể |
| G055-1 | test | Cho biết những người đầu quân cho đội tuyển của Võ Nguyên Hoàng. | no_plan | không nhận ra câu hỏi cần quan hệ nào hay thuộc tính nào của thực thể |
| G055-3 | test | nhung nguoi dai dien cho don vi thi dau cua vo nguyen hoang | wrong_chain | chuỗi `plays_for` thay vì `plays_for → ^plays_for` |
| G056-1 | test | Cho biết những người góp mặt trong đơn vị thi đấu của Nguyễn Thanh Tùng (thủ môn). | no_plan | cụm từ quan hệ trong câu không ghép được thành chuỗi hợp lệ: chuỗi sai kiểu: trước bước 2  |
| G056-2 | test | Hãy liệt kê những người đầu quân cho nhóm thi đấu của Nguyễn Thanh Tùng (thủ môn). | wrong_chain | chuỗi `plays_for` thay vì `plays_for → ^plays_for` |
| G056-3 | test | nhung nguoi thi dau cho doi tuyen cua nguyen thanh tung (thu mon) | wrong_chain | chuỗi `plays_for` thay vì `plays_for → ^plays_for` |
| G057-1 | test | Cho biết những người đầu quân cho đội tuyển của Trần Gia Bảo. | no_plan | không nhận ra câu hỏi cần quan hệ nào hay thuộc tính nào của thực thể |
| G057-3 | test | nhung nguoi dai dien cho don vi thi dau cua tran gia bao | wrong_chain | chuỗi `plays_for` thay vì `plays_for → ^plays_for` |
| G060-1 | test | Cho biết những người làm việc cho trường đào tạo của Nguyễn Thị Bích Hậu (parenting). | wrong_chain | chuỗi `works_for` thay vì `studied_at → ^works_for` |
| G060-2 | test | Hãy liệt kê những người phục vụ tại trung tâm học tập của Nguyễn Thị Bích Hậu (parenting). | wrong_chain | chuỗi `studied_at` thay vì `studied_at → ^works_for` |
| G060-3 | test | nhung nguoi giu chuc vu tai noi dao tao cua nguyen thi bich hau (parenting) | wrong_chain | chuỗi `works_for` thay vì `studied_at → ^works_for` |
| G064-1 | test | Cho biết những người đầu quân cho nơi làm việc của Nguyễn Minh Đức (thủ môn). | wrong_chain | chuỗi `works_for` thay vì `works_for → ^plays_for` |
| G064-3 | test | nhung nguoi dai dien cho noi cong tac cua nguyen minh duc (thu mon) | wrong_chain | chuỗi `works_for` thay vì `works_for → ^plays_for` |
| G067-3 | test | nhung nguoi tiep nhan giao duc tai don vi cong tac cua tran dinh tuan (ts khoa 1907) | wrong_chain | chuỗi `works_for` thay vì `works_for → ^studied_at` |
| G068-3 | test | nhung nguoi phuc vu tai noi lam viec cua tran hong thai (khcn) | wrong_chain | chuỗi `works_for` thay vì `works_for → ^works_for` |
| G071-1 | test | Cho biết công ty chủ của nơi làm việc của Phạm Thanh Thúy. | wrong_chain | chuỗi `works_for` thay vì `works_for → subsidiary_of` |
| G071-2 | test | Hãy liệt kê công ty chính của đơn vị công tác của Phạm Thanh Thúy. | wrong_chain | chuỗi `works_for` thay vì `works_for → subsidiary_of` |
| G074-1 | test | Cho biết đơn vị công tác của những người đi thi Giọng hát Việt nhí 2014. | no_plan | cụm từ quan hệ trong câu không ghép được thành chuỗi hợp lệ: bước đầu works_for cần node l |
| G074-3 | test | noi lam viec cua nhung nguoi tranh tai giong hat viet nhi 2014 | no_plan | cụm từ quan hệ trong câu không ghép được thành chuỗi hợp lệ: bước đầu works_for cần node l |
| G078-1 | test | Cho biết công ty chính của nơi làm việc của Lê Văn Viện. | wrong_chain | chuỗi `works_for` thay vì `works_for → subsidiary_of` |
| G078-3 | test | to chuc chu quan cua noi cong tac cua le van vien | wrong_chain | chuỗi `works_for` thay vì `works_for → subsidiary_of` |
| G079-1 | test | Cho biết những người tham gia cuộc tranh tài của những người tham dự SEA Games 26. | wrong_chain | chuỗi `^participates_in → participates_in` thay vì `^participates_in → participates_in → ^participates_in` |
| G079-2 | test | Hãy liệt kê những người đi thi giải đấu của những người tranh tài SEA Games 26. | no_plan | không nhận ra câu hỏi cần quan hệ nào hay thuộc tính nào của thực thể |
| G079-3 | test | nhung nguoi tham du cuoc thi cua nhung nguoi tham gia sea games 26 | wrong_chain | chuỗi `^participates_in → participates_in` thay vì `^participates_in → participates_in → ^participates_in` |
| G080-1 | test | Cho biết những người tranh tài cuộc thi của những người đi thi Hoa hậu Thế giới Việt Nam 2022. | no_plan | không nhận ra câu hỏi cần quan hệ nào hay thuộc tính nào của thực thể |
| G080-2 | test | Hãy liệt kê những người tham gia cuộc tranh tài của những người tham dự Hoa hậu Thế giới Việt Nam 2022. | wrong_chain | chuỗi `^participates_in → participates_in` thay vì `^participates_in → participates_in → ^participates_in` |
| G080-3 | test | nhung nguoi di thi giai dau cua nhung nguoi tranh tai hoa hau the gioi viet nam 2022 | no_plan | không nhận ra câu hỏi cần quan hệ nào hay thuộc tính nào của thực thể |
| G082-1 | test | Cho biết những người tham dự cuộc tranh tài của những người theo học Học viện Âm nhạc Quốc gia Việt Nam. | wrong_chain | chuỗi `^studied_at → participates_in` thay vì `^studied_at → participates_in → ^participates_in` |
| G082-2 | test | Hãy liệt kê những người tranh tài giải đấu của những người tham gia học Học viện Âm nhạc Quốc gia Việt Nam. | no_plan | câu hỏi gộp hai quan hệ khác nhau ("tham gia", "học"); chuỗi quan hệ chỉ đi một đường, hãy |
| G082-3 | test | nhung nguoi tham gia cuoc thi cua nhung nguoi hoc tap tai hoc vien am nhac quoc gia viet nam | wrong_chain | chuỗi `^studied_at → participates_in` thay vì `^studied_at → participates_in → ^participates_in` |
| G083-1 | test | Cho biết những người tranh tài cuộc tranh tài của những người học ở Học viện Ngoại giao. | wrong_chain | chuỗi `^studied_at` thay vì `^studied_at → participates_in → ^participates_in` |
| G083-2 | test | Hãy liệt kê những người tham gia giải đấu của những người học tại Học viện Ngoại giao. | wrong_chain | chuỗi `^studied_at → participates_in` thay vì `^studied_at → participates_in → ^participates_in` |
| G083-3 | test | nhung nguoi di thi cuoc thi cua nhung nguoi theo hoc hoc vien ngoai giao | wrong_chain | chuỗi `^studied_at` thay vì `^studied_at → participates_in → ^participates_in` |
| G086-2 | test | Hãy liệt kê những người phục vụ tại nơi công tác của những người theo học Đại học Yale. | wrong_chain | chuỗi `^studied_at → works_for` thay vì `^studied_at → works_for → ^works_for` |
| G086-3 | test | nhung nguoi giu chuc vu tai noi lam viec cua nhung nguoi tham gia hoc dai hoc yale | no_plan | câu hỏi gộp hai quan hệ khác nhau ("tham gia", "hoc"); chuỗi quan hệ chỉ đi một đường, hãy |
| G091-1 | test | Cho biết những người đảm nhiệm tại nơi công tác của những người phục vụ tại VPBank. | wrong_chain | chuỗi `^works_for → works_for` thay vì `^works_for → works_for → ^works_for` |
| G091-3 | test | nhung nguoi phuc vu tai don vi cong tac cua nhung nguoi dam nhiem tai vpbank | wrong_chain | chuỗi `^works_for → works_for` thay vì `^works_for → works_for → ^works_for` |
| G093-1 | test | Cho biết cuộc thi của những người tranh tài cuộc tranh tài của Nguyễn Thị Ngọc Hoa. | no_plan | không nhận ra câu hỏi cần quan hệ nào hay thuộc tính nào của thực thể |
| G093-2 | test | Hãy liệt kê cuộc tranh tài của những người tham gia giải đấu của Nguyễn Thị Ngọc Hoa. | wrong_chain | chuỗi `participates_in` thay vì `participates_in → ^participates_in → participates_in` |
| G093-3 | test | giai dau cua nhung nguoi di thi cuoc thi cua nguyen thi ngoc hoa | no_plan | không nhận ra câu hỏi cần quan hệ nào hay thuộc tính nào của thực thể |
| G095-1 | test | Cho biết cuộc tranh tài của những người góp mặt trong nhóm thi đấu của Nguyễn Đình Bắc. | no_plan | cụm từ quan hệ trong câu không ghép được thành chuỗi hợp lệ: chuỗi sai kiểu: trước bước 2  |
| G095-2 | test | Hãy liệt kê giải đấu của những người đầu quân cho đội tuyển của Nguyễn Đình Bắc. | no_plan | không nhận ra câu hỏi cần quan hệ nào hay thuộc tính nào của thực thể |
| G095-3 | test | cuoc thi cua nhung nguoi thi dau cho doi thi dau cua nguyen dinh bac | wrong_chain | chuỗi `plays_for → ^plays_for` thay vì `plays_for → ^plays_for → participates_in` |
| G096-1 | test | Cho biết giải đấu của những người tham gia vào đội tuyển của Nguyễn Vadim. | wrong_chain | chuỗi `participates_in` thay vì `plays_for → ^plays_for → participates_in` |
| G096-2 | test | Hãy liệt kê cuộc thi của những người góp mặt trong đội thi đấu của Nguyễn Vadim. | no_plan | cụm từ quan hệ trong câu không ghép được thành chuỗi hợp lệ: chuỗi sai kiểu: trước bước 2  |
| G096-3 | test | cuoc tranh tai cua nhung nguoi dau quan cho don vi thi dau cua nguyen vadim | wrong_chain | chuỗi `plays_for` thay vì `plays_for → ^plays_for → participates_in` |
| G098-1 | test | Cho biết đơn vị thi đấu của những người đầu quân cho đội tuyển của Lê Nguyên Hoàng. | wrong_chain | chuỗi `plays_for` thay vì `plays_for → ^plays_for → plays_for` |
| G098-3 | test | doi tuyen cua nhung nguoi dai dien cho don vi thi dau cua le nguyen hoang | wrong_chain | chuỗi `plays_for` thay vì `plays_for → ^plays_for → plays_for` |
| G099-1 | test | Cho biết nơi công tác của những người tham gia vào đội thi đấu của Nguyễn Công Nhật. | no_plan | cụm từ quan hệ trong câu không ghép được thành chuỗi hợp lệ: chuỗi sai kiểu: trước bước 2  |
| G099-2 | test | Hãy liệt kê nơi làm việc của những người góp mặt trong đơn vị thi đấu của Nguyễn Công Nhật. | no_plan | cụm từ quan hệ trong câu không ghép được thành chuỗi hợp lệ: chuỗi sai kiểu: trước bước 2  |
| G099-3 | test | don vi cong tac cua nhung nguoi dau quan cho nhom thi dau cua nguyen cong nhat | wrong_chain | chuỗi `plays_for → ^works_for` thay vì `plays_for → ^plays_for → works_for` |
| G100-1 | test | Cho biết đội tuyển của những người làm việc cho đơn vị thi đấu của Cao Pendant Quang Vinh. | wrong_chain | chuỗi `plays_for → ^works_for` thay vì `plays_for → ^works_for → plays_for` |
| G100-2 | test | Hãy liệt kê đội thi đấu của những người phục vụ tại nhóm thi đấu của Cao Pendant Quang Vinh. | wrong_chain | chuỗi `plays_for → ^plays_for` thay vì `plays_for → ^works_for → plays_for` |
| G100-3 | test | don vi thi dau cua nhung nguoi giu chuc vu tai doi tuyen cua cao pendant quang vinh | wrong_chain | chuỗi `works_for → ^plays_for` thay vì `plays_for → ^works_for → plays_for` |
| G102-1 | test | Cho biết trường đào tạo của những người học tại trường học của Nguyễn Quốc Trung (nhạc sĩ rock). | wrong_chain | chuỗi `studied_at → ^studied_at` thay vì `studied_at → ^studied_at → studied_at` |
| G102-3 | test | noi dao tao cua nhung nguoi tham gia hoc truong dao tao cua nguyen quoc trung (nhac si rock) | no_plan | câu hỏi gộp hai quan hệ khác nhau ("tham gia", "hoc"); chuỗi quan hệ chỉ đi một đường, hãy |
| G103-1 | test | Cho biết trường học của những người làm việc cho nơi đào tạo của Quốc Trung. | wrong_chain | chuỗi `works_for → ^studied_at` thay vì `studied_at → ^works_for → studied_at` |
| G103-2 | test | Hãy liệt kê địa điểm học của những người phục vụ tại nơi học tập của Quốc Trung. | wrong_chain | chuỗi `studied_at → ^studied_at` thay vì `studied_at → ^works_for → studied_at` |
| G103-3 | test | truong dao tao cua nhung nguoi giu chuc vu tai truong hoc cua quoc trung | wrong_chain | chuỗi `studied_at → ^works_for` thay vì `studied_at → ^works_for → studied_at` |
| G106-1 | test | Cho biết trung tâm học tập của những người phục vụ tại nơi công tác của Đặng Văn Chung. | wrong_chain | chuỗi `works_for → ^studied_at` thay vì `works_for → ^works_for → studied_at` |
| G106-2 | test | Hãy liệt kê nơi đào tạo của những người giữ chức vụ tại nơi làm việc của Đặng Văn Chung. | wrong_chain | chuỗi `works_for → ^works_for` thay vì `works_for → ^works_for → studied_at` |

## Câu sai, chế độ llm (96)

| Mã | Tập | Câu hỏi | Nhãn | Chi tiết |
|---|---|---|---|---|
| G001-1 | test | Cho biết trường thuộc về Vinschool. | no_plan | LLM trả kế hoạch không hợp lệ: bước đầu ^part_of cần node loại Company, Organization, nhưn |
| G001-3 | test | truong thuoc quyen vinschool | no_plan | LLM trả kế hoạch không hợp lệ: bước đầu ^part_of cần node loại Company, Organization, nhưn |
| G014-1 | test | Cho biết cuộc tranh tài của Lan Quỳnh. | no_plan | LLM trả kế hoạch không hợp lệ: chuỗi sai kiểu: trước bước 2 (^participates_in) không còn l |
| G014-2 | test | Hãy liệt kê giải đấu của Lan Quỳnh. | no_plan | LLM trả kế hoạch không hợp lệ: chuỗi sai kiểu: trước bước 2 (hosts) không còn loại node nà |
| G014-3 | test | cuoc thi cua lan quynh | no_plan | không liên quan tới graph |
| G016-1 | test | Cho biết đội tuyển của Đức Thắng (Nguyễn Đức Thắng HLV). | no_plan | LLM trả kế hoạch không hợp lệ: chuỗi sai kiểu: trước bước 2 (^plays_for) không còn loại no |
| G016-3 | test | don vi thi dau cua duc thang (nguyen duc thang hlv) | no_plan | LLM trả kế hoạch không hợp lệ: bước đầu ^works_for cần node loại Company, Organization, Sc |
| G020-1 | test | Cho biết nơi đào tạo của Phạm Huy Hoàng (Tôi đi code dạo). | wrong_chain | chuỗi `` thay vì `studied_at` |
| G020-3 | test | truong hoc cua pham huy hoang (toi di code dao) | wrong_chain | chuỗi `` thay vì `studied_at` |
| G027-2 | test | Hãy liệt kê cơ sở giáo dục được sở hữu bởi Liên đoàn Bóng đá Việt Nam. | no_plan | LLM trả kế hoạch không hợp lệ: chuỗi sai kiểu: trước bước 2 (part_of) không còn loại node  |
| G027-3 | test | truong thuoc ve lien doan bong da viet nam | no_plan | LLM trả kế hoạch không hợp lệ: chuỗi sai kiểu: trước bước 2 (^organizes) không còn loại no |
| G029-1 | test | Cho biết những người góp mặt trong Hội Nhà báo Việt Nam. | no_plan | LLM trả kế hoạch không hợp lệ: chuỗi sai kiểu: trước bước 2 (hosts) không còn loại node nà |
| G032-1 | test | Cho biết cuộc thi của những người tham dự SEA Games 29. | no_plan | LLM trả kế hoạch không hợp lệ: chuỗi sai kiểu: trước bước 2 (^hosts) không còn loại node n |
| G032-2 | test | Hãy liệt kê cuộc tranh tài của những người tranh tài SEA Games 29. | wrong_chain | chuỗi `^participates_in` thay vì `^participates_in → participates_in` |
| G032-3 | test | giai dau cua nhung nguoi tham gia sea games 29 | wrong_chain | chuỗi `^participates_in` thay vì `^participates_in → participates_in` |
| G037-1 | test | Cho biết đội thi đấu của những người tranh tài Asian Games 2014. | no_plan | LLM trả kế hoạch không hợp lệ: chuỗi sai kiểu: trước bước 3 (^plays_for) không còn loại no |
| G039-1 | test | Cho biết trường học của những người tham gia Sao Mai 2011. | no_plan | LLM trả kế hoạch không hợp lệ: bước đầu participates_in cần node loại Person, nhưng thực t |
| G043-1 | test | Cho biết nơi đào tạo của những người được đào tạo tại Nhạc viện Tchaikovsky. | wrong_chain | chuỗi `^studied_at` thay vì `^studied_at → studied_at` |
| G043-2 | test | Hãy liệt kê nơi học tập của những người tiếp nhận giáo dục tại Nhạc viện Tchaikovsky. | wrong_chain | chuỗi `^studied_at` thay vì `^studied_at → studied_at` |
| G043-3 | test | truong hoc cua nhung nguoi hoc o nhac vien tchaikovsky | wrong_chain | chuỗi `^studied_at` thay vì `^studied_at → studied_at` |
| G044-1 | test | Cho biết trung tâm học tập của những người học tập tại Đại học Khoa học Tự nhiên. | no_plan | LLM trả kế hoạch không hợp lệ: chuỗi sai kiểu: trước bước 2 (^works_for) không còn loại no |
| G044-2 | test | Hãy liệt kê nơi đào tạo của những người được đào tạo tại Đại học Khoa học Tự nhiên. | wrong_chain | chuỗi `^studied_at` thay vì `^studied_at → studied_at` |
| G044-3 | test | noi hoc tap cua nhung nguoi tiep nhan giao duc tai dai hoc khoa hoc tu nhien | wrong_chain | chuỗi `^studied_at` thay vì `^studied_at → studied_at` |
| G047-2 | test | Hãy liệt kê nơi làm việc của những người học tại Đại học Kinh tế Quốc dân. | no_plan | LLM trả kế hoạch không hợp lệ: chuỗi sai kiểu: trước bước 2 (works_for) không còn loại nod |
| G049-2 | test | Hãy liệt kê nơi công tác của những người phục vụ tại VinFast. | wrong_chain | chuỗi `^works_for` thay vì `^works_for → works_for` |
| G049-3 | test | noi lam viec cua nhung nguoi giu chuc vu tai vinfast | wrong_chain | chuỗi `^works_for` thay vì `^works_for → works_for` |
| G052-1 | test | Cho biết những người tranh tài giải đấu của Đỗ Thị Hà. | no_plan | LLM trả kế hoạch không hợp lệ: chuỗi sai kiểu: trước bước 2 (^plays_for) không còn loại no |
| G052-2 | test | Hãy liệt kê những người tham gia cuộc thi của Đỗ Thị Hà. | no_plan | LLM trả kế hoạch không hợp lệ: chuỗi sai kiểu: trước bước 2 (^participates_in) không còn l |
| G052-3 | test | nhung nguoi di thi cuoc tranh tai cua do thi ha | no_plan | không liên quan tới graph |
| G055-1 | test | Cho biết những người đầu quân cho đội tuyển của Võ Nguyên Hoàng. | no_plan | LLM trả kế hoạch không hợp lệ: bước đầu ^plays_for cần node loại Organization, nhưng thực  |
| G055-2 | test | Hãy liệt kê những người thi đấu cho đội thi đấu của Võ Nguyên Hoàng. | no_plan | LLM trả kế hoạch không hợp lệ: bước đầu ^plays_for cần node loại Organization, nhưng thực  |
| G055-3 | test | nhung nguoi dai dien cho don vi thi dau cua vo nguyen hoang | no_plan | LLM trả kế hoạch không hợp lệ: chuỗi sai kiểu: trước bước 2 (^works_for) không còn loại no |
| G056-1 | test | Cho biết những người góp mặt trong đơn vị thi đấu của Nguyễn Thanh Tùng (thủ môn). | no_plan | LLM trả kế hoạch không hợp lệ: chuỗi sai kiểu: trước bước 2 (participates_in) không còn lo |
| G056-2 | test | Hãy liệt kê những người đầu quân cho nhóm thi đấu của Nguyễn Thanh Tùng (thủ môn). | no_plan | LLM trả kế hoạch không hợp lệ: quan hệ chưa khai báo trong ontology: participants_in |
| G056-3 | test | nhung nguoi thi dau cho doi tuyen cua nguyen thanh tung (thu mon) | wrong_chain | chuỗi `plays_for` thay vì `plays_for → ^plays_for` |
| G057-1 | test | Cho biết những người đầu quân cho đội tuyển của Trần Gia Bảo. | wrong_chain | chuỗi `plays_for → ^works_for` thay vì `plays_for → ^plays_for` |
| G057-2 | test | Hãy liệt kê những người thi đấu cho đội thi đấu của Trần Gia Bảo. | no_plan | LLM trả kế hoạch không hợp lệ: chuỗi sai kiểu: trước bước 2 (^works_for) không còn loại no |
| G057-3 | test | nhung nguoi dai dien cho don vi thi dau cua tran gia bao | no_plan | LLM trả kế hoạch không hợp lệ: chuỗi sai kiểu: trước bước 2 (^plays_for) không còn loại no |
| G060-2 | test | Hãy liệt kê những người phục vụ tại trung tâm học tập của Nguyễn Thị Bích Hậu (parenting). | no_plan | LLM trả kế hoạch không hợp lệ: chuỗi sai kiểu: trước bước 2 (^works_for) không còn loại no |
| G064-3 | test | nhung nguoi dai dien cho noi cong tac cua nguyen minh duc (thu mon) | no_plan | LLM trả kế hoạch không hợp lệ: bước đầu ^participates_in cần node loại Event, nhưng thực t |
| G067-3 | test | nhung nguoi tiep nhan giao duc tai don vi cong tac cua tran dinh tuan (ts khoa 1907) | no_plan | LLM trả kế hoạch không hợp lệ: chuỗi sai kiểu: trước bước 2 (^part_of) không còn loại node |
| G068-3 | test | nhung nguoi phuc vu tai noi lam viec cua tran hong thai (khcn) | wrong_chain | chuỗi `works_for` thay vì `works_for → ^works_for` |
| G071-1 | test | Cho biết công ty chủ của nơi làm việc của Phạm Thanh Thúy. | wrong_chain | chuỗi `works_for → ^owns` thay vì `works_for → subsidiary_of` |
| G071-2 | test | Hãy liệt kê công ty chính của đơn vị công tác của Phạm Thanh Thúy. | wrong_chain | chuỗi `works_for → ^part_of` thay vì `works_for → subsidiary_of` |
| G071-3 | test | cong ty me cua noi cong tac cua pham thanh thuy | wrong_chain | chuỗi `works_for → ^owns` thay vì `works_for → subsidiary_of` |
| G077-1 | test | Cho biết nơi công tác của những người giữ chức vụ tại Nhà hát Cải lương Việt Nam. | wrong_chain | chuỗi `^works_for` thay vì `^works_for → works_for` |
| G077-2 | test | Hãy liệt kê nơi làm việc của những người đảm nhiệm tại Nhà hát Cải lương Việt Nam. | wrong_chain | chuỗi `^works_for` thay vì `^works_for → works_for` |
| G077-3 | test | don vi cong tac cua nhung nguoi lam viec cho nha hat cai luong viet nam | wrong_chain | chuỗi `^works_for` thay vì `^works_for → works_for` |
| G078-1 | test | Cho biết công ty chính của nơi làm việc của Lê Văn Viện. | wrong_chain | chuỗi `works_for → ^subsidiary_of` thay vì `works_for → subsidiary_of` |
| G078-2 | test | Hãy liệt kê công ty mẹ của đơn vị công tác của Lê Văn Viện. | wrong_chain | chuỗi `works_for → ^subsidiary_of` thay vì `works_for → subsidiary_of` |
| G078-3 | test | to chuc chu quan cua noi cong tac cua le van vien | wrong_chain | chuỗi `works_for → organizes` thay vì `works_for → subsidiary_of` |
| G079-1 | test | Cho biết những người tham gia cuộc tranh tài của những người tham dự SEA Games 26. | wrong_chain | chuỗi `^participates_in` thay vì `^participates_in → participates_in → ^participates_in` |
| G079-2 | test | Hãy liệt kê những người đi thi giải đấu của những người tranh tài SEA Games 26. | no_plan | LLM trả kế hoạch không hợp lệ: chuỗi sai kiểu: trước bước 2 (^works_for) không còn loại no |
| G079-3 | test | nhung nguoi tham du cuoc thi cua nhung nguoi tham gia sea games 26 | wrong_chain | chuỗi `^participates_in` thay vì `^participates_in → participates_in → ^participates_in` |
| G080-1 | test | Cho biết những người tranh tài cuộc thi của những người đi thi Hoa hậu Thế giới Việt Nam 2022. | no_plan | LLM trả kế hoạch không hợp lệ: không có node nào tên "cuộc thi Hoa hậu Thế giới Việt Nam 2 |
| G080-2 | test | Hãy liệt kê những người tham gia cuộc tranh tài của những người tham dự Hoa hậu Thế giới Việt Nam 2022. | wrong_chain | chuỗi `^participates_in` thay vì `^participates_in → participates_in → ^participates_in` |
| G080-3 | test | nhung nguoi di thi giai dau cua nhung nguoi tranh tai hoa hau the gioi viet nam 2022 | wrong_chain | chuỗi `^participates_in` thay vì `^participates_in → participates_in → ^participates_in` |
| G082-1 | test | Cho biết những người tham dự cuộc tranh tài của những người theo học Học viện Âm nhạc Quốc gia Việt Nam. | no_plan | LLM trả kế hoạch không hợp lệ: chuỗi sai kiểu: trước bước 2 (works_for) không còn loại nod |
| G082-2 | test | Hãy liệt kê những người tranh tài giải đấu của những người tham gia học Học viện Âm nhạc Quốc gia Việt Nam. | wrong_chain | chuỗi `^studied_at → participates_in` thay vì `^studied_at → participates_in → ^participates_in` |
| G082-3 | test | nhung nguoi tham gia cuoc thi cua nhung nguoi hoc tap tai hoc vien am nhac quoc gia viet nam | no_plan | LLM trả kế hoạch không hợp lệ: chuỗi sai kiểu: trước bước 2 (works_for) không còn loại nod |
| G083-1 | test | Cho biết những người tranh tài cuộc tranh tài của những người học ở Học viện Ngoại giao. | no_plan | LLM trả kế hoạch không hợp lệ: chuỗi sai kiểu: trước bước 3 (^participates_in) không còn l |
| G083-2 | test | Hãy liệt kê những người tham gia giải đấu của những người học tại Học viện Ngoại giao. | wrong_chain | chuỗi `^studied_at → participates_in` thay vì `^studied_at → participates_in → ^participates_in` |
| G083-3 | test | nhung nguoi di thi cuoc thi cua nhung nguoi theo hoc hoc vien ngoai giao | wrong_chain | chuỗi `^studied_at → participates_in` thay vì `^studied_at → participates_in → ^participates_in` |
| G086-1 | test | Cho biết những người làm việc cho đơn vị công tác của những người học tại Đại học Yale. | wrong_chain | chuỗi `^studied_at → works_for` thay vì `^studied_at → works_for → ^works_for` |
| G086-2 | test | Hãy liệt kê những người phục vụ tại nơi công tác của những người theo học Đại học Yale. | no_plan | LLM trả kế hoạch không hợp lệ: chuỗi sai kiểu: trước bước 2 (works_for) không còn loại nod |
| G086-3 | test | nhung nguoi giu chuc vu tai noi lam viec cua nhung nguoi tham gia hoc dai hoc yale | no_plan | LLM trả kế hoạch không hợp lệ: chuỗi sai kiểu: trước bước 2 (works_for) không còn loại nod |
| G091-1 | test | Cho biết những người đảm nhiệm tại nơi công tác của những người phục vụ tại VPBank. | wrong_chain | chuỗi `^works_for → works_for` thay vì `^works_for → works_for → ^works_for` |
| G091-2 | test | Hãy liệt kê những người làm việc cho nơi làm việc của những người giữ chức vụ tại VPBank. | wrong_chain | chuỗi `^works_for → works_for` thay vì `^works_for → works_for → ^works_for` |
| G091-3 | test | nhung nguoi phuc vu tai don vi cong tac cua nhung nguoi dam nhiem tai vpbank | wrong_chain | chuỗi `^works_for → participates_in` thay vì `^works_for → works_for → ^works_for` |
| G093-1 | test | Cho biết cuộc thi của những người tranh tài cuộc tranh tài của Nguyễn Thị Ngọc Hoa. | no_plan | LLM trả kế hoạch không hợp lệ: chuỗi sai kiểu: trước bước 2 (^organizes) không còn loại no |
| G093-2 | test | Hãy liệt kê cuộc tranh tài của những người tham gia giải đấu của Nguyễn Thị Ngọc Hoa. | wrong_chain | chuỗi `participates_in → ^hosts` thay vì `participates_in → ^participates_in → participates_in` |
| G093-3 | test | giai dau cua nhung nguoi di thi cuoc thi cua nguyen thi ngoc hoa | no_plan | LLM trả kế hoạch không hợp lệ: chuỗi sai kiểu: trước bước 2 (^participates_in) không còn l |
| G095-1 | test | Cho biết cuộc tranh tài của những người góp mặt trong nhóm thi đấu của Nguyễn Đình Bắc. | no_plan | LLM trả kế hoạch không hợp lệ: chuỗi sai kiểu: trước bước 2 (^participates_in) không còn l |
| G095-2 | test | Hãy liệt kê giải đấu của những người đầu quân cho đội tuyển của Nguyễn Đình Bắc. | no_plan | LLM trả kế hoạch không hợp lệ: chuỗi sai kiểu: trước bước 2 (participates_in) không còn lo |
| G095-3 | test | cuoc thi cua nhung nguoi thi dau cho doi thi dau cua nguyen dinh bac | no_plan | LLM trả kế hoạch không hợp lệ: bước đầu ^works_for cần node loại Company, Organization, Sc |
| G096-1 | test | Cho biết giải đấu của những người tham gia vào đội tuyển của Nguyễn Vadim. | no_plan | LLM trả kế hoạch không hợp lệ: chuỗi sai kiểu: trước bước 2 (works_for) không còn loại nod |
| G096-2 | test | Hãy liệt kê cuộc thi của những người góp mặt trong đội thi đấu của Nguyễn Vadim. | no_plan | LLM trả kế hoạch không hợp lệ: chuỗi sai kiểu: trước bước 2 (participates_in) không còn lo |
| G096-3 | test | cuoc tranh tai cua nhung nguoi dau quan cho don vi thi dau cua nguyen vadim | no_plan | LLM trả kế hoạch không hợp lệ: bước đầu ^plays_for cần node loại Organization, nhưng thực  |
| G098-1 | test | Cho biết đơn vị thi đấu của những người đầu quân cho đội tuyển của Lê Nguyên Hoàng. | wrong_chain | chuỗi `plays_for → ^works_for` thay vì `plays_for → ^plays_for → plays_for` |
| G098-2 | test | Hãy liệt kê nhóm thi đấu của những người thi đấu cho đội thi đấu của Lê Nguyên Hoàng. | wrong_chain | chuỗi `plays_for → ^plays_for` thay vì `plays_for → ^plays_for → plays_for` |
| G098-3 | test | doi tuyen cua nhung nguoi dai dien cho don vi thi dau cua le nguyen hoang | no_plan | LLM trả kế hoạch không hợp lệ: chuỗi sai kiểu: trước bước 2 (^works_for) không còn loại no |
| G099-1 | test | Cho biết nơi công tác của những người tham gia vào đội thi đấu của Nguyễn Công Nhật. | wrong_chain | chuỗi `plays_for → ^works_for` thay vì `plays_for → ^plays_for → works_for` |
| G099-2 | test | Hãy liệt kê nơi làm việc của những người góp mặt trong đơn vị thi đấu của Nguyễn Công Nhật. | wrong_chain | chuỗi `plays_for → ^works_for` thay vì `plays_for → ^plays_for → works_for` |
| G099-3 | test | don vi cong tac cua nhung nguoi dau quan cho nhom thi dau cua nguyen cong nhat | wrong_chain | chuỗi `plays_for → ^works_for` thay vì `plays_for → ^plays_for → works_for` |
| G100-1 | test | Cho biết đội tuyển của những người làm việc cho đơn vị thi đấu của Cao Pendant Quang Vinh. | no_plan | LLM trả kế hoạch không hợp lệ: chuỗi sai kiểu: trước bước 2 (owns) không còn loại node nào |
| G100-2 | test | Hãy liệt kê đội thi đấu của những người phục vụ tại nhóm thi đấu của Cao Pendant Quang Vinh. | no_plan | LLM trả kế hoạch không hợp lệ: chuỗi sai kiểu: trước bước 2 (^plays_for) không còn loại no |
| G100-3 | test | don vi thi dau cua nhung nguoi giu chuc vu tai doi tuyen cua cao pendant quang vinh | no_plan | LLM trả kế hoạch không hợp lệ: chuỗi sai kiểu: trước bước 2 (^plays_for) không còn loại no |
| G102-1 | test | Cho biết trường đào tạo của những người học tại trường học của Nguyễn Quốc Trung (nhạc sĩ rock). | wrong_chain | chuỗi `studied_at → ^studied_at` thay vì `studied_at → ^studied_at → studied_at` |
| G102-2 | test | Hãy liệt kê trung tâm học tập của những người theo học địa điểm học của Nguyễn Quốc Trung (nhạc sĩ rock). | wrong_chain | chuỗi `studied_at → ^studied_at` thay vì `studied_at → ^studied_at → studied_at` |
| G102-3 | test | noi dao tao cua nhung nguoi tham gia hoc truong dao tao cua nguyen quoc trung (nhac si rock) | no_plan | LLM trả kế hoạch không hợp lệ: chuỗi sai kiểu: trước bước 2 (participates_in) không còn lo |
| G103-1 | test | Cho biết trường học của những người làm việc cho nơi đào tạo của Quốc Trung. | no_plan | LLM trả kế hoạch không hợp lệ: bước đầu ^works_for cần node loại Company, Organization, Sc |
| G103-2 | test | Hãy liệt kê địa điểm học của những người phục vụ tại nơi học tập của Quốc Trung. | no_plan | LLM trả kế hoạch không hợp lệ: chuỗi sai kiểu: trước bước 3 (^studied_at) không còn loại n |
| G103-3 | test | truong dao tao cua nhung nguoi giu chuc vu tai truong hoc cua quoc trung | no_plan | LLM trả kế hoạch không hợp lệ: intent relation cần chain không rỗng; không có quan hệ phù  |
| G106-1 | test | Cho biết trung tâm học tập của những người phục vụ tại nơi công tác của Đặng Văn Chung. | wrong_chain | chuỗi `works_for → ^studied_at` thay vì `works_for → ^works_for → studied_at` |
| G106-2 | test | Hãy liệt kê nơi đào tạo của những người giữ chức vụ tại nơi làm việc của Đặng Văn Chung. | wrong_chain | chuỗi `works_for → ^studied_at` thay vì `works_for → ^works_for → studied_at` |
| G106-3 | test | noi hoc tap cua nhung nguoi dam nhiem tai don vi cong tac cua dang van chung | no_plan | LLM trả kế hoạch không hợp lệ: bước đầu ^works_for cần node loại Company, Organization, Sc |

## Câu sai, chế độ auto (81)

| Mã | Tập | Câu hỏi | Nhãn | Chi tiết |
|---|---|---|---|---|
| G014-1 | test | Cho biết cuộc tranh tài của Lan Quỳnh. | no_plan | luật: không nhận ra câu hỏi cần quan hệ nào hay thuộc tính nào của thực thể; LLM: LLM trả  |
| G014-2 | test | Hãy liệt kê giải đấu của Lan Quỳnh. | no_plan | luật: không nhận ra câu hỏi cần quan hệ nào hay thuộc tính nào của thực thể; LLM: LLM trả  |
| G014-3 | test | cuoc thi cua lan quynh | no_plan | không liên quan tới graph |
| G016-1 | test | Cho biết đội tuyển của Đức Thắng (Nguyễn Đức Thắng HLV). | no_plan | luật: không nhận ra câu hỏi cần quan hệ nào hay thuộc tính nào của thực thể; LLM: LLM trả  |
| G020-1 | test | Cho biết nơi đào tạo của Phạm Huy Hoàng (Tôi đi code dạo). | wrong_chain | chuỗi `` thay vì `studied_at` |
| G027-2 | test | Hãy liệt kê cơ sở giáo dục được sở hữu bởi Liên đoàn Bóng đá Việt Nam. | wrong_chain | chuỗi `^owns` thay vì `^part_of` |
| G029-1 | test | Cho biết những người góp mặt trong Hội Nhà báo Việt Nam. | no_plan | luật: cụm từ quan hệ trong câu không ghép được thành chuỗi hợp lệ: bước đầu participates_i |
| G032-1 | test | Cho biết cuộc thi của những người tham dự SEA Games 29. | wrong_chain | chuỗi `^participates_in` thay vì `^participates_in → participates_in` |
| G032-2 | test | Hãy liệt kê cuộc tranh tài của những người tranh tài SEA Games 29. | wrong_chain | chuỗi `^participates_in` thay vì `^participates_in → participates_in` |
| G032-3 | test | giai dau cua nhung nguoi tham gia sea games 29 | wrong_chain | chuỗi `^participates_in` thay vì `^participates_in → participates_in` |
| G035-1 | test | Cho biết đội tuyển của những người tham dự SEA Games 19. | wrong_chain | chuỗi `^participates_in` thay vì `^participates_in → plays_for` |
| G037-1 | test | Cho biết đội thi đấu của những người tranh tài Asian Games 2014. | no_plan | luật: cụm từ quan hệ trong câu không ghép được thành chuỗi hợp lệ: bước đầu plays_for cần  |
| G038-1 | test | Cho biết nơi đào tạo của những người tham dự Sao Mai 2015. | wrong_chain | chuỗi `^participates_in` thay vì `^participates_in → studied_at` |
| G039-3 | test | truong dao tao cua nhung nguoi tham du sao mai 2011 | wrong_chain | chuỗi `^participates_in` thay vì `^participates_in → studied_at` |
| G043-1 | test | Cho biết nơi đào tạo của những người được đào tạo tại Nhạc viện Tchaikovsky. | wrong_chain | chuỗi `^studied_at` thay vì `^studied_at → studied_at` |
| G043-2 | test | Hãy liệt kê nơi học tập của những người tiếp nhận giáo dục tại Nhạc viện Tchaikovsky. | wrong_chain | chuỗi `^studied_at` thay vì `^studied_at → studied_at` |
| G044-2 | test | Hãy liệt kê nơi đào tạo của những người được đào tạo tại Đại học Khoa học Tự nhiên. | wrong_chain | chuỗi `^studied_at` thay vì `^studied_at → studied_at` |
| G044-3 | test | noi hoc tap cua nhung nguoi tiep nhan giao duc tai dai hoc khoa hoc tu nhien | wrong_chain | chuỗi `^studied_at` thay vì `^studied_at → studied_at` |
| G048-2 | test | Hãy liệt kê nơi đào tạo của những người làm việc cho Nhà hát Ca múa nhạc Việt Nam. | wrong_chain | chuỗi `^works_for` thay vì `^works_for → studied_at` |
| G049-2 | test | Hãy liệt kê nơi công tác của những người phục vụ tại VinFast. | wrong_chain | chuỗi `^works_for` thay vì `^works_for → works_for` |
| G052-1 | test | Cho biết những người tranh tài giải đấu của Đỗ Thị Hà. | no_plan | luật: không nhận ra câu hỏi cần quan hệ nào hay thuộc tính nào của thực thể; LLM: LLM trả  |
| G052-2 | test | Hãy liệt kê những người tham gia cuộc thi của Đỗ Thị Hà. | wrong_chain | chuỗi `participates_in` thay vì `participates_in → ^participates_in` |
| G052-3 | test | nhung nguoi di thi cuoc tranh tai cua do thi ha | no_plan | không liên quan tới graph |
| G055-1 | test | Cho biết những người đầu quân cho đội tuyển của Võ Nguyên Hoàng. | no_plan | luật: không nhận ra câu hỏi cần quan hệ nào hay thuộc tính nào của thực thể; LLM: LLM trả  |
| G055-3 | test | nhung nguoi dai dien cho don vi thi dau cua vo nguyen hoang | wrong_chain | chuỗi `plays_for` thay vì `plays_for → ^plays_for` |
| G056-1 | test | Cho biết những người góp mặt trong đơn vị thi đấu của Nguyễn Thanh Tùng (thủ môn). | no_plan | luật: cụm từ quan hệ trong câu không ghép được thành chuỗi hợp lệ: chuỗi sai kiểu: trước b |
| G056-2 | test | Hãy liệt kê những người đầu quân cho nhóm thi đấu của Nguyễn Thanh Tùng (thủ môn). | wrong_chain | chuỗi `plays_for` thay vì `plays_for → ^plays_for` |
| G056-3 | test | nhung nguoi thi dau cho doi tuyen cua nguyen thanh tung (thu mon) | wrong_chain | chuỗi `plays_for` thay vì `plays_for → ^plays_for` |
| G057-1 | test | Cho biết những người đầu quân cho đội tuyển của Trần Gia Bảo. | wrong_chain | chuỗi `plays_for → ^works_for` thay vì `plays_for → ^plays_for` |
| G057-3 | test | nhung nguoi dai dien cho don vi thi dau cua tran gia bao | wrong_chain | chuỗi `plays_for` thay vì `plays_for → ^plays_for` |
| G060-1 | test | Cho biết những người làm việc cho trường đào tạo của Nguyễn Thị Bích Hậu (parenting). | wrong_chain | chuỗi `works_for` thay vì `studied_at → ^works_for` |
| G060-2 | test | Hãy liệt kê những người phục vụ tại trung tâm học tập của Nguyễn Thị Bích Hậu (parenting). | wrong_chain | chuỗi `studied_at` thay vì `studied_at → ^works_for` |
| G060-3 | test | nhung nguoi giu chuc vu tai noi dao tao cua nguyen thi bich hau (parenting) | wrong_chain | chuỗi `works_for` thay vì `studied_at → ^works_for` |
| G064-1 | test | Cho biết những người đầu quân cho nơi làm việc của Nguyễn Minh Đức (thủ môn). | wrong_chain | chuỗi `works_for` thay vì `works_for → ^plays_for` |
| G064-3 | test | nhung nguoi dai dien cho noi cong tac cua nguyen minh duc (thu mon) | wrong_chain | chuỗi `works_for` thay vì `works_for → ^plays_for` |
| G067-3 | test | nhung nguoi tiep nhan giao duc tai don vi cong tac cua tran dinh tuan (ts khoa 1907) | wrong_chain | chuỗi `works_for` thay vì `works_for → ^studied_at` |
| G068-3 | test | nhung nguoi phuc vu tai noi lam viec cua tran hong thai (khcn) | wrong_chain | chuỗi `works_for` thay vì `works_for → ^works_for` |
| G071-1 | test | Cho biết công ty chủ của nơi làm việc của Phạm Thanh Thúy. | wrong_chain | chuỗi `works_for` thay vì `works_for → subsidiary_of` |
| G071-2 | test | Hãy liệt kê công ty chính của đơn vị công tác của Phạm Thanh Thúy. | wrong_chain | chuỗi `works_for` thay vì `works_for → subsidiary_of` |
| G078-1 | test | Cho biết công ty chính của nơi làm việc của Lê Văn Viện. | wrong_chain | chuỗi `works_for` thay vì `works_for → subsidiary_of` |
| G078-3 | test | to chuc chu quan cua noi cong tac cua le van vien | wrong_chain | chuỗi `works_for` thay vì `works_for → subsidiary_of` |
| G079-1 | test | Cho biết những người tham gia cuộc tranh tài của những người tham dự SEA Games 26. | wrong_chain | chuỗi `^participates_in → participates_in` thay vì `^participates_in → participates_in → ^participates_in` |
| G079-2 | test | Hãy liệt kê những người đi thi giải đấu của những người tranh tài SEA Games 26. | no_plan | luật: không nhận ra câu hỏi cần quan hệ nào hay thuộc tính nào của thực thể; LLM: LLM trả  |
| G079-3 | test | nhung nguoi tham du cuoc thi cua nhung nguoi tham gia sea games 26 | wrong_chain | chuỗi `^participates_in → participates_in` thay vì `^participates_in → participates_in → ^participates_in` |
| G080-1 | test | Cho biết những người tranh tài cuộc thi của những người đi thi Hoa hậu Thế giới Việt Nam 2022. | no_plan | luật: không nhận ra câu hỏi cần quan hệ nào hay thuộc tính nào của thực thể; LLM: LLM trả  |
| G080-2 | test | Hãy liệt kê những người tham gia cuộc tranh tài của những người tham dự Hoa hậu Thế giới Việt Nam 2022. | wrong_chain | chuỗi `^participates_in → participates_in` thay vì `^participates_in → participates_in → ^participates_in` |
| G080-3 | test | nhung nguoi di thi giai dau cua nhung nguoi tranh tai hoa hau the gioi viet nam 2022 | wrong_chain | chuỗi `^participates_in` thay vì `^participates_in → participates_in → ^participates_in` |
| G082-1 | test | Cho biết những người tham dự cuộc tranh tài của những người theo học Học viện Âm nhạc Quốc gia Việt Nam. | wrong_chain | chuỗi `^studied_at → participates_in` thay vì `^studied_at → participates_in → ^participates_in` |
| G082-2 | test | Hãy liệt kê những người tranh tài giải đấu của những người tham gia học Học viện Âm nhạc Quốc gia Việt Nam. | wrong_chain | chuỗi `^studied_at → participates_in` thay vì `^studied_at → participates_in → ^participates_in` |
| G082-3 | test | nhung nguoi tham gia cuoc thi cua nhung nguoi hoc tap tai hoc vien am nhac quoc gia viet nam | wrong_chain | chuỗi `^studied_at → participates_in` thay vì `^studied_at → participates_in → ^participates_in` |
| G083-1 | test | Cho biết những người tranh tài cuộc tranh tài của những người học ở Học viện Ngoại giao. | wrong_chain | chuỗi `^studied_at` thay vì `^studied_at → participates_in → ^participates_in` |
| G083-2 | test | Hãy liệt kê những người tham gia giải đấu của những người học tại Học viện Ngoại giao. | wrong_chain | chuỗi `^studied_at → participates_in` thay vì `^studied_at → participates_in → ^participates_in` |
| G083-3 | test | nhung nguoi di thi cuoc thi cua nhung nguoi theo hoc hoc vien ngoai giao | wrong_chain | chuỗi `^studied_at` thay vì `^studied_at → participates_in → ^participates_in` |
| G086-2 | test | Hãy liệt kê những người phục vụ tại nơi công tác của những người theo học Đại học Yale. | wrong_chain | chuỗi `^studied_at → works_for` thay vì `^studied_at → works_for → ^works_for` |
| G086-3 | test | nhung nguoi giu chuc vu tai noi lam viec cua nhung nguoi tham gia hoc dai hoc yale | no_plan | luật: câu hỏi gộp hai quan hệ khác nhau ("tham gia", "hoc"); chuỗi quan hệ chỉ đi một đườn |
| G091-1 | test | Cho biết những người đảm nhiệm tại nơi công tác của những người phục vụ tại VPBank. | wrong_chain | chuỗi `^works_for → works_for` thay vì `^works_for → works_for → ^works_for` |
| G091-3 | test | nhung nguoi phuc vu tai don vi cong tac cua nhung nguoi dam nhiem tai vpbank | wrong_chain | chuỗi `^works_for → works_for` thay vì `^works_for → works_for → ^works_for` |
| G093-1 | test | Cho biết cuộc thi của những người tranh tài cuộc tranh tài của Nguyễn Thị Ngọc Hoa. | no_plan | luật: không nhận ra câu hỏi cần quan hệ nào hay thuộc tính nào của thực thể; LLM: LLM trả  |
| G093-2 | test | Hãy liệt kê cuộc tranh tài của những người tham gia giải đấu của Nguyễn Thị Ngọc Hoa. | wrong_chain | chuỗi `participates_in` thay vì `participates_in → ^participates_in → participates_in` |
| G093-3 | test | giai dau cua nhung nguoi di thi cuoc thi cua nguyen thi ngoc hoa | no_plan | luật: không nhận ra câu hỏi cần quan hệ nào hay thuộc tính nào của thực thể; LLM: LLM trả  |
| G095-1 | test | Cho biết cuộc tranh tài của những người góp mặt trong nhóm thi đấu của Nguyễn Đình Bắc. | no_plan | luật: cụm từ quan hệ trong câu không ghép được thành chuỗi hợp lệ: chuỗi sai kiểu: trước b |
| G095-2 | test | Hãy liệt kê giải đấu của những người đầu quân cho đội tuyển của Nguyễn Đình Bắc. | no_plan | luật: không nhận ra câu hỏi cần quan hệ nào hay thuộc tính nào của thực thể; LLM: LLM trả  |
| G095-3 | test | cuoc thi cua nhung nguoi thi dau cho doi thi dau cua nguyen dinh bac | wrong_chain | chuỗi `plays_for → ^plays_for` thay vì `plays_for → ^plays_for → participates_in` |
| G096-1 | test | Cho biết giải đấu của những người tham gia vào đội tuyển của Nguyễn Vadim. | wrong_chain | chuỗi `participates_in` thay vì `plays_for → ^plays_for → participates_in` |
| G096-2 | test | Hãy liệt kê cuộc thi của những người góp mặt trong đội thi đấu của Nguyễn Vadim. | no_plan | luật: cụm từ quan hệ trong câu không ghép được thành chuỗi hợp lệ: chuỗi sai kiểu: trước b |
| G096-3 | test | cuoc tranh tai cua nhung nguoi dau quan cho don vi thi dau cua nguyen vadim | wrong_chain | chuỗi `plays_for` thay vì `plays_for → ^plays_for → participates_in` |
| G098-1 | test | Cho biết đơn vị thi đấu của những người đầu quân cho đội tuyển của Lê Nguyên Hoàng. | wrong_chain | chuỗi `plays_for` thay vì `plays_for → ^plays_for → plays_for` |
| G098-3 | test | doi tuyen cua nhung nguoi dai dien cho don vi thi dau cua le nguyen hoang | wrong_chain | chuỗi `plays_for` thay vì `plays_for → ^plays_for → plays_for` |
| G099-1 | test | Cho biết nơi công tác của những người tham gia vào đội thi đấu của Nguyễn Công Nhật. | wrong_chain | chuỗi `plays_for → ^works_for` thay vì `plays_for → ^plays_for → works_for` |
| G099-2 | test | Hãy liệt kê nơi làm việc của những người góp mặt trong đơn vị thi đấu của Nguyễn Công Nhật. | wrong_chain | chuỗi `plays_for → ^works_for` thay vì `plays_for → ^plays_for → works_for` |
| G099-3 | test | don vi cong tac cua nhung nguoi dau quan cho nhom thi dau cua nguyen cong nhat | wrong_chain | chuỗi `plays_for → ^works_for` thay vì `plays_for → ^plays_for → works_for` |
| G100-1 | test | Cho biết đội tuyển của những người làm việc cho đơn vị thi đấu của Cao Pendant Quang Vinh. | wrong_chain | chuỗi `plays_for → ^works_for` thay vì `plays_for → ^works_for → plays_for` |
| G100-2 | test | Hãy liệt kê đội thi đấu của những người phục vụ tại nhóm thi đấu của Cao Pendant Quang Vinh. | wrong_chain | chuỗi `plays_for → ^plays_for` thay vì `plays_for → ^works_for → plays_for` |
| G100-3 | test | don vi thi dau cua nhung nguoi giu chuc vu tai doi tuyen cua cao pendant quang vinh | wrong_chain | chuỗi `works_for → ^plays_for` thay vì `plays_for → ^works_for → plays_for` |
| G102-1 | test | Cho biết trường đào tạo của những người học tại trường học của Nguyễn Quốc Trung (nhạc sĩ rock). | wrong_chain | chuỗi `studied_at → ^studied_at` thay vì `studied_at → ^studied_at → studied_at` |
| G102-3 | test | noi dao tao cua nhung nguoi tham gia hoc truong dao tao cua nguyen quoc trung (nhac si rock) | no_plan | luật: câu hỏi gộp hai quan hệ khác nhau ("tham gia", "hoc"); chuỗi quan hệ chỉ đi một đườn |
| G103-1 | test | Cho biết trường học của những người làm việc cho nơi đào tạo của Quốc Trung. | wrong_chain | chuỗi `works_for → ^studied_at` thay vì `studied_at → ^works_for → studied_at` |
| G103-2 | test | Hãy liệt kê địa điểm học của những người phục vụ tại nơi học tập của Quốc Trung. | wrong_chain | chuỗi `studied_at → ^studied_at` thay vì `studied_at → ^works_for → studied_at` |
| G103-3 | test | truong dao tao cua nhung nguoi giu chuc vu tai truong hoc cua quoc trung | wrong_chain | chuỗi `studied_at → ^works_for` thay vì `studied_at → ^works_for → studied_at` |
| G106-1 | test | Cho biết trung tâm học tập của những người phục vụ tại nơi công tác của Đặng Văn Chung. | wrong_chain | chuỗi `works_for → ^studied_at` thay vì `works_for → ^works_for → studied_at` |
| G106-2 | test | Hãy liệt kê nơi đào tạo của những người giữ chức vụ tại nơi làm việc của Đặng Văn Chung. | wrong_chain | chuỗi `works_for → ^works_for` thay vì `works_for → ^works_for → studied_at` |

## Câu sai, chế độ pick (73)

| Mã | Tập | Câu hỏi | Nhãn | Chi tiết |
|---|---|---|---|---|
| G001-1 | test | Cho biết trường thuộc về Vinschool. | wrong_node, wrong_chain | Chọn nhầm node / không tìm thấy node; chuỗi `part_of` thay vì `^part_of` |
| G006-1 | test | Cho biết những người đầu quân cho Quảng Nam FC. | no_plan | LLM trả kế hoạch không hợp lệ: bước 2 (S14: cầu thủ của đội đó) đi từ Organization, nhưng  |
| G006-2 | test | Hãy liệt kê những người thi đấu cho Quảng Nam FC. | no_plan | LLM trả kế hoạch không hợp lệ: bước 2 (S14: cầu thủ của đội đó) đi từ Organization, nhưng  |
| G006-3 | test | nhung nguoi dai dien cho quang nam fc | wrong_chain | chuỗi `organizes → ^participates_in` thay vì `^plays_for` |
| G007-1 | test | Cho biết những người đảm nhiệm tại Đại học FPT. | wrong_chain | chuỗi `part_of → ^works_for` thay vì `^works_for` |
| G007-2 | test | Hãy liệt kê những người làm việc cho Đại học FPT. | wrong_chain | chuỗi `part_of → ^works_for` thay vì `^works_for` |
| G007-3 | test | nhung nguoi phuc vu tai dai hoc fpt | wrong_chain | chuỗi `^studied_at` thay vì `^works_for` |
| G016-1 | test | Cho biết đội tuyển của Đức Thắng (Nguyễn Đức Thắng HLV). | no_plan | LLM trả kế hoạch không hợp lệ: bước 3 (S13: đội hoặc câu lạc bộ thi đấu) đi từ Person, như |
| G016-2 | test | Hãy liệt kê đội thi đấu của Đức Thắng (Nguyễn Đức Thắng HLV). | wrong_node | Chọn nhầm node / không tìm thấy node |
| G016-3 | test | don vi thi dau cua duc thang (nguyen duc thang hlv) | wrong_node | Chọn nhầm node / không tìm thấy node |
| G019-2 | test | Hãy liệt kê đơn vị thi đấu của Lê Nguyên Hoàng. | wrong_chain | chuỗi `participates_in → ^organizes` thay vì `plays_for` |
| G027-2 | test | Hãy liệt kê cơ sở giáo dục được sở hữu bởi Liên đoàn Bóng đá Việt Nam. | no_plan | LLM trả kế hoạch không hợp lệ: bước 2 (S10: trường thuộc tổ chức đó) đi từ Company/Organiz |
| G027-3 | test | truong thuoc ve lien doan bong da viet nam | no_plan | LLM trả kế hoạch không hợp lệ: chuỗi các bước này cho ra loại School, nhưng bạn nói câu hỏ |
| G029-1 | test | Cho biết những người góp mặt trong Hội Nhà báo Việt Nam. | wrong_chain | chuỗi `organizes → ^participates_in` thay vì `^plays_for` |
| G029-2 | test | Hãy liệt kê những người đầu quân cho Hội Nhà báo Việt Nam. | wrong_chain | chuỗi `^works_for` thay vì `^plays_for` |
| G029-3 | test | nhung nguoi thi dau cho hoi nha bao viet nam | wrong_chain | chuỗi `organizes → ^participates_in` thay vì `^plays_for` |
| G032-2 | test | Hãy liệt kê cuộc tranh tài của những người tranh tài SEA Games 29. | no_plan | LLM trả kế hoạch không hợp lệ: bước 2 (S4: dự án chứa sự kiện đó) đi từ Event, nhưng lúc đ |
| G043-2 | test | Hãy liệt kê nơi học tập của những người tiếp nhận giáo dục tại Nhạc viện Tchaikovsky. | wrong_chain | chuỗi `^studied_at` thay vì `^studied_at → studied_at` |
| G044-1 | test | Cho biết trung tâm học tập của những người học tập tại Đại học Khoa học Tự nhiên. | wrong_chain | chuỗi `^studied_at` thay vì `^studied_at → studied_at` |
| G044-3 | test | noi hoc tap cua nhung nguoi tiep nhan giao duc tai dai hoc khoa hoc tu nhien | no_plan | LLM trả kế hoạch không hợp lệ: bước 2 (S17: người từng học ở trường đó) đi từ School, nhưn |
| G046-3 | test | noi cong tac cua nhung nguoi duoc dao tao tai nhac vien tchaikovsky | wrong_chain | chuỗi `^studied_at` thay vì `^studied_at → works_for` |
| G048-2 | test | Hãy liệt kê nơi đào tạo của những người làm việc cho Nhà hát Ca múa nhạc Việt Nam. | wrong_chain | chuỗi `^works_for → works_for` thay vì `^works_for → studied_at` |
| G048-3 | test | noi hoc tap cua nhung nguoi phuc vu tai nha hat ca mua nhac viet nam | wrong_chain | chuỗi `^works_for → studied_at → ^studied_at` thay vì `^works_for → studied_at` |
| G049-3 | test | noi lam viec cua nhung nguoi giu chuc vu tai vinfast | wrong_chain | chuỗi `^works_for` thay vì `^works_for → works_for` |
| G052-3 | test | nhung nguoi di thi cuoc tranh tai cua do thi ha | no_plan | LLM trả kế hoạch không hợp lệ: bước đầu organizes cần node loại Company, Organization, như |
| G060-1 | test | Cho biết những người làm việc cho trường đào tạo của Nguyễn Thị Bích Hậu (parenting). | wrong_chain | chuỗi `studied_at → part_of → ^works_for` thay vì `studied_at → ^works_for` |
| G060-2 | test | Hãy liệt kê những người phục vụ tại trung tâm học tập của Nguyễn Thị Bích Hậu (parenting). | wrong_chain | chuỗi `studied_at → part_of → ^works_for` thay vì `studied_at → ^works_for` |
| G060-3 | test | nhung nguoi giu chuc vu tai noi dao tao cua nguyen thi bich hau (parenting) | wrong_chain | chuỗi `works_for → ^works_for` thay vì `studied_at → ^works_for` |
| G064-1 | test | Cho biết những người đầu quân cho nơi làm việc của Nguyễn Minh Đức (thủ môn). | wrong_chain | chuỗi `works_for → ^works_for` thay vì `works_for → ^plays_for` |
| G064-2 | test | Hãy liệt kê những người thi đấu cho đơn vị công tác của Nguyễn Minh Đức (thủ môn). | wrong_chain | chuỗi `works_for → ^works_for` thay vì `works_for → ^plays_for` |
| G064-3 | test | nhung nguoi dai dien cho noi cong tac cua nguyen minh duc (thu mon) | wrong_chain | chuỗi `works_for → ^works_for` thay vì `works_for → ^plays_for` |
| G067-1 | test | Cho biết những người học tập tại nơi công tác của Trần Đình Tuấn (TS khoa 1907). | wrong_chain | chuỗi `works_for → ^works_for` thay vì `works_for → ^studied_at` |
| G067-2 | test | Hãy liệt kê những người được đào tạo tại nơi làm việc của Trần Đình Tuấn (TS khoa 1907). | wrong_chain | chuỗi `works_for → ^works_for` thay vì `works_for → ^studied_at` |
| G067-3 | test | nhung nguoi tiep nhan giao duc tai don vi cong tac cua tran dinh tuan (ts khoa 1907) | wrong_chain | chuỗi `works_for → ^works_for` thay vì `works_for → ^studied_at` |
| G071-1 | test | Cho biết công ty chủ của nơi làm việc của Phạm Thanh Thúy. | no_plan | LLM trả kế hoạch không hợp lệ: bước 2 (S7: công ty hoặc tổ chức sở hữu) đi từ Person, nhưn |
| G077-3 | test | don vi cong tac cua nhung nguoi lam viec cho nha hat cai luong viet nam | wrong_chain | chuỗi `^works_for → owns` thay vì `^works_for → works_for` |
| G078-1 | test | Cho biết công ty chính của nơi làm việc của Lê Văn Viện. | no_plan | LLM trả kế hoạch không hợp lệ: bước 2 (S7: công ty hoặc tổ chức sở hữu) đi từ Person, nhưn |
| G078-2 | test | Hãy liệt kê công ty mẹ của đơn vị công tác của Lê Văn Viện. | no_plan | LLM trả kế hoạch không hợp lệ: bước 2 (S7: công ty hoặc tổ chức sở hữu) đi từ Person, nhưn |
| G078-3 | test | to chuc chu quan cua noi cong tac cua le van vien | wrong_chain | chuỗi `owns` thay vì `works_for → subsidiary_of` |
| G079-1 | test | Cho biết những người tham gia cuộc tranh tài của những người tham dự SEA Games 26. | wrong_chain | chuỗi `^participates_in` thay vì `^participates_in → participates_in → ^participates_in` |
| G079-2 | test | Hãy liệt kê những người đi thi giải đấu của những người tranh tài SEA Games 26. | no_plan | LLM trả kế hoạch không hợp lệ: bước 2 (S5: sự kiện tổ chức) đi từ Company/Organization, nh |
| G079-3 | test | nhung nguoi tham du cuoc thi cua nhung nguoi tham gia sea games 26 | wrong_chain | chuỗi `^participates_in` thay vì `^participates_in → participates_in → ^participates_in` |
| G080-1 | test | Cho biết những người tranh tài cuộc thi của những người đi thi Hoa hậu Thế giới Việt Nam 2022. | no_plan | LLM trả kế hoạch không hợp lệ: bước 2 (S4: dự án chứa sự kiện đó) đi từ Event, nhưng lúc đ |
| G080-2 | test | Hãy liệt kê những người tham gia cuộc tranh tài của những người tham dự Hoa hậu Thế giới Việt Nam 2022. | wrong_chain | chuỗi `^participates_in` thay vì `^participates_in → participates_in → ^participates_in` |
| G080-3 | test | nhung nguoi di thi giai dau cua nhung nguoi tranh tai hoa hau the gioi viet nam 2022 | no_plan | LLM trả kế hoạch không hợp lệ: không có node nào tên "những người tranh tài hoa hậu thế gi |
| G082-1 | test | Cho biết những người tham dự cuộc tranh tài của những người theo học Học viện Âm nhạc Quốc gia Việt Nam. | wrong_chain | chuỗi `^studied_at → participates_in` thay vì `^studied_at → participates_in → ^participates_in` |
| G082-2 | test | Hãy liệt kê những người tranh tài giải đấu của những người tham gia học Học viện Âm nhạc Quốc gia Việt Nam. | wrong_chain | chuỗi `^studied_at → participates_in → ^participates_in → plays_for` thay vì `^studied_at → participates_in → ^participates_in` |
| G082-3 | test | nhung nguoi tham gia cuoc thi cua nhung nguoi hoc tap tai hoc vien am nhac quoc gia viet nam | no_plan | LLM trả kế hoạch không hợp lệ: bước 2 (S17: người từng học ở trường đó) đi từ School, nhưn |
| G083-1 | test | Cho biết những người tranh tài cuộc tranh tài của những người học ở Học viện Ngoại giao. | wrong_chain | chuỗi `^studied_at → works_for` thay vì `^studied_at → participates_in → ^participates_in` |
| G086-1 | test | Cho biết những người làm việc cho đơn vị công tác của những người học tại Đại học Yale. | no_plan | LLM trả kế hoạch không hợp lệ: bước 2 (S17: người từng học ở trường đó) đi từ School, nhưn |
| G086-2 | test | Hãy liệt kê những người phục vụ tại nơi công tác của những người theo học Đại học Yale. | no_plan | LLM trả kế hoạch không hợp lệ: bước 2 (S17: người từng học ở trường đó) đi từ School, nhưn |
| G091-3 | test | nhung nguoi phuc vu tai don vi cong tac cua nhung nguoi dam nhiem tai vpbank | wrong_chain | chuỗi `^works_for → owns → ^works_for` thay vì `^works_for → works_for → ^works_for` |
| G093-1 | test | Cho biết cuộc thi của những người tranh tài cuộc tranh tài của Nguyễn Thị Ngọc Hoa. | wrong_chain | chuỗi `participates_in → ^hosts` thay vì `participates_in → ^participates_in → participates_in` |
| G093-2 | test | Hãy liệt kê cuộc tranh tài của những người tham gia giải đấu của Nguyễn Thị Ngọc Hoa. | no_plan | LLM trả kế hoạch không hợp lệ: bước 3 (S5: sự kiện tổ chức) đi từ Company/Organization, nh |
| G093-3 | test | giai dau cua nhung nguoi di thi cuoc thi cua nguyen thi ngoc hoa | wrong_chain | chuỗi `participates_in → ^participates_in` thay vì `participates_in → ^participates_in → participates_in` |
| G095-1 | test | Cho biết cuộc tranh tài của những người góp mặt trong nhóm thi đấu của Nguyễn Đình Bắc. | wrong_chain | chuỗi `plays_for → ^plays_for` thay vì `plays_for → ^plays_for → participates_in` |
| G096-1 | test | Cho biết giải đấu của những người tham gia vào đội tuyển của Nguyễn Vadim. | no_plan | LLM trả kế hoạch không hợp lệ: bước 2 (S11: sự kiện đã tham gia) đi từ Person, nhưng lúc đ |
| G096-2 | test | Hãy liệt kê cuộc thi của những người góp mặt trong đội thi đấu của Nguyễn Vadim. | no_plan | LLM trả kế hoạch không hợp lệ: bước 3 (S12: người tham gia sự kiện đó) đi từ Event, nhưng  |
| G096-3 | test | cuoc tranh tai cua nhung nguoi dau quan cho don vi thi dau cua nguyen vadim | wrong_chain | chuỗi `plays_for → ^plays_for` thay vì `plays_for → ^plays_for → participates_in` |
| G098-1 | test | Cho biết đơn vị thi đấu của những người đầu quân cho đội tuyển của Lê Nguyên Hoàng. | wrong_chain | chuỗi `plays_for → ^works_for → owns` thay vì `plays_for → ^plays_for → plays_for` |
| G098-3 | test | doi tuyen cua nhung nguoi dai dien cho don vi thi dau cua le nguyen hoang | wrong_chain | chuỗi `plays_for → ^plays_for` thay vì `plays_for → ^plays_for → plays_for` |
| G099-1 | test | Cho biết nơi công tác của những người tham gia vào đội thi đấu của Nguyễn Công Nhật. | no_plan | LLM trả kế hoạch không hợp lệ: bước 3 (S21: người làm việc ở đó) đi từ Company/Organizatio |
| G099-2 | test | Hãy liệt kê nơi làm việc của những người góp mặt trong đơn vị thi đấu của Nguyễn Công Nhật. | wrong_chain | chuỗi `plays_for → ^works_for` thay vì `plays_for → ^plays_for → works_for` |
| G099-3 | test | don vi cong tac cua nhung nguoi dau quan cho nhom thi dau cua nguyen cong nhat | no_plan | LLM trả kế hoạch không hợp lệ: bước 3 (S21: người làm việc ở đó) đi từ Company/Organizatio |
| G100-1 | test | Cho biết đội tuyển của những người làm việc cho đơn vị thi đấu của Cao Pendant Quang Vinh. | no_plan | LLM trả kế hoạch không hợp lệ: bước 2 (S7: công ty hoặc tổ chức sở hữu) đi từ Person, nhưn |
| G100-2 | test | Hãy liệt kê đội thi đấu của những người phục vụ tại nhóm thi đấu của Cao Pendant Quang Vinh. | no_plan | LLM trả kế hoạch không hợp lệ: bước 2 (S13: đội hoặc câu lạc bộ thi đấu) đi từ Person, như |
| G100-3 | test | don vi thi dau cua nhung nguoi giu chuc vu tai doi tuyen cua cao pendant quang vinh | wrong_chain | chuỗi `plays_for → ^works_for` thay vì `plays_for → ^works_for → plays_for` |
| G102-2 | test | Hãy liệt kê trung tâm học tập của những người theo học địa điểm học của Nguyễn Quốc Trung (nhạc sĩ rock). | wrong_chain | chuỗi `studied_at → ^studied_at → works_for` thay vì `studied_at → ^studied_at → studied_at` |
| G102-3 | test | noi dao tao cua nhung nguoi tham gia hoc truong dao tao cua nguyen quoc trung (nhac si rock) | wrong_chain | chuỗi `studied_at → part_of → ^works_for` thay vì `studied_at → ^studied_at → studied_at` |
| G103-1 | test | Cho biết trường học của những người làm việc cho nơi đào tạo của Quốc Trung. | wrong_chain | chuỗi `works_for → ^part_of → part_of` thay vì `studied_at → ^works_for → studied_at` |
| G103-2 | test | Hãy liệt kê địa điểm học của những người phục vụ tại nơi học tập của Quốc Trung. | no_plan | LLM trả kế hoạch không hợp lệ: bước 2 (S16: trường đã học) đi từ Person, nhưng lúc đó đang |
| G103-3 | test | truong dao tao cua nhung nguoi giu chuc vu tai truong hoc cua quoc trung | wrong_chain | chuỗi `studied_at → part_of → ^works_for` thay vì `studied_at → ^works_for → studied_at` |
| G106-3 | test | noi hoc tap cua nhung nguoi dam nhiem tai don vi cong tac cua dang van chung | wrong_chain | chuỗi `works_for → ^works_for` thay vì `works_for → ^works_for → studied_at` |

