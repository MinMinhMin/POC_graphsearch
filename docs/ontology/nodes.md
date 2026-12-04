# Loại node của `feat/entity`

Mỗi bản ghi của `data/branch_B.jsonl` thành đúng một node. Số liệu từ build ngày 04/12/2026, quyết định theo model NlpHUST. **Mọi node đang `tentative`**: chưa có nhãn người nên độ đúng chưa đo.

## Hai loại

| Loại | Nghĩa | Số node |
|---|---|--:|
| `Person` | Nói về đúng một người cụ thể, có tên, kể cả chú thích ảnh | 40.852 |
| `Other` | Mọi thứ còn lại: **chưa phân loại**, sẽ chia sau | 70.483 |

`feat/relation`, `feat/graph-query`: khi kiểm cạnh, `Other` đứng được ở mọi đầu quan hệ nhận ít nhất một loại khác `Person` (ví dụ đích `Company` của `works_for`), không bao giờ đứng được ở đầu chỉ nhận `Person` ([TASK_SPLIT.md](../../TASK_SPLIT.md) mục 2.2).

## Cấu trúc một node

| Trường | Nghĩa |
|---|---|
| `node_id` | bằng `record_id` (chưa gộp trùng) |
| `node_type` | `Person` hoặc `Other` |
| `name` | tên đã chuẩn chữ; bản ghi cờ `name_noise` được bỏ ghi chú biên tập |
| `aliases` | tên gốc nếu khác `name`, `aliases`, `attrs.aka` |
| `source_ids` | một bản ghi |
| `attributes.type_status` | `tentative` |
| `attributes.decided_by` | cách kết luận: `nlphust`, `gliner`, `nli`, `majority`, `any`, `all` |
| `attributes.votes` | từng model đã chạy nói là người (`true`) hay không |

Chưa có thuộc tính riêng cho người (lĩnh vực, năm sinh): làm ở giai đoạn thêm luật.

## Ví dụ từ output

| Loại | Tên | `node_id` | Nhóm dữ liệu |
|---|---|---|---|
| `Person` | Trần Ngọc Đường | `00040807-d535-40c3-b2fc-bd60dbcc2730` | Người nổi tiếng & nhân vật công chúng |
| `Person` | Trần Thị Thủy (con liệt sĩ Gạc Ma) | `00928e00-5491-44dc-b469-c46024706b2b` | Quân sự, an ninh & bảo vệ trật tự |
| `Person` | Pô Pin Ea (chủ bến nước Ê Đê) | `1028fbec-9287-4495-917f-78029f6b13fc` | Chân dung & nhóm người |
| `Other` | Trường THPT Cát Bà (Hải Phòng) | `00087cbf-7f33-4a09-9c4a-55da37513ba2` | Học tập & Giáo dục |
| `Other` | Nhóm nhạc Ngũ Cung | `00174f5c-f4f8-415d-9aa4-293bae815883` | Người nổi tiếng & nhân vật công chúng |
| `Other` | Áo dài cô dâu màu đỏ thêu kim tuyến | `0031616d-1ba0-4d63-9872-26736391704f` | Trang phục & diện mạo |

`Other` còn lẫn người bị bỏ sót, và `Person` còn lẫn thứ không phải người; xem [báo cáo](../report/entity.md).
