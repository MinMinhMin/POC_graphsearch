"""Tín hiệu loại node và các tín hiệu rẻ (thiết kế mục 6.4)."""
import re
from dataclasses import dataclass

from src.entity import names

MISMATCH_FLAG = "name_description_mismatch"
COMPOSITE_FLAG = "composite_name"
DANG = {"Danh nhân": "Person", "Pháp nhân": "School", "Danh thức": "Artifact"}


@dataclass(frozen=True)
class Signal:
    source: str                  # override, group, dang, name, desc, ner, cls, llm
    types: frozenset
    score: float | None = None


@dataclass(frozen=True)
class RecordFlag:
    flags: frozenset = frozenset()
    node_type: str = ""


def signal(source, *types, score=None):
    return Signal(source, frozenset(types), score)


# Từ mở đầu tên tổ chức, trường phải đi với từ chỉ loại: "Đoàn", "Trường", "Hội" cũng là họ hoặc tên người.
_SCHOOL_NAME = re.compile(
    r"^(?:Trường\s+(?:THPT|THCS|TH|PT|PTDT\w*|PTCS|DTNT|[Tt]iểu học|[Tt]rung học|[Mm]ầm non|[Mm]ẫu giáo"
    r"|[Pp]hổ thông|[Đđ]ại học|[Cc]ao đẳng|[Tt]rung cấp|[Dd]ân tộc|[Qq]uốc tế|[Nn]ghề)"
    r"|Đại học|Học viện|Cao đẳng|Trung cấp nghề|Trung tâm (?:Giáo dục|GD\w*)|Mầm non|THPT|THCS|Tiểu học)(?!\w)")
_COMPANY_NAME = re.compile(r"^(?:Công ty|Tổng công ty|Tập đoàn|Doanh nghiệp|Ngân hàng)(?!\w)")
_ORGANIZATION_NAME = re.compile(
    r"^(?:Ban nhạc|Nhóm nhạc|Vũ đoàn|Nhà hát|Câu lạc bộ|CLB|Liên đoàn|Hiệp hội|Quỹ|Ủy ban"
    r"|Đoàn (?:kịch|nghệ thuật|ca múa|văn công|cải lương|chèo|tuồng|xiếc|múa|Thanh niên|thanh niên|nghi lễ|thể thao)"
    r"|Đội (?:tuyển|bóng|văn nghệ|tự quản|tình nguyện|cứu hộ|dân phòng)"
    r"|Hội (?:Chữ thập đỏ|Nhà văn|Nhạc sĩ|Phụ nữ|Nông dân|Cựu chiến binh|Liên hiệp|đồng hương|Khuyến học))(?!\w)")
_ORGANIZATION_NOTE = re.compile(r"(?<!\w)(?:ban nhạc|nhóm nhạc|vũ đoàn)(?!\w)", re.IGNORECASE)
_SURNAMES = frozenset(
    "Nguyễn Trần Lê Phạm Hoàng Huỳnh Phan Vũ Võ Đặng Bùi Đỗ Hồ Ngô Dương Lý Đoàn Đinh Trịnh Mai Cao Lương Tô Lâm "
    "Tạ Chu Hà Kiều Quách Triệu Thái Vương Phùng Doãn Trương Đào Châu La Lưu Tống Từ Khổng Nghiêm Nông Sùng Vàng "
    "Giàng Lò Cầm Tôn Văn Thân Âu Ninh Mạc Diệp Thạch Sơn Kim Liêu".split())
_PLACES = frozenset((
    "Hà Nội", "Hà Giang", "Hà Nam", "Hà Tĩnh", "Hà Tây", "Thái Bình", "Thái Nguyên", "Cao Bằng", "Lâm Đồng",
    "Lạng Sơn", "Vĩnh Phúc", "Sơn La", "Hồ Tây", "Hồ Gươm", "Châu Đốc", "Kiên Giang", "Ninh Bình", "Ninh Thuận",
    "Hoàng Sa", "Tô Lịch", "Mai Châu", "Lai Châu", "Kim Sơn", "Sơn Tây"))

_PERSON_DESC = (
    r"\(\s*sinh(?!\w)"
    r"|(?<!học )(?<!\w)sinh (?:ngày|năm) \d"
    r"|(?<!\w)là (?:một )?(?:(?:nữ|nam|vị|cố|cựu) )*(?:doanh nhân|ca sĩ|nhạc sĩ|diễn viên|nhà văn|nhà thơ|nhà báo"
    r"|nhà giáo|nhà khoa học|nhà nghiên cứu|nhà cách mạng|nhà sử học|nhà hoạt động|chính khách|chính trị gia"
    r"|cầu thủ|vận động viên|huấn luyện viên|hoa hậu|á hậu|người mẫu|nghệ sĩ|nghệ nhân|giáo sư|tiến sĩ|bác sĩ"
    r"|kỹ sư|danh nhân|tướng lĩnh|sĩ quan|vị tướng|vua|hoàng đế|đạo diễn|biên tập viên|người dẫn chương trình"
    r"|công thần|danh tướng|thiền sư|nhà sư"
    r"|streamer|rapper|[Yy]ou[Tt]uber)(?!\w)")
_DESCRIPTIONS = (
    ("Person", re.compile(_PERSON_DESC)),
    ("Organization", re.compile(
        r"(?<!\w)là (?:một )?(?:ban nhạc|nhóm nhạc|vũ đoàn|đoàn (?:kịch|nghệ thuật|ca múa)|nhà hát|câu lạc bộ"
        r"|đội bóng|tổ chức|hiệp hội|quỹ)(?!\w)")),
    ("School", re.compile(r"(?<!\w)là (?:một )?(?:trường(?! hợp)|cơ sở giáo dục)(?!\w)")),
    ("Company", re.compile(r"(?<!\w)là (?:một )?(?:công ty|doanh nghiệp|tập đoàn)(?!\w)")),
    ("Place", re.compile(
        r"(?<!\w)là (?:một )?(?:hòn đảo|đảo|quần đảo|con sông|dòng sông|con suối|ngọn núi|dãy núi|ngôi chùa"
        r"|ngôi đền|di tích)(?!\w)"
        # đơn vị hành chính phải có "một": tiểu sử hay viết "nay là huyện ..."
        r"|(?<!\w)là một (?:phường|xã|huyện|thành phố)(?!\w)")),
)
# Khoảng năm trong ngoặc là dấu hiệu tiểu sử, chỉ dùng khi không có mẫu nào khác khớp.
_LIFESPAN = re.compile(r"\([^()]{0,60}?(?:\d{3,4}|\?)\s*[-–]\s*(?:\d{3,4}|\?)[^()]{0,20}\)")
_ABBREVIATIONS = frozenset("TP GS TS PGS ThS BS St Th Q P Dr Mr TX TT NSND NSƯT H".split())
_SENTENCE_END = re.compile(r"[.!?](?=\s+\S)|\n")


def first_sentence(text):
    text = (text or "").strip()
    for match in _SENTENCE_END.finditer(text):
        before = text[:match.start()]
        last = re.search(r"(\w+)$", before)
        if match.group() == "." and last and (last.group(1) in _ABBREVIATIONS or len(last.group(1)) == 1):
            continue
        following = text[match.end():].lstrip()
        if match.group() != "\n" and following and not following[0].isupper():
            continue
        return text[:match.end()].strip()
    return text


def _looks_like_person(base):
    rest = names.strip_honorific(base)
    titled = rest != base
    words = rest.split()
    if not 2 <= len(words) <= 5 or rest in _PLACES:
        return False
    if not all(word[0].isupper() and re.fullmatch(r"[^\W\d_]+(?:['’\-][^\W\d_]+)*['’]?", word) for word in words):
        return False
    return titled or words[0] in _SURNAMES or (len(words) >= 3 and words[1] in ("Thị", "Văn"))


def name_signal(name):
    base, qualifiers = names.split_qualifier(names.collapse(name))
    if not base:
        return None
    if _SCHOOL_NAME.match(base):
        return signal("name", "School")
    if _ORGANIZATION_NAME.match(base) or any(_ORGANIZATION_NOTE.search(q) for q in qualifiers):
        return signal("name", "Organization")
    if _COMPANY_NAME.match(base):
        return signal("name", "Company")
    if _looks_like_person(base):
        return signal("name", "Person")
    return None


def desc_signal(text):
    """Chỉ xét câu đầu; nhiều mẫu cùng khớp thì lấy mẫu xuất hiện sớm nhất."""
    sentence = first_sentence(text)
    found = []
    for order, (node_type, pattern) in enumerate(_DESCRIPTIONS):
        match = pattern.search(sentence)
        if match:
            found.append((match.start(), order, node_type))
    if found:
        return signal("desc", min(found)[2])
    return signal("desc", "Person") if _LIFESPAN.search(sentence) else None


def description(record):
    """description, không có thì attrs.description."""
    return record.get("description") or (record.get("attrs") or {}).get("description") or ""


def cheap_signals(record, name, group_type, flag):
    found = []
    if flag.node_type:
        found.append(signal("override", flag.node_type))
    elif COMPOSITE_FLAG in flag.flags:
        found.append(signal("override", "Person"))
    found.append(signal("group", group_type))
    dang = DANG.get((record.get("attrs") or {}).get("dang"))
    if dang:
        found.append(signal("dang", dang))
    from_name = name_signal(name)
    if from_name:
        found.append(from_name)
    if MISMATCH_FLAG not in flag.flags:
        from_desc = desc_signal(description(record))
        if from_desc:
            found.append(from_desc)
    return found
