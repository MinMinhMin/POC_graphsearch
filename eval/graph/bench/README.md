# eval/graph/bench

## Trạng thái 08/12/2026: bộ nào còn dùng

Từ 08/12 hệ thống chỉ còn ba chế độ `rank | rules | llm` (gỡ `auto`, `pick`, `frame`); debug trên graph ĐÃ LÀM SẠCH
(`load_real_data.py --clean --reset`), đáp án đổi sang graph đó bằng `rebase_answers.py` (ra `out/clean/bench/`, không commit).
Số đo của `auto`/`pick` ở các mục bên dưới là lịch sử, chạy lại phải về commit cũ.

| Bộ | Vai trò hiện tại |
|---|---|
| `contract/` (dev) | Bộ chính để chỉnh: đo `rules`, `rank` không LLM sau mỗi thay đổi |
| `dev_free/` | Câu tự do để chỉnh `rank` và ngưỡng biên. 08/12: chạy trên graph sạch báo thiếu 1 node đáp án, cần dựng lại đáp án |
| `multitype/`, `realb/fresh*`, contract `test`/`fresh` | Đã chạy và mổ lỗi: KHÔNG còn sạch, chỉ để tham chiếu |
| `realb/` | Nguồn sinh `contract/` (`realb/to_contract.py`); giữ nguyên |
| silver, mockb, mockb sinh, mockb chức vụ | Hồi quy cho test đơn vị (nhiều test đọc thẳng các thư mục này); không báo như chất lượng trên data thật |

Còn thiếu: một tập giữ kín MỚI do người khác viết (hoặc câu thật từ giao diện) trước khi chốt kiến trúc.

## Mô tả gốc

Bộ câu hỏi tiếng Việt có đáp án độc lập, để chấm bộ phân tích câu hỏi (`src/graph/nl.py`) và engine (`src/graph/engine.py`) ở bốn chế độ `rules`, `llm`, `auto`, `pick`. Năm bộ, ba dataset. **Từ 06/12/2026 bộ chính là `realb` (data thật)**; silver và mockb giữ làm bộ hồi quy:

| Bộ | Dataset | Câu | Nhóm | Thư mục |
|---|---|---|---|---|
| silver | `eval/graph/silver` (97 node, 85 quan hệ, cạnh do Claude gán) | 55 | 35 | `eval/graph/bench/` |
| mockb | `eval/graph/mockb` (705 node, 705 quan hệ, dựng từ `data/branch_B.jsonl` rồi gộp bản trùng, xem `eval/graph/mockb/README.md`) | 120 | 80 | `eval/graph/bench/mockb/` |
| mockb sinh | cùng graph mockb; đường đi lấy mẫu từ graph, câu do máy ghép (không ai viết tay) | 324 | 108 | `eval/graph/bench/mockb/generated/` |
| mockb chức vụ | cùng graph mockb; câu có chức vụ, thành tích, vị trí ("Ai là chủ tịch Vingroup?"), khung câu cố định | 159 | 55 | `eval/graph/bench/mockb/roles/` |
| **realb** | `eval/graph/realb` (27.353 node người, 1.403 quan hệ người–người do model trích; xem `eval/graph/realb/README.md`); khung câu cố định, đáp án duyệt thẳng từ file jsonl | 641 | 224 | `eval/graph/bench/realb/` |

Silver dùng cho kiểm thử hồi quy trên graph nhỏ, chạy nhanh. Mockb có hub lớn (một tổ chức 57 người), tên trùng hẳn, thuộc tính `birth_year`, nên lộ ra lỗi mà silver không có.

**Cập nhật 2026-12-06 (mockb v2).** `branch_B` được dọn 10.182 bản ghi trùng, nên mockb đã gộp bản trùng (`eval/graph/mockb/dedupe_mockb.py`) và ba bộ trên mockb dựng lại trên graph mới:
mockb viết tay vẫn 120 câu, 80 nhóm (34 câu đổi tập đáp án; câu M12 có `limit: 25` vì hub lớn nhất còn 35 người, không còn vượt giới hạn 50); roles vẫn 159 câu, 55 nhóm;
bộ sinh còn 315 câu, 105 nhóm và **mất `plays_for`, `participates_in`** do bước kiểm cách nói của LLM loại hai quan hệ này. **Mọi số đo ở phần Kết quả và Bộ sinh/chức vụ bên dưới là số trên mockb v1 (graph cũ):
không so với số trên v2.** Câu hỏi v2 là câu mới trên graph mới, nhưng luật và prompt từng được chỉnh trên dev cũ và khung câu của roles không đổi, nên tập `test` v2 không sạch hoàn toàn: ghi rõ khi đo. Chưa chạy `test` v2 lần nào.
Đối chiếu data thật và kế hoạch: `docs/query-scope/real-data-audit-and-plan.md`.

**Đáp án chưa người duyệt.** Mọi câu mang `review: claude-mock` cho tới khi có người chấm bằng `review.html`: node xuất phát, chuỗi quan hệ và tập node cuối do Claude ghi, dựa trên cạnh cũng do Claude gán (silver) hoặc do luật trích (mockb). Cần người đọc lại trước khi coi là gold.

## Nội dung

| File | Nội dung |
|---|---|
| `make_bench.py` | SPEC của silver (câu hỏi, node xuất phát, chuỗi) và hàm tự tính đáp án trên graph. `--dataset mockb` dùng `spec_mockb.py`. Sinh `questions.yaml` |
| `spec_mockb.py` | SPEC của mockb, gồm tập `fresh` (cuối file) |
| `questions.yaml`, `mockb/questions.yaml` | Câu hỏi đã sinh. Không sửa tay |
| `make_generated.py`, `mockb/generated/` | Bộ thứ ba: câu hỏi sinh từ đường đi trong graph mockb, không ai viết tay (xem phần Bộ sinh từ đường đi) |
| `make_roles.py`, `mockb/roles/` | Bộ thứ tư: câu hỏi lọc theo thuộc tính của cạnh (xem phần Lọc theo chức vụ, thành tích, vị trí) |
| `realb/make_kin.py`, `realb/rawgraph.py`, `realb/questions.yaml` | Bộ thứ năm (data thật): khung câu về họ hàng và xã hội, kèm giới tính; `rawgraph.py` tính đáp án đọc thẳng jsonl của realb, không qua engine hay Cypher |
| `make_review.py`, `review.html`, `mockb/review.html` | Trang để người duyệt chấm đáp án (mở thẳng trong trình duyệt, không cần mạng) |
| `reviews.json`, `mockb/reviews.json` | Kết quả chấm xuất từ `review.html` (chưa có cho tới khi có người chấm) |
| `baseline/nlbench.{json,md}`, `mockb/baseline/nlbench.{json,md}` | Kết quả lần chạy cuối của ba chế độ; `json` dùng làm mốc hồi quy |
| `baseline/before-fixes/`, `baseline/before-mockb/`, `mockb/baseline/before-tuning/`, `mockb/baseline/fresh-once/` | Các lần chạy trước, để so trước và sau (xem phần Kết quả) |
| `mockb/generated/baseline/nlbench.{json,md}`, `.../dev-before-pick-tuning/`, `.../dev-after-pick-tuning/` | Bộ sinh: lần chạy `test` duy nhất của cả bốn chế độ; dev trước và sau khi chỉnh `pick` |

## Quy ước

- **Nhóm và tập.** Các biến thể của một câu chung `group`, chung đáp án, chung tập. Chia theo nhóm, phân tầng theo loại câu (`kind`), xếp theo băm md5, xen kẽ `dev` và `test`. Chỉnh luật và prompt trên `dev`; `test` chỉ để chấm. Mockb có thêm tập `fresh`: nhóm viết sau khi luật đã chỉnh xong, khai sẵn tập, chỉ chạy một lần để báo số.
- **Đáp án độc lập.** `make_bench.py` tự duyệt cạnh, không dùng `query.py`, `nl.py`, Cypher hay Neo4j. Ngữ nghĩa như `query.py`: kết quả không lặp, không gồm node xuất phát, một cạnh không đi hai lần trong một đường. Cạnh trùng lặp (cùng loại, nguồn, đích) tính là một; chỗ nào cách tính này làm đáp án khác Cypher thì ghi vào `note`. Test so với `query.traverse` trên mọi câu có chuỗi.
- **Đạt hay không.**
  - `answer` và `empty`: đúng node xuất phát, đúng chuỗi, đúng tập node cuối. Danh sách dài hơn giới hạn (mặc định 50) chỉ đạt khi engine báo `truncated` và mọi dòng trả về đều đúng.
  - `ambiguous`: engine phải hỏi lại (`status: choose`) với đúng tập ứng viên. Chỉ báo "cùng tên gốc còn ..." mà vẫn trả lời là sai (`flagged_only`); người dùng đã gõ phần phân biệt trong ngoặc thì không được hỏi lại (`false_ask`).
  - `out_of_scope`: engine phải từ chối (`error`, `not_found` hoặc `no_info`); trả về các quan hệ quanh thực thể tính là sai.
  - `attribute` (mockb): `expected_value` là giá trị graph đang lưu. Có giá trị thì phải trả đúng giá trị đó; `null` nghĩa là graph không có, phải trả `no_info`, trả số khác là đoán bừa.
  - `overview` (mockb): câu chỉ nêu thực thể ("X là ai?"), engine phải hiểu là hỏi tổng quan (chuỗi rỗng).
- **Nhãn lỗi.** `no_plan`, `wrong_node`, `wrong_chain`, `wrong_filter`, `attribute`, `ambiguity`, `scope`, `extra_results`, `missing_results`; định nghĩa đầy đủ ở đầu `src/graph/nlbench.py`. Thừa hay thiếu kết quả chỉ gán khi node xuất phát và chuỗi đều đúng.

## Bộ sinh từ đường đi (`mockb/generated/`)

Hai bộ trên do cùng một người (Claude) viết câu hỏi, đáp án và luật, nên dù tách dev, test, fresh thì điểm của luật vẫn là
điểm tự chấm. Bộ này bỏ khâu viết tay câu hỏi, đáp án và luật:

1. Lấy mẫu ngẫu nhiên (hạt giống cố định) đường đi 1 đến 3 bước, cả xuôi và ngược, trên cạnh thật của graph mockb; thêm một
   phần nhỏ chuỗi hợp lệ theo ontology mà cho kết quả rỗng. Bỏ quan hệ đối xứng (`spouse_of`: bộ chấm so chuỗi từng ký tự).
2. Node xuất phát phải có tên duy nhất (cả khi bỏ dấu) và không dài hơn 45 ký tự, để câu hỏi không mơ hồ.
3. Đáp án = `expected_nodes` (duyệt thẳng cạnh, như hai bộ trên). Tối đa 40 đáp án mỗi câu.
4. **Câu hỏi do máy ghép, không do LLM viết.** Thử cho LLM viết câu từ đường đi đã thất bại: gpt-4o-mini rút gọn chuỗi 3 bước
   thành 1 bước và đảo chiều, còn bước kiểm lại bằng cùng model chấp nhận chính những câu sai đó. Thiết kế hiện tại:
   - LLM chỉ viết, một lần cho mỗi quan hệ, hai danh sách cách nói: `afters` (cụm động từ: "làm việc tại") và `nouns` (danh từ vai
     trò của đối tượng: "nơi làm việc"). Prompt nêu rõ A là chủ thể, B là đối tượng và đưa câu điền chỗ trống.
   - **Chiều nằm ở ngữ pháp, không do LLM quyết định.** Bước ngược (X là đối tượng): `<danh từ loại> <after> X` ("những người
     làm việc tại X"). Bước xuôi (X là chủ thể): `<noun> của X` ("nơi làm việc của X"). X luôn đứng cuối cụm, bước sau lồng vào
     chỗ của X, nên câu 3 bước có đủ 3 bước theo cấu trúc và không thể bị rút gọn.
   - Mỗi cách nói của LLM được kiểm trên 3 cặp tên (cạnh thật có tên rời nhau; thiếu thì tên giả cùng loại node): câu "A <cách nói> B"
     hoặc "B là <noun> của A" phải CÙNG NGHĨA với "A <nhãn> B", và câu đối chứng đảo chủ thể với đối tượng phải KHÁC NGHĨA. Cần đạt
     ít nhất 2/3 cặp. Đối chứng chặn thói luôn trả lời "cùng nghĩa". Quan hệ nào không còn đủ 3 cách nói mỗi loại thì bị loại khỏi bộ
     (không hạ ngưỡng). Lần sinh hiện tại giữ cả 6 quan hệ có cạnh: `works_for`, `plays_for`, `studied_at`, `participates_in`,
     `part_of`, `subsidiary_of`. `owns`, `develops`, `organizes`, `hosts` không có cạnh trong mockb nên không xuất hiện.
   - Một lượt LLM nữa thẩm định hai câu có khung câu thật của từng nhóm có nghĩa rõ ràng không; chỉ nhóm cả hai câu hợp lý mới giữ.
   - Ba biến thể mỗi nhóm: `dau` ("Cho biết ..."), `dien_dat` ("Hãy liệt kê ...", cách nói khác), `khong_dau` (cụm trần, bỏ dấu, chữ thường).
5. Chia dev và test theo nhóm, xen kẽ trong từng (loại, số bước). Phản hồi LLM lưu ở `generated/llm_cache.json`: chạy lại
   `make_generated.py` ra đúng bộ cũ, không gọi mạng (`--check` kiểm điều đó).

```bash
python eval/graph/bench/make_generated.py                          # cần CLOUD_* hợp lệ trong .env; ghi generated/questions.yaml
python eval/graph/bench/make_generated.py --check                  # dựng lại từ bộ nhớ đệm, so với file đã ghi
python eval/graph/bench/make_review.py --dataset mockb-gen         # review.html để người đọc và chấm từng nhóm
python -m src.graph nlbench --ontology eval/graph/mockb --questions eval/graph/bench/mockb/generated/questions.yaml --split dev --modes rules,llm,auto,pick
```

Bộ hiện có 324 câu, 108 nhóm (dev 165 câu, test 159 câu): trả lời 1 bước 26 nhóm, 2 bước 40, 3 bước 30; rỗng 1 bước 5, 2 bước 7.
Số bước chia theo quan hệ rất lệch (theo cạnh có trong graph): `works_for` 72 bước, `participates_in` 49, `studied_at` 47,
`plays_for` 40, `subsidiary_of` 4, `part_of` 3, nên hai quan hệ cuối gần như chưa được đo.

**Điểm yếu đã biết, cần người duyệt:**
- (a) Câu ghép đúng nghĩa theo cấu trúc nhưng cứng và hơi lạ ("những người tham gia học đơn vị công tác của X"): người dùng thật sẽ
  hỏi tự nhiên hơn, nên điểm trên bộ này có thể thấp hơn hoặc lệch so với điểm trên câu thật.
- (b) Cách nói do LLM viết và LLM kiểm cùng một họ model, nên bước kiểm nghĩa có thể nhận cách nói lỏng hơn nhãn gốc (ví dụ
  "được sở hữu bởi" được nhận làm cách nói của `part_of`). Chiều thì đã chặn bằng đối chứng và ngữ pháp, nghĩa chính xác thì chưa.
- (c) Mẫu được chọn: chỉ nhóm cả hai câu "hợp lý" mới được giữ, nên câu quá kỳ quặc đã bị loại (lần sinh này chỉ loại 1 nhóm).
- (d) `llm` và `pick` cùng họ model với người viết cách nói, nên lỗi có thể tương quan. Mọi câu mang `review: llm-generated` cho
  tới khi có người chấm bằng `review.html`.
- (e) Đường đi lấy mẫu ngẫu nhiên không phản ánh tần suất câu hỏi thật.

Ưu điểm so với hai bộ trên: không ai tuyển câu hỏi theo luật đang có, và luật, prompt `llm`, prompt `pick` chưa từng thấy bộ này.

**Kỷ luật đo cho bộ này:** chạy `--split dev` để xem lỗi và chỉnh `pick`; KHÔNG chạy `--split test` cho tới khi hết chỉnh,
rồi chạy đúng một lần cho cả bốn chế độ và ghi số đó. `rules`, `llm`, `auto` không được chỉnh theo bộ này; số của chúng là
số đo nguyên trạng.

**Trạng thái:** đã sinh, `--check` khớp, `review.html` đã dựng (chưa người nào chấm). Đã đo: dev (chỉnh `pick`) rồi `test` đúng một lần, số ở phần Kết quả. Tập `test` này giờ đã dùng; chạy lại để chỉnh tiếp thì số sau đó không còn là số đo sạch.

## Dữ liệu thật (`realb/`)

Bộ thứ năm, dựng ngày 06/12/2026 sau khi nhóm relation giao 1.403 cạnh thật. Khác mockb ở chỗ cạnh nối **người với người** (16 quan hệ, 10 đối xứng, 6 có hướng), do model trích
(độ tin cậy 0,2 đến 1,0), **không có thuộc tính cạnh**, và câu hỏi nhiều khi kèm giới tính ("con trai của X", "vợ của X"). Bộ này đo đúng những thứ đó.

```bash
python eval/graph/bench/realb/make_kin.py            # dựng lại questions.yaml (cần eval/graph/realb/*.jsonl: make_realb.py dựng từ data/)
python eval/graph/bench/realb/make_kin.py --check    # đáp án đã ghi còn khớp graph không
./run.sh load realb --reset                          # nạp realb vào Neo4j rồi mới chạy nlbench
python -m src.graph nlbench --questions eval/graph/bench/realb/questions.yaml --split dev --modes rules,llm,auto,pick
```

**Cách dựng.** 641 câu, 224 nhóm (dev 356 câu, test 285 câu), chia theo nhóm bằng md5. Mỗi nhóm là một khung câu cố định nhân một người, ba biến thể (có dấu, không dấu, diễn đạt khác) chung đáp án.
Người được chọn theo băm md5 của (khung, node_id), không chọn theo việc luật trả lời đúng hay không, và phải có tên duy nhất (kể cả khi bỏ dấu, bỏ chức danh "Bà", "Ông" và phần trong ngoặc).
Khung phải có ít nhất 8 người xuất phát; bốn khung thiếu người (bạn bè 5, người yêu 6, vợ chồng của anh em 5, anh em của cha mẹ 5) bị bỏ, nên **các quan hệ hai bước của họ hàng rất ít** (12 câu hai bước trong dev).
Có thêm câu đáp án rỗng (**chỉ nằm trong dev: 23 nhóm, 69 câu; tập test không có câu đáp án rỗng nào**: lỗi của bộ sinh, mỗi cặp (loại, khung) chỉ có một nhóm rỗng nên phép xen kẽ dev/test luôn xếp nó vào dev; chưa sửa vì dựng lại sẽ đổi tập test đã chạy), câu trùng tên (4 câu mỗi tập), câu hỏi thuộc tính, "X là ai" (12 câu mỗi tập) và câu ngoài phạm vi (3 câu mỗi tập).

**Đáp án.** `rawgraph.py` đọc thẳng `nodes.jsonl`, `edges.jsonl`, `mention_map.jsonl` của realb; gộp cạnh trùng lấy độ tin cậy lớn nhất; chỉ tính cạnh có độ tin cậy từ 0,5; bộ lọc giới tính loại node chưa rõ giới tính
(không đoán). Đối chiếu độc lập: `rules` đạt 356/356 trên dev nghĩa là Cypher của engine và `rawgraph.py` cho cùng đáp án trên các câu đó; số kết quả bị ẩn dưới ngưỡng và số node chưa rõ giới tính
(ghi chú của engine) được đối chiếu thêm với `rawgraph.py` trên 107 câu dev, không lệch câu nào.

### Kết quả (gpt-4o-mini, 06/12/2026)

| | Dev (356 câu) | **Test (285 câu), chạy một lần** |
|---|---|---|
| rules | 356/356 | **284/285** (99,6%) |
| llm | 175, rồi 275 sau một vòng chỉnh prompt (77%) | **222/285** (78%) |
| auto | 356/356 | **283/285** (99,3%) |
| pick | 261, rồi 287 sau một vòng chỉnh prompt (81%) | **220/285** (77%) |

Latency p50 (test): rules 8,9 ms; auto 8,5 ms; llm 1.490 ms; pick 1.660 ms. Báo cáo đầy đủ: `realb/baseline/test-once/nlbench.{md,json}`.

**Lỗi còn lại trên test (không sửa, vì đã xem):**
- rules: 1 câu (P110-2, không dấu): "ho hang cua le si la nhung ai" bị đọc thành người tên "Sĩ Là" thay vì "Lê Sĩ". Tên không dấu gặp từ thường trùng tên riêng; auto chịu cùng lỗi.
- auto: thêm P206-1 "Trúc Lâm Trần Nhân Tông học ở trường nào?": luật không nhận ra nên hỏi LLM, LLM trả tổng quan về thực thể thay vì từ chối (ngoài phạm vi).
- llm: sai chiều quan hệ có hướng (học trò/thầy 9 câu, cấp trên/cấp dưới 6, đóng vai 4, người kế nhiệm), thêm giới tính khi câu không hỏi ("Cha mẹ của X" bị lọc nam hoặc nữ, 8 câu), nhầm "đồng nghiệp" với `same_group_as`.
- pick: sai chiều ở `performs_work_of` (9), `portrays` (8), `successor_of` (6); quên giới tính ở "cha của" (6); đọc "vợ của" thành `partner_of` (4); hỏi lại không cần ở câu thường (3); không từ chối được câu ngoài phạm vi (3/3 sai).

**Đã chỉnh những gì, trên tập nào.**
- `rules` và luật `social.py` chỉnh trên dev qua nhiều vòng (46 lỗi ban đầu: từ thường như "nhân", "gia", "thể hiện" trùng tên người, chiều của động từ "chỉ huy", "sinh năm nào" bị đọc là tên "Năm"...). Test chưa mở trước lần chạy này.
- `llm` và `pick`: **một** vòng chỉnh prompt trên dev (thêm ví dụ và câu nhấn mạnh giới tính cho "cha", "mẹ", "chị ruột"), làm llm 175 lên 275 và pick 261 lên 287 trên dev.
- **Sửa cách chấm, không phải mô hình hiểu tốt hơn:** quan hệ đối xứng (`spouse_of`, `sibling_of`, `relative_of`, `collaborates_with`...) viết `^spouse_of` hay `spouse_of` đều cho đúng cùng kết quả, nhưng bộ chấm so chuỗi chữ nên tính là sai chuỗi. Nay `nl.canonical_chain` bỏ dấu `^` trên bước đối xứng khi nhận kế hoạch từ LLM. Sửa này nằm trong cả số dev (sau) lẫn test. Ở lần chạy dev đầu, 49 trong 181 câu sai của llm chỉ khác ở dấu `^` trên quan hệ đối xứng (pick: 0), tức khoảng nửa mức tăng 175 lên 275 của llm là do sửa cách chấm, nửa còn lại do prompt giới tính; số llm trước và sau sửa không so thẳng được.
- Hai tập này giờ đều đã dùng: chỉnh tiếp theo dev thì được, chỉnh theo test thì khai là nhiễm.

**Phải đọc kèm số trên (đừng báo như chất lượng thật):**
- **Cùng một người viết khung câu, từ vựng của luật và đáp án** (Claude), cùng lúc. Điểm gần 100% của rules/auto đo "luật có khớp khung câu do chính người viết luật nghĩ ra" chứ không đo câu hỏi của người dùng thật. Tập `fresh` (vòng 2, bên dưới) cho số thật hơn: rules 42/54, auto 46/54.
- **Đáp án do máy tính từ cạnh do model trích** (`review: claude-mock`), chưa có người duyệt. Điểm cao nghĩa là engine trả đúng những gì cạnh nói ở độ tin cậy từ 0,5, **không** nghĩa là quan hệ đó đúng ngoài đời. Hai mẫu người chấm còn thiếu: độ chính xác của cạnh (đọc tay 27 cạnh: dưới 0,5 khoảng nửa sai hoặc yếu, 0,5 đến 0,8 phần lớn đúng) và độ chính xác của giới tính suy từ mô tả.
- Ngưỡng 0,5 là mặc định tạm, chọn từ đọc tay 27 cạnh, chưa phải số đo.
- 285 câu chỉ có 100 nhóm (mỗi nhóm ba biến thể giống nhau về ý), nên một lỗi nhóm kéo ba câu; đừng đọc 99,6% và 99,3% như số chính xác đến một chữ số thập phân. Câu ngoài phạm vi chỉ có 3 câu, câu trùng tên 4 câu.
- **Điểm test không đo câu đáp án rỗng** (không có câu nào trong test), tức không đo việc engine tự thêm người không có trong cạnh hay hiểu lầm ngưỡng 0,5; phần này chỉ có số dev (rules 69/69).
- Không dấu là biến thể khó nhất với LLM (llm 59/93, pick 60/93 so với 85/100 và 84/100 ở có dấu).
- Chưa thử quy mô trên 100 nghìn node và chưa đo p95 với cache lạnh.

### Vòng 2 (06/12/2026 chiều): khớp theo dấu, ví dụ động, tập `fresh`

**Thay đổi, đều làm trước khi chạy `fresh`:**
- Luật so theo dấu (`nl._accent_pattern`): chữ có dấu trong câu chỉ khớp đúng chữ đó, chữ gõ không dấu vẫn khớp như trước. Hết lỗi "vô địch" thành `vợ`
  (mockb roles R007, R045, kể cả bản không dấu nhờ cụm giá trị lọc được che trước khi tìm cụm quan hệ), "bà" thành "ba" (cha), "lầy"/"lây" thành "lấy".
  "lấy" chỉ còn là kết hôn khi đi với người ("X lấy ai", "ai lấy X"). Dev rules realb vẫn 356/356.
- `llm` và `pick`: prompt của mỗi câu có thêm tên đã tra được trong graph ("tu suong" khớp node "Tú Sương", chép đúng chữ này làm entity) và
  2 đến 4 ví dụ gần câu nhất, chọn theo từ nội dung đã so theo dấu; mỗi ví dụ kèm ví dụ ngược chiều của cùng quan hệ (`nl.DYNAMIC_EXAMPLES`,
  `nl.question_context`). Một vòng chỉnh trên dev: **llm 275 lên 319/356, pick 287 lên 324/356**; câu không dấu llm 96/117, pick 102/117.
  Ví dụ trong ngân hàng viết gần khung câu của dev, nên số dev này là số đã chỉnh.

**Tập `fresh` (`realb/fresh/`, `make_fresh.py`):** 54 câu. Máy chọn ý cần hỏi (quan hệ, chiều, giới tính) và người (chưa có trong dev/test) theo băm;
gpt-4o-mini viết câu theo năm phong cách gõ (câu hỏi đủ dấu, văn nói, từ khóa, không dấu, từ khóa không dấu) mà không thấy `social.py` hay khung câu;
Claude duyệt, chỉ loại câu sai nghĩa (3/57: hai câu hai bước bị viết thành một bước, một câu hỏi thêm vụ việc), không sửa chữ (`fresh/review.yaml`).
Đáp án từ `rawgraph.py`. **Chạy MỘT lần** sau khi luật và prompt đóng băng (`fresh/baseline-once/`):

| | rules | auto | llm | pick |
|---|---|---|---|---|
| Fresh, 54 câu | 42 (78%) | **46 (85%)** | 40 (74%) | 41 (76%) |
| (so với test, khung câu) | 284/285 | 283/285 | 222/285 | 220/285 |

Đọc kết quả:
- **Luật rơi từ gần 100% xuống 78%** khi câu không do người viết luật nghĩ ra: thiếu cách nói ("làm chung với", "từng yêu", "đã đóng những nhân vật nào",
  "truyền nghề cho"), "thay" không dấu bị hiểu là "thầy" thay vì "thay thế" (kế nhiệm), "có ai đóng vai X" đảo chiều, "ai dưới quyền" đảo chiều,
  và từ thường trùng tên người ("phuc", "lam", "truyền") gây lỗi "hai thực thể". Đây là con số gần với chất lượng thật hơn số dev/test.
- `auto` tốt nhất (46): LLM vá được những câu luật không hiểu; nhưng "làm chung với" thì cả llm lẫn auto chọn `co_involved_with`, pick chọn `business_partner_of`.
- `llm`, `pick` vẫn sai giới tính (quên "vợ", "chồng", "cha", "mẹ"; thêm "nữ" cho "con") và lẫn `spouse_of` với `partner_of` ở "kết hôn với".
- F046 "Tai Tzu Ying doi dau voi ai": cả bốn chế độ hỏi lại chọn người dù bộ sinh coi tên là duy nhất; chưa xem kỹ là lỗi bộ sinh hay engine.
- 54 câu, một câu mỗi ý: sai số lớn (một câu là gần 2 điểm phần trăm). Người viết câu là cùng model với llm/pick; mô tả nhu cầu do người viết luật soạn và
  LLM đôi khi chép lại chữ của mô tả. Người duyệt là Claude.
- Tập fresh này **đã dùng**: sửa theo lỗi ở trên thì phải khai là nhiễm và cần một tập fresh mới.

### Vòng 3 (06/12/2026 tối): ablation bộ chọn ví dụ ViR² trên tập fresh mới

`realb/fresh_questions.yaml` (`make_fresh.py`, 76 câu = 38 câu x có dấu/không dấu, 38 nhóm; chỉ 4 câu hai bước). Code đóng băng theo
`realb/fresh2-once/FROZEN.sha256` (commit 9e79a31 + thay đổi chưa commit); chạy `realb/fresh2-once/run.sh`: lần 1 đủ rules, auto, llm, pick cho
4 selector, lần 2 và 3 chỉ llm, pick (đo dao động, không sửa gì giữa các lần). Tổng hợp: `realb/fresh2-once/summary.md` (`summarize.py`).

| Chế độ | fixed | semantic | vir2 | graph_vir2 |
|---|---|---|---|---|
| rules (1 lần) | 61 | 61 | 61 | 61 |
| auto (1 lần) | 63 | 65 | 67 | 66 |
| llm (3 lần: trung bình [khoảng]) | 48.0 [46–49] | 58.7 [58–59] | 58.0 [57–59] | 57.3 [57–58] |
| pick (3 lần) | 43.7 [43–44] | 59.7 [58–61] | 59.0 [59–59] | 60.7 [59–62] |

Đọc kết quả:
- **Có ví dụ động là chỗ được nhiều**: llm +10,7 câu, pick +16 câu so với `fixed`, rõ hơn hẳn dao động (mỗi cấu hình lật 4–7 câu giữa các lần).
- **semantic, vir2, graph_vir2 ngang nhau** trong mức dao động; phần cú pháp và phần "graph-aware" chưa có bằng chứng hơn `semantic`.
  Theo quy tắc đặt TRƯỚC khi chạy, selector mặc định đổi sang `semantic`; graph_vir2 giữ làm tùy chọn để thử khi có tập nhiều câu 2–3 bước.
- Các lần chạy này còn lỗi bất định của vir2 (thứ tự set theo hash seed, đã sửa sau đó: `_BM25Index.score` duyệt `sorted`), nên một phần dao
  động của vir2/graph_vir2 là do bộ chọn chứ không chỉ do LLM.
- rules 61/76 (80%), auto 63–67/76 (83–88%): khớp với fresh vòng 2 (78%, 85%). Lỗi chính của rules: `no_plan` 9 (cách nói chưa có).
- Hạn chế: cùng một người (Claude) viết `make_fresh.py` sau khi đã viết luật và kho ví dụ vir2, nên phần lớn từ trong khung câu luật đã biết
  (sạch về thực thể, không sạch về cách nói); 38 câu thật sự khác nhau; đáp án do máy tính từ cạnh model, chưa người duyệt.
- Tập này **đã dùng**: sửa theo lỗi của nó thì phải khai nhiễm.

## Dữ liệu contract (`contract/`), từ 06/12/2026 tối

Từ nay Neo4j nạp thẳng dữ liệu theo contract (`./run.sh load data --reset` = `load --in data --ontology ontology`): người đã gom theo
`persons.jsonl`, node `Other`, ontology chung 23 quan hệ. `realb` (bản chuyển đổi tạm) chỉ còn để so.

Bộ câu hỏi `contract/` sinh bằng `realb/to_contract.py`, **không viết câu mới**: giữ nguyên chữ và tập (dev, test, fresh) của ba file realb,
đổi id sang `person_id`, rồi tính LẠI phần vàng trên graph contract bằng luật của bộ sinh (không theo kết quả của hệ thống):

| File | Nguồn | Đã chạy |
|---|---|---|
| `contract/questions.yaml` | `realb/questions.yaml` (dev 356, test 285) | test: một lần trên realb |
| `contract/fresh_round2.yaml` | `realb/fresh/questions.yaml` (54) | một lần trên realb |
| `contract/fresh_round3.yaml` | `realb/fresh_questions.yaml` (76) | một vòng trên realb (`realb/fresh2-once/`, xem dưới) |

Kết quả chuyển đổi:
- **Không câu nào đổi đáp án**: mọi `expected` tính lại bằng `rawgraph.RawGraph.from_contract` trùng bản realb; thuộc tính suy ra
  (`src/graph/derive.py`) trùng 100% với realb trên 26.714 người.
- **74/641 câu dev/test, 4/54 và 4/76 câu fresh bị loại khỏi phần chấm** (trường `excluded` ghi lý do; `nlbench` bỏ qua như
  `review: rejected`): tên người xuất phát không còn qua luật CHỌN câu của bộ sinh (`make_kin.unique`: không node nào khác trùng tên
  hoặc bí danh, so không dấu, bỏ một từ đầu). Không gán lại thành `ambiguous`: luật chọn câu dè dặt hơn luật hỏi lại của engine. Ví dụ
  "Nguyễn Phúc Vĩnh Trinh" có bí danh "Nguyệt Đình" trùng một node khác, nhưng câu gõ "Nguyễn Phúc Vĩnh Trinh" thì chỉ có một người,
  engine trả lời là đúng. Lần chuyển đầu (gán lại 74 câu thành `ambiguous`) cho 33 câu "sai" giả, đã bỏ.
- Phần lớn node gây trùng là người **chỉ được nhắc tên, không có cạnh** mà nhóm entity chưa gộp vào người chính ("Nguyệt Đình" là bút
  danh của Nguyễn Phúc Vĩnh Trinh; "Tuệ Trung Thượng Sĩ" là Trần Tung). Trên toàn dữ liệu: 67/1.858 người có quan hệ trùng tên CHỈ vì
  một node như vậy. Đây là lỗi gom phía dữ liệu, cần gửi nhóm entity.
- Câu `ambiguous`: nhóm ứng viên tính theo tên câu hỏi thật sự gõ (khóa dài nhất có trong câu), không theo tên bất kỳ của ứng viên.

### Kết quả trên dữ liệu contract (06/12/2026 tối, selector `semantic`, gpt-4o-mini)

Lưu ở `contract/baseline/`. Code là bản semantic layer (`src/graph/lexicon.yaml`) + ontology chung có lọc theo dữ liệu
(`semantic.grounded`) + hỏi hai chiều cho `relative_of`, `confronts`. Tập fresh đã dùng trên realb, nên đây là số kiểm không lùi,
không phải số mới chưa nhiễm. Cột realb: cùng các câu (đã bỏ câu `excluded`) ở lần chạy realb trước.

| Tập | rules | auto | llm | pick |
|---|---|---|---|---|
| dev + test (567) | 567 (realb: như nhau) | 567 | - | - |
| fresh vòng 3 (72) | 54 (realb 57) | 62 (realb 61) | 54 (realb 54–55) | 54 (realb 55–57) |
| fresh vòng 2 (50) | 39 (realb 39) | 43 (realb 42) | 41 (realb 36) | 43 (realb 37) |

- **Lùi thật ở rules (3 câu fresh vòng 3)**: node rỗng cạnh chiếm chỗ thực thể. Dữ liệu contract có 61.127 node `Other`, **không node nào
  có cạnh**, và người chỉ được nhắc; tên như "Bắt tay hợp tác" (Other), "Chung" (Person) khớp chữ trong câu nên luật thấy "hai thực thể"
  và từ chối ("Ai từng bắt tay hợp tác với Lê Trí Viễn?", "ai chung ban nhac ... voi tran bao tin"). auto gỡ được một phần nhờ LLM.
  Chưa sửa (sửa theo lỗi của tập fresh là nhiễm): hướng sửa là tra thực thể bỏ qua node không có cạnh khi câu có chuỗi quan hệ, rồi đo trên dev.
- llm, pick: chênh ±2 câu nằm trong dao động giữa các lần chạy (fresh vòng 3 trên realb: llm 54–55, pick 55–57). llm/pick fresh vòng 2 tăng
  5–6 câu, phù hợp với việc prompt chỉ còn 16 quan hệ có dữ liệu thay vì 23, nhưng chỉ một lần chạy.

## Bản nâng cấp 07/12/2026: dữ liệu nhiều loại node (`multitype/`)

Neo4j nạp `data/` (133.049 node: người, tổ chức, địa điểm, khác). Code mới: `vn_nlp.py`, `schema_linker.py`, `embed.py`,
`examples.yaml`, cổng tin cậy của `auto` (kiến trúc: `src/graph/README.md`). Mốc "trước" là HEAD `5ccf2e5`. Mọi số LLM dùng
gpt-4o-mini, **một lần chạy** mỗi cấu hình, nên chênh vài câu có thể chỉ là dao động.

### Tập giữ kín `multitype/` (104 câu được chấm)

Sinh bằng `multitype/make_multitype.py` **sau khi đóng băng code**, chấm một lần trước và một lần sau, không sửa code theo lỗi trên
tập này. Node xuất phát có tên không trùng; đáp án bằng Cypher viết thẳng; gpt-4o-mini viết câu từ mô tả tiếng Anh, chỉ thấy chữ `X`.

- 112 câu sinh ra; 4 câu loại **trước** khi chấm (không hỏi đúng ý chuỗi `works_for > located_in`) nên chuỗi đó không còn câu nào.
  `^successor_of` không sinh được câu.
- 4 câu loại **sau** khi chấm vì trùng khung với ví dụ few-shot (test chống rò rỉ phát hiện; `llm` và `pick` đúng cả 4 ở cả bản cũ lẫn
  mới). Không sửa bank.
- File trong `multitype/baseline/` là nguyên bản lần chạy (108 câu); bảng dưới tính trên 104 câu.

| Chế độ | Trước (mặc định HEAD, `semantic`) | Trước (HEAD, `graph_vir2`) | Sau | Sau: có dấu / không dấu (mỗi loại 52) | Sau: 1 bước (96) / 2 bước (8) |
|---|---|---|---|---|---|
| rules | 25 (24%) | 25 (24%) | **50 (48%)** | 25 / 25 | 46 / 4 |
| llm | 71 (68%) | 77 (74%) | **87 (84%)** | 44 / 43 | 80 / 7 |
| auto | 61 (59%) | 67 (64%) | **86 (83%)** | 44 / 42 | 81 / 5 |
| pick | 77 (74%) | 75 (72%) | **83 (80%)** | 44 / 39 | 77 / 6 |

- So với mặc định HEAD, tính trên cả 108 câu: rules sửa 27, lùi 0; llm sửa 18, lùi 2; auto sửa 28, lùi 1; pick sửa 7, lùi 1.
- `auto` gọi LLM 80/104 câu (77%; HEAD 61/104). Trên 108 câu, số câu `auto` tin luật mà sai giảm từ 22/45 xuống 5/26.
- Độ trễ p50/p95: rules 20/95 ms, llm 1,3/1,9 s, pick 1,5/2,3 s (ba lượt chạy song song). Độ trễ `auto` ở lượt này không đại diện vì
  dùng chung bộ nhớ đệm với `llm`.
- Tỉ lệ hỏi lại 0% và không có câu ngoài phạm vi: tập này **không đo** hai việc đó (xem số dev).
- Còn yếu: luật 0/4 ở `located_in`, `works_for`, `member_of` chiều xuôi; llm yếu ở `superior_of`, `performs_work_of`; pick 0/4 ở
  `works_for` và `successor_of` (cũng 0/4 trước nâng cấp). Muốn sửa thì viết câu dev mới, không lấy câu của tập này.
- Thiên lệch: cùng một model viết câu và phân tích (lợi cho llm, pick); đáp án theo cạnh model trích, chưa người duyệt; mỗi chuỗi chỉ
  2 nhóm.

### Dev bộ contract (312 câu, câu người–người theo khung cố định)

| Bước | Cấu hình | rules | pick | llm | auto |
|---|---|---|---|---|---|
| E0 trước | HEAD, rules | 308 | | | |
| E0 sau | rules mới | 311 (sửa 3, lùi 0) | | | |
| E1 | HEAD, `--selector fixed` | | 222 | 228 | |
| – | HEAD, `graph_vir2` | | 270 | 289 | 308 (7 lượt LLM) |
| E2 | `fixed` + `hints` | | 230 | | |
| E3 | `semantic` + `hints` (BM25) | | 274 | | |
| E4 | `vir2` + `hints` | | 271 | | |
| E5 | `graph_vir2` + `hints` | | 280 | 293 | |
| – | `graph_vir2` + `off` | | 267 | 289 | |
| – | `graph_vir2` + `prune` | | 280 | 288 | |
| E6 | `auto`, `--auto-llm llm` (mặc định) | | | | 307 (21 lượt, 6,7%) |
| E6 | `auto`, `--auto-llm pick` | | | | 307 (21 lượt) |

- Mặc định chọn theo bảng này: `graph_vir2`, `hints`, `--auto-llm llm`.
- **Cổng tin cậy làm `auto` mất điểm trên dev**: 307 so với 311 của luật thuần. 17 câu bị chuyển sang LLM vì "chưa chắc" đều là câu
  không dấu có `vo`/`thay`, và luật đúng cả 17. Giữ cổng vì yêu cầu là không đoán ở các âm tiết này; trên tập giữ kín thì `auto` hơn
  luật 36 câu.
- E5: pick có dấu 97/109, không dấu 86/102; llm 104/109, 95/102. 2 bước 9/9, ngoài phạm vi 3/3, hỏi lại 2,2% (pick) và 1,3% (llm).
- E6 (`llm`): p50 15 ms, p95 1,3 s (hơn 5% câu gọi LLM nên p95 rơi vào thời gian của LLM).
- E2–E5 chạy trước các sửa cuối của phần phủ định; chốt phủ định mới không từ chối kế hoạch nào trong 2.521 kế hoạch của các lượt đó.
- E3 với embedding **chưa đo**: `.env` chưa có `CLOUD_EMBED_MODEL`.

### Truy hồi, không gọi LLM (dev; thực thể lấy từ đáp án)

`chain@1` của ví dụ few-shot, trước → sau:

| Bộ | Câu | `semantic` | `vir2` | `graph_vir2` |
|---|---|---|---|---|
| contract | 283 | 0,901 → 0,883 | 0,834 → 0,806 | 0,915 → 0,912 |
| realb | 325 | 0,911 → 0,898 | 0,837 → 0,812 | 0,923 → 0,935 |
| mockb | 13 | 0,385 → 0,615 | 0,462 → 0,692 | 0,462 → 0,692 |

Trên khung câu người–người, kho ví dụ lớn hơn thêm nhiễu: `semantic` và `vir2` giảm nhẹ, `graph_vir2` gần như đi ngang. `chain@4`
của contract vẫn 1,0 (`vir2`: 0,986, và `gender@4` còn 0,952). Schema linking trên contract dev: recall@1/4/8 = 1,0, lược đồ con trung
bình 4,2 quan hệ (câu theo khung, nên số này lạc quan).

### Tập cũ đã nhiễm (chỉ để kiểm không lùi)

`contract/fresh_round2.yaml` rules 36 → 41/50; `fresh_round3.yaml` 53 → 64/72; không câu nào lùi. Cả hai đã chạy từ trước và đề bài nâng
cấp nêu lỗi lấy từ chúng, nên **không còn là tập giữ kín** và các số này không đo khả năng tổng quát.

### Chạy lại

Cần Neo4j đang chứa `data/` (`./run.sh load data --reset` xóa database đang có) và `CLOUD_*` trong `.env`.

```bash
export PYTHONUTF8=1 PYTHONHASHSEED=0
Q=eval/graph/bench/contract/questions.yaml
python -m src.graph nlbench --questions $Q --split dev --modes rules                                       # E0
python -m src.graph nlbench --questions $Q --split dev --modes pick,llm --selector fixed --subschema off   # E1 (code mới)
python -m src.graph nlbench --questions $Q --split dev --modes pick --selector fixed --subschema hints     # E2
python -m src.graph nlbench --questions $Q --split dev --modes pick --selector semantic                    # E3
python -m src.graph nlbench --questions $Q --split dev --modes pick --selector vir2                        # E4
python -m src.graph nlbench --questions $Q --split dev --modes pick,llm --selector graph_vir2              # E5
python -m src.graph nlbench --questions $Q --split dev --modes auto --auto-llm llm                         # E6
python -m src.graph retrieval --questions $Q --split dev --edges data/edges.jsonl    # thêm --embed nếu có CLOUD_EMBED_MODEL

# tập giữ kín đã chạy rồi; chạy lại chỉ để kiểm không lùi
python -m src.graph nlbench --questions eval/graph/bench/multitype/questions.yaml --split fresh --modes rules,llm,auto,pick
```

Mốc "trước" cần checkout HEAD `5ccf2e5` vào một thư mục riêng rồi chạy cùng lệnh. E1 trong bảng là số của HEAD; chạy bằng code mới sẽ
khác.

## Bộ phân tích `pick` (`src/graph/pick.py`)

Lỗi còn lại của chế độ `llm` (mockb: 14 sai chuỗi, 6 kế hoạch vẫn không hợp lệ sau một lần thử lại, 0/8 ở câu 3 bước)
phần lớn là chuỗi đúng kiểu nhưng sai nghĩa: sai chiều `^`, thiếu hoặc thừa bước. Trình kiểm tra kiểu không bắt được.
`pick` đổi việc của LLM:

- Ontology sinh danh sách bước có chiều (mockb: 21 bước, mã `S1`...). Mỗi bước có nhãn là danh từ chỉ KẾT QUẢ:
  `công ty mẹ` và `công ty con`, `nơi làm việc` và `người làm việc ở đó`. LLM chọn mã bước theo thứ tự, không viết `^`.
- LLM khai thêm `answer_type` (loại node câu hỏi đang hỏi). Code kiểm chuỗi kết thúc đúng loại đó; chọn nhầm chiều thường
  đổi loại kết quả nên bị bắt, LLM nhận lỗi và sửa một lần (cùng vòng thử lại với `llm`).
- Phần còn lại giữ nguyên: thực thể phải có trong graph, bước đầu phải hợp loại node của thực thể (`nl.check_chain`).
- Chỉ nhãn danh từ (một dòng mỗi quan hệ, `STEP_NOUNS`) và vài ví dụ sinh từ ontology là nội dung tiếng Việt; không có cụm từ
  của câu hỏi nào trong code. Ví dụ trong prompt có một chuỗi 3 bước (`plays_for → ^plays_for → plays_for`) giống dạng của
  câu `M27` ở mockb: số của `pick` trên mockb thủ công vì thế không sạch, dùng bộ sinh để so.

Chế độ chạy được ở CLI (`--mode pick`, `--modes rules,llm,auto,pick`) và trong UI ("LLM chọn bước trong danh sách (pick)").
Mặc định `nlbench` vẫn chạy ba chế độ cũ. Số đo của `pick` ở phần Kết quả (bộ sinh); 33 test với LLM giả kiểm danh sách bước,
giải mã mã bước, kiểm loại node và `answer_type`, thử lại và đường `nl.parse(mode="pick")`.

**Một vòng chỉnh trên dev** (bộ sinh, dev 165 câu, `pick` từ 49 lên 78 câu đạt): lần đo đầu cho thấy 21 câu có chuỗi bắt đầu bằng
một bước không đi được từ loại node của thực thể (ví dụ `organizes` cho một Event), và model hay thêm bước thừa vì nhãn có chữ
"đó" ("người tham gia sự kiện đó") làm nó tưởng phải có bước tạo ra "sự kiện đó". Sửa, đều sinh từ ontology chứ không thêm cụm
từ của câu hỏi nào: (1) danh sách bước xếp theo loại node đang đứng ("Đang ở Event: ...", mỗi dòng ghi loại node sau bước);
(2) prompt dặn bước đầu chọn từ nhóm loại của thực thể, nhãn "đó" nói về node đang đứng, câu một quan hệ là một bước;
(3) decoder đối chiếu `entity_type` mà LLM khai với bước đầu, và từng bước với loại bước trước cho ra; sai thì LLM nhận lỗi kèm
các bước đi tiếp được từ đó và sửa một lần. Sau vòng này vẫn còn lỗi, chủ yếu ở câu lồng nhau: model thêm hoặc bỏ một bước.
Kết quả LLM dao động giữa các lần gọi: cùng câu dev một bước có lúc ra chuỗi đúng, có lúc thêm bước thừa.

## Lọc theo chức vụ, thành tích, vị trí (`mockb/roles/`)

Câu "Ai là chủ tịch tập đoàn Vingroup?" cần lọc theo thuộc tính của CẠNH `works_for` (`role`), không chỉ đi theo loại quan hệ.
Dữ liệu có đáp án (Phạm Nhật Vượng, `role` "Chủ tịch Hội đồng quản trị") nhưng tầng truy vấn trước đây không có cách lọc cạnh nên
trả cả 40 người làm ở Vingroup hoặc từ chối. Nay mỗi kế hoạch có thêm `filters`, mỗi bộ lọc gắn vào MỘT bước của chuỗi:
`{"step": 0, "attribute": "role", "value": "chủ tịch"}`. Ba cặp lọc được, đều do ontology khai ở `attributes` của quan hệ:
`works_for.role` (chức vụ), `participates_in.role` (thành tích: "huy chương vàng"), `plays_for.position` (vị trí: "thủ môn").

- **Khớp.** Giá trị trên cạnh bằng cụm hỏi hoặc bắt đầu bằng cụm hỏi rồi một từ nữa, sau khi bỏ dấu và chữ hoa ("chủ tịch" khớp
  "Chủ tịch" và "Chủ tịch Hội đồng quản trị"). "Chủ tịch" khác "Phó Chủ tịch"; "giám đốc" khác "Tổng giám đốc". Không có bảng
  từ đồng nghĩa: "CEO" và "Tổng giám đốc" là hai giá trị. Cypher so trên thuộc tính `key_role`, `key_position` (giá trị đã chuẩn hóa)
  mà `store.rel_props` ghi lúc nạp; giá trị cụm hỏi đi qua tham số (`$role_0`), không nối vào chuỗi Cypher.
- **Luật.** Từ vựng lấy từ chính dữ liệu (`index.filter_values`), cụm dài nhất trọn từ, nằm ngoài tên thực thể. Câu không nói quan hệ
  nào ngoài chức vụ thì chuỗi suy ra từ quan hệ mang giá trị và loại node của thực thể. Từ chối (ParseError, để `auto` hỏi LLM) khi:
  có "cựu/nguyên" (dữ liệu không phân biệt hiện tại và đã nghỉ), từ đứng trước làm cụm thành giá trị không có trong dữ liệu, thực thể
  chỉ khớp theo từng từ ("chủ tịch nước của Việt Nam" không được trả chủ tịch của một hội có chữ "Việt Nam" trong tên).
- **LLM và pick.** Thêm trường `filter` vào JSON; prompt nói quan hệ nào lọc được; `filter.step` đếm từ 1, bỏ trống thì áp vào bước
  cuối mang thuộc tính đó. `pick` ghi thêm "lọc theo role (chức vụ)" sau mỗi bước lọc được. Tên thực thể LLM chép thừa ("tập đoàn
  Vingroup") được thu lại về cụm có node khớp trong câu.
- **Hiển thị.** UI và CLI hiện bộ lọc trên tuyến đi, cột Chức vụ / Thành tích / Vị trí (giá trị thật trên cạnh đã chọn), và Cypher
  có điền sẵn tham số. Lọc ra rỗng thì ghi chú liệt kê giá trị mà cạnh của node có ("Chức vụ có ghi ở node này: Phó Chủ tịch (3) ...").
- **Chưa hỗ trợ.** Ngày (`start_date`, `end_date`): "chủ tịch năm 2010", "cựu chủ tịch" bị từ chối. Đồng nghĩa. Mỗi câu
  một bộ lọc (luật và LLM đều chỉ đọc một; `query.py` nhận danh sách nên mở rộng được). Hai node trùng tên (dữ liệu mockb có hai "Phạm Nhật
  Vượng") vẫn hỏi lại người dùng chọn như mọi câu khác.
- **Database cũ.** Database nạp bằng bản trước chưa có `key_role`. Engine phát hiện (`missing_filter_keys`) và báo cách sửa thay
  vì trả rỗng: `python -m src.graph load --in eval/graph/mockb --ontology eval/graph/mockb` (không `--reset`, nạp lại là idempotent).

- **Thuộc tính hiện trên kết quả.** "Tuổi của chủ tịch Vingroup", "năm sinh của những người làm việc ở X": chuỗi và bộ lọc tìm ra
  người, `plan.attribute` (intent vẫn là `relation`) làm mỗi dòng kết quả có thêm cột thuộc tính; node không có thì để trống
  ("—"), không đoán. Cypher có thêm cột `t.attributes_json`. Tuổi không lưu trong graph: tính từ `birth_year` (hoặc năm trong
  `birth_date`) và năm hiện tại, kèm ghi chú "chưa tính theo ngày sinh nên có thể lệch một tuổi". Tìm thuộc tính trong câu đã bỏ
  tên thực thể và cụm chức vụ ("Nhà hát Cải lương", "Lương Duy Cương" không còn thành thuộc tính "lương"). Hệ quả với bộ sinh: 3
  câu `G030` ("Cho biết cuộc tranh tài của Lương Duy Cương", trước đây luật hiểu nhầm là hỏi lương) nay bị luật từ chối thay vì trả
  `no_info`; số `auto` ghi ở phần Kết quả của bộ sinh là trước thay đổi này. Chưa có câu hỏi của bộ chức vụ nào kiểm phần này
  (không dựng lại `roles/` để khỏi xáo trộn việc chia dev/test); kiểm bằng test và trên Neo4j thật.

**Bộ câu hỏi** (`make_roles.py`, không gọi LLM, không dùng engine): 55 nhóm, mỗi nhóm 2-3 biến thể (có dấu, khung khác, không dấu).
Đáp án là tập node lấy từ danh sách cạnh thô bằng so khớp chữ viết riêng ở file này; test đối chiếu thêm với `query.traverse` có bộ
lọc. Nhóm: chức vụ trên `works_for` (từ tổ chức và từ người), vị trí trên `plays_for`, thành tích trên `participates_in`; câu rỗng
(thực thể có cạnh nhưng không ai mang chức vụ đó); 6 nhóm đối chứng KHÔNG có chức vụ (bắt lỗi lọc thừa); 4 câu ngoài phạm vi
("cựu chủ tịch", "chủ tịch nước", "cựu thủ môn") phải bị từ chối. Hai câu người dùng đã báo luôn ở `dev` vì đã được nhìn khi
thiết kế. Không cặp (thực thể, bộ lọc) nào ở cả hai tập. Chấm thêm nhãn `wrong_filter`: thiếu bộ lọc, sai giá trị hoặc bước, hoặc
thêm bộ lọc vào câu không hỏi chức vụ; câu của các bộ khác không ghi `filters` nên bộ lọc thừa ở đó bị tính sai.

**Kết quả đo** (2026-12-06, Neo4j thật đang nạp mockb, gpt-4o-mini; lệnh ở phần Chạy). Số câu đạt:

| | rules | llm | auto | pick |
|---|---|---|---|---|
| `dev` (83 câu), lần đầu, trước khi gắn luật vào kế hoạch LLM | 83 | 65 | 79 | 46 |
| `dev`, vòng 2: prompt có gợi ý giá trị lọc lấy từ dữ liệu, suy thuộc tính từ quan hệ, chặn "cựu/nguyên" ở đường LLM | 83 | 73 | 83 | 61 |
| `dev`, vòng 3: thêm `reconcile_filters` (luật điền hoặc sửa bộ lọc của kế hoạch LLM và pick) | 83 | 79 | 83 | 75 |
| **`test` (76 câu), chạy MỘT lần sau vòng 3, không chỉnh gì sau đó** (`roles/baseline/test-once/`) | **73** | **71** | **74** | **61** |

Chỉ số `test` là số chưa chỉnh theo bộ này; các dòng `dev` đã bị chỉnh. Cụ thể: luật được viết khi đã xem `dev` (83/83 từ lần đầu
là số đã chỉnh, không phải khả năng tổng quát), prompt và các bước chặn của `llm`/`pick` được chỉnh qua ba vòng trên `dev`. Bộ chỉ có
ba cặp quan hệ-thuộc tính và khung câu cố định do người viết, nên 74/76 của `auto` không nói gì về câu hỏi tự do. Tập `test` này đã
dùng: chỉnh tiếp theo nó thì phải khai là nhiễm.

Nhãn `wrong_filter` bằng 0 ở cả bốn chế độ, cả hai tập: bộ lọc chức vụ không phải chỗ hỏng. Lỗi trên `test`, không sửa:

- **R052 "Ai là chủ tịch nước của Việt Nam?" (ngoài phạm vi; `llm`, `auto`, `pick` sai cả 2 biến thể).** Luật từ chối đúng (không có node
  "Việt Nam"), nhưng `auto` chuyển sang LLM, LLM đưa `^works_for` với thực thể "Việt Nam" và engine hỏi lại người dùng chọn node thay vì
  từ chối. Chưa trả đáp án sai nhưng cũng không từ chối: lỗi thật của đường LLM với câu có chức vụ mà thực thể không có trong dữ liệu.
- **R007 "Ai có thành tích vô địch tại SEA Games 32?" (`rules` sai 3/3).** Một cụm trong câu được luật hiểu thành `spouse_of` nên báo
  không có kế hoạch hợp lệ; `auto` nhờ LLM nên vẫn đúng.
- **`llm` 5 câu**: R052 (2), R010-3 (`^works_for` thay vì `^plays_for`), R034 (2, chuỗi sai kiểu qua `owns` hoặc `subsidiary_of`).
- **`pick` 15 câu**: 9 `no_plan` (bước đi từ sai loại node: câu thành tích tại SEA Games, huấn luyện viên và thủ môn của đội, "các tổ
  chức mà X giữ chức ..."), 4 `wrong_chain`, 2 R052. Câu từ tổ chức sang người vẫn là điểm yếu của `pick`, như đã ghi ở bộ sinh.

Luật không thêm bộ lọc vào câu nào của bộ mockb (120) và bộ sinh (324) (kiểm offline khi thêm tính năng). Test hồi quy
`RulesRegressionTest` đạt trên cả silver và mockb với Neo4j thật; 391 test của `src/graph` đạt với `NEO4J_TEST=1`.

## Chấm đáp án (người duyệt)

```bash
python eval/graph/bench/make_review.py                    # silver; mở review.html bằng trình duyệt
python eval/graph/bench/make_review.py --dataset mockb    # mockb; eval/graph/bench/mockb/review.html
```

Mỗi nhóm hiện: các biến thể câu hỏi, node xuất phát, chuỗi quan hệ, từng node đáp án kèm đường đi và câu bằng chứng nguyên văn. Chọn Đúng, Sai hoặc Nghi ngờ; tích node thừa; ghi node thiếu và ghi chú. Kết quả tự lưu trong trình duyệt. Xong thì bấm **Xuất JSON**, lưu thành `reviews.json` cạnh `questions.yaml` của bộ đó, rồi:

```bash
python eval/graph/bench/make_bench.py                     # hoặc thêm --dataset mockb
```

Nhóm bị chấm Sai (`rejected`) bị bỏ khỏi điểm của `nlbench` cho tới khi sửa SPEC và chấm lại. Các trang `review.html` chứa tên và mô tả người thật từ bản ghi: giữ cục bộ, không đăng lên nơi công khai. Trang mockb chưa mở thử trong trình duyệt thật, chỉ chạy qua jsdom (dựng đủ 80 thẻ, lọc, hiện thuộc tính).

## Chạy

```bash
# Database chỉ chứa một bộ một lúc; bench không nạp, không xóa gì và dừng nếu nạp nhầm bộ (đọc _Meta.dataset)
python -m src.graph load --in eval/graph/silver --ontology eval/graph/silver --reset
python -m src.graph nlbench                                         # silver; rules, rank, llm; llm cần CLOUD_* trong .env

python -m src.graph load --in eval/graph/mockb --ontology eval/graph/mockb --reset
python -m src.graph nlbench --questions eval/graph/bench/mockb/questions.yaml

./run.sh load realb --reset                                      # dataset thật (mặc định của Neo4j và giao diện)
python -m src.graph nlbench --questions eval/graph/bench/realb/questions.yaml --split dev

python -m src.graph load --in eval/graph/mockb --ontology eval/graph/mockb     # database cũ: thêm key_role, không --reset
python -m src.graph nlbench --questions eval/graph/bench/mockb/roles/questions.yaml --split dev    # bộ chức vụ
python eval/graph/bench/make_roles.py --check                       # bộ chức vụ còn khớp graph không

python -m src.graph nlbench --modes rules                           # không gọi mạng
python -m src.graph nlbench --modes rules,rank                      # không LLM (rank chưa chắc thì từ chối)
python -m src.graph nlbench --split dev --save out/reports          # dev | test | fresh | all
python -m src.graph nlbench --modes rules --baseline eval/graph/bench/baseline/nlbench.json   # mã 1 nếu có hồi quy

python eval/graph/bench/make_bench.py --check                       # đáp án đã ghi còn khớp silver không (--dataset mockb: mockb)
python -m unittest src.graph.tests.test_nlbench src.graph.tests.test_nl
```

`llm` và `auto` gửi câu hỏi và danh sách quan hệ lên endpoint trong `.env`, không gửi dữ liệu graph. `auto` chạy luật trước và chỉ hỏi LLM khi luật không nhận ra câu hỏi, hoặc nhận ra mà còn sót một từ chỉ quan hệ (`cùng`, `chung`, `đồng`; xem `HINT_WORDS` trong `nl.py`). Hai chế độ dùng chung một bộ nhớ đệm phản hồi trong một lần chạy, nên latency của câu trúng bộ nhớ đệm không được tính. Kết quả LLM khác nhau giữa các lần chạy (cùng tập fresh được llm 22/25 rồi 21/25); baseline là một lần chạy.

Chạy test Neo4j (`NEO4J_TEST=1`) nạp đè database bằng fixtures, silver rồi mockb. Sau đó nạp lại bộ cần dùng.

## Kết quả (gpt-4o-mini)

### Silver, 55 câu

| | Trước khi sửa engine | Sau khi sửa engine | Sau vòng mockb |
|---|---|---|---|
| rules | 47/55 | 54/55 | 55/55 |
| llm | 20/55 | 42/55 | 42/55 |
| auto | 26/55 | 54/55 | 55/55 |

Cột cuối chạy sau khi thêm cụm từ cho luật, nên 55/55 của rules và auto là số đã chỉnh theo bộ này (cả hai tập), không phải số tổng quát; `llm` không đổi vì prompt không đổi. Câu sai cuối cùng của vòng trước (`B22`, "cùng tập đoàn") nay luật hiểu đúng nhờ cụm "cùng tập đoàn" và thứ tự mệnh đề quan hệ ("công ty mà X làm việc").

### Mockb, 120 câu (dev 46, test 49, fresh 25)

| | Trước khi chỉnh luật (đã sửa engine) | Cuối cùng | Fresh, chạy một lần |
|---|---|---|---|
| rules | 78/95 (dev 38/46, test 40/49) | 113/120 (dev 46/46, test 49/49, fresh 18/25) | 17/25 |
| llm | 76/95 (dev 32/46, test 44/49) | 97/120 (dev 32/46, test 44/49, fresh 21/25) | 22/25 |
| auto | 88/95 (dev 42/46, test 46/49) | 119/120 (dev 46/46, test 49/49, fresh 24/25) | 23/25 |

**Chỉ cột Fresh một lần là số chưa bị chỉnh theo.** 100% của rules và auto trên dev và test là số đã chỉnh theo chính các câu đó, không nói được luật tổng quát tới đâu. Số trung thực cho cách nói mới: rules 17/25, auto 23/25, llm 22/25. Sau lần chạy fresh còn hai sửa nữa (chữ "học" trong "đại học" bị nhận là động từ; cơ chế từ chỉ quan hệ chưa dùng thì hỏi LLM), nên cột "Cuối cùng" của fresh (rules 18/25, auto 24/25) cũng đã bị nhiễm.

Lỗi `rules` còn lại ở fresh: các cụm chưa có (đầu quân cho, tranh tài, ra đời năm nào, "là cựu sinh viên của trường nào", "là người như thế nào") và "học chung trường" (luật nhận "học", bỏ sót "chung"; auto hỏi LLM nhờ cơ chế từ chỉ quan hệ). Lỗi `auto` còn lại: `F03` ("tranh tài tại những kỳ SEA Games nào"), luật không hiểu, LLM trả chuỗi `participates_in → ^hosts`. LLM kém ở 3 bước (0/8 ở mockb) và ở chiều của `subsidiary_of`.

### Mockb sinh từ đường đi, 324 câu (dev 165, test 159)

Bốn chế độ, gpt-4o-mini. `rules`, `llm`, `auto` chưa được chỉnh theo bộ này (số nguyên trạng); `pick` được chỉnh một vòng trên
dev (xem phần Bộ phân tích `pick`). `test` chạy đúng một lần, sau khi hết chỉnh.

| | rules | llm | auto | pick |
|---|---|---|---|---|
| dev trước khi chỉnh `pick` (165) | 63 (38%) | 55 (33%) | 76 (46%) | 49 (30%) |
| dev sau khi chỉnh `pick` (165) | - | - | - | 78 (47%) |
| **test, một lần (159)** | 62 (39%) | 63 (40%) | 78 (49%) | **86 (54%)** |
| test, nhóm đạt đủ ba biến thể (53 nhóm) | 7 | 14 | 14 | 18 |
| test, 1 bước (45) | 30 | 33 | 38 | 29 |
| test, 2 bước (69) | 27 | 30 | 35 | 46 |
| test, 3 bước (45) | 5 | 0 | 5 | 11 |
| test, đi ngược một bước (24) | 14 | 19 | 22 | 12 |
| test, p50 / p95 ms | 13 / 26 | 1950 / 3813 | 9 / 17 | 1879 / 4075 |

Cách đọc:
- `pick` cao nhất ở test (54%), hơn `auto` 8 câu (86 so với 78) trên 159 câu thuộc 53 nhóm. Ba biến thể của một nhóm không độc
  lập, nên chênh lệch cỡ này nằm gần mức nhiễu của LLM; không đủ để nói chắc `pick` hơn `auto`. `pick` còn được chỉnh trên dev,
  `auto` thì không.
- `pick` và `auto` bổ sung nhau: 53 câu cả hai đạt, 33 câu chỉ `pick` đạt, 25 câu chỉ `auto` đạt.
- `pick` thắng ở câu 2 và 3 bước (46/69 và 11/45 so với 35/69 và 5/45 của `auto`) nhưng thua ở câu một bước, nhất là một bước
  đi ngược (12/24 so với 22/24): với thực thể là tổ chức, nó hay thêm bước đi vòng qua sự kiện (`organizes → ^participates_in`) hoặc
  `part_of` cho câu chỉ cần một bước.
- 3 câu `pick` chọn nhầm node: LLM viết lại tên thực thể ("Đức Thắng (Nguyễn Đức Thắng HLV)" thành "Nguyễn Đức Thắng"), và một câu
  về Vinschool.
- Mọi chế độ còn thấp ở câu 3 bước (`llm` 0/45). Số tuyệt đối thấp một phần vì câu ghép máy cứng và hơi lạ, không chỉ vì bộ
  phân tích yếu; đừng so với điểm của bộ mockb viết tay (120 câu, câu tự nhiên hơn).
- Đáp án đúng theo cấu trúc (đường đi thật trong graph) nhưng chưa người nào duyệt câu: cách nói do LLM viết và kiểm, nên có thể
  lỏng hơn nhãn gốc. Hai quan hệ `subsidiary_of`, `part_of` chỉ có 7 bước trong cả bộ, gần như chưa được đo.
- Hướng tiếp theo chưa làm: `auto` dùng `pick` thay cho `llm` làm phương án dự phòng (luật nhận ra thì giữ nguyên, luật không nhận
  ra thì hỏi `pick`). Phải thử trên dev, không trên tập `test` đã dùng.

### Cụm từ thêm cho luật (`src/graph/nl.py`)

| Vòng | Dựa trên | Thêm |
|---|---|---|
| 1 | Lỗi của dev | `góp mặt`, `có mặt`; `chơi/đá/thi đấu cùng`; `cùng tham gia/tham dự/góp mặt/dự (sự kiện, giải đấu...) với`; `cùng tập đoàn/hệ thống với`; danh từ chỉ vai `cầu thủ`, `cựu sinh viên/học sinh/học viên` (bước thật trước tên tổ chức, chức danh bỏ qua trước tên người); `cho tôi biết về`, `nói về`, `tìm hiểu về`; "mệnh đề mà"; sửa `là chủ tịch` bị nhận là `owns` |
| 2 | Lỗi của test, sau khi đã xem | `làm việc cùng nơi/cơ quan/đơn vị với`; `cùng sự kiện/giải đấu với`; `đồng môn`; `nhân sự`, `nhân viên`; `đội hình`; `dự thi` |
| Sau fresh | Lỗi của fresh | chữ `học` trong `đại học`, `trung học`...; từ chỉ quan hệ chưa dùng thì `auto` hỏi LLM |
| Chốt chặn | Câu S05 (so sánh hai công ty) | luật từ chối khi câu nêu thêm một thực thể khác ngoài node xuất phát |

### Lỗi thật tìm ra nhờ mockb (không phải lỗi luật)

- **Cắt kết quả không báo.** Engine giới hạn 50 dòng và không nói là còn nữa; đội tuyển có 57 cầu thủ. Nay `truncated` có trong kết quả, CLI và UI cảnh báo.
- **Hỏi lại thiếu ứng viên.** Khi có từ hai bản ghi trùng hẳn tên ("Lê Hồng Hạnh" ×2), danh sách hỏi lại chỉ có hai bản ghi đó, thiếu "Lê Hồng Hạnh (luật)" và "(nhà báo)". Nay luôn gộp các node cùng tên gốc.
- **Cụm tên nuốt cả câu.** "Thể Công – Viettel đã học ở trường nào" trùng khóa "thể công" (phần đứng trước dấu gạch của tên node) nên làm thực thể dài nhất và nuốt hết phần còn lại. Khóa phần đầu chỉ áp cho tên node, không áp cho đoạn cắt từ câu hỏi.
- **Cách đọc thay thế sai.** Khi cách đọc đúng cho kết quả rỗng, engine thử cách đọc khác và trả kết quả không rỗng của câu hỏi khác. Cách đọc bỏ thêm một cụm không còn được xem là phương án thay thế.

## Hạn chế

- Bộ realb (`realb/`): xem mục "Dữ liệu thật" ở trên. Tập `test` và tập `fresh` đều đã chạy một lần (06/12/2026), không còn giữ kín; khung câu, từ vựng luật và đáp án dev/test cùng một người viết; đáp án do máy tính từ cạnh model, chưa người duyệt.
- Bộ chức vụ (`roles/`): khung câu do người viết, chỉ ba cặp quan hệ-thuộc tính, ngày chưa hỗ trợ; tập `test` đã chạy một lần (xem Kết quả đo ở phần trên), không còn là tập giữ kín.
- Đáp án và nhãn do Claude; chưa người duyệt.
- Cùng một người (Claude) viết câu hỏi, đáp án và luật. Câu hỏi fresh viết sau khi luật xong nhưng vẫn do người viết luật nghĩ ra, nên vẫn dễ hơn câu của người dùng thật.
- Tập `test` của silver và mockb không còn là tập giữ kín cho `rules` và `auto`: các sửa dựa trên báo cáo lỗi của cả dev lẫn test (mockb vòng 2 ghi rõ ở trên). Tập chấm thật cần câu hỏi mới viết sau khi đã sửa, hoặc câu hỏi của người dùng.
- 120 câu: nhiều lỗi chỉ là một hoặc hai câu, đừng đọc tỉ lệ phần trăm như số đo chính xác. LLM lệch vài câu giữa các lần chạy.
- Cạnh của mockb do luật trích (độ tin cậy 0.7, xem `eval/graph/mockb/README.md`): đáp án là "graph đúng thì trả gì", không đo chất lượng trích quan hệ.
- Câu `out_of_scope` có thực thể trong graph (`S02`, `S04` của silver; `S02` của mockb) giả định rằng "xem quan hệ quanh thực thể" không phải câu trả lời hợp lệ cho câu hỏi về thuộc tính hoặc sự kiện ngoài graph. Nếu nhóm chọn cách khác thì đổi `kind` của các nhóm này.
- Giao diện Streamlit (`src/ui/app.py`): đã chạy thử qua `streamlit.testing` và mở được ở http://127.0.0.1:8501, chưa kiểm bằng mắt từng màn hình.
