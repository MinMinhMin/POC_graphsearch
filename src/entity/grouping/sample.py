"""Mẫu cặp để chủ repo chấm tay sau khi gom (thiết kế gom node người, mục 13.4).

Chỉ lấy cặp máy đã cho chung một người. Từ khóa vai diễn ở đây chỉ để chọn cặp đưa ra xem, không dùng khi gom.
"""
import random
import re
import sys
from collections import defaultdict
from itertools import combinations
from pathlib import Path

from contract import ids
from src.entity import files, kinds, text
from src.entity.grouping import inputs, wiki

# loại cặp và số cặp muốn lấy; loại hiếm đứng trước để không bị loại khác lấy mất cặp
SAMPLE = (("cùng dòng", 10), ("có chữ chỉ vai", 10), ("ít thông tin", 15), ("khác tên", 20),
          ("người có nhiều lần nhắc", 15), ("cùng tên, khác dòng", 30))
FAMOUS_KIND, FAMOUS = "người có nhiều lần nhắc", 20
DESCRIPTION_LIMIT = 300
_GRADED = re.compile(r"^\*\*Chấm:\*\*[ \t]*\S", re.M)


def _same_name(a, b):
    return ids.normalize_name(a.name) == ids.normalize_name(b.name)


def _fits(kind, a, b, roles):
    return {"cùng dòng": lambda: a.record_id == b.record_id,
            "có chữ chỉ vai": lambda: a.node_id in roles or b.node_id in roles,
            "ít thông tin": lambda: not a.sentences or not b.sentences,
            "khác tên": lambda: a.record_id != b.record_id and not _same_name(a, b),
            FAMOUS_KIND: lambda: True,
            "cùng tên, khác dòng": lambda: a.record_id != b.record_id and _same_name(a, b)}[kind]()


def _group_key(membership):
    """Khóa mã nhóm của các dòng membership (person_id, organization_id, location_id)."""
    row = membership[0]
    return next(key for key in row if key.endswith("_id") and key != "node_id")


def pairs(items, membership, seed=1, wanted=SAMPLE, famous=FAMOUS, skip=frozenset()):
    """[(loại cặp, item a, item b)] trong cùng một nhóm; các nhóm lần lượt góp mỗi nhóm một cặp. skip: các cặp
    (frozenset hai node_id) đã chấm, không rút lại."""
    rng = random.Random(seed)
    key = _group_key(membership) if membership else "person_id"
    person = {row["node_id"]: row[key] for row in membership}
    groups = defaultdict(list)
    for item in items:
        groups[person[item.node_id]].append(item)
    groups = {key: found for key, found in groups.items() if len(found) > 1}
    biggest = set(sorted(groups, key=lambda key: (-len(groups[key]), key))[:famous])
    roles = {item.node_id for item in items
             if any(wiki.is_role(value, start) for value, spans in item.sentences for start, _ in spans)}
    taken, found = set(), []
    for kind, count in wanted:
        queue = [key for key in sorted(groups) if kind != FAMOUS_KIND or key in biggest]
        rng.shuffle(queue)
        picked = 0
        while queue and picked < count:
            again = []
            for key in queue:
                if picked == count:
                    break
                fitting = [(a, b) for a, b in combinations(groups[key], 2)
                           if (a.node_id, b.node_id) not in taken and frozenset((a.node_id, b.node_id)) not in skip
                           and _fits(kind, a, b, roles)]
                if fitting:
                    a, b = rng.choice(fitting)
                    taken.add((a.node_id, b.node_id))
                    found.append((kind, a, b))
                    picked += 1
                    again.append(key)
            queue = again
    return found


def short_description(record):
    """Mô tả của dòng, đã làm sạch và cắt ngắn để người chấm đọc."""
    value = text.clean(text.description(record))
    if len(value) > DESCRIPTION_LIMIT:
        value = value[:DESCRIPTION_LIMIT].rsplit(" ", 1)[0] + " …"
    return value


def _node(label, item, score, paths, descriptions, word="người"):
    lines = [f"- {label}: **{item.name}** (dòng: {item.title}; điểm trong {word} này: {score:.3f})",
             f"  - nhóm: {paths.get(item.node_id) or '(không rõ)'}"]
    if item.others:
        lines.append(f"  - {word} khác cùng dòng: {', '.join(item.others)}")
    if descriptions.get(item.node_id):
        lines.append(f"  - mô tả của dòng: {descriptions[item.node_id]}")
    lines += [f"  - câu có tên: {inputs.marked(value, spans)}" for value, spans in item.sentences]
    return lines


def sheet(found, membership, paths, descriptions=None, kind=kinds.PERSON):
    """File markdown để chấm; mã node nằm trong chú thích ẩn dưới mỗi cặp."""
    descriptions = descriptions or {}
    word = kinds.KINDS[kind].local_entity
    score = {row["node_id"]: row["score"] for row in membership}
    lines = [f"# Mẫu chấm: các cặp máy cho là cùng một {word}", "",
             "Sau chữ **Chấm** của mỗi cặp, ghi một trong ba:",
             f"- `Cùng`: cùng một {word} (kể cả khi tên viết khác nhau);",
             f"- `Khác`: chắc chắn là hai {word} khác nhau (vai diễn so với người thật cũng ghi `Khác`);",
             "- `?`: không đủ thông tin để biết.", "",
             "`[M] … [/M]` đánh dấu tên đang xét trong câu. Mẫu chọn theo từng loại cặp, mỗi người lần lượt góp "
             "một cặp, nên đọc kết quả theo từng loại; đây không phải mẫu ngẫu nhiên đều trên mọi cặp.", ""]
    for number, (kind, a, b) in enumerate(found, 1):
        lines += [f"## {number}. {kind}", ""]
        lines += _node("A", a, score[a.node_id], paths, descriptions, word)
        lines += _node("B", b, score[b.node_id], paths, descriptions, word)
        lines += ["", f"<!-- {a.node_id} | {b.node_id} -->", "**Chấm:** ", ""]
    return "\n".join(lines)


def main(args):
    try:
        out, review = Path(args.out), Path(args.review)
        if review.is_file() and _GRADED.search(review.read_text("utf-8")):
            print(f"lỗi: {review} đã có chỗ được chấm; chọn tên khác bằng --review", file=sys.stderr)
            return 1
        nodes = files.read_rows(out / "nodes.jsonl")
        membership_file = kinds.group_files(args.type)[1]
        membership = files.read_rows(out / membership_file)
        if not membership:
            print(f"lỗi: chưa có {out / membership_file}: chạy python -m src.entity group --type {args.type} trước",
                  file=sys.stderr)
            return 1
        items = inputs.items(nodes, files.read_rows(out / "id_map.jsonl"), args.type)
        records = {record["id"]: record for record in files.read_rows(args.data)}
        paths, descriptions = {}, {}
        for node in nodes:
            paths[node["node_id"]] = (node["attributes"].get("record") or {}).get("path")
            descriptions[node["node_id"]] = short_description(records.get(node["source_ids"][0], {}))
        found = pairs(items, membership, args.seed)
        files.write_files({review: sheet(found, membership, paths, descriptions, args.type)})
    except (OSError, ValueError, KeyError) as error:
        print(f"lỗi: {error!r}", file=sys.stderr)
        return 1
    print(f"đã ghi {len(found)} cặp vào {review}")
    return 0
