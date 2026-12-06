"""Văn bản đưa cho model. Chỉ chuẩn hóa chữ, không có luật phân loại."""
import html
import re
import unicodedata

SENTENCE_LIMIT = 400                                  # số ký tự tối đa của một đoạn đưa model
MISMATCH_FLAG = "name_description_mismatch"
_ABBREVIATIONS = frozenset("TP GS TS PGS ThS BS St Th Q P Dr Mr TX TT NSND NSƯT H".split())
_SENTENCE_END = re.compile(r"[.!?](?=\s+\S)|\n")


def clean(value):
    """Giải mã HTML, Unicode NFC, gộp khoảng trắng."""
    return " ".join(unicodedata.normalize("NFC", html.unescape(value or "")).split())


def node_name(record):
    """Tên của một bản ghi; không bao giờ rỗng."""
    for value in (record.get("canonical_name"), *(record.get("aliases") or [])):
        found = clean(value)
        if found:
            return found
    return record["id"]


def description(record):
    """description, không có thì attrs.description."""
    return record.get("description") or (record.get("attrs") or {}).get("description") or ""


def _next_end(value):
    """Vị trí kết thúc câu đầu tiên của value (không tách sau chữ viết tắt)."""
    for match in _SENTENCE_END.finditer(value):
        last = re.search(r"(\w+)$", value[:match.start()])
        if match.group() == "." and last and (last.group(1) in _ABBREVIATIONS or len(last.group(1)) == 1):
            continue
        following = value[match.end():].lstrip()
        if match.group() != "\n" and following and not following[0].isupper():
            continue
        return match.end()
    return len(value)


def _pieces(sentence):
    """Câu dài hơn SENTENCE_LIMIT thì cắt giữa các từ."""
    while len(sentence) > SENTENCE_LIMIT:
        cut = sentence.rfind(" ", 0, SENTENCE_LIMIT + 1)
        cut = cut if cut > 0 else SENTENCE_LIMIT
        yield sentence[:cut]
        sentence = sentence[cut:].strip()
    if sentence:
        yield sentence


def sentences(value):
    """Các câu của một đoạn văn, đã chuẩn chữ."""
    rest, found = (value or "").strip(), []
    while rest:
        end = _next_end(rest)
        found.extend(_pieces(clean(rest[:end])))
        rest = rest[end:].strip()
    return found


def segments(record, flags=frozenset()):
    """[(trường, đoạn)] model đọc: tên, rồi từng câu mô tả. Mô tả bị cờ lệch tên thì không đọc."""
    found = [("canonical_name", node_name(record))]
    if MISMATCH_FLAG not in flags:
        main = record.get("description") or ""
        extra = (record.get("attrs") or {}).get("description") or ""
        for field, value in (("description", main), ("attrs.description", extra if extra != main else "")):
            found += [(field, sentence) for sentence in sentences(html.unescape(value))]
    return found
