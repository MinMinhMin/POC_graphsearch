"""Từ tín hiệu ra (loại node, mức bằng chứng) (thiết kế mục 6.4 và bổ sung 5.1)."""
from dataclasses import dataclass

WEAKNESS = ("E1", "E2", "E3", "E4", "L", "C")     # mạnh đến yếu
CHEAP = frozenset({"dang", "name", "desc"})
MODEL = frozenset({"ner", "cls"})


@dataclass(frozen=True)
class Decision:
    node_type: str
    level: str
    signals: tuple


def _only(types):
    return next(iter(types))


def decide(signals):
    signals = tuple(signals)
    by_source = {s.source: s for s in signals}
    if "override" in by_source:
        return Decision(_only(by_source["override"].types), "E1", signals)
    group = _only(by_source["group"].types)
    others = [s for s in signals if s.source not in ("group", "llm")]
    if all(group in s.types for s in others):
        sources = {s.source for s in others}
        level = "E2" if sources & CHEAP else "E3" if sources & MODEL else "E4"
        return Decision(group, level, signals)

    # Có mâu thuẫn. LLM chỉ gỡ được khi loại nó chọn đã có ít nhất một tín hiệu khác ủng hộ.
    llm = by_source.get("llm")
    if llm and any(_only(llm.types) in s.types for s in signals if s.source != "llm"):
        return Decision(_only(llm.types), "L", signals)
    node_type = group
    if "name" in by_source and "desc" in by_source:
        common = by_source["name"].types & by_source["desc"].types
        if len(common) == 1 and group not in common:
            node_type = _only(common)
    return Decision(node_type, "C", signals)
