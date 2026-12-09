# Gom node địa điểm: dạy thêm mô hình

Dành cho người đọc báo cáo kết quả bước gom node.

Cập nhật: 08/12/2026. **Trạng thái: đã áp vào `out/multi-update`** (người dùng đồng ý 08/12). Tóm tắt: "Việt Nam" từ 2.939 còn 674 nhóm (85% node chung một nhóm, trước 9%); tỉ lệ cặp trùng tên nằm chung nhóm từ 10% lên 73%; các cặp mô hình gộp đúng từ 91% trở lên ở các nhóm đo được; chưa đạt 100% và **259 tên bị chia nhiều hơn trước** (mục 7.9). Mọi nhãn trên data của mình do máy chấm (Codex), **không phải nhãn người**.

## 1. Vấn đề

Một địa điểm được nhắc ở nhiều dòng dữ liệu thì phải gom về một nhóm. Trên `out/multi-update`, 67.794 node địa điểm thành 13.781 nhóm, nhưng riêng tên **"Việt Nam"** (9.072 node, viết giống nhau từng ký tự) vỡ thành **2.939 nhóm**. "Hà Nội" (2.378 node) thành 249 nhóm.

Tình trạng cả ba loại có gom:

| Loại | Node → nhóm | Trong mọi cặp node trùng tên, tỉ lệ nằm chung nhóm | Nhóm "thừa" do một tên bị chia |
|---|---|---:|---:|
| Người | 49.866 → 29.905 | 54% | 8.921 (2.769 do node không được đem so) |
| Tổ chức | 42.771 → 32.581 | 90% | 1.108 (262 do node không được đem so) |
| Địa điểm | 67.794 → 13.781 | 10% | 7.448 (5 do node không được đem so) |

Tỉ lệ này **không phải độ đúng**: nhiều tên trùng là những đối tượng khác nhau (ví dụ "Huyện Châu Thành" có ở 10 tỉnh, "Nguyễn Văn Hùng" là nhiều người).

Ảnh hưởng tới graph: 582 cạnh quan hệ trỏ tới "Việt Nam" nằm rải trên 313 node.

## 2. Nguyên nhân (đã đo)

Mô hình không so tên. Nó so cả đoạn chữ của node:

```
[M] tên [/M] | Tiêu đề: <tên dòng> | Cùng dòng: <địa điểm khác của dòng> | <câu của dòng có tên>
```

Mã hóa lại các node "Việt Nam" bằng đúng mô hình đang dùng (điểm khớp bản đã ghi, lệch tối đa 0,0007):

| Phép thử | Kết quả |
|---|---|
| Hai node "Việt Nam" bất kỳ | một nửa số cặp chỉ được từ 0,76 trở xuống; **3,1%** đạt ngưỡng gộp 0,877 |
| Chỉ giữ tên và tên dòng | 45% đạt ngưỡng |
| Chỉ giữ tên, bỏ hết ngữ cảnh | **100%** đạt ngưỡng |

Ngữ cảnh lấn át tên. Lúc dạy, mỗi lô có cặp **trùng tên nhưng khác đối tượng**, nên mô hình học phải dựa vào ngữ cảnh; với địa danh chỉ có một (quốc gia, tỉnh) thì cách đó sai.

Đã loại trừ:

- **Dấu tiếng Việt:** cả 9.072 node cùng viết `Việt Nam` ở một dạng mã hóa ký tự; chỉ 2 node viết "Việt nam". Không tên địa điểm nào lệch dạng mã hóa.
- **Mỗi node chỉ được so với 50 node giống nhất:** so mọi cặp thì "Việt Nam" từ 2.939 còn 2.931 nhóm, gần như không đổi.

Số đo cũ không báo trước được: mô hình địa điểm chỉ được đo trên Wikipedia (đúng 99,2%, tìm ra 61,0%; riêng cặp trùng tên khác dòng tìm ra 70%). Cả bộ test chỉ có 5.633 node, ít hơn riêng số node "Việt Nam" của data mình.

## 3. Quyết định

Người dùng chọn ngày 08/12/2026: **chỉ dạy thêm mô hình bằng cặp Codex chấm, không thêm luật tay.** Phương án kết hợp luật cho tên trùng với mô hình đã được đề xuất và không được chọn.

Hệ quả cần nói rõ: mô hình **không bảo đảm được 100%** cho các node trùng tên.

## 4. Mô hình đang dùng (mốc so sánh)

| Mục | Giá trị |
|---|---|
| Bộ mã hóa gốc | `intfloat/multilingual-e5-base@d128750597153bb5987e10b1c3493a34e5a4502a` |
| Dữ liệu dạy | Wikipedia tiếng Việt (`viwiki-20261201`), `data/wiki-location`: 75.108 node train, 5.367 val, 5.633 test |
| Cách dạy | 2 lượt, 658 bước, lô 64, tốc độ học 2e-05, nhiệt độ 0,05, đoạn tối đa 256 token |
| Máy | RTX 4050 6 GB, 665 giây, đỉnh 3,3 GB bộ nhớ đồ họa |
| Ngưỡng gộp | 0,877 (chọn trên Wikipedia) |
| Chỗ lưu | `out/multi-update/entity/grouping-location/` |

## 5. Dữ liệu chấm và dạy trên data của mình

### 5.1. Người chấm

Codex CLI, model `gpt-6-luna`, mức suy luận `high`, 40 cặp mỗi lần, chạy trong một thư mục trống ở chế độ chỉ đọc. Codex không thấy điểm của mô hình, loại cặp hay mã node. Dữ liệu gửi ra ngoài, cho mỗi bên của cặp: tên, tên dòng, nhóm phân loại, địa điểm khác cùng dòng, mô tả ngắn của dòng, tối đa bốn câu có tên.

Mỗi file trộn thêm cặp đối chứng lấy từ Wikipedia (đã biết chắc đáp án) để kiểm người chấm.

### 5.2. Câu hỏi giao cho Codex

Định nghĩa "cùng một địa điểm" quyết định mô hình học gì, nên ghi đầy đủ (nguyên văn trong `src/entity/grouping/grade.py`):

- **same:** cùng một địa điểm, kể cả khi viết khác (viết tắt, tên cũ và mới, có hoặc không kèm "tỉnh", "thành phố", cách bỏ dấu).
- **different:** chắc chắn hai nơi khác nhau: hai huyện/xã trùng tên ở hai tỉnh; một tỉnh và thành phố, huyện cùng tên trong tỉnh đó; một tỉnh đã sáp nhập và tỉnh nhận sáp nhập; một địa phương và đường, công trình, trường học mang tên đó.
- **unsure:** không đủ thông tin.
- Tên chỉ một nơi duy nhất (quốc gia, châu lục, vùng, tỉnh, thành phố lớn, địa danh nổi tiếng): cùng tên là cùng một nơi, dù hai dòng kể hai chuyện không liên quan.
- Tên nhiều nơi cùng mang (huyện, quận, xã, phường, thôn, đường, địa danh nhỏ): cần ngữ cảnh cho thấy cùng một nơi.
- Được dùng hiểu biết chung khi chắc chắn; không đoán. Đánh dấu riêng nếu tên không phải địa điểm (ví dụ bị cắt ra từ tên khác).

### 5.3. Mẫu đo (không bao giờ đem dạy)

Rút bằng `group-pairs` kiểu "tìm", không phụ thuộc mô hình đã dạy, seed 1. Dòng dữ liệu được chia cố định thành hai phần theo mã dòng.

| File trong `eval/grouping-location/` | Dùng để | Cặp | Đối chứng |
|---|---|---:|---:|
| `find-calibration.json` | chọn ngưỡng | 450 (150 trùng tên khác dòng, 150 khác tên, 150 cùng dòng) | 24 |
| `find-test.json` | đếm số cặp đúng tìm ra | 450 (cùng cơ cấu) | 24 |

### 5.4. Cặp để dạy (lứa 1)

`eval/grouping-location/train/machine-labels-train-1.json`: 4.500 cặp (tối đa 1.500 mỗi loại: cùng dòng; khác tên mà mô hình hiện tại thấy giống; trùng tên khác dòng) và 34 cặp đối chứng. Các tên thay phiên nhau để một địa danh đông không chiếm hết mẫu.

### 5.5. Chống lẫn dữ liệu giữa bộ dạy và bộ đo

Một node chỉ được dạy khi dòng của nó thuộc phần "chọn ngưỡng" và nó không chung **dòng, tên dòng, câu hay tên địa điểm** với node nào trong mẫu đo. Code tự chặn lúc rút cặp, lúc dạy (`--measured`) và lúc đo.

Hệ quả riêng của địa điểm: địa danh lặp rất nhiều nên chỉ còn **10.814 trên 67.794 node (4.412 tên)** được dạy. Các tên đông nhất ("Việt Nam", "Hà Nội", "Mỹ", "Pháp", "Trung Quốc", "Thanh Hóa", "Nghệ An", "TP.HCM", "Huyện Châu Thành") đều nằm trong mẫu đo nên **không được dạy**. Kết quả trên các tên này vì thế cho biết mô hình có học được cách làm chung hay không.

## 6. Mức đạt, ghi trước khi rút mẫu

1. Ngưỡng gộp chọn trên `find-calibration`: trong các ngưỡng mà mỗi nhóm cặp đúng trên 88% (mức đạt cộng 3 điểm dự phòng), lấy ngưỡng tìm được nhiều cặp đúng nhất. Không đòi thêm "tìm được ít nhất bằng cách gộp mọi tên trùng" (`group-calibrate --precision-only`; ngày 08/12 sửa lệnh này để chế độ đó áp cả lúc chọn ngưỡng, trước chỉ áp lúc chấm cổng).
2. Chấm cổng trên một mẫu mới rút từ chính các cặp mô hình mới **đã gộp**, thuộc phần chấm cổng và không dính gì đã dạy. **Đạt khi mọi nhóm cặp đúng trên 85%** (mức người dùng đã chọn cho tổ chức).
3. Báo kèm: số cặp đúng tìm ra trên `find-test`, so với mô hình đang dùng và với cách gộp mọi tên trùng; số nhóm của vài tên đông ("Việt Nam", "Hà Nội", "Huyện Châu Thành" — tên cuối phải vẫn tách theo tỉnh).
4. Chưa ghi đè `out/multi-update` và chưa chạy lại bước quan hệ khi người dùng chưa đồng ý.

## 7. Kết quả

### 7.1. Nhãn của mẫu đo

| Loại cặp | Chọn ngưỡng: same / different / unsure | Đếm cặp tìm ra: same / different / unsure |
|---|---:|---:|
| Trùng tên, khác dòng | 139 / 9 / 2 | 137 / 9 / 4 |
| Khác tên | 21 / 127 / 2 | 22 / 126 / 2 |
| Cùng dòng | 4 / 146 / 0 | 6 / 144 / 0 |

Codex thấy 51 và 44 cặp có một tên không phải địa điểm (lỗi ở bước tách node).

**Kiểm người chấm:** mỗi file 21/24 cặp đối chứng khớp đáp án. Cả 6 cặp lệch đều là đáp án Wikipedia ghi "cùng một nơi" nhưng theo định nghĩa ở mục 5.2 là khác: thành phố San Mateo và quận San Mateo; thành phố Visakhapatnam và huyện cùng tên; huyện Fier và hạt Fier; quận Figeac và tổng Figeac. Không cặp "khác nhau" nào bị chấm thành "cùng".

### 7.2. Mốc: mô hình đang dùng (ngưỡng 0,877)

| Số đo | Chọn ngưỡng | Đếm cặp tìm ra |
|---|---:|---:|
| Trùng tên khác dòng: cặp đã gộp đúng | 98% (115/117) | 99% (112/113) |
| Khác tên: cặp đã gộp đúng | 88% (7/8) | 100% (11/11) |
| Cặp đúng tìm ra, tất cả | 122/164 | 125/165 |
| trong đó cặp trùng tên | 115/139 (83%) | 112/137 (82%) |
| trong đó cặp khác tên | 7/21 | 11/22 |
| Cách gộp mọi tên trùng tìm được | 139 | 137 |

| Tên | Node | Nhóm | Nhóm lớn nhất giữ |
|---|---:|---:|---:|
| Việt Nam | 9.072 | 2.939 | 9% |
| Hà Nội | 2.378 | 249 | 56% |
| Mỹ | 225 | 166 | 4% |
| Pháp | 176 | 102 | 13% |
| Thanh Hóa | 1.950 | 28 | 87% |
| Huyện Châu Thành (ở 10 tỉnh, nên có khoảng 10 nhóm) | 114 | 9 | 20% |

**Chỗ mẫu đo không thấy được lỗi:** mẫu đo cho các tên thay phiên nhau, mỗi tên góp chừng một cặp, nên ở đó mô hình hiện tại đã tìm ra 82–83% cặp trùng tên đúng. Lỗi người dùng thấy tập trung ở vài tên rất đông, xuất hiện trong nhiều ngữ cảnh không liên quan. Vì vậy bảng theo tên ở trên được dùng làm thước đo chính, bên cạnh số đo theo cặp.

### 7.3. Nhãn của cặp dạy (lứa 1)

| Loại cặp | same | different | unsure |
|---|---:|---:|---:|
| Trùng tên, khác dòng | 1.390 | 82 | 28 |
| Khác tên | 253 | 1.219 | 28 |
| Cùng dòng | 119 | 1.376 | 5 |

Đối chứng đúng 31/34. 684 cặp (15%) có một tên không phải địa điểm; vẫn dùng để dạy như cách đã làm với tổ chức. Cặp "unsure" và cặp đối chứng không dùng. Chấm mất 38 phút.

### 7.4. Vòng 1: dạy chung Wikipedia và cặp thật

Cấu hình giống mô hình tổ chức đang dùng: lấy trung bình cả đoạn, 3 lượt, lô 64, tốc độ học 3e-05; các lô cặp thật (32 cặp) xen đều giữa các lô Wikipedia (`data/wiki-location`). Mốc giữa của cặp thật là 0,7. Mô hình ở `out/location-train/joint1/`.

**Dạy:** 4.439 cặp thật (1.762 "same"), 0 cặp phải loại vì dính bộ đo; 1.404 lô, 1.293 giây, đỉnh 3,3 GB bộ nhớ đồ họa.

**Wikipedia test** (ngưỡng 0,884): đúng 99,7%, tìm ra 56,2%; cặp trùng tên khác dòng tìm ra 64,3%. Tương đương mô hình cũ (99,2% / 61,0% / 70%); Wikipedia không đo được lỗi đang sửa.

**Chọn ngưỡng** (`--precision-only --margin 0.03 --lowest 0.75`; mức thấp nhất được nâng từ 0,50 lên 0,75 vì gom tới mức thấp với 67.794 node dễ hết RAM):

| Ngưỡng | Trùng tên khác dòng | Khác tên | Cùng dòng | Cặp đúng tìm ra (trên 164) |
|---|---:|---:|---:|---:|
| 0,75 | 96% (137/142) | 81% (17/21) | 0/3 | 154 |
| 0,80 | 97% (133/137) | 89% (17/19) | 0/1 | 150 |
| 0,85 | 99% (133/135) | 88% (14/16) | 0/1 | 147 |
| **0,895 (được chọn)** | 98% (127/129) | 92% (12/13) | không có | 139 |
| 0,95 | 100% (109/109) | 100% (3/3) | không có | 112 |

Ngưỡng bị đẩy lên 0,895 chủ yếu do các nhóm chỉ có 1–6 cặp ("cùng dòng", "được nhắc nhiều"); mẫu đo ít cặp loại này vì trong data địa điểm chúng hầu hết là khác nơi.

**Gom thử cả data ở 0,895** (vào `out/location-train/joint1/preview`, không đụng `out/multi-update`):

| Số đo | Mô hình đang dùng | Vòng 1 |
|---|---:|---:|
| Số nhóm | 13.781 | 9.150 |
| Cặp đúng tìm ra trên `find-test` (165) | 125 | 139 (gộp mọi tên trùng: 137) |
| trong đó trùng tên (137) | 112 | 128 |
| Việt Nam: số nhóm / nhóm lớn nhất | 2.939 / 9% | 369 / 93% |
| Hà Nội | 249 / 56% | 49 / 91% |
| Mỹ | 166 / 4% | 80 / 39% |
| Pháp | 102 / 13% | 46 / 59% |
| Thanh Hóa | 28 / 87% | 7 / 98% |
| Huyện Châu Thành (10 tỉnh) | 9 / 20% | 4 / **67% — gộp nhầm** |

"Việt Nam", "Hà Nội", "Mỹ", "Pháp", "Thanh Hóa" không được dạy (mục 5.5), nên đây là mức mô hình tự suy ra.

**Kiểm gộp nhầm giữa các tỉnh.** Dùng 9.163 node huyện, quận, xã biết chắc tỉnh (tỉnh ghi trong ngoặc ở tên dòng trường học); chỉ dùng để kiểm, không dùng khi gom.

| | Mô hình đang dùng | Vòng 1 |
|---|---:|---:|
| Nhóm trộn nhiều tỉnh | 5 | 2 |
| Node nằm nhầm tỉnh | 40 (0,4%) | 67 (0,7%) |
| Cùng huyện cùng tỉnh bị chia (số nhóm thừa) | 30 | 1 |

Nhầm của vòng 1 gần như dồn vào một nhóm "Huyện Châu Thành" gộp nhiều tỉnh (Tiền Giang, Bến Tre, An Giang, Kiên Giang, Sóc Trăng…); nhóm còn lại là "Huyện Bảo Lâm" (Lâm Đồng và Cao Bằng), mô hình cũ cũng sai.

### 7.5. Chấm cổng lần 1 (vòng 1, ngưỡng 0,895): không đạt

Mẫu mới 665 cặp mô hình đã gộp (`machine-labels-gate-1.json`, seed 1), không dính gì đã dạy; đối chứng đúng 21/24.

| Nhóm cặp | Đúng / sai / không rõ | Độ đúng |
|---|---:|---:|
| Trùng tên, khác dòng | 421 / 7 / 3 | 98,4% |
| Khác tên | 140 / 25 / 4 | **84,8%** |
| Cùng dòng | 62 / 3 / 0 | 95,4% |
| Ít thông tin | 552 / 30 / 7 | 94,8% |
| Được nhắc nhiều | 130 / 6 / 1 | 95,6% |

Trượt vì nhóm "khác tên" thiếu một cặp (cần 141/165). Trong 35 cặp gộp sai, 18 cặp có một tên không phải địa điểm ("Khmer", "Việt Nam (người mẹ tảo tần)", "Huế (tím-vàng)"), phần còn lại chủ yếu lẫn cấp hành chính (tỉnh Yên Bái và thành phố Yên Bái, đường Lê Văn Lương ở Hà Nội và ở TP.HCM, Huyện Châu Thành của hai tỉnh).

Xử lý, ghi trước khi xem số: giữ mô hình; mẫu cổng này chuyển sang phần chọn ngưỡng; chọn lại ngưỡng theo cùng luật; chấm trên mẫu cổng mới (seed 2) không dính các cặp trên.

### 7.6. Vòng 2: cùng mô hình, ngưỡng chọn lại (0,92)

Chọn trên `find-calibration` cộng mẫu cổng 1. Độ đúng nhóm "khác tên" gần như không đổi theo ngưỡng (84% ở 0,75; 87% ở 0,90; 88% ở 0,95), nên nâng ngưỡng chủ yếu làm mất cặp đúng.

| Số đo | Mô hình đang dùng | Vòng 1 (0,895) | Vòng 2 (0,92) |
|---|---:|---:|---:|
| Số nhóm | 13.781 | 9.150 | 10.683 |
| Cặp đúng tìm ra trên `find-test` (165) | 125 | 139 | 125 |
| trong đó trùng tên (137) / khác tên (22) | 112 / 11 | 128 / 9 | 118 / 6 |
| Việt Nam: số nhóm / nhóm lớn nhất | 2.939 / 9% | 369 / 93% | 674 / 85% |
| Hà Nội | 249 / 56% | 49 / 91% | 73 / 84% |
| Mỹ | 166 / 4% | 80 / 39% | 102 / 14% |
| Pháp | 102 / 13% | 46 / 59% | 62 / 36% |
| Huyện Châu Thành | 9 / 20% | 4 / 67% | 8 / 29% |
| Node huyện nằm nhầm tỉnh | 0,4% | 0,7% | 0,2% |

### 7.7. Chấm cổng lần 2 (vòng 2, ngưỡng 0,92): đạt

Mẫu mới 600 cặp (`machine-labels-gate-2.json`, seed 2), không dùng cặp nào đã xem trước đó; đối chứng đúng 22/24. Lệnh đo xác nhận 0 node đo bị lẫn với 5.989 node đã dạy.

| Nhóm cặp mô hình đã gộp | Đúng / sai / không rõ | Độ đúng |
|---|---:|---:|
| Trùng tên, khác dòng | 422 / 10 / 8 | 97,7% |
| Khác tên | 142 / 14 / 4 | 91,0% |
| Ít thông tin | 515 / 21 / 12 | 96,1% |
| Được nhắc nhiều | 144 / 3 / 1 | 98,0% |
| Cùng dòng | không có cặp nào | **chưa đo ở lần này** |

Ở ngưỡng 0,92 mô hình gộp rất ít cặp cùng dòng, và mẫu này không rút được cặp nào. Lần 1 (ngưỡng 0,895) nhóm đó đúng 95,4% (62/65); trên phần chọn ngưỡng ở 0,92 đúng 34/34.

Tổng cộng hai lần chấm cổng, một lần trượt.

### 7.8. Áp vào `out/multi-update`

- Gom lại 67.794 node địa điểm thành 10.683 nhóm (trước 13.781); kết quả giống hệt bản đã chấm cổng.
- 582 đầu cạnh trỏ tới "Việt Nam": từ 313 node graph còn 61, node đông nhất giữ 85% (trước 17%). "Hà Nội": từ 181 còn 58, node đông nhất giữ 78% (trước 33%).
- Bước quan hệ hỏi thêm Jev 2.554 cặp chưa từng hỏi (385.327 token, khoảng 0,016 USD). Cạnh: 14.873 → **14.712**; địa điểm – địa điểm 1.299 → 992 (gộp nhóm làm mất cạnh trùng), người – địa điểm 2.900 → 2.980, tổ chức – địa điểm 2.297 → 2.363 (hỏi trên cặp mới và câu bằng chứng khác, nên Jev nhận thêm một số cạnh). Cạnh người – người, người – tổ chức, tổ chức – tổ chức, chức vụ và ngày không đổi. 0 cạnh tự nối, 0 cặp thực thể trùng; `contract.check` 0 lỗi.
- Mô hình và báo cáo cũ giữ ở `out/location-train/old/` để lùi lại được.
- **Giao diện tái hiện được:** từ một bản sao đã xóa hết kết quả, bấm ghi node → gom ba loại → quan hệ cho 18 file kết quả và báo cáo quan hệ giống hệt từng byte, 0 câu phải hỏi Jev. Giao diện được khởi động lại trước bước gom địa điểm để đủ RAM. Việc giống hệt dựa trên cache có sẵn; máy không có cache phải trả tiền Jev lại và kết quả có thể lệch.

### 7.9. Chỗ còn yếu

- **259 tên lặp lại bị chia nhiều hơn trước** (531 tên tốt hơn, 2.465 như cũ), trong đó có vài tỉnh (đo sau khi áp, chưa có trong bảng người dùng xem lúc đồng ý):

| Tên | Số nhóm: cũ → mới | Nhóm lớn nhất: cũ → mới |
|---|---|---|
| Vĩnh Phúc (273 node) | 11 → 19 | 79% → 38% |
| Thái Bình (470) | 22 → 27 | 63% → 42% |
| Bình Phước (175) | 10 → 14 | 52% → 30% |
| Vĩnh Long (164) | 14 → 16 | 51% → 32% |
| Đồng Tháp (227) | 9 → 17 | 47% → 35% |

- **Không đạt 100%.** "Việt Nam" còn 674 nhóm; "Mỹ" còn 102 nhóm (nhóm lớn nhất 14%), "Pháp" 62 nhóm (36%).
- **Tên viết khác không được nối, cả trước lẫn sau:** "VN" với "Việt Nam", "Thành phố Hồ Chí Minh" và "Sài Gòn" với "TP.HCM", "Hoa Kỳ" với "Mỹ", "Thanh Hoá" với "Thanh Hóa" (đặt dấu khác chỗ). Trên mẫu đo, cặp khác tên tìm ra 6/22 (mô hình cũ 11/22).
- **Trùng tên giữa các tỉnh:** còn một nhóm "Huyện Châu Thành" gộp Tiền Giang, Kiên Giang, Hậu Giang (17 node nhầm).
- Nhóm cặp "cùng dòng" không có mẫu ở lần chấm cổng đạt.
- Nhãn do Codex chấm, chưa có người chấm.
- 15% cặp có tên không thật sự là địa điểm (lỗi bước tách node); gom không sửa được.

Hướng cho vòng sau, nếu muốn cao hơn: dạy thêm lứa cặp rút từ chính các chỗ đang gộp và các cặp tên viết khác; hoặc cho phép dạy trên các tên rất đông (đổi lại các tên đó không còn đo được khách quan).

## 8. Chạy lại

```bash
# mẫu đo
.venv/bin/python -m src.entity group-pairs --type Location --out out/multi-update --data data/branch_B.jsonl \
    --to eval/grouping-location --per 150 --seed 1 --control-count 24
.venv/bin/python -m src.entity group-grade eval/grouping-location/find-calibration.json eval/grouping-location/find-test.json

# cặp dạy lứa 1
.venv/bin/python -m src.entity group-pairs --type Location --out out/multi-update --data data/branch_B.jsonl \
    --to eval/grouping-location/train --train --avoid eval/grouping-location/find-calibration.json \
    eval/grouping-location/find-test.json --per 1500 --seed 1 --name machine-labels-train-1 \
    --model out/multi-update/entity/grouping-location/model --control-count 34
.venv/bin/python -m src.entity group-grade eval/grouping-location/train/machine-labels-train-1.json

# dạy, đo Wikipedia
.venv/bin/python -m src.entity group-train --kind Location --data data/wiki-location --out out/location-train/joint1/model \
    --pooling mean --epochs 3 --lr 3e-5 --pairs eval/grouping-location/train/machine-labels-train-1.json \
    --real out/multi-update --measured eval/grouping-location/find-calibration.json eval/grouping-location/find-test.json \
    --dump viwiki-20261201 --dump-sha1 d0b4849bfc788fb144d90d95a09858eb7940dc7e
.venv/bin/python -m src.entity group-eval --kind Location --data data/wiki-location --modes mean span marked \
    --trained out/location-train/joint1/model --out out/multi-update --report out/location-train/joint1-r2/eval.json

# chọn ngưỡng và chấm cổng lần 2 (cần khoảng 7 GB RAM trống)
.venv/bin/python -m src.entity group-calibrate --type Location --out out/multi-update --model out/location-train/joint1/model \
    --report out/location-train/joint1-r2/eval.json \
    --pairs eval/grouping-location/find-calibration.json eval/grouping-location/machine-labels-gate-1.json \
    --gate eval/grouping-location/machine-labels-gate-2.json --margin 0.03 --precision-only --lowest 0.75

# gom thử ra thư mục riêng
.venv/bin/python -m src.entity group --type Location --out out/multi-update --to out/location-train/joint1-r2/preview \
    --model out/location-train/joint1/model --report out/location-train/joint1-r2/eval.json
```

Codex không cho ra đúng từng nhãn khi chạy lại; các file nhãn đã chấm được lưu trong repo để đo lại được.
