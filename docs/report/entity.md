# Báo cáo `feat/entity`: xác định node

Ngày 03/12/2026. Số liệu từ build trên toàn bộ `data/branch_B.jsonl`; chỉ số máy đọc nằm ở `out/reports/entity.json`. Cách chạy: [src/entity/README.md](../../src/entity/README.md). Loại node và ví dụ: [docs/ontology/nodes.md](../ontology/nodes.md).

## Kết luận

- 111.335 bản ghi ra 111.335 node, trong đó **45.401 `Person`**. `contract.check` trên `out/` và `ontology/`: 0 lỗi, 2 cảnh báo (`Company`, `Event` còn nằm trong `mention_types.yaml`, phần `feat/relation` bỏ).
- **Độ đúng chưa đo.** Chưa có nhãn người, nên 0 node `confirmed` và chưa cặp trùng nào được gộp.
- **LLM mới hỏi một phần.** Còn khoảng 469 lượt gọi (2.922 câu hỏi loại, 4.213 câu hỏi cặp, đã bỏ trùng nội dung), ước chừng 1 giờ 50 phút.
- Dựng lại từ cache cho `nodes.jsonl`, `id_map.jsonl` giống hệt từng byte.

## Chỉ số

| Chỉ số | Giá trị |
|---|---|
| Bản ghi được ánh xạ | 111.335 |
| Bản ghi có cờ | 3.744 (`type_conflict` 3.350, `name_noise` 320, `name_description_mismatch` 59, `composite_name` 21, `test_record` 5) |
| Độ đúng loại node | chưa đo (0 nhãn) |
| Độ đúng khi gộp | chưa đo (0 nhãn) |
| Độ đúng khi nối mention | chưa làm (`entity link` ngoài phạm vi lần này) |
| Tỉ lệ `confirmed` | 0% ở mọi loại |

## Bản ghi theo mức bằng chứng

| Mức | Số node | Tỉ lệ | Trạng thái |
|---|--:|--:|---|
| E1 | 101 | 0,1% | chờ nhãn |
| E2 | 61.184 | 55,0% | chờ nhãn (`Person/E2` 34.119, `School/E2` 25.907) |
| E3 | 1.353 | 1,2% | chờ nhãn |
| E4 | 44.238 | 39,7% | chờ nhãn |
| L | 1.109 | 1,0% | chờ hỏi hết LLM rồi mới lấy mẫu |
| C | 3.350 | 3,0% | không bao giờ được chốt |

Bảng theo từng loại ở [nodes.md](../ontology/nodes.md#số-node).

## Cặp nghi trùng

| Luật | Cặp | Ghi chú |
|---|--:|---|
| M1 (`g500k_hold`, mô tả giống hệt) | 9.826 | tập con của M2 |
| M2 (cùng tên, path, mô tả) | 9.961 | thêm 135 cặp ngoài M1 |
| M3 (ghi chú trong tên có trong mô tả bản kia) | 4.353 | 128 bị luật chặn |
| M4 (LLM cho là cùng) | 58 | còn 8.837 cặp chưa có câu trả lời |

M1 và M2 chạm tới 19.660 bản ghi, nên chứng nhận hai luật này là việc giảm trùng đáng làm nhất.

## LLM

- `cx/gpt-6.1-terra` qua 9router; mức suy luận `medium` cho loại node, `high` cho cặp trùng.
- Đã gọi 47 lượt, không lượt nào hỏng; 40 lượt mất khoảng 9 phút.
- Cache có 1.075 câu trả lời loại node (1.000 chắc chắn, 75 không chắc) và 34 câu trả lời cặp.
- Cả 34 câu hỏi cặp đều được trả lời "cùng đối tượng", nhiều câu chỉ dựa trên trùng nghệ danh và nghề. Mẫu hỏi hẹp (vài cụm người nổi tiếng) nên chưa nói được gì về cả tập; luật M4 phải qua nhãn người trước khi gộp.
- Dữ liệu gửi đi: tên, path, `dang`, đầu mô tả của bản ghi mức C và cặp trùng tên; không gửi record id.

## Đo trên máy

| Phép đo (RTX 4050 Laptop 6 GB) | Kết quả |
|---|---|
| Build đầy đủ lần đầu, model chạy trên GPU | 95.108 văn bản trong 445 s; cả build 7 phút 33 s |
| Đỉnh bộ nhớ GPU / RAM | 1.925 MB / 3,6 GB |
| Build lại từ cache | dưới 30 s |

Máy thứ hai chưa đo, nên chưa kiểm được hai máy cho cùng kết quả.

## Hạn chế

- **E4 chiếm 40% và chỉ dựa vào nhóm path.** Ví dụ trong `Person`: cả 37 node tên mở đầu "Gia đình …" là E4; "Nhóm …" có 16 node E4, "Đội …" 8, "Hai …" 10 (trong đó "Hai Bà Trưng" là hai người).
- **`Activity/C` còn 2.390 node, trong đó 1.736 thuộc nhóm “Quân sự, an ninh & bảo vệ trật tự”**, phần lớn là tên quân nhân, công an nằm trong nhóm path được gán `Activity`. LLM đã chuyển 669 bản ghi của nhóm này sang `Person/L`; phần còn lại cần hỏi tiếp hoặc sửa bảng nhóm.
- **Hai bảng do agent soạn, chưa người soát:** cột `node_type` của 230 nhóm trong `contract/path_groups.csv`, và 15 dòng sửa chữ Cyrillic trong `src/entity/name_fixes.csv`.
- **Còn nhiều node trùng** vì chưa luật gộp nào được chứng nhận (ví dụ 26 node `Person` tên mở đầu "Đông Nhi").
- `aliases` giữ nguyên chuỗi gốc, kể cả mã HTML hỏng.

## Việc tiếp theo (cần người)

1. Soát `path_groups.csv` (ưu tiên nhóm quân sự, an ninh) và `name_fixes.csv`.
2. Gán nhãn `Person/E2`, `School/E2` (mỗi tầng 313 bản ghi) và các tầng E1 (nhỏ, gán toàn bộ).
3. Gán nhãn cặp cho M1, M2.
4. Hỏi nốt LLM, sau đó gán nhãn các tầng L và luật M4.
5. Gán nhãn E4 của `Person`, hoặc thêm luật cho các tên nhóm kể trên.
