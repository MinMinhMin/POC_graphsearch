# Kế hoạch ghi ngày 07/12/2026 (chưa triển khai)

Chỉ ghi lại để làm sau. Chưa sửa code, chưa chạy lại, chưa tốn tiền. Mọi số đo trên `out/multi` ngày 07/12/2026 (nhánh `spike/multi-type`).

| # | Việc | Tiền Jev thêm | Đổi cạnh đang có |
|---|---|---|---|
| 1 | Không tạo node `Other` khi đã có node có loại trùng tên dòng | 0 | không |
| 2 | Trích `role`, `start_date`, `end_date` cho quan hệ (hướng B) | khoảng 0,08–0,09 USD | chỉ thêm `attributes` |
| 3 | Bổ sung phần UI Streamlit còn thiếu | 0 (chỉ tốn khi bấm chạy quan hệ thật) | không |
| 4 | Gom được loại tổ chức | chưa ước tính (phải chạy lại quan hệ) | có: các cạnh có tổ chức |

Thứ tự đề xuất: 1, rồi 4, rồi 2. Kế hoạch 4 nên xong (hoặc quyết định bỏ) trước kế hoạch 2, vì gom tổ chức làm đổi tập cạnh người – tổ chức, đúng các cạnh mà kế hoạch 2 trích thuộc tính. Ở kế hoạch 3, nhóm A và B làm lúc nào cũng được; nhóm C làm cùng kế hoạch 1 và 2.

---

## Triển khai cả bốn kế hoạch trong một đợt

**Làm được:** sửa logic luồng (tách node, gom, quan hệ) và UI trong một đợt, ra output mới `out/multi-update`, giữ nguyên `out/multi` để so. Chưa triển khai.

Đây là **một đợt có điểm kiểm giữa chừng**, không phải sửa hết rồi chạy một phát: đổi nhiều thứ cùng lúc thì kết quả lệch sẽ không biết do đâu.

### Chuẩn bị

- Đã kiểm ngày 07/12: Codex CLI 0.166.0 đã đăng nhập, `.env` có khóa Jev, đĩa còn 52 GB.
- Chép từ `out/multi` sang `out/multi-update`: `entity/` (cache tách tên, mô hình và báo cáo đo của ba loại), `models/`, `relation/cache/`, `ontology/`.
- Khóa cache Jev là mã băm nội dung câu hỏi, nên dùng lại được ở thư mục mới, không trả tiền lần nữa. Chép cả sổ các lần gọi thì số tiền hiện trên UI là cộng dồn.
- Làm trên nhánh `spike/multi-type`, không commit nếu người dùng chưa bảo.

### Các chặng

| Chặng | Làm | Kiểm trước khi đi tiếp |
|---|---|---|
| 1 | Kế hoạch 1; UI nhóm A, B | bớt 18.487 node `Other`; file gom người, địa điểm và `edges.jsonl` giống hệt `out/multi`; Jev 0 USD |
| 2 | Kế hoạch 4, rồi chạy lại quan hệ | chỉ cạnh có tổ chức thay đổi; 5.590 cạnh người–người, người–địa điểm, địa điểm–địa điểm giữ nguyên |
| 3 | Kế hoạch 2 (thử 100 cạnh trước) | cạnh y như chặng 2, chỉ thêm `attributes` |
| 4 | UI nhóm C; tài liệu | 6 trang mở được trên `out/multi-update` và đã xem bằng mắt trên trình duyệt; `contract.check` 0 lỗi |

Chặng nào không qua điểm kiểm thì dừng, tìm nguyên nhân, không đi tiếp.

Lệnh của chặng 1 (tổ chức còn `--no-merge`; chặng 2 mới thay):

```bash
.venv/bin/python -m src.entity build --types Person Organization Location --out out/multi-update --ontology out/multi-update/ontology --update-ontology
.venv/bin/python -m src.entity group --type Person --out out/multi-update
.venv/bin/python -m src.entity group --type Location --out out/multi-update
.venv/bin/python -m src.entity group --type Organization --out out/multi-update --no-merge
.venv/bin/python -m src.relation extract --out out/multi-update --ontology out/multi-update/ontology --types Person Organization Location --update-ontology
.venv/bin/python -m contract.check --dir out/multi-update --data data/branch_B.jsonl --ontology out/multi-update/ontology
```

Xem output mới trên UI:

```bash
ENTITY_OUT=$PWD/out/multi-update ENTITY_ONTOLOGY=$PWD/out/multi-update/ontology .venv/bin/streamlit run src/entity/ui/app.py
```

### Chưa chắc được

- Mô hình gom tổ chức có vượt 85% không. Mỗi vòng dạy lại khoảng 15–30 phút máy, chưa kể chấm; số vòng không đoán trước được.
- Model trên máy có tìm được chức vụ tiếng Việt tốt không.

### Chi phí ước tính

- Tiền Jev trả thêm: khoảng 0,1–0,15 USD (chủ yếu là kế hoạch 2).
- Cho 1 triệu node có loại: khoảng 2,5 USD nếu tính một lần chạy sạch; khoảng 3,2–3,5 USD nếu cộng dồn mọi lần đã trả.

### Bốn điểm cần chốt trước để chạy liền (CHƯA CHỐT)

| # | Câu hỏi | Đề xuất của Claude |
|---|---|---|
| 1 | Tổ chức không đạt sau 5 vòng dạy lại thì dùng phương án đáy (gộp trùng tên)? | Có, ghi rõ trong output |
| 2 | Cho Codex gán nhãn cặp để dạy (không chỉ chấm)? | Có |
| 3 | Mức đạt cho `role`, `start_date`, `end_date`? | Trên 85% như tổ chức; không đạt thì để trống và báo lại |
| 4 | Trần tiền Jev? | Trả thêm tối đa 0,2 USD; mức khoảng 3 USD tính cho một lần chạy sạch |

- Người dùng trả lời "làm theo đề xuất" thì coi như duyệt cả bốn điểm và các chi tiết Claude tự đề xuất trong bốn kế hoạch.
- Chưa chốt điểm nào thì tới chỗ đó phải dừng và hỏi.

---

## Kế hoạch 1: Bỏ node `Other` trùng

### Vấn đề

```
Dòng: "Trường Tiểu Học Định Bình (Yên Định, Thanh Hóa)"

  Organization  Trường Tiểu Học Định Bình (Yên Định, Thanh Hóa)
  Location      Yên Định
  Location      Thanh Hóa
  Other         Trường Tiểu Học Định Bình (Yên Định, Thanh Hóa)   <- trùng
```

Hàm `_subject` ([src/entity/build.py:142-152](src/entity/build.py#L142-L152)) chọn node đại diện cho dòng. Khi tên dòng không có người và có 0 hoặc từ 2 tên tổ chức, địa điểm thì nó tạo `Other`. Trường học kèm huyện, tỉnh rơi vào đúng trường hợp này, nên một trường thành hai node. Node `Other` không bao giờ có quan hệ.

Có **18.487** node `Other` trùng tên với một node có loại cùng dòng: 18.423 `Organization`, 39 `Location`, 25 `Person` (18.486 trùng từng ký tự, 1 chỉ khác hoa thường hoặc khoảng trắng).

### Đề xuất

Chỉ đổi ở chỗ hiện đang định tạo `Other`: **nếu có node có loại trùng tên dòng thì lấy node đó làm node đại diện, không tạo `Other`.** Mọi trường hợp khác giữ nguyên.

- So tên với đúng tên mà node `Other` sẽ mang (`names.clean_name(record, noisy, fixes)`), sau khi chuẩn Unicode NFC, gộp khoảng trắng, không phân biệt hoa thường. Vì vậy `_subject` cần nhận thêm tên này từ `assemble`.
- Nếu từ hai node có loại cùng trùng tên: giữ `Other` như cũ, không đoán. Hiện không có trường hợp nào.
- Node được chọn: `role` trong `id_map` đổi từ `mentioned` thành `subject`, và nhận thêm tên khác của dòng (`aliases`, `attrs.aka`).
- Test viết trước, ở `src/entity/tests/test_build.py`:
  - "Trường X (Huyện Y, Tỉnh Z)": không có `Other`, node tổ chức là `subject`.
  - Dòng có nhắc địa điểm nhưng tên dòng khác: vẫn có `Other`.
  - Dòng không có tên riêng nào: vẫn có `Other`.

Cách khác đã nghĩ tới: dùng thêm `attrs.dang = "Pháp nhân"` để chọn node tổ chức. Chưa chọn, vì `dang` là nhãn nhập liệu có thể sai; có thể xét sau cho phần `Other` còn lại.

### Kết quả mong đợi

| | Hiện tại | Sau khi sửa |
|---|---:|---:|
| Node `Other` | 46.592 | 28.105 |
| Tổng node sau extract | 207.023 | 188.536 |
| Tổng node sau gom | 133.049 | 114.562 |
| Node không có quan hệ (tính mọi loại, sau gom) | 85,3% | 82,9% |
| Cạnh | 16.974 | 16.974 |

Đã chạy thử phần ghép cặp trong bộ nhớ với thay đổi này: cả 143.010 cặp ứng viên giữ nguyên hai đầu, thứ tự, dòng bằng chứng và đoạn văn. Nên không phát sinh câu hỏi Jev mới.

Tổng tiền Jev không đổi (0,41 USD). Chỉ tỉ số "tiền cho 1 triệu node, tính mọi node" tăng từ 1,98 lên 2,18 USD, vì cùng số tiền đó chia cho ít node hơn. Tính trên node có loại thì tỉ số không đổi (2,56 USD).

### Các bước khi làm

1. Viết test đỏ, sửa, chạy ba bộ test (`contract`, `src/entity`, `src/relation`).
2. Sao lưu `out/multi` (thư mục này không nằm trong git).
3. `.venv/bin/python -m src.entity build --types Person Organization Location --out out/multi --ontology out/multi/ontology --update-ontology`
4. Bước gom không đọc `Other` hay `role`, nên bốn file gom mỗi loại không cần đổi. Muốn chắc thì chạy `group` với `--to <thư mục khác>` rồi so từng byte. Tổ chức nhớ dùng `--no-merge`.
5. `.venv/bin/python -m src.relation extract --out out/multi --ontology out/multi/ontology --types Person Organization Location --update-ontology`. Mong đợi: không gọi Jev lần nào, `edges.jsonl` giống hệt.
6. `.venv/bin/python -m contract.check --dir out/multi --data data/branch_B.jsonl --ontology out/multi/ontology`
7. Sửa tài liệu: nghĩa của `Other` trong `node_types.yaml` (câu hiện tại còn từ thời chỉ có người); chú thích đầu `build.py`; mục 1 của [docs/report/multi-type.md](docs/report/multi-type.md) (câu "một node cho mỗi bản ghi không có người" ghi chưa đúng); các số node trong tài liệu bàn giao.

---

## Kế hoạch 2: Trích `role`, `start_date`, `end_date` (hướng B)

### Hiện trạng

Cả 16.974 cạnh có `attributes: {}`. Việc này đã hẹn làm sau tại [src/relation/README.md:65](src/relation/README.md#L65), [TASK_SPLIT.md:269](TASK_SPLIT.md#L269), [docs/handoff/graph-query.md:155](docs/handoff/graph-query.md#L155), [docs/report/relation.md:144](docs/report/relation.md#L144). Điều kiện hẹn (đã chạy thêm vài loại node và cặp quan hệ) đã đạt.

### Đã quyết (người dùng, 07/12/2026)

- Đi **hướng B**.
- Chấp nhận chi phí cho 1 triệu node tăng lên **khoảng 3 USD** (trước đó mức đặt ra là 2 USD).

Các mục bên dưới là đề xuất của Claude, người dùng chưa duyệt từng điểm.

### Các hướng đã xét

| Hướng | Cách làm | Được | Mất |
|---|---|---|---|
| A. Chỉ model trên máy | GLiNER tìm chức vụ, mốc thời gian và tự nối | không tốn tiền | khả năng nối đúng chưa đo, đoán là yếu |
| **B. Máy tìm ứng viên, Jev chọn** | tìm các cụm trong câu, hỏi Jev cụm nào thuộc cặp này | giá trị chép nguyên từ câu nên không bịa; dùng lại cơ chế sẵn có | sót nếu không tìm ra ứng viên |
| C. LLM đọc và trả về | gửi câu cho LLM, nhận ba giá trị | xử lý câu phức tạp tốt nhất | đắt hơn nhiều, phải kiểm chống bịa |

Jev chỉ trả lời có/không hoặc chọn trong danh sách, không tự viết ra chữ, nên phải có bước tìm ứng viên trước.

### Vì sao không dò năm bằng luật

- *"Lê Minh Châu (1944 – 2014) là đại biểu Quốc hội Việt Nam khóa X."* Đó là năm sinh, năm mất.
- *"Ông từng giữ chức Đại sứ… giai đoạn 2014–2018, sau đó làm giảng viên cao cấp tại Học viện Ngoại giao."* 2014–2018 thuộc chức đại sứ, không thuộc Học viện.

### Phạm vi bản đầu

Cạnh `works_for` (4.503), `member_of` (3.118), `owns` (263), tổng 7.884. Ước khoảng 83% câu bằng chứng có từ chỉ chức vụ và 42% có mốc thời gian.

Để sau: ngày của `born_in`, `lives_in`, `spouse_of`. `located_in` hầu như không cần.

### Cách làm

Thêm bước thứ tư vào `relation extract`, sau bước chọn loại, chỉ cho cặp đã thành cạnh trong phạm vi.

1. **Tìm ứng viên trên máy**
   - Mốc thời gian: nhận dạng định dạng (năm; tháng và năm; ngày đầy đủ; khoảng như "2016-2021", "từ… đến…"). Bước này chỉ nhận dạng, không quyết mốc thuộc quan hệ nào.
   - Chức vụ: GLiNER với nhãn kiểu "chức vụ". **Chưa kiểm model này tìm chức vụ tiếng Việt tốt không**; đây là việc đầu tiên của đợt thử.
2. **Hỏi Jev**
   - Chức vụ: chọn giữa các ứng viên và "không nêu". Chỉ có một ứng viên thì hỏi có/không (rẻ hơn).
   - Mốc đơn: "bắt đầu" / "kết thúc" / "không thuộc quan hệ này".
   - Khoảng thời gian: có/không, "đây có phải thời gian của quan hệ này".
3. **Ghi vào `attributes`**

Ví dụ kết quả mong đợi (chưa chạy thật):

```
Cạnh: Tôn Sinh Thành, works_for, Học viện Ngoại giao
1. Ứng viên:  chức vụ = "Đại sứ…", "giảng viên cao cấp"   mốc = "2014–2018"
2. Jev chọn:  chức vụ -> "giảng viên cao cấp"             "2014–2018" -> không thuộc cặp này
3. Ghi:       {"role": "giảng viên cao cấp", "start_date": null, "end_date": null}
```

- `role`: cụm chép nguyên từ câu.
- `start_date`, `end_date`: dạng `YYYY`, `YYYY-MM` hoặc `YYYY-MM-DD`.
- Câu không nêu, hoặc Jev không đủ chắc: `null`. Ngưỡng bắt đầu từ 0,9 (như bước chọn loại), chỉnh sau đợt thử và đo lại trên mẫu khác.
- Cạnh trong phạm vi luôn có đủ ba khóa; cạnh ngoài phạm vi giữ `{}`.
- Chỉ đọc **tên dòng và câu bằng chứng**, không đọc cả đoạn: rẻ hơn, truy được nguồn, ít dính năm sinh. Đổi lại sót mốc nằm ở câu khác.
- Dữ liệu gửi ra `api.typesafe.ai` (máy chủ ở Mỹ): tên dòng, câu bằng chứng, hai tên, các cụm ứng viên. Cùng loại dữ liệu bước quan hệ đang gửi.
- Câu trả lời vào cache như hiện nay, nên chạy lại không trả tiền lần nữa.

### Chi phí ước tính

Hiện đã tốn 0,410 USD: 2,56 USD cho 1 triệu node có loại (160.431 node), 1,98 USD nếu tính mọi node (207.023).

| Phạm vi | Số câu hỏi | USD thêm | Cho 1 triệu node có loại | Cho 1 triệu mọi node |
|---|---:|---:|---:|---:|
| `works_for` + `owns` | khoảng 6.600 | khoảng 0,06 | khoảng 2,9 | khoảng 2,3 |
| Cả ba loại | khoảng 10.900 | 0,08–0,09 | 3,0–3,1 | khoảng 2,4 |

- Nếu làm kế hoạch 1 trước, cột "mọi node" thành khoảng 2,5 và 2,7.
- Cơ sở ước tính: 170–205 token mỗi câu (205 là số đo ở bước chọn loại người – tổ chức), giá 0,042 USD cho 1 triệu token vào. Số câu hỏi chức vụ đếm bằng danh sách từ thô, số thật có thể khác.
- Con số 0,12 USD / 3,3 USD nói trong lúc trao đổi là ước tính cũ, đếm một khoảng thời gian thành hai câu.
- Nếu đợt thử cho thấy tổng sẽ vượt khoảng 3 USD: làm `works_for` + `owns` trước, `member_of` để sau.

### Các bước khi làm

1. **Thử trên 100 cạnh** (chia theo ba loại), tiền Jev dưới 0,01 USD: xem GLiNER tìm chức vụ ra sao, đo token mỗi câu, cho Codex chấm mù giá trị đã ghi đúng bao nhiêu và sót bao nhiêu.
2. **Dừng lại báo kết quả.** Mức đề xuất để đi tiếp: giá trị đã ghi đúng từ 95% trở lên. Nếu chạy gộp cả bốn kế hoạch thì đề xuất là trên 85% (điểm 3 ở mục "Triển khai cả bốn kế hoạch trong một đợt", chưa chốt).
3. Viết code trong `src/relation/`, test viết trước.
4. Chạy hết, chạy `contract.check`, chấm thêm một mẫu mới.
5. Sửa bốn chỗ ghi chú ở mục "Hiện trạng" và tài liệu bàn giao cho phần graph.

### Giới hạn của bản đầu

- Mỗi cặp chỉ có một cạnh, nên người giữ chức hai nhiệm kỳ chỉ lưu được một.
- Mỗi cặp chỉ lấy bằng chứng từ một dòng, nên mốc nằm ở dòng khác bị sót.
- `start_date` nằm trong khóa nhận diện quan hệ ([TASK_SPLIT.md](TASK_SPLIT.md) mục 2.9), cần báo phía graph.
- Chưa có nhãn người; kết quả chấm là nhãn máy.

---

## Kế hoạch 3: Bổ sung phần UI còn thiếu

Mục tiêu: các bước của luồng hiện tại tái hiện được qua UI Streamlit, và UI không dễ làm hỏng kết quả đang có. Thứ tự ưu tiên và các lựa chọn dưới đây là đề xuất của Claude, người dùng chưa duyệt từng điểm.

### Hiện trạng (kiểm ngày 07/12/2026)

Mở UI trên bản mới nhất (mặc định UI đọc `out/`, là bản cũ chỉ có người):

```bash
ENTITY_OUT=$PWD/out/multi ENTITY_ONTOLOGY=$PWD/out/multi/ontology .venv/bin/streamlit run src/entity/ui/app.py
```

| Lệnh | Qua UI |
|---|---|
| `entity extract`, `entity build` | Có (trang "Tìm node", "So sánh hai model") |
| `entity group` cho người, địa điểm | Có (trang "Gom node") |
| `entity group --no-merge` (tổ chức đang dùng) | Không, chỉ xem được kết quả |
| `entity group --accept-failed-gate` | Không |
| `entity sample-labels`, `score` | Có, chỉ cho người ("Gán nhãn", "So sánh hai model") |
| `entity group-sample` | Có, chỉ cho người ("Chấm cặp") |
| `relation extract` | Không, trang "Quan hệ" chỉ đọc |
| `entity dedup`, `wiki`, `wiki-audit`, `group-eval`, `group-train`, `verify`, `fetch-models`; `relation fetch-model` | Không |

Đã kiểm: cả 6 trang mở được trên `out/multi`; chạy lại tách node, gom người, gom địa điểm bằng đúng lệnh UI gọi cho kết quả trùng từng byte; 37 test giao diện đạt. Kiểm bằng bộ thử của Streamlit, **chưa xem bằng mắt trên trình duyệt**.

### Nhóm A: sửa chỗ dễ vấp (nhỏ)

**A1. Cho biết và cho chọn thư mục đang đọc.**
Thanh bên hiện đường dẫn đang dùng, có ô chọn giữa các thư mục có `nodes.jsonl` (`out/`, `out/multi/`). Chọn thư mục nào thì lấy ontology đi kèm (`out/multi/ontology/`). Ghi biến `ENTITY_OUT`, `ENTITY_ONTOLOGY` vào README. Chỗ sửa: `ui/app.py`, `explore.Paths`.

**A2. Trang "So sánh hai model": tick sẵn các loại node đang có trong thư mục.**
Hiện chỉ tick "Người", bấm ghi sẽ mất node tổ chức và địa điểm (có cảnh báo). Chỗ sửa: `common.kind_choice`, `compare_page._write`.

**A3. Đếm đúng theo loại ở phần xem trước.**
Hiện "Sẽ ghi: Khác = 157.157" là gộp tổ chức, địa điểm và `Other`; số `Other` thật là 46.592. Chỗ sửa: `compare_page._preview`.

### Nhóm B: tái hiện được luồng chính

**B1. Trang "Gom node": thêm lựa chọn "Không gom, mỗi node một nhóm".**
- Chạy `group --type <loại> --no-merge --to <thư mục xem trước>`. Không truyền `--model`, `--report` (lệnh từ chối nếu đi cùng `--no-merge`).
- Bấm được cả khi mô hình chưa qua cổng đo.
- Xem trước rồi mới ghi, như hiện nay.
- Kiểm: với tổ chức, bốn file xem trước trùng từng byte bản đang có trong `out/multi`.

**B2. Trang "Quan hệ": chạy được, hai nấc.**
1. "Ước tính (không tốn tiền)": chọn loại node, chạy model lọc trên máy, hiện số cặp, số cặp phải hỏi Jev, số USD ước tính và USD cho 1 triệu node (mức chấp nhận: khoảng 3 USD).
2. "Chạy thật (tốn tiền)": phải tick xác nhận mới bấm được; nói rõ đoạn văn và hai tên được gửi tới `api.typesafe.ai` (máy chủ ở Mỹ). Khóa đọc từ `.env`, không hiện ra.

**Cần sửa lệnh trước:** hiện `relation extract --no-api` ghi đè `out/relation/pairs.jsonl` và `summary.json`, nên ước tính có thể làm hỏng kết quả đang xem. Thêm tùy chọn `--to` (như lệnh `group`) để ghi vào thư mục xem trước. Test của UI không được gọi Jev thật.

**B3. Chạy riêng NlpHUST trên toàn bộ data.**
Nút duy nhất hiện nay ("Chạy cả hai model trên toàn bộ data") chạy cả GLiNER, trong khi tổ chức và địa điểm chỉ cần NlpHUST. Chỗ sửa: `compare_page`.

### Nhóm C: làm cùng kế hoạch 1 và 2

**C1 (cùng kế hoạch 1).** Sửa chữ "Bản ghi mà tên không có người (node khác)" ở trang "Tìm node": câu này đã không đúng khi có nhiều loại node.

**C2 (cùng kế hoạch 2).** Trang "Quan hệ" hiện `role`, `start_date`, `end_date` trong bảng cạnh và phần chi tiết (kèm các ứng viên và điểm Jev), thêm bước trích thuộc tính vào bảng "Từng bước lọc" và vào tiền.

### Để sau, đề xuất chưa làm

- **`dedup`, `wiki`, `wiki-audit`, `group-eval`, `group-train`, `verify`, tải model:** giữ ở dòng lệnh. Đây là việc chạy một lần hoặc chạy lâu, cần file ngoài; `dedup` còn sửa data tại chỗ.
- **`--accept-failed-gate`:** không đưa vào UI. Bỏ qua cổng đo là quyết định cân nhắc, và tổ chức hiện đang dùng "không gom".
- **"Chấm cặp" cho tổ chức, địa điểm:** có ích để đo gom địa điểm trên data thật, nhưng không cần cho việc tái hiện luồng.

### Khi làm

1. Test viết trước (`src/entity/tests/test_ui.py`, `test_ui_group.py`, `src/relation/tests/test_ui_relation.py`).
2. Kết quả chạy từ UI phải trùng kết quả chạy bằng lệnh.
3. Khởi động lại UI rồi xem bằng mắt trên trình duyệt (máy có Google Chrome) trước khi coi là xong.
4. Cập nhật mục "UI" trong `src/entity/README.md`.

---

## Kế hoạch 4: Gom được loại tổ chức

### Người dùng đã quyết (07/12/2026)

- **Mục tiêu cuối: phải gom được loại tổ chức.** Để không gom như hiện tại không phải là một kết quả chấp nhận được.
- **Mức đạt để cho gom: trên 85%.**
- **Được dùng Codex để chấm**, rồi dựa vào kết quả để tối ưu và **thực nghiệm liên tục** cho tới khi đạt.
- Vẫn theo phương pháp chung của các loại khác (mô hình e5 đánh dấu tên, dữ liệu dạy riêng theo loại, ngưỡng chọn bằng đo, cổng đo, gộp theo điểm trung bình), không chữa bằng luật tay.

Mọi chi tiết còn lại bên dưới là đề xuất của Claude, người dùng chưa duyệt từng điểm.

### Đích cần đạt (đề xuất cách hiểu "trên 85%")

1. **Độ đúng:** trong các cặp máy gộp, tỉ lệ thật sự cùng một tổ chức (Codex chấm mù trên data thật) **trên 85% ở từng nhóm cặp**, giống cổng hiện tại xét từng nhóm. Không dùng một con số gộp chung vì nhóm dễ che được nhóm yếu.
2. **Phải gom thật:** số cặp đúng tìm ra được không ít hơn cách chỉ gộp theo tên trùng. Thiếu điều này thì chỉ cần đẩy ngưỡng thật cao là "đạt" mà gần như không gom gì.

Đang cách đích bao xa (mô hình hiện tại, 186 cặp đã chấm, ô ghi đúng/tổng số cặp gộp):

| Nhóm cặp | Ngưỡng 0,578 | Ngưỡng 0,75 | Ngưỡng 0,85 |
|---|---:|---:|---:|
| Trùng tên, khác dòng | 90% (27/30) | **93%** (27/29) | 96% (25/26) |
| Ít thông tin | 47% (7/15) | **100%** (7/7) | 100% (3/3) |
| Tổ chức được nhắc nhiều | 36% (5/14) | **100%** (5/5) | không còn cặp |
| Khác tên | 39% (7/18) | 60% (6/10) | 67% (4/6) |
| Cùng dòng | 36% (21/58) | 45% (18/40) | 62% (15/24) |
| Cặp đúng tìm ra (trên 89; gộp theo tên trùng tìm được 58) | 67 | 63 | 47 |

- Ở 0,75, ba nhóm đã đạt (mẫu rất nhỏ). **Việc còn lại là cặp khác tên và cặp cùng dòng**; chỉ nâng ngưỡng không đủ.
- Điều kiện "phải gom thật" giới hạn ngưỡng ở khoảng 0,80 trở xuống với mô hình hiện tại.
- Con số "88% cặp khác dòng" ở mục nguyên nhân tính trên mẫu, chưa cân theo tỉ lệ thật. Cân theo tỉ lệ cặp trùng tên và khác tên trên toàn data (64% / 36%) thì chỉ khoảng 80%.

### Hiện trạng

- 42.771 node tổ chức, đang không gom (`--no-merge`). Người dùng bỏ gom ngày 07/12 vì cặp gộp trên data thật chỉ đúng 57,5%.
- 18.719 node được đem so. 24.052 node còn lại chỉ có tên dòng (98% là trường học) nên không đem so; gom tốt cũng không đụng tới chúng.
- Trong số được đem so, 11.465 node có tên trùng y hệt ít nhất một node khác, nên còn nhiều chỗ để gom.

### Nguyên nhân (đo ngày 07/12)

**1. Ngưỡng gộp quá thấp (rõ nhất).** Tổ chức 0,578; người 0,798; địa điểm 0,877. Thử nâng ngưỡng với mô hình hiện tại, chấm trên cặp data thật Codex đã gán nhãn:

| Ngưỡng | Cặp khác dòng: gộp đúng | Còn giữ được cặp đúng | Cặp cùng dòng: gộp đúng |
|---|---:|---:|---:|
| 0,578 (đã dùng) | 60% | 100% | 36% |
| 0,75 | 88% | 98% | 45% |
| 0,85 | 91% | 70% | 62% |

Nâng ngưỡng cũng làm vỡ nhóm: "Quốc hội Việt Nam" (283 node) từ 5 nhóm thành 10 ở 0,75 và 51 ở 0,85. Các số này chọn và chấm trên cùng một mẫu nhỏ, nhãn máy, nên lạc quan.

**2. Cách đo không thấy lỗi.** Ngưỡng và cổng đo dựa trên Wikipedia: ở đó nhóm "tên khác nhau" đúng 91,9%, trong khi trên data thật cặp gộp chỉ đúng 57,5%.

**3. Dữ liệu dạy yếu.**

| | Tổ chức | Địa điểm | Người |
|---|---:|---:|---:|
| Số bước dạy | 137 | 658 | 4.868 |
| Cặp "hai thực thể khác nhau cùng đoạn" | 683 | 9.945 | 382.337 |
| Cặp "trùng tên, khác thực thể" | 1.045 | 31.078 | 114.106 |
| Node vai diễn trong tập train | 30% | 10% | 2% |

- Node vai diễn ở tổ chức và địa điểm là rác (tên nhân vật phim). Code đã sửa, dữ liệu chưa dựng lại.
- Mới dùng 20% trang tổ chức trên Wikipedia (2.298 trên 11.410 trang).
- Trường học chiếm 1,6% dữ liệu dạy, nhưng 19% số node được đem so. Cả Wikipedia chỉ có 839 trang dùng hộp "thông tin trường học".
- Cách chọn "tên gần giống" khi dạy (`train.batches`) lấy tên trùng **chữ cuối**, hợp với tên người. Tổ chức hay nhầm do trùng **chữ đầu** ("Trường THPT…").

**4. Cặp cùng dòng** vẫn tệ dù nâng ngưỡng. Đã thử bớt ngữ cảnh đầu vào (bỏ danh sách tổ chức cùng dòng, bỏ câu): phân biệt còn kém hơn, nên không sửa đầu vào; mô hình phải học thêm.

Ảnh hưởng của từng điểm ở mục 3 chưa đo riêng được.

### Các hướng đã xét

| Hướng | Nhận xét |
|---|---|
| Chỉ nâng ngưỡng | rẻ, nhưng ở 0,75 cặp khác dòng mới 88%, cùng dòng 45% |
| **Dạy lại cùng phương pháp, đo trên data thật** (đề xuất) | giữ đúng yêu cầu; chưa chắc đạt ngay, phải lặp |
| Chỉ gộp tên trùng y hệt | là luật tay, lệch phương pháp chung; giữ làm phương án đáy (xem dưới) |
| LLM quyết từng cặp lúc gom | lệch phương pháp chung, tốn tiền theo số cặp |

### Các bước

Xong bước nào đo bước đó rồi mới đi tiếp.

**Bước 1. Lập bộ đo trên data thật.**
- Rút cặp theo nhóm: trùng tên khác dòng; tên khác nhau; cùng dòng; ít thông tin; tổ chức được nhắc nhiều; trùng tên mà đang để tách (để đo sót). Khoảng 100 cặp mỗi nhóm cho mỗi phần. Với 100 cặp, đo được 86 thì giá trị thật có thể chỉ khoảng 78%; muốn chắc trên 85% cần đo được từ khoảng 92.
- Hai phần tách nhau: **chọn ngưỡng** và **chấm cổng**; không node nào nằm ở cả hai.
- Codex chấm mù, kèm cặp đối chứng. Script rút mẫu lần trước không nằm trong repo, phải viết lại.
- 186 cặp đã chấm (`out/multi/review/group_organization*.json`) đã dùng để dò ngưỡng, chỉ được vào phần chọn ngưỡng.
- Lưu ở chỗ bền (`out/` không vào git), tên file ghi rõ là nhãn máy.
- Cần sửa code: `group-eval` nhận cặp có nhãn trên data thật để chọn ngưỡng và chấm cổng. Không sửa tay `eval.json`.

**Bước 2. Chọn lại ngưỡng cho mô hình hiện có.** Không dạy lại. Dự đoán chưa đạt vì cặp khác tên và cùng dòng; đây là mốc để so.

**Bước 3. Dạy lại, đổi từng thứ một:**
- 3a. Dựng lại dữ liệu không còn node vai diễn.
- 3b. Thêm `--share 1.0` (dùng toàn bộ trang tổ chức).
- 3c. Cho tổ chức chọn "tên gần giống" theo chữ đầu. Đây là cách lấy mẫu khi dạy, không phải luật áp lên kết quả.

```bash
.venv/bin/python -m src.entity wiki --kind Organization --dump data/external/viwiki-20261201/viwiki-20261201-pages-articles.xml.bz2 --share 1.0 --out data/wiki-organization-full
.venv/bin/python -m src.entity group-train --kind Organization --data data/wiki-organization-full --out out/multi/entity/grouping-organization-full/model --dump viwiki-20261201 --dump-sha1 d0b4849bfc788fb144d90d95a09858eb7940dc7e
.venv/bin/python -m src.entity group-eval --kind Organization --data data/wiki-organization-full --modes mean span marked --trained out/multi/entity/grouping-organization-full/model --report out/multi/entity/grouping-organization-full/eval.json --out out/multi
```

Ghi ra thư mục mới, không ghi đè `data/wiki-organization` và `out/multi/entity/grouping-organization` đang có.

**Bước 4. Nếu vẫn thiếu:** dạy thêm vài nghìn cặp lấy từ chính data của ta, do LLM gán nhãn, tách hẳn khỏi bộ đo. Cần sửa `train.py` để nhận cặp có nhãn. Người dùng đã cho dùng Codex để chấm; dùng Codex hay LLM để **gán nhãn dạy** thì chưa nói rõ, nên hỏi một lần trước bước này.

**Bước 5. Chấm cổng cuối.** Rút mẫu **mới** từ chính các cặp mà mô hình được chọn gộp (mô hình mới có thể gộp những cặp bộ đo cũ không có). Đạt mức đã chốt thì mới gom. Nếu chỉ nhóm cùng dòng không đạt: đề xuất dùng ngưỡng riêng cho cặp cùng dòng, chọn trên phần chọn ngưỡng. Cách "không gộp cặp cùng dòng" là luật tay, phải hỏi trước.

**Bước 6. Áp dụng.**
1. `group --type Organization` vào thư mục xem trước (`--to`), xem các nhóm lớn nhất, rồi mới ghi.
2. Sao lưu `out/multi`, rồi chạy lại quan hệ. Nhớ `--no-api` ghi đè `pairs.jsonl` và `summary.json`.
3. Chấm một mẫu cạnh mới, chạy `contract.check`.
4. Sửa tài liệu: [docs/report/multi-type.md](docs/report/multi-type.md), [TASK_SPLIT.md](TASK_SPLIT.md) mục 2.4, [docs/handoff/graph-query.md](docs/handoff/graph-query.md), README của `src/entity`.

### Vòng thực nghiệm lặp

Bước 3 và 4 không làm một lượt rồi thôi, mà lặp cho tới khi đạt đích. Trong vòng lặp không cần hỏi lại từng lần.

1. Đổi **một** thứ (ngưỡng, dữ liệu, cách lấy cặp khó, cách dạy).
2. Dạy nếu cần, gom thử vào thư mục tạm; không đụng kết quả đang dùng.
3. Đo trên phần **chọn ngưỡng**. Cặp mô hình mới gộp mà chưa có nhãn thì rút mẫu, Codex chấm mù, thêm vào phần này. Cặp đã chấm không chấm lại.
4. Phân loại cặp sai (trường cùng khuôn tên, cơ quan cấp trên và cấp dưới, tên chung chung, mảnh tên không phải tổ chức…) rồi chọn thay đổi tiếp theo theo loại sai nhiều nhất.
5. Ghi nhật ký vào `docs/report/organization-grouping.md`: đã đổi gì, số đo từng nhóm, số cặp đã gửi chấm, kết luận.
6. Cấu hình nào đạt trên phần chọn ngưỡng mới được chấm cổng (bước 5). Không đạt cổng thì mẫu đó chuyển sang phần chọn ngưỡng, lần sau rút mẫu mới. Làm vậy để không tối ưu theo đúng bộ đang dùng để chấm.

Những thứ có thể thử khi đã hết bước 3 và 4: ngưỡng riêng theo nhóm cặp (nhất là cùng dòng), số bước dạy và siêu tham số, thêm biến thể cách viết tên tổ chức khi dạy, mô hình nền khác trong cùng cách gom.

### Phương án đáy, để vẫn gom được nếu mô hình không đạt

Nếu đã thử hết mà cặp khác tên vẫn không vượt 85%: **chỉ gộp các cặp trùng tên** (bỏ khác biệt hoa thường, khoảng trắng). Trên 186 cặp đã chấm:

| Cách | Độ đúng | Cặp đúng tìm ra | Đạt đích? |
|---|---:|---:|---|
| Gộp mọi cặp trùng tên, không cần mô hình | 88% (58/66) | 58 | đạt cả hai điều kiện, sát mức |
| Trùng tên **và** mô hình gộp ở 0,75 | 95% (36/38) | 36 | đúng hơn, nhưng gom ít, thiếu điều kiện 2 |

- Đây là luật tay và lệch phương pháp chung, nên **hỏi người dùng trước khi dùng**.
- Đánh đổi: không nối được cách viết khác nhau ("VCCorp" và "Công ty Cổ phần VCCorp"); tên chung chung hoặc trường trùng tên ở nơi khác sẽ bị gộp nhầm. Mẫu nhỏ, phải đo lại trên mẫu mới trước khi dùng.

### Chi phí và rủi ro

- Dựng dữ liệu, dạy, gom: chạy trên máy.
- Codex: khoảng 1.000 cặp ở bước 1, vài trăm ở mỗi lần chấm cổng, cộng thêm theo số vòng lặp; bước 4 thêm vài nghìn cặp gán nhãn.
- Dữ liệu gửi ra ngoài (bước 1, 4, 5): tên, tên dòng, tổ chức cùng dòng, mô tả ngắn, câu chứa tên.
- Jev: chạy lại quan hệ tốn thêm một ít vì có cặp mới; chưa ước tính được, đo bằng `--no-api` trước. Cộng dồn với kế hoạch 2 (đã khoảng 3,0–3,1 USD cho 1 triệu node có loại) có thể vượt mức khoảng 3 USD. Tính cho một lần chạy sạch thì gom tổ chức làm rẻ đi, vì ít cặp hơn (lúc còn gom 111.689 cặp, không gom 143.010).

### Còn phải hỏi người dùng

Không điểm nào chặn việc bắt đầu bước 1 đến 3.

1. Cách hiểu "trên 85%" ở mục "Đích cần đạt" (từng nhóm cặp, kèm điều kiện phải gom thật) có đúng ý không.
2. Trước bước 4: cho dùng Codex hoặc LLM để gán nhãn dạy không.
3. Trước khi dùng luật tay (phương án đáy, hoặc không gộp cặp cùng dòng).
