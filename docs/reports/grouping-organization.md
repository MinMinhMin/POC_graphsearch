# Gom node tổ chức: phương pháp và thực nghiệm

Cập nhật: 08/12/2026. **Trạng thái: đạt mức người dùng chọn, đã gom trong `out/multi-update`.** Mọi số đo ở đây dùng nhãn do máy chấm (Codex), không phải nhãn người.

**Tóm tắt** (sau 8 vòng dạy, 6 lần chấm cổng):

- Dạy thêm bằng khoảng 8.700 cặp trên data thật đưa độ đúng lên rất xa so với mô hình cũ.
- Năm lần chấm cổng đầu trượt: không mô hình nào vừa đúng trên 85% ở mọi nhóm vừa tìm được không ít cặp đúng hơn cách gộp tên trùng.
- Người dùng chọn chỉ giữ điều kiện trên 85%. Lần chấm cổng thứ sáu, trên mẫu mới, **đạt**: nhóm yếu nhất đúng 85,6%.
- Đổi lại, mô hình tìm được ít cặp đúng hơn cách gộp tên trùng (148 so với 173 trong 203), nhưng nối nhầm ít hơn nhiều (6 so với 25).
- 42.771 node tổ chức gom thành 32.581 tổ chức.

## 1. Bài toán

Một tổ chức được nhắc ở nhiều dòng dữ liệu, mỗi lần thành một node riêng. Gom là nối các node cùng một tổ chức lại. Ví dụ phải nối "Công ty Cổ phần Chứng khoán MB" với "MBS", nhưng không được nối "Trường Tiểu học Phúc Tân" với "Trường Tiểu học Phúc Diễn".

Dữ liệu: 42.771 node tổ chức tách từ `data/branch_B.jsonl`, trong đó 18.719 node đủ thông tin để đem so (phần còn lại chỉ có cái tên nên để riêng).

## 2. Đích

- **Mỗi nhóm cặp đúng trên 85%** trên data của mình (năm nhóm ở mục 5).
- Số cặp đúng tìm ra **không ít hơn** cách chỉ gộp các tên trùng nhau. Không có điều kiện này thì gom rất ít cũng "đạt". Điều kiện thứ hai là cách hiểu được đề xuất khi lập kế hoạch; người dùng chỉ quyết mức "trên 85%". Ngày 08/12/2026, sau năm lần chấm cổng trượt, người dùng chọn **chỉ giữ điều kiện trên 85%**; số cặp tìm ra vẫn được đo và ghi, không dùng để chặn.

Người dùng quyết ngày 07/12/2026: phải gom được loại tổ chức; mức đạt trên 85%; được dùng Codex để chấm; được dùng Codex gán nhãn để dạy; thử tiếp đến khi đạt. Giữ đúng phương pháp chung với người và địa điểm, không vá bằng luật tay.

## 3. Phương pháp gom (chung cho người, tổ chức, địa điểm)

**3.1. Mỗi node thành một đoạn chữ.** Tên được đánh dấu bằng `[M] … [/M]`:

```
[M] Bộ Công an [/M] | Tiêu đề: <tên dòng> | Cùng dòng: <các tổ chức khác của dòng> | <các câu của dòng có tên, tên được đánh dấu>
```

**3.2. Bộ mã hóa** `intfloat/multilingual-e5-base` đã dạy thêm, biến đoạn chữ thành một vector. Hai node càng giống nhau thì vector càng gần. Mỗi loại node có mô hình, dữ liệu dạy và ngưỡng riêng.

**3.3. Gom.** Chỉ xét cặp ứng viên: 50 hàng xóm gần nhất của mỗi node và mọi cặp cùng dòng. Sau đó gộp dần hai cụm giống nhau nhất (điểm trung bình giữa hai cụm), dừng khi điểm xuống dưới **ngưỡng gộp**.

Ba thứ quyết định chất lượng: mô hình đã học gì (mục 4), ngưỡng gộp (mục 5), và thông tin có trong dòng.

## 4. Dữ liệu dạy

### 4.1. Wikipedia tiếng Việt

Đáp án có sẵn: các liên kết cùng trỏ tới một trang là cùng một tổ chức. Cách dựng chi tiết ở [grouping-data.md](../methods/grouping-data.md). Train, val, test không dùng chung thực thể, bài hay câu.

| Bộ | Cách dựng | Node (train / val / test) |
|---|---|---:|
| Gốc (`data/wiki-organization`) | 20% số trang tổ chức; còn lẫn node vai diễn | 24.302 / 882 / 861 |
| Sạch (`data/wiki-organization-clean`) | 20% số trang, đã bỏ node vai diễn | 16.957 / 781 / 736 |
| Đầy đủ (`data/wiki-organization-full`) | toàn bộ trang tổ chức, đã bỏ node vai diễn | 81.689 / 4.175 / 3.880 |

Mô hình học bằng cách trong mỗi lô: kéo hai node cùng tổ chức lại gần, đẩy node khác tổ chức ra xa (tổ chức trùng tên, tên gần giống, cùng đoạn).

**Chỗ Wikipedia thiếu:** trong bộ đầy đủ chỉ có 16.452 cặp "hai tổ chức khác nhau cùng một đoạn", so với khoảng 850.000 cặp cùng tổ chức. Data của mình lại hay nêu cạnh nhau đơn vị với cơ quan cấp trên, và đó là chỗ mô hình sai nhiều nhất (mục 7).

### 4.2. Cặp trên data của mình, Codex gán nhãn

Mục đích: dạy mô hình đúng kiểu nhầm của data thật, thứ Wikipedia ít có.

**Rút cặp** (`group-pairs --train`): chỉ lấy node được phép dạy theo mục 4.3.

- Ba loại cặp, mỗi loại tối đa 1.500: **cùng dòng**; **khác tên** mà mô hình hiện tại thấy giống nhau (cặp khó); **cùng tên khác dòng**. Các tên thay phiên nhau, để một tổ chức được nhắc nhiều không chiếm hết mẫu.

**Chấm** (`group-grade`): Codex CLI, model `gpt-6-luna`, mức suy luận `high`, mỗi lần 40 cặp, chạy trong một thư mục trống ở chế độ chỉ đọc. Codex không thấy điểm của mô hình, loại cặp hay mã node. Mỗi bên của cặp gồm: tên, tên dòng, nhóm phân loại, các tổ chức khác cùng dòng, mô tả ngắn của dòng, tối đa bốn câu có tên. Đây cũng là toàn bộ dữ liệu gửi ra ngoài.

Lời dặn cho Codex (nguyên văn):

> Bạn chấm độc lập các cặp tên tổ chức trong một bộ dữ liệu tiếng Việt. (…) Với mỗi cặp, trả lời: A và B có chỉ cùng một tổ chức không?
> - "same": cùng một tổ chức, kể cả khi tên viết khác nhau (tên đầy đủ và tên viết tắt, tên cũ và tên mới, cách viết).
> - "different": chắc chắn là hai tổ chức khác nhau (ví dụ hai trường cùng tên ở hai nơi khác nhau, hai chi nhánh khác nhau, hai địa danh trùng tên ở hai tỉnh).
> - "unsure": thông tin không đủ để biết.
>
> Chỉ trùng tên thì chưa đủ, vì nhiều tổ chức trùng tên; cần ngữ cảnh cho thấy cùng một tổ chức. Được dùng hiểu biết chung khi bạn chắc chắn; không đoán.

**Kiểm người chấm:** trộn vào mỗi file các cặp đối chứng lấy từ Wikipedia (đáp án đã biết chắc).

**Dùng khi dạy** (`group-train --pairs`): các cặp thật nằm trong lô riêng, xen đều giữa các lô Wikipedia, mỗi lô 32 cặp. Cặp "same" bị phạt khi độ giống thấp, cặp "different" bị phạt khi độ giống cao (mốc giữa 0,7). Cặp "unsure" và cặp đối chứng không dùng.

File nhãn: [eval/grouping-organization/train/machine-labels-train-1.json](../../eval/grouping-organization/train/machine-labels-train-1.json). 4.500 cặp thật đã chấm: **1.800 "same", 2.622 "different", 78 "unsure"**; 506 cặp bị Codex đánh dấu có một tên không phải tổ chức. Kèm 34 cặp đối chứng, Codex đúng 33.

**Lứa thứ hai** ([machine-labels-train-2.json](../../eval/grouping-organization/train/machine-labels-train-2.json), sau lần trượt cổng thứ hai): 2.526 cặp rút từ chính những chỗ mô hình vòng 6c gộp ở ngưỡng thấp 0,80, chỉ trong vùng được phép dạy. Nhãn: **2.098 "same", 366 "different", 62 "unsure"**; 154 cặp có tên không phải tổ chức; đối chứng đúng 32/34.

**Lứa thứ ba** ([machine-labels-train-3.json](../../eval/grouping-organization/train/machine-labels-train-3.json), sau lần trượt cổng thứ năm): 2.461 cặp gồm toàn bộ 945 cặp cùng dòng còn lại trong vùng được dạy, và 1.516 cặp khác dòng mà mô hình tốt nhất thấy gần nhau. Phần lớn là "different" (903 cặp cùng dòng, 1.438 cặp khác dòng), 91 "same", 29 "unsure"; đối chứng đúng 33/34.

### 4.3. Chống lẫn dữ liệu giữa bộ dạy và bộ đo

Nếu mô hình được dạy trên chính thứ đem ra đo, số đo sẽ cao giả. Quy định cho cặp thật:

Một node **chỉ được dạy** khi thỏa cả năm điều:

1. Dòng của nó thuộc phần "chọn ngưỡng" (phần "chấm cổng" không bao giờ dùng để dạy).
2. Dòng của nó không có node nào nằm trong bộ đo.
3. Tên dòng của nó không trùng tên dòng của node nào trong bộ đo.
4. Không chung câu nào với node trong bộ đo (data có câu bị chép sang nhiều dòng).
5. Tên tổ chức không trùng tên nào trong bộ đo.

Điều 2 thôi là **chưa đủ**. Đo trên data này, nếu chỉ tách theo dòng thì trong 7.669 node được dạy có 2.128 node (28%) trùng tên và 123 node chung nguyên một câu với bộ đo. Áp đủ năm điều còn 5.499 node, 4.294 tên khác nhau.

Code tự chặn ở ba chỗ, không dựa vào việc người chạy nhớ:

| Lúc | Chặn gì |
|---|---|
| Rút cặp (`group-pairs --train`) | chỉ rút trong các node thỏa năm điều |
| Dạy (`group-train --pairs`) | bắt buộc khai `--measured` (các file bộ đo); cặp dính tới bộ đo bị loại, số cặp loại được in ra và ghi vào `train.json` (`dropped_leaking`) |
| Đo (`group-calibrate`) | nếu file đo dính tới cặp đã dạy thì từ chối đo; báo cáo ghi `leakage.shared_with_measuring = 0` |

Mẫu **chấm cổng** rút mới (`group-pairs --merged --trained-on …`) cũng bỏ mọi node dính tới cặp đã dạy, kể cả trùng tên. Số cổng vì vậy đo khả năng với tổ chức mô hình chưa được dạy.

Phần Wikipedia: train, val, test không dùng chung thực thể, bài, đoạn hay câu (0 trùng ở cả hai bộ mới). Wikipedia không chứa data hay nhãn của mình.

## 5. Cách đo

Dòng dữ liệu được chia cố định làm hai phần: "chọn ngưỡng" (chỉ phần này được lấy cặp để dạy) và "chấm cổng".

- **Chọn ngưỡng:** lúc đầu 186 cặp chấm ngày 06/12 và 316 cặp mới; mỗi lần chấm cổng không đạt thì thêm mẫu cổng đó và mẫu "tìm" đi kèm (hiện 13 file). Được xem thoải mái để chỉnh.
- **Chấm cổng:** chỉ dùng để xác nhận cấu hình đã đạt ở phần trên. Cặp rút mới từ chính các cặp mà mô hình đó gộp, kèm một mẫu "tìm" mới. Cách lấy mẫu đổi từ lần chấm thứ năm (mục 6).

**Năm nhóm cặp**, mỗi nhóm đo "trong các cặp mô hình đã gộp, bao nhiêu đúng": cùng tên khác dòng; khác tên; cùng dòng; ít thông tin (một bên không có câu); tổ chức được nhắc nhiều (thuộc 20 cụm lớn nhất).

**Cặp đúng tìm ra:** đếm trên mẫu rút không phụ thuộc mô hình, so với cách chỉ gộp tên trùng.

**Chọn ngưỡng** (`group-calibrate`): thử mọi mức từ 0,50 đến 0,97, lấy mức đạt đích mà tìm được nhiều cặp đúng nhất. Mức đó thường sát vạch 85% nên dễ trượt trên mẫu mới; từ vòng 6 dùng thêm `--margin` (đòi cao hơn đích vài điểm khi **chọn ngưỡng**, còn **chấm cổng** vẫn đúng mức 85%). Khoảng an toàn được chốt trước khi rút mẫu cổng.

## 6. Kết quả các vòng

Số ở ngưỡng gộp 0,80, đo trên phần chọn ngưỡng. Cần cả năm cột trên 85%.

| Vòng | Đổi gì | Cùng tên | Khác tên | Cùng dòng | Ít thông tin | Nhắc nhiều | Cặp đúng tìm ra |
|---|---|---:|---:|---:|---:|---:|---:|
| 0 | Mô hình đang có, chỉ chọn lại ngưỡng | 93% | 74% | 60% | 85% | 100% | 108/125 |
| 1 | Dạy trên bộ Wikipedia sạch | 94% | 79% | 64% | 87% | 93% | 108/125 |
| 2 | Vòng 1, lấy cặp khó theo hai chữ đầu của tên | 95% | 77% | 58% | 88% | 100% | 104/125 |
| 3 | Vòng 1, lấy vector tại dấu `[M]` thay vì trung bình cả đoạn | 94% | 73% | 61% | 85% | 94% | 108/125 |
| 4 | Dạy trên bộ Wikipedia đầy đủ (gấp 5 lần) | 93% | 78% | 80% | 87% | 100% | 101/125 |

Vòng 4 ở ngưỡng **0,85** đạt đích trên phần chọn ngưỡng (95% / 86% / 86% / 92% / 100%, tìm 92/125 so với 88), nên được đem chấm cổng.

### Chấm cổng lần 1 (vòng 4, ngưỡng 0,85): không đạt

Mẫu mới 500 cặp rút từ chính các cặp mô hình gộp, thuộc phần chưa từng dùng để chỉnh; Codex đúng 15/16 cặp đối chứng.

| | Cùng tên | Khác tên | Cùng dòng | Ít thông tin | Nhắc nhiều | Cặp đúng tìm ra |
|---|---:|---:|---:|---:|---:|---:|
| Phần chọn ngưỡng | 95% (103/108) | 86% (12/14) | 86% (30/35) | 92% | 100% | 92/125 (tên trùng: 88) |
| **Chấm cổng** | 97% (278/287) | **58%** (95/165) | **73%** (90/124) | **82%** | 95% | **82/115** (tên trùng: 85) |

Bài học: nhóm "khác tên" ở phần chọn ngưỡng chỉ có 14 cặp nên số 86% là may. Mẫu cổng được chuyển sang phần chọn ngưỡng (cùng với mẫu "tìm" của phần cổng cũ), phần này lớn hơn nhiều: ở ngưỡng 0,85, vòng 4 có cùng tên 96% (381/395), khác tên 60% (107/179), cùng dòng 75% (120/159), ít thông tin 84%, tìm 174/240 (tên trùng: 173). **Từ đây số của các vòng đo trên bộ lớn này.**

### Vòng 5–6: dạy thêm bằng cặp thật

Đo trên bộ lớn (5 file), ở ngưỡng thấp nhất còn đạt:

| Vòng | Cách dạy | Ngưỡng | Cùng tên | Khác tên | Cùng dòng | Ít thông tin | Nhắc nhiều | Cặp đúng tìm ra (tên trùng: 173) |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| 4 | Mốc: chỉ Wikipedia (ở 0,85) | không đạt | 96% | 60% | 75% | 84% | 95% | 174/240 |
| 5 | Tinh chỉnh mô hình vòng 4 bằng 2.031 cặp thật, `lr` 3e-5 | 0,885 | 98% | 86% | 94% | 97% | 99% | 184/240 |
| 6a | Tinh chỉnh mô hình vòng 4 bằng 3.788 cặp thật, 2 lượt | 0,82 | 98% | 86% | 86% | 96% | 99% | 202/240 |
| 6b | Như 6a, 4 lượt | 0,845 | 98% | 86% | 88% | 96% | 99% | 195/240 |
| 6c | Dạy lại từ đầu, **chung** Wikipedia đầy đủ và 3.788 cặp thật | 0,875 | 99% | 85% | 94% | 97% | 99% | 183/240 |

### Chấm cổng lần 2 (vòng 6b, ngưỡng 0,87, khoảng an toàn 5 điểm): không đạt

500 cặp mô hình đã gộp (Codex đúng 15/16 đối chứng) và 316 cặp "tìm" mới (14/16).

| | Cùng tên | Khác tên | Cùng dòng | Ít thông tin | Nhắc nhiều | Cặp đúng tìm ra |
|---|---:|---:|---:|---:|---:|---:|
| Phần chọn ngưỡng | 98% | 90% (66/73) | 91% | 96% | 100% | 189/240 (tên trùng: 173) |
| **Chấm cổng** | 96% (306/320) | **62%** (89/143) | 87% (110/127) | **82%** (243/296) | 92% | 102/117 (tên trùng: 82) |

Phần lớn cặp gộp sai là **hai trường tên khác hẳn nhau ở cùng một nơi**, ví dụ "Tiểu học Bùi Minh Trực" và "Tiểu học Nguyễn Đức Cảnh". Đây là các dòng liệt kê trường: mô hình chỉ nhận được tên và tiêu đề kiểu "<tên trường> - Phường 14 (TP.HCM)", không có câu nào, nên coi cùng địa phương là cùng trường. Bộ chọn ngưỡng gần như không có loại cặp này (nó gồm cặp rút từ các mô hình trước), nên không báo trước được.

Hai điều rút ra:

- Mô hình **chỉ tinh chỉnh bằng cặp thật** (6a, 6b) nhớ tốt loại cặp đã dạy nhưng lệch ở loại chưa dạy: trên mẫu mới nó không đạt ở ngưỡng nào. Mô hình **dạy chung** (6c) chịu mẫu mới tốt hơn hẳn: đạt cả năm nhóm trên mẫu mới ở ngưỡng 0,905.
- Cần dạy đúng loại cặp mô hình đang gộp sai. `group-pairs --train --merged` rút cặp dạy từ chính những chỗ một cách gom đang gộp, vẫn chỉ trong vùng được phép dạy (mục 4.3).

Mẫu cổng lần 2 và 316 cặp "tìm" đi kèm đã chuyển sang phần chọn ngưỡng (giờ 7 file).

### Vòng 7: dạy chung với hai lứa nhãn

Dạy lại từ đầu, chung Wikipedia đầy đủ và 6.252 cặp thật (hai lứa), 2 lượt. Hai biến thể: lấy trung bình cả đoạn (`joint2`) và lấy vector tại dấu `[M]` (`joint2-mark`). Cả hai đạt trên phần chọn ngưỡng với khoảng dư lớn (ví dụ `joint2` ở 0,90: 98% / 96% / 91% / 98% / 98%, tìm 268/357 so với 255).

Thử lặp cặp thật 3 lần trong một lượt: kém hơn trên mẫu mới, nên bỏ.

### Chấm cổng lần 3, 4, 5

| Lần | Mô hình, ngưỡng, khoảng an toàn | Cùng tên | Khác tên | Cùng dòng | Ít thông tin | Nhắc nhiều | Cặp đúng tìm ra (tên trùng) |
|---|---|---:|---:|---:|---:|---:|---|
| 3 | `joint2`, 0,90, 5 điểm | 98% | 97% | 95% | 98% | 97% | **56/98** (81) |
| 4 | `joint2-mark`, 0,83, 1 điểm | 99% | **58%** (25/43) | **64%** (7/11) | 91% | 98% | **64/75** (67) |
| 5 | `joint2-mark`, 0,86, 2 điểm | 97% | **83%** (137/165) | **74%** (95/129) | 88% | 94% | **169/204** (170) |

- **Lần 3** đúng rất cao nhưng ngưỡng quá dè dặt nên tìm được ít cặp hơn cả cách gộp tên trùng.
- **Lần 4** rút trên một vùng đã cạn: sau ba lần chấm, chỉ còn 1.614 trên 9.471 node của phần chấm cổng, toàn tên hiếm và mảnh tên do bước trích sai.
- **Thay đổi cách lấy mẫu từ lần 5** (cần biết khi đọc số): trước đó mẫu cổng loại cả node chung dòng, tiêu đề hay câu với **bộ chọn ngưỡng**. Từ lần 5 chỉ loại node dính tới **cặp đã dạy** (chung dòng, tiêu đề, câu hoặc tên), và không rút lại cặp đã chấm. Lý do: ngưỡng chỉ là một con số, khó "học thuộc" qua node dùng chung; còn cách cũ làm mẫu không còn giống dữ liệu thật. Vùng chấm cổng nhờ đó còn 7.554 node. Luật chống lẫn giữa **dạy** và **đo** không đổi.
- **Lần 5**: "cùng dòng" là chỗ yếu thật. Ở cả hai mô hình nó chỉ đúng 71–78% với mọi ngưỡng tới 0,92, nên chỉnh ngưỡng không giải quyết được. Cặp sai đa phần là **dòng kể lịch sử một trường**: trường tiền thân bị sáp nhập hay tách ("Cao đẳng Cộng đồng Kon Tum" và "Cao đẳng Kon Tum"), người chấm tính là khác tổ chức; và mảnh tên rác ("và", "nhà", "trường") bị gộp vào tên chính.

Mỗi lần trượt, mẫu cổng chuyển sang phần chọn ngưỡng.

### Vòng 8: dạy 3 lượt, ba lứa nhãn

- Dạy 3 lượt thay vì 2 giúp rõ: trên mẫu cổng lần 5 (ở 0,86), `joint2-mark` đi từ "cùng dòng" 74% lên 79%, "khác tên" 83% lên 87%, tìm ra 169 lên 173.
- Thêm lứa nhãn ba (8.684 cặp được dạy): trên toàn bộ 13 file đã chấm, `joint3` ở 0,88 đạt 98% / 94% / 91% / 97% / 98%, tìm 577/734 (tên trùng: 573). Số này lạc quan vì ngưỡng được chọn trên chính các file đó.
- Cùng mô hình đó trên mẫu cổng lần 5 (không được dạy, nhưng đã dùng để so các mô hình): ở 0,88 đạt 97% / 91% / 86% / 95% / 98%, tìm 158/204 (tên trùng: 170); ở 0,865 đạt 97% / 88% / 85% (83/98) / 93% / 96%, tìm 159/204.
- So thẳng với cách chỉ gộp tên trùng trên mẫu "tìm" của lần 5 (rút không phụ thuộc mô hình): gộp tên trùng nối đúng 170 cặp và nối nhầm 22 (đúng 89%); `joint3` ở 0,88 nối đúng 158 và nối nhầm 8 (đúng 95%). Mô hình bỏ được 17 trong 22 cặp trùng tên mà khác tổ chức, nối thêm được 17 cặp đúng khác tên, nhưng để sót 29 cặp đúng trùng tên. Trên cả 5 mẫu "tìm": 573 đúng / 87 nhầm so với 577 đúng / 17 nhầm (số này lạc quan hơn vì đã dùng để chọn ngưỡng).
- Nhưng trên mẫu cổng đại diện, **không mô hình nào đạt cả hai điều kiện cùng lúc**: ngưỡng đủ thấp để tìm được không ít hơn cách gộp tên trùng thì "cùng dòng" chỉ đúng khoảng 80%; ngưỡng đủ cao để "cùng dòng" qua 85% thì tìm ra ít hơn. Vì vậy không chấm cổng thêm: rút tiếp mẫu cho đến khi gặp lần may sẽ không nói lên gì.

### Lỗi còn lại ở "cùng dòng"

Phân loại theo lý do người chấm đưa ra (đếm gần đúng bằng từ khóa), trên các cặp cùng dòng mô hình `joint3` gộp sai ở 0,865 trong 13 file (44 cặp):

| Loại | Số cặp | Ví dụ |
|---|---:|---|
| Trường tiền thân, bị sáp nhập hoặc tách | 28 | "Cao đẳng Cộng đồng Kon Tum" và "Cao đẳng Kon Tum" |
| Mảnh tên hoặc không phải tổ chức (lỗi của bước trích node) | 10 | "và", "nhà", "trường" bị gộp vào tên trường |
| Đơn vị mẹ và con, khác | 6 | |

Người chấm tính trường tiền thân bị sáp nhập hay tách là **khác** tổ chức. Nếu định nghĩa trên đồ thị coi chúng là một, "cùng dòng" sẽ khoảng 96% (13 file) và 92–96% trên mẫu cổng lần 5. Đây là quyết định về ý nghĩa của node; ngày 08/12 người dùng chọn phương án giữ nguyên định nghĩa, nên nhãn không đổi.

### Lần chấm cổng thứ sáu (08/12): đạt

Luật được ghi **trước khi rút mẫu**: mô hình `joint3`, ngưỡng cố định 0,88; mỗi nhóm cặp đúng trên 85%; một lần rút duy nhất, trượt thì dừng. Mẫu: 750 cặp mô hình đã gộp (150 mỗi nhóm) và 600 cặp "tìm", rút từ 7.525 node phần chấm cổng không dính cặp đã dạy; không cặp nào trùng cặp đã chấm trước hay đã dạy. Cặp đối chứng người chấm trả đúng 15/16 và 14/16.

| Nhóm cặp | Đúng | "Chưa rõ" | Nếu tính "chưa rõ" là sai |
|---|---:|---:|---:|
| Cùng tên, khác dòng | 97,3% (510/524) | 15 | 94,6% |
| Khác tên | **85,6%** (172/201) | 11 | 81,1% |
| Cùng dòng | 88,2% (135/153) | 0 | 88,2% |
| Ít thông tin | 92,8% (309/333) | 19 | 87,8% |
| Được nhắc nhiều | 96,3% (158/164) | 1 | 95,8% |

- Nhóm "khác tên" sát vạch: với 201 cặp, sai số do lấy mẫu khoảng ±5 điểm, và nếu tính các cặp "chưa rõ" là sai thì không qua 85%. Cách tính (bỏ "chưa rõ") giống mọi lần chấm trước.
- Trên mẫu "tìm": gộp tên trùng nối đúng 173 cặp và nhầm 25 (đúng 87%); mô hình nối đúng 148 và nhầm 6 (đúng 96%).

### Kết quả gom trong `out/multi-update`

42.771 node thành **32.581 tổ chức** (bớt 10.190, 23,8%); 2.531 tổ chức có từ hai node, gồm 12.721 node; 24.048 node chỉ có tên nên không đem so; 833 cặp gợi ý. Bước quan hệ đã chạy lại theo cách gom này: 16.986 cạnh còn 14.873, vì một cặp thực thể ở nhiều dòng chỉ còn một cạnh.

Đọc tên trong 25 tổ chức lớn nhất thấy cả hai loại lỗi (để nguyên, không vá bằng luật tay):

- **Nối nhầm:** "Quốc hội Việt Nam Cộng hòa" (2 node) nằm chung với "Quốc hội Việt Nam"; các mảnh tên "Cộng", "Cộng hòa", "Cộng sản" nằm trong "Cộng hòa xã hội chủ nghĩa Việt Nam".
- **Chưa nối:** "VTV" và "Đài Truyền hình Việt Nam"; "CAND" và "Công an nhân dân Việt Nam"; "đội tuyển quốc gia Việt Nam" và "đội tuyển bóng đá quốc gia Việt Nam".

## 7. Mô hình sai ở đâu

Trong 96 cặp khác tên bị gộp sai ở lần chấm cổng: trường cùng tên khác cấp học ("THCS Nguyễn Trãi" và "Tiểu học Nguyễn Trãi"), các cơ quan của cùng một tỉnh (Tỉnh ủy, Hội đồng nhân dân, Ủy ban nhân dân), đơn vị con và đơn vị mẹ, tên gần giống ("Cam Hải Tây" và "Cam Hải Đông"); 13 cặp có một bên không phải tổ chức.

Các cặp mô hình vòng 1 gộp sai:

- **Cùng dòng** (nhiều nhất): đơn vị với cơ quan cấp trên ("Trường Cao đẳng Giao thông Vận tải Trung ương I" và "Bộ Giao thông Vận tải"); hai đơn vị nêu cạnh nhau ("trường cấp III Hoài Đức" và "trường cấp III Nguyễn Huệ"); tên không phải tổ chức ("bóng", "Giải").
- **Khác tên:** trường tên gần giống ("Tiểu học Phúc Tân" và "Tiểu học Phúc Diễn"; "THCS Tân Hưng" và "Tiểu học Tân Hưng").
- **Cùng tên:** trường trùng tên ở nơi khác nhau.

Hai tên cùng dòng được mô hình đọc gần như y hệt nhau (cùng tiêu đề, cùng câu, chỉ khác tên được đánh dấu), nên phải học từ ví dụ mới tách được.

## 8. Mốc so: chỉ gộp tên trùng

Không dùng mô hình, cùng bộ cặp: cùng tên 89% (144/161), ít thông tin 84% (62/74), nhắc nhiều 100% (14/14), cặp đúng tìm ra 88/125. Hai nhóm khác tên và cùng dòng không có cặp nào. Đây là luật tay, chưa được người dùng cho phép dùng.

## 9. Giới hạn của số đo

- Nhãn của máy. Có chỗ đáng ngờ, ví dụ "Giáo hội Cao Đài" và "đạo Cao Đài" bị chấm là khác nhau.
- Năm mẫu cổng đầu chỉ có khoảng 100 cặp mỗi nhóm hoặc ít hơn. Với tỉ lệ quanh 85%, sai số do lấy mẫu khoảng ±7 điểm, nên 86% và 80% không khác nhau chắc chắn. Mẫu lần sáu lớn hơn (150–500 cặp mỗi nhóm).
- Tách theo tên chỉ chặn tên **viết giống nhau**. Cùng một tổ chức viết khác đi ("MBS" và "Công ty Cổ phần Chứng khoán MB") vẫn có thể nằm ở cả bộ dạy lẫn bộ đo, vì muốn chặn phải biết trước đáp án.
- Vì không dạy các tên có trong bộ đo, những tổ chức được nhắc nhiều (thường nằm sẵn trong bộ đo) không được dạy bằng cặp thật.
- Ngưỡng và cấu hình được chọn nhiều lần trên phần "chọn ngưỡng", nên số ở mục 6 lạc quan hơn thực tế. Số đáng tin là số chấm cổng trên mẫu mới.
- Đã chấm cổng 6 lần với cấu hình, khoảng an toàn khác nhau, và đổi cách lấy mẫu một lần. Lần đạt là lần thứ sáu, **sau khi đổi điều kiện đạt** (bỏ điều kiện về số cặp tìm ra); phải đọc nó cùng với hai việc này.
- Lần 4 cho thấy mẫu cổng nhỏ rất nhiễu: 11 cặp cùng dòng thì một cặp lệch là 9 điểm.
- Trong bộ đo cũ, hai phần chọn ngưỡng và chấm cổng chia theo dòng nên có 148 trong 754 node phần chấm cổng trùng tên với phần kia (không ảnh hưởng việc dạy vì cả hai đều không được dạy).

## 10. Chạy lại

Các mô hình thử nghiệm đã được xóa ngày 08/12 theo yêu cầu người dùng; chỉ còn mô hình đang dùng. Muốn có lại một mô hình khác thì dạy lại từ nhãn trong `eval/grouping-organization/train/`.

```bash
E=eval/grouping-organization
T=$E/train
M=out/multi-update/entity/grouping-organization                 # mô hình đang dùng (lúc thử có tên grouping-organization-joint3)
# rút và chấm cặp dạy (chỉ trong vùng được phép dạy)
.venv/bin/python -m src.entity group-pairs --type Organization --out out/multi-update --to $T --train --model <mô hình> --name <tên> --per 1500 --avoid $E/*.json
.venv/bin/python -m src.entity group-grade $T/<tên>.json --workers 4
# dạy, đo trên Wikipedia, chọn ngưỡng trên data thật
.venv/bin/python -m src.entity group-train --kind Organization --data data/wiki-organization-full --out $M/model --lr 3e-5 --epochs 3 --pooling mean --pairs $T/*.json --measured $E/*.json --real out/multi-update --dump viwiki-20261201 --dump-sha1 d0b4849bfc788fb144d90d95a09858eb7940dc7e
.venv/bin/python -m src.entity group-eval --kind Organization --data data/wiki-organization-full --modes mean span marked --trained $M/model --report $M/eval.json --out out/multi-update
.venv/bin/python -m src.entity group-calibrate --type Organization --out out/multi-update --model $M/model --report $M/eval.json --pairs $E/*.json --threshold 0.88 --precision-only
# chấm cổng: gom xem trước, rút mẫu mới, chấm, rồi calibrate lại kèm --gate
.venv/bin/python -m src.entity group --type Organization --out out/multi-update --model $M/model --report $M/eval.json --to $M/preview --accept-failed-gate
.venv/bin/python -m src.entity group-pairs --type Organization --out out/multi-update --to $E --merged $M/preview --name <tên cổng> --per 100 --trained-on $T/*.json
```

`$E/*.json` là cả bộ đo (không gồm thư mục con `train/`). Khi chấm cổng, `--pairs` không được chứa các file cổng mới. Lần chấm đạt dùng 13 file cũ cho `--pairs` và `--gate $E/machine-labels-gate-10.json $E/machine-labels-find-test-6.json`, kèm `--threshold 0.88 --precision-only`; sau đó `group --type Organization --out out/multi-update` (không cần `--accept-failed-gate`).
