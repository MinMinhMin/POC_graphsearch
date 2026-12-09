"""Sinh truy vấn multi-hop từ chuỗi quan hệ và chạy kịch bản (docs/contract.md mục 2.8).

relation_chain: ["works_for", "^subsidiary_of", ...]; "^" là đi ngược chiều, quan hệ đối xứng
đi được cả hai chiều. params có đúng một khóa chỉ node xuất phát: khóa "node_id" thì so đúng node_id,
khóa khác thì so với tên hoặc cách viết khác.

Mỗi vị trí trên đường đi mang nhãn loại node suy từ ontology (giao của loại đích bước trước và loại
nguồn bước sau); chuỗi có vị trí không còn loại nào là chuỗi sai kiểu và bị từ chối.
Kết quả là các node cuối chuỗi (node_id, name), không lặp, không gồm chính node xuất phát. Hai node
khác nhau cùng tên là hai kết quả.

Một đường không đi hai lần qua cùng một bộ (loại quan hệ, nguồn, đích). Dữ liệu có thể có nhiều cạnh song song
giữa hai node (khác start_date hoặc role, là các quan hệ riêng theo contract); Cypher chỉ cấm đi lại đúng một cạnh,
nên nếu không có quy tắc này thì đi ra bằng cạnh này rồi quay về bằng cạnh song song, và trả về chính node vừa đi qua.

Bộ lọc theo thuộc tính của cạnh (chức vụ, thành tích, vị trí: xem edgefilter.py) gắn vào một bước của chuỗi:
filters = [{"step": 0, "attribute": "role", "value": "chủ tịch"}]. Cypher đặt điều kiện lên relationships(p)[step], giá trị lọc
là tham số ($role_0), và trả thêm các giá trị thật có trên cạnh để người dùng thấy vì sao một node được chọn.

Bộ lọc theo thuộc tính của NODE (giới tính: "mẹ của X" là ^parent_of kèm gender = nữ ở node cuối bước) gắn vào node đạt tới sau một bước:
node_filters = [{"step": 0, "attribute": "gender", "value": "nữ"}]. Node không có thuộc tính đó thì không khớp (không đoán).
Ngưỡng độ tin cậy min_confidence: mọi cạnh trên đường đi phải có max_confidence từ ngưỡng trở lên (cạnh không ghi độ tin cậy tính là 1).

Có hai cách chạy cùng một chuỗi: Cypher trên database, và duyệt thẳng graph.json bằng Python.
Hai kết quả phải trùng nhau; Python là bản đối chiếu độc lập với database.
"""
import math
import re
import statistics
import time
from collections import defaultdict

from src.graph import edgefilter, profile, semantic
from src.graph.store import identifier

NODE_ID_PARAM = "node_id"


def parse_chain(chain):
    return [(step.startswith("^"), step.lstrip("^")) for step in chain]


def _step_types(ontology, name, reverse):
    """(loại node ở đầu bước, loại node ở cuối bước) theo chiều đi."""
    relation = ontology.relations[name]
    source, target = set(relation["source"]["types"]), set(relation["target"]["types"])
    if semantic.is_symmetric(name, ontology):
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


# Chuỗi ký tự trong câu Cypher (giữ nguyên) hoặc $tham_số (thay bằng giá trị). Chuỗi đứng trước nên "$x" trong chuỗi không bị thay.
_LITERAL_OR_PARAM = re.compile(r"""('(?:[^'\\]|\\.)*'|"(?:[^"\\]|\\.)*")|\$(`[^`]+`|[A-Za-z_][A-Za-z0-9_]*)""", re.S)
_ESCAPES = {"\\": "\\\\", "'": "\\'", "\n": "\\n", "\r": "\\r", "\t": "\\t"}


def cypher_literal(value):
    """Giá trị Python viết thành literal Cypher: chuỗi trong nháy đơn có thoát, số, true/false/null, danh sách, map."""
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, int):
        return str(value)
    if isinstance(value, float):
        if not math.isfinite(value):
            raise ValueError(f"không viết được {value!r} thành literal Cypher")
        return repr(value)
    if isinstance(value, str):
        body = "".join(_ESCAPES.get(c) or (f"\\u{ord(c):04x}" if ord(c) < 32 else c) for c in value)
        return f"'{body}'"
    if isinstance(value, (list, tuple)):
        return "[" + ", ".join(cypher_literal(v) for v in value) + "]"
    if isinstance(value, dict):
        return "{" + ", ".join(f"{identifier(k)}: {cypher_literal(v)}" for k, v in value.items()) + "}"
    raise TypeError(f"không viết được kiểu {type(value).__name__} thành literal Cypher")


def inline_params(cypher, params):
    """Câu Cypher đã điền sẵn giá trị: mọi $tham_số thay bằng literal, để dán thẳng vào Neo4j Browser mà không cần :param.

    Chỉ dùng để HIỂN THỊ và kiểm tra bằng mắt. Khi chạy, ứng dụng vẫn gửi câu có tham số cho driver (không nối chuỗi vào
    câu truy vấn), nên giá trị lạ trong tên thực thể không thể đổi nghĩa câu. Tham số thiếu thì báo lỗi, không để nguyên $x.
    """
    def fill(match):
        if match.group(1) is not None:
            return match.group(1)
        key = match.group(2).strip("`")
        if key not in params:
            raise KeyError(f"câu Cypher dùng ${key} nhưng params không có khóa này")
        return cypher_literal(params[key])

    return _LITERAL_OR_PARAM.sub(fill, cypher)


def _anchor(params):
    if len(params) != 1:
        raise ValueError("params phải có đúng một khóa (node xuất phát)")
    ((key, value),) = params.items()
    return key, value


def chain_pattern(chain, ontology):
    """Mẫu MATCH của chuỗi: node đầu là s, node cuối là t, mỗi vị trí mang nhãn loại theo ontology."""
    types = position_types(chain, ontology)

    def node(i, var=""):
        return f"({var}:{'|'.join(identifier(t) for t in types[i])})"

    pattern = node(0, "s")
    for i, (reverse, name) in enumerate(parse_chain(chain)):
        relation = identifier(name)
        end = node(i + 1, "t" if i == len(chain) - 1 else "")
        if semantic.is_symmetric(name, ontology):  # đối xứng, hoặc hỏi cả hai chiều (semantic layer)
            pattern += f"-[:{relation}]-{end}"
        elif reverse:
            pattern += f"<-[:{relation}]-{end}"
        else:
            pattern += f"-[:{relation}]->{end}"
    return pattern


def distinct_conditions(chain, ontology):
    """Điều kiện WHERE (trên đường p): hai bước cùng quan hệ không được đi qua cùng một cặp node.

    Chỉ cần xét cặp bước cùng tên quan hệ; quan hệ đối xứng coi (a, b) và (b, a) là một.
    """
    steps = parse_chain(chain)
    conditions = []
    for j in range(len(steps)):
        for i in range(j):
            if steps[i][1] != steps[j][1]:
                continue
            symmetric = semantic.is_symmetric(steps[j][1], ontology)
            # Hai đầu chuỗi đi ngược chiều nhau trên cùng quan hệ: trùng bộ ba chỉ khi t = s, đã loại bởi t <> s.
            if not symmetric and (i, j) == (0, len(steps) - 1) and steps[i][0] != steps[j][0]:
                continue
            a, b = f"relationships(p)[{i}]", f"relationships(p)[{j}]"
            same = f"startNode({a}) = startNode({b}) AND endNode({a}) = endNode({b})"
            if symmetric:
                same = f"({same}) OR (startNode({a}) = endNode({b}) AND endNode({a}) = startNode({b}))"
            conditions.append(f"NOT ({same})")
    return conditions


def check_filters(chain, filters, ontology):
    """Lỗi (chuỗi) nếu bộ lọc không áp được vào chuỗi, None nếu dùng được."""
    steps = parse_chain(chain)
    seen = set()
    for f in filters or []:
        step, attribute, value = f.get("step"), f.get("attribute"), f.get("value")
        if isinstance(step, bool) or not isinstance(step, int) or not 0 <= step < len(steps):
            return f"bộ lọc nhắm vào bước {step!r} nhưng chuỗi chỉ có {len(steps)} bước"
        if attribute not in edgefilter.FILTER_ATTRIBUTES:
            return f"không lọc được theo thuộc tính {attribute!r}; lọc được: {', '.join(edgefilter.FILTER_ATTRIBUTES)}"
        name = steps[step][1]
        if attribute not in edgefilter.relation_attributes(name, ontology):
            return f"quan hệ {name} (bước {step + 1}) không có thuộc tính {attribute} để lọc"
        if not edgefilter.key(value):
            return f"giá trị lọc {attribute} rỗng"
        if (step, attribute) in seen:
            return f"bước {step + 1} bị lọc {attribute} hai lần"
        seen.add((step, attribute))
    return None


def default_filter_step(chain, attribute, ontology):
    """Bước cuối của chuỗi mà quan hệ có thuộc tính lọc `attribute` (None nếu không có bước nào)."""
    found = [i for i, (_, name) in enumerate(parse_chain(chain)) if attribute in edgefilter.relation_attributes(name, ontology)]
    return found[-1] if found else None


def filter_params(filters):
    """Tham số của các bộ lọc: {"role_0": "chu tich"} (khóa đã chuẩn hóa, so với key_role trên cạnh)."""
    return {f"{f['attribute']}_{f['step']}": edgefilter.key(f["value"]) for f in filters or []}


def filter_conditions(filters):
    """Điều kiện WHERE (trên đường p) cho từng bộ lọc: khớp nguyên giá trị hoặc khớp theo từ đầu."""
    conditions = []
    for f in filters or []:
        column = f"relationships(p)[{f['step']}].{edgefilter.prop(f['attribute'])}"
        param = f"${f['attribute']}_{f['step']}"
        conditions.append(f"({column} = {param} OR {column} STARTS WITH ({param} + ' '))")
    return conditions


def filter_value_columns(filters):
    """Phần RETURN và WITH để trả các giá trị thật của thuộc tính lọc trên cạnh đã chọn."""
    return [(f"{f['attribute']}_{f['step']}_values",
             f"collect(DISTINCT relationships(p)[{f['step']}].attr_{f['attribute']})") for f in filters or []]


NODE_FILTER_ATTRIBUTES = {"gender": "giới tính"}
NODE_FILTER_VALUES = {"gender": ("nam", "nữ")}


def check_node_filters(chain, node_filters):
    """Lỗi (chuỗi) nếu bộ lọc node không áp được vào chuỗi, None nếu dùng được."""
    seen = set()
    for f in node_filters or []:
        step, attribute, value = f.get("step"), f.get("attribute"), f.get("value")
        if isinstance(step, bool) or not isinstance(step, int) or not 0 <= step < len(chain):
            return f"bộ lọc node nhắm vào bước {step!r} nhưng chuỗi chỉ có {len(chain)} bước"
        if attribute not in NODE_FILTER_ATTRIBUTES:
            return f"không lọc node theo {attribute!r}; lọc được: {', '.join(NODE_FILTER_ATTRIBUTES)}"
        if value not in NODE_FILTER_VALUES[attribute]:
            return f"giá trị {attribute} phải là một trong {', '.join(NODE_FILTER_VALUES[attribute])}, không phải {value!r}"
        if (step, attribute) in seen:
            return f"bước {step + 1} bị lọc {attribute} hai lần"
        seen.add((step, attribute))
    return None


def node_filter_params(node_filters):
    """Tham số của bộ lọc node: {"gender_0": "nữ"}."""
    return {f"{f['attribute']}_{f['step']}": f["value"] for f in node_filters or []}


def node_filter_conditions(node_filters):
    """Điều kiện WHERE (trên đường p): node đạt tới sau bước `step` là nodes(p)[step + 1]."""
    return [f"nodes(p)[{f['step'] + 1}].{f['attribute']} = ${f['attribute']}_{f['step']}" for f in node_filters or []]


def confidence_condition():
    """Mọi cạnh trên đường đi đủ độ tin cậy; tham số $min_confidence."""
    return "ALL(r IN relationships(p) WHERE coalesce(r.max_confidence, 1.0) >= $min_confidence)"


def confidence_params(min_confidence):
    return {"min_confidence": float(min_confidence)} if min_confidence else {}


# Độ tin cậy của một kết quả = tốt nhất trong các đường tới nó, mỗi đường lấy cạnh yếu nhất.
CONFIDENCE_COLUMN = ("max(reduce(c = 1.0, r IN relationships(p) | "
                     "CASE WHEN coalesce(r.max_confidence, 1.0) < c THEN coalesce(r.max_confidence, 1.0) ELSE c END))")


def _where(key, chain, ontology, filters=None, node_filters=None, min_confidence=0):
    return " AND ".join([_start_condition(key), "t <> s", *distinct_conditions(chain, ontology),
                         *filter_conditions(filters), *node_filter_conditions(node_filters),
                         *([confidence_condition()] if min_confidence else [])])


def _start_condition(key):
    anchor = identifier(key).strip("`")  # tham số viết $person, không có dấu `
    return (f"s.node_id = ${anchor}" if key == NODE_ID_PARAM
            else f"(s.name = ${anchor} OR ${anchor} IN s.aliases)")


def _match(chain, ontology, with_path, filters=None, node_filters=None, min_confidence=0):
    """'MATCH ' + mẫu; gắn đường p khi cần (để trả về đường đi, hoặc để điều kiện trên p)."""
    path = "p = " if (with_path or distinct_conditions(chain, ontology) or filters or node_filters
                      or min_confidence) else ""
    return f"MATCH {path}{chain_pattern(chain, ontology)}"


def chain_to_cypher(chain, params, ontology, filters=None, node_filters=None, min_confidence=0):
    error = check_filters(chain, filters, ontology) or check_node_filters(chain, node_filters)
    if error:
        raise ValueError(error)
    key, _ = _anchor(params)
    return (f"{_match(chain, ontology, False, filters, node_filters, min_confidence)}\n"
            f"WHERE {_where(key, chain, ontology, filters, node_filters, min_confidence)}\n"
            "RETURN DISTINCT t.node_id AS node_id, t.name AS name ORDER BY name, node_id")


def chain_to_path_cypher(chain, params, ontology, filters=None, with_attributes=False, node_filters=None, min_confidence=0):
    """Cùng đường đi với chain_to_cypher, nhưng trả thêm số đường dẫn tới mỗi kết quả và vài đường để vẽ.

    with_attributes: thêm cột attributes_json của node kết quả, cho câu hỏi hiển thị thuộc tính của chúng ("tuổi của chủ tịch X").

    Tham số thêm: $limit (số kết quả), $paths (số đường giữ lại cho mỗi kết quả), $<thuộc tính>_<bước> cho mỗi bộ lọc
    (filter_params, node_filter_params), $min_confidence (confidence_params). Có bộ lọc thì mỗi dòng có thêm cột <thuộc tính>_<bước>_values: giá trị thật trên cạnh đã chọn.
    """
    error = check_filters(chain, filters, ontology) or check_node_filters(chain, node_filters)
    if error:
        raise ValueError(error)
    key, _ = _anchor(params)
    columns = filter_value_columns(filters)
    return (f"{_match(chain, ontology, True, filters, node_filters, min_confidence)}\n"
            f"WHERE {_where(key, chain, ontology, filters, node_filters, min_confidence)}\n"
            f"WITH t, collect(p) AS ps, {CONFIDENCE_COLUMN} AS confidence"
            f"{''.join(f', {expr} AS {alias}' for alias, expr in columns)}\n"
            "RETURN t.node_id AS node_id, t.name AS name, t.node_type AS node_type,\n"
            f"       size(ps) AS support, confidence, ps[..$paths] AS paths{''.join(f', {alias}' for alias, _ in columns)}"
            f"{', coalesce(t.profile_json, t.attributes_json) AS attributes_json' if with_attributes else ''}\n"
            "ORDER BY name, node_id\n"
            "LIMIT $limit")


def chain_to_count_cypher(chain, params, ontology, filters=None, node_filters=None, min_confidence=0):
    """Đếm kết quả theo từng lớp ẩn: n_all (không ngưỡng, không lọc node), n_conf (qua ngưỡng), n_kept (qua cả lọc node),
    n_unknown (qua ngưỡng, bị lọc node loại vì node chưa có thuộc tính: giới tính chưa rõ). Cùng tham số với chain_to_path_cypher."""
    error = check_filters(chain, filters, ontology) or check_node_filters(chain, node_filters)
    if error:
        raise ValueError(error)
    key, _ = _anchor(params)
    where = " AND ".join([_start_condition(key), "t <> s", *distinct_conditions(chain, ontology), *filter_conditions(filters)])
    node_ok = " AND ".join(node_filter_conditions(node_filters)) or "true"
    unknown = " OR ".join(f"nodes(p)[{f['step'] + 1}].{f['attribute']} IS NULL" for f in node_filters or []) or "false"
    conf_ok = confidence_condition() if min_confidence else "true"
    # node chưa có thuộc tính thì phép so sánh cho null, không phải false: coalesce, không thì NOT null vẫn là null và "chưa rõ" không được đếm
    return (f"MATCH p = {chain_pattern(chain, ontology)}\n"
            f"WHERE {where}\n"
            f"WITH t, ({conf_ok}) AS conf_ok, coalesce({node_ok}, false) AS node_ok, ({unknown}) AS unknown\n"
            "RETURN count(DISTINCT t) AS n_all,\n"
            "       count(DISTINCT CASE WHEN conf_ok THEN t END) AS n_conf,\n"
            "       count(DISTINCT CASE WHEN conf_ok AND node_ok THEN t END) AS n_kept,\n"
            "       count(DISTINCT CASE WHEN conf_ok AND NOT node_ok AND unknown THEN t END) AS n_unknown")


def adjacency(graph):
    """Bảng kề: (loại quan hệ, node_id) -> [(chỉ số quan hệ, node bên kia)], cho chiều xuôi và ngược."""
    out, inn = defaultdict(list), defaultdict(list)
    for index, rel in enumerate(graph["relationships"]):
        out[rel["relation_type"], rel["source_id"]].append((index, rel["target_id"]))
        inn[rel["relation_type"], rel["target_id"]].append((index, rel["source_id"]))
    return out, inn


def traverse(graph, chain, params, ontology, index=None, filters=None, node_filters=None, min_confidence=0):
    """Cùng ngữ nghĩa với Cypher ở trên: một đường không đi hai lần qua cùng một bộ (loại, nguồn, đích).

    Trả [{"node_id", "name"}] sắp theo (name, node_id). index: kết quả adjacency(graph) để dùng lại. filters: như Cypher,
    cạnh ở bước bị lọc phải khớp; hai cạnh song song giữa cùng hai node thì chỉ cần một cạnh khớp.
    """
    error = check_filters(chain, filters, ontology) or check_node_filters(chain, node_filters)
    if error:
        raise ValueError(error)
    wanted = {f["step"]: (f["attribute"], edgefilter.key(f["value"])) for f in filters or []}
    wanted_node = {f["step"]: (f["attribute"], f["value"]) for f in node_filters or []}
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
        if semantic.is_symmetric(name, ontology):
            options = out[name, node_id] + inn[name, node_id]
        else:
            options = (inn if reverse else out)[name, node_id]
        for edge, end in options:
            if depth in wanted and not edgefilter.edge_matches(graph["relationships"][edge]["attributes"], *wanted[depth]):
                continue
            if ontology.relations[name].get("symmetric"):  # danh tính cạnh theo cách lưu (ontology), không theo cách hỏi
                ident = (name, *sorted((node_id, end)))
            else:
                ident = (name, end, node_id) if reverse else (name, node_id, end)
            if min_confidence and max((p["confidence"] for p in graph["relationships"][edge]["provenance"]),
                                      default=1.0) < min_confidence:
                continue
            if depth in wanted_node and profile.view(nodes[end]["attributes"]).get(wanted_node[depth][0]) != wanted_node[depth][1]:
                continue
            if ident not in used and nodes[end]["node_type"] in types[depth + 1]:
                walk(end, depth + 1, used | {ident})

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
