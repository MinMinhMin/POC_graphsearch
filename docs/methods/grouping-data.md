# Cách dựng dữ liệu dạy và đo bước gom cho từng loại node

Tài liệu này ghi **dữ liệu dạy và đo của bước gom** được dựng thế nào cho từng loại node (Người, Tổ chức, Địa điểm), kèm ví dụ lấy từ file thật trong `data/`. Số đo của mô hình nằm ở [multi-type.md](../reports/multi-type.md); đây là phần "dữ liệu từ đâu ra, đáp án là gì, chia tập ra sao, dữ liệu không dạy được gì".

Dữ liệu này **chỉ dùng để dạy và đo**. Khi gom data của ta (`out/`), mô hình không dùng hộp thông tin, không dùng danh sách trang, không dùng từ khóa vai diễn.

## 0. Tóm tắt

| | Người | Tổ chức | Địa điểm |
|---|---|---|---|
| Thư mục dữ liệu | `data/wiki` | `data/wiki-organization` | `data/wiki-location` |
| Một trang thuộc loại này khi | có thể loại năm sinh, năm mất, "người còn sống", hoặc mẫu "Thời gian sống" | hộp thông tin đầu bài nằm trong danh sách 27 hộp tổ chức | hộp thông tin đầu bài nằm trong danh sách 28 hộp địa điểm |
| Phần trang được lấy | tất cả | 20% theo băm tên | 20% theo băm tên |
| Node là | chữ hiển thị của liên kết tới trang người, cùng tên in đậm ở đoạn đầu bài, cùng tên vai diễn không liên kết | chữ hiển thị của liên kết tới trang tổ chức, cùng tên in đậm ở đoạn đầu bài | như tổ chức, với trang địa điểm |
| Node vai diễn (`vai:…`) | có | thiết kế là **không**, nhưng bản đã dựng có lẫn vào (lỗi ở mục 6, mã đã sửa, chưa dựng lại) | như tổ chức |
| Chia train/val/test (80/10/10) | theo băm tên **thực thể** | theo băm tên **thực thể và bài nguồn phải cùng tập**, rồi bỏ câu trùng | như tổ chức |
| Tối đa node mỗi trang | 50 | 30 | 30 |
| Có kiểm lẫn tập không | không (`wiki-audit` đo được: 30,2% câu, 45,3% đoạn, 82,0% bài của test trùng train) | có, **dừng và không ghi file** nếu còn trùng | có |
| Số liệu | 521.418 node, 85.199 thực thể | 26.045 node, 8.219 thực thể | 86.108 node, 40.532 thực thể |

Bản dump: `viwiki-20261201` (`data/external/viwiki-20261201/viwiki-20261201-pages-articles.xml.bz2`, sha1 `d0b4849bfc788fb144d90d95a09858eb7940dc7e`), 1.306.556 bài chính (namespace 0, không tính trang đổi hướng).

Khóa trong `summary.json` giữ tên cũ của bản người: `person_pages`, `persons`, `persons_with_two_rows`. Với tổ chức và địa điểm, đọc là "trang của loại" và "thực thể".

## 1. Các bước chung

Mã ở `src/entity/grouping/wiki.py` (và `kinddata.py` cho loại khác người), chạy bằng `python -m src.entity wiki --kind <loại> --dump <file>`.

1. **Chọn trang của loại.** Mỗi loại một cách chọn, xem mục 2 đến 4. Các trang **đổi hướng** về trang đó (dù qua nhiều bước) cũng được ghi, để một tên khác của cùng thực thể cũng trỏ về một trang.
2. **Cắt bài thành đoạn.** Mỗi đoạn văn là một "dòng" của `out/`, mã `"<tên bài>#<số đoạn>"` (số đoạn tính từ 0; đoạn 0 là đoạn đầu bài).
3. **Mỗi lần nhắc thành một node.** Trong một đoạn, mỗi liên kết trỏ tới trang của loại (sau khi theo đổi hướng) là một node. Tên của node là chữ hiển thị của liên kết. Đáp án (`person` trong file, dù là loại nào) là **tên trang đích**. Nhãn đúng thế này nghĩa là "cùng trang Wikipedia".
   - Chữ hiển thị chỉ nhận khi bắt đầu bằng chữ **viết hoa**, không quá 8 từ, không có chữ số. Liên kết dạng "thị xã", "huyện Tân Phú" (chữ thường đầu) bị bỏ.
   - Một tên trỏ tới hai trang khác nhau trong cùng một đoạn thì cả tên đó bị bỏ (đáp án không rõ).
   - Ở **đoạn đầu** của bài thuộc loại đó, tên in đậm và tên bài (bỏ phần trong ngoặc) cũng là node của chính trang đó, kể cả khi không có liên kết.
4. **Gắn câu.** Node mang các câu trong đoạn có tên đó, kèm vị trí tên trong câu (để đánh dấu `[M] … [/M]` lúc dạy), tiêu đề bài, và các tên khác cùng dòng (`others`).
5. **Giữ tối đa N node mỗi trang** (người 50; loại khác 30). Khi vượt, giữ node có mã băm nhỏ nhất, nên kết quả không đổi giữa các lần chạy.
6. **Chia train/val/test** (băm tên, 80/10/10); mục 3 nêu khác biệt giữa người và hai loại kia.

Mỗi dòng trong `nodes.<tập>.jsonl` có: `node_id`, `record_id`, `name`, `title`, `others`, `sentences` (câu và vị trí tên), `person` (đáp án, tên trang), `role` (có phải node vai diễn). `node_id` ở dữ liệu dạy luôn có đuôi `~p<số>`; chỉ ở `out/` mới có `~o`, `~l` theo loại.

## 2. Người (`data/wiki`)

**Chọn trang.** Trang có thể loại `Sinh năm …`, `Mất năm …`, `Sinh/Mất thập niên …` hay `thế kỷ …`, `Người còn sống`, `Nhân vật còn sống`, hoặc mẫu `{{Thời gian sống|…}}` (`wikitext.is_person`). Kết quả: 78.611 trang và 34.092 trang đổi hướng.

**Node vai diễn.** Chỉ dữ liệu người có. Tên viết hoa đứng ngay sau từ chỉ vai ("đóng vai", "thủ vai", "vai", "hóa thân thành"…), không có liên kết và không phải tên một người đã biết, thành node với đáp án `vai:<tên viết thường>`, `role = true`. Mục đích là dạy mô hình rằng tên nhân vật không phải người thật dù trùng tên. 10.906 node vai, trong đó 10.545 không liên kết.

**Chia tập.** Chỉ theo tên **thực thể**, nên một người ở train và một người ở test có thể cùng một bài, cùng một đoạn, thậm chí cùng một câu (mục 2.1 của [multi-type.md](../reports/multi-type.md)). Phần test sạch đo riêng ở `docs/reports/grouping-person.md`. Mô hình người **chưa** dạy lại trên bản chia sạch.

**Số liệu.** 521.418 node; train 417.133, val 52.474, test 51.811.

**Ví dụ** (nút → trang đích):

- Một dòng, ba node đều là người (bài `Concerto cho vĩ cầm`, đoạn 1): "Dmitri Shostakovich → Dmitry Dmitrievich Shostakovich", "Igor Stravinsky → Igor Fyodorovich Stravinsky", "Alban Berg → Alban Berg". Tên viết khác nhau, trang là một.
- Cùng người, khác tên: "Suppasit Jongcheveevat" và "Mew" (bài `Suppasit Jongcheveevat`, đoạn 0); "Joo Sae-hyuk", "Joo Se-hyuk" (bài `Bóng bàn`) và "Joo-Sae Hyuk" (bài `Trương Kế Khoa`) đều là một người.
- Cùng tên, khác người: "Nguyễn Ngọc Vân" và "Nguyễn Ngọc Vân (Phú Thọ)" là hai trang.
- Node vai: bài `$h*! My Dad Says`, câu "…Will Sasso (vai Vince)…" cho node "Vince" với đáp án `vai:vince`.

## 3. Chia tập sạch (tổ chức và địa điểm)

Lý do: ở người, cách chia chỉ theo thực thể làm test dùng chung câu, đoạn, bài với train. Hai loại mới tránh điều đó như sau, trong `wiki.build(..., clean=True)`:

1. Thực thể (tên trang) và **bài nguồn** (tên bài) phải rơi vào **cùng một tập**; cả hai băm theo cùng một cách, bỏ phần trong ngoặc ở cuối tên. Node nào hai bên khác tập thì bị bỏ ngay khi đọc.
2. Sau khi giữ tối đa N node mỗi trang, node ở **val và test** có một câu **giống chữ** một câu ở train (bài chép lại câu của bài khác) bị bỏ.
3. Đo lại số node val và test chung **thực thể, bài, đoạn, câu** với train. **Còn số nào khác 0 thì dừng, báo `LeakError`, không ghi file.**

Cái giá: nhiều lần nhắc bị bỏ. Tổ chức bỏ 24.883 lần nhắc ở bước 1 (giữ 26.045 node), địa điểm bỏ 118.367 (giữ 86.108). Val và test vì thế nhỏ hơn bản người: test tổ chức chỉ 861 node.

## 4. Tổ chức (`data/wiki-organization`)

**Chọn trang.** Hộp thông tin **đầu tiên** trong 12.000 ký tự đầu bài (tên chuẩn hóa chữ thường) phải nằm trong danh sách của loại (`src/entity/grouping/kind_templates.json`), và `băm tên < share`. Danh sách là 27 hộp, ví dụ: `infobox company`, `infobox football club`, `hộp thông tin câu lạc bộ bóng đá`, `thông tin trường học`, `infobox university`, `infobox political party`, `infobox military unit`, `infobox museum`, `infobox newspaper`, `thông tin bệnh viện`. Đây chỉ là cách **chọn trang dạy**; danh sách không dùng khi gom `out/`.

**Số liệu (`--share 0.2`).** 2.298 trang (+2.110 trang đổi hướng), 26.045 node, 8.219 thực thể; train 24.302, val 882, test 861. `wiki-audit` ra 0 ở mọi mục. Cặp có đáp án: cùng thực thể cùng tên 114.407; cùng thực thể khác tên 63.797; cùng tên khác thực thể **chỉ 1.045**; tên gần khác thực thể 311.038; cùng đoạn khác thực thể 683.

**Ví dụ:**

- Một dòng (bài `Gavin Gunning`, đoạn 1, "Ông chuyển đến Forest Green Rovers … sang … Billericay Town …"): "Forest Green Rovers → Forest Green Rovers F.C.", "Billericay Town → Billericay Town F.C.", "Gloucester City → Gloucester City A.F.C.".
- Cùng tổ chức, khác tên: "STIM", "Stim" và "Svenska Tonsättares Internationella Musikbyrå" (bài `STIM`, đoạn 0) là một trang.
- Tên đổi theo năm, nhãn Wikipedia vẫn gộp: bài `Võ Đình Tân` có "Khánh Hòa → Câu lạc bộ bóng đá Khánh Hòa (1976)" nhưng "Khatoco Khánh Hoà" và "Sanna Khánh Hoà" → "Câu lạc bộ bóng đá Khatoco Khánh Hòa (2012)".
- Cùng tên, khác tổ chức: "Ancona" trỏ tới `A.C. Ancona` ở một nơi và `U.S. Ancona 1905` ở nơi khác.
- Tên gần (chung chữ cuối "Budapest", khác tổ chức): "MTK Budapest" (trang `MTK Budapest FC`), "Ferencváros Budapest" (trang `Ferencvárosi TC`), "Đại học Corvinus Budapest" (trang cùng tên).

**Hạn chế riêng.**

- Ít cặp cùng tên khác thực thể (1.045). Mô hình học ít về cảnh "hai trường cùng tên ở hai tỉnh".
- Quy tắc tên của ta: tên node tổ chức và địa điểm trùng tiêu đề bài thì giữ cả phần trong ngoặc ("Trường A (Hà Nội)"). Node chỉ có tiêu đề đó (`name_only`) không đem gom. Wikipedia không cho dữ liệu dạy phần này (xem mục 3.3 của [multi-type.md](../reports/multi-type.md)).

## 5. Địa điểm (`data/wiki-location`)

**Chọn trang.** Như tổ chức, với danh sách 28 hộp, ví dụ: `thông tin khu dân cư`, `infobox settlement`, `thông tin đơn vị hành chính việt nam`, `infobox french commune`, `infobox german location`, `infobox country`, `hộp thông tin quốc gia`, `thông tin sông`, `infobox mountain`, `infobox islands`.

**Số liệu (`--share 0.2`).** 34.695 trang (+7.767 đổi hướng), 86.108 node, 40.532 thực thể; train 75.108, val 5.367, test 5.633. Cặp: cùng thực thể cùng tên 330.410; cùng thực thể khác tên 75.174; cùng tên khác thực thể 31.078; tên gần khác thực thể 625.110; cùng đoạn khác thực thể 9.945.

**Ví dụ:**

- Một dòng (bài `Montegioco`, đoạn 1, "Montegioco giáp các đô thị: Avolasca, Cerreto Grue, …"): "Cerreto Grue", "Monleale", "Montemarzino" … mỗi tên một trang riêng.
- Cùng nơi, khác tên: "Uusikaupunki" và "Nystad" (trang `Uusikaupunki`); "Diễn đàn hợp tác Đông Á-Mỹ Latinh" và "FEALAC".
- Cùng tên, khác nơi: "Popovice" trỏ tới `Popovice, Brno-venkov` ở một bài và `Popovice, Uherské Hradiště` ở bài khác; "Cottonwood" trỏ tới `Cottonwood, Alabama` hoặc `Cottonwood, Texas`.
- Nhãn bị gộp do đổi tên hoặc sáp nhập: bài `Khu kinh tế cửa khẩu Cha Lo` liệt kê "Hóa Thanh", "Hóa Tiến", "Hóa Phúc" (ba xã cũ khác nhau), nhưng Wikipedia đổi hướng cả ba về một trang xã `Tân Thành, Quảng Trị`, nên dữ liệu ghi là cùng một thực thể. Mô hình dạy trên nhãn này có thể học gộp những đơn vị mà người đọc thấy là khác nhau.

**Hạn chế riêng.** Cùng loại nhãn bị gộp như trên làm cặp "cùng thực thể khác tên" có lẫn đơn vị hành chính cũ và mới. Đây là một lý do mô hình địa điểm gộp thiếu so với khớp tên (báo cáo mục 4).

## 6. Lỗi tìm thấy trong dữ liệu: tên vai diễn lẫn vào tổ chức và địa điểm

Khi viết tài liệu này mình đếm thấy `role = true` trong dữ liệu tổ chức và địa điểm. Mã nhận "đóng vai X" là của dữ liệu người, nhưng được áp cho mọi loại, nên bài phim, bài nhạc nào có chữ "vai" cũng cho ra node như "Vince" (`vai:vince`), "James Bond", "Driss".

| | train | val | test |
|---|---|---|---|
| Tổ chức: node vai / tổng | 7.346 / 24.302 (30,2%) | 101 / 882 (11,5%) | 125 / 861 (14,5%) |
| Địa điểm: node vai / tổng | 7.301 / 75.108 (9,7%) | 103 / 5.367 (1,9%) | 125 / 5.633 (2,2%) |

Ý định thiết kế là tổ chức và địa điểm không có node vai; mã thì có, nên dữ liệu đã dựng khác với thiết kế.

Ảnh hưởng: các node này không phải tổ chức hay địa điểm. Chúng vào dữ liệu dạy làm node "một mình" (mỗi cái một thực thể), làm loãng lô dạy, và 125 node trong mỗi test không đúng loại. Cổng đo cũng tính chúng: cặp một node vai với một tổ chức, hoặc hai node vai của hai người khác nhau mà bị gộp, đều là cặp sai trong độ đúng. Ở test tổ chức, nhóm "tên khác nhau" có 69 cặp gộp sai, trong đó 59 cặp giữa hai tổ chức thật (từ script chẩn đoán) nên khoảng 10 cặp có node vai. Bỏ các cặp đó cho độ đúng khoảng 93,0%, vẫn dưới 95% (ước tính, không phải số đo).

**Đã sửa:** `wiki.rows` và `wiki.build` nhận `roles` (mặc định bật, đúng như cũ cho người); lệnh `wiki` tắt nó cho tổ chức và địa điểm. Kiểm thử: `src/entity/tests/test_group_kinddata.py` lớp `ActedRoles` (5 test, đã thấy đỏ trước khi sửa). Dữ liệu người không đổi.

**Chưa làm:** dựng lại dữ liệu rồi dạy lại **tổ chức và địa điểm** trên dữ liệu không có node vai. Hai mô hình đang dùng (`out/multi/entity/grouping-organization/model`, `out/multi/entity/grouping-location/model`) học từ bản có lẫn, nên mọi số đo của hai loại trong báo cáo là của bản có lẫn.

## 7. Thêm một loại node mới

Đọc từ mã, chưa thử thêm loại thứ tư:

1. `src/entity/kinds.py`: thêm một `NodeKind` (tên, chữ trong `node_id`, nhãn NER, tên trong file, tên hiện trên UI).
2. `contract/ids.py`: thêm chữ đó vào `ENTITY_SHORTS`.
3. `src/entity/grouping/kind_templates.json`: danh sách hộp thông tin của loại, đã lọc tay (bỏ hộp của giải thưởng, phim… để trang không lẫn loại khác).
4. `ontology/node_types.yaml`: khai báo loại.
5. Bộ tách NlpHUST chỉ trả `PERSON`, `ORGANIZATION`, `LOCATION`, `MISC`. Loại như Sự kiện hay Dự án cần bộ tách khác (GLiNER chạy không cần dữ liệu, nhưng nhiễu) và chưa làm.
6. Chạy `wiki --kind`, `wiki-audit`, `group-train --kind`, `group-eval --kind`, `group --type` như ở README của `src/entity`.

## 8. Chạy lại

```bash
DUMP=data/external/viwiki-20261201/viwiki-20261201-pages-articles.xml.bz2
SHA=d0b4849bfc788fb144d90d95a09858eb7940dc7e
.venv/bin/python -m src.entity wiki --kind Organization --dump $DUMP --out data/wiki-organization            # --share 0.2 (mặc định)
.venv/bin/python -m src.entity wiki-audit --data data/wiki-organization                                      # phải ra toàn 0
.venv/bin/python -m src.entity group-train --kind Organization --data data/wiki-organization --out out/multi/entity/grouping-organization/model --dump viwiki-20261201 --dump-sha1 $SHA
.venv/bin/python -m src.entity group-eval --kind Organization --data data/wiki-organization --modes mean span marked --trained out/multi/entity/grouping-organization/model --out out/multi
```

Dữ liệu đã dựng được ghi trước khi sửa lỗi ở mục 6, nên có node vai; dựng lại bằng lệnh trên sau khi sửa sẽ không có.
