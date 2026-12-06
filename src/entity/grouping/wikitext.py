"""Một trang wikitext thành các đoạn văn thường, kèm liên kết và tên in đậm (thiết kế gom node người, mục 11).

Chỉ đủ cho việc lấy câu quanh liên kết; không dựng lại bản mẫu, bảng hay danh sách.
"""
import html
import re
import unicodedata
from dataclasses import dataclass

_COMMENT = re.compile(r"<!--.*?(?:-->|\Z)", re.S)
_REF = re.compile(r"<ref\b[^<>]*/>|<ref\b[^<>]*>.*?</ref\s*>", re.S | re.I)
_BLOCK = re.compile(r"<(gallery|math|timeline|syntaxhighlight|source|pre|imagemap|score|hiero|chem)\b[^<>]*>"
                    r".*?</\1\s*>", re.S | re.I)
# bản mẫu {{…}} và bảng {|…|}; bảng chỉ mở, đóng ở đầu dòng
_NESTED = re.compile(r"(\{\{)|(\}\})|(^[ \t:]*\{\|)|(^[ \t]*\|\}(?!\}))", re.M)
_BRACKETS = re.compile(r"\[\[|\]\]")
_DROPPED = re.compile(r"\s*:?\s*(?:tập[ _]tin|tệp|file|image|hình|thể[ _]loại|category)\s*:", re.I)
_LANGUAGE = re.compile(r"\s*[a-z]{2,3}(?:-[a-z-]+)?\s*:")
_NAMESPACE = re.compile(r"\s*:?\s*(?:wikipedia|bản[ _]mẫu|template|trợ giúp|help|chủ đề|cổng thông tin|thành viên|"
                        r"user|mô[ _]đun|module|wikt|wiktionary|commons|s|q)\s*:", re.I)
_EXTERNAL = re.compile(r"\[(?:https?:|ftp:|//)[^\s\]]*\s*([^\]]*)\]")
_BREAK = re.compile(r"<br\b[^<>]*>", re.I)
_TAG = re.compile(r"</?[a-zA-Z][^<>]*>")
_MAGIC = re.compile(r"__[A-ZĐ]+__")
_BOLD = re.compile(r"'''(.+?)'''")
_QUOTES = re.compile(r"''+")
_EMPTY_BRACKETS = re.compile(r"\s*\(\s*[;,]*\s*\)")
_SKIPPED_LINE = ("=", "*", "#", ":", ";", "|", "!", "----")
_PLACE = re.compile("\ue000(\\d+)\ue001|(\ue002)|(\ue003)")
_INSIDE_BOLD = re.compile("(\ue002) | (\ue003)")      # khoảng trắng ngay trong dấu in đậm
_REDIRECT = re.compile(r"\s*#\s*(?:redirect|đổi)\s*:?\s*\[\[([^\]|]+)", re.I)
_PERSON = re.compile(r"\[\[\s*(?:Thể[ _]loại|Category)\s*:\s*(?:(?:Sinh|Mất)[ _]+(?:năm[ _]+)?\d|"
                     r"(?:Sinh|Mất)[ _]+(?:thập[ _]niên|thế[ _]kỷ)|(?:Người|Nhân[ _]vật)[ _]+còn[ _]sống)", re.I)
_LIFETIME = re.compile(r"\{\{\s*thời[ _]+gian[ _]+sống\s*[|}]", re.I)


@dataclass(frozen=True)
class Paragraph:
    text: str
    links: tuple      # (đầu, cuối, tiêu đề đích)
    bold: tuple       # (đầu, cuối)


def target_title(raw):
    """Tiêu đề trang mà một liên kết trỏ tới."""
    title = html.unescape(raw).split("#")[0].replace("_", " ")
    title = " ".join(unicodedata.normalize("NFC", title).split()).lstrip(": ")
    return title[:1].upper() + title[1:]


def redirect_target(source):
    found = _REDIRECT.match(source)
    return target_title(found.group(1)) if found else None


def is_person(source):
    """Trang có thể loại năm sinh, năm mất hoặc người còn sống, hoặc mẫu Thời gian sống (mẫu tự gắn các thể loại đó)."""
    return bool(_PERSON.search(source) or _LIFETIME.search(source))


def _drop_nested(source):
    """Bỏ bản mẫu và bảng, kể cả lồng nhau; phần chưa đóng bỏ đến hết."""
    kept, stack, last = [], [], 0
    for found in _NESTED.finditer(source):
        template_open, template_close, table_open, table_close = found.groups()
        if template_open or table_open:
            if not stack:
                kept.append(source[last:found.start()])
            stack.append("template" if template_open else "table")
        elif stack and stack[-1] == ("template" if template_close else "table"):
            stack.pop()
            if not stack:
                last = found.end()
    if not stack:
        kept.append(source[last:])
    return "".join(kept)


def _inline(value):
    """Chữ thường của một đoạn không còn liên kết: bỏ thẻ, dấu nháy, giải mã thực thể."""
    value = _EXTERNAL.sub(r"\1", value)
    value = value.replace("[[", "").replace("]]", "")          # dấu không thành liên kết
    value = _TAG.sub("", _BREAK.sub(" ", _MAGIC.sub("", value)))
    value = _QUOTES.sub("", value)
    return unicodedata.normalize("NFC", html.unescape(value))


def _link_spans(source):
    """(đầu, cuối) các liên kết ngoài cùng. Dấu không có cặp, hoặc cặp mà phần đích trải nhiều dòng hay còn
    chứa [[, không phải liên kết; các liên kết nằm trong cặp đó vẫn được nhận."""
    opened, pairs = [], []
    for found in _BRACKETS.finditer(source):
        if found.group() == "[[":
            opened.append(found.start())
        elif opened:
            pairs.append((opened.pop(), found.end()))
    last = 0
    for start, end in sorted(pairs):
        target = source[start + 2:end - 2].split("|", 1)[0]
        if start >= last and "\n" not in target and "[[" not in target:
            yield start, end
            last = end


def _replace_links(source):
    """(văn bản có chỗ giữ cho liên kết, [(nhãn, đích hoặc None)]). Tập tin, thể loại, liên ngôn ngữ bỏ hẳn."""
    pieces, links, last = [], [], 0
    for start, end in _link_spans(source):
        pieces.append(source[last:start])
        last = end
        inner = source[start + 2:end - 2]
        if _DROPPED.match(inner) or _LANGUAGE.match(inner):
            continue
        raw, _, label = inner.partition("|")
        label = " ".join(_inline(label or raw.lstrip(": ")).split())
        target = None if _NAMESPACE.match(raw) else target_title(raw)
        pieces.append(f"\ue000{len(links)}\ue001")
        links.append((label, target or None))
    pieces.append(source[last:])
    return "".join(pieces), links


def _expand(value, links):
    text, found, bold, opened, last = [], [], [], None, 0
    length = 0

    def add(piece):
        nonlocal length
        text.append(piece)
        length += len(piece)

    for place in _PLACE.finditer(value):
        add(value[last:place.start()])
        last = place.end()
        if place.group(1) is not None:
            label, target = links[int(place.group(1))]
            if target and label:
                found.append((length, length + len(label), target))
            add(label)
        elif place.group(2):
            opened = length
        elif opened is not None:
            bold.append((opened, length))
            opened = None
    add(value[last:])
    return Paragraph("".join(text), tuple(found), tuple(bold))


def _blocks(source):
    """Các đoạn: dòng liền nhau được nối; dòng trống, tiêu đề, danh sách, dòng bảng ngắt đoạn."""
    current = []
    for line in source.split("\n"):
        line = line.strip()
        if not line or line.startswith(_SKIPPED_LINE):
            if current:
                yield " ".join(current)
            current = []
        else:
            current.append(line)
    if current:
        yield " ".join(current)


def paragraphs(source):
    source = _BLOCK.sub(" ", _REF.sub("", _COMMENT.sub("", source)))
    source, links = _replace_links(_drop_nested(source))
    source = _BOLD.sub("\ue002\\1\ue003", source)
    found = []
    for block in _blocks(source):
        block = " ".join(_inline(block).split())
        block = _INSIDE_BOLD.sub(lambda m: " " + m.group(1) if m.group(1) else m.group(2) + " ", block)
        block = _EMPTY_BRACKETS.sub("", " ".join(block.split()))
        paragraph = _expand(block, links)
        if paragraph.text.strip():
            found.append(paragraph)
    return found
