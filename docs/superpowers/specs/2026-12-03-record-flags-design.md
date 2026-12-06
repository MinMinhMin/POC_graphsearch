# Thiết kế: file cờ theo bản ghi cho `branch_B.jsonl`

> **Cập nhật (04/12/2026).** Cột `node_type` của `record_flags.csv` nay chỉ còn rỗng hoặc `Other`; các giá trị `Organization`, `Company`, `Event` trong tài liệu này đã gộp vào `Other` (TASK_SPLIT.md mục 2.2, 2.12). Lý do từng dòng vẫn ở cột `reason`.

Ngày: 03/12/2026. Trạng thái: **đã duyệt** (03/12/2026). Căn cứ: [báo cáo kiểm tra](../../report/branch_B_domain_audit.md).

## Mục đích

`branch_B.jsonl` không bị trộn file, nhưng có bản ghi sai loại và lỗi dữ liệu. Team cần một chỗ chung, máy đọc được, để các nhánh xử lý giống nhau mà **không sửa data đầu vào**.

- **Mục tiêu:** cờ lỗi và loại node cho các dòng đã đủ chắc; có kiểm tra để không bị quên.
- **Không làm:** sửa, xóa, tách data; gộp trùng (việc của `feat/entity`); quyết định các dòng mức trung bình, thấp.
- **Phải tránh:** làm hỏng nhánh `feat/graph-query` đang chạy trên `fixtures/`; đưa phân loại chưa chắc thành luật.

## Ràng buộc

- `out/id_map.jsonl` vẫn đúng 111.335 dòng.
- Sửa `contract/` phải qua PR riêng vào `main`, hai nhánh còn lại duyệt (`TASK_SPLIT.md` mục 1).

## Các hướng đã xét

| Hướng | Đánh đổi |
|---|---|
| A. Tách data thành bản giữ và bản loại | Gọn hơn, nhưng mất node, mất đầu mối quan hệ liên domain, phải sửa số liệu và phát lại data |
| B. Chỉ ghi chú trong docs | Rẻ, nhưng không áp dụng tự động và không gán được theo từng bản ghi |
| **C. File cờ + ghi chú (đã chọn)** | Data nguyên vẹn, dễ sửa lại; `feat/entity` phải đọc thêm một file |

## Thiết kế

### 1. `contract/record_flags.csv`

Cột: `record_id, flags, node_type, reason`. UTF-8, mỗi `record_id` một dòng, sắp theo `record_id`, nhiều cờ ngăn bằng `|`. Mỗi dòng có ít nhất `flags` hoặc `node_type`.

Đợt đầu **480 dòng**:

| Nội dung | Số dòng | Lấy từ CSV kiểm tra | `feat/entity` làm gì |
|---|---:|---|---|
| `name_description_mismatch` | 54 | `MOTA_KHAC_LOAI`, `MOTA_NHAM_NGUOI`, `MOTA_RAC` | Chép cờ vào `id_map`; không dùng mô tả để gộp hay làm thuộc tính |
| `name_noise` | 320 | `TEN_LOI` | Chép cờ; dọn tên cho node, giữ tên gốc trong `aliases` |
| `test_record` | 5 | `BAN_GHI_TEST` | Chép cờ; không gộp vào node thật |
| `composite_name` | 21 | `GHEP_CONGTY_NGUOI` | Chép cờ; node giữ là `Person`, công ty là đối tượng được nhắc đến |
| `node_type` = `Organization` | 48 | `CO_QUAN_TO_CHUC` mức cao | Dùng thay loại suy từ `path_groups.csv` |
| `node_type` = `Company` | 17 | `DOANH_NGHIEP` mức cao | như trên |
| `node_type` = `Event` | 15 | `SU_KIEN`, `CHUONG_TRINH` mức cao (gồm vụ Việt Á) | như trên |

Sau đợt này, `record_flags.csv` là nguồn chính, sửa tay qua PR. Không sinh lại tự động, vì sinh lại cần cả data E và G.

### 2. `contract/check.py` và test

- `contract.check --dir out` báo lỗi nếu `id_map` thiếu cờ đã khai trong `record_flags.csv`. Không ép `node_type`, để `feat/entity` còn xem lại được.
- Test mới: đúng cột, `record_id` không trùng, cờ và `node_type` thuộc danh sách cho phép; nếu có `data/branch_B.jsonl` thì mọi `record_id` phải có trong đó.

### 3. `TASK_SPLIT.md`

- Thêm file vào cây repo (mục 1) và bảng "Phải có trên `main`".
- Thêm mục 2.12: định dạng, ý nghĩa từng cờ, ai đọc.
- `entity build` thêm tham số `--record-flags`, mặc định `contract/record_flags.csv`.
- Mục 3.1: thêm vào input của `feat/entity`; `Organization`, `Company`, `Event` phải được thêm vào `node_types.yaml` khi áp dụng.
- Mục 3.2: `feat/relation` nên bỏ qua mô tả của bản ghi lệch; `composite_name` là nguồn cạnh `works_for` hoặc `owns` từ tên, nếu bằng chứng đủ.

### 4. Bàn giao

Tạo nhánh `chore/record-flags` từ `main`. PR gồm các thay đổi trên và 3 file kiểm tra trong `docs/report/` (đổi đường dẫn `/home/...` mặc định trong script và báo cáo trước khi commit). Push và mở PR chỉ khi được yêu cầu.

**Đạt khi:** 108 test hiện có và test mới đều qua; `contract.check --dir fixtures` thoát 0; `data/branch_B.jsonl` không đổi.

## Các quyết định tôi tự đặt, cần bạn xem

1. **54 thay vì 56 dòng mô tả lệch:** bỏ 2 dòng Trương Mỹ Lan, vì mô tả là vụ án của chính người này; gắn cờ sẽ loại cả cạnh đúng.
2. **Thêm kiểm tra trong `check.py`:** phần này chưa nói ở đề xuất trước. Không có nó thì `feat/entity` có thể quên áp cờ mà không ai biết.
3. **Chưa sửa `validate.py`:** hiện mọi nhóm trong `path_groups.csv` là `unknown` nên bước 2 không kiểm loại. Khi team điền cột này cần xem lại, nếu không bước 2 có thể loại nhầm cạnh của 80 dòng có `node_type`.
4. **Commit cả CSV 3.445 dòng** để hai nhánh kia duyệt được mức trung bình, thấp. File này chứa tên bản ghi từ data (cả E, G), trong khi `data/` vốn không commit. Nếu không muốn, chia sẻ ngoài git.
5. **Chưa sửa `ontology/`:** file này do `feat/entity` và `feat/relation` quản.

## Để người làm tự quyết

Câu chữ của `reason`, tên test, cách viết script một lần để sinh đợt dữ liệu đầu.
