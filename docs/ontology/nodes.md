# Loại node của `feat/entity`

Mỗi bản ghi của `data/branch_B.jsonl` được ánh xạ vào đúng một node trong `out/nodes.jsonl` qua `out/id_map.jsonl`. Số liệu và ví dụ lấy từ build ngày 03/12/2026 (111.335 node, LLM mới hỏi một phần). **Mọi node đang `tentative`**: chưa có nhãn người nên chưa loại nào được xác nhận.

## Cấu trúc một node

| Trường | Nghĩa |
|---|---|
| `node_id` | `record_id` nhỏ nhất trong `source_ids` |
| `node_type` | một trong 10 loại dưới đây |
| `name` | tên đã chuẩn hóa; node gộp lấy tên ngắn nhất trong các bản ghi có mô tả |
| `aliases` | tên gốc, `aliases`, `attrs.aka`, giữ nguyên kể cả lỗi của data |
| `source_ids` | các bản ghi nguồn |
| `attributes` | bảng dưới |

| Thuộc tính | Loại node | Nghĩa |
|---|---|---|
| `type_status` | mọi loại | `confirmed` khi tầng loại/mức đã được chứng nhận bằng nhãn người, còn lại `tentative` |
| `type_level` | mọi loại | mức bằng chứng yếu nhất trong các bản ghi nguồn: `E1` > `E2` > `E3` > `E4` > `L` > `C` |
| `type_signals` | mọi loại | các tín hiệu dạng `nguồn:loại` (`override`, `group`, `dang`, `name`, `desc`, `ner`, `cls`, `llm`) |
| `field` | `Person` | nhóm path cấp 2 (45.398 node) |
| `birth_year` | `Person` | năm sinh nêu trong mô tả; chỉ ghi khi các bản ghi nguồn không trái nhau (6.492 node) |
| `titles` | `Person` | chức danh đứng trong tên, ví dụ NSND, GS (4.851 node) |

Ý nghĩa các mức nằm ở [src/entity/README.md](../../src/entity/README.md#mức-bằng-chứng). Quan hệ và đồ thị nên coi `C` là loại chưa đáng tin.

## Số node

| Loại | Nghĩa | E1 | E2 | E3 | E4 | L | C | Tổng |
|---|---|--:|--:|--:|--:|--:|--:|--:|
| `Person` | Một người cụ thể | 21 | 34.119 | 751 | 9.084 | 852 | 574 | 45.401 |
| `PeopleGroup` | Cộng đồng, nhóm người, vai trò chung | 0 | 0 | 44 | 2.564 | 66 | 190 | 2.864 |
| `School` | Cơ sở giáo dục | 0 | 25.907 | 23 | 299 | 0 | 38 | 26.267 |
| `Organization` | Ban nhạc, nhóm, đội, cơ quan, đơn vị, hội, quỹ | 48 | 0 | 0 | 0 | 173 | 34 | 255 |
| `Company` | Doanh nghiệp | 17 | 0 | 0 | 0 | 0 | 0 | 17 |
| `Event` | Sự kiện, vụ việc cụ thể có tên | 15 | 0 | 0 | 0 | 5 | 0 | 20 |
| `Activity` | Hoạt động, tập tục, nghi lễ, cảnh sinh hoạt | 0 | 0 | 71 | 29.079 | 6 | 2.390 | 31.546 |
| `Artifact` | Vật phẩm, trang phục, dụng cụ, sản phẩm | 0 | 1.158 | 324 | 2.395 | 3 | 30 | 3.910 |
| `Work` | Tác phẩm, tiết mục, thể loại biểu diễn | 0 | 0 | 140 | 817 | 2 | 94 | 1.053 |
| `Place` | Địa điểm, công trình | 0 | 0 | 0 | 0 | 2 | 0 | 2 |

## Ví dụ từ output

### `Person`

| Tên | `node_id` | Mức | Tín hiệu | Thuộc tính thêm |
|---|---|---|---|---|
| Nguyễn Đình Bá (TS khoa 1718) | `001b20c7-a8cb-45ac-9c50-4bdf7eb01aac` | E2 | desc, group, name: Person | `birth_year` 1695 |
| NSND Nguyễn Tâm Chính (Liên đoàn Xiếc) | `00072563-e8f3-4372-883a-7d978b216d07` | E2 | group, name: Person | `titles` NSND |
| Phạm Dũng (Trung tướng, Thứ trưởng Bộ Công an) | `0009d552-68ea-4072-b603-e1a3ee001d1f` | L | group: Activity; llm, name: Person | |

### `PeopleGroup`

| Tên | `node_id` | Mức | Tín hiệu |
|---|---|---|---|
| Đại lão Hòa thượng | `00f0eb84-1f26-4ca3-9f73-dc339dadd810` | L | cls, ner: Person; group, llm: PeopleGroup |
| Người Chăm (Chàm) | `0781eaca-4317-4301-836f-f8c71ac9d5e5` | E3 | cls, group: PeopleGroup |
| Hòa thượng Thích Bảo Nghiêm Trưởng Ban Hoằng Pháp | `003bdbf3-46d8-462d-adbf-d792444d07d5` | E4 | group: PeopleGroup |

### `School`

| Tên | `node_id` | Mức | Tín hiệu |
|---|---|---|---|
| Trường Tiểu Học Định Bình (Yên Định, Thanh Hóa) | `000236f3-8f20-4dfd-b36f-c4fb289c229f` | E2 | dang, group: School |
| Hệ thống Mầm non Quốc tế Pathway Tuệ Đức | `10c56583-c2b1-4fe5-9379-d63e2df990db` | E3 | cls, group: School |
| Trường Tiểu Học Võ Thị Sáu - Phường 16 (TP.HCM) | `011b4e7e-92b5-4688-b627-1262a332638a` | E4 | group: School |

### `Organization`

| Tên | `node_id` | Mức | Tín hiệu |
|---|---|---|---|
| Trường Sĩ quan Không quân (Việt Nam) | `0249c1b6-c4fe-415f-b829-22fa314678d6` | E1 | override: Organization; group: Activity |
| Nhóm nhạc Ngũ Cung | `00174f5c-f4f8-415d-9aa4-293bae815883` | L | cls, desc, llm, name: Organization; group: Person |
| Bầy Hầy (ban nhạc rock) | `51bb0813-0c16-4964-87d5-879c7f7d4d32` | C | desc, name: Organization; group: Person |

### `Company`

| Tên | `node_id` | Mức | Tín hiệu |
|---|---|---|---|
| Vinasecurity (Vingroup) | `04ad2472-ab99-4431-92d9-2353a863ba87` | E1 | override: Company; group: Activity |
| Grab | `1410ebb4-b50e-4344-af04-14e92141f8b5` | E1 | override: Company; group: Activity |
| Thái Bình Dương Security Sài Gòn | `1fe458a7-1a72-4a2c-887c-ba2b97e6029e` | E1 | override: Company; group: Activity |

### `Event`

| Tên | `node_id` | Mức | Tín hiệu |
|---|---|---|---|
| Vụ án Việt Á điều tra kit test COVID 2022 | `000226a9-924e-4c51-9831-d20b6f624e0a` | E1 | override: Event; group: Activity |
| Đám cưới Quang Hải – Chu Thanh Huyền 2024 | `288033c2-0847-4355-b513-8436ad3ba60a` | E1 | override: Event; group: Person |
| Tiger Translate | `10b31e6d-ce4b-454d-92ea-9f8f1cc91bfe` | L | cls, llm: Event; group: Person |

### `Activity`

| Tên | `node_id` | Mức | Tín hiệu |
|---|---|---|---|
| Võ Bình Định (luyện tập trên sân võ đường) | `1acc716d-f57e-48b0-af59-e21d8516f608` | L | group, llm: Activity; name: Person |
| Làm song loan | `01f0e64b-a722-4ea3-b6c9-45e6b925f640` | E3 | cls, group: Activity |
| Ăn bánh cốm đậu xanh | `0005d227-d9f3-4c13-89a3-c40a65a30c9f` | E4 | group: Activity |

### `Artifact`

| Tên | `node_id` | Mức | Tín hiệu |
|---|---|---|---|
| Áo bà ba bé gái | `001950c7-45c2-47bb-845f-224242a45b46` | E2 | dang, group: Artifact |
| Đồng phục nhân viên PNJ | `004581e2-0382-478b-88c6-0b357897b8b1` | L | group, llm: Artifact; ner: Person |
| Áo bà ba tay dài | `0102d668-1f7d-4aa5-a22e-4ec5e1c7c82f` | E3 | cls, group: Artifact |

### `Work`

| Tên | `node_id` | Mức | Tín hiệu |
|---|---|---|---|
| Nhạc đỏ | `33dffa50-df08-4392-8fcb-8cfc6d6cfd1c` | L | cls, llm: Work; group: Person |
| Cải lương Lá sầu riêng | `004a5e9b-5bcd-4bdc-b533-e8d138bd8162` | E3 | cls, group: Work |
| Múa Lập tịnh (dân tộc Dao) | `00913261-9dbe-4550-8f66-b079f4332543` | E4 | group: Work |

### `Place`

| Tên | `node_id` | Mức | Tín hiệu |
|---|---|---|---|
| Vọng Phu | `010f7241-27bf-4777-ad41-d924d1cc15f2` | L | cls, llm, ner: Place; group: Person |
| Vọng Phu | `462b6302-5a6d-480e-bcf7-48bc5409f5a5` | L | cls, llm, ner: Place; group: Person |

Chỉ có 2 node `Place`.
