# Loại node của `feat/entity`

Node người được tách ra từ `canonical_name` và mô tả: **mỗi người được nhắc là một node `Person`** mang đúng cụm tên của họ. Số liệu từ build ngày 04/12/2026 theo model NlpHUST. **Mọi node đang `tentative`** và **chưa gộp người trùng**.

## Hai loại

| Loại | Nghĩa | Số node |
|---|---|--:|
| `Person` | Một tên người tìm được trong tên hoặc mô tả của một bản ghi | 63.388 |
| `Other` | Bản ghi mà `canonical_name` không có người; chưa phân loại | 62.950 |

63.388 node người chỉ có khoảng 25.760 tên khác nhau (sau khi bỏ chức danh và chữ hoa): cùng một người xuất hiện ở nhiều bản ghi vẫn là nhiều node cho tới khi có bước gộp.

Bảng trên và ví dụ dưới theo NlpHUST. Bản **kết hợp** (`build --model combined`) có 73.710 node `Person` và 57.743 node `Other`; `out/` theo bản nào xem `out/entity/summary.json`.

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
| `name` | đúng cụm tên model tách ra, bỏ dấu câu hai đầu | tên bản ghi (bỏ ghi chú nếu cờ `name_noise`) |
| `aliases` | `aliases`, `attrs.aka` của bản ghi, chỉ ở người duy nhất trong tên; bản kết hợp thêm cách viết của model kia | `aliases`, `attrs.aka`, tên gốc nếu khác |
| `attributes.extracted_by` | `nlphust`, `gliner` hoặc `combined` | như bên trái |
| `attributes.found_by` | chỉ bản kết hợp: model nào thấy; mỗi mention có `by` | không có |
| `attributes.mentions` | mọi chỗ gặp tên trong bản ghi: `field`, `text`, `start`, `end`, `score` | không có |
| `attributes.record` | metadata của bản ghi (`canonical_name`, `path`, `dang`, …, trừ mô tả) | như bên trái |
| `attributes.type_status` | `tentative` | `tentative` |

## Ví dụ từ output

| Loại | `name` | `node_id` | Tìm thấy ở | Bản ghi |
|---|---|---|---|---|
| `Person` | Vũ Phạm Hàm | `0001bb3a-91f9-4e92-b1cc-3e71e56c79be~p1` | tên | "Vũ Phạm Hàm - tam nguyên cuối cùng" |
| `Person` | Nguyễn Bình An | `00046591-7e4a-43c4-8127-bbbbbd71ac90~p1` | tên | "Nguyễn Bình An - VĐV bóng bàn Paralympic xe lăn" |
| `Person` | Trấn Thành | `d4cba9ec-b62c-4759-b101-4dc9a5dc6707~p1` | tên | "Đám cưới Trấn Thành và Hari Won" |
| `Person` | Hari Won | `d4cba9ec-b62c-4759-b101-4dc9a5dc6707~p2` | tên | cùng bản ghi trên |
| `Person` | Vũ Xuân Nghìn | `00087cbf-7f33-4a09-9c4a-55da37513ba2~p1` | mô tả | "Trường THPT Cát Bà (Hải Phòng)" |
| `Other` | Áo hầu giá Mẫu Thượng Ngàn (áo xanh) | `00017fc1-ae64-407b-8be2-e70a14722775` | | |
| `Other` | Vụ án Việt Á điều tra kit test COVID 2022 | `000226a9-924e-4c51-9831-d20b6f624e0a` | | |
| `Other` | Trường Tiểu Học Định Bình (Yên Định, Thanh Hóa) | `000236f3-8f20-4dfd-b36f-c4fb289c229f` | | |

Node người còn lẫn lỗi của model; xem [báo cáo](../report/entity.md).
