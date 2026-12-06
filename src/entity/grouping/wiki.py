"""Dữ liệu dạy và đo từ dump Wikipedia tiếng Việt (thiết kế gom node người, mục 11).

Mỗi đoạn văn được coi như một "dòng" của out/: người được nhắc thành node đúng dạng inputs.Item, kèm đáp án
là trang mà liên kết trỏ tới. Từ khóa vai diễn chỉ dùng ở đây, không dùng khi gom.
"""
import bz2
import hashlib
import heapq
import json
import random
import re
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path
from xml.etree import ElementTree

from contract import ids
from src.entity import files, kinds, text
from src.entity.grouping import inputs, kinddata, wikitext

PER_PERSON = 50                          # một người nhiều lần nhắc không được lấn át dữ liệu
SPLITS = ("train", "val", "test")
SAMPLE = (("cùng người, khác dòng", True, 15), ("trùng tên, khác người", False, 10), ("tên gần, khác người", False, 10),
          ("cùng đoạn, khác người", False, 5), ("vai và người thật", False, 10))
_TITLE_NOTE = re.compile(r"\s*\([^()]*\)\s*$")
_RAW_TARGET = re.compile(r"\[\[([^\[\]|#]+)")
_CUE_WORDS = (r"(?<!\w)(?:vai diễn|đóng vai|thủ vai|trong vai|vào vai|h(?:óa|oá) thân(?: thành)?|vai)\s+"
              r"(?:(?:vua|chúa|bà|ông|cô|chị|anh|nàng|chàng|công chúa|hoàng hậu|thái hậu|nhân vật)\s+){0,2}"
              r"[\"“'‘]?")
_ROLE = re.compile(_CUE_WORDS + "$", re.I)
_CUE = re.compile(_CUE_WORDS, re.I)
_WORDS = re.compile(r"[^\W\d_][\w'’\-]*(?: [^\W\d_][\w'’\-]*)*")
ACTED_WORDS = 4                          # tên vai không liên kết dài hơn thế thì bỏ
UNLINKED = "vai:"                        # đầu mã người của một tên vai không liên kết
_EDGES = " \"'“”‘’.,;:()[]«»-–"


def pages(path):
    """(tiêu đề, đích đổi hướng hoặc None, wikitext) của mọi bài (namespace 0) trong dump."""
    with bz2.open(path, "rb") as stream:
        events = ElementTree.iterparse(stream, events=("start", "end"))
        _, root = next(events)
        for event, element in events:
            if event != "end" or element.tag.rsplit("}", 1)[-1] != "page":
                continue
            fields = {child.tag.rsplit("}", 1)[-1]: child for child in element}
            if fields["ns"].text == "0":
                content = next((c.text or "" for c in fields["revision"] if c.tag.rsplit("}", 1)[-1] == "text"), "")
                title = wikitext.target_title(fields["title"].text)
                target = fields["redirect"].get("title") if "redirect" in fields else None
                target = wikitext.target_title(target) if target else wikitext.redirect_target(content)
                yield title, target, content
            root.clear()


def person_index(found):
    """(tiêu đề các trang người, {trang đổi hướng: trang người ở cuối chuỗi})."""
    persons, steps = set(), {}
    for title, target, content in found:
        if target:
            steps[title] = target
        elif wikitext.is_person(content):
            persons.add(title)
    redirects = {}
    for title in steps:
        current, seen = title, set()
        while current in steps and current not in seen:
            seen.add(current)
            current = steps[current]
        if current in persons:
            redirects[title] = current
    return persons, redirects


def is_role(value, start):
    """Ngay trước vị trí start là từ chỉ vai diễn; "vai trò" không tính."""
    return bool(_ROLE.search(value[max(0, start - 60):start]))


def base_title(title):
    return _TITLE_NOTE.sub("", title)


def person_names(persons, redirects):
    """Tên chuẩn hóa của mọi trang người và trang đổi hướng tới người (bỏ phần trong ngoặc)."""
    return {ids.normalize_name(base_title(title)) for title in (*persons, *redirects)}


class LeakError(Exception):
    """Dữ liệu kiểm hoặc kiểm định dùng chung thực thể, bài, đoạn hay câu với tập dạy."""


def article_of(record_id):
    """Tên bài nguồn của một dòng Wikipedia ("<tên bài>#<số đoạn>")."""
    return record_id.rsplit("#", 1)[0]


def split_of(person):
    """Người cùng tiêu đề (bỏ phần trong ngoặc) luôn cùng một tập."""
    key = ids.normalize_name(base_title(person))
    bucket = int(hashlib.sha1(key.encode("utf-8")).hexdigest()[:8], 16) % 100
    return "train" if bucket < 80 else "val" if bucket < 90 else "test"


def _name(label):
    """Nhãn liên kết có giống một tên không; chữ thường đầu ("anh", "nhà vua") thì không."""
    value = label.strip(_EDGES)
    usable = len(value) >= 2 and value[0].isupper() and len(value.split()) <= 8 and not any(c.isdigit() for c in value)
    return value if usable else None


def _acted(paragraph, named):
    """[(vị trí, tên)] viết hoa đứng ngay sau từ chỉ vai, không nằm trong liên kết và không phải tên một người."""
    found = []
    for cue in _CUE.finditer(paragraph.text):
        phrase = _WORDS.match(paragraph.text, cue.end())
        words = []
        for word in phrase.group().split(" ") if phrase else ():
            if not word[0].isupper():
                break
            words.append(word)
        start, name = cue.end(), _name(" ".join(words))
        after = paragraph.text[cue.end() + len(words[0]):][:2] if len(words) == 1 else ""
        if after[:1] == " " and after[1:].islower():
            continue                     # "Tiến sĩ", "Đại úy": một từ nối sang chữ thường thường là chức danh bị cắt
        if (name and len(words) <= ACTED_WORDS and ids.normalize_name(name) not in named
                and not any(start < b and start + len(name) > a for a, b, _ in paragraph.links)):
            found.append((start, name))
    return found


def _mentions(paragraph, title, lead, persons, redirects, named, roles=True):
    """[(vị trí, tên, người, là vai)] của một đoạn. roles: có nhận vai diễn không (chỉ dữ liệu người)."""
    found = []
    for start, end, target in paragraph.links:
        target = redirects.get(target, target)
        name = _name(paragraph.text[start:end])
        if target in persons and name:
            found.append((start, name, target, roles and is_role(paragraph.text, start)))
    if lead and title in persons:
        bold = [(start, paragraph.text[start:end]) for start, end in paragraph.bold]
        position = paragraph.text.find(base_title(title))
        if position >= 0:
            bold.append((position, base_title(title)))
        found += [(start, _name(label), title, False) for start, label in bold if _name(label)]
    if roles:
        linked = {name for _, name, _, _ in found}
        found += [(start, name, UNLINKED + ids.normalize_name(name), True)
                  for start, name in _acted(paragraph, named) if name not in linked]
    return found


def occurrences(sentence, names):
    """{tên: [(đầu, cuối)]}; chỗ thuộc một tên dài hơn không tính cho tên ngắn nằm trong nó."""
    hits = [(m.start(), m.end(), name) for name in names if name in sentence
            for m in re.finditer(r"(?<!\w)" + re.escape(name) + r"(?!\w)", sentence)]
    taken, found = [], defaultdict(list)
    for start, end, name in sorted(hits, key=lambda h: (h[0] - h[1], h[0], h[2])):
        if all(end <= a or start >= b for a, b in taken):
            taken.append((start, end))
            found[name].append((start, end))
    return {name: tuple(sorted(spans)) for name, spans in found.items()}


def _row(paragraph, number, title, mentions):
    targets, role, first = defaultdict(set), defaultdict(bool), {}
    for start, name, target, acting in mentions:
        targets[name].add(target)
        role[name] |= acting
        first[name] = min(start, first.get(name, start))
    names = sorted((name for name in targets if len(targets[name]) == 1), key=lambda name: (first[name], name))
    if not names:
        return []
    said = defaultdict(list)
    for sentence in text.sentences(paragraph.text):
        for name, spans in occurrences(sentence, targets).items():
            said[name].append((sentence, spans))
    record = f"{title}#{number}"
    return [(inputs.Item(ids.person_node_id(record, position), record, name, title,
                         tuple(sorted(other for other in names if other != name)), tuple(said[name]), ""),
             next(iter(targets[name])), role[name])
            for position, name in enumerate(names, 1)]


def rows(title, content, persons, redirects, named=None, roles=True):
    """Các "dòng" của một trang: mỗi đoạn có người là một danh sách (item, người, là vai).

    named: person_names(persons, redirects) đã tính sẵn. roles: nhận tên vai diễn ("đóng vai X") làm node vai; tổ chức
    và địa điểm tắt đi, vì tên nhân vật phim không phải loại đó."""
    if title not in persons and not (roles and _CUE.search(content)):     # lọc rẻ: trang không nhắc ai thì khỏi đọc kỹ
        linked = (wikitext.target_title(raw) for raw in _RAW_TARGET.findall(content))
        if not any(redirects.get(target, target) in persons for target in linked):
            return []
    named = person_names(persons, redirects) if named is None else named
    found = []
    for number, paragraph in enumerate(wikitext.paragraphs(content)):
        row = _row(paragraph, number, title,
                   _mentions(paragraph, title, number == 0, persons, redirects, named, roles))
        if row:
            found.append(row)
    return found


# ---- dựng bộ dữ liệu ----

LEAK_KEYS = ("entities", "articles", "paragraphs", "sentences")


def leakage(by_split):
    """Với val và test: số node có thực thể, bài, đoạn hay câu trùng một node của tập train.

    by_split: tập -> [(item, thực thể, là vai)]. Thực thể so theo tên bỏ phần trong ngoặc, như split_of."""
    train = by_split.get("train", [])
    seen = {"entities": {ids.normalize_name(base_title(entity)) for _, entity, _ in train},
            "articles": {article_of(item.record_id) for item, _, _ in train},
            "paragraphs": {item.record_id for item, _, _ in train},
            "sentences": {sentence for item, _, _ in train for sentence, _ in item.sentences}}
    found = {}
    for split in ("val", "test"):
        nodes = by_split.get(split, [])
        counts = {key: 0 for key in LEAK_KEYS}
        for item, entity, _ in nodes:
            counts["entities"] += ids.normalize_name(base_title(entity)) in seen["entities"]
            counts["articles"] += article_of(item.record_id) in seen["articles"]
            counts["paragraphs"] += item.record_id in seen["paragraphs"]
            counts["sentences"] += any(sentence in seen["sentences"] for sentence, _ in item.sentences)
        found[split] = {"nodes": len(nodes), **counts,
                        **{f"{key}_share": counts[key] / len(nodes) if nodes else 0.0 for key in LEAK_KEYS}}
    return found


def drop_shared_text(by_split):
    """Bỏ khỏi val và test node có câu giống chữ một câu của train (bài khác chép lại cùng một câu).

    -> (các tập sau khi bỏ, số node đã bỏ). Giữ nguyên train."""
    seen = {sentence for item, _, _ in by_split.get("train", []) for sentence, _ in item.sentences}
    kept, dropped = dict(by_split), 0
    for split in ("val", "test"):
        rows = by_split.get(split, [])
        kept[split] = [node for node in rows if not any(sentence in seen for sentence, _ in node[0].sentences)]
        dropped += len(rows) - len(kept[split])
    return kept, dropped


def require_clean(found):
    """Báo lỗi nếu val hoặc test còn node dùng chung gì với tập train."""
    leaks = [f"{split}: {found[split][key]} node chung {key}" for split in ("val", "test") for key in LEAK_KEYS
             if found[split][key]]
    if leaks:
        raise LeakError("dữ liệu chưa tách sạch (" + "; ".join(leaks) + "): không ghi file")

def _pairs(keys):
    return sum(n * (n - 1) // 2 for n in Counter(keys).values())


def pair_counts(nodes):
    """Số cặp mỗi loại ở thiết kế mục 11; nodes là (item, người, là vai)."""
    plain = [(ids.normalize_name(item.name), item.name.split()[-1].lower(), person, item.record_id)
             for item, person, role in nodes if not role]
    same_person = _pairs(p for _, _, p, _ in plain) - _pairs((p, r) for _, _, p, r in plain)
    same_name = _pairs((n, p) for n, _, p, _ in plain) - _pairs((n, p, r) for n, _, p, r in plain)
    near = (_pairs(w for _, w, _, _ in plain) - _pairs((w, n) for n, w, _, _ in plain)
            - _pairs((w, p) for _, w, p, _ in plain) + _pairs((w, n, p) for n, w, p, _ in plain))
    acting = Counter(person for _, person, role in nodes if role)
    ordinary = Counter(p for _, _, p, _ in plain)
    return {"same_person_same_name": same_name,
            "same_person_other_name": same_person - same_name,
            "same_name_other_person": _pairs(n for n, _, _, _ in plain) - _pairs((n, p) for n, _, p, _ in plain),
            "near_name_other_person": near,
            "same_paragraph_other_person": _pairs(r for _, _, _, r in plain) - _pairs((r, p) for _, _, p, r in plain),
            "role_and_person": sum(n * ordinary[person] for person, n in acting.items())}


def _record(item, person, role):
    return {"node_id": item.node_id, "record_id": item.record_id, "name": item.name, "title": item.title,
            "others": item.others, "sentences": item.sentences, "person": person, "role": role}


def read_nodes(path):
    """(items, truth) của một file nodes.<tập>.jsonl; truth là (người, là vai)."""
    items, truth = [], []
    for row in files.read_rows(path):
        sentences = tuple((sentence, tuple(tuple(span) for span in spans)) for sentence, spans in row["sentences"])
        items.append(inputs.Item(row["node_id"], row["record_id"], row["name"], row["title"], tuple(row["others"]),
                                 sentences, ""))
        truth.append((row["person"], row["role"]))
    return items, truth


def build(dump, out_dir, limit_pages=None, per_person=PER_PERSON, progress=None, index=None, clean=False, roles=True):
    """Đọc dump hai lượt, ghi nodes.<tập>.jsonl và summary.json; trả về summary.

    index: (trang, trang đổi hướng) của loại cần dạy; không nêu thì là các trang người. clean: chỉ giữ node có tập của
    thực thể bằng tập của bài nguồn, bỏ khỏi val và test node có câu giống chữ một câu của train, rồi kiểm val và test
    không dùng chung gì với train; còn chung thì LeakError và không ghi file. roles: nhận tên vai diễn làm node vai
    (chỉ dữ liệu người)."""
    persons, redirects = index if index is not None else person_index(pages(dump))
    if progress:
        progress(f"{len(persons)} trang, {len(redirects)} trang đổi hướng")
    kept, read, named, dropped = defaultdict(list), 0, person_names(persons, redirects), 0
    for title, target, content in pages(dump):
        if target:
            continue
        read += 1
        if limit_pages and read > limit_pages:
            break
        if progress and read % 100000 == 0:
            progress(f"{read} bài, {len(kept)} thực thể")
        for row in rows(title, content, persons, redirects, named, roles):
            for item, person, role in row:
                if clean and split_of(person) != split_of(article_of(item.record_id)):
                    dropped += 1
                    continue
                rank = -int(hashlib.sha1(item.node_id.encode("utf-8")).hexdigest()[:15], 16)
                entry = (rank, item.node_id, item, person, role)
                if len(kept[person]) < per_person:
                    heapq.heappush(kept[person], entry)
                else:
                    heapq.heappushpop(kept[person], entry)          # bỏ node có mã băm lớn nhất
    nodes = sorted(((item, person, role) for heap in kept.values() for _, _, item, person, role in heap),
                   key=lambda node: node[0].node_id)
    by_split = {split: [] for split in SPLITS}
    for node in nodes:
        by_split[split_of(node[1])].append(node)
    copied = 0
    if clean:
        by_split, copied = drop_shared_text(by_split)
        nodes = sorted((node for rows in by_split.values() for node in rows), key=lambda node: node[0].node_id)
    records = defaultdict(set)
    for item, person, _ in nodes:
        records[person].add(item.record_id)
    found = leakage(by_split)
    if clean:
        require_clean(found)
    summary = {"person_pages": len(persons), "redirects_to_persons": len(redirects), "pages_read": read,
               "nodes": len(nodes), "persons": len({person for _, person, _ in nodes}),
               "persons_with_two_rows": sum(len(found) > 1 for found in records.values()),
               "role_nodes": sum(role for _, _, role in nodes),
               "unlinked_role_nodes": sum(person.startswith(UNLINKED) for _, person, _ in nodes),
               "per_person_limit": per_person,
               "splits": {split: len(rows) for split, rows in by_split.items()}, "pairs": pair_counts(nodes),
               "leakage": found}
    if clean:
        summary["clean"] = {"kept": len(nodes), "dropped": dropped, "dropped_shared_text": copied}
    out_dir = Path(out_dir)
    wanted = {out_dir / f"nodes.{split}.jsonl": files.jsonl(_record(*node) for node in rows)
              for split, rows in by_split.items()}
    wanted[out_dir / "summary.json"] = json.dumps(summary, ensure_ascii=False, indent=1) + "\n"
    files.write_files(wanted)
    return summary


# ---- mẫu cho người xem ----

def _groups(nodes, key, differs):
    """Các nhóm node cùng key có ít nhất hai giá trị differs."""
    found = defaultdict(list)
    for node in nodes:
        found[key(node)].append(node)
    return [group for _, group in sorted(found.items()) if len({differs(node) for node in group}) > 1]


def sample_pairs(nodes, seed=1):
    """[(loại, cùng người theo Wikipedia, node a, node b)], tối đa 50 cặp theo SAMPLE."""
    rng = random.Random(seed)
    plain = [node for node in nodes if not node[2]]
    person, row = (lambda n: n[1]), (lambda n: n[0].record_id)
    name = lambda n: ids.normalize_name(n[0].name)
    pools = {
        "cùng người, khác dòng": (_groups(plain, person, row), lambda a, b: row(a) != row(b)),
        "trùng tên, khác người": (_groups(plain, name, person), lambda a, b: person(a) != person(b)),
        "tên gần, khác người": (_groups(plain, lambda n: n[0].name.split()[-1].lower(), name),
                                lambda a, b: person(a) != person(b) and name(a) != name(b)),
        "cùng đoạn, khác người": (_groups(plain, row, person), lambda a, b: person(a) != person(b)),
        "vai và người thật": (_groups(nodes, person, lambda n: n[2]), lambda a, b: a[2] != b[2]),
    }
    found = []
    for kind, same, wanted in SAMPLE:
        groups, fits = pools[kind]
        taken = 0
        for group in rng.sample(groups, len(groups)):    # nhóm không có cặp hợp thì lấy nhóm sau
            if taken == wanted:
                break
            first = rng.choice(group)
            second = [node for node in group if node is not first and fits(first, node)]
            if not second:                               # chọn lại đầu kia của cặp
                first, second = next(((a, [b]) for a in group for b in group if a is not b and fits(a, b)),
                                     (first, []))
            if second:
                found.append((kind, same, first, rng.choice(second)))
                taken += 1
    return found


def sample_text(found):
    lines = ["# Mẫu cặp từ dữ liệu dạy Wikipedia", "",
             "Mỗi cặp có đáp án suy ra từ liên kết Wikipedia. Xem đáp án có đúng không: ghi `Đ`, `S` hoặc `?` "
             "vào sau chữ **Chấm**.", ""]
    for number, (kind, same, a, b) in enumerate(found, 1):
        lines += [f"## {number}. {kind}: Wikipedia cho là **{'cùng người' if same else 'khác người'}**", "",
                  f"- A: {inputs.render(a[0])}", f"  - trang đích: {a[1]}{' (vai)' if a[2] else ''}",
                  f"- B: {inputs.render(b[0])}", f"  - trang đích: {b[1]}{' (vai)' if b[2] else ''}", "",
                  "**Chấm:** ", ""]
    return "\n".join(lines)


def main(args):
    try:
        began = time.perf_counter()
        index, out = None, args.out or kinds.wiki_dir(args.kind)
        if args.kind != kinds.PERSON:
            index = kinddata.page_index(pages(args.dump), args.kind, args.share)
        summary = build(args.dump, out, args.limit_pages, per_person=args.per_page, index=index,
                        clean=args.kind != kinds.PERSON, roles=args.kind == kinds.PERSON,
                        progress=lambda line: print(line, flush=True))
        print(json.dumps(summary, ensure_ascii=False, indent=1))
        if args.kind == kinds.PERSON:
            nodes = []
            for split in SPLITS:
                items, truth = read_nodes(Path(out) / f"nodes.{split}.jsonl")
                nodes += [(item, person, role) for item, (person, role) in zip(items, truth)]
            found = sample_pairs(nodes)
            files.write_files({args.sample: sample_text(found)})
            print(f"{len(found)} cặp mẫu -> {args.sample}")
        print(f"{time.perf_counter() - began:.0f} giây")
    except (OSError, ValueError, KeyError, StopIteration, ElementTree.ParseError, LeakError) as error:
        print(f"lỗi: {error!r}", file=sys.stderr)
        return 1
    return 0


def audit(args):
    """In số node val và test dùng chung thực thể, bài, đoạn, câu với tập train của một thư mục dữ liệu đã dựng."""
    try:
        by_split = {}
        for split in SPLITS:
            items, truth = read_nodes(Path(args.data) / f"nodes.{split}.jsonl")
            by_split[split] = [(item, person, role) for item, (person, role) in zip(items, truth)]
        print(json.dumps(leakage(by_split), ensure_ascii=False, indent=1))
    except (OSError, ValueError, KeyError) as error:
        print(f"lỗi: {error!r}", file=sys.stderr)
        return 1
    return 0
