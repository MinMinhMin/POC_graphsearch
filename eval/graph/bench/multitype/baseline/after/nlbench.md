# Báo cáo baseline hỏi đáp tiếng Việt

108 câu, 54 nhóm biến thể; tập dev 0 câu, tập test 0 câu, tập fresh 108 câu. Loại câu: Có đáp án 108.
- dataset: data
- split: fresh
- selector: graph_vir2
- subschema: hints
- auto_llm: llm
- commit:
- llm_model: gpt-4o-mini
- Số lần gọi LLM (llm và auto dùng chung bộ nhớ đệm): 224.

Một câu đạt khi không mang nhãn lỗi nào. Đáp án chưa người duyệt khi review là claude-mock (Claude ghi) hoặc llm-generated (đường đi lấy mẫu từ graph, câu do LLM viết).

## Tổng quan

| Chế độ | Đạt | Tỉ lệ | Dev | Test | Fresh | Nhóm đạt đủ mọi biến thể | p50 ms | p95 ms |
|---|---|---|---|---|---|---|---|---|
| rules | 52/108 | 48% | - | - | 52/108 | 26/54 | 20.19 | 94.95 |
| llm | 91/108 | 84% | - | - | 91/108 | 44/54 | 1333.99 | 1944.93 |
| auto | 90/108 | 83% | - | - | 90/108 | 42/54 | 14.35 | 34.04 |
| pick | 87/108 | 81% | - | - | 87/108 | 40/54 | 1521.3 | 2249.56 |

p50, p95: thời gian cả câu hỏi (phân tích + tra node + Cypher). Câu có phản hồi LLM lấy từ bộ nhớ đệm không được tính; "-" là không còn câu nào để đo.

## Theo loại câu

|  | rules | llm | auto | pick |
|---|---|---|---|---|
| Có đáp án | 52/108 | 91/108 | 90/108 | 87/108 |

## Theo kiểu biến thể

|  | rules | llm | auto | pick |
|---|---|---|---|---|
| Có dấu | 26/54 | 46/54 | 46/54 | 46/54 |
| Không dấu | 26/54 | 45/54 | 44/54 | 41/54 |

## Theo số bước (câu có đáp án và đáp án rỗng)

|  | rules | llm | auto | pick |
|---|---|---|---|---|
| 1 bước | 48/100 | 84/100 | 85/100 | 81/100 |
| 2 bước | 4/8 | 7/8 | 5/8 | 6/8 |

## Theo chiều cạnh

|  | rules | llm | auto | pick |
|---|---|---|---|---|
| Đi xuôi | 34/64 | 47/64 | 48/64 | 47/64 |
| Xuôi và ngược | 0/4 | 4/4 | 2/4 | 4/4 |
| Đi ngược | 18/40 | 40/40 | 40/40 | 36/40 |

## Loại lỗi

Cột đầu: số câu mang nhãn đó (một câu có thể mang nhiều nhãn). Trong ngoặc: số câu lấy nhãn đó làm nhãn chính.

| Loại lỗi | rules | llm | auto | pick |
|---|---|---|---|---|
| Không phân tích được câu hỏi | 40 (40) | 0 (0) | 0 (0) | 3 (3) |
| Chọn nhầm node / không tìm thấy node | 1 (1) | 0 (0) | 0 (0) | 0 (0) |
| Sai chuỗi quan hệ | 16 (15) | 16 (16) | 17 (17) | 18 (18) |
| Sai bộ lọc theo chức vụ / thành tích / vị trí / giới tính | 0 (0) | 1 (1) | 1 (1) | 0 (0) |
| Sai câu hỏi thuộc tính | 0 (0) | 0 (0) | 0 (0) | 0 (0) |
| Xử lý sai câu mơ hồ | 0 (0) | 0 (0) | 0 (0) | 0 (0) |
| Ngoài phạm vi mà vẫn trả lời | 0 (0) | 0 (0) | 0 (0) | 0 (0) |
| Thừa kết quả | 0 (0) | 0 (0) | 0 (0) | 0 (0) |
| Thiếu kết quả | 0 (0) | 0 (0) | 0 (0) | 0 (0) |

auto hỏi LLM 82/108 câu: những câu luật không nhận ra (không có thực thể, hoặc không rõ quan hệ hay thuộc tính). Luật nhận ra rồi thì không hỏi LLM, kể cả khi chuỗi luật chọn sai.

- llm: nhóm có biến thể đạt, biến thể không đạt (nhạy dấu hoặc cách diễn đạt): M028, M031, M052
- auto: nhóm có biến thể đạt, biến thể không đạt (nhạy dấu hoặc cách diễn đạt): M009, M028, M031, M047, M048, M052
- pick: nhóm có biến thể đạt, biến thể không đạt (nhạy dấu hoặc cách diễn đạt): M020, M034, M041, M042, M046, M048, M049

## Câu sai, chế độ rules (56)

| Mã | Tập | Câu hỏi | Nhãn | Chi tiết |
|---|---|---|---|---|
| M002-1 | fresh | Nơi Đặng Thị Lệ Hằng ra đời là gì? | wrong_chain | chuỗi `` thay vì `born_in` |
| M002-2 | fresh | noi dang thi le hang ra doi la gi? | wrong_chain | chuỗi `` thay vì `born_in` |
| M006-1 | fresh | Nơi ở hiện tại của Young Pilot là gì? | wrong_chain | chuỗi `` thay vì `lives_in` |
| M006-2 | fresh | noi o hien tai cua young pilot la gi? | wrong_chain | chuỗi `` thay vì `lives_in` |
| M009-1 | fresh | Trường Cao đẳng Phát thanh - Truyền hình I ở đâu vậy? | wrong_chain | chuỗi `` thay vì `located_in` |
| M009-2 | fresh | truong cao dang phat thanh - truyen hinh i o dau vay? | no_plan | không nhận ra câu hỏi cần quan hệ nào hay thuộc tính nào của thực thể |
| M010-1 | fresh | Địa chỉ của Trường Trung học phổ thông Trần Hưng Đạo là gì? | wrong_chain | chuỗi `` thay vì `located_in` |
| M010-2 | fresh | dia chi cua truong trung hoc pho thong tran hung dao la gi? | no_plan | "chi của ..." chưa rõ là quan hệ nào trong graph (cha mẹ, con, vợ chồng, anh chị em ruột,  |
| M011-1 | fresh | Những tổ chức nào nằm trong số 10 Hồ Xuân Hương? | no_plan | cụm từ quan hệ trong câu không ghép được thành chuỗi hợp lệ: chuỗi sai kiểu: trước bước 2  |
| M011-2 | fresh | nhung to chuc nao nam trong so 10 ho xuan huong? | no_plan | cụm từ quan hệ trong câu không ghép được thành chuỗi hợp lệ: bước đầu same_group_as cần no |
| M012-1 | fresh | Có những địa điểm nào ở trong phường Long Bình Tân? | no_plan | không nhận ra câu hỏi cần quan hệ nào hay thuộc tính nào của thực thể |
| M012-2 | fresh | co nhung dia diem nao o trong phuong long binh tan? | no_plan | không nhận ra câu hỏi cần quan hệ nào hay thuộc tính nào của thực thể |
| M013-1 | fresh | Hải Đức thuộc tổ chức nào? | no_plan | câu hỏi gộp hai quan hệ khác nhau ("thuộc", "tổ chức"); chuỗi quan hệ chỉ đi một đường, hã |
| M013-2 | fresh | hai duc thuoc to chuc nao? | no_plan | câu hỏi gộp hai quan hệ khác nhau ("thuoc", "to chuc"); chuỗi quan hệ chỉ đi một đường, hã |
| M014-1 | fresh | Lê Trung Tường là thành viên của những tổ chức nào? | no_plan | cụm từ quan hệ trong câu không ghép được thành chuỗi hợp lệ: chuỗi sai kiểu: trước bước 2  |
| M014-2 | fresh | le trung tuong la thanh vien cua nhung to chuc nao? | no_plan | cụm từ quan hệ trong câu không ghép được thành chuỗi hợp lệ: chuỗi sai kiểu: trước bước 2  |
| M016-1 | fresh | Ai là những người trong tổ chức Đại học York? | no_plan | cụm từ quan hệ trong câu không ghép được thành chuỗi hợp lệ: bước đầu same_group_as cần no |
| M016-2 | fresh | ai la nhung nguoi trong to chuc dai hoc york? | no_plan | cụm từ quan hệ trong câu không ghép được thành chuỗi hợp lệ: bước đầu same_group_as cần no |
| M017-1 | fresh | DuongK làm việc cho tổ chức nào? | no_plan | cụm từ quan hệ trong câu không ghép được thành chuỗi hợp lệ: bước đầu ^works_for cần node  |
| M017-2 | fresh | duongk lam viec cho to chuc nao? | no_plan | cụm từ quan hệ trong câu không ghép được thành chuỗi hợp lệ: bước đầu ^works_for cần node  |
| M018-1 | fresh | Trần Trường Giang thuộc về cơ quan nào? | no_plan | cụm từ quan hệ trong câu không ghép được thành chuỗi hợp lệ: bước đầu ^subsidiary_of cần n |
| M018-2 | fresh | tran truong giang thuoc ve co quan nao? | no_plan | cụm từ quan hệ trong câu không ghép được thành chuỗi hợp lệ: quan hệ chưa khai báo trong o |
| M019-1 | fresh | Ai đang làm việc cho tổ chức Tập đoàn Sun Group? | no_plan | cụm từ quan hệ trong câu không ghép được thành chuỗi hợp lệ: bước đầu same_group_as cần no |
| M019-2 | fresh | ai dang lam viec cho to chuc tap doan sun group? | no_plan | cụm từ quan hệ trong câu không ghép được thành chuỗi hợp lệ: bước đầu same_group_as cần no |
| M020-1 | fresh | Người nào được tuyển dụng bởi tổ chức Công ty Tài chính Dầu khí? | no_plan | cụm từ quan hệ trong câu không ghép được thành chuỗi hợp lệ: bước đầu same_group_as cần no |
| M020-2 | fresh | nguoi nao duoc tuyen dung boi to chuc cong ty tai chinh dau khi? | no_plan | cụm từ quan hệ trong câu không ghép được thành chuỗi hợp lệ: bước đầu same_group_as cần no |
| M022-1 | fresh | Các tổ chức nào mà Lương Quỳnh Thư làm chủ? | no_plan | cụm từ quan hệ trong câu không ghép được thành chuỗi hợp lệ: bước đầu ^owns cần node loại  |
| M022-2 | fresh | cac to chuc nao ma luong quynh thu lam chu? | wrong_chain | chuỗi `same_group_as → owns` thay vì `owns` |
| M023-1 | fresh | Ai là người sở hữu tổ chức Công ty Cổ phần Vĩnh Hoàn? | no_plan | câu hỏi gộp hai quan hệ khác nhau ("sở hữu", "tổ chức"); chuỗi quan hệ chỉ đi một đường, h |
| M023-2 | fresh | ai la nguoi so huu to chuc cong ty co phan vinh hoan? | no_plan | câu hỏi gộp hai quan hệ khác nhau ("so huu", "to chuc"); chuỗi quan hệ chỉ đi một đường, h |
| M024-1 | fresh | Tổ chức Saiga Films thuộc về ai? | no_plan | cụm từ quan hệ trong câu không ghép được thành chuỗi hợp lệ: quan hệ chưa khai báo trong o |
| M024-2 | fresh | to chuc saiga films thuoc ve ai? | no_plan | cụm từ quan hệ trong câu không ghép được thành chuỗi hợp lệ: quan hệ chưa khai báo trong o |
| M028-1 | fresh | Ai là người mà Lê Văn Tĩnh đã huấn luyện? | no_plan | không nhận ra câu hỏi cần quan hệ nào hay thuộc tính nào của thực thể |
| M028-2 | fresh | ai la nguoi ma le van tinh da huan luyen? | no_plan | không nhận ra câu hỏi cần quan hệ nào hay thuộc tính nào của thực thể (từ không dấu "ma" c |
| M030-1 | fresh | Chúa Sãi được ai huấn luyện? | no_plan | không nhận ra câu hỏi cần quan hệ nào hay thuộc tính nào của thực thể |
| M030-2 | fresh | chua sai duoc ai huan luyen? | no_plan | không nhận ra câu hỏi cần quan hệ nào hay thuộc tính nào của thực thể |
| M032-1 | fresh | Những ai làm việc dưới sự chỉ huy của Lã thái hậu? | wrong_chain | chuỗi `superior_of → works_for` thay vì `superior_of` |
| M032-2 | fresh | nhung ai lam viec duoi su chi huy cua la thai hau? | wrong_chain | chuỗi `superior_of → works_for` thay vì `superior_of` |
| M033-1 | fresh | Vũ Hoán phục vụ dưới ai? | no_plan | không nhận ra câu hỏi cần quan hệ nào hay thuộc tính nào của thực thể |
| M033-2 | fresh | vu hoan phuc vu duoi ai? | no_plan | không nhận ra câu hỏi cần quan hệ nào hay thuộc tính nào của thực thể |
| M034-1 | fresh | Ai là người mà Đặng Lộ phục vụ? | no_plan | không nhận ra câu hỏi cần quan hệ nào hay thuộc tính nào của thực thể |
| M034-2 | fresh | ai la nguoi ma dang lo phuc vu? | no_plan | không nhận ra câu hỏi cần quan hệ nào hay thuộc tính nào của thực thể (từ không dấu "ma" c |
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
| M055-1 | fresh | Những người nào có cùng nơi sinh với Liên Bạt? | wrong_chain | chuỗi `works_for → ^works_for` thay vì `born_in → ^born_in` |
| M055-2 | fresh | nhung nguoi nao co cung noi sinh voi lien bat? | wrong_chain | chuỗi `works_for → ^works_for` thay vì `born_in → ^born_in` |
| M056-1 | fresh | Ai là những người sinh ra cùng nơi với Trần Khánh Hội? | wrong_chain | chuỗi `works_for → ^works_for` thay vì `born_in → ^born_in` |
| M056-2 | fresh | ai la nhung nguoi sinh ra cung noi voi tran khanh hoi? | wrong_chain | chuỗi `works_for → ^works_for` thay vì `born_in → ^born_in` |

## Câu sai, chế độ llm (17)

| Mã | Tập | Câu hỏi | Nhãn | Chi tiết |
|---|---|---|---|---|
| M010-1 | fresh | Địa chỉ của Trường Trung học phổ thông Trần Hưng Đạo là gì? | wrong_chain | chuỗi `` thay vì `located_in` |
| M010-2 | fresh | dia chi cua truong trung hoc pho thong tran hung dao la gi? | wrong_chain | chuỗi `` thay vì `located_in` |
| M028-2 | fresh | ai la nguoi ma le van tinh da huan luyen? | wrong_chain | chuỗi `^mentor_of` thay vì `mentor_of` |
| M031-2 | fresh | ai la nguoi phuc vu duoi quyen cua chua nguyen? | wrong_chain | chuỗi `^superior_of` thay vì `superior_of` |
| M032-1 | fresh | Những ai làm việc dưới sự chỉ huy của Lã thái hậu? | wrong_chain | chuỗi `^superior_of` thay vì `superior_of` |
| M032-2 | fresh | nhung ai lam viec duoi su chi huy cua la thai hau? | wrong_chain | chuỗi `^superior_of` thay vì `superior_of` |
| M036-1 | fresh | Ai là người mà Nguyễn Phúc Dung đã tiếp quản vị trí từ trước? | wrong_chain | chuỗi `^successor_of` thay vì `successor_of` |
| M036-2 | fresh | ai la nguoi ma nguyen phuc dung da tiep quan vi tri tu truoc? | wrong_chain | chuỗi `^successor_of` thay vì `successor_of` |
| M037-1 | fresh | Ai đã làm việc cùng với Jaykii trong một hoạt động nào đó? | wrong_chain | chuỗi `co_involved_with` thay vì `collaborates_with` |
| M037-2 | fresh | ai da lam viec cung voi jaykii trong mot hoat dong nao do? | wrong_chain | chuỗi `co_involved_with` thay vì `collaborates_with` |
| M044-1 | fresh | Các nhân vật mà diễn viên Hà Phạm Thăng Long từng thể hiện là gì? | wrong_chain | chuỗi `^portrays` thay vì `portrays` |
| M044-2 | fresh | cac nhan vat ma dien vien ha pham thang long tung the hien la gi? | wrong_chain | chuỗi `^performs_work_of` thay vì `portrays` |
| M047-1 | fresh | Ca sĩ Cao Việt Bách đã biểu diễn tác phẩm của ai? | wrong_chain | chuỗi `^performs_work_of` thay vì `performs_work_of` |
| M047-2 | fresh | ca si cao viet bach da bieu dien tac pham cua ai? | wrong_chain | chuỗi `^performs_work_of` thay vì `performs_work_of` |
| M048-1 | fresh | Những tác phẩm của ai được ca sĩ Hoàng Chí Bảo thể hiện? | wrong_chain | chuỗi `^performs_work_of` thay vì `performs_work_of` |
| M048-2 | fresh | nhung tac pham cua ai duoc ca si hoang chi bao the hien? | wrong_chain | chuỗi `^performs_work_of` thay vì `performs_work_of` |
| M052-1 | fresh | Chiêu Thánh công lấy vợ/chồng ở đâu, nơi sinh của người đó là gì? | wrong_filter | bộ lọc không lọc thay vì không lọc |

## Câu sai, chế độ auto (18)

| Mã | Tập | Câu hỏi | Nhãn | Chi tiết |
|---|---|---|---|---|
| M009-1 | fresh | Trường Cao đẳng Phát thanh - Truyền hình I ở đâu vậy? | wrong_chain | chuỗi `` thay vì `located_in` |
| M010-1 | fresh | Địa chỉ của Trường Trung học phổ thông Trần Hưng Đạo là gì? | wrong_chain | chuỗi `` thay vì `located_in` |
| M010-2 | fresh | dia chi cua truong trung hoc pho thong tran hung dao la gi? | wrong_chain | chuỗi `` thay vì `located_in` |
| M028-2 | fresh | ai la nguoi ma le van tinh da huan luyen? | wrong_chain | chuỗi `^mentor_of` thay vì `mentor_of` |
| M031-2 | fresh | ai la nguoi phuc vu duoi quyen cua chua nguyen? | wrong_chain | chuỗi `^superior_of` thay vì `superior_of` |
| M032-1 | fresh | Những ai làm việc dưới sự chỉ huy của Lã thái hậu? | wrong_chain | chuỗi `^superior_of` thay vì `superior_of` |
| M032-2 | fresh | nhung ai lam viec duoi su chi huy cua la thai hau? | wrong_chain | chuỗi `^superior_of` thay vì `superior_of` |
| M036-1 | fresh | Ai là người mà Nguyễn Phúc Dung đã tiếp quản vị trí từ trước? | wrong_chain | chuỗi `^successor_of` thay vì `successor_of` |
| M036-2 | fresh | ai la nguoi ma nguyen phuc dung da tiep quan vi tri tu truoc? | wrong_chain | chuỗi `^successor_of` thay vì `successor_of` |
| M037-1 | fresh | Ai đã làm việc cùng với Jaykii trong một hoạt động nào đó? | wrong_chain | chuỗi `co_involved_with` thay vì `collaborates_with` |
| M037-2 | fresh | ai da lam viec cung voi jaykii trong mot hoat dong nao do? | wrong_chain | chuỗi `co_involved_with` thay vì `collaborates_with` |
| M044-1 | fresh | Các nhân vật mà diễn viên Hà Phạm Thăng Long từng thể hiện là gì? | wrong_chain | chuỗi `performs_work_of` thay vì `portrays` |
| M044-2 | fresh | cac nhan vat ma dien vien ha pham thang long tung the hien la gi? | wrong_chain | chuỗi `^performs_work_of` thay vì `portrays` |
| M047-2 | fresh | ca si cao viet bach da bieu dien tac pham cua ai? | wrong_chain | chuỗi `^performs_work_of` thay vì `performs_work_of` |
| M048-2 | fresh | nhung tac pham cua ai duoc ca si hoang chi bao the hien? | wrong_chain | chuỗi `^performs_work_of` thay vì `performs_work_of` |
| M052-1 | fresh | Chiêu Thánh công lấy vợ/chồng ở đâu, nơi sinh của người đó là gì? | wrong_filter | bộ lọc không lọc thay vì không lọc |
| M055-1 | fresh | Những người nào có cùng nơi sinh với Liên Bạt? | wrong_chain | chuỗi `works_for → ^works_for` thay vì `born_in → ^born_in` |
| M055-2 | fresh | nhung nguoi nao co cung noi sinh voi lien bat? | wrong_chain | chuỗi `works_for → ^works_for` thay vì `born_in → ^born_in` |

## Câu sai, chế độ pick (21)

| Mã | Tập | Câu hỏi | Nhãn | Chi tiết |
|---|---|---|---|---|
| M010-1 | fresh | Địa chỉ của Trường Trung học phổ thông Trần Hưng Đạo là gì? | wrong_chain | chuỗi `` thay vì `located_in` |
| M010-2 | fresh | dia chi cua truong trung hoc pho thong tran hung dao la gi? | wrong_chain | chuỗi `` thay vì `located_in` |
| M017-1 | fresh | DuongK làm việc cho tổ chức nào? | no_plan | LLM trả kế hoạch không hợp lệ: bước 1 (S36: người làm việc ở đó) đi từ Company/Organizatio |
| M017-2 | fresh | duongk lam viec cho to chuc nao? | no_plan | LLM trả kế hoạch không hợp lệ: bước 1 (S36: người làm việc ở đó) đi từ Company/Organizatio |
| M018-1 | fresh | Trần Trường Giang thuộc về cơ quan nào? | wrong_chain | chuỗi `member_of` thay vì `works_for` |
| M018-2 | fresh | tran truong giang thuoc ve co quan nao? | no_plan | LLM trả kế hoạch không hợp lệ: bước 1 (S36: người làm việc ở đó) đi từ Company/Organizatio |
| M020-2 | fresh | nguoi nao duoc tuyen dung boi to chuc cong ty tai chinh dau khi? | wrong_chain | chuỗi `collaborates_with` thay vì `^works_for` |
| M034-2 | fresh | ai la nguoi ma dang lo phuc vu? | wrong_chain | chuỗi `superior_of` thay vì `^superior_of` |
| M035-1 | fresh | Jaya Simhavarman II kế nhiệm ai trong vị trí này? | wrong_chain | chuỗi `^successor_of` thay vì `successor_of` |
| M035-2 | fresh | jaya simhavarman ii ke nhiem ai trong vi tri nay? | wrong_chain | chuỗi `^successor_of` thay vì `successor_of` |
| M036-1 | fresh | Ai là người mà Nguyễn Phúc Dung đã tiếp quản vị trí từ trước? | wrong_chain | chuỗi `^successor_of` thay vì `successor_of` |
| M036-2 | fresh | ai la nguoi ma nguyen phuc dung da tiep quan vi tri tu truoc? | wrong_chain | chuỗi `^successor_of` thay vì `successor_of` |
| M037-1 | fresh | Ai đã làm việc cùng với Jaykii trong một hoạt động nào đó? | wrong_chain | chuỗi `co_involved_with` thay vì `collaborates_with` |
| M037-2 | fresh | ai da lam viec cung voi jaykii trong mot hoat dong nao do? | wrong_chain | chuỗi `co_involved_with` thay vì `collaborates_with` |
| M041-2 | fresh | ai da tung dau voi hayakawa ren? | wrong_chain | chuỗi `business_partner_of` thay vì `confronts` |
| M042-2 | fresh | nhung ai da thi dau voi vuong thong? | wrong_chain | chuỗi `co_involved_with` thay vì `confronts` |
| M046-2 | fresh | ai la nhung nguoi da vao vai luu kim dinh? | wrong_chain | chuỗi `portrays` thay vì `^portrays` |
| M048-1 | fresh | Những tác phẩm của ai được ca sĩ Hoàng Chí Bảo thể hiện? | wrong_chain | chuỗi `^performs_work_of` thay vì `performs_work_of` |
| M049-2 | fresh | ai la nguoi da the hien cac tac pham cua tac gia duong thu? | wrong_chain | chuỗi `performs_work_of` thay vì `^performs_work_of` |
| M052-1 | fresh | Chiêu Thánh công lấy vợ/chồng ở đâu, nơi sinh của người đó là gì? | wrong_chain | chuỗi `spouse_of → lives_in` thay vì `spouse_of → born_in` |
| M052-2 | fresh | chieu thanh cong lay vo/chong o dau, noi sinh cua nguoi do la gi? | wrong_chain | chuỗi `spouse_of → lives_in` thay vì `spouse_of → born_in` |
