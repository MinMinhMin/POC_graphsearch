# Nhiều loại node (người, tổ chức, địa điểm): báo cáo đo

Nhánh `spike/multi-type` (từ `feat/relation`, chưa commit). Thiết kế: [spec](../superpowers/specs/2026-12-06-multi-type-design.md); kế hoạch: [plan](../superpowers/plans/2026-12-06-multi-type.md). Chạy đủ 101.153 bản ghi, kết quả ở `out/multi/` (không đụng `out/`). Cách chạy: `src/entity/README.md` (mục “Nhiều loại node”), `src/relation/README.md`.

**Chưa có nhãn người.** Mọi con số “đúng/sai” dưới đây do máy chấm: Codex chấm mù, Claude đọc lại các chỗ lệch. Claude cũng là bên viết ra luồng này, nên phần đọc lại không mù.

## 0. Tóm tắt

| | Người | Tổ chức | Địa điểm |
|---|---|---|---|
| Node tách được (NlpHUST) | 49.866 | 42.771 | 67.794 |
| Codex: node đúng loại (80 node mỗi loại) | 95,0% | 95,0% | 96,2% |
| Dữ liệu Wikipedia để dạy gom: train / val / test (node) | chia lẫn (bản cũ) | 24.302 / 882 / 861 | 75.108 / 5.367 / 5.633 |
| Test và train dùng chung câu / đoạn / bài / thực thể | 30,2% / 45,3% / 82,0% / 0 | 0 / 0 / 0 / 0 | 0 / 0 / 0 / 0 |
| Tập test, ở ngưỡng gộp: cặp gộp **đúng** / **tìm ra được** | 98,9% / 83,3% | 97,9% / 98,4% | 99,2% / 61,0% |
| Cách chỉ gộp theo tên trùng (mốc): đúng / tìm ra được | 98,4% / 73,5% | 100% / 70,6% | 95,7% / 80,7% |
| Cổng đo (cặp nào cũng phải ≥ 95%) | qua (đo trên tập lẫn) | **không qua**: nhóm “khác tên” 91,9% (val 95,4%); người dùng chấp nhận, rồi **bỏ gom** vì Codex chấm trên data thật cho cặp gộp đúng 57,5% (mục 3.1, 4.5) | qua (nhóm yếu nhất 95,9%) |
| Gom trên `out/multi` | 29.905 người (giống hệt `out/`) | **không gom**: 42.771 node là 42.771 tổ chức (bản đã thử cho 26.402 nhóm, đã bỏ) | 67.794 → 13.781 địa điểm |
| Quan hệ (Jev) | người–người 1.403 cạnh | người–tổ chức 7.884, tổ chức–tổ chức 623, tổ chức–địa điểm 2.877 cạnh (Codex chấm trên bản cạnh trước khi bỏ gom: đúng 97,5% / 90,0% / 95,0%; 4.459 cạnh mới chưa chấm) | người–địa điểm 2.900, địa điểm–địa điểm 1.287 cạnh |

Các điểm cần đọc kỹ:

1. **Tổ chức không qua cổng đo; người dùng chấp nhận gom, rồi bỏ gom sau khi Codex chấm trên data thật.** Test Wikipedia 861 node: nhóm “tên khác nhau” đúng 91,9% (cổng đòi 95%; val 95,4%). Người dùng chấp nhận kết quả (2026-12-06) và `out/multi` được gom thành 26.402 tổ chức. Codex chấm cặp tổ chức trên data thật (mục 4.5) thì cặp máy gộp (không tính cùng dòng) chỉ đúng **57,5%** (46/80), cặp gộp tên khác nhau khoảng 38% (19/50), cặp cùng dòng 34% (17/50); chỉ cặp trùng tên đúng 90%. Người dùng chọn **tạm bỏ gom** (2026-12-07): `group --type Organization --no-merge`, mỗi node là một tổ chức, rồi chạy lại quan hệ (mục 5). Mô hình gom và báo cáo đo không bị xóa; gom lại bằng `--accept-failed-gate` cho kết quả giống hệt từng byte bản đã bỏ (đã kiểm). Mô hình còn học trên dữ liệu có lẫn node vai diễn (mục 2.3).
2. **Địa điểm qua cổng, nhưng gộp ít hơn cách chỉ gộp theo tên trùng** (độ tìm ra 61,0% so với 80,7%). Đổi lại đúng hơn (99,2% so với 95,7%). Trên data, 864 tên bị chia thành nhiều nhóm; “Việt Nam” nằm ở 2.915 nhóm. Codex xác nhận phần lớn chỗ chia này là thật sự cùng một nơi (26/30). Xem mục 4.
3. **Quan hệ người–địa điểm yếu hơn người–người**: chỉ 65% cạnh đúng khi đếm chặt (84% nếu coi “quê ở X” là sinh ra tại X). Quan hệ địa điểm–địa điểm đúng 98,8% nhưng chỉ bắt được khoảng 27% cặp có quan hệ. Xem mục 5.
4. Bản gom người cũ vẫn dạy trên tập chia lẫn (mục 2.1); chưa dạy lại.
5. **Quan hệ có tổ chức: cạnh ghi ra khá đúng, nhưng bắt được ít ở tổ chức–địa điểm** (Codex chấm, mục 5.4 đến 5.6; chấm trên bản cạnh chạy lần đầu, lúc tổ chức còn gom). Người–tổ chức đúng 97,5% (86,2% nếu đòi đúng cả loại; 96,3% sau khi coi `works_for`/`member_of` chồng lấn là chấp nhận được) và bắt được khoảng 83% cặp có quan hệ. Tổ chức–tổ chức đúng 90,0% (93,8% sau đọc lại) nhưng lúc đó chỉ 106 cạnh, bắt được khoảng 39% (khoảng tin cậy 24–67%). Tổ chức–địa điểm đúng 95,0% (98,8% sau đọc lại) nhưng **chỉ bắt được khoảng 5%**: model trên máy bỏ gần hết các tên dòng kiểu “Trường X (Huyện Y, Tỉnh Z)”, mà mẫu cho thấy đó đều là quan hệ thật (51/51). **Sau khi bỏ gom tổ chức, quan hệ được chạy lại** (mục 5.1): 16.974 cạnh, trong đó 12.515 cạnh cũ còn nguyên và 4.459 cạnh mới chưa được chấm. Chi phí tổng 0,410 USD, tức 2,56 USD cho 1 triệu node có loại (**vượt mức 2 USD theo cách tính này**) và 1,98 USD nếu tính mọi node (còn trong mức, dư khoảng 0,004 USD); lần chạy lại tốn thêm 0,101 USD (mục 5.7).

## 1. Tách node

`python -m src.entity build --types Person Organization Location --out out/multi` chạy NlpHUST một lần trên 101.153 bản ghi (172,7 giây trên GPU 6 GB) rồi chia đoạn theo nhãn PERSON, ORGANIZATION, LOCATION.

| Loại | Đoạn tên model trả | Node sau khi bỏ trùng trong bản ghi |
|---|---|---|
| Người | 61.770 (đúng bằng lần chạy chỉ-người trước) | 49.866 |
| Tổ chức | 44.497 | 42.771 |
| Địa điểm | 70.766 | 67.794 |
| Khác (một node cho mỗi bản ghi mà không node nào đã tách đại diện được) | | 46.592 |

Số `Other` trên là của `out/multi` (06/12), lúc node có loại trùng đúng tên dòng vẫn bị tạo thêm một node `Other` bên cạnh. Từ 07/12 nếu đúng một node có loại trùng tên dòng thì chính nó đại diện bản ghi; trên `out/multi-update` còn 28.105 node `Other`, các loại khác giữ nguyên.

Với `--types Person` (mặc định), `nodes.jsonl` và `id_map.jsonl` giống hệt từng byte bản chỉ-người cũ; với ba loại, 49.866 node người và các dòng `id_map` của chúng cũng giống hệt.

### 1.1. Codex chấm loại node

Mẫu: 80 node ngẫu nhiên mỗi loại trong bốn loại (320) cộng 10 câu đối chứng tự viết (330 mục). Codex thấy tên, tên dòng, nhóm phân loại, tối đa hai câu có tên, không thấy loại của máy.

| Máy gán | Codex: người | tổ chức | địa điểm | khác | không rõ |
|---|---|---|---|---|---|
| Người (80) | **76** | 0 | 2 | 1 | 1 |
| Tổ chức (80) | 0 | **76** | 0 | 2 | 2 |
| Địa điểm (80) | 1 | 0 | **77** | 2 | 0 |
| Khác (80) | 0 | 32 | 2 | **46** | 0 |

- Đúng loại: người 95,0% (khoảng 95%: 87,8–98,0), tổ chức 95,0% (87,8–98,0), địa điểm 96,2% (89,5–98,7). Đối chứng 10/10.
- Lỗi thấy: một mảnh tên (“Đông” trong “Phương Đông”, “Sơn” trong “Chàng Sơn”); danh hiệu (“Viện sĩ Viện Hàn lâm…”) gán là tổ chức; “Phật giáo” gán tổ chức; tên một nhà văn gán là địa điểm; “Hà Nội” trong “em bé Hà Nội phố cổ” (không phải tên riêng đang được nói tới).
- **Node `Other` có 32/80 là tên một tổ chức** (đa số tên trường): đó là node của chính bản ghi, và cả 32 bản ghi này đều đã có một node `Organization` riêng cho cùng tên. Nghĩa là không mất tổ chức, nhưng cùng một trường có hai node (một `Other`, một `Organization`).
- Mẫu nhỏ, và chỉ đo độ đúng của loại; không đo sót (tên có trong văn bản mà NlpHUST không tách).

## 2. Dữ liệu dạy và đo gom từ Wikipedia

### 2.1. Bản chia của người bị lẫn

`python -m src.entity wiki-audit --data data/wiki` đếm node ở tập test (val) có chung với train:

| | Câu | Đoạn | Bài | Thực thể |
|---|---|---|---|---|
| Test của `data/wiki` (người) | 30,19% | 45,33% | 81,98% | 0 |
| Val của `data/wiki` (người) | 30,82% | 46,13% | 82,78% | 0 |

Cách chia cũ chỉ tách theo **trang được liên kết tới** (thực thể): 0 thực thể chung, nhưng một bài có nhiều người thì người ở train và người ở test cùng một bài, nên cùng đoạn, cùng câu (câu nhắc hai người có thể được đánh dấu người này ở train và người kia ở test). Hạn chế này đã ghi ở `docs/report/person-grouping.md` (mục “Hạn chế của tập test”) cùng một phép đo trên phần test không chung câu với train: 99,3% đúng / 82,0% tìm ra (cả test: 98,9% / 83,3%), tức độ đúng và độ tìm ra không tụt rõ trên phần sạch. Phép đo đó không thay được việc chia sạch rồi dạy lại: mô hình người vẫn là mô hình đã học trên tập cũ.

### 2.2. Cách chia mới cho tổ chức và địa điểm

- Chọn trang theo hộp thông tin (`src/entity/grouping/kind_templates.json`, 20% trang theo băm tên), mỗi trang tối đa 30 lần nhắc.
- Một node chỉ được giữ nếu **thực thể và bài nguồn rơi vào cùng một tập** (cùng băm tên). Phần còn lại bị bỏ.
- Node ở val/test có **câu giống hệt một câu ở train** thì bị bỏ (bài Wikipedia chép lại câu của nhau).
- Lệnh `wiki` đo lại các số chung, và **dừng, không ghi file** nếu còn số nào khác 0.

| | Tổ chức | Địa điểm |
|---|---|---|
| Trang đích (thực thể) | 2.298 (+2.110 trang chuyển hướng) | 34.695 (+7.767) |
| Lần nhắc bị bỏ vì thực thể và bài khác tập (đếm lúc đọc, trước trần 30 lần nhắc mỗi thực thể) | 24.883 | 118.367 |
| Node bị bỏ khỏi val/test vì câu trùng với train | 1 | 4 |
| Node giữ lại (sau trần 30 lần nhắc mỗi thực thể và bỏ câu trùng) | 26.045 | 86.108 |
| Train / val / test (node) | 24.302 / 882 / 861 | 75.108 / 5.367 / 5.633 |
| Chung câu / đoạn / bài / thực thể với train | 0 / 0 / 0 / 0 (cả val và test) | 0 / 0 / 0 / 0 (cả val và test) |

**Một lỗi thấy khi chạy thật.** Lần dựng đầu dừng vì `LeakError`: test có 1 node (tổ chức) và 4 node (địa điểm) chung nguyên câu với train, do bài Wikipedia chép câu của bài khác. Chỉ khớp bài và thực thể chưa đủ để chặn; sửa bằng bước bỏ câu trùng ở trên (có test đỏ trước khi sửa).

### 2.3. Hạn chế của dữ liệu

- Tổ chức: test chỉ 861 node (3.288 cặp thật). Một sai số vài điểm là bình thường; kết quả cổng của tổ chức nên đọc với điều này.
- Số lần nhắc bị bỏ vì khác tập lớn hơn số node giữ lại (24.883 so với 26.045 ở tổ chức; 118.367 so với 86.108 ở địa điểm), nên phân bố có thể lệch so với tập đầy đủ (bỏ nhiều node của bài có nhiều thực thể).
- Chưa kiểm val và test có chung câu với nhau hay không (chỉ kiểm với train).
- Nhãn đúng là “cùng trang Wikipedia”: tên cũ/mới, đơn vị hành chính cùng tên (thị trấn X, huyện X) dễ bị nhãn Wikipedia gộp hoặc tách theo cách khác với data của mình.
- **Node vai diễn lẫn vào dữ liệu dạy.** Thiết kế là tổ chức và địa điểm không có node vai (“đóng vai X”), nhưng mã nhận vai của dữ liệu người vẫn chạy cho hai loại này: train tổ chức có 7.346/24.302 node vai (30,2%), test 125/861 (14,5%); train địa điểm 7.301/75.108 (9,7%), test 125/5.633 (2,2%). Đó là tên nhân vật phim (“Vince”, “James Bond”), không phải tổ chức hay địa điểm. Mã đã sửa (có test); dữ liệu và mô hình tổ chức, địa điểm trong báo cáo này vẫn là bản dựng trước khi sửa, có lẫn node vai. Chi tiết và ví dụ: [multi-type-data.md](multi-type-data.md) mục 6.

## 3. Mô hình gom và cổng đo

Mỗi loại một mô hình riêng: multilingual-e5-base (ghim revision) tinh chỉnh với hai dấu `[M] … [/M]` quanh tên, cùng siêu tham số như bản người (2 epoch, batch 64, lr 2e-5, nhiệt độ 0,05, seed 1). Tổ chức: 137 bước, 112 giây; địa điểm: 658 bước, 665 giây; đỉnh VRAM 3,2–3,3 GB (RTX 4050 6 GB).

Đo ba cách mã hóa (`mean` và `span`: bộ mã hóa chưa dạy; `marked`: bộ đã dạy). Ngưỡng gộp do **tập val** chọn (độ đúng ≥ 95% ở mọi nhóm cặp), rồi cổng xét trên **tập test**.

### 3.1. Tổ chức (test 861 node, 3.288 cặp thật)

| Cách | Ngưỡng gộp | Cặp gộp | Đúng | Tìm ra được |
|---|---|---|---|---|
| `mean` | 0,987 | 92 | 98,9% | 2,8% |
| `span` | 0,967 | 54 | 100% | 1,6% |
| **`marked`** | 0,578 | 3.305 | **97,9%** | **98,4%** |
| Mốc: chỉ gộp theo tên trùng | | 2.320 | 100% | 70,6% |

Theo nhóm cặp (`marked`, ở ngưỡng gộp):

| Nhóm cặp | Val: đúng / tìm ra | Test: đúng / tìm ra | Cặp gộp trên test |
|---|---|---|---|
| Tất cả | 98,0% / 91,9% | 97,9% / 98,4% | 3.305 |
| Cùng bản ghi | 98,8% / 96,0% | 100% / 100% | 142 |
| Trùng tên, khác bản ghi | 100% / 99,8% | 100% / 99,8% | 2.314 |
| **Tên khác nhau** | **95,4%** / 82,7% | **91,9%** / 94,2% | 849 (69 gộp sai) |
| Thiếu câu | 100% / 100% | 97,3% / 100% | 37 |

**Cổng: không qua khi đo tự động.** Nhóm “tên khác nhau” là nhóm yếu nhất; ngưỡng val chọn đúng vừa chạm 95,4% và trên test rơi xuống 91,9% (849 cặp gộp, 69 sai). Các mốc khác của cổng đều đạt (độ tìm ra hơn hai cách chưa dạy 95,7 điểm; gộp nhầm bản chỉ có tiêu đề 0%; “vai” không có nghĩa). Theo quy tắc đặt từ đầu, `group --type Organization` từ chối chạy.

**Quyết định của người dùng (2026-12-06): coi kết quả này là đạt và chấp nhận gom nhóm.** Báo cáo đo **không bị sửa**: `out/multi/entity/grouping-organization/eval.json` vẫn ghi `gate.passed = false`. Việc gom chạy bằng `group --type Organization --accept-failed-gate`, và `out/multi/grouping_summary.organization.json` ghi `gate: {passed: false, accepted_by_user: true, weakest: [different_name, 0,9187]}`. Ngưỡng, luật và mô hình không đổi. Các điều phải nhớ khi dùng nhóm tổ chức:

- Trên test, 69 trong 849 cặp “tên khác nhau” mà mô hình gộp là gộp sai (8,1%). Cạnh quan hệ có tổ chức dùng nhóm này nên thừa hưởng lỗi đó.
- Mô hình học trên dữ liệu có lẫn node vai diễn (30,2% node train; mục 2.3). Test cũng có 125/861 node vai, nên một phần cặp sai là cặp có node không phải tổ chức; bỏ các cặp đó độ đúng nhóm “tên khác nhau” khoảng 93% (ước tính từ script chẩn đoán, không phải số đo). Chưa dạy lại trên dữ liệu đã bỏ node vai.
- Test chỉ 861 node; giá trị thật của chênh lệch val–test (95,4% so với 91,9%) không tách được khỏi sai số của tập nhỏ, nên không biết mô hình “thật sự” đúng bao nhiêu ở nhóm này.
- **Sau quyết định này, Codex chấm cặp trên data thật (mục 4.5) và cho độ đúng thấp hơn nhiều** (57,5% cặp gộp không tính cùng dòng; 38% cặp gộp tên khác nhau). Quyết định chấp nhận được đưa ra khi chưa có phép đo đó.
- Mô hình chưa dạy (`mean`, `span`) gộp được rất ít ở độ đúng 95%, nên giá trị đến từ bước tinh chỉnh.

**Quyết định tiếp theo của người dùng (2026-12-07): tạm bỏ gom tổ chức.** Sau khi Codex chấm trên data thật (mục 4.5), người dùng chọn không gom tổ chức. Làm bằng `python -m src.entity group --type Organization --out out/multi --no-merge`: không gộp gì, không cần mô hình hay báo cáo đo, mỗi node là một tổ chức (`organization_id` là mã node; `name_only` 24.048, `single` 18.719, `test_record` 4). Bốn file `organizations.jsonl`, `membership.organization.jsonl`, `suggestions.organization.jsonl`, `grouping_summary.organization.json` vẫn được ghi, để bước quan hệ và graph dùng như thường; tóm tắt ghi `merged: false`, ngưỡng rỗng, không còn khóa `gate`. Mô hình `entity/grouping-organization/` và `eval.json` (vẫn `gate.passed = false`) không bị đụng. Muốn gom lại: `group --type Organization --out out/multi --accept-failed-gate`; đã chạy thử vào thư mục khác và so sánh: bốn file giống hệt từng byte bản gom trước đó. Cạnh quan hệ có tổ chức đã được chạy lại trên node chưa gom (mục 5).

### 3.2. Địa điểm (test 5.633 node, 14.840 cặp thật)

| Cách | Ngưỡng gộp | Cặp gộp | Đúng | Tìm ra được |
|---|---|---|---|---|
| `mean` | 1,000 | 10 | 100% | 0,07% |
| `span` | 0,992 | 11 | 100% | 0,07% |
| **`marked`** | 0,877 | 9.121 | **99,2%** | **61,0%** |
| Mốc: chỉ gộp theo tên trùng | | 12.510 | 95,7% | 80,7% |

| Nhóm cặp (`marked`) | Val: đúng / tìm ra | Test: đúng / tìm ra | Cặp gộp trên test |
|---|---|---|---|
| Tất cả | 99,5% / 57,7% | 99,2% / 61,0% | 9.121 |
| Cùng bản ghi | 100% / 60,8% | 97,4% / 54,2% | 233 |
| Trùng tên, khác bản ghi | 99,5% / 62,5% | 99,4% / 70,4% | 8.474 |
| Tên khác nhau | 98,1% / 10,6% | 95,9% / 16,2% | 414 |
| Thiếu câu | 100% / 60,4% | 100% / 81,0% | 153 |

**Cổng: qua** (mọi nhóm cặp ≥ 95%, nhóm yếu nhất “tên khác nhau” 95,9%; hơn hai cách chưa dạy 60,9 điểm; mốc gộp nhầm bản chỉ có tiêu đề 0%).

**Điều cổng không nói được: mô hình gộp ít hơn cách gộp theo tên trùng.** Cổng (theo spec 13.3) so với hai cách chưa dạy, không so với việc chỉ gộp tên trùng. Trên cùng tập test, gộp theo tên trùng tìm ra 80,7% cặp thật với độ đúng 95,7%; mô hình tìm ra 61,0% với độ đúng 99,2%. Với cặp trùng tên khác bản ghi, mô hình tìm ra 70,4% (mốc 100%). Nói cách khác mô hình để cùng một nơi ở nhiều nhóm với mức đúng cao hơn, nhưng **không bù lại bằng việc gộp được tên khác nhau** (16,2%). Đây là lần đầu một loại qua cổng mà độ tìm ra thấp hơn mốc tên trùng (người: 83,3% so với 73,5%; tổ chức, không qua cổng: 98,4% so với 70,6%).

### 3.3. Hệ quả của quy tắc tên kèm chú thích

Một tổ chức hay địa điểm đứng trong tên dòng mà liền sau là cụm trong ngoặc thì tên node kèm cụm đó (“Trường THCS Tân Hà (Lâm Hà, Lâm Đồng)”); node chỉ có tên dòng (không câu mô tả, không node cùng loại khác trên dòng) là `name_only`, không đem so. Wikipedia không có ca này (trường trùng tên ở hai nơi) nên không dạy được; luật này thay cho dữ liệu dạy. Trên data:

| | Tổ chức | Địa điểm |
|---|---|---|
| Node | 42.771 | 67.794 |
| `name_only` (không đem so) | 24.048 (56%) | 87 (0,1%) |
| Cái giá | hai bản ghi cùng một trường mà chỉ có tên dòng không được gộp | không đáng kể |

Vì vậy hơn một nửa node tổ chức (56%) vẫn đứng riêng, dù mô hình gộp được các node còn lại.

## 4. Gom địa điểm và tổ chức trên `out/multi`

Mục này nói về địa điểm (đầu mục và 4.1 đến 4.3), rồi bản gom tổ chức đã chạy trước khi người dùng chọn bỏ gom (4.4 và 4.5; mục 3.1). `out/multi` hiện **không gom** tổ chức; số liệu ở 4.4 và 4.5 là của bản gom đã bỏ.

`python -m src.entity group --out out/multi --type Location`: 2.551.835 cặp ứng viên, 2 phút 03 giây trên GPU.

Ghi chú về một lỗi: lần chạy đầu hết bộ nhớ GPU (tìm hàng xóm một lượt 2.048 node × 67.794 node = 1,55 GB). Đã sửa bằng cách thu nhỏ khối theo số node (`cluster.block_for`, có test đỏ trước). Gom lại người bằng khối mới cho kết quả **giống hệt từng byte** `out/`.

| | Số |
|---|---|
| Node địa điểm | 67.794 |
| Địa điểm sau khi gom | 13.781 (bớt 79,7%) |
| Có từ hai node | 5.167 (59.180 node) |
| Đứng một mình (đã so) | 8.527 node (8.614 nhóm một node, tính cả node chỉ có tên) |
| Chỉ có tên (87) | không đem so |
| Cặp gợi ý (gần ngưỡng, không gộp) | 77.492 |
| Nhóm lớn nhất | Thanh Hóa 1.698, Hà Nội 1.326, TP.HCM 930, Nghệ An 899, Việt Nam 807 |

### 4.1. Tên bị chia thành nhiều nhóm

- 864 tên (theo tên nhóm) nằm ở nhiều hơn một nhóm, gồm 46.143 / 67.794 node (68%).
- “Việt Nam”: 2.915 nhóm, 9.060 node (1.811 nhóm chỉ một node, 95 nhóm từ 10 node trở lên; nhóm lớn nhất 807, 497, 350…). “Hà Nội”: 247 nhóm; “Nghệ An” 38; “Hải Phòng” 32.
- Hệ quả khi dùng sau này: **`location_id` không thể coi là một nơi duy nhất**; truy vấn theo tên phải lấy hợp mọi nhóm cùng tên.

### 4.2. Codex chấm cặp địa điểm

Mẫu chính 144 mục: 90 cặp máy đã gộp (theo cùng cách rút mẫu như bản người: cùng dòng 10, ít thông tin 15, khác tên 20, nơi được nhắc nhiều 15, trùng tên khác dòng 30), 30 cặp **trùng tên, khác dòng mà máy để hai nhóm**, và 24 cặp đối chứng lấy từ Wikipedia test (dùng đáp án Wikipedia). Thêm mẫu 50 cặp **cùng dòng đã bị gộp** (mục 4.3). Codex không thấy quyết định của máy.

| Loại cặp | Số cặp | Codex: cùng | khác | không rõ | Đọc lại: cùng |
|---|---|---|---|---|---|
| Máy gộp: trùng tên, khác dòng | 30 | 29 | 1 | 0 | 30 |
| Máy gộp: tên khác nhau | 20 | 19 | 1 | 0 | 19 |
| Máy gộp: nơi được nhắc nhiều | 15 | 15 | 0 | 0 | 15 |
| Máy gộp: ít thông tin | 15 | 15 | 0 | 0 | 15 |
| Máy gộp: cùng dòng | 10 | 5 | 5 | 0 | 6 |
| **Máy để hai nhóm** (trùng tên, khác dòng) | 30 | **26** | 2 | 2 | 26 |
| Đối chứng | 24 | 22 đúng | | | |

- **Cặp máy gộp (không tính cùng dòng): 78/80 theo Codex, 79/80 sau khi đọc lại** (98,8%; 93,3–99,8). Cái sai còn lại: “huyện Gò Công Tây” và “huyện Gò Công Đông” bị gộp.
- **Cặp máy để hai nhóm: 26/30 thật sự cùng một nơi** (86,7%; 70,3–94,7). Các cặp là “Hà Nội”, “Việt Nam”, “Thanh Hóa”… ở hai bản ghi khác nhau. Đây là chỗ mất nhiều nhất của mô hình và khớp với độ tìm ra thấp ở mục 3.2. Mẫu rút theo node nên nghiêng về các tên phổ biến.
- Đối chứng: 22/24. Hai cặp sai: “xã Phan Ngọc Hiển” (nhãn Wikipedia cho là cùng nhà báo cùng tên, Codex đúng hơn nhãn), và “Lazio” với “Fontechiari” (Codex trả lời sai).
- Codex gắn “không phải địa điểm” cho 4 cặp (“Bru”, “Nam” trong “Việt Nam”, “An”, “Bạc Liêu” trong biệt hiệu): đúng với kết quả tách ở mục 1.1.

### 4.3. Gộp nhầm hai đơn vị trong cùng một bản ghi

Codex chấm 10 cặp cùng dòng thì sai một nửa, nên lấy thêm 50 cặp (mỗi nhóm một cặp; dùng kết quả này làm số chính):

| | Số cặp |
|---|---|
| Codex: cùng một nơi | 34 |
| Codex: khác | 15 |
| Codex: không rõ | 1 |
| Đọc lại: cùng một nơi | **36** (72,0%; 58,3–82,5) |
| Đọc lại: khác / không rõ | 13 / 1 |

Lỗi thấy là hai đơn vị hành chính khác cấp mang cùng tên trong một địa chỉ (“thị trấn Vũ Quang” với “huyện Vũ Quang”, “Quận 6” với “phường 6”, “miền Trung” với “miền Nam”). Đọc lại đổi hai cặp từ “khác” sang “cùng” (“Hương Trà (Thị xã Hương Trà…)” với “Thị xã Hương Trà”; “Đạ Huoai (Huyện Đạ Huoai…)” với “Huyện Đạ Huoai”: cùng một tên được viết kèm địa chỉ).

Quy mô trên toàn data: 856 cặp (nhóm, bản ghi) có từ hai node địa điểm cùng bản ghi trong một nhóm (930 cặp node), trên 39.768 cặp node cùng bản ghi. Ước tính khoảng 260 cặp (28%) là gộp nhầm. Hệ quả: cạnh `located_in` giữa hai đơn vị đó mất, vì hai đầu cùng một nhóm (mục 5). Khoảng 95% của tỉ lệ này rộng (mẫu 50).

### 4.4. Gom tổ chức (bản đã thử, hiện đã bỏ)

`python -m src.entity group --type Organization --out out/multi --accept-failed-gate`: 680.049 cặp ứng viên. Cờ `--accept-failed-gate` vì mô hình không qua cổng đo tự động và người dùng chấp nhận (mục 3.1). Lệnh này ghi bốn file `organizations.jsonl`, `membership.organization.jsonl`, `suggestions.organization.jsonl`, `grouping_summary.organization.json`; các file đã có ở `out/multi` giữ nguyên từng byte (so sha1 trước và sau). Các bảng dưới là của lần gom đó; bốn file hiện nay là bản không gom (mục 3.1).

| | Số |
|---|---|
| Node tổ chức | 42.771 |
| Tổ chức sau khi gom | 26.402 (bớt 38,3%) |
| Có từ hai node | 1.578 (17.947 node) |
| Đứng một mình (đã so) | 772 |
| Chỉ có tên (`name_only`, không đem so) | 24.048 (56%) |
| Cặp gợi ý (gần ngưỡng, không gộp) | 4.942 |
| Nhóm lớn nhất | Ban Chấp hành Trung ương Đảng Cộng sản Việt Nam 467 node, Công an nhân dân Việt Nam 429, Quốc hội Việt Nam 379, đội tuyển bóng đá quốc gia Việt Nam 302, Quân đội nhân dân Việt Nam 258, Tập đoàn Vingroup 240 |

- 58 tên nằm ở nhiều hơn một nhóm (1.548 node, 3,6%); đáng kể nhất là “Bộ Giáo dục và Đào tạo” (11 nhóm, 212 node). Như địa điểm, **`organization_id` không thể coi là một tổ chức duy nhất**; truy vấn theo tên nên lấy hợp mọi nhóm cùng tên.
- 875 nhóm có hai node tổ chức cùng một bản ghi (6.000 cặp node). Trên test Wikipedia, cặp cùng bản ghi mà mô hình gộp đúng 100% (142 cặp); trên data thật Codex chấm thấp hơn nhiều (mục 4.5).
- **10.870 trong 17.947 node được gom (61%) mang tên khác tên phổ biến nhất của nhóm** (1.377 trong 1.578 nhóm có từ hai tên khác nhau): phần lớn tác dụng của việc gom là gộp tên khác nhau, đúng chỗ mục 4.5 cho thấy sai nhiều.

### 4.5. Codex chấm cặp tổ chức (bản gom đã bỏ)

Cách làm giống mục 4.2: mẫu chính 136 mục gồm 90 cặp máy đã gộp (cùng dòng 10, ít thông tin 15, khác tên 20, tổ chức được nhắc nhiều 15, trùng tên khác dòng 30), 30 cặp **trùng tên, khác dòng mà máy để hai nhóm**, và 16 cặp đối chứng lấy từ Wikipedia test (không có nhóm “trùng tên, khác người”: test tổ chức không có cặp loại này); thêm mẫu 50 cặp **cùng dòng đã gộp**. Codex không thấy quyết định của máy. Tôi đọc lại 31 cặp Codex cho là khác: không đổi cặp nào (vài cặp mơ hồ như “ĐH FPT” với “FPT”, “National Geographic Traveller” với “National Geographic” được giữ là khác).

| Loại cặp | Số cặp | Codex: cùng | khác | không rõ | Gắn cờ “sai loại node” |
|---|---|---|---|---|---|
| Máy gộp: trùng tên, khác dòng | 30 | 27 | 3 | 0 | 3 |
| Máy gộp: tên khác nhau | 20 | 7 | 11 | 2 | 2 |
| Máy gộp: ít thông tin | 15 | 7 | 8 | 0 | 2 |
| Máy gộp: tổ chức được nhắc nhiều | 15 | 5 | 9 | 1 | 0 |
| Máy gộp: cùng dòng (mẫu chính) | 10 | 4 | 6 | 0 | 3 |
| Máy gộp: cùng dòng (mẫu thêm) | 50 | 17 | 31 | 2 | 6 |
| **Máy để hai nhóm** (trùng tên, khác dòng) | 30 | 22 | 4 | 4 | 5 |
| Đối chứng (Wikipedia) | 16 | Codex khớp 16/16 | | | |

- **Cặp máy gộp (không tính cùng dòng): 46/80 thật sự cùng một tổ chức (57,5%; 46,6–67,7)**, 31 khác, 3 không rõ. Địa điểm là 78/80 (mục 4.2).
- Theo loại cặp: trùng tên, khác dòng đúng 90,0% (27/30; 74,4–96,5), ổn. Ba loại còn lại đều thấp: tên khác nhau 35,0% (7/20; 18,1–56,7), ít thông tin 46,7% (7/15), tổ chức được nhắc nhiều 33,3% (5/15); gộp ba loại này 19/50 (38,0%; 25,9–51,8). Mẫu nhỏ nên khoảng tin cậy rộng, nhưng khoảng cách với độ đúng 91,9% của nhóm “tên khác nhau” trên test Wikipedia là rất lớn.
- **Cặp cùng dòng: 17/50 cùng một tổ chức (34,0%; 22,4–47,8)**; cộng mẫu chính là 21/60 (35,0%). Trên test Wikipedia cùng loại cặp này đúng 100% (142 cặp gộp).
- **Lỗi thấy:** (1) hai tổ chức liên quan nhưng khác: “Quốc hội Việt Nam” với “Văn phòng Quốc hội”, “Công an TP.HCM” với “Bộ Công an”, “ĐH FPT” với “FPT”, “Viện vắc-xin IVAC” với “VNVC”, “CLB Xe đạp Hồ Tây” với “CLB câu cá Hồ Tây”; (2) trường cùng khuôn tên ở nơi khác: “THPT Mạc Đĩnh Chi” với “THPT Mộc Lỵ”, “Trường Hữu Nghị 80” với “Hữu Nghị T78”, “Hermann Gmeiner” Thanh Hóa với Hà Nội, “tiểu học Đồng Nhân” với “Đằng Giang”; (3) tên chung chung: “Sư đoàn” (hai sư đoàn), “đoàn thể thao Việt Nam” (hai kỳ đại hội); (4) mảnh tên không phải tổ chức (“đồng”, “Nội”) bị gộp với tổ chức cùng dòng.
- Cặp đúng phần lớn là cùng một tên viết khác (“Bộ tài Chính Việt Nam” với “Bộ Tài chính”, “VCCorp” với “Công ty Cổ phần VCCorp”, “Georgia Tech” với “Học viện Công nghệ Georgia”): mô hình gộp được nhiều tên khác nhau, nhưng gộp luôn cả những tên chỉ gần nhau.
- **Cặp máy để hai nhóm: 22/30 thật sự cùng một tổ chức (73,3%; 55,6–85,8)**, tức mô hình còn bỏ sót một phần gộp của các tên trùng nhau ở hai bản ghi.
- **Điều không nói được:** vì sao data thật kém hơn test Wikipedia nhiều như vậy. Giả thuyết (chưa kiểm): ngưỡng gộp 0,578 chọn trên val Wikipedia, nơi hiếm cặp “cùng khuôn tên” (cùng tên khác thực thể chỉ 1.045 cặp trong dữ liệu dạy), còn data của ta có rất nhiều trường và cơ quan cùng khuôn tên.
- **Hệ quả:** số 91,9% ở mục 3.1 không đại diện cho data thật; các cặp gộp tên khác nhau (61% node được gom) đúng khoảng 38% theo mẫu 50 cặp ở trên (25,9–51,8). Người dùng đã chọn bỏ gom tổ chức (mục 3.1) và quan hệ được chạy lại trên node chưa gom (mục 5), nên cạnh có tổ chức không còn nối vào các nhóm này.

## 5. Quan hệ: sáu hồ sơ cặp loại

`python -m src.relation extract --out out/multi --ontology out/multi/ontology --types Person Organization Location --update-ontology`. Ba bước như bản người (model trên máy ≥ 0,5, Jev “có quan hệ trực tiếp không” ≥ 0,8, Jev chọn loại ≥ 0,9); mỗi cặp loại có một hồ sơ riêng (nhãn của model trên máy, câu hỏi, danh sách đáp án). Sáu cặp loại đều đã chạy. Người–người, người–địa điểm và địa điểm–địa điểm chạy một lần. Ba cặp có tổ chức chạy hai lần: lần đầu khi tổ chức còn được gom (mục 3.1), lần sau khi người dùng bỏ gom (2026-12-07); `edges.jsonl` và các số ở mục 5.1 là của lần sau. Lần sau dùng lại cache nên không hỏi lại Jev các câu đã có. Năm hồ sơ mới được Codex chấm trên kết quả **lần đầu** (mục 5.2 đến 5.6); các cạnh chỉ có ở lần sau chưa được chấm. Người–người dùng số đo cũ ở `docs/report/relation.md`.

### 5.1. Số cặp, số cạnh, tiền (tổ chức chưa gom)

Lần đầu (tổ chức còn gom) cho 111.689 cặp, 12.899 cạnh, 7.352.237 token, 0,3088 USD: người–tổ chức 10.356 cặp và 5.371 cạnh, tổ chức–tổ chức 3.635 và 106, tổ chức–địa điểm 47.814 và 1.832. Bảng dưới là lần sau.

| Hồ sơ | Cặp cùng dòng | Qua bộ lọc trên máy | Qua “có/không” | Cạnh | Token vào | USD |
|---|---|---|---|---|---|---|
| Người – Người | 7.004 | 2.948 | 1.511 | 1.403 | 966.100 | 0,0406 |
| Người – Tổ chức | 15.238 | 12.521 | 8.338 | 7.884 | 3.351.584 | 0,1408 |
| Người – Địa điểm | 23.516 | 16.797 | 3.489 | 2.900 | 2.371.551 | 0,0996 |
| Tổ chức – Tổ chức | 17.099 | 4.549 | 849 | 623 | 763.315 | 0,0321 |
| Tổ chức – Địa điểm | 60.789 | 8.652 | 3.209 | 2.877 | 1.656.080 | 0,0696 |
| Địa điểm – Địa điểm | 19.364 | 4.760 | 1.300 | 1.287 | 658.968 | 0,0277 |
| **Tổng** | **143.010** | **50.227** | **18.696** | **16.974** | **9.767.598** | **0,4102** |

- Cạnh theo loại: `works_for` 4.503, `member_of` 3.118, `owns` 263 (người–tổ chức, 7.884); `subsidiary_of` 562 và `collaborates_with` 61 (tổ chức–tổ chức, 623; `collaborates_with` còn 156 cạnh người–người); `located_in` 4.164 (2.877 tổ chức–địa điểm và 1.287 địa điểm–địa điểm); `born_in` 1.722, `lives_in` 1.178 (người–địa điểm); 16 loại người–người như cũ (1.403 cạnh). 19.589 thực thể có ít nhất một quan hệ.
- **Vì sao số cặp và cạnh có tổ chức tăng so với lần đầu.** Bước tìm cặp xét cặp **thực thể**, mỗi cặp một lần, từ một dòng (`src/relation/README.md`). Khi tổ chức còn gom, nhóm có mặt ở nhiều bản ghi chỉ cho một cặp; khi chưa gom, mỗi node là một thực thể nên mỗi bản ghi cho một cặp riêng (cặp có mặt ở nhiều dòng giảm từ 11.348 xuống 6.521; số cặp từ 111.689 lên 143.010). Cạnh người–tổ chức vì vậy lặp theo từng bản ghi: cùng một người và cùng một tên tổ chức ở hai bản ghi là hai cạnh tới hai node.
- **So với lần đầu:** 12.515 trong 12.899 cạnh cũ còn nguyên (cùng loại, cùng hai node); 384 cạnh không còn (154 cặp node này nay mang loại khác, 230 cặp không còn là cạnh); có thêm 4.459 cạnh mới. Xem lướt 18 cạnh tổ chức–tổ chức mới thấy phần lớn là quan hệ thuộc/trực thuộc có vẻ thật (“trực thuộc Bộ Xây dựng”, “thuộc Tập đoàn Vingroup”); đây là Claude xem, không phải số đo, và **chưa chấm Codex**.
- **Bộ lọc trên máy gần như không lọc ở người–tổ chức**: 12.521 trên 15.238 cặp (82%) qua ngưỡng 0,5, nên hồ sơ này gửi Jev nhiều nhất (3,4 triệu token). Chưa thử đổi ngưỡng.
- Tiền Jev của từng lần chạy: lần đầu cho ba cặp có tổ chức 243 lượt gọi, 23.998 câu hỏi, 3.355.618 token, khoảng 0,141 USD; **lần sau (chạy lại sau khi bỏ gom) 162 lượt gọi, 15.909 câu hỏi, 2.415.361 token, khoảng 0,101 USD** (người–tổ chức +0,049; tổ chức–tổ chức +0,026; tổ chức–địa điểm +0,027). Bản chạy thử không gọi Jev ước tính 0,075 USD cho 11.138 cặp ở bước có/không; số thật cao hơn vì còn các câu chọn loại. 4 dòng bị bỏ vì bản ghi mang cờ bản test (`test_record`); 7 cặp qua cả ba bước nhưng không có câu bằng chứng nên không ghi cạnh (cả bản chạy: 16.981 cặp qua, 16.974 cạnh). Model trên máy phải chấm thêm 38.026 cặp mới (không tốn tiền).
- **Chi phí cho 1 triệu node:** 0,4102 USD cho 160.431 node có loại (người, tổ chức, địa điểm) ứng với **2,56 USD/1 triệu node**, **vượt mức 2 USD** theo cách tính này; tính trên mọi 207.023 node (kể cả 46.592 node `Other` không tham gia) thì 1,98 USD, còn trong mức nhưng chỉ dư khoảng 0,004 USD. Lần đầu là 1,92 và 1,49. Đây là ước tính theo giả định số cặp tăng tỉ lệ với số node, và mẫu số nào đúng với yêu cầu 2 USD là quyết định của chủ repo. Con số 3,45 USD mà chủ repo đã chấp nhận là ước tính cho đủ 6 cặp loại; số đo thật thấp hơn.
- Người–người, người–địa điểm, địa điểm–địa điểm (5.590 cạnh không có tổ chức) **giống hệt từng dòng, đúng thứ tự** so với lần đầu (cùng cache, không gọi Jev lại).
- Chạy lại sau lần chạy lại (`--no-api`): 0 lần gọi Jev, `edges.jsonl`, `pairs.jsonl`, `reports/relation.json`, `summary.json` và ba file cache giống hệt từng byte (so sha1).

### 5.2. Codex chấm: Người – Địa điểm

Mẫu 252 mục: 240 cặp (cạnh 80, bị bỏ ở bộ lọc trên máy 70, ở bước có/không 80, ở bước chọn loại 10; rút ngẫu nhiên đều trong từng nhóm) và 12 câu đối chứng tự viết. Codex thấy nhóm, tên dòng, mô tả (có đánh dấu `[A]`, `[B]`) và hai tên; không thấy quyết định của máy. Chia mỗi lô 20 mục (lô 30 mục bị sót câu trả lời cuối).

| Số đo | Codex | Đọc lại | Nếu coi “quê ở X” là sinh ra tại X |
|---|---|---|---|
| Cạnh mà hai bên đúng là có quan hệ | 68,8% (55/80; 57,9–77,8) | **65,0%** (52/80; 54,1–74,5) | 83,8% (67/80; 74,2–90,3) |
| Đúng cả quan hệ, loại, chiều | 62,5% | 63,7% (51/80; 52,8–73,4) | |
| Tỉ lệ bắt được (ước tính cho 23.516 cặp) | 65,6% (51,9–84,7) | 64,3% (50,4–84,1) | |
| Đối chứng | 12/12; đúng loại 6/6 | | |

Theo nhóm kết quả của máy:

| Máy quyết | Cặp trong tập | Cặp trong mẫu | Codex: có quan hệ | Gắn cờ “sai loại node” |
|---|---|---|---|---|
| ghi cạnh | 2.900 | 80 | 55 | 2 |
| bỏ ở bộ lọc trên máy | 6.719 | 70 | 1 | 28 |
| bỏ ở câu có/không | 13.308 | 80 | 5 | 5 |
| bỏ ở bước chọn loại | 589 | 10 | 2 | 1 |

Theo loại máy ghi (đọc lại): `born_in` 28/45 đúng; `lives_in` 24/35 đúng.

Cạnh sai (đọc lại), 28 cạnh trong 80:

| Kiểu | Số cạnh | Ví dụ |
|---|---|---|
| “Quê ở X” ghi thành `born_in` | 15 | “Trần Bàn (tiến sĩ 1442)… quê ở xã Từ Sơn”, “Phan Tất Thông… quê ở tỉnh Nghệ An” |
| “Nổi tiếng tại Việt Nam”, “gốc Tây Ban Nha” ghi thành `lives_in` hoặc `born_in` | 6 | “Anh Quân… nổi tiếng tại Việt Nam”; “Andrea… gốc Tây Ban Nha” |
| Một bên không phải người/địa điểm | 2 | “Vùng 4 Hải quân”, “Cornell” (trường đại học) |
| Khác (chỉ thờ cúng, đại biểu của đoàn…) | 3 | “làng Trạch Xá” trong thần tích |
| Không rõ | 2 | “di tản sang Mỹ”, “cát cứ tại Tế Giang” |

**Quy ước chưa chốt: “quê ở X”.** 673 trong 1.722 cạnh `born_in` có chữ “quê” trong câu bằng chứng (39%), và nhiều cạnh `lives_in` khác chỉ nêu “nổi tiếng ở X” (120/1.178). Codex trả lời không nhất quán trên “quê ở” (bốn cặp “có, loại khác”, mười một cặp “không” hoặc “không rõ”). Theo nghĩa chặt (sinh ra tại X) thì 65%; nếu “quê ở X” được tính là gần với sinh ra tại X thì 84%. Chủ repo cần quyết quy ước này.

Cặp bị bỏ sót: ước tính bắt được 64% cặp có quan hệ (khoảng 95%: 50–84), mất ở câu có/không 27% (khoảng 830 cặp), ở bước chọn loại 4%, ở bộ lọc trên máy 3%. Bộ lọc trên máy không phải chỗ mất ở hồ sơ này.

### 5.3. Codex chấm: Địa điểm – Địa điểm

Mẫu 233 mục: 221 cặp (cạnh 80, bị bỏ ở bộ lọc 70, ở bước có/không 60, ở bước chọn loại 11 là hết) và 12 câu đối chứng.

| Số đo | Codex | Đọc lại |
|---|---|---|
| Cạnh `located_in` đúng | 96,2% (77/80; 89,5–98,7) | **98,8%** (79/80; 93,3–99,8) |
| Đúng cả quan hệ, loại, chiều | 95,0% | 97,5% (78/80; 91,3–99,3) |
| Tỉ lệ bắt được (ước tính cho 19.364 cặp) | 25,1% (19,5–34,0) | **26,7%** (20,6–36,8) |
| Số cặp có quan hệ ước tính trong 19.364 | khoảng 4.940 | khoảng 4.760 |
| Đối chứng | 10/12 | |

| Máy quyết | Cặp trong tập | Cặp trong mẫu | Codex: có quan hệ | Gắn cờ “sai loại node” |
|---|---|---|---|---|
| ghi cạnh | 1.287 | 80 | 77 | 0 |
| bỏ ở bộ lọc trên máy | 14.604 | 70 | 13 | 10 |
| bỏ ở câu có/không | 3.460 | 60 | 17 | 9 |
| bỏ ở bước chọn loại | 11 | 11 | 5 | 2 |

- Cạnh đúng 98,8%, nhưng **chỉ bắt được khoảng một phần tư** cặp có quan hệ. Mất ở bộ lọc trên máy khoảng 55% cặp có quan hệ (model trên máy cho điểm thấp cả với “Huyện Long Điền, Bà Rịa – Vũng Tàu”), rồi ở câu có/không (điểm 0,36–0,78 cho các địa chỉ viết dạng “phường 9, thành phố Mỹ Tho”).
- Đối chứng sai hai cặp, đều do tôi viết câu chưa chặt: “Phố Lê Lợi ở Huế” thì phố vẫn nằm trong Huế (Codex đúng), “Đèo Hải Vân nằm giữa ranh giới…” thì không rõ nằm trong bên nào.
- Đọc lại đổi: hai cạnh “nằm trong theo chuỗi địa chỉ” (phường Trung Dũng – tỉnh Đồng Nai; Clarkston – Hoa Kỳ) từ “không” sang “có”; một cặp bỏ sót có câu trích không khớp từ “có” sang “không rõ”.

### 5.4. Codex chấm: Người – Tổ chức

*Chấm trên kết quả lần đầu (tổ chức còn gom, mục 5.1): mọi số cạnh, số cặp và tỉ lệ bắt được dưới đây thuộc tập đó, không phải tập cạnh hiện nay.*

Mẫu 252 mục: 240 cặp (cạnh 80, bị bỏ ở bộ lọc trên máy 70, ở bước có/không 80, ở bước chọn loại 10; rút ngẫu nhiên đều trong từng nhóm) và 12 câu đối chứng tự viết. Cách chấm giống mục 5.2 (Codex thấy nhóm, tên dòng, mô tả có đánh dấu `[A]`, `[B]`, hai tên; không thấy quyết định của máy; mỗi lô 20 mục).

| Số đo | Codex | Đọc lại |
|---|---|---|
| Cạnh mà hai bên đúng là có quan hệ | **97,5%** (78/80; 91,3–99,3) | 97,5% |
| Đúng cả quan hệ, loại, chiều | 86,2% (69/80; 77,0–92,1) | 96,3% (77/80; 89,5–98,7) nếu coi chỗ chồng lấn `works_for`/`member_of` là chấp nhận được |
| Tỉ lệ bắt được (ước tính cho 10.356 cặp) | **82,6%** (78,8–86,6) | |
| Đối chứng | 12/12; đúng loại 6/6 | |

| Máy quyết | Cặp trong tập | Cặp trong mẫu | Codex: có quan hệ | Gắn cờ “sai loại node” |
|---|---|---|---|---|
| ghi cạnh | 5.371 | 80 | 78 | 0 |
| bỏ ở bộ lọc trên máy | 1.753 | 70 | 10 | 28 |
| bỏ ở câu có/không | 2.941 | 80 | 16 | 31 |
| bỏ ở bước chọn loại | 291 | 10 | 9 | 0 |

- Theo loại máy ghi (mẫu): `works_for` 48/49 đúng; `member_of` 29/30 đúng là có quan hệ nhưng chỉ 20 đúng loại; `owns` 1/1.
- **9 cạnh lệch loại** (máy ghi `member_of`, Codex chọn khác): 8 cạnh Codex chọn `works_for` (“Bí thư Tỉnh ủy”, “Phó Chủ tịch Quốc hội”, “Chủ tịch HĐQT ThaiBinh Seed”, “Phó Tổng Giám đốc Sabeco”, “Phó Trưởng Ban Tuyên giáo”, “tướng thuộc Quân lực VNCH”, “cầu thủ đội tuyển”), 1 cạnh Codex chọn `owns` (“sáng lập Tập đoàn Trường Hải”). Ontology định nghĩa `member_of` là “thành viên, kể cả nhân viên, học viên”, nên 8 cạnh đầu nằm ở vùng chồng lấn giữa hai loại; chỉ cạnh “sáng lập” là sai hẳn. Số 96,3% ở bảng trên là cách đọc đó (không mù).
- **2 cạnh không đúng**: “Nguyễn Thẩm → Bộ Chính trị” (tên dòng là một người, mô tả của dòng lại viết về một người khác); “Thích Thanh Quyết → Ban Trị sự Giáo hội Phật giáo Việt Nam” (dòng nêu chức vụ ở cấp tỉnh, không nêu tổ chức B).
- **Cặp bị bỏ sót**: ước tính bắt được 83% cặp có quan hệ (khoảng 95%: 79–87). Mất ở câu có/không khoảng 9% (khoảng 590 cặp), ở bước chọn loại 4%, ở bộ lọc trên máy 4%.
- Khoảng 40% số cặp bị bỏ ở bộ lọc và ở câu có/không bị Codex gắn cờ “sai loại node” (28/70, 31/80): cặp ứng viên có bên không phải người hoặc không phải tổ chức (“Phật giáo”, “Hồi giáo Islam”, “MBSR”, mảnh tên “Lâm”, “Tuân”). Đó là lỗi của bước tách node (mục 1.1), không phải của bước quan hệ.

### 5.5. Codex chấm: Tổ chức – Tổ chức

*Chấm trên kết quả lần đầu (tổ chức còn gom, mục 5.1): mọi số cạnh, số cặp và tỉ lệ bắt được dưới đây thuộc tập đó, không phải tập cạnh hiện nay.*

Mẫu 239 mục: 227 cặp (cạnh 80 trong 106; bị bỏ ở bộ lọc 70; ở bước có/không 60; ở bước chọn loại 17 là hết) và 12 câu đối chứng.

| Số đo | Codex | Đọc lại |
|---|---|---|
| Cạnh mà hai bên đúng là có quan hệ | 90,0% (72/80; 81,5–94,8) | **93,8%** (75/80; 86,2–97,3) |
| Đúng cả quan hệ, loại, chiều | 83,8% (67/80; 74,2–90,3) | 87,5% (70/80; 78,5–93,1) |
| Tỉ lệ bắt được (ước tính cho 3.635 cặp) | 39,1% (24,3–66,9) | 40,1% (24,8–67,2) |
| Số cặp có quan hệ ước tính trong 3.635 | khoảng 244 | khoảng 248 |
| Đối chứng | 12/12; đúng loại 5/5 | |

| Máy quyết | Cặp trong tập | Cặp trong mẫu | Codex: có quan hệ | Gắn cờ “sai loại node” |
|---|---|---|---|---|
| ghi cạnh | 106 | 80 | 72 | 2 |
| bỏ ở bộ lọc trên máy | 2.707 | 70 | 2 | 8 |
| bỏ ở câu có/không | 805 | 60 | 5 | 4 |
| bỏ ở bước chọn loại | 17 | 17 | 4 | 2 (và 8 cặp cùng một tổ chức viết hai cách) |

- Theo loại máy ghi (mẫu): `subsidiary_of` 61/69 đúng là có quan hệ (64/69 sau đọc lại), chiều luôn đúng; `collaborates_with` 11/11 có quan hệ nhưng 3 cạnh là tài trợ hoặc ủy quyền (Liên Việt, Him Lam tài trợ trường; Cambridge ủy quyền trung tâm) mà hai loại hiện có không nêu được. 2 loại “khác” nữa nằm ở cạnh `subsidiary_of`: “quán cơm thuộc dự án của quỹ”, “Quân đội Pháp huấn luyện trường”.
- **8 cạnh Codex cho là không có quan hệ trực tiếp.** 3 cạnh là tên dòng ghi trường kèm đơn vị chủ quản (“Trường Đại học Bách khoa, ĐHQG-HCM”; “Trường Đại học Kinh tế – Luật, ĐHQG-HCM”; “Trường Đại học Bách khoa (Đại học Quốc gia)”): đọc lại đổi sang “có”. 5 cạnh còn lại giữ nguyên là sai hoặc suy ra qua bên thứ ba: “ShopeeFood → Sea” (Foody được Sea tích hợp), “Đại học Bách khoa Hà Nội → Trường Tạ Quang Bửu” (qua BK Holdings), một khoa bị coi là tổ chức, “Hiệu trưởng Trường Đại học Quốc tế, ĐHQG-HCM”, “Giám đốc Nhà hát Chèo Quân đội, Đại tá Quân đội nhân dân”.
- Mẫu nhỏ: cả tập chỉ có 106 cạnh và khoảng 244 cặp có quan hệ ước tính, nên khoảng tin cậy của tỉ lệ bắt được rất rộng (24–67%). Mất nhiều ở bộ lọc trên máy (khoảng 77 cặp) và ở câu có/không (khoảng 67 cặp).

### 5.6. Codex chấm: Tổ chức – Địa điểm

*Chấm trên kết quả lần đầu (tổ chức còn gom, mục 5.1): mọi số cạnh, số cặp và tỉ lệ bắt được dưới đây thuộc tập đó, không phải tập cạnh hiện nay.*

Mẫu 252 mục: 240 cặp (cạnh 80 trong 1.832; bị bỏ ở bộ lọc 70; ở bước có/không 80; ở bước chọn loại 10) và 12 câu đối chứng.

| Số đo | Codex | Đọc lại |
|---|---|---|
| Cạnh `located_in` đúng | 95,0% (76/80; 87,8–98,0) | **98,8%** (79/80; 93,3–99,8) |
| Đúng cả quan hệ, loại, chiều | 95,0% | 98,8% |
| Tỉ lệ bắt được (ước tính cho 47.814 cặp) | **4,7%** (4,2–5,3) | 4,9% (4,4–5,5) |
| Số cặp có quan hệ ước tính trong 47.814 | khoảng 37.100 | khoảng 37.200 |
| Đối chứng | 11/12; đúng loại 4/5 | |

| Máy quyết | Cặp trong tập | Cặp trong mẫu | Codex: có quan hệ | Gắn cờ “sai loại node” |
|---|---|---|---|---|
| ghi cạnh | 1.832 | 80 | 76 | 0 |
| bỏ ở bộ lọc trên máy | 41.192 | 70 | 55 | 1 |
| bỏ ở câu có/không | 4.555 | 80 | 50 | 8 |
| bỏ ở bước chọn loại | 230 | 10 | 7 | 0 |

- Cạnh ghi ra đúng (98,8% sau đọc lại), nhưng **chỉ bắt được khoảng 5% số cặp tổ chức – địa điểm có quan hệ**. Đây là chỗ yếu nhất của cả sáu hồ sơ.
- **Lý do nằm ở bộ lọc trên máy.** 55 trong 70 cặp bị bỏ ở đó vẫn là quan hệ thật (79%). Trong mẫu, **cả 51 cặp bị bỏ có tên dòng kiểu “Trường THCS Vĩnh Phú (Huyện Giang Thành, Kiên Giang)” và không có mô tả đều là quan hệ thật**, còn cặp có mô tả chỉ 4/19. Trong cả tập bị bỏ (41.192 cặp), 31.167 cặp không có câu nào nằm trong mô tả của dòng. Điểm của model trên máy cho các cặp bị bỏ có trung vị 0,25 (ngưỡng 0,5), nên model không nhận ra địa chỉ viết trong ngoặc ở tên dòng là một quan hệ.
- Ở bước có/không, 50 trong 80 cặp bị bỏ cũng là quan hệ thật. Mục 5.7 ước tính hạ ngưỡng thì giữ lại được bao nhiêu và tốn bao nhiêu.
- Đọc lại đổi 3 cạnh từ “không” sang “có”: câu bằng chứng (“đặt tại lô CC2”, “tọa lạc tại KĐT Vinhomes Grand Park”, “phục vụ học sinh huyện Hải Hà, tỉnh Quảng Ninh”) nằm ở “câu khác” hoặc ở tên dòng mà Codex không xét. Có thể chính lỗi đọc đó cũng làm Codex bỏ sót ở các cặp bị máy bỏ, nên con số 4,7% có thể hơi thấp hoặc hơi cao; không đo được.
- Đối chứng sai một câu: “Nhà máy Thủy điện Hòa Bình hoạt động tại tỉnh Hòa Bình”, vì Codex coi nhà máy là công trình, không phải tổ chức.
- Cạnh sai còn lại (1 cạnh): “Câu lạc bộ Dân ca Ví, Giặm Nghệ Tĩnh phía Nam → Thành phố Hồ Chí Minh”: dòng nói nghệ nhân vào thành phố này lập nghiệp, không nói câu lạc bộ đặt ở đó.

### 5.7. Hạ ngưỡng thì được gì (chưa đổi ngưỡng)

Tính trên chính mẫu Codex ở trên, tức trên kết quả lần đầu: số cặp ở các bảng dưới của ba hồ sơ có tổ chức là số của lần đầu (người–tổ chức 8.603 cặp qua bộ lọc, tổ chức–tổ chức 928, tổ chức–địa điểm 6.622), không phải số hiện nay ở mục 5.1 (12.521, 4.549, 8.652) (theo Codex, chưa đọc lại; hai ngưỡng có thể chỉnh độc lập). Tiền tính bằng số token trung bình mỗi cặp của từng hồ sơ, theo giá Jev đang dùng (0,042 USD cho 1 triệu token). “Cặp có quan hệ giữ lại” là phần của tổng số cặp có quan hệ ước tính. **Chưa đổi ngưỡng nào**; nếu chọn ngưỡng từ mẫu này thì phải rút mẫu khác để đo.

Người – Địa điểm (ước tính 3.039 cặp có quan hệ):

| Ngưỡng bộ lọc trên máy | Cặp gửi Jev | Cặp có quan hệ giữ lại | Tốn thêm (USD) |
|---|---|---|---|
| 0,5 (đang dùng) | 16.797 | 96,8% | 0 |
| 0,3 | 18.518 | 100% | 0,008 |
| 0,1 | 20.261 | 100% | 0,015 |

| Ngưỡng có/không (Jev) | Cặp sang bước chọn loại | Cặp có quan hệ giữ lại | Cặp không quan hệ lọt qua (ước tính) |
|---|---|---|---|
| 0,8 (đang dùng) | 3.489 | 69,5% | 1.377 |
| 0,6 | 7.920 | 85,9% | 5.869 |
| 0,5 | 10.117 | 91,4% | 8.031 |

Địa điểm – Địa điểm (ước tính 4.936 cặp có quan hệ):

| Ngưỡng bộ lọc trên máy | Cặp gửi Jev | Cặp có quan hệ giữ lại | Tốn thêm (USD) |
|---|---|---|---|
| 0,5 (đang dùng) | 4.760 | 45,1% | 0 |
| 0,3 | 10.036 | 74,6% | 0,022 |
| 0,1 | 14.732 | 91,5% | 0,041 |

| Ngưỡng có/không (Jev) | Cặp sang bước chọn loại | Cặp có quan hệ giữ lại | Cặp không quan hệ lọt qua (ước tính) |
|---|---|---|---|
| 0,8 (đang dùng) | 1.300 | 25,2% | 54 |
| 0,6 | 2.478 | 36,9% | 227 |
| 0,5 | 3.217 | 40,4% | 746 |

Người – Tổ chức (ước tính 6.337 cặp có quan hệ):

| Ngưỡng bộ lọc trên máy | Cặp gửi Jev | Cặp có quan hệ giữ lại | Tốn thêm (USD) |
|---|---|---|---|
| 0,5 (đang dùng) | 8.603 | 96,0% | 0 |
| 0,3 | 9.309 | 99,2% | 0,004 |
| 0,1 | 9.940 | 100% | 0,007 |

| Ngưỡng có/không (Jev) | Cặp sang bước chọn loại | Cặp có quan hệ giữ lại | Cặp không quan hệ lọt qua (ước tính) |
|---|---|---|---|
| 0,8 (đang dùng) | 5.662 | 86,8% | 163 |
| 0,6 | 6.471 | 93,1% | 457 |
| 0,5 | 6.826 | 94,9% | 752 |

Tổ chức – Tổ chức (ước tính 244 cặp có quan hệ; mẫu nhỏ):

| Ngưỡng bộ lọc trên máy | Cặp gửi Jev | Cặp có quan hệ giữ lại | Tốn thêm (USD) |
|---|---|---|---|
| 0,5 (đang dùng) | 928 | 68,3% | 0 |
| 0,3 | 2.070 | 84,1% | 0,006 |
| 0,1 | 3.222 | 100% | 0,012 |

| Ngưỡng có/không (Jev) | Cặp sang bước chọn loại | Cặp có quan hệ giữ lại | Cặp không quan hệ lọt qua (ước tính) |
|---|---|---|---|
| 0,8 (đang dùng) | 123 | 40,8% | 24 |
| 0,6 | 227 | 46,3% | 104 |
| 0,5 | 281 | 57,3% | 185 |

Tổ chức – Địa điểm (ước tính 37.113 cặp có quan hệ):

| Ngưỡng bộ lọc trên máy | Cặp gửi Jev | Cặp có quan hệ giữ lại | Tốn thêm (USD) |
|---|---|---|---|
| 0,5 (đang dùng) | 6.622 | 12,8% | 0 |
| 0,4 | 14.720 | 31,8% | 0,035 |
| 0,3 | 23.216 | 44,5% | 0,071 |
| 0,2 | 33.140 | 68,3% | 0,114 |
| 0,1 | 43.193 | 98,4% | 0,157 |

| Ngưỡng có/không (Jev) | Cặp sang bước chọn loại | Cặp có quan hệ giữ lại | Cặp không quan hệ lọt qua (ước tính) |
|---|---|---|---|
| 0,8 (đang dùng) | 2.067 | 5,1% | 161 |
| 0,6 | 4.780 | 11,3% | 388 |
| 0,5 | 5.291 | 12,0% | 559 |

**Về tiền.** Tổng hiện tại là 0,4102 USD (sau khi chạy lại quan hệ trên tổ chức chưa gom, mục 5.1), tức 2,56 USD cho 1 triệu node có loại (160.431 node), hoặc 1,98 USD nếu tính mọi 207.023 node. Theo mẫu số “node có loại” đã **vượt** mức 2 USD (hạn mức khoảng 0,321 USD); theo mẫu số “mọi node” còn trong mức nhưng chỉ dư khoảng 0,004 USD (hạn mức khoảng 0,414 USD). Vì vậy mọi cách hạ ngưỡng ở trên (ví dụ tổ chức–địa điểm xuống 0,3, tính lần đầu tốn thêm 0,071 USD) đều vượt mức theo cả hai cách tính. Chọn mẫu số nào và có hạ ngưỡng hay không là quyết định của chủ repo; chưa đổi ngưỡng nào. Cái phải cân thêm là số cặp không có quan hệ lọt vào bước chọn loại (người–địa điểm và người–tổ chức tăng nhiều nhất).

## 6. Những gì chưa làm hoặc chưa đo

- **Tổ chức hiện không được gom** (mục 3.1): mô hình gom không qua cổng đo, và Codex chấm trên data thật cho cặp gộp chỉ đúng 57,5% (mục 4.5). Muốn có nhóm tổ chức đáng tin cần dạy lại (dữ liệu đã bỏ node vai diễn, thêm cặp gần tên); việc này chưa làm. Hệ quả của việc không gom: cùng một tổ chức ở nhiều bản ghi là nhiều node, nên truy vấn theo tên tổ chức phải gộp các node trùng tên; cạnh người–tổ chức lặp theo từng bản ghi (mục 5.1).
- **Quan hệ có tổ chức đã chạy lại sau khi bỏ gom nhưng chỉ được chấm trên lần chạy đầu** (mục 5.4 đến 5.6). 4.459 cạnh mới (người–tổ chức, tổ chức–tổ chức, tổ chức–địa điểm) chưa chấm Codex. Tổ chức–địa điểm vẫn bắt được ít (lần đầu khoảng 5%; model trên máy giữ 8.652 trong 60.789 cặp, chưa đo lại tỉ lệ bắt được), chưa xử lý.
- **Dữ liệu và mô hình tổ chức và địa điểm vẫn là bản dựng trước khi sửa lỗi node vai diễn** (tổ chức 30,2% node train và 14,5% node test; địa điểm 9,7% và 2,2%). Dựng lại và dạy lại chưa làm; kết quả hai loại có thể đổi.
- **Gom người vẫn trên dữ liệu dạy chia lẫn.** Dạy lại sạch đã được đề nghị, chưa làm.
- **Chưa có nhãn người** cho gom, loại node và quan hệ; mọi số là nhãn máy.
- **Chưa đo sót ở bước tách** (tên có trong văn bản nhưng NlpHUST không tách).
- **Ngưỡng 0,5 / 0,8 / 0,9 chưa chỉnh cho các hồ sơ mới.** Mục 5.7 chỉ đo cả năm hồ sơ, không đổi. Mọi con số ở mục 5.7 tính trên chính mẫu Codex; nếu chọn ngưỡng từ đó thì phải rút mẫu khác để đo.
- **Chưa kiểm val–test có chung câu với nhau** (chỉ kiểm với train).
- **Thuộc tính của quan hệ** (chức vụ, thời gian) chưa có trong `out/multi`; đã trích cho cạnh người – tổ chức ở `out/multi-update` (mục 9).
- GLiNER và bản kết hợp chỉ tách người; tổ chức, địa điểm chỉ từ NlpHUST.
- **UI chưa được nhìn bằng mắt**: không có trình duyệt trong môi trường này. Server Streamlit trả HTTP 200 và các bài test giao diện (AppTest) đạt, nhưng bố cục chưa xem.
- Chưa chấm Codex cho cặp quan hệ người–người lần nữa (kết quả y hệt bản cũ, `docs/report/relation.md`).
- Quan hệ có chung một số nguồn lỗi với bước gom địa điểm (mục 4.3): hai đơn vị bị gộp thì cạnh giữa chúng mất, và cạnh nối tới một nhóm gộp nhầm nằm sai chỗ; chưa đo. Với tổ chức, nguồn lỗi này đã bỏ cùng việc gom.

## 7. Dữ liệu đã gửi ra ngoài

**Jev** (dịch vụ ngoài `api.typesafe.ai`, máy chủ ở Mỹ, tính tiền): tổng 70.668 câu hỏi trong 715 lượt gọi, 9.767.598 token vào, khoảng 0,410 USD. Chia theo đợt: người–người 4.459 câu hỏi (0,0406 USD); người–địa điểm và địa điểm–địa điểm 26.302 câu hỏi (0,127 USD); người–tổ chức, tổ chức–tổ chức, tổ chức–địa điểm lần đầu, khi tổ chức còn gom, 23.998 câu hỏi (243 lượt, 3.355.618 token, 0,141 USD); ba cặp đó chạy lại sau khi bỏ gom 15.909 câu hỏi (162 lượt, 2.415.361 token, 0,101 USD). Mỗi câu hỏi gồm tên hai thực thể và các câu văn chứa tên trong bản ghi (tên dòng và tối đa ba câu mô tả; không có id bản ghi hay id nhóm). Mỗi câu chỉ gửi một lần: các lần chạy sau dùng cache.

**Codex** (`codex-cli` 0.166.0, model `gpt-6-luna`, reasoning high; thư mục trống, chế độ chỉ đọc, tắt công cụ chạy lệnh): tổng 1.938 mục, mỗi mục gồm tên, tên dòng, nhóm phân loại, mô tả của dòng (gom: cắt 300 ký tự; quan hệ: tối đa khoảng 2.500 ký tự) và các câu có tên, không có id; cộng cặp đối chứng tự viết hoặc lấy từ Wikipedia.

| Việc chấm | Số mục | Trong đó đối chứng |
|---|---|---|
| Loại node | 330 | 10 |
| Cặp địa điểm (gom): mẫu chính | 144 | 24 |
| Cặp địa điểm cùng dòng đã gộp | 50 | 0 |
| Cặp tổ chức (gom): mẫu chính | 136 | 16 |
| Cặp tổ chức cùng dòng đã gộp | 50 | 0 |
| Quan hệ người – địa điểm | 252 | 12 |
| Quan hệ địa điểm – địa điểm | 233 | 12 |
| Quan hệ người – tổ chức | 252 | 12 |
| Quan hệ tổ chức – tổ chức | 239 | 12 |
| Quan hệ tổ chức – địa điểm | 252 | 12 |

## 8. Chạy lại và kiểm

- Ba bộ test: `contract` 148, `src/entity` 340, `src/relation` 104 (đều đạt; trong đó có 5 test cho lỗi node vai diễn ở mục 2.3, 4 test cho `--accept-failed-gate` và 3 test cho `--no-merge`).
- `python -m contract.check --dir out/multi --data data/branch_B.jsonl --ontology out/multi/ontology`: 0 lỗi, 0 cảnh báo.
- Cùng input, cùng mô hình: bốn file gom của mỗi loại, `edges.jsonl` giống hệt từng byte giữa các lần chạy (đã chạy lại gom người và quan hệ; quan hệ cả ba loại chạy lại lần hai cho kết quả giống hệt, mục 5.1). Bỏ gom tổ chức (`--no-merge`) và chạy lại quan hệ không làm đổi từng byte của `nodes.jsonl`, `id_map.jsonl`, `membership.jsonl` và `membership.location.jsonl`; 5.590 cạnh không có tổ chức giống hệt từng dòng.
- Bỏ gom tổ chức: `python -m src.entity group --type Organization --out out/multi --no-merge`; chạy lại quan hệ: `python -m src.relation extract --out out/multi --ontology out/multi/ontology --types Person Organization Location --update-ontology`. Gom lại tổ chức: `python -m src.entity group --type Organization --out out/multi --accept-failed-gate` (giống hệt từng byte bản gom trước, đã kiểm); sau đó phải chạy lại quan hệ vì cạnh phụ thuộc cách gom (giao diện báo kết quả quan hệ là “cũ” nếu quên).
- Bản người trong `out/multi` giống hệt `out/` (node, `id_map`, bốn file gom, cạnh người–người).
- Câu hỏi đã gửi cho Codex, đáp án của Codex, đáp án đối chứng và phần đọc lại nằm ở `out/multi/review/` (`out/` không vào git; mỗi cặp loại một file, tên dạng `relation_person_organization_codex.json`); script rút mẫu và chạy Codex là script dùng một lần, không nằm trong repo. Đáp án không được ghi vào `eval/`. Ai muốn tự chấm nên chấm trước khi đọc báo cáo này.
- Ontology: `ontology/node_types.yaml` thêm `Organization`, `Location`; `ontology/relation_types.yaml` thêm `member_of`, `born_in`, `lives_in`, `located_in` và cho vài loại cũ nhận cả tổ chức. Bản có số đếm thật (`--update-ontology`) nằm ở `out/multi/ontology/`.

## 9. Cập nhật 07–08/12: `out/multi-update`

Các mục trên mô tả `out/multi` (06/12), vẫn giữ nguyên trên đĩa. `out/multi-update` là bản chạy lại:

| Việc | Kết quả |
|---|---|
| Không tạo node `Other` khi node có loại đã mang đúng tên dòng | 188.536 node (`Other` 28.105, giảm 18.487); 12 file gom giống hệt từng byte |
| Quan hệ | **14.712 cạnh** (sau khi gom tổ chức là 14.873; sau khi dạy lại gom địa điểm là 14.712). Trước khi gom tổ chức là 16.986 (thêm 12 `located_in` so với `out/multi`); giảm vì một cặp thực thể ở nhiều dòng chỉ còn một cạnh |
| Chức vụ, thời gian cho cạnh người – tổ chức | 6.571 cạnh: 5.007 có `role`, 455 `start_date`, 337 `end_date` (chức vụ ghi khi Jev chắc từ 0,7, ngày từ 0,9). Máy chấm: 100 cạnh ở ngưỡng 0,9 chức vụ đúng 53/53, ngày 11/11, bỏ sót 28 chức vụ và 3 ngày; 200 chức vụ trong số được thêm khi hạ xuống 0,7 đúng 93,5% |
| Gom tổ chức | **Đã gom** (08/12): 42.771 node thành 32.581 tổ chức. Người dùng chỉ giữ điều kiện mỗi nhóm cặp đúng trên 85%; lần chấm cổng thứ sáu đạt, nhóm yếu nhất 85,6% (nhãn máy). Chi tiết ở [organization-grouping.md](organization-grouping.md). Quan hệ đã chạy lại theo cách gom này |
| Gom địa điểm | **Dạy lại và gom lại** (08/12): 67.794 node thành 10.683 địa điểm (trước 13.781). Chi tiết, kể cả các tên bị kém đi, ở [location-grouping.md](location-grouping.md) |
| Tiền Jev | Tổng 0,516 USD, tính cả mọi lần chạy trên thư mục này, tức **3,22 USD cho 1 triệu node có loại** (160.431 node) |

**Dữ liệu gửi ra ngoài thêm:** Jev nhận 11.392 câu hỏi chức vụ, thời gian (tên dòng, câu bằng chứng, hai tên, ứng viên), cộng lần thử 100 cạnh và 24 câu có/không phát sinh khi bỏ node `Other` trùng. Codex nhận khoảng 6.100 cặp tổ chức để đo và 9.589 cặp để gán nhãn dạy (gồm cả cặp đối chứng), cộng 220 mục kiểm chức vụ, thời gian; nội dung mỗi cặp như mô tả ở [organization-grouping.md](organization-grouping.md) mục 4.2.

