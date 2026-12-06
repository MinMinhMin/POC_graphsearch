"""Nhãn tên người để đo từng model (thiết kế tách node người, mục 5).

Với mỗi bản ghi, người gán liệt kê tên người có trong canonical_name và mô tả. Không hàm nào ở đây được tự
điền câu trả lời cho một bản ghi.
"""
import json
import math
import random
import subprocess
import sys
from collections import Counter
from pathlib import Path

from src.entity import build, compare, extract, files, models

MANIFEST = "person_gold.json"
RANDOM_SIZE, DISAGREEMENT_SIZE = 300, 100
SOURCE = Path(__file__).resolve().parent


class GoldError(Exception):
    """Bộ nhãn không hợp lệ; không ghi gì."""


# ---- rút bộ ----

def sample(record_ids, differing, random_size=RANDOM_SIZE, disagreement_size=DISAGREEMENT_SIZE, seed=1):
    """Phần ngẫu nhiên để tính số đo; phần khó là bản ghi hai model tách khác nhau."""
    rng = random.Random(seed)
    population = sorted(record_ids)
    first = sorted(rng.sample(population, min(random_size, len(population))))
    hard = sorted(set(differing) - set(first))
    second = sorted(rng.sample(hard, min(disagreement_size, len(hard))))
    return {"kind": "names", "seed": seed, "population": len(population), "random": first, "disagreement": second}


def read_manifest(eval_dir):
    path = Path(eval_dir) / MANIFEST
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else None


def write_manifest(eval_dir, manifest):
    path = Path(eval_dir) / MANIFEST
    if path.exists():
        raise GoldError(f"đã có bộ nhãn {path}; không rút lại, để mẫu không bị chọn theo kết quả")
    files.write_files({path: json.dumps(manifest, ensure_ascii=False, indent=1) + "\n"})


# ---- nhãn ----

def parse_names(value):
    """Mỗi dòng một tên; bỏ dòng trống và tên lặp."""
    return list(dict.fromkeys(" ".join(line.split()) for line in (value or "").splitlines() if line.strip()))


def _read(path):
    return {row["record_id"]: row for row in files.read_rows(path)}


def save_answer(eval_dir, record_id, persons, labeler):
    """persons: các tên người trong bản ghi (rỗng: không có ai), hoặc None: không chắc."""
    labeler = (labeler or "").strip()
    if not labeler:
        raise GoldError("thiếu tên người gán")
    paths = {kind: Path(eval_dir) / f"{kind}.jsonl" for kind in ("person_names", "labels", "unsure")}
    rows = {kind: _read(path) for kind, path in paths.items()}
    for found in rows.values():
        found.pop(record_id, None)
    if persons is None:
        rows["unsure"][record_id] = {"record_id": record_id, "labeler": labeler}
    else:
        rows["person_names"][record_id] = {"record_id": record_id, "persons": list(persons), "labeler": labeler}
        rows["labels"][record_id] = {"record_id": record_id, "expected_node_type": "Person" if persons else "Other",
                                     "same_entity_as": [], "labeler": labeler}
    files.write_files({paths[kind]: files.jsonl(rows[kind][key] for key in sorted(rows[kind])) for kind in paths})


def answers(eval_dir):
    """record_id -> danh sách tên (rỗng: không có ai) hoặc None (người gán không chắc)."""
    found = {key: None for key in _read(Path(eval_dir) / "unsure.jsonl")}
    found.update({key: row["persons"] for key, row in _read(Path(eval_dir) / "person_names.jsonl").items()})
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


def _matched(expected, found):
    """Số tên khớp một-một giữa nhãn và model."""
    left = Counter(compare.match_key(name) for name in expected)
    right = Counter(compare.match_key(name) for name in found)
    return sum((left & right).values())


def score(manifest, known, outputs):
    """known: kết quả của answers(); outputs: model -> record_id -> tên các node Person."""
    rows = []
    for model, output in outputs.items():
        seen = Counter()
        for key in manifest["random"]:
            if key not in known:
                seen["missing"] += 1
            elif known[key] is None:
                seen["unsure"] += 1
            else:
                found = output.get(key, [])
                seen.update(labeled=1, found=len(found), expected=len(known[key]),
                            matched=_matched(known[key], found))
        hard = [key for key in manifest["disagreement"] if known.get(key) is not None]
        exact = sum(_matched(known[key], output.get(key, [])) == len(known[key]) == len(output.get(key, []))
                    for key in hard)
        row = {name: seen[name] for name in ("labeled", "unsure", "missing", "found", "expected", "matched")}
        rows.append({"model": model, **row,
                     "precision": _ratio(row["matched"], row["found"]),
                     "precision_low": round(lower_bound(row["matched"], row["found"]), 4),
                     "recall": _ratio(row["matched"], row["expected"]),
                     "recall_low": round(lower_bound(row["matched"], row["expected"]), 4),
                     "hard_exact": exact, "hard_total": len(hard)})
    return rows


def sentences(row):
    """Số đo của một model, viết thành câu."""
    if not row["labeled"]:
        return ["chưa có nhãn nào trên mẫu ngẫu nhiên"]
    found = []
    if row["found"]:
        found.append(f"Trong {row['found']} tên model tách ra, {row['matched']} đúng ({row['precision']:.0%}; "
                     f"chắc ít nhất {row['precision_low']:.0%}).")
    if row["expected"]:
        found.append(f"Trong {row['expected']} người bạn ghi, model tìm được {row['matched']} ({row['recall']:.0%}; "
                     f"chắc ít nhất {row['recall_low']:.0%}).")
    if row["hard_total"]:
        found.append(f"Trên {row['hard_total']} bản ghi hai model khác nhau, model này đúng hoàn toàn "
                     f"{row['hard_exact']}.")
    return found or ["các bản ghi đã gán không có người nào, model cũng không tách ra ai"]


def model_output(out_dir, model, record_ids):
    """record_id -> tên các node Person trong out/models/<model>/."""
    directory = build.model_directory(out_dir, model)
    nodes = files.read_rows(directory / "nodes.jsonl")
    covered = {row["record_id"] for row in files.read_rows(directory / "id_map.jsonl")}
    if not nodes or covered != set(record_ids):
        raise GoldError(f"chưa có output đầy đủ của {model} cho data này: chạy python -m src.entity build "
                        f"--model {model}" + ("" if model == "nlphust" else " --no-publish"))
    return {key: [node["name"] for node in found] for key, found in compare.by_record(nodes).items()}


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
    metrics = [_metric("records_mapped", len({r["record_id"] for r in id_rows}), None, "số bản ghi trong id_map")]
    metrics += [_metric(f"nodes_by_type/{kind}", counts[kind], None, "đếm trong nodes.jsonl")
                for kind in (build.PERSON, build.OTHER)]
    for row in rows:
        how = f"tên người do người gán trên mẫu ngẫu nhiên của {population} bản ghi; cận dưới một phía 95% "
        metrics.append(_metric(f"person_precision/{row['model']}", row["precision"], row["found"],
                               how + str(row["precision_low"])))
        metrics.append(_metric(f"person_recall/{row['model']}", row["recall"], row["expected"],
                               how + str(row["recall_low"])))
    metrics.append(_metric("merge_accuracy", None, 0, "chưa gộp trùng"))
    metrics.append(_metric("mention_link_accuracy", None, None, "chưa làm: cần entity link"))
    metrics.append(_metric("flagged_records", len({r["record_id"] for r in id_rows if r["flags"]}), None,
                           "số bản ghi có cờ"))
    metrics.append(_metric("limitations", "node người tách bằng model local, chưa gộp trùng giữa các bản ghi, mọi node tentative",
                           None, "giai đoạn chỉ model local"))
    files.write_files({out_dir / "reports" / "entity.json": json.dumps(
        {"branch": "feat/entity", "commit": _commit(), "metrics": metrics}, ensure_ascii=False, indent=1) + "\n"})


# ---- dòng lệnh ----

def _command(function):
    def main(args):
        try:
            function(args)
        except (GoldError, extract.InputError, OSError, ValueError, KeyError) as error:
            print(f"lỗi: {error}", file=sys.stderr)
            return 1
        return 0
    return main


def _outputs(args, record_ids):
    """Hai model, và bản kết hợp nếu đã build."""
    wanted = list(models.MODELS)
    if (build.model_directory(args.out, build.COMBINED) / "nodes.jsonl").is_file():
        wanted.append(build.COMBINED)
    return {model: model_output(args.out, model, record_ids) for model in wanted}


@_command
def sample_main(args):
    record_ids = [record["id"] for record in extract.load_records(args.data)]
    _outputs(args, record_ids)                              # báo rõ khi thiếu output của model nào
    nodes = [files.read_rows(build.model_directory(args.out, model) / "nodes.jsonl") for model in models.MODELS]
    differing = [key for key, kind in compare.differences(*nodes, record_ids).items()
                 if kind in ("different", "wording")]
    manifest = sample(record_ids, differing, args.random, args.disagreement, args.seed)
    write_manifest(args.eval, manifest)
    print(f"đã rút {len(manifest['random'])} bản ghi ngẫu nhiên và {len(manifest['disagreement'])} bản ghi hai model "
          f"khác nhau -> {Path(args.eval) / MANIFEST}; gán ở trang 'Gán nhãn' của UI")


@_command
def score_main(args):
    manifest = read_manifest(args.eval)
    if not manifest:
        raise GoldError("chưa rút bộ nhãn: chạy python -m src.entity sample-labels")
    known = answers(args.eval)
    wanted = manifest["random"] + manifest["disagreement"]
    missing = sum(key not in known for key in wanted)
    if missing:
        print(f"còn thiếu {missing} bản ghi chưa gán trên {len(wanted)}")
    record_ids = [record["id"] for record in extract.load_records(args.data)]
    rows = score(manifest, known, _outputs(args, record_ids))
    for row in rows:
        print(f"[{row['model']}] " + " ".join(sentences(row)))
    report(args.out, rows, manifest["population"])
    print(f"-> {Path(args.out) / 'reports' / 'entity.json'}")
