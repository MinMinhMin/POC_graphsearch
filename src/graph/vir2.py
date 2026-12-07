"""Bộ chọn ví dụ few-shot động theo hướng ViR² có mở rộng cho Knowledge Graph (src/graph/vir2.py).

Lấy cảm hứng từ:
  - ViText2SQL (EMNLP Findings 2020): tách cụm từ ghép tiếng Việt, đặc trưng cú pháp/từ loại, bảo toàn phủ định & giới tính.
  - ViR² (VJSTE / ViPERSQL): che tên thực thể (entity masking), kết hợp độ tương đồng ngữ nghĩa + cú pháp, chọn tập ví dụ
    bằng tìm kiếm chùm có tối ưu đa dạng (beam-guided diversity selection).
  - Mở rộng riêng cho đồ thị (Graph-aware ViR²):
      * lọc cứng theo ontology đang nạp (không đưa ví dụ Company vào graph chỉ có Person và ngược lại);
      * tính tương thích lược đồ (schema compatibility) và tương đồng cấu trúc đồ thị (số bước ước lượng, chiều quan hệ,
        lọc giới tính, lọc thuộc tính cạnh, ý định ngoài phạm vi khi câu hỏi rơi vào quan hệ không có trong ontology);
      * thưởng đối chứng (contrastive bonus) để kéo cặp ngược chiều (ví dụ superior_of và ^superior_of) hoặc cặp quan hệ dễ
        nhầm lẫn (spouse_of vs partner_of, collaborates_with vs same_group_as) vào cùng một prompt.

Hoạt động thuần Python (in-memory, không cần GPU/JVM hay vector DB ngoài), độ trễ cỡ vài ms cho kho ~60-200 ví dụ.
Từ ghép và từ loại lấy từ vn_nlp.py; vectơ nhúng (embed.py) là tùy chọn: chỉ dùng khi .env có CLOUD_EMBED_MODEL, kho ví dụ nhúng
một lần và lưu đĩa; thiếu hoặc lỗi thì dùng BM25 + char n-gram + khái niệm.
Kho ví dụ = ví dụ viết trong code bên dưới + examples.yaml (kiểm lúc nạp).
Hỗ trợ 4 chế độ cấu hình độc lập để chạy ablation trên nlbench:
  fixed       không chèn ví dụ động (chỉ giữ ví dụ tĩnh trong prompt gốc)
  semantic    chỉ chọn theo độ tương đồng ngữ nghĩa (BM25 + char 3-gram + khái niệm đồng nghĩa tiếng Việt)
  vir2        ViR² gốc: ngữ nghĩa + cú pháp (vị trí thực thể, bị động, mệnh đề "là ... của") + beam diversity
  graph_vir2  ViR² + mở rộng đồ thị (tương thích ontology, cấu trúc hop/giới tính/bộ lọc, thưởng đối chứng)
"""
from __future__ import annotations

import functools
import math
import re
import unicodedata
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

import yaml

from src.graph import embed, resolve, semantic, vn_nlp

SELECTOR_MODES = ("fixed", "semantic", "vir2", "graph_vir2")
ENTITY_TOKEN = "[ENTITY]"
WORD = re.compile(r"\w+", re.UNICODE)

# Cặp quan hệ dễ nhầm lẫn trên đồ thị: khi một bên đã nằm trong tập ví dụ được chọn, bên kia được thưởng đối chứng nhẹ
# nếu cũng có liên quan tới câu hỏi. Nguồn: src/graph/lexicon.yaml (confusable).
CONFUSABLE_PAIRS = semantic.CONFUSABLE_PAIRS

@dataclass(frozen=True)
class ViR2Config:
    """Tham số cấu hình cho bộ chọn ví dụ ViR²; mọi trọng số có thể chỉnh cho ablation."""
    mode: str = "graph_vir2"          # fixed | semantic | vir2 | graph_vir2
    candidate_pool_size: int = 30
    k: int = 4
    beam_size: int = 5
    diversity_weight: float = 0.28
    alpha: float = 0.35               # trọng số ngữ nghĩa (semantic)
    beta: float = 0.25                # trọng số cú pháp (syntactic - lõi ViR²)
    gamma: float = 0.25               # trọng số tương thích lược đồ (schema compatibility - mở rộng graph)
    delta: float = 0.15               # trọng số cấu trúc đồ thị (graph structural similarity - mở rộng graph)
    min_relevance: float = 0.08       # ngưỡng tối thiểu để đa dạng hóa không kéo ví dụ lạc đề
    contrastive_bonus: float = 0.16   # thưởng khi kéo được cặp ngược chiều / cặp dễ nhầm lẫn

    def __post_init__(self):
        if self.mode not in SELECTOR_MODES:
            raise ValueError(f"chế độ selector không hợp lệ: {self.mode!r} (chọn trong {', '.join(SELECTOR_MODES)})")


@dataclass(frozen=True)
class Example:
    """Một ví dụ few-shot đã kiểm chứng (tách biệt với tập benchmark qua semantic_group_id)."""
    id: str
    question: str
    intent: str = "relation"                      # relation | overview | attribute | out_of_scope
    entity: str = "B"
    entity_type: str | None = "Person"
    chain: tuple[str, ...] = ()
    answer_type: str | None = "Person"
    filters: tuple[dict, ...] = ()                # ({"attribute": "role", "value": "chủ tịch"},)
    genders: tuple[tuple[int, str], ...] = ()     # ((bước đếm từ 1, "nam"|"nữ"),)
    attribute: str | None = None
    explanation: str = ""
    pattern: str = "single_forward"
    accented: bool = True
    semantic_group_id: str = ""
    masked_question: str = ""
    requires_absent: tuple[str, ...] = ()         # chỉ dùng (cho out_of_scope) khi các quan hệ này VẮNG trong ontology

    def __post_init__(self):
        if not self.masked_question:
            masked = _mask_placeholder(self.question, self.entity)
            object.__setattr__(self, "masked_question", masked)
        if not self.semantic_group_id:
            object.__setattr__(self, "semantic_group_id", f"bank_{self.id}")

    @property
    def relations(self) -> tuple[str, ...]:
        return tuple(step.lstrip("^") for step in self.chain)

    @property
    def hop_count(self) -> int:
        return len(self.chain)


def _norm(text: str) -> str:
    return unicodedata.normalize("NFC", text or "").strip().lower()


def _fold(text: str) -> str:
    return resolve.fold(_norm(text))


def _has_vietnamese_diacritics(text: str) -> bool:
    normed = _norm(text)
    return _fold(normed) != normed


def _mask_placeholder(question: str, entity: str) -> str:
    """Thay tên thực thể mẫu ("B", "công ty A", "C") bằng [ENTITY] để trích đặc trưng cú pháp thống nhất."""
    if not entity:
        return " ".join(question.split())
    pattern = re.compile(rf"(?<!\w){re.escape(entity)}(?!\w)", re.IGNORECASE | re.UNICODE)
    masked, n = pattern.subn(ENTITY_TOKEN, question, count=1)
    if n == 0:
        return " ".join(question.split())
    return " ".join(masked.split())


def mask_entity(question: str, span: tuple[int, int] | None) -> str:
    """Thay đoạn thực thể (start, end) trong câu hỏi thật bằng [ENTITY], giữ nguyên mọi hư từ và dấu câu."""
    if span is None:
        return " ".join(question.split())
    start, end = span
    masked = f"{question[:start]} {ENTITY_TOKEN} {question[end:]}"
    return " ".join(masked.split())


@functools.lru_cache(maxsize=None)
def _accent_regex(pattern: str) -> re.Pattern:
    """So theo dấu: chữ có dấu khớp chính nó hoặc không dấu; chữ không dấu chỉ khớp không dấu."""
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


# ---------------------------------------------------------------------------------------------------
# 1. Đặc trưng ngôn ngữ & cú pháp tiếng Việt (ViText2SQL + ViR²)

# Khái niệm ngữ nghĩa tiếng Việt -> (tên khái niệm, các quan hệ gợi ý, danh sách mẫu regex có dấu).
# Dùng để: (a) tăng hồi tưởng ngữ nghĩa cho từ đồng nghĩa ("đệ tử" <-> "học trò", "phu quân" <-> "chồng"),
# (b) ước lượng tập quan hệ ứng viên phía câu hỏi cho schema compatibility (không bao giờ dùng ground truth).
SEMANTIC_CONCEPTS = semantic.CONCEPTS

# Từ ghép ưu tiên để gán nhãn cú pháp (POS/structural tagger nhẹ, giữ đúng vị trí tương đối với [ENTITY]).
# Nguồn của cả ba bảng: src/graph/lexicon.yaml (selector.concepts, selector.tags, stopwords.selector).
_TAG_PATTERNS = semantic.TAGS

_FUNCTION_WORDS = semantic.STOPWORDS_SELECTOR

@dataclass(frozen=True)
class SyntacticFeatures:
    """Đặc trưng cú pháp và cấu trúc trích từ câu đã che thực thể (không dùng ground truth)."""
    masked: str
    tag_seq: tuple[str, ...]
    entity_position: str              # before | after | middle | none
    has_passive: bool
    has_copula_before_rel: bool
    of_depth: int
    has_shared: bool
    has_gender_m: bool
    has_gender_f: bool
    has_attr: bool
    has_overview: bool
    has_negation: bool
    has_former: bool
    has_extra_hop: bool
    accented: bool
    estimated_hops: int
    concepts: frozenset[str]
    candidate_relations: frozenset[str]
    content_tokens: frozenset[tuple[str, str]]    # (có dấu, bỏ dấu)
    char_ngrams: frozenset[str]
    pos_seq: tuple[str, ...] = ()                 # từ loại của câu đã tách từ ghép (vn_nlp)
    idioms: frozenset[str] = frozenset()          # cụm không dấu dễ hiểu sai


def _extract_concepts(masked: str) -> tuple[frozenset[str], frozenset[str]]:
    low = _norm(masked.replace(ENTITY_TOKEN, " "))
    concepts, relations = set(), set()
    accented = not vn_nlp.is_unaccented(masked.replace(ENTITY_TOKEN, " "))
    for cid, rels, pattern in SEMANTIC_CONCEPTS:
        if vn_nlp.search(pattern, low, accented):
            concepts.add(cid)
            relations.update(rels)
    return frozenset(concepts), frozenset(relations)


def _content_tokens(masked: str) -> frozenset[tuple[str, str]]:
    text = masked.replace(ENTITY_TOKEN, " ")
    words = WORD.findall(_norm(text))
    plain = [resolve.fold(w) for w in words]
    content = [p not in _FUNCTION_WORDS for p in plain]
    units = {(w, p) for w, p, c in zip(words, plain, content) if c}
    units |= {(f"{a} {b}", f"{pa} {pb}") for a, b, pa, pb, c1, c2 in
              zip(words, words[1:], plain, plain[1:], content, content[1:]) if c1 or c2}
    return frozenset(units)


def _char_ngrams(masked: str, n: int = 3) -> frozenset[str]:
    clean = " ".join(w for w in WORD.findall(_fold(masked.replace(ENTITY_TOKEN, " "))) if w not in _FUNCTION_WORDS)
    if not clean:
        return frozenset()
    padded = f" {clean} "
    if len(padded) < n:
        return frozenset({padded})
    return frozenset(padded[i:i + n] for i in range(len(padded) - n + 1))


def _pos_sequence(masked: str) -> tuple[str, ...]:
    text = masked.replace(ENTITY_TOKEN, "ENTITY")
    unaccented = vn_nlp.is_unaccented(masked.replace(ENTITY_TOKEN, " "))
    words = vn_nlp.segment(text)
    # chữ hoa đầu câu không phải tên riêng: tên đã được che
    return tuple(vn_nlp.pos_tag(w if w == "ENTITY" else w.lower(), unaccented) for w in words)


def _negated(masked: str) -> bool:
    """Có phủ định đứng trước một từ khác ("chưa cưới"); "... không?" cuối câu là từ hỏi."""
    return bool(vn_nlp.analyze(masked.replace(ENTITY_TOKEN, " ")).negations)


# Ví dụ lệch phủ định ("chưa từng hợp tác" cho câu khẳng định) hoặc dạy một cụm không dấu mà câu không có: hạ điểm ở MỌI chế độ,
# không thì chúng chiếm chỗ ví dụ đúng chỉ vì trùng chữ.
POLARITY_PENALTY = 0.6
IDIOM_PENALTY = 0.75
POS_WEIGHT = 0.25   # phần điểm cú pháp lấy từ chuỗi từ loại (hiệu chỉnh trên dev)


def _mismatch_factor(q: SyntacticFeatures, e: SyntacticFeatures) -> float:
    factor = 1.0 if q.has_negation == e.has_negation else POLARITY_PENALTY
    return factor * (IDIOM_PENALTY if e.idioms and not q.idioms else 1.0)


def extract_features(masked_question: str) -> SyntacticFeatures:
    """Trích chuỗi nhãn cú pháp + đặc trưng cấu trúc + khái niệm ngữ nghĩa từ câu đã che [ENTITY]."""
    normed = _norm(masked_question)
    ent_token_low = ENTITY_TOKEN.lower()
    spans: list[tuple[int, int, str]] = []
    taken: list[tuple[int, int]] = []

    def _overlaps(s: int, e: int) -> bool:
        return any(s < te and e > ts for ts, te in taken)

    # 1. Đánh dấu vị trí [ENTITY] trước
    pos = normed.find(ent_token_low)
    while pos >= 0:
        end = pos + len(ent_token_low)
        spans.append((pos, end, "ENT"))
        taken.append((pos, end))
        pos = normed.find(ent_token_low, end)

    # 2. Gán nhãn từ ghép theo thứ tự ưu tiên (an toàn chính tả: câu có dấu so đúng dấu)
    accented = not vn_nlp.is_unaccented(masked_question.replace(ENTITY_TOKEN, " "))
    for tag, pattern in _TAG_PATTERNS:
        for m in vn_nlp.finditer(pattern, normed, accented):
            if not _overlaps(m.start(), m.end()):
                spans.append((m.start(), m.end(), tag))
                taken.append((m.start(), m.end()))

    spans.sort(key=lambda x: x[0])
    tag_seq = tuple(tag for _, _, tag in spans)

    # Vị trí [ENTITY] so với cụm quan hệ chính (REL_NOUN / REL_VERB / GENDER_M / GENDER_F)
    ent_positions = [i for i, t in enumerate(tag_seq) if t == "ENT"]
    rel_positions = [i for i, t in enumerate(tag_seq) if t in ("REL_NOUN", "REL_VERB", "GENDER_M", "GENDER_F", "SHARED")]
    if not ent_positions or not rel_positions:
        entity_position = "none"
    else:
        ep = ent_positions[0]
        if ep < min(rel_positions):
            entity_position = "before"
        elif ep > max(rel_positions):
            entity_position = "after"
        else:
            entity_position = "middle"

    # Kiểm tra mẫu "ENT là <vai> của ai" (copula đứng giữa ENT và vai quan hệ)
    has_copula_before_rel = False
    if ent_positions and rel_positions:
        ep = ent_positions[0]
        after_rels = [r for r in rel_positions if r > ep]
        if after_rels and "COP" in tag_seq[ep + 1:after_rels[0]]:
            has_copula_before_rel = True

    concepts, cand_rels = _extract_concepts(masked_question)
    of_depth = tag_seq.count("PREP_OF")
    has_shared = "SHARED" in tag_seq
    has_gender_m = "GENDER_M" in tag_seq or "parent_male" in concepts or "spouse_male" in concepts
    has_gender_f = "GENDER_F" in tag_seq or "parent_female" in concepts or "spouse_female" in concepts
    has_attr = "ATTR" in tag_seq
    ends_who = len(tag_seq) >= 2 and tag_seq[-2:] == ("COP", "WH")
    has_overview = ("OVERVIEW" in tag_seq or ends_who) and not rel_positions and not has_attr and not cand_rels
    has_extra_hop = "EXTRA_HOP" in tag_seq

    # Ước lượng số bước từ tín hiệu phía câu hỏi (không dùng ground truth)
    is_two_hop_kin = bool(concepts & {"grandparent", "grandchild"})
    if has_overview or (has_attr and not rel_positions):
        estimated_hops = 0
    elif has_extra_hop and (has_shared or len(rel_positions) >= 2):
        estimated_hops = 3
    elif is_two_hop_kin or of_depth >= 2 or (has_shared and bool(cand_rels & {"works_for", "plays_for", "studied_at", "participates_in", "subsidiary_of"})):
        estimated_hops = 2
    elif len(rel_positions) >= 2 and not (has_gender_m or has_gender_f):
        estimated_hops = 2
    elif rel_positions or cand_rels:
        estimated_hops = 1
    else:
        estimated_hops = 0

    return SyntacticFeatures(
        masked=masked_question,
        tag_seq=tag_seq,
        entity_position=entity_position,
        has_passive="PASS" in tag_seq,
        has_copula_before_rel=has_copula_before_rel,
        of_depth=of_depth,
        has_shared=has_shared,
        has_gender_m=has_gender_m,
        has_gender_f=has_gender_f,
        has_attr=has_attr,
        has_overview=has_overview,
        has_negation="NEG" in tag_seq or _negated(masked_question),
        has_former="FORMER" in tag_seq,
        has_extra_hop=has_extra_hop,
        accented=_has_vietnamese_diacritics(masked_question.replace(ENTITY_TOKEN, "")),
        estimated_hops=estimated_hops,
        concepts=concepts,
        candidate_relations=cand_rels,
        content_tokens=_content_tokens(masked_question),
        char_ngrams=_char_ngrams(masked_question),
        pos_seq=_pos_sequence(masked_question),
        idioms=frozenset(p for p, _ in vn_nlp.idioms(masked_question.replace(ENTITY_TOKEN, " "))),
    )


# ---------------------------------------------------------------------------------------------------
# 2. Các hàm đo tương đồng: Ngữ nghĩa (BM25 + char n-gram + khái niệm), Cú pháp (ViR²), Đồ thị (Graph-aware)

def _lcs_ratio(a: tuple[str, ...], b: tuple[str, ...]) -> float:
    if not a or not b:
        return 0.0
    m, n = len(a), len(b)
    dp = [0] * (n + 1)
    for x in a:
        prev = 0
        for j, y in enumerate(b, 1):
            cur = dp[j]
            dp[j] = prev + 1 if x == y else max(dp[j], dp[j - 1])
            prev = cur
    return (2.0 * dp[n]) / (m + n)


def _jaccard(a: frozenset, b: frozenset) -> float:
    if not a or not b:
        return 0.0
    inter = len(a & b)
    return inter / len(a | b) if inter else 0.0


def syntactic_similarity(q: SyntacticFeatures, e: SyntacticFeatures) -> float:
    """Độ tương đồng cú pháp kiểu ViR² trong [0, 1]. Phân biệt mạnh chiều vị trí thực thể, bị động, "ENT là X của ai"."""
    seq_sim = _lcs_ratio(q.tag_seq, e.tag_seq)
    q_bi = frozenset(zip(q.tag_seq, q.tag_seq[1:]))
    e_bi = frozenset(zip(e.tag_seq, e.tag_seq[1:]))
    bi_sim = _jaccard(q_bi, e_bi)

    pos_match = 1.0 if q.entity_position == e.entity_position else (0.2 if "none" in (q.entity_position, e.entity_position) else 0.0)
    # Điểm bị động / copula / độ sâu chỉ nhân theo độ khớp chuỗi để câu khác hẳn cấu trúc không được cộng nền miễn phí.
    structural = (
        0.55 * pos_match
        + 0.15 * (1.0 if q.has_passive == e.has_passive else 0.0)
        + 0.15 * (1.0 if q.has_copula_before_rel == e.has_copula_before_rel else 0.0)
        + 0.15 * (1.0 if q.of_depth == e.of_depth else (0.4 if abs(q.of_depth - e.of_depth) == 1 else 0.0))
    )
    base = 0.45 * seq_sim + 0.25 * bi_sim + 0.30 * structural * (0.4 + 0.6 * seq_sim)
    # Cấu trúc từ loại trên câu đã tách từ ghép.
    return min(1.0, (1.0 - POS_WEIGHT) * base + POS_WEIGHT * _lcs_ratio(q.pos_seq, e.pos_seq))


class _BM25Index:
    """Chỉ mục BM25 nhẹ trong bộ nhớ trên kho ví dụ (hỗ trợ khớp theo dấu tiếng Việt)."""

    def __init__(self, features: list[SyntacticFeatures], k1: float = 1.2, b: float = 0.75):
        self.k1, self.b = k1, b
        self.docs = [f.content_tokens for f in features]
        self.n = max(1, len(self.docs))
        self.avgdl = sum(max(1, len(d)) for d in self.docs) / self.n
        df: Counter[str] = Counter()
        for doc in self.docs:
            for p in {plain for _, plain in doc}:
                df[p] += 1
        self.idf = {t: math.log(1.0 + (self.n - c + 0.5) / (c + 0.5)) for t, c in df.items()}

    def score(self, q_tokens: frozenset[tuple[str, str]], doc_idx: int) -> float:
        doc = self.docs[doc_idx]
        if not q_tokens or not doc:
            return 0.0
        exact = {w for w, _ in doc}
        folded_all = {p for _, p in doc}
        folded_plain = {p for w, p in doc if w == p}
        dl = max(1, len(doc))
        denom_base = self.k1 * (1.0 - self.b + self.b * dl / self.avgdl)
        total = 0.0
        seen: set[str] = set()
        for w, p in sorted(q_tokens):  # thứ tự cố định: set đổi thứ tự theo hash seed, mà token đầu tiên của cùng chữ bỏ dấu quyết định trọng số
            if p in seen:
                continue
            weight = 0.0
            if w in exact:
                weight = 1.0
            elif (p in folded_all and w == p) or p in folded_plain:
                weight = 0.85
            if weight > 0.0:
                seen.add(p)
                idf = self.idf.get(p, 0.5)
                tf = (2.0 if " " in p else 1.0) * weight
                total += idf * (tf * (self.k1 + 1.0)) / (tf + denom_base)
        return total


def semantic_similarity(
    q: SyntacticFeatures,
    e: SyntacticFeatures,
    bm25_norm: float,
    embed_sim: float | None = None,
) -> float:
    """Độ tương đồng ngữ nghĩa trong [0, 1]: kết hợp BM25 theo dấu + khái niệm đồng nghĩa tiếng Việt + char 3-gram (+ embedding tùy chọn)."""
    concept_sim = _jaccard(q.concepts, e.concepts)
    char_sim = _jaccard(q.char_ngrams, e.char_ngrams)
    idiom = 0.1 if q.idioms & e.idioms else 0.0
    if embed_sim is not None:
        return min(1.0, 0.35 * embed_sim + 0.30 * bm25_norm + 0.25 * concept_sim + 0.10 * char_sim + idiom)
    return min(1.0, 0.45 * bm25_norm + 0.40 * concept_sim + 0.15 * char_sim + idiom)


def schema_compatibility(
    q: SyntacticFeatures,
    example: Example,
    ontology,
    resolved_types: set[str] | None = None,
    has_edge_filter_cue: bool = False,
) -> float:
    """Độ tương thích lược đồ trong [0, 1] giữa câu hỏi và ví dụ trên ontology đang nạp."""
    ont_rels = set(ontology.relations)
    q_in_ont = q.candidate_relations & ont_rels
    q_missing_ont = q.candidate_relations - ont_rels

    # Câu hỏi nhắc tới quan hệ KHÔNG CÓ trong ontology (ví dụ "học ở trường nào" trên realb) -> ưu tiên ví dụ out_of_scope!
    if example.intent == "out_of_scope":
        if q_missing_ont and not q_in_ont:
            return 1.0
        if not q_in_ont and not q.has_overview and not q.has_attr:
            return 0.65
        return 0.05

    if example.intent == "overview":
        return 0.95 if q.has_overview else 0.1
    if example.intent == "attribute":
        return 0.95 if (q.has_attr and not q_in_ont) else 0.1

    # Ví dụ quan hệ: đối chiếu quan hệ ứng viên phía câu hỏi + loại thực thể + bộ lọc cạnh
    ex_rels = set(example.relations)
    rel_score = _jaccard(frozenset(q_in_ont), frozenset(ex_rels)) if q_in_ont else 0.2
    type_score = 0.5
    if resolved_types and example.entity_type:
        type_score = 1.0 if example.entity_type in resolved_types else 0.0
    elif example.entity_type is None:
        type_score = 0.5
    filter_score = 1.0 if bool(example.filters) == has_edge_filter_cue else 0.3
    return min(1.0, 0.65 * rel_score + 0.20 * type_score + 0.15 * filter_score)


def graph_structural_similarity(q: SyntacticFeatures, e: SyntacticFeatures, example: Example) -> float:
    """Độ tương đồng cấu trúc đồ thị trong [0, 1]: số bước, lọc giới tính, thuộc tính hiển thị, dấu tiếng Việt."""
    hop_diff = abs(q.estimated_hops - example.hop_count)
    hop_score = 1.0 if hop_diff == 0 else (0.45 if hop_diff == 1 else 0.1)

    q_has_gender = q.has_gender_m or q.has_gender_f
    e_has_gender = bool(example.genders)
    if q_has_gender and e_has_gender:
        ex_genders = {g for _, g in example.genders}
        gender_score = 1.0 if ((q.has_gender_m and "nam" in ex_genders) or (q.has_gender_f and "nữ" in ex_genders)) else 0.7
    elif not q_has_gender and not e_has_gender:
        gender_score = 1.0
    else:
        gender_score = 0.2

    attr_score = 1.0 if q.has_attr == bool(example.attribute) else 0.3
    accent_score = 1.0 if q.accented == example.accented else 0.5
    shared_score = 1.0 if q.has_shared == e.has_shared else 0.4
    return min(1.0, 0.35 * hop_score + 0.30 * gender_score + 0.15 * attr_score + 0.10 * accent_score + 0.10 * shared_score)


def _pair_similarity(a: Example, fa: SyntacticFeatures, b: Example, fb: SyntacticFeatures) -> float:
    """Mức trùng lặp giữa hai ví dụ trong [0, 1] để tối ưu đa dạng trong beam search."""
    if a.intent == b.intent and a.chain == b.chain and a.genders == b.genders and bool(a.filters) == bool(b.filters):
        return 0.95  # gần như trùng hoàn toàn về mẫu truy vấn
    chain_sim = _jaccard(frozenset(a.chain), frozenset(b.chain)) if (a.chain or b.chain) else (1.0 if a.intent == b.intent else 0.0)
    syn_sim = syntactic_similarity(fa, fb)
    pat_sim = 1.0 if a.pattern == b.pattern else 0.0
    return min(1.0, 0.50 * chain_sim + 0.30 * syn_sim + 0.20 * pat_sim)


def _is_contrastive(candidate: Example, selected: list[Example]) -> bool:
    """Ví dụ tạo cặp đối chứng giá trị với tập đã chọn: ngược chiều cùng quan hệ, cặp dễ nhầm lẫn, hoặc có/không giới tính."""
    if not candidate.chain:
        return False
    cand_rel = candidate.relations[0]
    for ex in selected:
        if not ex.chain:
            continue
        ex_rel = ex.relations[0]
        # 1. Ngược chiều cùng quan hệ có hướng (ví dụ superior_of vs ^superior_of)
        if len(candidate.chain) == 1 and len(ex.chain) == 1 and cand_rel == ex_rel and candidate.chain != ex.chain:
            return True
        # 2. Cặp quan hệ dễ nhầm lẫn (spouse_of vs partner_of, collaborates_with vs same_group_as, ...)
        if frozenset((cand_rel, ex_rel)) in CONFUSABLE_PAIRS and cand_rel != ex_rel:
            return True
        # 3. Đối chứng giới tính trên cùng chuỗi (ví dụ "cha của B" có nam vs "cha mẹ của B" không lọc)
        if candidate.chain == ex.chain and bool(candidate.genders) != bool(ex.genders):
            return True
    return False


# ---------------------------------------------------------------------------------------------------
# 3. Kho ví dụ chuẩn đã kiểm chứng (Verified Example Bank)

def _build_default_bank() -> tuple[Example, ...]:
    """Kho ví dụ phủ đủ realb (16 quan hệ người–người, 2 bước, giới tính, không dấu), mockb (tổ chức, bộ lọc, 2-3 bước),
    và các intent overview / attribute / out_of_scope. Mọi ví dụ dùng tên giả B / công ty A / C, tách biệt hoàn toàn với benchmark."""
    return (
        # --- REALB: 6 quan hệ có hướng (đủ cả xuôi, ngược, bị động, không dấu) ---
        Example("rb_sup_fwd_1", "B chỉ huy những ai?", chain=("superior_of",), pattern="single_forward",
                explanation="B đứng trước động từ, là người chỉ huy (nguồn): đi xuôi tới cấp dưới"),
        Example("rb_sup_rev_1", "Ai chỉ huy B?", chain=("^superior_of",), pattern="single_reverse",
                explanation="B đứng sau động từ, là người bị chỉ huy (đích): đi ngược tới cấp trên"),
        Example("rb_sup_fwd_2", "Thuộc cấp của B gồm những ai?", chain=("superior_of",), pattern="single_forward",
                explanation="thuộc cấp là người dưới quyền B: đi xuôi"),
        Example("rb_sup_rev_2", "B phuc vu duoi truong ai", chain=("^superior_of",), pattern="single_reverse", accented=False,
                explanation="gõ không dấu: B phục vụ dưới trướng ai, tìm cấp trên"),
        Example("rb_sup_rev_3", "Cấp trên của B là ai?", chain=("^superior_of",), pattern="single_reverse",
                explanation="cấp trên là nguồn của superior_of: đi ngược"),

        Example("rb_men_fwd_1", "B dạy những ai?", chain=("mentor_of",), pattern="single_forward",
                explanation="B là thầy (nguồn): đi xuôi tới học trò"),
        Example("rb_men_rev_1", "Ai dạy B?", chain=("^mentor_of",), pattern="single_reverse",
                explanation="B là học trò (đích): đi ngược tới thầy"),
        Example("rb_men_fwd_2", "hoc tro cua B la ai", chain=("mentor_of",), pattern="single_forward", accented=False,
                explanation="gõ không dấu: học trò của B, B là thầy nên đi xuôi"),
        Example("rb_men_rev_2", "thay day cua B la ai", chain=("^mentor_of",), pattern="single_reverse", accented=False,
                explanation="gõ không dấu: thầy dạy của B, đi ngược"),
        Example("rb_men_fwd_3", "Đệ tử của B gồm những ai?", chain=("mentor_of",), pattern="single_forward",
                explanation="đệ tử là học trò của B (đích của mentor_of): đi xuôi"),

        Example("rb_suc_fwd_1", "B kế vị ai?", chain=("successor_of",), pattern="single_forward",
                explanation="B là người kế vị (nguồn): đi xuôi tới người tiền nhiệm"),
        Example("rb_suc_rev_1", "Ai kế vị B?", chain=("^successor_of",), pattern="single_reverse",
                explanation="B là người tiền nhiệm (đích): đi ngược tới người kế vị"),
        Example("rb_suc_rev_2", "B được ai kế nhiệm?", chain=("^successor_of",), pattern="single_reverse",
                explanation="câu bị động: B là người được kế nhiệm (đích): đi ngược"),
        Example("rb_suc_rev_3", "nguoi ke nhiem cua B la ai", chain=("^successor_of",), pattern="single_reverse", accented=False,
                explanation="gõ không dấu: người kế nhiệm của B là nguồn của successor_of, đi ngược"),

        Example("rb_por_fwd_1", "B đóng vai ai?", chain=("portrays",), pattern="single_forward",
                explanation="B là diễn viên (nguồn): đi xuôi tới nhân vật"),
        Example("rb_por_rev_1", "Ai đóng vai B?", chain=("^portrays",), pattern="single_reverse",
                explanation="B là nhân vật (đích): đi ngược tới diễn viên"),
        Example("rb_por_rev_2", "dien vien nao tung hoa than thanh B", chain=("^portrays",), pattern="single_reverse", accented=False,
                explanation="gõ không dấu: diễn viên hóa thân thành B, đi ngược"),

        Example("rb_prf_fwd_1", "B thể hiện ca khúc của ai?", chain=("performs_work_of",), pattern="single_forward",
                explanation="B là người biểu diễn (nguồn): đi xuôi tới tác giả"),
        Example("rb_prf_rev_1", "Ai thể hiện ca khúc của B?", chain=("^performs_work_of",), pattern="single_reverse",
                explanation="B là tác giả (đích): đi ngược tới người biểu diễn"),
        Example("rb_prf_rev_2", "ai hat nhac cua B", chain=("^performs_work_of",), pattern="single_reverse", accented=False,
                explanation="gõ không dấu: người thể hiện tác phẩm của B, đi ngược"),

        # --- REALB: Quan hệ gia đình & giới tính (có đối chứng có/không giới tính + 2 bước) ---
        Example("rb_par_fwd_any", "B có mấy người con?", chain=("parent_of",), pattern="single_forward",
                explanation="B là cha hoặc mẹ (nguồn của parent_of): đi xuôi, không lọc giới tính"),
        Example("rb_par_fwd_f", "B có con gái không?", chain=("parent_of",), genders=((1, "nữ"),), pattern="gender_filter",
                explanation="con của B, lọc giới tính nữ"),
        Example("rb_par_fwd_m", "Con trai của B là ai?", chain=("parent_of",), genders=((1, "nam"),), pattern="gender_filter",
                explanation="con của B, lọc giới tính nam"),
        Example("rb_par_rev_any", "Cha mẹ của B là ai?", chain=("^parent_of",), pattern="single_reverse",
                explanation="cha mẹ của B: hỏi cả hai nên KHÔNG đặt lọc giới tính"),
        Example("rb_par_rev_any_na", "bo me B la ai", chain=("^parent_of",), pattern="single_reverse", accented=False,
                explanation="gõ không dấu: bố mẹ của B, đi ngược, không lọc giới tính"),
        Example("rb_par_rev_m", "ba cua B ten gi", chain=("^parent_of",), genders=((1, "nam"),), pattern="gender_filter", accented=False,
                explanation="gõ không dấu: ba (cha) của B, đi ngược và lọc nam"),
        Example("rb_par_rev_f", "Mẹ của B là ai?", chain=("^parent_of",), genders=((1, "nữ"),), pattern="gender_filter",
                explanation="mẹ của B: đi ngược ^parent_of và lọc giới tính nữ"),
        Example("rb_par_copula", "B là con trai của ai?", chain=("^parent_of",), pattern="single_reverse",
                explanation="B đứng trước 'là con trai': giới tính của B đã biết, hỏi cha mẹ nên KHÔNG lọc giới tính"),
        Example("rb_grand_m", "Ông nội của B là ai?", chain=("^parent_of", "^parent_of"),
                genders=((1, "nam"), (2, "nam")), pattern="two_hop_chain",
                explanation="cha của B (nam) rồi cha của người đó (nam): hai bước ^parent_of"),
        Example("rb_grand_f", "Bà ngoại của B là ai?", chain=("^parent_of", "^parent_of"),
                genders=((1, "nữ"), (2, "nữ")), pattern="two_hop_chain",
                explanation="mẹ của B (nữ) rồi mẹ của người đó (nữ): hai bước ^parent_of"),
        Example("rb_grandchild", "Cháu nội của B gồm những ai?", chain=("parent_of", "parent_of"),
                genders=((1, "nam"),), pattern="two_hop_chain",
                explanation="con trai của B (nam) rồi con của người đó: hai bước parent_of"),

        # --- REALB: Quan hệ đối xứng (kèm cặp dễ nhầm lẫn & không dấu) ---
        Example("rb_spo_m", "ck cua B la ai", chain=("spouse_of",), genders=((1, "nam"),), pattern="gender_filter", accented=False,
                explanation="ck là chồng: quan hệ vợ chồng spouse_of, lọc nam"),
        Example("rb_spo_f", "Vợ của B là ai?", chain=("spouse_of",), genders=((1, "nữ"),), pattern="gender_filter",
                explanation="vợ của B: spouse_of (không phải partner_of), lọc nữ"),
        Example("rb_spo_any", "B cưới ai?", chain=("spouse_of",), pattern="single_symmetric",
                explanation="vợ hoặc chồng của B, không nói giới tính"),
        Example("rb_prt_any", "Người yêu của B là ai?", chain=("partner_of",), pattern="single_symmetric",
                explanation="người yêu (chưa nói vợ chồng): partner_of"),
        Example("rb_prt_f", "ban gai cua B la ai", chain=("partner_of",), genders=((1, "nữ"),), pattern="gender_filter", accented=False,
                explanation="gõ không dấu: bạn gái là người yêu nữ, partner_of lọc nữ"),
        Example("rb_sib_any", "Anh chị em ruột của B là ai?", chain=("sibling_of",), pattern="single_symmetric",
                explanation="anh chị em ruột của B: không lọc giới tính"),
        Example("rb_sib_m", "Anh trai của B là ai?", chain=("sibling_of",), genders=((1, "nam"),), pattern="gender_filter",
                explanation="anh em trai ruột của B: sibling_of lọc nam"),
        Example("rb_sib_f", "em gai B", chain=("sibling_of",), genders=((1, "nữ"),), pattern="gender_filter", accented=False,
                explanation="gõ không dấu: em gái ruột của B, sibling_of lọc nữ"),
        Example("rb_rel_any", "Họ hàng của B gồm những ai?", chain=("relative_of",), pattern="single_symmetric",
                explanation="họ hàng của B: relative_of"),
        Example("rb_col_any", "B từng cộng tác với ai?", chain=("collaborates_with",), pattern="single_symmetric",
                explanation="cộng tác, làm việc cùng B: collaborates_with (khác same_group_as)"),
        Example("rb_col_2", "Đồng nghiệp của B là ai?", chain=("collaborates_with",), pattern="single_symmetric",
                explanation="đồng nghiệp, người cộng tác với B: collaborates_with"),
        Example("rb_grp_any", "B cùng ban nhạc với ai?", chain=("same_group_as",), pattern="single_symmetric",
                explanation="cùng nhóm, ban nhạc, đội với B: same_group_as"),
        Example("rb_frd_any", "Bạn thân của B là ai?", chain=("friend_of",), pattern="single_symmetric",
                explanation="bạn thân của B: friend_of"),
        Example("rb_biz_any", "B lam an chung voi ai", chain=("business_partner_of",), pattern="single_symmetric", accented=False,
                explanation="gõ không dấu: đối tác kinh doanh của B"),
        Example("rb_coi_any", "Ai cùng bị liên lụy trong vụ án với B?", chain=("co_involved_with",), pattern="single_symmetric",
                explanation="cùng liên quan một vụ việc, sự kiện với B"),
        Example("rb_cnf_any", "B từng giao chiến với ai?", chain=("confronts",), pattern="single_symmetric",
                explanation="đối thủ, người B đối đầu: confronts"),
        Example("rb_2hop_inlaw", "Cha mẹ của vợ B là ai?", chain=("spouse_of", "^parent_of"),
                genders=((1, "nữ"),), pattern="two_hop_chain",
                explanation="vợ của B (spouse_of, nữ) rồi cha mẹ của người đó (^parent_of)"),
        Example("rb_2hop_sup_peer", "Cấp dưới của cấp trên của B là ai?", chain=("^superior_of", "superior_of"),
                pattern="shared_neighbor",
                explanation="cấp trên của B (^superior_of) rồi các cấp dưới của người đó (superior_of)"),

        # --- MOCKB: Quan hệ người - tổ chức - trường - sự kiện (1/2/3 hop + edge filters + attribute) ---
        Example("mb_wrk_fwd", "B làm việc ở đâu?", entity="B", entity_type="Person",
                chain=("works_for",), answer_type="Company", pattern="single_forward",
                explanation="B là người (nguồn của works_for): đi xuôi tới nơi làm việc"),
        Example("mb_wrk_rev", "Ai làm việc tại công ty A?", entity="công ty A", entity_type="Company",
                chain=("^works_for",), answer_type="Person", pattern="single_reverse",
                explanation="công ty A là đích của works_for: đi ngược tới người"),
        Example("mb_wrk_flt", "Ai là chủ tịch của công ty A?", entity="A", entity_type="Company",
                chain=("^works_for",), answer_type="Person",
                filters=({"attribute": "role", "value": "chủ tịch"},), pattern="edge_filter",
                explanation="người làm việc tại A với chức vụ chủ tịch"),
        Example("mb_wrk_flt_age", "Tuổi của chủ tịch công ty A là bao nhiêu?", entity="A", entity_type="Company",
                chain=("^works_for",), answer_type="Person",
                filters=({"attribute": "role", "value": "chủ tịch"},), attribute="age", pattern="relation_attribute",
                explanation="tìm chủ tịch của A và hiển thị tuổi của người đó"),
        Example("mb_ply_flt", "Ai là thủ môn của đội C?", entity="C", entity_type="Organization",
                chain=("^plays_for",), answer_type="Person",
                filters=({"attribute": "position", "value": "thủ môn"},), pattern="edge_filter",
                explanation="cầu thủ thi đấu cho C ở vị trí thủ môn"),
        Example("mb_par_flt", "Ai giành huy chương vàng tại sự kiện A?", entity="A", entity_type="Event",
                chain=("^participates_in",), answer_type="Person",
                filters=({"attribute": "role", "value": "huy chương vàng"},), pattern="edge_filter",
                explanation="người tham gia sự kiện A với thành tích huy chương vàng"),
        Example("mb_std_2hop", "B học cùng trường với những ai?", entity="B", entity_type="Person",
                chain=("studied_at", "^studied_at"), answer_type="Person", pattern="shared_neighbor",
                explanation="trường của B rồi những người cùng học trường đó"),
        Example("mb_sub_2hop", "Những người làm ở công ty con của C?", entity="C", entity_type="Company",
                chain=("^subsidiary_of", "^works_for"), answer_type="Person", pattern="two_hop_chain",
                explanation="công ty con của C rồi người làm ở đó"),
        Example("mb_ply_3hop", "Các đồng đội của B còn thi đấu cho đội nào khác?", entity="B", entity_type="Person",
                chain=("plays_for", "^plays_for", "plays_for"), answer_type="Organization", pattern="three_hop_chain",
                explanation="đội của B, rồi đồng đội, rồi các đội khác mà họ thi đấu"),
        Example("mb_prt_rev", "Các trường thuộc hệ thống C là những trường nào?", entity="C", entity_type="Company",
                chain=("^part_of",), answer_type="School", pattern="single_reverse",
                explanation="cơ sở giáo dục thuộc hệ thống C: đi ngược part_of"),

        # --- Intent đặc biệt: overview, attribute, out_of_scope (kể cả câu có thực thể thật nhưng sai miền) ---
        Example("gen_overview", "B là ai?", intent="overview", entity="B", entity_type=None,
                chain=(), answer_type=None, pattern="overview",
                explanation="hỏi chung về thực thể B"),
        Example("gen_attr_birth", "B sinh năm nào?", intent="attribute", entity="B", entity_type="Person",
                chain=(), answer_type=None, attribute="birth", pattern="attribute",
                explanation="hỏi năm sinh của B"),
        Example("gen_attr_age", "B bao nhiêu tuổi?", intent="attribute", entity="B", entity_type="Person",
                chain=(), answer_type=None, attribute="age", pattern="attribute",
                explanation="hỏi tuổi của B"),
        Example("gen_oos_weather", "Hôm nay trời có mưa không?", intent="out_of_scope", entity="", entity_type=None,
                chain=(), answer_type=None, pattern="out_of_scope",
                explanation="câu hỏi kiến thức chung ngoài phạm vi graph"),
        Example("gen_oos_school", "B học ở trường nào?", intent="out_of_scope", entity="", entity_type=None,
                chain=(), answer_type=None, pattern="out_of_scope", requires_absent=("studied_at",),
                explanation="graph hiện tại không có quan hệ học vấn (studied_at), nên nằm ngoài phạm vi"),
        Example("gen_oos_company", "B làm việc tại công ty nào?", intent="out_of_scope", entity="", entity_type=None,
                chain=(), answer_type=None, pattern="out_of_scope", requires_absent=("works_for",),
                explanation="graph hiện tại không có quan hệ nơi làm việc (works_for), nên nằm ngoài phạm vi"),
    )


EXAMPLES_PATH = Path(__file__).with_name("examples.yaml")


def load_bank(path=EXAMPLES_PATH) -> tuple[Example, ...]:
    """Ví dụ khai trong yaml, kiểm từng mục: lỗi làm import thất bại kèm id, không lặng lẽ đưa ví dụ sai vào prompt."""
    out, known = [], set(semantic.RELATION_LABELS)
    for raw in yaml.safe_load(Path(path).read_text(encoding="utf-8")) or []:
        where = f"examples.yaml {raw.get('id')!r}"
        intent = raw.get("intent", "relation")
        chain = tuple(raw.get("chain") or ())
        entity = raw.get("entity", "B")
        genders = tuple((int(step), value) for step, value in raw.get("genders") or ())
        if not raw.get("id") or not raw.get("question") or not raw.get("explanation"):
            raise ValueError(f"{where}: thiếu id, question hoặc explanation")
        if intent not in ("relation", "overview", "attribute", "out_of_scope") or (intent == "relation") != bool(chain):
            raise ValueError(f"{where}: intent {intent!r} và chain không khớp nhau")
        if any(step.lstrip("^") not in known for step in chain):
            raise ValueError(f"{where}: quan hệ lạ trong chain {list(chain)}")
        if entity and entity not in raw["question"]:
            raise ValueError(f"{where}: câu hỏi không chứa thực thể {entity!r}")
        if any(not 1 <= step <= len(chain) or value not in ("nam", "nữ") for step, value in genders):
            raise ValueError(f"{where}: genders không hợp lệ")
        out.append(Example(
            raw["id"], raw["question"], intent=intent, entity=entity, entity_type=raw.get("entity_type", "Person"),
            chain=chain, answer_type=raw.get("answer_type", "Person"), genders=genders,
            filters=tuple(dict(f) for f in raw.get("filters") or ()), attribute=raw.get("attribute"),
            explanation=raw["explanation"], pattern=raw.get("pattern", "single_forward"), accented=raw.get("accented", True),
            requires_absent=tuple(raw.get("requires_absent") or ())))
    return tuple(out)


def _merge_banks(*banks) -> tuple[Example, ...]:
    merged = tuple(ex for bank in banks for ex in bank)
    repeated = [i for i, n in Counter(ex.id for ex in merged).items() if n > 1]
    if repeated:
        raise ValueError(f"id ví dụ bị trùng: {', '.join(repeated)}")
    return merged


DEFAULT_BANK: tuple[Example, ...] = _merge_banks(_build_default_bank(), load_bank())


def filter_bank_for_ontology(bank: tuple[Example, ...] | list[Example], ontology) -> list[Example]:
    """Chỉ giữ ví dụ tương thích với ontology đang nạp: mọi quan hệ trong chain phải tồn tại, và requires_absent phải vắng."""
    ont_rels = set(ontology.relations)
    out = []
    for ex in bank:
        if ex.chain and not all(r in ont_rels for r in ex.relations):
            continue
        if ex.requires_absent and any(r in ont_rels for r in ex.requires_absent):
            continue
        out.append(ex)
    return out


# ---------------------------------------------------------------------------------------------------
# 4. Bộ chọn ví dụ ViR² + Beam-guided Diversity Selection

class ViR2Selector:
    """Bộ chọn ví dụ few-shot theo ViR² (semantic + syntactic + graph-aware + beam diversity).

    embed_fn (tùy chọn): hàm nhận list[str] -> list[list[float]] | None nếu muốn kết hợp dense embedding ngoài BM25.
    "env": dựng embed.Embedder từ .env ở lần dùng đầu (None nếu chưa cấu hình CLOUD_EMBED_MODEL).
    """

    def __init__(self, bank: tuple[Example, ...] | list[Example] = DEFAULT_BANK, embed_fn=None):
        self.bank = tuple(bank)
        self.embed_fn = embed_fn
        self._cache: dict[frozenset[str], tuple[list[Example], list[SyntacticFeatures], _BM25Index, list[list[float]] | None]] = {}

    def _prepared(self, ontology):
        key = frozenset(ontology.relations)
        if key not in self._cache:
            usable = filter_bank_for_ontology(self.bank, ontology)
            feats = [extract_features(ex.masked_question) for ex in usable]
            bm25 = _BM25Index(feats)
            if self.embed_fn == "env":
                self.embed_fn = embed.Embedder.from_env()
            vecs = self.embed_fn([ex.masked_question for ex in usable]) if (self.embed_fn and usable) else None
            self._cache[key] = (usable, feats, bm25, vecs)
        return self._cache[key]

    @staticmethod
    def _cosine(u: list[float], v: list[float]) -> float:
        dot = sum(a * b for a, b in zip(u, v))
        nu = math.sqrt(sum(a * a for a in u))
        nv = math.sqrt(sum(b * b for b in v))
        return max(0.0, dot / (nu * nv)) if nu and nv else 0.0

    def score_candidates(
        self,
        question: str,
        ontology,
        span: tuple[int, int] | None = None,
        resolved_types: set[str] | None = None,
        has_edge_filter_cue: bool = False,
        config: ViR2Config | None = None,
    ) -> list[dict]:
        """Chấm điểm từng ví dụ trong kho tương thích ontology. Trả danh sách dict có điểm chi tiết theo thành phần."""
        cfg = config or ViR2Config()
        usable, feats, bm25, vecs = self._prepared(ontology)
        if not usable or cfg.mode == "fixed":
            return []

        masked = mask_entity(question, span)
        qf = extract_features(masked)
        embedded = self.embed_fn([masked]) if (self.embed_fn and vecs is not None) else None
        q_vec = embedded[0] if embedded else None  # lỗi mạng: câu này dùng BM25

        raw_bm25 = [bm25.score(qf.content_tokens, i) for i in range(len(usable))]
        max_bm25 = max(raw_bm25) if raw_bm25 else 0.0

        scored = []
        for i, (ex, ef) in enumerate(zip(usable, feats)):
            bm25_norm = (raw_bm25[i] / max_bm25) if max_bm25 > 0 else 0.0
            emb_sim = self._cosine(q_vec, vecs[i]) if (q_vec is not None and vecs is not None) else None
            sem = semantic_similarity(qf, ef, bm25_norm, emb_sim)
            syn = syntactic_similarity(qf, ef)
            sch = schema_compatibility(qf, ex, ontology, resolved_types, has_edge_filter_cue)
            gst = graph_structural_similarity(qf, ef, ex)

            if cfg.mode == "semantic":
                rel = sem
            elif cfg.mode == "vir2":
                denom = max(1e-9, cfg.alpha + cfg.beta)
                rel = (cfg.alpha * sem + cfg.beta * syn) / denom
            else:  # graph_vir2
                denom = max(1e-9, cfg.alpha + cfg.beta + cfg.gamma + cfg.delta)
                rel = (cfg.alpha * sem + cfg.beta * syn + cfg.gamma * sch + cfg.delta * gst) / denom

            rel *= _mismatch_factor(qf, ef)
            scored.append({
                "index": i, "example": ex, "features": ef, "relevance": rel,
                "semantic": sem, "syntactic": syn, "schema": sch, "graph": gst,
            })

        scored.sort(key=lambda r: (-r["relevance"], -r["semantic"], -r["syntactic"], r["index"]))
        return scored

    def select_with_details(
        self,
        question: str,
        ontology,
        span: tuple[int, int] | None = None,
        resolved_types: set[str] | None = None,
        has_edge_filter_cue: bool = False,
        config: ViR2Config | None = None,
    ) -> list[dict]:
        """Chọn tập tối đa `config.k` ví dụ bằng tìm kiếm chùm (beam-guided set selection)."""
        cfg = config or ViR2Config()
        if cfg.mode == "fixed" or cfg.k <= 0:
            return []

        ranked = self.score_candidates(question, ontology, span, resolved_types, has_edge_filter_cue, cfg)
        pool = [item for item in ranked[:cfg.candidate_pool_size] if item["relevance"] >= cfg.min_relevance]
        if not pool:
            return []

        if cfg.mode == "semantic":
            return pool[:cfg.k]

        # Beam search: mỗi trạng thái là (tổng điểm tập, tuple các chỉ số trong pool)
        beams: list[tuple[float, tuple[int, ...]]] = [(0.0, ())]
        use_contrast = cfg.mode == "graph_vir2"
        lam = max(0.0, min(0.8, cfg.diversity_weight))
        target_k = min(cfg.k, len(pool))

        # Tiền tính ma trận tương đồng cặp trong pool (pool <= 30 -> tối đa 435 cặp, < 0.5 ms)
        pair_sim: dict[tuple[int, int], float] = {}
        for i in range(len(pool)):
            for j in range(i + 1, len(pool)):
                sim = _pair_similarity(pool[i]["example"], pool[i]["features"], pool[j]["example"], pool[j]["features"])
                pair_sim[(i, j)] = pair_sim[(j, i)] = sim

        for _ in range(target_k):
            next_beams: dict[frozenset[int], tuple[float, tuple[int, ...]]] = {}
            for total, picked in beams:
                picked_set = set(picked)
                picked_examples = [pool[idx]["example"] for idx in picked]
                for idx, item in enumerate(pool):
                    if idx in picked_set:
                        continue
                    rel = item["relevance"]
                    if not picked:
                        gain = rel
                    else:
                        max_sim = max(pair_sim[(idx, prev)] for prev in picked)
                        novelty = 1.0 - max_sim
                        contrast = cfg.contrastive_bonus if (use_contrast and _is_contrastive(item["example"], picked_examples)) else 0.0
                        # Chỉ thưởng đối chứng khi ví dụ cũng có độ liên quan tối thiểu nhất định
                        if rel < cfg.min_relevance * 1.5:
                            contrast *= 0.5
                        gain = (1.0 - lam) * rel + lam * novelty + contrast
                    new_score = total + gain
                    new_seq = (*picked, idx)
                    key = frozenset(new_seq)
                    if key not in next_beams or new_score > next_beams[key][0]:
                        next_beams[key] = (new_score, new_seq)
            if not next_beams:
                break
            beams = sorted(next_beams.values(), key=lambda b: (-b[0], b[1]))[:cfg.beam_size]

        best_seq = beams[0][1] if beams else ()
        return [pool[idx] for idx in best_seq]

    def select(
        self,
        question: str,
        ontology,
        span: tuple[int, int] | None = None,
        resolved_types: set[str] | None = None,
        has_edge_filter_cue: bool = False,
        config: ViR2Config | None = None,
    ) -> list[Example]:
        return [item["example"] for item in self.select_with_details(
            question, ontology, span, resolved_types, has_edge_filter_cue, config)]


DEFAULT_SELECTOR = ViR2Selector(embed_fn="env")


def select_examples(
    question: str,
    ontology,
    span: tuple[int, int] | None = None,
    resolved_types: set[str] | None = None,
    has_edge_filter_cue: bool = False,
    config: ViR2Config | None = None,
    selector: ViR2Selector = DEFAULT_SELECTOR,
) -> list[Example]:
    """Điểm gọi ngắn gọn cho nl.py và pick.py."""
    return selector.select(question, ontology, span, resolved_types, has_edge_filter_cue, config)
