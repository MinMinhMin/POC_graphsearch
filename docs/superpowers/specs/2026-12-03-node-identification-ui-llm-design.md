# Bổ sung thiết kế: UI test, LLM qua 9router, model trên RTX 4050

> **Đã thay thế (04/12/2026).** Phân loại 10 loại node, mức bằng chứng, luật, LLM và UI trong tài liệu này không còn dùng. Node của bản ghi nay chỉ có `Person` và `Other`; xem [thiết kế trích node người](2026-12-04-person-node-design.md). Giữ lại làm lịch sử.

Ngày: 03/12/2026. Bổ sung cho [thiết kế xác định node](2026-12-03-node-identification-design.md); chỗ khác nhau thì file này thắng. Trạng thái: chủ repo đưa yêu cầu và giao tiến hành; các chỗ ghi "(đề xuất)" là người cài đặt tự quyết, **cần xem lại**.

## 1. Yêu cầu mới

- Pipeline chạy từ đầu đến cuối, có UI test bằng Streamlit để xem việc trích node, trọng tâm là node người.
- Phần cần LLM dùng API của 9router (khóa trong `.env`), model họ Codex. Mức reasoning do người cài đặt chọn.
- Phần cần model chạy cục bộ trên máy có RTX 4050 6 GB.

## 2. Thay đổi so với spec

| Mục | Trước | Nay |
|---|---|---|
| 3. "Phần node không gửi dữ liệu ra API ngoài" | Áp cho mọi phần | **Bỏ cho phần LLM**: tên, `path`, `dang` và đoạn đầu mô tả của bản ghi cần LLM được gửi qua 9router tới Codex. Data có thông tin người thật. Không gửi `record_id`. Model cục bộ vẫn không gửi gì |
| 6.4. Mức bằng chứng | E1–E4, C | Thêm mức `L` |
| 6.6. Gộp trùng | M1–M3 | Thêm luật `M4` (LLM) |
| 6.8. Hai máy | Máy A (CPU), máy B (GPU) | Cài đặt và đo trên máy B. `--device cpu` và `--no-model` vẫn chạy được. Đo độ lệch giữa hai máy làm khi có máy A |
| 6.8. LLM | Thử nghiệm sau, chạy cục bộ | Làm trong bản này, qua 9router |

## 3. Mục đích, mục tiêu, giới hạn

LLM dùng để gỡ phần luật và model nhỏ không quyết được, nhằm tăng số node có thể chốt mà không hạ chuẩn 98%.

**Không làm:** `entity link`, trích quan hệ, dùng LLM làm nhãn đáp án, gọi LLM cho mọi bản ghi.

**Phải tránh:** gộp nhầm; gắn `confirmed` khi chưa đo bằng nhãn người; gọi LLM không có trần.

## 4. Các hướng dùng LLM đã xét

| Hướng | Đánh đổi |
|---|---|
| A. LLM đọc mọi bản ghi | Chi phí tăng theo số bản ghi, trái mục 1 của spec |
| **B. LLM chỉ xử bản ghi mâu thuẫn và cặp gộp khó, kết quả vẫn phải chứng nhận bằng nhãn người (đề xuất, đã chọn)** | Tốn ít lượt gọi; tạo thêm tầng cần gán nhãn |
| C. LLM chỉ ghi gợi ý cho người xét | An toàn nhất, nhưng không tăng được số node đã chốt |

## 5. Thiết kế

### 5.1. Mức `L` (đề xuất)

- Chỉ gọi LLM cho bản ghi còn ở mức `C` sau tín hiệu rẻ và model cục bộ.
- Tín hiệu `llm` chỉ phát khi LLM trả lời là chắc chắn.
- `C` chuyển thành `L` khi loại LLM chọn trùng với loại của ít nhất một tín hiệu khác (`group`, `dang`, `name`, `desc`, `ner`, `cls`); node lấy loại đó. Không trùng thì giữ nguyên `C`.
- `L` yếu hơn `E4`, mạnh hơn `C`. Tầng `(loại, L)` chỉ chốt khi được nhãn người chứng nhận. Mức `C` vẫn không bao giờ chốt.

### 5.2. Luật gộp `M4` (đề xuất)

- Ứng viên: cùng tên so khớp (bỏ phần ngoặc và chức danh), cùng loại, cùng nhóm cấp 2, hai bên có mô tả dùng được và khác nhau, qua hết luật chặn, chưa thuộc M1–M3.
- Bằng chứng dương: LLM trả lời "cùng một đối tượng".
- Chứng nhận theo cặp như M1–M3. Chưa đạt thì không gộp, cặp vào hàng chờ. Dòng gộp ghi `method` = `llm`.

### 5.3. Kiểm soát LLM

- `build --llm off|cache|on`, mặc định `cache`: chỉ đọc kết quả đã lưu, không gọi mạng. `on` mới gọi API.
- Trần lượt gọi `--llm-max-calls` cho mỗi lần build. Phần vượt trần giữ nguyên mức `C` hoặc nằm trong hàng chờ; số còn lại được in ra.
- Cache `out/entity/llm_cache.jsonl`, khóa theo model, effort, phiên bản prompt và nội dung bản ghi. Output chỉ lặp lại giống hệt khi dùng chung cache, vì LLM không tất định.
- (đề xuất) Model `cx/gpt-6.1-terra`; effort `medium` cho định loại, `high` cho xét cặp gộp (gộp nhầm là lỗi nặng nhất). Đổi bằng `ENTITY_LLM_MODEL`, `ENTITY_LLM_TYPE_EFFORT`, `ENTITY_LLM_MERGE_EFFORT`.
- Nội dung bản ghi đưa vào prompt như dữ liệu, không phải chỉ dẫn. Đầu ra ép theo JSON schema và kiểm lại; câu trả lời thiếu hoặc sai coi như không có, không lưu cache.
- Phiếu nhãn và màn gán nhãn không hiện loại máy gán và không hiện ý kiến LLM.

### 5.4. Node người

Pipeline vẫn định loại đủ 111.335 bản ghi (contract bắt buộc). (đề xuất) Node `Person` thêm `attributes.field` (nhóm cấp 2), `attributes.birth_year` (khi mô tả cho đúng một năm sinh), `attributes.titles` (chức danh đầu tên).

### 5.5. UI Streamlit

Mục đích (chủ repo): **test việc trích node từ data raw ban đầu**, luồng phải rõ ràng. Trang chính đi thẳng một chiều:

```
① Dữ liệu raw     data/branch_B.jsonl, file .jsonl tải lên, hoặc dán JSON
                  chọn tập con theo nhóm path, theo tên, hoặc ngẫu nhiên N; xem bản ghi gốc
        ▼
② Chạy trích node   bật hoặc tắt model GPU, LLM (tắt / chỉ cache / gọi thật, có trần)
        ▼
③ Theo từng chặng   chuẩn hóa tên → tín hiệu rẻ → model GPU → LLM (mức C) → gộp trùng
                    mỗi chặng có số đếm và bảng bản ghi, nêu loại và mức đổi thế nào
        ▼
④ Node đầu ra       mặc định lọc Person; chọn một node để xem bản ghi raw nguồn và dấu vết
                    tải nodes.jsonl, id_map.jsonl; chạy contract.check trên tập con
```

- Trang chính chạy đúng code của `build`, không ghi `out/` (chỉ ghi cache). Gộp trùng chỉ xét trong tập đang chạy.
- Trang phụ **Chạy toàn bộ và kết quả**: gọi `build` trên toàn data, xem log, `contract.check`, node trong `out/`, số bản ghi mỗi tầng, hàng chờ.
- Trang phụ **Gán nhãn và chứng nhận**: rút mẫu, gán từng bản ghi hoặc cặp, chấm. Ghi `eval/entity/` và `src/entity/certified.yaml`.

UI chỉ nghe ở `127.0.0.1` và tắt gửi thống kê của Streamlit.

## 6. Ràng buộc máy

RTX 4050 6 GB, torch 2.15.0 (CUDA 13.2), transformers 5.22.2, gliner 0.2.30, streamlit 1.68.0. Trọng số GLiNER nạp bằng `safetensors`; tokenizer `mdeberta-v3-base` ghim revision, không tải trọng số của nó.

## 7. Nghiệm thu thêm

- UI khởi động và mở được mọi trang khi đã có và chưa có `out/`.
- Trang chính đi hết ① đến ④ trên một tập con của data raw; output của tập con qua `contract.check`.
- `build --llm on` rồi `build --llm cache` cho `nodes.jsonl`, `id_map.jsonl` giống hệt.
- 9router tắt hoặc trả sai định dạng thì build vẫn xong, bản ghi liên quan giữ mức `C`.
- Chưa có nhãn người thì mọi node là `tentative`. Đó là kết quả đúng, không phải lỗi.

## 8. Để người cài đặt quyết

Câu chữ prompt, kích thước lô, bố cục trang UI, cách hiển thị số liệu.
