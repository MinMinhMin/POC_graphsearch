"""Trả lời câu hỏi trên Neo4j: phân tích câu (nl), tìm node xuất phát, sinh Cypher, chạy, gom đường đi để vẽ.

Mọi bước tra cứu và truy vấn chạy trên database qua Neo4jStore (chỉ đọc); graph không được nạp vào bộ nhớ.
Kết quả là dict thuần (JSON được) để CLI in ra và giao diện Streamlit hiển thị.
"""
import datetime
import json
import re

from src.graph import distill, edgefilter, infer, latency, nl, qbank, query, resolve, rule_switch, schema_linker, semantic
from src.graph.store import identifier

DEFAULT_LIMIT = 50
DEFAULT_PATHS = 5
# Cạnh dưới ngưỡng này bị ẩn khỏi kết quả (và được đếm trong ghi chú). Cạnh thật do model trích có độ tin cậy từ 0,2: khoảng nửa số cạnh
# dưới 0,5 mà tác giả đọc thử là sai (docs/query-scope/real-data-audit-and-plan.md mục 3.3). Cạnh của mock luôn từ 0,7 nên không bị ảnh hưởng.
DEFAULT_MIN_CONFIDENCE = 0.5

NEIGHBOURHOOD_CYPHER = (
    "MATCH p = (s:Entity {node_id: $node_id})-[r]-(o:Entity)\n"
    "WHERE coalesce(r.max_confidence, 1.0) >= $min_confidence\n"
    "RETURN o.node_id AS node_id, o.name AS name, o.node_type AS node_type,\n"
    "       type(r) AS relation, startNode(r) = s AS outgoing, coalesce(r.max_confidence, 1.0) AS confidence, [p] AS paths\n"
    "ORDER BY relation, name\n"
    "LIMIT $limit")
NEIGHBOURHOOD_HIDDEN_CYPHER = (
    "MATCH (s:Entity {node_id: $node_id})-[r]-(:Entity)\n"
    "WHERE coalesce(r.max_confidence, 1.0) < $min_confidence\n"
    "RETURN count(r) AS hidden")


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
            "attributes": json.loads(props.get("profile_json") or props.get("attributes_json") or "{}")}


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
              today=None, node_filters=None, min_confidence=0):
    """Chạy chuỗi quan hệ từ một node: Cypher, kết quả và đồ thị đường đi.

    filters: bộ lọc theo thuộc tính của cạnh (xem edgefilter.py). Mỗi dòng kết quả có thêm "filter_values": giá trị thật
    trên cạnh đã chọn, theo từng bộ lọc, để thấy vì sao node được giữ lại.
    attribute: khóa thuộc tính của node kết quả cần hiện ("age", "birth"): mỗi dòng có thêm "attribute" (None nếu node không
    có), và result["shown"] ghi nhãn, số node có giá trị, có tính từ năm sinh không.
    node_filters: bộ lọc theo thuộc tính của node sau một bước (giới tính, xem query.py). min_confidence: ẩn đường đi có cạnh dưới
    ngưỡng; khi có một trong hai, result["hidden"] đếm số kết quả theo từng lớp (query.chain_to_count_cypher).
    """
    _require_cypher(store)
    filters = filters or []
    if filters:
        check_filter_columns(store)
    params = {query.NODE_ID_PARAM: node_id}
    node_filters = node_filters or []
    cypher = query.chain_to_path_cypher(chain, params, ontology, filters, with_attributes=bool(attribute),
                                        node_filters=node_filters, min_confidence=min_confidence)
    run_params = {**params, "limit": limit, "paths": paths, **query.filter_params(filters),
                  **query.node_filter_params(node_filters), **query.confidence_params(min_confidence)}
    # Lấy thêm một dòng để biết còn kết quả bị cắt hay không; tham số hiển thị vẫn là limit người dùng đặt.
    records = store.read(cypher, {**run_params, "limit": limit + 1})
    truncated = len(records) > limit
    records = records[:limit]
    rows, graph = [], {"nodes": {}, "edges": {}}
    columns = query.filter_value_columns(filters)
    shown_derived = False
    for record in records:
        row = {"node_id": record["node_id"], "name": record["name"], "node_type": record["node_type"],
               "support": record["support"], "confidence": record["confidence"]}
        if columns:
            row["filter_values"] = {f["attribute"]: sorted(record[alias], key=str)
                                    for f, (alias, _) in zip(filters, columns)}
        if attribute:
            today = today or datetime.date.today()
            row["attribute"], derived = attribute_value(json.loads(record["attributes_json"] or "{}"), attribute, today)
            shown_derived = shown_derived or (derived and row["attribute"] is not None)
        rows.append(row)
        _merge(graph, paths_to_graph(record["paths"]))
    answer_params = {**params, **query.filter_params(filters), **query.node_filter_params(node_filters),
                     **query.confidence_params(min_confidence)}
    hidden = None
    if node_filters or min_confidence:
        count = store.read(query.chain_to_count_cypher(chain, params, ontology, filters, node_filters, min_confidence),
                           answer_params)[0]
        hidden = {k: count[k] for k in ("n_all", "n_conf", "n_kept", "n_unknown")}
    return {"cypher": cypher, "params": run_params, "rows": rows, "graph": _finish(graph), "truncated": truncated,
            "answer_cypher": query.chain_to_cypher(chain, params, ontology, filters, node_filters, min_confidence),
            "answer_params": answer_params, "node_filters": node_filters, "min_confidence": min_confidence, "hidden": hidden,
            "types": query.position_types(chain, ontology), "filters": filters,
            "shown": {"key": attribute, "label": nl.attribute_label(attribute),
                      "found": sum(1 for r in rows if r["attribute"] is not None), "derived": shown_derived,
                      "as_of_year": (today or datetime.date.today()).year} if attribute else None}


CONTEXT_LIMIT = 30  # số quan hệ quanh node xuất phát kèm theo khi chuỗi không có kết quả


def infer_hierarchy(store, node_id, chain, limit=DEFAULT_LIMIT, min_confidence=0, exclude=()):
    """Cấp dưới / cấp trên SUY qua tổ chức cho chuỗi một bước superior_of / ^superior_of (xem infer.py), hoặc None.

    Trả {"direction", "rows", "graph", "truncated", "cypher", "params", "rule"}; rows rỗng khi không suy được ai.
    exclude: node_id đã có trong kết quả theo cạnh superior_of."""
    which = infer.direction(chain)
    if which is None:
        return None
    _require_cypher(store)
    params = {"node_id": node_id, "min_confidence": float(min_confidence), "limit": infer.MAX_PATHS}
    cypher = infer.cypher(which)
    records = store.read(cypher, params)
    rows, kept = infer.classify(records, which, exclude)
    shown = rows[:limit]
    wanted = {r["node_id"] for r in shown}
    graph = {"nodes": {}, "edges": {}}
    for i in kept:
        if records[i]["node_id"] in wanted:
            _merge(graph, paths_to_graph([records[i]["path"]]))
    return {"direction": which, "rows": shown, "graph": _finish(graph), "truncated": len(rows) > limit or
            len(records) >= infer.MAX_PATHS, "cypher": cypher, "params": params, "rule": infer.rule_text(which)}


def neighbourhood(store, node_id, limit=DEFAULT_LIMIT, min_confidence=0):
    """Các quan hệ trực tiếp quanh một node (dùng khi câu hỏi không nêu quan hệ, và để khám phá)."""
    _require_cypher(store)
    params = {"node_id": node_id, "limit": limit, "min_confidence": float(min_confidence)}
    records = store.read(NEIGHBOURHOOD_CYPHER, {**params, "limit": limit + 1})
    truncated = len(records) > limit
    records = records[:limit]
    hidden = store.read(NEIGHBOURHOOD_HIDDEN_CYPHER, {"node_id": node_id, "min_confidence": float(min_confidence)})[0]["hidden"] \
        if min_confidence else 0
    rows, graph = [], {"nodes": {}, "edges": {}}
    for record in records:
        rows.append({"node_id": record["node_id"], "name": record["name"], "node_type": record["node_type"],
                     "relation": record["relation"], "direction": "out" if record["outgoing"] else "in",
                     "confidence": record["confidence"]})
        _merge(graph, paths_to_graph(record["paths"]))
    if not records:  # node không có quan hệ: vẫn vẽ chính nó
        single = store.read("MATCH (n:Entity {node_id: $node_id}) RETURN n", {"node_id": node_id})
        for record in single:
            data = _node(record["n"])
            graph["nodes"][data["node_id"]] = data
    return {"cypher": NEIGHBOURHOOD_CYPHER, "params": params, "rows": rows, "graph": _finish(graph),
            "truncated": truncated, "hidden_edges": hidden, "min_confidence": min_confidence}


def answer(question, store, ontology, client=None, mode="rank", node_id=None,
           limit=DEFAULT_LIMIT, paths=DEFAULT_PATHS, min_confidence=DEFAULT_MIN_CONFIDENCE, selector=nl.DEFAULT_SELECTOR,
           subschema=nl.DEFAULT_SUBSCHEMA, learn=True):
    """Một câu hỏi -> dict kết quả. learn=False: không ghi vào ngân hàng câu ví dụ (qbank.py); bộ đo phải tắt để không rò rỉ.
    status:
      answered    đã chạy truy vấn (rows có thể rỗng), hoặc node có thuộc tính được hỏi (result["attribute"])
      choose      tên khớp nhiều node, kể cả khi một node khớp đúng tên mà còn node khác trùng tên gốc
                  ("Lệ Quyên" và "Lệ Quyên (bolero)"): chọn một trong candidates rồi gọi lại với node_id.
                  Người dùng đã gõ phần trong ngoặc phân biệt thì không hỏi lại.
      not_found   không thấy thực thể
      no_info     hỏi một thuộc tính (sinh năm nào, doanh thu) mà node không có: không đoán, không trả lời bừa
      error       không phân tích được câu hỏi, hoặc câu hỏi ngoài phạm vi
    timings: thời gian từng bước, ms (xem src/graph/latency.py).
    min_confidence: cạnh có độ tin cậy dưới ngưỡng bị ẩn và được đếm trong ghi chú (0: không ẩn).
    """
    _require_cypher(store)
    timer = latency.Timer()
    timed_store = latency.TimedStore(store, timer)
    timed_client = latency.TimedClient(client, timer) if client is not None else None
    with timer.stage("total_ms"):
        out = _answer(question, timed_store, ontology, timed_client, mode, node_id, limit, paths, timer, min_confidence,
                      {"selector": selector, "subschema": subschema}, learn=learn)
    out["timings"] = timer.result()
    return out


def _answer(question, store, ontology, client, mode, node_id, limit, paths, timer, min_confidence=0, options=None,
            learn=True):
    out = {"question": question, "status": "error", "plan": None, "parse_errors": [], "candidates": [],
           "homonyms": [], "start": None, "result": None, "error": None, "notes": []}
    index = resolve.StoreIndex(store)
    counts = getattr(store, "schema_counts", None)
    if counts is not None:  # hiểu câu hỏi trong phạm vi quan hệ và loại node CÓ trong graph (semantic.grounded)
        ontology = semantic.grounded(ontology, *counts(ontology))
    try:
        with timer.stage("parse_ms"):
            parse_opts = dict(options or {})
            if mode == "rank":
                parse_opts.setdefault("store", store)
                parse_opts.setdefault("min_confidence", min_confidence)
                parse_opts.setdefault("reranker", "env")  # tầng 1.5: chỉ chạy khi có RERANK_* (rerank.py)
            plan, errors = nl.parse(question, index, ontology, client, mode, **parse_opts)
    except Exception as error:  # ParseError, LLMError khi mode = llm
        out["error"] = str(error)
        return out
    out["plan"], out["parse_errors"] = plan.as_dict(), errors
    with timer.stage("resolve_ms"):
        start = _start_node(out, plan, store, index, ontology, node_id, question, min_confidence=min_confidence)
    if start is None:
        return out
    if plan.intent == "attribute":
        _answer_attribute(out, plan, start)
        return out
    node_id = start["node_id"]
    store.server_stage = "neo4j_server_ms"
    try:
        with timer.stage("cypher_ms"):
            _run_plan(out, plan, store, ontology, node_id, limit, paths, min_confidence)
    except StaleDatabase as error:
        out["error"] = str(error)
        return out
    finally:
        store.server_stage = None
    out["status"] = "answered"
    distill.record(question, plan, out, ontology)  # không làm gì nếu chưa đặt GRAPH_DISTILL_LOG
    learned = (plan.route or {}).get("learn") if learn else None
    if (learned and (out.get("result") or {}).get("rows") and not out["plan"].get("used_alternative")
            and list(out["plan"].get("chain") or []) == list(learned["chain"])):
        # LLM đã chọn chắc VÀ chính chuỗi đó (không phải phương án lùi) có kết quả: đưa qua chốt đồng thuận đa thực thể
        # (qbank.observe) để tránh nhiễm độc cache
        qbank.default().observe(learned["q"], learned["chain"], entity_id=node_id)
    return out


def _hinted_types(question, plan, ontology):
    """(loại bắt buộc cho bước đầu hoặc None, loại gợi ý hoặc None) để chọn giữa các node trùng tên KHÁC loại."""
    if plan.chain:
        return set(query.position_types(plan.chain, ontology)[0]), None
    if plan.intent == "attribute" and rule_switch.enabled("res_attribute_types") and plan.attribute in resolve.ATTRIBUTE_TYPES:
        return None, resolve.ATTRIBUTE_TYPES[plan.attribute]
    position = question.lower().find((plan.entity or "").lower()) if question and plan.entity else -1
    return None, (schema_linker.head_types(question, position) or None) if position > 0 else None


def has_first_step_edges(store, node_ids, step, ontology, min_confidence=0):
    """Tập node_id trong `node_ids` thật sự có ít nhất một cạnh cho bước đầu `step` (kiểu kiểm tra Falcon trên đồ thị)."""
    if not node_ids or not step or not hasattr(store, "read"):
        return set()
    name = step.lstrip("^")
    if name not in ontology.relations:
        return set()
    rel = identifier(name)
    if semantic.is_symmetric(name, ontology):
        pattern = f"-[r:{rel}]-"
    elif step.startswith("^"):
        pattern = f"<-[r:{rel}]-"
    else:
        pattern = f"-[r:{rel}]->"
    rows = store.read(
        f"MATCH (s:Entity){pattern}(:Entity) "
        "WHERE s.node_id IN $ids AND coalesce(r.max_confidence, 1.0) >= $min_confidence "
        "RETURN DISTINCT s.node_id AS node_id",
        {"ids": list(node_ids), "min_confidence": float(min_confidence)},
    )
    return {r["node_id"] for r in rows}


def verify_candidates(store, node_id, ranked_candidates, ontology, limit=DEFAULT_LIMIT, paths=DEFAULT_PATHS,
                      attribute=None, min_confidence=DEFAULT_MIN_CONFIDENCE):
    """Hướng E + kiểm chứng đồ thị: chạy lần lượt top-k kế hoạch ứng viên trên Neo4j, trả (chosen_candidate, result, tried).

    Giữ ứng viên đầu tiên hợp kiểu và cho kết quả khác rỗng; nếu mọi ứng viên đều rỗng thì giữ ứng viên đứng đầu (không bịa).
    """
    _require_cypher(store)
    tried = []
    first_valid = None
    for cand in ranked_candidates:
        chain = cand["chain"] if isinstance(cand, dict) else cand
        filters = cand.get("filters") or [] if isinstance(cand, dict) else []
        node_filters = cand.get("node_filters") or [] if isinstance(cand, dict) else []
        if not chain or nl.check_chain(chain, ontology) is not None:
            continue
        result = run_chain(store, chain, node_id, ontology, limit, paths, filters, attribute,
                           node_filters=node_filters, min_confidence=min_confidence)
        tried.append({"chain": list(chain), "rows": len(result["rows"])})
        if first_valid is None:
            first_valid = (cand, result)
        if result["rows"]:
            return cand, result, tried
    if first_valid is not None:
        return first_valid[0], first_valid[1], tried
    return None, None, tried


def _start_node(out, plan, store, index, ontology, node_id, question="", min_confidence=0):
    """Node xuất phát (dict) hoặc None khi phải dừng (đã ghi status vào out)."""
    if node_id is None:
        if plan.candidates is not None:
            candidates = plan.candidates
        else:
            candidates = resolve.resolve(index, plan.entity, set(plan.entity_types or []) or None)[1]
        first, hinted = _hinted_types(question, plan, ontology)
        wanted = first or hinted
        candidates = resolve.prefer_types(candidates, wanted)  # đúng loại trước khi quyết định có phải hỏi lại không
        out["candidates"] = candidates
        if not candidates:
            out["status"], out["error"] = "not_found", f'không tìm thấy node nào tên "{plan.entity}"'
            return None
        # Ngoài các node khớp đúng tên còn node khác cùng tên gốc ("Lệ Quyên" và "Lệ Quyên (bolero)"). Bản ghi trùng
        # hẳn tên (cùng người, chưa gộp) làm danh sách khớp đúng có từ hai node, nhưng vẫn phải liệt kê cả các node
        # cùng tên gốc, không thì người dùng không thể chọn node đó.
        taken = {c["node_id"] for c in candidates}
        looser = index.lookup([f"clean:{k}" for k in resolve.keys(plan.entity, "clean")])
        if hinted and not any(c["node_type"] in hinted for c in candidates):
            wanted = None  # gợi ý không khớp ứng viên nào: không dùng nó để giấu node cùng tên
        out["homonyms"] = sorted({c["node_id"]: c for found in looser.values() for c in found
                                  if c["node_id"] not in taken and (not wanted or c["node_type"] in wanted)}.values(),
                                 key=lambda c: c["name"])
        typed_qualifier = "(" in plan.entity  # đã gõ phần phân biệt trong ngoặc: không hỏi lại về node cùng tên gốc
        variants_only = bool(plan.chain) and len(candidates) == 1 and out["homonyms"] and all(
            resolve.is_spelling_variant(candidates[0], h) for h in out["homonyms"])
        if variants_only:
            out["notes"].append(f'còn node viết khác dấu câu, chưa có quan hệ nào: '
                                f'{", ".join(h["name"] for h in out["homonyms"])}')
        if len(candidates) > 1 or (out["homonyms"] and not typed_qualifier and not variants_only):
            out["status"] = "choose"
            combined = list(candidates) if typed_qualifier else list(candidates) + list(out["homonyms"])
            if plan.chain and combined:
                try:
                    with_edges = has_first_step_edges(store, [c["node_id"] for c in combined],
                                                      plan.chain[0], ontology, min_confidence)
                except Exception:
                    with_edges = set()
                if with_edges:
                    combined = [{**c, "has_edge": c["node_id"] in with_edges} for c in combined]
                    combined.sort(key=lambda c: (0 if c["has_edge"] else 1))
                    if len(with_edges) < len(combined):
                        out["notes"].append(f"{len(with_edges)}/{len(combined)} ứng viên có cạnh phù hợp với câu hỏi "
                                            "(đã xếp lên đầu)")
            out["candidates"] = combined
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
    """(chuỗi, bộ lọc cạnh, bộ lọc node) của một phương án khác: dạng cũ là chuỗi trơn (không lọc), dạng mới là dict."""
    if isinstance(other, dict):
        return other["chain"], other.get("filters") or [], other.get("node_filters") or []
    return other, [], []


def _hidden_notes(out, result):
    """Ghi chú về kết quả bị ẩn: dưới ngưỡng độ tin cậy, hoặc chưa rõ giới tính (không đoán)."""
    hidden = result.get("hidden")
    if not hidden:
        return
    below = hidden["n_all"] - hidden["n_conf"]
    if below > 0:
        out["notes"].append(f'{below} kết quả bị ẩn vì cạnh có độ tin cậy dưới {result["min_confidence"]:g} '
                            "(cạnh do model trích; đọc thử 9 cạnh dưới 0,5 thì khoảng nửa sai hoặc yếu; hạ ngưỡng để xem)")
    if hidden["n_unknown"] > 0:
        what = " và ".join(f'{query.NODE_FILTER_ATTRIBUTES[f["attribute"]]} "{f["value"]}"' for f in result["node_filters"])
        out["notes"].append(f'{hidden["n_unknown"]} kết quả khác chưa rõ {query.NODE_FILTER_ATTRIBUTES["gender"]} '
                            f'(graph chỉ ghi khi mô tả nói rõ) nên không tính vào {what}')


def _run_plan(out, plan, store, ontology, node_id, limit, paths, min_confidence=0):
    if plan.chain:
        result = run_chain(store, plan.chain, node_id, ontology, limit, paths, plan.filters, plan.attribute,
                           node_filters=plan.node_filters, min_confidence=min_confidence)
        for other in plan.alternatives if not result["rows"] else []:
            chain, filters, node_filters = _alternative(other)
            if nl.check_chain(chain, ontology, {out["start"]["node_type"]}) is None:
                second = run_chain(store, chain, node_id, ontology, limit, paths, filters, plan.attribute,
                                   node_filters=node_filters, min_confidence=min_confidence)
                if second["rows"]:
                    out["notes"].append(f"chuỗi {' → '.join(plan.chain)} không có kết quả; "
                                        f"dùng cách hiểu khác {' → '.join(chain)}")
                    out["plan"]["primary_chain"] = list(plan.chain)
                    out["plan"]["used_alternative"] = True
                    out["plan"]["chain"], out["plan"]["filters"], result = chain, filters, second
                    out["plan"]["node_filters"] = node_filters
                    break
        if plan.filters and not result["rows"] and out["plan"]["chain"] == plan.chain:
            hint = filter_hint(store, ontology, plan, node_id)
            if hint:
                out["notes"].append(hint)
        _hidden_notes(out, result)
        final_chain = out["plan"]["chain"]
        if not out["plan"].get("filters") and not out["plan"].get("node_filters") and infer.direction(final_chain):
            inferred = infer_hierarchy(store, node_id, final_chain, limit, min_confidence,
                                       exclude={r["node_id"] for r in result["rows"]})
            if inferred and inferred["rows"]:
                result["inferred"] = inferred
                who = "cấp dưới" if inferred["direction"] == "down" else "cấp trên"
                lead = ("Graph không có cạnh cấp trên/cấp dưới nào cho câu này; " if not result["rows"]
                        else "Ngoài kết quả theo cạnh, ")
                out["notes"].append(f"{lead}{len(inferred['rows'])} người được SUY là {who} qua chức vụ ở cùng tổ chức "
                                    "(không phải cạnh trong dữ liệu, xem phần suy luận).")
        shown = result.get("shown")
        if shown and result["rows"]:
            if not shown["found"]:
                out["notes"].append(f'graph không có {shown["label"]} của các node kết quả')
            elif shown["derived"]:
                out["notes"].append(AGE_NOTE.format(birth="", year=shown["as_of_year"]))
        if not any(n["node_id"] == node_id for n in result["graph"]["nodes"]):
            result["graph"]["nodes"].insert(0, out["start"])  # không có đường đi: vẫn vẽ node xuất phát
        if not result["rows"]:
            # Không có đường khớp chuỗi: kèm các quan hệ đang có quanh node xuất phát để người dùng thấy graph có gì
            # (giao diện vẽ phần này thay cho một node trơ trọi). Không tính là kết quả.
            try:
                around = neighbourhood(store, node_id, CONTEXT_LIMIT, min_confidence)
            except Exception:  # store không chạy được Cypher (backend memory)
                around = None
            if around and around["rows"]:
                result["context"] = {"rows": around["rows"], "graph": around["graph"], "truncated": around["truncated"]}
        out["result"] = result
    else:
        out["result"] = neighbourhood(store, node_id, limit, min_confidence)
        if out["result"]["hidden_edges"]:
            out["notes"].append(f'{out["result"]["hidden_edges"]} quan hệ bị ẩn vì độ tin cậy dưới {min_confidence:g}')
        summary = (out["start"].get("attributes") or {}).get("description")
        if summary:
            out["notes"].insert(0, summary)
