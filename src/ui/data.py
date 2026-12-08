"""Dữ liệu cho khung xem kết quả, sơ đồ quan hệ và bằng chứng (src/ui/workspace.py). Thuần Python, không cần Streamlit.

Một "view" là dict JSON được:
  columns  các cột của sơ đồ; mỗi cột có các nhóm, mỗi nhóm có các ô (slot). Một node đứng ở hai nhóm là hai slot.
  links    đường nối giữa hai slot, mỗi đường là một cạnh; "forward" cho biết cạnh thật đi từ slot "from" sang "to".
  items    danh sách bên trái (kết quả, hoặc từng quan hệ quanh node), mỗi dòng trỏ tới slot và các cạnh làm bằng chứng.
  nodes, edges   tra cứu theo mã. Câu bằng chứng đã cắt thành đoạn [chữ, loại]: "s" tên đầu nguồn, "t" tên đầu đích,
           "q" từ đang hỏi, "r" chức vụ hay vị trí ghi trên cạnh, None là chữ thường.
"""
import json
import re
import unicodedata

from src.graph import edgefilter, nl

STAR_LIMIT = 600  # node đông nhất trong graph sạch hiện khoảng 540 quan hệ

# Chỉ lấy đúng thứ cần hiện: không trả cả Path, vì node đông (Hà Nội) mang hàng trăm KB thuộc tính trên mỗi đường.
STAR_CYPHER = (
    "MATCH (s:Entity {node_id: $node_id})-[r]-(o:Entity)\n"
    "WHERE coalesce(r.max_confidence, 1.0) >= $min_confidence\n"
    "RETURN elementId(r) AS edge_id, type(r) AS relation, startNode(r) = s AS outgoing,\n"
    "       o.node_id AS node_id, o.name AS name, o.node_type AS node_type, o.aliases AS aliases,\n"
    "       r.attributes_json AS attributes_json, r.provenance_json AS provenance_json,\n"
    "       coalesce(r.max_confidence, 1.0) AS confidence\n"
    "ORDER BY relation, name, edge_id\n"
    "LIMIT $limit")

FACT_LABELS = {"role": "Chức vụ", "position": "Vị trí", "start_date": "Từ", "end_date": "Đến"}


def _nfc(text):
    return unicodedata.normalize("NFC", text or "")


def segments(text, source_names=(), target_names=(), asked=(), recorded=()):
    """Cắt một câu thành [[đoạn, loại]]. Từ đang hỏi được đánh trước, rồi tên hai đầu (cụm dài trước), rồi giá trị ghi trên cạnh.
    Chỉ đánh dấu khi đúng ranh giới từ, không phân biệt hoa thường."""
    text = _nfc(text)
    marks = [None] * len(text)

    def mark(values, kind):
        wanted = set()
        for value in values:
            value = _nfc(str(value)).strip()
            wanted.update(v for v in (value, re.sub(r"\s*\([^)]*\)", "", value).strip()) if len(v) > 1)
        for value in sorted(wanted, key=len, reverse=True):
            for found in re.finditer(r"(?<!\w)" + re.escape(value) + r"(?!\w)", text, re.IGNORECASE):
                if all(m is None for m in marks[found.start():found.end()]):
                    marks[found.start():found.end()] = [kind] * (found.end() - found.start())

    mark(asked, "q")
    mark(source_names, "s")
    mark(target_names, "t")
    mark(recorded, "r")
    out = []
    for character, kind in zip(text, marks):
        if out and out[-1][1] == kind:
            out[-1][0] += character
        else:
            out.append([character, kind])
    return out


def _quotes(provenance, source_names, target_names, asked, recorded):
    """Một dòng cho mỗi (bản ghi, câu): cùng câu ở hai trường chỉ hiện một lần, ghi đủ các trường."""
    grouped = {}
    for item in provenance:
        grouped.setdefault((item.get("record_id", ""), item.get("evidence", "")), []).append(item)
    return [{"segments": segments(sentence, source_names, target_names, asked, recorded), "record": record,
             "field": ", ".join(dict.fromkeys(i.get("field", "") for i in items)), "method": items[0].get("method", ""),
             "confidence": max((i.get("confidence") or 0) for i in items)}
            for (record, sentence), items in grouped.items()]


def _edge(relation, source, target, attributes, provenance, nodes, asked):
    attributes = attributes or {}
    facts = [[FACT_LABELS.get(k, k), str(v)] for k, v in attributes.items() if v and k != "conflicts"]
    conflicts = [[FACT_LABELS.get(k, k), "; ".join(str(v) for v in values)]
                 for k, values in (attributes.get("conflicts") or {}).items()]
    recorded = [attributes[k] for k in ("role", "position") if attributes.get(k)]
    quotes = _quotes(provenance or [], [nodes[source]["name"], *nodes[source]["aliases"]],
                     [nodes[target]["name"], *nodes[target]["aliases"]], asked, recorded)
    return {"source": source, "target": target, "relation": relation, "label": nl.step_label(relation), "facts": facts,
            "conflicts": conflicts, "confidence": max((q["confidence"] for q in quotes), default=None), "evidence": quotes}


def _node(node):
    return {"name": node.get("name") or node.get("node_id"), "type": node.get("node_type"),
            "aliases": list(node.get("aliases") or [])}


def path_view(result, start, chain, ontology, filters=None):
    """View của một câu trả lời theo chuỗi quan hệ: cột 0 là node xuất phát, mỗi bước thêm một cột, cột cuối là kết quả."""
    graph = result["graph"]
    nodes = {n["node_id"]: _node(n) for n in graph["nodes"]}
    start_id = start["node_id"]
    nodes.setdefault(start_id, _node(start))
    asked = [f["value"] for f in filters or []]

    layers, back = [[start_id]], []
    for step in chain:
        reverse, relation = step.startswith("^"), step.lstrip("^")
        symmetric = bool((ontology.relations.get(relation) or {}).get("symmetric"))
        previous, found = set(layers[-1]), {}
        for edge in graph["edges"]:
            if edge["relation_type"] != relation:
                continue
            ends = [(edge["source_id"], edge["target_id"]), (edge["target_id"], edge["source_id"])]
            for near, far in ends if symmetric else ends[1:] if reverse else ends[:1]:
                if near in previous and far != start_id:
                    found.setdefault(far, []).append((edge["id"], near))
        layers.append(list(found))
        back.append(found)

    answers = [row["node_id"] for row in result["rows"]]
    if layers[1:]:
        layers[-1] = [i for i in answers if i in back[-1]]
    # bỏ node trung gian không dẫn tới kết quả nào
    for column in range(len(chain) - 1, 0, -1):
        used = {near for far in layers[column + 1] for _, near in back[column][far]}
        layers[column] = [i for i in layers[column] if i in used]

    by_id = {e["id"]: e for e in graph["edges"]}
    links, used_edges = [], {}
    for column, step in enumerate(chain):
        for far in layers[column + 1]:
            for edge_id, near in back[column][far]:
                if near not in layers[column]:
                    continue
                edge = by_id[edge_id]
                used_edges[edge_id] = _edge(edge["relation_type"], edge["source_id"], edge["target_id"],
                                            edge["attributes"], edge["provenance"], nodes, asked)
                links.append({"edge": edge_id, "from": f"{column}:{near}", "to": f"{column + 1}:{far}",
                              "forward": edge["source_id"] == near})

    columns = [{"head": None if i == 0 else nl.step_label(chain[i - 1]),
                "groups": [{"head": None, "slots": [{"slot": f"{i}:{n}", "node": n} for n in layer]}]}
               for i, layer in enumerate(layers)]

    items = []
    for row in result["rows"]:
        slot, trail, frontier = f"{len(chain)}:{row['node_id']}", [], {f"{len(chain)}:{row['node_id']}"}
        for column in range(len(chain), 0, -1):
            step_links = [link for link in links if link["to"] in frontier]
            trail = [link["edge"] for link in step_links] + trail
            frontier = {link["from"] for link in step_links}
        meta = []
        for f in filters or []:
            values = (row.get("filter_values") or {}).get(f["attribute"])
            if values:
                meta.append("; ".join(str(v) for v in values))
        if row.get("attribute") is not None:
            meta.append(str(row["attribute"]))
        items.append({"slot": slot, "node": row["node_id"], "meta": meta, "confidence": row.get("confidence"),
                      "edges": list(dict.fromkeys(trail)), "group": None})
    return {"nodes": nodes, "edges": used_edges, "columns": columns, "links": links, "items": items, "start": start_id,
            "query": "", "grouped": False}


def star_view(start, records, asked=(), query="", first_types=(), last_relations=()):
    """View các quan hệ trực tiếp quanh một node. Quan hệ đi VÀO node nằm cột trái, đi RA nằm cột phải.

    records: dòng của STAR_CYPHER. query: chữ điền sẵn vào ô tìm (lọc danh sách theo tên và câu bằng chứng).
    Thứ tự nhóm: có node thuộc first_types trước, quan hệ trong last_relations sau, rồi nhóm đông trước."""
    start_id = start["node_id"]
    nodes = {start_id: _node(start)}
    edges, groups = {}, {}
    for record in records:
        other = record["node_id"]
        nodes.setdefault(other, _node(record))
        relation, outgoing = record["relation"], bool(record["outgoing"])
        source, target = (start_id, other) if outgoing else (other, start_id)
        edges[record["edge_id"]] = _edge(relation, source, target, json.loads(record["attributes_json"] or "{}"),
                                         json.loads(record["provenance_json"] or "[]"), nodes, asked)
        groups.setdefault((outgoing, relation), {}).setdefault(other, []).append(record["edge_id"])

    center = f"c:{start_id}"
    sides, links, items = {False: [], True: []}, [], []
    def order(group):
        (_, relation), members = group
        wanted = not first_types or any(nodes[i]["type"] in first_types for i in members)
        return (not wanted, relation in last_relations, -len(members), relation)

    for (outgoing, relation), members in sorted(groups.items(), key=order):
        head = nl.step_label(relation if outgoing else "^" + relation)
        slots = []
        for other, edge_ids in members.items():
            slot = f"{'o' if outgoing else 'i'}:{relation}:{other}"
            slots.append({"slot": slot, "node": other})
            for edge_id in edge_ids:
                links.append({"edge": edge_id, "from": center if outgoing else slot, "to": slot if outgoing else center,
                              "forward": True})
            meta = list(dict.fromkeys(v for edge_id in edge_ids for label, v in edges[edge_id]["facts"]
                                      if label in (FACT_LABELS["role"], FACT_LABELS["position"])))
            confidences = [edges[e]["confidence"] for e in edge_ids if edges[e]["confidence"] is not None]
            items.append({"slot": slot, "node": other, "meta": meta, "confidence": max(confidences, default=None),
                          "edges": edge_ids, "group": head})
        sides[outgoing].append({"head": head, "slots": slots})

    columns = []
    if sides[False]:
        columns.append({"head": "Đi vào node này", "groups": sides[False]})
    columns.append({"head": None, "groups": [{"head": None, "slots": [{"slot": center, "node": start_id}]}]})
    if sides[True]:
        columns.append({"head": "Đi ra từ node này", "groups": sides[True]})
    return {"nodes": nodes, "edges": edges, "columns": columns, "links": links, "items": items, "start": start_id,
            "query": query, "grouped": True}


def inferred_view(inferred, start):
    """View của phần SUY cấp trên / cấp dưới qua tổ chức (engine.infer_hierarchy): cột 0 node được hỏi, cột 1 các tổ chức,
    cột 2 những người suy ra, nhóm theo căn cứ ("chức vụ thấp hơn", "cùng tổ chức, chưa rõ chức vụ hiện tại"...).
    Mỗi dòng mang hai cạnh làm bằng chứng: chức vụ của người được hỏi và của người đó ở cùng tổ chức."""
    graph = inferred["graph"]
    start_id = start["node_id"]
    nodes = {n["node_id"]: _node(n) for n in graph["nodes"]}
    nodes.setdefault(start_id, _node(start))
    edges, touching = {}, {}
    for edge in graph["edges"]:
        edges[edge["id"]] = _edge(edge["relation_type"], edge["source_id"], edge["target_id"], edge["attributes"],
                                  edge["provenance"], nodes, ())
        for end in (edge["source_id"], edge["target_id"]):
            touching.setdefault(end, []).append(edge)

    def between(a, b):
        return [e for e in touching.get(a, []) if {e["source_id"], e["target_id"]} == {a, b}]

    orgs = list(dict.fromkeys(v["org_id"] for row in inferred["rows"] for v in row["via"]))
    links, items, groups = [], [], {}
    for org in orgs:
        for edge in between(start_id, org):
            links.append({"edge": edge["id"], "from": f"0:{start_id}", "to": f"1:{org}",
                          "forward": edge["source_id"] == start_id})
    for row in inferred["rows"]:
        slot = f"2:{row['node_id']}"
        groups.setdefault(row["label"], []).append({"slot": slot, "node": row["node_id"]})
        trail, meta = [], []
        for via in row["via"]:
            trail += [e["id"] for e in between(start_id, via["org_id"])]
            for edge in between(row["node_id"], via["org_id"]):
                trail.append(edge["id"])
                links.append({"edge": edge["id"], "from": f"1:{via['org_id']}", "to": slot,
                              "forward": edge["source_id"] == via["org_id"]})
            meta.append(f"{via['role'] or 'chưa rõ chức vụ'} · {via['org']}")
        items.append({"slot": slot, "node": row["node_id"], "meta": meta, "confidence": row.get("confidence"),
                      "edges": list(dict.fromkeys(trail)), "group": row["label"]})
    columns = [{"head": None, "groups": [{"head": None, "slots": [{"slot": f"0:{start_id}", "node": start_id}]}]},
               {"head": "Tổ chức", "groups": [{"head": None, "slots": [{"slot": f"1:{o}", "node": o} for o in orgs]}]},
               {"head": "cấp dưới (suy ra)" if inferred["direction"] == "down" else "cấp trên (suy ra)",
                "groups": [{"head": head, "slots": slots} for head, slots in groups.items()]}]
    return {"nodes": nodes, "edges": edges, "columns": columns, "links": links, "items": items, "start": start_id,
            "query": "", "grouped": True}


def star_records(store, node_id, min_confidence=0.0, limit=STAR_LIMIT):
    """(dòng quan hệ quanh node, còn bị cắt không)."""
    rows = [dict(r) for r in store.read(STAR_CYPHER, {"node_id": node_id, "min_confidence": float(min_confidence),
                                                      "limit": limit + 1})]
    return rows[:limit], len(rows) > limit


def mentions(records, word):
    """Số dòng quan hệ có câu bằng chứng nhắc tới `word` (đúng ranh giới từ, không phân biệt hoa thường)."""
    pattern = re.compile(r"(?<!\w)" + re.escape(_nfc(word)) + r"(?!\w)", re.IGNORECASE)
    return sum(any(pattern.search(_nfc(p.get("evidence"))) for p in json.loads(r["provenance_json"] or "[]"))
               for r in records)


def filter_words(filters):
    """Giá trị lọc của kế hoạch (chức vụ, vị trí) để đánh dấu trong câu bằng chứng."""
    return [f["value"] for f in filters or [] if f["attribute"] in edgefilter.FILTER_ATTRIBUTES]


# ---------------------------------------------------------------------------------------------------
# Ai đã hiểu câu hỏi: các bước của chế độ Cân bằng (ranker.rank_parse) và từ khóa bộ luật nhận ra

SPAN_KINDS = {"entity": "thực thể", "relation": "từ chỉ quan hệ", "filter": "chức vụ ghi trên cạnh",
              "attribute": "thuộc tính được hỏi", "overview": "hỏi chung"}


def marked_question(question, spans):
    """[[đoạn, loại]] của câu hỏi; loại là kind của Plan.spans hoặc None. Đoạn không còn khớp chữ trong câu thì bỏ qua."""
    text = _nfc(question).strip()
    out, at = [], 0
    for span in sorted(spans or (), key=lambda s: (s["start"], -s["end"])):
        start, end = span["start"], span["end"]
        if start < at or text[start:end] != _nfc(span.get("text")):
            continue
        if start > at:
            out.append([text[at:start], None])
        out.append([text[start:end], span["kind"]])
        at = end
    if at < len(text):
        out.append([text[at:], None])
    return out


def _decimal(value):
    return f"{value:.2f}".replace(".", ",")


def route_steps(route, mode, use_llm):
    """{"title", "steps": [{"name", "state", "note"}]} cho dòng "ai đã hiểu câu hỏi". state: won (bước chốt kế hoạch),
    passed (đã chạy, chuyển tiếp), idle (không cần tới), off (tắt ở chế độ đang chọn)."""
    route = route or {}
    stage, why = route.get("stage"), route.get("why")
    if mode != "rank":
        return {"title": "LLM tự lập kế hoạch",
                "steps": [{"name": "LLM lập kế hoạch", "state": "won",
                           "note": "chế độ Chỉ LLM: không qua bộ luật và xếp hạng"}]}
    margin, threshold, options = route.get("margin"), route.get("threshold"), route.get("options")
    gap = (f"biên {_decimal(margin)} {'≥' if margin >= threshold else '<'} ngưỡng {_decimal(threshold)}"
           if margin is not None and threshold is not None else None)
    rules = {"name": "Bộ luật", "state": "passed",
             "note": "cách đọc cuối là của luật" if route.get("rule_used")
             else "đọc ra cách khác" if route.get("rule_read") else "không đọc được câu này"}
    rank = {"name": "Xếp hạng + reranker" if stage == "ranker_rerank" else "Xếp hạng cách đọc", "state": "passed",
            "note": gap or ""}
    later = ({"state": "idle", "note": "không cần"} if use_llm else {"state": "off", "note": "tắt ở chế độ này"})
    pick = {"name": "LLM chọn cách đọc", **later}
    plan = {"name": "LLM lập kế hoạch", **later}
    knn_info = route.get("knn") or {}
    example = {"name": "Câu ví dụ gần nhất", "state": "idle", "note": "không cần"}
    if knn_info:
        example.update(state="passed", note=f"chưa đủ giống ({_decimal(knn_info['sim'])}, {knn_info['share']:.0%} phiếu)")

    if stage == "rules":
        rules["state"] = "won"
        if why == "guard":
            title, rank["note"] = "Bộ luật trả lời", "đề xuất bỏ bớt ý luật đã đọc rõ, nên giữ cách của luật"
        else:
            title = "Bộ luật trả lời"
            rank["note"] = (gap + ", chưa đủ chắc") if gap else rank["note"]
    elif stage in ("ranker", "ranker_rerank"):
        rank["state"] = "won"
        rank["note"] = (gap + ", tự quyết") if gap else "tự quyết"
        title = "Xếp hạng tự quyết, không gọi LLM"
    elif stage == "knn":
        near = (route.get("neighbours") or [{}])[0]
        example["state"] = "won"
        example["note"] = (f"giống «{near.get('q', '')}» ({_decimal(knn_info.get('sim', 0))}, "
                           f"{knn_info.get('share', 0):.0%} phiếu)")
        rank["note"] = (gap + ", chưa đủ chắc") if gap else "chưa đủ chắc"
        title = "Hiểu theo câu ví dụ gần nhất, không gọi LLM"
    elif stage == "ranker_e":
        pick["state"], pick["note"] = "won", f"chọn 1 trong {options} cách đọc" if options else "đã chọn"
        rank["note"] = ("câu có phủ định hoặc từ nhiều nghĩa" if why == "unsafe" else gap or "chưa đủ chắc")
        title = f"LLM chọn 1 trong {options} cách đọc xếp hạng đưa lên" if options else "LLM chọn cách đọc"
    else:  # llm
        plan["state"], plan["note"] = "won", "tự viết chuỗi quan hệ từ câu hỏi"
        if why == "no_entity":
            rank.update(state="idle", note="cần thực thể để sinh cách đọc")
        elif why == "no_candidates":
            rank["note"] = "không có cách đọc nào hợp kiểu"
        elif why == "none_chosen":
            rank["note"] = gap or rank["note"]
            pick.update(state="passed", note="không cách đọc nào hợp")
        title = "LLM tự lập kế hoạch"
    return {"title": title, "steps": [rules, rank, example, pick, plan]}
