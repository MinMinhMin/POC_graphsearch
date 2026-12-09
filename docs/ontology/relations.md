# Quan hệ người – người

Dựng ngày 05/12/2026 theo yêu cầu ở [brief.md](../brief.md) mục 2.1. **Chưa duyệt từng loại**; cả 16 loại ở mục 3 đang được `python3 -m src.relation extract` dùng và đã khai trong `ontology/relation_types.yaml`. Quan hệ có tổ chức và địa điểm (`works_for`, `member_of`, `born_in`, `lives_in`, `located_in`…) nằm ở bảng hồ sơ theo cặp loại của [src/relation/README.md](../../src/relation/README.md); số đo ở [multi-type.md](../reports/multi-type.md).

## 1. Phạm vi

- Chỉ quan hệ giữa `Person` và `Person` (domain People & Lifestyle), hai đầu là người sau khi gom (`person_id`).
- Quan hệ được tìm giữa hai node trong cùng một dòng, rồi kế thừa lên người.
- Danh sách dựng từ mẫu 240 cặp đọc tay (mục 7). Loại chiếm từ 1% số cặp trở lên (khoảng 70 cặp) có khoảng 90% khả năng đã xuất hiện trong mẫu; loại hiếm hơn có thể còn thiếu. **Chưa quét mở toàn bộ** (`docs/contract.md` 3.2).

## 2. Quy ước chung

| Mục | Quy ước |
|---|---|
| Điều kiện Source, Target | Cả hai là `Person`; sau khi gom là hai người khác nhau; có một câu hoặc tiêu đề làm bằng chứng |
| Chiều và nghịch đảo | Chỉ lưu một chiều. Nghịch đảo là đi ngược cạnh (`^` trong kịch bản truy vấn), không lưu cạnh thứ hai |
| Quan hệ đối xứng | Lưu một cạnh, `source_id` nhỏ hơn `target_id` |
| Thuộc tính | `role` (vai trò, loại cụ thể), `start_date`, `end_date` |
| Nguồn và độ tin cậy | Nằm ở `provenance`: `record_id`, `field`, `evidence` (trích nguyên văn), `method`, `confidence`, `extracted_at` |
| Suy diễn | Không tạo cạnh suy ra qua người thứ ba (chung cha nên là anh em; cậu của một người nên là anh em vợ của cha người đó) |
| Ràng buộc bị vi phạm | Gắn cờ để xem lại, không tự xóa |
| Mở rộng | Thêm giá trị `role` trước; chỉ thêm loại mới khi có bằng chứng và ví dụ từ data |

## 3. Danh sách quan hệ

Cột "Ước tính" là số cặp người trong toàn bộ data, ngoại suy từ mẫu. Loại chỉ có 1–3 cặp trong mẫu thì con số rất thô.

| Nhóm | Tên | Ý nghĩa (source → target) | Đối xứng | Nghịch đảo | `role` ví dụ | Mẫu / ước tính |
|---|---|---|---|---|---|---|
| Social | `parent_of` | source là cha hoặc mẹ của target | không | con của | cha, mẹ, nuôi | 13 / ~380 |
| Social | `spouse_of` | vợ chồng | có | chính nó | vợ cả, phi, đã ly hôn | 3 / ~90 |
| Social | `partner_of` | người yêu, cặp đôi chưa nói là vợ chồng | có | chính nó | hẹn hò, đã chia tay | 1 / ~30 |
| Social | `sibling_of` | anh chị em | có | chính nó | ruột, cùng cha khác mẹ, nuôi | 6 / ~175 |
| Social | `relative_of` | họ hàng khác; source là bề trên | không | họ hàng bề dưới của | ông – cháu, cô – cháu, cha chồng – con dâu | 3 / ~90 |
| Social | `friend_of` | bạn bè, bạn học, kết nghĩa | có | chính nó | bạn học, tri kỷ | 2 / ~60 |
| Social | `mentor_of` | source dạy, huấn luyện, truyền nghề cho target | không | học trò của | thầy, huấn luyện viên, truyền pháp | 4 / ~115 |
| Organizational | `superior_of` | source là vua, chỉ huy, cấp trên, quản lý của target | không | phục vụ dưới quyền | vua, chỉ huy, quản lý | 6 / ~175 |
| Organizational | `successor_of` | source kế vị, kế nhiệm target | không | tiền nhiệm của | ngôi vua, chức vụ | 1 / ~30 |
| Organizational | `same_group_as` | cùng một nhóm, đội, hoặc danh xưng tập thể được nêu tên | có | chính nó | tên nhóm: "Da LAB", "bộ tứ nhạc đỏ" | 8 / ~230 |
| Production | `collaborates_with` | cùng làm một hoạt động hay tác phẩm | có | chính nó | song ca, đóng chung, đồng sáng tác | 7 / ~205 |
| Production | `performs_work_of` | source hát, diễn, phổ nhạc, viết tặng gắn với tác phẩm hoặc con người target | không | được thể hiện bởi | hát nhạc, phổ thơ, viết tặng | 2 / ~60 |
| Production | `portrays` | source đóng vai nhân vật target | không | được đóng bởi | tên vở, tên phim | 5 / ~145 |
| Business | `business_partner_of` | cùng sáng lập, đầu tư, làm ăn | có | chính nó | đồng sáng lập, nhà đầu tư | 2 / ~60 |
| Event | `confronts` | source đánh bại, giết, ám sát, tranh tài với target | không | bị đối đầu bởi | đánh bại, ám sát | 1 / ~30 |
| Event | `co_involved_with` | cùng dính tới một vụ việc được nêu rõ | có | chính nó | tên vụ án, sự kiện | 1 / ~30 |

Nhóm **Ownership** không có quan hệ người – người trong mẫu: người không sở hữu người.

### Ràng buộc

| Tên | Ràng buộc |
|---|---|
| `parent_of` | Tối đa một cha ruột và một mẹ ruột; không có cạnh chiều ngược giữa cùng cặp; không tạo vòng tổ tiên; không cùng lúc là vợ chồng hay anh chị em |
| `spouse_of` | Không cùng lúc là cha mẹ – con hay anh chị em ruột; một người được có nhiều vợ hoặc chồng |
| `partner_of` | Như `spouse_of` |
| `sibling_of` | Không cùng lúc là cha mẹ – con |
| `relative_of` | Bắt buộc có `role`; không dùng khi đã thuộc ba loại gia đình ở trên |
| `mentor_of` | Không có cạnh chiều ngược giữa cùng cặp |
| `superior_of` | Cần câu nói rõ phục vụ, chỉ huy hoặc quản lý; không hai chiều trong cùng thời gian |
| `successor_of` | Cần câu nói rõ kế vị, kế nhiệm hoặc truyền ngôi; không tạo vòng với cùng `role` |
| `same_group_as` | Bắt buộc `role` là tên nhóm hoặc danh xưng; danh sách không tên thì không tính |
| `collaborates_with` | Hai người làm chung với nhau; cùng hợp tác với người thứ ba thì không tính |
| `portrays` | Target là nhân vật được đóng, không gộp với diễn viên |
| `co_involved_with` | Bắt buộc `role` là tên vụ việc |

### Ví dụ từ data

| Tên | Ví dụ | `record_id` |
|---|---|---|
| `parent_of` | Dương Thị Ngọc Hoan → Trịnh Tông | `9ca4d104-7ace-45f2-a412-c73e8ccf6e11` |
| `spouse_of` | Gia Long – Thừa Thiên Cao Hoàng hậu | `45c382dc-82b1-4238-a322-82f356d40c2d` |
| `partner_of` | Hà Đức Chinh – Mai Hà Trang (chỉ có tiêu đề "Chân dung đôi", ví dụ yếu) | `aefd8d23-a707-401d-b458-fcc8eebbd74c` |
| `sibling_of` | Phương Anh – Phương Ý | `fec90c13-6bf8-416f-8fce-c6b7adbb123d` |
| `relative_of` | Thái Thanh → Mai Hương (cháu ruột) | `30379e5f-f25b-4092-8848-ede9645d493a` |
| `friend_of` | Ba Giai – Tú Xuất | `68ca83ec-f5e5-4d20-83f5-24e7b9eeb6cc` |
| `mentor_of` | Long Đàm Sùng Tín → Đức Sơn | `606ca026-363d-4a08-a18a-db7f075737c1` |
| `superior_of` | Lê Thánh Tông → Lê Niệm | `b97acf8c-d4a5-4e08-a858-1095e5014d02` |
| `successor_of` | Nhật Lễ → Trần Dụ Tông | `d0ff5aa0-28f5-4b2d-8e34-0e643fd4a3cd` |
| `same_group_as` | Trần Minh Phương – Nguyễn Hoàng Long (Da LAB) | `42d97c87-ac94-44fe-b9b8-dd17c3dd78bf` |
| `collaborates_with` | BigDaddy – Đoàn Thúy Trang | `62a06bb9-c791-48e9-8fc5-c2b25ecf5b8c` |
| `performs_work_of` | Quang Dũng → Trịnh Công Sơn | `890b82bd-05c9-4c1d-a2d7-8bba54c70d47` |
| `portrays` | Thu Huyền → Thị Mầu | `047fe05a-8d8c-477d-84b4-87f188a4d188` |
| `business_partner_of` | Lê Trí Viễn – Nguyễn Ngọc Phấn | `5173bced-bec2-4ed5-84a0-74e2d5692aca` |
| `confronts` | Phạm Hồng Thái → Martial Merlin | `5e97b5c0-3176-48f6-bdec-c1788be0f591` |
| `co_involved_with` | Phạm Nhật Vũ – Nguyễn Bắc Son | `8f334858-7351-4923-9f46-d1e039e35928` |

## 4. Không tính là quan hệ (đề xuất)

| Trường hợp | Ví dụ | Lý do |
|---|---|---|
| Chỉ được liệt kê chung, cùng thời | "cùng thế hệ với các nghệ sĩ như…" | Nối gần như mọi người trong danh sách, truy vấn nhiều bước thành vô nghĩa |
| Chỉ nói thời vua trị vì | "đỗ khoa thi đời vua Lê Chân Tông" | Là mốc thời gian; có câu nói làm quan, phục vụ thì mới là `superior_of` |
| Suy ra qua người thứ ba | anh trai của vợ người này | Để lúc truy vấn |
| Hai tên của một người | tên thật, bút danh | Việc của bước gom |
| Một bên không phải người | tên trường, niên hiệu, nhóm nhạc | Lỗi bước tách node |

Chưa đưa vào, thêm khi đủ bằng chứng: chịu ảnh hưởng từ, được đặt tên theo.

## 5. Quan hệ giữa các domain

`docs/brief.md` đòi mapping trong cùng domain và giữa 3 domain. Bản nháp này chỉ làm phần người – người. Đề xuất: giữ 7 quan hệ ví dụ đã khai trong `ontology/relation_types.yaml` làm phần khai báo liên domain, ghi rõ giai đoạn này không trích.

| Source | Target | Quan hệ | Giai đoạn này |
|---|---|---|---|
| Person (People & Lifestyle) | Person | 16 loại ở mục 3 | trích |
| Person | Company (Economy & Production) | `works_for`, `owns` | chỉ khai báo |
| Person | Event (Society & Events) | `participates_in` | chỉ khai báo |
| Company | Company, Project, Event | `subsidiary_of`, `develops`, `organizes` | chỉ khai báo (team khác) |
| Project | Event | `hosts` | chỉ khai báo (team khác) |

`docs/contract.md` 2.3 đang ghi `works_for`, `owns`, `participates_in` là team trích; bỏ thì phải sửa chỗ đó.

## 6. Chỗ cần đổi trong `contract/`

Đã đổi ngày 06/12/2026: `provenance.method` có thêm `model`; đầu quan hệ có thêm dạng `{"node_id": …}`.

- `provenance.method` chỉ nhận `metadata`, `llm`, `manual`; cần thêm giá trị cho mô hình học nếu dùng.
- Đầu quan hệ cần dạng `{"node_id": …}` (thiết kế gom node người, mục 10.2).

## 7. Ước tính số quan hệ

Mẫu 240 trong 7.004 cặp người khác nhau từng chung dòng, phân tầng theo kiểu bằng chứng, Claude đọc một lượt (**không phải nhãn người**). Từng cặp: `out/review/relation_pairs_sample.md` (không vào git).

| Đọc thấy | Mẫu | Ước tính | Khoảng 95% |
|---|---|---|---|
| Có quan hệ được nói rõ | 65 (27%) | ~1.900 | 1.500 – 2.300 |
| Chỉ liệt kê chung | 33 | ~960 | 700 – 1.300 |
| Chỉ nói thời vua trị vì | 5 | ~150 | 60 – 340 |
| Không có quan hệ được nói rõ | 38 | ~1.100 | 820 – 1.470 |
| Cùng một người, chưa gộp | 32 | ~930 | 670 – 1.280 |
| Có bên không phải người | 66 | ~1.900 | 1.560 – 2.340 |
| Không đủ thông tin | 1 | ~30 | |

| Kiểu bằng chứng | Số cặp | Có quan hệ trong mẫu |
|---|---|---|
| Chủ dòng và người được nhắc, không chung câu | 1.966 | 25/67 (37%) |
| Chung một câu mô tả | 2.716 | 32/93 (34%) |
| Chỉ cùng nằm trong tiêu đề | 1.051 | 4/36 (11%) |
| Hai người được nhắc, khác câu | 1.271 | 4/44 (9%) |

Nếu giữ ngẫu nhiên số cạnh ước tính trong từng tầng (mô phỏng thô): khoảng 2.300 trên 29.905 người có ít nhất một quan hệ, 790 người có từ hai, 330 người có từ ba, cụm liên thông lớn nhất khoảng 320 người.

**Giới hạn:** khoảng 95% chỉ tính sai số lấy mẫu, không tính chuyện người đọc đoán sai; mỗi cặp xem tối đa 2 dòng và chỉ các câu có tên; số đo phụ thuộc bước tách node và gom hiện tại. Đây là số quan hệ **có trong data**, không phải số một mô hình sẽ tìm được. Kiểm riêng phần có thể sót do tách node: trong 37 dòng chỉ có một người mà mô tả khớp cụm từ thân tộc, thầy trò, đọc câu khớp đầu tiên của 30 dòng thì không thấy quan hệ nào tới người thứ hai được nêu tên mà bị sót.
