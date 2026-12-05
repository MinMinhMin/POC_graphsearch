# Báo cáo `feat/entity`: tách node người

Ngày 04/12/2026. **Phương pháp chi tiết: [entity-method.md](entity-method.md).** Chỉ số máy đọc: `out/reports/entity.json`. Cách chạy: [src/entity/README.md](../../src/entity/README.md). Thiết kế: [tách node người từ văn bản](../superpowers/specs/2026-12-04-person-entity-design.md).

> **05/12/2026:** data đã bỏ 10.182 bản ghi chép (còn 101.153 bản ghi) và `out/` đã tách lại: **49.866 node `Person`**, 61.127 node `Other`. Các số dưới đây đo ngày 04/12/2026 trên data chưa lọc. Node của các bản ghi được giữ lại không đổi.

## Kết luận

- Luồng tách node người (trước bước gộp) **mặc định dùng NlpHUST**. `out/` theo luồng này: **63.388 node `Person`** và 62.950 node `Other`.
- `contract.check` trên `out/` và `ontology/`: 0 lỗi, 0 cảnh báo. Build lại giống hệt từng byte.
- LLM chấm mù 300 bản ghi ngẫu nhiên: 89% node người trỏ đúng người, tìm được 128 trên 131 người ([chi tiết](entity-llm-verify.md)). **Chưa có số đo theo nhãn người.**
- Chưa gộp người trùng, chưa có luật phân loại; LLM chỉ dùng để kiểm, không tạo node.

## Hai model trên toàn data

RTX 4050 Laptop 6 GB. Mỗi model một tiến trình, đọc 127.666 đoạn văn khác nhau.

| | NlpHUST (mặc định) | GLiNER |
|---|--:|--:|
| Node `Person` | 63.388 | 64.803 |
| Node `Other` | 62.950 | 64.405 |
| Bản ghi có người | 48.848 | 51.698 |
| Tên bản ghi có từ 2 người | 2.655 | 1.141 |
| Thời gian chạy model | 156 s | 632 s |
| VRAM đỉnh (lô 32 / 8) | 1.470 MB | 3.400 MB |
| RAM đỉnh | 1.728 MB | 3.615 MB |
| Giấy phép | **trang model không ghi** | Apache-2.0 |

Theo bản ghi: hai model giống hệt 35.626; cùng người nhưng viết khác 3.021; khác người 16.988; cả hai không thấy ai 55.700.

## Vì sao không dùng bản kết hợp

Đã thử hợp người của hai model trong từng bản ghi (73.710 node người; 67.433 khi lọc vai trò chung). Trên mẫu ngẫu nhiên, bản kết hợp không tìm thêm được người nào so với NlpHUST và thêm nhiều node không phải người (35 so với 11; bật lọc còn 16). Luật gộp còn lỗi: làm mất "Hari Won" trong một bản ghi, tách đôi tên nối gạch. Bản này vẫn chạy được để so (`build --model combined --no-publish`).

## Chỗ sai thấy trong output NlpHUST

| Sai kiểu | Ví dụ |
|---|---|
| Nhận tên trong tên trường, làng, công ty, dòng họ, trò chơi, dân tộc | "Trường Lê Lợi", "Đa Sỹ", "Thành Công Taxi", "Nguyễn Phúc tộc", "Tốc Chiến", "Vân Kiều" |
| Sai ranh giới | "Hoàng Luân Caster", "Hari Won Trấn Thành" |
| Mảnh tên một chữ | 4.249 node một chữ, gồm cả nghệ danh thật |
| Một người nhiều node trong một bản ghi (việc của bước gộp) | "Nguyễn Hoàng", "阮潢", "Nguyễn Thái Tổ" |
| Chữ Cyrillic giống Latin từ dữ liệu gốc | 9 node |

## Hạn chế

- Đáp án của LLM không phải nhãn người; `eval/entity/labels.jsonl` mà `TASK_SPLIT.md` yêu cầu chưa có.
- Số node người không phải số người: nhiều node trùng người, chờ bước gộp.
- Quan hệ giữa người với tổ chức, địa điểm chưa xử lý; phần đó vẫn là `Other`.
- 101 dòng đã kiểm tay trong `record_flags.csv` chưa được dùng để quyết định.
- NlpHUST không ghi giấy phép; cần người quyết trước khi bàn giao.
- 15 dòng sửa chữ Cyrillic trong `src/entity/name_fixes.csv` do agent soạn, chưa người soát; chỉ áp cho node `Other`.

## Việc tiếp theo

1. Thiết kế bước gộp node người (chủ repo đang nghĩ hướng).
2. Quyết về giấy phép NlpHUST.
3. Sửa các kiểu sai ở trên, đo lại trên cùng mẫu.
4. `feat/relation`: quan hệ giữa các node người; `feat/graph-query` thích nghi với `node_id` dạng `~p<số>`.

Output của hai bản trước nằm ở `out/entity/legacy-record-level/` và `out/entity/legacy-10-types/`.
