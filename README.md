# Knowledge Graph POC: domain People & Lifestyle

Dựng knowledge graph từ `data/branch_B.jsonl` (101.153 bản ghi tiếng Việt sau khi bỏ bản chép): tách node người, tổ chức, địa điểm từ tên và mô tả của bản ghi, gom các lần nhắc cùng một thực thể, rồi tìm quan hệ giữa chúng, kèm bằng chứng trích nguyên văn. Yêu cầu gốc: [docs/brief.md](docs/brief.md).

> **Chưa có nhãn người.** Mọi con số "đúng/sai" trong tài liệu do máy chấm (Codex chấm mù, Claude đọc lại). Hỏi đáp trên graph đo bằng bộ câu hỏi do nhóm và công cụ AI soạn, chưa có tập giữ kín.

## 1. Luồng xử lý

```
data/branch_B.jsonl
  └─ tách node   src.entity build     NlpHUST → nodes.jsonl, id_map.jsonl   (Person, Organization, Location, Other)
      └─ gom     src.entity group     mỗi loại một mô hình → membership, persons / organizations / locations
          └─ quan hệ  src.relation extract   model trên máy → Jev có/không → Jev chọn loại → edges.jsonl
              └─ graph  src.relation export  → graph.json
                  └─ nạp    src.graph load    → Neo4j
                      └─ hỏi đáp  câu hỏi tiếng Việt → kế hoạch → Cypher có tham số → trả lời kèm bằng chứng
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
| Graph database, hỏi đáp nhiều bước | xong, chạy trên Neo4j 5.26 | chế độ Cân bằng đúng 86,7% trên 497 câu (chấm đầu–cuối), 83% số câu không gọi LLM, trung vị 29 ms; bộ câu hỏi chưa giữ kín | [graph-query](docs/reports/graph-query.md), [graph-db](docs/reports/graph-db.md), [dữ liệu thật](docs/reports/graph-query-real-data.md) |

Việc còn mở: nhãn người cho mọi bước; tập câu hỏi giữ kín cho hỏi đáp; giấy phép model NlpHUST chưa rõ; gom người chưa dạy lại trên tập chia sạch; ngưỡng quan hệ chưa chỉnh cho các cặp loại có tổ chức và địa điểm.

## 3. Cấu trúc repo

| Thư mục | Nội dung |
|---|---|
| `src/entity/` | tách node, gom, giao diện Streamlit ([README](src/entity/README.md)) |
| `src/relation/` | tìm quan hệ, xuất `graph.json` ([README](src/relation/README.md)) |
| `src/graph/` | nạp vào Neo4j, hiểu câu hỏi tiếng Việt, sinh và chạy Cypher ([README](src/graph/README.md)) |
| `src/ui/` | giao diện Streamlit hỏi đáp trên graph |
| `contract/` | schema, quy tắc ID và kiểm cạnh, dựng graph, kiểm file; `audit/` là script kiểm data |
| `ontology/` | `node_types.yaml`, `mention_types.yaml`, `relation_types.yaml` |
| `fixtures/` | dữ liệu mẫu và đầu ra mong đợi ([README](fixtures/README.md)) |
| `eval/` | nhãn máy và bộ đo của từng bước; `eval/graph/` là bộ câu hỏi và dữ liệu mock của hỏi đáp ([README](eval/graph/bench/README.md)) |
| `queries/` | kịch bản truy vấn mẫu |
| `docker-compose.yml`, `run.sh`, `load_real_data.py` | chạy Neo4j, nạp dữ liệu và mở giao diện hỏi đáp |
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

Hỏi đáp trên graph (cần Docker hoặc Podman; `run.sh` tự chọn engine):

```bash
.venv/bin/pip install -r src/graph/requirements.txt -r src/ui/requirements.txt
./run.sh all                    # bật Neo4j, nạp data/ nếu database rỗng, mở giao diện ở http://127.0.0.1:8501
./run.sh load mockb --reset      # hoặc nạp bộ mock eval/graph/mockb để thử, không cần data thật
```

Chế độ có LLM cần `CLOUD_*` trong `.env`; không có thì chọn "Không dùng LLM" trên giao diện. Lệnh `nl`, `nlbench`, `retrieval` và các biến cấu hình: [src/graph/README.md](src/graph/README.md).

Kiểm thử:

```bash
python3 -m unittest discover -s contract/tests -t .
.venv/bin/python -m unittest discover -s src/entity/tests -t .
.venv/bin/python -m unittest discover -s src/relation/tests -t .
.venv/bin/python -m unittest discover -s src/graph/tests -t .      # test cần Neo4j thật chạy khi đặt NEO4J_TEST=1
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
| [docs/methods/graph-query.md](docs/methods/graph-query.md), [graph-query-rerank.md](docs/methods/graph-query-rerank.md) | hỏi đáp: từng luồng từ câu hỏi tới câu trả lời; tầng 1.5 reranker |
| [docs/reports/](docs/reports/) | số đo từng bước: kiểm data, tách node, gom (người, tổ chức, địa điểm), quan hệ, đợt chạy ba loại node; chọn graph database; hỏi đáp ([graph-query](docs/reports/graph-query.md), [phân tích data](docs/reports/graph-query-data-analysis.md), [data thật so với mock](docs/reports/graph-query-real-data.md)) |
| [docs/handoff/graph-query.md](docs/handoff/graph-query.md) | bàn giao dữ liệu cho phần graph: hình dạng file, mã băm, quy tắc nạp người đã gom |
| [docs/research/](docs/research/) | tổng hợp tài liệu ngoài cho hỏi đáp: hiểu câu hỏi nhiều bước ít gọi LLM, text-to-Cypher khi triển khai |
| [docs/slides/graph-query.md](docs/slides/graph-query.md) | nội dung slide và kịch bản demo hỏi đáp |
| [src/entity/README.md](src/entity/README.md), [src/relation/README.md](src/relation/README.md) | cách chạy từng lệnh, file sinh ra, giao diện |

## 6. Dữ liệu và bảo mật

- `data/` và `out/` nằm ngoài Git. Data có tên người thật nên repo cần để private.
- Khóa API chỉ ở `.env` (ignore), không đưa vào mã hay log.
- Ba chỗ gửi dữ liệu ra ngoài: câu hỏi quan hệ tới Jev (`api.typesafe.ai`, tính tiền), mẫu chấm tới Codex, và câu hỏi của người dùng (kèm tên trong câu, không kèm dữ liệu graph) tới endpoint `CLOUD_*` khi hỏi đáp ở chế độ có LLM. Nội dung gửi và tổng chi phí: [docs/reports/multi-type.md](docs/reports/multi-type.md) mục 7 và 9; hỏi đáp: [docs/reports/graph-query.md](docs/reports/graph-query.md) mục 5.
- Đáp án của LLM không được ghi vào `eval/` như nhãn người.
