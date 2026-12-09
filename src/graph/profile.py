"""Thuộc tính của một người rút từ mô tả bản ghi: năm sinh, câu giới thiệu. Không đoán: thiếu bằng chứng thì None.

Cùng luật năm sinh với eval/graph/mockb/make_mockb.py (ngoặc đầu mô tả: "(sinh ngày 2 tháng 4 năm 1981)", "(1938–2008)"),
để hai dataset trả lời câu "sinh năm nào", "bao nhiêu tuổi" giống nhau.
"""
import re

BIRTH = re.compile(r"\((?:[^()]*?\b)?sinh\s+(?:ngày\s+[\d/ ]*(?:tháng\s+\d+\s+)?)?(?:năm\s+)?(\d{4})", re.I)
BIRTH_RANGE = re.compile(r"\(\s*(?:sinh\s+)?(?:ngày\s+)?(?:\d{1,2}\s+tháng\s+\d{1,2}\s+năm\s+|\d{1,2}/\d{1,2}/)?"
                         r"(\d{4})\s*[–\-—]\s*(?:\d{4}|nay)?", re.I)
SENTENCE_END = re.compile(r"(?<=[.!?])\s+")
SUMMARY_MAX = 320
CONTRACT_KEYS = ("members", "derived")


def is_contract(attributes):
    """Thuộc tính dạng contract ({"members": ..., "derived": ...}), khác dạng cũ ghi thẳng."""
    return any(k in (attributes or {}) for k in CONTRACT_KEYS)


def view(attributes):
    """Thuộc tính của node theo dạng phẳng mà tầng hỏi đáp đọc (gender, birth_year, description...).

    Node người theo contract (docs/contract.md mục 2.10) có {"members": {node_id: attributes}, "derived": {...}}: lấy "derived"
    (src/graph/derive.py) làm thuộc tính, bỏ "members" (thuộc tính thô của từng lần nhắc, có thể vài chục KB). Node dạng cũ
    (realb, mockb: thuộc tính ghi thẳng) giữ nguyên. Khóa ghi thẳng thắng khóa suy ra nếu trùng.
    """
    attributes = attributes or {}
    if not is_contract(attributes):
        return attributes
    return {**(attributes.get("derived") or {}), **{k: v for k, v in attributes.items() if k not in CONTRACT_KEYS}}


def birth_year(name, description):
    """Năm sinh trong ngoặc đầu mô tả, hoặc None (kể cả khi tên chứa một năm khác: bản ghi về sự kiện, không phải người)."""
    found = BIRTH.search((description or "")[:260]) or BIRTH_RANGE.search((description or "")[:260])
    if not found:
        return None
    year = int(found.group(1))
    in_name = {int(y) for y in re.findall(r"\b(1[89]\d{2}|20[01]\d)\b", name)}
    if not 1800 <= year <= 2015 or (in_name and year not in in_name):
        return None
    return year


def summary(description, limit=SUMMARY_MAX):
    """Một đến hai câu đầu của mô tả (không quá `limit` ký tự), để trả lời "X là ai"."""
    text = " ".join((description or "").split())
    if not text:
        return None
    out = ""
    for sentence in SENTENCE_END.split(text):
        if out and len(out) + len(sentence) + 1 > limit:
            break
        out = f"{out} {sentence}".strip()
        if len(out) >= limit // 2:
            break
    return out if len(out) <= limit else out[:limit - 1].rstrip() + "…"
