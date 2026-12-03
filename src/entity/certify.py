"""Lấy mẫu, phiếu nhãn, chấm và chứng nhận tầng (thiết kế mục 6.5).

Nhãn do người ghi. Không hàm nào ở đây được tự điền loại đúng cho một bản ghi.
"""
import csv
import hashlib
import json
import math
import random
import subprocess
import sys
from collections import Counter
from pathlib import Path

import yaml

from contract.make_path_groups import read_jsonl
from src.entity import files, levels, signals

SOURCE = Path(__file__).resolve().parent
THRESHOLD = 0.98
ALPHA = 0.05
MINIMUM = 149
DEFAULT_SIZE = 313
SHEET_COLUMNS = ["record_id", "name", "path", "description", "expected_node_type", "same_entity_as", "labeler"]
PAIR_COLUMNS = ["record_id_a", "record_id_b", "name_a", "path_a", "description_a",
                "name_b", "path_b", "description_b", "same", "labeler"]
_LEVEL_FILES = ("names.py", "name_fixes.csv", "signals.py", "levels.py")
_MERGE_FILES = ("dedup.py", "names.py", "name_fixes.csv")


class CertifyError(Exception):
    """Dữ liệu chấm không hợp lệ; không ghi gì."""


# ---- thống kê ----

def _tail(correct, n, p):
    """P(X >= correct) với X ~ Binomial(n, p), 0 < p < 1."""
    log_p, log_q = math.log(p), math.log1p(-p)
    base = math.lgamma(n + 1)
    return math.fsum(
        math.exp(base - math.lgamma(k + 1) - math.lgamma(n - k + 1) + k * log_p + (n - k) * log_q)
        for k in range(correct, n + 1))


def lower_bound(correct, n, alpha=ALPHA):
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


def passes(correct, n, population):
    if n <= 0:
        return False
    if n >= population:                       # gán nhãn toàn bộ tầng: xét tỉ lệ
        return correct / n >= THRESHOLD
    return n >= MINIMUM and lower_bound(correct, n) >= THRESHOLD


def draw_sample(record_ids, size, seed, exclude):
    pool = sorted(set(record_ids) - set(exclude))
    if size >= len(pool):
        return pool
    return sorted(random.Random(seed).sample(pool, size))


# ---- phiên bản luật và kết quả chứng nhận ----

def rule_version(level, path_groups, record_flags, model_key="none", llm_key="none"):
    """Mã của mọi thứ quyết định một tầng; đổi thì tầng mất chứng nhận."""
    if level.startswith("merge"):
        paths = [SOURCE / name for name in _MERGE_FILES] + [Path(record_flags)]
        keys = [llm_key] if level == "merge-llm" else []
        if level == "merge-llm":
            paths.append(SOURCE / "llm.py")
    else:
        paths = [SOURCE / name for name in _LEVEL_FILES] + [Path(path_groups), Path(record_flags)]
        keys = []
        if level in ("E3", "E4", "L", "C"):
            keys.append(model_key)
            if model_key != "none":
                paths.append(SOURCE / "models.py")
        if level == "L":
            keys.append(llm_key)
            paths.append(SOURCE / "llm.py")
    digest = hashlib.sha256()
    for path in paths:
        content = path.read_bytes() if path.is_file() else b""
        digest.update(path.name.encode() + b"\x00" + content.replace(b"\r\n", b"\n") + b"\x00")
    for key in [level, *keys]:
        digest.update(key.encode() + b"\x00")
    return digest.hexdigest()[:16]


def versions(path_groups, record_flags, model_key="none", llm_key="none", llm_merge_key="none"):
    found = {level: rule_version(level, path_groups, record_flags, model_key, llm_key)
             for level in (*levels.WEAKNESS, "merge")}
    found["merge-llm"] = rule_version("merge-llm", path_groups, record_flags, model_key, llm_merge_key)
    return found


def load_certified(path):
    """tầng -> mục chứng nhận; thiếu file nghĩa là chưa tầng nào đạt."""
    path = Path(path)
    if not path.is_file():
        return {}
    return {entry["stratum"]: entry for entry in yaml.safe_load(path.read_text(encoding="utf-8")) or []}


def _covers(entry, count):
    """Mẫu ngẫu nhiên nói về cả tầng hay luật; gán toàn bộ thì chỉ nói về đúng chừng đó phần tử đã xem."""
    return entry.get("sample_size", 0) < entry.get("population", 0) or count <= entry.get("population", 0)


def confirmed_strata(certified, current, counts=None):
    """counts: tầng -> số bản ghi đang có."""
    counts = counts or {}
    found = set()
    for stratum, entry in certified.items():
        level = stratum.rsplit("/", 1)[-1]
        if not stratum.startswith("merge/") and level != "C" and entry.get("passed") \
                and entry.get("rule_version") == current.get(level) and _covers(entry, counts.get(stratum, 0)):
            found.add(stratum)
    return frozenset(found)


def confirmed_rules(certified, current, counts=None):
    """luật gộp -> cận dưới, chỉ những luật đạt và đúng phiên bản. counts: luật -> số cặp không bị chặn."""
    counts = counts or {}
    found = {}
    for stratum, entry in certified.items():
        rule = stratum.removeprefix("merge/")
        version = current.get("merge-llm" if rule == "M4" else "merge")
        if stratum.startswith("merge/") and entry.get("passed") and entry.get("rule_version") == version \
                and _covers(entry, counts.get(rule, 0)):
            found[rule] = entry["lower_bound"]
    return found


# ---- phiếu nhãn ----

def _strata(args):
    """strata.json của lần build gần nhất; từ chối nếu luật hoặc input đã đổi."""
    path = Path(args.out) / "entity" / "strata.json"
    if not path.is_file():
        raise CertifyError(f"không có {path}; chạy build trước")
    summary = json.loads(path.read_text(encoding="utf-8"))
    current = versions(args.path_groups, args.record_flags,
                       summary["model_key"], summary["llm_key"], summary["llm_merge_key"])
    if current != summary["rule_versions"]:
        raise CertifyError("luật hoặc input đã đổi từ lần build trước; chạy lại build rồi mới lấy mẫu hay chấm")
    return summary


def _machine_types(out):
    return {row["record_id"]: row for row in files.read_rows(Path(out) / "entity" / "records.jsonl")}


def manifests(directory):
    return [(path, json.loads(path.read_text(encoding="utf-8")))
            for path in sorted((Path(directory) / "samples").glob("*.json"))]


def records_by_id(path, wanted):
    return {record["id"]: record for record in read_jsonl(path) if record["id"] in wanted}


def _csv_text(columns, rows):
    import io
    output = io.StringIO()
    writer = csv.DictWriter(output, columns, lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return output.getvalue()


def _sheet_row(record):
    return {"record_id": record["id"], "name": record.get("canonical_name") or "",
            "path": (record.get("attrs") or {}).get("path") or "", "description": signals.description(record),
            "expected_node_type": "", "same_entity_as": "", "labeler": ""}


def _pair_row(first, second):
    row = {"same": "", "labeler": ""}
    for suffix, record in (("a", first), ("b", second)):
        shown = _sheet_row(record)
        row[f"record_id_{suffix}"] = record["id"]
        row.update({f"{key}_{suffix}": shown[key] for key in ("name", "path", "description")})
    return row


def _members(manifest):
    """Các phần tử đã rút của một manifest, dạng chuỗi."""
    return manifest.get("record_ids") or ["|".join(pair) for pair in manifest.get("pairs", [])]


def _version_of(summary, stratum):
    if stratum.startswith("merge/"):
        return summary["rule_versions"]["merge-llm" if stratum == "merge/M4" else "merge"]
    return summary["rule_versions"][stratum.rsplit("/", 1)[-1]]


def sample(args):
    """Rút mẫu một tầng 'Loại/Mức' hoặc một luật gộp; trả về (manifest, phiếu, cỡ mẫu)."""
    summary = _strata(args)
    level = ""
    if args.merge:
        stratum, name = f"merge/{args.merge}", f"merge-{args.merge}"
        population = ["|".join(row["record_ids"]) for row in
                      files.read_rows(Path(args.out) / "entity" / "merge_candidates.jsonl")
                      if row["rule"] == args.merge and not row["blocked"]]
        used = {"|".join(sorted((r["record_id_a"], r["record_id_b"])))
                for r in files.read_rows(pair_labels_path(args.eval, True))}
    else:
        stratum, name = args.stratum, args.stratum.replace("/", "-")
        population = [key for key, row in _machine_types(args.out).items()
                      if f"{row['node_type']}/{row['type_level']}" == stratum]
        used = {row["record_id"] for row in files.read_rows(labels_path(args.eval, True))}
        level = stratum.rsplit("/", 1)[-1]
    question = "pair" if args.merge == "M4" else "type" if level == "L" else None
    pending = summary.get("llm_pending", {}).get(question, 0)
    if pending and not args.dev:
        raise CertifyError(f"còn {pending} câu hỏi LLM chưa trả lời nên {stratum} chưa chốt thành phần; "
                           "chạy build --llm on đến hết rồi mới rút mẫu chứng nhận")
    if not population:
        raise CertifyError(f"{stratum!r} không có phần tử nào; xem out/entity/strata.json và merge_candidates.jsonl")
    if level == "C" and not args.dev:
        raise CertifyError("mức C không bao giờ được chốt; chỉ lấy mẫu sửa luật (--dev)")
    version = _version_of(summary, stratum)
    name = f"{name}-{version[:8]}"
    if args.dev:
        name = f"dev-{name}-s{args.seed}"
    manifest_path = Path(args.eval) / "samples" / f"{name}.json"
    if manifest_path.exists():
        raise CertifyError(f"đã có mẫu {manifest_path}; cỡ mẫu chốt trước khi chấm, không rút lại hay rút thêm")
    if len(population) < MINIMUM and not args.dev:
        drawn = sorted(population)                          # tầng nhỏ: gán toàn bộ
    else:
        exclude = set() if args.dev else used
        for _, manifest in manifests(args.eval):
            stale = manifest["rule_version"] != _version_of(summary, manifest["stratum"])
            if (not manifest["dev"]) if args.dev else (manifest["dev"] or stale):
                exclude |= set(_members(manifest))
        drawn = draw_sample(population, args.size, args.seed, exclude)
    if not drawn:
        raise CertifyError(f"{stratum} không còn phần tử chưa dùng để lấy mẫu")
    manifest = {"stratum": stratum, "dev": args.dev, "seed": args.seed, "size": args.size,
                "population": len(population), "rule_version": version}
    if args.merge:
        pairs = [item.split("|") for item in drawn]
        records = records_by_id(args.data, {key for pair in pairs for key in pair})
        manifest["pairs"] = pairs
        columns, rows = PAIR_COLUMNS, [_pair_row(records[a], records[b]) for a, b in pairs]
    else:
        records = records_by_id(args.data, set(drawn))
        manifest["record_ids"] = drawn
        columns, rows = SHEET_COLUMNS, [_sheet_row(records[i]) for i in drawn]
    sheet_path = Path(args.out) / "entity" / "sheets" / f"{name}.csv"
    files.write_files({manifest_path: json.dumps(manifest, ensure_ascii=False, indent=1) + "\n",
                       sheet_path: _csv_text(columns, rows)})
    return manifest_path, sheet_path, len(drawn)


def declared_types(ontology):
    items = yaml.safe_load((Path(ontology) / "node_types.yaml").read_text(encoding="utf-8")) or []
    return [item["name"] for item in items]


def labels_path(eval_dir, dev=False):
    return Path(eval_dir) / ("dev_labels.jsonl" if dev else "labels.jsonl")


def upsert_labels(path, rows):
    """Ghi thêm nhãn loại; dòng cùng record_id được thay."""
    merged = {row["record_id"]: row for row in files.read_rows(path)}
    merged.update({row["record_id"]: row for row in rows})
    files.write_files({Path(path): files.jsonl(merged[key] for key in sorted(merged))})


def pair_labels_path(eval_dir, dev=False):
    return Path(eval_dir) / ("dev_merge_labels.jsonl" if dev else "merge_labels.jsonl")


def upsert_pair_labels(path, rows):
    """Ghi thêm nhãn cặp. Với nhãn chứng nhận, cặp cùng đối tượng được chép vào same_entity_as."""
    path = Path(path)
    merged = {(r["record_id_a"], r["record_id_b"]): r for r in files.read_rows(path)}
    for row in rows:
        first, second = sorted((row["record_id_a"], row["record_id_b"]))
        merged[first, second] = {"record_id_a": first, "record_id_b": second, "same": row["same"],
                                 "labeler": row["labeler"]}
    files.write_files({path: files.jsonl(merged[key] for key in sorted(merged))})
    singles = path.parent / "labels.jsonl"
    if path.name != "merge_labels.jsonl" or not singles.is_file():
        return
    labels = {row["record_id"]: row for row in files.read_rows(singles)}
    for row in rows:
        for key, other in ((row["record_id_a"], row["record_id_b"]), (row["record_id_b"], row["record_id_a"])):
            if key in labels:
                same = set(labels[key]["same_entity_as"]) - {other}
                labels[key]["same_entity_as"] = sorted(same | {other} if row["same"] else same)
    files.write_files({singles: files.jsonl(labels[key] for key in sorted(labels))})


def save_label(row, path):
    upsert_labels(path, [row])


def save_pair_label(row, path):
    upsert_pair_labels(path, [row])


def _read_sheet(path):
    with open(path, encoding="utf-8-sig", newline="") as f:
        for number, row in enumerate(csv.DictReader(f), 2):
            values = {(key or "").strip(): (value or "").strip() for key, value in row.items() if key}
            if any(values.values()):
                yield number, values


def parse_sheet(path, declared, known):
    """Nhãn trong một phiếu; dòng chưa gán thì bỏ qua, dòng sai thì từ chối cả phiếu."""
    rows, problems = [], []
    for number, values in _read_sheet(path):
        record_id = values.get("record_id", "")
        expected, labeler = values.get("expected_node_type", ""), values.get("labeler", "")
        if not expected and not labeler:
            continue
        if record_id not in known:
            problems.append(f"dòng {number}: record_id không có trong data: {record_id!r}")
        if expected not in declared:
            problems.append(f"dòng {number}: loại không hợp lệ: {expected!r}")
        if not labeler:
            problems.append(f"dòng {number}: thiếu labeler")
        same = [x.strip() for x in values.get("same_entity_as", "").split("|") if x.strip()]
        rows.append({"record_id": record_id, "expected_node_type": expected, "same_entity_as": same,
                     "labeler": labeler})
    if problems:
        raise CertifyError("\n".join(problems))
    return rows


def parse_pair_sheet(path, known):
    """Nhãn cặp trong một phiếu; same chỉ nhận true hoặc false."""
    rows, problems = [], []
    for number, values in _read_sheet(path):
        same, labeler = values.get("same", "").lower(), values.get("labeler", "")
        if not same and not labeler:
            continue
        pair = [values.get("record_id_a", ""), values.get("record_id_b", "")]
        if any(key not in known for key in pair):
            problems.append(f"dòng {number}: record_id không có trong data: {pair}")
        if same not in ("true", "false"):
            problems.append(f"dòng {number}: same phải là true hoặc false, đang là {values.get('same')!r}")
        if not labeler:
            problems.append(f"dòng {number}: thiếu labeler")
        rows.append({"record_id_a": pair[0], "record_id_b": pair[1], "same": same == "true", "labeler": labeler})
    if problems:
        raise CertifyError("\n".join(problems))
    return rows


# ---- chấm ----

def _labels(path, known):
    found = {}
    for row in files.read_rows(path):
        record_id = row["record_id"]
        if record_id not in known:
            raise CertifyError(f"{path}: record_id không có trong data: {record_id}")
        if record_id in found and found[record_id]["expected_node_type"] != row["expected_node_type"]:
            raise CertifyError(f"{path}: hai nhãn khác loại cho {record_id}")
        found[record_id] = row
    return found


def _entry(stratum, population, correct, size, version):
    return {"stratum": stratum, "population": population, "sample_size": size, "errors": size - correct,
            "lower_bound": round(lower_bound(correct, size), 6), "passed": passes(correct, size, population),
            "rule_version": version}


def score_strata(args, summary):
    """(mục chứng nhận mới, thông báo)."""
    machine = _machine_types(args.out)
    labels = _labels(labels_path(args.eval), machine)
    entries, notes = [], []
    for _, manifest in manifests(args.eval):
        stratum = manifest["stratum"]
        if manifest["dev"] or stratum.startswith("merge/"):
            continue
        if manifest["rule_version"] != summary["rule_versions"][stratum.rsplit("/", 1)[-1]]:
            continue
        missing = [i for i in manifest["record_ids"] if i not in labels]
        if missing:
            notes.append(f"{stratum}: còn thiếu {len(missing)} nhãn trên {len(manifest['record_ids'])}")
            continue
        wrong = [i for i in manifest["record_ids"] if labels[i]["expected_node_type"] != machine[i]["node_type"]]
        size = len(manifest["record_ids"])
        entry = _entry(stratum, manifest["population"], size - len(wrong), size, manifest["rule_version"])
        entries.append(entry)
        notes.append(f"{stratum}: {size - len(wrong)}/{size} đúng, cận dưới {entry['lower_bound']:.4f}, "
                     f"{'đạt' if entry['passed'] else 'không đạt'}"
                     + (f"; sai: {', '.join(wrong[:20])}" if wrong else ""))
    return entries, notes


def score_merges(args, summary):
    """Như score_strata nhưng cho luật gộp, nhãn tính trên cặp."""
    labels = {}
    for row in files.read_rows(pair_labels_path(args.eval)):
        key = tuple(sorted((row["record_id_a"], row["record_id_b"])))
        if key in labels and labels[key]["same"] != row["same"]:
            raise CertifyError(f"hai nhãn cặp trái nhau cho {key}")
        labels[key] = row
    entries, notes = [], []
    for _, manifest in manifests(args.eval):
        stratum = manifest["stratum"]
        if manifest["dev"] or not stratum.startswith("merge/"):
            continue
        if manifest["rule_version"] != _version_of(summary, stratum):
            continue
        pairs = [tuple(sorted(pair)) for pair in manifest["pairs"]]
        missing = [pair for pair in pairs if pair not in labels]
        if missing:
            notes.append(f"{stratum}: còn thiếu {len(missing)} nhãn trên {len(pairs)}")
            continue
        correct = sum(labels[pair]["same"] for pair in pairs)
        entry = _entry(stratum, manifest["population"], correct, len(pairs), manifest["rule_version"])
        entries.append(entry)
        notes.append(f"{stratum}: {correct}/{len(pairs)} cặp đúng là một, cận dưới {entry['lower_bound']:.4f}, "
                     f"{'đạt' if entry['passed'] else 'không đạt'}")
    return entries, notes


def _commit():
    try:
        return subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True, cwd=SOURCE,
                              check=True).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return ""


def _metric(name, value, sample_size, how):
    return {"name": name, "value": value, "sample_size": sample_size, "how": how}


def report(args, certified):
    out = Path(args.out)
    nodes, id_rows = files.read_rows(out / "nodes.jsonl"), files.read_rows(out / "id_map.jsonl")
    labels = files.read_rows(labels_path(args.eval))
    by_type = Counter(node["node_type"] for node in nodes)
    declared = declared_types(args.ontology)
    metrics = [_metric("records_mapped", len(id_rows), None, "số dòng id_map.jsonl")]
    metrics += [_metric(f"nodes_by_type/{name}", by_type[name], None, "đếm trong nodes.jsonl") for name in declared]
    for stratum, entry in sorted(certified.items()):
        kind = "merge_accuracy" if stratum.startswith("merge/") else "node_type_accuracy"
        name = f"{kind}/{stratum.removeprefix('merge/')}"
        size = entry["sample_size"]
        metrics.append(_metric(
            name, round((size - entry["errors"]) / size, 6) if size else None, size,
            f"nhãn người trên mẫu ngẫu nhiên; cận dưới một phía 95% {entry['lower_bound']}; "
            f"{'đạt' if entry['passed'] else 'không đạt'}; phiên bản luật {entry['rule_version']}"))
    if not any(m["name"].startswith("merge_accuracy/") for m in metrics):
        metrics.append(_metric("merge_accuracy", None, 0, "chưa luật gộp nào được chấm"))
    metrics.append(_metric("mention_link_accuracy", None, None, "chưa làm: cần entity link"))
    metrics.append(_metric("flagged_records", sum(bool(row["flags"]) for row in id_rows), None,
                           "số dòng id_map.jsonl có cờ"))
    unlabeled = [name for name in declared if name not in {row["expected_node_type"] for row in labels}]
    metrics.append(_metric(
        "limitations", f"loại chưa có nhãn người nào: {', '.join(unlabeled) or 'không'}", len(labels),
        "node chưa thuộc tầng được chứng nhận đều là tentative"))
    files.write_files({out / "reports" / "entity.json": json.dumps(
        {"branch": "feat/entity", "commit": _commit(), "metrics": metrics}, ensure_ascii=False, indent=1) + "\n"})


def score(args):
    """Chấm mọi mẫu đủ nhãn, ghi certified.yaml và báo cáo; trả về các thông báo."""
    summary = _strata(args)
    entries, notes = score_strata(args, summary)
    merged, merge_notes = score_merges(args, summary)
    entries, notes = entries + merged, notes + merge_notes
    certified = load_certified(args.certified)
    certified.update({entry["stratum"]: entry for entry in entries})
    if entries:
        files.write_files({Path(args.certified): yaml.safe_dump(
            [certified[key] for key in sorted(certified)], allow_unicode=True, sort_keys=False)})
    report(args, certified)
    return notes or ["chưa có mẫu chứng nhận nào cho phiên bản luật hiện tại"]


# ---- dòng lệnh ----

def _command(function):
    def main(args):
        try:
            function(args)
        except (CertifyError, OSError, ValueError, KeyError) as error:
            print(f"lỗi: {error}", file=sys.stderr)
            return 1
        return 0
    return main


@_command
def sample_main(args):
    _, sheet_path, size = sample(args)
    print(f"{size} bản ghi -> phiếu {sheet_path}")


@_command
def import_main(args):
    known = {record["id"] for record in read_jsonl(args.data)}
    if args.pairs:
        rows = parse_pair_sheet(args.sheet, known)
        target = pair_labels_path(args.eval, args.dev)
        upsert_pair_labels(target, rows)
    else:
        rows = parse_sheet(args.sheet, set(declared_types(args.ontology)), known)
        target = labels_path(args.eval, args.dev)
        upsert_labels(target, rows)
    print(f"nhập {len(rows)} nhãn -> {target}")


@_command
def score_main(args):
    print("\n".join(score(args)))
    print("chạy lại build để cập nhật trạng thái node")
