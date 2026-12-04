# Thiết kế: trích node người

> **Đã thay một phần (04/12/2026).** Cách quyết định `Person`/`Other` cho cả bản ghi, mDeBERTa và các cách kết hợp model đã thay bằng [tách node người từ văn bản](2026-12-04-person-entity-design.md).

Ngày: 04/12/2026. Trạng thái: **đã duyệt** ngày 04/12/2026; làm ngay trên `feat/entity`, không tách nhánh `contract/`, không xét `feat/graph-query` (nhánh đó thích nghi sau). Thay thế phần phân loại 10 loại trong [thiết kế 03/12](2026-12-03-node-identification-design.md) và [bổ sung UI, LLM](2026-12-03-node-identification-ui-llm-design.md).

## 1. Mục đích

Từ `data/branch_B.jsonl`, tìm đúng **node người**. Mọi bản ghi còn lại mang một nhãn chung `Other`, để phân loại sau. Đo được model local tự làm tốt đến đâu trước khi thêm luật và LLM.

**Mục tiêu**
- Hai nhãn: `Person` (nói về đúng một người cụ thể, có tên, kể cả chú thích ảnh) và `Other`.
- Thử 3 model local trên cùng dữ liệu, so bằng nhãn người.
- UI đọc hiểu được mà không cần biết mã nội bộ.

**Không làm:** phân loại bên trong `Other`; trích quan hệ; tách người được nhắc trong mô tả của bản ghi khác.

**Phải tránh:** coi độ khớp giữa các model hay với luật là độ đúng; agent tự điền nhãn; nạp hai model cùng lúc lên GPU 6 GB.

## 2. Ràng buộc

- `out/id_map.jsonl` vẫn đủ 111.335 dòng, mỗi bản ghi thuộc đúng một node.
- Chạy được trên RTX 4050 Laptop 6 GB, 15 GB RAM.
- Mỗi model chạy trong **một tiến trình riêng**; tiến trình thoát thì VRAM và RAM được trả hết.
- Chỉ tải trọng số `safetensors`, không `trust_remote_code`, ghim revision.
- Không sửa `data/`.

## 3. Thử nghiệm nháp (04/12)

Đầu vào model chỉ gồm tên và câu đầu mô tả; không dùng path, luật hay LLM. 5.535 bản ghi lấy mẫu theo seed.

| Model | Kiểu | VRAM đỉnh | RAM đỉnh | 16.605 lượt đọc | Giấy phép |
|---|---|--:|--:|--:|---|
| `urchade/gliner_multi-v2.1` @ `443d26d6` | tìm đoạn theo nhãn tự đặt | 5.630 MB | 3.155 MB | 89 s | Apache-2.0 |
| `NlpHUST/ner-vietnamese-electra-base` @ `0292941f` | nhận tên riêng tiếng Việt | 1.556 MB | 1.463 MB | 31 s | không ghi |
| `MoritzLaurer/mDeBERTa-v3-base-xnli-multilingual-nli-2mil7` @ `b5113eb3` | xét câu "Đây là một người cụ thể." | 1.804 MB | 1.803 MB | 30 s | MIT |

Sau mỗi tiến trình, VRAM đo được trở về 12 MiB.

Tỉ lệ bản ghi được nhận là người. Cột đầu nên cao, bốn cột giữa nên thấp. Nhóm đối chiếu chia bằng luật, **không phải đáp án đúng**.

| Cách đọc | Luật chắc là người (1.000) | Trường (400) | Đồ vật (400) | Hoạt động (400) | Nhóm người (400) | Ngẫu nhiên (3.000) |
|---|--:|--:|--:|--:|--:|--:|
| NlpHUST, tên + mô tả | 96% | 0% | 1% | 0,5% | 3,5% | 37% |
| NlpHUST, tên bỏ ngoặc và chức danh | 95% | 0% | 2% | 0,2% | 4% | 36% |
| NlpHUST, nguyên tên | 45% | 0% | 1% | 0% | 2% | 16% |
| GLiNER, tên + mô tả | 93% | 0,2% | 4% | 1,5% | 18% | 36% |
| GLiNER, tên bỏ ngoặc và chức danh | 77% | 0% | 0,2% | 0,5% | 5% | 28% |
| mDeBERTa, tên + mô tả | 98% | 5% | 34% | 39% | 87% | 57% |

Cách tính: với hai model nhận tên riêng, đọc "tên + mô tả" là người khi đoạn người nằm ở đầu văn bản và phủ ít nhất nửa tên; đọc riêng tên là người khi đoạn người phủ ít nhất 80% tên.

Nhận xét: NlpHUST đọc tên kèm mô tả khớp nhóm đối chiếu nhất và không cần luật cắt tên. mDeBERTa với câu hỏi này nhận nhầm quá nhiều cảnh có người; giữ lại để đo trên nhãn thật và thử câu hỏi khác. GLiNER sát trần VRAM, cần giảm lô.

Tiêu chí dùng khi triển khai, không cần luật cắt tên: có đoạn người bắt đầu trong 12 ký tự đầu, trong phần tên và phủ ít nhất 30% tên. Với tiêu chí này NlpHUST đạt 94% / 0% / 2% / 1% / 5,5% / 37% theo thứ tự cột ở bảng trên.

## 4. Các hướng đã cân

| Hướng | Được | Mất |
|---|---|---|
| A. Giữ 10 loại, UI chỉ hiện người | không đổi hợp đồng | trái yêu cầu; loại ngoài người dựa trên bảng chưa ai duyệt |
| **B. Người / Other, đo model trước rồi mới thêm luật, LLM** (chọn) | biết từng lớp đóng góp bao nhiêu; đơn giản | phải sửa hợp đồng chung; cần nhãn người |
| C. Người / Other, làm ngay luật + model + LLM | nhanh có kết quả | không biết cái gì tạo ra kết quả |

## 5. Luồng

```
bản ghi (tên + câu đầu mô tả)
   │
Giai đoạn A: CHỈ model local            mỗi model một tiến trình
   ├── NlpHUST ──┐
   ├── GLiNER  ──┼── mỗi model cho: người / không, đoạn tên nhận ra, điểm
   └── mDeBERTa ─┘
   │
Bộ nhãn người (khoảng 400 bản ghi) ──► độ chính xác, độ phủ của từng model và cách ghép
   │
Giai đoạn B: thêm LUẬT (nhóm path, mẫu tên, record_flags)   giữ nếu số đo tốt lên
Giai đoạn C: thêm LLM cho bản ghi còn bất đồng               giữ nếu số đo tốt lên
   │
out/nodes.jsonl (Person | Other), out/id_map.jsonl
```

- Bước làm sạch duy nhất ở giai đoạn A: chuẩn Unicode, giải mã HTML, gộp khoảng trắng.
- **Bộ nhãn:** 300 bản ghi ngẫu nhiên (dùng để tính số đo) và 100 bản ghi các model bất đồng (để xem lỗi). Người gán chọn Người, Không phải người, hoặc Không chắc; màn hình không hiện câu trả lời của model.
- Giai đoạn B, C chọn theo cùng bộ nhãn nên số đo sẽ hơi lạc quan. Trước khi công bố độ đúng cuối, đo lại trên một mẫu mới.
- `type_status` là `confirmed` chỉ sau khi mẫu mới đạt cận dưới 98%; trước đó `tentative`.
- Thuộc tính node người (`aliases`, `birth_year`, `field`) thuộc giai đoạn B. Sửa `birth_year`: chỉ nhận năm ở câu đầu hoặc ngoặc ngay sau tên.
- Gộp trùng chỉ xét giữa các node người, làm sau giai đoạn C.

## 6. UI Streamlit

| Trang | Hiện gì |
|---|---|
| Tìm người | ① chọn dữ liệu → ② tick model, bấm chạy → ③ hai con số lớn **Người** và **Khác**; mỗi dòng gồm tên, mô tả ngắn, ✓ hoặc ✗ của từng model, tô đậm đoạn tên model nhận ra; lọc "các model bất đồng" → ④ tải danh sách người |
| So sánh model | thời gian, VRAM, RAM, số người mỗi model tìm được, mức đồng ý giữa các model; độ chính xác và độ phủ khi đã có nhãn, viết thành câu ("trong 100 bản ghi model bảo là người, 93 đúng") |
| Gán nhãn | một bản ghi một màn, ba nút |

Không hiện mã nội bộ (E1, C, L, tầng) ở bất kỳ trang nào.

## 7. Thay đổi trong repo

| Nơi | Đổi |
|---|---|
| `TASK_SPLIT.md` mục 1, 2.2, 2.12, 3.1 | loại node của bản ghi: `Person`, `Other` |
| `contract/path_groups.csv` | cột `node_type`: `Person` hoặc `Other` (chỉ để `feat/relation` kiểm sơ bộ) |
| `contract/record_flags.csv` | 80 dòng `Organization`, `Company`, `Event` thành `Other` |
| `contract/validate.py`, test | `Other` nghĩa là **chưa phân loại**: thỏa mọi yêu cầu loại khác người; không bao giờ thỏa yêu cầu `Person` |
| `ontology/node_types.yaml` | còn `Person`, `Other` |
| `src/entity/`, UI, README, `docs/ontology/nodes.md`, `docs/report/entity.md` | viết lại theo thiết kế này |
| Hai thiết kế và kế hoạch 03/12 | ghi "đã thay thế" ở đầu |
| Không đổi | `POC.md` (đề bài), `mention_types.yaml`, `relation_types.yaml` (của `feat/relation`), `fixtures/` |

Theo `TASK_SPLIT.md`, sửa `contract/` hay bỏ loại node phải qua PR riêng vào `main`, hai nhánh còn lại duyệt. `origin/feat/graph-query` đang dùng `School`, `Organization` trong `eval/graph/gold/`; không sửa nhánh của người khác, chỉ báo.

## 8. Kế hoạch thực hiện (sau khi duyệt)

| # | Việc | Xong khi |
|--:|---|---|
| 1 | Sửa hợp đồng và tài liệu (mục 7) trên `feat/entity` | test `contract` qua |
| 2 | Lệnh `entity extract --model …`, mỗi model một tiến trình, ghi kết quả riêng, ghi VRAM, RAM, thời gian | chạy lần lượt 3 model trên toàn data; VRAM về mức nền giữa các lượt |
| 3 | UI ba trang (mục 6) | test UI qua; đi hết luồng trên data thật |
| 4 | Rút bộ nhãn 400 bản ghi | **người gán** |
| 5 | Chấm model và cách ghép; chọn cách tốt nhất của giai đoạn A | báo cáo số đo |
| 6 | Giai đoạn B (luật, thuộc tính, sửa `birth_year`) | đo lại, chỉ giữ phần làm tốt lên |
| 7 | Giai đoạn C (LLM cho bản ghi bất đồng, có trần lượt gọi) | đo lại |
| 8 | Build ra `nodes.jsonl`, `id_map.jsonl`; mẫu mới để chứng nhận | `contract.check` 0 lỗi; build lại giống từng byte |

Việc 1–4 không cần nhãn. Mã 10 loại cũ được thay thế dần; lịch sử còn trong git.

## 9. Cần người quyết

1. Cách xử lý quan hệ trỏ tới bản ghi `Other` (mục 7) có chấp nhận được với `feat/relation`, `feat/graph-query` không.
2. Ai gán 400 nhãn.
3. Nếu NlpHUST thắng: có đưa vào bản bàn giao dù trang model không ghi giấy phép không.
