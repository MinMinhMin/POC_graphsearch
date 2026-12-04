# Báo cáo `feat/entity`: tách node người

Ngày 04/12/2026. Chỉ số máy đọc: `out/reports/entity.json`. Cách chạy: [src/entity/README.md](../../src/entity/README.md). Thiết kế: [tách node người từ văn bản](../superpowers/specs/2026-12-04-person-entity-design.md).

## Kết luận

- Luồng tách **từng người** trong `canonical_name` và mô tả thành node. `out/` đang theo NlpHUST: **63.388 node `Person`** và 62.950 node `Other`.
- `contract.check` trên `out/`, `out/models/gliner/` và `ontology/`: 0 lỗi, 0 cảnh báo. Build lại giống hệt từng byte.
- **Độ đúng chưa đo.** Bộ 400 bản ghi (`eval/entity/person_gold.json`: 300 ngẫu nhiên, 100 bản ghi hai model khác nhau) chờ người gán tên.
- Chưa gộp người trùng, chưa có luật phân loại, chưa dùng LLM.

## Hai model trên toàn data

RTX 4050 Laptop 6 GB. Mỗi model một tiến trình, đọc 127.666 đoạn văn khác nhau (tên bản ghi và từng câu mô tả).

| | NlpHUST | GLiNER |
|---|--:|--:|
| Node `Person` | 63.388 | 64.803 |
| Node `Other` | 62.950 | 64.405 |
| Bản ghi có người | 48.848 | 51.698 |
| Bản ghi có từ 2 node người | 8.541 | 8.173 |
| Tên bản ghi có từ 2 người | 2.655 | 1.141 |
| Node người chỉ thấy trong mô tả | 12.231 | 16.698 |
| Thời gian chạy model | 156 s | 632 s |
| VRAM đỉnh (lô 32 / 8) | 1.470 MB | 3.400 MB |
| RAM đỉnh | 1.728 MB | 3.615 MB |
| VRAM sau khi tiến trình thoát | 12 MB | 12 MB |
| Giấy phép | trang model không ghi | Apache-2.0 |

## Hai model khác nhau ở đâu

Theo bản ghi: giống hệt 35.626; cùng người nhưng viết khác 3.021 (thường GLiNER giữ danh xưng: "Bà Trần Thị Mai" so với "Trần Thị Mai"); khác người 16.988; cả hai không thấy ai 55.700.

## Bản kết hợp

Thêm theo yêu cầu chủ repo: gộp người của hai model trong từng bản ghi (luật ở [README](../../src/entity/README.md#bản-kết-hợp)).

| | Số node |
|---|--:|
| Node `Person` | 73.710 |
| — cả hai model thấy | 53.384 |
| — chỉ NlpHUST | 9.446 |
| — chỉ GLiNER | 10.880 |
| Node `Other` | 57.743 |

- Hợp hai model tìm thêm người, nhưng **mang theo lỗi của cả hai**. Phần chỉ GLiNER thấy có hơn nửa trông như vai trò chung ("Phụ nữ", "Học sinh"); `--drop-gliner-roles` bỏ 6.277 cụm như vậy, còn 67.433 node người và 61.229 node `Other`. Bộ lọc dựa vào chữ hoa nên còn sót ("Bố", "Bà Hội Trưởng Phụ Nữ") và có thể bỏ nhầm.
- 121 chỗ đoạn dài chứa hai tên bị bỏ để giữ hai tên. Đúng với cặp đôi ("Đỗ Mỹ Linh Đỗ Vinh Quang"), nhưng một người cũng có thể thành hai node ("Trung Túc Vương" và "Lê Lai", "Jean-Baptiste Petrus" và "Trương Vĩnh Ký").
- So với riêng NlpHUST: 935 tên không còn làm tên node, trong đó 862 nằm trong `aliases` của node khác và 73 bị tách theo luật trên.
- 33 chỗ NlpHUST cắt cụt đuôi tên mà GLiNER lấy đủ ("Phạm Xuân" / "Phạm Xuân Ẩn"): tên node theo NlpHUST, bản dài nằm trong `aliases`.
- Một số `aliases` do gộp chồng đoạn không phải tên người ("Gia đình NSND Hồng Vân"); bước gộp sau không nên tin hẳn `aliases`.
- `contract.check` trên `out/models/combined/`: 0 lỗi; build lại giống từng byte. **Độ đúng chưa đo.**

## Chỗ sai thấy khi đọc ví dụ

| Model | Sai kiểu | Ví dụ |
|---|---|---|
| GLiNER | coi đại từ trong mô tả là người | "Ông", "ông", "cô"; đã loại ở bước build, bớt khoảng 9.000 node |
| GLiNER | coi vai trò chung là người, khá nhiều | "Khách du lịch", "Em bé sơ sinh", "Tổng Bí thư", "Nữ công nhân", "Giảng viên cao cấp" |
| NlpHUST | nhận tên trong tên trường, công ty, trò chơi, dân tộc | "Trường Lê Lợi", "Thành Công Taxi", "Tốc Chiến", "Vân Kiều" |
| NlpHUST | mảnh tên một chữ, tên viết bằng chữ Hán thành node riêng | "Sơn", "黎察" (Lê Sát) |

Cả hai không nối đại từ về đúng người, và tên thật, hiệu, nghệ danh của một người thành các node riêng.

## Hạn chế

- Chưa có nhãn, nên chưa biết model nào tách đúng hơn.
- Số node người không phải số người: nhiều node trùng người, chờ bước gộp.
- Quan hệ giữa người với tổ chức, địa điểm chưa xử lý; phần đó vẫn là `Other`.
- 101 dòng đã kiểm tay trong `record_flags.csv` chưa được dùng để quyết định.
- NlpHUST không ghi giấy phép; cần người quyết trước khi bàn giao.
- 15 dòng sửa chữ Cyrillic trong `src/entity/name_fixes.csv` do agent soạn, chưa người soát.

## Việc tiếp theo

1. Gán 400 bản ghi ở trang "Gán nhãn", rồi `python3 -m src.entity score`: đo cả hai model và bản kết hợp.
2. Thiết kế bước gộp node người (chủ repo đang nghĩ hướng).
3. Sau khi chọn model: thêm luật lọc lỗi thấy ở trên, đo lại trên cùng bộ.
4. `feat/relation`: quan hệ giữa các node người; `feat/graph-query` thích nghi với `node_id` dạng `~p<số>`.

Output của hai bản trước nằm ở `out/entity/legacy-record-level/` và `out/entity/legacy-10-types/`.
