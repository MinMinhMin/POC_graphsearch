# Loại node của `feat/entity`

Node người được tách ra từ `canonical_name` và mô tả: **mỗi người được nhắc là một node `Person`** mang đúng cụm tên của họ. Số liệu từ `out/` ngày 04/12/2026, theo luồng mặc định dùng **NlpHUST**, trước bước gộp. Phương pháp: [entity-method.md](../report/entity-method.md). **Mọi node đang `tentative`** và **chưa gộp người trùng**.

## Hai loại

| Loại | Nghĩa | Số node |
|---|---|--:|
| `Person` | Một người tìm được trong tên hoặc mô tả của một bản ghi | 49.866 |
| `Other` | Bản ghi mà không node nào đã tách đại diện được; chưa phân loại | 61.127 |

49.866 node người chỉ có khoảng 25.760 tên khác nhau (sau khi bỏ chức danh và chữ hoa): cùng một người xuất hiện ở nhiều bản ghi vẫn là nhiều node cho tới khi có bước gộp. `out/` theo bản nào xem `out/entity/summary.json`.

## Dành cho `feat/relation`, `feat/graph-query`

| Việc | Quy tắc ([TASK_SPLIT.md](../../TASK_SPLIT.md) mục 2.4, 2.9) |
|---|---|
| `node_id` | node của bản ghi là `record_id`; node người là `<record_id>~p<số>` |
| `id_map.jsonl` | nhiều dòng một bản ghi; `role` là `subject` hoặc `mentioned` |
| Đầu quan hệ `{"record_id": …}` | trỏ tới `subject`. Bản ghi mà tên có từ hai người không có `subject`: ghi thẳng `node_id` |
| Quan hệ giữa người với người | nối hai `node_id` người; bằng chứng nằm trong `attributes.mentions` (trường, câu, vị trí) |
| Đầu không phải người (công ty, trường…) | `Other` đứng được ở mọi đầu nhận ít nhất một loại khác `Person` |

Câu trong `mentions` đã chuẩn chữ (giải mã HTML, Unicode NFC, gộp khoảng trắng); `evidence` của cạnh phải trích nguyên văn từ trường gốc.

## Cấu trúc một node

| Trường | Node `Person` | Node `Other` |
|---|---|---|
| `name` | cụm tên model tách ra, bỏ dấu câu hai đầu | tên bản ghi (bỏ ghi chú nếu cờ `name_noise`) |
| `aliases` | `aliases`, `attrs.aka` của bản ghi, chỉ ở người duy nhất trong tên | `aliases`, `attrs.aka`, tên gốc nếu khác |
| `attributes.extracted_by` | `nlphust` (model mặc định) | như bên trái |
| `attributes.mentions` | mọi chỗ gặp tên trong bản ghi: `field`, `text`, `start`, `end`, `score` | không có |
| `attributes.record` | metadata của bản ghi (`canonical_name`, `path`, `dang`, …, trừ mô tả) | như bên trái |
| `attributes.type_status` | `tentative` | `tentative` |

## Ví dụ từ output

| Loại | `name` | `node_id` | Tìm thấy ở | Bản ghi |
|---|---|---|---|---|
| `Person` | Vũ Phạm Hàm | `0001bb3a-91f9-4e92-b1cc-3e71e56c79be~p1` | tên | "Vũ Phạm Hàm - tam nguyên cuối cùng" |
| `Person` | Nguyễn Bình An | `00046591-7e4a-43c4-8127-bbbbbd71ac90~p1` | tên | "Nguyễn Bình An - VĐV bóng bàn Paralympic xe lăn" |
| `Person` | Trấn Thành | `dbe3c733-b456-4fbb-9e6c-44c4195e866d~p1` | tên | "Đám cưới Trấn Thành và Hari Won" |
| `Person` | Hari Won | `dbe3c733-b456-4fbb-9e6c-44c4195e866d~p2` | tên | cùng bản ghi trên |
| `Person` | Vũ Xuân Nghìn | `00087cbf-7f33-4a09-9c4a-55da37513ba2~p1` | mô tả | "Trường THPT Cát Bà (Hải Phòng)" |
| `Other` | Áo hầu giá Mẫu Thượng Ngàn (áo xanh) | `676ec914-500c-4645-8d51-26bbd1b36e3f` | | |
| `Other` | Vụ án Việt Á điều tra kit test COVID 2022 | `000226a9-924e-4c51-9831-d20b6f624e0a` | | |
| `Other` | Trường Tiểu Học Định Bình (Yên Định, Thanh Hóa) | `000236f3-8f20-4dfd-b36f-c4fb289c229f` | | |

Node người còn lẫn lỗi của model; xem [báo cáo](../report/entity.md).
