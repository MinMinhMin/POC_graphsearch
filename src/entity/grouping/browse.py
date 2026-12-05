"""Đọc kết quả gom để xem trên giao diện, và đưa bản xem trước vào out/ (thiết kế gom node người, mục 9)."""
import html
import json
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path

from contract import ids
from src.entity import files
from src.entity.grouping import inputs, run


@dataclass(frozen=True)
class Nodes:
    items: dict             # node_id -> Item của mọi node người, theo thứ tự node_id
    paths: dict             # node_id -> nhóm dữ liệu của dòng, "" khi không rõ


@dataclass(frozen=True)
class Result:
    persons: dict           # person_id -> dòng của persons.jsonl
    member: dict            # node_id -> dòng của membership.jsonl
    near: dict              # person_id -> [(person_id được gợi ý, điểm)], gần nhất trước
    summary: dict


def load_nodes(out):
    out = Path(out)
    nodes = files.read_rows(out / "nodes.jsonl")
    items = {item.node_id: item for item in inputs.items(nodes, files.read_rows(out / "id_map.jsonl"))}
    paths = {node["node_id"]: (node["attributes"].get("record") or {}).get("path") or ""
             for node in nodes if node["node_id"] in items}
    return Nodes(items, paths)


def load_result(directory):
    """Kết quả gom trong directory; thiếu một trong bốn file thì None."""
    found = [Path(directory) / name for name in run.FILES]
    if not all(path.is_file() for path in found):
        return None
    persons, member, suggestions = (files.read_rows(path) for path in found[:3])
    near = defaultdict(list)
    for row in suggestions:
        near[row["person_id_a"]].append((row["person_id_b"], row["score"]))
        near[row["person_id_b"]].append((row["person_id_a"], row["score"]))
    return Result({row["person_id"]: row for row in persons}, {row["node_id"]: row for row in member},
                  {key: sorted(value, key=lambda other: (-other[1], other[0])) for key, value in near.items()},
                  json.loads(found[3].read_text("utf-8")))


def stale(nodes, result):
    """Kết quả được gom từ một bộ node khác bộ đang có."""
    return set(result.member) != set(nodes.items)


def search(result, query, limit):
    """(tối đa limit người có tên hoặc cách viết khác chứa query, tổng số người khớp); đông node trước."""
    wanted = ids.normalize_name(query)
    found = [person for person in result.persons.values()
             if not wanted or any(wanted in ids.normalize_name(name) for name in (person["name"], *person["aliases"]))]
    found.sort(key=lambda person: (-len(person["node_ids"]), person["name"], person["person_id"]))
    return found[:limit], len(found)


def highlighted(sentence, spans):
    """HTML của câu, tên ở các vị trí spans được tô; chữ của data luôn được escape."""
    pieces, last = [], 0
    for start, end in spans:
        pieces += [html.escape(sentence[last:start]), f"<mark>{html.escape(sentence[start:end])}</mark>"]
        last = end
    return "".join(pieces) + html.escape(sentence[last:])


def identical(first, second):
    """Hai thư mục có đủ bốn file kết quả và giống hệt nhau từng byte."""
    pairs = [(Path(first) / name, Path(second) / name) for name in run.FILES]
    return all(a.is_file() and b.is_file() and a.read_bytes() == b.read_bytes() for a, b in pairs)


def publish(source, out):
    """Chép bốn file kết quả từ source vào out; thiếu file nào thì không ghi gì."""
    texts = {Path(out) / name: (Path(source) / name).read_text("utf-8") for name in run.FILES}
    files.write_files(texts)
