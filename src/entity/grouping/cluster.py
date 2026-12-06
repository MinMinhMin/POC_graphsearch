"""Cặp ứng viên và gom cụm average linkage (thiết kế gom node người, mục 8.3 và 8.4).

Vector đầu vào đã chuẩn hóa độ dài 1. Nhãn của một cụm là chỉ số nhỏ nhất trong cụm; node được đưa vào theo
thứ tự node_id nên phân định bằng chỉ số cũng là phân định theo node_id.
"""
import heapq
from collections import defaultdict
from itertools import combinations

import numpy as np

NEIGHBOURS = 50
CHUNK = 1 << 18                      # số cặp tính điểm một lượt
BLOCK = 2048                         # số node tối đa tìm hàng xóm một lượt
CELLS = BLOCK * 30000                # số ô điểm tối đa một lượt: điểm, điểm đã sắp và chỉ số chiếm chừng 16 byte mỗi ô


def block_for(count):
    """Số node tìm hàng xóm một lượt: giảm khi có nhiều node để khối điểm (lượt × count) vẫn vừa bộ nhớ GPU."""
    return max(1, min(BLOCK, CELLS // max(count, 1)))


def neighbours(vectors, k, device="cpu", block=None):
    """Chỉ số k node giống nhất của từng node (không gồm chính nó); bằng điểm thì chỉ số nhỏ đứng trước."""
    count = len(vectors)
    k = max(0, min(k, count - 1))
    found = np.zeros((count, k), dtype=np.int64)
    if not k:
        return found
    block = block or block_for(count)
    import torch
    everything = torch.from_numpy(np.ascontiguousarray(vectors, dtype=np.float32)).to(device)
    for start in range(0, count, block):
        scores = everything[start:start + block] @ everything.T
        own = torch.arange(len(scores), device=device)
        scores[own, own + start] = float("-inf")
        order = torch.sort(scores, dim=1, descending=True, stable=True).indices[:, :k]
        found[start:start + len(scores)] = order.cpu().numpy()
    return found


def candidate_pairs(vectors, records, k=NEIGHBOURS, device="cpu"):
    """Mảng (m, 2) các cặp i < j: hàng xóm gần nhất và mọi cặp cùng bản ghi."""
    near = neighbours(vectors, k, device)
    own = np.repeat(np.arange(len(near), dtype=np.int64), near.shape[1])
    found = np.stack([own, near.reshape(-1)], axis=1)
    by_record = defaultdict(list)
    for index, record in enumerate(records):
        by_record[record].append(index)
    together = [pair for group in by_record.values() for pair in combinations(group, 2)]
    if together:
        found = np.concatenate([found, np.array(together, dtype=np.int64)])
    if not len(found):
        return np.zeros((0, 2), dtype=np.int64)
    return np.unique(np.sort(found, axis=1), axis=0)


def _sums(vectors, labels):
    """(tổng vector, số node) theo nhãn."""
    total = np.zeros((len(vectors), vectors.shape[1]), dtype=np.float64)
    np.add.at(total, labels, vectors)
    return total, np.bincount(labels, minlength=len(vectors))


def _average(total, size, first, second):
    """Cosine trung bình của mọi cặp node giữa hai cụm, cho từng cặp (first[i], second[i])."""
    scores = np.empty(len(first), dtype=np.float64)
    for start in range(0, len(first), CHUNK):
        a, b = first[start:start + CHUNK], second[start:start + CHUNK]
        scores[start:start + len(a)] = np.einsum("ij,ij->i", total[a], total[b]) / (size[a] * size[b])
    return scores


def merges(vectors, pairs, floor):
    """[(a, b, điểm)] các lần gộp theo thứ tự: mỗi lần là hai cụm có điểm trung bình cao nhất, đến khi dưới floor.

    Chỉ xét hai cụm có ít nhất một cặp ứng viên nối giữa chúng. Cụm b nhập vào cụm a (a < b).
    """
    count = len(vectors)
    total = np.array(vectors, dtype=np.float64)
    size = np.ones(count, dtype=np.int64)
    done = []
    version = [0] * count
    near = [set() for _ in range(count)]
    pairs = np.unique(np.sort(np.asarray(pairs, dtype=np.int64).reshape(-1, 2), axis=1), axis=0)
    pairs = pairs[pairs[:, 0] != pairs[:, 1]]
    for a, b in pairs.tolist():
        near[a].add(b)
        near[b].add(a)
    scores = _average(total, size, pairs[:, 0], pairs[:, 1])
    keep = scores >= floor
    heap = [(-score, a, b, 0, 0) for score, (a, b) in zip(scores[keep].tolist(), pairs[keep].tolist())]
    heapq.heapify(heap)
    while heap:
        score, a, b, seen_a, seen_b = heapq.heappop(heap)
        if version[a] != seen_a or version[b] != seen_b:
            continue                                   # một trong hai cụm đã đổi sau khi tính điểm này
        total[a] += total[b]
        size[a] += size[b]
        done.append((a, b, -score))
        version[a] += 1
        version[b] = -1
        near[a].discard(b)
        near[b].discard(a)
        for other in near[b]:
            near[other].discard(b)
            near[other].add(a)
            near[a].add(other)
        near[b] = set()
        if not near[a]:
            continue
        others = np.fromiter(near[a], dtype=np.int64, count=len(near[a]))
        scores = (total[others] @ total[a]) / (size[others] * size[a])
        for position in np.flatnonzero(scores >= floor).tolist():
            other = int(others[position])
            low, high = sorted((a, other))
            heapq.heappush(heap, (-float(scores[position]), low, high, version[low], version[high]))
    return done


def labels_at(count, sequence, threshold):
    """Nhãn cụm khi dừng chuỗi lần gộp ở lần đầu tiên có điểm dưới threshold."""
    parent = np.arange(count, dtype=np.int64)
    for a, b, score in sequence:
        if score < threshold:
            break
        parent[b] = a
    for index in range(count):                         # cha luôn có chỉ số nhỏ hơn nên đã được rút gọn trước
        parent[index] = parent[parent[index]]
    return parent


def agglomerate(vectors, pairs, threshold):
    """Nhãn cụm sau khi gộp đến khi điểm trung bình cao nhất dưới ngưỡng."""
    return labels_at(len(vectors), merges(vectors, pairs, threshold), threshold)


def suggestions(vectors, pairs, labels, low, threshold):
    """[(nhãn a, nhãn b, điểm)] các cụm cuối có cặp ứng viên nối nhau, điểm trong [low, threshold)."""
    pairs = np.asarray(pairs, dtype=np.int64).reshape(-1, 2)
    if not len(pairs):
        return []
    joined = np.sort(np.asarray(labels)[pairs], axis=1)
    joined = np.unique(joined[joined[:, 0] != joined[:, 1]], axis=0)
    total, size = _sums(vectors, np.asarray(labels))
    scores = _average(total, size, joined[:, 0], joined[:, 1])
    return [(int(a), int(b), float(score)) for (a, b), score in zip(joined, scores) if low <= score < threshold]


def member_scores(vectors, labels):
    """Điểm trung bình giữa mỗi node và các node khác trong cụm; node đứng một mình là None."""
    if not len(vectors):
        return []
    labels = np.asarray(labels)
    total, size = _sums(vectors, labels)
    exact = np.asarray(vectors, dtype=np.float64)
    return [None if size[label] < 2 else float((total[label] @ own - own @ own) / (size[label] - 1))
            for label, own in zip(labels, exact)]
