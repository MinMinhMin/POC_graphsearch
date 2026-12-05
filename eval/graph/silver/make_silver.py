"""Dựng bộ silver từ bộ gold: cùng 123 bản ghi, nhãn do Claude gán (chưa được người duyệt).

  python eval/graph/silver/make_silver.py      # ghi lại eval/graph/silver từ eval/graph/gold
  python -m src.graph.gold promote --out eval/graph/silver

Mọi quyết định nằm trong file này: duyệt từng ứng viên (DECISIONS), gộp node (MERGES), cạnh thêm tay (MANUAL)
và nối mention người vào node (MENTION_MAP). Quy tắc duyệt theo eval/graph/gold/README.md.
"""
import json
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))

from contract import ids  # noqa: E402

GOLD = ROOT / "eval/graph/gold"
OUT = ROOT / "eval/graph/silver"
LABELER = "claude"
TODAY = "2026-12-04"

HVAN = "Học viện Âm nhạc Quốc gia Việt Nam"
HNG = {"name": "Công ty Cổ phần Nông nghiệp Quốc tế Hoàng Anh Gia Lai", "node_type": "Company"}

# Lý do loại dùng lại nhiều lần.
NAME_ONLY = "chỉ là tên bản ghi; phần ngoặc để phân biệt, không nói quan hệ"
PLACE = "chỉ là địa điểm (khu đô thị), không phải quan hệ tổ chức"
ACADEMY = "trưởng thành từ lò đào tạo, câu không nói thi đấu cho đội một"
LOAN = "chỉ nói cho mượn từ câu lạc bộ này, không nói thi đấu cho"
OTHER_ORG = "chức vụ thuộc tổ chức khác với target"
ABOUT_OTHER = "chức vụ trong câu là của người khác (Phạm Nhật Vượng)"
VAGUE = "câu không nói quan hệ cụ thể"
MISMATCH = "mô tả nói về người khác với tên bản ghi"
MIXED = "description và attrs.description nói về hai người khác nhau; không biết bản ghi là ai"
FRAGMENT = "câu bị cắt ở 'V.League', đoạn này không nói quan hệ (cạnh đúng ở edges.manual.jsonl nếu có)"

# draft_id -> (accept, {trường sửa}, ghi chú). Không có trong bảng: accept giữ đề xuất của luật.
A, R = True, False
DECISIONS = {
    "d0001": (A, {"start_date": "1967", "end_date": "1972"}, "Nhạc viện Hà Nội là tên cũ của học viện"),
    "d0002": (A, {"start_date": "1967", "end_date": "1972"}, "Nhạc viện Hà Nội là tên cũ của học viện"),
    "d0003": (A, {}, ""),
    "d0004": (R, {}, "thi đỗ nhưng chọn học Đại học Văn hoá Hà Nội"),
    "d0005": (R, {}, VAGUE),
    "d0006": (A, {}, ""),
    "d0007": (A, {"start_date": "2017"}, ""),
    "d0008": (A, {"end_date": "1998"}, ""),
    "d0009": (A, {"end_date": "1998"}, ""),
    "d0010": (A, {}, ""),
    "d0011": (A, {}, ""),
    "d0012": (A, {"target": HNG}, "Hoàng Anh Gia Lai ở đây là công ty HNG, không phải câu lạc bộ"),
    "d0013": (A, {"position": "hậu vệ cánh trái"}, ""),
    "d0014": (A, {}, ""),
    "d0015": (A, {}, ""),
    "d0016": (A, {}, ""),
    "d0017": (A, {}, ""),
    "d0018": (A, {"position": "hậu vệ"}, ""),
    "d0019": (R, {}, "tên ghi sinh 1977, mô tả nói người sinh 1976 là huấn luyện viên: có thể mô tả của người khác"),
    "d0020": (A, {"position": "trung vệ", "start_date": "1984", "end_date": "1997"}, ""),
    "d0021": (A, {"position": "trung vệ", "start_date": "1984", "end_date": "1997"}, ""),
    "d0022": (A, {"position": "tiền vệ"}, ""),
    "d0023": (A, {}, ""),
    "d0024": (A, {}, ""),
    "d0025": (A, {}, ""),
    "d0026": (R, {}, MISMATCH + " (tên ghi ca sĩ, mô tả là cầu thủ Nguyễn Quang Hải)"),
    "d0027": (A, {"relation_type": "studied_at"}, ""),
    "d0028": (A, {"relation_type": "studied_at"}, ""),
    "d0029": (R, {}, OTHER_ORG + " (Vinschool)"),
    "d0030": (A, {}, ""),
    "d0031": (R, {}, ACADEMY),
    "d0032": (R, {}, ACADEMY),
    "d0033": (R, {}, NAME_ONLY),
    "d0034": (R, {}, FRAGMENT),
    "d0035": (A, {}, "Vinschool thuộc Tập đoàn Vingroup (trong ngoặc)"),
    "d0036": (R, {}, NAME_ONLY),
    "d0037": (A, {}, ""),
    "d0038": (R, {}, PLACE),
    "d0039": (R, {}, NAME_ONLY),
    "d0040": (A, {"position": "trung vệ"}, ""),
    "d0041": (A, {}, ""),
    "d0042": (A, {"relation_type": "works_for", "role": "Trưởng khoa Âm nhạc dân tộc"}, ""),
    "d0043": (A, {}, ""),
    "d0044": (A, {"position": "hậu vệ"}, ""),
    "d0045": (A, {}, "Vinschool thuộc Tập đoàn Vingroup (trong ngoặc)"),
    "d0046": (R, {}, NAME_ONLY),
    "d0047": (A, {}, ""),
    "d0048": (R, {}, PLACE),
    "d0049": (A, {}, ""),
    "d0050": (A, {"position": "thủ môn"}, ""),
    "d0051": (A, {}, ""),
    "d0052": (R, {}, "nói về dự án, không phải quan hệ với công ty"),
    "d0053": (R, {}, MISMATCH + " (tên Nguyễn Hồng Ân bóng rổ, mô tả là Nguyễn Hồng Sơn)"),
    "d0054": (R, {}, ACADEMY),
    "d0055": (A, {"relation_type": "plays_for", "start_date": "2015"}, "được đôn lên đội một"),
    "d0056": (A, {"end_date": "1991"}, ""),
    "d0057": (R, {}, NAME_ONLY),
    "d0058": (A, {"position": "trung vệ"}, ""),
    "d0059": (A, {}, ""),
    "d0060": (A, {}, ""),
    "d0061": (A, {"position": "hậu vệ trái"}, ""),
    "d0062": (A, {}, ""),
    "d0063": (A, {"position": "tiền vệ cánh"}, ""),
    "d0064": (A, {}, ""),
    "d0065": (R, {}, NAME_ONLY),
    "d0066": (A, {"position": "trung vệ"}, ""),
    "d0067": (A, {"start_date": "2017"}, ""),
    "d0068": (R, {}, NAME_ONLY),
    "d0069": (R, {}, OTHER_ORG + " (chức vụ ở Vingroup, VinFast là đề án)"),
    "d0070": (A, {"relation_type": "works_for"}, "nhà giáo dục âm nhạc tại học viện"),
    "d0071": (A, {}, ""),
    "d0072": (A, {}, ""),
    "d0073": (R, {}, LOAN),
    "d0074": (A, {"position": "tiền đạo cánh trái"}, ""),
    "d0075": (A, {"position": "hậu vệ trái"}, ""),
    "d0076": (A, {"position": "tiền đạo cánh"}, ""),
    "d0077": (A, {}, ""),
    "d0078": (A, {"role": "phó giám đốc", "start_date": "2014", "end_date": "2020"}, ""),
    "d0079": (A, {"position": "trung vệ"}, ""),
    "d0080": (A, {"relation_type": "works_for", "role": "huấn luyện viên"}, "huấn luyện viên, không phải cầu thủ"),
    "d0081": (R, {}, FRAGMENT),
    "d0082": (R, {}, MISMATCH + " (tên Phạm Văn Toàn, mô tả là Nguyễn Văn Toàn)"),
    "d0083": (A, {"relation_type": "works_for", "role": "Trưởng khoa Thanh nhạc"}, ""),
    "d0084": (A, {"position": "tiền đạo"}, ""),
    "d0085": (A, {}, ""),
    "d0086": (A, {"position": "trung vệ"}, ""),
    "d0087": (A, {"position": "tiền đạo cánh trái"}, ""),
    "d0088": (A, {"position": "tiền vệ"}, ""),
    "d0089": (A, {"target": HNG}, "Hoàng Anh Gia Lai ở đây là công ty HNG, không phải câu lạc bộ"),
    "d0090": (R, {}, ACADEMY),
    "d0091": (A, {"relation_type": "plays_for", "start_date": "2019"}, ""),
    "d0092": (A, {}, "Vinschool thuộc Tập đoàn Vingroup (trong ngoặc)"),
    "d0093": (R, {}, NAME_ONLY),
    "d0094": (A, {}, ""),
    "d0095": (R, {}, PLACE),
    "d0096": (A, {}, "Vinschool thuộc Tập đoàn Vingroup (trong ngoặc)"),
    "d0097": (R, {}, NAME_ONLY),
    "d0098": (A, {}, ""),
    "d0099": (R, {}, PLACE),
    "d0100": (R, {}, OTHER_ORG + " (V-GREEN; cạnh đúng ở edges.manual.jsonl)"),
    "d0101": (A, {"role": "Giám đốc vận hành miền Bắc"}, ""),
    "d0102": (R, {}, OTHER_ORG + " (VinFast Bắc Mỹ)"),
    "d0103": (A, {"start_date": "2017"}, ""),
    "d0104": (R, {}, OTHER_ORG + " (chức vụ ở Vingroup, VinFast là đề án)"),
    "d0105": (A, {}, ""),
    "d0106": (A, {}, ""),
    "d0107": (A, {}, "Vinschool thuộc Tập đoàn Vingroup (trong ngoặc)"),
    "d0108": (R, {}, NAME_ONLY),
    "d0109": (A, {}, ""),
    "d0110": (R, {}, PLACE),
    "d0111": (A, {}, "Vinschool thuộc Tập đoàn Vingroup (trong ngoặc)"),
    "d0112": (R, {}, NAME_ONLY),
    "d0113": (A, {}, ""),
    "d0114": (R, {}, PLACE),
    "d0115": (A, {"relation_type": "works_for"}, "người đứng đầu tập đoàn"),
    "d0116": (R, {}, "phát triển thương hiệu, không phải sở hữu hay làm việc"),
    "d0117": (R, {}, "phát triển thương hiệu, không phải sở hữu hay làm việc"),
    "d0118": (A, {}, "Vinschool thuộc Tập đoàn Vingroup (trong ngoặc)"),
    "d0119": (R, {}, NAME_ONLY),
    "d0120": (A, {}, ""),
    "d0121": (R, {}, PLACE),
    "d0122": (A, {"role": "Chủ tịch Hội đồng quản trị"}, ""),
    "d0123": (R, {}, "ảnh tại sự kiện, không phải quan hệ với công ty"),
    "d0124": (R, {}, "chèo lái chiến lược, không nêu chức vụ"),
    "d0125": (R, {}, OTHER_ORG + " (Vinhomes)"),
    "d0126": (A, {}, ""),
    "d0127": (R, {}, ABOUT_OTHER),
    "d0128": (R, {}, ABOUT_OTHER),
    "d0129": (A, {"role": "Phó Tổng Giám đốc Khối Sản xuất"}, ""),
    "d0130": (A, {"role": None, "start_date": "2019"}, "Phó Tổng giám đốc là ở Vinpearl; câu chỉ nói gia nhập VinFast 2/2019"),
    "d0131": (A, {"position": "tiền vệ"}, "đang chơi cho Hoàng Anh Gia Lai theo dạng cho mượn"),
    "d0132": (R, {}, LOAN),
    "d0133": (A, {}, "Vinschool thuộc Tập đoàn Vingroup (trong ngoặc)"),
    "d0134": (R, {}, NAME_ONLY),
    "d0135": (A, {}, ""),
    "d0136": (R, {}, PLACE),
    "d0137": (R, {}, VAGUE),
    "d0138": (A, {}, ""),
    "d0139": (A, {"start_date": "2017"}, ""),
    "d0140": (A, {"role": "Chủ tịch Hội đồng quản trị"}, ""),
    "d0141": (R, {}, "ảnh tại sự kiện, không phải quan hệ với công ty"),
    "d0142": (R, {}, "chèo lái chiến lược, không nêu chức vụ"),
    "d0143": (R, {}, NAME_ONLY),
    "d0144": (A, {"role": "Phó Chủ tịch Hội đồng quản trị"}, ""),
    "d0145": (R, {}, NAME_ONLY),
    "d0146": (R, {}, VAGUE),
    "d0147": (R, {}, ACADEMY),
    "d0148": (A, {"position": "tiền đạo"}, ""),
    "d0149": (A, {}, ""),
    "d0150": (A, {}, ""),
    "d0151": (A, {"role": None}, "giữ vị trí lãnh đạo tại Vinmec, không nêu chức danh"),
    "d0152": (R, {}, MIXED),
    "d0153": (R, {}, MIXED),
    "d0154": (R, {}, OTHER_ORG + " (VinFast)"),
    "d0155": (R, {}, NAME_ONLY),
    "d0156": (A, {"role": "Tổng Giám đốc Toàn cầu", "start_date": "2021", "end_date": "2024"}, ""),
    "d0157": (A, {}, ""),
    "d0158": (R, {}, OTHER_ORG + " (V-GREEN; cạnh đúng ở edges.manual.jsonl)"),
    "d0159": (A, {"role": "Giám đốc vận hành miền Bắc"}, ""),
    "d0160": (R, {}, OTHER_ORG + " (VinFast Bắc Mỹ)"),
    "d0161": (A, {}, ""),
    "d0162": (A, {"start_date": "2007"}, ""),
    "d0163": (A, {}, ""),
    "d0164": (A, {}, ""),
    "d0165": (R, {}, ABOUT_OTHER),
    "d0166": (A, {"role": "Giám đốc marketing toàn cầu"}, ""),
    "d0167": (R, {}, OTHER_ORG + " (Vinhomes)"),
    "d0168": (A, {}, ""),
    "d0169": (A, {}, ""),
    "d0170": (A, {}, ""),
    "d0171": (R, {}, "thi đỗ nhưng chọn học Đại học Văn hoá Hà Nội"),
    "d0172": (A, {"role": None}, "gia nhập Vingroup; Giám đốc điều hành là ở Opel"),
    "d0173": (A, {"start_date": "2021", "end_date": "2021"}, "CEO của VinFast Global"),
    "d0174": (R, {}, ABOUT_OTHER),
    "d0175": (R, {}, VAGUE),
    "d0176": (R, {}, MIXED),
    "d0177": (R, {}, MIXED),
    "d0178": (R, {}, OTHER_ORG + " (Vinschool)"),
    "d0179": (A, {}, ""),
    "d0180": (A, {}, ""),
    "d0181": (A, {}, ""),
    "d0182": (A, {"position": "tiền vệ"}, "đang chơi cho Hoàng Anh Gia Lai theo dạng cho mượn"),
    "d0183": (R, {}, LOAN),
    "d0184": (A, {"relation_type": "works_for"}, "người đứng đầu tập đoàn"),
    "d0185": (R, {}, "phát triển thương hiệu, không phải sở hữu hay làm việc"),
    "d0186": (R, {}, "phát triển thương hiệu, không phải sở hữu hay làm việc"),
    "d0187": (R, {}, ACADEMY),
    "d0188": (A, {"position": "tiền đạo"}, ""),
}

# Gộp bản ghi cùng một người: tiền tố record_id (8 ký tự). Tên khác nhau có ngoặc phân biệt thì không gộp.
MERGES = [
    ["1bb7548e", "203de424"],                      # Bùi Hoàng Việt Anh
    ["022b3d3d", "271a87d3"],                      # Bùi Hải Quân
    ["0660b6c0", "158c0103"],                      # Bùi Tiến Dũng (CLB Viettel), cùng sinh 1995, trung vệ
    ["180df9fe", "230f4d7f"],                      # Bùi Văn Đức
    ["00957bbe", "8ba4ce45", "014f3a9e", "a77e7b91", "65ce04ee", "df1783de",
     "5a98b1a7", "e12f44fe", "333afe94", "afd8c08c", "853d128d", "c5d5fb48"],  # ảnh của ca sĩ Bằng Kiều
    ["00e51cfa", "a53ee308", "09c4ed2e", "9a6d6cd7", "5faaaca7", "8340cd43"],  # ca sĩ Lệ Quyên
    ["455b63d6", "c0e455ed"],                      # Lệ Quyên (bolero): chưa đủ căn cứ là ca sĩ Lệ Quyên ở trên
    ["017843da", "9ba9136a"],                      # Ca sĩ Lê Anh Dũng (sinh 1982)
    ["659febc6", "7e0fbe12"],                      # Ca sĩ Lê Anh Dũng (dân gian)
    ["01380392", "66b11b41"],                      # Lê Thúy Anh
    ["72e33fb6", "8a2b46f6"],                      # Lê Thị Thu Thủy, cùng sinh 22/7/1974 tại Bình Định
    ["46fdb2ed", "9ad4b36e"],                      # Lưu Thị Ánh Xuân
    ["074d7bf5", "0e708820"],                      # Nguyễn Minh Tùng (Thể Công)
    ["89605c83", "b42f1e79"],                      # Nguyễn Đức Thanh (hai bản ghi giống hệt)
    ["05e6939f", "d40a8bd7"],                      # Phan Hà Thủy
    ["40546c50", "f9057bb0", "456daba0", "72275af8"],  # ảnh của Phạm Nhật Vượng
    ["291d6a7e", "8d2b2e02"],                      # Phạm Thanh Thúy
    ["35cf15ae", "dafcc1f9"],                      # NSND Quốc Hưng
    ["149a4c2a", "1a4e599b"],                      # Trọng Tấn
    ["31b4d61d", "159d71be"],                      # Võ Quang Huệ, cùng 24 năm ở BMW
    ["75145075", "fa104ee9"],                      # Đinh Thanh Bình
    ["59e79f34", "f2f43268"],                      # Huỳnh Tấn Tài
]


# Tên node sau khi gộp khi tên bản ghi là chú thích ảnh; tên bản ghi vẫn giữ trong aliases.
NAMES = {"40546c50": "Phạm Nhật Vượng", "0660b6c0": "Bùi Tiến Dũng", "72e33fb6": "Lê Thị Thu Thủy",
         "159d71be": "Võ Quang Huệ", "017843da": "Lê Anh Dũng"}


def _person(name, record_prefix):
    return {"name": name, "node_type": "Person", "record": record_prefix}


# Cạnh thêm tay: (relation, source, target, attributes, record prefix, field, evidence).
# source/target: tiền tố record_id (chuỗi) hoặc dict name/node_type (mention).
VINGROUP = {"name": "Vingroup", "node_type": "Company"}
VGREEN = {"name": "V-Green", "node_type": "Company"}
MANUAL = [
    ("subsidiary_of", {"name": "Vinhomes", "node_type": "Company"}, VINGROUP, {}, "46fdb2ed", "attrs.description",
     "Công ty CP Vinhomes – thành viên bất động sản lớn nhất của Tập đoàn Vingroup"),
    ("subsidiary_of", {"name": "Vinmec", "node_type": "Company"}, VINGROUP, {}, "862d1eb5", "attrs.description",
     "Ông gia nhập Vingroup năm 2010, từng giữ nhiều vị trí lãnh đạo tại các công ty thành viên như Bệnh viện Vinmec"),
    ("subsidiary_of", VGREEN, VINGROUP, {}, "b26ddeee", "attrs.description",
     "V-Green là một công ty thuộc hệ sinh thái Vingroup"),
    ("works_for", "291d6a7e", VGREEN, {"role": "Chủ tịch Hội đồng Quản trị"}, "291d6a7e", "attrs.description",
     "hiện là Chủ tịch Hội đồng Quản trị kiêm Tổng Giám đốc Công ty Cổ phần Phát triển Trạm sạc Toàn cầu V-GREEN"),
    ("works_for", "b26ddeee", VGREEN, {"role": "Tổng Giám đốc"}, "b26ddeee", "attrs.description",
     "Nguyễn Anh Quỳnh là Tổng Giám đốc kiêm người đại diện theo pháp luật của Công ty Cổ phần Phát triển Trạm sạc Toàn cầu V-Green"),
    ("works_for", _person("Phạm Nhật Vượng", "5737744c"), VINGROUP, {"role": "Chủ tịch"}, "5737744c",
     "attrs.description", "con trai cả của tỷ phú Phạm Nhật Vượng, Chủ tịch Tập đoàn Vingroup"),
    ("works_for", _person("Phạm Nhật Vượng", "9a5d2412"), VINGROUP, {"role": "Chủ tịch"}, "9a5d2412",
     "attrs.description", "con trai thứ hai của tỷ phú Phạm Nhật Vượng, Chủ tịch Tập đoàn Vingroup"),
    ("works_for", "5737744c", {"name": "VinFast", "node_type": "Company"},
     {"role": "Chủ tịch Hội đồng quản trị", "start_date": "2026"}, "5737744c", "attrs.description",
     "từ ngày 23/5/2026 ông được bổ nhiệm làm Chủ tịch Hội đồng quản trị VinFast"),
    ("works_for", "014ef2fe", {"name": HVAN, "node_type": "School"}, {"start_date": "2000"}, "014ef2fe",
     "description", "giảng dạy tại Học viện Âm nhạc Quốc gia Việt Nam từ năm 2000"),
    ("works_for", "03352052", {"name": HVAN, "node_type": "School"}, {}, "03352052", "description",
     "Sau khi được đào tạo tại Học viện Âm nhạc Quốc gia Việt Nam, cô tiếp tục hoạt động biểu diễn, "
     "phát hành các sản phẩm âm nhạc và giảng dạy tại học viện này"),
    ("plays_for", "0660b6c0", {"name": "Thể Công – Viettel", "node_type": "Organization"}, {}, "0660b6c0",
     "description", "là đội trưởng của câu lạc bộ V.League 1 Thể Công – Viettel"),
    ("plays_for", "1ccce7d6", {"name": "Công an Hà Nội", "node_type": "Organization"},
     {"position": "tiền vệ cánh hoặc hậu vệ trái"}, "1ccce7d6", "description",
     "hiện đang thi đấu ở vị trí tiền vệ cánh hoặc hậu vệ trái cho câu lạc bộ tại V.League 1 là Công An Hà Nội"),
]


def read_jsonl(path):
    return [json.loads(line) for line in Path(path).read_text(encoding="utf-8").splitlines() if line.strip()]


def write_jsonl(path, rows):
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        for row in rows:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")


def main():
    records = {r["id"]: r for r in read_jsonl(GOLD / "records.jsonl")}
    full = {rid[:8]: rid for rid in records}
    assert len(full) == len(records), "tiền tố 8 ký tự bị trùng"
    relations = {r["name"]: r for r in __import__("yaml").safe_load((GOLD / "relation_types.yaml").read_text("utf-8"))}

    OUT.mkdir(parents=True, exist_ok=True)
    for name in ("records.jsonl", "node_types.yaml", "mention_types.yaml", "relation_types.yaml"):
        shutil.copyfile(GOLD / name, OUT / name)

    # Ứng viên đã duyệt.
    drafts = read_jsonl(GOLD / "drafts.jsonl")
    missing = [d["draft_id"] for d in drafts if d["draft_id"] not in DECISIONS]
    assert not missing, f"chưa duyệt: {missing}"
    for d in drafts:
        accept, changes, note = DECISIONS[d["draft_id"]]
        d.update(changes)
        d["accept"], d["note"], d["labeler"] = accept, note, LABELER
        if accept:
            assert d["relation_type"] in relations, d["draft_id"]
    write_jsonl(OUT / "drafts.jsonl", drafts)

    # Gộp node.
    gold_nodes = {n["node_id"]: n for n in read_jsonl(GOLD / "nodes.jsonl")}
    gold_map = {m["record_id"]: m for m in read_jsonl(GOLD / "id_map.jsonl")}
    group_of = {}
    for group in MERGES:
        rids = sorted(full[p] for p in group)
        for rid in rids:
            assert rid not in group_of, f"{rid} ở hai nhóm"
            group_of[rid] = rids
    nodes, id_map = [], []
    for rid in sorted(records):
        rids = group_of.get(rid, [rid])
        node_id = rids[0]
        row = dict(gold_map[rid], node_id=node_id)
        if len(rids) > 1:
            row.update(method="manual", confidence=1.0,
                       reason=f"silver ({LABELER}): cùng một người, mô tả trùng hoặc khớp ngày sinh")
        id_map.append(row)
        if rid != node_id:
            continue
        members = [gold_nodes[r] for r in rids]
        names = {m["name"] for m in members} | {a for m in members for a in m["aliases"]}
        main_name = NAMES.get(node_id[:8]) or min((m["name"] for m in members), key=lambda n: (len(n), n))
        nodes.append({"node_id": node_id, "node_type": members[0]["node_type"], "name": main_name,
                      "aliases": sorted(names - {main_name}), "attributes": {}, "source_ids": rids})
    write_jsonl(OUT / "nodes.jsonl", nodes)
    write_jsonl(OUT / "id_map.jsonl", id_map)

    # Cạnh thêm tay và mention người.
    edges, mention_map = [], []
    for relation, source, target, attributes, prefix, field, evidence in MANUAL:
        rid = full[prefix]
        text = records[rid]["canonical_name"] if field == "canonical_name" else (
            records[rid].get("description") if field == "description" else records[rid]["attrs"]["description"])
        assert evidence in text, f"evidence không có trong {rid} {field}: {evidence}"

        def end(e):
            if isinstance(e, str):
                return {"record_id": full[e]}
            mid = ids.mention_id(e["node_type"], e["name"], rid)
            if e["node_type"] == "Person":
                assert e["name"] == "Phạm Nhật Vượng", "chỉ nối mention Phạm Nhật Vượng"
                mention_map.append({"mention_id": mid, "target_id": None, "method": "manual",
                                    "confidence": 1.0, "reason": f"silver ({LABELER}): cùng người với node có bản ghi"})
            return {"mention_id": mid, "name": e["name"], "node_type": e["node_type"]}

        attrs = {k: attributes.get(k) for k in relations[relation]["attributes"]}
        edges.append({"relation_type": relation, "source": end(source), "target": end(target), "attributes": attrs,
                      "provenance": {"record_id": rid, "field": field, "evidence": evidence, "method": "manual",
                                     "confidence": 1.0, "extracted_at": TODAY}})
    vuong = [n for n in nodes if "Phạm Nhật Vượng" in n["name"]]
    assert len(vuong) == 1 and vuong[0]["node_id"].startswith("40546c50"), vuong
    for row in mention_map:
        row["target_id"] = vuong[0]["node_id"]
    write_jsonl(OUT / "edges.manual.jsonl", edges)
    write_jsonl(OUT / "mention_map.jsonl", mention_map)

    accepted = sum(d["accept"] for d in drafts)
    print(f"đã ghi {OUT}: {len(nodes)} node từ {len(records)} bản ghi; {accepted}/{len(drafts)} ứng viên nhận; "
          f"{len(edges)} cạnh thêm tay; {len(mention_map)} dòng mention_map")


if __name__ == "__main__":
    main()
