"""Xử lý câu hỏi tiếng Việt: giữ riêng chữ gốc (NFC), chữ bỏ dấu và chữ đã tách từ; không bao giờ lặng lẽ gộp có dấu với không dấu.

Ba việc:
  1. So cụm từ AN TOÀN CHÍNH TẢ (finditer). Câu có dấu: mỗi chữ chỉ khớp đúng chữ đó ("thay thế" không còn khớp "thầy", "ban
     tổ chức" không khớp "bạn"). Câu không dấu: khớp bỏ dấu như cũ, trừ các âm tiết nhiều nghĩa (lexicon.yaml, nlp.ambiguous):
     đọc theo ngữ cảnh ("thay day" = thầy, "ai thay X" = thay thế), ngữ cảnh không quyết được thì không khớp gì và được ghi
     vào danh sách mơ hồ để auto chuyển LLM.
  2. Tách từ ghép: khớp dài nhất trên từ vựng của semantic layer (mặc định, chạy offline, kết quả giống nhau trên mọi máy).
     GRAPH_SEGMENTER=pyvi|underthesea dùng thư viện đó nếu đã cài.
  3. Phân tích câu (analyze): từ loại thô, phủ định, bị động, "X là <vai> của ai", cụm không dấu dễ hiểu sai, số/năm, phần
     trong ngoặc. Không có bộ phân tích cú pháp thật: đây là dấu hiệu cấu trúc, không phải cây phụ thuộc.
"""
from __future__ import annotations

import functools
import os
import re
import unicodedata
from dataclasses import dataclass

from src.graph import resolve, rule_switch, semantic

NLP = semantic.NLP
WORD = re.compile(r"\w+", re.UNICODE)

# Ký tự "đã chốt cách đọc": đẩy sang mặt phẳng dùng riêng (giữ nguyên độ dài), chỉ mẫu viết đúng chữ đó mới khớp.
_PRIVATE = 0xF0000
_BLOCKED = "\U000FFFFD"      # âm tiết mơ hồ: không mẫu nào khớp
_WORDISH = r"[\w\U000F0000-\U000FFFFD]"


def norm(text: str) -> str:
    return unicodedata.normalize("NFC", text or "").lower()


def fold(text: str) -> str:
    return resolve.fold(norm(text))


def has_diacritics(text: str) -> bool:
    return fold(text) != norm(text)


def is_unaccented(question: str, exclude=()) -> bool:
    """Người hỏi có đang gõ không dấu không. Chỉ xét chữ NGOÀI tên riêng: bỏ các đoạn `exclude` (thực thể đã tìm được) và từ
    viết hoa (thường là tên): "con trai cua Ngô Kinh" là gõ không dấu. Không còn chữ thường nào thì xét cả câu."""
    question = unicodedata.normalize("NFC", question or "")
    rest = [m.group() for m in WORD.finditer(question)
            if not any(m.start() < end and m.end() > start for start, end in exclude)]
    lower = [w for w in rest if not w[:1].isupper()] if rule_switch.enabled("vn_is_unaccented_ignore_caps") else rest
    return not has_diacritics(" ".join(lower or rest or [question]))


def _readings(folded: str):
    """{vị trí bắt đầu: (khóa, chữ đọc được hoặc None)} cho các âm tiết nhiều nghĩa trong câu bỏ dấu."""
    if not rule_switch.enabled("vn_ambiguous_syllable_disambig"):
        return {}
    words = list(WORD.finditer(folded))
    out = {}
    for i, m in enumerate(words):
        entry = NLP["ambiguous"].get(m.group())
        if entry is None:
            continue
        default, readings = entry
        before = " ".join(w.group() for w in words[max(0, i - 2):i])
        after = " ".join(w.group() for w in words[i + 1:i + 3])
        chosen = default
        for reading, left, right in readings:
            if left and not re.search(rf"(?:^|\s)(?:{left})$", before):
                continue
            if right and not re.match(rf"(?:{right})(?:\s|$)", after):
                continue
            chosen = reading
            break
        out[m.start()] = (m.group(), chosen)
    return out


def _private(text: str) -> str:
    return "".join(chr(_PRIVATE + ord(c)) for c in text)


@functools.lru_cache(maxsize=4096)
def encode(text: str, accented: bool) -> str:
    """Chuỗi cùng độ dài với text (đã norm) để finditer so mẫu: chữ phải khớp đúng được chuyển sang vùng dùng riêng."""
    if not rule_switch.enabled("vn_accent_strict_encode"):
        return text
    out = list(text)
    if accented:
        for m in WORD.finditer(text):
            out[m.start():m.end()] = _private(m.group())
        return "".join(out)
    readings = _readings(resolve.fold(text))
    for m in WORD.finditer(text):
        if has_diacritics(m.group()):
            out[m.start():m.end()] = _private(m.group())
        elif m.start() in readings:
            chosen = readings[m.start()][1]
            out[m.start():m.end()] = _private(chosen) if chosen else _BLOCKED * len(m.group())
    return "".join(out)


rule_switch.register_reset_hook(encode.cache_clear)


@functools.lru_cache(maxsize=None)
def compile_pattern(pattern: str) -> re.Pattern:
    """Mẫu cụm từ (viết có dấu) thành regex chạy trên chuỗi của encode.

    Chữ thường (chưa chốt cách đọc) khớp như cũ: chữ có dấu trong mẫu khớp chính nó hoặc bản bỏ dấu. Chữ đã chuyển sang vùng
    dùng riêng chỉ khớp đúng chữ viết trong mẫu.
    """
    out, in_class, escaped = [], False, False
    for ch in norm(pattern):
        if escaped:
            out.append("\\" + ch)
            escaped = False
            continue
        if ch == "\\":
            escaped = True
            continue
        if ch == "[" and not in_class:
            in_class = True
            out.append(ch)
            continue
        if ch == "]" and in_class:
            in_class = False
            out.append(ch)
            continue
        if not ch.isalpha():
            out.append(ch)
            continue
        base = resolve.fold(ch)
        variants = ch + (base if base != ch else "") + chr(_PRIVATE + ord(ch))
        out.append(variants if in_class else f"[{variants}]")
    body = "".join(out).replace(r"\w", _WORDISH).replace(r"\b", "")
    return re.compile(rf"(?<!{_WORDISH})(?:{body})(?!{_WORDISH})")


def finditer(pattern: str, text: str, accented: bool | None = None):
    """Các chỗ khớp mẫu trong text (đã norm, có thể đã che bằng khoảng trắng). Match trả về có start/end/group theo text gốc."""
    if accented is None:
        accented = not is_unaccented(text)
    encoded = encode(text, accented)
    for m in compile_pattern(pattern).finditer(encoded):
        yield _Match(m, text)


class _Match:
    """re.Match trên chuỗi mã hóa, nhưng group() trả chữ của câu gốc."""

    def __init__(self, match, text):
        self._match, self._text = match, text

    def start(self, group=0):
        return self._match.start(group)

    def end(self, group=0):
        return self._match.end(group)

    def span(self, group=0):
        return self._match.span(group)

    def group(self, group=0):
        start, end = self._match.span(group)
        return self._text[start:end] if start >= 0 else None


def search(pattern: str, question: str, accented: bool | None = None):
    return next(finditer(pattern, norm(question), accented), None)


def ambiguous_tokens(question: str, exclude=()) -> list[dict]:
    """Âm tiết nhiều nghĩa trong câu gõ không dấu (ngoài các đoạn `exclude`): [{"token", "start", "reading" | None}].

    reading None: ngữ cảnh không quyết được, luật không dùng âm tiết này. Câu có dấu thì rỗng."""
    if not is_unaccented(question, exclude):
        return []
    folded = fold(question)
    return [{"token": key, "start": start, "reading": reading} for start, (key, reading) in _readings(folded).items()
            if not any(start < end and start + len(key) > begin for begin, end in exclude)]


def idioms(question: str, exclude=()) -> list[tuple[str, str]]:
    """Cụm không dấu dễ hiểu sai có trong câu: [(cụm, giải thích)]. Chỉ khi người hỏi gõ không dấu."""
    if not rule_switch.enabled("vn_idioms_unaccented") or not is_unaccented(question, exclude):
        return []
    folded = fold(question)
    return [(phrase, meaning) for phrase, meaning in NLP["idioms"].items()
            if re.search(rf"(?<!\w){re.escape(phrase)}(?!\w)", folded)]


def negated_before(question: str, start: int, accented: bool | None = None, entity_span: tuple | None = None):
    """Match của từ phủ định đứng ngay trước vị trí start ("chưa cưới", "không phải vợ chồng"), hoặc None.

    entity_span: (start, end) của tên thực thể; chữ thuộc tên ("Tôn Ngộ Không") không phải phủ định."""
    low = norm(question)
    if accented is None:
        accented = not is_unaccented(question)
    for m in finditer(NLP["negation"], low, accented):
        if rule_switch.enabled("vn_negated_entity_guard") and entity_span and m.start() < entity_span[1] and m.end() > entity_span[0]:
            continue
        if m.end() <= start and not low[m.end():start].strip():
            return m
    return None


# ---------------------------------------------------------------------------------------------------
# Tách từ

def _phrase_table() -> frozenset:
    phrases = set(NLP["compounds"])
    for labels in (*semantic.RELATION_LABELS.values(), *semantic.STEP_NOUNS.values()):
        for label in labels:
            if 2 <= len(label.split()) <= 4 and "," not in label:
                phrases.add(norm(label))
    return frozenset(phrases)


PHRASES = _phrase_table()
_FOLDED_PHRASES = frozenset(resolve.fold(p) for p in PHRASES)
_MAX_PHRASE = max(len(p.split()) for p in PHRASES)


def _lexicon_segment(words: list[str], unaccented: bool) -> list[str]:
    if not rule_switch.enabled("vn_lexicon_segment_longest"):
        return list(words)
    table = _FOLDED_PHRASES if unaccented else PHRASES
    out, i = [], 0
    while i < len(words):
        for n in range(min(_MAX_PHRASE, len(words) - i), 1, -1):
            phrase = " ".join(norm(w) for w in words[i:i + n])
            if phrase in table:
                out.append("_".join(words[i:i + n]))
                i += n
                break
        else:
            out.append(words[i])
            i += 1
    return out


@functools.lru_cache(maxsize=1)
def _external(name: str):
    try:
        if name == "pyvi":
            from pyvi import ViTokenizer
            return lambda text: ViTokenizer.tokenize(text).split()
        if name == "underthesea":
            from underthesea import word_tokenize
            return lambda text: [w.replace(" ", "_") for w in word_tokenize(text)]
    except ImportError:
        return None
    return None


def segment(text: str, backend: str | None = None) -> list[str]:
    """Các từ (từ ghép nối bằng "_"). backend: "lexicon" (mặc định) | "pyvi" | "underthesea"; chưa cài thì dùng lexicon."""
    text = unicodedata.normalize("NFC", text or "")
    backend = backend or os.environ.get("GRAPH_SEGMENTER") or "lexicon"
    external = _external(backend) if backend != "lexicon" else None
    unaccented = is_unaccented(text)
    if external and not unaccented:  # các thư viện học trên văn bản có dấu: câu không dấu để lexicon tách
        return [w for w in external(text) if WORD.search(w)]
    return _lexicon_segment(WORD.findall(text), unaccented)


# ---------------------------------------------------------------------------------------------------
# Phân tích câu

_POS_WORDS = {
    "WH": "ai gì nào đâu mấy bao_nhiêu những_ai người_nào ở_đâu nơi_nào là_ai là_gì",
    "PREP": "của với cho tại ở trong từ về bởi dưới trên qua đến vào",
    "COP": "là làm",
    "PASS": "được bị do",
    "NEG": "không chưa chẳng ngoài trừ không_phải chưa_từng chưa_cưới",
    "AUX": "đã đang sẽ từng đã_từng vẫn còn cũng",
    "DET": "các những một người vị mọi",
    "PRT": "vậy nhỉ thế ạ à nhé chứ hả đó này",
    "CONJ": "và hay hoặc cùng chung",
}
_NOUNISH = ("cha mẹ bố ba má con vợ chồng anh chị em cháu ông bà thầy trò sư bạn đồng cấp thuộc người đối kẻ nhân tác ca bài công "
            "tập thành họ ân song phụ tiền đệ môn bộ thủ chủ đội câu ban hội nhóm địa tỉnh năm quê nơi trụ")
_VERBISH = ("chỉ cai thống lãnh điều quản cầm dạy đào dìu truyền kèm hướng kế nối thay tiếp đóng thủ vào hóa diễn thể trình biểu "
            "hát thu giao chống đánh hợp cộng phối song kết cưới lấy làm công giữ thi khoác chơi đá tốt theo học tham góp phát xây "
            "thực triển tổ sở trực thuộc phục nằm tọa đặt sinh sống cư định gia")
_POS = {word: tag for tag, words in _POS_WORDS.items() for word in words.split()}
_POS_FOLDED = {}
for _word, _tag in _POS.items():
    _POS_FOLDED.setdefault(resolve.fold(_word), _tag)


def pos_tag(word: str, unaccented: bool) -> str:
    """Từ loại thô của một từ đã tách. Danh/động đoán theo âm tiết đầu: đủ để so cấu trúc câu, không phải gán nhãn chuẩn."""
    if word == "ENTITY":
        return "ENT"
    low = norm(word)
    table = _POS_FOLDED if unaccented else _POS
    key = resolve.fold(low) if unaccented else low
    if key in table:
        return table[key]
    if low.isdigit():
        return "NUM"
    if word[:1].isupper():
        return "PN"
    head = low.split("_")[0]
    nouns, verbs = _NOUNISH.split(), _VERBISH.split()
    if unaccented:
        head, nouns, verbs = resolve.fold(head), [resolve.fold(w) for w in nouns], [resolve.fold(w) for w in verbs]
    if "_" in word:
        return "N" if head in nouns else "V" if head in verbs else "X"
    return "V" if head in verbs else "N" if head in nouns else "X"


@dataclass(frozen=True)
class Analysis:
    raw: str                    # NFC, giữ nguyên hoa thường
    folded: str                 # bỏ dấu, chữ thường, cùng độ dài với raw
    words: tuple                # đã tách từ (từ ghép nối "_")
    pos: tuple                  # nhãn từ loại song song với words
    unaccented: bool
    ambiguous: tuple            # ({"token", "start", "reading"}, ...)
    idioms: tuple               # ((cụm, giải thích), ...)
    negations: tuple            # từ phủ định đứng trước một từ khác (không phải từ hỏi cuối câu)
    passive: bool
    copula_role: bool           # "<tên> là <vai> của ai"
    nominalized: bool           # "(dưới) sự <động từ> của X": X là chủ thể của hành động
    numbers: tuple
    qualifiers: tuple           # phần trong ngoặc: "(bolero)"
    comparison: bool


def analyze(question: str, entity_span: tuple | None = None) -> Analysis:
    """Phân tích câu hỏi. entity_span: (start, end) của tên thực thể, được che khi xét từ ngữ ("Lê Thị Mai (không)")."""
    raw = unicodedata.normalize("NFC", (question or "").strip())
    exclude = (entity_span,) if entity_span else ()
    text = raw if not entity_span else f"{raw[:entity_span[0]]} ENTITY {raw[entity_span[1]:]}"
    unaccented = is_unaccented(raw, exclude)
    masked = raw if not entity_span else raw[:entity_span[0]] + " " * (entity_span[1] - entity_span[0]) + raw[entity_span[1]:]
    low = norm(masked)
    accented = not unaccented
    words = tuple(segment(text))
    pos = tuple(pos_tag(w, unaccented) for w in words)
    negations = []
    for m in finditer(NLP["negation"], low, accented):
        tail = [w for w in WORD.findall(low[m.end():]) if w not in ("ạ", "nhỉ", "vậy", "thế", "a", "nhi", "vay", "the")]
        if tail:  # "... không?" ở cuối câu là từ hỏi
            negations.append(m.group())
    passive = next(finditer(NLP["passive"], low, accented), None) is not None
    copula_role = bool(entity_span) and next(
        finditer(r"(?:là|làm)(?= .{0,30}của (?:ai|người nào))", low[entity_span[1]:], accented), None) is not None
    nominalized = next(finditer(r"sự \w+(?: \w+)? của", low, accented), None) is not None
    return Analysis(
        raw=raw, folded=fold(raw), words=words, pos=pos, unaccented=unaccented,
        ambiguous=tuple(ambiguous_tokens(raw, exclude)), idioms=tuple(idioms(raw, exclude)), negations=tuple(negations),
        passive=passive, copula_role=copula_role, nominalized=nominalized,
        numbers=tuple(re.findall(r"(?<!\w)\d+(?!\w)", masked)),
        qualifiers=tuple(re.findall(r"\(([^)]*)\)", raw)),
        comparison=next(finditer(r"hơn|nhất|so sánh|so với|bằng nhau|khác nhau", low, accented), None) is not None,
    )
