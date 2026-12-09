"""Đo bộ mã hóa trên dữ liệu Wikipedia (thiết kế gom node người, mục 8.3, 8.4 và 13).

Ngưỡng chọn trên tập kiểm định, số báo trên tập kiểm thử, cùng cách sinh ứng viên và gom cụm cho mọi cách mã hóa.
"""
import hashlib
import json
import sys
import time
from collections import Counter, defaultdict
from dataclasses import replace
from itertools import combinations
from pathlib import Path

import numpy as np

from contract import ids
from src.entity import files, kinds
from src.entity.grouping import cluster, encoder, inputs, metrics, rowtitle, wiki

GOAL = 0.95                             # độ đúng cặp yêu cầu (13.3)
STEPS = 200                             # số mức ngưỡng được thử
NEIGHBOUR_CHOICES = (10, 20, 50, 100)   # 8.3: số hàng xóm chỉnh trên tập kiểm định
SAME_NAME_GAIN = 0.02                   # chỉ thêm cặp trùng tên khi trần ứng viên tăng từ mức này
FLOOR_PRECISION = 0.3                   # chuỗi gộp chỉ cần đi xuống tới chỗ cặp ứng viên còn đúng chừng này
BASELINES, TUNED = ("mean", "span"), "marked"
RECALL_GAIN = 0.10                      # 13.3: C phải hơn độ phủ của cách tốt nhất trong A, B chừng này
APART_LIMIT = 0.05                      # 13.3: tỷ lệ gộp nhầm tối đa của vai, và của cặp cùng dòng chỉ có tiêu đề
MEASURED = (("at_merge", "merge_threshold"), ("at_all_only", "all_only_threshold"),
            ("at_suggest", "suggest_threshold"), ("at_precision_only", "precision_only_threshold"))


# ---- cặp ứng viên ----

def compared(items):
    """Chỉ số các node được đem so (8.5)."""
    return np.array([index for index, item in enumerate(items) if not item.status], dtype=np.int64)


def _same_name(items, chosen):
    found = defaultdict(list)
    for index in chosen.tolist():
        found[ids.normalize_name(items[index].name)].append(index)
    pairs = [pair for group in found.values() for pair in combinations(group, 2)]
    return np.array(pairs, dtype=np.int64).reshape(-1, 2)


def candidates(vectors, items, k=cluster.NEIGHBOURS, same_name=False, device="cpu"):
    """Cặp ứng viên (chỉ số trong items): hàng xóm gần nhất, cùng dòng, và nếu same_name thì mọi cặp trùng tên."""
    chosen = compared(items)
    if len(chosen) < 2:
        return np.zeros((0, 2), dtype=np.int64)
    found = chosen[cluster.candidate_pairs(vectors[chosen], [items[i].record_id for i in chosen], k, device)]
    if same_name:
        found = np.unique(np.concatenate([found, _same_name(items, chosen)]), axis=0)
    return found


def pair_scores(vectors, pairs):
    found = np.empty(len(pairs), dtype=np.float32)
    for start in range(0, len(pairs), cluster.CHUNK):
        part = pairs[start:start + cluster.CHUNK]
        found[start:start + len(part)] = np.einsum("ij,ij->i", vectors[part[:, 0]], vectors[part[:, 1]])
    return found


def floor_for(truth, pairs, vectors, precision=FLOOR_PRECISION):
    """Điểm thấp nhất mà các cặp ứng viên từ điểm đó trở lên còn đúng ít nhất precision."""
    if not len(pairs):
        return 1.0
    scores = pair_scores(vectors, pairs)
    order = np.argsort(-scores, kind="stable")
    verdicts = [metrics.same(truth[i], truth[j]) for i, j in pairs[order].tolist()]
    right = np.cumsum([verdict is True for verdict in verdicts])
    counted = np.cumsum([verdict is not None for verdict in verdicts])
    good = np.flatnonzero(right >= precision * np.maximum(counted, 1))
    last = good[-1] if len(good) else len(order) // 100        # không chỗ nào đạt: lấy 1% cặp điểm cao nhất
    return float(scores[order[last]]) - 1e-6


# ---- chọn ngưỡng ----

def thresholds(sequence, steps=STEPS):
    """Các mức ngưỡng thử, cao trước: điểm của những lần gộp cách đều nhau trong chuỗi."""
    if not sequence:
        return []
    chosen = np.unique(np.linspace(0, len(sequence) - 1, min(steps, len(sequence))).astype(int))
    return sorted({sequence[i][2] for i in chosen}, reverse=True)


def curve(items, truth, sequence, grid):
    """[(ngưỡng, bảng đúng/phủ theo nhóm)]."""
    return [(t, metrics.pair_report(items, truth, cluster.labels_at(len(items), sequence, t))) for t in grid]


def passes(report, goal, groups):
    return all(report[g]["precision"] is None or report[g]["precision"] >= goal for g in groups)


def separations(truth, sequence, grid, titled=None):
    """{ngưỡng: tỷ lệ gộp nhầm của những thứ 13.3 đòi giữ riêng}. titled là bản chỉ có tiêu đề:
    (items, truth, chuỗi gộp, chỉ số node đã đổi)."""
    found = {}
    for t in grid:
        labels = cluster.labels_at(len(truth), sequence, t)
        rates = {"role": metrics.role_merge_rate(truth, labels),
                 "role_pair": metrics.role_pair_merge_rate(truth, labels)}
        if titled:
            items, other, merged, changed = titled
            rates["title_row"] = metrics.row_merge_rate(items, other, cluster.labels_at(len(items), merged, t), changed)
        found[t] = rates
    return found


def within(rates, limit=APART_LIMIT):
    return all(rate is None or rate <= limit for rate in rates.values())


def choose(found, goal=GOAL, groups=metrics.GROUPS, apart=None):
    """Ngưỡng thấp nhất mà độ đúng của mọi nhóm đạt goal và, nếu nêu apart (xem separations), mọi tỷ lệ gộp nhầm
    nằm trong giới hạn; không mức nào đạt thì None."""
    passing = [t for t, report in found if report["all"]["predicted"] and passes(report, goal, groups)
               and (apart is None or within(apart[t]))]
    return min(passing) if passing else None


def _f1(row):
    total = row["predicted"] + row["actual"]
    return 2 * row["true_positive"] / total if total else 0.0


def suggest(found, below):
    """Ngưỡng gợi ý: F1 cao nhất trong các mức thấp hơn ngưỡng gộp."""
    usable = [(_f1(report["all"]), t) for t, report in found if below is None or t < below]
    return max(usable)[1] if usable else None


# ---- số đo ở một ngưỡng ----

def measure(items, truth, vectors, pairs, threshold, chosen=None):
    """Mọi số của mục 13.1 khi gộp tới threshold; None nghĩa là không gộp gì. chosen: chỉ tính phần gộp nhầm cùng
    dòng trên các node này."""
    count = len(items)
    labels = np.arange(count) if threshold is None else cluster.agglomerate(vectors, pairs, threshold)
    return _described(items, truth, labels, threshold, chosen)


def by_name(items, truth):
    """Mốc so không dùng mô hình: gộp mọi node được đem so có tên trùng sau ids.normalize_name."""
    keys = {}
    labels = np.array([keys.setdefault(("riêng", i) if item.status else ids.normalize_name(item.name), len(keys))
                       for i, item in enumerate(items)], dtype=np.int64)
    return _described(items, truth, labels, None)


def _described(items, truth, labels, threshold, chosen=None):
    count = len(items)
    sizes = Counter(labels.tolist())
    biggest, size = max(sizes.items(), key=lambda found: (found[1], -found[0])) if sizes else (None, 0)
    members = Counter(truth[i] for i in np.flatnonzero(labels == biggest))
    share = max((n for (_, role), n in members.items() if not role), default=0) / size if size else None
    return {"threshold": threshold, "pairs": metrics.pair_report(items, truth, labels),
            "bcubed": list(metrics.bcubed(truth, labels)), "role_merge_rate": metrics.role_merge_rate(truth, labels),
            "role_pair_merge_rate": metrics.role_pair_merge_rate(truth, labels),
            "row_merge_rate": metrics.row_merge_rate(items, truth, labels, chosen),
            "row_join_rate": metrics.row_join_rate(items, truth, labels, chosen),
            "homonym_merge_rate": metrics.homonym_merge_rate(items, truth, labels),
            "clusters": len(sizes), "largest": {"size": size, "majority_share": share}}


def _ceilings(vectors, items, truth, k, device):
    base = candidates(vectors, items, k, device=device)
    named = candidates(vectors, items, k, same_name=True, device=device)
    found = {"neighbours": metrics.candidate_ceiling(truth, base),
             "with_same_name": metrics.candidate_ceiling(truth, named)}
    return found, base, named


def evaluate(val, test, k=cluster.NEIGHBOURS, device="cpu", progress=None, titled=None):
    """val, test là (items, truth, vectors); titled là bản chỉ có tiêu đề của hai tập đó, mỗi bản
    (items, truth, vectors, chỉ số node đã đổi). Chọn cặp ứng viên và các ngưỡng trên val, đo trên test."""
    say = progress or (lambda line: None)
    items, truth, vectors = val
    ceiling, base, named = _ceilings(vectors, items, truth, k, device)
    use_names = ceiling["with_same_name"] - ceiling["neighbours"] >= SAME_NAME_GAIN
    pairs = named if use_names else base
    choices = sorted({c for c in NEIGHBOUR_CHOICES if c <= 2 * k} | {k})
    by_k = {c: metrics.candidate_ceiling(truth, candidates(vectors, items, c, use_names, device)) for c in choices}
    say(f"  kiểm định: trần ứng viên {ceiling}")
    floor = floor_for(truth, pairs, vectors)
    began = time.perf_counter()
    sequence = cluster.merges(vectors, pairs, floor)
    say(f"  kiểm định: {len(sequence)} lần gộp tới {floor:.4f} ({time.perf_counter() - began:.0f} giây)")
    found = curve(items, truth, sequence, thresholds(sequence))
    variant = None
    if titled:
        other, other_truth, other_vectors, changed = titled[0]
        near = candidates(other_vectors, other, k, use_names, device)
        variant = (other, other_truth, cluster.merges(other_vectors, near, floor), changed)
    apart = separations(truth, sequence, [t for t, _ in found], variant)
    merge = choose(found, apart=apart)
    precise = choose(found)
    overall = choose(found, groups=("all",))
    hint = suggest(found, merge)
    say(f"  ngưỡng gộp {merge}, chỉ xét độ đúng {precise}, chỉ xét toàn tập {overall}, gợi ý {hint}")
    step = max(1, len(found) // 40)
    result = {"neighbours": k, "same_name_candidates": bool(use_names), "merge_threshold": merge,
              "precision_only_threshold": precise, "all_only_threshold": overall, "suggest_threshold": hint,
              "val": {"nodes": len(items), "compared": len(compared(items)), "pairs": len(pairs), "floor": floor,
                      "ceiling": ceiling, "ceiling_by_k": by_k, "at_merge": dict(found).get(merge),
                      "apart_at_merge": apart.get(merge),
                      "curve": [[t, report] for t, report in found[::step]],
                      "apart_curve": [[t, apart[t]] for t, _ in found[::step]]}}
    items, truth, vectors = test
    ceiling, base, named = _ceilings(vectors, items, truth, k, device)
    pairs = named if use_names else base
    measured = {"nodes": len(items), "compared": len(compared(items)), "pairs": len(pairs), "ceiling": ceiling}
    for key, threshold in MEASURED:
        measured[key] = measure(items, truth, vectors, pairs, result[threshold])
        say(f"  kiểm thử {key}: {measured[key]['pairs']['all']}")
    result["test"] = measured
    if titled:
        items, truth, vectors, changed = titled[1]
        pairs = candidates(vectors, items, k, use_names, device)
        result["test_title_only"] = {"nodes_changed": len(changed),
                                     **{key: measure(items, truth, vectors, pairs, result[threshold], changed)
                                        for key, threshold in MEASURED}}
        say(f"  kiểm thử, bản chỉ có tiêu đề: phần cùng dòng bị gộp "
            f"{result['test_title_only']['at_merge']['row_merge_rate']}")
    return result


# ---- cổng (13.3) ----

def gate(modes, goal=GOAL):
    """C có được dùng không, xét trên tập kiểm thử ở ngưỡng gộp của mỗi cách."""
    tuned = modes[TUNED]
    measured = tuned["test"]["at_merge"]
    reached = tuned["merge_threshold"] is not None
    shares = {g: row["precision"] for g, row in measured["pairs"].items() if row["precision"] is not None}
    recall = (measured["pairs"]["all"]["recall"] or 0.0) if reached else 0.0
    baseline = max((modes[m]["test"]["at_merge"]["pairs"]["all"]["recall"] or 0.0
                    for m in BASELINES if m in modes and modes[m]["merge_threshold"] is not None), default=0.0)
    precision_ok = reached and all(share >= goal for share in shares.values())
    rates = {"role": measured["role_merge_rate"], "role_pair": measured["role_pair_merge_rate"],
             "title_row": tuned["test_title_only"]["at_merge"]["row_merge_rate"]}
    kept = {name: within({name: rate}) for name, rate in rates.items()}
    gain = recall - baseline
    return {"passed": bool(precision_ok and all(kept.values()) and gain >= RECALL_GAIN),
            "precision_ok": bool(precision_ok), **{f"{name}_ok": ok for name, ok in kept.items()},
            **{f"{name}_merge_rate": rate for name, rate in rates.items()}, "recall": recall,
            "baseline_recall": baseline, "gain": gain,
            "weakest": list(min(shares.items(), key=lambda found: found[1])) if shares else None}


def model_for(mode, base, trained):
    """(thư mục mô hình, cách lấy vector) của một cách mã hóa; C đọc mô hình đã dạy."""
    if mode != TUNED:
        return base, "mean"
    record = Path(trained) / "train.json" if trained else None
    if record is None or not record.is_file():
        raise encoder.EncoderError("chưa có mô hình đã dạy: chạy python -m src.entity group-train, rồi nêu --trained")
    return Path(trained), json.loads(record.read_text("utf-8"))["pooling"]


# ---- dữ liệu ----

def load(path, limit=None):
    """(items, truth) của một tập, với trạng thái 8.5 như khi gom thật."""
    items, truth = wiki.read_nodes(path)
    items = [replace(item, status=inputs.status(item.name, item.title, item.others, item.sentences, ()))
             for item in items]
    return items[:limit], truth[:limit]


def without_sentences(items, share, seed=1):
    """Bản bỏ câu của cả dòng, cho tới khi phần node không có câu đạt share, để giống dữ liệu của ta."""
    rows = Counter(item.record_id for item in items if item.sentences)
    missing = sum(not item.sentences for item in items)
    lost = set()
    for record in sorted(rows, key=lambda r: hashlib.sha1(f"{seed}|{r}".encode("utf-8")).hexdigest()):
        if missing >= share * len(items):
            break
        lost.add(record)
        missing += rows[record]
    return [replace(item, sentences=(), status=inputs.status(item.name, item.title, item.others, (), ()))
            if item.record_id in lost else item for item in items]


def revised(model, vectors, items, changed, progress=None):
    """Vector của bản items: chỉ các node ở chỉ số changed phải mã hóa lại, còn lại lấy từ vectors."""
    found = vectors.copy()
    if changed:
        found[changed] = model.encode([items[i] for i in changed], progress)
    return found


def missing_share(out, kind=kinds.PERSON):
    """Phần node của một loại không có câu trong out/ của ta."""
    out = Path(out)
    found = inputs.items(files.read_rows(out / "nodes.jsonl"), files.read_rows(out / "id_map.jsonl"), kind)
    if not found:
        raise ValueError(f"chưa có node {kind} trong {out / 'nodes.jsonl'}: chạy python -m src.entity build --types "
                         f"{kind}")
    return sum(not item.sentences for item in found) / len(found)


def _sizes(items):
    return {"nodes": len(items), "without_sentence": sum(not item.sentences for item in items),
            "not_compared": sum(bool(item.status) for item in items)}


def run(data, modes, out, report, device="auto", limit=None, progress=print, trained=None, kind=kinds.PERSON):
    """Mã hóa và đo từng cách; ghi report (JSON) sau mỗi cách. trained: thư mục mô hình đã dạy cho cách C; kind: loại
    node, để lấy phần node không có câu trong out/ của ta."""
    import torch
    if device == "auto":
        device = "cuda" if torch.cuda.is_available() else "cpu"
    val_items, val_truth = load(Path(data) / "nodes.val.jsonl", limit)
    test_items, test_truth = load(Path(data) / "nodes.test.jsonl", limit)
    share = missing_share(out, kind)
    bare = without_sentences(test_items, share)
    truths = {"val": val_truth, "test": test_truth}
    titled = {"val": rowtitle.variant(val_items, val_truth), "test": rowtitle.variant(test_items, test_truth)}
    result = {"encoder": f"{encoder.REPO}@{encoder.REVISION}", "kind": kind, "limit": limit,
              "missing_share_out": share,
              "val": _sizes(val_items), "test": _sizes(test_items), "test_without_sentences": _sizes(bare),
              "title_only": {name: {"nodes_changed": len(changed), "rows": len({items[i].record_id for i in changed})}
                             for name, (items, changed) in titled.items()},
              "baseline_same_name": {"test": by_name(test_items, test_truth),
                                     "test_without_sentences": by_name(bare, test_truth)},
              "modes": {}}
    base = encoder.directory() if set(modes) & set(BASELINES) else None
    sources = {mode: model_for(mode, base, trained) for mode in modes}    # thiếu mô hình thì báo trước khi mã hóa
    for mode in modes:
        began = time.perf_counter()
        progress(f"== {mode}")
        if device == "cuda":
            torch.cuda.reset_peak_memory_stats()            # đỉnh của riêng bước mã hóa cách này
        folder, pooling = sources[mode]
        model = encoder.Encoder(mode, folder, device, pooling=pooling)
        vectors = {name: model.encode(items, progress)
                   for name, items in (("val", val_items), ("test", test_items), ("bare", bare))}
        copies = {name: revised(model, vectors[name], *titled[name]) for name in titled}
        peak = torch.cuda.max_memory_reserved() // 2**20 if device == "cuda" else None
        del model
        if device == "cuda":
            torch.cuda.empty_cache()
        encoded = time.perf_counter() - began
        progress(f"  mã hóa xong sau {encoded:.0f} giây, đỉnh VRAM {peak} MB")
        found = evaluate((val_items, val_truth, vectors["val"]), (test_items, test_truth, vectors["test"]),
                         device=device, progress=progress,
                         titled=[(titled[name][0], truths[name], copies[name], titled[name][1]) for name in titled])
        pairs = candidates(vectors["bare"], bare, found["neighbours"], found["same_name_candidates"], device)
        found["test_without_sentences"] = {
            "ceiling": metrics.candidate_ceiling(test_truth, pairs),
            **{key: measure(bare, test_truth, vectors["bare"], pairs, found[threshold])
               for key, threshold in MEASURED}}
        found["seconds"] = {"encode": round(encoded), "total": round(time.perf_counter() - began)}
        found["peak_vram_mb"] = peak
        if mode == TUNED:
            found["trained"] = json.loads((Path(trained) / "train.json").read_text("utf-8"))
        result["modes"][mode] = found
        if TUNED in result["modes"] and any(m in result["modes"] for m in BASELINES):
            result["gate"] = gate(result["modes"])
        files.write_files({report: json.dumps(result, ensure_ascii=False, indent=1) + "\n"})
    return result


def main(args):
    try:
        report = args.report or kinds.eval_report(args.out, args.kind)
        run(args.data or kinds.wiki_dir(args.kind), args.modes, args.out, report, args.device, args.limit,
            progress=lambda line: print(line, flush=True), trained=args.trained or kinds.model_dir(args.out, args.kind),
            kind=args.kind)
    except (encoder.EncoderError, OSError, ValueError, KeyError) as error:
        print(f"lỗi: {error!r}", file=sys.stderr)
        return 1
    print(f"đã ghi {report}")
    return 0
