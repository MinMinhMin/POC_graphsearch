"""Đo phần truy hồi của đường LLM mà không gọi LLM: schema linking và bộ chọn ví dụ ViR², trên bộ câu hỏi có đáp án.

  schema recall@K      mọi quan hệ của chuỗi đúng nằm trong K quan hệ xếp đầu
  subschema recall     mọi quan hệ của chuỗi đúng nằm trong lược đồ con đưa cho LLM (--subschema prune)
  full-schema rate     tỉ lệ câu giữ nguyên toàn lược đồ
  example chain@K      có ví dụ nằm trong K ví dụ đầu mang ĐÚNG chuỗi (bỏ chiều ở quan hệ đối xứng)
  gender@K             câu có lọc giới tính: có ví dụ mang đúng tập giới tính
  ms                   thời gian một lần xếp hạng quan hệ + chọn ví dụ
  path@K, auto         bộ xếp hạng đường đi hướng B (tầng 1); thêm tầng 1.5 khi đưa reranker (--rerank)
  rerank_rate          tỉ lệ câu tầng 1.5 thật sự chấm lại. p50/p95 của tầng 1.5 gồm cả tầng 1; điểm đã cache thì không
                       tính được thời gian gọi model (xóa out/cache/rerank.json để đo lạnh)
  categories           path@1 theo trường category của câu hỏi (nếu có)

Thực thể lấy từ đáp án (start_names) nên đo riêng phần truy hồi, không lẫn lỗi tra tên. Không cần Neo4j: ontology neo vào dữ liệu
bằng --edges (edges.jsonl) nếu đưa vào.
"""
import json
import statistics
import time
from collections import Counter
from pathlib import Path

from src.graph import nl, query, ranker, resolve, schema_linker, semantic, vir2

KS = (1, 4, 8)


def grounded_from_edges(ontology, edges_path):
    counts = Counter()
    with Path(edges_path).open(encoding="utf-8") as lines:
        for line in lines:
            if line.strip():
                row = json.loads(line)
                counts[row.get("relation_type") or row.get("relation")] += 1
    return semantic.grounded(ontology, counts)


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


def _percentiles(times):
    ordered = sorted(times)
    if not ordered:
        return {"p50_ms": None, "p95_ms": None}
    return {"p50_ms": round(statistics.median(ordered), 2), "p95_ms": round(ordered[int(0.95 * (len(ordered) - 1))], 2)}


def _count_paths(stats, question, ontology, span, chain, ranked, threshold):
    """Cộng path@K và số câu tự quyết của một lần xếp hạng; trả True nếu đáp án đứng đầu."""
    chains = [list(c.chain) for c in ranked.candidates]
    for k in (1, 3, 6):
        stats[f"path@{k}"] += chain in chains[:k]
    if ranked.margin >= threshold and not ranker._is_unsafe(question, ontology, span, ranked.risks):
        stats["auto_n"] += 1
        stats["auto_ok"] += chain in chains[:1]
    return chain in chains[:1]


def _path_metrics(stats, n):
    auto_n = stats["auto_n"]
    return {**{f"path@{k}": round(stats[f"path@{k}"] / n, 3) for k in (1, 3, 6)},
            "auto_rate": round(auto_n / n, 3),
            "auto_acc": round(stats["auto_ok"] / auto_n, 3) if auto_n else None}


def _rule_index(rows, ontology):
    """Chỉ mục tên tối giản dựng từ start_names của bộ câu hỏi để chạy nl.rule_parse đúng như rank_parse."""
    nodes, seen = [], set()
    for i, q in enumerate(rows):
        chain = nl.canonical_chain(q["chain"], ontology)
        start_types = list(query.position_types(chain, ontology)[0])
        names = q.get("start_names") or []
        ids = q.get("start") or [f"q{i}_{j}" for j in range(len(names))]
        for nid, name in zip(ids, names):
            key = (nid, name)
            if key not in seen and name:
                seen.add(key)
                nodes.append({"node_id": nid, "name": name, "node_type": start_types[0], "aliases": []})
    return resolve.NameIndex({"nodes": nodes, "relationships": []})


def evaluate(questions, ontology, modes=vir2.SELECTOR_MODES, embed=None, reranker=None,
             rerank_margin_threshold=None, rerank_weight=None, use_rules=False):
    """Số liệu truy hồi trên các câu hỏi quan hệ có mọi quan hệ nằm trong ontology."""
    rows = [q for q in questions if q.get("chain") and all(s.lstrip("^") in ontology.relations for s in q["chain"])]
    schema, selectors = Counter(), {m: Counter() for m in modes if m != "fixed"}
    times = {m: [] for m in selectors}
    link_times, rank_times = [], []
    rank_stats, rerank_stats = Counter(), Counter()
    rerank_times, categories = [], {}
    if rerank_margin_threshold is None:
        rerank_margin_threshold = ranker.DEFAULT_RERANK_MARGIN_THRESHOLD
    rule_idx = _rule_index(rows, ontology) if use_rules else None
    selector = vir2.ViR2Selector(embed_fn=embed)
    gendered = sum(1 for q in rows if q.get("node_filters"))
    for q in rows:
        question, span = q["question"], _span(q["question"], q.get("start_names"))
        gold = {s.lstrip("^") for s in q["chain"]}
        started = time.perf_counter()
        linking = schema_linker.link(question, ontology, span, embed=embed)
        link_times.append((time.perf_counter() - started) * 1000)
        order = [name for name, _ in linking.ranked]
        for k in KS:
            schema[f"recall@{k}"] += gold <= set(order[:k])
        schema["subschema"] += gold <= linking.relations
        schema["full"] += linking.full
        schema["size"] += len(linking.relations)
        chain = nl.canonical_chain(q["chain"], ontology)
        genders = {f["value"] for f in q.get("node_filters") or []}
        # Đo bộ xếp hạng đường đi hướng B (không cần Neo4j, không gọi LLM)
        start_types = set(query.position_types(chain, ontology)[0])
        rule_plan = None
        if rule_idx is not None:
            try:
                rule_plan = nl.rule_parse(question, rule_idx, ontology)
            except (nl.ParseError, nl.OutOfScope):
                rule_plan = None
        started = time.perf_counter()
        ranked = ranker.rank_candidates(question, ontology, start_types=start_types, span=span,
                                        rule_plan=rule_plan, linking=linking, embed=embed)
        tier1_ms = (time.perf_counter() - started) * 1000
        rank_times.append(tier1_ms)
        first = _count_paths(rank_stats, question, ontology, span, chain, ranked, ranker.DEFAULT_MARGIN_THRESHOLD)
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
            category["tier15"] += _count_paths(rerank_stats, question, ontology, span, chain, final, threshold)
        for mode in selectors:
            started = time.perf_counter()
            picked = selector.select(question, ontology, span, config=vir2.ViR2Config(mode=mode))
            times[mode].append((time.perf_counter() - started) * 1000)
            chains = [nl.canonical_chain(list(e.chain), ontology) for e in picked]
            selectors[mode]["chain@1"] += chain in chains[:1]
            selectors[mode]["chain@4"] += chain in chains[:4]
            if genders:
                selectors[mode]["gender@4"] += any(genders == {g for _, g in e.genders} for e in picked)
    n = len(rows) or 1
    out = {"n": len(rows), "gendered": gendered, "relations": len(ontology.relations),
           "schema": {**{k: round(schema[k] / n, 3) for k in [*(f"recall@{k}" for k in KS), "subschema", "full"]},
                      "mean_size": round(schema["size"] / n, 1),
                      "p50_ms": round(statistics.median(link_times), 2) if link_times else None},
           "ranker": {**_path_metrics(rank_stats, n), **_percentiles(rank_times)},
           "selectors": {}}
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
    if "ranker_rerank" in report:
        info = report["reranker"]
        lines.append("tầng 1.5 (B + reranker): " + ", ".join(f"{k} {v}" for k, v in report["ranker_rerank"].items()))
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
