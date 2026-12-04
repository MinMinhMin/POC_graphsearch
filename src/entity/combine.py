"""Kết hợp người hai model tách được trong CÙNG một bản ghi (thiết kế tách node người, mục 7).

Không gộp giữa các bản ghi.
"""
import re
from dataclasses import dataclass, field

from contract import ids
from src.entity import compare

FIRST, SECOND = "nlphust", "gliner"


@dataclass
class Person:
    name: str
    field: str                 # trường gặp đầu tiên
    score: float
    mentions: list = field(default_factory=list)
    found_by: list = field(default_factory=list)     # chỉ bản kết hợp: model nào thấy
    aliases: list = field(default_factory=list)      # cách viết khác của cùng người trong bản ghi


def same_name(first, second):
    return (ids.normalize_name(first) == ids.normalize_name(second)
            or compare.is_variant(first, second) or compare.is_variant(second, first))


def _same_text(first, second):
    return first["field"] == second["field"] and first["text"] == second["text"]


def _overlap(first, second):
    return any(_same_text(a, b) and a["start"] < b["end"] and b["start"] < a["end"] for a in first for b in second)


def _is_wide(mention, others):
    """mention là một đoạn dài phủ từ hai tên khác nhau của model kia.

    others: [(nhóm, mention)] của model kia. Không tính là đoạn dài nếu ngoài các tên bên trong còn chữ viết hoa
    mà có tên bên trong chỉ một chữ ("Nguyễn Phúc (Phước) Vĩnh Thụy"): bỏ nó sẽ mất phần tên còn lại.
    """
    start, end = mention["start"], mention["end"]
    inside = sorted((m["start"], m["end"], group) for group, m in others
                    if _same_text(m, mention) and start <= m["start"] and m["end"] <= end
                    and m["end"] - m["start"] < end - start)
    chosen, groups, reached = [], set(), start
    for first, last, group in inside:
        if first >= reached and group not in groups:
            chosen.append((first, last))
            groups.add(group)
            reached = last
    if len(chosen) < 2:
        return False
    text = mention["text"]
    cuts = [start, *(edge for pair in chosen for edge in pair), end]
    leftover = " ".join(text[a:b] for a, b in zip(cuts[::2], cuts[1::2]))
    return (not any(word[0].isupper() for word in re.findall(r"[^\W\d_]+", leftover))
            or all(len(text[a:b].split()) > 1 for a, b in chosen))


def _generic(name):
    """Giống một cụm vai trò chung: từ chữ thứ hai không có chữ hoa nào, hoặc viết thường toàn bộ."""
    words = name.split()
    if len(words) > 1 and not any(word[:1].isupper() for word in words[1:]):
        return True
    return any(c.islower() for c in name) and name == name.lower()


def is_gliner_role(name, aliases, found_by):
    """Cụm vai trò chung mà chỉ GLiNER thấy, ví dụ "Người vô gia cư", "phi tần"."""
    return list(found_by) == [SECOND] and all(_generic(value) for value in (name, *aliases))


def _choose(members):
    """Tên của một người: bản của NlpHUST, bỏ chức danh nếu có bản trơn; một chữ thì nhường tên dài hơn."""
    found = [person.name for _, person, _ in members]
    chosen = next((person.name for model, person, _ in members if model == FIRST), found[0])
    for other in found:
        if compare.is_variant(chosen, other):
            chosen = other
    if len(chosen.split()) == 1:
        word = chosen.casefold()
        chosen = next((o for o in found if len(o.split()) > 1 and word in o.casefold().split()
                       and not compare.is_variant(o, chosen)), chosen)
    return chosen


def combine(first, second, segments, drop_gliner_roles=False):
    """first: người theo NlpHUST, second: theo GLiNER, segments: các đoạn của bản ghi theo thứ tự đọc."""
    items = [(FIRST, person) for person in first] + [(SECOND, person) for person in second]
    parent = list(range(len(items)))

    def find(i):
        while parent[i] != i:
            i = parent[i]
        return i

    def link(i, j):
        i, j = sorted((find(i), find(j)))
        parent[j] = i

    for i in range(len(items)):
        for j in range(i + 1, len(items)):
            if same_name(items[i][1].name, items[j][1].name):
                link(i, j)
    other_side = [[(find(j), m) for j, (model, person) in enumerate(items) if model != items[i][0]
                   for m in person.mentions] for i in range(len(items))]
    # chỗ nào là đoạn dài phủ hai tên thì bỏ đúng chỗ đó; tên không còn chỗ nào mới mất
    mentions = [[m for m in person.mentions if not _is_wide(m, other_side[i])] for i, (_, person) in enumerate(items)]
    near = {}
    for i, (model, _) in enumerate(items):
        for j, (other, _) in enumerate(items):
            if model != other and find(i) != find(j) and _overlap(mentions[i], mentions[j]):
                near.setdefault(find(i), set()).add(find(j))
    # chỉ gộp theo chỗ chồng nhau khi hai nhóm chỉ chồng đúng lên nhau
    for group, found in [(group, found) for group, found in near.items() if len(found) == 1]:
        [other] = found
        if near[other] == {group}:
            link(group, other)

    groups = {}
    for i, item in enumerate(items):
        if mentions[i]:
            groups.setdefault(find(i), []).append((*item, mentions[i]))
    order = {segment: number for number, segment in enumerate(segments)}

    def place(mention):
        return order[mention["field"], mention["text"]], mention["start"], mention["by"]

    people = []
    for members in groups.values():
        name = _choose(members)
        found = sorted(({**m, "by": model} for model, _, kept in members for m in kept), key=place)
        person = Person(name, found[0]["field"], max(m["score"] for m in found), found,
                        sorted({model for model, _, _ in members}), sorted({p.name for _, p, _ in members} - {name}))
        if not (drop_gliner_roles and is_gliner_role(person.name, person.aliases, person.found_by)):
            people.append(person)
    return sorted(people, key=lambda p: place(p.mentions[0]))
