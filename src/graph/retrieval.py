"""Đo phần truy hồi của đường LLM mà không gọi LLM: schema linking và bộ chọn ví dụ ViR², trên bộ câu hỏi có đáp án.

  schema recall@K      mọi quan hệ của chuỗi đúng nằm trong K quan hệ xếp đầu
  subschema recall     mọi quan hệ của chuỗi đúng nằm trong lược đồ con đưa cho LLM (--subschema prune)
  full-schema rate     tỉ lệ câu giữ nguyên toàn lược đồ
  example chain@K      có ví dụ nằm trong K ví dụ đầu mang ĐÚNG chuỗi (bỏ chiều ở quan hệ đối xứng)
  gender@K             câu có lọc giới tính: có ví dụ mang đúng tập giới tính
  ms                   thời gian một lần xếp hạng quan hệ + chọn ví dụ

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
    folded = resolve.fold(question.lower())
    for name in names or []:
        position = folded.find(resolve.fold(name.lower()))
        if position >= 0:
            return position, position + len(name)
    return None


def evaluate(questions, ontology, modes=vir2.SELECTOR_MODES, embed=None):
    """Số liệu truy hồi trên các câu hỏi quan hệ có mọi quan hệ nằm trong ontology."""
    rows = [q for q in questions if q.get("chain") and all(s.lstrip("^") in ontology.relations for s in q["chain"])]
    schema, selectors = Counter(), {m: Counter() for m in modes if m != "fixed"}
    times = {m: [] for m in selectors}
    link_times, rank_times = [], []
    rank_stats = Counter()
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
        started = time.perf_counter()
        ranked = ranker.rank_candidates(question, ontology, start_types=start_types, span=span,
                                        linking=linking, embed=embed)
        rank_times.append((time.perf_counter() - started) * 1000)
        cand_chains = [list(c.chain) for c in ranked.candidates]
        rank_stats["path@1"] += chain in cand_chains[:1]
        rank_stats["path@3"] += chain in cand_chains[:3]
        rank_stats["path@6"] += chain in cand_chains[:6]
        if ranked.margin >= ranker.DEFAULT_MARGIN_THRESHOLD and not ranker._has_unsafe_risk(question, span, ranked.risks):
            rank_stats["auto_n"] += 1
            rank_stats["auto_ok"] += chain in cand_chains[:1]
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
    auto_n = rank_stats["auto_n"]
    out = {"n": len(rows), "gendered": gendered, "relations": len(ontology.relations),
           "schema": {**{k: round(schema[k] / n, 3) for k in [*(f"recall@{k}" for k in KS), "subschema", "full"]},
                      "mean_size": round(schema["size"] / n, 1),
                      "p50_ms": round(statistics.median(link_times), 2) if link_times else None},
           "ranker": {
               "path@1": round(rank_stats["path@1"] / n, 3),
               "path@3": round(rank_stats["path@3"] / n, 3),
               "path@6": round(rank_stats["path@6"] / n, 3),
               "auto_rate": round(auto_n / n, 3),
               "auto_acc": round(rank_stats["auto_ok"] / auto_n, 3) if auto_n else None,
               "p50_ms": round(statistics.median(rank_times), 2) if rank_times else None,
           },
           "selectors": {}}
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
    lines += ["", "| selector | chain@1 | chain@4 | gender@4 | p50 ms | p95 ms |", "|---|---|---|---|---|---|"]
    lines += [f"| {m} | {s['chain@1']} | {s['chain@4']} | {s['gender@4']} | {s['p50_ms']} | {s['p95_ms']} |"
              for m, s in report["selectors"].items()]
    return "\n".join(lines)
