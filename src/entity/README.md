# entity: tách node người

Đọc `canonical_name` và mô tả của từng bản ghi trong `data/branch_B.jsonl`, tách ra **từng người được nhắc**. Mỗi người là một node `Person` mang đúng cụm tên của họ. Thiết kế: [tách node người từ văn bản](../../docs/superpowers/specs/2026-12-04-person-entity-design.md).

Node được tạo bằng model local, **mặc định NlpHUST**; LLM chỉ dùng để kiểm (`verify`). Chưa có luật phân loại; mọi node là `tentative`. Việc gộp các lần nhắc thành người là bước riêng ([Gom node người](#gom-node-người)), không sửa node.

Mọi lệnh chạy từ gốc repo.

## Node được tạo thế nào

| Bản ghi | Node |
|---|---|
| "Bà Trần Thị Mai 75 tuổi cầu lông Hồ Gươm" | một `Person` "Trần Thị Mai" (NlpHUST) hoặc "Bà Trần Thị Mai" (GLiNER) |
| "Đám cưới Trấn Thành và Hari Won" | hai `Person` |
| Tên không có người, ví dụ một sự việc | một `Other` của bản ghi, cộng các `Person` được nhắc trong mô tả |
| Khi tách cả tổ chức, địa điểm: tên dòng là chính một tổ chức hay địa điểm, ví dụ "Trường Tiểu học Định Bình (Yên Định, Thanh Hóa)" | node `Organization` đó là chủ của bản ghi, không có `Other`; huyện, tỉnh là `Location` được nhắc |

- `node_id`: node của bản ghi là `record_id`; node người là `<record_id>~p<số>`.
- `id_map.jsonl` có ít nhất một dòng mỗi bản ghi; `role` là `subject` hoặc `mentioned` (TASK_SPLIT.md mục 2.4).
- Đoạn model trả về mà chỉ gồm đại từ, danh xưng hoặc chức danh trơn ("Ông", "cô", "Hoa hậu") không thành node.
- Cùng một chuỗi tên lặp lại trong một bản ghi tính một node. Tên thật, hiệu của cùng một người vẫn là các node riêng cho tới khi có bước gộp.

## Cài đặt

```bash
python3 -m venv .venv
.venv/bin/pip install -r src/entity/requirements-model.txt -r src/entity/requirements-ui.txt
.venv/bin/python -m src.entity fetch-models        # hai model đã ghim revision, chỉ safetensors; một lần
```

Đã đo trên RTX 4050 Laptop 6 GB với `torch 2.15.0+cu132`. Máy CPU thêm `--extra-index-url https://download.pytorch.org/whl/cpu` khi cài và chạy với `--device cpu`.

## Bỏ bản ghi chép

Chạy một lần trên file data gốc, trước `extract`:

```bash
.venv/bin/python -m src.entity dedup
```

Hai bản ghi là bản chép khi giống nhau mọi thứ trừ `id`, `g500k_hold`, `refresh` (khoảng trắng, mã HTML, trường rỗng không tính). Lệnh giữ bản không mang `g500k_hold` (không có thì id nhỏ nhất), không bỏ id mà `fixtures/records.jsonl` dùng, giữ bản gốc ở `data/branch_B.original.jsonl` và ghi `contract/duplicate_records.csv`. Chạy lại cho cùng kết quả; nếu `data/branch_B.jsonl` là file mới khác bản gốc đã giữ thì lệnh dừng, không ghi đè.

Trên data hiện có: 111.335 -> 101.153 bản ghi (bỏ 10.182, trong đó 9.856 có mô tả).

## Hai model

| Tên trong lệnh | Model | Lấy gì | Giấy phép |
|---|---|---|---|
| `nlphust` | `NlpHUST/ner-vietnamese-electra-base` | đoạn `PERSON` | trang model không ghi |
| `gliner` | `urchade/gliner_multi-v2.1` | đoạn nhãn `tên người` (cạnh `địa điểm`, `tổ chức`), điểm ≥ 0,55 | Apache-2.0 |

**Luồng mặc định dùng NlpHUST** (tách node người, trước bước gộp). `gliner` và `combined` (kết hợp cả hai) giữ lại để so; lý do chọn ở [entity-llm-verify.md](../../docs/report/entity-llm-verify.md).

## Bản kết hợp

Lấy người của cả hai model, gộp **trong cùng một bản ghi** (không gộp giữa các bản ghi):

| Trường hợp | Kết quả |
|---|---|
| Cùng chuỗi tên, hoặc chỉ hơn kém chức danh ("NSND Mỹ Uyên", "Mỹ Uyên") | một node; tên là bản không chức danh |
| Hai đoạn chồng nhau một đối một | một node; tên theo NlpHUST (một chữ thì nhường tên dài hơn) |
| Đoạn dài chứa trọn hai tên ("Khang Vy & Hồng Thanh") | giữ hai tên |
| Chỉ một model thấy | vẫn là node |

Cách viết còn lại nằm trong `aliases`; `attributes.found_by` ghi model nào thấy. `--drop-gliner-roles` (mặc định tắt) bỏ cụm vai trò chung mà chỉ GLiNER thấy ("Phụ nữ", "Học sinh").

## Chạy

Luồng mặc định (NlpHUST):

```bash
.venv/bin/python -m src.entity extract                    # model đọc data, ghi kết quả thô
.venv/bin/python -m src.entity build --update-ontology    # ghi out/nodes.jsonl, id_map.jsonl
.venv/bin/python -m contract.check --dir out --data data/branch_B.jsonl
```

Các bản để so, không đụng `out/`:

```bash
.venv/bin/python -m src.entity extract --model all                 # hai model lần lượt, mỗi model một tiến trình
.venv/bin/python -m src.entity build --model gliner --no-publish
.venv/bin/python -m src.entity build --model combined --no-publish
```

- Mỗi model chạy trong tiến trình riêng; thoát là trả hết VRAM. Dừng giữa chừng thì tiến trình model cũng dừng; phần đã tính còn trong cache.
- Thiếu VRAM thì lệnh nói thiếu bao nhiêu; hết VRAM thì giảm `--batch-size`.
- `build` tự chạy `extract` nếu chưa có kết quả cho data hiện tại. Cùng data và cùng kết quả model thì output giống hệt từng byte.

## Đo xem model nào tách đúng

```bash
.venv/bin/python -m src.entity sample-labels      # 300 bản ghi ngẫu nhiên + 100 bản ghi hai model khác nhau
# gán ở trang "Gán nhãn": gõ mỗi tên người một dòng, "Không có người", hoặc "Không chắc"
.venv/bin/python -m src.entity score              # mỗi model: bao nhiêu tên đúng, tìm được bao nhiêu người
```

Tên được so sau khi bỏ chức danh, danh xưng ("Bà", "Cụ"), phần trong ngoặc và chữ hoa. Số đo tính trên phần ngẫu nhiên. Nhãn chỉ do người ghi (`eval/entity/person_names.jsonl`, `labels.jsonl`).

## Kiểm bằng LLM (codex qua 9router)

```bash
.venv/bin/python -m src.entity verify --second cx/gpt-6.1-terra
```

- Đọc bộ bản ghi mẫu (`eval/entity/person_gold.json`). LLM nhận đủ tên, mô tả, tên khác, `path`, `dang`; **không** nhận id và **không thấy** model tách ra gì.
- Chấm bốn bản: `nlphust`, `gliner`, `combined`, `combined_filtered` (cần đã `build` ba bản đầu). `--second` cho một model LLM thứ hai chấm cùng bộ để xem hai LLM đồng ý tới đâu.
- Cần `CLOUD_BASE_URL`, `CLOUD_API_KEY` trong `.env`. Mô hình mặc định `cx/gpt-6.2-sol`, reasoning `medium`. Câu đã hỏi nằm trong cache.
- Kết quả ở `out/entity/verify/`. Đây là **đáp án của LLM, không phải nhãn người**: không ghi vào `eval/entity/labels.jsonl`.

## Gom node người

Gom các node `Person` của `out/` thành "người". Thiết kế: [gom node người](../../docs/superpowers/specs/2026-12-05-person-grouping-design.md); số đo: [person-grouping.md](../../docs/report/person-grouping.md).

```bash
.venv/bin/python -m src.entity fetch-models --model encoder     # multilingual-e5-base, một lần
.venv/bin/python -m src.entity wiki --dump data/external/viwiki-20261201/viwiki-20261201-pages-articles.xml.bz2
                                                               # dữ liệu dạy từ Wikipedia tiếng Việt, khoảng 15 phút
.venv/bin/python -m src.entity group-train --pooling mean --dump viwiki-20261201 \
    --dump-sha1 d0b4849bfc788fb144d90d95a09858eb7940dc7e       # tinh chỉnh, khoảng 80 phút GPU 6 GB
.venv/bin/python -m src.entity group-eval --modes mean span marked --trained out/entity/grouping-model
                                                               # chọn ngưỡng và xét cổng, khoảng 20 phút
.venv/bin/python -m src.entity group                           # gom out/
.venv/bin/python -m src.entity group-sample                    # rút khoảng 100 cặp để chấm tay
```

- Ngoài tập kiểm thử Wikipedia, `group-eval` đo thêm bản **chỉ có tiêu đề** (đoạn được đổi cho giống dòng kiểu "Đám cưới A và B"). Ngưỡng gộp phải đạt độ đúng 95%, đồng thời gộp nhầm vai, vai với vai và người cùng dòng ở bản này đều không quá 5%.
- `group` chỉ đọc `out/nodes.jsonl`, `out/id_map.jsonl` và không sửa hai file đó. Lệnh chỉ chạy khi báo cáo đo là của đúng mô hình đang dùng và mô hình đã qua cổng.
- Node chỉ có cái tên (không câu mô tả, không người cùng dòng, tiêu đề trùng tên) không được đem gom.
- Cùng input, cùng mô hình thì bốn file ghi ra giống hệt từng byte.
- `group-sample` không ghi đè một mẫu đã có chỗ được chấm.

## Nhiều loại node: tổ chức và địa điểm

Cùng luồng cho `Organization` và `Location`; mỗi loại có mô hình gom, dữ liệu dạy và báo cáo đo riêng. Danh sách loại nằm ở `src/entity/kinds.py` (tên, chữ cái trong `node_id`: `p`, `o`, `l`, nhãn của NlpHUST). Số đo và kết quả trên data: [multi-type.md](../../docs/report/multi-type.md). Cách dựng dữ liệu dạy từng loại (chọn trang, node, chia tập, ví dụ): [multi-type-data.md](../../docs/report/multi-type-data.md).

```bash
.venv/bin/python -m src.entity build --types Person Organization Location --out out/multi   # NlpHUST; mặc định chỉ Person
.venv/bin/python -m src.entity wiki --kind Organization --dump data/external/viwiki-20261201/viwiki-20261201-pages-articles.xml.bz2
                                                               # ra data/wiki-organization/ (chọn trang theo hộp thông tin, --share 0,2)
.venv/bin/python -m src.entity wiki-audit --data data/wiki-organization   # đếm phần test dùng chung với train
.venv/bin/python -m src.entity group-train --kind Organization --dump viwiki-20261201 --dump-sha1 <sha1>
.venv/bin/python -m src.entity group-eval --kind Organization --modes mean span marked --trained out/multi/entity/grouping-organization/model --out out/multi
.venv/bin/python -m src.entity group --type Organization --out out/multi    # chỉ chạy khi báo cáo đo của loại này đã qua cổng, hoặc khi người dùng chấp nhận (xem dưới)
.venv/bin/python -m src.entity group --type Organization --out out/multi --no-merge   # không gộp gì: mỗi node một nhóm (đang dùng cho tổ chức ở out/multi)
```

- **Chia tập không lẫn.** Với tổ chức và địa điểm, thực thể (theo tên bài) và bài nguồn phải cùng một tập (train, val, test), và node nào có câu trùng một câu của train thì bị bỏ khỏi val và test. Lệnh `wiki` dừng, không ghi file nếu vẫn còn đoạn chung. Bản `data/wiki` của người chưa làm vậy (test dùng chung 30% câu với train); `wiki-audit` đo được con số này.
- Mỗi loại ghi hai file kết quả riêng cạnh nhau trong thư mục ra: `organizations.jsonl` / `membership.organization.jsonl` / `suggestions.organization.jsonl` / `grouping_summary.organization.json` (địa điểm: `locations.jsonl`, `membership.location.jsonl`, …). Người vẫn là `persons.jsonl`, `membership.jsonl`.
- Loại nào không qua cổng thì `group` từ chối chạy; không hạ ngưỡng, không thêm luật. Người dùng có thể **chấp nhận một mô hình chưa qua cổng** bằng `group --type <loại> --accept-failed-gate`: báo cáo đo không bị sửa, nhưng `grouping_summary.<loại>.json` ghi `gate: {passed: false, accepted_by_user: true, weakest: …}` và lệnh in dòng lưu ý. Người dùng từng chấp nhận cách này cho `Organization`, rồi bỏ gom sau khi Codex chấm cặp tổ chức trên data thật chỉ đúng 57,5%, thấp hơn nhiều test Wikipedia (mục 3.1 và 4.5 của [multi-type.md](../../docs/report/multi-type.md)).
- **Không gom (`group --type <loại> --no-merge`).** Không gộp gì và không cần mô hình hay báo cáo đo: mỗi node là một nhóm (mã nhóm là mã node), trạng thái `single` hoặc `name_only`, không có gợi ý. Vẫn ghi đủ bốn file để bước quan hệ và graph dùng như thường; `grouping_summary.<loại>.json` ghi `merged: false`. Không đi cùng `--model`, `--report`, `--accept-failed-gate`. Hiện `out/multi` dùng cách này cho `Organization`; gom lại bằng `--accept-failed-gate` cho kết quả giống hệt từng byte bản trước. Đổi cách gom thì phải chạy lại quan hệ: cặp được tìm theo nhóm, và giao diện báo kết quả quan hệ là “cũ” khi mã lần gom khác.
- `node_id` của tổ chức: `<record_id>~o<số>`, địa điểm `~l<số>`; mã nhóm là node nhỏ nhất trong nhóm (`organization_id`, `location_id`).

### Đo trên data thật bằng cặp có nhãn

Số đo trên Wikipedia không nói trước được độ đúng trên data của mình. Ba lệnh sau đo trên chính data (nhật ký: [organization-grouping.md](../../docs/report/organization-grouping.md)):

```bash
.venv/bin/python -m src.entity group-pairs --type Organization --out out/multi-update --to eval/grouping-organization   # rút cặp, hai phần "chọn ngưỡng" và "chấm cổng"
.venv/bin/python -m src.entity group-grade <file cặp...>              # Codex chấm mù, kèm cặp đối chứng
.venv/bin/python -m src.entity group-calibrate --type Organization --out out/multi-update --pairs <file...> --gate <file...>
```

- `group-grade` **gửi ra ngoài** (dịch vụ của Codex): tên, tên dòng, nhóm phân loại, tổ chức cùng dòng, mô tả ngắn và câu có tên của hai bên. Đáp án là nhãn máy, không phải nhãn người.
- `group-calibrate` chọn ngưỡng sao cho mỗi nhóm cặp đúng trên 85% (`--goal`) và tìm được không ít cặp đúng hơn cách chỉ gộp tên trùng, rồi ghi ngưỡng và kết quả cổng vào báo cáo đo của mô hình (số Wikipedia giữ ở `wiki_*`). Cổng chỉ đạt khi có file `--gate`. `--threshold <số>` dùng đúng ngưỡng đã quyết thay vì tự chọn; `--precision-only` cho cả việc chọn ngưỡng lẫn cổng chỉ xét độ đúng từng nhóm, bỏ điều kiện về số cặp tìm ra (cả hai đang dùng cho tổ chức ở `out/multi-update`). `--lowest <số>` đặt ngưỡng thấp nhất được gom thử (mặc định 0,50); địa điểm dùng 0,75 vì gom tới mức thấp với 67.794 node dễ hết RAM. Địa điểm ở `out/multi-update` đã được dạy lại, xem [location-grouping.md](../../docs/report/location-grouping.md).
- `group-train --near leading` lấy "tên gần giống" theo hai chữ đầu thay vì chữ cuối.
- Dạy thêm bằng cặp thật đã chấm: `group-pairs --train` rồi `group-train --pairs <file> --measured <file bộ đo>`. Node được dạy không được chung dòng, tên dòng, câu hay tên với bộ đo; `group-train` loại cặp dính và ghi số đã loại, `group-calibrate` từ chối đo nếu có lẫn (mục 4.3 của [organization-grouping.md](../../docs/report/organization-grouping.md)).

## UI

```bash
.venv/bin/streamlit run src/entity/ui/app.py      # http://127.0.0.1:8501
```

Giao diện đi từ **một file raw** tới `graph.json`. Ở bước 1, tải file lên (hoặc dán JSON) và đặt tên: giao diện tạo `out/<tên>/`, chép dữ liệu vào `input.jsonl`, chép danh mục loại, và ghi vào `run.json` nơi lấy mô hình gom. Mọi bước sau tự đọc file của bước trước trong thư mục đó, không phải chọn lại file.

| Bước | Việc | Ghi trong `out/<tên>/` |
|---|---|---|
| 1. Nạp dữ liệu | một file raw và tên thư mục | `input.jsonl`, `run.json`, `ontology/` |
| 2. Tách node | NlpHUST; người, tổ chức, địa điểm | `nodes.jsonl`, `id_map.jsonl` |
| 3. Gom node | một nút gom mọi loại; loại chưa có mô hình thì mỗi node một nhóm. Bên dưới vẫn chạy lại từng loại ra bản xem trước rồi mới ghi | `persons.jsonl`, `organizations.jsonl`, `locations.jsonl`, `membership*.jsonl` |
| 4. Quan hệ | ước tính không tốn tiền, rồi chạy thật khi đã tick đồng ý gửi dữ liệu tới Jev | `edges.jsonl` |
| 5. Xuất kết quả | ghép node đã gom và quan hệ, tải về | `graph.json`, `rejected_edges.jsonl` |

Công cụ kiểm tra (không thuộc luồng chính, đọc đúng dữ liệu của thư mục đang chọn):

| Trang | Dùng để |
|---|---|
| Tìm node | thử một model hoặc bản kết hợp trên vài bản ghi, tô đậm tên tách được, tải CSV; không ghi vào kết quả |
| So sánh hai model | chạy cả hai trên toàn data, xem bản ghi khác nhau, độ đúng theo nhãn, ghi `out/` bằng model khác NlpHUST hoặc bản kết hợp, chạy `contract.check` |
| Gán nhãn | liệt kê tên người của từng bản ghi |
| Chấm cặp | chấm tay mẫu cặp đã gom (cùng mẫu với `group-sample`), giấu điểm của máy |

Ô **Lần chạy** ở thanh bên liệt kê mọi thư mục dưới `out/` có `nodes.jsonl` hoặc `run.json`; tải lại trang vẫn ở lần chạy đang xem. Thư mục không tạo từ giao diện (như `out/multi-update`) vẫn dùng `data/branch_B.jsonl` và mô hình của chính nó; nút gom tất cả không bao giờ ghi đè kết quả gom đã có trong những thư mục đó. `ENTITY_OUT`, `ENTITY_ONTOLOGY`, `ENTITY_DATA` đặt giá trị mở đầu.

`contract/check.py` chưa hiểu node đã gom: chạy trên thư mục có `graph.json` loại này sẽ báo lỗi ở phần `graph.json` (bộ nạp của `feat/graph-query` cho ra cùng graph).

**Bộ nhớ:** gom địa điểm (67.794 node) cần khoảng 7 GB RAM, máy chủ giao diện giữ thêm 2–3 GB. Trên máy 16 GB đang mở nhiều chương trình, hệ điều hành có thể tắt tiến trình gom và trang báo "Lệnh không chạy được" (đã gặp 08/12). Khi đó khởi động lại giao diện, đóng bớt chương trình rồi gom tiếp; các loại đã ghi không phải làm lại.

| Trang | Dùng để |
|---|---|
| Tìm node | chọn bản ghi, chọn một model hoặc bản kết hợp, chọn loại node cần tách (người; tổ chức và địa điểm chỉ NlpHUST tách được), xem từng node tách được, tô đậm trong văn bản, tải CSV từng loại; xem các bản ghi chưa xếp được loại (node khác) |
| So sánh hai model | chạy cả hai trên toàn data, xem bản ghi khác nhau, độ đúng theo nhãn, xem trước rồi ghi `out/` (một model hoặc bản kết hợp); có ô chọn loại node ghi vào `out/` (để gom tổ chức, địa điểm), chỉ cho NlpHUST, tick sẵn các loại đang có và báo số node từng loại sẽ ghi; có nút chỉ chạy NlpHUST (không cần model kia). Phần so sánh và chấm điểm vẫn chỉ cho người |
| Gán nhãn | liệt kê tên người của từng bản ghi |
| Gom node | chọn một loại (người, tổ chức, địa điểm); chạy mô hình gom của loại đó trên node trong `out/` ra bản xem trước (người: `out/entity/grouping/preview/`; loại khác: `out/entity/grouping-<loại>/preview/`), tìm theo tên, xem node và câu của từng nhóm, bấm nút mới ghi bốn file kết quả của loại đó vào `out/`; chọn được "Không gom, mỗi node một nhóm" |
| Chấm cặp | chấm tay mẫu cặp đã gom (cùng mẫu với `group-sample`), giấu điểm của máy; nhãn lưu ở `eval/entity/group_pairs.jsonl` |
| Quan hệ | xem cạnh, bằng chứng, chức vụ và thời gian, cặp bị bỏ; chạy tìm quan hệ theo hai nấc: ước tính không tốn tiền, rồi chạy thật khi đã tick đồng ý gửi dữ liệu tới Jev |

UI chỉ nghe ở `127.0.0.1`. Sửa code xong phải khởi động lại UI. Bước gom dùng mô hình và báo cáo đo ở nơi `run.json` ghi (thư mục không có `run.json` thì dùng của chính nó); mô hình chưa đạt mức yêu cầu thì nút chạy bị khóa.

## File sinh ra

| File | Nội dung |
|---|---|
| `out/nodes.jsonl`, `out/id_map.jsonl` | hợp đồng với các nhánh khác, theo bản được ghi ra |
| `out/models/<model>/` | nodes, id_map, summary của `nlphust`, `gliner`, `combined` để so |
| `out/entity/person/<model>.*` | kết quả thô, số liệu chạy, cache |
| `out/persons.jsonl` | mỗi người: `person_id` (node nhỏ nhất), `name`, `aliases`, `node_ids`, `source_ids` |
| `out/membership.jsonl` | mỗi node `Person` một dòng: `person_id`, `status` (`grouped`, `single`, `name_only`, `test_record`), `score` |
| `out/suggestions.jsonl` | cặp người gần nhau nhưng chưa đủ điểm để gộp |
| `out/grouping_summary.json` | số lượng, ngưỡng, mô hình |
| `out/entity/grouping-model/` | mô hình gom đã dạy và `train.json` |
| `out/entity/grouping/eval.json` | số đo và ngưỡng của mô hình gom (không để trong `out/reports/`, thư mục của hợp đồng) |

Node người có `attributes.mentions` (trường, câu, vị trí, điểm) và `attributes.record` (metadata của bản ghi).

## Test

```bash
python3 -m unittest discover -s contract/tests -t .
python3 -m unittest discover -s src/entity/tests -t .        # test UI bỏ qua nếu không có streamlit
.venv/bin/python -m unittest discover -s src/entity/tests -t .
```

Bản phân loại cả bản ghi nằm ở commit `b212aca`; bản 10 loại, luật và LLM ở commit `85009d9`.
