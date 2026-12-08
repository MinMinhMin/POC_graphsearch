"""Chạy MỘT model trên data và ghi kết quả thô. Tiến trình thoát là VRAM và RAM được trả hết.

"--model all" mở lần lượt một tiến trình cho mỗi model, không bao giờ nạp hai model cùng lúc.
"""
import argparse
import hashlib
import json
import subprocess
import sys
import time
from collections import Counter
from pathlib import Path

from contract.make_path_groups import read_jsonl
from contract.validate import read_record_flags
from src.entity import cache, files, kinds, models, text

ROOT = Path(__file__).resolve().parents[2]
CHUNK = 512                       # ghi cache sau mỗi lô, bị ngắt vẫn giữ phần đã tính
STOP_SECONDS = 30                 # chờ tiến trình con tự thoát rồi mới buộc dừng


class InputError(Exception):
    """Data hoặc file cờ không đọc được."""


def load_records(path):
    """Bản ghi sắp theo id."""
    try:
        records = sorted(read_jsonl(path), key=lambda r: r["id"])
    except (OSError, KeyError, ValueError, TypeError) as error:
        raise InputError(f"không đọc được data {path}: {error!r}") from error
    repeated = [key for key, count in Counter(r["id"] for r in records).items() if count > 1]
    if repeated:
        raise InputError(f"data có {len(repeated)} record id lặp lại, ví dụ {repeated[:3]}")
    return records


def read_flags(path):
    """record_id -> tập cờ lỗi dữ liệu."""
    try:
        return {row["record_id"]: frozenset(x for x in (row.get("flags") or "").split("|") if x)
                for row in read_record_flags(path)}
    except (OSError, KeyError, ValueError) as error:
        raise InputError(f"không đọc được {path}: {error!r}") from error


def input_hash(segments):
    """Mã của mọi đoạn đưa model cho một bản ghi."""
    joined = "\n".join(f"{field}\t{value}" for field, value in segments)
    return hashlib.sha256(joined.encode("utf-8")).hexdigest()[:16]


def person_directory(out_dir):
    return Path(out_dir) / "entity" / "person"


def _ram_peak_mb():
    try:
        import resource
    except ImportError:               # Windows
        return None
    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss // 1024


def gpu_used_mb():
    """VRAM đang dùng theo nvidia-smi; None nếu không có GPU."""
    try:
        found = subprocess.run(["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"],
                               capture_output=True, text=True, check=True, timeout=20).stdout
        return int(found.split()[0])
    except (OSError, subprocess.SubprocessError, ValueError, IndexError):
        return None


def run_one(name, records, flags, out_dir, cache_dir, device="auto", batch_size=None, progress=None):
    """Chạy một model; trả về số liệu và ghi <out>/entity/person/<name>.jsonl, <name>.stats.json."""
    inputs = {r["id"]: text.segments(r, flags.get(r["id"], frozenset())) for r in records}
    store = cache.JsonlCache(Path(cache_dir) / f"{name}.cache.jsonl")
    keys = {value: store.key(models.cache_key(name), value) for segments in inputs.values() for _, value in segments}
    missing = sorted((value for value, key in keys.items() if store.get(key) is None), key=lambda v: (len(v), v))
    backend, load_seconds, seconds = None, 0.0, 0.0
    if missing:
        began = time.perf_counter()
        backend = models.load(name, device, batch_size)
        load_seconds = time.perf_counter() - began
        began = time.perf_counter()
        for start in range(0, len(missing), CHUNK):
            chunk = missing[start:start + CHUNK]
            found = backend(chunk)
            store.put({keys[value]: raw for value, raw in zip(chunk, found, strict=True)})
            if progress:
                progress(start + len(chunk), len(missing))
        seconds = time.perf_counter() - began
    rows, persons, with_person = [], 0, 0
    by_kind = dict.fromkeys(kinds.ORDER, 0)
    for record_id, segments in inputs.items():
        raws = [store.get(keys[value]) for _, value in segments]
        for kind in by_kind:
            by_kind[kind] += sum(len(models.spans_of(name, raw, kind)) for raw in raws)
        found = sum(len(models.person_spans(name, raw)) for raw in raws)
        persons += found
        with_person += bool(found)
        rows.append({"record_id": record_id, "input": input_hash(segments), "segments": raws})
    stats = {"model": name, "cache_key": models.cache_key(name), "records": len(rows), "persons": persons,
             "records_with_person": with_person, "by_kind": by_kind, "texts": len(keys), "cached": len(keys) - len(missing),
             "computed": len(missing), "seconds": round(seconds, 1), "load_seconds": round(load_seconds, 1),
             "device": getattr(backend, "device", None), "vram_peak_mb": backend.peak_mb() if backend else None,
             "ram_peak_mb": _ram_peak_mb()}
    directory = person_directory(out_dir)
    files.write_files({directory / f"{name}.jsonl": files.jsonl(rows)})
    previous = read_stats(out_dir, name)
    if not backend and previous and previous.get("cache_key") == stats["cache_key"]:
        # lần này không phải chạy model: giữ số đo thời gian và bộ nhớ của lần chạy thật
        for key in ("seconds", "load_seconds", "device", "vram_peak_mb", "ram_peak_mb", "vram_after_mb"):
            if key in previous:
                stats[key] = previous[key]
    write_stats(out_dir, name, stats)
    return stats


def read_stats(out_dir, name):
    path = person_directory(out_dir) / f"{name}.stats.json"
    if not path.is_file():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except ValueError:
        return None


def write_stats(out_dir, name, stats):
    files.write_files({person_directory(out_dir) / f"{name}.stats.json":
                       json.dumps(stats, ensure_ascii=False, indent=1) + "\n"})


def load_results(out_dir, name, records, flags):
    """record_id -> kết quả thô của từng đoạn; None khi chưa chạy, chạy bằng model khác, thiếu bản ghi
    hoặc data đã đổi."""
    stats = read_stats(out_dir, name)
    if not stats or stats.get("cache_key") != models.cache_key(name):
        return None
    rows = {row["record_id"]: row for row in files.read_rows(person_directory(out_dir) / f"{name}.jsonl")}
    found = {}
    for record in records:
        row = rows.get(record["id"])
        if not row or row["input"] != input_hash(text.segments(record, flags.get(record["id"], frozenset()))):
            return None
        found[record["id"]] = row["segments"]
    return found


def spawn(argv, on_line=None, module="src.entity"):
    """Chạy "python -m <module> …" trong tiến trình mới; trả về mã thoát. Bị ngắt thì dừng tiến trình con."""
    process = subprocess.Popen([sys.executable, "-m", module, *argv], cwd=ROOT, stdout=subprocess.PIPE,
                               stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace")
    try:
        for line in process.stdout:
            (on_line or print)(line.rstrip("\n"))
        return process.wait()
    finally:
        if process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=STOP_SECONDS)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()


def summary(stats):
    title = models.MODELS[stats["model"]].title
    line = (f"{title}: {stats['records']} bản ghi, {stats['persons']} đoạn tên người trong "
            f"{stats['records_with_person']} bản ghi; {stats['computed']} đoạn văn mới, {stats['cached']} lấy từ cache")
    if stats["computed"]:
        line += f"; nạp {stats['load_seconds']} s, chạy {stats['seconds']} s trên {stats['device']}"
        if stats["vram_peak_mb"]:
            line += f", VRAM đỉnh {stats['vram_peak_mb']} MB"
        if stats["ram_peak_mb"]:
            line += f", RAM đỉnh {stats['ram_peak_mb']} MB"
    return line


def _run_all(args):
    failed = []
    for name in models.MODELS:
        argv = ["extract", "--model", name, "--data", str(args.data), "--record-flags", str(args.record_flags),
                "--out", str(args.out), "--device", args.device]
        if args.cache_dir:
            argv += ["--cache-dir", str(args.cache_dir)]
        if args.batch_size:
            argv += ["--batch-size", str(args.batch_size)]
        code = spawn(argv, lambda line: print(line, flush=True))
        used = gpu_used_mb()
        if used is not None:
            print(f"VRAM sau khi {models.MODELS[name].title} thoát: {used} MB", flush=True)
        stats = read_stats(args.out, name)
        if code:
            failed.append(name)
        elif stats and used is not None and stats["computed"]:
            write_stats(args.out, name, {**stats, "vram_after_mb": used})
    if failed:
        print(f"lỗi: model không chạy được: {', '.join(failed)}", file=sys.stderr)
    return 1 if failed else 0


def main(args):
    if args.model == "all":
        return _run_all(args)
    try:
        records = load_records(args.data)
        flags = read_flags(args.record_flags)
        stats = run_one(args.model, records, flags, args.out, args.cache_dir or person_directory(args.out),
                        args.device, args.batch_size,
                        lambda done, total: print(f"  {args.model}: {done}/{total}", flush=True))
    except (InputError, models.ModelError) as error:
        print(f"lỗi: {error}", file=sys.stderr)
        return 1
    print(summary(stats))
    return 0
