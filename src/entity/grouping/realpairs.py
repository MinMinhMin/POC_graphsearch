"""Bộ đo bước gom trên data thật: rút cặp để chấm, đo một cách gom theo cặp đã có nhãn, chọn ngưỡng.

Có hai loại cặp. "find": rút không phụ thuộc mô hình đã dạy, để đo cách gom tìm ra được bao nhiêu cặp đúng. "merged":
rút từ chính các cặp một lần gom cho chung nhóm, để đo độ đúng của lần gom đó. Nhãn do máy chấm, không phải nhãn người.
Hai phần (chọn ngưỡng và chấm cổng) chia theo dòng dữ liệu nên không node nào nằm ở cả hai.
"""
import hashlib
import random
from collections import Counter, defaultdict
from itertools import combinations

from contract import ids

PARTS = ("calibration", "test")
SAME_NAME, OTHER_NAME, SAME_ROW = "cùng tên, khác dòng", "khác tên", "cùng dòng"
FIND_STRATA = (SAME_NAME, OTHER_NAME, SAME_ROW)
LITTLE, FAMOUS_GROUP = "ít thông tin", "được nhắc nhiều"
GROUPS = (*FIND_STRATA, LITTLE, FAMOUS_GROUP)
FAMOUS = 20                          # số cụm lớn nhất được coi là "được nhắc nhiều"


def part_of(record_id):
    """Phần của mọi node thuộc một dòng; cố định, không theo seed, để các lần rút sau không trộn hai phần."""
    return PARTS[hashlib.sha1(record_id.encode("utf-8")).digest()[0] % 2]


def _key(items, a, b):
    return frozenset((items[a].node_id, items[b].node_id))


def _take_turns(groups, count, rng, taken, items):
    """Tối đa count cặp, mỗi khóa của groups lần lượt góp một cặp chưa lấy."""
    queue = sorted(groups)
    rng.shuffle(queue)
    pools = {key: rng.sample(groups[key], len(groups[key])) for key in queue}
    found = []
    while queue and len(found) < count:
        again = []
        for key in queue:
            if len(found) == count:
                break
            while pools[key]:
                a, b = pools[key].pop()
                if _key(items, a, b) not in taken:
                    taken.add(_key(items, a, b))
                    found.append((a, b))
                    again.append(key)
                    break
        queue = again
    return found


def find_pairs(items, neighbours, per_stratum, seed=1, skip=frozenset(), held=frozenset()):
    """{phần: [(nhóm cặp, chỉ số a, chỉ số b)]}, không phụ thuộc mô hình đã dạy.

    neighbours[i]: chỉ số các node gần node i theo bộ mã hóa chưa dạy, nguồn của cặp khác tên. skip: các cặp
    (frozenset hai node_id) đã chấm, không rút lại. held: node đã dùng để chọn ngưỡng, không được vào phần chấm cổng.
    Chỉ node được đem so mới vào mẫu."""
    rng = random.Random(seed)
    names = [ids.normalize_name(item.name) for item in items]
    parts = [None if item.status else part_of(item.record_id) for item in items]
    parts = [None if part == "test" and item.node_id in held else part for item, part in zip(items, parts)]
    taken, found = set(skip), {}
    for part in PARTS:
        mine = [i for i, own in enumerate(parts) if own == part]
        by_name, by_row = defaultdict(list), defaultdict(list)
        for i in mine:
            by_name[names[i]].append(i)
            by_row[items[i].record_id].append(i)
        strata = {
            SAME_NAME: {name: [(a, b) for a, b in combinations(group, 2) if items[a].record_id != items[b].record_id]
                        for name, group in by_name.items()},
            OTHER_NAME: {name: [(a, b) for a in group for b in neighbours[a]
                                if parts[b] == part and names[b] != name and items[b].record_id != items[a].record_id]
                         for name, group in by_name.items()},
            SAME_ROW: {row: list(combinations(group, 2)) for row, group in by_row.items()}}
        found[part] = [(stratum, a, b) for stratum in FIND_STRATA
                       for a, b in _take_turns({k: v for k, v in strata[stratum].items() if v}, per_stratum, rng,
                                               taken, items)]
    return found


def _traces(item, names):
    """Những thứ của một node mà bộ dạy và bộ đo không được dùng chung."""
    found = {("dòng", item.record_id), ("tên dòng", ids.normalize_name(item.title)),
             *(("câu", ids.normalize_name(sentence)) for sentence, _ in item.sentences)}
    if names:
        found.add(("tên", ids.normalize_name(item.name)))
    return found


def tainted(items, used, names=True):
    """node_id của mọi node dính tới các node đã dùng (used): chính nó, cùng dòng, cùng tên dòng, chung một câu (data
    có câu chép sang nhiều dòng), và khi names thì cùng tên."""
    used = set(used)
    taken = set()
    for item in items:
        if item.node_id in used:
            taken |= _traces(item, names)
    return {item.node_id for item in items if item.node_id in used or _traces(item, names) & taken}


def train_pool(items, measured):
    """Chỉ số các node được dùng để dạy: được đem so, thuộc phần "chọn ngưỡng", và không chung dòng, tên dòng, câu hay
    tên với node nào của bộ đo (measured: các node_id)."""
    held = tainted(items, measured)
    return [i for i, item in enumerate(items)
            if not item.status and part_of(item.record_id) == "calibration" and item.node_id not in held]


def teachable(rows, items, measured=()):
    """Các hàng [(loại, node a, node b, nhãn)] được đem dạy: bỏ cặp đối chứng, đáp án "unsure", node không còn trong
    data, và cặp có node dính tới bộ đo (tainted)."""
    known = {item.node_id for item in items}
    held = tainted(items, measured)
    return [row for row in rows if row[0] != "control" and row[3] != "unsure"
            and row[1] in known and row[2] in known and row[1] not in held and row[2] not in held]


def _groups_of(a, b, famous):
    first = (SAME_ROW if a.record_id == b.record_id
             else SAME_NAME if ids.normalize_name(a.name) == ids.normalize_name(b.name) else OTHER_NAME)
    found = [first]
    if not a.sentences or not b.sentences:
        found.append(LITTLE)
    if famous:
        found.append(FAMOUS_GROUP)
    return found


def measure(items, labels, labelled, famous=FAMOUS):
    """Số đo của một cách gom (labels: nhãn cụm của từng item) trên cặp đã chấm [(loại, node a, node b, nhãn)].

    Độ đúng của một nhóm cặp tính trên các cặp cách gom đã gộp; "unsure" để riêng, cặp đối chứng không tính. "found" so
    số cặp đúng tìm ra được với cách chỉ gộp tên trùng, chỉ trên cặp rút không phụ thuộc mô hình ("find")."""
    position = {item.node_id: i for i, item in enumerate(items)}
    sizes = Counter(int(label) for label in labels)
    biggest = {label for label, size in sorted(sizes.items(), key=lambda x: (-x[1], x[0]))[:famous] if size > 1}
    tally = {group: Counter() for group in GROUPS}
    same = found = by_name = 0
    for origin, first, second, label in labelled:
        if origin == "control" or first not in position or second not in position:
            continue
        a, b = position[first], position[second]
        merged = labels[a] == labels[b]
        if merged:
            for group in _groups_of(items[a], items[b], int(labels[a]) in biggest):
                tally[group][label] += 1
        if origin == "find" and label == "same":
            same += 1
            found += bool(merged)
            by_name += (not items[a].status and not items[b].status
                        and ids.normalize_name(items[a].name) == ids.normalize_name(items[b].name))
    groups = {}
    for group, counted in tally.items():
        judged = counted["same"] + counted["different"]
        groups[group] = {"right": counted["same"], "wrong": counted["different"], "unsure": counted["unsure"],
                         "precision": counted["same"] / judged if judged else None}
    return {"groups": groups, "same": same, "found": found, "found_by_name": by_name}


def reaches(measured, goal, require_found=True):
    """Mọi nhóm cặp đúng trên goal; khi require_found thì còn phải tìm được không ít cặp đúng hơn cách chỉ gộp tên
    trùng."""
    shares = [row["precision"] for row in measured["groups"].values() if row["precision"] is not None]
    return (bool(shares) and all(share > goal for share in shares)
            and (not require_found or measured["found"] >= measured["found_by_name"]))


def choose(table, goal, require_found=True):
    """Trong [(ngưỡng, số đo)], ngưỡng đạt (xem reaches) mà tìm được nhiều cặp đúng nhất (bằng nhau thì ngưỡng cao
    hơn); không mức nào đạt thì None."""
    passing = [(measured["found"], threshold) for threshold, measured in table
               if reaches(measured, goal, require_found)]
    return max(passing)[1] if passing else None
