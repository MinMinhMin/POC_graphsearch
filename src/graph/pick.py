"""Bộ phân tích "pick": LLM chọn từng bước trong danh sách bước có chiều, code kiểm kiểu và dựng chuỗi.

Bộ llm cũ bắt LLM tự viết chuỗi quan hệ có ký hiệu chiều ("works_for", "^subsidiary_of"). Lỗi còn lại của nó
không phải chuỗi sai kiểu (trình kiểm tra bắt được) mà là chuỗi đúng kiểu nhưng sai nghĩa: sai chiều, thiếu hoặc
thừa bước. Ở đây LLM không viết ký hiệu nào. Ontology sinh ra danh sách bước (mỗi quan hệ hai chiều, mỗi chiều có
một nhãn là danh từ chỉ KẾT QUẢ của bước: "nơi làm việc", "người làm việc ở đó", "công ty con", "công ty mẹ"),
LLM chọn các nhãn theo thứ tự đi từ thực thể xuất phát, rồi code đổi nhãn thành chuỗi và kiểm:

  - mỗi bước phải có trong danh sách;
  - danh sách xếp theo loại node ĐANG ĐỨNG (bước đầu chọn từ nhóm loại của thực thể, bước sau từ nhóm loại bước trước cho ra);
    bước đi từ loại node không khớp bị trả lại kèm các bước đi tiếp được từ đó;
  - chuỗi phải đúng kiểu theo ontology và bắt đầu từ loại node của thực thể thật (nl.check_chain);
  - chuỗi phải kết thúc ở loại node mà chính LLM nói câu hỏi đang hỏi (answer_type): chọn nhầm chiều thường đổi
    loại kết quả ("người" thành "công ty"), nên sai này bị bắt và LLM được báo để sửa một lần.

Danh sách bước và ví dụ trong prompt sinh từ ontology; chỉ nhãn danh từ ở STEP_NOUNS (lexicon.yaml) là viết tay, mỗi quan hệ một
dòng (quan hệ mới chưa có dòng thì dùng RELATION_LABELS). Không có cụm từ nào của câu hỏi nằm trong code.
"""
import json
import math
import re

from src.graph import edgefilter, nl, query, semantic, vir2

# (kết quả của bước đi xuôi, kết quả của bước đi ngược) cho từng quan hệ. Nguồn: src/graph/lexicon.yaml (relations.*.step).
STEP_NOUNS = semantic.STEP_NOUNS

# Bước ghép có tên (kiểu Pangu): biến các quan hệ 2 bước hay bị hiểu nhầm ("đồng nghiệp", "đồng hương", "bạn học"...)
# thành một lựa chọn C1, C2... trong menu để LLM chọn trực tiếp thay vì phải tự ghép hai bước.
COMPOUND_SPECS = (
    (("works_for", "^works_for"), "đồng nghiệp (cùng nơi làm việc)"),
    (("member_of", "^member_of"), "người cùng tổ chức"),
    (("born_in", "^born_in"), "đồng hương (cùng nơi sinh)"),
    (("studied_at", "^studied_at"), "bạn học (cùng trường)"),
    (("plays_for", "^plays_for"), "đồng đội (cùng đội)"),
)

SYSTEM = """Bạn chuyển câu hỏi tiếng Việt thành đường đi trên knowledge graph. Không viết Cypher.
Graph có các node (người, công ty, tổ chức, trường, sự kiện...) nối với nhau. Câu hỏi bắt đầu từ MỘT thực thể có tên riêng
trong câu rồi đi qua một hoặc vài BƯỚC; mỗi bước đi từ các node hiện tại sang các node kết quả của bước đó.
Bạn chọn bước trong danh sách người dùng đưa, theo thứ tự, bằng mã bước (S1, S2, ...). Mỗi bước có nhãn là KẾT QUẢ của bước.

Trả về một object JSON, các trường theo đúng thứ tự này:
{"intent": "relation" | "overview" | "attribute" | "out_of_scope",
 "entity": "<tên thực thể xuất phát, chép đúng như trong câu; rỗng nếu out_of_scope>",
 "entity_type": "<một loại node trong danh sách hoặc null>",
 "reading": "<đường đi bằng lời: nhãn từng bước nối bằng ' → ', ví dụ: trường đã học → người từng học ở trường đó>",
 "steps": ["<mã bước>", ...],
 "alt_steps": [["<mã bước>", ...]],
 "answer_type": "<loại node mà câu hỏi đang hỏi, đúng tên loại trong danh sách; null nếu không phải câu quan hệ>",
 "filter": null | {"attribute": "role" | "position", "value": "<cụm chức vụ, thành tích hoặc vị trí, chép đúng như trong câu>"},
 "gender": null | [{"step": <số bước đếm từ 1>, "value": "nam" | "nữ"}],
 "attribute": "<thuộc tính được hỏi: với intent attribute là của thực thể; với intent relation là thuộc tính cần hiện cho mỗi kết quả (\"tuổi của chủ tịch X\" -> \"age\"); không hỏi thì null>",
 "explanation": "<một câu ngắn>"}

Ý định:
- relation: cần đi qua ít nhất một bước. steps KHÔNG được rỗng.
- overview: chỉ hỏi chung về thực thể ("X là ai?", "thông tin về X"). steps rỗng.
- attribute: hỏi một thuộc tính của thực thể, không phải quan hệ (sinh năm nào, doanh thu, địa chỉ). steps rỗng.
- out_of_scope: không nói về thực thể và quan hệ trong graph (thời tiết, tin tức, kiến thức chung).

Cách chọn bước:
1. Xác định thực thể xuất phát, loại node của nó (entity_type) và điều câu hỏi muốn biết (đáp án thuộc loại node nào).
2. Danh sách bước xếp theo loại node đang đứng. Bước đầu tiên chọn từ nhóm "Đang ở <entity_type>"; mỗi bước tiếp theo chọn từ
   nhóm đúng loại node mà bước trước cho ra (sau dấu →). Mỗi ý trong câu hỏi ứng với đúng một bước, chọn bước có NHÃN là cái
   mà ý đó cần. Đừng thêm bước mà câu hỏi không đòi hỏi, đừng bỏ bước trung gian mà câu hỏi nhắc tới.
3. Nhãn có chữ "đó" hay "ở đó" nói về chính node đang đứng, không phải về bước trước: đừng thêm một bước chỉ để tạo ra node "đó".
   Câu chỉ nói một quan hệ từ thực thể ("những người ... X", "... của X") là MỘT bước.
4. Bước cuối phải cho ra đúng loại node mà câu hỏi hỏi (ai, người nào: người; công ty nào: công ty; trường nào: trường...).
5. "Cùng X với B" (cùng trường, cùng đội, cùng công ty...) nghĩa là đi tới X của B rồi sang các node khác cũng thuộc X đó: hai bước.
   "còn ... khác" hoặc "ở đâu nữa" thêm một bước tiếp theo từ những node vừa tìm được.
6. Không bước nào phù hợp thì KHÔNG để steps rỗng với intent relation: dùng overview, attribute hoặc out_of_scope.
7. Bước có ghi "lọc theo role/position" mang thuộc tính trên từng cạnh. Câu hỏi giới hạn theo chức vụ ("chủ tịch", "giám đốc"),
   thành tích ("huy chương vàng") hoặc vị trí ("thủ môn") thì chọn bước đi tới người đó rồi đặt filter; KHÔNG biến chức vụ thành
   bước khác (chủ tịch của công ty là bước "người làm việc ở đó" kèm role "chủ tịch", không phải "chủ sở hữu"). value chép đúng
   cụm trong câu, không thêm "tập đoàn", "công ty". Không có giới hạn như vậy thì filter là null.
8. Giới tính: node người có thể mang giới tính "nam" hoặc "nữ". Câu hỏi nói rõ giới tính của người cần tìm (con trai, con gái, vợ, chồng,
   mẹ, cha, bạn gái, anh trai, chị gái...) thì chọn bước có chiều đúng rồi đặt gender, step là bước cho ra người đó (ông nội: hai bước
   "cha" liên tiếp, cả hai "nam"; bà ngoại: hai bước "cha hoặc mẹ", cả hai "nữ"). "X là con trai của ai?" hỏi CHA MẸ của X: giới tính của X
   là điều đã biết, KHÔNG đặt gender. Không nêu giới tính thì gender là null.
   Mọi từ chỉ người có giới tính đều phải đặt gender, kể cả cha, bố, mẹ, má, anh, chị, em ruột (cha/bố/anh/em trai "nam"; mẹ/má/chị/em gái
   "nữ"): "cha của X" là bước "cha hoặc mẹ" KÈM gender nam, không phải bước trần.
9. Bước ghép sẵn (C1, C2...): có thể chọn trực tiếp một mã C thay vì ghép hai bước S. Nếu cụm từ trong câu thật sự có hai
   cách hiểu hợp lệ khác nhau trong danh sách (ví dụ "đồng nghiệp" có thể là cùng nơi làm việc hoặc người hợp tác), đặt cách hiểu
   chính vào steps và tối đa 1–2 cách hiểu dự phòng hợp kiểu vào alt_steps; khi câu hỏi đã rõ một nghĩa thì để alt_steps là []."""


def _labels(name, ontology):
    nouns = STEP_NOUNS.get(name)
    if nouns:
        return nouns
    labels = nl.RELATION_LABELS.get(name)
    if labels:
        return labels
    return (name.replace("_", " "), "ngược của " + name.replace("_", " "))


def vocabulary(ontology):
    """Danh sách bước có chiều, mã ổn định theo thứ tự tên quan hệ: [{"id", "step", "label", "src", "dst"}].

    Quan hệ đối xứng chỉ có bước xuôi (query.py đã đi cả hai chiều). src, dst: loại node đứng trước và sau bước.
    """
    steps, n = [], 0
    for name, rel in sorted(ontology.relations.items()):
        forward, backward = _labels(name, ontology)
        known = set(ontology.node_types)
        source = [t for t in rel["source"]["types"] if t in known] or list(rel["source"]["types"])
        target = [t for t in rel["target"]["types"] if t in known] or list(rel["target"]["types"])
        n += 1
        steps.append({"id": f"S{n}", "step": name, "label": forward, "src": source, "dst": target})
        if not semantic.is_symmetric(name, ontology):
            n += 1
            steps.append({"id": f"S{n}", "step": "^" + name, "label": backward, "src": target, "dst": source})
    return steps


def compound_vocabulary(ontology):
    """Các bước ghép sẵn (C1, C2...) có đủ mọi quan hệ trong ontology hiện tại."""
    out, n = [], 0
    for steps, label in COMPOUND_SPECS:
        if all(s.lstrip("^") in ontology.relations for s in steps):
            try:
                pos = query.position_types(list(steps), ontology)
            except ValueError:
                continue
            n += 1
            out.append({"id": f"C{n}", "steps": list(steps), "label": label, "src": list(pos[0]), "dst": list(pos[-1])})
    return out


def _continuations(vocab, types):
    """Các bước đi tiếp được từ một tập loại node: bước nào có loại node đầu khớp một trong `types`."""
    return [v for v in vocab if set(types) & set(v["src"])]


def _filter_note(step, ontology, hints=None):
    """Ghi chú cuối dòng bước: thuộc tính trên cạnh của quan hệ mà câu hỏi có thể lọc theo, kèm giá trị thường gặp."""
    phrase = nl.filter_phrase(step["step"].lstrip("^"), ontology, hints)
    return f" | lọc theo {phrase}" if phrase else ""


def vocabulary_prompt(ontology, hints=None):
    vocab = vocabulary(ontology)
    lines = ["Loại node: " + ", ".join(sorted(ontology.node_types)), "",
             "Danh sách bước, xếp theo loại node đang đứng. Mỗi dòng: mã | nhãn kết quả của bước | → loại node sau bước.",
             "Bước đi tiếp từ loại node đó; một bước đi từ nhiều loại node thì có mặt ở mọi nhóm của các loại đó."]
    for node_type in sorted(ontology.node_types):
        group = _continuations(vocab, [node_type])
        if group:
            lines.append(f"Đang ở {node_type}:")
            lines += [f"  {v['id']} | {v['label']} | → {'/'.join(v['dst'])}{_filter_note(v, ontology, hints)}" for v in group]
    compounds = compound_vocabulary(ontology)
    if compounds:
        lines.append("Bước ghép sẵn (chọn 1 mã C thay vì ghép 2 bước):")
        lines += [f"  {c['id']} | {c['label']} | từ {'/'.join(c['src'])} → {'/'.join(c['dst'])}" for c in compounds]
    by_step = {v["step"]: v for v in vocab}
    by_compound = {tuple(c["steps"]): c for c in compounds}
    shots = []

    def shot(question, entity, entity_type, steps, answer_type, why, filter_value=None, attribute=None, genders=None,
             alt_steps=None):
        if entity_type not in ontology.node_types or answer_type not in ontology.node_types:
            return
        if all(s in by_step for s in steps):
            reading = " → ".join(by_step[s]["label"] for s in steps)
            ids = ", ".join(f'"{by_step[s]["id"]}"' for s in steps)
            where = ""
            if filter_value:
                relation_attribute = edgefilter.relation_attributes(steps[-1].lstrip("^"), ontology)[0]
                where = f'"filter": {{"attribute": "{relation_attribute}", "value": "{filter_value}"}}, '
            shown = f'"attribute": "{attribute}", ' if attribute else ""
            if genders:
                where += '"gender": [' + ", ".join(f'{{"step": {n}, "value": "{g}"}}' for n, g in genders) + "], "
            alts = ""
            if alt_steps:
                alt_items = []
                for alt in alt_steps:
                    if tuple(alt) in by_compound:
                        alt_items.append(f'["{by_compound[tuple(alt)]["id"]}"]')
                    elif all(s in by_step for s in alt):
                        alt_items.append("[" + ", ".join(f'"{by_step[s]["id"]}"' for s in alt) + "]")
                if alt_items:
                    alts = f'"alt_steps": [{", ".join(alt_items)}], '
            shots.append(f'"{question}" -> {{"intent": "relation", "entity": "{entity}", "entity_type": "{entity_type}", '
                         f'"reading": "{reading}", "steps": [{ids}], {alts}"answer_type": "{answer_type}", {where}{shown}'
                         f'"explanation": "{why}"}}')

    org_type = "Company" if "Company" in ontology.node_types else ("Organization" if "Organization" in ontology.node_types else None)
    org_name = "công ty A" if org_type == "Company" else "tổ chức A"
    if org_type:
        shot(f"Ai làm việc tại {org_name}?", org_name, org_type, ["^works_for"], "Person", "đáp án là người, đi ngược tới người làm việc")
        shot("B làm việc ở đâu?", "B", "Person", ["works_for"], org_type, "từ người đi tới nơi làm việc")
        if "works_for" in ontology.relations and edgefilter.relation_attributes("works_for", ontology):
            shot(f"Ai là chủ tịch của {org_name}?", "A", org_type, ["^works_for"], "Person",
                 "người làm việc ở A, giữ chức vụ chủ tịch", filter_value="chủ tịch")
            shot(f"Tuổi của chủ tịch {org_name}?", "A", org_type, ["^works_for"], "Person",
                 "người giữ chức chủ tịch ở A, hiện tuổi của họ", filter_value="chủ tịch", attribute="age")
    if ("works_for", "^works_for") in by_compound and "collaborates_with" in by_step:
        c = by_compound[("works_for", "^works_for")]
        collab = by_step["collaborates_with"]
        shots.append(f'"Ai là đồng nghiệp của B?" -> {{"intent": "relation", "entity": "B", "entity_type": "Person", '
                     f'"reading": "{c["label"]}", "steps": ["{c["id"]}"], "alt_steps": [["{collab["id"]}"]], '
                     f'"answer_type": "Person", "explanation": "ưu tiên cùng nơi làm việc, dự phòng người hợp tác"}}')
    shot("B học cùng trường với những ai?", "B", "Person", ["studied_at", "^studied_at"], "Person",
         "trường của B, rồi những người cùng học trường đó")
    shot("Những người làm ở công ty con của C?", "C", "Company", ["^subsidiary_of", "^works_for"], "Person",
         "công ty con của C, rồi người làm ở đó")
    shot("Các đồng đội của B còn thi đấu cho đội nào khác?", "B", "Person", ["plays_for", "^plays_for", "plays_for"],
         "Organization", "đội của B, rồi đồng đội, rồi các đội của họ")
    shot("Ai là con gái của B?", "B", "Person", ["parent_of"], "Person", "con của B, giới tính nữ", genders=[(1, "nữ")])
    shot("Ông nội của B là ai?", "B", "Person", ["^parent_of", "^parent_of"], "Person",
         "cha của B rồi cha của người đó, cả hai là nam", genders=[(1, "nam"), (2, "nam")])
    shot("Bố của B là ai?", "B", "Person", ["^parent_of"], "Person", "cha mẹ của B, chỉ lấy người nam", genders=[(1, "nam")])
    shot("Chị ruột của B là ai?", "B", "Person", ["sibling_of"], "Person", "anh chị em ruột của B, chỉ lấy người nữ",
         genders=[(1, "nữ")])
    shot("B là con trai của ai?", "B", "Person", ["^parent_of"], "Person", "cha mẹ của B (giới tính của B là điều đã biết, không lọc)")
    shots.append('"B là ai?" -> {"intent": "overview", "entity": "B", "entity_type": null, "reading": "", "steps": [], '
                 '"answer_type": null, "explanation": "hỏi chung về B"}')
    shots.append('"B sinh năm nào?" -> {"intent": "attribute", "entity": "B", "entity_type": "Person", "reading": "", '
                 '"steps": [], "answer_type": null, "attribute": "birth", "explanation": "hỏi năm sinh"}')
    shots.append('"Hôm nay trời có mưa không?" -> {"intent": "out_of_scope", "entity": "", "entity_type": null, '
                 '"reading": "", "steps": [], "answer_type": null, "explanation": "không liên quan tới graph"}')
    return "\n".join(lines) + "\n\nVí dụ:\n" + "\n".join(shots)


def decoder(ontology):
    """decode(data) cho nl.llm_parse: (chuỗi quan hệ, lỗi). Đổi mã bước (S1.., C1..) thành chuỗi và kiểm loại node đáp án."""
    vocab = vocabulary(ontology)
    compounds = compound_vocabulary(ontology)
    by_id = {v["id"].lower(): [v["step"]] for v in vocab}
    by_id.update({c["id"].lower(): list(c["steps"]) for c in compounds})
    by_step = {v["step"]: [v["step"]] for v in vocab}
    by_vocab = {v["step"]: v for v in vocab}

    def expand(raw):
        if isinstance(raw, str):
            raw = [raw]
        if not isinstance(raw, list):
            return [], "steps phải là danh sách mã bước"
        chain = []
        for item in raw:
            key = str(item).strip()
            steps = by_id.get(key.lower()) or by_step.get(key)
            if steps is None:
                return [], f'bước {key!r} không có trong danh sách; chọn mã bước (S1, S2, ... hoặc C1, ...) trong danh sách'
            chain.extend(steps)
        return chain, None

    def decode(data):
        chain, err = expand(data.get("steps") or [])
        if err:
            return [], err
        start = data.get("entity_type")
        if chain and isinstance(start, str) and start in ontology.node_types:
            types = {start}
            for i, step in enumerate(chain):
                v = by_vocab[step]
                if not types & set(v["src"]):
                    options = ", ".join(f"{u['id']} ({u['label']})" for u in _continuations(vocab, types))
                    return chain, (f"bước {i + 1} ({v['id']}: {v['label']}) đi từ {'/'.join(v['src'])}, nhưng lúc đó đang ở "
                                   f"{'/'.join(sorted(types))}; các bước đi tiếp được từ đó: {options}")
                types = set(v["dst"])
        wanted = data.get("answer_type")
        if chain and isinstance(wanted, str) and wanted in ontology.node_types:
            try:
                last = query.position_types(chain, ontology)[-1]
            except ValueError:
                return chain, None  # sai kiểu: nl.check_chain báo lỗi với thông điệp rõ hơn
            if wanted not in last:
                return chain, (f"chuỗi các bước này cho ra loại {', '.join(last)}, nhưng bạn nói câu hỏi đang hỏi {wanted}: "
                               "kiểm lại chiều của từng bước và xem có thiếu hoặc thừa bước không")
        return chain, None

    decode.alternatives = lambda data: _decode_alternatives(data, expand)
    return decode


def _decode_alternatives(data, expand):
    raw = data.get("alt_steps")
    if not isinstance(raw, list):
        return []
    out = []
    for item in raw[:3]:
        chain, err = expand(item)
        if not err and chain:
            out.append(chain)
    return out


# ---------------------------------------------------------------------------------------------------
# Hướng E: LLM chọn một mã kế hoạch ứng viên đặt ngay trường đầu tiên để đọc phân phối logprobs không lệch

CHOICE_SYSTEM = """Bạn chọn ĐÚNG MỘT kế hoạch truy vấn khớp nghĩa nhất với câu hỏi tiếng Việt từ danh sách ứng viên P1, P2, ...
Trả về JSON với khóa "choice" ĐỨNG ĐẦU TIÊN (để đo xác suất lựa chọn không bị lệch):
{"choice": "P1", "reason": "<một câu ngắn>"}
Nếu không ứng viên nào đúng nghĩa (hoặc câu hỏi ngoài phạm vi/phủ định), trả {"choice": "NONE", "reason": "..."}.

Chú ý chiều quan hệ (xét thực thể xuất phát là CHỦ THỂ hay ĐỐI TƯỢNG của hành động, nhất là với "mà", "được/bị/do"):
- "Diễn viên nào đã đóng vai Khuê?" -> Khuê là nhân vật được đóng: chọn "người đóng vai đó", KHÔNG chọn "nhân vật được đóng".
- "Các nhân vật mà diễn viên X từng thể hiện?" -> X là diễn viên đóng vai: chọn "nhân vật được đóng", KHÔNG chọn "tác giả có tác phẩm được thể hiện".
- "Ai là người sở hữu công ty X?" -> X bị sở hữu: chọn "chủ sở hữu", KHÔNG chọn "công ty hoặc tổ chức sở hữu".
- "X phục vụ dưới ai?" -> tìm "cấp trên"; ngược lại "Ai phục vụ dưới X?" -> tìm "cấp dưới"."""


def _choice_probs(token_logprobs, valid_ids):
    """Trích phân phối xác suất (từ top_logprobs của token giá trị `choice`) cho tập mã hợp lệ (P1..Pk, NONE)."""
    if not token_logprobs:
        return None
    valid = {vid.upper(): vid for vid in valid_ids}
    # Tìm vị trí ngay sau khóa "choice" (hoặc giá trị chuỗi đầu tiên khớp một mã hợp lệ)
    seen_choice = False
    for idx, item in enumerate(token_logprobs):
        tok = item.get("token") or ""
        if "choice" in tok.lower():
            seen_choice = True
            continue
        if not seen_choice:
            continue
        cleaned = re.sub(r'[^A-Za-z0-9]', '', tok).upper()
        if cleaned in valid:
            # Trường hợp mã ứng viên là một token trọn vẹn (vd "P1", "P2", "NONE")
            raw_scores = {}
            for cand_tok, lp in item.get("top") or [(tok, item.get("logprob", 0.0))]:
                key = re.sub(r'[^A-Za-z0-9]', '', cand_tok).upper()
                if key in valid:
                    raw_scores[valid[key]] = max(raw_scores.get(valid[key], -1e9), float(lp))
            if raw_scores:
                mx = max(raw_scores.values())
                exps = {k: math.exp(v - mx) for k, v in raw_scores.items()}
                total = sum(exps.values()) or 1.0
                return {k: round(v / total, 4) for k, v in sorted(exps.items(), key=lambda kv: -kv[1])}
        elif cleaned == "P" and idx + 1 < len(token_logprobs):
            # Trường hợp tokenizer tách "P" và số "1", "2"...: đọc top_logprobs ở token số liền sau
            nxt = token_logprobs[idx + 1]
            raw_scores = {}
            for cand_tok, lp in nxt.get("top") or [(nxt.get("token", ""), nxt.get("logprob", 0.0))]:
                num = re.sub(r'[^0-9]', '', cand_tok)
                key = f"P{num}" if num else ""
                if key in valid:
                    raw_scores[valid[key]] = max(raw_scores.get(valid[key], -1e9), float(lp))
            if raw_scores:
                mx = max(raw_scores.values())
                exps = {k: math.exp(v - mx) for k, v in raw_scores.items()}
                total = sum(exps.values()) or 1.0
                return {k: round(v / total, 4) for k, v in sorted(exps.items(), key=lambda kv: -kv[1])}
    return None


def describe_candidate(candidate, ontology=None):
    """Mô tả tiếng Việt ngắn, rõ chiều của một kế hoạch ứng viên (dict có chain/label/entity/has_edge/filters/intent)."""
    intent = candidate.get("intent") or "relation"
    chain = candidate.get("chain") or []
    if intent == "overview":
        base = candidate.get("label") or "tổng quan về thực thể (xem các quan hệ quanh nó)"
    elif intent == "attribute":
        attr_label = nl.attribute_label(candidate.get("attribute")) if candidate.get("attribute") else "thuộc tính"
        base = candidate.get("label") or f"thuộc tính {attr_label} của thực thể"
    elif candidate.get("label"):
        base = candidate["label"]
    else:
        if ontology is not None:
            by_step = {v["step"]: v["label"] for v in vocabulary(ontology)}
            base = " → ".join(by_step.get(s, nl.step_label(s)) for s in chain) or "(tổng quan)"
        else:
            base = " → ".join(nl.step_label(s) for s in chain) or "(tổng quan)"
    extras = []
    if candidate.get("entity"):
        extras.append(f'thực thể "{candidate["entity"]}"')
    for f in candidate.get("filters") or ():
        step = f.get("step", 0)
        rel = chain[step].lstrip("^") if 0 <= step < len(chain) else None
        lbl = edgefilter.label(f["attribute"], rel)
        extras.append(f'{lbl}: "{f["value"]}"')
    for f in candidate.get("node_filters") or ():
        lbl = query.NODE_FILTER_ATTRIBUTES.get(f["attribute"], f["attribute"])
        extras.append(f'{lbl}: {f["value"]}')
    if candidate.get("has_edge") is True:
        extras.append("có cạnh thật trên graph")
    elif candidate.get("has_edge") is False:
        extras.append("chưa thấy cạnh trên graph")
    return f"{base} ({'; '.join(extras)})" if extras else base


def choose_plan(question, candidates, client, ontology=None, top_logprobs=5):
    """Hướng E: cho LLM chọn 1 mã ứng viên P1..Pk (đặt đầu JSON) và trả xếp hạng kèm xác suất logprobs & biên top1-top2.

    candidates: list dict (ít nhất có "chain" hoặc "label").
    Trả dict: {"choice_id", "chosen", "ranked": [(candidate, prob), ...], "margin", "reason", "used_logprobs"}.
    """
    if not candidates:
        return {"choice_id": "NONE", "chosen": None, "ranked": [], "margin": 0.0, "reason": "không có ứng viên",
                "used_logprobs": False}
    indexed = [(f"P{i}", cand) for i, cand in enumerate(candidates, 1)]
    valid_ids = [cid for cid, _ in indexed] + ["NONE"]
    by_cid = {cid: cand for cid, cand in indexed}
    menu = "\n".join(f"{cid}: {describe_candidate(cand, ontology)}" for cid, cand in indexed)
    user = f"Danh sách ứng viên:\n{menu}\n\nCâu hỏi: {question.strip()}"
    if hasattr(client, "complete_json_meta"):
        data, token_logprobs = client.complete_json_meta(CHOICE_SYSTEM, user, top_logprobs=top_logprobs)
    else:
        data, token_logprobs = client.complete_json(CHOICE_SYSTEM, user), None
    choice_id = str(data.get("choice") or "NONE").strip().upper()
    if choice_id not in by_cid and choice_id != "NONE":
        choice_id = "NONE"
    probs = _choice_probs(token_logprobs, valid_ids)
    used_logprobs = bool(probs)
    if probs:
        # Đảm bảo lựa chọn chính của JSON luôn có mặt và xếp theo xác suất giảm dần
        ranked = [(by_cid[cid], probs.get(cid, 0.0)) for cid, _ in indexed]
        ranked.sort(key=lambda pair: (-pair[1], 0 if pair[0] is by_cid.get(choice_id) else 1))
        top1 = ranked[0][1]
        top2 = ranked[1][1] if len(ranked) > 1 else probs.get("NONE", 0.0)
        margin = round(max(0.0, top1 - top2), 4)
    else:
        ranked = [(cand, 1.0 if cid == choice_id else 0.0) for cid, cand in indexed]
        ranked.sort(key=lambda pair: -pair[1])
        margin = 1.0 if choice_id in by_cid else 0.0
    return {
        "choice_id": choice_id,
        "chosen": by_cid.get(choice_id),
        "ranked": ranked,
        "margin": margin,
        "reason": data.get("reason") or "",
        "used_logprobs": used_logprobs,
    }


def example_renderer(ontology):
    """Hàm vẽ một ví dụ động của nl.question_context theo định dạng của pick (mã bước, reading, answer_type)."""
    by_step = {v["step"]: v for v in vocabulary(ontology)}

    def render(example):
        if isinstance(example, vir2.Example):
            if example.intent != "relation":
                payload = {"intent": example.intent, "entity": example.entity, "entity_type": example.entity_type,
                           "reading": "", "steps": [], "answer_type": None}
                if example.attribute:
                    payload["attribute"] = example.attribute
                payload["explanation"] = example.explanation
                return f'"{example.question}" -> {json.dumps(payload, ensure_ascii=False)}'
            steps = [by_step[s] for s in example.chain if s in by_step]
            if len(steps) != len(example.chain):
                return ""
            payload = {"intent": "relation", "entity": example.entity, "entity_type": example.entity_type,
                       "reading": " → ".join(s["label"] for s in steps), "steps": [s["id"] for s in steps],
                       "answer_type": example.answer_type}
            if example.filters:
                payload["filter"] = dict(example.filters[0])
            if example.genders:
                payload["gender"] = [{"step": s, "value": v} for s, v in example.genders]
            if example.attribute:
                payload["attribute"] = example.attribute
            payload["explanation"] = example.explanation
            return f'"{example.question}" -> {json.dumps(payload, ensure_ascii=False)}'
        text, chain, genders, why = example
        steps = [by_step[s] for s in chain if s in by_step]
        if len(steps) != len(chain):
            return ""
        gender = ('"gender": [' + ", ".join(f'{{"step": {s}, "value": "{v}"}}' for s, v in genders) + "], ") if genders else ""
        return (f'"{text}" -> {{"intent": "relation", "entity": "B", "entity_type": "Person", '
                f'"reading": "{" → ".join(s["label"] for s in steps)}", "steps": [{", ".join(chr(34) + s["id"] + chr(34) for s in steps)}], '
                f'"answer_type": "Person", {gender}"explanation": "{why}"}}')

    return render


def pick_parse(question, client, ontology, index=None, selector="semantic", subschema="off"):
    """Kế hoạch do LLM chọn bước (xem docstring đầu file). Cùng vòng kiểm tra và thử lại với nl.llm_parse."""
    view, hints = nl.schema_view(question, index, ontology, subschema)  # mã bước đánh theo view: dựng, giải mã, ví dụ cùng view
    return nl.llm_parse(question, client, ontology, index, system=SYSTEM, context=vocabulary_prompt(view, nl.filter_hints(index)),
                        decode=decoder(view), parser="pick", render=example_renderer(view), selector=selector, view=view,
                        hints=hints)
