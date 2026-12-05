"""Biến thể "dòng chỉ có tiêu đề" (thiết kế gom node người, mục 11).

Dòng của out/ hay chỉ có tiêu đề ghi nhiều người ("Đám cưới A và B"). Dữ liệu Wikipedia gần như không có kiểu đó,
nên tiêu đề được lấy từ một khúc câu thật của đoạn, và những người được khúc đó nhắc tới bỏ câu của mình.
"""
import hashlib
import re
from collections import defaultdict
from dataclasses import replace

from src.entity.grouping import wiki

AROUND = 1          # số từ nhiều nhất giữ thêm mỗi bên của khúc
LONGEST = 10        # số từ tối đa từ tên đầu đến tên cuối của khúc
_EDGES = " .,;:!?…"


def title_from(members):
    """Khúc ngắn nhất của một câu thật chứa hai tên khác nhau trong các Item members, kèm vài từ hai bên; không có thì
    None. Tiêu đề thật của ta ngắn và phần lớn là tên, nên không lấy câu liệt kê dài."""
    said = defaultdict(list)
    for item in members:
        for sentence, spans in item.sentences:
            said[sentence] += [(start, end, item.name) for start, end in spans]
    best = None
    for sentence, hits in said.items():
        hits.sort()
        words = [found.span() for found in re.finditer(r"\S+", sentence)]
        at = [next(i for i, (_, end) in enumerate(words) if end > start) for start, _, _ in hits]
        to = [next(i for i, (_, end) in enumerate(words) if end >= stop) for _, stop, _ in hits]
        for chosen, first in enumerate(at):
            other = next((i for i in range(chosen + 1, len(hits)) if hits[i][2] != hits[chosen][2]), None)
            if other is not None and to[other] - first < LONGEST:
                key = (to[other] - first, sentence, first)
                if best is None or key < best[0]:
                    best = (key, words, to[other])
    if best is None:
        return None
    (_, sentence, first), words, last = best
    mixed = int(hashlib.sha1(sentence.encode("utf-8")).hexdigest()[:8], 16)    # số từ giữ thêm đổi theo câu
    before, after = mixed % (AROUND + 1), mixed // (AROUND + 1) % (AROUND + 1)
    return sentence[words[max(0, first - before)][0]:words[min(len(words) - 1, last + after)][1]].strip(_EDGES)


def titled(members):
    """members: [(item, là vai)] của một đoạn. Trả các item theo cùng thứ tự: người được tiêu đề mới nhắc tới chỉ còn
    tiêu đề đó, người khác giữ nguyên. Vai chỉ đổi khi chính tiêu đề cho thấy đó là vai. Đổi được dưới hai người thì
    giữ nguyên cả đoạn."""
    items = [item for item, _ in members]
    title = title_from(items)
    if title is None:
        return items
    named = wiki.occurrences(title, {item.name for item in items})
    changed = [i for i, (item, role) in enumerate(members)
               if item.name in named and (not role or any(wiki.is_role(title, start) for start, _ in named[item.name]))]
    if len(changed) < 2:
        return items
    for i in changed:
        others = tuple(sorted(set(named) - {items[i].name}))
        items[i] = replace(items[i], title=title, others=others, sentences=(), status="")
    return items


def variant(items, truth):
    """(bản của items với mọi đoạn đổi được thành dòng chỉ có tiêu đề, chỉ số các node đã đổi)."""
    rows = defaultdict(list)
    for index, item in enumerate(items):
        rows[item.record_id].append(index)
    found = list(items)
    for places in rows.values():
        for index, item in zip(places, titled([(items[i], truth[i][1]) for i in places])):
            found[index] = item
    return found, [i for i, item in enumerate(found) if item is not items[i]]
