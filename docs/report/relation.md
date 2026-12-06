# Quan hệ giữa người: báo cáo đo

Phạm vi hiện tại: quan hệ giữa hai người đã gom (`person_id`). Cách chạy và luồng xử lý: `src/relation/README.md`.

**Chưa có nhãn người.** Mọi con số đúng/sai dưới đây là máy chấm máy.

## 1. Kết quả chạy trên `out/`

| Bước | Số cặp còn lại |
|---|---|
| Hai người cùng có mặt trên một dòng | 7.004 |
| Qua bộ lọc trên máy (điểm ≥ 0,5) | 2.948 |
| Qua câu hỏi “có quan hệ trực tiếp không” (Jev ≥ 0,8) | 1.511 |
| Chọn được loại, ghi thành cạnh (Jev ≥ 0,9) | 1.403 |

1.858 trong 29.905 người có ít nhất một quan hệ. Jev tốn 966.100 token (0,0406 USD), tương đương khoảng 0,81 USD cho 1 triệu node theo mật độ cặp của data này.

## 2. Chấm thử bằng Codex (06/12/2026)

### 2.1. Cách chấm

- **Mẫu:** 400 cặp rút ngẫu nhiên từ 7.004 cặp, giữ đúng tỉ lệ bốn nhóm kết quả của máy; trong nhóm cạnh, giữ tỉ lệ các loại quan hệ. 240 cặp đã dùng để chỉnh ngưỡng bị loại khỏi phần rút.
- **Người chấm:** `codex-cli` 0.166.0, model `gpt-6-luna`, reasoning `high`, 15 lô.
- **Chấm mù:** Codex thấy nhóm, tên dòng, mô tả của dòng (có đánh dấu hai tên) và hai tên. Nó không thấy quyết định, điểm hay loại quan hệ của máy.
- **Định nghĩa “quan hệ trực tiếp” và 16 loại:** như câu hỏi của máy và `ontology/relation_types.yaml`; chỉ dựa vào chữ của dòng.
- Chạy trong thư mục trống, tắt công cụ chạy lệnh; nhật ký chỉ có câu trả lời.
- Trộn thêm **30 cặp đối chứng** là dòng bịa, biết chắc đáp án từ cách viết.
- Nội dung 400 + 30 mục được gửi tới Codex (dịch vụ ngoài).
- **Đọc lại:** Claude (cũng là máy) đọc các cặp Codex lệch với máy hoặc ghi “không rõ”, và đọc lướt các cặp hai bên đồng ý. Đổi đáp án ở 47 cặp (7 cạnh, 40 cặp máy đã bỏ). Số của cả hai cách đều ghi dưới đây.

### 2.2. Cặp đối chứng

| Đáp án đặt sẵn | Số cặp | Codex trả lời đúng |
|---|---|---|
| có quan hệ | 17 | 17; đúng loại 17; đúng chiều 9/9 |
| không có quan hệ (gồm 3 cặp cùng một người, 3 cặp có bên không phải người) | 13 | 12 |

Cặp sai: thầy giáo và trường mang tên một người; Codex gắn đúng cờ “không phải người” nhưng vẫn trả lời có quan hệ. Dòng bịa viết rõ hơn dữ liệu thật, nên bảng này chỉ cho thấy Codex không hiểu sai câu hỏi.

### 2.3. Kết quả chính

| Số đo | Codex | Đọc lại |
|---|---|---|
| Cạnh mà hai người đúng là có quan hệ (80 cạnh mẫu) | 87,5% (khoảng 95%: 78,5–93,1) | 85,0% (75,6–91,2) |
| Như trên, bỏ các cặp “không rõ” | 88,6% | 90,7% |
| Cạnh đúng cả quan hệ, loại và chiều | 83,8% (74,2–90,3) | 82,5% (72,7–89,3) |
| Trong các cạnh có quan hệ: đúng loại | 67/70 | 66/68 |
| Chiều của các loại có chiều, khi đúng loại | 36/36 đúng | 35/35 đúng |
| **Tỉ lệ bắt được** (ước tính cho cả 7.004 cặp) | **41,7%** (37,4–46,2) | **50,8%** (45,4–56,8) |
| Số cặp có quan hệ ước tính trong 7.004 cặp | khoảng 2.940 | khoảng 2.350 |

“Không rõ” được tính là chưa có quan hệ, trừ dòng thứ hai.

Theo nhóm kết quả của máy:

| Máy quyết | Cặp trong tập | Cặp trong mẫu | Codex: có quan hệ | Đọc lại: có | Đọc lại: không rõ |
|---|---|---|---|---|---|
| ghi cạnh | 1.403 | 80 | 70 | 68 | 5 |
| bỏ ở bộ lọc trên máy | 4.056 | 232 | 72 | 48 | 14 |
| bỏ ở câu hỏi có/không | 1.437 | 82 | 23 | 17 | 6 |
| bỏ ở bước chọn loại | 108 | 6 | 3 | 1 | 0 |

### 2.4. Cạnh theo loại (đọc lại)

| Loại máy ghi | Cạnh trong `out/` | Cạnh trong mẫu | Đúng quan hệ và loại | Không rõ | Không có quan hệ | Sai loại |
|---|---|---|---|---|---|---|
| Cha mẹ – con | 276 | 15 | 14 | 1 | 0 | 0 |
| **Vua, cấp trên – người dưới** | 248 | 14 | **7** | 3 | 4 | 0 |
| Cộng tác | 156 | 9 | 9 | 0 | 0 | 0 |
| Cùng nhóm | 139 | 8 | 6 | 0 | 2 | 0 |
| Vợ chồng | 134 | 7 | 7 | 0 | 0 | 0 |
| Anh chị em | 98 | 6 | 6 | 0 | 0 | 0 |
| Đóng vai | 81 | 4 | 4 | 0 | 0 | 0 |
| Thầy – trò | 67 | 4 | 4 | 0 | 0 | 0 |
| Hát, diễn, viết về | 50 | 3 | 1 | 2 | 0 | 0 |
| Cùng vụ việc | 39 | 2 | 1 | 0 | 0 | 1 |
| Đánh bại, đối đầu | 35 | 2 | 2 | 0 | 0 | 0 |
| Họ hàng khác | 34 | 2 | 1 | 0 | 0 | 1 |
| Kế vị, kế nhiệm | 21 | 2 | 2 | 0 | 0 | 0 |
| Bạn bè | 13 | 1 | 1 | 0 | 0 | 0 |
| Người yêu | 8 | 1 | 1 | 0 | 0 | 0 |

Mỗi loại chỉ vài cạnh (trừ vài loại đầu), nên đừng đọc thành độ đúng của từng loại.

### 2.5. Cạnh sai (đọc lại)

| Kiểu | Số cạnh | Ví dụ |
|---|---|---|
| Vua chỉ được nhắc làm mốc thời gian | 3 | “đỗ khoa 1481 dưới triều vua Lê Thánh Tông” thành quan hệ vua – tôi |
| Một bên không phải người | 3 | ban nhạc Ngọt; đạo Hòa Hảo; chức danh “Po Bac” |
| Hai tên là một người | 1 | “Lê Phát Đạt, tức Huyện Sỹ” thành cha – con (xác suất loại 0,93) |
| Sai loại | 2 | đệ tử trong dòng thiền ghi thành họ hàng; cùng đoạt giải ghi thành cùng vụ việc |
| Không rõ | 5 | giữ chức dưới đời một vua (3); tên tác phẩm trùng tên nhân vật (2) |

Loại “Vua, cấp trên – người dưới” yếu nhất: 7 đúng trong 14. Lỗi tập trung ở tiểu sử người đỗ đạt và quan lại, nơi tên vua đi kèm năm hoặc chức vụ.

### 2.6. Cặp bị bỏ sót (đọc lại)

Mẫu có 66 cặp có quan hệ mà máy không ghi: 48 mất ở bộ lọc trên máy, 17 ở câu hỏi có/không, 1 ở bước chọn loại. Ước tính trên cả tập: bắt được 51%, mất ở bộ lọc trên máy 36%, ở câu hỏi có/không 13%, ở bước chọn loại 1%.

| Loại (theo người chấm) | Mẫu: máy ghi cạnh | Mẫu: máy bỏ | Tỉ lệ bắt được (ước tính) |
|---|---|---|---|
| Cha mẹ – con | 14 | 3 | 82% |
| Cộng tác | 10 | 3 | 77% |
| Vợ chồng | 7 | 4 | 64% |
| Thầy – trò | 5 | 3 | 63% |
| Anh chị em | 6 | 4 | 60% |
| Vua, cấp trên – người dưới | 7 | 7 | 50% |
| **Cùng nhóm** | 6 | 25 | **19%** |
| Các loại còn lại | 13 | 17 | |

- **Cùng nhóm là chỗ mất nhiều nhất:** thành viên được liệt kê của một ban nhạc hay danh xưng (“đội hình 6 người”, “Thất hài đế”, “Tứ trụ”). 25 cặp bỏ sót này đến từ 15 dòng. Bỏ loại này ra thì tỉ lệ bắt được là khoảng 60% (theo Codex: 48%).
- **Đoạn văn đưa model không phải nguyên nhân:** 64 trong 65 cặp bỏ sót có trích dẫn thì câu nêu quan hệ đã nằm trong đoạn model đọc.
- **Bộ lọc trên máy** chấm thấp nhiều quan hệ viết rất rõ, ví dụ “A là em trai của B” được 0,49; điểm trung vị của cặp bị lọc nhầm là 0,24.

Nếu hạ ngưỡng bộ lọc trên máy (chỉ tính bước lọc; hai bước Jev sau đó vẫn bỏ thêm):

| Ngưỡng lọc | Cặp gửi Jev | Cặp có quan hệ còn giữ |
|---|---|---|
| 0,5 (đang dùng) | 2.948 | 64% |
| 0,3 | 4.645 | 78% |
| 0,2 | 5.328 | 88% |
| 0,1 | 6.000 | 94% |

Ở ngưỡng 0,2, số cặp gửi Jev tăng 81%; ước tính chi phí khoảng 1,1–1,5 USD cho 1 triệu node, vượt mức 1 USD. **Chưa đổi ngưỡng.** Nếu chọn ngưỡng trên mẫu này thì phải rút mẫu khác để đo.

### 2.7. Lỗi thấy từ bước trước

- **Một người hai tên chưa được gom:** Codex gắn cờ “cùng một người” cho 38/400 cặp (ước tính khoảng 670 trong 7.004 cặp). Thường là tên thật với nghệ danh, hiệu hoặc tên rút gọn trong cùng một dòng.
- **Node không phải người:** Codex gắn cờ cho 86/400 cặp (ước tính khoảng 1.500). Máy bỏ phần lớn, còn lọt 5 trong 80 cạnh mẫu.
- Hai cờ trên chưa được đọc lại từng cặp.

### 2.8. Câu bằng chứng

709 trong 1.403 cạnh có câu bằng chứng chỉ nêu một trong hai tên (người kia thường là chủ đề của dòng hoặc được gọi bằng đại từ). Trong 70 cạnh mẫu Codex nhận là có quan hệ, câu máy lưu chứa đoạn Codex trích ở 67. Một trường hợp câu lưu không cho thấy quan hệ: dòng “Hồ Mộ La”, quan hệ thầy – trò nằm ở câu “bà đã phát hiện và đào tạo… Hà Thủy” nhưng câu lưu là câu giới thiệu Hồ Mộ La.

### 2.9. Kết luận và giới hạn

- Trên mẫu mới, **độ đúng của cạnh gần với số đo lúc chỉnh ngưỡng** (88% có quan hệ, 83% đúng cả loại trên 240 cặp). **Tỉ lệ bắt được thấp hơn:** 57% lúc chỉnh, 42–51% trên mẫu này. Hai lần đo khác người chấm và khác phần văn được đọc, nên chênh lệch không chỉ do mẫu.
- Đây là phán đoán của máy. Claude là bên viết ra luồng này và phần đọc lại không mù: nó nâng tỉ lệ bắt được từ 42% lên 51%. Người chấm có thể ra số khác.
- Nhiều ca phụ thuộc quy ước chưa chốt: “làm quan dưới triều vua X” có tính không; hai người cùng là con của người thứ ba có tính là anh chị em không; hai chức danh hay dòng họ có phải người không.
- Khoảng 95% coi các cặp là độc lập; cặp bỏ sót dồn theo dòng nên độ bất định thật lớn hơn.
- Chỉ đo trên các cặp cùng dòng. Quan hệ giữa hai người không cùng dòng nào, hoặc chỉ được nêu ở dòng khác của cùng cặp, không được tính.
- Chưa đo thuộc tính của quan hệ (vai, thời gian), vì chưa trích. Việc trích sẽ bổ sung sau, khi luồng node và luồng quan hệ đã chạy thêm một vài loại node và cặp quan hệ khác; số đo thuộc tính làm cùng lúc đó.

Từng cặp kèm lý do: `out/review/relation_pairs_codex.md`; câu hỏi đã gửi, cách rút mẫu, đáp án và cặp đối chứng: `out/review/relation_pairs_codex.json`. Thư mục `out/` không vào git; script rút mẫu và chạy Codex là script dùng một lần, không nằm trong repo. Đáp án không được ghi vào `eval/`. Người muốn tự chấm nên chấm trước khi đọc mục này.
