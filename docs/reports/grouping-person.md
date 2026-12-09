# Gom node người: báo cáo đo

Phương pháp: [grouping.md](../methods/grouping.md). Mọi số đo ngày 05/12/2026 trên RTX 4050 Laptop 6 GB.

**Tóm tắt:**
- **Vòng 1** (mục 1–4): mô hình qua cổng trên tập test Wikipedia (độ đúng 98,7%, độ phủ 85,2%), nhưng khi gom `out/` thấy các kiểu gộp sai mà tập đó không bắt được (4.3).
- **Vòng 2** (mục 5): sửa dữ liệu dạy rồi dạy lại. Mô hình đang dùng đạt trên test 98,9% / 83,3%; hai lỗi nhắm tới gần hết; lỗi còn lại ở 5.8.
- Độ đúng trên `out/` **chưa được đo bằng nhãn người** (cổng 3 đang chờ). Codex chấm thử mẫu 96 cặp đã gộp: đúng 87,8%; đọc lại câu trả lời của Codex: 91,1%. Cả hai đều dưới mức 95% (mục 6).
- Train và test **chung câu** (30% node test). Đo riêng phần không chung câu thì độ đúng, độ phủ cặp gần như không đổi; tỷ lệ vai gộp với người thì đổi nhiều và dựa trên quá ít người (xem mục ngay dưới).

## Tập train / dev / test và trọng số

**Không dùng benchmark công khai nào.** Mọi độ đúng, độ phủ trong báo cáo đo trên dữ liệu tự dựng từ Wikipedia tiếng Việt (nguồn ở mục 1). Nhãn "cùng người" lấy từ liên kết của Wikipedia, là nhãn máy, không phải nhãn người.

### Chia tập

Chia theo **người**, khoảng 80/10/10 (mã băm của tên trang người, bỏ phần trong ngoặc), nên một người chỉ nằm trong một tập. Số của vòng 2:

| Tập | File trong `data/wiki/` | Node | Người | Lần nhắc vai | Dùng để |
|---|---|---|---|---|---|
| **train** (dạy) | `nodes.train.jsonl` | 417.133 | 68.105 | 8.754 | cập nhật trọng số |
| **dev** (kiểm định) | `nodes.val.jsonl` | 52.474 | 8.563 | 1.122 | chọn ngưỡng gộp, ngưỡng gợi ý, cách tìm ứng viên, biến thể lấy vector |
| **test** (kiểm thử) | `nodes.test.jsonl` | 51.811 | 8.531 | 1.030 | số báo cáo và xét cổng |

Vòng 1: train / dev / test là 408.677 / 51.378 / 50.818 node, lần nhắc vai 300 / 27 / 36.

Hai bản sửa từ dev và test (vẫn là các node đó): **bỏ câu** (64% node mất câu) và **chỉ có tiêu đề** (3.404 node dev, 3.384 node test).

`out/` (49.866 node người của ta) **không thuộc tập nào và không có nhãn người** (mẫu chấm bằng Codex ở mục 6 là đáp án của máy). Số ở mục 4 và 5.7 là đếm theo dấu hiệu, không phải độ đúng.

### Mỗi số đo trên tập nào

| Mục | Tập |
|---|---|
| 2.1 (cặp ứng viên) | dev |
| 2.2, 2.3 | test, ngưỡng chọn trên dev |
| 3.1 (chọn biến thể) | dev |
| 3.2, 3.3 | test |
| 4 | `out/`; riêng cột độ phủ ở 4.4 là dev |
| 5.5 | test |
| 5.6 | bảng chọn biến thể là dev; các bảng sau là test |
| 5.7, 5.8 | `out/`, trừ chỗ ghi Wikipedia (test) |

### Hạn chế của tập test

| Hạn chế | Số đo (vòng 2) |
|---|---|
| Chia theo người nhưng **không chia theo câu**: một câu nhắc hai người có thể nằm ở train (đánh dấu người này) và ở test (đánh dấu người kia) | Node test có câu cũng xuất hiện trong train: **30,2%**; chung đoạn: 45,3%; chung trang: 82,0%. Dev: 30,8% / 46,1% / 82,8%. Người chung: 0. Đo phần sạch ở bảng dưới |
| Bản "chỉ có tiêu đề": hai tham số (độ dài khúc tiêu đề, số chữ thêm hai bên) được chọn khi **đang nhìn tập test** (so hình dạng tiêu đề và điểm của mô hình cũ), và mô hình mới lại được dạy bằng đúng loại ví dụ đó | Số của bản này trên test không phải số kiểm tra độc lập |
| Khác dữ liệu của ta | Hơn 99% node Wikipedia có câu, `out/` chỉ 36% |

### Đo trên phần test không chung câu với train

Gom cả tập test như khi đo cổng, rồi chỉ tính những cặp mà cả hai node nằm trong phần đang xét. Mô hình đang dùng (vòng 2, trung bình cả đoạn); số tính bằng %.

| Phần của test | Node | Độ đúng / độ phủ | Mốc "trùng tên là gộp" (không dùng mô hình) | Khác tên: đúng / phủ | Vai gộp với người | Người khác nhau trùng tên bị gộp |
|---|---|---|---|---|---|---|
| Cả test | 51.811 | 98,9 / 83,3 | 98,4 / 73,5 | 96,4 / 47,7 | 1,6 | 47,4 |
| Không chung câu với train | 36.167 | 99,3 / 82,0 | 98,9 / 70,5 | 97,8 / 48,3 | 4,2 | 39,7 |
| Không chung câu và không chung đoạn | 28.273 | 99,4 / 81,5 | 98,9 / 70,0 | 98,1 / 46,9 | **11,2** | 28,1 |
| Chỉ phần có chung câu | 15.644 | 98,0 / 87,5 | 97,6 / 80,9 | 92,3 / 45,4 | 0,0 | 55,6 |

Biến thể `[M]` ở ba dòng đầu: độ đúng / độ phủ 98,7 / 86,3, 99,1 / 85,4, 99,3 / 84,9; vai gộp với người 0,3, 0,6, 1,7.

Đọc bảng:
- **Độ đúng và độ phủ cặp không tụt trên phần sạch.** Độ phủ thấp hơn 1–2 điểm, nhưng mốc không dùng mô hình cũng thấp hơn 3 điểm, vì các phần khác nhau về thành phần. Chưa thấy dấu hiệu việc chung câu làm hai số này đẹp lên.
- **Tỷ lệ vai gộp với người không đáng tin.** Cả test chỉ có 888 cặp loại này, từ 25 người; phần chặt nhất còn 116 cặp, 9 người. Khoảng 13 cặp bị gộp đều nằm ở phần sạch, nên tỷ lệ nhảy từ 1,6% lên 11,2% (quá giới hạn 5% của cổng).
- Phép đo này không thay được việc chia tập sạch rồi dạy lại: mô hình vẫn là mô hình đã học trên train cũ.

Số đầy đủ ở `out/entity/grouping/eval-clean-test.json`, script ở `out/entity/grouping/clean_test.py`.

### Trọng số đã dạy

Mỗi thư mục có `model.safetensors` (khoảng 1,1 GB, toàn bộ bộ mã hóa sau tinh chỉnh), `config.json`, tokenizer và `train.json` (bản dump, SHA-1, tham số, đường mất mát). Chỉ train được dùng để cập nhật trọng số.

| Thư mục trong `out/entity/` | Mô hình |
|---|---|
| `grouping-model/` | vòng 2, trung bình cả đoạn (**đang dùng**, chờ chủ repo đồng ý, xem 5.6) |
| `grouping-model-v2-mark/` | vòng 2, vector tại dấu `[M]` |
| `grouping-model-v1/` | vòng 1, trung bình cả đoạn |
| `grouping-model-v1-mark/` | vòng 1, vector tại dấu `[M]` |

`out/` và `data/` nằm trong `.gitignore`: trọng số và dữ liệu **chỉ có trên máy này**, không vào git. Mất thì dạy lại theo 5.9, mỗi mô hình khoảng 80 phút.

## 1. Dữ liệu dạy và đo từ Wikipedia tiếng Việt

Nguồn: `viwiki-20261201-pages-articles.xml.bz2`, SHA-1 `d0b4849bfc788fb144d90d95a09858eb7940dc7e`, CC BY-SA 4.0 và GFDL.

| Số liệu | Giá trị |
|---|---|
| Bài đã đọc | 1.306.556 |
| Trang người (thể loại năm sinh, năm mất, còn sống, hoặc mẫu `{{Thời gian sống}}`) | 78.611 |
| Node | 510.873 (mỗi người tối đa 50) |
| Người | 76.794, trong đó 40.918 xuất hiện ở ít nhất hai đoạn |
| Node vai diễn | 363 |
| Chia tập theo người | dạy 408.677, kiểm định 51.378, kiểm thử 50.818 node |
| Thời gian dựng | 12 phút, đỉnh RAM 2,1 GB |

Lệnh: `python -m src.entity wiki --dump <file> --out data/wiki`.

**Kiểm nhãn.** Mẫu 50 cặp được Codex (`gpt-6-luna`) chấm mù và đồng ý 47 cặp. Đọc lại tay:
- Wikipedia sai ở 2 cặp: liên kết trỏ nhầm người trùng tên (Nguyễn Văn Ngọ, Maria Carolina của Hai Sicilie).
- 1 cặp bị đánh dấu vai nhầm: "(thủ vai Zayn Malik)" nghĩa là Zayn Malik đóng.
- 1 cặp nghi câu gốc viết sai.

Đây là đáp án của máy và đọc lại nhanh, **không phải nhãn người**. Chủ repo chấp nhận dùng nhãn Wikipedia ngày 05/12/2026. Mẫu chọn thiên về ca khó nên không suy ra được tỷ lệ lỗi của cả bộ.

**Khác với dữ liệu của ta.** Hơn 99% node Wikipedia có câu mô tả, còn `out/` chỉ 36%. Vì vậy tập kiểm thử được đo thêm một bản **đã bỏ câu**: bỏ câu của cả đoạn cho tới khi 64% node không có câu, và áp lại quy tắc "chỉ có cái tên" (2.038 node không đem so).

## 2. Hai cách không dạy thêm

Mô hình `intfloat/multilingual-e5-base` (revision `d128750597153bb5987e10b1c3493a34e5a4502a`), tiền tố `query: `, tối đa 256 token.

- **A:** lấy trung bình cả đoạn, bỏ dấu `[M]`.
- **B:** lấy trung bình các token của tên.

Ngưỡng chọn trên dev (tập kiểm định); số ở 2.1 đo trên dev, ở 2.2 và 2.3 đo trên test (tập kiểm thử). Lệnh: `python -m src.entity group-eval`; số đầy đủ của vòng 1 ở `out/entity/grouping/v1/eval.json`. Mỗi cách mã hóa khoảng 153.000 đoạn mất 3 phút (đỉnh VRAM 1,5 GB); tìm hàng xóm dùng tới khoảng 5 GB.

### 2.1. Cặp ứng viên (phần cặp cùng người được nối trực tiếp)

| Cách | 50 hàng xóm + cùng dòng | Thêm mọi cặp trùng tên |
|---|---|---|
| A | 71,9% | 90,0% (được dùng) |
| B | 94,5% | 94,8% (tăng dưới 2 điểm, không dùng) |

Với B, số hàng xóm 10 / 20 / 50 / 100 cho 42,3% / 66,7% / 94,5% / 96,8%.

### 2.2. Kết quả trên tập kiểm thử

"Mức gộp" là ngưỡng thấp nhất đạt độ đúng 95% ở toàn tập **và mọi nhóm cặp**. "Mức toàn tập" chỉ xét toàn tập. "Mức gợi ý" là mức cân bằng độ đúng và độ phủ tốt nhất.

| Cách, mức | Độ đúng cặp | Độ phủ cặp | B³ đúng / phủ | Gộp nhầm vai | Cụm lớn nhất (phần đúng) |
|---|---|---|---|---|---|
| A, gộp | 100% (3 cặp) | 0,0% | 100 / 15,2 | 0% | 2 (100%) |
| A, gợi ý | 37,1% | 43,9% | 67,4 / 55,0 | 9,8% | 368 (0,3%) |
| B, gộp | 98,2% | 0,2% | 100 / 15,8 | 0% | 6 (100%) |
| B, toàn tập | 95,0% | 18,5% | 95,7 / 35,3 | 3,0% | 49 (100%) |
| B, gợi ý | 81,5% | 75,1% | 88,2 / 79,7 | 52,2% | 250 (18%) |

B ở mức toàn tập, theo nhóm cặp:

| Nhóm | Độ đúng | Độ phủ | Số cặp thật |
|---|---|---|---|
| Trùng tên, khác dòng | 99,8% | 21,9% | 429.664 |
| Khác tên | 73,4% | 7,2% | 151.361 |
| Cùng dòng | **66,9%** | 89,8% | 3.352 |
| Có node thiếu câu | 92,5% | 19,5% | 4.024 |

### 2.3. Bản đã bỏ câu (giống `out/` hơn)

| Cách, mức | Độ đúng cặp | Độ phủ cặp | Gộp nhầm vai |
|---|---|---|---|
| B, gộp | 97,0% | 0,4% | 1,1% |
| B, toàn tập | 90,9% | 21,6% | 8,3% |
| B, gợi ý | 71,8% | 74,5% | 66,5% |
| A, gợi ý | 4,0% | 38,8% | 15,7% |

### 2.4. Kết luận

- **Ở đúng cổng (95% mọi nhóm), cả A và B gần như không gộp được gì** (độ phủ 0,0% và 0,2%).
- B hơn A rõ rệt: nhìn đúng chỗ có tên giúp nhiều.
- Chỗ chặn là **cùng dòng**: hai người khác nhau trong một đoạn dùng chung ngữ cảnh nên bị coi là một. Tiếp theo là cặp **khác tên**.
- Cách tinh chỉnh C chỉ được dùng khi đạt 95% ở mọi nhóm với độ phủ ít nhất khoảng 10,2% (hơn B 10 điểm), và gộp nhầm vai không quá 5%.
- Bổ sung sau: mốc không dùng mô hình "trùng tên là gộp" cao hơn hẳn A, B ở cổng này (mục 3.3). Lần đo đầu thiếu mốc này.
- Bỏ câu làm độ đúng giảm khoảng 4 điểm ở mức toàn tập. Số đo trên Wikipedia đầy đủ câu sẽ đẹp hơn thực tế trên `out/`.

## 3. Tinh chỉnh (cách C)

### 3.1. Cách dạy

| Mục | Giá trị |
|---|---|
| Node dạy | 408.673 |
| Mỗi lô | 64 node; mỗi người có ít nhất hai node góp một cặp, kèm người khác trùng tên, tên gần, cùng đoạn và một lần nhắc vai của chính họ |
| Số lượt, số lô | 2 lượt, 4.080 lô |
| Biến thể khi dạy (xác suất) | bỏ câu 0,4; chỉ còn tên gọi 0,1; thêm hoặc bỏ chức danh 0,1; đổi chỗ dấu thanh 0,2; đổi dấu chấm, gạch nối 0,05. Lần nhắc vai giữ nguyên câu |
| Cập nhật | AdamW, lr 2e-5, nhiệt độ 0,05, 16 bit, tính lại phần giữa khi lan ngược |
| Đông cứng | bảng embedding từ, trừ hai hàng `[M]`, `[/M]` (cả bảng không vừa 6 GB khi dạy) |
| Thời gian, đỉnh VRAM | khoảng 61 phút mỗi biến thể, 3,3 GB |

Lệnh: `python -m src.entity group-train`. Hai mô hình vòng 1 giữ ở `out/entity/grouping-model-v1/` (trung bình cả đoạn) và `out/entity/grouping-model-v1-mark/`.

Dạy hai cách lấy vector rồi chọn trên **tập kiểm định**: trung bình cả đoạn đạt độ phủ 84,5% ở ngưỡng gộp, vector tại dấu `[M]` đạt 83,1%. Chọn trung bình cả đoạn. (Trên tập kiểm thử, biến thể `[M]` đạt đúng 99,0%, phủ 83,3%, và gộp nhầm ít cặp trùng tên hơn, 2.894 so với 3.708; số này không dùng để chọn.)

### 3.2. Cổng 13.3 trên tập kiểm thử

| Cách (ở ngưỡng gộp) | Độ đúng cặp | Độ phủ cặp | Gộp nhầm vai | Người khác nhau trùng tên bị gộp |
|---|---|---|---|---|
| A | 100% | 0,0% | 0% | 0% |
| B | 98,2% | 0,2% | 0% | 0% |
| **C** | **98,7%** | **85,2%** | **0,4%** | **59,3%** |
| Trùng tên là gộp, không mô hình | 98,5% | 73,5% | 60,5% | 100% |

C đạt: mọi nhóm cặp đúng ít nhất 95% (thấp nhất là khác tên, 96,4%), hơn B 85 điểm độ phủ, gộp nhầm vai dưới 5%.

| Nhóm, C | Độ đúng | Độ phủ | Bỏ câu: độ đúng | Bỏ câu: độ phủ |
|---|---|---|---|---|
| Toàn tập | 98,7% | 85,2% | 98,4% | 82,2% |
| Cùng dòng | 99,7% | 91,3% | 99,7% | 57,8% |
| Trùng tên, khác dòng | 99,1% | 96,7% | 98,9% | 95,3% |
| Khác tên | 96,4% | 52,4% | 95,0% | 45,4% |
| Có node thiếu câu | 98,0% | 88,7% | 98,3% | 81,8% |

Khi bỏ câu (64% node không có câu), gộp nhầm vai tăng lên **27,2%**: dấu hiệu vai nằm trong câu.

Ngưỡng gộp 0,7786; ngưỡng gợi ý 0,6984. Số đầy đủ ở `out/entity/grouping/v1/eval.json`.

### 3.3. Cổng này nói được ít hơn vẻ ngoài

- Gộp mọi node trùng tên, không dùng mô hình, cũng đúng trên 95% ở mọi nhóm. Wikipedia chủ yếu nhắc người nổi tiếng: 98,5% cặp trùng tên là cùng một người.
- C hơn mốc đó ở chỗ nối được tên khác nhau (52,4% số cặp khác tên) và tách vai (0,4% so với 60,5%).
- C vẫn gộp **59,3%** các cặp người khác nhau trùng tên. Dữ liệu càng nhiều người trùng tên thì độ đúng càng thấp.

## 4. Gom `out/` bằng mô hình vòng 1

Bốn file kết quả của lần gom này được sao lưu ở `out/entity/grouping/v1/`.

### 4.1. Kết quả

| Số liệu | Giá trị |
|---|---|
| Node `Person` | 49.866 |
| Người | 29.286 |
| Người có từ hai node | 8.408 (28.988 node) |
| Node đứng một mình sau khi so | 12.824 |
| Node chỉ có cái tên, không đem so | 8.054 |
| Cặp người gợi ý, chưa gộp | 7.794 |
| Thời gian, đỉnh RAM | 53 giây, 6,7 GB |

Chạy hai lần cho bốn file giống hệt từng byte; mỗi node `Person` đúng một dòng thành viên; `nodes.jsonl`, `id_map.jsonl` không đổi.

### 4.2. Ca theo dõi (13.4)

| Tên | Node | Số người | Người lớn nhất chứa |
|---|---|---|---|
| Hồ Chí Minh | 72 | 9 | 59 |
| Trấn Thành | 61 | 6 | 55 |
| Trần Hưng Đạo | 28 | 7 | 12; một người "Trần Quốc Tuấn" riêng giữ 6 |
| Trần Nhân Tông | 27 | 2 | 26 |

- "Nguyễn Khánh" và "Nguyễn Nam Khánh": tách đúng.
- Hai "Nguyễn Quốc Tuấn" sinh 1952 và 1977: **bị gộp** (điểm 0,92), dù câu mô tả ghi rõ hai năm sinh.

### 4.3. Các kiểu gộp sai thấy khi đọc output

Đọc tay một số nhóm và đếm bằng dấu hiệu gần đúng, **không phải nhãn**.

| Kiểu | Ví dụ | Quy mô |
|---|---|---|
| Hai người cùng dòng, cả hai không có câu | "Lý Hải" và "Minh Hà" (vợ chồng) thành một người qua các dòng như "Đám cưới Lý Hải và Minh Hà"; "Lê Văn Quân" và "Nguyễn Ánh" | 1.066 trong 1.486 cặp cùng dòng tên không chung chữ nào bị gộp (72%). Con số này gồm cả nhiều cặp đúng (hai tên của một người), xem đính chính ở 5.2 |
| Vai diễn của các diễn viên khác nhau gộp với nhau | 14 tên vai từ 14 dòng ("Vi Cá", "Chí Cùa", "Hai Lúa", "Dao Ánh", …) thành một người | 5 người, 34 node (chỉ 64 node có chữ chỉ vai ngay trước tên) |
| Người khác nhau trong cùng một câu | "Hà Tông Quyền" chung người với vua "Thiệu Trị" | chưa đếm được |
| Người khác nhau trùng tên | hai "Nguyễn Quốc Tuấn" | chưa đếm được |

Vì sao Wikipedia không bắt được:
- Hơn 99% node Wikipedia có câu, và tiêu đề trang thường chỉ là một tên. Trong `out/`, nhiều dòng không có câu và tiêu đề ghi cả hai tên, nên hai node có đầu vào gần như giống nhau.
- Hai lần nhắc vai không được dùng làm cặp khi dạy (mục 11 của thiết kế) và cũng không được tính khi đo, nên mô hình không học tách chúng và số đo không thấy.

### 4.4. Hai phép thử chẩn đoán (không đổi output)

**Biến thể vector tại `[M]`** trên `out/`: cụm 14 vai biến mất và "Thiệu Trị" được tách, còn 4 người gộp nhầm vai (22 node); cặp cùng dòng thiếu câu vẫn bị gộp 74%.

**Nâng ngưỡng gộp** (mô hình đang dùng):

| Ngưỡng | Node được gộp | Cùng dòng tên không chung chữ bị gộp (cả hai thiếu câu) | Cụm vai sai | Wikipedia kiểm định, độ phủ khoảng |
|---|---|---|---|---|
| 0,779 (đang dùng) | 28.988 | 32,9% (71,7%) | 5 | 85% |
| 0,820 | 26.229 | 31,0% (66,2%) | 6 | 75% |
| 0,860 | 22.848 | 28,1% (54,9%) | 2 | 70% |
| 0,900 | 18.461 | 24,3% (37,1%) | 1 | 50% |
| 0,930 | 14.305 | 20,2% (19,2%) | 0 | 32% |

Nâng ngưỡng giảm lỗi chậm và mất nhiều độ phủ.

## 5. Vòng 2: sửa dữ liệu dạy rồi dạy lại

Chủ repo chọn hướng này ngày 05/12/2026, sau khi xem các kiểu gộp sai ở 4.3. Các mục 1–4 ở trên là **vòng 1** (dữ liệu và mô hình cũ).

### 5.1. Vấn đề và nguyên nhân

| Kiểu sai trên `out/` | Vì sao mô hình sai | Vì sao số đo vòng 1 không thấy |
|---|---|---|
| Hai người trên một dòng không có câu thành một người ("Đám cưới Lý Hải và Minh Hà") | Không có câu thì đầu vào của hai node chỉ khác đúng cái tên, tiêu đề và danh sách tên cùng dòng giống hệt nhau. Khi dạy hầu như không có ví dụ hai người khác nhau trong cảnh đó | Hơn 99% node Wikipedia có câu, tiêu đề bài thường chỉ có một tên |
| Vai diễn của các diễn viên khác nhau thành một "người" | Hai lần nhắc vai không bao giờ làm cặp khi dạy, nên mô hình không bị phạt khi kéo chúng lại gần | Cặp vai với vai không được tính khi đo; tập kiểm thử chỉ có 36 lần nhắc vai |

### 5.2. Đính chính một con số của vòng 1

Số "1.066 trong 1.486 cặp bị gộp (72%)" ở 4.3 **nói quá** số lỗi. Tách theo cách viết (cặp cùng dòng, cả hai không có câu, tên không chung chữ nào, mô hình vòng 1):

| Cách viết trên dòng | Số cặp | Bị gộp |
|---|---|---|
| `X (… Y …)` | 836 | 766 (91,6%) |
| Kiểu khác, ví dụ "Đám cưới X và Y" | 650 | 300 (46,2%) |

Đọc nhanh 30 cặp lấy ngẫu nhiên trong 766 cặp `X (Y)` bị gộp: khoảng 18 cặp đúng là hai tên của một người ("Đen Vâu (Nguyễn Đức Cường)", "Trịnh Cương (An Đô Vương)"), khoảng 12 cặp sai ("Tôn Thất Hội (danh tướng Nguyễn Ánh)", tên làng bị trích thành người như "Nguyễn Tất Thông (tiến sĩ Kim Đôi 1481)"). Đây là đọc tay một người, **không phải nhãn**.

Lỗi gộp vợ chồng và những người chỉ cùng xuất hiện vẫn là thật. Điều đổi là bản sửa không được tách luôn các cặp hai tên của một người, nên dữ liệu dạy phải có cả hai chiều.

### 5.3. Đã sửa gì

| # | Sửa | Chi tiết |
|---|---|---|
| 1 | Thêm lần nhắc vai không có liên kết | Tên viết hoa, tối đa 4 chữ, ngay sau chữ chỉ vai ("vai", "đóng vai", "thủ vai", "vào vai", "hóa thân thành"…), không nằm trong liên kết và không trùng tên một trang người. Tên một chữ mà theo sau là chữ thường thì bỏ (thường là chức danh bị cắt như "Tiến sĩ") |
| 2 | Hai vai của hai người khác nhau là cặp **khác người** | Dùng cả khi dạy và khi đo. Hai lần nhắc vai của cùng một người vẫn không tính. Chỉ đổi nhãn chưa đủ: cách tính lỗi khi dạy chỉ đẩy ra xa những node có ít nhất một cặp cùng người, nên mỗi node vai được mã hóa hai lần (hai bản của cùng một node làm cặp), và mỗi lô có 4 vai của các người khác nhau |
| 3 | Biến thể "dòng chỉ có tiêu đề" | Lấy khúc ngắn nhất của một câu thật nhắc hai người (tối đa 10 chữ giữa hai tên, thêm 0–1 chữ mỗi bên) làm tiêu đề chung, rồi bỏ câu của những người có tên trong đó. Áp cho một nửa số đoạn có từ hai node trong lô |
| 4 | Cặp hai tên của một người trong cùng đoạn | Mỗi lô thêm 3 cặp kiểu "A (B)" để mô hình không học "hai tên trên một dòng là hai người" |
| 5 | Thêm phép đo và điều kiện cổng | Gộp nhầm vai với vai tối đa 5%; trên bản dòng chỉ có tiêu đề, gộp nhầm hai người khác nhau cùng dòng tối đa 5%. Ngưỡng gộp chọn trên tập kiểm định phải thỏa cả hai. Mức 5% là đề xuất của người làm, ghi ở mục 13.3 của thiết kế. Báo thêm tỷ lệ nối đúng hai tên của một người trên cùng dòng, không đặt ngưỡng |

Mô hình vẫn là `multilingual-e5-base` và cách gom không đổi.

### 5.4. Dữ liệu cũ và mới

Cùng bản Wikipedia ở mục 1. Bản cũ giữ ở `data/wiki-v1/`.

| Số liệu | Vòng 1 | Vòng 2 |
|---|---|---|
| Node | 510.873 | 521.418 |
| Người (mỗi tên vai không liên kết tính một "người") | 76.794 | 85.199 |
| Lần nhắc vai | 363 | 10.906 (10.545 không liên kết) |
| Lần nhắc vai ở tập dạy / kiểm định / kiểm thử | 300 / 27 / 36 | 8.754 / 1.122 / 1.030 |
| Node dạy / kiểm định / kiểm thử | 408.677 / 51.378 / 50.818 | 417.133 / 52.474 / 51.811 |
| Số lô dạy (2 lượt) | 4.080 | 4.868 |

Vai không liên kết vẫn còn rác ("Mr", "Dr", "Nhật Bản"). Chúng chỉ đóng vai trò ví dụ "khác người".

Bản "dòng chỉ có tiêu đề" để đo: 3.404 node (1.698 dòng) ở tập kiểm định, 3.384 node (1.689 dòng) ở tập kiểm thử bị đổi sang tiêu đề chung và mất câu.

### 5.5. Mô hình vòng 1 trên phép đo mới

Đo lại mô hình cũ trên dữ liệu mới để có mốc so và để chắc phép đo mới nhìn thấy lỗi.

| Tập kiểm thử | Ngưỡng 0,775 (gần mức đã dùng cho `out/`, 0,779) | Ngưỡng 0,899 (mức cũ phải dùng để qua điều kiện mới trên kiểm định) |
|---|---|---|
| Độ đúng / độ phủ cặp, toàn tập | 89,4% / 85,5% | 99,8% / 52,4% |
| Cặp khác tên: độ đúng / độ phủ | 58,9% / 52,8% | 99,4% / 14,4% |
| Gộp nhầm vai với vai | 9,8% | 0,0% |
| Gộp nhầm hai người cùng dòng, bản chỉ có tiêu đề | **14,4%** | **7,4%** (vẫn quá 5%) |
| Người khác nhau trùng tên bị gộp | 59,4% | 7,0% |

- Ở mức đã dùng, mô hình cũ **không còn qua cổng**: độ đúng 89,4%, vai gộp 9,8%, cùng dòng 14,4%. Con số 98,7% của vòng 1 đẹp một phần vì cặp vai với vai không được tính.
- Chỉ nâng ngưỡng không cứu được: độ phủ rơi còn khoảng một nửa mà lỗi cùng dòng vẫn quá 5%.

Số đầy đủ ở `out/entity/grouping/v1/eval-on-new-data.json`.

### 5.6. Dạy lại và chọn biến thể

Cách dạy như 3.1, thêm các điểm ở 5.3; xác suất đổi một đoạn thành dòng chỉ có tiêu đề là 0,5. Mỗi biến thể 4.868 lô, khoảng 76 phút, đỉnh VRAM 3,4 GB. Như vòng 1, dạy hai cách lấy vector.

**Trên tập kiểm định**, ở ngưỡng gộp (cả hai đạt mọi giới hạn):

| Biến thể | Ngưỡng gộp | Độ đúng | Độ phủ | Vai gộp với người | Cùng dòng khác người, bản chỉ tiêu đề |
|---|---|---|---|---|---|
| Trung bình cả đoạn | 0,798 | 98,9% | 82,5% | 0,4% | 0,4% |
| Vector tại dấu `[M]` | 0,761 | 98,6% | 85,6% | 0,8% | 0,5% |

Theo cách chọn của vòng 1 (độ phủ cao hơn trên kiểm định) thì chọn `[M]`. Biến thể này đã qua cổng và gom `out/` một lần.

**Sau đó đổi sang trung bình cả đoạn.** Đây là quyết định của người làm, **trái với mục 15 của [phương pháp](../methods/grouping.md#15-tham-số-để-người-làm-chọn)** (cách lấy vector chọn trên tập kiểm định) và đang **chờ chủ repo đồng ý**. Lý do: đọc `out/` thấy `[M]` gộp sai nhiều hơn hẳn ở một chỗ tập Wikipedia không thấy:

| Dấu hiệu trên `out/` | Vòng 1 | Vòng 2, `[M]` | Vòng 2, trung bình |
|---|---|---|---|
| Cặp bị gộp có hai họ khác nhau, cùng tên gọi ("Trần Thị Linh" / "Lê Thị Phương Linh") | 333 | **634** | 327 |
| Người gộp vai tên không liên quan | 5 (34 node) | 0 | 0 |
| Cùng dòng, cả hai thiếu câu, không viết `X (Y)`, bị gộp | 300 / 650 | 39 / 650 | 26 / 650 |
| Node được gộp | 28.988 | 30.164 | 27.903 |

Đọc nhanh 25 cặp mỗi phía (mỗi người một cặp) trong số cặp chỉ một biến thể nối: `[M]` nối thêm 17.314 cặp (ở 2.291 người), khoảng 14 đúng và 11 sai; trung bình cả đoạn nối thêm 2.838 cặp (536 người), cũng khoảng 14 đúng và 11 sai. Nghĩa là phần `[M]` gom thêm được chỉ đúng chừng một nửa. Đây là đọc tay một người, **không phải nhãn**.

Hệ quả phải nhớ khi trích số:
- Biến thể được chọn sau khi đã nhìn `out/`, nên so sánh trên `out/` ở 5.7 không còn độc lập. Số Wikipedia vẫn là số của một mô hình đã qua cổng.
- Muốn quay lại `[M]`: mô hình ở `out/entity/grouping-model-v2-mark/`, báo cáo cổng và bốn file `out/` của nó ở `out/entity/grouping/v2-mark/`.
- Một điểm `[M]` hơn rõ: trên phần test sạch, vai gộp với người thấp hơn (xem mục "Đo trên phần test không chung câu với train" ở đầu báo cáo).

**Tập kiểm thử:**

| Số đo | Vòng 1, ngưỡng 0,775 | Vòng 1, ngưỡng 0,899 | Vòng 2 `[M]`, 0,761 | **Vòng 2 trung bình, 0,798 (dùng)** |
|---|---|---|---|---|
| Toàn tập: độ đúng / độ phủ | 89,4 / 85,5 | 99,8 / 52,4 | 98,7 / 86,3 | **98,9 / 83,3** |
| Cùng dòng | 99,3 / 91,6 | 99,7 / 78,4 | 99,7 / 92,2 | 99,8 / 90,1 |
| Trùng tên, khác dòng | 99,1 / 97,0 | 99,8 / 65,5 | 99,2 / 97,0 | 99,3 / 95,8 |
| Khác tên | 58,9 / 52,8 | 99,4 / 14,4 | 95,9 / 55,8 | 96,4 / 47,7 |
| Có node thiếu câu | 97,5 / 89,5 | 99,3 / 43,6 | 97,2 / 89,4 | 97,4 / 84,7 |
| Vai gộp với người | 0,3% | 0,1% | 0,3% | 1,6% |
| Vai gộp với vai | 9,8% | 0,0% | 0,0% | 0,0% |
| Cùng dòng khác người, bản chỉ tiêu đề | 14,4% | 7,4% | 0,2% | **0,2%** |
| Nối đúng hai tên một người cùng dòng | 91,6% | 78,4% | 92,2% | 90,1% |
| Người khác nhau trùng tên bị gộp | 59,4% | 7,0% | 50,7% | 47,4% |

**Bản đã bỏ câu** (64% node không có câu):

| Số đo | Vòng 1, 0,775 | Vòng 1, 0,899 | Vòng 2 `[M]` | **Vòng 2 trung bình** |
|---|---|---|---|---|
| Toàn tập: độ đúng / độ phủ | 96,8 / 82,6 | 99,7 / 46,1 | 98,0 / 84,8 | 98,5 / 80,2 |
| Vai gộp với người | 25,6% | 10,9% | 29,8% | **26,1%** |
| Người khác nhau trùng tên bị gộp | 68,4% | 9,4% | 70,8% | 60,5% |

Đọc hai bảng:
- Hai lỗi nhắm tới (vai gộp với vai, hai người trên dòng chỉ có tiêu đề) gần như hết trên Wikipedia; độ phủ giảm nhẹ so với mô hình cũ ở mức đã dùng (85,5% xuống 83,3%).
- **Không tốt hơn** ở hai chỗ khi node mất câu: vai vẫn dễ bị gộp với người (không có câu thì không còn dấu hiệu "đóng vai"), và người khác nhau trùng tên vẫn bị gộp nhiều. Vòng này không nhắm vào hai lỗi đó.
- Bản "dòng chỉ có tiêu đề" do chính vòng này đặt ra, và mô hình mới được dạy bằng loại ví dụ giống nó. Số 0,2% chỉ nói mô hình đã học được dạng đó; lỗi thật phải xem trên `out/`.

**Cổng 13.3** (mô hình dùng): mọi nhóm cặp đúng ít nhất 95% (thấp nhất là khác tên, 96,4%), hơn cách tốt nhất trong A và B khoảng 83 điểm độ phủ (A, B ở ngưỡng gộp trên dữ liệu mới gần như không gộp gì: 0,0% và 0,1%), vai gộp với người 1,6%, vai với vai 0,0%, cùng dòng trên bản chỉ tiêu đề 0,2%. Mốc "trùng tên là gộp" trên dữ liệu mới: đúng 98,4%, phủ 73,5%, vai gộp với người 57,3%, người khác nhau trùng tên bị gộp 100%.

### 5.7. `out/` trước và sau

| Số liệu | Vòng 1 | Vòng 2 |
|---|---|---|
| Node `Person` | 49.866 | 49.866 |
| Người | 29.286 | 29.905 |
| Người có từ hai node | 8.408 (28.988 node) | 7.942 (27.903 node) |
| Node đứng một mình sau khi so | 12.824 | 13.909 |
| Node chỉ có cái tên, không đem so | 8.054 | 8.054 |
| Cặp người gợi ý, chưa gộp | 7.794 | 14.763 |
| Ngưỡng gộp / ngưỡng gợi ý | 0,779 / 0,698 | 0,798 / 0,683 |

Gợi ý nhiều gần gấp đôi vì khoảng giữa hai ngưỡng rộng hơn. Chạy `group` hai lần cho bốn file giống hệt từng byte; `contract.check` 0 lỗi.

Cặp node **cùng dòng, tên không chung chữ nào** bị gộp:

| Tình trạng của cặp | Số cặp | Vòng 1 gộp | Vòng 2 gộp |
|---|---|---|---|
| Cả hai thiếu câu, không viết `X (Y)` | 650 | 300 (46,2%) | **26 (4,0%)** |
| Cả hai thiếu câu, viết `X (Y)` | 836 | 766 (91,6%) | 439 (52,5%) |
| Một bên thiếu câu | 1.033 | 275 (26,6%) | 185 (17,9%) |
| Có chung câu | 5.725 | 2.682 (46,8%) | 2.650 (46,3%) |
| Câu khác nhau | 4.435 | 147 (3,3%) | 84 (1,9%) |
| Tổng | 12.679 | 4.170 (32,9%) | 3.384 (26,7%) |

Đây **không phải tỷ lệ lỗi**: trong các cặp này có nhiều cặp đúng là hai tên của một người (nhất là `X (Y)` và cặp chung câu). Chỉ dòng đầu bảng gần với số lỗi.

Ca theo dõi (số node mang tên thứ nhất nằm chung người với tên thứ hai):

| Ca | Nên là | Vòng 1 | Vòng 2 |
|---|---|---|---|
| "Lý Hải" với "Minh Hà" | tách | 16/26 | **0/26** |
| "Lê Văn Quân" với "Nguyễn Ánh" | tách | 2/5 | 0/5 |
| "MIN" với "Đông Nhi" | tách | 1/4 | 0/4 |
| "Thu Trang" với "Tiến Luật" | tách | 2/9 | 1/9 |
| "Hà Tông Quyền" với "Thiệu Trị" | tách | 1/4 | 1/4 (còn) |
| Người gộp các vai tên không liên quan | không có | 5 người, 34 node | **0** |
| Hai "Nguyễn Quốc Tuấn" sinh 1952 và 1977 | tách | gộp | vẫn gộp |
| "Trần Nguyên Đán" với "Băng Hồ" | gộp | 4/5 | 4/5 |
| "Nguyễn Văn Tàu" với "Tư Cang" | gộp | 4/5 | 4/5 |
| "Bút Trà" với "Nguyễn Đức Nhuận" | gộp | 1/1 | 1/1 |
| "Đen Vâu" với "Nguyễn Đức Cường" | gộp | 24/26 | **3/26 (kém đi)** |
| "Nguyễn Bỉnh Khiêm" với "Bạch Vân" | gộp | 2/10 | **0/10 (kém đi)** |
| "Trần Quốc Tuấn" với "Trần Hưng Đạo" | gộp | 9/14 | **6/14 (kém đi)** |

"Đen Vâu": người chính gồm 23 node "Đen Vâu" không còn nối với node nào tên "Nguyễn Đức Cường"; node nối hai bên ở vòng 1 đã rời đi. Ngoài ra `out/` có một ca sĩ khác cũng tên Nguyễn Đức Cường, được giữ riêng.

| Tên | Node | Vòng 1: số người, người lớn nhất | Vòng 2 |
|---|---|---|---|
| Hồ Chí Minh | 72 | 9, 59 | 6, 65 |
| Trấn Thành | 61 | 6, 55 | 5, 57 |
| Trần Hưng Đạo | 28 | 7, 12 | 6, 12 |
| Trần Nhân Tông | 27 | 2, 26 | 2, 26 |

"Nguyễn Khánh" và "Nguyễn Nam Khánh" vẫn tách đúng.

### 5.8. Còn lại sau vòng 2

| Lỗi | Bằng chứng | Ghi chú |
|---|---|---|
| Người khác nhau có chung tên gọi bị gộp, nhất là dòng không có câu kiểu "Họ Tên (nhà báo)" | 327 cặp khác họ, 158 người (vòng 1: 333 cặp, 181 người). Người lớn nhất kiểu này gộp "Mỹ Linh", "Đỗ Mỹ Linh", "Đặng Thị Mỹ Linh" | Vòng này không nhắm vào, và không đỡ |
| Người khác nhau trùng cả họ tên | Wikipedia: 47% cặp bị gộp; hai "Nguyễn Quốc Tuấn" | Như vòng 1 |
| Người khác nhau trong cùng một câu | "Hà Tông Quyền" với "Thiệu Trị" | Chưa đếm được |
| Hai tên của một người bị tách | "Đen Vâu", "Nguyễn Bỉnh Khiêm", "Trần Hưng Đạo" ở bảng trên | Giá của việc gộp dè dặt hơn |
| Vai không có câu bị gộp với người | Wikipedia bỏ câu: 26% | Cần câu mới biết là vai |
| Tên địa danh, thương hiệu bị trích nhầm thành người rồi được gộp | "Kim Đôi" (làng) | Lỗi của bước trích node |

**Độ đúng của `out/` vẫn chưa được đo bằng nhãn người.**

### 5.9. Chạy lại

```bash
python -m src.entity wiki --dump data/external/viwiki-20261201/viwiki-20261201-pages-articles.xml.bz2
python -m src.entity group-train --pooling mean --dump viwiki-20261201 \
    --dump-sha1 d0b4849bfc788fb144d90d95a09858eb7940dc7e
python -m src.entity group-eval --modes mean span marked --trained out/entity/grouping-model
python -m src.entity group
python -m src.entity group-sample
```

| Thứ | Ở đâu |
|---|---|
| Mô hình đang dùng; báo cáo cổng | `out/entity/grouping-model/`; `out/entity/grouping/eval.json` |
| Đo trên phần test sạch | `out/entity/grouping/eval-clean-test.json`, `out/entity/grouping/clean_test.py` |
| Biến thể `[M]` của vòng 2 | `out/entity/grouping-model-v2-mark/`; `out/entity/grouping/v2-mark/` |
| Mô hình, số đo, `out/`, mẫu chấm của vòng 1 | `out/entity/grouping-model-v1/`, `out/entity/grouping-model-v1-mark/`; `out/entity/grouping/v1/` |
| Dữ liệu Wikipedia vòng 2 và vòng 1 | `data/wiki/`; `data/wiki-v1/` |

## 6. Chấm cặp trên `out/` (cổng 3)

`python -m src.entity group-sample` đã ghi 96 cặp máy gộp trên `out/` của vòng 2 vào `out/review/group_pairs_sample.md`: cùng dòng 10, có chữ chỉ vai 6, ít thông tin 15, khác tên 20, người có nhiều lần nhắc 15, cùng tên khác dòng 30. Mẫu của vòng 1 (chưa chấm) giữ ở `out/entity/grouping/v1/`. Mỗi người lần lượt góp một cặp nên đọc kết quả theo từng loại. Trang “Chấm cặp” của giao diện đưa đúng 96 cặp này, cùng số thứ tự, và lưu nhãn người ở `eval/entity/group_pairs.jsonl`.

**Nhãn người: chưa có, nên cổng 3 chưa xét được** (thiết kế 13.4: chỉ người ghi nhãn).

### 6.1. Codex chấm thử (05/12/2026)

Theo yêu cầu của chủ repo, Codex chấm cả 96 cặp. **Đây là đáp án của máy, không phải nhãn người**, và không được ghi vào `eval/`.

**Cách chấm:**
- `codex-cli` 0.166.0, model `gpt-6-luna`, reasoning `high`, 4 lô, mỗi lô 30 cặp.
- Chấm mù: Codex không thấy điểm của máy gom, không thấy loại cặp, và câu hỏi không nói đây là các cặp đã gộp. Nó thấy tên, tên dòng, nhóm dữ liệu, người khác cùng dòng, mô tả của dòng (cắt ở khoảng 300 ký tự) và các câu có tên.
- Chạy trong một thư mục trống, tắt công cụ chạy lệnh; nhật ký chỉ có câu trả lời.
- Trộn thêm **24 cặp đối chứng** lấy từ tập test Wikipedia, đã biết đáp án theo liên kết.
- Nội dung 96 + 24 cặp được gửi tới Codex (dịch vụ ngoài).

**Cặp đối chứng:**

| Đáp án theo Wikipedia | Số cặp | Codex trả lời đúng |
|---|---|---|
| cùng người | 8 | 8 |
| khác người | 16 | 15 |

Cặp sai: hai cầu thủ Hàn Quốc cùng tên Lee Yong, Codex cho là một người. Đối chứng ít và văn Wikipedia khác dữ liệu của ta, nên bảng này chỉ cho thấy Codex không trả lời “cùng” một cách dễ dãi; nó không phải độ đúng của Codex trên `out/`.

**Kết quả trên 96 cặp** (“Đúng” = Cùng / (Cùng + Khác); “đọc lại” xem mục 6.2):

| Loại cặp | Số cặp | Cùng | Khác | Không rõ | Đúng (Codex) | Đúng (đọc lại) |
|---|---|---|---|---|---|---|
| cùng dòng | 10 | 8 | 2 | 0 | 80,0% | 77,8% |
| có chữ chỉ vai | 6 | 6 | 0 | 0 | 100% | 100% |
| ít thông tin | 15 | 9 | 3 | 3 | 75,0% | 76,9% |
| khác tên | 20 | 16 | 2 | 2 | 88,9% | 94,7% |
| người có nhiều lần nhắc | 15 | 13 | 2 | 0 | 86,7% | 100% |
| cùng tên, khác dòng | 30 | 27 | 2 | 1 | 93,1% | 93,1% |
| **Tất cả** | **96** | **79** | **11** | **6** | **87,8%** | **91,1%** |

### 6.2. Đọc lại câu trả lời của Codex

Claude (cũng là máy) đọc lại 17 cặp Codex ghi “khác” hoặc “không rõ”, và đọc lướt 79 cặp còn lại. Đổi đáp án ở 9 cặp; sau khi đổi: 82 cùng, 8 khác, 6 không rõ.

| Cặp | Hai bên | Codex | Đọc lại | Lý do |
|---|---|---|---|---|
| 20 | Phan Châu Trinh (ở dòng “Trần Quý Cáp”) và Phan Châu Trinh | khác | cùng | Codex nhầm tên dòng với tên đang xét |
| 47 | Ngọc Hân công chúa và Lê Ngọc Hân (ở dòng trường tiểu học) | khác | cùng | câu nhắc công chúa mà trường mang tên, không phải trường |
| 55 | Trấn Thành và Trấn Thành (dòng “Gia đình Trấn Thành – Hari Won…”) | khác | cùng | tên đang xét vẫn là Trấn Thành; dòng nói về gia đình của người này |
| 33 | Hà Thị Hoa và NNND Hà Thị Hoa | không rõ | cùng | cùng hát Soọng cô, chỉ khác danh hiệu |
| 31 | Nguyễn Văn Thiện và Trần Văn Thiện | không rõ | khác | khác họ, không có gì nối hai người |
| 50 | Lê Vũ Hoàng Hải và Hoàng Thái Hải | không rõ | khác | hai họ tên khác nhau, chỉ chung nhóm Refund Gaming |
| 38 | Lê Trần Thanh Tâm và Thanh Tâm (con Kiều Trinh) | khác | không rõ | lý do Codex nêu không đủ để tách |
| 65 | “Hồ Chí Minh” trong “Chiến dịch…” và trong “Lăng Chủ tịch…” | khác | không rõ | tùy quy ước có tính là nhắc người hay không |
| 2 | Trini và Trini Kwan | cùng | không rõ | dòng ghi ca sĩ nhưng mô tả nói nhân vật hư cấu |

### 6.3. Các cặp gộp sai

Sáu cặp cả Codex và bản đọc lại đều cho là khác (5, 9, 17, 24, 89, 91); bản đọc lại thêm hai (31, 50).

| Kiểu | Cặp |
|---|---|
| Hai người trùng tên | 17: Nguyễn Thị Mai (cụ bà 80 tuổi thi bơi / trẻ em vùng cao); 89: Đỗ Long (stylist nhí / nhà thiết kế); 91: Tiến Dũng (nhạc sĩ thánh ca / ca sĩ nhóm The Men) |
| Hai tên khác nhau | 5: Trần Tiến Anh / Trần Tiến Đại; 31: Nguyễn Văn Thiện / Trần Văn Thiện; 50: Lê Vũ Hoàng Hải / Hoàng Thái Hải |
| Người gộp với thứ không phải người | 9: Nguyễn Duy Cung / phong trào Cần Vương; 24: Nguyễn Quốc Quang / địa danh Kim Đôi |

**Node không phải người** (lỗi từ bước trích node). Bốn cặp được tính là “cùng” vì hai bên chỉ cùng một thứ, nhưng thứ đó không phải người: 29 (đạo Hòa Hảo), 43 (dân tộc Mnông), 64 (huyện Vũ Thư), 88 (hãng gốm Minh Long). Codex gắn cờ “không phải người” cho 8 cặp (9, 24, 29, 43, 47, 55, 64, 65); đọc lại thấy cờ ở 47 và 55 sai, ở 65 tùy quy ước, và Codex bỏ sót 88.

### 6.4. Kết luận và giới hạn

- Theo cả hai cách đếm, mẫu **chưa đạt 95%**. Riêng sáu cặp cả hai cùng cho là khác đã đủ: dù mọi cặp còn lại đều đúng thì cũng chỉ được 93,8%. Đây vẫn là phán đoán của máy, người chấm có thể khác.
- Thiết kế 13.4 quy định: dưới 95% thì nâng ngưỡng gộp rồi lấy mẫu mới, không thêm luật cho từng ca. **Chưa làm**, chờ chủ repo quyết.
- Đây không phải độ đúng trên toàn bộ các cặp đã gộp: mẫu chọn theo loại, mỗi loại chỉ 6–30 cặp, chênh một hai cặp là số đổi nhiều.
- Chỉ đo được **gộp sai**. Gộp thiếu (một người bị tách) không đo ở đây.
- Codex có thể bỏ lọt hai người trùng tên cùng lĩnh vực (cặp đối chứng Lee Yong).

Từng cặp kèm lý do: `out/review/group_pairs_codex.md`; câu hỏi đã gửi, đáp án và cặp đối chứng: `out/review/group_pairs_codex.json`. Thư mục `out/` không vào git. Người muốn tự chấm nên chấm trước khi đọc mục này.
