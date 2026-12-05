# Báo cáo baseline hỏi đáp tiếng Việt

165 câu, 55 nhóm biến thể; tập dev 165 câu, tập test 0 câu. Loại câu: Có đáp án 144, Đáp án rỗng 21.
- dataset: eval/graph/mockb
- split: dev
- commit: 07a5d70
- llm_model: gpt-4o-mini
- Số lần gọi LLM (llm và auto dùng chung bộ nhớ đệm): 219.

Một câu đạt khi không mang nhãn lỗi nào. Đáp án chưa người duyệt khi review là claude-mock (Claude ghi) hoặc llm-generated (đường đi lấy mẫu từ graph, câu do LLM viết).

## Tổng quan

| Chế độ | Đạt | Tỉ lệ | Dev | Test | Nhóm đạt đủ mọi biến thể | p50 ms | p95 ms |
|---|---|---|---|---|---|---|---|
| pick | 78/165 | 47% | 78/165 | - | 11/55 | 1925.33 | 4396.78 |

p50, p95: thời gian cả câu hỏi (phân tích + tra node + Cypher). Câu có phản hồi LLM lấy từ bộ nhớ đệm không được tính; "-" là không còn câu nào để đo.

## Theo loại câu

|  | pick |
|---|---|
| Có đáp án | 65/144 |
| Đáp án rỗng | 13/21 |

## Theo kiểu biến thể

|  | pick |
|---|---|
| Có dấu | 27/55 |
| Diễn đạt khác | 32/55 |
| Không dấu | 19/55 |

## Theo số bước (câu có đáp án và đáp án rỗng)

|  | pick |
|---|---|
| 1 bước | 32/48 |
| 2 bước | 35/72 |
| 3 bước | 11/45 |

## Theo chiều cạnh

|  | pick |
|---|---|
| Đi xuôi | 25/33 |
| Xuôi và ngược | 46/117 |
| Đi ngược | 7/15 |

## Loại lỗi

Cột đầu: số câu mang nhãn đó (một câu có thể mang nhiều nhãn). Trong ngoặc: số câu lấy nhãn đó làm nhãn chính.

| Loại lỗi | pick |
|---|---|
| Không phân tích được câu hỏi | 28 (28) |
| Chọn nhầm node / không tìm thấy node | 0 (0) |
| Sai chuỗi quan hệ | 59 (59) |
| Sai câu hỏi thuộc tính | 0 (0) |
| Xử lý sai câu mơ hồ | 0 (0) |
| Ngoài phạm vi mà vẫn trả lời | 0 (0) |
| Thừa kết quả | 0 (0) |
| Thiếu kết quả | 0 (0) |

- pick: nhóm có biến thể đạt, biến thể không đạt (nhạy dấu hoặc cách diễn đạt): G002, G004, G008, G010, G011, G013, G015, G018, G021, G022, G033, G040, G042, G045, G053, G058, G059, G062, G063, G073, G075, G085, G088, G089, G090, G092, G094, G097, G107, G108

## Câu sai, chế độ pick (87)

| Mã | Tập | Câu hỏi | Nhãn | Chi tiết |
|---|---|---|---|---|
| G002-2 | dev | Hãy liệt kê những người tranh tài SEA Games 33. | no_plan | LLM trả kế hoạch không hợp lệ: bước 1 (S5: sự kiện tổ chức) đi từ Company/Organization, nh |
| G004-3 | dev | nhung nguoi tranh tai hoa hau hoan vu viet nam 2022 | wrong_chain | chuỗi `^hosts → hosts` thay vì `^participates_in` |
| G008-2 | dev | Hãy liệt kê những người giữ chức vụ tại Nhạc viện Thành phố Hồ Chí Minh. | wrong_chain | chuỗi `part_of → ^works_for` thay vì `^works_for` |
| G010-1 | dev | Cho biết những người đảm nhiệm tại Học viện Cảnh sát nhân dân. | wrong_chain | chuỗi `part_of → ^works_for` thay vì `^works_for` |
| G010-3 | dev | nhung nguoi phuc vu tai hoc vien canh sat nhan dan | wrong_chain | chuỗi `part_of → ^works_for` thay vì `^works_for` |
| G011-1 | dev | Cho biết công ty quản lý của Trường Tiểu học Vinschool Gardenia (Hà Nội). | wrong_chain | chuỗi `part_of → subsidiary_of` thay vì `part_of` |
| G011-3 | dev | cong ty me cua truong tieu hoc vinschool gardenia (ha noi) | wrong_chain | chuỗi `part_of → subsidiary_of` thay vì `part_of` |
| G013-2 | dev | Hãy liệt kê giải đấu của Bạch Ngọc Phương Judo. | no_plan | LLM trả kế hoạch không hợp lệ: bước đầu organizes cần node loại Company, Organization, như |
| G015-3 | dev | giai dau cua ha nhi (ballad) | no_plan | không liên quan tới graph |
| G018-1 | dev | Cho biết đơn vị thi đấu của Nguyễn Hải Yến (dancesport). | no_plan | LLM trả kế hoạch không hợp lệ: bước 3 (S6: đơn vị tổ chức sự kiện đó) đi từ Event, nhưng l |
| G021-1 | dev | Cho biết trung tâm học tập của NSND Đồng Quang Vinh. | wrong_chain | chuỗi `works_for` thay vì `studied_at` |
| G021-3 | dev | noi hoc tap cua nsnd dong quang vinh | wrong_chain | chuỗi `studied_at → part_of` thay vì `studied_at` |
| G022-1 | dev | Cho biết địa điểm học của Đào Lê Phương Hoa. | wrong_chain | chuỗi `` thay vì `studied_at` |
| G028-1 | dev | Cho biết những người thi đấu cho Bệnh viện Chợ Rẫy. | wrong_chain | chuỗi `^works_for` thay vì `^plays_for` |
| G028-2 | dev | Hãy liệt kê những người đại diện cho Bệnh viện Chợ Rẫy. | wrong_chain | chuỗi `^works_for` thay vì `^plays_for` |
| G028-3 | dev | nhung nguoi tham gia vao benh vien cho ray | wrong_chain | chuỗi `organizes → ^participates_in` thay vì `^plays_for` |
| G033-1 | dev | Cho biết giải đấu của những người đi thi SEA Games 32. | no_plan | LLM trả kế hoạch không hợp lệ: bước 2 (S5: sự kiện tổ chức) đi từ Company/Organization, nh |
| G033-3 | dev | cuoc tranh tai cua nhung nguoi tranh tai sea games 32 | wrong_chain | chuỗi `^participates_in` thay vì `^participates_in → participates_in` |
| G034-1 | dev | Cho biết cuộc thi của những người đi thi SEA Games 28. | no_plan | LLM trả kế hoạch không hợp lệ: bước 2 (S4: dự án chứa sự kiện đó) đi từ Event, nhưng lúc đ |
| G034-2 | dev | Hãy liệt kê cuộc tranh tài của những người tham dự SEA Games 28. | no_plan | LLM trả kế hoạch không hợp lệ: bước 2 (S5: sự kiện tổ chức) đi từ Company/Organization, nh |
| G034-3 | dev | giai dau cua nhung nguoi tranh tai sea games 28 | wrong_chain | chuỗi `^hosts → hosts` thay vì `^participates_in → participates_in` |
| G040-1 | dev | Cho biết nhóm thi đấu của những người đầu quân cho Hải Phòng FC. | no_plan | LLM trả kế hoạch không hợp lệ: bước 2 (S14: cầu thủ của đội đó) đi từ Organization, nhưng  |
| G040-3 | dev | doi thi dau cua nhung nguoi dai dien cho hai phong fc | wrong_chain | chuỗi `^plays_for` thay vì `^plays_for → plays_for` |
| G041-1 | dev | Cho biết đội tuyển của những người đại diện cho Thể Công – Viettel. | wrong_chain | chuỗi `^works_for → plays_for` thay vì `^plays_for → plays_for` |
| G041-2 | dev | Hãy liệt kê đội thi đấu của những người tham gia vào Thể Công – Viettel. | no_plan | LLM trả kế hoạch không hợp lệ: bước 2 (S5: sự kiện tổ chức) đi từ Company/Organization, nh |
| G041-3 | dev | don vi thi dau cua nhung nguoi gop mat trong the cong – viettel | wrong_chain | chuỗi `^works_for → owns` thay vì `^plays_for → plays_for` |
| G042-3 | dev | cuoc tranh tai cua nhung nguoi tiep nhan giao duc tai hoc vien am nhac quoc gia viet nam | no_plan | LLM trả kế hoạch không hợp lệ: bước 2 (S17: người từng học ở trường đó) đi từ School, nhưn |
| G045-1 | dev | Cho biết địa điểm học của những người tham gia học Đại học Khoa học Xã hội và Nhân văn. | wrong_chain | chuỗi `^studied_at → works_for` thay vì `^studied_at → studied_at` |
| G045-3 | dev | trung tam hoc tap cua nhung nguoi duoc dao tao tai dai hoc khoa hoc xa hoi va nhan van | no_plan | LLM trả kế hoạch không hợp lệ: bước 2 (S17: người từng học ở trường đó) đi từ School, nhưn |
| G050-1 | dev | Cho biết nơi làm việc của những người đảm nhiệm tại Đại học Khoa học Tự nhiên. | wrong_chain | chuỗi `^studied_at → works_for` thay vì `^works_for → works_for` |
| G050-2 | dev | Hãy liệt kê đơn vị công tác của những người làm việc cho Đại học Khoa học Tự nhiên. | wrong_chain | chuỗi `part_of → ^works_for → works_for` thay vì `^works_for → works_for` |
| G050-3 | dev | noi cong tac cua nhung nguoi phuc vu tai dai hoc khoa hoc tu nhien | wrong_chain | chuỗi `part_of → ^works_for` thay vì `^works_for → works_for` |
| G051-1 | dev | Cho biết đơn vị công tác của những người đảm nhiệm tại Đại học Yale. | wrong_chain | chuỗi `^studied_at → works_for` thay vì `^works_for → works_for` |
| G051-2 | dev | Hãy liệt kê nơi công tác của những người làm việc cho Đại học Yale. | wrong_chain | chuỗi `part_of → ^works_for → works_for` thay vì `^works_for → works_for` |
| G051-3 | dev | noi lam viec cua nhung nguoi phuc vu tai dai hoc yale | wrong_chain | chuỗi `part_of → ^works_for` thay vì `^works_for → works_for` |
| G053-3 | dev | nhung nguoi tham gia cuoc thi cua ho trong tuan | no_plan | LLM trả kế hoạch không hợp lệ: không có node nào tên "cuộc thi"; chép đúng tên riêng như t |
| G058-2 | dev | Hãy liệt kê những người phục vụ tại nhóm thi đấu của Bùi Tiến Dũng. | wrong_chain | chuỗi `plays_for → ^plays_for` thay vì `plays_for → ^works_for` |
| G058-3 | dev | nhung nguoi giu chuc vu tai doi tuyen cua bui tien dung | wrong_chain | chuỗi `plays_for → ^plays_for` thay vì `plays_for → ^works_for` |
| G059-2 | dev | Hãy liệt kê những người tham gia học trung tâm học tập của Trần Thanh Phương. | wrong_chain | chuỗi `works_for → ^studied_at` thay vì `studied_at → ^studied_at` |
| G062-1 | dev | Cho biết những người giữ chức vụ tại nơi đào tạo của Lê Thanh Tú (cờ vua). | wrong_chain | chuỗi `works_for → ^works_for` thay vì `studied_at → ^works_for` |
| G062-3 | dev | nhung nguoi lam viec cho truong hoc cua le thanh tu (co vua) | no_plan | LLM trả kế hoạch không hợp lệ: không có node nào tên "trường học của Lê Thành Từ"; chép đú |
| G063-3 | dev | nhung nguoi dam nhiem tai don vi so huu cua v-green | no_plan | LLM trả kế hoạch không hợp lệ: bước 2 (S21: người làm việc ở đó) đi từ Company/Organizatio |
| G065-1 | dev | Cho biết những người học tại nơi công tác của NSND Quốc Hưng. | wrong_chain | chuỗi `works_for → ^works_for → studied_at → ^studied_at` thay vì `works_for → ^studied_at` |
| G065-2 | dev | Hãy liệt kê những người theo học nơi làm việc của NSND Quốc Hưng. | wrong_chain | chuỗi `works_for → ^works_for` thay vì `works_for → ^studied_at` |
| G065-3 | dev | nhung nguoi tham gia hoc don vi cong tac cua nsnd quoc hung | wrong_chain | chuỗi `participates_in → ^participates_in` thay vì `works_for → ^studied_at` |
| G066-1 | dev | Cho biết những người tham gia học nơi công tác của NSND Thái Thị Liên (nghệ sĩ piano). | wrong_chain | chuỗi `works_for → ^works_for` thay vì `works_for → ^studied_at` |
| G066-2 | dev | Hãy liệt kê những người học tập tại nơi làm việc của NSND Thái Thị Liên (nghệ sĩ piano). | wrong_chain | chuỗi `works_for → ^works_for` thay vì `works_for → ^studied_at` |
| G066-3 | dev | nhung nguoi duoc dao tao tai don vi cong tac cua nsnd thai thi lien (nghe si piano) | wrong_chain | chuỗi `works_for → ^works_for` thay vì `works_for → ^studied_at` |
| G073-3 | dev | don vi cong tac cua nhung nguoi tham gia sea games 19 | no_plan | LLM trả kế hoạch không hợp lệ: bước 2 (S6: đơn vị tổ chức sự kiện đó) đi từ Event, nhưng l |
| G075-3 | dev | noi cong tac cua nhung nguoi tham gia hoa hau hoan vu viet nam 2022 | wrong_chain | chuỗi `^participates_in → owns` thay vì `^participates_in → works_for` |
| G076-1 | dev | Cho biết nơi đào tạo của những người giữ chức vụ tại Đại học Khoa học Xã hội và Nhân văn. | wrong_chain | chuỗi `part_of → ^works_for` thay vì `^works_for → studied_at` |
| G076-2 | dev | Hãy liệt kê nơi học tập của những người đảm nhiệm tại Đại học Khoa học Xã hội và Nhân văn. | wrong_chain | chuỗi `^studied_at` thay vì `^works_for → studied_at` |
| G076-3 | dev | truong hoc cua nhung nguoi lam viec cho dai hoc khoa hoc xa hoi va nhan van | wrong_chain | chuỗi `^works_for → works_for → part_of` thay vì `^works_for → studied_at` |
| G081-1 | dev | Cho biết những người tham gia học trung tâm học tập của những người tranh tài Sao Mai 2015. | no_plan | LLM trả kế hoạch không hợp lệ: bước 2 (S12: người tham gia sự kiện đó) đi từ Event, nhưng  |
| G081-2 | dev | Hãy liệt kê những người học tập tại nơi đào tạo của những người tham gia Sao Mai 2015. | wrong_chain | chuỗi `^participates_in → works_for → ^studied_at` thay vì `^participates_in → studied_at → ^studied_at` |
| G081-3 | dev | nhung nguoi duoc dao tao tai noi hoc tap cua nhung nguoi di thi sao mai 2015 | no_plan | LLM trả kế hoạch không hợp lệ: không có node nào tên "những người đi thi Sao Mai 2015"; ch |
| G084-1 | dev | Cho biết những người được đào tạo tại trung tâm học tập của những người tham gia học Học viện Âm nhạc Quốc gia Việt Nam. | no_plan | LLM trả kế hoạch không hợp lệ: bước 2 (S17: người từng học ở trường đó) đi từ School, nhưn |
| G084-2 | dev | Hãy liệt kê những người tiếp nhận giáo dục tại nơi đào tạo của những người học tập tại Học viện Âm nhạc Quốc gia Việt Nam. | wrong_chain | chuỗi `part_of → ^works_for` thay vì `^studied_at → studied_at → ^studied_at` |
| G084-3 | dev | nhung nguoi hoc o noi hoc tap cua nhung nguoi duoc dao tao tai hoc vien am nhac quoc gia viet nam | no_plan | LLM trả kế hoạch không hợp lệ: bước 2 (S17: người từng học ở trường đó) đi từ School, nhưn |
| G085-1 | dev | Cho biết những người giữ chức vụ tại đơn vị công tác của những người tiếp nhận giáo dục tại Đại học Kinh tế Quốc dân. | wrong_chain | chuỗi `part_of → ^works_for` thay vì `^studied_at → works_for → ^works_for` |
| G085-3 | dev | nhung nguoi lam viec cho noi lam viec cua nhung nguoi hoc tai dai hoc kinh te quoc dan | wrong_chain | chuỗi `^studied_at → works_for` thay vì `^studied_at → works_for → ^works_for` |
| G087-1 | dev | Cho biết nơi công tác của những người làm việc cho doanh nghiệp thuộc về Vingroup. | wrong_chain | chuỗi `subsidiary_of → ^works_for → works_for` thay vì `^subsidiary_of → ^works_for → works_for` |
| G087-2 | dev | Hãy liệt kê nơi làm việc của những người phục vụ tại công ty là thành viên Vingroup. | no_plan | LLM trả kế hoạch không hợp lệ: không có node nào tên "công ty là thành viên Vingroup"; ché |
| G087-3 | dev | don vi cong tac cua nhung nguoi giu chuc vu tai doanh nghiep duoc so huu boi vingroup | no_plan | LLM trả kế hoạch không hợp lệ: bước 2 (S21: người làm việc ở đó) đi từ Company/Organizatio |
| G088-1 | dev | Cho biết những người được đào tạo tại trung tâm học tập của những người phục vụ tại Nhà hát Ca múa nhạc Việt Nam. | wrong_chain | chuỗi `^works_for → owns → ^part_of → ^studied_at` thay vì `^works_for → studied_at → ^studied_at` |
| G088-3 | dev | nhung nguoi hoc o noi hoc tap cua nhung nguoi dam nhiem tai nha hat ca mua nhac viet nam | wrong_chain | chuỗi `^works_for → works_for → ^studied_at` thay vì `^works_for → studied_at → ^studied_at` |
| G089-1 | dev | Cho biết những người tiếp nhận giáo dục tại nơi đào tạo của những người làm việc cho Bệnh viện Bạch Mai. | wrong_chain | chuỗi `^works_for → works_for → ^studied_at` thay vì `^works_for → studied_at → ^studied_at` |
| G089-2 | dev | Hãy liệt kê những người học ở nơi học tập của những người phục vụ tại Bệnh viện Bạch Mai. | wrong_chain | chuỗi `^works_for → works_for → ^part_of → ^studied_at` thay vì `^works_for → studied_at → ^studied_at` |
| G090-1 | dev | Cho biết những người phục vụ tại địa điểm học của những người đảm nhiệm tại Nhà hát Ca múa nhạc Việt Nam. | no_plan | LLM trả kế hoạch không hợp lệ: bước 2 (S21: người làm việc ở đó) đi từ Company/Organizatio |
| G090-3 | dev | nhung nguoi dam nhiem tai trung tam hoc tap cua nhung nguoi phuc vu tai nha hat ca mua nhac viet nam | wrong_chain | chuỗi `^works_for → works_for → ^part_of → ^works_for` thay vì `^works_for → studied_at → ^works_for` |
| G092-2 | dev | Hãy liệt kê những người làm việc cho đơn vị công tác của những người giữ chức vụ tại Tập đoàn Điện lực Việt Nam. | wrong_chain | chuỗi `^works_for` thay vì `^works_for → works_for → ^works_for` |
| G094-1 | dev | Cho biết đội thi đấu của những người tranh tài cuộc thi của Zeref (Liên Quân - Saigon Phantom). | no_plan | LLM trả kế hoạch không hợp lệ: bước 3 (S13: đội hoặc câu lạc bộ thi đấu) đi từ Person, như |
| G094-3 | dev | nhom thi dau cua nhung nguoi di thi giai dau cua zeref (lien quan - saigon phantom) | no_plan | LLM trả kế hoạch không hợp lệ: bước 3 (S12: người tham gia sự kiện đó) đi từ Event, nhưng  |
| G097-2 | dev | Hãy liệt kê đội tuyển của những người thi đấu cho đơn vị thi đấu của Khuất Văn Khang. | wrong_chain | chuỗi `participates_in → ^organizes → ^plays_for → plays_for` thay vì `plays_for → ^plays_for → plays_for` |
| G097-3 | dev | doi thi dau cua nhung nguoi dai dien cho nhom thi dau cua khuat van khang | no_plan | LLM trả kế hoạch không hợp lệ: bước đầu ^plays_for cần node loại Organization, nhưng thực  |
| G101-1 | dev | Cho biết đơn vị thi đấu của những người giữ chức vụ tại đội tuyển của Khuất Văn Khang. | wrong_chain | chuỗi `plays_for → ^works_for → owns` thay vì `plays_for → ^works_for → plays_for` |
| G101-2 | dev | Hãy liệt kê nhóm thi đấu của những người đảm nhiệm tại đội thi đấu của Khuất Văn Khang. | wrong_chain | chuỗi `plays_for → ^plays_for → plays_for` thay vì `plays_for → ^works_for → plays_for` |
| G101-3 | dev | doi tuyen cua nhung nguoi lam viec cho don vi thi dau cua khuat van khang | no_plan | LLM trả kế hoạch không hợp lệ: bước đầu ^plays_for cần node loại Organization, nhưng thực  |
| G104-1 | dev | Cho biết trường đào tạo của những người học tập tại đơn vị công tác của NSND Trung Kiên (thanh nhạc/opera). | wrong_chain | chuỗi `works_for → ^part_of` thay vì `works_for → ^studied_at → studied_at` |
| G104-2 | dev | Hãy liệt kê trung tâm học tập của những người được đào tạo tại nơi công tác của NSND Trung Kiên (thanh nhạc/opera). | wrong_chain | chuỗi `works_for → ^works_for → studied_at` thay vì `works_for → ^studied_at → studied_at` |
| G104-3 | dev | noi dao tao cua nhung nguoi tiep nhan giao duc tai noi lam viec cua nsnd trung kien (thanh nhac/opera) | wrong_chain | chuỗi `works_for → ^works_for → studied_at` thay vì `works_for → ^studied_at → studied_at` |
| G105-1 | dev | Cho biết nơi làm việc của những người tham gia học đơn vị công tác của Bùi Hiền (nhà ngôn ngữ). | wrong_chain | chuỗi `participates_in → ^participates_in → works_for` thay vì `works_for → ^studied_at → works_for` |
| G105-2 | dev | Hãy liệt kê đơn vị công tác của những người học tập tại nơi công tác của Bùi Hiền (nhà ngôn ngữ). | no_plan | LLM trả kế hoạch không hợp lệ: bước 3 (S17: người từng học ở trường đó) đi từ School, nhưn |
| G105-3 | dev | noi cong tac cua nhung nguoi duoc dao tao tai noi lam viec cua bui hien (nha ngon ngu) | wrong_chain | chuỗi `works_for → ^works_for → owns` thay vì `works_for → ^studied_at → works_for` |
| G107-2 | dev | Hãy liệt kê nơi làm việc của những người giữ chức vụ tại đơn vị công tác của Trương Đình Anh. | wrong_chain | chuỗi `owns → ^works_for` thay vì `works_for → ^works_for → works_for` |
| G107-3 | dev | don vi cong tac cua nhung nguoi dam nhiem tai noi cong tac cua truong dinh anh | no_plan | LLM trả kế hoạch không hợp lệ: bước đầu part_of cần node loại School, nhưng thực thể là Pe |
| G108-3 | dev | noi lam viec cua nhung nguoi giu chuc vu tai don vi cong tac cua nguyen quoc khanh - ceo garena viet nam | wrong_chain | chuỗi `works_for → ^works_for` thay vì `works_for → ^works_for → works_for` |

