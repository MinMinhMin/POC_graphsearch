# feat/relation: quan hệ giữa các thực thể đã gom (người, tổ chức, địa điểm)

## Chạy

```bash
python3 -m venv .venv && .venv/bin/pip install -r src/relation/requirements.txt
.venv/bin/python -m src.relation fetch-model                  # tải model lọc, khoảng 1,3 GB
.venv/bin/python -m src.relation extract --no-api             # chỉ lọc trên máy, báo số cặp sẽ phải hỏi
.venv/bin/python -m src.relation extract --update-ontology    # chạy đủ; cần TYPE_SAFE_API_KEY trong .env
.venv/bin/python -m src.relation extract --types Person Organization Location --no-api   # thêm tổ chức, địa điểm
.venv/bin/python -m src.relation export --out out/<tên> --ontology out/<tên>/ontology   # graph.json (docs/contract.md 2.7, 2.10), không cần database
.venv/bin/streamlit run src/entity/ui/app.py                  # trang "Quan hệ"
```

Cần `out/nodes.jsonl`, `out/id_map.jsonl` và file gom của **từng loại được chọn** trong `--types` (mặc định chỉ `Person`: `out/membership.jsonl`; `Organization`: `out/membership.organization.jsonl`; `Location`: `out/membership.location.jsonl`). Thiếu file của loại nào thì lệnh dừng và nêu đúng lệnh `group --type <loại>` cần chạy; loại không được chọn không cần file gom. `--limit N` chạy thử N cặp đầu vào `out/relation/trial/` (cặp người – người đứng trước).

Chọn riêng `Person` (mặc định) cho `edges.jsonl` giống từng byte bản chỉ có người và dùng lại cache model, cache Jev đã có.

**Dữ liệu gửi ra ngoài:** với mỗi cặp qua được bước lọc trên máy, đoạn văn (tên dòng và tối đa ba câu mô tả) cùng hai tên được gửi tới `api.typesafe.ai` (máy chủ ở Mỹ). Không gửi mã bản ghi hay mã người. Với cạnh người – tổ chức, gửi thêm tên dòng, câu bằng chứng, hai tên và các cụm chức vụ tìm được trong câu (tắt bằng `--no-attributes`).

## Luồng

| Bước | Làm gì | Giữ khi |
|---|---|---|
| Tìm cặp | hai thực thể khác nhóm (sau gom) thuộc các loại được chọn, có node cùng một dòng; mỗi cặp xét một lần, từ dòng nêu họ gần nhau nhất. Đầu A là thực thể có loại đứng trước theo thứ tự người, tổ chức, địa điểm | |
| Lọc trên máy | `knowledgator/gliner-relex-multi-v1.0`, đưa sẵn vị trí hai tên | điểm ≥ 0,5 |
| Jev có/không | "Có quan hệ trực tiếp?", 100 cặp một lần gọi | điểm ≥ 0,8 |
| Jev chọn loại | các đáp án loại + chiều của hồ sơ (người – người: 24) và 3 đáp án chặn | tổng xác suất các đáp án loại ≥ 0,9; lấy đáp án cao nhất |
| Ghi cạnh | đầu cạnh là node trên dòng bằng chứng; `provenance.evidence` là một câu chép nguyên văn | |
| Chức vụ, thời gian | chỉ cạnh `works_for`, `member_of`, `owns`; xem mục dưới | chức vụ: Jev chắc từ 0,7; ngày: từ 0,9; không thì để trống |

### Chức vụ và thời gian của cạnh

Cạnh người – tổ chức có `attributes` gồm `role`, `start_date`, `end_date` (không có thì `null`); cạnh loại khác để `{}`. Làm theo hai nửa, để không giá trị nào được viết ra mà không có sẵn trong câu:

1. **Máy đề xuất ứng viên** từ câu bằng chứng. Chức vụ: model lọc (GLiNER-relex) tìm cụm theo nhãn "chức vụ", điểm từ 0,3, tối đa 6 cụm; cụm chỉ là tên của một trong hai đầu thì bỏ. Thời gian: các cụm ngày, tháng, năm viết sẵn; "2014–2018" là một ứng viên.
2. **Jev chọn.** Chức vụ: chọn một cụm hoặc "không nêu" (một cụm thì hỏi có/không). Mốc đơn: bắt đầu, kết thúc, hay không thuộc quan hệ này. Khoảng: có phải thời gian của quan hệ không.

`role` chép nguyên chữ trong câu; ngày viết dạng `YYYY`, `YYYY-MM` hoặc `YYYY-MM-DD`. Ứng viên và câu trả lời của Jev nằm ở cột `attributes` của `pairs.jsonl`; trang "Quan hệ" hiện cả hai. `summary.json` thêm khóa `attributes` (số cạnh thuộc phạm vi, số cạnh có từng giá trị, số câu hỏi, số cạnh còn chờ Jev); còn cạnh chờ thì `edges.jsonl` chưa được ghi.

### Hồ sơ theo cặp loại

Mỗi cặp loại có một hồ sơ (`relations.PROFILES`): nhãn cho model trên máy, câu quy tắc gửi Jev và danh sách đáp án. Ba bước chạy lần lượt từng hồ sơ; cache và tiền tính riêng.

| Cặp (A, B) | Quan hệ | Đáp án loại | Đã đo |
|---|---|---|---|
| Người, Người | 16 loại như cũ | 24 | có (240 + 400 cặp mẫu) |
| Người, Tổ chức | `works_for`, `owns`, `member_of` | 3 | có (252 cặp mẫu, Codex): cạnh đúng 97,5%, bắt được khoảng 83% |
| Người, Địa điểm | `born_in`, `lives_in` | 2 | có (252 cặp mẫu, Codex): cạnh đúng 65% (84% nếu “quê ở X” tính là sinh ra) |
| Tổ chức, Tổ chức | `subsidiary_of`, `collaborates_with` | 3 | có (239 cặp mẫu, Codex): cạnh đúng 90,0%, bắt được khoảng 39% (mẫu nhỏ) |
| Tổ chức, Địa điểm | `located_in` | 1 | có (252 cặp mẫu, Codex): cạnh đúng 95,0%, **bắt được khoảng 5%** |
| Địa điểm, Địa điểm | `located_in` | 2 | có (233 cặp mẫu, Codex): cạnh đúng 98,8%, bắt được khoảng 27% |

Ba ngưỡng 0,5 / 0,8 / 0,9 giữ nguyên cho mọi hồ sơ, **chưa chỉnh** cho năm hồ sơ mới. Cả năm đã được Codex chấm (nhãn máy, không phải nhãn người); chi tiết và ước tính hạ ngưỡng ở [multi-type.md](../../docs/reports/multi-type.md) mục 5. Trên `out/multi` cả sáu hồ sơ đã chạy: 143.010 cặp, 16.974 cạnh, 9.767.598 token (khoảng 0,410 USD). Ba hồ sơ có tổ chức chạy hai lần: lần đầu khi tổ chức còn gom, lần sau khi tổ chức tách riêng (`group --type Organization --no-merge`); số trong cột “Đã đo” là của lần đầu, và 4.459 cạnh chỉ có ở lần sau chưa được chấm. Bước tìm cặp xét thực thể sau gom, nên đổi cách gom thì phải chạy lại (cache dùng lại được phần nào trùng đoạn văn).

`provenance.confidence` là xác suất của đúng đáp án loại được chọn, không phải xác suất "có quan hệ" (số đó nằm ở `pairs.jsonl`, cột `gate`).

## File sinh ra

| File | Nội dung |
|---|---|
| `out/edges.jsonl` | cạnh; chỉ ghi khi chạy đủ, không cặp nào còn chờ Jev |
| `out/reports/relation.json` | số đếm và chi phí |
| `out/relation/pairs.jsonl` | mọi cặp ứng viên: hai đầu (`end_a`, `end_b`, `kind_a`, `kind_b`), hồ sơ, đoạn văn, điểm từng bước, dừng ở đâu |
| `out/relation/summary.json` | số cặp qua từng bước, token, tiền, ngưỡng; `by_profile` chia số cặp, token và tiền theo hồ sơ; `kinds` là các loại đã chạy |
| `out/relation/cache/` | điểm model, cụm chức vụ (`roles.jsonl`), câu trả lời Jev, sổ token (lần gọi của hồ sơ khác người – người ghi thêm `profile`). Chạy lại không trả tiền câu đã hỏi và ghi ra giống hệt |

Tên trường đổi so với bản chỉ có người: `person_a`, `person_b`, `source_person`, `target_person`, `people_with_relation` thành `end_a`, `end_b`, `source_end`, `target_end`, `entities_with_relation`. Khóa nhóm trong file gom vẫn là `person_id`, `organization_id`, `location_id`. Trang "Quan hệ" vẫn đọc được `pairs.jsonl` và `summary.json` cũ.

## Đo được gì, chưa đo gì

- Đo trên 240 cặp mẫu, nhãn do Claude đọc một lượt (không phải nhãn người), ngưỡng chọn trên chính mẫu đó nên số lạc quan: 42 cạnh, 37 cạnh hai người đúng là có quan hệ, 35 đúng cả loại; tìm được 37 trong 65 cặp có quan hệ.
- Chấm thử trên mẫu mới 400 cặp bằng Codex rồi đọc lại (vẫn không phải nhãn người): 85–88% cạnh đúng là có quan hệ, 83–84% đúng cả loại và chiều, bắt được 42–51% số cặp có quan hệ. Chi tiết ở `docs/reports/relation.md`.
- Lần chạy toàn bộ ngày 06/12/2026: 7.004 cặp ứng viên, 2.948 qua lọc trên máy, 1.511 qua câu có/không, 1.403 cạnh, 966.100 token (khoảng 0,041 USD). Quy ra 1 triệu node người cùng mật độ cặp: khoảng 0,81 USD.
- Jev cho điểm hơi khác giữa hai lần hỏi cùng một câu (trên mẫu: lệch trung bình 0,02, lớn nhất 0,11), nên cặp sát ngưỡng có thể đổi kết quả nếu xóa cache.
- `role`, `start_date`, `end_date`: thử trên 100 cạnh người – tổ chức rút ngẫu nhiên, Codex chấm mù (07/12/2026, bắt được 10/10 câu cài sai): chức vụ đúng 55/57, ngày bắt đầu 8/8, ngày kết thúc 6/6; câu có nêu mà để trống: chức vụ 24, bắt đầu 2, kết thúc 1. Phần lớn chức vụ bị sót vì Jev chưa chắc tới 0,9 (ngưỡng lúc đó). Nhãn ở `eval/relation-attributes/`. Mẫu ngày tháng còn nhỏ, chưa có nhãn người.
- Lần chạy đầy đủ trên `out/multi-update` (08/12/2026): 7.884 cạnh người – tổ chức, 4.604 có `role`, 555 có `start_date`, 384 có `end_date`; 11.392 câu hỏi, khoảng 0,082 USD. Sau khi gom tổ chức và chạy lại: 6.571 cạnh, 3.928 có `role`, 455 có `start_date`, 337 có `end_date` (ngưỡng 0,9). Chấm 100 cạnh của lần chạy trước khi gom, mới rút (không trùng mẫu thử, bắt được 10/10 câu cài sai): chức vụ đúng 53/53, bắt đầu 6/6, kết thúc 5/5; bỏ sót 28 / 2 / 1; 5/100 cạnh bị chấm là quan hệ không đúng (lỗi của bước chọn quan hệ). `contract.check`: 0 lỗi.
- **Hạ ngưỡng ghi (08/12), chỉ áp cho chức vụ.** Luật ghi trước khi rút mẫu: chỉ chấm giá trị được thêm vào, mỗi thuộc tính phải đúng trên 85%. Ở 0,5 không đạt: chức vụ 83% (125/150), ngày bắt đầu 60%, ngày kết thúc 62% (đối chứng bắt đúng 15/15; `eval/relation-attributes/machine-labels-threshold-050.json`). Riêng chức vụ ở 0,7, xác nhận trên mẫu mới: đúng 93,5% (187/200, đối chứng 10/10; `machine-labels-role-070.json`), thêm 1.079 cạnh có chức vụ. **Đang dùng: chức vụ 0,7, ngày 0,9.** `out/multi-update` hiện có **6.571 cạnh người – tổ chức: 5.007 có `role`, 455 có `start_date`, 337 có `end_date`**; ghi lại từ câu đã hỏi nên không trả thêm tiền, số cạnh và loại quan hệ không đổi.
- Chưa gán nhãn người; chưa kiểm ràng buộc trong `ontology/relation_types.yaml`; chưa quét mở để tìm loại quan hệ ngoài 16 loại.

## Giá

`estimate_usd` ước tính tiền cho cặp chưa hỏi theo từng hồ sơ: số token câu chọn loại tỷ lệ với số đáp án (người – người 387 token cho 27 đáp án). Số thật nằm trong `summary.json` (`tokens`, `usd`, và `by_profile`). Chức vụ, thời gian: khoảng 237 token mỗi cạnh người – tổ chức (đo trên 100 cạnh).

## Test

```bash
.venv/bin/python -m unittest discover -s src/relation/tests -t .    # test model thật bỏ qua nếu chưa tải model
```
