# Báo cáo `feat/entity`: trích node người, giai đoạn chỉ model local

Ngày 04/12/2026. Chỉ số máy đọc: `out/reports/entity.json`. Cách chạy: [src/entity/README.md](../../src/entity/README.md). Thiết kế: [trích node người](../superpowers/specs/2026-12-04-person-node-design.md).

## Kết luận

- 111.335 bản ghi ra **40.852 `Person`** và 70.483 `Other`, kết luận theo NlpHUST. `contract.check` trên `out/` và `ontology/`: 0 lỗi, 0 cảnh báo. Build lại giống hệt từng byte.
- **Độ đúng chưa đo.** Bộ 400 bản ghi (`eval/entity/person_gold.json`: 300 ngẫu nhiên, 100 bản ghi các model bất đồng) đã rút và chờ người gán.
- Chưa dùng luật phân loại, chưa dùng LLM, chưa gộp trùng.

## Ba model trên toàn data

RTX 4050 Laptop 6 GB. Mỗi model một tiến trình; 101.141 văn bản khác nhau; cả ba mất khoảng 12 phút.

| Model | Bản ghi là người | Thời gian chạy | VRAM đỉnh | RAM đỉnh | VRAM sau khi thoát | Giấy phép |
|---|--:|--:|--:|--:|--:|---|
| NlpHUST (lô 32) | 40.852 | 127 s | 1.502 MB | 1.706 MB | 12 MB | trang model không ghi |
| GLiNER (lô 8) | 41.089 | 444 s | 3.816 MB | 3.594 MB | 12 MB | Apache-2.0 |
| mDeBERTa (lô 32) | 62.885 | 118 s | 1.870 MB | 2.085 MB | 12 MB | MIT |

Lượt chạy đầu dùng lô 64, 16, 64 có đỉnh VRAM 2.826, 5.602 (sát trần) và 3.922 MB. Hạ lô thì đỉnh giảm còn bảng trên, tốc độ gần như không đổi; số người của NlpHUST và GLiNER giữ nguyên, mDeBERTa lệch 10 bản ghi có điểm sát ngưỡng.

## Cách kết luận

| Cách | Bản ghi là người |
|---|--:|
| Chỉ NlpHUST (mặc định) | 40.852 |
| Chỉ GLiNER | 41.089 |
| Chỉ mDeBERTa | 62.885 |
| Ít nhất 2 trong 3 | 43.616 |
| Bất kỳ model nào | 65.011 |
| Cả 3 | 36.199 |

Số model cùng nói là người: không model nào 46.324, một 21.395, hai 7.417, cả ba 36.199. NlpHUST và GLiNER đồng ý ở 93,2% bản ghi; mDeBERTa chỉ đồng ý với hai model kia khoảng 77%.

## Theo nhóm dữ liệu

Tỉ lệ bản ghi được nói là người. Nhóm dữ liệu là nhãn nhập liệu, không phải đáp án.

| Nhóm cấp 1 | Bản ghi | NlpHUST | GLiNER | mDeBERTa |
|---|--:|--:|--:|--:|
| Người nổi tiếng & nhân vật công chúng | 44.946 | 84,9% | 80,2% | 93,7% |
| Học tập & Giáo dục | 27.501 | 0,1% | 0,6% | 7,7% |
| Quân sự, an ninh & bảo vệ trật tự | 4.712 | 47,6% | 45,9% | 79,0% |
| Chân dung & nhóm người | 2.865 | 5,7% | 31,4% | 83,8% |
| Trang phục & diện mạo | 3.960 | 0,7% | 5,9% | 42,9% |
| Ẩm thực & ăn uống của con người | 1.648 | 0,1% | 1,6% | 27,9% |

## Đối chiếu nhỏ với các dòng đã kiểm tay

Từ `record_flags.csv`. Đây là các dòng có vấn đề đã được lọc ra, không phải mẫu ngẫu nhiên.

| Nhóm dòng | NlpHUST đúng | GLiNER đúng | mDeBERTa đúng |
|---|--:|--:|--:|
| 80 dòng không phải người | 72 | 76 | 64 |
| 21 tên ghép công ty và người (là người) | 0 | 0 | 19 |

Với 21 tên ghép, ví dụ "BRG Group - Chủ tịch Nguyễn Thị Nga", NlpHUST vẫn nhận ra tên người ở cả 21; nó bị tính là không vì tiêu chí đòi đoạn người nằm ở đầu tên.

## Chỗ sai thấy khi đọc ví dụ

- **NlpHUST bỏ sót** nghệ danh ngắn và chú thích ảnh: "Wowy", "Bigcityboi", "Châu Bùi Instagram fashion icon", "Chân dung nghiêng nghệ sĩ cải lương Lệ Thủy". Trong nhóm người nổi tiếng nó nói không ở 6.799 bản ghi, lẫn cả đội và nhóm đúng là `Other`.
- **NlpHUST nhận nhầm** trường mang tên người ("Trường Nguyễn Trãi (Huyện M'Đrắk, Đắk Lắk)", 37 bản ghi trong nhóm học tập) và tên dân tộc ("Cơ Tu").
- **GLiNER** dễ coi nhóm người chung là người hơn.
- **mDeBERTa** với câu hỏi hiện tại coi nhiều cảnh có người là người.

## So với bản trước (luật và LLM, 10 loại)

Bản trước cho 45.401 người; NlpHUST cho 40.852. Cả hai cùng nói là người ở 38.766 bản ghi, chỉ bản trước 6.635, chỉ NlpHUST 2.086. Không bên nào là đáp án. Output cũ còn ở `out/entity/legacy-10-types/`.

## Hạn chế

- Chưa có nhãn người, nên chưa biết model hay cách nào đúng hơn.
- Model chỉ đọc tên và câu đầu mô tả.
- 101 dòng kiểm tay chưa được dùng để quyết định loại.
- Node chưa có thuộc tính riêng cho người, chưa gộp trùng.
- NlpHUST không ghi giấy phép; cần người quyết trước khi bàn giao.
- 15 dòng sửa chữ Cyrillic trong `src/entity/name_fixes.csv` do agent soạn, chưa người soát.

## Việc tiếp theo

1. Gán 400 bản ghi ở trang "Gán nhãn", rồi `python3 -m src.entity score`.
2. Thêm luật (dòng kiểm tay, tên ghép, trường mang tên người) và thuộc tính; đo lại trên cùng bộ.
3. Thêm LLM cho bản ghi bất đồng, có trần lượt gọi (NlpHUST và GLiNER bất đồng khoảng 7.600 bản ghi); đo lại.
4. Rút mẫu mới để chứng nhận trước khi ghi `confirmed`.
