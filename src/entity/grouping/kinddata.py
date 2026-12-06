"""Chọn trang Wikipedia để dạy và đo bước gom cho tổ chức và địa điểm (thiết kế nhiều loại node, mục 5).

Trang thuộc một loại khi hộp thông tin đầu tiên của bài nằm trong kind_templates.json. Danh sách chỉ dùng để chọn
trang dạy; không dùng khi gom data của ta.
"""
import hashlib
import json
import re
from pathlib import Path

TEMPLATES = Path(__file__).with_name("kind_templates.json")
HEAD = 12000                                      # chỉ tìm hộp thông tin trong chừng này ký tự đầu bài
SHARE = 0.2                                       # phần trang (theo băm tên) được lấy
_BOX = re.compile(r"\{\{\s*((?:infobox|thông tin|hộp thông tin|bảng thông tin)[^|{}\n]{0,60}?)\s*(?:\||\n|\}\})", re.I)


def templates():
    """{loại: [tên hộp thông tin]} của các loại có dữ liệu Wikipedia riêng."""
    return json.loads(TEMPLATES.read_text("utf-8"))


def first_infobox(content):
    """Tên hộp thông tin đầu tiên trong HEAD ký tự đầu (chữ thường, "_" thành khoảng trắng); None nếu không có."""
    found = _BOX.search(content[:HEAD])
    return " ".join(found.group(1).replace("_", " ").lower().split()) if found else None


def _bucket(title):
    return int(hashlib.sha1(title.encode("utf-8")).hexdigest()[:8], 16) % 1000 / 1000


def page_index(found, kind, share=SHARE):
    """(trang của loại, {trang đổi hướng: trang ở cuối chuỗi}) từ các (tiêu đề, đích đổi hướng, wikitext)."""
    wanted = templates().get(kind)
    if wanted is None:
        raise ValueError(f"{kind} không có danh sách hộp thông tin: chỉ {', '.join(templates())}")
    wanted = set(wanted)
    pages, steps = set(), {}
    for title, target, content in found:
        if target:
            steps[title] = target
        elif first_infobox(content) in wanted and _bucket(title) < share:
            pages.add(title)
    redirects = {}
    for title in steps:
        current, seen = title, set()
        while current in steps and current not in seen:
            seen.add(current)
            current = steps[current]
        if current in pages:
            redirects[title] = current
    return pages, redirects
