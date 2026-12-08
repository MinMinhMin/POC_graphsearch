"""Đo phần truy hồi của đường LLM mà không gọi LLM: schema linking và bộ chọn ví dụ ViR², trên bộ câu hỏi có đáp án.

  schema recall@K      mọi quan hệ của chuỗi đúng nằm trong K quan hệ xếp đầu
  subschema recall     mọi quan hệ của chuỗi đúng nằm trong lược đồ con đưa cho LLM (--subschema prune)
  full-schema rate     tỉ lệ câu giữ nguyên toàn lược đồ
  example chain@K      có ví dụ nằm trong K ví dụ đầu mang ĐÚNG chuỗi (bỏ chiều ở quan hệ đối xứng)
  gender@K             câu có lọc giới tính: có ví dụ mang đúng tập giới tính
  ms                   thời gian một lần xếp hạng quan hệ + chọn ví dụ
  path@K, plan@1, auto bộ xếp hạng đường đi hướng B (tầng 1); plan@1 và plan_auto_acc chấm ĐỦ chuỗi + bộ lọc + giới tính + thuộc tính
  intents              (khi bộ câu hỏi có câu overview/attribute) đo khả năng xếp hạng đúng intent không bỏ qua như trước
  rerank_rate          tỉ lệ câu tầng 1.5 thật sự chấm lại. p50/p95 của tầng 1.5 gồm cả tầng 1; điểm đã cache thì không
                       tính được thời gian gọi model (xóa out/cache/rerank.json để đo lạnh)
  categories           path@1 theo trường category của câu hỏi (nếu có)

start_types KHÔNG lấy từ chuỗi đáp án (tránh lộ đáp án): lấy từ nodes.jsonl (--nodes hoặc cùng thư mục với --edges), từ trường
start_types của câu hỏi nếu có, hoặc suy từ danh từ đứng trước tên trong câu hỏi (head_types); không có thì để None.
"""
import json
import statistics
import time
from collections import Counter
from pathlib import Path

from src.graph import edgefilter, nl, query, ranker, resolve, schema_linker, semantic, vir2

KS = (1, 4, 8)


def grounded_from_edges(ontology, edges_path):
    counts = Counter()
    with Path(edges_path).open(encoding="utf-8") as lines:
        for line in lines:
            if line.strip():
                row = json.loads(line)
                counts[row.get("relation_type") or row.get("relation")] += 1
    return semantic.grounded(ontology, counts)


def load_nodes(nodes_path):
    """Đọc nodes.jsonl thành tra cứu thực tế (theo node_id và theo tên chuẩn hóa) để không lộ start_types từ đáp án."""
    by_id, by_name = {}, {}
    with Path(nodes_path).open(encoding="utf-8") as lines:
        for line in lines:
            if not line.strip():
                continue
            node = json.loads(line)
            nid = node.get("node_id")
            if nid:
                by_id[nid] = node
            for name in (node.get("name"), *(node.get("aliases") or ())):
                if name:
                    key = resolve.fold(str(name).strip().lower())
                    by_name.setdefault(key, []).append(node)
    return {"by_id": by_id, "by_name": by_name}


def _span(question, names):
    hit = ranker.locate_entity(question, names or ())
    if hit is not None:
        return hit
    folded = resolve.fold(question.lower())
    for name in names or []:
        position = folded.find(resolve.fold(name.lower()))
        if position >= 0:
            return position, position + len(name)
    return None


def _start_types_for(q, question, span, node_lookup):
    """Loại node của thực thể xuất phát KHÔNG lấy từ q['chain']: ưu tiên trường start_types, rồi nodes.jsonl, rồi head_types."""
    if q.get("start_types"):
        return set(q["start_types"])
    if q.get("start_type"):
        return {q["start_type"]}
    if node_lookup:
        types = set()
        for nid in q.get("start") or ():
            node = node_lookup["by_id"].get(nid)
            if node and node.get("node_type"):
                types.add(node["node_type"])
        if types:
            return types
        for name in q.get("start_names") or ():
            key = resolve.fold(str(name).strip().lower())
            for node in node_lookup["by_name"].get(key) or ():
                if node.get("node_type"):
                    types.add(node["node_type"])
        if types:
            return types
    if span is not None and span[0] > 0:
        hinted = schema_linker.head_types(question, span[0])
        if hinted:
            return set(hinted)
    return None


def _percentiles(times):
    ordered = sorted(times)
    if not ordered:
        return {"p50_ms": None, "p95_ms": None}
    return {"p50_ms": round(statistics.median(ordered), 2), "p95_ms": round(ordered[int(0.95 * (len(ordered) - 1))], 2)}


def _norm_edge_filters(filters):
    return tuple(sorted((f["step"], f["attribute"], edgefilter.key(f["value"])) for f in (filters or ())))


def _norm_node_filters(node_filters):
    return tuple(sorted((f["step"], f["attribute"], str(f["value"]).strip().lower()) for f in (node_filters or ())))


def _attr_matches(got, gold):
    if not gold:
        return True
    if not got:
        return False
    return got == gold or gold in nl.attribute_names(got) or got in nl.attribute_names(gold)


def _plan_matches(cand, gold_intent, gold_chain, gold_filters, gold_node_filters, gold_attr=None, rule_attr=None):
    if cand.intent != gold_intent:
        return False
    if gold_intent == "overview":
        return not cand.chain
    if gold_intent == "attribute":
        return not cand.chain and _attr_matches(cand.attribute, gold_attr)
    if list(cand.chain) != gold_chain:
        return False
    if _norm_edge_filters(cand.filters) != _norm_edge_filters(gold_filters):
        return False
    if _norm_node_filters(cand.node_filters) != _norm_node_filters(gold_node_filters):
        return False
    if gold_attr and not _attr_matches(cand.attribute or rule_attr, gold_attr):
        return False
    return True


def _count_paths(stats, question, ontology, span, chain, ranked, threshold,
                 gold_filters=(), gold_node_filters=(), gold_attr=None, rule_attr=None):
    """Cộng path@K, plan@1 (chấm đủ chuỗi + lọc + giới tính + thuộc tính) và số câu tự quyết; trả True nếu chuỗi đứng đầu."""
    chains = [list(c.chain) for c in ranked.candidates if c.intent == "relation"]
    for k in (1, 3, 6):
        stats[f"path@{k}"] += chain in chains[:k]
    top1 = ranked.best
    plan_ok = bool(top1 and _plan_matches(top1, "relation", chain, gold_filters, gold_node_filters, gold_attr, rule_attr))
    stats["plan@1"] += plan_ok
    if ranked.margin >= threshold and not ranker._is_unsafe(question, ontology, span, ranked.risks):
        stats["auto_n"] += 1
        stats["auto_ok"] += bool(top1 and top1.intent == "relation" and list(top1.chain) == chain)
        stats["plan_auto_ok"] += plan_ok
    return bool(top1 and top1.intent == "relation" and list(top1.chain) == chain)


def _count_intent(stats, question, ontology, span, gold_intent, gold_attr, ranked, threshold):
    top1 = ranked.best
    ok = bool(top1 and _plan_matches(top1, gold_intent, [], (), (), gold_attr))
    stats["n"] += 1
    stats["intent@1"] += ok
    if ranked.margin >= threshold and not ranker._is_unsafe(question, ontology, span, ranked.risks):
        stats["auto_n"] += 1
        stats["auto_ok"] += ok
    return ok


def _path_metrics(stats, n):
    auto_n = stats["auto_n"]
    return {**{f"path@{k}": round(stats[f"path@{k}"] / n, 3) for k in (1, 3, 6)},
            "plan@1": round(stats["plan@1"] / n, 3),
            "auto_rate": round(auto_n / n, 3),
            "auto_acc": round(stats["auto_ok"] / auto_n, 3) if auto_n else None,
            "plan_auto_acc": round(stats["plan_auto_ok"] / auto_n, 3) if auto_n else None}


def _intent_metrics(stats):
    n = stats["n"] or 1
    auto_n = stats["auto_n"]
    return {"n": stats["n"],
            "intent@1": round(stats["intent@1"] / n, 3),
            "auto_rate": round(auto_n / n, 3),
            "auto_acc": round(stats["auto_ok"] / auto_n, 3) if auto_n else None}


def _rule_index(rows, ontology, node_lookup=None):
    """Chỉ mục tên dựng từ nodes.jsonl (nếu có) hoặc start_names, KHÔNG suy node_type từ chuỗi đáp án."""
    nodes, seen = [], set()
    need_gender = any(q.get("node_filters") for q in rows)
    default_type = "Person" if "Person" in ontology.node_types else sorted(ontology.node_types)[0]
    for i, q in enumerate(rows):
        question = q["question"]
        names = q.get("start_names") or []
        ids = q.get("start") or [f"q{i}_{j}" for j in range(len(names))]
        span = _span(question, names)
        inferred = _start_types_for(q, question, span, node_lookup)
        for nid, name in zip(ids, names):
            if not name:
                continue
            real = node_lookup["by_id"].get(nid) if node_lookup else None
            if real is None and node_lookup:
                hits = node_lookup["by_name"].get(resolve.fold(str(name).strip().lower())) or []
                real = hits[0] if hits else None
            if real is not None:
                key = (real["node_id"], real.get("name") or name)
                if key not in seen:
                    seen.add(key)
                    nodes.append(real)
                continue
            ntype = sorted(inferred)[0] if inferred else default_type
            key = (nid, name)
            if key not in seen:
                seen.add(key)
                attrs = {"gender": "nam"} if (need_gender and ntype == "Person") else {}
                nodes.append({"node_id": nid, "name": name, "node_type": ntype, "aliases": [], "attributes": attrs})
    if need_gender and not any((n.get("attributes") or {}).get("gender") for n in nodes):
        nodes.append({"node_id": "__gender_marker__", "name": "__gender_marker__", "node_type": default_type,
                      "aliases": [], "attributes": {"gender": "nam"}})
    return resolve.NameIndex({"nodes": nodes, "relationships": []})


def evaluate(questions, ontology, modes=vir2.SELECTOR_MODES, embed=None, reranker=None,
             rerank_margin_threshold=None, rerank_weight=None, use_rules=False, nodes_path=None):
    """Số liệu truy hồi trên các câu hỏi quan hệ (và câu overview/attribute nếu có).

    start_types không lấy từ chuỗi đáp án: đọc từ nodes_path (nodes.jsonl) nếu có, từ trường start_types của câu hỏi,
    hoặc từ head_types của câu hỏi; không rõ thì để None.
    """
    rows = [q for q in questions if q.get("chain") and all(s.lstrip("^") in ontology.relations for s in q["chain"])]
    intent_rows = [q for q in questions if not q.get("chain") and q.get("kind") in ("overview", "attribute")]
    node_lookup = load_nodes(nodes_path) if nodes_path else None
    schema, selectors = Counter(), {m: Counter() for m in modes if m != "fixed"}
    times = {m: [] for m in selectors}
    link_times, rank_times = [], []
    rank_stats, rerank_stats = Counter(), Counter()
    intent_stats, intent_rerank_stats = Counter(), Counter()
    rerank_times, categories = [], {}
    if rerank_margin_threshold is None:
        rerank_margin_threshold = ranker.DEFAULT_RERANK_MARGIN_THRESHOLD
    rule_idx = _rule_index([*rows, *intent_rows], ontology, node_lookup) if use_rules else None
    selector = vir2.ViR2Selector(embed_fn=embed)
    gendered = sum(1 for q in rows if q.get("node_filters"))
    for q in rows:
        question, span = q["question"], _span(q["question"], q.get("start_names"))
        gold = {s.lstrip("^") for s in q["chain"]}
        start_types = _start_types_for(q, question, span, node_lookup)
        started = time.perf_counter()
        linking = schema_linker.link(question, ontology, span, start_types, embed=embed)
        link_times.append((time.perf_counter() - started) * 1000)
        order = [name for name, _ in linking.ranked]
        for k in KS:
            schema[f"recall@{k}"] += gold <= set(order[:k])
        schema["subschema"] += gold <= linking.relations
        schema["full"] += linking.full
        schema["size"] += len(linking.relations)
        chain = nl.canonical_chain(q["chain"], ontology)
        gold_filters = q.get("filters") or ()
        gold_node_filters = q.get("node_filters") or ()
        gold_attr = q.get("attribute")
        genders = {f["value"] for f in gold_node_filters}
        rule_plan = None
        if rule_idx is not None:
            try:
                rule_plan = nl.rule_parse(question, rule_idx, ontology)
            except (nl.ParseError, nl.OutOfScope):
                rule_plan = None
        rule_attr = rule_plan.attribute if (rule_plan is not None and rule_plan.intent == "relation") else None
        started = time.perf_counter()
        ranked = ranker.rank_candidates(question, ontology, start_types=start_types, span=span,
                                        rule_plan=rule_plan, linking=linking, embed=embed)
        tier1_ms = (time.perf_counter() - started) * 1000
        rank_times.append(tier1_ms)
        first = _count_paths(rank_stats, question, ontology, span, chain, ranked, ranker.DEFAULT_MARGIN_THRESHOLD,
                             gold_filters, gold_node_filters, gold_attr, rule_attr)
        category = categories.setdefault(q["category"], Counter()) if q.get("category") else Counter()
        category["n"] += 1
        category["tier1"] += first
        if reranker is not None:
            names = [question[span[0]:span[1]]] if span else []
            started = time.perf_counter()
            final = ranker.rerank_if_needed(question, ontology, ranked, span, reranker, entity_names=names,
                                            rerank_weight=rerank_weight)
            rerank_times.append(tier1_ms + (time.perf_counter() - started) * 1000)
            rerank_stats["reranked"] += final.reranked
            threshold = rerank_margin_threshold if final.reranked else ranker.DEFAULT_MARGIN_THRESHOLD
            category["tier15"] += _count_paths(rerank_stats, question, ontology, span, chain, final, threshold,
                                               gold_filters, gold_node_filters, gold_attr, rule_attr)
        for mode in selectors:
            started = time.perf_counter()
            picked = selector.select(question, ontology, span, config=vir2.ViR2Config(mode=mode))
            times[mode].append((time.perf_counter() - started) * 1000)
            chains = [nl.canonical_chain(list(e.chain), ontology) for e in picked]
            selectors[mode]["chain@1"] += chain in chains[:1]
            selectors[mode]["chain@4"] += chain in chains[:4]
            if genders:
                selectors[mode]["gender@4"] += any(genders == {g for _, g in e.genders} for e in picked)

    for q in intent_rows:
        question, span = q["question"], _span(q["question"], q.get("start_names"))
        start_types = _start_types_for(q, question, span, node_lookup)
        rule_plan = None
        if rule_idx is not None:
            try:
                rule_plan = nl.rule_parse(question, rule_idx, ontology)
            except (nl.ParseError, nl.OutOfScope):
                rule_plan = None
        ranked = ranker.rank_candidates(question, ontology, start_types=start_types, span=span,
                                        rule_plan=rule_plan, embed=embed)
        _count_intent(intent_stats, question, ontology, span, q["kind"], q.get("attribute"),
                      ranked, ranker.DEFAULT_MARGIN_THRESHOLD)
        if reranker is not None:
            names = [question[span[0]:span[1]]] if span else []
            final = ranker.rerank_if_needed(question, ontology, ranked, span, reranker, entity_names=names,
                                            rerank_weight=rerank_weight)
            threshold = rerank_margin_threshold if final.reranked else ranker.DEFAULT_MARGIN_THRESHOLD
            _count_intent(intent_rerank_stats, question, ontology, span, q["kind"], q.get("attribute"),
                          final, threshold)

    n = len(rows) or 1
    out = {"n": len(rows), "gendered": gendered, "relations": len(ontology.relations),
           "schema": {**{k: round(schema[k] / n, 3) for k in [*(f"recall@{k}" for k in KS), "subschema", "full"]},
                      "mean_size": round(schema["size"] / n, 1),
                      "p50_ms": round(statistics.median(link_times), 2) if link_times else None},
           "ranker": {**_path_metrics(rank_stats, n), **_percentiles(rank_times)},
           "selectors": {}}
    if intent_rows:
        out["intents"] = _intent_metrics(intent_stats)
        if reranker is not None:
            out["intents_rerank"] = _intent_metrics(intent_rerank_stats)
    if reranker is not None:
        out["ranker_rerank"] = {**_path_metrics(rerank_stats, n), "rerank_rate": round(rerank_stats["reranked"] / n, 3),
                                **_percentiles(rerank_times)}
        out["reranker"] = {"model": getattr(reranker, "model", None), "calls": getattr(reranker, "calls", None),
                           "failed": bool(getattr(reranker, "failed", False)), "margin": rerank_margin_threshold}
    if categories:
        out["categories"] = {
            name: {"n": c["n"], "path@1": round(c["tier1"] / c["n"], 3),
                   **({"path@1_rerank": round(c["tier15"] / c["n"], 3)} if reranker is not None else {})}
            for name, c in sorted(categories.items())}
    for mode, counts in selectors.items():
        ordered = sorted(times[mode])
        out["selectors"][mode] = {
            "chain@1": round(counts["chain@1"] / n, 3), "chain@4": round(counts["chain@4"] / n, 3),
            "gender@4": round(counts["gender@4"] / gendered, 3) if gendered else None,
            "p50_ms": round(statistics.median(ordered), 2) if ordered else None,
            "p95_ms": round(ordered[int(0.95 * (len(ordered) - 1))], 2) if ordered else None}
    return out


def render(report):
    schema = report["schema"]
    lines = [f"{report['n']} câu quan hệ ({report['gendered']} câu có lọc giới tính), {report['relations']} quan hệ",
             "schema linking: " + ", ".join(f"{k} {v}" for k, v in schema.items())]
    if "ranker" in report:
        lines.append("path ranker (hướng B): " + ", ".join(f"{k} {v}" for k, v in report["ranker"].items()))
    if "intents" in report:
        lines.append("intents (overview/attribute): " + ", ".join(f"{k} {v}" for k, v in report["intents"].items()))
    if "ranker_rerank" in report:
        info = report["reranker"]
        lines.append("tầng 1.5 (B + reranker): " + ", ".join(f"{k} {v}" for k, v in report["ranker_rerank"].items()))
        if "intents_rerank" in report:
            lines.append("intents (tầng 1.5): " + ", ".join(f"{k} {v}" for k, v in report["intents_rerank"].items()))
        lines.append(f"reranker: model {info['model']}, {info['calls']} lượt gọi (còn lại lấy từ cache), "
                     f"ngưỡng biên {info['margin']}")
        if info["failed"]:
            lines.append("CẢNH BÁO: reranker lỗi giữa chừng, số liệu tầng 1.5 không dùng được")
    if "categories" in report:
        both = "ranker_rerank" in report
        lines += ["", "| category | n | path@1 |" + (" path@1 + rerank |" if both else ""),
                  "|---|---|---|" + ("---|" if both else "")]
        lines += [f"| {name} | {c['n']} | {c['path@1']} |" + (f" {c['path@1_rerank']} |" if both else "")
                  for name, c in report["categories"].items()]
    lines += ["", "| selector | chain@1 | chain@4 | gender@4 | p50 ms | p95 ms |", "|---|---|---|---|---|---|"]
    lines += [f"| {m} | {s['chain@1']} | {s['chain@4']} | {s['gender@4']} | {s['p50_ms']} | {s['p95_ms']} |"
              for m, s in report["selectors"].items()]
    return "\n".join(lines)
