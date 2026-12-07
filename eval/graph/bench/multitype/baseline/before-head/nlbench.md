# Báo cáo baseline hỏi đáp tiếng Việt

108 câu, 54 nhóm biến thể; tập dev 0 câu, tập test 0 câu, tập fresh 108 câu. Loại câu: Có đáp án 108.
- dataset: data
- split: fresh
- selector: semantic
- commit:
- llm_model: gpt-4o-mini
- Số lần gọi LLM (llm và auto dùng chung bộ nhớ đệm): 231.

Một câu đạt khi không mang nhãn lỗi nào. Đáp án chưa người duyệt khi review là claude-mock (Claude ghi) hoặc llm-generated (đường đi lấy mẫu từ graph, câu do LLM viết).

## Tổng quan

| Chế độ | Đạt | Tỉ lệ | Dev | Test | Fresh | Nhóm đạt đủ mọi biến thể | p50 ms | p95 ms |
|---|---|---|---|---|---|---|---|---|
| rules | 25/108 | 23% | - | - | 25/108 | 10/54 | 18.79 | 49.05 |
| llm | 75/108 | 69% | - | - | 75/108 | 34/54 | 1332.62 | 2810.72 |
| auto | 63/108 | 58% | - | - | 63/108 | 28/54 | 14.62 | 22.71 |
| pick | 81/108 | 75% | - | - | 81/108 | 36/54 | 1424.98 | 2730.46 |

p50, p95: thời gian cả câu hỏi (phân tích + tra node + Cypher). Câu có phản hồi LLM lấy từ bộ nhớ đệm không được tính; "-" là không còn câu nào để đo.

## Theo loại câu

|  | rules | llm | auto | pick |
|---|---|---|---|---|
| Có đáp án | 25/108 | 75/108 | 63/108 | 81/108 |

## Theo kiểu biến thể

|  | rules | llm | auto | pick |
|---|---|---|---|---|
| Có dấu | 15/54 | 39/54 | 33/54 | 43/54 |
| Không dấu | 10/54 | 36/54 | 30/54 | 38/54 |

## Theo số bước (câu có đáp án và đáp án rỗng)

|  | rules | llm | auto | pick |
|---|---|---|---|---|
| 1 bước | 25/100 | 69/100 | 61/100 | 74/100 |
| 2 bước | 0/8 | 6/8 | 2/8 | 7/8 |

## Theo chiều cạnh

|  | rules | llm | auto | pick |
|---|---|---|---|---|
| Đi xuôi | 19/64 | 39/64 | 32/64 | 44/64 |
| Xuôi và ngược | 0/4 | 3/4 | 2/4 | 4/4 |
| Đi ngược | 6/40 | 33/40 | 29/40 | 33/40 |

## Loại lỗi

Cột đầu: số câu mang nhãn đó (một câu có thể mang nhiều nhãn). Trong ngoặc: số câu lấy nhãn đó làm nhãn chính.

| Loại lỗi | rules | llm | auto | pick |
|---|---|---|---|---|
| Không phân tích được câu hỏi | 61 (61) | 4 (4) | 2 (2) | 2 (2) |
| Chọn nhầm node / không tìm thấy node | 1 (1) | 0 (0) | 1 (1) | 0 (0) |
| Sai chuỗi quan hệ | 22 (21) | 27 (27) | 42 (41) | 25 (25) |
| Sai bộ lọc theo chức vụ / thành tích / vị trí / giới tính | 0 (0) | 2 (2) | 1 (1) | 0 (0) |
| Sai câu hỏi thuộc tính | 0 (0) | 0 (0) | 0 (0) | 0 (0) |
| Xử lý sai câu mơ hồ | 0 (0) | 0 (0) | 0 (0) | 0 (0) |
| Ngoài phạm vi mà vẫn trả lời | 0 (0) | 0 (0) | 0 (0) | 0 (0) |
| Thừa kết quả | 0 (0) | 0 (0) | 0 (0) | 0 (0) |
| Thiếu kết quả | 0 (0) | 0 (0) | 0 (0) | 0 (0) |

auto hỏi LLM 63/108 câu: những câu luật không nhận ra (không có thực thể, hoặc không rõ quan hệ hay thuộc tính). Luật nhận ra rồi thì không hỏi LLM, kể cả khi chuỗi luật chọn sai.

- rules: nhóm có biến thể đạt, biến thể không đạt (nhạy dấu hoặc cách diễn đạt): M035, M047, M048, M049, M050
- llm: nhóm có biến thể đạt, biến thể không đạt (nhạy dấu hoặc cách diễn đạt): M018, M023, M026, M042, M047, M052, M055
- auto: nhóm có biến thể đạt, biến thể không đạt (nhạy dấu hoặc cách diễn đạt): M004, M009, M018, M023, M042, M045, M048
- pick: nhóm có biến thể đạt, biến thể không đạt (nhạy dấu hoặc cách diễn đạt): M020, M021, M027, M034, M041, M042, M046, M048, M052

## Câu sai, chế độ rules (83)

| Mã | Tập | Câu hỏi | Nhãn | Chi tiết |
|---|---|---|---|---|
| M001-1 | fresh | Phan Hạp sinh ra ở đâu? | wrong_chain | chuỗi `` thay vì `born_in` |
| M001-2 | fresh | phan hap sinh ra o dau? | wrong_chain | chuỗi `` thay vì `born_in` |
| M002-1 | fresh | Nơi Đặng Thị Lệ Hằng ra đời là gì? | wrong_chain | chuỗi `` thay vì `born_in` |
| M002-2 | fresh | noi dang thi le hang ra doi la gi? | wrong_chain | chuỗi `` thay vì `born_in` |
| M003-1 | fresh | Những người nào sinh ra ở nơi làng Ráng? | wrong_chain | chuỗi `` thay vì `^born_in` |
| M003-2 | fresh | nhung nguoi nao sinh ra o noi lang rang? | wrong_chain | chuỗi `` thay vì `^born_in` |
| M004-1 | fresh | Ai là những người được sinh ra tại địa điểm Bằng Xá? | no_plan | câu hỏi nêu từ hai thực thể ("Bằng Xá" và "địa"); chuỗi quan hệ chỉ đi từ một node |
| M004-2 | fresh | ai la nhung nguoi duoc sinh ra tai dia diem bang xa? | wrong_chain | chuỗi `` thay vì `^born_in` |
| M005-1 | fresh | Hoàng Anh Minh hiện đang sống ở đâu? | no_plan | không nhận ra câu hỏi cần quan hệ nào hay thuộc tính nào của thực thể |
| M005-2 | fresh | hoang anh minh hien dang song o dau? | no_plan | không nhận ra câu hỏi cần quan hệ nào hay thuộc tính nào của thực thể |
| M006-1 | fresh | Nơi ở hiện tại của Young Pilot là gì? | wrong_chain | chuỗi `` thay vì `lives_in` |
| M006-2 | fresh | noi o hien tai cua young pilot la gi? | wrong_chain | chuỗi `` thay vì `lives_in` |
| M007-1 | fresh | Những người nào sống ở nơi chợ Hàng Bè? | no_plan | không nhận ra câu hỏi cần quan hệ nào hay thuộc tính nào của thực thể |
| M007-2 | fresh | nhung nguoi nao song o noi cho hang be? | no_plan | không nhận ra câu hỏi cần quan hệ nào hay thuộc tính nào của thực thể |
| M008-1 | fresh | Ai đang cư trú tại địa điểm Quận 4 TP HCM? | no_plan | câu hỏi nêu từ hai thực thể ("Quận 4 TP HCM" và "địa"); chuỗi quan hệ chỉ đi từ một node |
| M008-2 | fresh | ai dang cu tru tai dia diem quan 4 tp hcm? | no_plan | không nhận ra câu hỏi cần quan hệ nào hay thuộc tính nào của thực thể |
| M009-1 | fresh | Trường Cao đẳng Phát thanh - Truyền hình I ở đâu vậy? | wrong_chain | chuỗi `` thay vì `located_in` |
| M009-2 | fresh | truong cao dang phat thanh - truyen hinh i o dau vay? | no_plan | không nhận ra câu hỏi cần quan hệ nào hay thuộc tính nào của thực thể |
| M010-1 | fresh | Địa chỉ của Trường Trung học phổ thông Trần Hưng Đạo là gì? | wrong_chain | chuỗi `` thay vì `located_in` |
| M010-2 | fresh | dia chi cua truong trung hoc pho thong tran hung dao la gi? | no_plan | "chi của ..." chưa rõ là quan hệ nào trong graph (cha mẹ, con, vợ chồng, anh chị em ruột,  |
| M011-1 | fresh | Những tổ chức nào nằm trong số 10 Hồ Xuân Hương? | no_plan | cụm từ quan hệ trong câu không ghép được thành chuỗi hợp lệ: bước đầu same_group_as cần no |
| M011-2 | fresh | nhung to chuc nao nam trong so 10 ho xuan huong? | no_plan | câu hỏi nêu từ hai thực thể ("so 10 ho xuan huong" và "nam"); chuỗi quan hệ chỉ đi từ một  |
| M012-1 | fresh | Có những địa điểm nào ở trong phường Long Bình Tân? | no_plan | câu hỏi nêu từ hai thực thể ("phường Long Bình Tân" và "địa"); chuỗi quan hệ chỉ đi từ một |
| M012-2 | fresh | co nhung dia diem nao o trong phuong long binh tan? | no_plan | không nhận ra câu hỏi cần quan hệ nào hay thuộc tính nào của thực thể |
| M013-1 | fresh | Hải Đức thuộc tổ chức nào? | no_plan | câu hỏi gộp hai quan hệ khác nhau ("thuộc", "tổ chức"); chuỗi quan hệ chỉ đi một đường, hã |
| M013-2 | fresh | hai duc thuoc to chuc nao? | no_plan | câu hỏi gộp hai quan hệ khác nhau ("thuoc", "to chuc"); chuỗi quan hệ chỉ đi một đường, hã |
| M014-1 | fresh | Lê Trung Tường là thành viên của những tổ chức nào? | no_plan | cụm từ quan hệ trong câu không ghép được thành chuỗi hợp lệ: quan hệ chưa khai báo trong o |
| M014-2 | fresh | le trung tuong la thanh vien cua nhung to chuc nao? | no_plan | cụm từ quan hệ trong câu không ghép được thành chuỗi hợp lệ: quan hệ chưa khai báo trong o |
| M015-1 | fresh | Thành viên của tổ chức câu lạc bộ Hà Nội II là ai? | no_plan | câu hỏi nêu từ hai thực thể ("câu lạc bộ Hà Nội II" và "Thành"); chuỗi quan hệ chỉ đi từ m |
| M015-2 | fresh | thanh vien cua to chuc cau lac bo ha noi ii la ai? | no_plan | câu hỏi nêu từ hai thực thể ("cau lac bo ha noi ii" và "thanh"); chuỗi quan hệ chỉ đi từ m |
| M016-1 | fresh | Ai là những người trong tổ chức Đại học York? | no_plan | cụm từ quan hệ trong câu không ghép được thành chuỗi hợp lệ: bước đầu same_group_as cần no |
| M016-2 | fresh | ai la nhung nguoi trong to chuc dai hoc york? | no_plan | cụm từ quan hệ trong câu không ghép được thành chuỗi hợp lệ: bước đầu same_group_as cần no |
| M017-1 | fresh | DuongK làm việc cho tổ chức nào? | no_plan | cụm từ quan hệ trong câu không ghép được thành chuỗi hợp lệ: bước đầu ^works_for cần node  |
| M017-2 | fresh | duongk lam viec cho to chuc nao? | no_plan | cụm từ quan hệ trong câu không ghép được thành chuỗi hợp lệ: bước đầu ^works_for cần node  |
| M018-1 | fresh | Trần Trường Giang thuộc về cơ quan nào? | no_plan | cụm từ quan hệ trong câu không ghép được thành chuỗi hợp lệ: bước đầu ^subsidiary_of cần n |
| M018-2 | fresh | tran truong giang thuoc ve co quan nao? | no_plan | cụm từ quan hệ trong câu không ghép được thành chuỗi hợp lệ: quan hệ chưa khai báo trong o |
| M019-1 | fresh | Ai đang làm việc cho tổ chức Tập đoàn Sun Group? | no_plan | cụm từ quan hệ trong câu không ghép được thành chuỗi hợp lệ: bước đầu same_group_as cần no |
| M019-2 | fresh | ai dang lam viec cho to chuc tap doan sun group? | no_plan | cụm từ quan hệ trong câu không ghép được thành chuỗi hợp lệ: bước đầu same_group_as cần no |
| M020-1 | fresh | Người nào được tuyển dụng bởi tổ chức Công ty Tài chính Dầu khí? | no_plan | câu hỏi nêu từ hai thực thể ("Công ty Tài chính Dầu khí" và "tuyển dụng"); chuỗi quan hệ c |
| M020-2 | fresh | nguoi nao duoc tuyen dung boi to chuc cong ty tai chinh dau khi? | no_plan | câu hỏi nêu từ hai thực thể ("cong ty tai chinh dau khi" và "dung"); chuỗi quan hệ chỉ đi  |
| M022-1 | fresh | Các tổ chức nào mà Lương Quỳnh Thư làm chủ? | no_plan | câu hỏi nêu từ hai thực thể ("Lương Quỳnh Thư" và "chủ"); chuỗi quan hệ chỉ đi từ một node |
| M022-2 | fresh | cac to chuc nao ma luong quynh thu lam chu? | no_plan | câu hỏi nêu từ hai thực thể ("luong quynh thu" và "lam"); chuỗi quan hệ chỉ đi từ một node |
| M023-1 | fresh | Ai là người sở hữu tổ chức Công ty Cổ phần Vĩnh Hoàn? | no_plan | câu hỏi gộp hai quan hệ khác nhau ("sở hữu", "tổ chức"); chuỗi quan hệ chỉ đi một đường, h |
| M023-2 | fresh | ai la nguoi so huu to chuc cong ty co phan vinh hoan? | no_plan | câu hỏi gộp hai quan hệ khác nhau ("so huu", "to chuc"); chuỗi quan hệ chỉ đi một đường, h |
| M024-1 | fresh | Tổ chức Saiga Films thuộc về ai? | no_plan | cụm từ quan hệ trong câu không ghép được thành chuỗi hợp lệ: quan hệ chưa khai báo trong o |
| M024-2 | fresh | to chuc saiga films thuoc ve ai? | no_plan | cụm từ quan hệ trong câu không ghép được thành chuỗi hợp lệ: quan hệ chưa khai báo trong o |
| M028-1 | fresh | Ai là người mà Lê Văn Tĩnh đã huấn luyện? | no_plan | không nhận ra câu hỏi cần quan hệ nào hay thuộc tính nào của thực thể |
| M028-2 | fresh | ai la nguoi ma le van tinh da huan luyen? | no_plan | không nhận ra câu hỏi cần quan hệ nào hay thuộc tính nào của thực thể |
| M030-1 | fresh | Chúa Sãi được ai huấn luyện? | no_plan | không nhận ra câu hỏi cần quan hệ nào hay thuộc tính nào của thực thể |
| M030-2 | fresh | chua sai duoc ai huan luyen? | no_plan | không nhận ra câu hỏi cần quan hệ nào hay thuộc tính nào của thực thể |
| M031-1 | fresh | Ai là người phục vụ dưới quyền của Chúa Nguyễn? | no_plan | câu hỏi nêu từ hai thực thể ("Chúa Nguyễn" và "vụ"); chuỗi quan hệ chỉ đi từ một node |
| M031-2 | fresh | ai la nguoi phuc vu duoi quyen cua chua nguyen? | no_plan | câu hỏi nêu từ hai thực thể ("chua nguyen" và "phuc"); chuỗi quan hệ chỉ đi từ một node |
| M032-1 | fresh | Những ai làm việc dưới sự chỉ huy của Lã thái hậu? | wrong_chain | chuỗi `^superior_of → works_for` thay vì `superior_of` |
| M032-2 | fresh | nhung ai lam viec duoi su chi huy cua la thai hau? | wrong_chain | chuỗi `^superior_of → works_for` thay vì `superior_of` |
| M033-1 | fresh | Vũ Hoán phục vụ dưới ai? | no_plan | câu hỏi nêu từ hai thực thể ("Vũ Hoán" và "vụ"); chuỗi quan hệ chỉ đi từ một node |
| M033-2 | fresh | vu hoan phuc vu duoi ai? | no_plan | câu hỏi nêu từ hai thực thể ("vu hoan" và "phuc"); chuỗi quan hệ chỉ đi từ một node |
| M034-1 | fresh | Ai là người mà Đặng Lộ phục vụ? | no_plan | câu hỏi nêu từ hai thực thể ("Đặng Lộ" và "vụ"); chuỗi quan hệ chỉ đi từ một node |
| M034-2 | fresh | ai la nguoi ma dang lo phuc vu? | no_plan | câu hỏi nêu từ hai thực thể ("dang lo" và "phuc"); chuỗi quan hệ chỉ đi từ một node |
| M035-2 | fresh | jaya simhavarman ii ke nhiem ai trong vi tri nay? | no_plan | câu hỏi nêu từ hai thực thể ("jaya simhavarman ii" và "vi"); chuỗi quan hệ chỉ đi từ một n |
| M036-1 | fresh | Ai là người mà Nguyễn Phúc Dung đã tiếp quản vị trí từ trước? | no_plan | câu hỏi nêu từ hai thực thể ("Nguyễn Phúc Dung" và "từ"); chuỗi quan hệ chỉ đi từ một node |
| M036-2 | fresh | ai la nguoi ma nguyen phuc dung da tiep quan vi tri tu truoc? | no_plan | câu hỏi nêu từ hai thực thể ("nguyen phuc dung" và "vi"); chuỗi quan hệ chỉ đi từ một node |
| M041-1 | fresh | Ai đã từng đấu với Hayakawa Ren? | no_plan | không nhận ra câu hỏi cần quan hệ nào hay thuộc tính nào của thực thể |
| M041-2 | fresh | ai da tung dau voi hayakawa ren? | no_plan | không nhận ra câu hỏi cần quan hệ nào hay thuộc tính nào của thực thể |
| M042-1 | fresh | Những ai đã thi đấu với Vương Thông? | no_plan | cụm từ quan hệ trong câu không ghép được thành chuỗi hợp lệ: quan hệ chưa khai báo trong o |
| M042-2 | fresh | nhung ai da thi dau voi vuong thong? | no_plan | cụm từ quan hệ trong câu không ghép được thành chuỗi hợp lệ: quan hệ chưa khai báo trong o |
| M043-1 | fresh | Diễn viên Băng Di đã đóng những nhân vật nào? | no_plan | không nhận ra câu hỏi cần quan hệ nào hay thuộc tính nào của thực thể |
| M043-2 | fresh | dien vien bang di da dong nhung nhan vat nao? | no_plan | không nhận ra câu hỏi cần quan hệ nào hay thuộc tính nào của thực thể |
| M044-1 | fresh | Các nhân vật mà diễn viên Hà Phạm Thăng Long từng thể hiện là gì? | wrong_chain | chuỗi `performs_work_of` thay vì `portrays` |
| M044-2 | fresh | cac nhan vat ma dien vien ha pham thang long tung the hien la gi? | wrong_chain | chuỗi `performs_work_of` thay vì `portrays` |
| M045-1 | fresh | Diễn viên nào đã đóng vai Khuê? | no_plan | câu hỏi nêu từ hai thực thể ("viên" và "Khuê"); chuỗi quan hệ chỉ đi từ một node |
| M045-2 | fresh | dien vien nao da dong vai khue? | wrong_node, wrong_chain | Chọn nhầm node / không tìm thấy node; chuỗi `portrays` thay vì `^portrays` |
| M047-2 | fresh | ca si cao viet bach da bieu dien tac pham cua ai? | no_plan | câu hỏi nêu từ hai thực thể ("cao viet bach" và "si"); chuỗi quan hệ chỉ đi từ một node |
| M048-2 | fresh | nhung tac pham cua ai duoc ca si hoang chi bao the hien? | no_plan | câu hỏi nêu từ hai thực thể ("hoang chi bao" và "si"); chuỗi quan hệ chỉ đi từ một node |
| M049-2 | fresh | ai la nguoi da the hien cac tac pham cua tac gia duong thu? | no_plan | câu hỏi nêu từ hai thực thể ("duong thu" và "gia"); chuỗi quan hệ chỉ đi từ một node |
| M050-2 | fresh | nhung ai da trinh dien cac tac pham cua tac gia loi vu? | no_plan | câu hỏi nêu từ hai thực thể ("loi vu" và "gia"); chuỗi quan hệ chỉ đi từ một node |
| M051-1 | fresh | Trọng Đài kết hôn với ai và nơi sinh của người đó là ở đâu? | wrong_chain | chuỗi `spouse_of` thay vì `spouse_of → born_in` |
| M051-2 | fresh | trong dai ket hon voi ai va noi sinh cua nguoi do la o dau? | wrong_chain | chuỗi `spouse_of` thay vì `spouse_of → born_in` |
| M052-1 | fresh | Chiêu Thánh công lấy vợ/chồng ở đâu, nơi sinh của người đó là gì? | wrong_chain | chuỗi `spouse_of` thay vì `spouse_of → born_in` |
| M052-2 | fresh | chieu thanh cong lay vo/chong o dau, noi sinh cua nguoi do la gi? | wrong_chain | chuỗi `spouse_of` thay vì `spouse_of → born_in` |
| M055-1 | fresh | Những người nào có cùng nơi sinh với Liên Bạt? | wrong_chain | chuỗi `works_for → ^works_for` thay vì `born_in → ^born_in` |
| M055-2 | fresh | nhung nguoi nao co cung noi sinh voi lien bat? | wrong_chain | chuỗi `works_for → ^works_for` thay vì `born_in → ^born_in` |
| M056-1 | fresh | Ai là những người sinh ra cùng nơi với Trần Khánh Hội? | no_plan | câu hỏi nêu từ hai thực thể ("Trần Khánh Hội" và "sinh"); chuỗi quan hệ chỉ đi từ một node |
| M056-2 | fresh | ai la nhung nguoi sinh ra cung noi voi tran khanh hoi? | no_plan | câu hỏi nêu từ hai thực thể ("tran khanh hoi" và "sinh"); chuỗi quan hệ chỉ đi từ một node |

## Câu sai, chế độ llm (33)

| Mã | Tập | Câu hỏi | Nhãn | Chi tiết |
|---|---|---|---|---|
| M010-1 | fresh | Địa chỉ của Trường Trung học phổ thông Trần Hưng Đạo là gì? | wrong_chain | chuỗi `` thay vì `located_in` |
| M010-2 | fresh | dia chi cua truong trung hoc pho thong tran hung dao la gi? | wrong_chain | chuỗi `` thay vì `located_in` |
| M011-1 | fresh | Những tổ chức nào nằm trong số 10 Hồ Xuân Hương? | wrong_chain | chuỗi `located_in` thay vì `^located_in` |
| M011-2 | fresh | nhung to chuc nao nam trong so 10 ho xuan huong? | wrong_chain | chuỗi `located_in` thay vì `^located_in` |
| M012-1 | fresh | Có những địa điểm nào ở trong phường Long Bình Tân? | wrong_chain | chuỗi `located_in` thay vì `^located_in` |
| M012-2 | fresh | co nhung dia diem nao o trong phuong long binh tan? | wrong_chain | chuỗi `located_in` thay vì `^located_in` |
| M013-1 | fresh | Hải Đức thuộc tổ chức nào? | wrong_chain | chuỗi `works_for` thay vì `member_of` |
| M013-2 | fresh | hai duc thuoc to chuc nao? | wrong_chain | chuỗi `works_for` thay vì `member_of` |
| M018-1 | fresh | Trần Trường Giang thuộc về cơ quan nào? | wrong_chain | chuỗi `member_of` thay vì `works_for` |
| M022-1 | fresh | Các tổ chức nào mà Lương Quỳnh Thư làm chủ? | no_plan | LLM trả kế hoạch không hợp lệ: chuỗi sai kiểu: trước bước 2 (^owns) không còn loại node nà |
| M022-2 | fresh | cac to chuc nao ma luong quynh thu lam chu? | no_plan | LLM trả kế hoạch không hợp lệ: bước đầu ^member_of cần node loại Organization, nhưng thực  |
| M023-2 | fresh | ai la nguoi so huu to chuc cong ty co phan vinh hoan? | wrong_filter | bộ lọc role=người sở hữu@1 thay vì không lọc |
| M024-1 | fresh | Tổ chức Saiga Films thuộc về ai? | wrong_chain | chuỗi `^member_of` thay vì `^owns` |
| M024-2 | fresh | to chuc saiga films thuoc ve ai? | wrong_chain | chuỗi `^works_for` thay vì `^owns` |
| M026-2 | fresh | ai la vo/chong cua vo nguyen giap? | wrong_filter | bộ lọc không lọc thay vì không lọc |
| M028-1 | fresh | Ai là người mà Lê Văn Tĩnh đã huấn luyện? | wrong_chain | chuỗi `^mentor_of` thay vì `mentor_of` |
| M028-2 | fresh | ai la nguoi ma le van tinh da huan luyen? | wrong_chain | chuỗi `^mentor_of` thay vì `mentor_of` |
| M031-1 | fresh | Ai là người phục vụ dưới quyền của Chúa Nguyễn? | wrong_chain | chuỗi `^superior_of` thay vì `superior_of` |
| M031-2 | fresh | ai la nguoi phuc vu duoi quyen cua chua nguyen? | wrong_chain | chuỗi `^superior_of` thay vì `superior_of` |
| M032-1 | fresh | Những ai làm việc dưới sự chỉ huy của Lã thái hậu? | wrong_chain | chuỗi `^superior_of` thay vì `superior_of` |
| M032-2 | fresh | nhung ai lam viec duoi su chi huy cua la thai hau? | wrong_chain | chuỗi `^superior_of` thay vì `superior_of` |
| M036-1 | fresh | Ai là người mà Nguyễn Phúc Dung đã tiếp quản vị trí từ trước? | wrong_chain | chuỗi `^successor_of` thay vì `successor_of` |
| M036-2 | fresh | ai la nguoi ma nguyen phuc dung da tiep quan vi tri tu truoc? | wrong_chain | chuỗi `^successor_of` thay vì `successor_of` |
| M037-1 | fresh | Ai đã làm việc cùng với Jaykii trong một hoạt động nào đó? | wrong_chain | chuỗi `co_involved_with` thay vì `collaborates_with` |
| M037-2 | fresh | ai da lam viec cung voi jaykii trong mot hoat dong nao do? | wrong_chain | chuỗi `co_involved_with` thay vì `collaborates_with` |
| M042-2 | fresh | nhung ai da thi dau voi vuong thong? | wrong_chain | chuỗi `co_involved_with` thay vì `confronts` |
| M044-1 | fresh | Các nhân vật mà diễn viên Hà Phạm Thăng Long từng thể hiện là gì? | wrong_chain | chuỗi `performs_work_of` thay vì `portrays` |
| M044-2 | fresh | cac nhan vat ma dien vien ha pham thang long tung the hien la gi? | wrong_chain | chuỗi `^performs_work_of` thay vì `portrays` |
| M047-1 | fresh | Ca sĩ Cao Việt Bách đã biểu diễn tác phẩm của ai? | wrong_chain | chuỗi `^performs_work_of` thay vì `performs_work_of` |
| M048-1 | fresh | Những tác phẩm của ai được ca sĩ Hoàng Chí Bảo thể hiện? | wrong_chain | chuỗi `^performs_work_of` thay vì `performs_work_of` |
| M048-2 | fresh | nhung tac pham cua ai duoc ca si hoang chi bao the hien? | wrong_chain | chuỗi `^performs_work_of` thay vì `performs_work_of` |
| M052-2 | fresh | chieu thanh cong lay vo/chong o dau, noi sinh cua nguoi do la gi? | no_plan | LLM trả kế hoạch không hợp lệ: chuỗi sai kiểu: trước bước 2 (^lives_in) không còn loại nod |
| M055-2 | fresh | nhung nguoi nao co cung noi sinh voi lien bat? | no_plan | LLM trả kế hoạch không hợp lệ: chuỗi sai kiểu: trước bước 2 (^parent_of) không còn loại no |

## Câu sai, chế độ auto (45)

| Mã | Tập | Câu hỏi | Nhãn | Chi tiết |
|---|---|---|---|---|
| M001-1 | fresh | Phan Hạp sinh ra ở đâu? | wrong_chain | chuỗi `` thay vì `born_in` |
| M001-2 | fresh | phan hap sinh ra o dau? | wrong_chain | chuỗi `` thay vì `born_in` |
| M002-1 | fresh | Nơi Đặng Thị Lệ Hằng ra đời là gì? | wrong_chain | chuỗi `` thay vì `born_in` |
| M002-2 | fresh | noi dang thi le hang ra doi la gi? | wrong_chain | chuỗi `` thay vì `born_in` |
| M003-1 | fresh | Những người nào sinh ra ở nơi làng Ráng? | wrong_chain | chuỗi `` thay vì `^born_in` |
| M003-2 | fresh | nhung nguoi nao sinh ra o noi lang rang? | wrong_chain | chuỗi `` thay vì `^born_in` |
| M004-2 | fresh | ai la nhung nguoi duoc sinh ra tai dia diem bang xa? | wrong_chain | chuỗi `` thay vì `^born_in` |
| M006-1 | fresh | Nơi ở hiện tại của Young Pilot là gì? | wrong_chain | chuỗi `` thay vì `lives_in` |
| M006-2 | fresh | noi o hien tai cua young pilot la gi? | wrong_chain | chuỗi `` thay vì `lives_in` |
| M009-1 | fresh | Trường Cao đẳng Phát thanh - Truyền hình I ở đâu vậy? | wrong_chain | chuỗi `` thay vì `located_in` |
| M010-1 | fresh | Địa chỉ của Trường Trung học phổ thông Trần Hưng Đạo là gì? | wrong_chain | chuỗi `` thay vì `located_in` |
| M010-2 | fresh | dia chi cua truong trung hoc pho thong tran hung dao la gi? | wrong_chain | chuỗi `` thay vì `located_in` |
| M011-1 | fresh | Những tổ chức nào nằm trong số 10 Hồ Xuân Hương? | wrong_chain | chuỗi `located_in` thay vì `^located_in` |
| M011-2 | fresh | nhung to chuc nao nam trong so 10 ho xuan huong? | wrong_chain | chuỗi `located_in` thay vì `^located_in` |
| M012-1 | fresh | Có những địa điểm nào ở trong phường Long Bình Tân? | wrong_chain | chuỗi `located_in` thay vì `^located_in` |
| M012-2 | fresh | co nhung dia diem nao o trong phuong long binh tan? | wrong_chain | chuỗi `located_in` thay vì `^located_in` |
| M013-1 | fresh | Hải Đức thuộc tổ chức nào? | wrong_chain | chuỗi `works_for` thay vì `member_of` |
| M013-2 | fresh | hai duc thuoc to chuc nao? | wrong_chain | chuỗi `works_for` thay vì `member_of` |
| M018-1 | fresh | Trần Trường Giang thuộc về cơ quan nào? | wrong_chain | chuỗi `member_of` thay vì `works_for` |
| M022-1 | fresh | Các tổ chức nào mà Lương Quỳnh Thư làm chủ? | no_plan | luật: câu hỏi nêu từ hai thực thể ("Lương Quỳnh Thư" và "chủ"); chuỗi quan hệ chỉ đi từ mộ |
| M022-2 | fresh | cac to chuc nao ma luong quynh thu lam chu? | no_plan | luật: câu hỏi nêu từ hai thực thể ("luong quynh thu" và "lam"); chuỗi quan hệ chỉ đi từ mộ |
| M023-2 | fresh | ai la nguoi so huu to chuc cong ty co phan vinh hoan? | wrong_filter | bộ lọc role=người sở hữu@1 thay vì không lọc |
| M024-1 | fresh | Tổ chức Saiga Films thuộc về ai? | wrong_chain | chuỗi `^member_of` thay vì `^owns` |
| M024-2 | fresh | to chuc saiga films thuoc ve ai? | wrong_chain | chuỗi `^works_for` thay vì `^owns` |
| M028-1 | fresh | Ai là người mà Lê Văn Tĩnh đã huấn luyện? | wrong_chain | chuỗi `^mentor_of` thay vì `mentor_of` |
| M028-2 | fresh | ai la nguoi ma le van tinh da huan luyen? | wrong_chain | chuỗi `^mentor_of` thay vì `mentor_of` |
| M031-1 | fresh | Ai là người phục vụ dưới quyền của Chúa Nguyễn? | wrong_chain | chuỗi `^superior_of` thay vì `superior_of` |
| M031-2 | fresh | ai la nguoi phuc vu duoi quyen cua chua nguyen? | wrong_chain | chuỗi `^superior_of` thay vì `superior_of` |
| M032-1 | fresh | Những ai làm việc dưới sự chỉ huy của Lã thái hậu? | wrong_chain | chuỗi `^superior_of → works_for` thay vì `superior_of` |
| M032-2 | fresh | nhung ai lam viec duoi su chi huy cua la thai hau? | wrong_chain | chuỗi `^superior_of → works_for` thay vì `superior_of` |
| M036-1 | fresh | Ai là người mà Nguyễn Phúc Dung đã tiếp quản vị trí từ trước? | wrong_chain | chuỗi `^successor_of` thay vì `successor_of` |
| M036-2 | fresh | ai la nguoi ma nguyen phuc dung da tiep quan vi tri tu truoc? | wrong_chain | chuỗi `^successor_of` thay vì `successor_of` |
| M037-1 | fresh | Ai đã làm việc cùng với Jaykii trong một hoạt động nào đó? | wrong_chain | chuỗi `co_involved_with` thay vì `collaborates_with` |
| M037-2 | fresh | ai da lam viec cung voi jaykii trong mot hoat dong nao do? | wrong_chain | chuỗi `co_involved_with` thay vì `collaborates_with` |
| M042-2 | fresh | nhung ai da thi dau voi vuong thong? | wrong_chain | chuỗi `co_involved_with` thay vì `confronts` |
| M044-1 | fresh | Các nhân vật mà diễn viên Hà Phạm Thăng Long từng thể hiện là gì? | wrong_chain | chuỗi `performs_work_of` thay vì `portrays` |
| M044-2 | fresh | cac nhan vat ma dien vien ha pham thang long tung the hien la gi? | wrong_chain | chuỗi `performs_work_of` thay vì `portrays` |
| M045-2 | fresh | dien vien nao da dong vai khue? | wrong_node, wrong_chain | Chọn nhầm node / không tìm thấy node; chuỗi `portrays` thay vì `^portrays` |
| M048-2 | fresh | nhung tac pham cua ai duoc ca si hoang chi bao the hien? | wrong_chain | chuỗi `^performs_work_of` thay vì `performs_work_of` |
| M051-1 | fresh | Trọng Đài kết hôn với ai và nơi sinh của người đó là ở đâu? | wrong_chain | chuỗi `spouse_of` thay vì `spouse_of → born_in` |
| M051-2 | fresh | trong dai ket hon voi ai va noi sinh cua nguoi do la o dau? | wrong_chain | chuỗi `spouse_of` thay vì `spouse_of → born_in` |
| M052-1 | fresh | Chiêu Thánh công lấy vợ/chồng ở đâu, nơi sinh của người đó là gì? | wrong_chain | chuỗi `spouse_of` thay vì `spouse_of → born_in` |
| M052-2 | fresh | chieu thanh cong lay vo/chong o dau, noi sinh cua nguoi do la gi? | wrong_chain | chuỗi `spouse_of` thay vì `spouse_of → born_in` |
| M055-1 | fresh | Những người nào có cùng nơi sinh với Liên Bạt? | wrong_chain | chuỗi `works_for → ^works_for` thay vì `born_in → ^born_in` |
| M055-2 | fresh | nhung nguoi nao co cung noi sinh voi lien bat? | wrong_chain | chuỗi `works_for → ^works_for` thay vì `born_in → ^born_in` |

## Câu sai, chế độ pick (27)

| Mã | Tập | Câu hỏi | Nhãn | Chi tiết |
|---|---|---|---|---|
| M010-1 | fresh | Địa chỉ của Trường Trung học phổ thông Trần Hưng Đạo là gì? | wrong_chain | chuỗi `` thay vì `located_in` |
| M010-2 | fresh | dia chi cua truong trung hoc pho thong tran hung dao la gi? | wrong_chain | chuỗi `` thay vì `located_in` |
| M017-1 | fresh | DuongK làm việc cho tổ chức nào? | no_plan | LLM trả kế hoạch không hợp lệ: bước 1 (S36: người làm việc ở đó) đi từ Company/Organizatio |
| M017-2 | fresh | duongk lam viec cho to chuc nao? | no_plan | LLM trả kế hoạch không hợp lệ: bước 1 (S36: người làm việc ở đó) đi từ Company/Organizatio |
| M018-1 | fresh | Trần Trường Giang thuộc về cơ quan nào? | wrong_chain | chuỗi `member_of` thay vì `works_for` |
| M018-2 | fresh | tran truong giang thuoc ve co quan nao? | wrong_chain | chuỗi `member_of` thay vì `works_for` |
| M020-2 | fresh | nguoi nao duoc tuyen dung boi to chuc cong ty tai chinh dau khi? | wrong_chain | chuỗi `collaborates_with` thay vì `^works_for` |
| M021-2 | fresh | michelle phan so huu cong ty nao? | wrong_chain | chuỗi `collaborates_with → owns` thay vì `owns` |
| M027-1 | fresh | Toni Nadal đã dạy ai? | wrong_chain | chuỗi `^mentor_of → mentor_of` thay vì `mentor_of` |
| M030-1 | fresh | Chúa Sãi được ai huấn luyện? | wrong_chain | chuỗi `mentor_of` thay vì `^mentor_of` |
| M030-2 | fresh | chua sai duoc ai huan luyen? | wrong_chain | chuỗi `co_involved_with` thay vì `^mentor_of` |
| M034-2 | fresh | ai la nguoi ma dang lo phuc vu? | wrong_chain | chuỗi `superior_of` thay vì `^superior_of` |
| M035-1 | fresh | Jaya Simhavarman II kế nhiệm ai trong vị trí này? | wrong_chain | chuỗi `^successor_of` thay vì `successor_of` |
| M035-2 | fresh | jaya simhavarman ii ke nhiem ai trong vi tri nay? | wrong_chain | chuỗi `^successor_of` thay vì `successor_of` |
| M036-1 | fresh | Ai là người mà Nguyễn Phúc Dung đã tiếp quản vị trí từ trước? | wrong_chain | chuỗi `^successor_of` thay vì `successor_of` |
| M036-2 | fresh | ai la nguoi ma nguyen phuc dung da tiep quan vi tri tu truoc? | wrong_chain | chuỗi `co_involved_with` thay vì `successor_of` |
| M037-1 | fresh | Ai đã làm việc cùng với Jaykii trong một hoạt động nào đó? | wrong_chain | chuỗi `co_involved_with` thay vì `collaborates_with` |
| M037-2 | fresh | ai da lam viec cung voi jaykii trong mot hoat dong nao do? | wrong_chain | chuỗi `co_involved_with` thay vì `collaborates_with` |
| M041-2 | fresh | ai da tung dau voi hayakawa ren? | wrong_chain | chuỗi `co_involved_with` thay vì `confronts` |
| M042-2 | fresh | nhung ai da thi dau voi vuong thong? | wrong_chain | chuỗi `co_involved_with` thay vì `confronts` |
| M044-1 | fresh | Các nhân vật mà diễn viên Hà Phạm Thăng Long từng thể hiện là gì? | wrong_chain | chuỗi `^portrays` thay vì `portrays` |
| M044-2 | fresh | cac nhan vat ma dien vien ha pham thang long tung the hien la gi? | wrong_chain | chuỗi `^performs_work_of` thay vì `portrays` |
| M046-2 | fresh | ai la nhung nguoi da vao vai luu kim dinh? | wrong_chain | chuỗi `portrays` thay vì `^portrays` |
| M048-1 | fresh | Những tác phẩm của ai được ca sĩ Hoàng Chí Bảo thể hiện? | wrong_chain | chuỗi `^performs_work_of` thay vì `performs_work_of` |
| M049-1 | fresh | Ai là người đã thể hiện các tác phẩm của tác giả Dương Thụ? | wrong_chain | chuỗi `performs_work_of` thay vì `^performs_work_of` |
| M049-2 | fresh | ai la nguoi da the hien cac tac pham cua tac gia duong thu? | wrong_chain | chuỗi `performs_work_of` thay vì `^performs_work_of` |
| M052-2 | fresh | chieu thanh cong lay vo/chong o dau, noi sinh cua nguoi do la gi? | wrong_chain | chuỗi `spouse_of → lives_in` thay vì `spouse_of → born_in` |
