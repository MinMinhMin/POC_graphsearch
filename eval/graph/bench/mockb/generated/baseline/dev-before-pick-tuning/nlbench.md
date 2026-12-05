# Báo cáo baseline hỏi đáp tiếng Việt

165 câu, 55 nhóm biến thể; tập dev 165 câu, tập test 0 câu. Loại câu: Có đáp án 144, Đáp án rỗng 21.
- dataset: eval/graph/mockb
- split: dev
- commit: 07a5d70
- llm_model: gpt-4o-mini
- Số lần gọi LLM (llm và auto dùng chung bộ nhớ đệm): 484.

Một câu đạt khi không mang nhãn lỗi nào. Đáp án chưa người duyệt khi review là claude-mock (Claude ghi) hoặc llm-generated (đường đi lấy mẫu từ graph, câu do LLM viết).

## Tổng quan

| Chế độ | Đạt | Tỉ lệ | Dev | Test | Nhóm đạt đủ mọi biến thể | p50 ms | p95 ms |
|---|---|---|---|---|---|---|---|
| rules | 63/165 | 38% | 63/165 | - | 3/55 | 11.27 | 53.62 |
| llm | 55/165 | 33% | 55/165 | - | 11/55 | 1848.99 | 3709.23 |
| auto | 76/165 | 46% | 76/165 | - | 12/55 | 9.88 | 21.07 |
| pick | 49/165 | 30% | 49/165 | - | 9/55 | 3095.07 | 4437.97 |

p50, p95: thời gian cả câu hỏi (phân tích + tra node + Cypher). Câu có phản hồi LLM lấy từ bộ nhớ đệm không được tính; "-" là không còn câu nào để đo.

## Theo loại câu

|  | rules | llm | auto | pick |
|---|---|---|---|---|
| Có đáp án | 53/144 | 41/144 | 63/144 | 44/144 |
| Đáp án rỗng | 10/21 | 14/21 | 13/21 | 5/21 |

## Theo kiểu biến thể

|  | rules | llm | auto | pick |
|---|---|---|---|---|
| Có dấu | 19/55 | 21/55 | 23/55 | 19/55 |
| Diễn đạt khác | 21/55 | 20/55 | 26/55 | 17/55 |
| Không dấu | 23/55 | 14/55 | 27/55 | 13/55 |

## Theo số bước (câu có đáp án và đáp án rỗng)

|  | rules | llm | auto | pick |
|---|---|---|---|---|
| 1 bước | 22/48 | 27/48 | 30/48 | 25/48 |
| 2 bước | 26/72 | 26/72 | 31/72 | 20/72 |
| 3 bước | 15/45 | 2/45 | 15/45 | 4/45 |

## Theo chiều cạnh

|  | rules | llm | auto | pick |
|---|---|---|---|---|
| Đi xuôi | 14/33 | 14/33 | 17/33 | 24/33 |
| Xuôi và ngược | 41/117 | 28/117 | 46/117 | 24/117 |
| Đi ngược | 8/15 | 13/15 | 13/15 | 1/15 |

## Loại lỗi

Cột đầu: số câu mang nhãn đó (một câu có thể mang nhiều nhãn). Trong ngoặc: số câu lấy nhãn đó làm nhãn chính.

| Loại lỗi | rules | llm | auto | pick |
|---|---|---|---|---|
| Không phân tích được câu hỏi | 50 (50) | 54 (54) | 23 (23) | 69 (69) |
| Chọn nhầm node / không tìm thấy node | 0 (0) | 0 (0) | 0 (0) | 0 (0) |
| Sai chuỗi quan hệ | 52 (52) | 56 (56) | 66 (66) | 46 (46) |
| Sai câu hỏi thuộc tính | 0 (0) | 0 (0) | 0 (0) | 0 (0) |
| Xử lý sai câu mơ hồ | 0 (0) | 0 (0) | 0 (0) | 1 (1) |
| Ngoài phạm vi mà vẫn trả lời | 0 (0) | 0 (0) | 0 (0) | 0 (0) |
| Thừa kết quả | 0 (0) | 0 (0) | 0 (0) | 0 (0) |
| Thiếu kết quả | 0 (0) | 0 (0) | 0 (0) | 0 (0) |

Câu mơ hồ theo cách sai:

| Cách sai | rules | llm | auto | pick |
|---|---|---|---|---|
| false_ask | 0 | 0 | 0 | 1 |

auto hỏi LLM 50/165 câu: những câu luật không nhận ra (không có thực thể, hoặc không rõ quan hệ hay thuộc tính). Luật nhận ra rồi thì không hỏi LLM, kể cả khi chuỗi luật chọn sai.

- rules: nhóm có biến thể đạt, biến thể không đạt (nhạy dấu hoặc cách diễn đạt): G002, G004, G008, G010, G017, G018, G021, G022, G028, G036, G045, G050, G051, G058, G061, G062, G065, G066, G070, G073, G075, G076, G084, G085, G087, G088, G089, G092, G101, G104, G105, G107, G108
- llm: nhóm có biến thể đạt, biến thể không đạt (nhạy dấu hoặc cách diễn đạt): G022, G028, G036, G042, G050, G059, G061, G062, G065, G066, G070, G072, G076, G090
- auto: nhóm có biến thể đạt, biến thể không đạt (nhạy dấu hoặc cách diễn đạt): G021, G028, G036, G042, G045, G050, G051, G058, G061, G062, G065, G066, G070, G072, G076, G084, G085, G087, G088, G089, G092, G101, G104, G105, G107, G108
- pick: nhóm có biến thể đạt, biến thể không đạt (nhạy dấu hoặc cách diễn đạt): G002, G012, G013, G015, G021, G022, G030, G040, G045, G053, G058, G059, G075, G094, G097, G101

## Câu sai, chế độ rules (102)

| Mã | Tập | Câu hỏi | Nhãn | Chi tiết |
|---|---|---|---|---|
| G002-2 | dev | Hãy liệt kê những người tranh tài SEA Games 33. | no_plan | không nhận ra câu hỏi cần quan hệ nào hay thuộc tính nào của thực thể |
| G004-1 | dev | Cho biết những người đi thi Hoa hậu Hoàn vũ Việt Nam 2022. | no_plan | không nhận ra câu hỏi cần quan hệ nào hay thuộc tính nào của thực thể |
| G004-3 | dev | nhung nguoi tranh tai hoa hau hoan vu viet nam 2022 | no_plan | không nhận ra câu hỏi cần quan hệ nào hay thuộc tính nào của thực thể |
| G008-1 | dev | Cho biết những người phục vụ tại Nhạc viện Thành phố Hồ Chí Minh. | no_plan | không nhận ra câu hỏi cần quan hệ nào hay thuộc tính nào của thực thể |
| G010-3 | dev | nhung nguoi phuc vu tai hoc vien canh sat nhan dan | no_plan | không nhận ra câu hỏi cần quan hệ nào hay thuộc tính nào của thực thể |
| G011-1 | dev | Cho biết công ty quản lý của Trường Tiểu học Vinschool Gardenia (Hà Nội). | no_plan | không nhận ra câu hỏi cần quan hệ nào hay thuộc tính nào của thực thể |
| G011-2 | dev | Hãy liệt kê đơn vị quản lý của Trường Tiểu học Vinschool Gardenia (Hà Nội). | no_plan | không nhận ra câu hỏi cần quan hệ nào hay thuộc tính nào của thực thể |
| G011-3 | dev | cong ty me cua truong tieu hoc vinschool gardenia (ha noi) | no_plan | cụm từ quan hệ trong câu không ghép được thành chuỗi hợp lệ: bước đầu subsidiary_of cần no |
| G012-1 | dev | Cho biết giải đấu của Tiểu Vy. | no_plan | không nhận ra câu hỏi cần quan hệ nào hay thuộc tính nào của thực thể |
| G012-2 | dev | Hãy liệt kê cuộc thi của Tiểu Vy. | no_plan | không nhận ra câu hỏi cần quan hệ nào hay thuộc tính nào của thực thể |
| G012-3 | dev | cuoc tranh tai cua tieu vy | no_plan | không nhận ra câu hỏi cần quan hệ nào hay thuộc tính nào của thực thể |
| G013-1 | dev | Cho biết cuộc tranh tài của Bạch Ngọc Phương Judo. | no_plan | không nhận ra câu hỏi cần quan hệ nào hay thuộc tính nào của thực thể |
| G013-2 | dev | Hãy liệt kê giải đấu của Bạch Ngọc Phương Judo. | no_plan | không nhận ra câu hỏi cần quan hệ nào hay thuộc tính nào của thực thể |
| G013-3 | dev | cuoc thi cua bach ngoc phuong judo | no_plan | không nhận ra câu hỏi cần quan hệ nào hay thuộc tính nào của thực thể |
| G015-1 | dev | Cho biết cuộc thi của Hà Nhi (ballad). | no_plan | không nhận ra câu hỏi cần quan hệ nào hay thuộc tính nào của thực thể |
| G015-2 | dev | Hãy liệt kê cuộc tranh tài của Hà Nhi (ballad). | no_plan | không nhận ra câu hỏi cần quan hệ nào hay thuộc tính nào của thực thể |
| G015-3 | dev | giai dau cua ha nhi (ballad) | no_plan | không nhận ra câu hỏi cần quan hệ nào hay thuộc tính nào của thực thể |
| G017-1 | dev | Cho biết đội tuyển của Đỗ Hoàng Hên. | no_plan | không nhận ra câu hỏi cần quan hệ nào hay thuộc tính nào của thực thể |
| G018-3 | dev | doi tuyen cua nguyen hai yen (dancesport) | no_plan | không nhận ra câu hỏi cần quan hệ nào hay thuộc tính nào của thực thể |
| G021-2 | dev | Hãy liệt kê nơi đào tạo của NSND Đồng Quang Vinh. | no_plan | không nhận ra câu hỏi cần quan hệ nào hay thuộc tính nào của thực thể |
| G022-2 | dev | Hãy liệt kê trường đào tạo của Đào Lê Phương Hoa. | no_plan | không nhận ra câu hỏi cần quan hệ nào hay thuộc tính nào của thực thể |
| G028-2 | dev | Hãy liệt kê những người đại diện cho Bệnh viện Chợ Rẫy. | no_plan | không nhận ra câu hỏi cần quan hệ nào hay thuộc tính nào của thực thể |
| G028-3 | dev | nhung nguoi tham gia vao benh vien cho ray | no_plan | cụm từ quan hệ trong câu không ghép được thành chuỗi hợp lệ: bước đầu participates_in cần  |
| G030-1 | dev | Cho biết cuộc tranh tài của Lương Duy Cương. | wrong_chain | chuỗi `` thay vì `participates_in` |
| G030-2 | dev | Hãy liệt kê giải đấu của Lương Duy Cương. | wrong_chain | chuỗi `` thay vì `participates_in` |
| G030-3 | dev | cuoc thi cua luong duy cuong | wrong_chain | chuỗi `` thay vì `participates_in` |
| G033-1 | dev | Cho biết giải đấu của những người đi thi SEA Games 32. | no_plan | không nhận ra câu hỏi cần quan hệ nào hay thuộc tính nào của thực thể |
| G033-2 | dev | Hãy liệt kê cuộc thi của những người tham dự SEA Games 32. | wrong_chain | chuỗi `^participates_in` thay vì `^participates_in → participates_in` |
| G033-3 | dev | cuoc tranh tai cua nhung nguoi tranh tai sea games 32 | no_plan | không nhận ra câu hỏi cần quan hệ nào hay thuộc tính nào của thực thể |
| G034-1 | dev | Cho biết cuộc thi của những người đi thi SEA Games 28. | no_plan | không nhận ra câu hỏi cần quan hệ nào hay thuộc tính nào của thực thể |
| G034-2 | dev | Hãy liệt kê cuộc tranh tài của những người tham dự SEA Games 28. | wrong_chain | chuỗi `^participates_in` thay vì `^participates_in → participates_in` |
| G034-3 | dev | giai dau cua nhung nguoi tranh tai sea games 28 | no_plan | không nhận ra câu hỏi cần quan hệ nào hay thuộc tính nào của thực thể |
| G036-1 | dev | Cho biết đội tuyển của những người tham dự SEA Games 1997. | wrong_chain | chuỗi `^participates_in` thay vì `^participates_in → plays_for` |
| G036-2 | dev | Hãy liệt kê đội thi đấu của những người tranh tài SEA Games 1997. | no_plan | cụm từ quan hệ trong câu không ghép được thành chuỗi hợp lệ: bước đầu plays_for cần node l |
| G040-1 | dev | Cho biết nhóm thi đấu của những người đầu quân cho Hải Phòng FC. | wrong_chain | chuỗi `^plays_for` thay vì `^plays_for → plays_for` |
| G040-2 | dev | Hãy liệt kê đội tuyển của những người thi đấu cho Hải Phòng FC. | wrong_chain | chuỗi `^plays_for` thay vì `^plays_for → plays_for` |
| G040-3 | dev | doi thi dau cua nhung nguoi dai dien cho hai phong fc | wrong_chain | chuỗi `^plays_for` thay vì `^plays_for → plays_for` |
| G041-1 | dev | Cho biết đội tuyển của những người đại diện cho Thể Công – Viettel. | no_plan | không nhận ra câu hỏi cần quan hệ nào hay thuộc tính nào của thực thể |
| G041-2 | dev | Hãy liệt kê đội thi đấu của những người tham gia vào Thể Công – Viettel. | no_plan | cụm từ quan hệ trong câu không ghép được thành chuỗi hợp lệ: chuỗi sai kiểu: trước bước 2  |
| G041-3 | dev | don vi thi dau cua nhung nguoi gop mat trong the cong – viettel | no_plan | cụm từ quan hệ trong câu không ghép được thành chuỗi hợp lệ: chuỗi sai kiểu: trước bước 2  |
| G042-1 | dev | Cho biết giải đấu của những người học tập tại Học viện Âm nhạc Quốc gia Việt Nam. | wrong_chain | chuỗi `^studied_at` thay vì `^studied_at → participates_in` |
| G042-2 | dev | Hãy liệt kê cuộc thi của những người được đào tạo tại Học viện Âm nhạc Quốc gia Việt Nam. | wrong_chain | chuỗi `^studied_at` thay vì `^studied_at → participates_in` |
| G042-3 | dev | cuoc tranh tai cua nhung nguoi tiep nhan giao duc tai hoc vien am nhac quoc gia viet nam | no_plan | không nhận ra câu hỏi cần quan hệ nào hay thuộc tính nào của thực thể |
| G045-1 | dev | Cho biết địa điểm học của những người tham gia học Đại học Khoa học Xã hội và Nhân văn. | no_plan | câu hỏi gộp hai quan hệ khác nhau ("tham gia", "học"); chuỗi quan hệ chỉ đi một đường, hãy |
| G045-2 | dev | Hãy liệt kê trường đào tạo của những người học tập tại Đại học Khoa học Xã hội và Nhân văn. | wrong_chain | chuỗi `^studied_at` thay vì `^studied_at → studied_at` |
| G050-3 | dev | noi cong tac cua nhung nguoi phuc vu tai dai hoc khoa hoc tu nhien | wrong_chain | chuỗi `^works_for` thay vì `^works_for → works_for` |
| G051-3 | dev | noi lam viec cua nhung nguoi phuc vu tai dai hoc yale | wrong_chain | chuỗi `^works_for` thay vì `^works_for → works_for` |
| G053-1 | dev | Cho biết những người tham dự cuộc tranh tài của Hồ Trọng Tuấn. | wrong_chain | chuỗi `participates_in` thay vì `participates_in → ^participates_in` |
| G053-2 | dev | Hãy liệt kê những người tranh tài giải đấu của Hồ Trọng Tuấn. | no_plan | không nhận ra câu hỏi cần quan hệ nào hay thuộc tính nào của thực thể |
| G053-3 | dev | nhung nguoi tham gia cuoc thi cua ho trong tuan | wrong_chain | chuỗi `participates_in` thay vì `participates_in → ^participates_in` |
| G054-1 | dev | Cho biết những người tham dự cuộc thi của Nguyễn Đình Thành (bắn súng). | wrong_chain | chuỗi `participates_in` thay vì `participates_in → ^participates_in` |
| G054-2 | dev | Hãy liệt kê những người tranh tài cuộc tranh tài của Nguyễn Đình Thành (bắn súng). | no_plan | không nhận ra câu hỏi cần quan hệ nào hay thuộc tính nào của thực thể |
| G054-3 | dev | nhung nguoi tham gia giai dau cua nguyen dinh thanh (ban sung) | wrong_chain | chuỗi `participates_in` thay vì `participates_in → ^participates_in` |
| G058-2 | dev | Hãy liệt kê những người phục vụ tại nhóm thi đấu của Bùi Tiến Dũng. | wrong_chain | chuỗi `plays_for` thay vì `plays_for → ^works_for` |
| G058-3 | dev | nhung nguoi giu chuc vu tai doi tuyen cua bui tien dung | wrong_chain | chuỗi `works_for` thay vì `plays_for → ^works_for` |
| G059-1 | dev | Cho biết những người theo học trường đào tạo của Trần Thanh Phương. | wrong_chain | chuỗi `studied_at` thay vì `studied_at → ^studied_at` |
| G059-2 | dev | Hãy liệt kê những người tham gia học trung tâm học tập của Trần Thanh Phương. | no_plan | câu hỏi gộp hai quan hệ khác nhau ("tham gia", "học"); chuỗi quan hệ chỉ đi một đường, hãy |
| G059-3 | dev | nhung nguoi hoc tap tai noi dao tao cua tran thanh phuong | wrong_chain | chuỗi `studied_at` thay vì `studied_at → ^studied_at` |
| G061-3 | dev | nhung nguoi lam viec cho truong dao tao cua du thien | wrong_chain | chuỗi `works_for` thay vì `studied_at → ^works_for` |
| G062-1 | dev | Cho biết những người giữ chức vụ tại nơi đào tạo của Lê Thanh Tú (cờ vua). | wrong_chain | chuỗi `works_for` thay vì `studied_at → ^works_for` |
| G063-1 | dev | Cho biết những người phục vụ tại công ty mẹ của V-Green. | wrong_chain | chuỗi `subsidiary_of` thay vì `subsidiary_of → ^works_for` |
| G063-2 | dev | Hãy liệt kê những người giữ chức vụ tại tổ chức chủ quản của V-Green. | wrong_chain | chuỗi `^works_for` thay vì `subsidiary_of → ^works_for` |
| G063-3 | dev | nhung nguoi dam nhiem tai don vi so huu cua v-green | wrong_chain | chuỗi `^owns → works_for` thay vì `subsidiary_of → ^works_for` |
| G065-3 | dev | nhung nguoi tham gia hoc don vi cong tac cua nsnd quoc hung | no_plan | câu hỏi gộp hai quan hệ khác nhau ("tham gia", "hoc"); chuỗi quan hệ chỉ đi một đường, hãy |
| G066-1 | dev | Cho biết những người tham gia học nơi công tác của NSND Thái Thị Liên (nghệ sĩ piano). | no_plan | câu hỏi gộp hai quan hệ khác nhau ("tham gia", "học"); chuỗi quan hệ chỉ đi một đường, hãy |
| G070-2 | dev | Hãy liệt kê những người phục vụ tại đơn vị công tác của Đỗ Kỳ. | wrong_chain | chuỗi `works_for` thay vì `works_for → ^works_for` |
| G072-1 | dev | Cho biết nhóm thi đấu của những người đi thi Hoa hậu Hoàn vũ Việt Nam 2019. | no_plan | cụm từ quan hệ trong câu không ghép được thành chuỗi hợp lệ: bước đầu plays_for cần node l |
| G072-2 | dev | Hãy liệt kê đội tuyển của những người tham dự Hoa hậu Hoàn vũ Việt Nam 2019. | wrong_chain | chuỗi `^participates_in` thay vì `^participates_in → plays_for` |
| G072-3 | dev | doi thi dau cua nhung nguoi tranh tai hoa hau hoan vu viet nam 2019 | no_plan | cụm từ quan hệ trong câu không ghép được thành chuỗi hợp lệ: bước đầu plays_for cần node l |
| G073-2 | dev | Hãy liệt kê nơi làm việc của những người tranh tài SEA Games 19. | no_plan | cụm từ quan hệ trong câu không ghép được thành chuỗi hợp lệ: bước đầu works_for cần node l |
| G075-2 | dev | Hãy liệt kê đơn vị công tác của những người tranh tài Hoa hậu Hoàn vũ Việt Nam 2022. | no_plan | cụm từ quan hệ trong câu không ghép được thành chuỗi hợp lệ: bước đầu works_for cần node l |
| G076-1 | dev | Cho biết nơi đào tạo của những người giữ chức vụ tại Đại học Khoa học Xã hội và Nhân văn. | wrong_chain | chuỗi `^works_for` thay vì `^works_for → studied_at` |
| G081-1 | dev | Cho biết những người tham gia học trung tâm học tập của những người tranh tài Sao Mai 2015. | no_plan | câu hỏi gộp hai quan hệ khác nhau ("tham gia", "học"); chuỗi quan hệ chỉ đi một đường, hãy |
| G081-2 | dev | Hãy liệt kê những người học tập tại nơi đào tạo của những người tham gia Sao Mai 2015. | wrong_chain | chuỗi `^participates_in → studied_at` thay vì `^participates_in → studied_at → ^studied_at` |
| G081-3 | dev | nhung nguoi duoc dao tao tai noi hoc tap cua nhung nguoi di thi sao mai 2015 | no_plan | cụm từ quan hệ trong câu không ghép được thành chuỗi hợp lệ: chuỗi sai kiểu: trước bước 2  |
| G084-1 | dev | Cho biết những người được đào tạo tại trung tâm học tập của những người tham gia học Học viện Âm nhạc Quốc gia Việt Nam. | no_plan | câu hỏi gộp hai quan hệ khác nhau ("tham gia", "học"); chuỗi quan hệ chỉ đi một đường, hãy |
| G084-2 | dev | Hãy liệt kê những người tiếp nhận giáo dục tại nơi đào tạo của những người học tập tại Học viện Âm nhạc Quốc gia Việt Nam. | wrong_chain | chuỗi `^studied_at` thay vì `^studied_at → studied_at → ^studied_at` |
| G085-1 | dev | Cho biết những người giữ chức vụ tại đơn vị công tác của những người tiếp nhận giáo dục tại Đại học Kinh tế Quốc dân. | wrong_chain | chuỗi `^works_for → works_for` thay vì `^studied_at → works_for → ^works_for` |
| G087-2 | dev | Hãy liệt kê nơi làm việc của những người phục vụ tại công ty là thành viên Vingroup. | wrong_chain | chuỗi `^works_for` thay vì `^subsidiary_of → ^works_for → works_for` |
| G087-3 | dev | don vi cong tac cua nhung nguoi giu chuc vu tai doanh nghiep duoc so huu boi vingroup | wrong_chain | chuỗi `^owns → works_for → ^works_for` thay vì `^subsidiary_of → ^works_for → works_for` |
| G088-1 | dev | Cho biết những người được đào tạo tại trung tâm học tập của những người phục vụ tại Nhà hát Ca múa nhạc Việt Nam. | no_plan | cụm từ quan hệ trong câu không ghép được thành chuỗi hợp lệ: chuỗi sai kiểu: trước bước 2  |
| G088-2 | dev | Hãy liệt kê những người tiếp nhận giáo dục tại nơi đào tạo của những người giữ chức vụ tại Nhà hát Ca múa nhạc Việt Nam. | wrong_chain | chuỗi `^works_for` thay vì `^works_for → studied_at → ^studied_at` |
| G089-1 | dev | Cho biết những người tiếp nhận giáo dục tại nơi đào tạo của những người làm việc cho Bệnh viện Bạch Mai. | wrong_chain | chuỗi `^works_for` thay vì `^works_for → studied_at → ^studied_at` |
| G089-2 | dev | Hãy liệt kê những người học ở nơi học tập của những người phục vụ tại Bệnh viện Bạch Mai. | no_plan | cụm từ quan hệ trong câu không ghép được thành chuỗi hợp lệ: chuỗi sai kiểu: trước bước 2  |
| G090-1 | dev | Cho biết những người phục vụ tại địa điểm học của những người đảm nhiệm tại Nhà hát Ca múa nhạc Việt Nam. | wrong_chain | chuỗi `^works_for → studied_at` thay vì `^works_for → studied_at → ^works_for` |
| G090-2 | dev | Hãy liệt kê những người giữ chức vụ tại trường đào tạo của những người làm việc cho Nhà hát Ca múa nhạc Việt Nam. | wrong_chain | chuỗi `^works_for → works_for` thay vì `^works_for → studied_at → ^works_for` |
| G090-3 | dev | nhung nguoi dam nhiem tai trung tam hoc tap cua nhung nguoi phuc vu tai nha hat ca mua nhac viet nam | no_plan | cụm từ quan hệ trong câu không ghép được thành chuỗi hợp lệ: chuỗi sai kiểu: trước bước 2  |
| G092-1 | dev | Cho biết những người đảm nhiệm tại nơi làm việc của những người phục vụ tại Tập đoàn Điện lực Việt Nam. | wrong_chain | chuỗi `^works_for → works_for` thay vì `^works_for → works_for → ^works_for` |
| G092-3 | dev | nhung nguoi phuc vu tai noi cong tac cua nhung nguoi dam nhiem tai tap doan dien luc viet nam | wrong_chain | chuỗi `^works_for → works_for` thay vì `^works_for → works_for → ^works_for` |
| G094-1 | dev | Cho biết đội thi đấu của những người tranh tài cuộc thi của Zeref (Liên Quân - Saigon Phantom). | wrong_chain | chuỗi `plays_for` thay vì `participates_in → ^participates_in → plays_for` |
| G094-2 | dev | Hãy liệt kê đơn vị thi đấu của những người tham gia cuộc tranh tài của Zeref (Liên Quân - Saigon Phantom). | no_plan | cụm từ quan hệ trong câu không ghép được thành chuỗi hợp lệ: chuỗi sai kiểu: trước bước 2  |
| G094-3 | dev | nhom thi dau cua nhung nguoi di thi giai dau cua zeref (lien quan - saigon phantom) | wrong_chain | chuỗi `plays_for` thay vì `participates_in → ^participates_in → plays_for` |
| G097-1 | dev | Cho biết nhóm thi đấu của những người đầu quân cho đội thi đấu của Khuất Văn Khang. | wrong_chain | chuỗi `plays_for → ^plays_for` thay vì `plays_for → ^plays_for → plays_for` |
| G097-2 | dev | Hãy liệt kê đội tuyển của những người thi đấu cho đơn vị thi đấu của Khuất Văn Khang. | wrong_chain | chuỗi `plays_for → ^plays_for` thay vì `plays_for → ^plays_for → plays_for` |
| G097-3 | dev | doi thi dau cua nhung nguoi dai dien cho nhom thi dau cua khuat van khang | wrong_chain | chuỗi `plays_for → ^plays_for` thay vì `plays_for → ^plays_for → plays_for` |
| G101-1 | dev | Cho biết đơn vị thi đấu của những người giữ chức vụ tại đội tuyển của Khuất Văn Khang. | wrong_chain | chuỗi `works_for → ^plays_for` thay vì `plays_for → ^works_for → plays_for` |
| G101-3 | dev | doi tuyen cua nhung nguoi lam viec cho don vi thi dau cua khuat van khang | wrong_chain | chuỗi `plays_for → ^works_for` thay vì `plays_for → ^works_for → plays_for` |
| G104-1 | dev | Cho biết trường đào tạo của những người học tập tại đơn vị công tác của NSND Trung Kiên (thanh nhạc/opera). | wrong_chain | chuỗi `works_for → ^studied_at` thay vì `works_for → ^studied_at → studied_at` |
| G104-3 | dev | noi dao tao cua nhung nguoi tiep nhan giao duc tai noi lam viec cua nsnd trung kien (thanh nhac/opera) | wrong_chain | chuỗi `works_for` thay vì `works_for → ^studied_at → studied_at` |
| G105-1 | dev | Cho biết nơi làm việc của những người tham gia học đơn vị công tác của Bùi Hiền (nhà ngôn ngữ). | no_plan | câu hỏi gộp hai quan hệ khác nhau ("tham gia", "học"); chuỗi quan hệ chỉ đi một đường, hãy |
| G107-1 | dev | Cho biết nơi công tác của những người phục vụ tại nơi làm việc của Trương Đình Anh. | wrong_chain | chuỗi `works_for → ^works_for` thay vì `works_for → ^works_for → works_for` |
| G108-2 | dev | Hãy liệt kê nơi công tác của những người phục vụ tại nơi làm việc của Nguyễn Quốc Khánh - CEO Garena Việt Nam. | wrong_chain | chuỗi `works_for → ^works_for` thay vì `works_for → ^works_for → works_for` |

## Câu sai, chế độ llm (110)

| Mã | Tập | Câu hỏi | Nhãn | Chi tiết |
|---|---|---|---|---|
| G011-1 | dev | Cho biết công ty quản lý của Trường Tiểu học Vinschool Gardenia (Hà Nội). | no_plan | LLM trả kế hoạch không hợp lệ: chuỗi sai kiểu: trước bước 2 (^owns) không còn loại node nà |
| G011-2 | dev | Hãy liệt kê đơn vị quản lý của Trường Tiểu học Vinschool Gardenia (Hà Nội). | no_plan | LLM trả kế hoạch không hợp lệ: chuỗi sai kiểu: trước bước 2 (^owns) không còn loại node nà |
| G011-3 | dev | cong ty me cua truong tieu hoc vinschool gardenia (ha noi) | no_plan | LLM trả kế hoạch không hợp lệ: chuỗi sai kiểu: trước bước 2 (^owns) không còn loại node nà |
| G012-1 | dev | Cho biết giải đấu của Tiểu Vy. | no_plan | LLM trả kế hoạch không hợp lệ: chuỗi sai kiểu: trước bước 2 (organizes) không còn loại nod |
| G012-2 | dev | Hãy liệt kê cuộc thi của Tiểu Vy. | no_plan | LLM trả kế hoạch không hợp lệ: bước đầu ^participates_in cần node loại Event, nhưng thực t |
| G012-3 | dev | cuoc tranh tai cua tieu vy | no_plan | không liên quan tới graph |
| G013-1 | dev | Cho biết cuộc tranh tài của Bạch Ngọc Phương Judo. | no_plan | LLM trả kế hoạch không hợp lệ: chuỗi sai kiểu: trước bước 2 (^participates_in) không còn l |
| G013-2 | dev | Hãy liệt kê giải đấu của Bạch Ngọc Phương Judo. | no_plan | LLM trả kế hoạch không hợp lệ: chuỗi sai kiểu: trước bước 2 (^participates_in) không còn l |
| G013-3 | dev | cuoc thi cua bach ngoc phuong judo | no_plan | không liên quan tới graph |
| G015-1 | dev | Cho biết cuộc thi của Hà Nhi (ballad). | no_plan | LLM trả kế hoạch không hợp lệ: chuỗi sai kiểu: trước bước 2 (hosts) không còn loại node nà |
| G015-2 | dev | Hãy liệt kê cuộc tranh tài của Hà Nhi (ballad). | wrong_chain | chuỗi `participates_in → ^hosts` thay vì `participates_in` |
| G015-3 | dev | giai dau cua ha nhi (ballad) | no_plan | không liên quan tới graph |
| G021-1 | dev | Cho biết trung tâm học tập của NSND Đồng Quang Vinh. | wrong_chain | chuỗi `` thay vì `studied_at` |
| G021-2 | dev | Hãy liệt kê nơi đào tạo của NSND Đồng Quang Vinh. | wrong_chain | chuỗi `` thay vì `studied_at` |
| G021-3 | dev | noi hoc tap cua nsnd dong quang vinh | wrong_chain | chuỗi `` thay vì `studied_at` |
| G022-1 | dev | Cho biết địa điểm học của Đào Lê Phương Hoa. | wrong_chain | chuỗi `` thay vì `studied_at` |
| G028-2 | dev | Hãy liệt kê những người đại diện cho Bệnh viện Chợ Rẫy. | wrong_chain | chuỗi `^works_for` thay vì `^plays_for` |
| G028-3 | dev | nhung nguoi tham gia vao benh vien cho ray | no_plan | LLM trả kế hoạch không hợp lệ: chuỗi sai kiểu: trước bước 2 (hosts) không còn loại node nà |
| G030-1 | dev | Cho biết cuộc tranh tài của Lương Duy Cương. | no_plan | LLM trả kế hoạch không hợp lệ: chuỗi sai kiểu: trước bước 2 (^participates_in) không còn l |
| G030-2 | dev | Hãy liệt kê giải đấu của Lương Duy Cương. | wrong_chain | chuỗi `participates_in → ^hosts` thay vì `participates_in` |
| G030-3 | dev | cuoc thi cua luong duy cuong | no_plan | không liên quan tới graph |
| G033-1 | dev | Cho biết giải đấu của những người đi thi SEA Games 32. | no_plan | LLM trả kế hoạch không hợp lệ: chuỗi sai kiểu: trước bước 2 (hosts) không còn loại node nà |
| G033-2 | dev | Hãy liệt kê cuộc thi của những người tham dự SEA Games 32. | no_plan | LLM trả kế hoạch không hợp lệ: chuỗi sai kiểu: trước bước 2 (hosts) không còn loại node nà |
| G033-3 | dev | cuoc tranh tai cua nhung nguoi tranh tai sea games 32 | wrong_chain | chuỗi `^participates_in` thay vì `^participates_in → participates_in` |
| G034-1 | dev | Cho biết cuộc thi của những người đi thi SEA Games 28. | no_plan | LLM trả kế hoạch không hợp lệ: chuỗi sai kiểu: trước bước 2 (organizes) không còn loại nod |
| G034-2 | dev | Hãy liệt kê cuộc tranh tài của những người tham dự SEA Games 28. | wrong_chain | chuỗi `^participates_in` thay vì `^participates_in → participates_in` |
| G034-3 | dev | giai dau cua nhung nguoi tranh tai sea games 28 | wrong_chain | chuỗi `^participates_in` thay vì `^participates_in → participates_in` |
| G036-3 | dev | don vi thi dau cua nhung nguoi tham gia sea games 1997 | no_plan | LLM trả kế hoạch không hợp lệ: chuỗi sai kiểu: trước bước 2 (^works_for) không còn loại no |
| G040-1 | dev | Cho biết nhóm thi đấu của những người đầu quân cho Hải Phòng FC. | wrong_chain | chuỗi `^plays_for` thay vì `^plays_for → plays_for` |
| G040-2 | dev | Hãy liệt kê đội tuyển của những người thi đấu cho Hải Phòng FC. | wrong_chain | chuỗi `^plays_for → works_for` thay vì `^plays_for → plays_for` |
| G040-3 | dev | doi thi dau cua nhung nguoi dai dien cho hai phong fc | wrong_chain | chuỗi `^plays_for` thay vì `^plays_for → plays_for` |
| G041-1 | dev | Cho biết đội tuyển của những người đại diện cho Thể Công – Viettel. | wrong_chain | chuỗi `^plays_for` thay vì `^plays_for → plays_for` |
| G041-2 | dev | Hãy liệt kê đội thi đấu của những người tham gia vào Thể Công – Viettel. | no_plan | LLM trả kế hoạch không hợp lệ: chuỗi sai kiểu: trước bước 2 (^participates_in) không còn l |
| G041-3 | dev | don vi thi dau cua nhung nguoi gop mat trong the cong – viettel | no_plan | LLM trả kế hoạch không hợp lệ: chuỗi sai kiểu: trước bước 2 (^participates_in) không còn l |
| G042-1 | dev | Cho biết giải đấu của những người học tập tại Học viện Âm nhạc Quốc gia Việt Nam. | no_plan | LLM trả kế hoạch không hợp lệ: chuỗi sai kiểu: trước bước 3 (^participates_in) không còn l |
| G042-2 | dev | Hãy liệt kê cuộc thi của những người được đào tạo tại Học viện Âm nhạc Quốc gia Việt Nam. | no_plan | LLM trả kế hoạch không hợp lệ: chuỗi sai kiểu: trước bước 3 (^participates_in) không còn l |
| G045-1 | dev | Cho biết địa điểm học của những người tham gia học Đại học Khoa học Xã hội và Nhân văn. | no_plan | LLM trả kế hoạch không hợp lệ: chuỗi sai kiểu: trước bước 2 (^works_for) không còn loại no |
| G045-2 | dev | Hãy liệt kê trường đào tạo của những người học tập tại Đại học Khoa học Xã hội và Nhân văn. | wrong_chain | chuỗi `^studied_at` thay vì `^studied_at → studied_at` |
| G045-3 | dev | trung tam hoc tap cua nhung nguoi duoc dao tao tai dai hoc khoa hoc xa hoi va nhan van | wrong_chain | chuỗi `^studied_at → works_for` thay vì `^studied_at → studied_at` |
| G050-1 | dev | Cho biết nơi làm việc của những người đảm nhiệm tại Đại học Khoa học Tự nhiên. | wrong_chain | chuỗi `^studied_at → works_for` thay vì `^works_for → works_for` |
| G050-3 | dev | noi cong tac cua nhung nguoi phuc vu tai dai hoc khoa hoc tu nhien | wrong_chain | chuỗi `^works_for` thay vì `^works_for → works_for` |
| G051-1 | dev | Cho biết đơn vị công tác của những người đảm nhiệm tại Đại học Yale. | wrong_chain | chuỗi `^studied_at → works_for` thay vì `^works_for → works_for` |
| G051-2 | dev | Hãy liệt kê nơi công tác của những người làm việc cho Đại học Yale. | wrong_chain | chuỗi `^works_for` thay vì `^works_for → works_for` |
| G051-3 | dev | noi lam viec cua nhung nguoi phuc vu tai dai hoc yale | no_plan | LLM trả kế hoạch không hợp lệ: bước đầu ^part_of cần node loại Company, Organization, nhưn |
| G053-1 | dev | Cho biết những người tham dự cuộc tranh tài của Hồ Trọng Tuấn. | no_plan | LLM trả kế hoạch không hợp lệ: chuỗi sai kiểu: trước bước 2 (^participates_in) không còn l |
| G053-2 | dev | Hãy liệt kê những người tranh tài giải đấu của Hồ Trọng Tuấn. | no_plan | LLM trả kế hoạch không hợp lệ: bước đầu ^participates_in cần node loại Event, nhưng thực t |
| G053-3 | dev | nhung nguoi tham gia cuoc thi cua ho trong tuan | no_plan | không liên quan tới graph |
| G054-1 | dev | Cho biết những người tham dự cuộc thi của Nguyễn Đình Thành (bắn súng). | wrong_chain | chuỗi `participates_in → ^hosts` thay vì `participates_in → ^participates_in` |
| G054-2 | dev | Hãy liệt kê những người tranh tài cuộc tranh tài của Nguyễn Đình Thành (bắn súng). | wrong_chain | chuỗi `participates_in → ^organizes` thay vì `participates_in → ^participates_in` |
| G054-3 | dev | nhung nguoi tham gia giai dau cua nguyen dinh thanh (ban sung) | no_plan | LLM trả kế hoạch không hợp lệ: chuỗi sai kiểu: trước bước 2 (participates_in) không còn lo |
| G058-1 | dev | Cho biết những người làm việc cho đơn vị thi đấu của Bùi Tiến Dũng. | no_plan | LLM trả kế hoạch không hợp lệ: chuỗi sai kiểu: trước bước 2 (works_for) không còn loại nod |
| G058-2 | dev | Hãy liệt kê những người phục vụ tại nhóm thi đấu của Bùi Tiến Dũng. | no_plan | LLM trả kế hoạch không hợp lệ: bước đầu ^works_for cần node loại Company, Organization, Sc |
| G058-3 | dev | nhung nguoi giu chuc vu tai doi tuyen cua bui tien dung | no_plan | LLM trả kế hoạch không hợp lệ: chuỗi sai kiểu: trước bước 2 (^plays_for) không còn loại no |
| G059-2 | dev | Hãy liệt kê những người tham gia học trung tâm học tập của Trần Thanh Phương. | no_plan | LLM trả kế hoạch không hợp lệ: chuỗi sai kiểu: trước bước 2 (participates_in) không còn lo |
| G059-3 | dev | nhung nguoi hoc tap tai noi dao tao cua tran thanh phuong | wrong_chain | chuỗi `studied_at → ^works_for` thay vì `studied_at → ^studied_at` |
| G061-3 | dev | nhung nguoi lam viec cho truong dao tao cua du thien | no_plan | LLM trả kế hoạch không hợp lệ: intent relation cần chain không rỗng; không có quan hệ phù  |
| G062-3 | dev | nhung nguoi lam viec cho truong hoc cua le thanh tu (co vua) | no_plan | LLM trả kế hoạch không hợp lệ: intent relation cần chain không rỗng; không có quan hệ phù  |
| G063-1 | dev | Cho biết những người phục vụ tại công ty mẹ của V-Green. | wrong_chain | chuỗi `^subsidiary_of → ^works_for` thay vì `subsidiary_of → ^works_for` |
| G063-2 | dev | Hãy liệt kê những người giữ chức vụ tại tổ chức chủ quản của V-Green. | wrong_chain | chuỗi `^subsidiary_of → ^works_for` thay vì `subsidiary_of → ^works_for` |
| G063-3 | dev | nhung nguoi dam nhiem tai don vi so huu cua v-green | wrong_chain | chuỗi `^owns → works_for` thay vì `subsidiary_of → ^works_for` |
| G065-3 | dev | nhung nguoi tham gia hoc don vi cong tac cua nsnd quoc hung | no_plan | LLM trả kế hoạch không hợp lệ: chuỗi sai kiểu: trước bước 2 (part_of) không còn loại node  |
| G066-1 | dev | Cho biết những người tham gia học nơi công tác của NSND Thái Thị Liên (nghệ sĩ piano). | no_plan | LLM trả kế hoạch không hợp lệ: chuỗi sai kiểu: trước bước 3 (^works_for) không còn loại no |
| G066-3 | dev | nhung nguoi duoc dao tao tai don vi cong tac cua nsnd thai thi lien (nghe si piano) | no_plan | LLM trả kế hoạch không hợp lệ: bước đầu ^owns cần node loại Company, Organization, nhưng t |
| G070-2 | dev | Hãy liệt kê những người phục vụ tại đơn vị công tác của Đỗ Kỳ. | no_plan | LLM trả kế hoạch không hợp lệ: chuỗi sai kiểu: trước bước 2 (^organizes) không còn loại no |
| G070-3 | dev | nhung nguoi giu chuc vu tai noi cong tac cua do ky | no_plan | LLM trả kế hoạch không hợp lệ: chuỗi sai kiểu: trước bước 2 (^hosts) không còn loại node n |
| G072-3 | dev | doi thi dau cua nhung nguoi tranh tai hoa hau hoan vu viet nam 2019 | wrong_chain | chuỗi `^participates_in` thay vì `^participates_in → plays_for` |
| G076-2 | dev | Hãy liệt kê nơi học tập của những người đảm nhiệm tại Đại học Khoa học Xã hội và Nhân văn. | wrong_chain | chuỗi `^studied_at` thay vì `^works_for → studied_at` |
| G081-1 | dev | Cho biết những người tham gia học trung tâm học tập của những người tranh tài Sao Mai 2015. | wrong_chain | chuỗi `^participates_in → studied_at` thay vì `^participates_in → studied_at → ^studied_at` |
| G081-2 | dev | Hãy liệt kê những người học tập tại nơi đào tạo của những người tham gia Sao Mai 2015. | wrong_chain | chuỗi `^participates_in → studied_at` thay vì `^participates_in → studied_at → ^studied_at` |
| G081-3 | dev | nhung nguoi duoc dao tao tai noi hoc tap cua nhung nguoi di thi sao mai 2015 | no_plan | LLM trả kế hoạch không hợp lệ: không có node nào tên "những người đi thi Sao Mai 2015"; ch |
| G084-1 | dev | Cho biết những người được đào tạo tại trung tâm học tập của những người tham gia học Học viện Âm nhạc Quốc gia Việt Nam. | no_plan | LLM trả kế hoạch không hợp lệ: chuỗi sai kiểu: trước bước 2 (^works_for) không còn loại no |
| G084-2 | dev | Hãy liệt kê những người tiếp nhận giáo dục tại nơi đào tạo của những người học tập tại Học viện Âm nhạc Quốc gia Việt Nam. | wrong_chain | chuỗi `^studied_at → studied_at` thay vì `^studied_at → studied_at → ^studied_at` |
| G084-3 | dev | nhung nguoi hoc o noi hoc tap cua nhung nguoi duoc dao tao tai hoc vien am nhac quoc gia viet nam | wrong_chain | chuỗi `^studied_at → works_for` thay vì `^studied_at → studied_at → ^studied_at` |
| G085-1 | dev | Cho biết những người giữ chức vụ tại đơn vị công tác của những người tiếp nhận giáo dục tại Đại học Kinh tế Quốc dân. | wrong_chain | chuỗi `^studied_at → works_for` thay vì `^studied_at → works_for → ^works_for` |
| G085-2 | dev | Hãy liệt kê những người đảm nhiệm tại nơi công tác của những người học ở Đại học Kinh tế Quốc dân. | no_plan | LLM trả kế hoạch không hợp lệ: chuỗi sai kiểu: trước bước 2 (works_for) không còn loại nod |
| G085-3 | dev | nhung nguoi lam viec cho noi lam viec cua nhung nguoi hoc tai dai hoc kinh te quoc dan | no_plan | LLM trả kế hoạch không hợp lệ: chuỗi sai kiểu: trước bước 2 (^works_for) không còn loại no |
| G087-1 | dev | Cho biết nơi công tác của những người làm việc cho doanh nghiệp thuộc về Vingroup. | no_plan | LLM trả kế hoạch không hợp lệ: không có node nào tên "doanh nghiệp thuộc về Vingroup"; ché |
| G087-2 | dev | Hãy liệt kê nơi làm việc của những người phục vụ tại công ty là thành viên Vingroup. | no_plan | LLM trả kế hoạch không hợp lệ: intent relation cần chain không rỗng; không có quan hệ phù  |
| G087-3 | dev | don vi cong tac cua nhung nguoi giu chuc vu tai doanh nghiep duoc so huu boi vingroup | no_plan | LLM trả kế hoạch không hợp lệ: không có node nào tên "doanh nghiệp được sở hữu bởi Vingrou |
| G088-1 | dev | Cho biết những người được đào tạo tại trung tâm học tập của những người phục vụ tại Nhà hát Ca múa nhạc Việt Nam. | wrong_chain | chuỗi `^works_for → studied_at` thay vì `^works_for → studied_at → ^studied_at` |
| G088-2 | dev | Hãy liệt kê những người tiếp nhận giáo dục tại nơi đào tạo của những người giữ chức vụ tại Nhà hát Ca múa nhạc Việt Nam. | wrong_chain | chuỗi `^works_for → studied_at` thay vì `^works_for → studied_at → ^studied_at` |
| G088-3 | dev | nhung nguoi hoc o noi hoc tap cua nhung nguoi dam nhiem tai nha hat ca mua nhac viet nam | wrong_chain | chuỗi `^works_for → studied_at` thay vì `^works_for → studied_at → ^studied_at` |
| G089-1 | dev | Cho biết những người tiếp nhận giáo dục tại nơi đào tạo của những người làm việc cho Bệnh viện Bạch Mai. | wrong_chain | chuỗi `^works_for → studied_at` thay vì `^works_for → studied_at → ^studied_at` |
| G089-2 | dev | Hãy liệt kê những người học ở nơi học tập của những người phục vụ tại Bệnh viện Bạch Mai. | wrong_chain | chuỗi `^works_for → studied_at` thay vì `^works_for → studied_at → ^studied_at` |
| G089-3 | dev | nhung nguoi hoc tai truong hoc cua nhung nguoi giu chuc vu tai benh vien bach mai | wrong_chain | chuỗi `^works_for → studied_at` thay vì `^works_for → studied_at → ^studied_at` |
| G090-3 | dev | nhung nguoi dam nhiem tai trung tam hoc tap cua nhung nguoi phuc vu tai nha hat ca mua nhac viet nam | wrong_chain | chuỗi `^works_for → studied_at` thay vì `^works_for → studied_at → ^works_for` |
| G092-1 | dev | Cho biết những người đảm nhiệm tại nơi làm việc của những người phục vụ tại Tập đoàn Điện lực Việt Nam. | wrong_chain | chuỗi `^works_for → works_for` thay vì `^works_for → works_for → ^works_for` |
| G092-2 | dev | Hãy liệt kê những người làm việc cho đơn vị công tác của những người giữ chức vụ tại Tập đoàn Điện lực Việt Nam. | wrong_chain | chuỗi `^works_for → works_for` thay vì `^works_for → works_for → ^works_for` |
| G092-3 | dev | nhung nguoi phuc vu tai noi cong tac cua nhung nguoi dam nhiem tai tap doan dien luc viet nam | wrong_chain | chuỗi `^works_for → participates_in` thay vì `^works_for → works_for → ^works_for` |
| G094-1 | dev | Cho biết đội thi đấu của những người tranh tài cuộc thi của Zeref (Liên Quân - Saigon Phantom). | no_plan | LLM trả kế hoạch không hợp lệ: chuỗi sai kiểu: trước bước 3 (^hosts) không còn loại node n |
| G094-2 | dev | Hãy liệt kê đơn vị thi đấu của những người tham gia cuộc tranh tài của Zeref (Liên Quân - Saigon Phantom). | wrong_chain | chuỗi `participates_in → ^organizes → ^plays_for` thay vì `participates_in → ^participates_in → plays_for` |
| G094-3 | dev | nhom thi dau cua nhung nguoi di thi giai dau cua zeref (lien quan - saigon phantom) | no_plan | LLM trả kế hoạch không hợp lệ: chuỗi sai kiểu: trước bước 2 (^organizes) không còn loại no |
| G097-1 | dev | Cho biết nhóm thi đấu của những người đầu quân cho đội thi đấu của Khuất Văn Khang. | no_plan | LLM trả kế hoạch không hợp lệ: chuỗi sai kiểu: trước bước 2 (^plays_for) không còn loại no |
| G097-2 | dev | Hãy liệt kê đội tuyển của những người thi đấu cho đơn vị thi đấu của Khuất Văn Khang. | no_plan | LLM trả kế hoạch không hợp lệ: chuỗi sai kiểu: trước bước 2 (^plays_for) không còn loại no |
| G097-3 | dev | doi thi dau cua nhung nguoi dai dien cho nhom thi dau cua khuat van khang | no_plan | LLM trả kế hoạch không hợp lệ: không có node nào tên "nhóm thi đấu của Khuất Văn Khang"; c |
| G101-1 | dev | Cho biết đơn vị thi đấu của những người giữ chức vụ tại đội tuyển của Khuất Văn Khang. | no_plan | LLM trả kế hoạch không hợp lệ: bước đầu ^plays_for cần node loại Organization, nhưng thực  |
| G101-2 | dev | Hãy liệt kê nhóm thi đấu của những người đảm nhiệm tại đội thi đấu của Khuất Văn Khang. | wrong_chain | chuỗi `plays_for → ^plays_for` thay vì `plays_for → ^works_for → plays_for` |
| G101-3 | dev | doi tuyen cua nhung nguoi lam viec cho don vi thi dau cua khuat van khang | no_plan | LLM trả kế hoạch không hợp lệ: bước đầu ^plays_for cần node loại Organization, nhưng thực  |
| G104-1 | dev | Cho biết trường đào tạo của những người học tập tại đơn vị công tác của NSND Trung Kiên (thanh nhạc/opera). | wrong_chain | chuỗi `works_for → ^studied_at` thay vì `works_for → ^studied_at → studied_at` |
| G104-2 | dev | Hãy liệt kê trung tâm học tập của những người được đào tạo tại nơi công tác của NSND Trung Kiên (thanh nhạc/opera). | wrong_chain | chuỗi `works_for → ^studied_at` thay vì `works_for → ^studied_at → studied_at` |
| G104-3 | dev | noi dao tao cua nhung nguoi tiep nhan giao duc tai noi lam viec cua nsnd trung kien (thanh nhac/opera) | wrong_chain | chuỗi `works_for → ^studied_at` thay vì `works_for → ^studied_at → studied_at` |
| G105-1 | dev | Cho biết nơi làm việc của những người tham gia học đơn vị công tác của Bùi Hiền (nhà ngôn ngữ). | wrong_chain | chuỗi `studied_at → ^works_for` thay vì `works_for → ^studied_at → works_for` |
| G105-2 | dev | Hãy liệt kê đơn vị công tác của những người học tập tại nơi công tác của Bùi Hiền (nhà ngôn ngữ). | wrong_chain | chuỗi `studied_at → ^works_for` thay vì `works_for → ^studied_at → works_for` |
| G105-3 | dev | noi cong tac cua nhung nguoi duoc dao tao tai noi lam viec cua bui hien (nha ngon ngu) | wrong_chain | chuỗi `studied_at → ^works_for` thay vì `works_for → ^studied_at → works_for` |
| G107-1 | dev | Cho biết nơi công tác của những người phục vụ tại nơi làm việc của Trương Đình Anh. | wrong_chain | chuỗi `works_for → ^works_for` thay vì `works_for → ^works_for → works_for` |
| G107-2 | dev | Hãy liệt kê nơi làm việc của những người giữ chức vụ tại đơn vị công tác của Trương Đình Anh. | wrong_chain | chuỗi `works_for → ^works_for` thay vì `works_for → ^works_for → works_for` |
| G107-3 | dev | don vi cong tac cua nhung nguoi dam nhiem tai noi cong tac cua truong dinh anh | no_plan | LLM trả kế hoạch không hợp lệ: bước đầu part_of cần node loại School, nhưng thực thể là Pe |
| G108-1 | dev | Cho biết đơn vị công tác của những người làm việc cho nơi công tác của Nguyễn Quốc Khánh - CEO Garena Việt Nam. | wrong_chain | chuỗi `works_for → ^works_for` thay vì `works_for → ^works_for → works_for` |
| G108-2 | dev | Hãy liệt kê nơi công tác của những người phục vụ tại nơi làm việc của Nguyễn Quốc Khánh - CEO Garena Việt Nam. | wrong_chain | chuỗi `works_for → ^works_for` thay vì `works_for → ^works_for → works_for` |
| G108-3 | dev | noi lam viec cua nhung nguoi giu chuc vu tai don vi cong tac cua nguyen quoc khanh - ceo garena viet nam | wrong_chain | chuỗi `works_for → ^part_of → ^works_for` thay vì `works_for → ^works_for → works_for` |

## Câu sai, chế độ auto (89)

| Mã | Tập | Câu hỏi | Nhãn | Chi tiết |
|---|---|---|---|---|
| G011-1 | dev | Cho biết công ty quản lý của Trường Tiểu học Vinschool Gardenia (Hà Nội). | no_plan | luật: không nhận ra câu hỏi cần quan hệ nào hay thuộc tính nào của thực thể; LLM: LLM trả  |
| G011-2 | dev | Hãy liệt kê đơn vị quản lý của Trường Tiểu học Vinschool Gardenia (Hà Nội). | no_plan | luật: không nhận ra câu hỏi cần quan hệ nào hay thuộc tính nào của thực thể; LLM: LLM trả  |
| G011-3 | dev | cong ty me cua truong tieu hoc vinschool gardenia (ha noi) | no_plan | luật: cụm từ quan hệ trong câu không ghép được thành chuỗi hợp lệ: bước đầu subsidiary_of  |
| G012-1 | dev | Cho biết giải đấu của Tiểu Vy. | no_plan | luật: không nhận ra câu hỏi cần quan hệ nào hay thuộc tính nào của thực thể; LLM: LLM trả  |
| G012-2 | dev | Hãy liệt kê cuộc thi của Tiểu Vy. | no_plan | luật: không nhận ra câu hỏi cần quan hệ nào hay thuộc tính nào của thực thể; LLM: LLM trả  |
| G012-3 | dev | cuoc tranh tai cua tieu vy | no_plan | không liên quan tới graph |
| G013-1 | dev | Cho biết cuộc tranh tài của Bạch Ngọc Phương Judo. | no_plan | luật: không nhận ra câu hỏi cần quan hệ nào hay thuộc tính nào của thực thể; LLM: LLM trả  |
| G013-2 | dev | Hãy liệt kê giải đấu của Bạch Ngọc Phương Judo. | no_plan | luật: không nhận ra câu hỏi cần quan hệ nào hay thuộc tính nào của thực thể; LLM: LLM trả  |
| G013-3 | dev | cuoc thi cua bach ngoc phuong judo | no_plan | không liên quan tới graph |
| G015-1 | dev | Cho biết cuộc thi của Hà Nhi (ballad). | no_plan | luật: không nhận ra câu hỏi cần quan hệ nào hay thuộc tính nào của thực thể; LLM: LLM trả  |
| G015-2 | dev | Hãy liệt kê cuộc tranh tài của Hà Nhi (ballad). | wrong_chain | chuỗi `participates_in → ^hosts` thay vì `participates_in` |
| G015-3 | dev | giai dau cua ha nhi (ballad) | no_plan | không liên quan tới graph |
| G021-2 | dev | Hãy liệt kê nơi đào tạo của NSND Đồng Quang Vinh. | wrong_chain | chuỗi `` thay vì `studied_at` |
| G028-2 | dev | Hãy liệt kê những người đại diện cho Bệnh viện Chợ Rẫy. | wrong_chain | chuỗi `^works_for` thay vì `^plays_for` |
| G028-3 | dev | nhung nguoi tham gia vao benh vien cho ray | no_plan | luật: cụm từ quan hệ trong câu không ghép được thành chuỗi hợp lệ: bước đầu participates_i |
| G030-1 | dev | Cho biết cuộc tranh tài của Lương Duy Cương. | wrong_chain | chuỗi `` thay vì `participates_in` |
| G030-2 | dev | Hãy liệt kê giải đấu của Lương Duy Cương. | wrong_chain | chuỗi `` thay vì `participates_in` |
| G030-3 | dev | cuoc thi cua luong duy cuong | wrong_chain | chuỗi `` thay vì `participates_in` |
| G033-1 | dev | Cho biết giải đấu của những người đi thi SEA Games 32. | no_plan | luật: không nhận ra câu hỏi cần quan hệ nào hay thuộc tính nào của thực thể; LLM: LLM trả  |
| G033-2 | dev | Hãy liệt kê cuộc thi của những người tham dự SEA Games 32. | wrong_chain | chuỗi `^participates_in` thay vì `^participates_in → participates_in` |
| G033-3 | dev | cuoc tranh tai cua nhung nguoi tranh tai sea games 32 | wrong_chain | chuỗi `^participates_in` thay vì `^participates_in → participates_in` |
| G034-1 | dev | Cho biết cuộc thi của những người đi thi SEA Games 28. | no_plan | luật: không nhận ra câu hỏi cần quan hệ nào hay thuộc tính nào của thực thể; LLM: LLM trả  |
| G034-2 | dev | Hãy liệt kê cuộc tranh tài của những người tham dự SEA Games 28. | wrong_chain | chuỗi `^participates_in` thay vì `^participates_in → participates_in` |
| G034-3 | dev | giai dau cua nhung nguoi tranh tai sea games 28 | wrong_chain | chuỗi `^participates_in` thay vì `^participates_in → participates_in` |
| G036-1 | dev | Cho biết đội tuyển của những người tham dự SEA Games 1997. | wrong_chain | chuỗi `^participates_in` thay vì `^participates_in → plays_for` |
| G040-1 | dev | Cho biết nhóm thi đấu của những người đầu quân cho Hải Phòng FC. | wrong_chain | chuỗi `^plays_for` thay vì `^plays_for → plays_for` |
| G040-2 | dev | Hãy liệt kê đội tuyển của những người thi đấu cho Hải Phòng FC. | wrong_chain | chuỗi `^plays_for` thay vì `^plays_for → plays_for` |
| G040-3 | dev | doi thi dau cua nhung nguoi dai dien cho hai phong fc | wrong_chain | chuỗi `^plays_for` thay vì `^plays_for → plays_for` |
| G041-1 | dev | Cho biết đội tuyển của những người đại diện cho Thể Công – Viettel. | wrong_chain | chuỗi `^plays_for` thay vì `^plays_for → plays_for` |
| G041-2 | dev | Hãy liệt kê đội thi đấu của những người tham gia vào Thể Công – Viettel. | no_plan | luật: cụm từ quan hệ trong câu không ghép được thành chuỗi hợp lệ: chuỗi sai kiểu: trước b |
| G041-3 | dev | don vi thi dau cua nhung nguoi gop mat trong the cong – viettel | no_plan | luật: cụm từ quan hệ trong câu không ghép được thành chuỗi hợp lệ: chuỗi sai kiểu: trước b |
| G042-1 | dev | Cho biết giải đấu của những người học tập tại Học viện Âm nhạc Quốc gia Việt Nam. | wrong_chain | chuỗi `^studied_at` thay vì `^studied_at → participates_in` |
| G042-2 | dev | Hãy liệt kê cuộc thi của những người được đào tạo tại Học viện Âm nhạc Quốc gia Việt Nam. | wrong_chain | chuỗi `^studied_at` thay vì `^studied_at → participates_in` |
| G045-1 | dev | Cho biết địa điểm học của những người tham gia học Đại học Khoa học Xã hội và Nhân văn. | no_plan | luật: câu hỏi gộp hai quan hệ khác nhau ("tham gia", "học"); chuỗi quan hệ chỉ đi một đườn |
| G045-2 | dev | Hãy liệt kê trường đào tạo của những người học tập tại Đại học Khoa học Xã hội và Nhân văn. | wrong_chain | chuỗi `^studied_at` thay vì `^studied_at → studied_at` |
| G050-3 | dev | noi cong tac cua nhung nguoi phuc vu tai dai hoc khoa hoc tu nhien | wrong_chain | chuỗi `^works_for` thay vì `^works_for → works_for` |
| G051-3 | dev | noi lam viec cua nhung nguoi phuc vu tai dai hoc yale | wrong_chain | chuỗi `^works_for` thay vì `^works_for → works_for` |
| G053-1 | dev | Cho biết những người tham dự cuộc tranh tài của Hồ Trọng Tuấn. | wrong_chain | chuỗi `participates_in` thay vì `participates_in → ^participates_in` |
| G053-2 | dev | Hãy liệt kê những người tranh tài giải đấu của Hồ Trọng Tuấn. | no_plan | luật: không nhận ra câu hỏi cần quan hệ nào hay thuộc tính nào của thực thể; LLM: LLM trả  |
| G053-3 | dev | nhung nguoi tham gia cuoc thi cua ho trong tuan | wrong_chain | chuỗi `participates_in` thay vì `participates_in → ^participates_in` |
| G054-1 | dev | Cho biết những người tham dự cuộc thi của Nguyễn Đình Thành (bắn súng). | wrong_chain | chuỗi `participates_in` thay vì `participates_in → ^participates_in` |
| G054-2 | dev | Hãy liệt kê những người tranh tài cuộc tranh tài của Nguyễn Đình Thành (bắn súng). | wrong_chain | chuỗi `participates_in → ^organizes` thay vì `participates_in → ^participates_in` |
| G054-3 | dev | nhung nguoi tham gia giai dau cua nguyen dinh thanh (ban sung) | wrong_chain | chuỗi `participates_in` thay vì `participates_in → ^participates_in` |
| G058-2 | dev | Hãy liệt kê những người phục vụ tại nhóm thi đấu của Bùi Tiến Dũng. | wrong_chain | chuỗi `plays_for` thay vì `plays_for → ^works_for` |
| G058-3 | dev | nhung nguoi giu chuc vu tai doi tuyen cua bui tien dung | wrong_chain | chuỗi `works_for` thay vì `plays_for → ^works_for` |
| G059-1 | dev | Cho biết những người theo học trường đào tạo của Trần Thanh Phương. | wrong_chain | chuỗi `studied_at` thay vì `studied_at → ^studied_at` |
| G059-2 | dev | Hãy liệt kê những người tham gia học trung tâm học tập của Trần Thanh Phương. | no_plan | luật: câu hỏi gộp hai quan hệ khác nhau ("tham gia", "học"); chuỗi quan hệ chỉ đi một đườn |
| G059-3 | dev | nhung nguoi hoc tap tai noi dao tao cua tran thanh phuong | wrong_chain | chuỗi `studied_at` thay vì `studied_at → ^studied_at` |
| G061-3 | dev | nhung nguoi lam viec cho truong dao tao cua du thien | wrong_chain | chuỗi `works_for` thay vì `studied_at → ^works_for` |
| G062-1 | dev | Cho biết những người giữ chức vụ tại nơi đào tạo của Lê Thanh Tú (cờ vua). | wrong_chain | chuỗi `works_for` thay vì `studied_at → ^works_for` |
| G063-1 | dev | Cho biết những người phục vụ tại công ty mẹ của V-Green. | wrong_chain | chuỗi `subsidiary_of` thay vì `subsidiary_of → ^works_for` |
| G063-2 | dev | Hãy liệt kê những người giữ chức vụ tại tổ chức chủ quản của V-Green. | wrong_chain | chuỗi `^works_for` thay vì `subsidiary_of → ^works_for` |
| G063-3 | dev | nhung nguoi dam nhiem tai don vi so huu cua v-green | wrong_chain | chuỗi `^owns → works_for` thay vì `subsidiary_of → ^works_for` |
| G065-3 | dev | nhung nguoi tham gia hoc don vi cong tac cua nsnd quoc hung | no_plan | luật: câu hỏi gộp hai quan hệ khác nhau ("tham gia", "hoc"); chuỗi quan hệ chỉ đi một đườn |
| G066-1 | dev | Cho biết những người tham gia học nơi công tác của NSND Thái Thị Liên (nghệ sĩ piano). | no_plan | luật: câu hỏi gộp hai quan hệ khác nhau ("tham gia", "học"); chuỗi quan hệ chỉ đi một đườn |
| G070-2 | dev | Hãy liệt kê những người phục vụ tại đơn vị công tác của Đỗ Kỳ. | wrong_chain | chuỗi `works_for` thay vì `works_for → ^works_for` |
| G072-2 | dev | Hãy liệt kê đội tuyển của những người tham dự Hoa hậu Hoàn vũ Việt Nam 2019. | wrong_chain | chuỗi `^participates_in` thay vì `^participates_in → plays_for` |
| G072-3 | dev | doi thi dau cua nhung nguoi tranh tai hoa hau hoan vu viet nam 2019 | wrong_chain | chuỗi `^participates_in` thay vì `^participates_in → plays_for` |
| G076-1 | dev | Cho biết nơi đào tạo của những người giữ chức vụ tại Đại học Khoa học Xã hội và Nhân văn. | wrong_chain | chuỗi `^works_for` thay vì `^works_for → studied_at` |
| G081-1 | dev | Cho biết những người tham gia học trung tâm học tập của những người tranh tài Sao Mai 2015. | wrong_chain | chuỗi `^participates_in → studied_at` thay vì `^participates_in → studied_at → ^studied_at` |
| G081-2 | dev | Hãy liệt kê những người học tập tại nơi đào tạo của những người tham gia Sao Mai 2015. | wrong_chain | chuỗi `^participates_in → studied_at` thay vì `^participates_in → studied_at → ^studied_at` |
| G081-3 | dev | nhung nguoi duoc dao tao tai noi hoc tap cua nhung nguoi di thi sao mai 2015 | no_plan | luật: cụm từ quan hệ trong câu không ghép được thành chuỗi hợp lệ: chuỗi sai kiểu: trước b |
| G084-1 | dev | Cho biết những người được đào tạo tại trung tâm học tập của những người tham gia học Học viện Âm nhạc Quốc gia Việt Nam. | no_plan | luật: câu hỏi gộp hai quan hệ khác nhau ("tham gia", "học"); chuỗi quan hệ chỉ đi một đườn |
| G084-2 | dev | Hãy liệt kê những người tiếp nhận giáo dục tại nơi đào tạo của những người học tập tại Học viện Âm nhạc Quốc gia Việt Nam. | wrong_chain | chuỗi `^studied_at` thay vì `^studied_at → studied_at → ^studied_at` |
| G085-1 | dev | Cho biết những người giữ chức vụ tại đơn vị công tác của những người tiếp nhận giáo dục tại Đại học Kinh tế Quốc dân. | wrong_chain | chuỗi `^works_for → works_for` thay vì `^studied_at → works_for → ^works_for` |
| G087-2 | dev | Hãy liệt kê nơi làm việc của những người phục vụ tại công ty là thành viên Vingroup. | wrong_chain | chuỗi `^works_for` thay vì `^subsidiary_of → ^works_for → works_for` |
| G087-3 | dev | don vi cong tac cua nhung nguoi giu chuc vu tai doanh nghiep duoc so huu boi vingroup | wrong_chain | chuỗi `^owns → works_for → ^works_for` thay vì `^subsidiary_of → ^works_for → works_for` |
| G088-1 | dev | Cho biết những người được đào tạo tại trung tâm học tập của những người phục vụ tại Nhà hát Ca múa nhạc Việt Nam. | wrong_chain | chuỗi `^works_for → studied_at` thay vì `^works_for → studied_at → ^studied_at` |
| G088-2 | dev | Hãy liệt kê những người tiếp nhận giáo dục tại nơi đào tạo của những người giữ chức vụ tại Nhà hát Ca múa nhạc Việt Nam. | wrong_chain | chuỗi `^works_for` thay vì `^works_for → studied_at → ^studied_at` |
| G089-1 | dev | Cho biết những người tiếp nhận giáo dục tại nơi đào tạo của những người làm việc cho Bệnh viện Bạch Mai. | wrong_chain | chuỗi `^works_for` thay vì `^works_for → studied_at → ^studied_at` |
| G089-2 | dev | Hãy liệt kê những người học ở nơi học tập của những người phục vụ tại Bệnh viện Bạch Mai. | wrong_chain | chuỗi `^works_for → studied_at` thay vì `^works_for → studied_at → ^studied_at` |
| G090-1 | dev | Cho biết những người phục vụ tại địa điểm học của những người đảm nhiệm tại Nhà hát Ca múa nhạc Việt Nam. | wrong_chain | chuỗi `^works_for → studied_at` thay vì `^works_for → studied_at → ^works_for` |
| G090-2 | dev | Hãy liệt kê những người giữ chức vụ tại trường đào tạo của những người làm việc cho Nhà hát Ca múa nhạc Việt Nam. | wrong_chain | chuỗi `^works_for → works_for` thay vì `^works_for → studied_at → ^works_for` |
| G090-3 | dev | nhung nguoi dam nhiem tai trung tam hoc tap cua nhung nguoi phuc vu tai nha hat ca mua nhac viet nam | wrong_chain | chuỗi `^works_for → studied_at` thay vì `^works_for → studied_at → ^works_for` |
| G092-1 | dev | Cho biết những người đảm nhiệm tại nơi làm việc của những người phục vụ tại Tập đoàn Điện lực Việt Nam. | wrong_chain | chuỗi `^works_for → works_for` thay vì `^works_for → works_for → ^works_for` |
| G092-3 | dev | nhung nguoi phuc vu tai noi cong tac cua nhung nguoi dam nhiem tai tap doan dien luc viet nam | wrong_chain | chuỗi `^works_for → works_for` thay vì `^works_for → works_for → ^works_for` |
| G094-1 | dev | Cho biết đội thi đấu của những người tranh tài cuộc thi của Zeref (Liên Quân - Saigon Phantom). | wrong_chain | chuỗi `plays_for` thay vì `participates_in → ^participates_in → plays_for` |
| G094-2 | dev | Hãy liệt kê đơn vị thi đấu của những người tham gia cuộc tranh tài của Zeref (Liên Quân - Saigon Phantom). | wrong_chain | chuỗi `participates_in → ^organizes → ^plays_for` thay vì `participates_in → ^participates_in → plays_for` |
| G094-3 | dev | nhom thi dau cua nhung nguoi di thi giai dau cua zeref (lien quan - saigon phantom) | wrong_chain | chuỗi `plays_for` thay vì `participates_in → ^participates_in → plays_for` |
| G097-1 | dev | Cho biết nhóm thi đấu của những người đầu quân cho đội thi đấu của Khuất Văn Khang. | wrong_chain | chuỗi `plays_for → ^plays_for` thay vì `plays_for → ^plays_for → plays_for` |
| G097-2 | dev | Hãy liệt kê đội tuyển của những người thi đấu cho đơn vị thi đấu của Khuất Văn Khang. | wrong_chain | chuỗi `plays_for → ^plays_for` thay vì `plays_for → ^plays_for → plays_for` |
| G097-3 | dev | doi thi dau cua nhung nguoi dai dien cho nhom thi dau cua khuat van khang | wrong_chain | chuỗi `plays_for → ^plays_for` thay vì `plays_for → ^plays_for → plays_for` |
| G101-1 | dev | Cho biết đơn vị thi đấu của những người giữ chức vụ tại đội tuyển của Khuất Văn Khang. | wrong_chain | chuỗi `works_for → ^plays_for` thay vì `plays_for → ^works_for → plays_for` |
| G101-3 | dev | doi tuyen cua nhung nguoi lam viec cho don vi thi dau cua khuat van khang | wrong_chain | chuỗi `plays_for → ^works_for` thay vì `plays_for → ^works_for → plays_for` |
| G104-1 | dev | Cho biết trường đào tạo của những người học tập tại đơn vị công tác của NSND Trung Kiên (thanh nhạc/opera). | wrong_chain | chuỗi `works_for → ^studied_at` thay vì `works_for → ^studied_at → studied_at` |
| G104-3 | dev | noi dao tao cua nhung nguoi tiep nhan giao duc tai noi lam viec cua nsnd trung kien (thanh nhac/opera) | wrong_chain | chuỗi `works_for` thay vì `works_for → ^studied_at → studied_at` |
| G105-1 | dev | Cho biết nơi làm việc của những người tham gia học đơn vị công tác của Bùi Hiền (nhà ngôn ngữ). | wrong_chain | chuỗi `studied_at → ^works_for` thay vì `works_for → ^studied_at → works_for` |
| G107-1 | dev | Cho biết nơi công tác của những người phục vụ tại nơi làm việc của Trương Đình Anh. | wrong_chain | chuỗi `works_for → ^works_for` thay vì `works_for → ^works_for → works_for` |
| G108-2 | dev | Hãy liệt kê nơi công tác của những người phục vụ tại nơi làm việc của Nguyễn Quốc Khánh - CEO Garena Việt Nam. | wrong_chain | chuỗi `works_for → ^works_for` thay vì `works_for → ^works_for → works_for` |

## Câu sai, chế độ pick (116)

| Mã | Tập | Câu hỏi | Nhãn | Chi tiết |
|---|---|---|---|---|
| G002-1 | dev | Cho biết những người tham dự SEA Games 33. | no_plan | LLM trả kế hoạch không hợp lệ: bước đầu organizes cần node loại Company, Organization, như |
| G002-2 | dev | Hãy liệt kê những người tranh tài SEA Games 33. | no_plan | LLM trả kế hoạch không hợp lệ: bước đầu organizes cần node loại Company, Organization, như |
| G004-1 | dev | Cho biết những người đi thi Hoa hậu Hoàn vũ Việt Nam 2022. | no_plan | LLM trả kế hoạch không hợp lệ: bước đầu organizes cần node loại Company, Organization, như |
| G004-2 | dev | Hãy liệt kê những người tham dự Hoa hậu Hoàn vũ Việt Nam 2022. | no_plan | LLM trả kế hoạch không hợp lệ: bước đầu organizes cần node loại Company, Organization, như |
| G004-3 | dev | nhung nguoi tranh tai hoa hau hoan vu viet nam 2022 | no_plan | LLM trả kế hoạch không hợp lệ: bước đầu organizes cần node loại Company, Organization, như |
| G008-1 | dev | Cho biết những người phục vụ tại Nhạc viện Thành phố Hồ Chí Minh. | no_plan | LLM trả kế hoạch không hợp lệ: bước đầu works_for cần node loại Person, nhưng thực thể là  |
| G008-2 | dev | Hãy liệt kê những người giữ chức vụ tại Nhạc viện Thành phố Hồ Chí Minh. | wrong_chain | chuỗi `part_of → organizes → ^participates_in` thay vì `^works_for` |
| G008-3 | dev | nhung nguoi dam nhiem tai nhac vien thanh pho ho chi minh | wrong_chain | chuỗi `part_of → ^works_for` thay vì `^works_for` |
| G010-1 | dev | Cho biết những người đảm nhiệm tại Học viện Cảnh sát nhân dân. | wrong_chain | chuỗi `part_of → ^part_of → ^studied_at` thay vì `^works_for` |
| G010-2 | dev | Hãy liệt kê những người làm việc cho Học viện Cảnh sát nhân dân. | no_plan | LLM trả kế hoạch không hợp lệ: bước đầu studied_at cần node loại Person, nhưng thực thể là |
| G010-3 | dev | nhung nguoi phuc vu tai hoc vien canh sat nhan dan | no_plan | LLM trả kế hoạch không hợp lệ: bước đầu works_for cần node loại Person, nhưng thực thể là  |
| G012-1 | dev | Cho biết giải đấu của Tiểu Vy. | wrong_chain | chuỗi `plays_for` thay vì `participates_in` |
| G013-2 | dev | Hãy liệt kê giải đấu của Bạch Ngọc Phương Judo. | wrong_chain | chuỗi `plays_for` thay vì `participates_in` |
| G013-3 | dev | cuoc thi cua bach ngoc phuong judo | wrong_chain | chuỗi `` thay vì `participates_in` |
| G015-3 | dev | giai dau cua ha nhi (ballad) | no_plan | không liên quan tới graph |
| G021-1 | dev | Cho biết trung tâm học tập của NSND Đồng Quang Vinh. | wrong_chain | chuỗi `` thay vì `studied_at` |
| G022-1 | dev | Cho biết địa điểm học của Đào Lê Phương Hoa. | wrong_chain | chuỗi `` thay vì `studied_at` |
| G022-3 | dev | trung tam hoc tap cua dao le phuong hoa | wrong_chain | chuỗi `studied_at → part_of` thay vì `studied_at` |
| G028-1 | dev | Cho biết những người thi đấu cho Bệnh viện Chợ Rẫy. | no_plan | LLM trả kế hoạch không hợp lệ: bước đầu participates_in cần node loại Person, nhưng thực t |
| G028-2 | dev | Hãy liệt kê những người đại diện cho Bệnh viện Chợ Rẫy. | wrong_chain | chuỗi `organizes → ^participates_in` thay vì `^plays_for` |
| G028-3 | dev | nhung nguoi tham gia vao benh vien cho ray | wrong_chain | chuỗi `organizes → ^participates_in` thay vì `^plays_for` |
| G030-2 | dev | Hãy liệt kê giải đấu của Lương Duy Cương. | wrong_chain | chuỗi `plays_for` thay vì `participates_in` |
| G030-3 | dev | cuoc thi cua luong duy cuong | no_plan | không liên quan tới graph |
| G033-1 | dev | Cho biết giải đấu của những người đi thi SEA Games 32. | no_plan | LLM trả kế hoạch không hợp lệ: bước đầu organizes cần node loại Company, Organization, như |
| G033-2 | dev | Hãy liệt kê cuộc thi của những người tham dự SEA Games 32. | no_plan | LLM trả kế hoạch không hợp lệ: chuỗi sai kiểu: trước bước 3 (hosts) không còn loại node nà |
| G033-3 | dev | cuoc tranh tai cua nhung nguoi tranh tai sea games 32 | no_plan | LLM trả kế hoạch không hợp lệ: bước đầu organizes cần node loại Company, Organization, như |
| G034-1 | dev | Cho biết cuộc thi của những người đi thi SEA Games 28. | no_plan | LLM trả kế hoạch không hợp lệ: bước đầu participates_in cần node loại Person, nhưng thực t |
| G034-2 | dev | Hãy liệt kê cuộc tranh tài của những người tham dự SEA Games 28. | no_plan | LLM trả kế hoạch không hợp lệ: bước đầu participates_in cần node loại Person, nhưng thực t |
| G034-3 | dev | giai dau cua nhung nguoi tranh tai sea games 28 | no_plan | LLM trả kế hoạch không hợp lệ: bước đầu organizes cần node loại Company, Organization, như |
| G036-1 | dev | Cho biết đội tuyển của những người tham dự SEA Games 1997. | no_plan | LLM trả kế hoạch không hợp lệ: bước đầu organizes cần node loại Company, Organization, như |
| G036-2 | dev | Hãy liệt kê đội thi đấu của những người tranh tài SEA Games 1997. | no_plan | LLM trả kế hoạch không hợp lệ: bước đầu organizes cần node loại Company, Organization, như |
| G036-3 | dev | don vi thi dau cua nhung nguoi tham gia sea games 1997 | no_plan | LLM trả kế hoạch không hợp lệ: bước đầu organizes cần node loại Company, Organization, như |
| G040-3 | dev | doi thi dau cua nhung nguoi dai dien cho hai phong fc | wrong_chain | chuỗi `^plays_for` thay vì `^plays_for → plays_for` |
| G041-1 | dev | Cho biết đội tuyển của những người đại diện cho Thể Công – Viettel. | no_plan | LLM trả kế hoạch không hợp lệ: chuỗi sai kiểu: trước bước 2 (plays_for) không còn loại nod |
| G041-2 | dev | Hãy liệt kê đội thi đấu của những người tham gia vào Thể Công – Viettel. | no_plan | LLM trả kế hoạch không hợp lệ: chuỗi sai kiểu: trước bước 2 (participates_in) không còn lo |
| G041-3 | dev | don vi thi dau cua nhung nguoi gop mat trong the cong – viettel | wrong_chain | chuỗi `organizes → ^participates_in → plays_for` thay vì `^plays_for → plays_for` |
| G042-1 | dev | Cho biết giải đấu của những người học tập tại Học viện Âm nhạc Quốc gia Việt Nam. | no_plan | LLM trả kế hoạch không hợp lệ: bước đầu studied_at cần node loại Person, nhưng thực thể là |
| G042-2 | dev | Hãy liệt kê cuộc thi của những người được đào tạo tại Học viện Âm nhạc Quốc gia Việt Nam. | no_plan | LLM trả kế hoạch không hợp lệ: bước đầu studied_at cần node loại Person, nhưng thực thể là |
| G042-3 | dev | cuoc tranh tai cua nhung nguoi tiep nhan giao duc tai hoc vien am nhac quoc gia viet nam | no_plan | LLM trả kế hoạch không hợp lệ: bước đầu participates_in cần node loại Person, nhưng thực t |
| G045-2 | dev | Hãy liệt kê trường đào tạo của những người học tập tại Đại học Khoa học Xã hội và Nhân văn. | wrong_chain | chuỗi `part_of → ^part_of` thay vì `^studied_at → studied_at` |
| G045-3 | dev | trung tam hoc tap cua nhung nguoi duoc dao tao tai dai hoc khoa hoc xa hoi va nhan van | no_plan | LLM trả kế hoạch không hợp lệ: chuỗi các bước này cho ra loại School, nhưng bạn nói câu hỏ |
| G050-1 | dev | Cho biết nơi làm việc của những người đảm nhiệm tại Đại học Khoa học Tự nhiên. | no_plan | LLM trả kế hoạch không hợp lệ: chuỗi sai kiểu: trước bước 2 (works_for) không còn loại nod |
| G050-2 | dev | Hãy liệt kê đơn vị công tác của những người làm việc cho Đại học Khoa học Tự nhiên. | wrong_chain | chuỗi `part_of → ^works_for → works_for` thay vì `^works_for → works_for` |
| G050-3 | dev | noi cong tac cua nhung nguoi phuc vu tai dai hoc khoa hoc tu nhien | no_plan | LLM trả kế hoạch không hợp lệ: chuỗi sai kiểu: trước bước 3 (works_for) không còn loại nod |
| G051-1 | dev | Cho biết đơn vị công tác của những người đảm nhiệm tại Đại học Yale. | no_plan | LLM trả kế hoạch không hợp lệ: chuỗi sai kiểu: trước bước 2 (owns) không còn loại node nào |
| G051-2 | dev | Hãy liệt kê nơi công tác của những người làm việc cho Đại học Yale. | no_plan | LLM trả kế hoạch không hợp lệ: chuỗi sai kiểu: trước bước 2 (^organizes) không còn loại no |
| G051-3 | dev | noi lam viec cua nhung nguoi phuc vu tai dai hoc yale | wrong_chain | chuỗi `part_of → ^works_for` thay vì `^works_for → works_for` |
| G053-2 | dev | Hãy liệt kê những người tranh tài giải đấu của Hồ Trọng Tuấn. | wrong_chain | chuỗi `plays_for → ^plays_for` thay vì `participates_in → ^participates_in` |
| G053-3 | dev | nhung nguoi tham gia cuoc thi cua ho trong tuan | ambiguity | mơ hồ: false_ask |
| G058-2 | dev | Hãy liệt kê những người phục vụ tại nhóm thi đấu của Bùi Tiến Dũng. | wrong_chain | chuỗi `plays_for → ^plays_for` thay vì `plays_for → ^works_for` |
| G058-3 | dev | nhung nguoi giu chuc vu tai doi tuyen cua bui tien dung | wrong_chain | chuỗi `plays_for → ^plays_for` thay vì `plays_for → ^works_for` |
| G059-3 | dev | nhung nguoi hoc tap tai noi dao tao cua tran thanh phuong | wrong_chain | chuỗi `works_for → ^studied_at` thay vì `studied_at → ^studied_at` |
| G061-1 | dev | Cho biết những người giữ chức vụ tại trường học của Du Thiên. | wrong_chain | chuỗi `studied_at → ^studied_at` thay vì `studied_at → ^works_for` |
| G061-2 | dev | Hãy liệt kê những người đảm nhiệm tại địa điểm học của Du Thiên. | no_plan | LLM trả kế hoạch không hợp lệ: chuỗi sai kiểu: trước bước 2 (works_for) không còn loại nod |
| G061-3 | dev | nhung nguoi lam viec cho truong dao tao cua du thien | wrong_chain | chuỗi `studied_at → part_of → organizes` thay vì `studied_at → ^works_for` |
| G062-1 | dev | Cho biết những người giữ chức vụ tại nơi đào tạo của Lê Thanh Tú (cờ vua). | no_plan | LLM trả kế hoạch không hợp lệ: chuỗi sai kiểu: trước bước 3 (works_for) không còn loại nod |
| G062-2 | dev | Hãy liệt kê những người đảm nhiệm tại nơi học tập của Lê Thanh Tú (cờ vua). | wrong_chain | chuỗi `works_for → ^works_for` thay vì `studied_at → ^works_for` |
| G062-3 | dev | nhung nguoi lam viec cho truong hoc cua le thanh tu (co vua) | no_plan | LLM trả kế hoạch không hợp lệ: không có node nào tên "trường học của Lê Thành Từ"; chép đú |
| G065-1 | dev | Cho biết những người học tại nơi công tác của NSND Quốc Hưng. | wrong_chain | chuỗi `works_for → ^works_for → studied_at → ^studied_at` thay vì `works_for → ^studied_at` |
| G065-2 | dev | Hãy liệt kê những người theo học nơi làm việc của NSND Quốc Hưng. | wrong_chain | chuỗi `works_for → ^works_for` thay vì `works_for → ^studied_at` |
| G065-3 | dev | nhung nguoi tham gia hoc don vi cong tac cua nsnd quoc hung | wrong_chain | chuỗi `studied_at → part_of → organizes` thay vì `works_for → ^studied_at` |
| G066-1 | dev | Cho biết những người tham gia học nơi công tác của NSND Thái Thị Liên (nghệ sĩ piano). | wrong_chain | chuỗi `works_for → ^works_for` thay vì `works_for → ^studied_at` |
| G066-2 | dev | Hãy liệt kê những người học tập tại nơi làm việc của NSND Thái Thị Liên (nghệ sĩ piano). | wrong_chain | chuỗi `works_for → ^works_for` thay vì `works_for → ^studied_at` |
| G066-3 | dev | nhung nguoi duoc dao tao tai don vi cong tac cua nsnd thai thi lien (nghe si piano) | wrong_chain | chuỗi `works_for → ^works_for` thay vì `works_for → ^studied_at` |
| G072-1 | dev | Cho biết nhóm thi đấu của những người đi thi Hoa hậu Hoàn vũ Việt Nam 2019. | no_plan | LLM trả kế hoạch không hợp lệ: bước đầu organizes cần node loại Company, Organization, như |
| G072-2 | dev | Hãy liệt kê đội tuyển của những người tham dự Hoa hậu Hoàn vũ Việt Nam 2019. | no_plan | LLM trả kế hoạch không hợp lệ: bước đầu organizes cần node loại Company, Organization, như |
| G072-3 | dev | doi thi dau cua nhung nguoi tranh tai hoa hau hoan vu viet nam 2019 | no_plan | LLM trả kế hoạch không hợp lệ: bước đầu organizes cần node loại Company, Organization, như |
| G073-1 | dev | Cho biết nơi công tác của những người tham dự SEA Games 19. | no_plan | LLM trả kế hoạch không hợp lệ: bước đầu organizes cần node loại Company, Organization, như |
| G073-2 | dev | Hãy liệt kê nơi làm việc của những người tranh tài SEA Games 19. | no_plan | LLM trả kế hoạch không hợp lệ: bước đầu organizes cần node loại Company, Organization, như |
| G073-3 | dev | don vi cong tac cua nhung nguoi tham gia sea games 19 | no_plan | LLM trả kế hoạch không hợp lệ: bước đầu organizes cần node loại Company, Organization, như |
| G075-1 | dev | Cho biết nơi làm việc của những người tham dự Hoa hậu Hoàn vũ Việt Nam 2022. | no_plan | LLM trả kế hoạch không hợp lệ: bước đầu organizes cần node loại Company, Organization, như |
| G075-2 | dev | Hãy liệt kê đơn vị công tác của những người tranh tài Hoa hậu Hoàn vũ Việt Nam 2022. | no_plan | LLM trả kế hoạch không hợp lệ: bước đầu organizes cần node loại Company, Organization, như |
| G076-1 | dev | Cho biết nơi đào tạo của những người giữ chức vụ tại Đại học Khoa học Xã hội và Nhân văn. | no_plan | LLM trả kế hoạch không hợp lệ: chuỗi sai kiểu: trước bước 3 (works_for) không còn loại nod |
| G076-2 | dev | Hãy liệt kê nơi học tập của những người đảm nhiệm tại Đại học Khoa học Xã hội và Nhân văn. | wrong_chain | chuỗi `^studied_at → studied_at` thay vì `^works_for → studied_at` |
| G076-3 | dev | truong hoc cua nhung nguoi lam viec cho dai hoc khoa hoc xa hoi va nhan van | wrong_chain | chuỗi `part_of → ^part_of` thay vì `^works_for → studied_at` |
| G081-1 | dev | Cho biết những người tham gia học trung tâm học tập của những người tranh tài Sao Mai 2015. | no_plan | LLM trả kế hoạch không hợp lệ: bước đầu organizes cần node loại Company, Organization, như |
| G081-2 | dev | Hãy liệt kê những người học tập tại nơi đào tạo của những người tham gia Sao Mai 2015. | no_plan | LLM trả kế hoạch không hợp lệ: bước đầu organizes cần node loại Company, Organization, như |
| G081-3 | dev | nhung nguoi duoc dao tao tai noi hoc tap cua nhung nguoi di thi sao mai 2015 | no_plan | LLM trả kế hoạch không hợp lệ: không có node nào tên "những người đi thi sao mai 2015"; ch |
| G084-1 | dev | Cho biết những người được đào tạo tại trung tâm học tập của những người tham gia học Học viện Âm nhạc Quốc gia Việt Nam. | no_plan | LLM trả kế hoạch không hợp lệ: bước đầu studied_at cần node loại Person, nhưng thực thể là |
| G084-2 | dev | Hãy liệt kê những người tiếp nhận giáo dục tại nơi đào tạo của những người học tập tại Học viện Âm nhạc Quốc gia Việt Nam. | no_plan | LLM trả kế hoạch không hợp lệ: chuỗi sai kiểu: trước bước 2 (works_for) không còn loại nod |
| G084-3 | dev | nhung nguoi hoc o noi hoc tap cua nhung nguoi duoc dao tao tai hoc vien am nhac quoc gia viet nam | wrong_chain | chuỗi `part_of → ^part_of → ^studied_at` thay vì `^studied_at → studied_at → ^studied_at` |
| G085-1 | dev | Cho biết những người giữ chức vụ tại đơn vị công tác của những người tiếp nhận giáo dục tại Đại học Kinh tế Quốc dân. | no_plan | LLM trả kế hoạch không hợp lệ: chuỗi sai kiểu: trước bước 2 (participates_in) không còn lo |
| G085-2 | dev | Hãy liệt kê những người đảm nhiệm tại nơi công tác của những người học ở Đại học Kinh tế Quốc dân. | no_plan | LLM trả kế hoạch không hợp lệ: chuỗi sai kiểu: trước bước 2 (^studied_at) không còn loại n |
| G085-3 | dev | nhung nguoi lam viec cho noi lam viec cua nhung nguoi hoc tai dai hoc kinh te quoc dan | no_plan | LLM trả kế hoạch không hợp lệ: chuỗi sai kiểu: trước bước 3 (works_for) không còn loại nod |
| G087-1 | dev | Cho biết nơi công tác của những người làm việc cho doanh nghiệp thuộc về Vingroup. | no_plan | LLM trả kế hoạch không hợp lệ: bước đầu part_of cần node loại School, nhưng thực thể là Co |
| G087-2 | dev | Hãy liệt kê nơi làm việc của những người phục vụ tại công ty là thành viên Vingroup. | no_plan | LLM trả kế hoạch không hợp lệ: intent relation cần chain không rỗng; không có quan hệ phù  |
| G087-3 | dev | don vi cong tac cua nhung nguoi giu chuc vu tai doanh nghiep duoc so huu boi vingroup | no_plan | LLM trả kế hoạch không hợp lệ: không có node nào tên "doanh nghiệp được sở hữu bởi vingrou |
| G088-1 | dev | Cho biết những người được đào tạo tại trung tâm học tập của những người phục vụ tại Nhà hát Ca múa nhạc Việt Nam. | no_plan | LLM trả kế hoạch không hợp lệ: bước đầu part_of cần node loại School, nhưng thực thể là Or |
| G088-2 | dev | Hãy liệt kê những người tiếp nhận giáo dục tại nơi đào tạo của những người giữ chức vụ tại Nhà hát Ca múa nhạc Việt Nam. | no_plan | LLM trả kế hoạch không hợp lệ: bước đầu works_for cần node loại Person, nhưng thực thể là  |
| G088-3 | dev | nhung nguoi hoc o noi hoc tap cua nhung nguoi dam nhiem tai nha hat ca mua nhac viet nam | no_plan | LLM trả kế hoạch không hợp lệ: chuỗi sai kiểu: trước bước 2 (works_for) không còn loại nod |
| G089-1 | dev | Cho biết những người tiếp nhận giáo dục tại nơi đào tạo của những người làm việc cho Bệnh viện Bạch Mai. | no_plan | LLM trả kế hoạch không hợp lệ: chuỗi các bước này cho ra loại Company, Organization, nhưng |
| G089-2 | dev | Hãy liệt kê những người học ở nơi học tập của những người phục vụ tại Bệnh viện Bạch Mai. | no_plan | LLM trả kế hoạch không hợp lệ: bước đầu works_for cần node loại Person, nhưng thực thể là  |
| G089-3 | dev | nhung nguoi hoc tai truong hoc cua nhung nguoi giu chuc vu tai benh vien bach mai | no_plan | LLM trả kế hoạch không hợp lệ: bước đầu works_for cần node loại Person, nhưng thực thể là  |
| G090-1 | dev | Cho biết những người phục vụ tại địa điểm học của những người đảm nhiệm tại Nhà hát Ca múa nhạc Việt Nam. | no_plan | LLM trả kế hoạch không hợp lệ: chuỗi sai kiểu: trước bước 2 (participates_in) không còn lo |
| G090-2 | dev | Hãy liệt kê những người giữ chức vụ tại trường đào tạo của những người làm việc cho Nhà hát Ca múa nhạc Việt Nam. | no_plan | LLM trả kế hoạch không hợp lệ: chuỗi sai kiểu: trước bước 4 (owns) không còn loại node nào |
| G090-3 | dev | nhung nguoi dam nhiem tai trung tam hoc tap cua nhung nguoi phuc vu tai nha hat ca mua nhac viet nam | wrong_chain | chuỗi `^works_for → works_for → ^works_for` thay vì `^works_for → studied_at → ^works_for` |
| G092-1 | dev | Cho biết những người đảm nhiệm tại nơi làm việc của những người phục vụ tại Tập đoàn Điện lực Việt Nam. | no_plan | LLM trả kế hoạch không hợp lệ: bước đầu works_for cần node loại Person, nhưng thực thể là  |
| G092-2 | dev | Hãy liệt kê những người làm việc cho đơn vị công tác của những người giữ chức vụ tại Tập đoàn Điện lực Việt Nam. | no_plan | LLM trả kế hoạch không hợp lệ: chuỗi sai kiểu: trước bước 2 (works_for) không còn loại nod |
| G092-3 | dev | nhung nguoi phuc vu tai noi cong tac cua nhung nguoi dam nhiem tai tap doan dien luc viet nam | no_plan | LLM trả kế hoạch không hợp lệ: bước đầu works_for cần node loại Person, nhưng thực thể là  |
| G094-3 | dev | nhom thi dau cua nhung nguoi di thi giai dau cua zeref (lien quan - saigon phantom) | no_plan | LLM trả kế hoạch không hợp lệ: chuỗi sai kiểu: trước bước 2 (hosts) không còn loại node nà |
| G097-2 | dev | Hãy liệt kê đội tuyển của những người thi đấu cho đơn vị thi đấu của Khuất Văn Khang. | no_plan | LLM trả kế hoạch không hợp lệ: chuỗi sai kiểu: trước bước 2 (^participates_in) không còn l |
| G097-3 | dev | doi thi dau cua nhung nguoi dai dien cho nhom thi dau cua khuat van khang | wrong_chain | chuỗi `plays_for → ^plays_for` thay vì `plays_for → ^plays_for → plays_for` |
| G101-1 | dev | Cho biết đơn vị thi đấu của những người giữ chức vụ tại đội tuyển của Khuất Văn Khang. | wrong_chain | chuỗi `plays_for → ^plays_for → plays_for` thay vì `plays_for → ^works_for → plays_for` |
| G101-3 | dev | doi tuyen cua nhung nguoi lam viec cho don vi thi dau cua khuat van khang | wrong_chain | chuỗi `plays_for → ^works_for` thay vì `plays_for → ^works_for → plays_for` |
| G104-1 | dev | Cho biết trường đào tạo của những người học tập tại đơn vị công tác của NSND Trung Kiên (thanh nhạc/opera). | no_plan | LLM trả kế hoạch không hợp lệ: chuỗi sai kiểu: trước bước 2 (^organizes) không còn loại no |
| G104-2 | dev | Hãy liệt kê trung tâm học tập của những người được đào tạo tại nơi công tác của NSND Trung Kiên (thanh nhạc/opera). | wrong_chain | chuỗi `works_for → part_of → ^part_of` thay vì `works_for → ^studied_at → studied_at` |
| G104-3 | dev | noi dao tao cua nhung nguoi tiep nhan giao duc tai noi lam viec cua nsnd trung kien (thanh nhac/opera) | wrong_chain | chuỗi `works_for → ^works_for → studied_at` thay vì `works_for → ^studied_at → studied_at` |
| G105-1 | dev | Cho biết nơi làm việc của những người tham gia học đơn vị công tác của Bùi Hiền (nhà ngôn ngữ). | wrong_chain | chuỗi `studied_at → ^studied_at → works_for` thay vì `works_for → ^studied_at → works_for` |
| G105-2 | dev | Hãy liệt kê đơn vị công tác của những người học tập tại nơi công tác của Bùi Hiền (nhà ngôn ngữ). | no_plan | LLM trả kế hoạch không hợp lệ: chuỗi sai kiểu: trước bước 2 (works_for) không còn loại nod |
| G105-3 | dev | noi cong tac cua nhung nguoi duoc dao tao tai noi lam viec cua bui hien (nha ngon ngu) | wrong_chain | chuỗi `works_for → ^works_for` thay vì `works_for → ^studied_at → works_for` |
| G107-1 | dev | Cho biết nơi công tác của những người phục vụ tại nơi làm việc của Trương Đình Anh. | wrong_chain | chuỗi `works_for → ^works_for` thay vì `works_for → ^works_for → works_for` |
| G107-2 | dev | Hãy liệt kê nơi làm việc của những người giữ chức vụ tại đơn vị công tác của Trương Đình Anh. | wrong_chain | chuỗi `works_for` thay vì `works_for → ^works_for → works_for` |
| G107-3 | dev | don vi cong tac cua nhung nguoi dam nhiem tai noi cong tac cua truong dinh anh | no_plan | LLM trả kế hoạch không hợp lệ: chuỗi sai kiểu: trước bước 2 (works_for) không còn loại nod |
| G108-1 | dev | Cho biết đơn vị công tác của những người làm việc cho nơi công tác của Nguyễn Quốc Khánh - CEO Garena Việt Nam. | wrong_chain | chuỗi `works_for → ^works_for → owns` thay vì `works_for → ^works_for → works_for` |
| G108-2 | dev | Hãy liệt kê nơi công tác của những người phục vụ tại nơi làm việc của Nguyễn Quốc Khánh - CEO Garena Việt Nam. | wrong_chain | chuỗi `works_for → ^works_for` thay vì `works_for → ^works_for → works_for` |
| G108-3 | dev | noi lam viec cua nhung nguoi giu chuc vu tai don vi cong tac cua nguyen quoc khanh - ceo garena viet nam | wrong_chain | chuỗi `works_for → ^works_for` thay vì `works_for → ^works_for → works_for` |

