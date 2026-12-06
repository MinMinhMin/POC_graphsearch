"""Số đo của việc gom (thiết kế gom node người, mục 13.1).

truth[i] = (người, là vai). Một vai không bao giờ cùng người với node thường; hai vai của hai người khác nhau là khác
người; hai lần nhắc vai của cùng một người thì không tính.
Số cặp được đếm bằng tổ hợp theo khóa nên không phải liệt kê cặp, kể cả khi có cụm rất lớn.
"""
from collections import Counter, defaultdict
from itertools import combinations

from contract import ids

GROUPS = ("all", "same_record", "same_name_other_record", "different_name", "missing_sentence")


def same(a, b):
    """True cùng người; False khác; None không tính (hai lần nhắc vai của cùng một người)."""
    if a[1] and b[1]:
        return None if a[0] == b[0] else False
    return a[0] == b[0] and not a[1] and not b[1]


def pair_groups(a, b):
    """Nhóm của một cặp, theo đặc điểm nhìn thấy được."""
    if a.record_id == b.record_id:
        found = {"same_record"}
    elif ids.normalize_name(a.name) == ids.normalize_name(b.name):
        found = {"same_name_other_record"}
    else:
        found = {"different_name"}
    if not a.sentences or not b.sentences:
        found.add("missing_sentence")
    return found


def _pairs(keys):
    """Số cặp node có cùng khóa."""
    return sum(n * (n - 1) // 2 for n in Counter(keys).values())


def _by_group(items, keys, chosen):
    """Số cặp trong các node chosen có cùng keys[i], theo từng nhóm cặp."""
    def count(extra, wanted=chosen):
        return _pairs((keys[i], *extra(items[i])) for i in wanted)

    nothing = lambda item: ()
    record = lambda item: (item.record_id,)
    name = lambda item: (ids.normalize_name(item.name),)
    everything, together = count(nothing), count(record)
    named = count(name) - count(lambda item: record(item) + name(item))
    described = [i for i in chosen if items[i].sentences]
    return {"all": everything, "same_record": together, "same_name_other_record": named,
            "different_name": everything - together - named,
            "missing_sentence": everything - count(nothing, described)}


def pair_report(items, truth, labels):
    """{nhóm: true_positive, predicted, actual, precision, recall}."""
    labels = [int(label) for label in labels]
    everyone = range(len(items))
    roles = [i for i in everyone if truth[i][1]]
    plain = [i for i in everyone if not truth[i][1]]
    person = [truth[i][0] for i in everyone]
    predicted = _by_group(items, labels, everyone)
    uncounted = _by_group(items, list(zip(labels, person)), roles)           # cùng cụm, hai vai của một người
    hit = _by_group(items, list(zip(labels, person)), plain)
    actual = _by_group(items, person, plain)
    report = {}
    for group in GROUPS:
        found, true = predicted[group] - uncounted[group], hit[group]
        report[group] = {"true_positive": true, "predicted": found, "actual": actual[group],
                         "precision": true / found if found else None,
                         "recall": true / actual[group] if actual[group] else None}
    return report


def bcubed(truth, labels):
    """(đúng, phủ) B³ trên các node không phải vai."""
    plain = [(int(label), person) for label, (person, role) in zip(labels, truth) if not role]
    if not plain:
        return None, None
    cluster, person = Counter(c for c, _ in plain), Counter(p for _, p in plain)
    both = Counter(plain)
    precision = sum(both[key] / cluster[key[0]] for key in plain) / len(plain)
    recall = sum(both[key] / person[key[1]] for key in plain) / len(plain)
    return precision, recall


def candidate_ceiling(truth, pairs):
    """Phần cặp cùng người được nối trực tiếp bằng một cặp ứng viên."""
    actual = _pairs(person for person, role in truth if not role)
    if not actual:
        return None
    return sum(same(truth[i], truth[j]) is True for i, j in pairs.tolist()) / actual


def homonym_merge_rate(items, truth, labels):
    """Trong các cặp node thường khác người nhưng trùng tên, phần bị gộp."""
    plain = [(ids.normalize_name(items[i].name), truth[i][0], int(labels[i])) for i in range(len(items))
             if not truth[i][1]]
    total = _pairs(name for name, _, _ in plain) - _pairs((name, person) for name, person, _ in plain)
    merged = (_pairs((name, label) for name, _, label in plain)
              - _pairs((name, person, label) for name, person, label in plain))
    return merged / total if total else None


def role_pair_merge_rate(truth, labels):
    """Trong các cặp hai vai của hai người khác nhau, phần bị gộp."""
    acting = [(person, int(label)) for label, (person, role) in zip(labels, truth) if role]
    total = _pairs(0 for _ in acting) - _pairs(person for person, _ in acting)
    merged = _pairs(label for _, label in acting) - _pairs(acting)
    return merged / total if total else None


def _row_rate(items, truth, labels, chosen, wanted):
    """Trong các cặp cùng dòng giữa các node chosen mà same() là wanted, phần nằm chung cụm."""
    rows = defaultdict(list)
    for index in range(len(items)) if chosen is None else chosen:
        rows[items[index].record_id].append(int(index))
    verdicts = [labels[i] == labels[j] for found in rows.values() for i, j in combinations(found, 2)
                if same(truth[i], truth[j]) is wanted]
    return float(sum(verdicts)) / len(verdicts) if verdicts else None


def row_merge_rate(items, truth, labels, chosen=None):
    """Trong các cặp cùng dòng khác người giữa các node chosen (không nêu thì mọi node), phần bị gộp."""
    return _row_rate(items, truth, labels, chosen, False)


def row_join_rate(items, truth, labels, chosen=None):
    """Trong các cặp cùng dòng cùng người (hai tên của một người) giữa các node chosen, phần được gộp."""
    return _row_rate(items, truth, labels, chosen, True)


def role_merge_rate(truth, labels):
    """Trong các cặp (vai, node thường) của cùng người, phần bị gộp."""
    people, clusters = defaultdict(Counter), defaultdict(Counter)
    for label, (person, role) in zip(labels, truth):
        people[person][role] += 1
        clusters[person, int(label)][role] += 1
    total = sum(count[True] * count[False] for count in people.values())
    return sum(count[True] * count[False] for count in clusters.values()) / total if total else None
