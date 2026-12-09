"""Dọn tên cho node (docs/contract.md mục 2.12). Không dùng cho đầu vào model và không quyết định loại."""
import csv
import html
import re
import unicodedata
from pathlib import Path

FIXES = Path(__file__).resolve().parent / "name_fixes.csv"

TITLES = (
    "Nghệ sĩ nhân dân", "Nghệ sĩ ưu tú", "Nghệ nhân nhân dân", "Nghệ nhân ưu tú", "Phó giáo sư", "Giáo sư",
    "Tiến sĩ", "Thạc sĩ", "Bác sĩ", "Đại tướng", "Thượng tướng", "Trung tướng", "Thiếu tướng", "Đại tá",
    "Anh hùng", "Nghệ sĩ", "Nghệ nhân", "Nhạc sĩ", "Ca sĩ", "Diễn viên", "Đạo diễn", "Nhà văn", "Nhà thơ",
    "Nhà báo", "Nhà giáo", "Hoa hậu", "Á hậu", "Người mẫu", "Thầy", "Cô",
    "NSND", "NSƯT", "NSUT", "NNND", "NNƯT", "BTV", "BLV", "MC", "PGS", "GS", "TSKH", "TS", "ThS", "BS", "KTS", "LS",
)
_TITLE = re.compile(
    r"^(" + "|".join(re.escape(t) for t in sorted(TITLES, key=len, reverse=True)) + r")(?:\.\s*|\s+)",
    re.IGNORECASE)
_PARENTHESES = re.compile(r"\(([^()]*)\)")
_CODE = re.compile(r"\(\s*\d{3,}[A-Z]?\d*\s*\)")
_NOTE = re.compile(r"(?<!\w)(?:trùng|bỏ|nếu)(?!\w)|\?", re.IGNORECASE)
_KEEP_MARK = re.compile(r"(?<!\w)giữ$", re.IGNORECASE)
_SEPARATOR = re.compile(r"(\s*,\s*|\s+-\s+)")
_REPEATED = re.compile(r"^Trường\s+Trường(?=\s+\S)")
_LOST_AMP = re.compile(r"amp;(?=\s*TH(?:CS|PT)(?!\w))")     # "&amp;" mất dấu & trong tên trường


def collapse(text):
    """Unicode NFC và gộp khoảng trắng."""
    return " ".join(unicodedata.normalize("NFC", text or "").split())


def _strip_note(match):
    """Nội dung ngoặc sau khi bỏ ghi chú biên tập; không còn gì thì bỏ cả ngoặc."""
    content = match.group(1)
    if not (_NOTE.search(content) or re.search(r"(?<!\w)giữ(?!\w)", content, re.IGNORECASE)):
        return match.group(0)
    pieces = _SEPARATOR.split(content)
    kept = ""
    for index in range(0, len(pieces), 2):
        segment = _KEEP_MARK.sub("", pieces[index].strip()).strip()
        if not segment or _NOTE.search(segment):
            continue
        kept += (pieces[index - 1] if kept else "") + segment
    return f"({kept})" if kept else ""


def clean_name(record, noisy, fixes):
    """Tên node của một bản ghi; không bao giờ rỗng. noisy = bản ghi có cờ name_noise."""
    if record["id"] in fixes:
        return collapse(fixes[record["id"]])
    name = collapse(_LOST_AMP.sub("&", html.unescape(record.get("canonical_name") or "")))
    if not name:
        aliases = (collapse(alias) for alias in record.get("aliases") or [])
        return next((alias for alias in aliases if alias), record["id"])
    if noisy:
        cleaned = _CODE.sub("", name)
        cleaned = _PARENTHESES.sub(_strip_note, cleaned)
        cleaned = _REPEATED.sub("Trường", collapse(cleaned))
        name = cleaned or name
    return name


def split_qualifier(name):
    """('tên gốc', [nội dung từng cặp ngoặc])."""
    base = collapse(_PARENTHESES.sub(" ", name))
    if not base:
        return name, []
    return base, [collapse(part) for part in _PARENTHESES.findall(name)]


def _split_honorifics(name):
    found = []
    while True:
        match = _TITLE.match(name)
        if not match:
            return found, name
        rest = name[match.end():]
        if not rest or not rest[0].isupper():
            return found, name
        found.append(match.group(1))
        name = rest


def strip_honorific(name):
    """Bỏ chức danh đầu tên khi so khớp; chỉ bỏ khi phần còn lại mở đầu bằng chữ hoa."""
    return _split_honorifics(name)[1]


def honorifics(name):
    """Các chức danh đầu tên, theo thứ tự."""
    return _split_honorifics(name)[0]


def load_fixes(path=None):
    """record_id -> tên sửa tay (name_fixes.csv)."""
    with open(path or FIXES, encoding="utf-8-sig", newline="") as f:
        return {row["record_id"]: row["name"] for row in csv.DictReader(f)}
