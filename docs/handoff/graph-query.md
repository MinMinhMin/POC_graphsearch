# Bàn giao cho `feat/graph-query`: người đã gom và quan hệ giữa người

Viết ngày 06/12/2026, đối chiếu với `feat/graph-query` commit `949180d` và dữ liệu của `feat/relation` (code ở commit `be971c9`). Quy tắc chính thức nằm ở `docs/contract.md` mục 2.4, 2.6, 2.9, 2.10; file này nói **phải làm gì** và **kiểm bằng cách nào**.

## 1. Dữ liệu hiện tại có hình dạng gì

| File | Nội dung |
|---|---|
| `out/nodes.jsonl` | Mỗi **lần một người xuất hiện** trong một bản ghi là một node (`<record_id>~p<số>`). Một bản ghi có thể có nhiều node. Bản ghi không phải người là một node `Other` |
| `out/membership.jsonl`, `out/persons.jsonl` | Những node nào là cùng một người (`person_id`) |
| `out/edges.jsonl` | Cạnh nối hai **node** cùng đứng trong một bản ghi. Mỗi cặp người chỉ có một cạnh |
| Graph phải dựng ra | **Mỗi người là một node**. Loader đổi đầu cạnh từ `node_id` sang `person_id` lúc dựng |

Code `src/graph/` ở `949180d` chỉ đọc bốn file của định dạng cũ. Nạp dữ liệu này bằng code đó sẽ mất node và bị loại cạnh (mục 4).

## 2. Lấy những gì

**Từ git, nhánh `feat/relation`** (chưa vào `main`): `contract/`, `ontology/`, `docs/contract.md`, `docs/handoff/`, `docs/reports/node-extraction.md`, `docs/reports/grouping-person.md`, `docs/reports/relation.md`.

```bash
git fetch origin
git checkout origin/feat/relation -- contract ontology docs/contract.md docs/handoff \
    docs/reports/node-extraction.md docs/reports/grouping-person.md docs/reports/relation.md
```

`contract/` khác `main` ở những điểm code của bạn đụng tới: đầu quan hệ `{"node_id": …}`; `provenance.method` có thêm `model`; `id_map` nhiều dòng một bản ghi, có `role`, và `contract.ids.record_map`; `node_id` dạng `<record_id>~p<số>`; node `Other` được đứng ở đầu quan hệ nhận loại khác `Person`. `record_flags.csv`, `path_groups.csv` cũng đã đổi theo data bỏ bản chép. `fixtures/` không đổi.

**Gửi tay (không nằm trong git).** Đặt đúng đường dẫn, rồi so mã băm:

| File | Số dòng | Cỡ | 16 ký tự đầu của `sha256sum` |
|---|---:|---:|---|
| `data/branch_B.jsonl` | 101.153 | 43 MB | `d761b230b6c1e4df` |
| `out/nodes.jsonl` | 110.993 | 72 MB | `e6d91989f9ea5210` |
| `out/id_map.jsonl` | 110.993 | 24 MB | `590f9b5a163ecffe` |
| `out/membership.jsonl` | 49.866 | 7 MB | `e72cba83b1d0eb01` |
| `out/persons.jsonl` | 29.905 | 8 MB | `b54d7a98cab3b7ac` |
| `out/edges.jsonl` | 1.403 | 0,7 MB | `614bbbf89a78cbad` |

`data/branch_B.jsonl` là bản **đã bỏ bản chép** (`docs/contract.md` 2.1), không phải file gốc 111.335 dòng. Tùy chọn: `out/suggestions.jsonl`, `out/reports/entity.json`, `out/reports/relation.json`. Chưa có `out/mention_map.jsonl` và không cần cho các cạnh này. Thư mục `data/`, `out/` chứa thông tin người thật.

## 3. Ví dụ từ đầu đến cuối: Phạm Thu Hương

`persons.jsonl` có một dòng cho người này, gồm 5 node ở 5 bản ghi khác nhau:

```text
person_id  160d0ca6-2385-4d47-ac8b-9f61a7f1e7a2~p2
node_ids   160d0ca6-2385-4d47-ac8b-9f61a7f1e7a2~p2
           2344f939-49e1-4cdd-a907-28280ead1e8c~p1
           7a2e50b9-c16c-489e-8a54-0b7d0ec1ce73~p2
           c5d2f345-f4ab-489c-ba1a-bb65efb1ebf5~p2
           c6eef33a-2514-4af5-b1ac-bbf6aeabfc35~p1
```

Một cạnh trong `edges.jsonl` (rút gọn). Hai đầu là hai node của **cùng bản ghi `2344f939…`**:

```json
{"relation_type": "spouse_of",
 "source": {"node_id": "2344f939-49e1-4cdd-a907-28280ead1e8c~p2"},
 "target": {"node_id": "2344f939-49e1-4cdd-a907-28280ead1e8c~p1"},
 "attributes": {},
 "provenance": {"record_id": "2344f939-49e1-4cdd-a907-28280ead1e8c", "field": "attrs.description",
                "evidence": "Phạm Thu Hương (sinh ngày 14/6/1969, quê Hà Nội) là Phó Chủ tịch Hội đồng quản trị Tập đoàn Vingroup, đồng thời là vợ của tỷ phú Phạm Nhật Vượng.",
                "method": "model", "confidence": 1.0}}
```

Tra `membership.jsonl`:

| Đầu cạnh | `person_id` | Người |
|---|---|---|
| `2344f939…~p2` | `05c2b0bc-0dc0-4665-af42-7535b86ab738~p1` | Phạm Nhật Vượng (46 node) |
| `2344f939…~p1` | `160d0ca6-2385-4d47-ac8b-9f61a7f1e7a2~p2` | Phạm Thu Hương (5 node) |

Trong graph, node Phạm Thu Hương có đúng hai quan hệ:

- `spouse_of` giữa `05c2b0bc…~p1` và `160d0ca6…~p2` (đối xứng, nên `source_id` là ID nhỏ hơn); bằng chứng ở bản ghi `2344f939…`.
- `sibling_of` với Phạm Thúy Hằng (`b0250582-dbc0-4637-be11-07f11cd1c41b~p1`); bằng chứng ở bản ghi `c5d2f345…`.

Cả 5 bản ghi đều thấy cùng hai quan hệ này vì chúng gắn vào **người**, không gắn vào từng node.

## 4. Sửa `src/graph/build.py`

### 4.1. Ba chỗ phải sửa

**a. `apply_batch` xóa nhầm node.** Code ở `949180d`:

```python
for node in batch["nodes"]:
    sources = set(node["source_ids"])
    for node_id in [i for i, old in new["nodes"].items() if sources & set(old["source_ids"])]:
        del new["nodes"][node_id]
    new["nodes"][node["node_id"]] = node
```

Một bản ghi có hai node người thì hai node có cùng `source_ids`: thêm node thứ hai xóa mất node thứ nhất. Thử trên 3 bản ghi (34 node, 28 cạnh): chỉ còn 3 node, cả 28 cạnh bị loại. Vòng lặp này cũng quét lại mọi node cho từng node, ước chừng 11 phút với 110.993 node. Sửa: gom `source_ids` của cả lô, xóa một lần, rồi thêm.

**b. `id_map` đang lấy khóa là `record_id`.** 5.991 bản ghi có nhiều dòng, nên dòng sau đè dòng trước. Khóa phải là (`record_id`, `node_id`); bảng record → node dùng `contract.ids.record_map`; cờ của bản ghi gộp từ mọi dòng.

**c. Chưa đọc `membership.jsonl`, `persons.jsonl`.** Nếu bỏ qua, mỗi lần xuất hiện thành một node (110.993 node thay vì 91.032) và quan hệ của một người bị chia ra nhiều node (230 người đang ở trường hợp này). Quy tắc đúng ở `docs/contract.md` 2.10:

1. Mỗi dòng `persons.jsonl` là một node `Person`; node thành viên không xuất riêng; `attributes` là `{"members": {node_id: attributes}}`.
2. Kiểm cạnh trên `node_id` **trước**, đổi sang `person_id` **sau**.
3. Đổi xong mà hai đầu là một người thì loại cạnh. (Dữ liệu hiện tại không có cạnh nào như vậy.)
4. Quan hệ đối xứng: sắp hai đầu **sau khi** đổi.
5. `membership.jsonl` và `persons.jsonl` trong một lô là bản đầy đủ, thay toàn bộ bản cũ. Thiếu một file hoặc không khớp nhau thì báo lỗi.

### 4.2. Đoạn sửa tham khảo

`docs/handoff/graph-query-build.diff` làm đủ ba chỗ trên. Đây là gợi ý, nhánh của bạn quyết định dùng hay viết lại.

```bash
git apply docs/handoff/graph-query-build.diff
```

Đã thử trên một bản sao của `949180d` ghép `contract/`, `ontology/` mới:

- áp được, không xung đột;
- 391 test trong `src/graph/tests` qua, trong đó 31 test cần Neo4j thật bị bỏ qua;
- nạp `fixtures` rồi `fixtures/update` bằng backend `memory` ra đúng `fixtures/update/graph.json`, 7/7 kịch bản đạt;
- nạp `out/` ra đúng các số ở mục 7.

**Chưa thử trên Neo4j.** Thời gian `sync_graph` với khoảng 91 nghìn node chưa đo. Node người gom nhiều có `attributes` lớn (lớn nhất khoảng 46 KB, 65 node thành viên); `graph.json` khoảng 100 MB.

Database hoặc file trạng thái đã nạp bằng code cũ phải nạp lại bằng `--reset` (khóa của `id_map` đã đổi).

## 5. Phần hỏi đáp và giao diện

### 5.1. Quan hệ có trong dữ liệu

16 loại `Person` → `Person`, định nghĩa đầy đủ và ràng buộc ở `ontology/relation_types.yaml`. **Chiều đọc là `source` → `target`**; hỏi ngược thì dùng `^`.

| Quan hệ | Nghĩa | Đối xứng | Đọc ngược | Số cạnh |
|---|---|---|---|---:|
| `parent_of` | source là cha hoặc mẹ của target | không | con của | 276 |
| `superior_of` | source là vua, chỉ huy, cấp trên, quản lý của target | không | phục vụ dưới quyền | 248 |
| `collaborates_with` | cùng làm một hoạt động hay tác phẩm | có | | 156 |
| `same_group_as` | cùng một nhóm, đội, hoặc danh xưng tập thể được nêu tên | có | | 139 |
| `spouse_of` | vợ chồng | có | | 134 |
| `sibling_of` | anh chị em | có | | 98 |
| `portrays` | source đóng vai nhân vật target | không | được đóng bởi | 81 |
| `mentor_of` | source dạy, huấn luyện, truyền nghề cho target | không | học trò của | 67 |
| `performs_work_of` | source hát, diễn, phổ nhạc, viết tặng gắn với tác phẩm hoặc con người target | không | được thể hiện bởi | 50 |
| `co_involved_with` | cùng dính tới một vụ việc được nêu rõ | có | | 39 |
| `confronts` | source đánh bại, giết, ám sát, tranh tài với target | không | bị đối đầu bởi | 35 |
| `relative_of` | họ hàng khác; source là bề trên | không | họ hàng bề dưới của | 34 |
| `successor_of` | source kế vị, kế nhiệm target | không | tiền nhiệm của | 21 |
| `friend_of` | bạn bè, bạn học, kết nghĩa | có | | 13 |
| `partner_of` | người yêu, cặp đôi chưa nói là vợ chồng | có | | 8 |
| `business_partner_of` | cùng sáng lập, đầu tư, làm ăn | có | | 4 |

Trong `src/graph/nl.py`, `RELATION_LABELS`, `NOUNS`, `VERBS` mới biết `spouse_of` trong 16 loại này. Với 15 loại còn lại: giao diện hiện tên máy (`parent_of`), bộ luật không hiểu câu hỏi ("con của…", "anh chị em của…"); chế độ LLM lấy nghĩa từ trường `meaning` của ontology.

### 5.2. Những thứ dữ liệu này **không** có

- **7 quan hệ ví dụ của `docs/brief.md`** (`works_for`, `owns`, …) có 0 cạnh; không có node `Company`, `Event`, `Project`. Cả 7 kịch bản `supported` (Q01–Q07) dùng chúng: chạy đạt trên `fixtures/`, trả rỗng trên `out/`. Muốn có kịch bản chạy trên dữ liệu thật thì cần viết thêm trên quan hệ giữa người.
- **Thuộc tính cạnh.** Cạnh người – người trong `out/` có `attributes` rỗng, nên lọc theo chức vụ, vị trí không có gì để lọc; `relative_of` không nói là họ hàng kiểu gì. Cạnh người – tổ chức (`works_for`, `member_of`, `owns`, ở lần chạy nhiều loại node như `out/multi-update/`) có `role`, `start_date`, `end_date`, mỗi khóa có thể `null`; code đọc `attributes` không được giả định nó rỗng hoặc đủ giá trị. Trong `out/multi-update/` (08/12): 6.571 cạnh loại này, 5.007 có `role`, 455 có `start_date`, 337 có `end_date`; `role` chép nguyên chữ trong câu nên cùng một chức vụ có nhiều cách viết.
- **Thuộc tính tuổi, năm sinh.** Node không có khóa nào như vậy. `attributes` của node người chỉ có `members`.
- **Tên duy nhất.** 11.577 người dùng chung 4.632 tên. Giữ cách hiện tại (nhiều ứng viên thì để người dùng chọn). Để phân biệt, mỗi phần tử của `attributes.members` có `record.canonical_name`, `record.path`.
- **Gợi ý gộp.** `suggestions.jsonl` là cặp chưa chắc; đừng gộp.
- **Câu bằng chứng luôn đủ hai tên.** 709 trong 1.403 câu chỉ nêu một tên (người kia là chủ đề của dòng hoặc được gọi bằng đại từ). Khi hiện bằng chứng nên hiện cả bản ghi chứa nó (`provenance.record_id`).

## 6. Độ tin cậy của dữ liệu

Chưa có nhãn người. Số dưới đây do một mô hình ngôn ngữ chấm trên mẫu, nên chỉ để tham khảo.

| Phần | Kết quả | Chi tiết |
|---|---|---|
| Cạnh (80 cạnh mẫu) | 85–87,5% cặp đúng là có quan hệ; đúng cả loại và chiều 82,5–83,8%. `superior_of` yếu nhất (7/14) | `docs/reports/relation.md` |
| Độ phủ quan hệ | Ước chừng chỉ bắt được 42–51% số cặp có quan hệ. Không có cạnh **không** có nghĩa là không có quan hệ | cùng file |
| Gom người (96 cặp đã gộp) | Đúng 87,8% (đọc lại: 91,1%). Gộp sai làm quan hệ của hai người dồn vào một node | `docs/reports/grouping-person.md` mục 6 |

## 7. Kiểm sau khi sửa

```bash
python3 -m unittest discover -s src/graph/tests -t .
python3 -m src.graph load --backend memory --in out --ontology ontology --reset
python3 -m src.graph export --backend memory --ontology ontology
python3 -m src.graph find --backend memory --ontology ontology "Phạm Thu Hương"
```

Kết quả mong đợi khi nạp `out/`:

| Số đo | Giá trị |
|---|---:|
| Node trong graph | 91.032 (29.905 `Person`, 61.127 `Other`) |
| Node ngoài (`external`) | 0 |
| Quan hệ | 1.403, mỗi quan hệ một bằng chứng, số theo loại như bảng 5.1 |
| Cạnh bị loại | 0 |
| Người có ít nhất một quan hệ | 1.858 |
| `find "Phạm Thu Hương"` | một ứng viên, 2 quan hệ: `spouse_of` Phạm Nhật Vượng, `sibling_of` Phạm Thúy Hằng |

| Thấy | Thường là do |
|---|---|
| Rất ít node, cạnh bị loại hàng loạt | `apply_batch` còn xóa từng node (4.1a) |
| 110.993 node | chưa đọc `membership.jsonl`, `persons.jsonl` (4.1c) |
| Quan hệ đối xứng có `source_id` lớn hơn `target_id` | sắp hai đầu trước khi đổi sang `person_id` |
| `contract.check` báo hàng chục nghìn lỗi ở `graph.json` | đã biết, chưa sửa phía `contract/` (mục 8) |

Nên thêm test cho các ca sau (`fixtures/` chưa có người đã gom nên không bắt được):

1. Bản ghi có hai node người: nạp xong còn đủ cả hai.
2. Hai người, mỗi người có node ở hai bản ghi, mỗi bản ghi một cạnh đối xứng giữa họ, thứ tự đầu cạnh ngược nhau: ra một quan hệ, hai bằng chứng.
3. Cạnh giữa hai node cùng một người: bị loại, có lý do.
4. Nạp lô chỉ có bản gom mới: graph theo bản gom mới, không cần nạp lại cạnh.
5. Thiếu `persons.jsonl`, hoặc hai file không khớp: báo lỗi, không nạp.
6. `fixtures/` cho kết quả như cũ.

## 8. Phần chưa xong ở phía dữ liệu

- `contract.check` chưa hiểu `graph.json` có người đã gom (`docs/contract.md` 2.11), nên lệnh kiểm trước khi merge của nhánh bạn (`docs/contract.md` mục 3) chưa thể đạt với `out/graph.json`.
- Thay đổi `contract/`, `docs/contract.md` chưa qua PR vào `main`.
- `fixtures/` chưa có `membership.jsonl`, `persons.jsonl`; hai file này và `suggestions.jsonl` chưa có schema.
- Chưa có lệnh `entity link`, nên chưa có `mention_map.jsonl`.

## 9. Thêm tổ chức và địa điểm (nhánh `spike/multi-type`, chưa vào `main`)

Phần này **chưa nằm** trong các mục trên. Nhánh `spike/multi-type` (từ `feat/relation`) thêm hai loại node và cạnh mới; khi nhánh vào `main`, loader cần làm tương tự mục 4 cho hai loại này. Số đo và kết quả: `docs/reports/multi-type.md`.

| Thay đổi | Cụ thể |
|---|---|
| Loại node | `Organization` (`<record_id>~o<số>`) và `Location` (`<record_id>~l<số>`), cạnh `Person` (`~p`) và `Other` |
| File gom | mỗi loại một bộ bốn file, tên ở `docs/contract.md` mục 2.4 ("Tổ chức và địa điểm đã gom"); khóa `organization_id`, `location_id`; `Location` được gom bằng mô hình đã qua cổng đo. **`Organization` không được gom**: người dùng bỏ gom sau khi Codex chấm cặp gộp trên data thật chỉ đúng 57,5% (mục 3.1 và 4.5 của báo cáo). Bốn file của tổ chức vẫn có, nhưng mỗi node là một tổ chức (`organization_id` bằng `node_id`, `grouping_summary.organization.json` ghi `merged: false`). Đó là `out/multi`; trong **`out/multi-update` tổ chức đã được gom** (08/12, xem dưới bảng) |
| Cạnh mới | người → địa điểm `born_in`, `lives_in`; địa điểm → địa điểm và tổ chức → địa điểm `located_in`; người → tổ chức `works_for`, `owns`, `member_of`; tổ chức → tổ chức `subsidiary_of`, `collaborates_with` (cạnh `collaborates_with` giữa người cũng có). Trên `out/multi`: 16.974 cạnh, trong đó 11.384 cạnh có tổ chức (người – tổ chức 7.884, tổ chức – tổ chức 623, tổ chức – địa điểm 2.877). Codex chấm (nhãn máy) trên lần chạy đầu, khi tổ chức còn gom: cạnh người – tổ chức đúng 97,5%, tổ chức – tổ chức 90,0%, tổ chức – địa điểm 95,0%; 4.459 cạnh của lần chạy sau (tổ chức tách riêng) chưa chấm; nhưng tổ chức – địa điểm **chỉ bắt được khoảng 5%** cặp có quan hệ (nên thiếu cạnh là bình thường), người – địa điểm đúng 65% (84% nếu “quê ở X” tính là sinh ra). `ontology/relation_types.yaml` thêm các loại này và cho vài loại cũ nhận cả tổ chức |
| Đầu cạnh | vẫn `{"node_id": …}`; đổi sang mã nhóm bằng `membership.<loại>.jsonl` của loại đầu cạnh, rồi mới kiểm hai đầu có cùng nhóm không (như bước 3–4 của mục 4.2) |

Điều cần biết khi dựng graph và truy vấn:

- **Một địa điểm có thể nằm ở nhiều nhóm.** Trên `out/multi` mô hình gom địa điểm ít gộp ("Việt Nam" nằm ở 2.915 nhóm). `out/multi-update` đã dạy lại (08/12): 10.683 nhóm, "Việt Nam" còn 674 nhóm với 85% node chung một nhóm; vài tỉnh vẫn vỡ nhiều (Vĩnh Phúc, Thái Bình), tên viết khác chưa nối ("VN" với "Việt Nam", "Sài Gòn" với "TP.HCM"). Ở cả hai bản, hỏi theo tên vẫn phải lấy hợp mọi nhóm cùng tên; đừng coi `location_id` là duy nhất cho một nơi. Chi tiết: `docs/reports/grouping-location.md`.
- **`out/multi-update`: tổ chức đã gom** (42.771 node thành 32.581 tổ chức; `docs/reports/grouping-organization.md`). Đổi đầu cạnh sang `organization_id` bằng `membership.organization.jsonl`. Gom chưa trọn: một tổ chức thật vẫn có thể là nhiều nhóm ("VTV" và "Đài Truyền hình Việt Nam"), và có chỗ nối nhầm ("Quốc hội Việt Nam Cộng hòa" nằm trong "Quốc hội Việt Nam"). `edges.jsonl` ở đó đã chạy lại theo cách gom tổ chức và địa điểm hiện tại: 14.712 cạnh, mỗi cặp thực thể một cạnh (một câu bằng chứng, lấy từ dòng nêu hai bên gần nhau nhất). Dùng ontology ở `out/multi-update/ontology/`. Nạp đúng thì được 101.274 node (29.905 người, 32.581 tổ chức, 10.683 địa điểm, 28.105 `Other`) và 14.712 quan hệ.
- **`out/multi`: tổ chức chưa được gom, một tổ chức thật có thể là nhiều node.** Mỗi lần nhắc ở mỗi bản ghi là một node ("Bộ Giáo dục và Đào tạo" có 86 node cùng tên). Hỏi theo tên thì lấy hợp mọi node cùng tên (tên trùng là khóa tốt nhất ở đây; viết khác nhau như "ĐH FPT" và "Trường Đại học FPT" vẫn là node khác nhau). Cạnh người – tổ chức lặp theo từng bản ghi: cùng một người và cùng một tổ chức ở hai bản ghi là hai cạnh tới hai node tổ chức. Lý do không gom: Codex chấm cặp gộp của mô hình trên data thật chỉ đúng 57,5% (cặp gộp tên khác nhau khoảng 38%), nên người dùng bỏ gom; có thể gom lại sau khi dạy lại mô hình.
- Một số nhóm địa điểm gộp nhầm hai đơn vị hành chính cùng tên trong một bản ghi (thị trấn X với huyện X). Tỉ lệ ở mục 4 của báo cáo; cạnh `located_in` giữa hai đơn vị đó mất vì hai đầu cùng một nhóm.
- Mọi con số đúng/sai trong báo cáo là máy chấm máy (Codex, Claude đọc lại), **không có nhãn người**.
