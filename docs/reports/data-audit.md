# Kiểm tra lọc `branch_B.jsonl`: có lẫn với domain E và G không?

> **Cập nhật (04/12/2026).** Cột `node_type` của `record_flags.csv` nay chỉ còn rỗng hoặc `Other`; các giá trị `Organization`, `Company`, `Event` được đề xuất trong báo cáo này đã gộp vào `Other` (docs/contract.md mục 2.2, 2.12). Lý do từng dòng vẫn ở cột `reason`.

Ngày kiểm tra: 03/12/2026. Dữ liệu: `branch_B.jsonl`, `branch_E.jsonl`, `branch_G.jsonl` trong `All_batch_POC` (`data/branch_B.jsonl` giống hệt từng byte với bản B ở đó). Không file data nào bị sửa.

- Danh sách từng bản ghi bị gắn cờ: [branch_b_domain_audit.csv](../../contract/audit/branch_b_domain_audit.csv) (3.445 dòng)
- Script lọc, chạy lại được: [branch_b_domain_audit.py](../../contract/audit/branch_b_domain_audit.py)

```bash
python3 contract/audit/branch_b_domain_audit.py --batch-dir <thư mục chứa branch_B/E/G.jsonl>
```

## 1. Kết luận

| Câu hỏi | Trả lời |
|---|---|
| File B có bị trộn bản ghi của file E, G không? | **Không.** Không có bằng chứng nào về lẫn file. |
| Có thực thể nằm ở B mà E hoặc G cũng có không? | **Có.** Gồm trường học, đơn vị quân đội, chợ, làng nghề, chương trình, đám cưới người nổi tiếng, người được trao danh hiệu. |
| Có bản ghi ở B nhưng nội dung hợp với E hoặc G hơn không? | **Có, 362 bản ghi (0,33%)**: 266 nghiêng về G, 96 nghiêng về E. Thêm 302 bản ghi vùng xám. |
| Có lỗi dữ liệu thật không? | **Có, ít nhất 381 bản ghi**: mô tả nói về đối tượng khác, ghi chú biên tập lọt vào tên, ký tự Cyrillic, bản ghi thử. |
| "Vụ án Việt Á điều tra kit test COVID 2022" | **Không phải dòng bị lỗi hay lẫn file.** Đây là bản ghi bị xếp sai loại: một vụ án có tên riêng nằm trong nhóm hoạt động công an của B, trong khi G cũng có vụ này. |

**Nên làm:** gắn `node_type` và cờ lỗi, **không xóa dòng**, vì `docs/contract.md` yêu cầu `out/id_map.jsonl` đủ đúng 111.335 dòng.

Lưu ý khi đọc số: "lẫn domain" ở đây là đánh giá theo mô tả 3 domain trong `docs/brief.md` (B: con người; E: doanh nghiệp, kinh doanh, sản xuất; G: sự kiện, chương trình, hoạt động xã hội). Data không có nhãn đúng/sai sẵn, nên phần phân loại là luật lọc cộng với đọc tay.

## 2. Vụ Việt Á

**Bản ghi trong B**

| Thuộc tính | Giá trị |
|---|---|
| id | `000226a9-924e-4c51-9831-d20b6f624e0a` |
| tên | Vụ án Việt Á điều tra kit test COVID 2022 |
| path | B › Quân sự, an ninh & bảo vệ trật tự › Công an & cảnh sát › Hoạt động cảnh sát hình sự & điều tra tội phạm |
| tier | T5 |
| mô tả, `dang`, `source` | không có |

**Cùng vụ việc trong G** (3 bản ghi, bản thân chúng cũng trùng nhau), đều ở nhánh Dịch bệnh & khủng hoảng y tế:

| id (8 ký tự đầu) | tên | tier |
|---|---|---|
| `0fc17793` | Vụ Việt Á (kit xét nghiệm COVID-19) | T5 |
| `26c7f6e3` | Vụ Việt Á kit test Covid 2021-2022 | T5 |
| `bd161cf7` | Việt Á (kit test - lịch sử) | Tlast |

**Vì sao không phải lẫn file**

- Bản ghi có `attrs.branch = "B"`, path bắt đầu bằng `B ›`, và id không xuất hiện trong E hay G.
- Tên trong B khác tên của cả 3 bản ghi G, và nằm ở một nhánh phân loại chỉ B có. Không phải dòng bị chép sang.
- Nhánh con chứa nó có 52 bản ghi: 43 là hoạt động chung ("Lấy lời khai người làm chứng", "Thu dấu vân tay tại hiện trường"...), 9 là vụ việc có tên riêng. Vậy đây là một kiểu lặp lại, không phải một dòng lỗi đơn lẻ.

**9 vụ việc có tên riêng trong nhánh đó**

| id | tên |
|---|---|
| `000226a9` | Vụ án Việt Á điều tra kit test COVID 2022 |
| `2ee8d87a` | Công an triệt phá đường dây Vạn Thịnh Phát Trương Mỹ Lan 2022 |
| `a54ed073` | Công an Hà Nội bắt Trịnh Văn Quyết FLC 2022 |
| `e60780b7` | Công an khám xét trụ sở Tân Hoàng Minh 2022 |
| `f5ce1360` | Vụ án AIC bà Nguyễn Thị Thanh Nhàn |
| `d6c89757` | Vụ án Tịnh thất Bồng Lai Long An điều tra 2022 |
| `6da1970c` | Cảnh sát điều tra vụ thảm sát Bình Phước 2015 (Nguyễn Hải Dương) |
| `0291f830` | Cảnh sát truy nã Lê Văn Luyện vụ tiệm vàng Bắc Giang 2011 |
| `b3383bda` | Công an truy bắt nhóm tội phạm vụ Đồng Tâm 2020 |

**Đề xuất cho vụ Việt Á:** giữ dòng, gán `node_type = Event`, ghi nhận là cùng thực thể với 3 bản ghi G khi nối liên domain.

**Dễ nhầm, không liên quan vụ án:** `Việt Á Châu Security` (`f6f36da2`) là công ty bảo vệ; 21 tên chứa "Việt Á" trong E không tên nào nhắc kit test, COVID hay xét nghiệm. `Phan Quốc Việt (Việt Á)` (`5600addf`, `06c40897`) là người, nằm ở B là đúng (2 dòng này là bản sao nội bộ trong B).

## 3. Kiểm tra lẫn file

| Phép kiểm | B | E | G |
|---|---:|---:|---:|
| Số dòng | 111.335 | 258.074 | 98.096 |
| Lỗi đọc JSON | 0 | 0 | 0 |
| ID trùng trong cùng file | 0 | 0 | 0 |
| `attrs.branch` đúng với file | 100% | 100% | 100% |
| Path bắt đầu đúng chữ cái domain | 111.332 | 258.072 | 98.096 |
| Không có path | 3 | 2 | 0 |

- ID chung giữa B và E: **0**. Giữa B và G: **0**.
- Tên nhóm cấp 1 chung giữa B và E, B và G: **không có**.
- 3 dòng B không có path đều là tên người (Đặng Thị Thúy, Trần Văn Ơn, Phùng Tiến Minh).
- 9.844 dòng B có `attrs.g500k_hold`: cả 9.844 trỏ về một bản ghi **khác trong B** có cùng tên. Đây là bản sao nội bộ của B, không đến từ domain khác.

## 4. Thống kê kết quả lọc

3.445 / 111.335 bản ghi (3,09%) có ít nhất một cờ. Mỗi bản ghi chỉ tính một lần theo cờ chính; cờ phụ nằm ở cột `tat_ca_co` trong CSV.

| Nhóm | Cờ chính (`co_chinh`) | Cao | Trung bình | Thấp | Tổng | Gợi ý |
|---|---|---:|---:|---:|---:|---|
| **Sai loại** | `SU_KIEN` | 11 | 59 | 0 | 70 | G |
| | `CHUONG_TRINH` | 4 | 93 | 0 | 97 | G |
| | `CO_QUAN_TO_CHUC` | 48 | 40 | 11 | 99 | G |
| | `DOANH_NGHIEP` | 17 | 54 | 4 | 75 | E |
| | `GHEP_CONGTY_NGUOI` | 21 | 0 | 0 | 21 | tách E + B |
| **Trùng thực thể** | `TRUNG_THUC_THE` | 28 | 0 | 0 | 28 | E, G |
| | `TRUNG_TRUONG` | 151 | 314 | 528 | 993 | chủ yếu G |
| | `TRUNG_NGUOI_VOI_G` | 0 | 1.402 | 0 | 1.402 | **giữ ở B** |
| **Vùng xám** | `SAN_PHAM_DICH_VU` | 0 | 0 | 133 | 133 | E |
| | `CONG_DONG_MANG` | 0 | 0 | 104 | 104 | G |
| | `THANH_TICH` | 0 | 0 | 40 | 40 | G |
| | `ESPORTS_ORG` | 0 | 0 | 25 | 25 | E |
| **Lỗi dữ liệu** | `TEN_LOI` | 297 | 0 | 0 | 297 | sửa tên |
| | `MOTA_NHAM_NGUOI` | 0 | 27 | 0 | 27 | sửa mô tả |
| | `MOTA_KHAC_LOAI` | 23 | 0 | 0 | 23 | sửa mô tả hoặc tên |
| | `MOTA_RAC` | 6 | 0 | 0 | 6 | bỏ mô tả |
| | `BAN_GHI_TEST` | 0 | 5 | 0 | 5 | xem lại |
| **Tổng** | | | | | **3.445** | |

Số dòng tính cả bản sao. Ví dụ `GHEP_CONGTY_NGUOI` có 21 dòng nhưng 11 tên khác nhau.

### Theo nhóm cấp 1 của B

"Chỉ trùng" là trùng thực thể và không dính cờ sai loại. "Lỗi" đếm cả cờ phụ.

| Nhóm cấp 1 | Số dòng | Có mô tả | Sai loại | Chỉ trùng | Trùng trường | Người trùng G | Vùng xám | Lỗi |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Người nổi tiếng & nhân vật công chúng | 44.946 | 19.441 | 51 | 0 | 0 | 1.050 | 65 | 255 |
| Học tập & Giáo dục | 27.501 | 926 | 0 | 0 | 993 | 0 | 0 | 120 |
| Quân sự, an ninh & bảo vệ trật tự | 4.712 | 45 | 126 | 0 | 0 | 351 | 3 | 1 |
| Trang phục & diện mạo | 3.960 | 1.881 | 9 | 0 | 0 | 0 | 0 | 4 |
| Thủ công mỹ nghệ & nghề truyền thống | 3.111 | 403 | 0 | 7 | 0 | 0 | 0 | 0 |
| Chân dung & nhóm người | 2.865 | 448 | 0 | 0 | 0 | 1 | 0 | 0 |
| Sức khỏe & chăm sóc bản thân | 2.771 | 11 | 6 | 0 | 0 | 0 | 22 | 0 |
| Nông nghiệp & sinh kế nông thôn | 2.414 | 26 | 0 | 0 | 0 | 0 | 0 | 0 |
| Nghề nghiệp & lao động | 2.317 | 23 | 0 | 2 | 0 | 0 | 0 | 0 |
| Giải trí & đời sống tinh thần | 2.180 | 5 | 38 | 0 | 0 | 0 | 27 | 0 |
| Sinh hoạt & gia đình | 2.063 | 2 | 0 | 0 | 0 | 0 | 0 | 0 |
| Giao thông & đi lại thường nhật | 1.979 | 20 | 34 | 0 | 0 | 0 | 2 | 0 |
| Đời sống số & công nghệ cá nhân | 1.666 | 4 | 0 | 0 | 0 | 0 | 117 | 0 |
| Ẩm thực & ăn uống của con người | 1.648 | 99 | 2 | 14 | 0 | 0 | 0 | 0 |
| Thể thao & vận động | 1.232 | 192 | 18 | 0 | 0 | 0 | 0 | 0 |
| Biểu diễn nghệ thuật & văn nghệ | 1.051 | 580 | 6 | 0 | 0 | 0 | 0 | 0 |
| Đời sống tâm linh & tín ngưỡng cá nhân | 867 | 61 | 0 | 0 | 0 | 0 | 0 | 0 |
| Thiện nguyện & hoạt động cộng đồng | 837 | 23 | 43 | 4 | 0 | 0 | 0 | 0 |
| Vòng đời & nghi lễ | 727 | 169 | 10 | 1 | 0 | 0 | 0 | 0 |
| Quan hệ & cộng đồng | 710 | 0 | 3 | 0 | 0 | 0 | 53 | 0 |
| Chăm sóc & nuôi dưỡng người thân | 621 | 29 | 0 | 0 | 0 | 0 | 12 | 0 |
| Di cư & đời sống xa xứ | 535 | 2 | 3 | 0 | 0 | 0 | 0 | 0 |
| Tệ nạn, vi phạm & khủng hoảng cá nhân | 317 | 1 | 13 | 0 | 0 | 0 | 1 | 0 |
| Đời sống công sở & lao động trí óc | 302 | 2 | 0 | 0 | 0 | 0 | 0 | 1 |
| (không có path) | 3 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| **Tổng** | **111.335** | **24.393** | **362** | **28** | **993** | **1.402** | **302** | **381** |

## 5. Bản ghi sai loại (362)

| Loại | Số dòng | Ví dụ |
|---|---:|---|
| Vụ án, vụ việc, tang lễ, đám cưới, diễu binh cụ thể | 70 | `d6c89757` Vụ án Tịnh thất Bồng Lai; `f852a16c` Vụ 39 người Việt chết container Anh Quốc 2019; `d4cba9ec` Đám cưới Trấn Thành và Hari Won; `0b49aa0a` Lễ tang Đại tướng Võ Nguyên Giáp |
| Chương trình, chiến dịch, phong trào, lễ hội, hội thi | 97 | `51125408` Chiến dịch Mùa hè xanh; `c8b1afbe` Chương trình Cặp lá yêu thương; `a97015a1` Vietnam Comic Con |
| Đơn vị quân đội, cơ quan, quỹ, hội, câu lạc bộ | 99 | Sư đoàn, Lữ đoàn, Quân khu, Học viện quân sự; `b6a61384` Cục Trẻ em; `34d6fe43` Quỹ cơm có thịt |
| Công ty, thương hiệu, cơ sở kinh doanh | 75 | Công ty bảo vệ (Vinasecurity, G4S...), hãng taxi và gọi xe (Mai Linh, Vinasun, Xanh SM, Grab), trung tâm game, thương hiệu cổ phục |
| Tên ghép công ty và người | 21 | BRG, REE, PNJ, Vĩnh Hoàn, HDBank, VietJet Air, IPP, TTC AgriS, Vinamilk, TH True Milk, NextTech |

Hai điểm cần cân nhắc:

- **Đơn vị quân đội:** B có hẳn nhánh "Quân sự, an ninh", nên đây là hai domain phân loại chồng lên nhau hơn là B sai. 48 trong 99 dòng nhóm cơ quan/tổ chức có bản ghi cùng thực thể ở G.
- **Tên ghép** (ví dụ "BRG Group - ..."): nên tách thành một `Person` và một `Company`, nối bằng quan hệ làm việc.

## 6. Trùng thực thể giữa B và E, G

### 6.1. Có bản ghi đối chiếu cụ thể (không tính trường và người): 88 dòng

Gồm 28 dòng `TRUNG_THUC_THE` và 60 dòng đã xếp vào nhóm sai loại ở mục 5.

| Thực thể | B | E hoặc G |
|---|---|---|
| Làng đá mỹ nghệ Non Nước | `19f6b646`, `4bc4b7ab` | E `61c6d406` |
| Làng thêu Quất Động | `9480a431`, `a2ce8992` | E `ad93a19f` |
| Chợ nổi Ngã Bảy | `f358edda` | E `616f73d8` |
| Chợ hoa Hồ Thị Kỷ | `2bf4d959`, `d336ac31` | E `6775d346` |
| Chợ phiên Quản Bạ | `7980a2a9`, `8d482917` | E `09b4a47b`, G `1616bbb7` |
| Grab | `1410ebb4` | E `6e673574` |
| Phúc Long (trà sữa) | `f0900ef1` | E `9eb75c8f` |
| Đám cưới Trấn Thành và Hari Won | `d4cba9ec`, `dbe3c733` | G `a3a88b5c` |
| Quỹ, học bổng Vừ A Dính | `5ea89c84` | G `a6b10056` |
| Chương trình Cặp lá yêu thương | `c8b1afbe` | G `d50a5239` |

### 6.2. Trường học: 994 dòng (993 cờ chính, 1 bản ghi "Demo")

Ghép theo tên đã chuẩn hóa (mở viết tắt THCS, THPT, PTDTNT...). Cặp ghi hai địa điểm khác nhau bị loại.

| Độ tin cậy | Nghĩa | Số dòng cờ chính |
|---|---|---:|
| Cao | Khớp đến quận/huyện, hoặc tên tự định danh được (ví dụ "... tỉnh Sóc Trăng") | 151 (144 G, 7 E) |
| Trung bình | Chỉ khớp đến tỉnh/thành, hoặc cả hai không ghi địa điểm | 314 (292 G, 20 E, 2 cả hai) |
| Thấp | Một bên không ghi địa điểm; **có thể là hai trường khác nhau** | 528 (398 G, 112 E, 18 cả hai) |

Chỉ nên tự động gộp mức "cao" và vẫn kiểm tra ngẫu nhiên. Trường học nằm ở B là theo thiết kế phân loại của B (27.501 dòng nhóm giáo dục; 16.422 dòng có `dang = Pháp nhân`). Vấn đề là G cũng chứa trường công và E chứa trường tư, nên team cần thống nhất domain nào giữ node `School`.

### 6.3. Người ở B cũng có trong nhóm giải thưởng, danh hiệu của G: 1.402 dòng

Chủ yếu là "Nghệ sĩ NSND/NSƯT X" và "Anh hùng LLVTND X". **Bản ghi B đúng chỗ, không cần chuyển.** Nên dùng danh sách này để nối quan hệ "người – danh hiệu" liên domain. Ghép theo tên nên có rủi ro trùng tên khác người.

### 6.4. Trông giống nhưng không phải trùng

- G có "Lễ hội / Lễ cưới người X", "CLB X", "Lễ giỗ tổ nghề X" trong khi B có trang phục, điệu múa, nghề X.
- E có "công ty X" trong khi B có cảnh "công nhân, nhân viên của X".
- "Phong trào Bình dân học vụ" (B) khác "Bình dân học vụ số" (G).
- "Cục trưởng X" (người) khác "Cục X" (cơ quan).

## 7. Lỗi dữ liệu

Danh sách đã chốt để pipeline dùng nằm ở `contract/record_flags.csv`. File đó **không** gắn cờ mô tả lệch cho 2 dòng Trương Mỹ Lan (`4234563a`, `95495f64`): mô tả là vụ án của chính người này, gắn cờ sẽ loại cả cạnh đúng.

### 7.1. Mô tả nói về đối tượng loại khác: 23 dòng

| id | Tên bản ghi | Mô tả thực ra nói về |
|---|---|---|
| `1a52f620` | Khổng Diễn | khí khổng (sinh học) |
| `17773d1c` | Kân (rapper) | hệ chữ Kana tiếng Nhật |
| `4bc8830d`, `95f7e649` | Trường Hải (xếp ở nhóm ca sĩ) | tập đoàn THACO |
| `5e9ab319`, `b453d8c3` | Vũ Văn Tiến | vụ thảm sát Bình Phước 2015 |
| `4234563a`, `95495f64` | Trương Mỹ Lan | vụ án Vạn Thịnh Phát (có liên quan, nhưng là vụ án chứ không phải tiểu sử) |
| `0f567fd0`, `e6060ef1` | Huỳnh Văn Sơn | Đại học Sư phạm TP.HCM |
| `62518de0` | Dior (streamer) | thương hiệu thời trang Dior |

Danh sách đầy đủ: lọc `MOTA_KHAC_LOAI` trong CSV.

### 7.2. Mô tả nói về người khác: 27 dòng. Mô tả là rác wiki: 6 dòng

Ví dụ: `27b5f416` Vũ Di Lượng mô tả Gia Cát Lượng; `9bf3d4b6` Hồ Trung Lượng mô tả Tôn Trung Sơn; `a90b7ca0` bà Nguyễn Thị Yến mô tả Nguyễn Thị Ánh Viên. Rác wiki là chữ ký trang thảo luận hoặc menu wiki.

Với cả 7.1 và 7.2: gắn cờ `name_description_mismatch` (hoặc cờ tương đương cho mô tả rác) để bước load bỏ các cạnh rút từ mô tả.

### 7.3. Lỗi trong tên

| Lỗi | Số dòng B | Ví dụ |
|---|---:|---|
| Ghi chú biên tập lọt vào tên | 190 | `31716d22` Nhạc sĩ Phạm Đức Huyến **(trùng)**; `ee0c6e55` Nhạc sĩ Huy Du **(giữ)**; `05514076` Nguyễn Thị Định (an ninh - **nếu trùng bỏ**) |
| Lặp chữ "Trường Trường" | 112 | `7e363913` Trường Trường PTCS DTBT Tây Sơn |
| Ký tự Cyrillic trộn trong chữ Latin | 15 | `c53ebc07` Phan Bá Tуấn; `7fc069ef` DJ Gатsby |
| Mã số trường lọt vào tên | 5 | `e2a7a3fd` ... Kỳ Sơn **(40000E19)** |

Ghi chú "(trùng)", "(giữ)" gợi ý một phần danh sách được đưa vào khi chưa làm xong bước khử trùng. Cyrillic làm tìm kiếm và ghép tên bị trượt. Nên bỏ các phần này khi chuẩn hóa tên, giữ tên gốc trong `aliases`.

Bốn loại lỗi tên gộp lại là 320 dòng khác nhau (297 mang cờ chính `TEN_LOI`, số còn lại mang cờ khác làm cờ chính). Tính cả lỗi mô tả và bản ghi thử, B có 381 dòng lỗi khác nhau.

### 7.4. Bản ghi thử: 5 dòng

"Trường ... Nguyễn Trãi **(TEST)** / **(Demo)**" (4 dòng, G cũng có bản "(Demo)") và "HỘI NGHỊ KHÁCH HÀNG ..." (`e2277fc7`).

## 8. Cách lọc và giới hạn

**Cách lọc**

1. Kiểm tra cấu trúc: ID, `attrs.branch`, tiền tố path, tên nhóm.
2. Ghép tên tự động giữa B và E, G: trường học, đơn vị và địa danh nghề, người với danh hiệu.
3. Luật regex theo tên và nhóm cho sự kiện, tổ chức, doanh nghiệp.
4. Danh sách ID đọc tay cho vụ án, mô tả lệch và một số cặp trùng. Các luật và ID đều nằm trong script.

**Độ phủ: các con số là mức tối thiểu**

- Tôi đọc tay một mẫu ngẫu nhiên 300 bản ghi **không bị gắn cờ** (ngoài nhóm giáo dục, rút trên bản lọc trước khi thêm cờ `TEN_LOI`). Có 3 trường hợp ranh giới còn sót về domain: `957c8689` Thủ tướng dự hội nghị thượng đỉnh ASEAN tại Lào 2024; `cad5141a` Lễ gia tiên Tăng Thanh Hà Louis Nguyễn; `a230c80a` Hành trình Người đẹp Nhân ái HHVN trồng cây xanh. Tức khoảng 1% (khoảng tin cậy 95%: 0,3% đến 2,9%, tương đương vài trăm đến khoảng 2.400 bản ghi), phần lớn là kiểu "cảnh chụp tại một sự kiện có tên".
- Mô tả lệch tên được tìm trong số mô tả không nhắc tới tên; mô tả sai nhưng có chung chữ với tên sẽ bị sót. Chỉ 24.393 bản ghi (21,9%) có mô tả để kiểm.
- Ghép trùng dùng so khớp chặt; tên viết khác nhiều sẽ không bắt được.
- Mức tin cậy là đánh giá của người lọc, chưa đối chiếu nguồn ngoài. Nên cho một người thứ hai gán nhãn thử vài trăm dòng trước khi áp dụng hàng loạt.

## 9. Đề xuất xử lý

| Ưu tiên | Việc | Lọc trong CSV |
|---|---|---|
| 1 | Gắn `name_description_mismatch` cho mô tả lệch | `MOTA_KHAC_LOAI`, `MOTA_NHAM_NGUOI`, `MOTA_RAC` |
| 1 | Dọn tên: ghi chú biên tập, Cyrillic, lặp chữ, mã số | `TEN_LOI` (xem cả cột `tat_ca_co`) |
| 2 | Gán `node_type` Event, Organization, Company cho bản ghi sai loại, không mặc định là Person hay hoạt động | 5 cờ nhóm "Sai loại", bắt đầu từ mức cao |
| 2 | Tách tên ghép công ty và người | `GHEP_CONGTY_NGUOI` |
| 3 | Thống nhất với team E, G cách nối cùng thực thể (trường, đơn vị, chợ, làng nghề, vụ việc) | `TRUNG_THUC_THE`, `TRUNG_TRUONG` mức cao |
| 4 | Quyết định chung cho vùng xám (app, dịch vụ, nhóm mạng, thành tích, đội esports) | 4 cờ vùng xám |
