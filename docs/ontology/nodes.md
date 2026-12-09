# Loại node

Node được tách từ `canonical_name` và mô tả của bản ghi bằng NlpHUST; **mỗi lần một người, tổ chức hay địa điểm được nhắc là một node** mang đúng cụm tên. Phương pháp: [node-extraction.md](../methods/node-extraction.md) (người) và [multi-type.md](../methods/multi-type.md) (tổ chức, địa điểm). Máy đọc: `ontology/node_types.yaml`.

## Các loại

| Loại | Nghĩa | `node_id` | `out/` (chỉ người) | `out/multi-update` (ba loại) |
|---|---|---|--:|--:|
| `Person` | Một người tìm được trong tên hoặc mô tả của một bản ghi | `<record_id>~p<số>` | 49.866 | 49.866 |
| `Organization` | Một tổ chức có tên (công ty, trường, cơ quan, đội, đảng, báo…) | `<record_id>~o<số>` | | 42.771 |
| `Location` | Một địa điểm có tên (tỉnh, thành phố, xã, quốc gia, sông, núi…) | `<record_id>~l<số>` | | 67.794 |
| `Other` | Bản ghi mà không node nào đã tách đại diện được; chưa phân loại | `<record_id>` | 61.127 | 28.105 |

`entity build` mặc định chỉ tách `Person`; `--types Person Organization Location` tách cả ba loại. Số liệu: [node-extraction.md](../reports/node-extraction.md) (người, ngày 04–05/12/2026) và [multi-type.md](../reports/multi-type.md) (ba loại, ngày 07–08/12/2026). `out/` theo bản nào xem `out/entity/summary.json`.

49.866 node người chỉ có khoảng 25.760 tên khác nhau (sau khi bỏ chức danh và chữ hoa): cùng một người xuất hiện ở nhiều bản ghi vẫn là nhiều node cho tới khi gom ([grouping.md](../methods/grouping.md)). Gom không sửa node; nó ghi thêm bảng thành viên riêng.

## Dành cho bước quan hệ và graph

| Việc | Quy tắc ([contract.md](../contract.md) mục 2.4, 2.9) |
|---|---|
| `node_id` | node của bản ghi là `record_id`; node tách ra là `<record_id>~p<số>`, `~o<số>` hoặc `~l<số>` |
| `id_map.jsonl` | nhiều dòng một bản ghi; `role` là `subject` hoặc `mentioned` |
| Đầu quan hệ `{"record_id": …}` | trỏ tới `subject`. Bản ghi mà tên có từ hai người không có `subject`: ghi thẳng `node_id` |
| Quan hệ giữa hai node | nối hai `node_id` cùng đứng trong một bản ghi; bằng chứng nằm trong `attributes.mentions` (trường, câu, vị trí) |
| Đầu không thuộc loại nào đã tách (công ty, sự kiện…) | `Other` đứng được ở mọi đầu nhận ít nhất một loại khác `Person` |

Câu trong `mentions` đã chuẩn chữ (giải mã HTML, Unicode NFC, gộp khoảng trắng); `evidence` của cạnh phải trích nguyên văn từ trường gốc.

## Cấu trúc một node

| Trường | Node `Person`, `Organization`, `Location` | Node `Other` |
|---|---|---|
| `name` | cụm tên model tách ra, bỏ dấu câu hai đầu (tổ chức, địa điểm: kèm cụm trong ngoặc ngay sau tên ở tên dòng, ví dụ "Trường THCS Tân Hà (Lâm Hà, Lâm Đồng)") | tên bản ghi (bỏ ghi chú nếu cờ `name_noise`) |
| `aliases` | `aliases`, `attrs.aka` của bản ghi, chỉ ở node duy nhất trong tên | `aliases`, `attrs.aka`, tên gốc nếu khác |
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

Trong bản chỉ có người, bản ghi "Trường Tiểu Học Định Bình (Yên Định, Thanh Hóa)" là một node `Other`; khi tách cả ba loại, chính trường đó là node `Organization` của bản ghi và huyện, tỉnh là node `Location` được nhắc.

Node còn lẫn lỗi của model; xem [báo cáo](../reports/node-extraction.md#4-lỗi-thấy-trong-output-nlphust).
