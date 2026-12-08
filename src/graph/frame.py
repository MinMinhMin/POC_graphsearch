"""Hiểu câu theo khung: TRÍCH cụm từ trong câu, GẮN vào graph, rồi ĐIỀN vào cạnh và kiểm trên dữ liệu thật.

1. Trích (LLM): chỉ chép lại cụm CÓ TRONG CÂU, không chọn tên quan hệ của ontology:
     entity        tên thực thể đã biết
     hops          các bước đi từ thực thể tới đáp án; mỗi bước là cụm chỉ quan hệ ("làm việc ở", "con trai", "công ty con"),
                   phía nào đứng làm chủ ngữ khi đọc thành câu "A <cụm> B", chức vụ giới hạn bước đó, giới tính của phía cần tìm
     answer_kind   danh từ chỉ loại đáp án ("công ty", "diễn viên")
   Việc này không phụ thuộc lược đồ, nên sau này thay được bằng mô hình nhỏ chạy local (log ở GRAPH_FRAME_LOG).
2. Gắn (không LLM, không luật riêng):
     tên → node theo chỉ mục tên (khớp dấu: nl.accents_fit); trùng tên thì để engine hỏi lại như mọi bộ phân tích khác
     cụm quan hệ → bước có chiều, chấm theo từ vựng có sẵn trong lexicon: nhãn hai chiều (relations.*.label), danh từ bước
                   (relations.*.step), cues, meaning, và các mẫu danh từ/động từ (schema_linker)
     chiều: lấy từ vai chủ ngữ ở bước 1 và loại node hai đầu trong ontology
     chức vụ → giá trị lọc trên cạnh của đúng quan hệ đó
3. Điền vào cạnh: mọi tổ hợp bước hợp kiểu được chạy thử trên graph từ node xuất phát; tổ hợp có cạnh thật được ưu tiên.
   Tổ hợp sát điểm nhau thì đưa ra làm phương án khác, không tự chọn thầm.

Kết quả là nl.Plan như mọi bộ phân tích khác; engine, query.py và các chốt an toàn (cựu chức vụ, phủ định) dùng chung.
"""
import itertools
import json
import os
import re
import unicodedata
from pathlib import Path

from src.graph import edgefilter, nl, query, resolve, schema_linker, semantic, vn_nlp

LOG_ENV = "GRAPH_FRAME_LOG"
BEAM = 4          # số bước có chiều giữ lại cho mỗi cụm quan hệ
MAX_HOPS = 3
CLOSE = 0.15      # tổ hợp kém tổ hợp đầu không quá chừng này thì đưa ra làm phương án khác

KINDS = {"người": {"Person"}, "tổ chức": {"Organization", "Company"}, "địa điểm": {"Location"}}

EXTRACT_SYSTEM = """Bạn phân tích câu hỏi tiếng Việt về người, tổ chức, địa điểm và quan hệ giữa chúng.
KHÔNG trả lời câu hỏi. KHÔNG tự đặt tên quan hệ. Chỉ CHÉP LẠI các cụm từ có trong câu. Trả về đúng một object JSON:
{"intent": "relation" | "overview" | "attribute" | "out_of_scope",
 "entity": "<tên riêng của thực thể đã biết, chép đúng như trong câu>",
 "entity_kind": "người" | "tổ chức" | "địa điểm" | null,
 "hops": [{"phrase": "<cụm từ nói quan hệ của bước này, chép đúng>",
           "subject": "known" | "answer",
           "role": "<chức vụ, vị trí hoặc thành tích giới hạn bước này, chép đúng; không có thì null>",
           "gender": "nam" | "nữ" | null}],
 "answer_kind": "<danh từ chỉ loại của đáp án, chép đúng; không có thì null>",
 "attribute": "<cụm chỉ thuộc tính được hỏi, chép đúng; không có thì null>",
 "negated": true | false,
 "former": true | false}

Cách điền:
- intent relation: hỏi người/tổ chức/địa điểm nối với thực thể qua một hay nhiều quan hệ. overview: chỉ hỏi chung về thực thể
  ("X là ai?"). attribute: hỏi thuộc tính của chính thực thể (sinh năm nào, bao nhiêu tuổi, doanh thu). out_of_scope: câu không
  hỏi về thực thể có tên nào.
- hops đi từ thực thể đã biết tới đáp án, mỗi phần tử là một bước; bước sau đi tiếp từ kết quả của bước trước.
- phrase là động từ hoặc danh từ chỉ quan hệ ("làm việc ở", "thành lập", "con trai", "vợ", "công ty con", "đồng đội").
  Không chép tên riêng, từ hỏi ("ai", "nào", "đâu"), chức vụ hay danh từ chỉ loại đáp án vào phrase.
- subject: đọc bước thành câu "A <phrase> B" (danh từ thì đọc "A là <phrase> của B"). "known" khi A là phía đã biết (thực thể,
  hoặc kết quả bước trước); "answer" khi A là phía cần tìm.
- role: chỉ khi câu giới hạn theo chức vụ, vị trí, thành tích ("chủ tịch", "thủ môn", "huy chương vàng").
- answer_kind: danh từ chung chỉ loại đáp án ("công ty nào", "những diễn viên nào"); nó không phải role.
- gender: giới tính của phía cần tìm ở bước đó khi cụm nói rõ (con trai, con gái, vợ, chồng, mẹ, cha, anh trai, chị gái).
- negated: true khi câu hỏi về quan hệ KHÔNG có ("chưa cưới ai", "không làm việc ở đâu").
- former: true khi câu hỏi về chức vụ hay quan hệ đã thôi ("cựu chủ tịch", "nguyên giám đốc").

Ví dụ:
"Ai làm việc tại công ty A?" -> {"intent": "relation", "entity": "công ty A", "entity_kind": "tổ chức", "hops": [{"phrase": "làm việc tại", "subject": "answer", "role": null, "gender": null}], "answer_kind": null, "attribute": null, "negated": false, "former": false}
"Con trai của ông B là ai?" -> {"intent": "relation", "entity": "ông B", "entity_kind": "người", "hops": [{"phrase": "con trai", "subject": "answer", "role": null, "gender": "nam"}], "answer_kind": null, "attribute": null, "negated": false, "former": false}
"Chủ tịch của tập đoàn C là ai?" -> {"intent": "relation", "entity": "tập đoàn C", "entity_kind": "tổ chức", "hops": [{"phrase": "của", "subject": "answer", "role": "Chủ tịch", "gender": null}], "answer_kind": null, "attribute": null, "negated": false, "former": false}
"Người D từng học ở trường nào?" -> {"intent": "relation", "entity": "Người D", "entity_kind": "người", "hops": [{"phrase": "học ở", "subject": "known", "role": null, "gender": null}], "answer_kind": "trường", "attribute": null, "negated": false, "former": false}
"Những công ty con của tập đoàn E có trụ sở ở đâu?" -> {"intent": "relation", "entity": "tập đoàn E", "entity_kind": "tổ chức", "hops": [{"phrase": "công ty con", "subject": "answer", "role": null, "gender": null}, {"phrase": "có trụ sở ở", "subject": "known", "role": null, "gender": null}], "answer_kind": null, "attribute": null, "negated": false, "former": false}
"F sinh năm nào?" -> {"intent": "attribute", "entity": "F", "entity_kind": null, "hops": [], "answer_kind": null, "attribute": "sinh năm", "negated": false, "former": false}"""


class FrameError(nl.ParseError):
    pass


# ---------- 1. Trích ----------

def _text(value):
    return value.strip() if isinstance(value, str) and value.strip() else None


def _in_question(phrase, question):
    """Cụm có nằm trong câu không (so trên chữ đã bỏ dấu, chữ thường): LLM chỉ được chép, không được bịa."""
    want = " ".join(resolve.folded_words(phrase))
    return bool(want) and want in " ".join(resolve.folded_words(question))


def _surface(phrase, question):
    """Đoạn của câu hỏi có cùng chữ (đã bỏ dấu) với `phrase`, giữ nguyên cách người dùng gõ; None nếu không có.

    LLM hay tự thêm dấu cho tên gõ không dấu, và thêm sai ("ngoc bao" thành "ngọc bão"): tên phải tra theo chữ người dùng gõ."""
    want = resolve.folded_words(phrase)
    words = list(nl.WORD.finditer(unicodedata.normalize("NFC", question)))
    folded = [resolve.fold(w.group().lower()) for w in words]
    for i in range(len(words) - len(want) + 1):
        if want and folded[i:i + len(want)] == want:
            return question[words[i].start():words[i + len(want) - 1].end()]
    return None


def extract(question, client):
    """Khung đã kiểm hình thức (dict). Lỗi hình thức là FrameError; intent out_of_scope là OutOfScope."""
    data = client.complete_json(EXTRACT_SYSTEM, f"Câu hỏi: {question.strip()}")
    if not isinstance(data, dict):
        raise FrameError("bộ trích trả về không phải object JSON")
    intent = data.get("intent")
    if intent == "out_of_scope":
        raise nl.OutOfScope("câu hỏi không hỏi về thực thể nào trong graph")
    if intent not in ("relation", "overview", "attribute"):
        raise FrameError(f"intent không hợp lệ: {intent!r}")
    entity = _text(data.get("entity"))
    if not entity:
        raise FrameError("bộ trích không tìm ra thực thể đã biết")
    if not _in_question(entity, question):
        raise FrameError(f'thực thể "{entity}" không có trong câu hỏi')
    entity = _surface(entity, question) or entity
    hops = []
    for hop in data.get("hops") or []:
        if not isinstance(hop, dict):
            raise FrameError("hops phải là danh sách object")
        phrase = _text(hop.get("phrase"))
        if not phrase:
            raise FrameError("có bước không có cụm quan hệ")
        if not set(resolve.folded_words(phrase)) <= set(resolve.folded_words(question)):
            raise FrameError(f'cụm "{phrase}" không có trong câu hỏi')
        if hop.get("subject") not in ("known", "answer"):
            raise FrameError(f'bước "{phrase}": subject phải là known hoặc answer')
        role = _text(hop.get("role"))
        if role and not _in_question(role, question):
            raise FrameError(f'chức vụ "{role}" không có trong câu hỏi')
        gender = hop.get("gender") if hop.get("gender") in ("nam", "nữ") else None
        hops.append({"phrase": phrase, "subject": hop["subject"], "role": role, "gender": gender})
    if intent == "relation" and not hops:
        raise FrameError("câu hỏi quan hệ nhưng bộ trích không ra bước nào")
    if len(hops) > MAX_HOPS:
        raise FrameError(f"chuỗi dài quá {MAX_HOPS} bước")
    kind = data.get("entity_kind") if data.get("entity_kind") in KINDS else None
    return {"intent": intent, "entity": entity, "entity_kind": kind, "hops": hops,
            "answer_kind": _text(data.get("answer_kind")), "attribute": _text(data.get("attribute")),
            "negated": bool(data.get("negated")), "former": bool(data.get("former"))}


# ---------- 2. Gắn quan hệ ----------

def _words(text):
    """Từ nội dung (đã bỏ dấu), bỏ hư từ."""
    filler = {resolve.fold(w) for w in vn_nlp.NLP["filler"]}
    return {w for w in resolve.folded_words(text) if w not in filler}


class StepScorer:
    """Chấm mức khớp giữa một cụm quan hệ và một bước CÓ CHIỀU, chỉ dựa trên từ vựng có sẵn của lexicon và ontology."""

    def __init__(self, ontology):
        self.ontology = ontology
        self.schema = schema_linker.SchemaGraph(ontology)
        self.docs = {}
        for name, rel in ontology.relations.items():
            lexicon = semantic.LEXICON["relations"].get(name, {})
            labels = tuple(semantic.RELATION_LABELS.get(name, ("", "")))
            steps = tuple(semantic.STEP_NOUNS.get(name, ("", "")))
            shared = " ".join([rel.get("meaning") or "", *lexicon.get("cues", ())])
            # khóa: (quan hệ, chiều đi từ phía đã biết, chủ ngữ là nguồn?)
            for reverse in (False, True):
                step_noun = steps[1] if reverse else steps[0]
                for subject_is_source in (True, False):
                    label = labels[0] if subject_is_source else labels[1]
                    self.docs[(name, reverse, subject_is_source)] = (_words(label), _words(step_noun), _words(shared))

    def score(self, phrase, subject):
        """{(bước, ...): điểm 0..1}. subject: "known" | "answer" (vai chủ ngữ của phía đã biết khi đọc "A <cụm> B").

        Thường mỗi cụm là một bước; cụm mà lexicon khai là nhiều bước ("đồng nghiệp" = works_for rồi ^works_for) thì là cả chuỗi đó."""
        words = _words(phrase)
        accented = vn_nlp.has_diacritics(phrase)
        relation = self.schema.lexical_scores(phrase, not accented)
        top = max(relation.values(), default=0) or 1.0
        alias = self.schema.alias_scores(phrase, accented)
        out = {}
        for name in self.ontology.relations:
            symmetric = semantic.is_symmetric(name, self.ontology)
            for reverse in ((False,) if symmetric else (False, True)):
                # đi xuôi: phía đã biết là nguồn; chủ ngữ là phía đã biết thì chủ ngữ là nguồn
                subject_is_source = (subject == "known") != reverse
                if symmetric:
                    subject_is_source = True
                label, step_noun, shared = self.docs[(name, reverse, subject_is_source)]
                directed = max(_cover(words, label), _cover(words, step_noun))
                total = 0.45 * relation.get(name, 0) / top + 0.35 * directed + 0.2 * (1.0 if alias.get(name) else 0.0)
                if words and words <= shared and not relation.get(name):
                    total = max(total, 0.3)
                if total > 0:
                    out[(("^" if reverse else "") + name,)] = round(total, 4)
        low = vn_nlp.norm(phrase)
        for pattern, options in semantic.ORG_NOUNS:
            if any(m.start() == 0 and m.end() == len(low) for m in vn_nlp.finditer(pattern, low, accented)):
                for option in options:
                    if len(option) > 1 and all(s.lstrip("^") in self.ontology.relations for s in option):
                        out[tuple(option)] = max(out.get(tuple(option), 0), 0.9)
        return out


def _cover(words, doc):
    """Tỉ lệ từ của cụm có trong tài liệu."""
    return len(words & doc) / len(words) if words and doc else 0.0


def _answer_types(answer_kind):
    if not answer_kind:
        return frozenset()
    low = unicodedata.normalize("NFC", answer_kind).lower()
    types = {t for t, pattern in semantic.TYPE_HEADS.items() if re.search(rf"(?<!\w)(?:{pattern})(?!\w)", low)}
    if "Organization" in types:
        types.add("Company")
    return frozenset(types)


# ---------- 3. Điền vào cạnh ----------

def store_evidence(store, ontology, min_confidence=0):
    """evidence(node_ids, chain, filters, node_filters) -> số node đáp án khác nhau trên graph (lấy max qua các node xuất phát)."""
    def count(node_ids, chain, filters, node_filters):
        best = 0
        for node_id in node_ids:
            cypher = query.chain_to_count_cypher(chain, {query.NODE_ID_PARAM: node_id}, ontology, filters, node_filters,
                                                 min_confidence)
            params = {query.NODE_ID_PARAM: node_id, **query.filter_params(filters),
                      **query.node_filter_params(node_filters), **query.confidence_params(min_confidence)}
            rows = store.read(cypher, params)
            best = max(best, rows[0]["n_kept"] if rows else 0)
        return best
    return count


def graph_evidence(graph, ontology):
    """Như store_evidence nhưng chạy trên graph trong bộ nhớ (test, bộ silver)."""
    adjacency = query.adjacency(graph)

    def count(node_ids, chain, filters, node_filters):
        return max((len(query.traverse(graph, chain, {query.NODE_ID_PARAM: i}, ontology, adjacency, filters, node_filters))
                    for i in node_ids), default=0)
    return count


def _filter_table(index):
    """{khóa giá trị: {(quan hệ, thuộc tính)}} từ giá trị thật trên cạnh."""
    table = {}
    for value in getattr(index, "filter_values", lambda: [])():
        table.setdefault(value["key"], set()).add((value["relation"], value["attribute"]))
    return table


def _role_filter(role, step_index, step, table, ontology):
    """(bộ lọc, có trên cạnh thật không) cho chức vụ ở một bước, hoặc None khi quan hệ không lọc được."""
    name = step.lstrip("^")
    attributes = edgefilter.relation_attributes(name, ontology)
    if not attributes:
        return None
    key = edgefilter.key(role)
    seen = [a for (r, a) in table.get(key, ()) if r == name and a in attributes]
    attribute = seen[0] if seen else attributes[0]
    return {"step": step_index, "attribute": attribute, "value": role}, bool(seen)


def _start(entity, index, kind):
    """Ứng viên node cho tên thực thể. Tên gõ có dấu khớp sau khi bỏ dấu thì dấu phải khớp (nl.accents_fit)."""
    status, candidates = resolve.resolve(index, entity)
    if vn_nlp.has_diacritics(entity):
        candidates = [c for c in candidates
                      if c.get("match") != "folded" or nl.accents_fit(entity, c.get("matched") or c["name"])]
    if not candidates:
        raise FrameError(f'không tìm thấy "{entity}" trong graph')
    if kind:
        candidates = resolve.prefer_types(candidates, KINDS[kind])
    return candidates


def _log(question, frame, plan, error=None):
    path = os.environ.get(LOG_ENV)
    if not path:
        return
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    row = {"question": question, "frame": frame, "error": error,
           "plan": plan.as_dict() if plan is not None else None}
    with Path(path).open("a", encoding="utf-8") as out:
        out.write(json.dumps(row, ensure_ascii=False) + "\n")


def frame_parse(question, client, ontology, index, evidence=None):
    """nl.Plan từ câu hỏi: trích bằng LLM, gắn và điền cạnh tại chỗ. evidence: store_evidence / graph_evidence hoặc None."""
    question = unicodedata.normalize("NFC", question.strip())
    frame = extract(question, client)
    try:
        plan = ground(question, frame, ontology, index, evidence)
    except Exception as error:
        _log(question, frame, None, str(error))
        raise
    _log(question, frame, plan)
    return plan


def ground(question, frame, ontology, index, evidence=None):
    if frame["negated"]:
        raise nl.OutOfScope("câu hỏi phủ định một quan hệ: graph chỉ ghi quan hệ đang có, không trả lời được phần phủ định")
    if frame["former"]:
        raise nl.OutOfScope("câu hỏi nói chức vụ hay quan hệ đã thôi; graph chưa lọc theo thời gian (start_date, end_date)")
    candidates = _start(frame["entity"], index, frame["entity_kind"])
    start_types = {c["node_type"] for c in candidates}
    explain = f'thực thể "{frame["entity"]}"'
    if frame["intent"] == "overview":
        return nl.Plan(frame["entity"], [], "frame", candidates=candidates, intent="overview",
                       explanation=f"{explain}; hỏi chung: xem các quan hệ quanh nó")
    if frame["intent"] == "attribute":
        found = nl._attribute(frame["attribute"] or question)
        if not found:
            raise FrameError(f'không nhận ra thuộc tính "{frame["attribute"]}"')
        return nl.Plan(frame["entity"], [], "frame", candidates=candidates, intent="attribute", attribute=found[0],
                       explanation=f"{explain}; thuộc tính {found[1]}")

    scorer = StepScorer(ontology)
    table = _filter_table(index)
    options = []
    for hop in frame["hops"]:
        scores = scorer.score(hop["phrase"], hop["subject"])
        if hop["role"]:
            # "chủ tịch của X": cụm quan hệ chỉ là "của"; quan hệ là quan hệ có giá trị chức vụ đó trên cạnh thật
            for relation, _ in table.get(edgefilter.key(hop["role"]), ()):
                for step in (relation, "^" + relation):
                    scores[(step,)] = max(scores.get((step,), 0), 0.5)
        scored = sorted(scores.items(), key=lambda kv: -kv[1])[:BEAM]
        if not scored:
            raise FrameError(f'cụm "{hop["phrase"]}" không khớp quan hệ nào của graph')
        options.append(scored)

    wanted = _answer_types(frame["answer_kind"])
    node_ids = [c["node_id"] for c in candidates[:5]]
    has_gender = bool(getattr(index, "has_gender", lambda: False)())
    combos = []
    for picks in itertools.product(*options):
        chain = [step for steps, _ in picks for step in steps]
        if nl.check_chain(chain, ontology, start_types) is not None:
            continue
        text = sum(score for _, score in picks) / len(picks)
        filters, node_filters, role_ok, usable = [], [], 0.0, True
        ends, offset = [], 0  # vị trí bước cuối của mỗi cụm trong chuỗi
        for steps, _ in picks:
            offset += len(steps)
            ends.append(offset - 1)
        for hop, i in zip(frame["hops"], ends):
            step = chain[i]
            if hop["role"]:
                found = _role_filter(hop["role"], i, step, table, ontology)
                if found is None:
                    usable = False  # quan hệ không mang chức vụ: không gắn được bộ lọc thì không dùng tổ hợp này
                    break
                filters.append(found[0])
                role_ok += 1.0 if found[1] else 0.0
            if hop["gender"] and has_gender:
                node_filters.append({"step": i, "attribute": "gender", "value": hop["gender"]})
        if not usable:
            continue
        end_types = set(query.position_types(chain, ontology)[-1])
        type_ok = 0.0 if not wanted else (0.3 if end_types & wanted else -0.3)
        combos.append({"chain": chain, "picks": [steps for steps, _ in picks], "text": text, "type": type_ok, "role": 0.3 * role_ok,
                       "filters": filters, "node_filters": node_filters, "rows": None})
    if not combos:
        raise FrameError("không ghép được chuỗi quan hệ hợp kiểu từ các cụm đã trích "
                         f'({"; ".join(h["phrase"] for h in frame["hops"])})')

    combos.sort(key=lambda c: -(c["text"] + c["type"] + c["role"]))
    for combo in combos[:BEAM * 2]:
        if evidence is not None:
            combo["rows"] = evidence(node_ids, combo["chain"], combo["filters"], combo["node_filters"])
    for combo in combos:
        combo["score"] = combo["text"] + combo["type"] + combo["role"] + (0.5 if combo["rows"] else 0.0)
    combos.sort(key=lambda c: -c["score"])
    best = combos[0]
    names = [s.lstrip("^") for s in best["chain"]]
    close = [c for c in combos[1:] if best["score"] - c["score"] <= CLOSE and [s.lstrip("^") for s in c["chain"]] != names]
    notes = []
    if best["rows"] == 0:
        notes.append("không tổ hợp nào có cạnh thật từ thực thể này; dùng cách đọc khớp từ ngữ nhất")
    if close:
        notes.append("có cách đọc khác sát điểm: xem phương án khác")
    steps = "; ".join(f'"{h["phrase"]}" → {", ".join(s)}' for h, s in zip(frame["hops"], best["picks"]))
    explanation = f"{explain}; {steps}" + (f" ({best['rows']} kết quả trên graph)" if best["rows"] is not None else "")
    for f in best["filters"]:
        explanation += f'; {edgefilter.label(f["attribute"], best["chain"][f["step"]].lstrip("^"))} "{f["value"]}"'
    return nl.Plan(frame["entity"], best["chain"], "frame", candidates=candidates, explanation=explanation, notes=notes,
                   filters=best["filters"], node_filters=best["node_filters"],
                   alternatives=[{"chain": c["chain"], "filters": c["filters"], "node_filters": c["node_filters"]}
                                 for c in close[:2]])
