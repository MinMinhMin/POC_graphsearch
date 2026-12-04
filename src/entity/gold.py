"""Bộ nhãn người / không phải người để đo từng model (thiết kế 04/12 mục 5).

Nhãn do người ghi. Không hàm nào ở đây được tự điền câu trả lời cho một bản ghi.
"""
import json
import math
import random
import subprocess
import sys
from collections import Counter
from pathlib import Path

from src.entity import build, extract, files, models

MANIFEST = "person_gold.json"
ANSWERS = (build.PERSON, build.OTHER)                  # None nghĩa là "không chắc"
RANDOM_SIZE, DISAGREEMENT_SIZE = 300, 100
SOURCE = Path(__file__).resolve().parent


class GoldError(Exception):
    """Bộ nhãn không hợp lệ; không ghi gì."""


# ---- rút bộ ----

def sample(votes, random_size=RANDOM_SIZE, disagreement_size=DISAGREEMENT_SIZE, seed=1):
    """votes: record_id -> {model: bool} của cả ba model. Phần ngẫu nhiên để tính số đo, phần khó để xem lỗi."""
    if any(set(said) != set(models.MODELS) for said in votes.values()):
        raise GoldError("cần kết quả của cả ba model cho data này: chạy python -m src.entity extract --model all")
    rng = random.Random(seed)
    ids = sorted(votes)
    first = sorted(rng.sample(ids, min(random_size, len(ids))))
    taken = set(first)
    hard = [key for key in ids if key not in taken and len(set(votes[key].values())) > 1]
    second = sorted(rng.sample(hard, min(disagreement_size, len(hard))))
    return {"seed": seed, "population": len(ids), "random": first, "disagreement": second}


def read_manifest(eval_dir):
    path = Path(eval_dir) / MANIFEST
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else None


def write_manifest(eval_dir, manifest):
    path = Path(eval_dir) / MANIFEST
    if path.exists():
        raise GoldError(f"đã có bộ nhãn {path}; không rút lại, để mẫu không bị chọn theo kết quả")
    files.write_files({path: json.dumps(manifest, ensure_ascii=False, indent=1) + "\n"})


# ---- nhãn ----

def _read(path):
    return {row["record_id"]: row for row in files.read_rows(path)}


def save_label(eval_dir, record_id, answer, labeler):
    """answer: "Person", "Other" hoặc None (không chắc). Nhãn mới thay nhãn cũ của bản ghi."""
    labeler = (labeler or "").strip()
    if not labeler:
        raise GoldError("thiếu tên người gán")
    if answer is not None and answer not in ANSWERS:
        raise GoldError(f"câu trả lời không hợp lệ: {answer!r}")
    paths = {"labels": Path(eval_dir) / "labels.jsonl", "unsure": Path(eval_dir) / "unsure.jsonl"}
    rows = {kind: _read(path) for kind, path in paths.items()}
    for found in rows.values():
        found.pop(record_id, None)
    if answer is None:
        rows["unsure"][record_id] = {"record_id": record_id, "labeler": labeler}
    else:
        rows["labels"][record_id] = {"record_id": record_id, "expected_node_type": answer, "same_entity_as": [],
                                     "labeler": labeler}
    files.write_files({paths[kind]: files.jsonl(rows[kind][key] for key in sorted(rows[kind])) for kind in paths})


def answers(eval_dir):
    """record_id -> "Person" | "Other" | None (người gán không chắc)."""
    found = {key: None for key in _read(Path(eval_dir) / "unsure.jsonl")}
    for key, row in _read(Path(eval_dir) / "labels.jsonl").items():
        if row["expected_node_type"] not in ANSWERS:
            raise GoldError(f"labels.jsonl: loại không hợp lệ cho {key}: {row['expected_node_type']!r}")
        found[key] = row["expected_node_type"]
    return found


# ---- chấm ----

def _tail(correct, n, p):
    """P(X >= correct) với X ~ Binomial(n, p), 0 < p < 1."""
    log_p, log_q, base = math.log(p), math.log1p(-p), math.lgamma(n + 1)
    return math.fsum(math.exp(base - math.lgamma(k + 1) - math.lgamma(n - k + 1) + k * log_p + (n - k) * log_q)
                     for k in range(correct, n + 1))


def lower_bound(correct, n, alpha=0.05):
    """Cận dưới một phía Clopper-Pearson của tỉ lệ đúng."""
    if n <= 0 or correct <= 0:
        return 0.0
    low, high = 0.0, 1.0
    for _ in range(50):
        middle = (low + high) / 2
        if _tail(correct, n, middle) > alpha:
            high = middle
        else:
            low = middle
    return low


def _ratio(part, whole):
    return round(part / whole, 4) if whole else None


def score(manifest, known, votes):
    """known: kết quả của answers(). Một dòng cho mỗi cách quyết định mà votes đủ model."""
    rows = []
    for decision in build.DECISIONS:
        needed = set(build.models_for(decision))
        if not all(needed <= set(votes.get(key, ())) for key in manifest["random"] + manifest["disagreement"]):
            continue
        seen = Counter()
        for key in manifest["random"]:
            if key not in known:
                seen["missing"] += 1
            elif known[key] is None:
                seen["unsure"] += 1
            else:
                truth, said = known[key] == build.PERSON, build.decide(decision, votes[key])
                seen[("t" if truth == said else "f") + ("p" if said else "n")] += 1
        hard = [key for key in manifest["disagreement"] if known.get(key) is not None]
        correct = sum(build.decide(decision, votes[key]) == (known[key] == build.PERSON) for key in hard)
        tp, fp, fn, tn = (seen[k] for k in ("tp", "fp", "fn", "tn"))
        rows.append({
            "decision": decision, "tp": tp, "fp": fp, "fn": fn, "tn": tn, "labeled": tp + fp + fn + tn,
            "unsure": seen["unsure"], "missing": seen["missing"],
            "precision": _ratio(tp, tp + fp), "precision_low": round(lower_bound(tp, tp + fp), 4),
            "recall": _ratio(tp, tp + fn), "recall_low": round(lower_bound(tp, tp + fn), 4),
            "hard_correct": correct, "hard_total": len(hard)})
    return rows


def sentences(row):
    """Số đo của một cách quyết định, viết thành câu."""
    if not row["labeled"]:
        return ["chưa có nhãn nào trên mẫu ngẫu nhiên"]
    found = []
    said, real = row["tp"] + row["fp"], row["tp"] + row["fn"]
    if said:
        found.append(f"Trong {said} bản ghi cách này bảo là người, {row['tp']} đúng ({row['precision']:.0%}; "
                     f"chắc ít nhất {row['precision_low']:.0%}).")
    if real:
        found.append(f"Trong {real} bản ghi thật sự là người, cách này tìm được {row['tp']} ({row['recall']:.0%}; "
                     f"chắc ít nhất {row['recall_low']:.0%}).")
    if row["hard_total"]:
        found.append(f"Trên {row['hard_total']} bản ghi khó (các model bất đồng), cách này đúng "
                     f"{row['hard_correct']}.")
    return found


def _commit():
    try:
        return subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True, cwd=SOURCE,
                              check=True).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return ""


def _metric(name, value, sample_size, how):
    return {"name": name, "value": value, "sample_size": sample_size, "how": how}


def report(out_dir, rows, population):
    out_dir = Path(out_dir)
    nodes, id_rows = files.read_rows(out_dir / "nodes.jsonl"), files.read_rows(out_dir / "id_map.jsonl")
    counts = Counter(node["node_type"] for node in nodes)
    metrics = [_metric("records_mapped", len(id_rows), None, "số dòng id_map.jsonl")]
    metrics += [_metric(f"nodes_by_type/{kind}", counts[kind], None, "đếm trong nodes.jsonl") for kind in ANSWERS]
    for row in rows:
        how = f"nhãn người trên mẫu ngẫu nhiên của {population} bản ghi; cận dưới một phía 95% "
        metrics.append(_metric(f"person_precision/{row['decision']}", row["precision"], row["tp"] + row["fp"],
                               how + str(row["precision_low"])))
        metrics.append(_metric(f"person_recall/{row['decision']}", row["recall"], row["tp"] + row["fn"],
                               how + str(row["recall_low"])))
    metrics.append(_metric("merge_accuracy", None, 0, "chưa gộp trùng"))
    metrics.append(_metric("mention_link_accuracy", None, None, "chưa làm: cần entity link"))
    metrics.append(_metric("flagged_records", sum(bool(r["flags"]) for r in id_rows), None,
                           "số dòng id_map.jsonl có cờ"))
    metrics.append(_metric("limitations", "chỉ phân Person / Other; mọi node tentative", None,
                           "giai đoạn chỉ model local"))
    files.write_files({out_dir / "reports" / "entity.json": json.dumps(
        {"branch": "feat/entity", "commit": _commit(), "metrics": metrics}, ensure_ascii=False, indent=1) + "\n"})


# ---- dòng lệnh ----

def _votes(args):
    records = extract.load_records(args.data)
    flags = extract.read_flags(args.record_flags)
    return build.votes(records, flags, build.load_all(args.out, records, flags))


def _command(function):
    def main(args):
        try:
            function(args)
        except (GoldError, extract.InputError, OSError, ValueError, KeyError) as error:
            print(f"lỗi: {error}", file=sys.stderr)
            return 1
        return 0
    return main


@_command
def sample_main(args):
    manifest = sample(_votes(args), args.random, args.disagreement, args.seed)
    write_manifest(args.eval, manifest)
    print(f"đã rút {len(manifest['random'])} bản ghi ngẫu nhiên và {len(manifest['disagreement'])} bản ghi khó "
          f"-> {Path(args.eval) / MANIFEST}; gán ở trang 'Gán nhãn' của UI")


@_command
def score_main(args):
    manifest = read_manifest(args.eval)
    if not manifest:
        raise GoldError("chưa rút bộ nhãn: chạy python -m src.entity sample-labels")
    known = answers(args.eval)
    wanted = manifest["random"] + manifest["disagreement"]
    missing = sum(key not in known for key in wanted)
    if missing:
        print(f"còn thiếu {missing} nhãn trên {len(wanted)}")
    rows = score(manifest, known, _votes(args))
    for row in rows:
        print(f"[{row['decision']}] " + " ".join(sentences(row)))
    report(args.out, rows, manifest["population"])
    print(f"-> {Path(args.out) / 'reports' / 'entity.json'}")
