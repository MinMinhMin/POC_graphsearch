# Knowledge Graph POC: domain People & Lifestyle

Dựng knowledge graph từ `data/branch_B.jsonl` (101.153 bản ghi tiếng Việt sau khi bỏ bản chép): tách node người, tổ chức, địa điểm từ tên và mô tả của bản ghi, gom các lần nhắc cùng một thực thể, rồi tìm quan hệ giữa chúng, kèm bằng chứng trích nguyên văn. Yêu cầu gốc: [docs/brief.md](docs/brief.md).

> **Chưa có nhãn người.** Mọi con số "đúng/sai" trong tài liệu do máy chấm (Codex chấm mù, Claude đọc lại). Phần graph database và truy vấn nhiều bước chưa làm.

## 1. Luồng xử lý

```
data/branch_B.jsonl
  └─ tách node   src.entity build     NlpHUST → nodes.jsonl, id_map.jsonl   (Person, Organization, Location, Other)
      └─ gom     src.entity group     mỗi loại một mô hình → membership, persons / organizations / locations
          └─ quan hệ  src.relation extract   model trên máy → Jev có/không → Jev chọn loại → edges.jsonl
              └─ graph  src.relation export  → graph.json          (nạp vào graph database: chưa làm)
```

Mỗi bước đọc file của bước trước trong `out/` và ghi thêm file mới; node gốc không bị sửa khi gom. Định dạng file, quy tắc ID, kiểm cạnh, cách dựng graph: [docs/contract.md](docs/contract.md).

## 2. Tình trạng

Số đo trên `out/multi-update` (08/12/2026, ba loại node), trừ khi ghi khác.

| Bước | Trạng thái | Kết quả chính | Báo cáo |
|---|---|---|---|
| Tách node | xong | 49.866 người, 42.771 tổ chức, 67.794 địa điểm, 28.105 `Other`; đúng loại 95–96% (mẫu 80 node mỗi loại) | [node-extraction](docs/reports/node-extraction.md), [multi-type](docs/reports/multi-type.md) |
| Gom người | xong, dạy trên tập Wikipedia chia lẫn | 49.866 node thành 29.905 người | [grouping-person](docs/reports/grouping-person.md) |
| Gom tổ chức | xong, đạt mức người dùng chọn (mỗi nhóm cặp đúng trên 85%) | 42.771 node thành 32.581 tổ chức | [grouping-organization](docs/reports/grouping-organization.md) |
| Gom địa điểm | xong, còn tên bị chia nhiều nhóm | 67.794 node thành 10.683 địa điểm | [grouping-location](docs/reports/grouping-location.md) |
| Quan hệ | xong cho sáu cặp loại | 14.712 cạnh, trong đó 6.571 cạnh người – tổ chức (5.007 có chức vụ); người – người: 1.403 cạnh trên `out/` | [relation](docs/reports/relation.md), [multi-type](docs/reports/multi-type.md) |
| Graph database, truy vấn nhiều bước | chưa làm | `src/graph/` và `docker-compose.yml` mới là chỗ giữ | [handoff](docs/handoff/graph-query.md) |

Việc còn mở: nhãn người cho mọi bước; giấy phép model NlpHUST chưa rõ; gom người chưa dạy lại trên tập chia sạch; ngưỡng quan hệ chưa chỉnh cho các cặp loại có tổ chức và địa điểm.

## 3. Cấu trúc repo

| Thư mục | Nội dung |
|---|---|
| `src/entity/` | tách node, gom, giao diện Streamlit ([README](src/entity/README.md)) |
| `src/relation/` | tìm quan hệ, xuất `graph.json` ([README](src/relation/README.md)) |
| `src/graph/` | chỗ giữ cho phần graph database, chưa có mã |
| `contract/` | schema, quy tắc ID và kiểm cạnh, dựng graph, kiểm file; `audit/` là script kiểm data |
| `ontology/` | `node_types.yaml`, `mention_types.yaml`, `relation_types.yaml` |
| `fixtures/` | dữ liệu mẫu và đầu ra mong đợi ([README](fixtures/README.md)) |
| `eval/` | nhãn máy và bộ đo của từng bước |
| `queries/` | kịch bản truy vấn mẫu |
| `spikes/multitype/` | thử nghiệm bỏ đi, không phải mã sản phẩm |
| `docs/` | tài liệu, xem mục 5 |
| `data/`, `out/` | dữ liệu đầu vào và kết quả sinh ra; không vào Git |

## 4. Cài đặt và chạy

```bash
python3 -m venv .venv
.venv/bin/pip install -r src/entity/requirements-model.txt -r src/entity/requirements-ui.txt -r src/relation/requirements.txt
.venv/bin/python -m src.entity fetch-models            # model tách node, một lần
.venv/bin/python -m src.relation fetch-model           # model lọc quan hệ, khoảng 1,3 GB
cp .env.example .env                                   # thêm TYPE_SAFE_API_KEY (quan hệ) và CLOUD_* (kiểm bằng LLM) nếu dùng
```

Đã chạy trên RTX 4050 Laptop 6 GB; máy CPU xem ghi chú trong [src/entity/README.md](src/entity/README.md). Đặt file dữ liệu ở `data/branch_B.jsonl` (file gốc 111.335 dòng thì chạy `python -m src.entity dedup` một lần).

```bash
.venv/bin/python -m src.entity build --types Person Organization Location --update-ontology   # tách node
.venv/bin/python -m src.entity group --type Person                                           # gom, mỗi loại một lệnh
.venv/bin/python -m src.relation extract --types Person Organization Location --update-ontology
.venv/bin/python -m contract.check --dir out --data data/branch_B.jsonl --ontology ontology
.venv/bin/streamlit run src/entity/ui/app.py           # giao diện từ file raw tới graph.json
```

Mặc định `--types` chỉ có `Person`. Mô hình gom của tổ chức và địa điểm cần dạy trước ([docs/methods/grouping-data.md](docs/methods/grouping-data.md)); lệnh đầy đủ ở README của từng thư mục `src/`.

Kiểm thử:

```bash
python3 -m unittest discover -s contract/tests -t .
.venv/bin/python -m unittest discover -s src/entity/tests -t .
.venv/bin/python -m unittest discover -s src/relation/tests -t .
```

## 5. Tài liệu

| Tài liệu | Nội dung |
|---|---|
| [docs/brief.md](docs/brief.md) | đề bài, sản phẩm bàn giao và vị trí hiện tại của từng sản phẩm |
| [docs/contract.md](docs/contract.md) | định dạng file giữa các bước, quy tắc ID, kiểm cạnh, dựng graph, cờ lỗi data |
| [docs/ontology/nodes.md](docs/ontology/nodes.md), [relations.md](docs/ontology/relations.md) | loại node, 16 quan hệ người – người |
| [docs/methods/node-extraction.md](docs/methods/node-extraction.md) | tách node: luồng, quy tắc, lỗi đã thấy |
| [docs/methods/grouping.md](docs/methods/grouping.md), [grouping-data.md](docs/methods/grouping-data.md) | gom node: mô hình, ngưỡng, cổng đo; dựng dữ liệu dạy từ Wikipedia |
| [docs/methods/multi-type.md](docs/methods/multi-type.md) | mở rộng sang tổ chức và địa điểm, hồ sơ quan hệ theo cặp loại |
| [docs/reports/](docs/reports/) | số đo từng bước: kiểm data, tách node, gom (người, tổ chức, địa điểm), quan hệ, đợt chạy ba loại node |
| [docs/handoff/graph-query.md](docs/handoff/graph-query.md) | bàn giao cho phần graph và truy vấn: dữ liệu có hình dạng gì, chỗ cần sửa |
| [src/entity/README.md](src/entity/README.md), [src/relation/README.md](src/relation/README.md) | cách chạy từng lệnh, file sinh ra, giao diện |

## 6. Dữ liệu và bảo mật

- `data/` và `out/` nằm ngoài Git. Data có tên người thật nên repo cần để private.
- Khóa API chỉ ở `.env` (ignore), không đưa vào mã hay log.
- Hai bước gửi dữ liệu ra ngoài: câu hỏi quan hệ tới Jev (`api.typesafe.ai`, tính tiền) và mẫu chấm tới Codex. Nội dung gửi và tổng chi phí: [docs/reports/multi-type.md](docs/reports/multi-type.md) mục 7 và 9.
- Đáp án của LLM không được ghi vào `eval/` như nhãn người.
