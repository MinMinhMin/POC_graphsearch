"""Câu hỏi tiếng Việt -> kế hoạch truy vấn: thực thể xuất phát và chuỗi quan hệ trong ontology.

Hai bộ phân tích cho cùng một kết quả (Plan):
  rules  luật và từ khóa, không cần mạng. Thực thể tìm bằng cách thử mọi cụm từ liên tiếp trong câu
         với chỉ mục tên trên database (cụm dài nhất có node khớp); quan hệ nhận theo cụm từ khóa,
         chiều suy từ vị trí so với thực thể, thứ tự theo khoảng cách tới thực thể.
  llm    LLM chỉ được chọn tên thực thể và chuỗi quan hệ có trong ontology; không viết Cypher.
Mọi chuỗi đều qua query.position_types (đúng loại node từng bước) trước khi sinh Cypher.

Bộ lọc theo thuộc tính của cạnh (Plan.filters, xem edgefilter.py): "ai là chủ tịch của Vingroup" là chuỗi ^works_for kèm bộ lọc
role = "chủ tịch" ở bước đó. Luật nhận cụm lọc bằng chính các giá trị có trên cạnh trong database (index.filter_values), không
có danh sách chức vụ viết tay; LLM điền trường filter.

Lọc theo thuộc tính của node (Plan.node_filters, xem social.py): "con trai của X" là chuỗi parent_of kèm giới tính "nam" trên
node kết quả; giới tính lấy từ thuộc tính gender của node (suy từ mô tả khi dựng dữ liệu), không đoán.

Mỗi kế hoạch có một ý định (intent):
  relation      đi theo chuỗi quan hệ từ thực thể
  overview      "X là ai": xem các quan hệ quanh thực thể
  attribute     hỏi một thuộc tính của thực thể (sinh năm nào, doanh thu): chỉ trả lời khi node có thuộc tính đó
  out_of_scope  (chỉ LLM) câu hỏi ngoài những gì graph trả lời được
Chế độ auto: luật là đường nhanh CHỈ KHI CHẮC. Luật không nhận ra câu hỏi, hoặc ra kế hoạch nhưng có dấu hiệu không chắc
(Plan.risks: âm tiết không dấu nhiều nghĩa, phủ định, bị động lồng, còn từ chưa dùng) thì hỏi LLM
(auto_llm: "pick" hoặc "llm").

An toàn chính tả (vn_nlp.py): câu có dấu so đúng dấu; câu không dấu đọc âm tiết nhiều nghĩa theo ngữ cảnh hoặc không khớp.
"""
import functools
import itertools
import json
import re
import unicodedata
from dataclasses import dataclass, field

from src.graph import edgefilter, query, resolve, rule_switch, schema_linker, semantic, social, vir2, vn_nlp

LEVEL_RANK = {level: i for i, level in enumerate(resolve.LEVELS)}
MAX_SPAN = 12

# Nhãn tiếng Việt cho từng quan hệ: (chiều xuôi, chiều ngược). Dùng cho LLM và giao diện. Nguồn: src/graph/lexicon.yaml.
RELATION_LABELS = semantic.RELATION_LABELS

def step_label(step):
    reverse, name = step.startswith("^"), step.lstrip("^")
    labels = RELATION_LABELS.get(name)
    if not labels:
        return step
    return labels[1] if reverse else labels[0]


class ParseError(ValueError):
    pass


class OutOfScope(ParseError):
    """LLM xác định câu hỏi nằm ngoài phạm vi graph; không thử bộ phân tích khác."""


# Thuộc tính của node (không phải quan hệ): (khóa, nhãn, mẫu trong câu hỏi, các khóa có thể có trong node["attributes"]).
# Tuổi không lưu trong graph: tính từ năm sinh (engine._age). Nguồn: src/graph/lexicon.yaml.
ATTRIBUTES = semantic.ATTRIBUTES
OVERVIEW = semantic.OVERVIEW

def attribute_label(key):
    return next((label for k, label, _, _ in ATTRIBUTES if k == key), key)


def attribute_names(key):
    """Các khóa có thể có trong node["attributes"] cho một thuộc tính (khóa của ATTRIBUTES hoặc tên LLM đặt)."""
    names = next((list(n) for k, _, _, n in ATTRIBUTES if k == key), [])
    return [key, *names]


@dataclass
class Plan:
    entity: str                    # cụm từ chỉ thực thể xuất phát, như người dùng viết
    chain: list                    # ["works_for", "^subsidiary_of", ...]; rỗng = xem quan hệ quanh thực thể
    parser: str                    # "rules" | "llm"
    entity_types: list = None      # loại node gợi ý cho thực thể (None: không lọc)
    candidates: list = None        # ứng viên đã tra được trong lúc phân tích (rules), để khỏi tra lại
    explanation: str = ""
    notes: list = field(default_factory=list)
    alternatives: list = field(default_factory=list)  # chuỗi hợp lệ khác khi cụm từ có nhiều nghĩa
    intent: str = "relation"       # relation | overview | attribute
    attribute: str = None          # intent attribute: thuộc tính của thực thể; intent relation: thuộc tính hiện trên mỗi kết quả
    unused: list = field(default_factory=list)  # từ chỉ quan hệ (HINT_WORDS) luật thấy mà không dùng vào chuỗi
    filters: list = field(default_factory=list)  # [{"step": 0, "attribute": "role", "value": "chủ tịch"}], xem edgefilter.py
    # Lọc theo thuộc tính của node sau một bước: [{"step": 0, "attribute": "gender", "value": "nữ"}], xem query.NODE_FILTER_*
    node_filters: list = field(default_factory=list)
    risks: list = field(default_factory=list)    # vì sao kế hoạch của luật chưa chắc (auto hỏi LLM khi không rỗng)
    # Top ứng viên của hướng B (ranker.CandidatePlan) cho log chưng cất; không nằm trong as_dict
    ranked: list = field(default_factory=list)
    # Đoạn chữ luật đã nhận ra (rule_parse), để giao diện tô: [{"start", "end", "kind", "text"}], vị trí tính trên câu đã
    # NFC và strip. kind: entity | relation | filter | attribute | overview. Chỉ có khi kế hoạch là cách đọc của luật.
    spans: list = field(default_factory=list)
    # Tầng nào đã chốt kế hoạch (ranker.rank_parse ghi): {"stage", "rule_used", "margin", "threshold", "options"}.
    # None: suy từ parser (xem route_of).
    route: dict = None

    def route_of(self):
        return self.route or {"stage": self.parser, "rule_used": self.parser == "rules"}

    def as_dict(self):
        return {"entity": self.entity, "chain": self.chain, "parser": self.parser,
                "entity_types": self.entity_types, "explanation": self.explanation, "notes": self.notes,
                "alternatives": self.alternatives, "intent": self.intent, "attribute": self.attribute,
                "unused": self.unused, "filters": self.filters, "node_filters": self.node_filters, "risks": self.risks,
                "spans": self.spans, "route": self.route_of()}


def check_chain(chain, ontology, start_types=None):
    """Lỗi (chuỗi) nếu chuỗi sai, None nếu dùng được. start_types: loại của node xuất phát."""
    if not chain:
        return None
    try:
        types = query.position_types(chain, ontology)
    except ValueError as error:
        return str(error)
    if start_types and not set(types[0]) & set(start_types):
        return (f"bước đầu {chain[0]} cần node loại {', '.join(types[0])}, "
                f"nhưng thực thể là {', '.join(sorted(start_types))}")
    return None


def canonical_chain(chain, ontology):
    """Bỏ dấu ^ ở bước của quan hệ đối xứng (hoặc hỏi cả hai chiều, semantic.is_symmetric): query.py duyệt hai chiều nên "^spouse_of" và "spouse_of" cho cùng kết quả, chỉ khác cách viết."""
    return [step.lstrip("^") if (step.lstrip("^") in ontology.relations
                                 and semantic.is_symmetric(step.lstrip("^"), ontology)) else step for step in chain]


# ---------------------------------------------------------------------------------------------------
# Bộ phân tích bằng luật

# Cụm danh từ chỉ quan hệ người–tổ chức, chuỗi cố định bất kể vị trí ("đồng đội của X", "công ty con của X");
# động từ chỉ quan hệ: chiều theo vị trí (thực thể đứng trước -> xuôi, đứng sau -> ngược). Nguồn: src/graph/lexicon.yaml.
NOUNS = semantic.ORG_NOUNS
VERBS = semantic.ORG_VERBS
# Từ gần như chắc chắn mang ý quan hệ ("học chung trường với"): luật còn sót từ này thì auto hỏi thêm LLM (xem parse).
HINT_WORDS = semantic.HINT_WORDS
CONJUNCTION = re.compile(r"^[\s,/]*(?:(?:hoặc|và|hay|cũng như|hoặc là)[\s,/]*)*$")
WORD = re.compile(r"\w+", re.UNICODE)
STOP = semantic.STOPWORDS_ENTITY


def _norm(text):
    return unicodedata.normalize("NFC", text).lower()


STOP_FOLDED = {resolve.fold(w) for w in STOP}


@dataclass
class _Segment:
    start: int
    end: int
    options: list      # các phương án chuỗi (list[list[str]]) theo thứ tự ưu tiên
    text: str
    # Song song với options: bộ lọc node của từng phương án, bước đếm từ đầu phương án ({"step", "attribute", "value"}).
    node_filters: list = None
    notes: tuple = ()
    kind: str = "noun"  # noun | verb | noun_self: để gộp danh từ và động từ cùng nói một quan hệ

    def relation_names(self):
        """Tên quan hệ của các phương án MỘT bước."""
        return {o[0].lstrip("^") for o in self.options if len(o) == 1}

    def filters_of(self, i):
        return (self.node_filters[i] if self.node_filters else []) or []


def _mask(text, spans):
    chars = list(text)
    for start, end in spans:
        chars[start:end] = " " * (end - start)
    return "".join(chars)


def _marks(word):
    """Dấu thanh, dấu mũ/móc và chữ đ của một từ (đã hạ chữ thường)."""
    low = word.lower()
    found = {c for c in unicodedata.normalize("NFD", low) if unicodedata.combining(c)}
    return found | ({"đ"} if "đ" in low else set())


def accents_fit(typed, name):
    """Chữ gõ CÓ DẤU phải khớp dấu với tên: dấu của mỗi từ đã gõ nằm trong dấu của từ cùng mặt chữ trong tên. Từ gõ không
    dấu khớp mọi cách viết. "Hoà" ~ "Hòa", "nguyen van hung" ~ "Nguyễn Văn Hùng"; "từng làm" !~ "Tùng Lâm"."""
    pool = {}
    for w in WORD.findall(unicodedata.normalize("NFC", name or "")):
        pool.setdefault(resolve.fold(w.lower()), []).append(_marks(w))
    return all(not _marks(w) or any(_marks(w) <= other for other in pool.get(resolve.fold(w.lower()), []))
               for w in WORD.findall(unicodedata.normalize("NFC", typed)))


def _usable(candidates):
    """False khi mọi ứng viên là node "Other" không có cạnh nào: data thật có hàng chục nghìn node như vậy ("Bắt tay hợp
    tác"), không thể là điểm xuất phát của câu hỏi quan hệ nên không được che một tên khác."""
    return not all(c["node_type"] == "Other" and not c.get("n_relations") for c in candidates)


def find_entity_span(question, index, levels=resolve.LEVELS, avoid=()):
    """Cụm từ dài nhất trong câu có node khớp tên. Trả (start, end, cụm, ứng viên) hoặc None.

    levels: các mức khớp được tính (mặc định cả ba; bỏ "folded" thì chỉ nhận tên gõ đúng dấu).
    avoid: các đoạn (start, end) của cụm chỉ quan hệ. Hai cụm dài bằng nhau thì cụm không chồng lên đó thắng: data thật có người
    tên "Đồng", "Gia", "Nhân", nên "Đồng đội của Xrê" không được lấy "Đồng" làm thực thể chỉ vì nó đứng trước.
    """
    words = list(WORD.finditer(question))
    spans = {}
    for i in range(len(words)):
        for j in range(i, min(len(words), i + MAX_SPAN)):
            start, end = words[i].start(), words[j].end()
            if rule_switch.enabled("nl_ent_paren_close") and question[start:end].count("(") > question[start:end].count(")") and question[end:end + 1] == ")":
                end += 1  # "Lệ Quyên (bolero)": lấy cả dấu đóng ngoặc, không thì phần phân biệt không khớp tên nào
            text = question[start:end]
            for level in levels:
                for key in resolve.keys(text, level, split_head=False):
                    spans.setdefault(f"{level}:{key}", []).append((start, end, text, j - i + 1))
    found = index.lookup(list(spans))
    best = None
    for key, candidates in found.items():
        level = key.split(":", 1)[0]
        for start, end, text, length in spans[key]:
            if rule_switch.enabled("nl_ent_avoid_contained") and any(a <= start and end <= b for a, b in avoid):
                continue  # nằm trọn trong cụm chỉ quan hệ ("gia" trong "cùng tham gia"): không phải tên
            words_ = [_folded(w.group()) for w in WORD.finditer(text)]
            all_stop = all(w in STOP_FOLDED for w in words_)
            overlaps_avoid = any(start < b and end > a for a, b in avoid)
            clear = not overlaps_avoid and not all_stop
            if (rule_switch.enabled("nl_ent_accents_fit") and level == "folded" and vn_nlp.has_diacritics(text)
                    and not any(accents_fit(text, c.get("matched") or c["name"]) for c in candidates)):
                # Chữ đã gõ có dấu chỉ khớp tên khi bỏ dấu mà dấu không khớp: là chữ khác, không phải tên ("từng làm" / "Tùng
                # Lâm", "Phương Ý là" / "phường Ỷ La").
                continue
            folded_unclean = rule_switch.enabled("nl_ent_score_folded_unclean") and level == "folded" and not clear
            score = (
                _usable(candidates) if rule_switch.enabled("nl_ent_score_usable") else True,
                not folded_unclean,
                length,
                clear if rule_switch.enabled("nl_ent_score_clear") else True,
                -LEVEL_RANK[level] if rule_switch.enabled("nl_ent_score_level_rank") else 0,
                -start,
            )
            if best is None or score > best[0]:
                best = (score, start, end, text, level)
    if best is None:
        return None
    _, start, end, text, level = best
    status, candidates = resolve.resolve(index, text)
    if rule_switch.enabled("nl_ent_accents_fit") and level == "folded" and vn_nlp.has_diacritics(text):
        candidates = [c for c in candidates if accents_fit(text, c.get("matched") or c["name"])] or candidates
    return start, end, text, candidates


def _partial_entity(question, masked, index):
    """Không cụm nào khớp đúng tên: thử tìm theo từng từ trên phần còn lại của câu."""
    words = [m for m in WORD.finditer(masked) if _folded(m.group()) not in STOP_FOLDED]
    chunks, current = [], []
    for w in words:
        if current and masked[current[-1].end():w.start()].strip():
            chunks.append(current)
            current = []
        current.append(w)
    if current:
        chunks.append(current)
    for chunk in sorted(chunks, key=len, reverse=True):
        start, end = chunk[0].start(), chunk[-1].end()
        found = index.partial(question[start:end])
        if found:
            return start, end, question[start:end], found
    return None


def _folded(text):
    """Chữ thường, bỏ dấu, giữ nguyên độ dài (mỗi ký tự NFC thành đúng một ký tự)."""
    folded = resolve.fold(_norm(text))
    assert len(folded) == len(text)
    return folded


@functools.lru_cache(maxsize=None)
def _accent_pattern(pattern):
    """Mẫu cụm từ (viết có dấu) thành regex so theo dấu trên câu đã chuẩn hóa (_norm), độ dài giữ nguyên.

    Chữ có dấu trong mẫu khớp chính nó hoặc chữ đã bỏ dấu (người gõ không dấu); chữ không dấu trong mẫu chỉ khớp chữ không dấu.
    Nên câu có dấu được so có dấu: "vô địch" không còn khớp "vợ", "bà" không khớp "ba" (cha), "lầy" không khớp "lấy"; còn câu gõ
    không dấu ("vo cua X") vẫn khớp như trước.
    """
    out, in_class, escaped = [], False, False
    for ch in _norm(pattern):
        if escaped:
            out.append(ch)
            escaped = False
            continue
        if ch == "\\":
            escaped = True
        elif ch == "[" and not in_class:
            in_class = True
        elif ch == "]" and in_class:
            in_class = False
        base = resolve.fold(ch)
        if ch.isalpha() and base != ch:
            out.append(ch + base if in_class else f"[{ch}{base}]")
        else:
            out.append(ch)
    return re.compile(rf"(?<!\w)(?:{''.join(out)})(?!\w)")


def _find_terms(pattern, text, accented=None):
    """Các chỗ khớp mẫu trong text (đã _norm, có thể đã che), an toàn chính tả (vn_nlp.finditer).

    accented: người hỏi có gõ dấu không, xét trên cả câu; None thì xét trên chính text."""
    return vn_nlp.finditer(pattern, text, accented)


def _has_term(pattern, question, accented=None):
    return vn_nlp.search(pattern, question, accented)


def _accented(question, entity_start=0, entity_end=0):
    """Câu có gõ dấu không (ngoài tên thực thể)."""
    return not vn_nlp.is_unaccented(question, ((entity_start, entity_end),) if entity_end > entity_start else ())


GENDER_AFTER = re.compile(r"\s+(nam|n[ữu])(?!\w)")


def _social_segments(lower, question, taken, entity_start, entity_end, ontology, has_gender, accented):
    """Cụm quan hệ người–người (social.py) kèm bộ lọc giới tính. Chạy trước NOUNS và VERBS: cụm ở đây che cụm chung của nó."""
    symmetric = {name for name in ontology.relations if semantic.is_symmetric(name, ontology)}
    low = _norm(question)
    out = []
    for term in social.lexicon(ontology):
        for m in _find_terms(term.pattern, _mask(low, taken), accented):
            if not m.group().strip():
                continue
            anchor_before = m.start() >= entity_end
            inverse = social.is_inverse(term, anchor_before, lower[entity_end:m.start()] if anchor_before else "")
            if rule_switch.enabled("nl_rel_nominalized_inv") and term.kind == "verb" and not anchor_before and _nominalized(low, m.end(), entity_start, m.start(), accented):
                inverse = True  # "(dưới) sự chỉ huy của X": X là chủ thể của hành động, không phải đối tượng
            steps, genders = social.orient(term.hops, inverse, symmetric)
            # "thể hiện nhân vật / vai diễn" là đóng vai (portrays), không phải thể hiện tác phẩm (performs_work_of)
            if (rule_switch.enabled("nl_rel_performs_to_portrays")
                    and steps and steps[0].lstrip("^") == "performs_work_of"
                    and "portrays" in ontology.relations
                    and vn_nlp.search(r"nhân vật|vai diễn", question, accented)
                    and not vn_nlp.search(r"tác phẩm|bài hát|ca khúc", question, accented)):
                steps = [("^portrays" if s.startswith("^") else "portrays") if s.lstrip("^") == "performs_work_of" else s
                         for s in steps]
            end = m.end()
            after = GENDER_AFTER.match(low, end) if (rule_switch.enabled("nl_rel_gender_after") and term.kind != "verb") else None
            if after:
                end = after.end()
                genders = social.with_gender(genders, {"nu": "nữ", "nam": "nam"}[resolve.fold(after.group(1))])
            notes = [term.note] if term.note else []
            if not has_gender and any(genders):
                notes.append(f'graph chưa ghi giới tính của node nên "{question[m.start():end]}" không lọc theo giới tính')
                genders = [None] * len(genders)
            filters = [{"step": i, "attribute": "gender", "value": g} for i, g in enumerate(genders) if g]
            out.append(_Segment(m.start(), end, [steps], question[m.start():end], [filters], tuple(notes), term.kind))
            taken.append((m.start(), end))
    return out


def _nominalized(low, verb_end, entity_start, verb_start, accented):
    """Cụm "sự <động từ> của <thực thể>" / "quyền <động từ> của <thực thể>"."""
    if not low[verb_end:entity_start].strip() in ("của", "cua"):
        return False
    return any(m.end() <= verb_start and not low[m.end():verb_start].strip()
               for m in _find_terms("sự|quyền", low, accented))


def _segments(question, entity_start, entity_end, ontology=None, has_gender=False, avoid=()):
    # So khớp an toàn chính tả (vn_nlp): gõ "lam viec o dau" vẫn nhận ra quan hệ, còn chữ có dấu chỉ khớp đúng chữ đó.
    # avoid: đoạn đã là giá trị lọc có trong dữ liệu ("vo dich" gõ không dấu là thành tích, không phải "vợ").
    lower = _folded(question)
    taken = [(entity_start, entity_end), *avoid]
    accented = _accented(question, entity_start, entity_end)
    segments = _social_segments(lower, question, taken, entity_start, entity_end, ontology, has_gender,
                                accented) if ontology else []
    low = _norm(question)
    for patterns, is_noun in ((NOUNS, True), (VERBS, False)):
        for pattern, options in patterns:
            for m in _find_terms(pattern, _mask(low, taken), accented):
                if not m.group().strip():
                    continue
                if is_noun:
                    opts = [list(o) for o in options]
                else:
                    if rule_switch.enabled("nl_rel_verb_attr_yield") and ontology and not set(options) & set(ontology.relations) and _attribute(m.group()):
                        continue  # "sinh ra ở": graph không có born_in thì vẫn là thuộc tính nơi sinh
                    after = m.start() >= entity_end
                    forward = [[name] for name in options]
                    backward = [["^" + name] for name in options]
                    opts = (forward + backward if after else backward + forward) if rule_switch.enabled("nl_rel_verb_position_dir") else (forward + backward)
                segments.append(_Segment(m.start(), m.end(), opts, question[m.start():m.end()],
                                         kind="noun" if is_noun else "verb"))
                taken.append((m.start(), m.end()))
    return sorted(segments, key=lambda s: s.start)


def _drop_negated(segments, question, accented, entity_span):
    """Bỏ cụm quan hệ bị phủ định ("bạn đời CHƯA cưới" không được thành bạn đời + vợ chồng). Còn lại không cụm nào thì từ
    chối: graph chỉ ghi quan hệ có, không trả lời được "chưa", "không phải"."""
    if not rule_switch.enabled("nl_rel_drop_negated"):
        return segments, []
    negated = [s for s in segments if vn_nlp.negated_before(question, s.start, accented, entity_span)]
    kept = [s for s in segments if s not in negated]
    if negated and not kept:
        raise ParseError(f'câu hỏi phủ định ("{negated[0].text}"): graph chỉ ghi quan hệ đang có, không trả lời được phần phủ định')
    return kept, negated


def _dedupe_coreferent(segments, question):
    """Danh từ và động từ cùng nói MỘT quan hệ ("học trò từng được X dìu dắt", "người thầy đã dạy X"): giữ danh từ, vì nó gọi
    tên đúng vai của người cần tìm. Không gộp khi động từ nhận danh từ làm tân ngữ ("ai dạy học trò của X": hai bước)."""
    if not rule_switch.enabled("nl_rel_dedupe_coreferent"):
        return segments, []
    low = _norm(question)
    drop = set()
    # Danh từ có phương án [] là chức danh bỏ qua được ("cầu thủ <tên người> thi đấu..."): không gộp, để kiểm kiểu quyết định.
    for noun in (s for s in segments if s.kind == "noun" and [] not in s.options):
        for verb in (s for s in segments if s.kind == "verb"):
            if id(verb) in drop or not noun.relation_names() & verb.relation_names():
                continue
            first, second = sorted((noun, verb), key=lambda s: s.start)
            if re.search(r"(?<!\w)(?:của|cua)(?!\w)", low[first.end:second.start]):
                continue
            if verb.end <= noun.start and re.match(r"\s*(?:của|cua)(?!\w)", low[noun.end:]):
                continue
            drop.add(id(verb))
    return [s for s in segments if id(s) not in drop], [s for s in segments if id(s) in drop]


def _merge_alternatives(segments, question):
    """'làm việc hoặc giữ chức vụ tại' là một bước: gộp hai đoạn liền nhau cùng phương án.

    Hai quan hệ khác nhau nối bằng 'hoặc' ('làm việc hoặc học ở') là phép hợp, chuỗi một đường không
    biểu diễn được: báo lỗi thay vì ghép thành chuỗi sai.
    """
    if not rule_switch.enabled("nl_rel_merge_alternatives"):
        return segments
    merged = []
    for seg in segments:
        joined = merged and bool(CONJUNCTION.match(_norm(question[merged[-1].end:seg.start])))
        if joined and merged[-1].options == seg.options:
            # Hai giới tính nối bằng "hoặc" ("vợ hoặc chồng") là hợp của hai tập: chỉ giữ bộ lọc hai bên cùng có.
            both = [[f for f in merged[-1].filters_of(i) if f in seg.filters_of(i)] for i in range(len(seg.options))]
            merged[-1] = _Segment(merged[-1].start, seg.end, seg.options, question[merged[-1].start:seg.end],
                                  both if any(both) else None, tuple(dict.fromkeys(merged[-1].notes + seg.notes)))
        elif joined:
            raise ParseError(f'câu hỏi gộp hai quan hệ khác nhau ("{merged[-1].text}", "{seg.text}"); '
                             "chuỗi quan hệ chỉ đi một đường, hãy hỏi từng quan hệ")
        else:
            merged.append(seg)
    return merged


def _attribute(question, accented=None):
    """(khóa, nhãn) của thuộc tính được hỏi, hoặc None. Câu gõ không dấu vẫn nhận ra."""
    for key, label, pattern, _ in ATTRIBUTES:
        if _has_term(pattern, question, accented):
            return key, label
    return None


# Cách gọi chung cả nhóm họ hàng: graph có nhiều quan hệ họ hàng riêng biệt nên không có một chuỗi nào đúng cho "người thân".
VAGUE_KIN = semantic.VAGUE_KIN


def _phrase_spans(question):
    """Vị trí các cụm hỏi thuộc tính ("sinh năm nào", "bao nhiêu tuổi"), hỏi chung ("là ai") và gọi chung họ hàng ("người thân"):
    chữ trong đó không phải tên thực thể thứ hai ("năm", "thân" là tên một người trong data thật)."""
    low = _norm(question)
    patterns = [pattern for _, _, pattern, _ in ATTRIBUTES] + [OVERVIEW, VAGUE_KIN]
    return [m.span() for pattern in patterns for m in _find_terms(pattern, low)]


def _is_overview(question, start, end):
    """Câu chỉ nêu thực thể ("Vingroup"), hoặc hỏi chung ("X là ai?"), không kèm yêu cầu nào khác."""
    if _has_term(OVERVIEW, question):
        return True
    if not rule_switch.enabled("nl_rel_overview_stop"):
        return False
    rest = _mask(question, [(start, end)])
    return not [m for m in WORD.finditer(rest) if _norm(m.group()) not in STOP]


def _stray_overview(question, start, end):
    """"Cách nấu phở bò ngon nhất là gì?": một chữ thường tình cờ trùng tên ("phở") giữa một câu còn nhiều từ nội dung khác
    không phải câu hỏi "X là gì". Chỉ xét khi câu viết hoa đầu câu (người gõ toàn chữ thường thì không suy được từ hoa/thường)."""
    if not rule_switch.enabled("nl_rel_stray_overview"):
        return False
    name = question[start:end]
    if len(name.split()) != 1 or name != name.lower() or question == question.lower():
        return False
    filler = vn_nlp.NLP["filler"]
    left = [w for w in WORD.findall(_norm(_mask(question, [(start, end)]))) if w not in filler]
    return len(left) >= 3


def _after_role_noun(question, start, end):
    """Cụm tên bắt đầu bằng danh từ chỉ vai ("Cầu thủ Hà Nội FC", "Cựu sinh viên Đại học Y"): vị trí bắt đầu phần tên.

    Chỉ số mức clean coi "cầu thủ", "cựu sinh viên" là chức danh nên cụm dài nhất nuốt luôn từ này; ở đây tách ra để
    nó thành một cụm quan hệ (xem NOUNS, mục có option []).
    """
    if not rule_switch.enabled("nl_ent_after_role_noun"):
        return start
    for pattern, options in NOUNS:
        if [] in options:
            m = re.match(rf"(?:{_accent_pattern(pattern).pattern})\s+", _norm(question)[start:end])
            if m and start + m.end() < end:
                return start + m.end()
    return start


# "cựu giám đốc", "nguyên chủ tịch": hỏi chức vụ đã thôi. Graph có start_date, end_date nhưng chưa lọc theo thời gian,
# nên không trả lời bằng cách coi đó là chức vụ hiện tại.
FORMER_WORDS = {"cuu", "nguyen"}
MAX_FILTER_WORDS = 7


def _type_noun(text):
    """Cụm là danh từ chỉ loại người/tổ chức/địa điểm khai trong lexicon (type_heads: "diễn viên", "nghệ sĩ")."""
    low = _norm(text).strip()
    return any(re.fullmatch(f"(?:{pattern})", low) for pattern in semantic.TYPE_HEADS.values())


# Từ lexicon khai là cách nói một quan hệ (relations.*.cues: "hội viên", "quản lý", "nhân viên").
RELATION_CUES = frozenset(_norm(cue) for rel in semantic.LEXICON["relations"].values() for cue in rel.get("cues", ()))


def _find_filter(question, entity_start, entity_end, index):
    """Cụm chỉ giá trị lọc trong câu ("chủ tịch", "huy chương vàng", "thủ môn"), hoặc None.

    Các giá trị lấy từ cạnh trong database (index.filter_values), so trên chữ đã bỏ dấu, theo trọn từ, cụm dài nhất; không
    tính cụm chồng lên tên thực thể. Cụm mà lexicon đã khai là cách nói một quan hệ ("hội viên", "quản lý") không phải giá trị
    lọc: lexicon nói nghĩa của từ, còn giá trị trên cạnh chỉ là chữ trích từ văn bản.
    Trả {"start", "end", "text", "key", "options": [(quan hệ, thuộc tính, số cạnh)]}.
    Trước cụm có "cựu/nguyên", hoặc một từ mở đầu chức vụ khác mà graph không có chức vụ ghép ("phó hiệu trưởng" khi
    graph chỉ có "hiệu trưởng"): báo lỗi chứ không lọc theo cụm ngắn hơn, vì như vậy trả lời sai nghĩa.
    """
    if not rule_switch.enabled("nl_flt_find_filter"):
        return None
    values = getattr(index, "filter_values", lambda: [])()
    if not values:
        return None
    table, firsts = {}, set()
    for v in values:
        table.setdefault(v["key"], []).append((v["relation"], v["attribute"], v["count"]))
        firsts.add(v["key"].split()[0])
    folded = _folded(question)
    words = list(WORD.finditer(folded))
    best = None
    for i in range(len(words)):
        for j in range(i, min(len(words), i + MAX_FILTER_WORDS)):
            if j > i and folded[words[j - 1].end():words[j].start()].strip():
                break  # dấu câu giữa hai từ: cụm không đi qua
            start, end = words[i].start(), words[j].end()
            if start < entity_end and end > entity_start:
                continue
            if rule_switch.enabled("nl_flt_relation_cue") and _norm(question[start:end]) in RELATION_CUES:
                continue
            key = " ".join(w.group() for w in words[i:j + 1])
            if key in table:
                score = (j - i + 1, -start)
                if best is None or score > best[0]:
                    best = (score, i, start, end, key)
    if best is None:
        return None
    _, i, start, end, key = best
    text = question[start:end]
    if i > 0 and not folded[words[i - 1].end():start].strip():  # từ đứng liền trước cụm
        previous = words[i - 1].group()
        if rule_switch.enabled("nl_flt_former_holder") and previous in FORMER_WORDS:
            raise OutOfScope(f'câu hỏi nói chức vụ đã thôi ("{question[words[i - 1].start():end]}"); '
                             "graph chưa lọc theo thời gian (start_date, end_date)")
        if rule_switch.enabled("nl_flt_prefix_guard") and previous in firsts and len(previous) >= 3:
            raise ParseError(f'graph không có giá trị "{question[words[i - 1].start():end]}" (chỉ có "{text}" và các giá trị '
                             "bắt đầu bằng nó); không lọc theo cụm ngắn hơn vì sẽ trả lời sai nghĩa")
    options = sorted(table[key], key=lambda o: -o[2])
    return {"start": start, "end": end, "text": text, "key": key, "options": options}


def check_former_holder(question, plan):
    """Câu nói chức vụ đã thôi ("cựu chủ tịch", "nguyên giám đốc") mà kế hoạch lọc theo đúng chức vụ đó: dừng, vì graph chưa
    phân biệt theo thời gian và kết quả sẽ là người đang giữ chức. Mọi bộ phân tích đều qua đây, không riêng luật, để LLM
    bỏ sót chữ "cựu" không biến thành câu trả lời sai. Ném OutOfScope (auto không quay sang bộ phân tích khác)."""
    if not rule_switch.enabled("nl_flt_former_holder"):
        return plan
    folded = _folded(question)
    for f in plan.filters or []:
        wanted = _folded(f["value"]).strip()
        pos = folded.find(wanted) if wanted else -1
        while pos >= 0:
            before = list(WORD.finditer(folded[:pos]))
            if before and not folded[before[-1].end():pos].strip() and before[-1].group() in FORMER_WORDS:
                raise OutOfScope(f'câu hỏi nói chức vụ đã thôi ("{question[before[-1].start():pos + len(wanted)]}"); '
                                 "graph chưa lọc theo thời gian (start_date, end_date)")
            pos = folded.find(wanted, pos + 1)
    return plan


def reconcile_filters(question, plan, index, ontology):
    """Kế hoạch của LLM với bộ lọc lấy từ cụm chức vụ có trong câu hỏi và trong dữ liệu (cùng bộ tìm của luật).

    LLM giỏi chọn thực thể và chuỗi quan hệ nhưng hay bỏ sót trường filter ("Ai là hậu vệ của X?" ra chuỗi đúng mà không lọc,
    trả cả đội), hoặc chép sai giá trị ("phó chủ tịch" thành "phó tổng giám đốc", "huấn luyện viên trưởng" thành "huấn luyện
    viên"). Cụm chức vụ là chữ có sẵn trong câu và trong dữ liệu nên không cần LLM đoán: nếu câu có cụm đó và một bước của chuỗi
    mang giá trị đó thì bộ lọc là của luật. Không có cụm nào, hoặc không bước nào khớp quan hệ, thì giữ nguyên kế hoạch của LLM.
    Trả plan (có thể đã sửa filters, ghi chú nói rõ). Câu nói chức vụ đã thôi ("cựu chủ tịch") ném OutOfScope như luật.
    """
    if not rule_switch.enabled("nl_flt_reconcile") or plan.intent != "relation" or not plan.chain:
        return plan
    entity = _folded(plan.entity or "").strip()
    pos = _folded(question).find(entity) if entity else -1
    span = (pos, pos + len(entity)) if pos >= 0 else (0, 0)
    try:
        hit = _find_filter(question, span[0], span[1], index)
    except OutOfScope:
        raise
    except ParseError:
        return plan
    found = _filter_for_chain(plan.chain, hit, ontology) if hit else None
    if not found:
        return plan
    same = [(f["step"], f["attribute"], edgefilter.key(f["value"])) for f in plan.filters] == \
           [(f["step"], f["attribute"], edgefilter.key(f["value"])) for f in found]
    if not same:
        plan.notes.append(f'bộ lọc {edgefilter.label(found[0]["attribute"], plan.chain[found[0]["step"]].lstrip("^"))} '
                          f'"{found[0]["value"]}" lấy theo cụm có trong câu hỏi và trong dữ liệu'
                          + (f' (LLM đề xuất "{plan.filters[0]["value"]}")' if plan.filters else " (LLM bỏ sót)"))
        plan.filters = found
    return plan


def _filter_chains(hit, ontology, start_types):
    """[(chuỗi, bộ lọc)] suy từ cụm lọc khi câu không có từ chỉ quan hệ nào: quan hệ mang giá trị đó, chiều theo loại node
    của thực thể (là đích thì đi ngược). Nhiều quan hệ cùng có giá trị ("huấn luyện viên": works_for, plays_for) thì
    xếp theo số cạnh, cái đầu là kế hoạch chính, các cái sau là phương án khác."""
    out = []
    for relation, attribute, _ in hit["options"]:
        rel = ontology.relations[relation]
        for step, ends in ((relation, rel["source"]["types"]), ("^" + relation, rel["target"]["types"])):
            if set(ends) & set(start_types):
                out.append(([step], [{"step": 0, "attribute": attribute, "value": hit["text"]}]))
                break
    return out


def _filter_for_chain(chain, hit, ontology):
    """Bộ lọc áp vào chuỗi đã có: bước cuối mà quan hệ mang giá trị đó. None nếu không bước nào hợp."""
    allowed = {(relation, attribute) for relation, attribute, _ in hit["options"]}
    for i in range(len(chain) - 1, -1, -1):
        name = chain[i].lstrip("^")
        for relation, attribute, _ in hit["options"]:
            if relation == name and (relation, attribute) in allowed:
                return [{"step": i, "attribute": attribute, "value": hit["text"]}]
    return None


# Dấu hiệu câu thật sự nêu hai thực thể: nối trực tiếp hai tên, hoặc câu so sánh / hỏi quan hệ giữa hai bên.
COORDINATOR = re.compile(r"^(?:và|va|với|voi|hay|hoặc|hoac|cùng|cung|&|,|so với|so voi)$")
PAIR_MARKER = r"so sánh|so với|giữa|quan hệ gì|quen nhau|có quen|liên quan gì"
FILLER = vn_nlp.NLP["filler"]
FILLER_FOLDED = frozenset(resolve.fold(w) for w in FILLER)


def _second_entity(question, rest, start, end, index, candidates):
    """Cụm tên của thực thể THỨ HAI trong câu, hoặc None.

    Data thật có người tên "Thành", "Viên", "Duyên", "Năm", "Truyền", "Làm": một chữ thường tình cờ trùng tên KHÔNG đủ. Cần một
    trong: hai tên nối trực tiếp ("A và B"); câu so sánh/hỏi giữa hai bên; tên viết hoa kiểu tên riêng; hoặc (câu gõ toàn chữ
    thường) cụm từ hai âm tiết trở lên không có hư từ và không phải từ ghép thông dụng."""
    other = find_entity_span(rest, index, levels=("exact", "clean"))
    folded_only = False
    if not other and rule_switch.enabled("nl_second_entity_folded_fallback") and vn_nlp.is_unaccented(question, ((start, end),)):
        # người gõ không dấu thì tên thứ hai cũng không dấu; mức bỏ dấu rộng nên chỉ nhận khi có bằng chứng nối hai tên
        other = find_entity_span(rest, index)
        folded_only = True
    if not other:
        return None
    o_start, o_end, o_text = other[0], other[1], other[2]
    words = WORD.findall(o_text)
    if all(_folded(w) in STOP_FOLDED for w in words):
        return None  # "những", "nào", "sự kiện": từ hỏi thông thường tình cờ trùng tên một người trong data thật
    if not {c["node_id"] for c in other[3]}.isdisjoint(c["node_id"] for c in candidates):
        return None
    if not rule_switch.enabled("nl_second_entity_evidence"):
        return other
    low = _norm(question)
    gap = low[end:o_start] if o_start >= end else low[o_end:start]
    coordinated = bool(COORDINATOR.match(" ".join(gap.split())))
    marked = _has_term(PAIR_MARKER, question) is not None
    first_word = next(WORD.finditer(question), None)
    proper = all(w[:1].isupper() or w.isdigit() for w in words) and (
        len(words) > 1 or (o_start > first_word.start() and _norm(words[0]) not in FILLER))
    lowercase_name = (question == question.lower() and len(words) > 1 and " ".join(words) not in vn_nlp.PHRASES
                      and not any(w in FILLER or w in FILLER_FOLDED for w in words))
    if folded_only:
        return other if len(words) > 1 and (coordinated or marked) else None
    return other if coordinated or marked or proper or lowercase_name else None


# Âm tiết không dấu mà luật không được tự tin (đọc sai là đảo nghĩa).
RISKY_SYLLABLES = frozenset({"thay", "ba", "ban", "vo", "nam", "ma"})
PREPOSITIONS = r"của|dưới|bởi|do"


def _risks(question, start, end, spans, negated, merged, segments):
    """Các lý do kế hoạch của luật chưa đủ chắc để auto dùng mà không hỏi LLM. Rỗng = chắc."""
    accented = _accented(question, start, end)
    low = _norm(question)
    masked = _mask(low, [(start, end)])
    risks = []
    hit = ([a["token"] for a in vn_nlp.ambiguous_tokens(question, ((start, end),)) if a["token"] in RISKY_SYLLABLES]
           if rule_switch.enabled("nl_risk_ambiguous_syllables") else [])
    if hit:
        risks.append(f'gõ không dấu với âm tiết nhiều nghĩa: {", ".join(dict.fromkeys(hit))}')
    if rule_switch.enabled("nl_risk_negated") and negated:
        risks.append("có phủ định")
    passive = next(_find_terms(vn_nlp.NLP["passive"], masked, accented), None) is not None
    # giới từ nằm TRONG cụm quan hệ đã nhận ("cấp dưới", "dưới quyền") không tính là lồng nhau
    nested = len(list(_find_terms(PREPOSITIONS, _mask(masked, spans), accented))) >= 3
    nominal = next(_find_terms(r"sự \w+(?: \w+)? của", low, accented), None) is not None
    if rule_switch.enabled("nl_risk_passive_nested") and (nominal or nested or (passive and (len(segments) > 1 or merged))):
        risks.append("bị động hoặc giới từ lồng nhau")
    known = FILLER | vn_nlp.NLP["answer_nouns"]  # "thủ vai những NHÂN VẬT nào": danh từ chỉ loại đáp án
    known = known if accented else known | {resolve.fold(w) for w in known}
    left = ([m.group() for m in WORD.finditer(_mask(low, [(start, end), *spans]))
             if m.group() not in known and len(m.group()) > 1 and not m.group().isdigit()]
            if rule_switch.enabled("nl_risk_unused_words") else [])
    if left:
        risks.append(f'còn từ chưa dùng: {", ".join(left)}')
    return risks


def _unresolved(question, start, end):
    """Lời nhắc khi câu không dấu có âm tiết không đọc được nghĩa."""
    words = [a["token"] for a in vn_nlp.ambiguous_tokens(question, ((start, end),)) if a["reading"] is None]
    return f' (từ không dấu "{", ".join(dict.fromkeys(words))}" có nhiều nghĩa: gõ có dấu)' if words else ""


def _typed_candidates(index, text, start_types, segments, ontology):
    """Tên gõ KHÔNG DẤU khớp đúng chữ chỉ với node sai loại ("phong nha" = địa danh Phong Nha) mà câu hỏi cần loại khác: ứng
    viên đúng loại ở mức bỏ dấu ("Phong Nhã", người). Không đổi khi người dùng gõ có dấu, hay đã có ứng viên đúng loại."""
    if not rule_switch.enabled("nl_ent_typed_candidates") or not segments or vn_nlp.has_diacritics(text):
        return None
    wanted = set()
    for segment in segments:
        for option in segment.options:
            if option:
                try:
                    wanted |= set(query.position_types(option, ontology)[0])
                except ValueError:
                    pass
    if not wanted or wanted & start_types:
        return None
    return index.find(text, wanted) or None


def _marked(question, parts):
    """Đoạn luật đã nhận ra, theo thứ tự trong câu (Plan.spans). parts: (start, end, kind); đoạn trùng chỗ chỉ giữ một."""
    out, taken = [], set()
    for start, end, kind in sorted(p for p in parts if p and p[1] > p[0]):
        if (start, end) not in taken:
            taken.add((start, end))
            out.append({"start": start, "end": end, "kind": kind, "text": question[start:end]})
    return out


def _term_span(pattern, question, spans, accented):
    """(start, end) của chỗ khớp đầu tiên của mẫu trong câu, bỏ qua các đoạn spans; None nếu không có."""
    found = next(iter(_find_terms(pattern, _norm(_mask(question, spans)), accented)), None)
    return found.span() if found else None


def _attribute_span(question, key, spans, accented):
    pattern = next((p for k, _, p, _ in ATTRIBUTES if k == key), None)
    return _term_span(pattern, question, spans, accented) if pattern else None


def rule_parse(question, index, ontology):
    question = unicodedata.normalize("NFC", question.strip())
    notes = []
    has_gender = bool(getattr(index, "has_gender", lambda: False)())
    relation_words = [(s.start, s.end) for s in _segments(question, 0, 0, ontology, has_gender)]
    hit = find_entity_span(question, index, avoid=relation_words + (_question_tail_spans(question) if rule_switch.enabled("nl_ent_avoid_question_tail") else []))
    if hit is None and rule_switch.enabled("nl_ent_partial_fallback"):
        hit = _partial_entity(question, _mask(question, relation_words), index)
        if hit:
            notes.append(f'không có tên nào khớp đúng; tìm theo từng từ "{hit[2]}"')
    if hit is None:
        raise ParseError("không tìm thấy thực thể nào của graph trong câu hỏi")
    start, end, text, candidates = hit
    start = _after_role_noun(question, start, end)
    text = question[start:end]
    flt = _find_filter(question, start, end, index)
    if rule_switch.enabled("nl_flt_require_exact_entity") and flt and notes:
        # Lọc theo chức vụ cần một node xuất phát chắc chắn: "chủ tịch nước của Việt Nam" không được trả về chủ tịch của
        # đội tuyển hay hội nào đó có chữ "Việt Nam" trong tên.
        raise ParseError(f'"{flt["text"]}" cần một thực thể xác định, nhưng "{text}" không khớp đúng tên node nào')
    filter_span = [(flt["start"], flt["end"])] if (flt and rule_switch.enabled("nl_rel_avoid_filter_span")) else []
    accented = _accented(question, start, end)
    raw_segments = _segments(question, start, end, ontology, has_gender, filter_span)
    raw_segments, negated = _drop_negated(raw_segments, question, accented, (start, end))
    raw_segments, merged = _dedupe_coreferent(raw_segments, question)
    segments = _merge_alternatives(raw_segments, question)
    # Chuỗi quan hệ chỉ đi từ một node. Câu nêu thêm một thực thể khác ("so sánh FPT và Vingroup", "A và B có quen
    # nhau không") mà bỏ qua nó thì trả lời lệch ý: báo lỗi để auto hỏi LLM hoặc từ chối.
    spans = [(start, end), *((s.start, s.end) for s in [*segments, *negated, *merged]),
             *([(flt["start"], flt["end"])] if flt else [])]
    rest = _mask(question, [*spans, *(_phrase_spans(question) if rule_switch.enabled("nl_second_entity_phrase_mask") else [])])
    other = _second_entity(question, rest, start, end, index, candidates) if rule_switch.enabled("nl_second_entity_check") else None
    if other:
        raise ParseError(f'câu hỏi nêu từ hai thực thể ("{text}" và "{other[2]}"); chuỗi quan hệ chỉ đi từ một node')
    before = sorted((s for s in segments if s.end <= start), key=lambda s: start - s.end)
    after = sorted((s for s in segments if s.start >= end), key=lambda s: s.start - end)
    # "công ty mà X làm việc": mệnh đề quan hệ, động từ sau tên áp trước rồi mới tới danh từ đứng trước chữ "mà".
    relative = rule_switch.enabled("nl_rel_relative_clause_order") and re.search(r"(?<!\w)mà\s*$", _norm(question[:start]))
    ordered = after + before if relative else before + after
    start_types = {c["node_type"] for c in candidates}
    wider = _typed_candidates(index, text, start_types, ordered, ontology)
    if wider:
        candidates, start_types = wider, {c["node_type"] for c in wider}
        notes.append(f'"{text}" khớp đúng chữ chỉ với node sai loại cho quan hệ được hỏi; dùng node cùng chữ bỏ dấu đúng loại')

    def risks():
        phrase = _phrase_spans(question)
        return _risks(question, start, end, [*spans[1:], *phrase], negated, merged, segments)

    if not ordered and flt and rule_switch.enabled("nl_flt_infer_chain"):
        chains = _filter_chains(flt, ontology, start_types)
        if not chains:
            raise ParseError(f'"{flt["text"]}" là giá trị của quan hệ {", ".join(sorted({o[0] for o in flt["options"]}))}, '
                             f'nhưng thực thể là {", ".join(sorted(start_types))}')
        (chain, filters), others = chains[0], chains[1:]
        shown = _attribute(_mask(question, [(start, end), (flt["start"], flt["end"])]), accented) if rule_switch.enabled("nl_rel_shown_attribute") else None
        shown_span = (_attribute_span(question, shown[0], [(start, end), (flt["start"], flt["end"])], accented)
                      if shown else None)
        return Plan(text, chain, "rules", candidates=candidates, notes=notes, filters=filters, risks=risks(),
                    spans=_marked(question, [(start, end, "entity"), (flt["start"], flt["end"], "filter"),
                                             shown_span and (*shown_span, "attribute")]),
                    alternatives=[{"chain": c, "filters": f} for c, f in others], attribute=shown[0] if shown else None,
                    explanation=f'"{flt["text"]}" → {edgefilter.label(filters[0]["attribute"], chain[0].lstrip("^"))} trên cạnh {chain[0]}'
                                + (f"; hiển thị {shown[1]} của kết quả" if shown else ""))
    if not ordered:
        if rule_switch.enabled("nl_rel_vague_unsupported_kin"):
            vague = _has_term(VAGUE_KIN, question, accented)
            if vague and any(r in ontology.relations for r in ("parent_of", "sibling_of", "relative_of")):
                raise ParseError(f'"{question[vague.start():vague.end()]}" gồm nhiều quan hệ họ hàng riêng (cha mẹ, con, vợ chồng, anh chị em ruột, '
                                 "họ hàng): hỏi từng quan hệ một, ví dụ con của X, vợ của X")
            kin = _accent_pattern(rf"({social.UNSUPPORTED_KIN})\s+của\s*$").search(_norm(question[:start]))
            if kin and any(r in ontology.relations for r in ("parent_of", "sibling_of", "relative_of")):
                raise ParseError(f'"{question[kin.start(1):kin.end(1)]} của ..." chưa rõ là quan hệ nào trong graph (cha mẹ, con, vợ chồng, '
                                 "anh chị em ruột, họ hàng): hỏi cụ thể hơn, ví dụ ông nội, bà ngoại, con trai")
        attribute = _attribute(_mask(question, [(start, end)]), accented)
        if attribute:
            asked = _attribute_span(question, attribute[0], [(start, end)], accented)
            return Plan(text, [], "rules", candidates=candidates, notes=notes, intent="attribute", risks=risks(),
                        spans=_marked(question, [(start, end, "entity"), asked and (*asked, "attribute")]),
                        attribute=attribute[0], explanation=f"hỏi {attribute[1]} của thực thể")
        unclear = _unresolved(question, start, end) if rule_switch.enabled("nl_risk_unresolved_blocks_overview") else ""
        if not unclear and _is_overview(question, start, end) and not _stray_overview(question, start, end):
            asked = _term_span(OVERVIEW, question, [(start, end)], None)
            return Plan(text, [], "rules", candidates=candidates, notes=notes, intent="overview", risks=risks(),
                        spans=_marked(question, [(start, end, "entity"), asked and (*asked, "overview")]),
                        explanation="hỏi chung về thực thể: xem các quan hệ quanh nó")
        raise ParseError("không nhận ra câu hỏi cần quan hệ nào hay thuộc tính nào của thực thể" + unclear)
    last_error, valid, used = None, [], []
    for picks in itertools.islice(itertools.product(*(range(len(s.options)) for s in ordered)), 256):
        combo = [s.options[i] for s, i in zip(ordered, picks)]
        chain = [step for option in combo for step in option]
        if not chain:  # mọi cụm đều là option bỏ qua: không còn quan hệ nào
            continue
        last_error = check_chain(chain, ontology, start_types)
        node_filters, offset = [], 0
        for s, i, option in zip(ordered, picks, combo):  # bước của bộ lọc node đếm từ đầu cụm: dời về đầu chuỗi
            node_filters += [{**f, "step": f["step"] + offset} for f in s.filters_of(i)]
            offset += len(option)
        filters = []
        if last_error is None and flt:
            filters = _filter_for_chain(chain, flt, ontology)
            if filters is None and rule_switch.enabled("nl_flt_type_noun") and _type_noun(flt["text"]):
                # "Những diễn viên nào hóa thân thành X": danh từ chỉ loại đáp án; quan hệ được hỏi không mang giá trị đó
                # nên nó không phải bộ lọc. Chức vụ khác không khớp bước nào thì vẫn báo lỗi (không đoán).
                filters = []
            if filters is None:
                last_error = f'không có bước nào của chuỗi mang giá trị "{flt["text"]}"'
        if last_error is None and (chain, node_filters) not in [(c[0], c[4]) for c in valid]:
            explanation = "; ".join(f'"{s.text}" → {", ".join(o) or "(chức danh, bỏ qua)"}'
                                    for s, o in zip(ordered, combo))
            if filters:
                step = filters[0]["step"]
                explanation += (f'; "{flt["text"]}" → {edgefilter.label(filters[0]["attribute"], chain[step].lstrip("^"))} '
                                f'ở bước {step + 1}')
            for f in node_filters:
                explanation += f'; {query.NODE_FILTER_ATTRIBUTES[f["attribute"]]} "{f["value"]}" ở bước {f["step"] + 1}'
            valid.append((chain, explanation, sum(1 for o in combo if not o), filters, node_filters))
            used.append([(s.start, s.end, "relation") for s, o in zip(ordered, combo) if o]
                        + ([(flt["start"], flt["end"], "filter")] if filters else []))
    if not valid:
        raise ParseError(f"cụm từ quan hệ trong câu không ghép được thành chuỗi hợp lệ: {last_error}")
    # Phương án khác chỉ tính khi khác tên quan hệ ("thuộc": subsidiary_of / part_of), không tính đảo chiều, và không
    # tính cách đọc bỏ thêm một cụm: "cầu thủ Sông Lam Nghệ An làm việc ở đâu" không được rơi về "ai làm việc ở Sông Lam
    # Nghệ An" khi cách đọc đúng cho kết quả rỗng.
    (chain, explanation, dropped, filters, node_filters) = valid[0]
    names = [s.lstrip("^") for s in chain]
    others = ([(c, f, nf) for c, _, d, f, nf in valid[1:] if d <= dropped and [s.lstrip("^") for s in c] != names][:2]
              if rule_switch.enabled("nl_rel_alt_filter") else [(c, f, nf) for c, _, _, f, nf in valid[1:3]])
    # phương án khác của câu có bộ lọc cũng phải mang bộ lọc của chính nó
    others = [{"chain": c, "filters": f, "node_filters": nf} for c, f, nf in others] if filters or node_filters or any(
        f or nf for _, f, nf in others) else [c for c, _, _ in others]
    notes += [n for s in ordered for n in s.notes if n not in notes]
    unused = ([m.group() for m in WORD.finditer(_mask(question, spans)) if _folded(m.group()) in HINT_WORDS]
              if rule_switch.enabled("nl_risk_unused_words") else [])
    # "tuổi của chủ tịch X": chuỗi tìm ra người, thuộc tính hiện trên từng người. Bỏ tên thực thể và cụm chức vụ trước khi tìm:
    # "Nhà hát Cải lương" không được thành thuộc tính "lương".
    shown = _attribute(_mask(question, spans), accented) if rule_switch.enabled("nl_rel_shown_attribute") else None
    shown_span = _attribute_span(question, shown[0], spans, accented) if shown else None
    if shown:
        explanation += f"; hiển thị {shown[1]} của kết quả"
    return Plan(text, chain, "rules", candidates=candidates, explanation=explanation, notes=notes,
                spans=_marked(question, [(start, end, "entity"), *used[0], shown_span and (*shown_span, "attribute")]),
                alternatives=others, unused=unused, filters=filters, node_filters=node_filters,
                attribute=shown[0] if shown else None,
                risks=([f'chưa dùng từ "{", ".join(unused)}"'] if unused else []) + risks())


# ---------------------------------------------------------------------------------------------------
# Bộ phân tích bằng LLM

SYSTEM = """Bạn chuyển câu hỏi tiếng Việt thành kế hoạch truy vấn trên knowledge graph.
Không viết Cypher. Chỉ trả về một object JSON:
{"intent": "relation" | "overview" | "attribute" | "out_of_scope",
 "entity": "<tên thực thể xuất phát, chép đúng như trong câu; rỗng nếu out_of_scope>",
 "entity_type": "<một loại node trong danh sách hoặc null>",
 "chain": ["<quan hệ>", ...],
 "filter": null | {"attribute": "role" | "position", "value": "<cụm chức vụ, thành tích hoặc vị trí, chép đúng như trong câu>"},
 "gender": null | [{"step": <số bước đếm từ 1>, "value": "nam" | "nữ"}],
 "attribute": "<thuộc tính được hỏi: với intent attribute là của thực thể; với intent relation là thuộc tính cần hiện cho mỗi kết quả, ví dụ \"tuổi của chủ tịch X\"; không hỏi thì null>",
 "explanation": "<một câu ngắn>"}

Ý định:
- relation: câu hỏi cần đi qua một hoặc nhiều quan hệ trong danh sách. chain KHÔNG được rỗng.
- overview: chỉ hỏi chung về thực thể ("X là ai?", "thông tin về X"). chain rỗng.
- attribute: hỏi một thuộc tính của thực thể, không phải quan hệ (sinh năm nào, doanh thu, địa chỉ). chain rỗng.
- out_of_scope: câu hỏi không nói về thực thể và quan hệ trong graph (thời tiết, tin tức, kiến thức chung).

Cách đặt chain:
- Thực thể xuất phát là người hoặc tổ chức có tên riêng trong câu; câu hỏi đi từ nó tới đáp án.
- Quan hệ "nguồn -> đích" đi được hai chiều: xuôi (viết đúng tên) từ nguồn tới đích; ngược (thêm "^" trước tên) từ đích về nguồn.
- Chọn chiều theo vai của thực thể xuất phát: nó là NGUỒN của quan hệ thì đi xuôi, là ĐÍCH thì đi ngược.
  Ví dụ works_for là Person -> Company|Organization|School. "Người A làm việc ở đâu?": A là người (nguồn) nên đi xuôi,
  chain ["works_for"]. "Ai làm việc tại công ty C?": C là đích nên đi ngược, chain ["^works_for"].
- Loại node cuối bước trước phải là loại nguồn của bước sau (sau khi tính chiều).
- "đồng nghiệp" = works_for, ^works_for; "đồng đội" = plays_for, ^plays_for; "học cùng trường" = studied_at, ^studied_at.
- Không có quan hệ nào phù hợp thì KHÔNG để chain rỗng với intent relation: dùng overview, attribute hoặc out_of_scope.

Bộ lọc (filter): một số quan hệ mang thuộc tính trên từng cạnh (danh sách quan hệ ghi "lọc được theo"). Câu hỏi giới hạn theo
chức vụ ("chủ tịch", "giám đốc"), thành tích ("huy chương vàng") hoặc vị trí ("thủ môn") thì đặt filter, còn chain vẫn là quan hệ
mang thuộc tính đó. KHÔNG biến chức vụ thành quan hệ khác: chủ tịch của công ty là "^works_for" kèm role "chủ tịch", không phải
"owns". value chép đúng cụm trong câu (không thêm "tập đoàn", "công ty"); không có giới hạn như vậy thì filter là null.

Giới tính (gender): node người có thể mang giới tính "nam" hoặc "nữ". Câu hỏi nói rõ giới tính của người cần tìm ở một bước (con trai,
con gái, vợ, chồng, mẹ, cha, bạn gái, anh trai, chị gái...) thì chọn quan hệ có chiều đúng và đặt gender với step là bước cho ra người đó
(ông nội = cha của cha: hai bước, cả hai "nam"; bà ngoại = mẹ của mẹ: hai bước, cả hai "nữ"). "X là con trai của ai?" hỏi CHA MẸ của X:
giới tính của X là điều đã biết, KHÔNG đặt gender. Câu không nói giới tính thì gender là null.
Từ chỉ người nào có giới tính cũng phải đặt gender, kể cả cha, bố, mẹ, má, anh, chị, em ruột (cha/bố/anh/em trai = "nam", mẹ/má/chị/em gái = "nữ"):
"cha của X" là chain ["^parent_of"] KÈM gender nam, không phải chain trần.

Ví dụ:
"Ai làm việc tại công ty A?" -> {"intent": "relation", "entity": "công ty A", "entity_type": "Company", "chain": ["^works_for"], "explanation": "A là đích của works_for"}
"B làm việc ở đâu?" -> {"intent": "relation", "entity": "B", "entity_type": "Person", "chain": ["works_for"], "explanation": "B là người, nguồn của works_for"}
"B học cùng trường với những ai?" -> {"intent": "relation", "entity": "B", "entity_type": "Person", "chain": ["studied_at", "^studied_at"], "explanation": "trường của B rồi người học trường đó"}
"Những người làm ở công ty con của C?" -> {"intent": "relation", "entity": "C", "entity_type": "Company", "chain": ["^subsidiary_of", "^works_for"], "explanation": "công ty con của C rồi người làm ở đó"}
"Ai là chủ tịch của công ty A?" -> {"intent": "relation", "entity": "A", "entity_type": "Company", "chain": ["^works_for"], "filter": {"attribute": "role", "value": "chủ tịch"}, "explanation": "người làm việc ở A, giữ chức vụ chủ tịch"}
"Bố của B là ai?" -> {"intent": "relation", "entity": "B", "entity_type": "Person", "chain": ["^parent_of"], "gender": [{"step": 1, "value": "nam"}], "explanation": "cha mẹ của B, chỉ lấy người nam"}
"Danh sách con gái của B" -> {"intent": "relation", "entity": "B", "entity_type": "Person", "chain": ["parent_of"], "gender": [{"step": 1, "value": "nữ"}], "explanation": "con của B, chỉ lấy người nữ"}
"Chị ruột của B là ai?" -> {"intent": "relation", "entity": "B", "entity_type": "Person", "chain": ["sibling_of"], "gender": [{"step": 1, "value": "nữ"}], "explanation": "anh chị em ruột của B, chỉ lấy người nữ"}
"B là ai?" -> {"intent": "overview", "entity": "B", "entity_type": null, "chain": [], "explanation": "hỏi chung về B"}
"B sinh năm nào?" -> {"intent": "attribute", "entity": "B", "entity_type": "Person", "chain": [], "attribute": "birth", "explanation": "hỏi năm sinh"}
"B bao nhiêu tuổi?" -> {"intent": "attribute", "entity": "B", "entity_type": "Person", "chain": [], "attribute": "age", "explanation": "hỏi tuổi"}
"Tuổi của chủ tịch công ty A?" -> {"intent": "relation", "entity": "A", "entity_type": "Company", "chain": ["^works_for"], "filter": {"attribute": "role", "value": "chủ tịch"}, "attribute": "age", "explanation": "người giữ chức chủ tịch ở A, hiện tuổi của họ"}
"Hôm nay trời có mưa không?" -> {"intent": "out_of_scope", "entity": "", "entity_type": null, "chain": [], "explanation": "không liên quan tới graph"}
"""


HINT_VALUES = 8   # số giá trị thường gặp nêu trong prompt cho mỗi (quan hệ, thuộc tính) lọc được


def filter_hints(index):
    """{(quan hệ, thuộc tính): [giá trị thường gặp nhất trong database]}: để LLM biết "huấn luyện viên" là giá trị của vị trí
    trên plays_for, "thủ môn" cũng vậy, và nói đúng cách viết dữ liệu dùng. Lấy từ cạnh thật, không viết tay."""
    values = getattr(index, "filter_values", lambda: [])() if index is not None else []
    grouped = {}
    for v in values:
        grouped.setdefault((v["relation"], v["attribute"]), []).append(v)
    return {k: [(x["value"] if x["value"].isupper() else x["value"].lower()) for x in
                sorted(vs, key=lambda x: (-x["count"], x["key"]))[:HINT_VALUES]] for k, vs in grouped.items()}


def filter_phrase(name, ontology, hints=None):
    """"role (chức vụ; giá trị thường gặp: ...)" cho các thuộc tính lọc được của một quan hệ, rỗng nếu không có."""
    parts = []
    for a in edgefilter.relation_attributes(name, ontology):
        common = (hints or {}).get((name, a))
        parts.append(f"{a} ({edgefilter.label(a, name)}" + (f"; giá trị thường gặp: {', '.join(common)}" if common else "") + ")")
    return ", ".join(parts)


def ontology_prompt(ontology, hints=None):
    lines = ["Loại node: " + ", ".join(sorted(ontology.node_types)), "Quan hệ (nguồn -> đích):"]
    for name, rel in sorted(ontology.relations.items()):
        meaning = RELATION_LABELS.get(name, (rel.get("meaning") or "",))[0] or rel.get("meaning") or ""
        sym = " (đối xứng)" if semantic.is_symmetric(name, ontology) else ""
        filterable = filter_phrase(name, ontology, hints)
        lines.append(f"- {name}: {'|'.join(rel['source']['types'])} -> {'|'.join(rel['target']['types'])}"
                     f"{sym}; nghĩa: {meaning}" + (f"; lọc được theo: {filterable}" if filterable else ""))
    return "\n".join(lines)


def _chain_field(data):
    """Cách giải mã mặc định: LLM viết thẳng chuỗi quan hệ ("^works_for") trong trường chain."""
    return [str(s).strip() for s in (data.get("chain") or []) if str(s).strip()], None


def _alt_chains_field(data):
    """Chuỗi dự phòng tùy chọn (alt_chains) khi câu hỏi có nhiều cách hiểu hợp lệ."""
    raw = data.get("alt_chains")
    if not isinstance(raw, list):
        return []
    out = []
    for item in raw[:3]:
        if isinstance(item, list):
            ch = [str(s).strip() for s in item if str(s).strip()]
            if ch:
                out.append(ch)
    return out


def filters_field(data, chain, ontology):
    """(bộ lọc, lỗi): đọc trường filter của LLM: {"attribute": "role", "value": "chủ tịch", "step": 1 (tùy chọn, đếm từ 1)}.

    Không nêu step thì áp vào bước cuối mà quan hệ có thuộc tính đó. Trả ([], None) khi không có filter.
    """
    raw = data.get("filter")
    if raw in (None, "", {}, []):
        return [], None
    if not chain:
        return [], "filter chỉ dùng với intent relation (chain không rỗng)"
    if not isinstance(raw, dict):
        return [], 'trường filter phải là null hoặc object {"attribute": ..., "value": ...}'
    attribute, value = raw.get("attribute"), raw.get("value")
    if not isinstance(value, str) or not edgefilter.key(value):
        return [], "filter.value phải là cụm chữ chép từ câu hỏi"
    step = raw.get("step")
    if step is not None and (isinstance(step, bool) or not isinstance(step, int)):
        return [], "filter.step phải là số nguyên đếm từ 1"
    if attribute in edgefilter.FILTER_ATTRIBUTES:
        index = query.default_filter_step(chain, attribute, ontology) if step is None else step - 1
        if index is None:
            return [], f"không có quan hệ nào trong chain mang thuộc tính {attribute} để lọc"
    else:
        # Thiếu hoặc viết sai tên thuộc tính: mỗi quan hệ lọc được chỉ có một thuộc tính lọc nên suy ra từ bước, không bắt
        # LLM nhớ tên. Bước cuối của chuỗi mang thuộc tính lọc nào thì lấy thuộc tính đó.
        index = step - 1 if step is not None else next(
            (i for i in range(len(chain) - 1, -1, -1)
             if edgefilter.relation_attributes(chain[i].lstrip("^"), ontology)), None)
        found = edgefilter.relation_attributes(chain[index].lstrip("^"), ontology) if index is not None and 0 <= index < len(chain) else []
        if len(found) != 1:
            return [], (f"filter.attribute phải là một trong: {', '.join(edgefilter.FILTER_ATTRIBUTES)}"
                        if index is None or not 0 <= index < len(chain) else
                        f"quan hệ ở bước {index + 1} không lọc được theo thuộc tính nào")
        attribute = found[0]
    filters = [{"step": index, "attribute": attribute, "value": value.strip()}]
    error = query.check_filters(chain, filters, ontology)
    return ([], error) if error else (filters, None)


GENDER_VALUES = {"nam": "nam", "nữ": "nữ", "nu": "nữ", "male": "nam", "female": "nữ", "m": "nam", "f": "nữ"}


def node_filters_field(data, chain):
    """(bộ lọc node, lỗi): đọc trường gender của LLM: [{"step": 1, "value": "nữ"}] (step đếm từ 1; thiếu thì lấy bước cuối).

    Chấp nhận cả một object đơn lẻ và các cách viết giới tính thường gặp (female, nu). Trả ([], None) khi không có.
    """
    raw = data.get("gender")
    if raw in (None, "", {}, []):
        return [], None
    if not chain:
        return [], "gender chỉ dùng với intent relation (chain không rỗng)"
    items = [raw] if isinstance(raw, (dict, str)) else raw
    if not isinstance(items, list):
        return [], 'trường gender phải là null hoặc danh sách [{"step": 1, "value": "nữ"}]'
    out = []
    for item in items:
        if isinstance(item, str):
            item = {"value": item}
        if not isinstance(item, dict):
            return [], 'mỗi phần tử của gender phải là {"step": số, "value": "nam" | "nữ"}'
        value = GENDER_VALUES.get(str(item.get("value", "")).strip().lower())
        if value is None:
            return [], 'gender.value phải là "nam" hoặc "nữ"'
        step = item.get("step")
        if step is not None and (isinstance(step, bool) or not isinstance(step, int)):
            return [], "gender.step phải là số nguyên đếm từ 1"
        out.append({"step": len(chain) - 1 if step is None else step - 1, "attribute": "gender", "value": value})
    error = query.check_node_filters(chain, out)
    return ([], error) if error else (out, None)


DYNAMIC_MAX = 4


_QUESTION_TAIL = re.compile(
    r"(?<!\w)(?:l[àa]\s+(?:nh[ữửu]ng\s+)?ai|l[àa]\s+ng[ườu][ờo]i\s+n[àa]o|l[àa]\s+g[ìi]|g[ồo]m\s+(?:nh[ữửu]ng\s+)?ai)(?!\w)",
    re.UNICODE,
)


def _question_tail_spans(question):
    """Đuôi câu hỏi ("là những ai", "là ai", "gồm những ai"): không cho nối dính vào tên riêng ở câu không dấu."""
    return [m.span() for m in _QUESTION_TAIL.finditer(_norm(question))]


def entity_hint(question, index, ontology=None):
    """(cụm tên trong câu, ứng viên) mà bộ tra tên tìm được, hoặc None: để LLM chép đúng tên (nhất là câu gõ không dấu).

    Tránh các cụm quan hệ (khi có ontology) và đuôi câu hỏi ("là những ai") để tên người trùng từ thường không che tên thật.
    """
    if index is None:
        return None
    avoid = list(_question_tail_spans(question))
    if ontology is not None:
        avoid += [(s.start, s.end) for s in _segments(question, 0, 0, ontology, False)]
    hit = find_entity_span(question, index, avoid=avoid)
    if not hit or all(_folded(w.group()) in STOP_FOLDED for w in WORD.finditer(hit[2])):
        return None
    return hit


def _has_filter_cue(question, hit, index):
    """Kiểm nhanh câu hỏi có cụm giá trị lọc (chức vụ/vị trí/thành tích) có trong DB không, không ném lỗi."""
    if index is None:
        return False
    span = (hit[0], hit[1]) if hit else (0, 0)
    try:
        return _find_filter(question, span[0], span[1], index) is not None
    except ParseError:
        return False


def dynamic_examples(question, ontology, span=None, k=DYNAMIC_MAX, resolved_types=None, has_edge_filter_cue=False,
                     selector="semantic"):
    """Chọn tối đa `k` ví dụ few-shot động bằng bộ chọn ViR² (src/graph/vir2.py).

    selector: "fixed" | "semantic" | "vir2" | "graph_vir2", hoặc một đối tượng vir2.ViR2Config.
    """
    config = selector if isinstance(selector, vir2.ViR2Config) else vir2.ViR2Config(mode=selector, k=k)
    selected = vir2.select_examples(
        question, ontology, span=span, resolved_types=resolved_types,
        has_edge_filter_cue=has_edge_filter_cue, config=config)
    out = []
    for ex in selected:
        # Graph gom công ty vào Organization (không có node Company): ví dụ phải nói đúng loại node đang có.
        if "Company" not in ontology.node_types and "Organization" in ontology.node_types and \
                "Company" in (ex.entity_type, ex.answer_type):
            swap = {"Company": "Organization"}
            ex = vir2.Example(**{**ex.__dict__, "entity_type": swap.get(ex.entity_type, ex.entity_type),
                                 "answer_type": swap.get(ex.answer_type, ex.answer_type)})
        if ex.chain:
            canon = tuple(canonical_chain(list(ex.chain), ontology))
            if canon != ex.chain:
                ex = vir2.Example(**{**ex.__dict__, "chain": canon})
        out.append(ex)
    return out


def render_llm_example(example):
    """Dựng dòng ví dụ theo định dạng JSON của chế độ `llm` (nhận vir2.Example hoặc tuple 4 phần tử kiểu cũ)."""
    if isinstance(example, vir2.Example):
        payload = {"intent": example.intent, "entity": example.entity, "entity_type": example.entity_type,
                   "chain": list(example.chain)}
        if example.filters:
            payload["filter"] = dict(example.filters[0])
        if example.genders:
            payload["gender"] = [{"step": s, "value": v} for s, v in example.genders]
        if example.attribute:
            payload["attribute"] = example.attribute
        payload["explanation"] = example.explanation
        return f'"{example.question}" -> {json.dumps(payload, ensure_ascii=False)}'
    text, chain, genders, why = example
    gender = (', "gender": [' + ", ".join(f'{{"step": {s}, "value": "{v}"}}' for s, v in genders) + "]") if genders else ""
    return (f'"{text}" -> {{"intent": "relation", "entity": "B", "entity_type": "Person", "chain": {json.dumps(chain)}'
            f'{gender}, "explanation": "{why}"}}')


def schema_view(question, index, ontology, subschema="off", embed=None):
    """(ontology dùng để dựng prompt, đoạn gợi ý) theo schema linking. Kế hoạch trả về vẫn kiểm bằng ontology đầy đủ.

    subschema: "off" (không gợi ý), "hints" (cả lược đồ, thêm gợi ý), "prune" (lược đồ con khi đủ chắc, thêm gợi ý).
    """
    if subschema not in schema_linker.SUBSCHEMA_MODES:
        raise ValueError(f"subschema không hợp lệ: {subschema!r} (chọn trong {', '.join(schema_linker.SUBSCHEMA_MODES)})")
    if subschema == "off":
        return ontology, ""
    hit = entity_hint(question, index, ontology)
    span = (hit[0], hit[1]) if hit else None
    linking = schema_linker.link(question, ontology, span, {c["node_type"] for c in hit[3]} if hit else None, embed)
    view = schema_linker.subontology(ontology, linking) if subschema == "prune" else ontology
    return view, schema_linker.hint_text(question, linking, view, span)


def question_context(question, index, ontology, render=render_llm_example, selector="semantic"):
    """Phần prompt riêng của từng câu: tên đã tra được trong graph và vài ví dụ chọn theo ViR² ("" nếu không có gì)."""
    lines = []
    hit = entity_hint(question, index, ontology)
    if hit:
        names = list(dict.fromkeys(c["name"] for c in hit[3]))[:3]
        types = sorted({c["node_type"] for c in hit[3]})
        lines.append(f'Tên riêng trong câu đã tra được trong graph: "{hit[2]}" (khớp node {", ".join(f"{n!r}" for n in names)}; '
                     f'loại {", ".join(types)}). Đặt entity đúng bằng "{hit[2]}", chép nguyên chữ trong câu.')
    resolved_types = {c["node_type"] for c in hit[3]} if hit else None
    examples = dynamic_examples(
        question, ontology, (hit[0], hit[1]) if hit else None,
        resolved_types=resolved_types, has_edge_filter_cue=_has_filter_cue(question, hit, index),
        selector=selector)
    rendered = [line for line in (render(e) for e in examples) if line]
    if rendered:
        lines.append("Ví dụ gần với câu này (B, A, C là tên thực thể giả; xét chiều và bộ lọc theo vai của thực thể):")
        lines += rendered
    return "\n".join(lines)


def _entity_from_question(question, entity, index):
    """LLM chép thừa chữ vào tên ("tập đoàn Vingroup" cho "Vingroup"): lấy cụm dài nhất trong câu có node khớp tên, nếu
    cụm đó nằm trong chuỗi LLM trả. Trả (cụm, ứng viên) hoặc None. Không nằm trong chuỗi LLM trả thì không đoán."""
    hit = find_entity_span(question, index)
    if hit and _folded(hit[2]) in _folded(entity):
        return hit[2], hit[3]
    return None


def llm_parse(question, client, ontology, index=None, system=None, context=None, decode=None, parser="llm", render=None,
              selector="semantic", subschema="off", view=None, hints=None):
    """Kế hoạch do LLM đề xuất, kiểm theo ontology và theo loại node thật của thực thể (tra trên index).

    Chuỗi rỗng chỉ hợp lệ với intent overview hoặc attribute; LLM không chắc thì phải nói out_of_scope chứ không
    được trả chuỗi rỗng cho câu hỏi quan hệ. Thiếu intent thì suy ra từ chain (tương thích bản cũ).

    system, context, decode, parser: để bộ phân tích khác (pick.py) dùng chung vòng kiểm tra và thử lại.
    decode(data) -> (chuỗi quan hệ, lỗi hoặc None) đổi câu trả lời của LLM thành chuỗi; mặc định đọc trường chain.
    render(ví dụ) -> dòng ví dụ theo định dạng trả lời của bộ phân tích (question_context).
    selector: chế độ chọn ví dụ ViR² ("fixed" | "semantic" | "vir2" | "graph_vir2" hoặc vir2.ViR2Config).
    """
    system = system or SYSTEM
    decode = decode or _chain_field
    if view is None:  # bộ gọi (pick) đã dựng prompt trên lược đồ con thì truyền view, hints của chính nó
        view, hints = schema_view(question, index, ontology, subschema)
    extra = question_context(question, index, view, render or render_llm_example, selector=selector)
    extra = "\n".join(part for part in (hints, extra) if part)
    # Thứ tự tối ưu cho OpenAI Prompt Caching: phần tĩnh (ontology/menu + ví dụ cố định) luôn đặt ĐẦU,
    # phần thay đổi theo từng câu (gợi ý schema linking + ví dụ động ViR² + câu hỏi) luôn đặt CUỐI.
    user = (f"{context or ontology_prompt(view, filter_hints(index))}\n\n" + (f"{extra}\n\n" if extra else "")
            + f"Câu hỏi: {question.strip()}")
    data = client.complete_json(system, user)
    for attempt in range(2):
        entity = (data.get("entity") or "").strip()
        chain, decode_error = decode(data)
        intent = data.get("intent") or ("relation" if chain else "overview")
        if intent == "out_of_scope":
            raise OutOfScope(data.get("explanation") or "câu hỏi ngoài phạm vi của graph")
        entity_type = data.get("entity_type")
        types = [entity_type] if entity_type in ontology.node_types else None
        error = None if entity else "thiếu entity"
        if error is None and decode_error:
            error = decode_error
        elif error is None and intent not in ("relation", "overview", "attribute"):
            error = f"intent {intent!r} không hợp lệ"
        elif error is None and intent == "relation" and not chain:
            error = "intent relation cần chain không rỗng; không có quan hệ phù hợp thì dùng overview, attribute hoặc out_of_scope"
        elif error is None and intent != "relation" and chain:
            error = f"intent {intent} thì chain phải rỗng"
        candidates = None
        if error is None and index is not None:
            candidates = resolve.resolve(index, entity, set(types or []) or None)[1] or \
                resolve.resolve(index, entity)[1]
            if not candidates:
                fixed = _entity_from_question(question, entity, index)
                if fixed:
                    entity, candidates = fixed
            if not candidates:
                error = f'không có node nào tên "{entity}"; chép đúng tên riêng như trong câu hỏi'
        start_types = {c["node_type"] for c in candidates} if candidates else types
        error = error or check_chain(chain, ontology, start_types)
        filters, node_filters, notes = [], [], []
        if error is None:
            chain = canonical_chain(chain, ontology)
            filters, error = filters_field(data, chain, ontology)
        if error is None:
            node_filters, error = node_filters_field(data, chain)
        if error is None and node_filters and index is not None and not getattr(index, "has_gender", lambda: True)():
            node_filters = []  # database không có giới tính: lọc sẽ loại hết, nên bỏ và nói rõ
            notes.append("graph chưa ghi giới tính của node nên không lọc theo giới tính")
        if error is None:
            raw_alts = getattr(decode, "alternatives", _alt_chains_field)(data) if intent == "relation" else []
            alternatives = []
            seen_chains = {tuple(chain)}
            for alt in raw_alts:
                if check_chain(alt, ontology, start_types) is None:
                    canon = canonical_chain(alt, ontology)
                    if tuple(canon) not in seen_chains:
                        seen_chains.add(tuple(canon))
                        alternatives.append(canon)
            return Plan(entity, chain, parser, entity_types=types, candidates=candidates, notes=notes,
                        alternatives=alternatives, explanation=data.get("explanation") or "", intent=intent,
                        filters=filters, node_filters=node_filters,
                        attribute=(data.get("attribute") or None) if intent in ("attribute", "relation") else None)
        if attempt == 0:
            data = client.complete_json(system, f"{user}\n\nLần trước bạn trả {json.dumps(data, ensure_ascii=False)}"
                                                f" nhưng sai: {error}. Sửa lại.")
    raise ParseError(f"LLM trả kế hoạch không hợp lệ: {error}")


def check_negated(question, plan, ontology):
    """Câu phủ định một quan hệ ("chưa cưới", "không hợp tác") mà kế hoạch của LLM lại đi đúng quan hệ đó: kết quả sẽ là NGƯỢC
    nghĩa, nên dừng (OutOfScope). Quan hệ được nói khẳng định ở chỗ khác trong câu ("bạn đời chưa cưới": partner_of) vẫn dùng."""
    if not rule_switch.enabled("nl_rel_check_negated_post") or not plan.chain:
        return plan
    entity = _folded(plan.entity or "").strip()
    position = _folded(question).find(entity) if entity else -1
    start, end = (position, position + len(entity)) if position >= 0 else (0, 0)
    negated, asserted = set(), set()
    accented = _accented(question, start, end)
    for segment in _segments(question, start, end, ontology, False):
        names = {step.lstrip("^") for option in segment.options for step in option}
        (negated if vn_nlp.negated_before(question, segment.start, accented, (start, end)) else asserted).update(names)
    refused = (negated - asserted) & {step.lstrip("^") for step in plan.chain}
    if refused:
        raise OutOfScope(f"câu hỏi phủ định quan hệ {', '.join(sorted(refused))}: graph chỉ ghi quan hệ đang có, "
                         "không trả lời được phần phủ định")
    if plan.alternatives and (negated - asserted):
        blocked = negated - asserted
        plan.alternatives = [
            alt for alt in plan.alternatives
            if not (blocked & {step.lstrip("^") for step in (alt["chain"] if isinstance(alt, dict) else alt)})
        ]
    return plan


def _from_llm(question, plan, index, ontology):
    """Kế hoạch do LLM đề xuất, qua ba chốt của luật: không trả người đang giữ chức cho câu hỏi về người đã thôi, không trả
    quan hệ mà câu hỏi phủ định, và bộ lọc chức vụ lấy theo cụm có trong câu hỏi (reconcile_filters)."""
    plan = check_negated(question, check_former_holder(question, plan), ontology)
    return reconcile_filters(question, plan, index, ontology)


AUTO_LLM = ("pick", "llm")
# llm: trên dev bộ contract (312 câu, graph_vir2 + hints) llm đạt 293, pick 280; trên riêng các câu auto chuyển đi thì ngang nhau.
DEFAULT_AUTO_LLM = "llm"
DEFAULT_SELECTOR = "graph_vir2"
DEFAULT_SUBSCHEMA = "hints"


# Rủi ro mà khi LLM nói "ngoài phạm vi" thì không quay về kế hoạch của luật.
UNSAFE_RISKS = ("có phủ định", "gõ không dấu", "bị động")


def _risk_note(plan):
    if plan.unused:
        return f'chưa dùng từ "{", ".join(plan.unused)}" trong câu hỏi; kết quả có thể thiếu bước'
    return f'kế hoạch của luật chưa chắc ({"; ".join(plan.risks)}): kiểm lại kết quả'


def _parse_llm(question, client, ontology, index, which, selector, subschema):
    if which == "pick":
        from src.graph import pick  # nhập muộn: pick.py nhập lại nl.py
        plan = pick.pick_parse(question, client, ontology, index, selector=selector, subschema=subschema)
    else:
        plan = llm_parse(question, client, ontology, index, selector=selector, subschema=subschema)
    return _from_llm(question, plan, index, ontology)


def parse(question, index, ontology, client=None, mode="auto", selector=DEFAULT_SELECTOR, subschema=DEFAULT_SUBSCHEMA,
          auto_llm=DEFAULT_AUTO_LLM, store=None, min_confidence=0.5, margin_threshold=None, reranker=None,
          rerank_margin_threshold=None):
    """(Plan, [lỗi của bộ phân tích đã thử trước]). mode: auto | llm | pick | rank | rules | frame.

    frame: LLM chỉ trích cụm có trong câu (thực thể, cụm quan hệ, chức vụ), rồi gắn vào graph và điền cạnh tại chỗ (frame.py).

    pick: LLM chọn từng bước trong danh sách bước có chiều (pick.py) thay vì tự viết chuỗi có dấu ^.
    rank: hướng B -> E (ranker.py): sinh & xếp hạng đường đi ứng viên hợp kiểu; biên cao thì tự quyết (0 lượt gọi LLM),
          biên thấp thì chuyển top-K ứng viên cho LLM chọn (choose_plan + logprobs). reranker bật tầng 1.5 ở giữa
          (xem ranker.rank_parse); mặc định tắt, engine.answer bật bằng "env".

    auto: luật là đường nhanh khi chắc (không có Plan.risks). Luật không nhận ra câu hỏi hoặc chưa chắc thì hỏi LLM (auto_llm).
    LLM nói câu hỏi ngoài phạm vi thì dừng, không quay lại luật. LLM hỏng (mạng, kế hoạch sai) mà luật đã có kế hoạch thì
    dùng kế hoạch của luật kèm ghi chú.
    selector: chế độ chọn ví dụ ViR² cho nhánh LLM ("fixed" | "semantic" | "vir2" | "graph_vir2").
    subschema: schema linking cho nhánh LLM ("off" | "hints" | "prune").
    """
    if auto_llm not in AUTO_LLM:
        raise ValueError(f"auto_llm không hợp lệ: {auto_llm!r} (chọn trong {', '.join(AUTO_LLM)})")
    if mode == "rules":
        return rule_parse(question, index, ontology), []
    if mode == "rank":
        from src.graph import ranker  # nhập muộn: ranker.py nhập lại nl.py
        kwargs = {"store": store, "selector": selector, "subschema": subschema,
                  "auto_llm": auto_llm, "min_confidence": min_confidence,
                  "reranker": reranker, "rerank_margin_threshold": rerank_margin_threshold}
        if margin_threshold is not None:
            kwargs["margin_threshold"] = margin_threshold
        return ranker.rank_parse(question, index, ontology, client, **kwargs)
    if mode == "frame":
        if client is None:
            raise ParseError("chưa cấu hình LLM (CLOUD_BASE_URL, CLOUD_API_KEY, CLOUD_MODEL)")
        from src.graph import frame  # nhập muộn: frame.py nhập lại nl.py
        evidence = frame.store_evidence(store, ontology, min_confidence) if hasattr(store, "read") else None
        plan = frame.frame_parse(question, client, ontology, index, evidence)
        # chốt chung với mọi bộ phân tích có LLM: cựu chức vụ, quan hệ bị phủ định
        return check_negated(question, check_former_holder(question, plan), ontology), []
    if mode in ("llm", "pick"):
        if client is None:
            raise ParseError("chưa cấu hình LLM (CLOUD_BASE_URL, CLOUD_API_KEY, CLOUD_MODEL)")
        return _parse_llm(question, client, ontology, index, mode, selector, subschema), []
    try:  # auto
        plan = rule_parse(question, index, ontology)
    except OutOfScope:
        raise  # luật đã biết câu hỏi nằm ngoài phạm vi ("cựu chủ tịch"): LLM không được trả lời thay
    except ParseError as rules_error:
        if client is None:
            raise
        errors = [f"luật: {rules_error}"]
    else:
        if not plan.risks or client is None:
            if plan.risks:
                plan.notes.append(_risk_note(plan))
            return plan, []
        try:
            return (_parse_llm(question, client, ontology, index, auto_llm, selector, subschema),
                    [f'luật chưa chắc: {"; ".join(plan.risks)}'])
        except OutOfScope:
            if any(r.startswith(UNSAFE_RISKS) for r in plan.risks):
                raise  # luật không được phép trả lời thay: đọc sai ở đây là đảo nghĩa
        except Exception:  # noqa: BLE001 - ParseError, lỗi mạng: luật vẫn có kế hoạch dùng được
            pass
        plan.notes.append(_risk_note(plan))
        return plan, []
    try:
        return _parse_llm(question, client, ontology, index, auto_llm, selector, subschema), errors
    except OutOfScope:
        raise
    except Exception as error:  # LLMError, ParseError, lỗi mạng
        raise ParseError(f"{errors[0]}; LLM: {error}") from error
