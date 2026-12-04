"""Sinh truy vấn multi-hop từ chuỗi quan hệ và chạy kịch bản (TASK_SPLIT.md mục 2.8).

relation_chain: ["works_for", "^subsidiary_of", ...]; "^" là đi ngược chiều, quan hệ đối xứng
đi được cả hai chiều. params có đúng một khóa chỉ node xuất phát: khóa "node_id" thì so đúng node_id,
khóa khác thì so với tên hoặc cách viết khác.

Mỗi vị trí trên đường đi mang nhãn loại node suy từ ontology (giao của loại đích bước trước và loại
nguồn bước sau); chuỗi có vị trí không còn loại nào là chuỗi sai kiểu và bị từ chối.
Kết quả là các node cuối chuỗi (node_id, name), không lặp, không gồm chính node xuất phát. Hai node
khác nhau cùng tên là hai kết quả.

Có hai cách chạy cùng một chuỗi: Cypher trên database, và duyệt thẳng graph.json bằng Python.
Hai kết quả phải trùng nhau; Python là bản đối chiếu độc lập với database.
"""
import statistics
import time
from collections import defaultdict

from src.graph.store import identifier

NODE_ID_PARAM = "node_id"


def parse_chain(chain):
    return [(step.startswith("^"), step.lstrip("^")) for step in chain]


def _step_types(ontology, name, reverse):
    """(loại node ở đầu bước, loại node ở cuối bước) theo chiều đi."""
    relation = ontology.relations[name]
    source, target = set(relation["source"]["types"]), set(relation["target"]["types"])
    if relation.get("symmetric"):
        return source | target, source | target
    return (target, source) if reverse else (source, target)


def position_types(chain, ontology):
    """Loại node hợp lệ ở từng vị trí trên đường đi: len(chain) + 1 tập, đã sắp xếp."""
    steps = parse_chain(chain)
    if not steps:
        raise ValueError("relation_chain rỗng")
    for _, name in steps:
        if name not in ontology.relations:
            raise ValueError(f"quan hệ chưa khai báo trong ontology: {name}")
    types = [_step_types(ontology, steps[0][1], steps[0][0])[0]]
    for i, (reverse, name) in enumerate(steps):
        start, end = _step_types(ontology, name, reverse)
        types[i] = types[i] & start
        if not types[i]:
            raise ValueError(f"chuỗi sai kiểu: trước bước {i + 1} ({chain[i]}) không còn loại node nào hợp lệ")
        types.append(set(end))
    return [sorted(t) for t in types]


def _anchor(params):
    if len(params) != 1:
        raise ValueError("params phải có đúng một khóa (node xuất phát)")
    ((key, value),) = params.items()
    return key, value


def chain_to_cypher(chain, params, ontology):
    key, _ = _anchor(params)
    types = position_types(chain, ontology)

    def node(i, var=""):
        return f"({var}:{'|'.join(identifier(t) for t in types[i])})"

    pattern = node(0, "s")
    for i, (reverse, name) in enumerate(parse_chain(chain)):
        relation = identifier(name)
        end = node(i + 1, "t" if i == len(chain) - 1 else "")
        if ontology.relations[name].get("symmetric"):
            pattern += f"-[:{relation}]-{end}"
        elif reverse:
            pattern += f"<-[:{relation}]-{end}"
        else:
            pattern += f"-[:{relation}]->{end}"
    anchor = identifier(key).strip("`")  # tham số viết $person, không có dấu `
    match_start = (f"s.node_id = ${anchor}" if key == NODE_ID_PARAM
                   else f"(s.name = ${anchor} OR ${anchor} IN s.aliases)")
    return (f"MATCH {pattern}\n"
            f"WHERE {match_start} AND t <> s\n"
            "RETURN DISTINCT t.node_id AS node_id, t.name AS name ORDER BY name, node_id")


def adjacency(graph):
    """Bảng kề: (loại quan hệ, node_id) -> [(chỉ số quan hệ, node bên kia)], cho chiều xuôi và ngược."""
    out, inn = defaultdict(list), defaultdict(list)
    for index, rel in enumerate(graph["relationships"]):
        out[rel["relation_type"], rel["source_id"]].append((index, rel["target_id"]))
        inn[rel["relation_type"], rel["target_id"]].append((index, rel["source_id"]))
    return out, inn


def traverse(graph, chain, params, ontology, index=None):
    """Cùng ngữ nghĩa với Cypher ở trên: mỗi quan hệ chỉ được đi một lần trong một đường.

    Trả [{"node_id", "name"}] sắp theo (name, node_id). index: kết quả adjacency(graph) để dùng lại.
    """
    key, value = _anchor(params)
    types = [set(t) for t in position_types(chain, ontology)]
    nodes = {n["node_id"]: n for n in graph["nodes"]}
    out, inn = index or adjacency(graph)
    starts = [n["node_id"] for n in graph["nodes"]
              if n["node_type"] in types[0]
              and (n["node_id"] == value if key == NODE_ID_PARAM else value == n["name"] or value in n["aliases"])]
    steps = parse_chain(chain)
    found = set()

    def walk(node_id, depth, used):
        if depth == len(steps):
            found.add(node_id)
            return
        reverse, name = steps[depth]
        if ontology.relations[name].get("symmetric"):
            options = out[name, node_id] + inn[name, node_id]
        else:
            options = (inn if reverse else out)[name, node_id]
        for rel_index, end in options:
            if rel_index not in used and nodes[end]["node_type"] in types[depth + 1]:
                walk(end, depth + 1, used | {rel_index})

    for start in starts:
        walk(start, 0, frozenset())
    found -= set(starts)
    return sorted(({"node_id": i, "name": nodes[i]["name"]} for i in found),
                  key=lambda r: (r["name"], r["node_id"]))


def matches_expected(expected, rows):
    """expected khớp rows khi ghép được một-một: mục là node_id thì khớp đúng node đó, còn lại khớp theo tên.

    Hai node trùng tên cần hai mục cùng tên trong expected.
    """
    left = list(rows)
    by_name = []
    for want in expected:
        hit = next((r for r in left if r["node_id"] == want), None)
        if hit is None:
            by_name.append(want)
        else:
            left.remove(hit)
    for want in by_name:
        hit = next((r for r in left if r["name"] == want), None)
        if hit is None:
            return False
        left.remove(hit)
    return not left


def run_scenario(store, scenario, graph, ontology, repeats=5, index=None):
    """Kết quả của một kịch bản supported: Cypher, đáp án Cypher, đáp án Python, đạt hay không, thời gian."""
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
    actual = None if rows is None else sorted(({"node_id": r["node_id"], "name": r["name"]} for r in rows),
                                              key=lambda r: (r["name"], r["node_id"]))
    oracle = traverse(graph, chain, params, ontology, index)
    passed = matches_expected(scenario["expected"], oracle) and (actual is None or actual == oracle)
    return {
        "id": scenario["id"], "hops": len(chain), "cypher": cypher,
        "actual": actual, "oracle": oracle, "expected": sorted(scenario["expected"]),
        "passed": passed, "ms": statistics.median(times) if times else None,
    }


def names(rows):
    return None if rows is None else [r["name"] for r in rows]


def time_by_hops(results):
    by_hops = {}
    for r in results:
        if r["ms"] is not None:
            by_hops.setdefault(r["hops"], []).append(r["ms"])
    return {hops: statistics.median(values) for hops, values in sorted(by_hops.items())}
