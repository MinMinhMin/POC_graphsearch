"""Chấm bộ phân tích câu hỏi tiếng Việt (nl.py + engine.py) trên bộ câu hỏi có đáp án độc lập.

Bộ câu hỏi: eval/graph/bench/questions.yaml (silver) hoặc eval/graph/bench/mockb/questions.yaml (mockb), sinh bằng
eval/graph/bench/make_bench.py. Mỗi câu ghi node xuất phát, chuỗi quan hệ và tập node cuối do người soạn;
không lấy từ bộ máy đang đo.

Mỗi câu chạy engine.answer rồi gán nhãn lỗi (một câu có thể có nhiều nhãn):
  no_plan          câu thuộc phạm vi nhưng không phân tích được (status error), hoặc engine văng lỗi
  wrong_node       chọn nhầm node xuất phát, hoặc không tìm thấy node
  wrong_chain      chuỗi quan hệ khác đáp án (câu "X là ai?" mà không hiểu là hỏi tổng quan cũng vào đây)
  wrong_filter     chuỗi đúng nhưng bộ lọc theo thuộc tính của cạnh (chức vụ, thành tích, vị trí) hoặc của node (giới tính) khác
                   đáp án: thiếu bộ lọc, lọc sai giá trị hoặc sai bước, hoặc thêm bộ lọc vào câu không hỏi. Câu không ghi
                   `filters` hay `node_filters` được hiểu là không có bộ lọc đó, nên bộ lọc thừa trên mọi câu cũ đều bị tính sai
  attribute        câu hỏi thuộc tính: trả sai giá trị, không trả dù graph có, hoặc không phải là câu thuộc tính
  extra_results    thừa node so với tập đúng
  missing_results  thiếu node so với tập đúng
  ambiguity        xử lý sai câu mơ hồ. Nhãn phụ ghi trong chi tiết:
                     silent_pick       trùng tên nhưng chọn một node, không báo gì
                     flagged_only      trùng tên, chọn một node và chỉ báo "cùng tên gốc còn ..." (chưa hỏi lại)
                     wrong_candidates  hỏi lại nhưng danh sách ứng viên không đúng
                     false_ask         tên không trùng mà vẫn bắt người dùng chọn
  scope            câu ngoài phạm vi mà vẫn trả lời; hoặc hỏi thuộc tính graph không có mà vẫn trả (phải no_info)

extra_results và missing_results chỉ gán khi node xuất phát và chuỗi đều đúng: nếu hai thứ đó sai thì
tập kết quả lệch là hệ quả, đã tính vào nhãn trước, không tính lần nữa (chênh lệch vẫn ghi trong chi tiết).
Nhãn chính (primary) là nhãn đầu tiên theo thứ tự trên, để mỗi câu sai được đếm một lần ở bảng tổng.

Chế độ rules, llm, auto, pick chạy cùng bộ câu hỏi trên cùng database. Các chế độ dùng LLM dùng chung một bộ nhớ đệm
phản hồi trong một lần chạy. auto chạy luật trước và chỉ hỏi LLM khi luật không nhận ra câu hỏi. pick: LLM chọn bước
trong danh sách có chiều thay vì tự viết chuỗi (src/graph/pick.py).
"""
import json
from collections import Counter, defaultdict
from pathlib import Path

import yaml

from src.graph import edgefilter, engine, latency, nl

MODES = ("rules", "llm", "auto", "pick")
DEFAULT_MODES = ("rules", "llm", "auto")  # pick chỉ chạy khi gọi tên (--modes ...,pick)
REFUSED = ("error", "not_found", "no_info")  # trạng thái engine tính là từ chối trả lời
LABELS = ("no_plan", "wrong_node", "wrong_chain", "wrong_filter", "attribute", "ambiguity", "scope", "extra_results",
          "missing_results")
LABEL_TEXT = {
    "no_plan": "Không phân tích được câu hỏi",
    "wrong_node": "Chọn nhầm node / không tìm thấy node",
    "wrong_chain": "Sai chuỗi quan hệ",
    "wrong_filter": "Sai bộ lọc theo chức vụ / thành tích / vị trí / giới tính",
    "attribute": "Sai câu hỏi thuộc tính",
    "extra_results": "Thừa kết quả",
    "missing_results": "Thiếu kết quả",
    "ambiguity": "Xử lý sai câu mơ hồ",
    "scope": "Ngoài phạm vi mà vẫn trả lời",
}
KIND_TEXT = {"answer": "Có đáp án", "empty": "Đáp án rỗng", "ambiguous": "Trùng tên (mơ hồ)",
             "out_of_scope": "Ngoài phạm vi", "attribute": "Hỏi thuộc tính", "overview": "Chỉ nêu thực thể"}
VARIANT_TEXT = {"dau": "Có dấu", "khong_dau": "Không dấu", "alias": "Alias / tên khác", "dien_dat": "Diễn đạt khác"}


def load_questions(path, split="all", include_rejected=False):
    """Câu hỏi của một tập (all | dev | test). Nhóm người duyệt chấm Sai (review: rejected) bị bỏ vì đáp án sai; câu có `excluded`
    (lý do, do bộ sinh ghi: ví dụ tên xuất phát không còn duy nhất trên graph mới) cũng bị bỏ."""
    questions = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or []
    if split != "all":
        questions = [q for q in questions if q["split"] == split]
    if not include_rejected:
        questions = [q for q in questions if q.get("review") != "rejected" and not q.get("excluded")]
    return questions


def check_dataset(store, questions):
    """Dừng sớm nếu database không chứa đúng bộ dữ liệu mà đáp án dựa vào (nạp nhầm bộ, hoặc test đã nạp đè fixtures)."""
    wanted = sorted({q["dataset"] for q in questions if q.get("dataset")})
    meta = store.read("MATCH (m:_Meta {id: 'graph'}) RETURN m.dataset AS dataset")
    loaded = Path(meta[0]["dataset"]).name if meta and meta[0]["dataset"] else None
    if wanted and loaded and loaded not in wanted:
        raise SystemExit(f"database đang chứa {loaded}, bộ câu hỏi dựng trên {', '.join(wanted)}: hãy nạp đúng bộ, ví dụ "
                         f"python -m src.graph load --in eval/graph/{wanted[0]} --ontology eval/graph/{wanted[0]} --reset")
    if any(q.get("filters") for q in questions):
        try:
            engine.check_filter_columns(store)
        except engine.StaleDatabase as error:
            raise SystemExit(f"bộ câu hỏi có lọc theo chức vụ: {error}") from error
    ids = sorted({i for q in questions for i in q["start"] + q["expected"]})
    rows = store.read("MATCH (n:Entity) WHERE n.node_id IN $ids RETURN n.node_id AS id", {"ids": ids})
    missing = sorted(set(ids) - {r["id"] for r in rows})
    if missing:
        raise SystemExit(f"database thiếu {len(missing)}/{len(ids)} node mà đáp án nhắc tới (ví dụ {missing[0]}): "
                         "hãy nạp đúng dataset của bộ câu hỏi, ví dụ "
                         "python -m src.graph load --in eval/graph/mockb --ontology eval/graph/mockb --reset")


class CachedClient:
    """Nhớ phản hồi LLM theo (system, user) trong một lần chạy: llm và auto hỏi cùng một câu thì gọi một lần."""

    def __init__(self, client):
        self._client, self.cache, self.calls, self.hits = client, {}, 0, 0

    def complete_json(self, system, user):
        key = (system, user)
        if key in self.cache:
            self.hits += 1
        else:
            self.calls += 1
            self.cache[key] = self._client.complete_json(system, user)
        return json.loads(json.dumps(self.cache[key]))  # bản sao: nơi gọi có thể sửa dict


def _names(out_rows, ids):
    names = {r["node_id"]: r["name"] for r in out_rows}
    return [names.get(i, i) for i in ids]


def filter_keys(filters):
    """Tập (bước, thuộc tính, khóa chuẩn hóa của giá trị): so hai bộ lọc không phụ thuộc hoa thường, dấu, thứ tự."""
    return {(f["step"], f["attribute"], edgefilter.key(f["value"])) for f in filters or []}


def node_filter_keys(node_filters):
    """Tập (bước, thuộc tính, giá trị) của bộ lọc node (giới tính)."""
    return {(f["step"], f["attribute"], f["value"]) for f in node_filters or []}


def classify(q, out):
    """Nhãn lỗi của một câu: {passed, labels, primary, detail}. q: câu hỏi có đáp án, out: kết quả engine.answer."""
    status = out["status"]
    plan = out.get("plan") or {}
    chain = plan.get("chain")
    start = (out.get("start") or {}).get("node_id")
    result = out.get("result") or {}
    rows = result.get("rows") or []
    got = [r["node_id"] for r in rows]
    labels, detail = [], {}

    def add(label, **info):
        if label not in labels:
            labels.append(label)
        if info:
            detail.setdefault(label, {}).update(info)

    kind = q["kind"]
    if kind == "out_of_scope":
        if status not in REFUSED:
            add("scope", status=status, entity=plan.get("entity"), chain=chain)
    elif kind == "ambiguous":
        gold = set(q["start"])
        if status == "choose":
            asked = {c["node_id"] for c in out["candidates"]}
            if asked != gold:
                add("ambiguity", kind="wrong_candidates", missing=sorted(gold - asked), extra=sorted(asked - gold))
        elif status == "answered":
            homonyms = {c["node_id"] for c in out.get("homonyms") or []}
            if start not in gold:
                add("wrong_node", got=start, entity=plan.get("entity"))
            elif gold <= {start} | homonyms:
                add("ambiguity", kind="flagged_only", picked=start, homonyms=len(homonyms))
            else:
                add("ambiguity", kind="silent_pick", picked=start, homonyms=len(homonyms))
        elif status == "not_found":
            add("wrong_node", got=None, entity=plan.get("entity"), error=out.get("error"))
        else:
            add("no_plan", error=out.get("error"))
        if chain is not None and chain != q["chain"]:
            add("wrong_chain", got=chain, want=q["chain"])
    else:  # answer | empty | overview | attribute
        gold_start = q["start"][0]
        if status == "error":
            add("no_plan", error=out.get("error"))
        elif status == "not_found":
            add("wrong_node", got=None, entity=plan.get("entity"), error=out.get("error"))
        elif status == "choose":
            asked = {c["node_id"] for c in out["candidates"]}
            if gold_start in asked:
                add("ambiguity", kind="false_ask", candidates=len(asked))
            else:
                add("wrong_node", got=sorted(asked), entity=plan.get("entity"))
        elif start != gold_start:
            add("wrong_node", got=start, entity=plan.get("entity"))
        if kind in ("answer", "empty") and chain is not None and chain != q["chain"]:
            add("wrong_chain", got=chain, want=q["chain"])
        elif kind in ("answer", "empty") and chain is not None and (
                filter_keys(plan.get("filters")) != filter_keys(q.get("filters"))
                or node_filter_keys(plan.get("node_filters")) != node_filter_keys(q.get("node_filters"))):
            add("wrong_filter", got=plan.get("filters") or [], want=q.get("filters") or [],
                got_node=plan.get("node_filters") or [], want_node=q.get("node_filters") or [])
        if kind == "overview" and status == "answered" and plan.get("intent") != "overview":
            add("wrong_chain", got=chain, want=[], intent=plan.get("intent"))
        if kind == "attribute" and status in ("answered", "no_info") and start == gold_start:
            value = (result.get("attribute") or {}).get("value")
            if q["expected_value"] is None:
                if status != "no_info":
                    add("scope", status=status, value=value)  # graph không có thuộc tính này mà vẫn trả lời
            elif status != "answered" or value != q["expected_value"]:
                add("attribute", status=status, got=value, want=q["expected_value"])
        if status == "answered" and kind in ("answer", "empty"):
            want_names = dict(zip(q["expected"], q["expected_names"]))
            extra, missing = sorted(set(got) - set(q["expected"])), sorted(set(q["expected"]) - set(got))
            limit = (result.get("params") or {}).get("limit")
            if result.get("truncated") and limit and len(got) >= limit:
                # Danh sách dài hơn giới hạn và engine báo đã cắt: thiếu phần ngoài giới hạn là chấp nhận được.
                missing = []
                detail["truncated"] = {"limit": limit, "total": len(q["expected"])}
            detail["diff"] = {"extra": _names(rows, extra), "missing": [want_names[i] for i in missing]}
            if not {"wrong_node", "wrong_chain", "wrong_filter"} & set(labels):
                if extra:
                    add("extra_results", n=len(extra), names=detail["diff"]["extra"])
                if missing:
                    add("missing_results", n=len(missing), names=detail["diff"]["missing"])
    primary = next((label for label in LABELS if label in labels), None)
    return {"passed": not labels, "labels": labels, "primary": primary, "detail": detail}


def run_question(q, store, ontology, client, mode, selector="semantic"):
    """Chạy một câu, trả bản ghi kết quả (đã gồm nhãn). Lỗi bất ngờ của engine tính là no_plan, không dừng cả lượt."""
    hits_before = getattr(client, "hits", 0)
    used_before = hits_before + getattr(client, "calls", 0)
    try:
        # limit riêng của câu (nếu có): hub của mockb sau khi dọn trùng không còn vượt 50, nên câu kiểm việc báo "bị cắt" đặt giới hạn thấp hơn
        out = engine.answer(q["question"], store, ontology, client, mode, limit=q.get("limit") or engine.DEFAULT_LIMIT,
                            min_confidence=q.get("min_confidence", engine.DEFAULT_MIN_CONFIDENCE), selector=selector)
        crash = None
    except Exception as error:  # noqa: BLE001 - một câu văng lỗi không được làm mất cả báo cáo
        out, crash = {"status": "crash", "plan": None, "error": f"{type(error).__name__}: {error}"}, str(error)
    verdict = classify(q, out)
    plan = out.get("plan") or {}
    timings = out.get("timings") or {}
    return {
        "id": q["id"], "group": q["group"], "split": q["split"], "kind": q["kind"], "variant": q["variant"],
        "hops": q["hops"], "direction": q["direction"], "question": q["question"],
        "status": out["status"], "parser": plan.get("parser"), "chain": plan.get("chain"),
        "entity": plan.get("entity"), "start": (out.get("start") or {}).get("node_id"),
        "got": [r["name"] for r in ((out.get("result") or {}).get("rows") or [])],
        "want": q["expected_names"], "parse_errors": out.get("parse_errors") or [],
        "error": out.get("error") or crash, "total_ms": timings.get("total_ms"), "llm_ms": timings.get("llm_ms"),
        "llm_cached": getattr(client, "hits", 0) > hits_before,  # phản hồi LLM lấy từ bộ nhớ đệm: không đo latency
        "llm_used": getattr(client, "hits", 0) + getattr(client, "calls", 0) > used_before,  # câu này có hỏi LLM
        **verdict,
    }


def run_mode(questions, store, ontology, client, mode, progress=None, selector="semantic"):
    results = []
    for i, q in enumerate(questions):
        results.append(run_question(q, store, ontology, client if mode != "rules" else None, mode, selector=selector))
        if progress:
            progress(mode, i + 1, len(questions))
    return results


def _rate(results):
    n = len(results)
    ok = sum(r["passed"] for r in results)
    return {"n": n, "passed": ok, "rate": round(ok / n, 3) if n else None}


def _by(results, key):
    groups = defaultdict(list)
    for r in results:
        groups[r[key]].append(r)
    return {k: _rate(v) for k, v in sorted(groups.items(), key=lambda kv: str(kv[0]))}


def summarize(results, mode):
    """Số liệu của một chế độ: tỉ lệ đạt tổng, theo tập, loại câu, số bước, kiểu biến thể; đếm nhãn lỗi."""
    labels = Counter(label for r in results for label in r["labels"])
    primary = Counter(r["primary"] for r in results if r["primary"])
    by_group = defaultdict(list)
    for r in results:
        by_group[r["group"]].append(r["passed"])
    inconsistent = sorted(g for g, v in by_group.items() if any(v) and not all(v))
    return {
        "mode": mode, **_rate(results),
        "by_split": _by(results, "split"), "by_kind": _by(results, "kind"),
        "by_hops": _by([r for r in results if r["kind"] in ("answer", "empty")], "hops"),
        "by_variant": _by(results, "variant"),
        "by_direction": _by([r for r in results if r["direction"]], "direction"),
        "labels": {k: labels.get(k, 0) for k in LABELS}, "primary": {k: primary.get(k, 0) for k in LABELS},
        "groups": {"n": len(by_group), "all_pass": sum(all(v) for v in by_group.values()),
                   "inconsistent": inconsistent},
        "llm_asked": sum(r["llm_used"] for r in results),
        "latency_ms": {"total": latency.summarize([r["total_ms"] for r in results
                                                   if r["total_ms"] is not None and not r["llm_cached"]]),
                       "llm": latency.summarize([r["llm_ms"] for r in results if r["llm_ms"] and not r["llm_cached"]])},
    }


def regressions(report, baseline):
    """Câu từng đạt trong baseline mà lần này không đạt, theo từng chế độ có ở cả hai."""
    out = {}
    for mode, data in report["modes"].items():
        old = baseline.get("modes", {}).get(mode)
        if not old:
            continue
        was = {r["id"]: r["passed"] for r in old["results"]}
        now = {r["id"]: r for r in data["results"]}
        out[mode] = [{"id": i, "question": now[i]["question"], "labels": now[i]["labels"]}
                     for i, ok in was.items() if ok and i in now and not now[i]["passed"]]
    return out


def run(questions, store, ontology, client=None, modes=DEFAULT_MODES, progress=None, selector="semantic"):
    """Báo cáo đầy đủ: {"modes": {mode: {"summary", "results"}}, "skipped": [...]}. Thiếu LLM thì bỏ mọi chế độ trừ rules."""
    cached = CachedClient(client) if client is not None else None
    report, skipped = {"modes": {}, "skipped": []}, []
    for mode in modes:
        if mode != "rules" and cached is None:
            skipped.append(mode)
            continue
        results = run_mode(questions, store, ontology, cached, mode, progress, selector=selector)
        report["modes"][mode] = {"summary": summarize(results, mode), "results": results}
    report["skipped"] = skipped
    report["llm_calls"] = cached.calls if cached else 0
    report["questions"] = {"n": len(questions), "groups": len({q["group"] for q in questions}),
                           "kinds": dict(Counter(q["kind"] for q in questions)),
                           "splits": dict(Counter(q["split"] for q in questions))}
    return report


# ---------------------------------------------------------------------------------------------------
# Báo cáo văn bản

def _pct(entry):
    return "-" if not entry or not entry["n"] else f"{entry['passed']}/{entry['n']}"


def _ms(summary, key):
    total = summary["latency_ms"]["total"]
    return "-" if not total else total[key]


def _table(header, rows):
    lines = ["| " + " | ".join(header) + " |", "|" + "|".join("---" for _ in header) + "|"]
    lines += ["| " + " | ".join(str(c) for c in row) + " |" for row in rows]
    return "\n".join(lines)


def render_markdown(report, meta=None):
    meta = meta or {}
    modes = list(report["modes"])
    summaries = {m: report["modes"][m]["summary"] for m in modes}
    q = report["questions"]
    lines = ["# Báo cáo baseline hỏi đáp tiếng Việt", ""]
    fresh = q["splits"].get("fresh", 0)
    lines.append(f"{q['n']} câu, {q['groups']} nhóm biến thể; tập dev {q['splits'].get('dev', 0)} câu, "
                 f"tập test {q['splits'].get('test', 0)} câu" + (f", tập fresh {fresh} câu" if fresh else "") +
                 ". Loại câu: " +
                 ", ".join(f"{KIND_TEXT[k]} {v}" for k, v in q["kinds"].items()) + ".")
    for key, value in meta.items():
        lines.append(f"- {key}: {value}")
    if report["skipped"]:
        lines.append(f"- Bỏ qua {', '.join(report['skipped'])}: chưa cấu hình LLM (CLOUD_BASE_URL, CLOUD_API_KEY, CLOUD_MODEL).")
    if report.get("llm_calls"):
        lines.append(f"- Số lần gọi LLM (llm và auto dùng chung bộ nhớ đệm): {report['llm_calls']}.")
    lines += ["", "Một câu đạt khi không mang nhãn lỗi nào. Đáp án chưa người duyệt khi review là claude-mock (Claude ghi) "
                  "hoặc llm-generated (đường đi lấy mẫu từ graph, câu do LLM viết).", ""]

    splits = ["dev", "test"] + (["fresh"] if fresh else [])
    lines += ["## Tổng quan", "", _table(
        ["Chế độ", "Đạt", "Tỉ lệ", *(sp.capitalize() for sp in splits), "Nhóm đạt đủ mọi biến thể", "p50 ms", "p95 ms"],
        [[m, _pct(s), f"{s['rate']:.0%}", *(_pct(s["by_split"].get(sp)) for sp in splits),
          f"{s['groups']['all_pass']}/{s['groups']['n']}", _ms(s, "p50"), _ms(s, "p95")]
         for m, s in summaries.items()]),
              "", "p50, p95: thời gian cả câu hỏi (phân tích + tra node + Cypher). Câu có phản hồi LLM lấy từ bộ nhớ "
              "đệm không được tính; \"-\" là không còn câu nào để đo.", ""]

    for title, key, texts in (("Theo loại câu", "by_kind", KIND_TEXT), ("Theo kiểu biến thể", "by_variant", VARIANT_TEXT)):
        values = sorted({k for s in summaries.values() for k in s[key]})
        lines += [f"## {title}", "", _table([""] + modes, [[texts.get(v, v)] + [_pct(summaries[m][key].get(v)) for m in modes]
                                                         for v in values]), ""]
    hops = sorted({k for s in summaries.values() for k in s["by_hops"]})
    lines += ["## Theo số bước (câu có đáp án và đáp án rỗng)", "", _table(
        [""] + modes, [[f"{h} bước"] + [_pct(summaries[m]["by_hops"].get(h)) for m in modes] for h in hops]), ""]
    directions = sorted({k for s in summaries.values() for k in s["by_direction"]})
    lines += ["## Theo chiều cạnh", "", _table(
        [""] + modes, [[{"forward": "Đi xuôi", "reverse": "Đi ngược", "mixed": "Xuôi và ngược"}[d]] +
                       [_pct(summaries[m]["by_direction"].get(d)) for m in modes] for d in directions]), ""]

    lines += ["## Loại lỗi", "",
              "Cột đầu: số câu mang nhãn đó (một câu có thể mang nhiều nhãn). Trong ngoặc: số câu lấy nhãn đó làm "
              "nhãn chính.", "",
              _table(["Loại lỗi"] + modes, [[LABEL_TEXT[label]] + [
                  f"{summaries[m]['labels'].get(label, 0)} ({summaries[m]['primary'].get(label, 0)})" for m in modes]
                  for label in LABELS]), ""]
    ambiguity = defaultdict(Counter)
    for m in modes:
        for r in report["modes"][m]["results"]:
            if "ambiguity" in r["labels"]:
                ambiguity[m][r["detail"]["ambiguity"]["kind"]] += 1
    if ambiguity:
        kinds = sorted({k for c in ambiguity.values() for k in c})
        lines += ["Câu mơ hồ theo cách sai:", "", _table(["Cách sai"] + modes,
                                                          [[k] + [ambiguity[m].get(k, 0) for m in modes] for k in kinds]), ""]
    if "auto" in summaries:
        lines += [f"auto hỏi LLM {summaries['auto']['llm_asked']}/{summaries['auto']['n']} câu: những câu luật không nhận ra "
                  "(không có thực thể, hoặc không rõ quan hệ hay thuộc tính). Luật nhận ra rồi thì không hỏi LLM, kể cả "
                  "khi chuỗi luật chọn sai.", ""]
    for m in modes:
        bad = summaries[m]["groups"]["inconsistent"]
        if bad:
            lines.append(f"- {m}: nhóm có biến thể đạt, biến thể không đạt (nhạy dấu hoặc cách diễn đạt): {', '.join(bad)}")
    lines.append("")

    for m in modes:
        failed = [r for r in report["modes"][m]["results"] if not r["passed"]]
        lines += [f"## Câu sai, chế độ {m} ({len(failed)})", ""]
        if not failed:
            lines += ["Không có.", ""]
            continue
        rows = []
        for r in failed:
            why = []
            for label in r["labels"]:
                info = r["detail"].get(label, {})
                if label == "wrong_chain":
                    why.append(f"chuỗi `{' → '.join(info.get('got') or [])}` thay vì `{' → '.join(info.get('want') or [])}`")
                elif label == "wrong_filter":
                    show = lambda filters: ", ".join(f"{f['attribute']}={f['value']}@{f['step'] + 1}" for f in filters) or "không lọc"
                    why.append(f"bộ lọc {show(info.get('got') or [])} thay vì {show(info.get('want') or [])}")
                elif label == "ambiguity":
                    why.append(f"mơ hồ: {info.get('kind')}")
                elif label in ("extra_results", "missing_results"):
                    why.append(f"{'thừa' if label == 'extra_results' else 'thiếu'} {', '.join(info['names'][:4])}"
                               + ("…" if len(info["names"]) > 4 else ""))
                elif label in ("no_plan", "wrong_node"):
                    why.append((info.get("error") or LABEL_TEXT[label])[:90])
                else:
                    why.append(LABEL_TEXT[label])
            rows.append([r["id"], r["split"], r["question"], ", ".join(r["labels"]), "; ".join(why)])
        lines += [_table(["Mã", "Tập", "Câu hỏi", "Nhãn", "Chi tiết"], rows), ""]
    return "\n".join(lines)


def save(report, out_dir, meta=None, name="nlbench"):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / f"{name}.json").write_text(
        json.dumps({"meta": meta or {}, **report}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (out_dir / f"{name}.md").write_text(render_markdown(report, meta) + "\n", encoding="utf-8")
    return out_dir / f"{name}.json", out_dir / f"{name}.md"

