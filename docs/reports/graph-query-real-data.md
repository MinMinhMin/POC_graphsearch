# Rà soát data thật so với mock, và kế hoạch nâng cao khả năng search

Ngày: 06/12/2026. Nhánh `feat/graph-query`. Số đo bằng script chạy trên `data/` ngày 06/12 (`branch_B.jsonl` đã dọn trùng,
`edges.jsonl` 1.403 cạnh, `nodes`, `id_map`, `persons`, `membership` từ `data.zip` mới). Chỗ nào là số đọc tay thì ghi rõ.

## 1. Kết luận ngắn

1. **Mock cũ khác data thật ở cả hai tầng.** Tầng bản ghi: mockb dựng từ `branch_B` chưa dọn trùng nên 315/796 bản ghi của nó
   không còn tồn tại, và phần lớn "tên trùng" của mockb chỉ là bản sao. Tầng quan hệ: cạnh thật là quan hệ người–người
   (cha/con, vợ/chồng, cấp trên, thầy/trò, ...), còn mock toàn quan hệ người–tổ chức (làm việc tại, thi đấu cho, học tại).
   Hai bộ chỉ chung duy nhất `spouse_of`.
2. **Đã sửa trong lượt này (tầng bản ghi):** mockb gộp bản trùng theo `branch_B` mới, dựng lại ba bộ câu hỏi trên graph đã sửa (mục 4).
3. **Chưa sửa (tầng quan hệ):** engine, luật, bộ câu hỏi chưa biết gì về 16 quan hệ thật. Cần một dataset dựng từ cạnh thật
   (`realb`) và từ vựng quan hệ họ hàng cho bộ phân tích câu hỏi. Đó là phần kế hoạch ở mục 5, chờ duyệt các quyết định ở mục 6.
4. **Data thật chưa nạp được qua contract hiện hành** (mục 3.4): đây là việc của nhánh entity/relation, chỉ nêu ở đây, không sửa `contract/`.

## 2. `branch_B` sau khi dọn trùng

| | Trước | Sau |
|---|---:|---:|
| Bản ghi | 111.335 | 101.153 |
| Bản ghi có mô tả | 24.288 | 14.432 |

- Đã bỏ 10.182 bản ghi, **không thêm bản nào, không đổi nội dung bản nào còn lại**. 10.180/10.182 bản bị bỏ có một bản còn sống trùng
  hẳn (tên, mô tả); 9.854 trùng cả `path`. Quy tắc chọn bản giữ lại chưa được ghi ở đâu; bản bị bỏ có id khác bản còn sống, nên **id cũ không dùng lại được**.
- 9.856 bản bị bỏ có mô tả: dọn trùng làm số bản ghi có mô tả giảm 41%, nên con số "24.393 bản ghi có mô tả" trong
  [graph-query-data-analysis.md](graph-query-data-analysis.md) mục 2 đã cũ.
- Còn 297 tên (330 bản ghi dư) vẫn trùng tên với mô tả khác nhau: đây mới là trùng tên thật hoặc cùng người viết khác đi.

## 3. Data thật khác mock ở đâu

### 3.1. Bảng so sánh

| | Mock (mockb v1) | Data thật (`data/edges.jsonl`) |
|---|---|---|
| Quan hệ | `works_for` 381, `plays_for` 269, `participates_in` 231, `studied_at` 81, `part_of` 8, `subsidiary_of` 4, `spouse_of` 2 | `parent_of` 276, `superior_of` 248, `collaborates_with` 156, `same_group_as` 139, `spouse_of` 134, `sibling_of` 98, `portrays` 81, `mentor_of` 67, `performs_work_of` 50, `co_involved_with` 39, `confronts` 35, `relative_of` 34, `successor_of` 21, `friend_of` 13, `partner_of` 8, `business_partner_of` 4 |
| Đầu cạnh | người → tổ chức, trường, sự kiện (hub 30–57 người) | **người → người**, 1.403/1.403 cạnh; không có tổ chức nào |
| Hình graph | hình sao quanh hub | thưa: 1.858 người, bậc trung bình 1,5, 566 thành phần liên thông (349 cặp đôi), lớn nhất 100 người, bậc cao nhất 13 (Lê Thánh Tông, Hồ Chí Minh) |
| Thuộc tính cạnh | `role`, `position`, `start_date`, `end_date` | **không có** (`attributes: {}` ở cả 1.403 cạnh) |
| Đơn vị node | một bản ghi một node (`record_id`) | một **lần nhắc** một node (`record~p1`, `record~p2`); `persons.jsonl` gộp 49.866 lần nhắc thành 29.905 người; cạnh trỏ tới lần nhắc |
| Phương pháp, độ tin cậy | `metadata` 0,7 đều; `manual` 1,0 | `method: model`, độ tin cậy 0,20 đến 1,00; 100 cạnh dưới 0,5 |
| Bằng chứng | câu nguyên văn của mô tả | câu nguyên văn: `description` 1.244, `canonical_name` 147, `attrs.description` 12 |
| Chiều quan hệ | gần như toàn có hướng | chưa có ontology cho 16 quan hệ. Đọc theo nghĩa: 6 quan hệ có hướng (`parent_of`, `superior_of`, `mentor_of`, `successor_of`, `portrays`, `performs_work_of`) và 10 quan hệ đối xứng (`relative_of`, `confronts` còn cần nhóm relation xác nhận); không cặp đối xứng nào được ghi cả hai chiều |
| Trùng tên | 200 tên có từ hai node, 187 trong đó là bản sao của một bản ghi | trong graph cạnh: 73/1.780 tên mơ hồ giữa các người; toàn bộ `persons.jsonl`: 4.632/22.960 tên |

### 3.2. Hệ quả cho bộ phân tích câu hỏi hiện tại

Đọc code (`src/graph/nl.py`, `engine.py`, `edgefilter.py`), chưa chạy trên data thật vì chưa dựng được dataset thật:

- Luật chỉ có cụm từ cho 7 quan hệ ban đầu cộng `plays_for`, `studied_at`, `part_of`. Không có từ nào cho cha, mẹ, con, anh chị em, thầy, trò,
  cấp trên, người kế nhiệm, vai diễn. Hai chế độ LLM dùng nhãn tiếng Việt viết cứng trong `RELATION_LABELS`; quan hệ không có nhãn
  thì hiện tên tiếng Anh (`step_label`).
- Cả cơ chế lọc theo thuộc tính cạnh (phương án A: "chủ tịch Vingroup", "giải nhì", "tiền đạo") **không có đất dụng võ**: cạnh thật không
  mang thuộc tính nào. Chức vụ nằm trong chính loại quan hệ (`superior_of`).
- `max_confidence` đã lưu trên cạnh nhưng chỉ hiện ra giao diện, không dùng để lọc. Với cạnh thật có độ tin cậy từ 0,2, đây là thiếu sót.
- Engine không dùng mô tả bản ghi. Data thật có 14.432 bản ghi có mô tả mà chỉ 925 bản ghi (0,9% của 101.153) sinh ra cạnh,
  nên phần lớn câu "X là ai", "X có quan hệ gì" sẽ rỗng nếu chỉ nhìn cạnh.
- Câu họ hàng cần ghép bước: ông/bà = `^parent_of, ^parent_of`; anh em họ, chú, bác, dì, cháu đều là chuỗi hai bước trở lên.
  Trong data thật, 62 chuỗi hai bước có từ 8 node xuất phát trở lên (nhiều nhất: `^superior_of, superior_of` 144 node xuất phát,
  `same_group_as` hai lần 109, `^parent_of, parent_of` tức anh chị em ruột 84, `parent_of, ^parent_of` tức người cùng có con 86).
  Chuỗi ba bước hầu như không có đủ ví dụ để đo.
- Giới tính không có trong node. "Mẹ của X" và "cha của X" chỉ phân biệt được nếu suy ra giới tính từ mô tả ("Bà ...", "Ông ...", "ái nữ"), nếu không
  thì chỉ trả "cha mẹ của X".

### 3.3. Chất lượng cạnh thật (đọc tay 27 cạnh, mỗi dải độ tin cậy 9 cạnh; không phải gold)

| Dải | Cạnh | Nhận xét khi đọc |
|---|---:|---|
| dưới 0,5 | 100 | khoảng nửa sai hoặc yếu: "Kim Ngọc – Bí thư Vĩnh Phú" thành `superior_of` tới *Vĩnh Phú* (tên tỉnh), "chị hoặc em của X lấy Quang Trung" thành `spouse_of` giữa X và Quang Trung |
| 0,5 đến dưới 0,8 | 320 | phần lớn đúng; có chỗ đổi chủ thể ("em gái của Lê Tông" thành `sibling_of` với Lê Phụ Trần) |
| từ 0,9 | 712 | phần lớn đúng; lỗi loại node ("Tứ Bất Tử" là khái niệm chứ không phải người), lỗi quan hệ (`performs_work_of` Hoàng Chí Bảo tới Hồ Chí Minh) |

Mẫu quá nhỏ để chốt ngưỡng. Kế hoạch dưới đây dùng 0,5 làm mặc định tạm và đo lại bằng mẫu có người chấm (mục 5, bước 3.3).
Một lỗi cấu trúc đáng chú ý: `type_status: tentative` ở mọi node; có node "Person" thật ra là vật thể ("Pha Lê" là thủy tinh pha lê).

### 3.4. Contract chưa nhận data thật (đã cũ: xem mục 9)

Bản ghi ngày 06/12 sáng: `contract.check --dir data` với `contract/` của `main` báo 337.188 lỗi (`role` trong `id_map`, đầu cạnh
`{"node_id"}`, `method: model`, 16 quan hệ chưa có trong ontology, `persons`/`membership` chưa có trong contract). Sau khi merge
`feat/relation` (06/12 chiều), ba lỗi đầu đã được contract nhận; danh sách chốt ở mục 9.

## 4. Đã sửa: mock và bộ câu hỏi

### 4.1. mockb: gộp bản trùng (`eval/graph/mockb/dedupe_mockb.py`)

Giữ nguyên tập người đã chọn (để bộ câu hỏi viết tay còn dùng được), không chọn lại từ đầu:

1. Bản ghi không còn trong `branch_B` thì đổi sang bản còn sống có cùng (tên, mô tả, path): 314 bản; 1 bản chỉ khớp được theo tên (tên đó chỉ còn một bản).
2. Các node chung bản ghi sau bước 1 gộp lại; node_id cũ giữ nếu còn hợp lệ. Hash `mention_id` của người đổi theo `record_id` nguồn.
3. Cạnh đổi `record_id`, bỏ dòng giống hệt. `dedupe_map.jsonl` ghi 315 cặp id cũ → mới.

| | mockb v1 | mockb v2 |
|---|---:|---:|
| Bản ghi | 796 | 577 |
| Node trong Neo4j (gồm node ngoài) | 898 | 705 |
| Quan hệ trong Neo4j | 976 | 705 |
| Tên gốc có từ hai node Person | 200 | 33 |
| Hub lớn nhất (số cạnh vào) | Đội tuyển bóng đá quốc gia Việt Nam 57 | Học viện Âm nhạc Quốc gia Việt Nam 35, Đội tuyển 33 |

`python -m contract.check --dir eval/graph/mockb`: 0 lỗi. `dedupe_mockb.py` chạy lần hai không đổi gì (`--check` kiểm).
Trong 33 tên còn mơ hồ, `persons.jsonl` (nhóm entity) coi 18 tên là **cùng một người**, 14 là người khác nhau, 1 không có dữ liệu.
Chưa gộp theo `persons.jsonl` vì đó là quyết định về luật "trùng tên thì hỏi lại" (mục 6, quyết định 2).

Silver giữ nguyên: nó tự chứa `records.jsonl`; 41/123 id bản ghi trỏ tới bản đã bị dọn nhưng nội dung đúng bằng bản sống sót.

### 4.2. Bộ câu hỏi

| Bộ | Trước | Sau |
|---|---|---|
| mockb viết tay (80 nhóm) | 27 nhóm trỏ tới id đã mất; 19 nhóm có đáp án lặp tên | dựng lại bằng `make_bench.py --dataset mockb`; 34 câu đổi tập đáp án (hub nhỏ lại); 0 đáp án lặp tên; SPEC viết tay không phải sửa |
| roles (55 nhóm) | 27 nhóm trỏ tới id đã mất; 16 nhóm đáp án lặp tên | dựng lại bằng `make_roles.py`, vẫn 55 nhóm, 159 câu; `--check` khớp |
| sinh từ đường đi (108 nhóm) | 49 nhóm trỏ tới id đã mất; 27 nhóm đáp án lặp tên | xem mục 4.3 |
| silver (35 nhóm) | 16 nhóm có id bản ghi đã mất | không đổi (graph silver không đổi) |

Mọi số đo cũ (`baseline/`) là số trên graph cũ: **không so trực tiếp với số đo trên graph mới**. Các file `baseline/` cũ để nguyên làm lịch sử.
Bộ roles và bộ sinh dựng lại là **câu hỏi mới trên graph mới**, nhưng luật và prompt từng được chỉnh trên dev cũ và khung câu của roles không đổi,
nên các tập `test` này không "sạch" như tập chưa ai thấy: nếu đo, phải ghi rõ đây là test trên graph mới, khung câu đã quen.

### 4.3. Bộ sinh

Dựng lại bằng `make_generated.py`: đường đi lấy mẫu lại từ graph mới nên các câu kiểm cách nói (cặp tên thật) và bước thẩm định phải gọi LLM
(`CLOUD_*` trong `.env`, gpt-4o-mini; 476 lần gọi, 193 lần lấy từ bộ nhớ đệm). Kết quả ở mục 7.

## 5. Kế hoạch nâng cao khả năng search

Thứ tự theo phụ thuộc. Mỗi bước có tiêu chí xong để khỏi tự chấm.

### Bước 1. Dataset từ cạnh thật (`eval/graph/realb`)

- Bộ chuyển đổi `eval/graph/realb/make_realb.py` đọc `data/*.jsonl`: node là **người** (`person_id`), tên và alias từ `persons.jsonl`, `source_ids` là mọi
  bản ghi của người đó, thuộc tính `birth_year` rút bằng `birth_year()` có sẵn trong `make_mockb.py`, thêm câu đầu của mô tả để phục vụ "X là ai".
- Đầu cạnh viết lại thành `mention_id` + `mention_map` về node người (đúng contract hiện hành, không cần chờ nhóm entity). `method: model` ghi thành `llm`, giữ nguyên
  `confidence` và `evidence`.
- `relation_types.yaml` cho 16 quan hệ, mỗi quan hệ có `symmetric`, `meaning`, nhãn tiếng Việt hai chiều. Gửi bản này cho nhóm relation để họ chốt (hoặc sửa).
- Phạm vi nạp: 1.858 người có cạnh cộng người trùng tên với họ (để thử mơ hồ), không nạp cả 29.905 người; mốc kích thước và tốc độ trên 100 nghìn node là việc riêng
  (xem Bước 5).
- **Xong khi:** `contract.check --dir eval/graph/realb` 0 lỗi; nạp Neo4j được; số cạnh và số người trong Neo4j khớp số đếm ở mục 3.

### Bước 2. Bộ phân tích câu hỏi cho quan hệ họ hàng và xã hội

2.1 Nhãn quan hệ lấy từ ontology (`meaning` và nhãn hai chiều) thay vì `RELATION_LABELS` viết cứng; luật, `llm`, `pick` cùng đọc một nguồn.
2.2 Bảng từ họ hàng, **sinh từ ontology cộng danh sách từ cố định**, không đoán: cha, mẹ, bố, con, vợ, chồng, anh, chị, em, thầy, học trò, bạn, cấp trên,
    người kế nhiệm, vai diễn, người thủ vai. Từ ghép chuỗi (ông bà, cháu, chú bác, anh em họ) khai thành chuỗi quan hệ và kiểm bằng `check_chain`.
2.3 Giới tính: mặc định "chưa biết"; câu "mẹ của X" khi giới tính cha mẹ không xác định thì trả cha mẹ kèm ghi chú, hoặc từ chối. Xem quyết định 3.
2.4 Lọc độ tin cậy: tham số `min_confidence` (mặc định 0,5), hiện độ tin cậy trên từng dòng, đếm số cạnh bị ẩn ("còn 3 kết quả dưới ngưỡng").
2.5 Chế độ "X là ai": thêm câu đầu của mô tả bản ghi khi có, kèm cạnh; người không có cạnh nào vẫn có câu trả lời thay vì rỗng.
2.6 Với quan hệ đối xứng, kết quả không báo hai lần; với `^superior_of, superior_of` (548 cặp, bị hub vua chúa chi phối) giữ giới hạn 50 và báo `truncated`.
- **Xong khi:** 62 chuỗi hai bước ở mục 3.2 đều có đường đi từ câu hỏi tiếng Việt tới kế hoạch đúng ở chế độ `rules` trên dev; `wrong_chain` do sai chiều bằng 0
  trên 6 quan hệ có hướng; câu hỏi giới tính, ngày tháng, "cựu" bị từ chối đúng theo quyết định đã chốt.

### Bước 3. Bộ câu hỏi cho data thật (`eval/graph/bench/realb/`)

3.1 Dựng như bộ roles: khung câu cố định, đáp án lấy thẳng từ danh sách cạnh bằng hàm duyệt riêng, không qua engine. Chọn chuỗi theo mục 3.2
    (chỉ chuỗi có từ 8 node xuất phát trở lên), thêm câu rỗng, đối chứng, và câu mơ hồ lấy từ 73 tên trùng thật.
3.2 Chia `dev` / `test` / `fresh` theo nhóm từ đầu; ghi tập nào đã chạy mấy lần ngay trong README.
3.3 Mẫu chấm độ chính xác cạnh: 150 cạnh phân tầng theo quan hệ và dải độ tin cậy, xuất `review.html` cho người chấm (đáp án cạnh hiện do model ghi). Số đo này là
    độ chính xác của **dữ liệu**, tách khỏi điểm của **bộ phân tích câu hỏi**; từ đó chốt ngưỡng `min_confidence` bằng số.
3.4 Giữ mockb v2, silver làm bộ hồi quy từ vựng tổ chức; không trộn điểm giữa các bộ.
- **Xong khi:** `make_*.py --check` khớp; bộ có ít nhất 20 nhóm mỗi họ chuỗi chính; README ghi rõ giới hạn (khung cố định, đáp án do máy duyệt từ cạnh model).

### Bước 4. Đo và quyết định

Chạy `dev` để chỉnh, `test` đúng một lần cho cả bốn chế độ, báo kèm tỉ lệ cạnh sai ước lượng ở Bước 3.3. Không báo điểm bench như chất lượng thật khi đáp án còn do model ghi.

### Bước 5. Quy mô (làm sau cùng, tách khỏi độ đúng)

Nạp đủ 110.993 node; đo thời gian tra tên, chỉ mục `NameKey`, truy vấn có hub; chưa có số nào cho cache lạnh.

## 6. Quyết định

Trạng thái ngày 06/12/2026. Hai quyết định do người dùng chốt; ba quyết định còn lại là **mặc định tôi chọn để làm tiếp, chưa ai xác nhận**.

1. **Cạnh thật ở dataset riêng (`realb`): người dùng chốt.** Làm 100% trên data thật, bỏ phần Neo4j dựng từ mock; Neo4j, `./run.sh` và giao diện nạp `realb` mặc định.
   `mockb` và `silver` giữ trong repo làm bộ hồi quy từ vựng người–tổ chức.
2. **Theo `persons.jsonl`: mặc định tôi chọn, chưa xác nhận.** `realb` gộp các lần nhắc cùng `person_id` thành một node (cạnh thật trỏ tới lần nhắc). Với mockb: đã gộp bản trùng
   (v2); 18/33 tên còn mơ hồ giữ lại để thử luật hỏi lại. Luật "trùng tên thì hỏi lại ngay" đã chốt ngày 05/12 không đổi.
3. **Giới tính suy từ mô tả: người dùng chốt.** Luật ở `src/graph/gender.py`, không đoán: thiếu bằng chứng thì không có khóa `gender`; câu hỏi theo giới tính chỉ trả người đã rõ giới tính
   và ghi số người chưa rõ vào ghi chú. Chưa có mẫu người chấm độ chính xác của phần suy này.
4. **Ngưỡng độ tin cậy 0,5: mặc định tạm của tôi, chưa xác nhận.** Dựa trên đọc tay 27 cạnh. Chốt bằng số sau Bước 3.3 (mẫu người chấm, chưa làm).
5. **`contract/` không sửa: mặc định tôi chọn, chưa xác nhận.** `realb` tự chuyển đổi (README của `eval/graph/realb`); danh sách điểm lệch ở mục 3.4 vẫn cần gửi nhóm entity/relation.

## 7. Trạng thái bộ sinh sau khi dựng lại

Bộ mới: 315 câu, 105 nhóm (dev 54 nhóm, test 51 nhóm); `make_generated.py --check` khớp graph và bộ nhớ đệm.

**Mất phạm vi so với bản cũ:** bước kiểm cách nói bằng LLM loại hai quan hệ, `plays_for` và `participates_in` (chỉ 2/8 cách nói danh từ qua được kiểm cùng nghĩa,
cần ít nhất 3; ngưỡng không hạ). Bước kiểm dùng cặp tên thật lấy từ graph nên đổi graph là đổi kết quả kiểm; LLM kiểm không ổn định giữa hai lần dựng.
Các bước đi trong bộ mới: `works_for` 103, `studied_at` 76, `subsidiary_of` 26, `part_of` 7, **không có `plays_for` và `participates_in`**.
Bộ này vì vậy không còn đo hai quan hệ đó (mockb viết tay và roles vẫn đo). Còn 5 nhóm có đáp án lặp tên: là người khác nhau cùng tên (trong 33 tên
còn mơ hồ), không còn là bản sao.

Việc nên làm: chạy lại bước kiểm với số cặp tên nhiều hơn 3 hoặc cho quan hệ hai chiều cách nói viết tay đã duyệt, thay vì tin một lần LLM kiểm. Chưa làm vì đổi quy tắc kiểm là
quyết định về độ chặt của bộ này.

Số đo mới (chạy `rules` trên `dev`, không lưu vào `baseline/`): mockb 46/46; roles 77/83 (R007 và R045 "vô địch" bị `no_plan` vì luật nhầm sang `spouse_of`;
đây là lỗi luật đã thấy từ bộ roles cũ, chưa sửa). Chưa đo `llm`, `auto`, `pick` trên v2, và không chạy `test` của bộ nào.

## 8. Kết quả sau khi làm 100% trên data thật (06/12/2026)

Theo quyết định ở mục 6 (làm trên data thật, giới tính suy từ mô tả). Số đo và giới hạn đầy đủ nằm ở `eval/graph/bench/README.md`, mục "Dữ liệu thật (`realb/`)".

| Bước | Trạng thái |
|---|---|
| 1. Dataset `eval/graph/realb` | Xong. `contract.check` 0 lỗi; Neo4j, `./run.sh load`, giao diện mặc định dùng realb |
| 2. Bộ phân tích họ hàng và xã hội | Xong cho `rules` (`src/graph/social.py`): 16 quan hệ, giới tính theo từng bước, ông bà/cháu hai bước, ngưỡng 0,5, ghi chú số kết quả bị ẩn và số node chưa rõ giới tính. Từ chối rõ ràng "người thân", "ông của X" (không rõ quan hệ nào). `llm` và `pick` có trường `gender` |
| 3.1–3.2 Bộ câu hỏi realb | Xong: 641 câu, 224 nhóm, dev 356 / test 285; `fresh` 54 câu do LLM viết theo thói quen gõ tìm kiếm (vòng 2) |
| 3.3 Mẫu người chấm cạnh và giới tính | **Chưa làm** |
| 4. Đo | Dev: rules 356/356, auto 356/356, llm 275/356, pick 287/356. Test (chạy một lần): rules 284/285, auto 283/285, llm 222/285, pick 220/285 |
| 5. Quy mô 100 nghìn node | **Chưa làm** |

Đọc kèm: khung câu, từ vựng luật và đáp án do cùng một người viết cùng lúc; đáp án do máy tính từ cạnh model, chưa người duyệt; tập test đã dùng (nhiễm nếu chỉnh theo nó); test không có câu đáp án rỗng (lỗi bộ sinh, ghi ở README bench).
Điểm gần 100% của luật không phải chất lượng trên câu hỏi người dùng thật.

**Vòng 2 (chiều 06/12):** luật so theo dấu (hết "vô địch" → vợ, "bà" → ba, "lấy" → kết hôn khi không đi với người); llm/pick có tên đã tra và ví dụ động trong prompt (dev: llm 319/356, pick 324/356). Tập `fresh` chạy một lần: **rules 42/54, auto 46/54, llm 40/54, pick 41/54**: đây là số gần chất lượng thật nhất hiện có. Chi tiết: README bench, mục "Vòng 2".

Việc còn lại, theo thứ tự nên làm:
1. Mẫu người chấm 150 cạnh (phân tầng quan hệ × dải độ tin cậy) và mẫu người chấm giới tính suy từ mô tả, để chốt ngưỡng 0,5 bằng số. Đây là chỗ quyết định độ tin của mọi con số ở trên.
2. Sửa các lỗi `fresh` chỉ ra (cách nói thiếu, "thay" không dấu, chiều "ai dưới quyền"), rồi viết một tập fresh MỚI để đo lại, tốt nhất từ câu người dùng thật.
3. Sửa bộ sinh để có câu đáp án rỗng ở cả test (đổi tập test, nên dựng thành tập mới chứ không ghi đè tập đã dùng).
4. Gửi nhóm entity/relation danh sách lệch contract ở mục 3.4.
5. Thử quy mô 100 nghìn node (tốc độ tra tên, hub, cache lạnh).
6. Hai lỗi biết rồi: tên không dấu trùng từ thường (P110-2, "le si la"); câu ngoài phạm vi có thực thể trong graph bị LLM trả tổng quan (P206-1); và "vô địch" bị luật mockb đọc thành `spouse_of`.

## 9. Chốt 5 điểm lệch giữa `src/graph` (realb) và contract của `feat/entity`, `feat/relation`

Đối chiếu ngày 06/12/2026 sau khi merge `origin/feat/relation` (commit `61249c4`) vào `feat/graph-query`; tài liệu gốc: [contract.md](../contract.md) mục 2.4,
2.6, 2.9, 2.10, 2.11 và [handoff/graph-query.md](../handoff/graph-query.md). Đo trên máy này: sáu file trong `data/` khớp mã băm của bảng bàn giao;
`python -m contract.check --dir data --ontology ontology --data data/branch_B.jsonl` cho **0 lỗi** (`nodes`, `id_map`, `edges`;
`persons`, `membership` chưa có schema nên không được kiểm). Nghĩa là **dữ liệu đã đúng contract mới; phần lệch nằm ở `src/graph` và
ở adapter `eval/graph/realb/make_realb.py`**. Muốn chạy thẳng `out/` và bỏ adapter thì phải xử lý đủ 5 điểm dưới đây.

| # | Điểm lệch | Contract nói | Adapter realb đang làm | Ai làm | Việc cần làm |
|---|---|---|---|---|---|
| 1 | Đọc `id_map`, `nodes` theo định dạng mới | Một bản ghi nhiều node (`record~pN`); khóa `id_map` là (`record_id`, `node_id`); đầu cạnh `{"node_id"}`; `method: model` | Viết lại đầu cạnh thành `mention_id` + `mention_map`, đổi `model` thành `llm` để contract cũ nhận | **graph-query** | Sửa `build.py`: `apply_batch` xóa theo `source_ids` của cả lô (bàn giao 4.1a), khóa `id_map` (4.1b), đọc đầu `{"node_id"}`. Contract đã nhận cả ba, không cần nhóm khác |
| 2 | Gom người | Node người là `person_id` = `node_id` nhỏ nhất (dạng `record~pN`) của các node thành viên; node thành viên không xuất; đổi đầu cạnh sang `person_id` SAU khi kiểm cạnh, sắp đầu đối xứng sau khi đổi (2.10) | `node_id` = `record_id` nhỏ nhất của người; người chỉ được nhắc thành node ngoài `m:` | **graph-query** | `build.py` đọc `membership.jsonl` + `persons.jsonl` (bàn giao 4.1c; `docs/handoff/graph-query-build.diff` áp được không xung đột, đã kiểm bằng `git apply --check`). Hệ quả: đổi toàn bộ `node_id` trong bộ câu hỏi realb, nên `rawgraph.py` phải đọc `persons`/`membership` và dựng lại `questions.yaml`, `fresh/` (đáp án giữ nghĩa, chỉ đổi id) |
| 3 | Ontology | Dùng `ontology/relation_types.yaml` chung: 23 quan hệ (7 của POC + 16 người–người), loại node `Person` và `Other`; **`relative_of` và `confronts` có hướng** (source là bề trên / source đánh bại); `relative_of` ràng buộc "cần role" | Tự sinh `relation_types.yaml` riêng: chỉ `Person`, **`relative_of` và `confronts` đối xứng** | graph-query + **cần nhóm relation xác nhận** | Bỏ ontology riêng, đọc `ontology/`. Engine cần bước "hai chiều" cho quan hệ có hướng (`họ hàng của X`, `đối thủ của X` = cả xuôi lẫn ngược), chưa có trong `query.py`. Hỏi nhóm relation: chiều của 34 cạnh `relative_of` và 35 cạnh `confronts` có đáng tin không, và ràng buộc "cần role" trong khi mọi cạnh `attributes: {}` |
| 4 | Thuộc tính suy ra của người | `attributes` của node người là `{"members": {node_id: attributes}}`; node thành viên chỉ có `type_status`, `extracted_by`, `mentions`, `record` (đếm trên `data/nodes.jsonl`: 49.866 node người, không có khóa nào khác). Không có giới tính, năm sinh, mô tả | Ghi thẳng `gender`, `gender_evidence`, `birth_year`, `description` vào `attributes` của node | **cần chốt giữa graph-query và entity** | Hai cách: (a) nhóm entity xuất các khóa này vào `nodes.jsonl` (họ có mô tả bản ghi); (b) graph-query suy lúc nạp (`gender.py`, `profile.py` đọc mô tả bản ghi qua `source_ids`) và ghi vào một khóa riêng, ví dụ `attributes.derived`, để không lẫn với `members`. Contract hiện chưa cho phép khóa nào ngoài `members`: cách nào cũng cần ghi vào [contract.md](../contract.md) 2.10 |
| 5 | Kiểm `graph.json` và file người đã gom | `contract.check` chưa hiểu node người đã gom (2.11 "Chưa sửa"); `persons`, `membership`, `suggestions` chưa có schema; chưa có `mention_map` (chưa cần) | Không dùng `graph.json` của người gom nên không vướng | **contract (nhóm relation/entity)** | Sửa `contract/check.py` theo 2.10 và thêm schema cho ba file. Cho tới lúc đó, lệnh kiểm trước khi merge của `feat/graph-query` ([contract.md](../contract.md) mục 3) không đạt được với `out/graph.json`, và theo 2.11 không được đổi cách dựng graph để làm vừa lệnh kiểm |

Thứ tự làm: 1 và 2 cùng lúc (cùng một bản sửa `build.py`), rồi 3, rồi 4; điểm 5 chờ nhóm khác. Sau 1–3 thì `./run.sh load` đọc thẳng `data/`
(hoặc `out/`) với `--ontology ontology`, và `make_realb.py` chỉ còn giữ cho việc suy thuộc tính ở điểm 4 nếu chọn cách (b).
**Cập nhật 06/12/2026 tối:** điểm 1, 2, 3 đã làm (`build.py` đọc `membership`/`persons`, khóa `id_map` `record|node`, từ chối cạnh tự nối
sau khi gom; ontology chung, `relative_of`/`confronts` hỏi hai chiều qua `ask_both_directions` trong `src/graph/lexicon.yaml`). Điểm 4
làm theo cách (b): `src/graph/derive.py` suy lúc nạp, ghi vào `attributes.derived`, người đọc qua `profile.view`; **đây là lựa chọn của
Claude, chưa được người dùng và nhóm entity xác nhận, và chưa ghi vào [contract.md](../contract.md) mục 2.10**. Điểm 5 vẫn chờ nhóm khác. Kết quả bench trên dữ
liệu contract: `eval/graph/bench/README.md`, mục "Dữ liệu contract".
Bản gốc (trước cập nhật): chưa làm điểm nào trong năm điểm này: phiên này chỉ đối chiếu và ghi lại. Quy mô (91.032 node khi nạp đủ, có node người mang
`attributes` tới khoảng 46 KB) chưa đo trên Neo4j.
