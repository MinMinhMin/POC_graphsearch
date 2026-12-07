"""Nối câu hỏi với lược đồ: quan hệ nào của graph đang nạp có khả năng được hỏi (schema linking), và lược đồ con đủ để trả lời.

Đầu vào là ontology đã neo vào dữ liệu (semantic.grounded) và từ vựng của lexicon.yaml. Bốn bộ xếp hạng, gộp bằng Reciprocal
Rank Fusion có trọng số:
  alias    cụm từ của semantic layer khớp trong câu (an toàn chính tả, vn_nlp), cụm dài hơn xếp trước
  lexical  BM25 giữa từ đã tách của câu và mô tả quan hệ (nhãn, danh từ bước, meaning, cues); not_cues bị trừ
  type     quan hệ có đầu mút khớp loại node của thực thể đã tra được
  dense    cosine giữa câu (đã che tên) và mô tả quan hệ, chỉ khi có embedder
Mở rộng theo đồ thị lược đồ: thêm các quan hệ trên đường đi (tối đa max_hops bước) từ loại node của thực thể tới quan hệ khớp,
và cặp dễ nhầm của chúng. Lược đồ nhỏ (<= prune_threshold quan hệ) hoặc không chắc (không cụm nào khớp) thì giữ TOÀN BỘ lược
đồ: không đánh đổi recall lấy prompt ngắn. Kết quả chỉ định hướng prompt; kế hoạch vẫn được kiểm bằng ontology đầy đủ.
"""
from __future__ import annotations

import functools
import math
from collections import Counter
from dataclasses import dataclass

from src.graph import resolve, semantic, vn_nlp

SUBSCHEMA_MODES = ("off", "hints", "prune")
PRUNE_THRESHOLD = 12     # số quan hệ đã neo từ đó trở xuống thì không cắt
MAX_HOPS = 2
TOP_HINTS = 4
KEEP_TOP = 6
RRF_K = 10
WEIGHTS = {"alias": 3.0, "lexical": 1.0, "type": 0.5, "dense": 1.0}


@dataclass(frozen=True)
class Linking:
    ranked: tuple               # ((quan hệ, điểm), ...) giảm dần, mọi quan hệ của ontology
    seeds: tuple                # quan hệ có cụm từ khớp
    relations: frozenset        # lược đồ con (bằng toàn bộ khi full)
    full: bool
    confident: bool

    def top(self, k=TOP_HINTS):
        return [name for name, score in self.ranked[:k] if score > 0]


def _alias_sources():
    """[(mẫu, (quan hệ, ...))] từ mọi mục từ vựng nói tới quan hệ."""
    out = [(t.pattern, tuple(dict.fromkeys(r for r, _, _ in t.hops))) for t in semantic.PERSON_TERMS]
    out += [(pattern, tuple(dict.fromkeys(s.lstrip("^") for o in options for s in o)))
            for pattern, options in semantic.ORG_NOUNS]
    out += [(pattern, tuple(options)) for pattern, options in semantic.ORG_VERBS]
    out += [(pattern, relations) for _, relations, pattern in semantic.CONCEPTS]
    return out


_ALIASES = _alias_sources()


def _tokens(text, unaccented):
    words = []
    for word in vn_nlp.segment(text):
        word = vn_nlp.norm(word)
        parts = [word] if "_" not in word else [word, *word.split("_")]
        words += [resolve.fold(p) if unaccented else p for p in parts]
    return [w for w in words if len(w) > 1 and w not in vn_nlp.NLP["filler"]]


class SchemaGraph:
    """Đồ thị lược đồ của một ontology: loại node là đỉnh, quan hệ là cạnh (đi được hai chiều)."""

    def __init__(self, ontology):
        self.relations = {name: (frozenset(rel["source"]["types"]), frozenset(rel["target"]["types"]))
                          for name, rel in ontology.relations.items()}
        self.documents = {}
        for name, rel in ontology.relations.items():
            lexicon = semantic.LEXICON["relations"].get(name, {})
            self.documents[name] = " . ".join([
                *semantic.RELATION_LABELS.get(name, ()), *semantic.STEP_NOUNS.get(name, ()),
                rel.get("meaning") or "", rel.get("inverse") or "", *lexicon.get("cues", ())])
        self.not_cues = {name: tuple(semantic.LEXICON["relations"].get(name, {}).get("not_cues", ()))
                         for name in self.relations}
        self._lexical = {}

    def _index(self, unaccented):
        if unaccented not in self._lexical:
            docs = {n: Counter(_tokens(d, unaccented)) for n, d in self.documents.items()}
            df = Counter(t for d in docs.values() for t in d)
            n = max(1, len(docs))
            idf = {t: math.log(1 + (n - c + 0.5) / (c + 0.5)) for t, c in df.items()}
            self._lexical[unaccented] = (docs, idf, sum(sum(d.values()) for d in docs.values()) / n or 1.0)
        return self._lexical[unaccented]

    def alias_scores(self, text, accented):
        scores = {}
        low = vn_nlp.norm(text)
        for pattern, relations in _ALIASES:
            names = [r for r in relations if r in self.relations]
            if not names:
                continue
            for m in vn_nlp.finditer(pattern, low, accented):
                for name in names:
                    scores[name] = max(scores.get(name, 0), m.end() - m.start())
        return scores

    def lexical_scores(self, text, unaccented, k1=1.2, b=0.75):
        docs, idf, average = self._index(unaccented)
        query = set(_tokens(text, unaccented))
        scores = {}
        for name, doc in docs.items():
            length = sum(doc.values())
            total = sum(idf[t] * doc[t] * (k1 + 1) / (doc[t] + k1 * (1 - b + b * length / average))
                        for t in query if t in doc)
            if any(vn_nlp.search(cue, text, not unaccented) for cue in self.not_cues[name]):
                total *= 0.4
            if total > 0:
                scores[name] = total
        return scores

    def type_scores(self, types):
        if not types:
            return {}
        return {name: 1.0 for name, (source, target) in self.relations.items() if (source | target) & set(types)}

    def connecting(self, start_types, targets, max_hops=MAX_HOPS):
        """Quan hệ nằm trên đường đi (<= max_hops bước) từ loại node của thực thể tới một quan hệ trong targets."""
        if not start_types:
            return set()
        found, frontier = set(), [(frozenset(start_types), ())]
        for _ in range(max_hops):
            following = []
            for types, path in frontier:
                for name, (source, target) in self.relations.items():
                    for inside, outside in ((source, target), (target, source)):
                        if types & inside:
                            step = (*path, name)
                            if name in targets:
                                found.update(step)
                            following.append((outside, step))
            frontier = list({(t, p) for t, p in following})
        return found


def _graph_for(ontology):
    key = tuple(sorted(ontology.relations))
    if key not in _GRAPHS:
        _GRAPHS[key] = SchemaGraph(ontology)
    return _GRAPHS[key]


_GRAPHS = {}


def _cosine(u, v):
    dot = sum(a * b for a, b in zip(u, v))
    nu, nv = math.sqrt(sum(a * a for a in u)), math.sqrt(sum(b * b for b in v))
    return dot / (nu * nv) if nu and nv else 0.0


def link(question, ontology, span=None, entity_types=None, embed=None, prune_threshold=PRUNE_THRESHOLD,
         max_hops=MAX_HOPS) -> Linking:
    """Xếp hạng quan hệ cho một câu hỏi. span: vị trí tên thực thể (che đi); entity_types: loại node các ứng viên."""
    graph = _graph_for(ontology)
    text = question if span is None else question[:span[0]] + " " * (span[1] - span[0]) + question[span[1]:]
    unaccented = vn_nlp.is_unaccented(question, (span,) if span else ())
    rankers = {
        "alias": graph.alias_scores(text, not unaccented),
        "lexical": graph.lexical_scores(text, unaccented),
        "type": graph.type_scores(entity_types),
    }
    if embed is not None and graph.relations:
        names = sorted(graph.relations)
        vectors = embed([graph.documents[n] for n in names])
        query = embed([" ".join(text.split())]) if vectors else None
        if vectors and query:
            rankers["dense"] = {n: s for n, s in ((n, _cosine(query[0], v)) for n, v in zip(names, vectors)) if s > 0}
    fused = dict.fromkeys(graph.relations, 0.0)
    for ranker, scores in rankers.items():
        rank, previous = 0, None
        for position, (name, score) in enumerate(sorted(scores.items(), key=lambda kv: (-kv[1], kv[0])), 1):
            if score != previous:
                rank, previous = position, score
            fused[name] += WEIGHTS[ranker] / (RRF_K + rank)
    ranked = tuple(sorted(fused.items(), key=lambda kv: (-kv[1], kv[0])))
    seeds = tuple(sorted(rankers["alias"]))
    confident = bool(seeds)
    everything = frozenset(graph.relations)
    if len(everything) <= prune_threshold or not confident:
        return Linking(ranked, seeds, everything, True, confident)
    keep = set(seeds) | {name for name, score in ranked[:KEEP_TOP] if score > 0}
    keep |= graph.connecting(entity_types, set(seeds), max_hops)
    for pair in semantic.CONFUSABLE_PAIRS:
        if pair & set(seeds):
            keep |= pair & everything
    return Linking(ranked, seeds, frozenset(keep), len(keep) == len(everything), confident)


def subontology(ontology, linking):
    """Ontology chỉ còn quan hệ của lược đồ con (loại node giữ nguyên)."""
    if linking.full:
        return ontology
    return type(ontology)(ontology.node_types, {n: r for n, r in ontology.relations.items() if n in linking.relations})


def hint_text(question, linking, ontology, span=None):
    """Đoạn gợi ý ngắn đưa vào prompt: quan hệ khớp nhất (kèm chiều), ghi chú phân biệt, cụm không dấu dễ hiểu sai."""
    lines = []
    top = [n for n in linking.top() if n in ontology.relations] if linking.confident else []
    if top:
        lines.append("Quan hệ khớp nhất với câu hỏi (gợi ý, không bắt buộc; vẫn xét mọi quan hệ trong danh sách):")
        for name in top:
            rel = ontology.relations[name]
            labels = semantic.RELATION_LABELS.get(name, (name, name))
            if semantic.is_symmetric(name, ontology):
                lines.append(f"- {name}: {labels[0]} (không phân biệt chiều)")
            else:
                lines.append(f"- {name}: {'|'.join(rel['source']['types'])} {labels[0]} "
                             f"{'|'.join(rel['target']['types'])}; đi ngược: {labels[1]}")
    notes = [note for pair, note in semantic.CONFUSABLE_NOTES
             if set(pair) & set(top[:2]) and all(r in ontology.relations for r in pair)]
    if notes:
        lines.append("Phân biệt: " + " / ".join(notes[:3]) + ".")
    found = vn_nlp.idioms(question, (span,) if span else ())
    if found:
        lines.append("Câu gõ không dấu; cách đọc: " + "; ".join(f'"{p}" = {m}' for p, m in found) + ".")
    return "\n".join(lines)


@functools.lru_cache(maxsize=None)
def _head_pattern(node_type):
    return rf"(?:{semantic.TYPE_HEADS[node_type]})"


def head_types(question, entity_start):
    """Loại node suy từ danh từ đứng ngay trước tên ("công ty X" -> Organization). Rỗng nếu không có."""
    low = vn_nlp.norm(question)
    out = set()
    for node_type in semantic.TYPE_HEADS:
        if any(m.end() <= entity_start and not low[m.end():entity_start].strip()
               for m in vn_nlp.finditer(_head_pattern(node_type), low)):
            out.add(node_type)
            if node_type == "Organization":
                out |= {"Company", "School"}
    return out
