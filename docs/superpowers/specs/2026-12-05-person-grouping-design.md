# Thiết kế: gom node người bằng bộ mã hóa đánh dấu tên, tinh chỉnh contrastive

Ngày: 05/12/2026. Trạng thái: **đã duyệt** (05/12/2026). Chỗ ghi **[đề xuất]** là người viết tự chọn, được duyệt cùng tài liệu. Nối tiếp [thiết kế tách node người](2026-12-04-person-entity-design.md).

## 1. Mục đích

Gom các node `Person` chỉ **cùng một người** thành một "người", trước hết để **tìm quan hệ giữa người với người**: quan hệ rút từ nhiều dòng phải cùng trỏ về một người. Giảm node trùng là lợi ích đi kèm.

Ba lo ngại thiết kế phải đáp ứng:

| Lo ngại | Cách đáp ứng |
|---|---|
| Xung đột quan hệ (cùng quan hệ, thông tin khác nhau) | Cạnh gốc giữ nguyên; lúc dựng graph dùng `merge.merge_attributes`, giá trị thua vào `attributes.conflicts` |
| Lan truyền lỗi khi gộp sai | Node gốc không bị sửa; việc gộp là một bảng thành viên riêng, bỏ đi hoặc làm lại được |
| Gộp bắc cầu (A giống B, B giống C, A khác C) | Gom cụm theo điểm **trung bình của mọi cặp** giữa hai nhóm |

## 2. Chủ repo đã quyết (05/12/2026)

| Việc | Quyết định |
|---|---|
| Hướng kỹ thuật | Mô hình có sẵn, đánh dấu tên đang xét, tinh chỉnh contrastive trên Wikipedia tiếng Việt, rồi gom cụm |
| Tên khác nhau của cùng một người (tên thật, nghệ danh, tên hiệu) | **Gộp** |
| Vai diễn với người thật hoặc nhân vật lịch sử | **Không gộp** |
| Cổng chất lượng (mục 13.3) | Đồng ý: độ đúng cặp ít nhất 95%; mô hình tinh chỉnh chỉ dùng khi hơn ít nhất 10 điểm độ phủ |
| Luật | Luồng gom mới hạn chế luật và việc chỉnh luật như các lần trước |
| Định dạng dữ liệu | Được đổi. Chủ repo giữ `feat/entity` và `feat/relation`; `feat/graph-query` thích ứng theo định dạng mới |
| Bản ghi chép trong data | Bỏ ngay trong data gốc rồi tách node lại, trước khi làm bước gom (đã làm, `python3 -m src.entity dedup`) |

## 3. Làm, không làm, phải tránh

**Làm:**
- Một người ngoài đời là một người trong kết quả, kể cả khi mang nhiều tên.
- Tách vai diễn khỏi người mà vai đó mang tên.
- Gom được cùng một người xuất hiện trong nhiều câu chuyện khác nhau.
- Mỗi lần gộp có điểm; phân biệt "đã gộp" với "gợi ý có thể trùng".

**Không làm:**
- Trích quan hệ.
- Gắn node vào Wikipedia hay cơ sở tri thức ngoài. Wikipedia chỉ dùng để dạy và đo.
- Sửa lỗi của bước tách node (node không phải người vẫn đi qua).
- Gom node `Other`.

**Phải tránh:**
- Một cụm khổng lồ gộp nhầm nhiều người.
- Vá luật theo từng ví dụ sai.
- Ghi thông tin về người (năm sinh, nghề…) vào kết quả gộp. Được đọc để so, không được ghi.
- Dùng LLM trong luồng chạy.

## 4. Hiện trạng và bằng chứng

Input là `out/nodes.jsonl` và `out/id_map.jsonl`, tách lại ngày 05/12/2026 từ data đã bỏ bản chép (101.153 bản ghi):

| Số liệu | Giá trị |
|---|---|
| Node `Person` | 49.866 (37.824 `subject`, 12.042 `mentioned`); mọi `node_id` có dạng `<record_id>~p<số>` |
| Có ít nhất một câu mô tả chứa tên | 17.859 (35,8%) |
| Không có câu mô tả | 32.007, trong đó 30.466 node thuộc bản ghi có mô tả gốc để trống |
| Chỉ có cái tên (định nghĩa ở mục 8.5) | 8.054 |
| Có input giống hệt một node ở dòng khác (mục 8.1), không tính node chỉ có cái tên | 28 node trong 14 nhóm |
| Đứng ngay sau từ chỉ vai diễn ("vai", "đóng vai"…) | ít nhất 61 |
| Node `Person` bị cờ `test_record` | 0 (5 bản ghi bị cờ đều là `Other`) |

Bản chép đã bỏ: 10.182 bản ghi giống một bản ghi khác ở mọi thứ trừ `id`, `g500k_hold`, `refresh`. Chúng chiếm 13.522 node người, và node của các bản ghi còn lại không đổi.

Các bản chạy thử ngày 04–05/12/2026 (code tạm, ngoài repo, không giữ) chạy trên **data cũ, còn bản chép** (63.388 node):

| Bản thử | Số node giảm được |
|---|---|
| Chỉ embedding có sẵn (`multilingual-e5-large-instruct`; bản này đọc cả mô tả gốc) | 30.040, gộp quá tay |
| Bộ chấm cặp LightGBM, một khối một tên, ngưỡng chặt | 16.488 |
| Thêm luật: gộp tên trong cùng dòng, khối chồng nhau, luật cấm | 16.865 (19.446 nếu tính cả "có thể") |

**Phần lớn số giảm trên là ghép bản chép với bản gốc.** Với bản thử cuối, nếu không tính node của các bản chép có trường trỏ (còn 50.198 node) thì số giảm chỉ còn 4.326 ở mức chặt, 6.403 nếu tính cả "có thể". Đây mới là mốc đúng để so.

Vấn đề còn lại, và là lý do đổi hướng:
- **Người nổi tiếng bị chia nhỏ.** Ở bản thử cuối, "Trần Nhân Tông" thành 21 người, 20 nhóm chỉ gồm một dòng hoặc các dòng chép cùng câu (data mới có 27 node tên này). "Trấn Thành" thành 56 người (data mới có 61 node).
- **Máy so hai đoạn văn, không so hai người.** Câu chứa tên của một người được nhắc thường kể chuyện chủ dòng: "theo Trần Nhân Tông lên Trúc Lâm" (dòng Huyền Quang) và "môn đệ của … Trần Nhân Tông" (dòng Pháp Loa) được chấm gần 0.
- **Dữ liệu dạy yếu.** Cặp "cùng người" suy từ cùng năm sinh hoặc câu chép, nên gần như không có cặp "cùng người, hai câu chuyện".
- **Luật phải vá liên tục.** Mỗi luật nối tên, luật cấm sửa được vài ca và sinh ca sai mới.

Chủ repo đã chấm tay 41 trong 42 mục của bản thử cuối (và lưu ý có thể chấm nhầm). Hai kiểu gộp bị chấm kém là "câu nói rõ tên khác" (đúng 2/6) và gắn người chỉ theo họ tên (đúng 1/6); các kiểu còn lại đúng gần hết. Quyết định "tên khác thì gộp" đưa ra sau lần chấm này, nên mẫu đó **không dùng làm nhãn đo**. Nhận xét của chủ repo: **nội dung** mô tả quan trọng cho việc khớp, không chỉ việc có hay không có mô tả.

## 5. Ràng buộc

- Khi gom chỉ đọc `out/nodes.jsonl`, `out/id_map.jsonl`.
- Không LLM trong luồng gom. Đáp án LLM không được coi là nhãn người.
- Máy: RTX 4050 Laptop 6 GB, Python 3.12.3, `torch 2.15.0`, `transformers 5.22.2` (đã ghim). Đĩa còn khoảng 63 GB.
- Cùng input, cùng mô hình thì output giống hệt từng byte.
- Mô hình tải về: chỉ `safetensors`, không chạy mã từ xa, ghim revision. Dữ liệu tải về để trong thư mục riêng, chỉ đọc như dữ liệu.
- Mô tả của bản ghi cờ `name_description_mismatch` đã bị bỏ từ bước tách node. Bản ghi `test_record` không gộp với bản ghi thật (TASK_SPLIT.md 2.12).
- Giấy phép: chữ trong Wikipedia theo CC BY-SA 4.0 và GFDL; `multilingual-e5-base` là MIT.

## 6. Các hướng đã cân nhắc

| Hướng | Được gì, mất gì | Kết luận |
|---|---|---|
| Tự thiết kế kiến trúc attention, train từ đầu | Tự chủ hoàn toàn; phải học tiếng Việt từ số 0, cần rất nhiều dữ liệu và tính toán | Bỏ |
| Autoencoder + gom cụm | Không cần nhãn; học dựng lại đoạn văn nên giữ chủ đề và câu chữ, không học thế nào là cùng người | Bỏ |
| Embedding có sẵn + gom cụm | Rẻ; đo "hai đoạn giống chủ đề" | Giữ làm mốc so |
| Vá thêm luật quanh bộ chấm cũ | Nối được một số tên; không chữa được gốc | Chủ repo không chọn tiếp |
| **Mô hình có sẵn, đánh dấu tên đang xét, tinh chỉnh contrastive trên liên kết Wikipedia tiếng Việt, rồi gom cụm** | Học thẳng "cùng người / khác người", nhãn do người viết Wikipedia tạo sẵn; phải tải dữ liệu ngoài và train | **Chủ repo chọn** |

Việc làm tương tự: [Arora và cộng sự, arXiv 2406.15576](https://arxiv.org/html/2406.15576v1) lấy cặp từ liên kết Wikipedia tiếng Anh, đánh dấu tên bằng `[M] … [/M]`, lấy cặp khó từ trang định hướng, gom cụm average linkage; báo ARI 96,42 khi gom người trong báo Mỹ. Số này không suy ra kết quả trên dữ liệu của ta.

## 7. Từ dùng trong tài liệu

| Từ | Nghĩa |
|---|---|
| Node | Một cái tên người trong một dòng dữ liệu |
| Hàng xóm gần nhất | Các node có vector giống một node nhất |
| Cặp ứng viên | Hai node được phép làm cầu nối để gộp hai nhóm |
| Người (cụm) | Các node được kết luận là cùng một người |
| Gợi ý | Hai người có thể trùng; không gộp, không kế thừa quan hệ |

## 8. Luồng gom trên `out/`

```
node Person trong out/nodes.jsonl
  → 8.1 viết thành đoạn có đánh dấu tên
  → 8.2 bộ mã hóa → một vector mỗi node
  → 8.3 cặp ứng viên: hàng xóm gần nhất + cùng dòng
  → 8.4 gom cụm theo điểm trung bình
  → mục 9: người, bảng thành viên, gợi ý
```

Luồng không có luật nối tên, luật cấm theo họ tên hay năm sinh. Mô hình và hai ngưỡng quyết định; chỉ có hai trường hợp không đem so (8.5).

### 8.1. Đầu vào của bộ mã hóa **[đề xuất]**

| Phần | Lấy từ |
|---|---|
| Tên đang xét | `name` |
| Tiêu đề dòng | `attributes.record.canonical_name` |
| Cùng dòng | Tên các node người khác của cùng bản ghi |
| Câu | `attributes.mentions` có `field` khác `canonical_name` |

Mọi chỗ xuất hiện của tên trong câu được bọc `[M] … [/M]` theo `start`, `end` của mention.

```
[M] Trần Nhân Tông [/M] | Tiêu đề: Huyền Quang | Cùng dòng: Huyền Quang, Lý Tái Đạo | Sau này từ chức đi tu, theo [M] Trần Nhân Tông [/M] lên Trúc Lâm.
```

Không che tên, không che năm: đây là nội dung cần so. Không đưa `path` vào, vì dữ liệu dạy không có trường tương ứng.

### 8.2. Bộ mã hóa **[đề xuất]**

`intfloat/multilingual-e5-base` (MIT, vector 768 chiều, tối đa 512 token), thêm hai token `[M]`, `[/M]`. Điểm của một cặp là độ giống cosine.

### 8.3. Cặp ứng viên **[đề xuất]**

- Mỗi node lấy **50 hàng xóm gần nhất** theo vector, trong toàn bộ node đem so.
- Thêm mọi cặp node cùng bản ghi.

Cách này thay cho "khối tên" của các bản thử: khối tên cần luật chuẩn hóa tên và không nối được tên khác hẳn. Cách viết khác nhau của một tên để mô hình học (mục 11).

Trên tập kiểm định, đo bao nhiêu % cặp cùng người lọt vào cặp ứng viên, với hai cách: như trên, và thêm "mọi cặp trùng `ids.normalize_name`". Chỉ thêm cách thứ hai khi nó tăng được từ 2 điểm phần trăm trở lên. Số 50 chỉnh trên tập kiểm định.

### 8.4. Gom cụm **[đề xuất]**

1. Lúc đầu mỗi node là một nhóm. Lần lượt gộp hai nhóm có điểm trung bình cao nhất, đến khi dưới **ngưỡng gộp**.
   - Chỉ xét hai nhóm có ít nhất một cặp ứng viên nối giữa chúng.
   - Trung bình tính trên **mọi** cặp node giữa hai nhóm, kể cả cặp không phải ứng viên. Với vector đã chuẩn hóa, số này bằng tích vô hướng của hai tổng vector chia cho tích hai kích thước nhóm, nên rẻ.
   - Bằng điểm thì phân định theo `node_id` nhỏ hơn.
2. Hai người còn lại thành một **gợi ý** khi có cặp ứng viên nối họ và điểm trung bình từ **ngưỡng gợi ý** trở lên.

Hai ngưỡng chọn trên tập kiểm định Wikipedia: ngưỡng gộp là mức thấp nhất vẫn đạt độ đúng yêu cầu (mục 13.3); ngưỡng gợi ý thấp hơn, ở mức cân bằng độ đúng và độ phủ tốt nhất. Không chỉnh ngưỡng theo từng ví dụ.

### 8.5. Hai trường hợp không đem so **[đề xuất]**

| Trường hợp | Cách nhận ra | Lý do |
|---|---|---|
| Node chỉ có cái tên | Không có câu mô tả, bản ghi không có người khác, và tiêu đề trùng tên sau `ids.normalize_name` | Hai dòng như vậy cho đầu vào giống hệt, điểm bằng 1 dù có thể là hai người; không mô hình nào phân biệt được |
| Node bị cờ `test_record` | `id_map.flags` | Quy ước 2.12; hiện không có node `Person` nào |

Các node này đứng một mình, không là ứng viên của ai.

## 9. Output

`out/nodes.jsonl` và `out/id_map.jsonl` của bước tách node **không đổi**: đó là tầng "lần nhắc". Bước gom thêm tầng "người" bằng các file mới **[đề xuất]**:

| File | Mỗi dòng |
|---|---|
| `out/persons.jsonl` | `{person_id, name, aliases, node_ids, source_ids}`; `name` là cách viết xuất hiện nhiều nhất trong nhóm (bằng nhau lấy chuỗi nhỏ nhất), `aliases` là các cách viết còn lại |
| `out/membership.jsonl` | `{node_id, person_id, status, score}`; mỗi node `Person` đúng một dòng |
| `out/suggestions.jsonl` | `{person_id_a, person_id_b, score}` |
| `out/grouping_summary.json` | Số lượng, ngưỡng, phiên bản mô hình |

| `status` | Nghĩa |
|---|---|
| `grouped` | Chung người với ít nhất một node khác |
| `single` | Có đem so nhưng đứng một mình |
| `name_only` | Chỉ có cái tên (8.5) |
| `test_record` | Bị cờ (8.5) |

`person_id` là `node_id` nhỏ nhất trong nhóm. `score` là điểm trung bình giữa node và các node khác trong nhóm; node đứng một mình để `null`. Không file nào chứa thông tin về người ngoài tên.

## 10. Kế thừa quan hệ và đổi hợp đồng

### 10.1. Quy tắc kế thừa **[đề xuất]**

- Quan hệ chỉ kế thừa qua `membership.jsonl`. Gợi ý không kế thừa.
- Cùng khóa (loại, người nguồn, người đích, ngày bắt đầu) thành một quan hệ, giữ mọi bằng chứng; thuộc tính khác nhau vào `attributes.conflicts`.
- Cạnh gốc không bị sửa. Muốn bỏ một lần gộp: làm lại `membership.jsonl` rồi nạp lại graph bằng `--reset`.
- Cạnh thành tự nối sau khi gộp thì bị loại (luật kiểm cạnh sẵn có) và được đếm trong báo cáo: đó là dấu hiệu gộp sai.

### 10.2. Chỗ cần đổi trong `contract/`

| Chỗ | Hiện tại | Đổi thành **[đề xuất]** |
|---|---|---|
| Đầu quan hệ trỏ người được nhắc | `contract.check` chấp nhận ghi `node_id` vào ô `record_id` | Thêm dạng `{"node_id": ""}` vào `edge.schema.json`; `record_id` chỉ chứa mã bản ghi |
| `ids.resolve_endpoint` | `record_id` ra node `subject`; `mention_id` qua `mention_map` | Sau đó đổi node người sang `person_id` theo `membership.jsonl` |
| Node người trong `graph.json` | Mọi dòng `nodes.jsonl` | Node `Person` lấy từ `persons.jsonl`: `node_id` = `person_id`, `attributes` chỉ có `node_ids`. Node `Other` như cũ |
| Kiểm `graph.json` | Đòi `node_id` bằng `record_id` nhỏ nhất, nên theo code hiện tại node `~p` không qua được | Dùng `ids.is_node_id_of` |
| `contract.check` | Chưa biết file mới | Mỗi node `Person` đúng một dòng thành viên; `persons.jsonl` khớp bảng thành viên; gợi ý trỏ tới người có thật |
| `TASK_SPLIT.md` 2.4, 2.6, 2.7, 2.9, 2.10 và `fixtures/` | Chưa có tầng người | Sửa theo |

`id_map` không đổi, vì việc gom không ghi vào đó.

## 11. Dữ liệu dạy từ Wikipedia tiếng Việt

**Nguồn [đề xuất]:** `viwiki-latest-pages-articles.xml.bz2` từ dumps.wikimedia.org (1.172.940.880 byte, bản liệt kê ngày 01/12/2026); ghi lại ngày dump và mã kiểm. Phương án thay: [DaMuEL](https://arxiv.org/html/2306.09288v1) (CC BY-SA, có tiếng Việt, có nhãn loại `PER`), lớn hơn nhiều (trung bình 26 GB mỗi ngôn ngữ, thêm 12,8 GB Wikidata).

**Trích:**

| Thứ | Cách |
|---|---|
| Trang về người | Theo thể loại năm sinh, năm mất, người còn sống, hoặc mẫu `{{Thời gian sống}}` (mẫu này tự gắn các thể loại đó). Chủ repo chọn thêm mẫu (05/12/2026) thay vì tải dump `categorylinks` |
| Lần nhắc | Mỗi liên kết tới trang người (sau khi giải trang đổi hướng): chữ của liên kết, câu chứa nó, tiêu đề trang nguồn, trang đích |
| Lần nhắc chính chủ | Tên in đậm và tiêu đề trong đoạn mở đầu của trang người; đây là nguồn cặp tên thật, nghệ danh |

Một **đoạn văn** của trang nguồn được coi như một "dòng" **[đề xuất]**: các lần nhắc cùng một chuỗi tên trong đoạn tính một node; các người khác được liên kết trong đoạn là "Cùng dòng". Mỗi node được viết đúng dạng 8.1.

**Cặp:**

| Loại | Lấy từ đâu |
|---|---|
| Cùng người | Cùng trang đích từ hai trang nguồn khác nhau; đoạn mở đầu của người đó với lần nhắc ở trang khác; các tên khác nhau của cùng trang đích |
| Khác người, trùng tên | Cùng tên chuẩn hóa, khác trang đích (gồm cả trang định hướng) |
| Khác người, tên gần | Chung tên gọi hoặc tên này nằm trong tên kia |
| Khác người, cùng đoạn | Hai người khác nhau được liên kết trong một đoạn |
| Khác người, vai và người thật | Lần nhắc vai so với lần nhắc thường của cùng trang đích |

**Vai diễn [đề xuất].** Liên kết từ tên vai thường trỏ về trang nhân vật, nên để nguyên thì mô hình sẽ học gộp, trái quyết định ở mục 2. Liên kết đứng ngay sau "vai", "đóng vai", "thủ vai", "trong vai", "vào vai", "hóa thân (thành)" (không tính "vai trò") được coi là lần nhắc vai. Hai lần nhắc vai của hai người khác nhau là cặp khác người; của cùng một người thì không dùng làm cặp **[sửa sau cổng 3, chủ repo đồng ý 05/12/2026]** (trước đó mọi cặp hai vai đều bỏ). Tên viết hoa đứng ngay sau từ chỉ vai mà không có liên kết cũng là một lần nhắc vai, với người là chính cái tên đó; tên trùng một trang người thì bỏ vì có thể là diễn viên; tên chỉ một từ mà chữ ngay sau viết thường cũng bỏ vì thường là chức danh bị cắt ("Tiến sĩ") **[sửa sau cổng 3]**. Đây là **chỗ duy nhất dựa vào từ khóa**, chỉ dùng khi chuẩn bị dữ liệu dạy, không nằm trong luồng gom.

**Làm giống dữ liệu của ta [đề xuất]:** sinh thêm biến thể để mô hình tự học, thay cho luật chuẩn hóa khi gom:
- bỏ bớt câu (node thiếu mô tả);
- rút tên còn tên gọi (như "Nhàn");
- thêm, bỏ kính ngữ; đổi vị trí dấu thanh ("hòa", "hoà"); đổi gạch nối, dấu chấm;
- **dòng chỉ có tiêu đề** **[sửa sau cổng 3]**: lấy khúc ngắn nhất (tối đa 10 từ giữa hai tên, thêm nhiều nhất một từ mỗi bên) của một câu thật chứa hai tên của đoạn làm tiêu đề, cho giống tiêu đề ngắn của ta; những người được khúc đó nhắc tới bỏ câu của mình và chỉ còn tiêu đề đó cùng tên nhau (giống dòng của ta kiểu "Đám cưới A và B"). Đổi cả đoạn cùng lúc.

**Chia tập:** theo người, không theo lần nhắc; những người có cùng tiêu đề trang (bỏ phần trong ngoặc, chuẩn hóa) vào cùng một tập. Tỉ lệ dạy, kiểm định, kiểm thử khoảng 80/10/10. Khi đo gom cụm, lấy khoảng 60.000 node cho gần cỡ dữ liệu của ta, vì càng nhiều ứng viên càng dễ nhầm **[đề xuất]**.

## 12. Mô hình và huấn luyện

- Tinh chỉnh bộ mã hóa mục 8.2 để cặp cùng người gần nhau, cặp khác người xa nhau.
- Mỗi lô phải có cặp khó (trùng tên, tên gần, cùng đoạn, vai và người thật), không chỉ cặp ngẫu nhiên.
- **[sửa sau cổng 3]** Mỗi lô có thêm vài cặp hai tên của một người trong cùng đoạn ("A (B)"), để chung dòng không bị học thành khác người.
- **[sửa sau cổng 3]** Mỗi lô có thêm vai của vài người khác nhau, và mỗi lần nhắc vai được mã hóa hai lần làm cặp dương: hàm mất mát chỉ đẩy ra từ những node có cặp dương, nên không có bản thứ hai thì hai vai khác người không bao giờ bị đẩy xa nhau.
- Chạy trong 6 GB: số thực 16 bit, độ dài khoảng 256 token, lô nhỏ, tích lũy gradient. **Chưa đo** thời gian và bộ nhớ.
- Lưu trọng số `safetensors` kèm: revision mô hình gốc, ngày dump, seed, tham số.
- Trước khi tải: xác nhận `multilingual-e5-base` có file `model.safetensors` và ghim revision.

## 13. Đo và cổng quyết định

### 13.1. Số đo

| Số đo | Nghĩa |
|---|---|
| Độ đúng cặp | Trong các cặp máy cho chung một người, bao nhiêu % thật sự cùng người |
| Độ phủ cặp | Trong các cặp thật sự cùng người, máy gom được bao nhiêu % |
| B³ | Đúng và phủ tính theo từng node, để một cụm lớn không lấn át |
| Trần ứng viên | Bao nhiêu % cặp cùng người lọt vào cặp ứng viên (8.3) |
| Gộp nhầm vai | Bao nhiêu % cặp vai và người thật bị gộp |
| Cụm lớn nhất | Kích thước và độ đúng, để bắt cụm khổng lồ |

Báo riêng từng nhóm cặp, chia theo đặc điểm nhìn thấy được (không theo đáp án): trùng tên khác dòng; khác tên; cùng dòng; có node thiếu câu mô tả.

### 13.2. So trên cùng tập kiểm thử, cùng cách sinh ứng viên và gom cụm

| Cách | Mô tả |
|---|---|
| A | `multilingual-e5-base` chưa tinh chỉnh, trung bình cả đoạn |
| B | Cũng mô hình đó, lấy vector tại các token của tên |
| C | Tinh chỉnh contrastive, có `[M] … [/M]` |

Bộ chấm LightGBM của bản thử là mốc thêm nếu dựng lại được; không bắt buộc.

### 13.3. Cổng

Chủ repo đã đồng ý:
- Ở ngưỡng gộp: độ đúng cặp **ít nhất 95%** trên toàn tập và trên từng nhóm cặp.
- C chỉ được dùng nếu ở độ đúng đó, độ phủ hơn cách tốt nhất trong A, B **ít nhất 10 điểm phần trăm**. Nếu không, dùng A hoặc B.
- Không cách nào đạt 95%: dừng, báo số, không chạy tiếp.

Thêm **[đề xuất]**: gộp nhầm vai không quá 5%.

**Thêm sau cổng 3 [chủ repo đồng ý đo 05/12/2026; mức 5% là đề xuất]:** ở ngưỡng gộp,
- gộp nhầm hai vai của hai người khác nhau không quá 5%;
- trên bản "dòng chỉ có tiêu đề" của tập đo, phần cặp cùng dòng khác người bị gộp không quá 5%.

Ngưỡng gộp chọn trên tập kiểm định phải thỏa cả các điều kiện này. Lý do: ở cổng 2 phép đo không thấy hai lỗi này, còn trên `out/` thì có (xem [báo cáo](../../report/person-grouping.md)).

### 13.4. Kiểm trên dữ liệu của ta

- Mẫu chấm tay khoảng 100 cặp, chia theo: cùng tên khác dòng, khác tên, cùng dòng, ít thông tin, vai diễn, người nổi tiếng. Nhãn: **cùng người** (kể cả khác tên), **khác người** (chắc chắn, gồm vai so với người thật), **không đủ thông tin**. Chỉ người ghi, lưu `eval/entity/group_pairs.jsonl` dạng `{node_id_a, node_id_b, label, labeler}`.
- Độ đúng dưới 95% (không tính "không đủ thông tin"): nâng ngưỡng, lấy mẫu mới. Không thêm luật cho từng ca sai.
- Ca theo dõi: số người của "Trần Nhân Tông", "Trấn Thành", "Trần Hưng Đạo", "Hồ Chí Minh"; các cặp phải tách như hai "Nguyễn Quốc Tuấn" (1952, 1977), "Nguyễn Khánh" và "Nguyễn Nam Khánh".

## 14. Thứ tự làm

| Bước | Việc | Xong khi |
|---|---|---|
| 0 | Bỏ bản chép trong data, tách node lại | **Xong 05/12/2026**: `contract.check` đạt, node của bản ghi được giữ không đổi |
| 1 | Tải dump, trích lần nhắc, chia tập | Báo số người, số cặp mỗi loại; chủ repo xem mẫu 50 cặp (có cặp vai) để tin nhãn Wikipedia |
| 2 | Đo A, B | Có bảng số mục 13.1 |
| 3 | Tinh chỉnh C, đo | Qua hoặc không qua cổng 13.3 |
| 4 | Chạy trên `out/`, ghi 4 file mục 9, chấm mẫu tay | Đạt 13.4 |
| 5 | Đổi hợp đồng (mục 10.2) | `contract.check` và fixtures chạy đạt |

## 15. Rủi ro và hạn chế

| Rủi ro | Ghi chú |
|---|---|
| Bỏ khối tên và luật cấm: không còn lưới chặn theo tên | Mô hình sai có thể gộp hai người khác tên, hoặc trùng tên khác năm sinh; bắt bằng nhóm "khác tên" và ca theo dõi |
| Văn của ta khác Wikipedia (chú thích ảnh, tin sự kiện) | Chỉ lộ ra ở bước 4 |
| Hai tên cùng một câu dùng chung ngữ cảnh, dễ bị coi là một | Đo riêng nhóm cùng dòng; nếu không đạt thì quay lại bàn |
| Từ khóa vai bỏ sót cách diễn đạt khác | Mô hình có thể vẫn gộp một số vai; đo ở 13.4 |
| Dòng có input giống hệt nhau luôn được gộp | Sau khi bỏ bản chép chỉ còn 28 node |
| Node chỉ có cái tên | Không mô hình nào bù được; để riêng |
| Người không có trên Wikipedia | Mô hình phải suy từ cách học chung |
| Người trong dữ liệu của ta cũng có trên Wikipedia | Kết quả trên người nổi tiếng có thể đẹp hơn người ít tiếng |
| Mô tả gốc sai mà chưa gắn cờ (dòng "Lê Đại (TS khoa 1869)" mang mô tả Lê Đại Hành) | Quan hệ rút từ dòng đó vẫn sai; ngoài phạm vi |
| Quan hệ mâu thuẫn nhưng khác đích (một người có hai cha) | `attributes.conflicts` không bắt được; ngoài phạm vi bước này |
| Node không phải người ("EPCO", nhóm "H.A.T") | Lỗi bước tách node |
| Giấy phép CC BY-SA khi phát hành mô hình | Cần xem nghĩa vụ ghi nguồn, chia sẻ tương tự trước khi phát hành |

## 16. Người làm tự quyết

Hàm loss contrastive; cách lấy vector của C (trung bình cả đoạn hay tại token đánh dấu), chọn trên tập kiểm định; kích thước lô, độ dài, số vòng, cách cắt đoạn quá dài mà vẫn giữ chỗ đánh dấu; tỉ lệ các biến thể; cách làm sạch wikitext và tách câu; cách giữ output giống hệt khi tính trên GPU; cách chia module và tên lệnh trong `src/entity/`; thư viện (thêm thì ghim phiên bản).

## Nguồn

- [Contrastive Entity Coreference and Disambiguation for Historical Texts, arXiv 2406.15576](https://arxiv.org/html/2406.15576v1)
- [DaMuEL: A Large Multilingual Dataset for Entity Linking, arXiv 2306.09288](https://arxiv.org/html/2306.09288v1)
- [Danh sách dump Wikipedia tiếng Việt](https://dumps.wikimedia.org/viwiki/latest/) và [giấy phép dump](https://dumps.wikimedia.org/legal.html)
- [intfloat/multilingual-e5-base](https://huggingface.co/intfloat/multilingual-e5-base)
