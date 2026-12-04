"""Văn bản đưa cho model. Chỉ chuẩn hóa chữ, không có luật phân loại."""
import html
import re
import unicodedata

SENTENCE_LIMIT = 400                                  # số ký tự tối đa của câu đầu mô tả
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


def first_sentence(value):
    value = (value or "").strip()
    for match in _SENTENCE_END.finditer(value):
        before = value[:match.start()]
        last = re.search(r"(\w+)$", before)
        if match.group() == "." and last and (last.group(1) in _ABBREVIATIONS or len(last.group(1)) == 1):
            continue
        following = value[match.end():].lstrip()
        if match.group() != "\n" and following and not following[0].isupper():
            continue
        return value[:match.end()].strip()
    return value


def model_input(record, flags=frozenset()):
    """(tên, văn bản "tên. câu đầu mô tả"). Mô tả bị cờ lệch tên thì không đưa cho model."""
    name = node_name(record)
    sentence = "" if MISMATCH_FLAG in flags else clean(first_sentence(html.unescape(description(record))))
    sentence = sentence[:SENTENCE_LIMIT]
    return name, f"{name}. {sentence}" if sentence else name
