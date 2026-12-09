#!/usr/bin/env python3
"""Lọc branch_B.jsonl: tìm bản ghi lẫn / trùng với branch E, G và lỗi mô tả liên quan.

Chạy từ gốc repo:
    python3 contract/audit/branch_b_domain_audit.py --batch-dir <thư mục chứa branch_B/E/G.jsonl>

Chỉ đọc data, không sửa. Ghi contract/audit/branch_b_domain_audit.csv và in số liệu.
Luật gồm hai loại: so khớp tự động giữa 3 batch, và danh sách đã duyệt tay
(regex / ID) ở các hằng số bên dưới.
"""
import argparse
import collections
import csv
import json
import re
import unicodedata
from pathlib import Path

EDU = "Học tập & Giáo dục"
CELEB = "Người nổi tiếng & nhân vật công chúng"
ARMY = "Quân sự, an ninh & bảo vệ trật tự"
PORTRAIT = "Chân dung & nhóm người"
PERSON_L1 = {CELEB, ARMY, PORTRAIT}


def norm(s):
    return " ".join(re.findall(r"\w+", unicodedata.normalize("NFC", s).lower()))


def parts(r):
    p = r["attrs"].get("path")
    q = [x.strip() for x in p.split("›")] if p else []
    return q + [""] * (4 - len(q))


def l1(r):
    return parts(r)[1].lstrip("— ")


def desc(r):
    return r.get("description") or r["attrs"].get("description") or ""


def load(batch_dir, b):
    with open(Path(batch_dir) / f"branch_{b}.jsonl", encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


# ---------------------------------------------------------------- tên trường học
ABBR = {"thcs": "trung học cơ sở", "thpt": "trung học phổ thông", "th": "tiểu học",
        "ptdtnt": "phổ thông dân tộc nội trú", "ptdtbt": "phổ thông dân tộc bán trú",
        "dtnt": "dân tộc nội trú", "dtbt": "dân tộc bán trú", "pt": "phổ thông",
        "mn": "mầm non", "đh": "đại học", "cđ": "cao đẳng",
        "gdnn": "giáo dục nghề nghiệp", "gdtx": "giáo dục thường xuyên"}
ADMIN = ("thành phố", "thị xã", "thị trấn", "huyện", "quận", "tỉnh", "phường",
         "xã", "tp", "tx", "q", "h")


def core(name):
    s = re.sub(r"\([^()]*\)", " ", name).replace("&", " ")
    t = []
    for w in norm(s).split():
        t += ABBR.get(w, w).split()
    flag = ["§T"] if "trường" in t else []
    return tuple(flag + [w for w in t if w not in ("trường", "và")])


def loc(name):
    out = []
    for m in re.findall(r"\(([^()]*)\)", name):
        m = re.sub(r"(Bà Rịa|Thừa Thiên|Phan Rang)\s*[-–]\s*", r"\1 ", m)
        for c in re.split(r"[,–—]| - ", m):
            c = norm(c)
            for a in ADMIN:
                if c.startswith(a + " ") and len(c) > len(a) + 1:
                    c = c[len(a) + 1:]
                    break
            c = {"hcm": "hồ chí minh"}.get(c, c)
            if c:
                out.append(c)
    return out


PROVINCES = {norm(x) for x in (
    "An Giang,Bà Rịa Vũng Tàu,BRVT,Bắc Giang,Bắc Kạn,Bạc Liêu,Bắc Ninh,Bến Tre,Bình Định,Bình Dương,"
    "Bình Phước,Bình Thuận,Cà Mau,Cần Thơ,Cao Bằng,Đà Nẵng,Đắk Lắk,Đắk Nông,Điện Biên,Đồng Nai,Đồng Tháp,"
    "Gia Lai,Hà Giang,Hà Nam,Hà Nội,Hà Tĩnh,Hải Dương,Hải Phòng,Hậu Giang,Hồ Chí Minh,Thành phố Hồ Chí Minh,"
    "Hòa Bình,Hoà Bình,Hưng Yên,Khánh Hòa,Khánh Hoà,Kiên Giang,Kon Tum,Lai Châu,Lâm Đồng,Lạng Sơn,Lào Cai,"
    "Long An,Nam Định,Nghệ An,Ninh Bình,Ninh Thuận,Phú Thọ,Phú Yên,Quảng Bình,Quảng Nam,Quảng Ngãi,"
    "Quảng Ninh,Quảng Trị,Sóc Trăng,Sơn La,Tây Ninh,Thái Bình,Thái Nguyên,Thanh Hóa,Thanh Hoá,"
    "Thừa Thiên Huế,Huế,Tiền Giang,Trà Vinh,Tuyên Quang,Vĩnh Long,Vĩnh Phúc,Yên Bái").split(",")}


def school_level(b_name, o_name):
    """cao: khớp tới cấp quận/huyện, hoặc tên tự định danh duy nhất.
    trung bình: chỉ khớp tới tỉnh/thành, hoặc cả hai không ghi địa điểm.
    thấp: một bên không ghi địa điểm. None: hai nơi khác nhau."""
    la, lb = loc(b_name), loc(o_name)
    n = norm(b_name)
    unique = "vinschool " in n or any(f"{k} {p}" in n for p in PROVINCES for k in ("tỉnh", "chuyên"))
    if la and lb:
        small, big = sorted((set(la), set(lb)), key=len)
        if not small <= big:
            return None
        return "cao" if unique or small - PROVINCES else "trung bình"
    if la or lb:
        return "cao" if unique else "thấp"
    return "cao" if unique else "trung bình"


# ---------------------------------------------------------------- người
HONOR = (r"^(anh hùng llvtnd|anh hùng lao động|anh hùng|nghệ sĩ nsnd|nghệ sĩ nsưt|"
         r"nghệ sĩ|nsnd|nsưt|ttnd|ngnd)\s+")
UNIT_WORDS = re.compile(r"^(sư đoàn|lữ đoàn|trung đoàn|tiểu đoàn|đại đội|trung đội|đội|"
                        r"cục|học viện|trường|quân|bộ|công an|tự vệ|dân quân)\b")


def person_key(name):
    base = re.split(r"\(| - | – ", name)[0]
    base = re.sub(HONOR, "", norm(base))
    rest = norm(name)
    rest = re.sub(HONOR, "", rest)
    extra = set(rest.split()) - set(base.split()) - {"anh", "hùng", "llvtnd"}
    return base, extra


# ---------------------------------------------------------------- danh sách duyệt tay
# (flag, regex trên canonical_name, nhóm L1 giới hạn hoặc None, domain, node_type, độ tin cậy, ghi chú)
RULES = [
    ("SU_KIEN", r"^Vụ (án |xâm hại|Mái Ấm|39 người)", None, "G", "Event", "cao",
     "vụ án / vụ việc có tên riêng"),
    ("SU_KIEN", r"^Đám cưới (?!(người|Ê Đê|khu|ngõ|hẻm|làng|phố|hàng xóm|đồng nghiệp|ngày|hát|trong|chung cư))",
     CELEB, "G", "Event", "trung bình", "đám cưới của người nổi tiếng (sự kiện)"),
    ("SU_KIEN", r"^(Lễ tang (Đại tướng|nghệ sĩ|nhạc sĩ|ca sĩ|Phó Thủ tướng|Chủ tịch)|Lễ truy điệu|"
                r"Đoàn xe tang (Chủ tịch|Tổng Bí thư|nguyên|phủ cờ Tổ quốc của các nạn nhân)|"
                r"Đoàn đưa tang (Đại tướng|chiến sĩ)|Diễu binh)", None, "G", "Event",
     "trung bình", "tang lễ / diễu binh cụ thể"),
    ("SU_KIEN", r"^Hoa hậu Tiểu Vy chạy vì trẻ em|^Liệt sĩ Gạc Ma 14/3/1988", None, "G", "Event",
     "trung bình", "mô tả tự xác nhận là sự kiện"),
    ("THANH_TICH", r"^(HCV|HCB|HCĐ|Olympic (London|Sydney|Tokyo))\b", CELEB, "G", "Award/Event", "thấp",
     "bản ghi là thành tích giải đấu ghép tên người"),
    ("CHUONG_TRINH", r"^(Chương trình|Chiến dịch|Phong trào|Tháng Hành động)\b", None, "G",
     "Program/Campaign", "trung bình", "chương trình / chiến dịch / phong trào có tên"),
    ("CHUONG_TRINH", r"^(Festival|Hội chợ|Tuần lễ (Yoga|sách|ăn chay)|Cuộc thi (Saigon|Tài năng|Biên đạo|sưu tầm)|"
                     r"Liên hoan nhạc cụ|Hội thi (DQTV|Yoga|cá cảnh|chào mào)|Lễ hội (Vật|đền|Cổ Loa|làng Sình|đình)|"
                     r"Ngày hội (Cosplay|Biên phòng)|Pet (Carnival|Festival|Day)|Anime Festival|Cosfest|"
                     r"Vietnam Comic Con|AOG |WCS |VNG Open Day|Sự kiện Bách Hoa|Sự Kiện Offline|"
                     r"Diễu hành Halloween|Ngày Quốc Tế Yoga)", None, "G", "Event", "trung bình",
     "lễ hội / hội thi / sự kiện có tên"),
    ("CO_QUAN_TO_CHUC", r"^(Sư đoàn|Lữ đoàn|Trung đoàn \S|Quân đoàn|Quân khu|Quân chủng|Binh chủng|"
                        r"Bộ Tư lệnh|Học viện (Lục quân|Quốc phòng|Biên phòng|Phòng không|Chính trị)|"
                        r"Trường Sĩ quan|Cục (?!trưởng)|Trung đội (lão|nữ)|Đại đội nữ|Đội tự vệ (?!chiến đấu)|"
                        r"Đội du kích)", ARMY, "G", "Organization", "trung bình", "đơn vị / cơ quan quân đội"),
    ("CO_QUAN_TO_CHUC", r"^Cục Trẻ em|^(Quỹ (cơm|Hỗ trợ|Áo Ấm)|Mạng lưới |Hiệp hội )", None, "G",
     "Organization", "trung bình", "quỹ / mạng lưới / hiệp hội / cơ quan"),
    ("CO_QUAN_TO_CHUC", r"^CLB (Caving|Xe Đạp|Đạp Xe|Cắm Trại|Caravan)|^Hội Câu Cá Việt Nam", None, "G",
     "Organization", "thấp", "câu lạc bộ / hội có tên"),
    ("CONG_DONG_MANG", r"^(Facebook Group|Zalo Group|Telegram (Group|Channel)|Discord (Server|Vietnam)|"
                       r"Reddit r/|Slack Group|Group Zalo)", None, "G", "Community", "thấp",
     "cộng đồng trực tuyến (G có nhóm Tổ chức xã hội)"),
    ("DOANH_NGHIEP", r"^(Vinasecurity|Thái Bình Dương Security|Đông Nam Hải Security|Yuki Sepre|"
                     r"Bảo Tín Hà Nội Security|Sao Vàng Security|Cường Thịnh Security|Long Hải Security|"
                     r"Securitas|Pan Security|Bảo Việt Security|TS24 Security|G4S|Đại Hồng Phúc Security|"
                     r"Việt Á Châu Security)", ARMY, "E", "Company", "cao", "công ty bảo vệ"),
    ("DOANH_NGHIEP", r"^(ABC Taxi|Hà Nội Taxi|Mai Linh (Group|Taxi|Bike)|Sông Hàn Taxi|Taxi (Cuốc Pi|Future Tinh|"
                     r"G7 \(|Group \(|Hương Lúa|Sao Mai$|Thanh Nga|Thành Công)|Thành Công Taxi|Tiên Sa Taxi|"
                     r"Vinasun (Corp|Taxi)|Xanh SM \(taxi|Xanh SM Bike( \(GSM\)| Platform|$)|Grab$|Grab \(|"
                     r"Grab Việt Nam|Be \(BeBike\)|BeCar \(|Phương Trang FUTA Bus|Quảng An \(|Bavico|"
                     r"Xe buýt Bắc Hà)", "Giao thông & đi lại thường nhật", "E", "Company", "trung bình",
     "hãng vận tải / nền tảng gọi xe"),
    ("DOANH_NGHIEP", r"^(1Win Cyber|Cyber Game Hà Nội|Cyberzone|F1 Gaming|GG Gaming|GG Stadium|Lupy Gaming|"
                     r"Net X Gaming|TaQ Gaming|Vikings (Cyber|Esports Gaming)|Đông Đô Cyber|Phòng Game NET|"
                     r"Quán net (Cyber Core|GameZone)|Tiệm cosplay The Magic|Saigon Cosplay Studio|"
                     r"Ỷ Vân Hiên|Hoa Niên \(|Great Vietnam|Váy cưới Linh Nga|Phúc Long \()",
     None, "E", "Company", "trung bình", "cơ sở kinh doanh / thương hiệu"),
    ("DOANH_NGHIEP", r"^(Thủy Trung Nguyệt|Đại Việt (Cổ Phong|Phong Hoa)|Tiệm đĩa than Cô Bống)", None, "E",
     "Company", "thấp", "tên giống thương hiệu / cửa hàng, không có mô tả"),
    ("GHEP_CONGTY_NGUOI", r"^(BRG Group|REE Corporation|PNJ|Vĩnh Hoàn|HDBank|VietJet Air|IPP Group|TTC AgriS|"
                          r"Vinamilk|TH True Milk|NextTech Group) - ", CELEB, "E", "Company + Person", "cao",
     "tên ghép công ty và người; mô tả chủ yếu nói về công ty"),
    ("ESPORTS_ORG", r"^(G2 Esports|GAM Esports|T1 \(|Sentinels \(|Cloud9 \(|V Gaming \(|Vikings Gaming|"
                    r"Cerberus Esports|Team (Flash|Whales|Liquid)|BOX Gaming|Bigboy Gaming)", CELEB, "E",
     "Organization", "thấp", "tổ chức / đội esports nằm trong nhóm người"),
    ("SAN_PHAM_DICH_VU", r"^(App|Ứng dụng) (?!theo dõi|điện thoại)\S*[A-Z]", None, "E", "Product", "thấp",
     "ứng dụng / sản phẩm có thương hiệu"),
    ("SAN_PHAM_DICH_VU", r"^Dịch vụ .*(Care With Love|Vinmec|Medlatec|Mai Linh|PetMall|K9 Vietnam|An Tâm|"
                         r"Phương Đông|Hồng Ngọc|Pet Care|Connect Hearing|BV )", None, "E", "Service", "thấp",
     "dịch vụ gắn thương hiệu / cơ sở cụ thể"),
]

# Bản ghi đã duyệt tay theo ID (8 ký tự đầu, đều duy nhất trong B)
BY_ID = {
    "SU_KIEN": ("G", "Event", "trung bình", "vụ án / chuyên án cụ thể",
                "548b9cb0 2ee8d87a a54ed073 e60780b7 b3383bda 7a712ed3 6da1970c 0291f830".split()),
}

# Mô tả lệch tên: đọc tay từ danh sách "mô tả không nhắc tới tên"
DESC_OTHER_TYPE = {  # mô tả nói về đối tượng khác loại
    "17773d1c": "hệ chữ Kana tiếng Nhật", "1a52f620": "khí khổng (sinh học)",
    "5e9ab319": "vụ thảm sát Bình Phước 2015", "b453d8c3": "vụ thảm sát Bình Phước 2015",
    "0f567fd0": "Đại học Sư phạm TP.HCM", "e6060ef1": "Đại học Sư phạm TP.HCM",
    "d30ba14e": "Đại học Quốc gia Hà Nội", "6525dd01": "lịch sử Trung Quốc",
    "758dc5e3": "Trịnh - Nguyễn phân tranh", "78833dbd": "khởi nghĩa nông dân Đàng Ngoài",
    "4e9a7d3b": "bài viết về làng xã / dòng họ", "2f386202": "định nghĩa danh hiệu Nghệ sĩ ưu tú",
    "4bc8830d": "tập đoàn THACO", "95f7e649": "tập đoàn THACO",
    "36f1441d": "công ty Asia Entertainment", "79ba41fb": "công ty Asia Entertainment",
    "1ad9d146": "thương hiệu dược mỹ phẩm", "c16c3fde": "thương hiệu dược mỹ phẩm",
    "1ebf2fcf": "doanh nghiệp kim loại (tên ghi là ban nhạc)",
    "622e2f04": "doanh nghiệp kim loại (tên ghi là ban nhạc)",
    "62518de0": "thương hiệu thời trang Dior (tên ghi là streamer)",
    "4234563a": "vụ án Vạn Thịnh Phát (tên ghi là người)",
    "95495f64": "vụ án Vạn Thịnh Phát (tên ghi là người)",
}
DESC_OTHER_PERSON = {
    "00684733": "Khải Định", "7e811aca": "Khải Định", "27b5f416": "Gia Cát Lượng",
    "0a7c1d33": "Nguyên Ngọc", "88da93de": "Nguyên Ngọc", "0ae41868": "Phạm Thị Huệ",
    "20eee4d1": "Lê Thanh Thuý", "2326dfb9": "Lê Dư", "5ccdb37e": "Lê Dư",
    "2cea9dcf": "Nguyễn Thị Huyền", "fb0f2385": "Nguyễn Thị Huyền", "62dda1ad": "Nguyễn Thị Hương",
    "6458a4b5": "Trần Thị Thanh Thuý", "4c5179c6": "Hồ Văn Mười", "3c4b3854": "Ngọc Hạ",
    "c4e06b89": "Ngọc Hạ", "89ab7d88": "Chi Bảo", "3eabc6ce": "Trần Hào",
    "bac487ef": "Trương Hồ Phương Nga", "c191f2f5": "Trương Hồ Phương Nga",
    "e1eea428": "Phan Văn Đông", "e45b681c": "Phan Văn Đông", "9bf3d4b6": "Tôn Trung Sơn",
    "db737785": "Phạm Gia Túc", "fcf200ef": "Dương Trung Quốc", "8647d370": "Tạ Tương",
    "a90b7ca0": "Nguyễn Thị Ánh Viên",
}
DESC_JUNK = {"1f00f1ae": "chữ ký thảo luận wiki", "f8395ddf": "chữ ký thảo luận wiki",
             "841422a1": "chữ ký thảo luận wiki", "8264a6a6": "menu wiki",
             "d8628072": "menu wiki", "d042c2ca": "chữ ký bot wiki"}

# So khớp cùng thực thể (không phải trường, không phải người): cặp bị loại sau khi đọc tay
SAME_ENTITY_REJECT = {
    "Chợ đầu mối",  # tên chung
    "Làng nghề mây tre đan (Phú Vinh, Bao La)",  # E là làng khác (Bình Phú)
    "Phong trào Bình dân học vụ",  # G là "Bình dân học vụ số" (khác thời kỳ)
}
# Cặp cùng thực thể đã duyệt tay: B -> (domain, [id đối chiếu])
PAIRS = {
    "5ea89c84": ("G", ["a6b10056", "4e48033f"]),
    "05ac6210": ("G", ["96a85070"]),
    "27eb132c": ("G", ["1e209b75"]),
    "beb6830b": ("G", ["d7f3e58d", "93e32c5e"]),
    "2bf4d959": ("E", ["6775d346", "239d8063"]),
    "d336ac31": ("E", ["6775d346", "239d8063"]),
    "fc3d2a1f": ("G", ["e9db672b"]),
}
GEO = set("việt nam hà nội tp hcm đà nẵng hậu giang lào cai lai châu giang quảng ninh bình thuận "
          "định phú yên tĩnh thanh hóa nghệ an vĩnh long".split())

# Lỗi định dạng tên
LEAK = (r"\((?:giữ|trùng|trùng leaf \d+)\)|"
        r"\([^()]*(?:,\s*giữ|Sun HT giữ|nếu trùng bỏ|bỏ nếu sai|\?\s*-?\s*bỏ[^()]*|-\s*bỏ)\)")
NAME_ERRORS = [
    (LEAK, "ghi chú biên tập lọt vào tên"),
    (r"[Ѐ-ӿ]", "ký tự Cyrillic trộn trong tên Latin"),
    (r"^Trường Trường ", "lặp chữ 'Trường Trường'"),
    (r"\(\d{4,}[A-Z]\d+\)", "mã số lọt vào tên"),
]

# Thứ tự ưu tiên khi một bản ghi dính nhiều cờ
PRIORITY = ["SU_KIEN", "CHUONG_TRINH", "CO_QUAN_TO_CHUC", "DOANH_NGHIEP", "GHEP_CONGTY_NGUOI",
            "TRUNG_THUC_THE", "BAN_GHI_TEST", "TRUNG_TRUONG", "ESPORTS_ORG", "CONG_DONG_MANG", "SAN_PHAM_DICH_VU",
            "THANH_TICH", "MOTA_KHAC_LOAI", "MOTA_NHAM_NGUOI", "MOTA_RAC", "TEN_LOI",
            "TRUNG_NGUOI_VOI_G"]
LEVEL = {"cao": 0, "trung bình": 1, "thấp": 2}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--batch-dir", default="data")
    ap.add_argument("--out", default=str(Path(__file__).with_name("branch_b_domain_audit.csv")))
    args = ap.parse_args()
    D = {b: load(args.batch_dir, b) for b in "BEG"}
    B = D["B"]

    print("== 0. Kiểm tra cấu trúc")
    ids = {b: {r["id"] for r in D[b]} for b in D}
    for b in D:
        pref = collections.Counter(parts(r)[0] or "(không có path)" for r in D[b])
        br = collections.Counter(r["attrs"].get("branch") for r in D[b])
        print(b, "dòng", len(D[b]), "id trùng nội bộ", len(D[b]) - len(ids[b]),
              "attrs.branch", dict(br), "tiền tố path", dict(pref))
    print("id chung B-E", len(ids["B"] & ids["E"]), "B-G", len(ids["B"] & ids["G"]))
    g1 = {b: {l1(r) for r in D[b]} - {""} for b in D}
    print("nhóm cấp 1 chung B-E", g1["B"] & g1["E"], "B-G", g1["B"] & g1["G"])
    held = [r for r in B if "g500k_hold" in r["attrs"]]
    byid = {r["id"]: r for r in B}
    inside = sum(r["attrs"]["g500k_hold"].get("source_entity_id") in byid for r in held)
    same = sum(norm(byid[r["attrs"]["g500k_hold"]["source_entity_id"]]["canonical_name"])
               == norm(r["canonical_name"]) for r in held)
    other = sum(r["attrs"]["g500k_hold"]["source_entity_id"] != r["id"] for r in held)
    print("g500k_hold", len(held), "trỏ về id trong B", inside, "cùng tên với bản gốc", same, "trỏ sang bản ghi khác", other)

    flags = collections.defaultdict(list)  # id -> [(flag, domain, node_type, level, evidence)]

    def add(r, flag, domain, ntype, level, evidence):
        flags[r["id"]].append((flag, domain, ntype, level, evidence))

    def ref(o, s):
        return f"{o}:{s['id'][:8]} \"{s['canonical_name']}\""

    # 1. Trùng trường học
    idx = {o: collections.defaultdict(list) for o in "EG"}
    for o in "EG":
        for s in D[o]:
            idx[o][core(s["canonical_name"])].append(s)
    for r in B:
        if l1(r) != EDU:
            continue
        k = core(r["canonical_name"])
        if len(k) < 4:
            continue
        found = []
        for o in "EG":
            for s in idx[o].get(k, []):
                lv = school_level(r["canonical_name"], s["canonical_name"])
                if lv:
                    found.append((LEVEL[lv], lv, o, s))
        if found:
            found.sort(key=lambda x: (x[0], x[2], x[3]["id"]))
            lv = found[0][1]
            doms = "/".join(sorted({o for _, l, o, _ in found if l == lv}))
            add(r, "TRUNG_TRUONG", doms, "School", lv,
                "; ".join(ref(o, s) for _, _, o, s in found[:3]))

    # 2. Cùng thực thể (không phải trường, không phải người)
    def tokset(name):
        return frozenset(norm(re.sub(r"\([^()]*\)", " ", name)).split())

    inv = {o: collections.defaultdict(list) for o in "EG"}
    for o in "EG":
        for s in D[o]:
            t = tokset(s["canonical_name"])
            for w in t:
                inv[o][w].append((t, s))
    for r in B:
        if l1(r) in (EDU, CELEB, PORTRAIT) or r["canonical_name"] in SAME_ENTITY_REJECT:
            continue
        t = tokset(r["canonical_name"])
        unit = l1(r) == ARMY and UNIT_WORDS.match(norm(r["canonical_name"]))
        named = re.match(r"^(Chợ (phiên|đầu mối|nổi|hoa Hồ)|Làng |Chương trình|Chiến dịch|Đám cưới|"
                         r"Ngày hội|Hội nghị|Người dân khóc tiễn biệt|Grab$|Phúc Long)", r["canonical_name"])
        if not (unit or named) or len(t - GEO) < 1:
            continue
        rare = min(t, key=lambda w: len(inv["E"].get(w, [])) + len(inv["G"].get(w, [])))
        found = []
        for o in "EG":
            for st, s in inv[o].get(rare, []):
                a, b_ = t - {"việt", "nam"}, st - {"việt", "nam"}
                if a == b_ or (a < b_ and (b_ - a) <= GEO and len(a) >= 3):
                    found.append((o, s))
        if found:
            found.sort(key=lambda x: (x[0], x[1]["id"]))
            doms = "/".join(sorted({o for o, _ in found}))
            ntype = "Organization" if unit else "Event/Place/Company"
            add(r, "TRUNG_THUC_THE", doms, ntype, "cao", "; ".join(ref(o, s) for o, s in found[:3]))

    for r in B:
        if r["id"][:8] in PAIRS:
            o, others = PAIRS[r["id"][:8]]
            hit = [s for k in others for s in D[o] if s["id"].startswith(k)]
            assert len(hit) == len(others), r["id"]
            add(r, "TRUNG_THUC_THE", o, "Organization/Event/Place", "cao", "; ".join(ref(o, s) for s in hit))

    # 3. Người ở B cũng xuất hiện trong nhóm giải thưởng/danh hiệu của G (B đúng)
    awards = collections.defaultdict(list)
    for s in D["G"]:
        if l1(s) == "Giải thưởng & danh hiệu tập thể":
            k, extra = person_key(s["canonical_name"])
            awards[k].append((extra, s))
    for r in B:
        if l1(r) not in PERSON_L1 or UNIT_WORDS.match(norm(r["canonical_name"])):
            continue
        k, extra = person_key(r["canonical_name"])
        if not 2 <= len(k.split()) <= 5:
            continue
        hit = [s for e, s in awards.get(k, []) if (extra & e) or norm(r["canonical_name"]) ==
               re.sub(HONOR, "", norm(s["canonical_name"]))]
        if hit:
            add(r, "TRUNG_NGUOI_VOI_G", "B (giữ)", "Person", "trung bình",
                "; ".join(ref("G", s) for s in hit[:3]))

    # 4. Luật duyệt tay
    gname = collections.defaultdict(list)
    for s in D["G"]:
        gname[frozenset(norm(s["canonical_name"]).split()) - {"và"}].append(s)
    for r in B:
        n = r["canonical_name"]
        for flag, rx, grp, dom, ntype, lv, note in RULES:
            if (grp is None or l1(r) == grp) and re.search(rx, n):
                ev = note
                twin = gname.get(frozenset(norm(n).split()) - {"và"})
                if twin:
                    ev += "; G có bản ghi cùng tên: " + ref("G", twin[0])
                    lv = "cao"
                add(r, flag, dom, ntype, lv, ev)
        for flag, (dom, ntype, lv, note, lst) in BY_ID.items():
            if r["id"][:8] in lst:
                add(r, flag, dom, ntype, lv, note)
        k = r["id"][:8]
        if k == "000226a9":
            g = [s for s in D["G"] if "Việt Á" in s["canonical_name"]]
            add(r, "TRUNG_THUC_THE", "G", "Event", "cao", "; ".join(ref("G", s) for s in g))
        if k in DESC_OTHER_TYPE:
            add(r, "MOTA_KHAC_LOAI", "cần sửa", "", "cao", "mô tả nói về " + DESC_OTHER_TYPE[k])
        if k in DESC_OTHER_PERSON:
            add(r, "MOTA_NHAM_NGUOI", "B (sửa mô tả)", "Person", "trung bình",
                "mô tả nói về " + DESC_OTHER_PERSON[k])
        if k in DESC_JUNK:
            add(r, "MOTA_RAC", "B (xóa mô tả)", "Person", "cao", "mô tả là " + DESC_JUNK[k])
        if re.search(r"\((TEST|Test|Demo|DEMO)\)|HỘI NGHỊ KHÁCH HÀNG \.\.\.", n):
            add(r, "BAN_GHI_TEST", "cần xem", "", "trung bình", "tên có dấu hiệu dữ liệu thử / placeholder")
        for rx, note in NAME_ERRORS:
            if re.search(rx, n):
                add(r, "TEN_LOI", "B (sửa tên)", "", "cao", note)

    for k in list(DESC_OTHER_TYPE) + list(DESC_OTHER_PERSON) + list(DESC_JUNK) + BY_ID["SU_KIEN"][4]:
        n = sum(r["id"].startswith(k) for r in B)
        assert n == 1, f"tiền tố ID {k} khớp {n} bản ghi"

    rows = []
    for rid, fl in flags.items():
        fl.sort(key=lambda x: (PRIORITY.index(x[0]), LEVEL[x[3]]))
        r = byid[rid]
        main_ = fl[0]
        level = min((x[3] for x in fl if x[0] == main_[0]), key=LEVEL.get)
        if main_[0] in ("SU_KIEN", "CHUONG_TRINH", "CO_QUAN_TO_CHUC", "DOANH_NGHIEP") and any(
                x[0] == "TRUNG_THUC_THE" for x in fl):
            level = "cao"
        rows.append({
            "record_id": rid, "canonical_name": r["canonical_name"], "nhom_cap1": parts(r)[1],
            "nhom_cap2": parts(r)[2], "co_chinh": main_[0],
            "tat_ca_co": "|".join(dict.fromkeys(x[0] for x in fl)),
            "domain_goi_y": main_[1], "node_type_goi_y": main_[2], "do_tin_cay": level,
            "bang_chung": " || ".join(dict.fromkeys(x[4] for x in fl)),
        })
    rows.sort(key=lambda x: (PRIORITY.index(x["co_chinh"]), LEVEL[x["do_tin_cay"]], x["canonical_name"],
                             x["record_id"]))
    with open(args.out, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)

    print("\n== Số bản ghi theo cờ chính x độ tin cậy")
    c = collections.Counter((x["co_chinh"], x["do_tin_cay"]) for x in rows)
    for fl in PRIORITY:
        v = [c[(fl, lv)] for lv in LEVEL]
        names = {x["canonical_name"] for x in rows if x["co_chinh"] == fl}
        print(f"{fl:20s} cao={v[0]:5d} tb={v[1]:5d} thấp={v[2]:5d} tổng={sum(v):5d} tên khác nhau={len(names)}")
    print("tổng dòng CSV", len(rows))
    sch = [x for x in rows if "TRUNG_TRUONG" in x["tat_ca_co"]]
    print("trường trùng theo domain x độ tin cậy",
          sorted(collections.Counter((x["domain_goi_y"], x["do_tin_cay"]) for x in sch).items()))
    edu = [r for r in B if l1(r) == EDU]
    print("nhóm giáo dục", len(edu), "dang=Pháp nhân", sum(r["attrs"].get("dang") == "Pháp nhân" for r in B))
    print("tên lặp từ 'Trường Trường'", sum(r["canonical_name"].startswith("Trường Trường") for r in B))
    by_l1 = collections.defaultdict(collections.Counter)
    info = {x["record_id"]: x["co_chinh"] for x in rows}
    wrong = {"SU_KIEN", "CHUONG_TRINH", "CO_QUAN_TO_CHUC", "DOANH_NGHIEP", "GHEP_CONGTY_NGUOI"}
    gray = {"ESPORTS_ORG", "CONG_DONG_MANG", "SAN_PHAM_DICH_VU", "THANH_TICH"}
    bad = {"MOTA_KHAC_LOAI", "MOTA_NHAM_NGUOI", "MOTA_RAC", "BAN_GHI_TEST", "TEN_LOI"}
    allf = {x["record_id"]: set(x["tat_ca_co"].split("|")) for x in rows}
    for r in B:
        c1 = by_l1[parts(r)[1].lstrip("— ") or "(không có path)"]
        c1["tổng"] += 1
        c1["có mô tả"] += bool(desc(r))
        f = info.get(r["id"])
        for nm, st in (("sai loại", wrong), ("vùng xám", gray), ("chỉ trùng thực thể", {"TRUNG_THUC_THE"}),
                       ("trùng trường", {"TRUNG_TRUONG"}), ("người trùng G", {"TRUNG_NGUOI_VOI_G"})):
            c1[nm] += f in st
        c1["lỗi dữ liệu*"] += bool(allf.get(r["id"], set()) & bad)
    cols = ["tổng", "có mô tả", "sai loại", "chỉ trùng thực thể", "trùng trường", "người trùng G", "vùng xám",
            "lỗi dữ liệu*"]
    print("\n== Theo nhóm cấp 1\n| Nhóm | " + " | ".join(cols) + " |")
    print("|---|" + "---:|" * len(cols))
    tot = collections.Counter()
    for k, c1 in sorted(by_l1.items(), key=lambda x: -x[1]["tổng"]):
        tot.update(c1)
        print(f"| {k} | " + " | ".join(f"{c1[x]:,}" for x in cols) + " |")
    print("| **Tổng** | " + " | ".join(f"{tot[x]:,}" for x in cols) + " |")
    for nm, rx in [(note, rx) for rx, note in NAME_ERRORS]:
        print("lỗi tên:", nm, sum(bool(re.search(rx, r["canonical_name"])) for r in B))
    cross = [x for x in rows if "TRUNG_THUC_THE" in x["tat_ca_co"] or "G có bản ghi cùng tên" in x["bang_chung"]]
    print("có bản ghi đối chiếu cụ thể ở E/G (không tính trường, người)", len(cross),
          dict(collections.Counter(x["co_chinh"] for x in cross)))
    print("lỗi dữ liệu (mọi cờ)", sum(bool(v & bad) for v in allf.values()))
    for nm, st in (("sai loại", wrong), ("chỉ trùng thực thể", {"TRUNG_THUC_THE"}), ("vùng xám", gray)):
        sel = [x for x in rows if x["co_chinh"] in st]
        print(nm, len(sel), "theo domain gợi ý", dict(collections.Counter(x["domain_goi_y"] for x in sel)),
              "theo tin cậy", dict(collections.Counter(x["do_tin_cay"] for x in sel)))
    for k in ("tier", "dang", "source", "import_batch"):
        print(k, collections.Counter(str(r["attrs"].get(k)) for r in B).most_common(8))
    print("-> ghi", args.out)


if __name__ == "__main__":
    main()
