"""Trả lời câu hỏi trên Neo4j: phân tích câu (nl), tìm node xuất phát, sinh Cypher, chạy, gom đường đi để vẽ.

Mọi bước tra cứu và truy vấn chạy trên database qua Neo4jStore (chỉ đọc); graph không được nạp vào bộ nhớ.
Kết quả là dict thuần (JSON được) để CLI in ra và giao diện Streamlit hiển thị.
"""
import datetime
import json
import re

from src.graph import edgefilter, latency, nl, query, resolve
from src.graph.store import identifier

DEFAULT_LIMIT = 50
DEFAULT_PATHS = 5

NEIGHBOURHOOD_CYPHER = (
    "MATCH p = (s:Entity {node_id: $node_id})-[r]-(o:Entity)\n"
    "RETURN o.node_id AS node_id, o.name AS name, o.node_type AS node_type,\n"
    "       type(r) AS relation, startNode(r) = s AS outgoing, [p] AS paths\n"
    "ORDER BY relation, name\n"
    "LIMIT $limit")


class StaleDatabase(RuntimeError):
    """Database nạp bằng bản cũ: cạnh có chức vụ, vị trí nhưng chưa có khóa chuẩn hóa nên không lọc được."""


def check_filter_columns(store):
    missing = store.missing_filter_keys()
    if missing:
        raise StaleDatabase(f"{missing} cạnh có chức vụ hoặc vị trí nhưng chưa có khóa lọc (database nạp bằng bản cũ). "
                            "Nạp lại cùng bộ dữ liệu, không cần --reset: python -m src.graph load --in <thư mục> "
                            "--ontology <thư mục>")


def _require_cypher(store):
    if not hasattr(store, "read"):
        raise RuntimeError("truy vấn cần backend neo4j (MemoryStore không chạy Cypher)")


def _node(node):
    props = dict(node)
    return {"node_id": props.get("node_id"), "name": props.get("name"), "node_type": props.get("node_type"),
            "external": bool(props.get("external")), "aliases": list(props.get("aliases") or []),
            "attributes": json.loads(props.get("attributes_json") or "{}")}


def _edge(rel):
    props = dict(rel)
    return {"id": rel.element_id, "relation_type": rel.type,
            "source_id": rel.start_node["node_id"], "target_id": rel.end_node["node_id"],
            "attributes": json.loads(props.get("attributes_json") or "{}"),
            "provenance": json.loads(props.get("provenance_json") or "[]")}


def paths_to_graph(paths):
    """Các Path của driver -> {"nodes": {node_id: node}, "edges": {id: edge}}."""
    nodes, edges = {}, {}
    for path in paths:
        for node in path.nodes:
            data = _node(node)
            nodes[data["node_id"]] = data
        for rel in path.relationships:
            edges[rel.element_id] = _edge(rel)
    return {"nodes": nodes, "edges": edges}


def _merge(graph, extra):
    graph["nodes"].update(extra["nodes"])
    graph["edges"].update(extra["edges"])


def _finish(graph):
    return {"nodes": sorted(graph["nodes"].values(), key=lambda n: (n["name"] or "", n["node_id"])),
            "edges": sorted(graph["edges"].values(), key=lambda e: (e["relation_type"], e["source_id"],
                                                                     e["target_id"], e["id"]))}


def run_chain(store, chain, node_id, ontology, limit=DEFAULT_LIMIT, paths=DEFAULT_PATHS, filters=None, attribute=None,
              today=None):
    """Chạy chuỗi quan hệ từ một node: Cypher, kết quả và đồ thị đường đi.

    filters: bộ lọc theo thuộc tính của cạnh (xem edgefilter.py). Mỗi dòng kết quả có thêm "filter_values": giá trị thật
    trên cạnh đã chọn, theo từng bộ lọc, để thấy vì sao node được giữ lại.
    attribute: khóa thuộc tính của node kết quả cần hiện ("age", "birth"): mỗi dòng có thêm "attribute" (None nếu node không
    có), và result["shown"] ghi nhãn, số node có giá trị, có tính từ năm sinh không.
    """
    _require_cypher(store)
    filters = filters or []
    if filters:
        check_filter_columns(store)
    params = {query.NODE_ID_PARAM: node_id}
    cypher = query.chain_to_path_cypher(chain, params, ontology, filters, with_attributes=bool(attribute))
    run_params = {**params, "limit": limit, "paths": paths, **query.filter_params(filters)}
    # Lấy thêm một dòng để biết còn kết quả bị cắt hay không; tham số hiển thị vẫn là limit người dùng đặt.
    records = store.read(cypher, {**run_params, "limit": limit + 1})
    truncated = len(records) > limit
    records = records[:limit]
    rows, graph = [], {"nodes": {}, "edges": {}}
    columns = query.filter_value_columns(filters)
    shown_derived = False
    for record in records:
        row = {"node_id": record["node_id"], "name": record["name"], "node_type": record["node_type"],
               "support": record["support"]}
        if columns:
            row["filter_values"] = {f["attribute"]: sorted(record[alias], key=str)
                                    for f, (alias, _) in zip(filters, columns)}
        if attribute:
            today = today or datetime.date.today()
            row["attribute"], derived = attribute_value(json.loads(record["attributes_json"] or "{}"), attribute, today)
            shown_derived = shown_derived or (derived and row["attribute"] is not None)
        rows.append(row)
        _merge(graph, paths_to_graph(record["paths"]))
    answer_params = {**params, **query.filter_params(filters)}
    return {"cypher": cypher, "params": run_params, "rows": rows, "graph": _finish(graph), "truncated": truncated,
            "answer_cypher": query.chain_to_cypher(chain, params, ontology, filters), "answer_params": answer_params,
            "types": query.position_types(chain, ontology), "filters": filters,
            "shown": {"key": attribute, "label": nl.attribute_label(attribute),
                      "found": sum(1 for r in rows if r["attribute"] is not None), "derived": shown_derived,
                      "as_of_year": (today or datetime.date.today()).year} if attribute else None}


def neighbourhood(store, node_id, limit=DEFAULT_LIMIT):
    """Các quan hệ trực tiếp quanh một node (dùng khi câu hỏi không nêu quan hệ, và để khám phá)."""
    _require_cypher(store)
    params = {"node_id": node_id, "limit": limit}
    records = store.read(NEIGHBOURHOOD_CYPHER, {**params, "limit": limit + 1})
    truncated = len(records) > limit
    records = records[:limit]
    rows, graph = [], {"nodes": {}, "edges": {}}
    for record in records:
        rows.append({"node_id": record["node_id"], "name": record["name"], "node_type": record["node_type"],
                     "relation": record["relation"], "direction": "out" if record["outgoing"] else "in"})
        _merge(graph, paths_to_graph(record["paths"]))
    if not records:  # node không có quan hệ: vẫn vẽ chính nó
        single = store.read("MATCH (n:Entity {node_id: $node_id}) RETURN n", {"node_id": node_id})
        for record in single:
            data = _node(record["n"])
            graph["nodes"][data["node_id"]] = data
    return {"cypher": NEIGHBOURHOOD_CYPHER, "params": params, "rows": rows, "graph": _finish(graph),
            "truncated": truncated}


def answer(question, store, ontology, client=None, mode="auto", node_id=None,
           limit=DEFAULT_LIMIT, paths=DEFAULT_PATHS):
    """Một câu hỏi -> dict kết quả. status:
      answered    đã chạy truy vấn (rows có thể rỗng), hoặc node có thuộc tính được hỏi (result["attribute"])
      choose      tên khớp nhiều node, kể cả khi một node khớp đúng tên mà còn node khác trùng tên gốc
                  ("Lệ Quyên" và "Lệ Quyên (bolero)"): chọn một trong candidates rồi gọi lại với node_id.
                  Người dùng đã gõ phần trong ngoặc phân biệt thì không hỏi lại.
      not_found   không thấy thực thể
      no_info     hỏi một thuộc tính (sinh năm nào, doanh thu) mà node không có: không đoán, không trả lời bừa
      error       không phân tích được câu hỏi, hoặc câu hỏi ngoài phạm vi
    timings: thời gian từng bước, ms (xem src/graph/latency.py).
    """
    _require_cypher(store)
    timer = latency.Timer()
    timed_store = latency.TimedStore(store, timer)
    timed_client = latency.TimedClient(client, timer) if client is not None else None
    with timer.stage("total_ms"):
        out = _answer(question, timed_store, ontology, timed_client, mode, node_id, limit, paths, timer)
    out["timings"] = timer.result()
    return out


def _answer(question, store, ontology, client, mode, node_id, limit, paths, timer):
    out = {"question": question, "status": "error", "plan": None, "parse_errors": [], "candidates": [],
           "homonyms": [], "start": None, "result": None, "error": None, "notes": []}
    index = resolve.StoreIndex(store)
    try:
        with timer.stage("parse_ms"):
            plan, errors = nl.parse(question, index, ontology, client, mode)
    except Exception as error:  # ParseError, LLMError khi mode = llm
        out["error"] = str(error)
        return out
    out["plan"], out["parse_errors"] = plan.as_dict(), errors
    with timer.stage("resolve_ms"):
        start = _start_node(out, plan, store, index, ontology, node_id)
    if start is None:
        return out
    if plan.intent == "attribute":
        _answer_attribute(out, plan, start)
        return out
    node_id = start["node_id"]
    store.server_stage = "neo4j_server_ms"
    try:
        with timer.stage("cypher_ms"):
            _run_plan(out, plan, store, ontology, node_id, limit, paths)
    except StaleDatabase as error:
        out["error"] = str(error)
        return out
    finally:
        store.server_stage = None
    out["status"] = "answered"
    return out


def _start_node(out, plan, store, index, ontology, node_id):
    """Node xuất phát (dict) hoặc None khi phải dừng (đã ghi status vào out)."""
    if node_id is None:
        if plan.candidates is not None:
            candidates = plan.candidates
        else:
            candidates = resolve.resolve(index, plan.entity, set(plan.entity_types or []) or None)[1]
        first = set(query.position_types(plan.chain, ontology)[0]) if plan.chain else None
        if first:  # chỉ giữ ứng viên đúng loại cho bước đầu
            candidates = [c for c in candidates if c["node_type"] in first] or candidates
        out["candidates"] = candidates
        if not candidates:
            out["status"], out["error"] = "not_found", f'không tìm thấy node nào tên "{plan.entity}"'
            return None
        # Ngoài các node khớp đúng tên còn node khác cùng tên gốc ("Lệ Quyên" và "Lệ Quyên (bolero)"). Bản ghi trùng
        # hẳn tên (cùng người, chưa gộp) làm danh sách khớp đúng có từ hai node, nhưng vẫn phải liệt kê cả các node
        # cùng tên gốc, không thì người dùng không thể chọn node đó.
        taken = {c["node_id"] for c in candidates}
        looser = index.lookup([f"clean:{k}" for k in resolve.keys(plan.entity, "clean")])
        out["homonyms"] = sorted({c["node_id"]: c for found in looser.values() for c in found
                                  if c["node_id"] not in taken and (not first or c["node_type"] in first)}.values(),
                                 key=lambda c: c["name"])
        typed_qualifier = "(" in plan.entity  # đã gõ phần phân biệt trong ngoặc: không hỏi lại về node cùng tên gốc
        if len(candidates) > 1 or (out["homonyms"] and not typed_qualifier):
            out["status"] = "choose"
            if not typed_qualifier:
                out["candidates"] = candidates + out["homonyms"]
            return None
        node_id = candidates[0]["node_id"]

    start = store.read("MATCH (n:Entity {node_id: $node_id}) RETURN n", {"node_id": node_id})
    if not start:
        out["status"], out["error"] = "not_found", f"không có node_id {node_id}"
        return None
    out["start"] = _node(start[0]["n"])
    return out["start"]


_YEAR = re.compile(r"(?<!\d)(1[89]\d\d|20\d\d)(?!\d)")


def _birth_year(attributes):
    """Năm sinh trong thuộc tính của node: birth_year (số hoặc chữ), hoặc năm đầu tiên trong birth_date, born."""
    for key in ("birth_year", "year_of_birth", "birth_date", "born"):
        value = attributes.get(key)
        found = _YEAR.search(str(value)) if value not in (None, "", [], {}) else None
        if found:
            return int(found.group())
    return None


def _age(attributes, today):
    """(tuổi, năm sinh) cho câu hỏi tuổi: dùng tuổi node có sẵn; không thì tính từ năm sinh và năm hiện tại. Không có năm sinh
    hợp lý thì (None, None): không đoán."""
    stored = attributes.get("age")
    if isinstance(stored, (int, float)) and not isinstance(stored, bool):
        return stored, None
    year = _birth_year(attributes)
    if year is None or not 0 <= today.year - year <= 130:
        return None, None
    return today.year - year, year


AGE_NOTE = "Tuổi tính từ năm sinh{birth} đến năm {year}, chưa tính theo ngày sinh nên có thể lệch một tuổi."


def attribute_value(attributes, key, today):
    """(giá trị, tính từ năm sinh?) của thuộc tính `key` trên một node; (None, False) nếu node không có. Không đoán."""
    if key == "age":
        age, year = _age(attributes, today)
        return age, year is not None
    for name in nl.attribute_names(key or ""):
        value = attributes.get(name)
        if value not in (None, "", [], {}):
            return value, False
    return None, False


def _answer_attribute(out, plan, start, today=None):
    """Trả thuộc tính nếu node có; không có thì no_info (không đoán). Tuổi tính từ năm sinh, kèm ghi chú cách tính."""
    label = nl.attribute_label(plan.attribute)
    today = today or datetime.date.today()
    value, derived = attribute_value(start["attributes"], plan.attribute, today)
    if value is None:
        out["status"] = "no_info"
        out["error"] = (f'graph không có năm sinh hay tuổi của "{start["name"]}"' if plan.attribute == "age"
                        else f'graph không có thông tin {label} của "{start["name"]}"')
        return
    key = plan.attribute if plan.attribute == "age" else next(
        k for k in nl.attribute_names(plan.attribute or "") if start["attributes"].get(k) == value)
    out["result"] = {"cypher": "", "params": {}, "rows": [], "types": [], "graph": {"nodes": [start], "edges": []},
                     "attribute": {"key": key, "label": label, "value": value}}
    if derived:
        out["notes"].append(AGE_NOTE.format(birth=f" {_birth_year(start['attributes'])}", year=today.year))
    out["status"] = "answered"


def filter_hint(store, ontology, plan, node_id):
    """Lọc ra rỗng: các giá trị mà cạnh ở bước bị lọc thật sự có, để người dùng thấy dữ liệu có gì (hoặc không có gì).

    Chỉ làm được khi bước bị lọc là bước đầu (cạnh nối trực tiếp với node xuất phát). Trả chuỗi hoặc None.
    """
    for f in plan.filters:
        if f["step"] != 0:
            continue
        reverse, name = query.parse_chain(plan.chain)[0]
        attribute = f["attribute"]
        if attribute not in edgefilter.FILTER_ATTRIBUTES:
            continue
        arrow = f"<-[r:{identifier(name)}]-" if reverse else f"-[r:{identifier(name)}]->"
        rows = store.read(f"MATCH (s:Entity {{node_id: $node_id}}){arrow}(:Entity) "
                          f"RETURN r.attr_{attribute} AS value, count(*) AS n ORDER BY n DESC, value", {"node_id": node_id})
        if not rows:
            return f'node này không có cạnh {name} nào ở bước 1'
        label = edgefilter.label(attribute, name)
        known = [f'{r["value"]} ({r["n"]})' for r in rows if r["value"] is not None][:10]
        blank = sum(r["n"] for r in rows if r["value"] is None)
        text = f'Không có cạnh nào ở bước 1 có {label} "{f["value"]}".'
        if known:
            text += f" {label.capitalize()} có ghi ở node này: {', '.join(known)}."
        if blank:
            text += f" {blank} cạnh không ghi {label}."
        return text
    return None


def _alternative(other):
    """(chuỗi, bộ lọc) của một phương án khác: dạng cũ là chuỗi trơn (không lọc), dạng mới là {"chain", "filters"}."""
    if isinstance(other, dict):
        return other["chain"], other.get("filters") or []
    return other, []


def _run_plan(out, plan, store, ontology, node_id, limit, paths):
    if plan.chain:
        result = run_chain(store, plan.chain, node_id, ontology, limit, paths, plan.filters, plan.attribute)
        for other in plan.alternatives if not result["rows"] else []:
            chain, filters = _alternative(other)
            if nl.check_chain(chain, ontology, {out["start"]["node_type"]}) is None:
                second = run_chain(store, chain, node_id, ontology, limit, paths, filters, plan.attribute)
                if second["rows"]:
                    out["notes"].append(f"chuỗi {' → '.join(plan.chain)} không có kết quả; "
                                        f"dùng cách hiểu khác {' → '.join(chain)}")
                    out["plan"]["chain"], out["plan"]["filters"], result = chain, filters, second
                    break
        if plan.filters and not result["rows"] and out["plan"]["chain"] == plan.chain:
            hint = filter_hint(store, ontology, plan, node_id)
            if hint:
                out["notes"].append(hint)
        shown = result.get("shown")
        if shown and result["rows"]:
            if not shown["found"]:
                out["notes"].append(f'graph không có {shown["label"]} của các node kết quả')
            elif shown["derived"]:
                out["notes"].append(AGE_NOTE.format(birth="", year=shown["as_of_year"]))
        if not any(n["node_id"] == node_id for n in result["graph"]["nodes"]):
            result["graph"]["nodes"].insert(0, out["start"])  # không có đường đi: vẫn vẽ node xuất phát
        out["result"] = result
    else:
        out["result"] = neighbourhood(store, node_id, limit)
