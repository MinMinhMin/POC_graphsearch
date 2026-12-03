"""Sinh truy vấn multi-hop từ chuỗi quan hệ và chạy kịch bản (TASK_SPLIT.md mục 2.8).

relation_chain: ["works_for", "^subsidiary_of", ...]; "^" là đi ngược chiều, quan hệ đối xứng
đi được cả hai chiều. params có đúng một khóa: tên (hoặc cách viết khác) của node xuất phát.
Kết quả là tên các node cuối chuỗi, không lặp, không gồm chính node xuất phát.

Có hai cách chạy cùng một chuỗi: Cypher trên database, và duyệt thẳng graph.json bằng Python.
Hai kết quả phải trùng nhau; Python là bản đối chiếu độc lập với database.
"""
import statistics
import time

from src.graph.store import identifier


def parse_chain(chain):
    return [(step.startswith("^"), step.lstrip("^")) for step in chain]


def start_label(chain, ontology):
    """Nhãn node xuất phát nếu loại đầu chuỗi chỉ có một loại node hợp lệ."""
    reverse, name = parse_chain(chain)[0]
    types = ontology.relations[name]["target" if reverse else "source"]["types"]
    return types[0] if len(types) == 1 else None


def chain_to_cypher(chain, params, ontology):
    if len(params) != 1:
        raise ValueError("params phải có đúng một khóa (node xuất phát)")
    (anchor,) = params
    label = start_label(chain, ontology)
    pattern = f"(s:Entity{':' + identifier(label) if label else ''})"
    for i, (reverse, name) in enumerate(parse_chain(chain)):
        relation = identifier(name)
        symmetric = bool(ontology.relations[name].get("symmetric"))
        end = "(t:Entity)" if i == len(chain) - 1 else "(:Entity)"
        if symmetric:
            pattern += f"-[:{relation}]-{end}"
        elif reverse:
            pattern += f"<-[:{relation}]-{end}"
        else:
            pattern += f"-[:{relation}]->{end}"
    return (f"MATCH {pattern}\n"
            f"WHERE (s.name = ${anchor} OR ${anchor} IN s.aliases) AND t <> s\n"
            "RETURN DISTINCT t.name AS name ORDER BY name")


def traverse(graph, chain, params, ontology):
    """Cùng ngữ nghĩa với Cypher ở trên: mỗi quan hệ chỉ được đi một lần trong một đường."""
    (anchor_value,) = params.values()
    names = {n["node_id"]: n["name"] for n in graph["nodes"]}
    starts = [n["node_id"] for n in graph["nodes"] if anchor_value == n["name"] or anchor_value in n["aliases"]]
    label = start_label(chain, ontology)
    if label:
        types = {n["node_id"]: n["node_type"] for n in graph["nodes"]}
        starts = [s for s in starts if types[s] == label]
    steps = parse_chain(chain)
    found = set()

    def walk(node_id, depth, used):
        if depth == len(steps):
            found.add(node_id)
            return
        reverse, name = steps[depth]
        symmetric = bool(ontology.relations[name].get("symmetric"))
        for index, rel in enumerate(graph["relationships"]):
            if rel["relation_type"] != name or index in used:
                continue
            ends = []
            if symmetric:
                ends = [rel["target_id"]] if rel["source_id"] == node_id else []
                ends += [rel["source_id"]] if rel["target_id"] == node_id else []
            elif reverse and rel["target_id"] == node_id:
                ends = [rel["source_id"]]
            elif not reverse and rel["source_id"] == node_id:
                ends = [rel["target_id"]]
            for end in ends:
                walk(end, depth + 1, used | {index})

    for start in starts:
        walk(start, 0, frozenset())
    found -= set(starts)
    return sorted({names[i] for i in found})


def run_scenario(store, scenario, graph, ontology, repeats=5):
    """Kết quả của một kịch bản supported: Cypher, đáp án Cypher, đáp án Python, thời gian."""
    chain, params = scenario["relation_chain"], scenario["params"]
    cypher = scenario.get("query") or chain_to_cypher(chain, params, ontology)
    times, rows = [], None
    try:
        for _ in range(repeats):
            started = time.perf_counter()
            rows = store.query(cypher, params)
            times.append((time.perf_counter() - started) * 1000)
    except NotImplementedError:
        rows = None  # MemoryStore không chạy Cypher: chỉ còn bản đối chiếu bằng Python
    return {
        "id": scenario["id"], "hops": len(chain), "cypher": cypher,
        "actual": None if rows is None else sorted(r["name"] for r in rows),
        "oracle": traverse(graph, chain, params, ontology),
        "expected": sorted(scenario["expected"]),
        "ms": statistics.median(times) if times else None,
    }


def time_by_hops(results):
    by_hops = {}
    for r in results:
        if r["ms"] is not None:
            by_hops.setdefault(r["hops"], []).append(r["ms"])
    return {hops: statistics.median(values) for hops, values in sorted(by_hops.items())}
