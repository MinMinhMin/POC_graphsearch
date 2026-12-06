# feat/relation: quan hệ giữa hai người đã gom

## Chạy

```bash
python3 -m venv .venv && .venv/bin/pip install -r src/relation/requirements.txt
.venv/bin/python -m src.relation fetch-model                  # tải model lọc, khoảng 1,3 GB
.venv/bin/python -m src.relation extract --no-api             # chỉ lọc trên máy, báo số cặp sẽ phải hỏi
.venv/bin/python -m src.relation extract --update-ontology    # chạy đủ; cần TYPE_SAFE_API_KEY trong .env
.venv/bin/streamlit run src/entity/ui/app.py                  # trang "Quan hệ"
```

Cần `out/nodes.jsonl`, `out/id_map.jsonl`, `out/membership.jsonl` (đã tách và gom người). `--limit N` chạy thử N cặp đầu vào `out/relation/trial/`.

**Dữ liệu gửi ra ngoài:** với mỗi cặp qua được bước lọc trên máy, đoạn văn (tên dòng và tối đa ba câu mô tả) cùng hai tên được gửi tới `api.typesafe.ai` (máy chủ ở Mỹ). Không gửi mã bản ghi hay mã người.

## Luồng

| Bước | Làm gì | Giữ khi |
|---|---|---|
| Tìm cặp | hai người khác nhau (sau gom) có node cùng một dòng; mỗi cặp xét một lần, từ dòng nêu họ gần nhau nhất | |
| Lọc trên máy | `knowledgator/gliner-relex-multi-v1.0`, đưa sẵn vị trí hai tên | điểm ≥ 0,5 |
| Jev có/không | "Có quan hệ trực tiếp?", 100 cặp một lần gọi | điểm ≥ 0,8 |
| Jev chọn loại | 24 đáp án loại + chiều và 3 đáp án chặn | tổng xác suất 24 đáp án ≥ 0,9; lấy đáp án cao nhất |
| Ghi cạnh | đầu cạnh là node người trên dòng bằng chứng; `provenance.evidence` là một câu chép nguyên văn | |

`provenance.confidence` là xác suất của đúng đáp án loại được chọn, không phải xác suất "có quan hệ" (số đó nằm ở `pairs.jsonl`, cột `gate`).

## File sinh ra

| File | Nội dung |
|---|---|
| `out/edges.jsonl` | cạnh; chỉ ghi khi chạy đủ, không cặp nào còn chờ Jev |
| `out/reports/relation.json` | số đếm và chi phí |
| `out/relation/pairs.jsonl` | mọi cặp ứng viên: đoạn văn, điểm từng bước, dừng ở đâu |
| `out/relation/summary.json` | số cặp qua từng bước, token, tiền, ngưỡng |
| `out/relation/cache/` | điểm model, câu trả lời Jev, sổ token. Chạy lại không trả tiền câu đã hỏi và ghi ra giống hệt |

## Đo được gì, chưa đo gì

- Đo trên 240 cặp mẫu, nhãn do Claude đọc một lượt (không phải nhãn người), ngưỡng chọn trên chính mẫu đó nên số lạc quan: 42 cạnh, 37 cạnh hai người đúng là có quan hệ, 35 đúng cả loại; tìm được 37 trong 65 cặp có quan hệ.
- Chấm thử trên mẫu mới 400 cặp bằng Codex rồi đọc lại (vẫn không phải nhãn người): 85–88% cạnh đúng là có quan hệ, 83–84% đúng cả loại và chiều, bắt được 42–51% số cặp có quan hệ. Chi tiết ở `docs/report/relation.md`.
- Lần chạy toàn bộ ngày 06/12/2026: 7.004 cặp ứng viên, 2.948 qua lọc trên máy, 1.511 qua câu có/không, 1.403 cạnh, 966.100 token (khoảng 0,041 USD). Quy ra 1 triệu node người cùng mật độ cặp: khoảng 0,81 USD.
- Jev cho điểm hơi khác giữa hai lần hỏi cùng một câu (trên mẫu: lệch trung bình 0,02, lớn nhất 0,11), nên cặp sát ngưỡng có thể đổi kết quả nếu xóa cache.
- `role`, `start_date`, `end_date` (cột `attributes` của cạnh) chưa trích; **sẽ bổ sung sau**, khi luồng node và luồng quan hệ đã chạy thêm một vài loại node và cặp quan hệ khác ngoài Person–Person. Trước đó `attributes` giữ `{}`.
- Chưa gán nhãn người; chưa kiểm ràng buộc trong `ontology/relation_types.yaml`; chưa quét mở để tìm loại quan hệ ngoài 16 loại.

## Test

```bash
.venv/bin/python -m unittest discover -s src/relation/tests -t .    # test model thật bỏ qua nếu chưa tải model
```
