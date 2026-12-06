# Thiết kế: tách, gom và tìm quan hệ cho nhiều loại node (Person, Organization, Location)

Ngày: 06/12/2026. Trạng thái: **chủ repo đã duyệt hướng** ("triển khai cho tôi", 06/12/2026) sau khi xem kết quả thử ở `spikes/multitype/`. Chỗ ghi **[đề xuất]** là người viết tự chọn. Nhánh làm việc: `spike/multi-type` (từ `feat/relation`). Chưa commit.

## 1. Mục đích

Ba luồng hiện chỉ làm cho người: tách node (`src/entity`), gom node (`src/entity/grouping`), tìm quan hệ (`src/relation`). Chủ repo muốn:

- giao diện Streamlit **chọn loại node** cho việc tách và việc gom;
- quan hệ giữa nhiều cặp loại, **dưới 2 USD cho 1 triệu node**; chủ repo đã nhận chi phí của cả **6 cặp** (người, tổ chức, địa điểm), khoảng 3,45 USD cho 1 triệu node, khoảng 0,55 USD trên data này;
- không thêm luật tay nặng ở cả ba bước; chỉnh các phương pháp đang có, không thay.

## 2. Đã quyết

| Việc | Quyết định |
|---|---|
| Loại node mới | `Organization`, `Location`. Event, Project để sau (chỉ GLiNER zero-shot, nhiễu) |
| Cách tách | Giữ NlpHUST. Một lần chạy cho cả ba nhãn (`PERSON`, `ORGANIZATION`, `LOCATION`); GLiNER và bản kết hợp vẫn chỉ cho người |
| Cách gom | Giữ bộ mã hóa đánh dấu tên, tinh chỉnh contrastive; **mỗi loại một mô hình** dạy trên liên kết Wikipedia của đúng loại đó. Mô hình người không dùng được cho loại khác (đã đo: gộp 85 trường cùng tên thành một) |
| Chia dữ liệu dạy/kiểm | **Không để lẫn** (mục 5). Áp cho mọi loại mới; bản người cũ giữ nguyên, chỉ báo lại |
| Quan hệ | Giữ ba bước (model trên máy → Jev có/không → Jev chọn loại); mỗi cặp loại một **hồ sơ** (nhãn model trên máy, câu quy tắc, danh sách đáp án). Ngưỡng 0,5 / 0,8 / 0,9 giữ nguyên, **chưa kiểm chứng** cho cặp mới |

## 3. Loại node và mã

| Loại | Mã trong node_id | Nhãn NlpHUST | File kết quả gom |
|---|---|---|---|
| `Person` | `~p<n>` | `PERSON` | `persons.jsonl`, `membership.jsonl`, `suggestions.jsonl`, `grouping_summary.json` (giữ nguyên) |
| `Organization` | `~o<n>` | `ORGANIZATION` | `organizations.jsonl`, `membership.organization.jsonl`, `suggestions.organization.jsonl`, `grouping_summary.organization.json` |
| `Location` | `~l<n>` | `LOCATION` | như trên, với `location` |

Khóa nhóm trong các file là `person_id`, `organization_id`, `location_id`. Đăng ký loại ở `src/entity/kinds.py` (một nguồn); `contract/ids.py` chỉ cần biết ba chữ `pol`.

## 4. Dựng node

- Mỗi loại được chọn: mỗi chuỗi tên (chuẩn hóa) trong một bản ghi là một node của loại đó, đánh số riêng từng loại theo thứ tự xuất hiện. Chọn riêng Person thì kết quả **giống hệt từng byte** bản hiện tại.
- **Luật duy nhất cho Organization và Location (tên kèm chú thích)**: nếu tên đứng trong tên dòng (`canonical_name`) và ngay sau nó là một cụm trong ngoặc, **tên node** là tên kèm cụm đó, ví dụ "Trường THCS Tân Hà (Lâm Hà, Lâm Đồng)". Vị trí tô (mention) vẫn chỉ là tên. Hệ quả: node chỉ có tên dòng (tên bằng tên dòng, không câu mô tả, không node cùng loại khác trên dòng) thuộc trạng thái `name_only`, **không đem so**, nên 85 trường "THCS Nguyễn Trãi" ở các tỉnh khác nhau không bị gộp. Wikipedia không dạy được ca này (52 nhóm cùng tên, 0 nhóm trường trùng). Cái giá: hai bản ghi cùng một trường mà chỉ có tên dòng sẽ không được gộp.
- **Node chủ của bản ghi** [đề xuất]: giữ luật người như cũ (người trong tên dòng: 0 → `Other`; 1 → node đó; từ 2 → không có chủ). Chỉ khi tên dòng **không có người nào**, các loại khác tham gia: không có node nào trong tên → `Other`; đúng một → node đó là chủ; từ hai trở lên → `Other` là chủ.
- Tên không đủ giống tên (danh xưng, đại từ) chỉ lọc cho Person như cũ.

## 5. Chia dữ liệu dạy và đo không lẫn

Lần gom người trước chia theo **trang được nhắc** nên cùng một đoạn Wikipedia nhắc hai người ở hai tập khác nhau: **30,2% node kiểm thử dùng chung câu với tập dạy, 45,3% chung đoạn, 82,0% chung bài**. Với loại mới:

1. Mỗi trang đích (thực thể) vào một tập theo băm tên trang, bỏ phần trong ngoặc (như cũ, để các trang cùng tên ở chung một tập).
2. Mỗi **bài nguồn** cũng vào một tập theo băm tên bài.
3. Chỉ giữ node có tập của thực thể **bằng** tập của bài nguồn. Từ đó hai tập khác nhau không có chung thực thể, bài, đoạn hay câu.
4. Lệnh dựng dữ liệu **tự kiểm** và ghi vào `summary.json`: số node kiểm thử/kiểm định chung câu, đoạn, bài, thực thể với tập dạy; **khác 0 thì lệnh báo lỗi và không ghi dữ liệu**.

Hệ quả: còn khoảng 2/3 số node so với chia cũ; báo cáo nêu số trước và sau.

Chọn trang theo loại: lấy hộp thông tin (infobox) đầu tiên của bài; bài thuộc loại khi tên hộp nằm trong danh sách `src/entity/grouping/kind_templates.json` (khai tên hộp, không phải luật trên data của ta). Lấy 20% trang theo băm, tối đa 30 lần nhắc mỗi trang.

## 6. Gom

- Giữ nguyên: bộ mã hóa, ứng viên (hàng xóm gần nhất, cùng dòng, cùng tên), gom average linkage, cổng chất lượng (độ đúng cặp ≥ 95%, mô hình tinh chỉnh chỉ dùng khi hơn mốc tên trùng ≥ 10 điểm độ phủ; trạng thái `name_only`/`test_record` không đem so).
- Đổi: loại truyền vào mọi bước (`inputs.items`, `run.group`, `train`, `evaluate`, lệnh CLI, trang giao diện). Với loại mới tắt hai biến thể chỉ có nghĩa với người (`shorten`, `honorific`) khi dạy; không có "vai" nên số đo vai là `None`.
- Mô hình và báo cáo đo: Person ở chỗ cũ; loại khác ở `out/entity/grouping-<noun>/{model,eval.json,preview}`; dữ liệu Wikipedia ở `data/wiki-<noun>`.

## 7. Quan hệ

- `--types` (mặc định chỉ Person → kết quả và cache **y hệt** bản hiện tại). Cặp ứng viên: hai thực thể đã gom, khác nhau, cùng có node trên một dòng, cả hai loại đều được chọn; cặp hai loại thì A là loại đứng trước theo thứ tự Person, Organization, Location.
- Hồ sơ theo cặp loại (chữ tiếng Việt, đáp án có chiều A/B):

| Cặp (A, B) | Loại quan hệ |
|---|---|
| Person, Person | 16 loại như cũ |
| Person, Organization | `works_for`, `owns`, `member_of` |
| Person, Location | `born_in`, `lives_in` |
| Organization, Organization | `subsidiary_of`, `collaborates_with` |
| Organization, Location | `located_in` |
| Location, Location | `located_in` |

- Ontology: thêm `Organization`, `Location` vào `node_types.yaml`; thêm quan hệ `member_of`, `born_in`, `lives_in`, `located_in`; mở `types` của `works_for`, `owns`, `subsidiary_of`, `collaborates_with` cho `Organization`. `role`, `start_date`, `end_date` vẫn chưa trích (README relation ghi sẽ làm sau).
- Giá: ước tính từng hồ sơ theo số đáp án; số thật ghi trong `summary.json`.

## 8. Giao diện

- Trang "Tìm người" thành tìm node: chọn **loại node** (nhiều lựa chọn) trước khi chạy; kết quả có bảng từng loại.
- Trang "Gom người": chọn **một loại**; đường dẫn mô hình, báo cáo, bản xem trước và file kết quả theo loại.
- Trang "Quan hệ": lọc theo cặp loại, hiện loại của hai đầu. Vẫn chỉ đọc (Jev chạy ở dòng lệnh vì tốn tiền).
- Hai trang "So sánh hai model" và "Gán nhãn" vẫn chỉ cho người (so NlpHUST với GLiNER); trang "Chấm cặp" giữ cho người.

## 9. Không làm / để sau

- Không dạy lại mô hình gom người (vẫn lẫn tập). Có thể làm bằng cùng lệnh dựng dữ liệu với tùy chọn chia sạch; chờ chủ repo yêu cầu.
- Event, Project; GLiNER cho loại khác ngoài người.
- Nhãn người cho loại mới: chưa có. Số đo của loại mới do Wikipedia (có chia sạch) và máy chấm (Codex, có đọc lại), ghi rõ là nhãn máy.
- Dữ liệu gửi ra ngoài: đoạn văn và hai tên của các cặp qua bước lọc trên máy gửi Jev (như cũ); mẫu để Codex chấm gửi tới dịch vụ của Codex. Cả hai ghi trong báo cáo.

## 10. Phương án đã cân nhắc

| Phương án | Vì sao không chọn |
|---|---|
| Một mô hình gom chung cho mọi loại | Chưa đo; mô hình người đã không chuyển được. Mỗi loại một mô hình tốn 5–10 phút dạy, rẻ |
| Gom bằng luật tên (trùng tên là gộp) | Chủ repo không chấp nhận luật nặng; đo cho thấy mô hình hơn mốc tên trùng ở ORG (76,9% so với 62,4% độ phủ) và LOC (92,8% so với 81,1%) |
| Thêm loại bằng GLiNER zero-shot | Nhiễu, chậm hơn; NlpHUST đã có sẵn ba nhãn |
