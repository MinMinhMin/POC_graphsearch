"""Chạy thử việc trích node trên một tập con data raw (thiết kế bổ sung mục 5.5).

Dùng đúng các bước của build, không ghi out/ (model và LLM chỉ ghi cache của chúng). Gộp trùng chỉ xét
trong tập đang chạy. Không phụ thuộc streamlit.
"""
import argparse
import json
import os
import random
import tempfile
from dataclasses import dataclass, fields
from pathlib import Path

from contract import ids
from contract.check import check_directory
from contract.make_path_groups import path_levels
from src.entity import build, certify, files, models

ROOT = Path(__file__).resolve().parents[2]
STAGE_VIEWS = ("name", "cheap", "model", "llm", "merge")
PROBLEMS_SHOWN = 20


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
    certified: Path

    @classmethod
    def from_env(cls, environ=None):
        """Mặc định theo gốc repo; biến môi trường ENTITY_<TÊN> đổi từng đường dẫn."""
        environ = os.environ if environ is None else environ
        defaults = cls(ROOT / "data" / "branch_B.jsonl", ROOT / "out", ROOT / "eval" / "entity", ROOT / "ontology",
                       ROOT / "contract" / "path_groups.csv", ROOT / "contract" / "record_flags.csv", build.CERTIFIED)
        return cls(*(Path(environ.get(f"ENTITY_{f.name.upper()}") or getattr(defaults, f.name)) for f in fields(cls)))

    def options(self):
        """Tham số đường dẫn chung của dòng lệnh."""
        return [value for name in ("data", "out", "ontology", "path_groups", "record_flags", "certified")
                for value in (f"--{name.replace('_', '-')}", str(getattr(self, name)))]

    def args(self, **extra):
        """Đối số cho các hàm của certify."""
        return argparse.Namespace(**{f.name: str(getattr(self, f.name)) for f in fields(self)}, **extra)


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
    text = "\n".join(lines)
    if not text.strip():
        raise RawDataError("không có bản ghi nào")
    try:
        whole = json.loads(text)
    except json.JSONDecodeError as error:
        if text.lstrip().startswith("["):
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


def groups(records):
    """cấp 1 -> các cấp 2 có trong records."""
    found = {}
    for record in records:
        level1, level2 = path_levels((record.get("attrs") or {}).get("path"))
        found.setdefault(level1, set()).add(level2)
    return {level1: sorted(found[level1]) for level1 in sorted(found)}


def _named(record, needle):
    return any(needle in ids.normalize_name(value)
               for value in [record.get("canonical_name") or "", *(record.get("aliases") or [])])


def search(records, query, limit=50):
    """ID bản ghi có tên hoặc tên khác chứa query."""
    needle = ids.normalize_name(query)
    if not needle:
        return []
    return sorted(record["id"] for record in records if _named(record, needle))[:limit]


def select(records, level1="", level2="", query="", size=200, seed=1):
    """Tập con theo nhóm path và tên; nhiều hơn size thì lấy ngẫu nhiên theo seed. size=0: lấy hết."""
    needle = ids.normalize_name(query)
    chosen = []
    for record in records:
        found = path_levels((record.get("attrs") or {}).get("path"))
        if (not level1 or found[0] == level1) and (not level2 or found[1] == level2) \
                and (not needle or _named(record, needle)):
            chosen.append(record)
    chosen.sort(key=lambda r: r["id"])
    if size and len(chosen) > size:
        chosen = sorted(random.Random(seed).sample(chosen, size), key=lambda r: r["id"])
    return chosen


# ---- chạy ----

@dataclass
class Result:
    items: list
    output: build.Output
    model: object = None          # models.Runner đã dùng
    adjudicator: object = None    # llm.Adjudicator đã dùng


def extract(records, paths, model=None, adjudicator=None, llm_keys=None, progress=None):
    """Các bước của build trên records. Lỗi input ném build.BuildError."""
    context = build.load_context(paths.path_groups, paths.record_flags, paths.ontology)
    problems = build.group_problems(records, context)
    if problems:
        raise build.BuildError("\n".join(problems))
    items = build.analyze(records, context, model, adjudicator, progress)
    keys = {"model_key": models.model_key() if model else "none", "llm_key": "none", "llm_merge_key": "none",
            **(llm_keys or {})}
    versions = certify.versions(paths.path_groups, paths.record_flags, **keys)
    output = build.finish(items, certify.load_certified(paths.certified), versions, adjudicator)
    return Result(items, output, model, adjudicator)


def _shown(decision):
    return f"{decision.node_type}/{decision.level}"


def _change(item, before, after):
    return {"record_id": item.id, "name": item.name, "before": _shown(before), "after": _shown(after),
            "changed": _shown(before) != _shown(after), "signals": "; ".join(build.signal_texts(after))}


def _name_row(item):
    raw = item.record.get("canonical_name") or ""
    return {"record_id": item.id, "raw_name": raw, "name": item.name, "changed": raw != item.name,
            "flags": ", ".join(sorted(item.flag.flags))}


def _cheap_row(item):
    found = item.stages["cheap"]
    return {"record_id": item.id, "name": item.name, "node_type": found.node_type, "level": found.level,
            "signals": "; ".join(build.signal_texts(found))}


def _llm_rows(result):
    if not result.adjudicator:
        return []
    rows = []
    for item in result.items:
        before = item.stages.get("model") or item.stages["cheap"]
        if before.level != "C":
            continue
        verdict = item.llm
        said = "chưa có câu trả lời" if not verdict else \
            f"{verdict['type']} ({'chắc' if verdict['certain'] else 'không chắc'}): {verdict['reason']}"
        rows.append({**_change(item, before, item.decision), "llm": said})
    return rows


def _merge_rows(result):
    names = {item.id: item.name for item in result.items}
    node_of = {row["record_id"]: row for row in result.output.id_map}
    waiting = {(entry["rule"], tuple(entry["record_ids"])): entry["reason"]
               for entry in result.output.review if entry["kind"] == "merge_candidate"}
    found = {(row["rule"], tuple(row["record_ids"])): row["blocked"] for row in result.output.merge_candidates}
    for key in waiting:
        found.setdefault(key, [])
    rows = []
    for (rule, pair), blocked in sorted(found.items()):
        first, second = pair
        merged = node_of[first]["node_id"] == node_of[second]["node_id"]
        reason = node_of[second]["reason"] or node_of[first]["reason"]
        rows.append({"rule": rule, "record_a": first, "record_b": second, "name_a": names[first],
                     "name_b": names[second], "merged": merged, "blocked": "; ".join(blocked),
                     "note": reason if merged else waiting.get((rule, pair), "")})
    return rows


def stage_rows(result, stage):
    """Bảng của một chặng: name, cheap, model, llm, merge."""
    if stage == "name":
        return [_name_row(item) for item in result.items]
    if stage == "cheap":
        return [_cheap_row(item) for item in result.items]
    if stage == "model":
        return [_change(item, item.stages["cheap"], item.stages["model"])
                for item in result.items if "model" in item.stages]
    if stage == "llm":
        return _llm_rows(result)
    if stage == "merge":
        return _merge_rows(result)
    raise ValueError(f"không có chặng {stage!r}; chọn một trong {', '.join(STAGE_VIEWS)}")


def trace(result, node_id):
    """Mỗi bản ghi nguồn của node: bản raw, kết quả sau từng chặng, câu trả lời LLM, dòng id_map."""
    node = next(node for node in result.output.nodes if node["node_id"] == node_id)
    by_id = {item.id: item for item in result.items}
    rows = {row["record_id"]: row for row in result.output.id_map}
    found = []
    for record_id in node["source_ids"]:
        item = by_id[record_id]
        stages = [{"stage": stage, "result": _shown(item.stages[stage]),
                   "signals": "; ".join(build.signal_texts(item.stages[stage]))}
                  for stage in build.STAGES if stage in item.stages]
        found.append({"record": item.record, "clean_name": item.name, "stages": stages, "llm": item.llm,
                      "id_map": rows[record_id]})
    return found


def check_subset(result, records, ontology_dir, record_flags):
    """Lỗi của contract.check trên output của tập con; rỗng nghĩa là đạt."""
    with tempfile.TemporaryDirectory() as tmp:
        data, out = Path(tmp) / "data.jsonl", Path(tmp) / "out"
        files.write_files({
            data: files.jsonl({"description": "", "aliases": [], "attrs": {}, **record} for record in records),
            out / "nodes.jsonl": files.jsonl(result.output.nodes),
            out / "id_map.jsonl": files.jsonl(result.output.id_map),
        })
        return check_directory(out, ontology_dir, data, record_flags).errors
