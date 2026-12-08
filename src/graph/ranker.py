"""Hướng B: Sinh tập đường đi ứng viên hữu hạn từ ontology + luật, xếp hạng không huấn luyện và định tuyến theo biên điểm.

Thay vì để bộ luật làm trọng tài nhị phân ("khớp hoặc gọi LLM"), mô-đun này:
  1. Liệt kê các kế hoạch ứng viên hợp kiểu 1–2 bước (từ bộ luật, bước ghép sẵn kiểu Pangu, và top quan hệ của schema_linker).
  2. Chấm điểm từng ứng viên từ nhiều đặc trưng minh bạch:
       - rule_score       đề cử của bộ luật (phân biệt luật chắc vs luật có rủi ro / phương án phụ)
       - schema_score     điểm RRF của các quan hệ trong chuỗi từ schema_linker (alias + BM25 + dense + kiểu)
       - step_lexical     độ khớp từ vựng giữa câu hỏi đã che tên và nhãn bước CÓ CHIỀU (STEP_NOUNS + RELATION_LABELS + bước ghép)
       - dense_score      độ tương đồng cosine với mô tả bước có chiều (khi bật embedding, vd bge-m3)
       - answer_type      độ khớp giữa loại node đích của chuỗi và từ hỏi ("ai", "tổ chức nào", "ở đâu"...)
       - grammar_dir      tín hiệu trật tự từ / chủ-bị động cho quan hệ bất đối xứng cùng loại (Người–Người)
       - hop_prior        ưu tiên 1 bước hay 2 bước theo dấu hiệu câu ("cùng", "chung", "đồng nghiệp", 2 mệnh đề)
       - graph_score      (tùy chọn, khi có Neo4j) thưởng ứng viên có cạnh thật ở bước đầu, phạt ứng viên 0 cạnh
  3. Chuẩn hóa softmax -> xác suất từng ứng viên và biên `margin = p(top1) - p(top2)`.
  4. Định tuyến: biên đủ cao và không có rủi ro ngữ nghĩa (phủ định, âm tiết không dấu nhập nhằng) -> tự quyết KHÔNG gọi LLM;
     biên thấp -> chuyển top-K ứng viên sang hướng E (`pick.choose_plan` với logprobs không lệch), và lùi về LLM đầy đủ khi cần.

Tầng 1.5 (tùy chọn, rerank.py): chỉ khi biên thấp hoặc có rủi ro, cross-encoder chấm top-K ứng viên trên câu hỏi ĐÃ CHE TÊN.
Điểm của nó được CỘNG THÊM vào điểm tầng 1, nên rule, answer_type, grammar_dir và graph vẫn còn nguyên. Hai chốt:
  - chiều của quan hệ cùng loại hai đầu (cấp trên/cấp dưới) do tầng 1 quyết: hai chiều nhận chung một điểm chủ đề;
  - đường không có cạnh thật không được cộng điểm khi đường khác có cạnh.
"""
import math
import re
import unicodedata
from collections import Counter
from dataclasses import dataclass, field, replace

from src.graph import edgefilter, nl, pick, qbank, query, rerank, resolve, rule_switch, schema_linker, semantic, vn_nlp

# Hiệu chỉnh trên eval/graph/bench/dev_free/questions.yaml (không đụng multitype/):
# tại 0.45, ranker tự quyết 50% câu tự do với độ chính xác 97.9% (chưa tính bằng chứng cạnh Neo4j).
DEFAULT_MARGIN_THRESHOLD = 0.45
DEFAULT_TEMPERATURE = 0.30
MAX_CANDIDATES = 10
TOP_SCHEMA_RELS = 6
RERANK_TOP_K = 6
# Trọng số trộn điểm ở miền logit chuẩn hóa về [-1, 1] (bound=6.0); cổng min_score=0.25 loại nhiễu khi model không nhận ra
# ứng viên nào. Tầng 1.5 chỉ chạy trên câu tiếng Việt CÓ DẤU (skip_unaccented=True).
RERANK_WEIGHT = 0.90
RERANK_LOGIT_BOUND = 6.0
DEFAULT_RERANK_MIN_SCORE = 0.25
# Hiệu chỉnh trên tập dev có dấu (dev_free): ngưỡng 0.60 giữ auto_acc >= 0.95 đồng thời tăng auto_rate rõ rệt.
DEFAULT_RERANK_MARGIN_THRESHOLD = 0.60
ENTITY_PLACEHOLDER = "[ENTITY]"
_KEEP_UPPER = frozenset({
    "CEO", "CTO", "CFO", "COO", "CIO", "CMO", "VP", "SVP", "EVP",
    "CLB", "HLV", "VĐV", "MC", "DJ", "NSND", "NSƯT", "NSUT",
    "GS", "PGS", "TS", "THS", "KS", "BS", "LS",
    "TP", "UBND", "HĐND", "HĐQT", "CTCP", "TNHH", "ĐH", "THPT", "THCS",
})
_TYPE_NOUNS = {"Person": "người", "Organization": "tổ chức", "Company": "công ty", "School": "trường",
               "Location": "địa điểm", "Event": "sự kiện", "Project": "dự án"}

# Từ hỏi -> tập loại node đích mong đợi. Kiểm cụm cụ thể trước cụm chung ("ở đâu").
_ORG_ASK = (
    r"công ty nào|tổ chức nào|đơn vị nào|doanh nghiệp nào|cơ quan nào|trường nào|"
    r"đội nào|câu lạc bộ nào|tập đoàn nào|hội nhóm nào|ban nhạc nào|những tổ chức|các tổ chức|những đơn vị"
)
_LOC_ASK = (
    r"địa phương nào|tỉnh thành nào|tỉnh nào|thành phố nào|vùng nào|địa bàn nào|nơi nào|"
    r"quê quán nào|quê hương|nơi sinh|sinh ra ở đâu|chào đời ở đâu|định cư ở|tọa lạc ở|đóng quân ở|nằm tại|nằm ở đâu|địa chỉ"
)
_OVERVIEW_ONLY_RE = r"^\s*(?:là\s+(?:ai|gì|người nào|công ty nào)|thông tin về|giới thiệu về|kể về|tìm hiểu về)\s*[?!.]*$"
_MIN_SCHEMA_NORM = 0.15
_PERSON_ASK = (
    r"(?:những\s+)?ai\b|người nào|nhân vật nào|nhân sự nào|diễn viên nào|nghệ sĩ nào|tác giả nào|"
    r"cán bộ|học trò nào|hội viên|thành viên|tiền nhiệm|kế nhiệm|thuộc cấp|cấp trên|cấp dưới|"
    r"đồng nghiệp|đồng hương|đồng đội|bạn học|cộng sự"
)
_WORK_WHERE = r"làm việc ở đâu|công tác ở đâu|đầu quân"
_MULTIHOP_CUE = (
    r"\bcùng\b|\bchung\b|đồng nghiệp|đồng hương|đồng đội|bạn học|cùng chỗ|cùng nơi|"
    r"tọa lạc.*công tác|công tác.*tọa lạc|quê quán.*kết hôn|kết hôn.*quê quán|vợ.*sinh|chồng.*sinh"
)
_PEER_TARGET_TYPES = frozenset({"Organization", "Company", "School", "Location", "Event"})
_PASSIVE_PAT = r"\bđược\b|\bbị\b|\bdo\b"
_WHO_PAT = r"\bai\b|những ai|người nào|nhân vật nào|diễn viên nào|nghệ sĩ nào|tác giả nào|học trò nào|thuộc cấp|cán bộ|nhân sự"


@dataclass
class CandidatePlan:
    chain: tuple
    label: str
    source: str
    filters: tuple = ()
    node_filters: tuple = ()
    score: float = 0.0
    prob: float = 0.0
    features: dict = field(default_factory=dict)
    has_edge: bool | None = None
    intent: str = "relation"
    attribute: str | None = None

    def as_dict(self):
        out = {
            "chain": list(self.chain),
            "label": self.label,
            "source": self.source,
            "filters": [dict(f) for f in self.filters],
            "node_filters": [dict(f) for f in self.node_filters],
            "score": round(self.score, 4),
            "prob": round(self.prob, 4),
            "features": {k: round(v, 4) for k, v in self.features.items()},
            "has_edge": self.has_edge,
            "intent": self.intent,
        }
        if self.attribute is not None:
            out["attribute"] = self.attribute
        return out


@dataclass(frozen=True)
class RankResult:
    candidates: tuple
    margin: float
    top1_prob: float
    top2_prob: float
    linking: schema_linker.Linking
    answer_types: frozenset
    risks: tuple = ()
    reranked: bool = False  # tầng 1.5 đã chấm lại; candidates, margin là sau rerank

    @property
    def best(self):
        return self.candidates[0] if self.candidates else None


def _masked_text(question, span):
    if span is None:
        return question
    return question[:span[0]] + " " * (span[1] - span[0]) + question[span[1]:]


def infer_answer_types(question, span=None):
    """Tập loại node đích gợi ý từ từ hỏi trong câu (đã che tên thực thể). Rỗng nếu không rõ."""
    text = _masked_text(question, span)
    accented = not vn_nlp.is_unaccented(question, (span,) if span else ())
    if vn_nlp.search(_OVERVIEW_ONLY_RE, " ".join(text.split()), accented):
        return frozenset()
    types = set()
    if vn_nlp.search(_LOC_ASK, text, accented):
        types.add("Location")
    if vn_nlp.search(_ORG_ASK, text, accented) or vn_nlp.search(_WORK_WHERE, text, accented):
        types |= {"Organization", "Company", "School"}
    if vn_nlp.search(_PERSON_ASK, text, accented):
        types.add("Person")
    if not types and vn_nlp.search(r"ở đâu\b", text, accented):
        types.add("Location")
    return frozenset(types)


def _has_multihop_cue(question, span, linking):
    text = _masked_text(question, span)
    accented = not vn_nlp.is_unaccented(question, (span,) if span else ())
    if vn_nlp.search(_MULTIHOP_CUE, text, accented):
        return True
    # Hai nhóm quan hệ khác nhau cùng xuất hiện rõ trong alias seeds (không phải cặp dễ nhầm cùng nghĩa)
    seeds = set(linking.seeds)
    if len(seeds) >= 2:
        for pair in semantic.CONFUSABLE_PAIRS:
            if seeds <= pair:
                return False
        return True
    return False


def _tokens(text, unaccented):
    out = []
    for word in vn_nlp.segment(text):
        w = vn_nlp.norm(word)
        parts = [w] if "_" not in w else [w, *w.split("_")]
        out += [resolve.fold(p) if unaccented else p for p in parts]
    return [w for w in out if len(w) > 1 and w not in vn_nlp.NLP["filler"]]


def _step_doc(chain, ontology, compound_labels):
    """Văn bản mô tả có chiều cho một chuỗi ứng viên: nhãn bước ghép + nhãn STEP_NOUNS + nhãn RELATION_LABELS."""
    parts = []
    if tuple(chain) in compound_labels:
        parts.append(compound_labels[tuple(chain)])
    for step in chain:
        rev, name = step.startswith("^"), step.lstrip("^")
        nouns = semantic.STEP_NOUNS.get(name)
        if nouns:
            parts.append(nouns[1] if rev else nouns[0])
        labels = semantic.RELATION_LABELS.get(name)
        if labels:
            parts.append(labels[1] if rev else labels[0])
        elif name in ontology.relations:
            rel = ontology.relations[name]
            parts.append(rel.get("inverse" if rev else "meaning") or name)
    return " . ".join(p for p in parts if p)


def _step_label(chain, ontology, compound_labels):
    if tuple(chain) in compound_labels:
        return compound_labels[tuple(chain)]
    by_step = {v["step"]: v["label"] for v in pick.vocabulary(ontology)}
    return " → ".join(by_step.get(s, nl.step_label(s)) for s in chain)


def _jaccard_overlap(query_tokens, doc_tokens):
    if not query_tokens or not doc_tokens:
        return 0.0
    q, d = set(query_tokens), set(doc_tokens)
    inter = len(q & d)
    if not inter:
        return 0.0
    # Ưu tiên bao phủ từ của câu hỏi đồng thời giữ chính xác theo độ dài mô tả
    recall = inter / len(q)
    precision = inter / len(d)
    return (2.0 * recall * precision) / (recall + precision)


def _distinct_alias_spans(question, span, ontology):
    """Các cặp (quan hệ -> tập (start, end)) từ _ALIASES của schema_linker để biết câu có >= 2 cụm quan hệ tách biệt không."""
    text = _masked_text(question, span)
    accented = not vn_nlp.is_unaccented(question, (span,) if span else ())
    low = vn_nlp.norm(text)
    rel_spans = {}
    for pattern, relations in schema_linker._ALIASES:
        names = [r for r in relations if r in ontology.relations]
        if not names:
            continue
        for m in vn_nlp.finditer(pattern, low, accented):
            pos = (m.start(), m.end())
            for r in names:
                rel_spans.setdefault(r, set()).add(pos)
    return rel_spans


def _are_distinct_spans(r1, r2, rel_spans):
    """True nếu r1 và r2 thật sự có hai cụm riêng biệt không chồng lấn (tránh trường hợp mọi cụm của r1 đã nằm trong cụm của r2,
    như 'đồng nghiệp cộng tác' với works_for nằm trọn trong cụm của collaborates_with)."""
    s1, s2 = rel_spans.get(r1), rel_spans.get(r2)
    if not s1 or not s2:
        return False

    def overlaps(a, b):
        return a[0] < b[1] and b[0] < a[1]

    s1_only = [a for a in s1 if not any(overlaps(a, b) for b in s2)]
    s2_only = [b for b in s2 if not any(overlaps(a, b) for a in s1)]
    if not s1_only or not s2_only:
        return False
    return any(e1 <= b2 or e2 <= b1 for b1, e1 in s1_only for b2, e2 in s2_only)


def _segment_info(question, span, ontology):
    """(tập bước có chiều từ lexicon, tập cặp quan hệ cạnh tranh trong cùng một cụm từ) từ nl._segments."""
    if not question:
        return set(), set()
    start, end = span if span is not None else (0, 0)
    accented = not vn_nlp.is_unaccented(question, (span,) if span else ())
    hints, competing, rel_spans = set(), set(), {}
    for seg in nl._segments(question, start, end, ontology, False):
        if vn_nlp.negated_before(question, seg.start, accented, (start, end)):
            continue
        opt_rel_sets = []
        for opt in seg.options:
            if len(opt) == 1:
                hints.add(opt[0])
            elif len(opt) == 2:
                hints.add(tuple(opt))
            rset = {s.lstrip("^") for s in opt}
            opt_rel_sets.append(rset)
            for r in rset:
                rel_spans.setdefault(r, set()).add((seg.start, seg.end))
        # Hai quan hệ nằm ở các cách hiểu cạnh tranh của CÙNG một cụm từ (vd "đồng nghiệp": collaborates_with vs works_for)
        if len(opt_rel_sets) > 1:
            for i, a in enumerate(opt_rel_sets):
                for b in opt_rel_sets[i + 1:]:
                    for r1 in a - b:
                        for r2 in b - a:
                            competing.add(frozenset((r1, r2)))
    # Chỉ coi là cạnh tranh nếu hai quan hệ KHÔNG xuất hiện ở hai cụm từ tách biệt
    competing = {
        pair for pair in competing
        if len(set().union(*(rel_spans.get(r, set()) for r in pair))) <= 1
    }
    return hints, competing


def _direction_signal(question, span, chain, ontology, unaccented, seg_hints=()):
    """Tín hiệu ngữ pháp phân biệt chiều cho quan hệ bất đối xứng cùng loại (chủ yếu Person -> Person).

    Trả điểm trong [-0.5, +0.5]: dương khi từ vựng có chiều (lexicon.yaml) hoặc trật tự từ / chủ-bị động khớp `chain`.
    """
    if len(chain) != 1:
        return 0.0
    step = chain[0]
    rev, name = step.startswith("^"), step.lstrip("^")
    if name not in ontology.relations or semantic.is_symmetric(name, ontology):
        return 0.0
    rel = ontology.relations[name]
    src_types, dst_types = set(rel["source"]["types"]), set(rel["target"]["types"])
    shared_types = src_types & dst_types
    if not shared_types:
        return 0.0  # hai đầu khác loại: loại node thực thể và answer_type đã đủ phân biệt chiều

    opp = name if rev else "^" + name
    # 1. Tín hiệu trực tiếp từ từ vựng có chiều trong lexicon.yaml (vd "thuộc cấp" -> superior_of, "cấp trên" -> ^superior_of)
    if step in seg_hints and opp not in seg_hints:
        return 0.35
    if opp in seg_hints and step not in seg_hints:
        return -0.35

    accented = not unaccented
    masked = _masked_text(question, span)
    q_tokens = set(_tokens(masked, unaccented))
    nouns = semantic.STEP_NOUNS.get(name) or ("", "")
    labels = semantic.RELATION_LABELS.get(name) or ("", "")
    fwd_tokens = set(_tokens(f"{nouns[0]} {labels[0]}", unaccented))
    bwd_tokens = set(_tokens(f"{nouns[1]} {labels[1]}", unaccented))
    fwd_only = fwd_tokens - bwd_tokens
    bwd_only = bwd_tokens - fwd_tokens
    score = 0.0
    if fwd_only or bwd_only:
        f_hit = len(q_tokens & fwd_only)
        b_hit = len(q_tokens & bwd_only)
        if f_hit != b_hit:
            want_rev = b_hit > f_hit
            score += 0.30 if (want_rev == rev) else -0.30

    if span is not None and score == 0.0:
        ask_parts = []
        if "Person" in shared_types:
            ask_parts.append(_WHO_PAT)
        if shared_types & {"Organization", "Company", "School"}:
            ask_parts.append(_ORG_ASK)
        if "Location" in shared_types:
            ask_parts.append(_LOC_ASK)
        if ask_parts:
            ask_pat = "|".join(ask_parts)
            before = question[:span[0]]
            after = question[span[1]:]
            ask_before = vn_nlp.search(ask_pat, before, accented) is not None
            ask_after = vn_nlp.search(ask_pat, after, accented) is not None
            passive = vn_nlp.search(_PASSIVE_PAT, masked, accented) is not None
            if ask_before != ask_after:
                if not vn_nlp.search(r"của\s*$", before.strip(), accented):
                    expect_rev = ask_before ^ passive
                    score += 0.25 if (expect_rev == rev) else -0.25
    return max(-0.5, min(0.5, score))


def _negated_relations(question, span, ontology):
    if not question:
        return set()
    start, end = span if span is not None else (0, 0)
    accented = not vn_nlp.is_unaccented(question, (span,) if span else ())
    negated, asserted = set(), set()
    for seg in nl._segments(question, start, end, ontology, False):
        names = {step.lstrip("^") for opt in seg.options for step in opt}
        (negated if vn_nlp.negated_before(question, seg.start, accented, (start, end)) else asserted).update(names)
    return negated - asserted


def _cosine(u, v):
    dot = sum(a * b for a, b in zip(u, v))
    nu, nv = math.sqrt(sum(a * a for a in u)), math.sqrt(sum(b * b for b in v))
    return max(0.0, dot / (nu * nv)) if nu and nv else 0.0


def _name_spans(question, name):
    """Mọi lần `name` xuất hiện trọn từ trong câu (không phân biệt dấu, hoa thường). Chữ thường toàn bộ không tính là
    một lần nhắc tên viết hoa ("Gia" không khớp "tham gia")."""
    needle = nl._folded(unicodedata.normalize("NFC", name or "")).strip()
    if not needle:
        return []
    spans = []
    for m in re.finditer(r"(?<!\w)" + re.escape(needle) + r"(?!\w)", nl._folded(question)):
        found = question[m.start():m.end()]
        if name != name.lower() and found == found.lower() and not found.isdigit():
            continue
        spans.append(m.span())
    return spans


def locate_entity(question, names):
    """Vị trí đầu tiên của một trong các tên trong câu, hoặc None."""
    for name in names:
        spans = _name_spans(question, name)
        if spans:
            return spans[0]
    return None


def mask_entities(question, span, names=()):
    """Câu hỏi an toàn để gửi ra ngoài hoặc ghi log: thực thể xuất phát (mọi lần nhắc) và mọi cụm viết hoa khác thành
    [ENTITY], giữ nguyên thứ tự từ và từ hỏi. None khi không định vị được thực thể: nơi gọi không được gửi gì.

    Giới hạn: tên thứ hai gõ toàn chữ thường thì không nhận ra.
    """
    if span is None or span[1] <= span[0]:
        return None
    words = [m.span() for m in re.finditer(r"\w+", question)]
    hits = [span]
    for name in (question[span[0]:span[1]], *names):
        hits += _name_spans(question, name)

    def joined(i, j):
        if any(a <= words[i][0] and words[j][1] <= b for a, b in hits):
            return True  # cùng một lần nhắc tên: "Lệ Quyên (bolero)"
        return not question[words[i][1]:words[j][0]].strip(" -–.")

    masked = []
    for i, (start, end) in enumerate(words):
        word = question[start:end]
        in_hit = any(start < b and end > a for a, b in hits)
        keep = word.upper() in _KEEP_UPPER and word == word.upper()
        proper = (not keep) and word[0].isupper() and (
            i > 0 or (len(words) > 1 and question[words[1][0]].isupper() and joined(0, 1)))
        masked.append(in_hit or proper)
    if not any(masked):
        return None
    out, position, i = [], 0, 0
    while i < len(words):
        if not masked[i]:
            i += 1
            continue
        j = i
        while j + 1 < len(words) and masked[j + 1] and joined(j, j + 1):
            j += 1
        out += [question[position:words[i][0]], ENTITY_PLACEHOLDER]
        position = words[j][1]
        if question[position:position + 1] == ")" and "(" in question[words[i][0]:position]:
            position += 1
        i = j + 1
    out.append(question[position:])
    return " ".join("".join(out).split())


def _type_noun(types):
    return " hoặc ".join(dict.fromkeys(_TYPE_NOUNS.get(t, "đối tượng") for t in types)) or "đối tượng"


def _rerank_doc(candidate, ontology, compound_labels):
    """Mô tả CÓ CHIỀU của một ứng viên cho cross-encoder: chỗ của [ENTITY], ai làm gì với ai, và loại của đáp án.

    Chuỗi ghép ngang hàng (cùng nơi làm việc, đồng hương...) diễn đạt gọn 1 mệnh đề để tránh lặp từ khóa làm thiên lệch cross-encoder;
    chuỗi 1 bước bổ sung vài từ gợi ý ngắn từ lexicon.yaml để cross-encoder bắt được cách diễn đạt tương đương.
    """
    if candidate.intent == "overview":
        return f"{ENTITY_PLACEHOLDER} → tổng quan về thực thể (xem thông tin và các quan hệ quanh {ENTITY_PLACEHOLDER})"
    if candidate.intent == "attribute":
        attr_label = nl.attribute_label(candidate.attribute) if candidate.attribute else "thuộc tính"
        return f"{ENTITY_PLACEHOLDER} → thuộc tính {attr_label} của {ENTITY_PLACEHOLDER}"
    chain = tuple(candidate.chain)
    types = query.position_types(list(chain), ontology)
    nodes = [ENTITY_PLACEHOLDER]
    nodes += [f"{_type_noun(types[i])} trung gian" + (f" {i}" if len(chain) > 2 else "") for i in range(1, len(chain))]
    nodes.append("đáp án")
    heads, facts = [], []
    if chain in compound_labels and len(chain) == 2 and chain[1] == "^" + chain[0]:
        name = chain[0]
        labels = semantic.RELATION_LABELS.get(name)
        verb = labels[0] if labels else (ontology.relations[name].get("meaning") or name)
        facts.append(f"{ENTITY_PLACEHOLDER} và đáp án cùng {verb} một {_type_noun(types[1])}")
    else:
        for i, step in enumerate(chain):
            reverse, name = step.startswith("^"), step.lstrip("^")
            nouns = semantic.STEP_NOUNS.get(name)
            labels = semantic.RELATION_LABELS.get(name)
            heads.append(nouns[1 if reverse else 0] if nouns else name.replace("_", " "))
            verb = labels[0] if labels else (ontology.relations[name].get("meaning") or name)
            swap = reverse or semantic.is_symmetric(name, ontology)
            subject, target = (nodes[i + 1], nodes[i]) if swap else (nodes[i], nodes[i + 1])
            facts.append(f"{subject} {verb} {target}")
        if len(chain) == 1:
            name = chain[0].lstrip("^")
            cues = semantic.LEXICON["relations"].get(name, {}).get("cues") or ()
            if cues:
                existing = (f"{heads[0]} {facts[0]}").lower()
                extras = [c for c in cues if c.lower() not in existing][:4]
                if extras:
                    facts.append(f"từ khóa: {', '.join(extras)}")
    head = compound_labels.get(chain) or " → ".join(heads)
    limits = [(edgefilter.label(f["attribute"], chain[f["step"]].lstrip("^")), f["value"]) for f in candidate.filters]
    limits += [(query.NODE_FILTER_ATTRIBUTES.get(f["attribute"], f["attribute"]), f["value"]) for f in candidate.node_filters]
    for label, value in limits:  # giá trị lọc là cụm trong câu hỏi: che chữ viết hoa như với câu hỏi
        safe = " ".join(ENTITY_PLACEHOLDER if w[:1].isupper() else w for w in str(value).split())
        facts.append(f"{label}: {safe}")
    return f"{ENTITY_PLACEHOLDER} → {head} (đáp án là {_type_noun(types[-1])}: {'; '.join(facts)})"


def candidate_documents(candidates, ontology):
    """Mô tả của từng ứng viên, dùng chung cho tầng 1.5 và log chưng cất (distill.py)."""
    compound_labels = {tuple(c["steps"]): c["label"] for c in pick.compound_vocabulary(ontology)}
    return [_rerank_doc(c, ontology, compound_labels) for c in candidates]


def _direction_sensitive(step, ontology):
    """Quan hệ bất đối xứng mà hai đầu cùng loại (Người-Người): đổi chiều không đổi chủ đề."""
    name = step.lstrip("^")
    rel = ontology.relations[name]
    return not semantic.is_symmetric(name, ontology) and bool(set(rel["source"]["types"]) & set(rel["target"]["types"]))


def _assign_probs(candidates, temperature):
    """Softmax theo temperature, ghi vào .prob của từng ứng viên."""
    temp = max(0.05, float(temperature))
    mx = max(c.score for c in candidates)
    exps = [math.exp((c.score - mx) / temp) for c in candidates]
    denom = sum(exps) or 1.0
    for c, e in zip(candidates, exps):
        c.prob = e / denom


def _unit_logit(score, bound=RERANK_LOGIT_BOUND):
    """Chuyển xác suất [0, 1] về miền logit giới hạn trong [-1, 1] để tránh bão hòa sigmoid ở vùng đầu trên/dưới."""
    p = min(max(float(score), 1e-4), 1.0 - 1e-4)
    z = math.log(p / (1.0 - p))
    return max(-bound, min(bound, z)) / bound


def _fuse(head, scores, ontology, weight=None):
    """Ứng viên top-K (bản sao) với điểm tầng 1 cộng thêm weight * (logit chủ đề - trung bình), đã xếp lại.

    Điểm bằng nhau cho mọi ứng viên thì không đổi gì. Ba chốt:
      - Chuyển điểm xác suất [0, 1] về miền logit chuẩn hóa [-1, 1] để giữ chênh lệch khi sigmoid bão hòa (vd 0.99 vs 0.89).
      - Quan hệ bất đối xứng cùng loại: hai chiều luôn nhận chung max chủ đề nên reranker không đổi được chiều (nếu tầng 1
        hòa chiều với grammar_dir == 0 thì vẫn giữ hòa để đẩy an toàn sang hướng E / LLM).
      - Trung bình tính theo từng nhóm chủ đề duy nhất để cặp 2 chiều không bị đếm đôi; đường không có cạnh thật không được cộng điểm.
    """
    rerank_weight = RERANK_WEIGHT if weight is None else float(weight)
    unit_scores = [_unit_logit(s) for s in scores]

    def topic_key(c):
        if not any(_direction_sensitive(s, ontology) for s in c.chain):
            return None
        f_key = tuple(sorted((f["step"], f["attribute"], f["value"]) for f in c.filters))
        nf_key = tuple(sorted((f["step"], f["attribute"], f["value"]) for f in c.node_filters))
        norm_chain = tuple(s.lstrip("^") if _direction_sensitive(s, ontology) else s for s in c.chain)
        return norm_chain, f_key, nf_key

    best = {}
    keys = []
    for c, u in zip(head, unit_scores):
        key = topic_key(c)
        keys.append(key)
        if key is not None:
            best[key] = max(u, best.get(key, -math.inf))
    topics = [best[key] if key is not None else u for key, u in zip(keys, unit_scores)]
    # Tính mean theo từng nhóm chủ đề duy nhất để tránh đếm đôi cặp khóa chiều
    unique_topics, seen_keys = [], set()
    for key, topic in zip(keys, topics):
        if key is None:
            unique_topics.append(topic)
        elif key not in seen_keys:
            seen_keys.add(key)
            unique_topics.append(topic)
    mean = sum(unique_topics) / len(unique_topics)
    has_data = any(c.has_edge is True for c in head)
    fused = []
    for c, raw, topic in zip(head, scores, topics):
        bonus = rerank_weight * (topic - mean)
        if has_data and c.has_edge is False:
            bonus = min(bonus, 0.0)
        fused.append(replace(c, score=c.score + bonus, features={**c.features, "rerank": raw}))
    fused.sort(key=lambda c: -round(c.score, 6))  # sắp ổn định: hòa điểm giữ thứ tự tầng 1
    return fused


def _is_unsafe(question, ontology, span, risks):
    """Phủ định hoặc rủi ro làm đảo nghĩa: không được tự quyết."""
    return _has_unsafe_risk(question, span, risks) or bool(_negated_relations(question, span, ontology))


def rerank_if_needed(question, ontology, ranked, span, reranker, margin_threshold=DEFAULT_MARGIN_THRESHOLD,
                     top_k=RERANK_TOP_K, entity_names=(), temperature=DEFAULT_TEMPERATURE,
                     rerank_weight=None, min_score=DEFAULT_RERANK_MIN_SCORE, skip_unaccented=True) -> RankResult:
    """Tầng 1.5: trả `ranked` nguyên vẹn nếu tầng 1 đã chắc, không có reranker, câu không dấu (khi skip_unaccented=True),
    không che được thực thể, reranker hỏng, hoặc mọi điểm rerank đều dưới `min_score`."""
    if reranker is None or len(ranked.candidates) < 2 or top_k < 2:
        return ranked
    if skip_unaccented and vn_nlp.is_unaccented(question, (span,) if span else ()):
        return ranked
    if ranked.margin >= margin_threshold and not _is_unsafe(question, ontology, span, ranked.risks):
        return ranked
    masked = mask_entities(question, span, entity_names)
    if masked is None:
        return ranked
    head, tail = ranked.candidates[:top_k], ranked.candidates[top_k:]
    scores = reranker(masked, candidate_documents(head, ontology))
    if scores is None or len(scores) != len(head):
        return ranked
    if min_score is not None and max(scores) < min_score:
        return ranked
    ordered = _fuse(head, scores, ontology, weight=rerank_weight) + [replace(c) for c in tail]
    # Sắp xếp lại toàn danh sách để bảo toàn bất biến ordered[0].prob >= ordered[1].prob >= ...
    ordered.sort(key=lambda c: (-round(c.score, 6), 0 if "rerank" in c.features else 1))
    _assign_probs(ordered, temperature)
    top1, rest = ordered[0].prob, ordered[1].prob
    return replace(ranked, candidates=tuple(ordered), margin=round(max(0.0, top1 - rest), 4),
                   top1_prob=round(top1, 4), top2_prob=round(rest, 4), reranked=True)


def generate_candidates(question, ontology, start_types=None, span=None, rule_plan=None, linking=None,
                        max_hops=2, embed=None):
    """Sinh tập đường đi ứng viên hợp kiểu (1–2 bước) từ luật, bước ghép sẵn và schema_linker."""
    if linking is None:
        linking = schema_linker.link(question, ontology, span, start_types, embed=embed)
    negated = _negated_relations(question, span, ontology)
    _, competing_pairs = _segment_info(question, span, ontology)
    rel_spans = _distinct_alias_spans(question, span, ontology)
    compounds = pick.compound_vocabulary(ontology)
    compound_labels = {tuple(c["steps"]): c["label"] for c in compounds}

    seen = {}
    rule_chains = set()  # đường đi luật đã đề cử (kèm bộ lọc của nó)
    rule_names = [s.lstrip("^") for s in (rule_plan.chain if rule_plan is not None else ())]

    def add(chain, source, filters=(), node_filters=()):
        if not chain or len(chain) > max_hops:
            return
        if any(step.lstrip("^") in negated for step in chain):
            return
        if nl.check_chain(list(chain), ontology, start_types) is not None:
            return
        canon = tuple(nl.canonical_chain(list(chain), ontology))
        if rule_switch.enabled("rk_cand_rule_dedup"):
            if source.startswith("rules"):
                rule_chains.add(canon)
            elif canon in rule_chains:
                return  # cùng đường đi, bản của luật đã có bộ lọc: bản không lọc chỉ làm biên bằng 0 và menu hướng E trùng dòng
            elif rule_names and [s.lstrip("^") for s in canon] == rule_names:
                filters, node_filters = rule_plan.filters, rule_plan.node_filters  # chỉ khác chiều: ràng buộc của câu hỏi vẫn giữ
        f_key = tuple(sorted((f["step"], f["attribute"], f["value"]) for f in (filters or ())))
        nf_key = tuple(sorted((f["step"], f["attribute"], f["value"]) for f in (node_filters or ())))
        key = (canon, f_key, nf_key)
        if key not in seen:
            seen[key] = CandidatePlan(
                chain=canon,
                label=_step_label(canon, ontology, compound_labels),
                source=source,
                filters=tuple(dict(f) for f in (filters or ())),
                node_filters=tuple(dict(f) for f in (node_filters or ())),
            )

    # 1. Đề cử từ bộ luật (luật là nguồn ứng viên, không phải trọng tài duy nhất)
    if rule_plan is not None:
        if rule_plan.chain:
            add(rule_plan.chain, "rules_primary", rule_plan.filters, rule_plan.node_filters)
            for alt in rule_plan.alternatives or ():
                if isinstance(alt, dict):
                    add(alt["chain"], "rules_alt", alt.get("filters") or (), alt.get("node_filters") or ())
                else:
                    add(alt, "rules_alt")
        elif rule_plan.intent == "overview":
            seen[("intent", "overview", None)] = CandidatePlan(
                chain=(),
                label="tổng quan về thực thể (xem các quan hệ quanh nó)",
                source="rules_primary",
                intent="overview",
            )
        elif rule_plan.intent == "attribute":
            attr_label = nl.attribute_label(rule_plan.attribute) if rule_plan.attribute else "thuộc tính"
            seen[("intent", "attribute", rule_plan.attribute)] = CandidatePlan(
                chain=(),
                label=f"thuộc tính {attr_label} của thực thể",
                source="rules_primary",
                intent="attribute",
                attribute=rule_plan.attribute,
            )
    elif rule_switch.enabled("rk_cand_fallback_intent"):
        accented = not vn_nlp.is_unaccented(question, (span,) if span else ())
        masked_q = _masked_text(question, span)
        if nl._has_term(nl.OVERVIEW, masked_q, accented):
            seen[("intent", "overview", None)] = CandidatePlan(
                chain=(),
                label="tổng quan về thực thể (xem các quan hệ quanh nó)",
                source="intent",
                intent="overview",
            )
        elif not linking.seeds:
            attr = nl._attribute(masked_q, accented)
            if attr:
                seen[("intent", "attribute", attr[0])] = CandidatePlan(
                    chain=(),
                    label=f"thuộc tính {attr[1]} của thực thể",
                    source="intent",
                    intent="attribute",
                    attribute=attr[0],
                )

    # 3. Các bước 1-hop từ top quan hệ của schema_linker + seeds
    top_rels = list(dict.fromkeys([
        *linking.seeds,
        *[name for name, score in linking.ranked[:TOP_SCHEMA_RELS] if score > 0],
    ]))
    if not top_rels:
        top_rels = [name for name, _ in linking.ranked[:TOP_SCHEMA_RELS]]

    one_hop_steps = []
    for name in top_rels:
        if name not in ontology.relations:
            continue
        add([name], "schema_1hop")
        one_hop_steps.append(name)
        if not semantic.is_symmetric(name, ontology):
            add(["^" + name], "schema_1hop")
            one_hop_steps.append("^" + name)

    # 4. Các đường đi 2-hop hợp kiểu từ top quan hệ
    if max_hops >= 2:
        top4 = top_rels[:4]
        steps_pool = []
        for name in top4:
            if name in ontology.relations:
                steps_pool.append(name)
                if not semantic.is_symmetric(name, ontology):
                    steps_pool.append("^" + name)
        for s1 in steps_pool:
            if nl.check_chain([s1], ontology, start_types) is not None:
                continue
            mid_types = set(query.position_types([s1], ontology)[-1])
            for s2 in steps_pool:
                r1, r2 = s1.lstrip("^"), s2.lstrip("^")
                if rule_switch.enabled("rk_cand_2hop_filter"):
                    # Cho phép đi ngược lại cùng quan hệ (r -> ^r) chỉ khi bước trung gian là thực thể gom nhóm (Org/Loc/School/Event)
                    if r1 == r2:
                        if s1 == s2 or s1.startswith("^") or not (mid_types & _PEER_TARGET_TYPES):
                            continue
                    else:
                        # Chỉ ghép hai quan hệ khác nhau thành chuỗi 2 bước khi chúng KHÔNG phải cặp dễ nhầm/cạnh tranh
                        # và xuất hiện ở hai đoạn tách biệt thực sự trong câu
                        pair = frozenset((r1, r2))
                        if pair in competing_pairs or pair in semantic.CONFUSABLE_PAIRS or not _are_distinct_spans(r1, r2, rel_spans):
                            continue
                add([s1, s2], "schema_2hop")

    return list(seen.values()), linking, compound_labels


def rank_candidates(question, ontology, start_types=None, span=None, rule_plan=None, linking=None,
                    store=None, node_id=None, min_confidence=0.5, embed=None,
                    max_hops=2, temperature=DEFAULT_TEMPERATURE, max_candidates=MAX_CANDIDATES,
                    reranker=None, rerank_top_k=RERANK_TOP_K, margin_threshold=DEFAULT_MARGIN_THRESHOLD,
                    entity_names=()) -> RankResult:
    """Xếp hạng toàn bộ đường đi ứng viên bằng nhiều đặc trưng không huấn luyện và tính biên điểm top1 - top2.

    reranker (rerank.Reranker hoặc hàm cùng dạng): chạy tầng 1.5 khi biên < margin_threshold hoặc câu có rủi ro.
    """
    candidates, linking, compound_labels = generate_candidates(
        question, ontology, start_types=start_types, span=span, rule_plan=rule_plan,
        linking=linking, max_hops=max_hops, embed=embed,
    )
    answer_types = infer_answer_types(question, span)
    if not candidates:
        return RankResult((), 0.0, 0.0, 0.0, linking, answer_types, tuple(getattr(rule_plan, "risks", ()) or ()))

    unaccented = vn_nlp.is_unaccented(question, (span,) if span else ())
    masked = _masked_text(question, span)
    q_tokens = _tokens(masked, unaccented)
    multihop_cue = _has_multihop_cue(question, span, linking)
    seg_hints, competing_pairs = _segment_info(question, span, ontology)

    # Điểm chuẩn hóa của schema_linker theo từng quan hệ (sàn _MIN_SCHEMA_NORM tránh nâng điểm giả khi chỉ khớp loại node)
    max_link = max(max((score for _, score in linking.ranked), default=0.0), _MIN_SCHEMA_NORM)
    rel_scores = {name: score / max_link for name, score in linking.ranked}
    seed_set = set(linking.seeds)

    # Nhúng dense cho câu hỏi và mô tả bước (nếu bật embedding / bge-m3)
    docs = [
        _step_doc(c.chain, ontology, compound_labels) if c.intent == "relation" else c.label
        for c in candidates
    ]
    dense_scores = None
    if embed is not None:
        doc_vecs = embed(docs)
        q_vec = embed([" ".join(masked.split())]) if doc_vecs else None
        if doc_vecs and q_vec:
            dense_scores = [_cosine(q_vec[0], dv) for dv in doc_vecs]

    # Bằng chứng cạnh thật trên Neo4j cho bước đầu (khi có store + node_id)
    edge_cache = {}
    if store is not None and node_id is not None and hasattr(store, "read"):
        from src.graph import engine
        for step in {c.chain[0] for c in candidates if c.chain}:
            try:
                edge_cache[step] = bool(engine.has_first_step_edges(store, [node_id], step, ontology, min_confidence))
            except Exception:
                edge_cache[step] = None

    rule_risks = tuple(getattr(rule_plan, "risks", ()) or ())
    rule_primary = tuple(nl.canonical_chain(rule_plan.chain, ontology)) if (rule_plan and rule_plan.chain) else None
    rule_alts = {
        tuple(nl.canonical_chain(a["chain"] if isinstance(a, dict) else a, ontology))
        for a in (getattr(rule_plan, "alternatives", None) or ())
    }

    scored = []
    for idx, cand in enumerate(candidates):
        if cand.intent != "relation":
            dense_feat = dense_scores[idx] if dense_scores is not None else 0.0
            from_rule = rule_plan is not None and rule_plan.intent == cand.intent and (
                cand.intent == "overview" or rule_plan.attribute == cand.attribute
            )
            rule_feat = (0.90 if not rule_risks else 0.45) if from_rule else 0.35
            intent_feat = 0.85
            if not rule_switch.enabled("rk_feat_rule"):
                rule_feat = 0.0
            total = 0.55 * rule_feat + intent_feat + (0.50 * dense_feat if dense_scores is not None else 0.0)
            cand.score = total
            cand.has_edge = None
            cand.features = {
                "rule": rule_feat, "schema": 0.0, "step_lex": 0.0,
                "dense": dense_feat, "answer_type": 0.0, "grammar_dir": 0.0,
                "hop": intent_feat, "graph": 0.0,
            }
            scored.append(cand)
            continue

        rels = [s.lstrip("^") for s in cand.chain]
        unique_rels = list(dict.fromkeys(rels))

        # 1. Điểm từ bộ luật
        if not rule_switch.enabled("rk_feat_rule"):
            rule_feat = 0.0
        elif cand.chain == rule_primary:
            rule_feat = 0.90 if not rule_risks else 0.45
        elif cand.chain in rule_alts:
            rule_feat = 0.40
        else:
            rule_feat = 0.0

        # 2. Điểm schema linking (trung bình điểm RRF + thưởng bao phủ seed)
        if rule_switch.enabled("rk_feat_schema"):
            schema_feat = sum(rel_scores.get(r, 0.0) for r in unique_rels) / len(unique_rels)
            if seed_set:
                cover = len(seed_set & set(unique_rels)) / len(seed_set)
                schema_feat = 0.70 * schema_feat + 0.30 * cover
        else:
            schema_feat = 0.0

        # 3. Khớp từ vựng với mô tả bước CÓ CHIỀU
        doc_tokens = _tokens(docs[idx], unaccented)
        lex_feat = _jaccard_overlap(q_tokens, doc_tokens) if rule_switch.enabled("rk_feat_step_lex") else 0.0

        # 4. Dense cosine (nếu có bge-m3 / embedding)
        dense_feat = dense_scores[idx] if dense_scores is not None else 0.0

        # 5. Khớp loại node đáp án (answer_type)
        end_types = set(query.position_types(list(cand.chain), ontology)[-1])
        if rule_switch.enabled("rk_feat_answer_type") and answer_types:
            ans_feat = 0.35 if (end_types & answer_types) else -0.45
        else:
            ans_feat = 0.0

        # 6. Tín hiệu ngữ pháp chiều cho quan hệ bất đối xứng cùng loại (Người-Người, Công ty-Công ty, Địa điểm-Địa điểm)
        dir_feat = _direction_signal(question, span, cand.chain, ontology, unaccented, seg_hints) if rule_switch.enabled("rk_feat_direction") else 0.0

        # 7. Ưu tiên số bước theo dấu hiệu câu
        if rule_switch.enabled("rk_feat_hop_prior"):
            seeds_competing = any(seed_set <= cp for cp in semantic.CONFUSABLE_PAIRS) or (frozenset(seed_set) in competing_pairs)
            if len(cand.chain) == 1:
                hop_feat = -0.10 if (multihop_cue and len(seed_set) >= 2 and not seeds_competing) else 0.10
            else:
                # Đường đi 2 bước hợp lệ: thưởng rõ cho bước ghép có tên hoặc khi có 2 quan hệ riêng biệt (không phải cặp cạnh tranh)
                if multihop_cue:
                    if tuple(cand.chain) in compound_labels or tuple(cand.chain) in seg_hints:
                        hop_feat = 0.25
                    elif len(unique_rels) == 2 and all(r in seed_set for r in unique_rels) and not seeds_competing:
                        hop_feat = 0.22
                    else:
                        hop_feat = -0.05
                else:
                    hop_feat = -0.25
        else:
            hop_feat = 0.0

        # 8. Bằng chứng cạnh trên đồ thị (nếu có Neo4j)
        has_edge = edge_cache.get(cand.chain[0])
        if not rule_switch.enabled("rk_feat_graph_edge"):
            graph_feat = 0.0
        elif has_edge is True:
            graph_feat = 0.30
        elif has_edge is False:
            graph_feat = -0.35
        else:
            graph_feat = 0.0

        total = (
            0.55 * rule_feat
            + 0.75 * schema_feat
            + 0.55 * lex_feat
            + (0.50 * dense_feat if dense_scores is not None else 0.0)
            + ans_feat
            + dir_feat
            + hop_feat
            + graph_feat
        )
        cand.score = total
        cand.has_edge = has_edge
        cand.features = {
            "rule": rule_feat, "schema": schema_feat, "step_lex": lex_feat,
            "dense": dense_feat, "answer_type": ans_feat, "grammar_dir": dir_feat,
            "hop": hop_feat, "graph": graph_feat,
        }
        scored.append(cand)

    # Khi hòa điểm: ưu tiên đường ngắn hơn, rồi ưu tiên chiều xuôi trước chiều ngược (tránh '^' < 'a' theo ASCII)
    scored.sort(key=lambda c: (-round(c.score, 6), len(c.chain), tuple(s.startswith("^") for s in c.chain), c.chain))
    top = scored[:max_candidates]

    # Softmax hiệu chỉnh theo temperature -> xác suất và biên top1 - top2
    _assign_probs(top, temperature)

    top1_prob = top[0].prob
    top2_prob = top[1].prob if len(top) > 1 else 0.0
    margin = max(0.0, top1_prob - top2_prob)
    result = RankResult(tuple(top), round(margin, 4), round(top1_prob, 4), round(top2_prob, 4),
                        linking, answer_types, rule_risks)
    return rerank_if_needed(question, ontology, result, span, reranker, margin_threshold, rerank_top_k,
                            entity_names, temperature)


def _has_unsafe_risk(question, span, risks):
    if any(r.startswith(nl.UNSAFE_RISKS) for r in (risks or ())):
        return True
    if rule_switch.enabled("nl_risk_ambiguous_syllables") and vn_nlp.ambiguous_tokens(question, (span,) if span else ()):
        tokens = {a["token"] for a in vn_nlp.ambiguous_tokens(question, (span,) if span else ())}
        if tokens & nl.RISKY_SYLLABLES:
            return True
    return False


_SHOWN_ATTRIBUTES = frozenset({"age", "birth", "birth_place", "revenue", "wealth", "salary"})


def _sync_gender_filters(question, plan, index, ontology, rule_plan, span):
    """Đảm bảo lọc giới tính không bị rơi khi chọn chiều khác hoặc khi rule_parse thất bại."""
    if plan.intent != "relation" or not plan.chain or plan.node_filters:
        return
    names = [s.lstrip("^") for s in plan.chain]
    if rule_plan is not None and rule_plan.node_filters and rule_plan.chain:
        if [s.lstrip("^") for s in rule_plan.chain] == names:
            nf = [dict(f) for f in rule_plan.node_filters]
            if query.check_node_filters(plan.chain, nf) is None:
                plan.node_filters = nf
                return
    if index is None or not getattr(index, "has_gender", lambda: False)():
        return
    start, end = span if span is not None else (0, 0)
    for seg in nl._segments(question, start, end, ontology, True):
        for opt_idx, opt in enumerate(seg.options):
            if [s.lstrip("^") for s in opt] == names:
                nf = [dict(f) for f in seg.filters_of(opt_idx)]
                if nf and query.check_node_filters(plan.chain, nf) is None:
                    plan.node_filters = nf
                    return


def _finalize_plan(question, plan, index, ontology, rule_plan=None, span=None):
    """Hàm chốt chung cho mọi nhánh của rank_parse:
      1. Chặn chức vụ đã thôi (check_former_holder) và quan hệ bị phủ định (check_negated).
      2. Đồng bộ bộ lọc cạnh (reconcile_filters) và bộ lọc giới tính (node_filters).
      3. Giữ thuộc tính hiển thị (attribute) và ghi chú của luật (notes).
      4. Loại phương án dự phòng trùng chuỗi chính hoặc bỏ bộ lọc.
    """
    plan = nl.check_negated(question, nl.check_former_holder(question, plan), ontology)
    if index is not None and plan.intent == "relation" and plan.chain:
        plan = nl.reconcile_filters(question, plan, index, ontology)
    if rule_switch.enabled("rk_sync_gender_and_attr"):
        _sync_gender_filters(question, plan, index, ontology, rule_plan, span)
    if rule_switch.enabled("rk_sync_gender_and_attr") and plan.intent == "relation" and plan.attribute is None:
        if rule_plan is not None and rule_plan.intent == "relation" and rule_plan.attribute is not None:
            plan.attribute = rule_plan.attribute
        else:
            accented = not vn_nlp.is_unaccented(question, (span,) if span else ())
            mask_spans = [span] if span is not None else []
            if plan.filters and index is not None:
                try:
                    flt = nl._find_filter(question, span[0] if span else 0, span[1] if span else 0, index)
                except nl.ParseError:
                    flt = None
                if flt:
                    mask_spans.append((flt["start"], flt["end"]))
            shown = nl._attribute(nl._mask(question, mask_spans), accented)
            if shown and shown[0] in _SHOWN_ATTRIBUTES:
                plan.attribute = shown[0]
    if rule_plan is not None and rule_plan.notes:
        for note in rule_plan.notes:
            if note not in plan.notes:
                plan.notes.append(note)
    if plan.intent != "relation" or not plan.chain:
        plan.alternatives = []
        return plan
    primary_canon = tuple(nl.canonical_chain(plan.chain, ontology))
    has_filter = bool(plan.filters or plan.node_filters)
    cleaned, seen_alts = [], set()
    for alt in plan.alternatives or ():
        if isinstance(alt, dict):
            a_chain = list(alt["chain"])
            a_flt = [dict(f) for f in (alt.get("filters") or ())]
            a_nf = [dict(f) for f in (alt.get("node_filters") or ())]
        else:
            a_chain, a_flt, a_nf = list(alt), [], []
        if not a_chain:
            continue
        a_canon = tuple(nl.canonical_chain(a_chain, ontology))
        if a_canon == primary_canon:
            continue
        if rule_switch.enabled("rk_alt_selection") and has_filter and not (a_flt or a_nf):
            continue
        f_key = tuple(sorted((f["step"], f["attribute"], f["value"]) for f in a_flt))
        nf_key = tuple(sorted((f["step"], f["attribute"], f["value"]) for f in a_nf))
        key = (a_canon, f_key, nf_key)
        if key in seen_alts:
            continue
        seen_alts.add(key)
        cleaned.append({"chain": a_chain, "filters": a_flt, "node_filters": a_nf} if (a_flt or a_nf) else a_chain)
    plan.alternatives = cleaned
    return plan


def _filter_keys(filters):
    return sorted((f["step"], f["attribute"], resolve.fold(str(f["value"]))) for f in filters or ())


def same_reading(plan, rule_plan, ontology):
    """Kế hoạch cuối có đúng là cách đọc của luật không (cùng ý định, chuỗi, bộ lọc, thuộc tính)."""
    if rule_plan is None or plan.intent != rule_plan.intent:
        return False
    if plan.intent == "attribute":
        return plan.attribute == rule_plan.attribute
    return (nl.canonical_chain(plan.chain, ontology) == nl.canonical_chain(rule_plan.chain, ontology)
            and _filter_keys(plan.filters) == _filter_keys(rule_plan.filters)
            and _filter_keys(plan.node_filters) == _filter_keys(rule_plan.node_filters))


def _routed(plan, stage, rule_plan, ontology, **detail):
    """Ghi Plan.route. Kế hoạch trùng cách đọc của luật thì mang theo các đoạn luật đã nhận ra (Plan.spans).

    why: no_entity, no_candidates (LLM lập kế hoạch vì không có gì để xếp hạng); guard (xếp hạng bỏ bớt ý luật đã đọc rõ);
    attribute_without_llm; low_margin, unsafe (vì sao chuyển LLM chọn); none_chosen (LLM không chọn ứng viên nào)."""
    used = same_reading(plan, rule_plan, ontology)
    plan.route = {"stage": stage, "rule_used": used, "rule_read": rule_plan is not None, **detail}
    plan.spans = list(rule_plan.spans) if used else []
    return plan


def full_menu(ontology, start_types, existing=(), store=None, node_id=None, min_confidence=0.5):
    """Mọi bước 1 bước có chiều và bước ghép hợp với loại node xuất phát, trừ chuỗi đã có trong `existing` (dict ứng viên).

    Khi có `store` + `node_id` duy nhất, gắn thêm `has_edge` (bằng chứng cạnh thật ở bước đầu) và đưa bước có cạnh lên trước.
    """
    seen = {tuple(c.get("chain") or ()) for c in existing}
    types = set(start_types or ())
    out = []
    entries = [(v["src"], [v["step"]], v["label"]) for v in pick.vocabulary(ontology)]
    entries += [(c["src"], list(c["steps"]), c["label"]) for c in pick.compound_vocabulary(ontology)]
    for src, chain, label in entries:
        if types and not types & set(src):
            continue
        canon = tuple(nl.canonical_chain(chain, ontology))
        if canon in seen or nl.check_chain(list(canon), ontology, types or None) is not None:
            continue
        seen.add(canon)
        out.append({"chain": list(canon), "label": label, "source": "full_menu", "filters": [], "node_filters": [],
                    "intent": "relation", "has_edge": None})
    if out and store is not None and node_id is not None and hasattr(store, "read"):
        from src.graph import engine
        edge_cache = {}
        for item in out:
            step = item["chain"][0]
            if step not in edge_cache:
                try:
                    edge_cache[step] = bool(engine.has_first_step_edges(store, [node_id], step, ontology, min_confidence))
                except Exception:
                    edge_cache[step] = None
            item["has_edge"] = edge_cache[step]
        out.sort(key=lambda c: 0 if c["has_edge"] is True else 1 if c["has_edge"] is None else 2)
    return out


def rank_parse(question, index, ontology, client=None, store=None, selector=nl.DEFAULT_SELECTOR,
               subschema=nl.DEFAULT_SUBSCHEMA,
               margin_threshold=DEFAULT_MARGIN_THRESHOLD, min_confidence=0.5, embed=None,
               reranker=None, rerank_top_k=RERANK_TOP_K, rerank_margin_threshold=None):
    """Định tuyến hướng B -> (tầng 1.5) -> E -> LLM đầy đủ.

    reranker: None tắt tầng 1.5; "env" lấy cấu hình RERANK_* (không cấu hình thì cũng tắt); hoặc một hàm
    (query, documents) -> list[float] | None.

      1. Chạy bộ luật để lấy đề cử (kể cả khi có risks, hoặc intent overview/attribute), hoặc tra thực thể qua find_entity_span.
      2. Nếu luật nhận ra OutOfScope -> dừng ngay, 0 lượt gọi LLM.
      3. Xếp hạng mọi ứng viên hợp kiểu (chuỗi 1–2 bước lẫn intent overview/attribute, kèm bằng chứng cạnh nếu có Neo4j).
      4. Nếu margin >= margin_threshold và không có rủi ro phủ định/không dấu nguy hiểm -> tự quyết (0 lượt gọi LLM).
      4b. Biên thấp hoặc rủi ro, có reranker -> chấm lại top-K; biên mới >= rerank_margin_threshold và an toàn thì tự quyết.
      5. Không có LLM và biên thấp/có rủi ro -> từ chối tự quyết (ParseError kèm gợi ý) thay vì đoán top-1.
      6. Có LLM: gọi hướng E `pick.choose_plan()` chọn trên top-K ứng viên; nếu trả NONE -> lùi về `nl._parse_llm()`.
      7. Mọi nhánh trả Plan đều đi qua `_finalize_plan` chung.
    """
    rule_plan = None
    rule_error = None
    try:
        rule_plan = nl.rule_parse(question, index, ontology)
    except nl.OutOfScope:
        raise
    except nl.ParseError as err:
        rule_error = str(err)

    # Tìm thực thể xuất phát & span
    entity = None
    candidates = None
    span = None
    if rule_plan is not None:
        entity, candidates = rule_plan.entity, rule_plan.candidates
        if candidates is None and entity and index is not None:
            candidates = resolve.resolve(index, entity)[1]
        span = locate_entity(question, [entity])
        if span is None and entity:
            pos = nl._folded(question).find(nl._folded(entity))
            if pos >= 0:
                span = (pos, pos + len(entity))
    elif rule_switch.enabled("rk_fallback_entity_span"):
        hit = nl.find_entity_span(question, index)
        if hit:
            span = (hit[0], hit[1])
            entity, candidates = hit[2], hit[3]

    # Câu không thấy thực thể nào trên graph hoặc câu bị phủ định quan hệ chính
    if not entity or not candidates:
        if client is None:
            raise nl.ParseError(rule_error or "không tìm thấy thực thể nào của graph trong câu hỏi")
        plan = nl._parse_llm(question, client, ontology, index, selector, subschema)
        return _routed(plan, "llm", rule_plan, ontology, why="no_entity"), [
            f"ranker: {rule_error or 'không thấy thực thể'}"
        ]

    start_types = {c["node_type"] for c in candidates}
    unique_node_id = candidates[0]["node_id"] if len(candidates) == 1 else None
    if reranker == "env":
        reranker = rerank.default_reranker()
    if rerank_margin_threshold is None:
        rerank_margin_threshold = DEFAULT_RERANK_MARGIN_THRESHOLD
    ranked = rank_candidates(
        question, ontology, start_types=start_types, span=span, rule_plan=rule_plan,
        store=store, node_id=unique_node_id, min_confidence=min_confidence, embed=embed,
        reranker=reranker, rerank_top_k=rerank_top_k, margin_threshold=margin_threshold, entity_names=(entity,),
    )

    if not ranked.candidates:
        if client is None:
            raise nl.ParseError(rule_error or "không sinh được đường đi ứng viên hợp kiểu nào")
        plan = nl._parse_llm(question, client, ontology, index, selector, subschema)
        return _routed(plan, "llm", rule_plan, ontology, why="no_candidates"), [
            "ranker: không có đường đi ứng viên hợp kiểu"
        ]

    unsafe = _is_unsafe(question, ontology, span, ranked.risks) if rule_switch.enabled("rk_unsafe_gate") else False
    threshold = (rerank_margin_threshold if ranked.reranked else margin_threshold) if rule_switch.enabled("rk_margin_gate") else 0.0
    trace = list(ranked.candidates[:RERANK_TOP_K])

    top1 = ranked.best
    rule_chain = tuple(nl.canonical_chain(rule_plan.chain, ontology)) if rule_plan is not None and rule_plan.chain else None
    sure = rule_chain is not None and not rule_plan.risks
    # Ranker được đổi chuỗi của luật (luật chắc vẫn có thể đọc sai "đồng nghiệp"), nhưng không được BỎ BỚT phần câu hỏi mà luật
    # đã đọc rõ: một bước ("cấp dưới của cấp trên") hay một bộ lọc.
    if rule_switch.enabled("rk_sure_rule_guard") and sure and top1.chain != rule_chain and (
            len(top1.chain) < len(rule_chain)
            or (rule_plan.filters or rule_plan.node_filters) and not (top1.filters or top1.node_filters)):
        rule_plan.ranked = trace
        plan = _finalize_plan(question, rule_plan, index, ontology, rule_plan, span)
        return _routed(plan, "rules", rule_plan, ontology,
                       why="guard"), [
            f"ranker đề xuất {' → '.join(top1.chain) or top1.intent}, bỏ bớt ý của câu hỏi: dùng kế hoạch của luật"
        ]

    def alternatives(chain, filtered, others):
        """Phương án khác khi kết quả rỗng. KHÔNG bao giờ lùi về một đường bỏ bộ lọc: đó là trả lời một câu hỏi khác."""
        if not chain:
            return []
        if not rule_switch.enabled("rk_alt_selection"):
            return others
        if sure and tuple(chain) == rule_chain:
            return list(rule_plan.alternatives)
        return [] if filtered else others

    def as_alternative(chain, filters, node_filters):
        if not filters and not node_filters:
            return list(chain)
        return {"chain": list(chain), "filters": [dict(f) for f in filters], "node_filters": [dict(f) for f in node_filters]}

    # 1) Biên đủ lớn và an toàn -> tự quyết KHÔNG gọi LLM
    if ranked.margin >= threshold and not unsafe:
        alts = alternatives(top1.chain, top1.filters or top1.node_filters, [
            as_alternative(c.chain, c.filters, c.node_filters) for c in ranked.candidates[1:3]
            if c.intent == "relation" and c.chain and (
                not rule_switch.enabled("rk_alt_selection") or (c.prob >= 0.22 and (top1.prob - c.prob) <= 0.18)
            )])
        plan = nl.Plan(
            entity=entity,
            chain=list(top1.chain),
            parser="ranker_rerank" if ranked.reranked else "ranker",
            ranked=trace,
            entity_types=sorted(start_types),
            candidates=candidates,
            alternatives=alts,
            intent=top1.intent,
            attribute=top1.attribute if top1.intent == "attribute" else None,
            filters=[dict(f) for f in top1.filters],
            node_filters=[dict(f) for f in top1.node_filters],
            explanation=(f"xếp hạng {'+ reranker ' if ranked.reranked else ''}tự quyết "
                         f"(biên {ranked.margin:.2f}, p={top1.prob:.2f})"),
        )
        plan = _finalize_plan(question, plan, index, ontology, rule_plan, span)
        return _routed(plan, plan.parser, rule_plan, ontology, margin=ranked.margin, threshold=threshold,
                       options=len(ranked.candidates)), []

    # 1c) Ngân hàng câu ví dụ (qbank.py): k câu đã biết gần nhất bỏ phiếu, không gọi LLM. Bỏ qua câu có rủi ro đảo nghĩa,
    # câu có bộ lọc (ngân hàng chỉ giữ chuỗi) và câu hỏi thuộc tính / tổng quan.
    masked = mask_entities(question, span, (entity,)) if span else None
    knn_ok = (rule_switch.enabled("rk_qbank") and masked is not None and not unsafe
              and top1.intent == "relation" and not (top1.filters or top1.node_filters)
              and not (rule_plan is not None and (rule_plan.intent != "relation" or rule_plan.filters or rule_plan.node_filters)))
    knn = qbank.default().lookup(masked, ontology, start_types) if knn_ok else None
    if knn and knn["accepted"]:
        evidence = {tuple(c.chain): c.has_edge for c in ranked.candidates if c.intent == "relation"}
        if evidence.get(tuple(knn["chain"])) is False and any(v is True for v in evidence.values()):
            knn["accepted"], knn["match"] = False, "no_edge"  # chuỗi giống câu ví dụ nhưng thực thể này không có cạnh nào
    knn_detail = {"knn": {k: knn[k] for k in ("share", "sim", "accepted", "match")}} if knn else {}
    if knn and knn["accepted"]:
        chain = list(knn["chain"])
        others = [as_alternative(c.chain, c.filters, c.node_filters) for c in ranked.candidates[:3]
                  if c.intent == "relation" and c.chain and list(c.chain) != chain and not (c.filters or c.node_filters)]
        plan = nl.Plan(
            entity=entity,
            chain=chain,
            parser="ranker_knn",
            ranked=trace,
            entity_types=sorted(start_types),
            candidates=candidates,
            alternatives=alternatives(chain, False, others[:2]),
            explanation=(f"giống câu ví dụ «{knn['neighbours'][0]['q']}» (độ giống {knn['sim']:.2f}, "
                         f"{knn['share']:.0%} phiếu trong {len(knn['neighbours'])} câu gần nhất)"),
        )
        plan = _finalize_plan(question, plan, index, ontology, rule_plan, span)
        return _routed(plan, "knn", rule_plan, ontology, margin=ranked.margin, threshold=threshold,
                       neighbours=knn["neighbours"][:3], **knn_detail), []

    def learn(plan, choice, chosen=None):
        """Đánh dấu quyết định của LLM (hướng E) để engine đưa vào hàng chờ đồng thuận SAU KHI truy vấn có kết quả (engine.answer).

        Chỉ học khi LLM chọn chắc (biên logprobs >= qbank.LEARN_MIN_MARGIN), câu không có rủi ro đảo nghĩa, không có bộ lọc
        và ứng viên không bị báo 0 cạnh thật (`has_edge is False`). LLM tự lập kế hoạch (bước 3) thì không học.
        """
        if (rule_switch.enabled("rk_qbank_learn") and masked is not None and not unsafe and plan.chain
                and choice.get("used_logprobs") and choice.get("margin", 0.0) >= qbank.LEARN_MIN_MARGIN
                and (chosen is None or chosen.get("has_edge") is not False)
                and (plan.intent or "relation") == "relation" and not plan.filters and not plan.node_filters
                and nl.check_chain(list(plan.chain), ontology, start_types) is None):
            plan.route["learn"] = {"q": masked, "chain": nl.canonical_chain(list(plan.chain), ontology)}

    # 1b) Không có LLM nhưng biên thấp hoặc có rủi ro -> không đoán bừa ứng viên đầu
    if client is None:
        # Câu hỏi thuộc tính có rủi ro mà luật đã nhận ra và vẫn đứng đầu: giữ hành vi của auto (trả kèm ghi chú kiểm lại)
        if rule_switch.enabled("rk_attr_fallback_no_llm") and rule_plan is not None and rule_plan.intent == "attribute" and top1.intent == "attribute":
            rule_plan.ranked = trace
            if rule_plan.risks:
                note = nl._risk_note(rule_plan)
                if note not in rule_plan.notes:
                    rule_plan.notes.append(note)
            plan = _finalize_plan(question, rule_plan, index, ontology, rule_plan, span)
            return _routed(plan, "rules", rule_plan, ontology, margin=ranked.margin, threshold=threshold,
                           why="attribute_without_llm"), []
        hints = "; ".join(c.label for c in trace[:3])
        if unsafe:
            reason = "; ".join(ranked.risks) or "phủ định hoặc từ không dấu nhiều nghĩa"
            raise nl.ParseError(f"câu hỏi có rủi ro ngữ nghĩa ({reason}), không tự quyết khi chưa bật LLM; "
                                f"các cách hiểu gần nhất: {hints}")
        raise nl.ParseError(f"không đủ chắc để tự quyết khi chưa bật LLM (biên {ranked.margin:.2f} < {threshold:.2f}); "
                            f"hãy diễn đạt rõ hơn hoặc bật LLM (gần nhất: {hints})")

    # 2) Biên thấp hoặc có rủi ro -> chuyển top-K ứng viên sang hướng E (choose_plan + logprobs)
    top_k = [c.as_dict() for c in trace]
    offered = len(top_k)
    choice = pick.choose_plan(question, top_k, client, ontology=ontology, entity=entity)
    chosen = choice.get("chosen")
    if chosen is None and choice.get("choice_id") != "OUT_OF_SCOPE" and rule_switch.enabled("rk_e_full_menu"):
        # Kiểu Pangu: top-K của ranker có thể thiếu đáp án đúng (thiếu cụm từ trong lexicon). Đưa MỌI bước 1 bước hợp kiểu
        # (và bước ghép) theo ontology (kèm has_edge khi có store) cho LLM chọn lại trước khi lùi về LLM đầy đủ.
        menu = full_menu(ontology, start_types, top_k, store=store, node_id=unique_node_id, min_confidence=min_confidence)
        if menu:
            offered = len(top_k) + len(menu)
            choice = pick.choose_plan(question, top_k + menu, client, ontology=ontology, entity=entity)
            chosen = choice.get("chosen")
    if chosen is not None:
        chosen_intent = chosen.get("intent") or "relation"
        chosen_chain = list(chosen.get("chain") or [])
        alts = alternatives(chosen_chain, chosen.get("filters") or chosen.get("node_filters"), [
            as_alternative(c["chain"], c.get("filters") or (), c.get("node_filters") or ())
            for c, p in choice["ranked"][1:3]
            if c is not chosen and (c.get("intent") or "relation") == "relation" and c.get("chain") and p >= 0.18])
        plan = nl.Plan(
            entity=entity,
            chain=chosen_chain,
            parser="ranker_e",
            ranked=trace,
            entity_types=sorted(start_types),
            candidates=candidates,
            alternatives=alts,
            intent=chosen_intent,
            attribute=chosen.get("attribute") if chosen_intent == "attribute" else None,
            filters=[dict(f) for f in chosen.get("filters") or ()],
            node_filters=[dict(f) for f in chosen.get("node_filters") or ()],
            explanation=choice.get("reason") or f"hướng E chọn {choice['choice_id']} (biên {choice['margin']:.2f})",
        )
        plan = _finalize_plan(question, plan, index, ontology, rule_plan, span)
        _routed(plan, "ranker_e", rule_plan, ontology, margin=ranked.margin, threshold=threshold,
                options=offered, why="unsafe" if unsafe else "low_margin", **knn_detail)
        learn(plan, choice, chosen)
        return plan, [
            f"ranker biên thấp ({ranked.margin:.2f} < {threshold:.2f}) -> chuyển hướng E ({choice['choice_id']})"
        ]

    # 3) Hướng E báo NONE (không ứng viên nào phù hợp / ngoài phạm vi / thuộc tính) -> lùi về LLM đầy đủ
    plan = nl._parse_llm(question, client, ontology, index, selector, subschema)
    plan.ranked = trace
    plan = _finalize_plan(question, plan, index, ontology, rule_plan, span)
    _routed(plan, "llm", rule_plan, ontology, margin=ranked.margin, threshold=threshold, options=offered,
            why="none_chosen", **knn_detail)
    return plan, [
        f"ranker biên thấp ({ranked.margin:.2f}) -> hướng E chọn NONE -> chuyển llm"
    ]
