"""Từ vựng quan hệ người–người cho luật (nl.py): "con trai của X", "vợ của X", "ai chỉ huy X", "bạn gái của X".

Cạnh thật (eval/graph/realb) nối người với người, mười sáu quan hệ, có hướng hoặc đối xứng. Danh từ chỉ vai ("cha", "vợ", "học
trò") cho biết CẢ quan hệ LẪN giới tính của người cần tìm, nên một cụm từ ở đây cho ra một chuỗi bước kèm bộ lọc giới tính trên
node của từng bước (Plan.node_filters). Giới tính lấy từ thuộc tính node (src/graph/gender.py suy từ mô tả), không đoán.

Hai loại cụm:
  noun   danh từ chỉ vai của NGƯỜI CẦN TÌM so với thực thể: "con trai của X", "cha của X", "bạn gái của X". Hướng bước suy từ
         bên (nguồn hay đích) mà danh từ chiếm trong quan hệ. Đảo lại khi thực thể đứng trước và nói về chính nó:
         "X là cha của ai" tìm con của X (chuỗi đảo, bỏ giới tính của X vì đó là điều đã biết, không phải điều cần lọc).
  verb   động từ, chủ ngữ là nguồn của quan hệ: "X chỉ huy ai" đi xuôi, "ai chỉ huy X" đi ngược (như VERBS của nl.py).

Chỉ cụm có quan hệ nằm trong ontology của database mới được dùng (lexicon): mockb không có parent_of nên "cha của X" ở đó không
phải câu hỏi của graph.

Giới hạn đã biết, không giấu:
  - sibling_of không ghi anh hay em: "anh trai của X" trả mọi người anh em trai ruột (ghi chú nói rõ).
  - Giới tính chỉ có khi mô tả nói rõ; node chưa rõ giới tính bị loại khỏi kết quả lọc và được đếm trong ghi chú.
  - "ông nội" cần cả giới tính người cha lẫn người ông; thiếu một trong hai là mất kết quả (chính xác hơn là đoán).
"""
import re

from src.graph import semantic

MALE, FEMALE = semantic.MALE, semantic.FEMALE
# Cụm từ (danh từ chỉ vai, động từ) và từ họ hàng không hỗ trợ: src/graph/lexicon.yaml (person_terms, unsupported_kin,
# gender_words). Thứ tự là thứ tự ưu tiên: cụm đứng trước che cụm đứng sau.
Term = semantic.Term
TERMS = list(semantic.PERSON_TERMS)
UNSUPPORTED_KIN = semantic.UNSUPPORTED_KIN
GENDER_WORDS = semantic.GENDER_WORDS

_LEXICON = {}


def lexicon(ontology):
    """Các cụm dùng được với ontology này: mọi quan hệ của cụm phải có trong ontology."""
    names = frozenset(ontology.relations)
    if names not in _LEXICON:
        _LEXICON[names] = [t for t in TERMS if all(rel in names for rel, _, _ in t.hops)]
    return _LEXICON[names]


def flip(side):
    return {"source": "target", "target": "source"}.get(side)


def step_of(relation, side, symmetric=()):
    """Bước đi từ thực thể tới người cần tìm. Nguồn của quan hệ cần tìm thì đi ngược (từ đích về nguồn)."""
    return "^" + relation if side == "source" and relation not in symmetric else relation


def orient(hops, inverse, symmetric=()):
    """(các bước, giới tính từng bước). inverse: thực thể chính là người mà danh từ chỉ ("X là cha của ai").

    symmetric: tên các quan hệ đối xứng của ontology (không có chiều ngược).
    """
    n = len(hops)
    if not inverse:
        return [step_of(r, s, symmetric) for r, s, _ in hops], [g for _, _, g in hops]
    steps = [step_of(r, flip(s), symmetric) for r, s, _ in reversed(hops)]
    # node sau bước j của chuỗi đảo là node trước bước (n-1-j) của chuỗi gốc, tức node sau bước n-2-j; node cuối là thực thể gốc
    return steps, [hops[n - 2 - j][2] for j in range(n - 1)] + [None]


def with_gender(genders, word):
    """Giới tính ghi liền sau danh từ ("bạn nữ") áp vào bước cuối nếu bước đó chưa có giới tính."""
    wanted = GENDER_WORDS.get(word)
    if wanted and genders and genders[-1] is None:
        return [*genders[:-1], wanted]
    return genders


INVERSE_LEAD = re.compile(r"(?:^|\s)(?:la|lam)\s+(?:(?:mot|nguoi|vi)\s+)*$")
PASSIVE = re.compile(r"(?<!\w)(?:duoc|bi)(?!\w)")


def is_inverse(term, anchor_before, between):
    """Danh từ nói về chính thực thể ("X là cha của ai") thay vì về người cần tìm ("cha của X").

    between: phần câu (đã bỏ dấu) từ cuối tên thực thể đến đầu cụm. Chỉ khi thực thể đứng trước cụm.
    """
    if not anchor_before:
        return False
    if term.kind == "noun_self":
        return True
    if term.kind == "verb":  # "X chỉ huy ai": X là chủ ngữ nên đáp án ở phía đích; "X được ai kế nhiệm" thì ngược lại
        return not PASSIVE.search(between)
    return bool(INVERSE_LEAD.search(between))
