"""Phần không phụ thuộc streamlit của UI: đọc data raw, chọn tập con, chạy model, dựng bảng dễ đọc."""
import html
import json
import os
import random
from collections import Counter
from dataclasses import dataclass, fields
from pathlib import Path

from contract import ids
from contract.make_path_groups import path_levels
from src.entity import build, extract, files, models, text

ROOT = extract.ROOT
PROBLEMS_SHOWN = 20
EXAMPLES = 20
PEOPLE_ONLY, OTHERS_ONLY, DISAGREED = "Người", "Khác", "Các model bất đồng"
SHORT = {"nlphust": "NlpHUST", "gliner": "GLiNER", "nli": "mDeBERTa"}
DECISION_TITLES = {"nlphust": "Chỉ NlpHUST", "gliner": "Chỉ GLiNER", "nli": "Chỉ mDeBERTa",
                   "majority": "Ít nhất 2 trong 3 model", "any": "Bất kỳ model nào", "all": "Cả 3 model cùng nói"}


class RawDataError(ValueError):
    """Data raw không đọc được; thông báo nêu dòng hoặc phần tử."""


@dataclass(frozen=True)
class Paths:
    data: Path
    out: Path
    eval: Path
    ontology: Path
    path_groups: Path
    record_flags: Path

    @classmethod
    def from_env(cls, environ=None):
        """Mặc định theo gốc repo; biến môi trường ENTITY_<TÊN> đổi từng đường dẫn."""
        environ = os.environ if environ is None else environ
        defaults = cls(ROOT / "data" / "branch_B.jsonl", ROOT / "out", ROOT / "eval" / "entity", ROOT / "ontology",
                       ROOT / "contract" / "path_groups.csv", ROOT / "contract" / "record_flags.csv")
        return cls(*(Path(environ.get(f"ENTITY_{f.name.upper()}") or getattr(defaults, f.name)) for f in fields(cls)))

    def common_options(self):
        return ["--data", str(self.data), "--record-flags", str(self.record_flags), "--out", str(self.out)]

    def build_options(self):
        return [*self.common_options(), "--ontology", str(self.ontology), "--path-groups", str(self.path_groups)]


# ---- data raw ----

def _problem(record, seen):
    if not isinstance(record, dict):
        return "không phải object"
    if not isinstance(record.get("id"), str) or not record["id"]:
        return "thiếu id"
    if not isinstance(record.get("canonical_name"), str) or not record["canonical_name"]:
        return "thiếu canonical_name"
    aliases = record.get("aliases", [])
    if not isinstance(aliases, list) or not all(isinstance(x, str) for x in aliases):
        return "aliases phải là danh sách chuỗi"
    attrs = record.get("attrs", {})
    if not isinstance(attrs, dict):
        return "attrs phải là object"
    if not isinstance(attrs.get("path") or "", str):
        return "attrs.path phải là chuỗi"
    if not isinstance(record.get("description") or "", str):
        return "description phải là chuỗi"
    return f"id lặp lại: {record['id']}" if record["id"] in seen else ""


def _parse(lines):
    """[(vị trí, giá trị JSON)] từ JSONL, một mảng JSON, hoặc một object."""
    whole_text = "\n".join(lines)
    if not whole_text.strip():
        raise RawDataError("không có bản ghi nào")
    try:
        whole = json.loads(whole_text)
    except json.JSONDecodeError as error:
        if whole_text.lstrip().startswith("["):
            raise RawDataError(f"dòng {error.lineno}: JSON không hợp lệ: {error.msg}") from error
    else:
        if isinstance(whole, list):
            return [(f"phần tử {number}", item) for number, item in enumerate(whole, 1)]
        return [(f"dòng {next(n for n, line in enumerate(lines, 1) if line.strip())}", whole)]
    found = []
    for number, line in enumerate(lines, 1):
        if line.strip():
            try:
                found.append((f"dòng {number}", json.loads(line)))
            except json.JSONDecodeError as error:
                raise RawDataError(f"dòng {number}: JSON không hợp lệ: {error.msg}") from error
    return found


def load_raw(lines):
    """Bản ghi raw, giữ nguyên như trong nguồn."""
    lines = [line.rstrip("\r\n") for line in lines]
    if lines:
        lines[0] = lines[0].lstrip("﻿")
    records, problems, seen = [], [], set()
    for where, record in _parse(lines):
        problem = _problem(record, seen)
        if problem:
            problems.append(f"{where}: {problem}")
        else:
            seen.add(record["id"])
            records.append(record)
    if problems:
        raise RawDataError("\n".join(problems[:PROBLEMS_SHOWN]))
    if not records:
        raise RawDataError("không có bản ghi nào")
    return records


def _path(record):
    return (record.get("attrs") or {}).get("path") or ""


def groups(records):
    """cấp 1 -> các cấp 2 có trong records."""
    found = {}
    for record in records:
        level1, level2 = path_levels(_path(record))
        found.setdefault(level1, set()).add(level2)
    return {level1: sorted(found[level1]) for level1 in sorted(found)}


def _named(record, needle):
    return any(needle in ids.normalize_name(value)
               for value in [record.get("canonical_name") or "", *(record.get("aliases") or [])])


def select(records, level1="", level2="", query="", size=200, seed=1):
    """Tập con theo nhóm path và tên; nhiều hơn size thì lấy ngẫu nhiên theo seed. size=0: lấy hết."""
    needle = ids.normalize_name(query)
    chosen = []
    for record in records:
        found = path_levels(_path(record))
        if (not level1 or found[0] == level1) and (not level2 or found[1] == level2) \
                and (not needle or _named(record, needle)):
            chosen.append(record)
    chosen.sort(key=lambda r: r["id"])
    if size and len(chosen) > size:
        chosen = sorted(random.Random(seed).sample(chosen, size), key=lambda r: r["id"])
    return chosen


def preview(records):
    return [{"Tên": text.node_name(r), "Mô tả": text.description(r)[:200], "Nhóm dữ liệu": _path(r), "id": r["id"]}
            for r in records]


# ---- chạy model trên tập con ----

def run_subset(records, names, paths, device="auto", on_line=None):
    """Chạy lần lượt từng model trong tiến trình riêng. Ghi vào out/entity/ui, dùng chung cache với toàn data.

    -> (model -> record_id -> kết quả thô, model -> số liệu, lời nhắn lỗi).
    """
    directory = paths.out / "entity" / "ui"
    data = directory / "data.jsonl"
    files.write_files({data: files.jsonl(records)})
    flags = extract.read_flags(paths.record_flags)
    results, stats, problems = {}, {}, []
    for name in names:
        lines = []

        def keep(line):
            lines.append(line)
            if on_line:
                on_line(line)
        argv = ["extract", "--model", name, "--data", str(data), "--record-flags", str(paths.record_flags),
                "--out", str(directory), "--cache-dir", str(extract.person_directory(paths.out)), "--device", device]
        code = extract.spawn(argv, keep)
        found = None if code else extract.load_results(directory, name, records, flags)
        if found is None:
            reason = next((line for line in reversed(lines) if line.strip()), f"mã thoát {code}")
            problems.append(f"{SHORT[name]}: {reason}")
            continue
        results[name] = found
        stats[name] = {**extract.read_stats(directory, name), "vram_after_mb": extract.gpu_used_mb()}
    return results, stats, problems


# ---- bảng ----

def decisions(results):
    """Các cách kết luận dùng được với những model đã có kết quả."""
    return [d for d in build.DECISIONS if set(build.models_for(d)) <= set(results)]


def rows(records, flags, results, decision):
    ballots = build.votes(records, flags, results)
    found = []
    for record in records:
        key = record["id"]
        said = ballots[key]
        value = text.model_input(record, flags.get(key, frozenset()))[1]
        seen = dict.fromkeys(s for name in said for s in models.segments(name, results[name][key], value))
        found.append({"Tên": text.node_name(record),
                      "Kết luận": "Người" if build.decide(decision, said) else "Khác",
                      **{SHORT[name]: "✓" if said[name] else "✗" for name in said},
                      "Đoạn nhận ra": " · ".join(seen), "Mô tả": text.description(record)[:200],
                      "Bất đồng": len(set(said.values())) > 1, "id": key})
    return found


def agreement(records, flags, results):
    """số model nói người -> số bản ghi."""
    counted = Counter(sum(said.values()) for said in build.votes(records, flags, results).values())
    return {number: counted[number] for number in range(len(results) + 1)}


# ---- xem trước kết quả ghi ra file ----

def planned(records, flags, results, decision):
    """(nodes, id_map) mà build sẽ ghi theo cách kết luận này; không ghi gì."""
    nodes, id_map, _, _ = build.assemble(records, flags, build.votes(records, flags, results), decision)
    return nodes, id_map


def _disagreed(node):
    return len(set(node["attributes"].get("votes", {}).values())) > 1


def examples(nodes, kind, query="", size=EXAMPLES, seed=1):
    """(ví dụ lấy ngẫu nhiên theo seed, tổng số node khớp)."""
    keep = {PEOPLE_ONLY: lambda n: n["node_type"] == build.PERSON,
            OTHERS_ONLY: lambda n: n["node_type"] == build.OTHER, DISAGREED: _disagreed}[kind]
    needle = ids.normalize_name(query)
    found = [n for n in nodes if keep(n) and (not needle or needle in ids.normalize_name(n["name"]))]
    chosen = found if len(found) <= size else random.Random(seed).sample(found, size)
    return sorted(chosen, key=lambda n: n["node_id"]), len(found)


def node_rows(nodes, records_by_id):
    return [{"Tên": node["name"], "Kết luận": "Người" if node["node_type"] == build.PERSON else "Khác",
             **{SHORT[name]: "✓" if said else "✗"
                for name, said in node["attributes"].get("votes", {}).items() if name in SHORT},
             "Tên khác": " · ".join(node["aliases"]),
             "Mô tả": text.description(records_by_id.get(node["node_id"], {}))[:200], "id": node["node_id"]}
            for node in nodes]


def differences(planned_nodes, current_nodes):
    """(số bản ghi sẽ thành Người, số sẽ thành Khác) so với file đang có."""
    before = {node["node_id"]: node["node_type"] for node in current_nodes}
    changed = [node["node_type"] for node in planned_nodes
               if before.get(node["node_id"], node["node_type"]) != node["node_type"]]
    return changed.count(build.PERSON), changed.count(build.OTHER)


def highlight(value, spans):
    """HTML của value, tô các đoạn [đầu, cuối, …]; mọi ký tự khác được thoát."""
    merged = []
    for start, end, *_ in sorted(spans):
        if merged and start <= merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], end)
        else:
            merged.append([start, end])
    parts, done = [], 0
    for start, end in merged:
        parts += [html.escape(value[done:start]), "<mark>", html.escape(value[start:end]), "</mark>"]
        done = end
    return "".join(parts) + html.escape(value[done:])


def model_table(out_dir, records, flags, results):
    ballots = build.votes(records, flags, results)
    table = []
    for name in results:
        stats = extract.read_stats(out_dir, name) or {}
        persons = sum(said[name] for said in ballots.values())
        table.append({"Model": models.MODELS[name].title, "Bản ghi là người": persons,
                      "Tỉ lệ": f"{persons / len(records):.1%}" if records else "",
                      "Thời gian chạy (s)": stats.get("seconds"), "VRAM đỉnh (MB)": stats.get("vram_peak_mb"),
                      "VRAM còn lại sau khi thoát (MB)": stats.get("vram_after_mb"),
                      "RAM đỉnh (MB)": stats.get("ram_peak_mb"), "Giấy phép": models.MODELS[name].license})
    return table
