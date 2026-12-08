"""Semantic layer tiếng Việt: nạp và kiểm src/graph/lexicon.yaml, trả từ vựng theo đúng hình dạng các bộ phân tích dùng.

Một nguồn cho mọi cách nói -> nghĩa trên graph. Trước đây cùng một kiến thức nằm ở năm chỗ (RELATION_LABELS, NOUNS, VERBS,
ATTRIBUTES của nl.py; TERMS của social.py; STEP_NOUNS của pick.py; SEMANTIC_CONCEPTS, _TAG_PATTERNS, CONFUSABLE_PAIRS của
vir2.py; nhãn lọc của edgefilter.py) và lệch nhau. Nay các module đó lấy từ đây.

Ranh giới: file yaml giữ TỪ VỰNG; NGỮ PHÁP (chiều theo vị trí thực thể, bị động, "X là cha của ai", ghép bước) ở trong code.

Nạp một lần lúc import. Lỗi trong file (quan hệ chưa khai, mẫu không biên dịch được, bên/giới tính/kind sai) làm import thất
bại ngay, kèm vị trí, thay vì để luật lặng lẽ không khớp.
"""
import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path

import yaml

from src.graph import rule_switch

PATH = Path(__file__).with_name("lexicon.yaml")
MALE, FEMALE = "nam", "nữ"
SIDES = ("source", "target", None)
GENDERS = (MALE, FEMALE, None)
TERM_KINDS = ("noun", "verb", "noun_self")


@dataclass(frozen=True)
class Term:
    """Cụm người–người (social.py). hops: ((quan hệ, bên của người cần tìm, giới tính), ...) đi từ thực thể ra."""
    pattern: str
    hops: tuple
    kind: str = "noun"
    note: str = ""


class LexiconError(ValueError):
    pass


def _compile(pattern, where):
    try:
        re.compile(pattern)
    except re.error as error:
        raise LexiconError(f"{where}: mẫu không biên dịch được ({error}): {pattern!r}") from error
    return pattern


def _relation(name, relations, where):
    if name not in relations:
        raise LexiconError(f"{where}: quan hệ {name!r} chưa khai ở mục relations")
    return name


def _nlp(raw):
    """Mục nlp của file từ vựng (vn_nlp.py): kiểm mẫu biên dịch được và mỗi cách đọc có chữ `as` cùng dạng bỏ dấu với khóa."""
    ambiguous = {}
    for key, entry in raw["ambiguous"].items():
        where = f"nlp.ambiguous.{key}"
        readings = []
        for r in entry["readings"]:
            if _fold(r["as"]) != key:
                raise LexiconError(f"{where}: cách đọc {r['as']!r} không cùng dạng bỏ dấu với khóa")
            readings.append((r["as"], _compile(r["before"], where) if r.get("before") else None,
                             _compile(r["after"], where) if r.get("after") else None))
        if entry["default"] is not None and _fold(entry["default"]) != key:
            raise LexiconError(f"{where}: default {entry['default']!r} không cùng dạng bỏ dấu với khóa")
        ambiguous[key] = (entry["default"], tuple(readings))
    for key in ("negation", "passive"):
        _compile(raw[key], f"nlp.{key}")
    return {"ambiguous": ambiguous, "idioms": dict(raw["idioms"]), "negation": raw["negation"], "passive": raw["passive"],
            "filler": frozenset(raw["filler"].split()),
            "answer_nouns": frozenset(raw["answer_nouns"].split()),
            "compounds": frozenset(c.strip() for c in raw["compounds"].split(",") if c.strip())}


def _fold(text):
    text = unicodedata.normalize("NFD", text.replace("đ", "d").replace("Đ", "D"))
    return "".join(c for c in text if unicodedata.category(c) != "Mn")


def load(path=PATH):
    """Đọc và kiểm file từ vựng. Trả dict các mục đã chuyển sang kiểu dùng trong code."""
    raw = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    relations = raw["relations"]
    for name, rel in relations.items():
        for key in ("label", "step"):
            if len(rel.get(key) or []) != 2:
                raise LexiconError(f"relations.{name}.{key}: cần đúng hai nhãn (xuôi, ngược)")

    terms = []
    for i, t in enumerate(raw["person_terms"]):
        where = f"person_terms[{i}]"
        kind = t.get("kind", "noun")
        if kind not in TERM_KINDS:
            raise LexiconError(f"{where}: kind {kind!r} không hợp lệ")
        hops = []
        for relation, side, gender in t["hops"]:
            _relation(relation, relations, where)
            if side not in SIDES or gender not in GENDERS:
                raise LexiconError(f"{where}: bên {side!r} hoặc giới tính {gender!r} không hợp lệ")
            hops.append((relation, side, gender))
        terms.append(Term(_compile(t["pattern"], where), tuple(hops), kind, t.get("note", "")))

    org_nouns = []
    for i, n in enumerate(raw["org_nouns"]):
        where = f"org_nouns[{i}]"
        for option in n["options"]:
            for step in option:
                _relation(step.lstrip("^"), relations, where)
        org_nouns.append((_compile(n["pattern"], where), [list(o) for o in n["options"]]))
    org_verbs = []
    for i, v in enumerate(raw["org_verbs"]):
        where = f"org_verbs[{i}]"
        org_verbs.append((_compile(v["pattern"], where), [_relation(r, relations, where) for r in v["relations"]]))

    attributes = [(a["key"], a["label"], _compile(a["pattern"], f"attributes.{a['key']}"), tuple(a["names"]))
                  for a in raw["attributes"]]
    confusable = set()
    for pair in raw["confusable"]:
        confusable.add(frozenset(_relation(r, relations, "confusable") for r in pair))
    concepts = [(c["id"], tuple(_relation(r, relations, f"selector.concepts.{c['id']}") for r in c["relations"]),
                 _compile(c["pattern"], f"selector.concepts.{c['id']}")) for c in raw["selector"]["concepts"]]
    tags = [(t["tag"], _compile(t["pattern"], f"selector.tags.{t['tag']}")) for t in raw["selector"]["tags"]]
    for key in ("unsupported_kin", "vague_kin", "overview"):
        _compile(raw[key], key)
    nlp = _nlp(raw["nlp"])
    confusable_notes = []
    for i, entry in enumerate(raw["confusable_notes"]):
        pair = tuple(_relation(r, relations, f"confusable_notes[{i}]") for r in entry["pair"])
        confusable_notes.append((pair, entry["note"]))
    type_heads = {t: _compile(pattern, f"type_heads.{t}") for t, pattern in raw["type_heads"].items()}
    role_ranks = []
    for i, r in enumerate(raw["role_ranks"]):
        if not isinstance(r.get("rank"), int) or r["rank"] < 1:
            raise LexiconError(f"role_ranks[{i}]: rank phải là số nguyên >= 1")
        role_ranks.append((r["rank"], _compile(r["pattern"], f"role_ranks[{i}]")))

    return {
        "relations": relations,
        "relation_labels": {name: tuple(rel["label"]) for name, rel in relations.items()},
        "step_nouns": {name: tuple(rel["step"]) for name, rel in relations.items()},
        "filter_labels": {(name, attr): label for name, rel in relations.items()
                          for attr, label in (rel.get("filter_labels") or {}).items()},
        "both_directions": frozenset(name for name, rel in relations.items() if rel.get("ask_both_directions")),
        "confusable": confusable,
        "person_terms": terms,
        "unsupported_kin": raw["unsupported_kin"],
        "vague_kin": raw["vague_kin"],
        "gender_words": dict(raw["gender_words"]),
        "org_nouns": org_nouns,
        "org_verbs": org_verbs,
        "hint_words": set(raw["hint_words"]),
        "attributes": attributes,
        "overview": raw["overview"],
        "edge_filters": dict(raw["edge_filters"]),
        "stopwords_entity": set(raw["stopwords"]["entity"].split()),
        "stopwords_selector": set(raw["stopwords"]["selector"].split()),
        "concepts": concepts,
        "tags": tags,
        "nlp": nlp,
        "confusable_notes": confusable_notes,
        "type_heads": type_heads,
        "role_ranks": role_ranks,
        "role_head_rank": int(raw["role_head_rank"]),
        "role_former": _compile(raw["role_former"], "role_former"),
    }


LEXICON = load()

RELATION_LABELS = LEXICON["relation_labels"]
STEP_NOUNS = LEXICON["step_nouns"]
FILTER_LABELS = LEXICON["filter_labels"]
BOTH_DIRECTIONS = LEXICON["both_directions"]
CONFUSABLE_PAIRS = LEXICON["confusable"]
PERSON_TERMS = LEXICON["person_terms"]
UNSUPPORTED_KIN = LEXICON["unsupported_kin"]
VAGUE_KIN = LEXICON["vague_kin"]
GENDER_WORDS = LEXICON["gender_words"]
ORG_NOUNS = LEXICON["org_nouns"]
ORG_VERBS = LEXICON["org_verbs"]
HINT_WORDS = LEXICON["hint_words"]
ATTRIBUTES = LEXICON["attributes"]
OVERVIEW = LEXICON["overview"]
EDGE_FILTERS = LEXICON["edge_filters"]
STOPWORDS_ENTITY = LEXICON["stopwords_entity"]
STOPWORDS_SELECTOR = LEXICON["stopwords_selector"]
CONCEPTS = LEXICON["concepts"]
TAGS = LEXICON["tags"]
NLP = LEXICON["nlp"]
CONFUSABLE_NOTES = LEXICON["confusable_notes"]
TYPE_HEADS = LEXICON["type_heads"]
ROLE_RANKS = LEXICON["role_ranks"]
ROLE_HEAD_RANK = LEXICON["role_head_rank"]
ROLE_FORMER = LEXICON["role_former"]


def is_symmetric(name, ontology):
    """Quan hệ được HỎI không phân biệt chiều: ontology khai đối xứng, hoặc semantic layer khai ask_both_directions.

    Ontology chung khai relative_of và confronts có hướng (nguồn là bề trên / người thắng), nhưng "họ hàng của X", "đối thủ của X"
    không nói chiều nào; trả một chiều là mất một nửa đáp án. Dữ liệu vẫn giữ chiều; chỉ cách hỏi bỏ chiều.
    """
    rel = ontology.relations.get(name) or {}
    return bool(rel.get("symmetric")) or (rule_switch.enabled("sem_ask_both_directions") and name in BOTH_DIRECTIONS)


def grounded(ontology, relation_counts=None, type_counts=None):
    """Ontology chỉ còn quan hệ và loại node CÓ trong graph đang nạp (schema-grounded): câu hỏi được hiểu trong phạm vi dữ liệu thật.

    Ontology chung khai 23 quan hệ nhưng dữ liệu thật chỉ có cạnh của 16 quan hệ người–người; để nguyên thì "X làm việc ở đâu" thành
    works_for và trả rỗng như thể đã tra, thay vì nói graph không có loại quan hệ này. counts: tên -> số cạnh / số node.
    Không có số đếm (store không hỗ trợ, database rỗng) thì trả nguyên ontology.
    """
    if not rule_switch.enabled("sem_grounded_ontology") or not relation_counts or not any(relation_counts.values()):
        return ontology
    relations = {name: rel for name, rel in ontology.relations.items() if relation_counts.get(name)}
    node_types = ontology.node_types
    if type_counts and any(type_counts.values()):
        node_types = frozenset(t for t in node_types if type_counts.get(t))
    if relations.keys() == ontology.relations.keys() and node_types == ontology.node_types:
        return ontology
    return type(ontology)(node_types, relations)


def missing(ontology):
    """Quan hệ của ontology chưa có nhãn trong semantic layer (vẫn chạy bằng `meaning`, nhưng nên bổ sung)."""
    return sorted(set(ontology.relations) - set(RELATION_LABELS))
