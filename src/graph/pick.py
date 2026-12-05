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

Danh sách bước và ví dụ trong prompt sinh từ ontology; chỉ nhãn danh từ ở STEP_NOUNS là viết tay, mỗi quan hệ một
dòng (quan hệ mới chưa có dòng thì dùng RELATION_LABELS). Không có cụm từ nào của câu hỏi nằm trong code.
"""
from src.graph import edgefilter, nl, query

# (kết quả của bước đi xuôi, kết quả của bước đi ngược) cho từng quan hệ.
STEP_NOUNS = {
    "works_for": ("nơi làm việc", "người làm việc ở đó"),
    "owns": ("công ty hoặc tổ chức sở hữu", "chủ sở hữu"),
    "participates_in": ("sự kiện đã tham gia", "người tham gia sự kiện đó"),
    "subsidiary_of": ("công ty mẹ", "công ty con"),
    "develops": ("dự án phát triển", "công ty phát triển dự án đó"),
    "organizes": ("sự kiện tổ chức", "đơn vị tổ chức sự kiện đó"),
    "hosts": ("sự kiện diễn ra trong dự án", "dự án chứa sự kiện đó"),
    "spouse_of": ("vợ hoặc chồng", "vợ hoặc chồng"),
    "plays_for": ("đội hoặc câu lạc bộ thi đấu", "cầu thủ của đội đó"),
    "studied_at": ("trường đã học", "người từng học ở trường đó"),
    "part_of": ("tổ chức mà trường thuộc về", "trường thuộc tổ chức đó"),
}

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
 "answer_type": "<loại node mà câu hỏi đang hỏi, đúng tên loại trong danh sách; null nếu không phải câu quan hệ>",
 "filter": null | {"attribute": "role" | "position", "value": "<cụm chức vụ, thành tích hoặc vị trí, chép đúng như trong câu>"},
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
   cụm trong câu, không thêm "tập đoàn", "công ty". Không có giới hạn như vậy thì filter là null."""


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
        source, target = list(rel["source"]["types"]), list(rel["target"]["types"])
        n += 1
        steps.append({"id": f"S{n}", "step": name, "label": forward, "src": source, "dst": target})
        if not rel.get("symmetric"):
            n += 1
            steps.append({"id": f"S{n}", "step": "^" + name, "label": backward, "src": target, "dst": source})
    return steps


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
    by_step = {v["step"]: v for v in vocab}
    shots = []

    def shot(question, entity, entity_type, steps, answer_type, why, filter_value=None, attribute=None):
        if all(s in by_step for s in steps):
            reading = " → ".join(by_step[s]["label"] for s in steps)
            ids = ", ".join(f'"{by_step[s]["id"]}"' for s in steps)
            where = ""
            if filter_value:
                relation_attribute = edgefilter.relation_attributes(steps[-1].lstrip("^"), ontology)[0]
                where = f'"filter": {{"attribute": "{relation_attribute}", "value": "{filter_value}"}}, '
            shown = f'"attribute": "{attribute}", ' if attribute else ""
            shots.append(f'"{question}" -> {{"intent": "relation", "entity": "{entity}", "entity_type": "{entity_type}", '
                         f'"reading": "{reading}", "steps": [{ids}], "answer_type": "{answer_type}", {where}{shown}'
                         f'"explanation": "{why}"}}')

    shot("Ai làm việc tại công ty A?", "công ty A", "Company", ["^works_for"], "Person", "đáp án là người, từ công ty đi tới người")
    shot("B làm việc ở đâu?", "B", "Person", ["works_for"], "Company", "từ người đi tới nơi làm việc")
    shot("Ai là chủ tịch của công ty A?", "A", "Company", ["^works_for"], "Person",
         "người làm việc ở A, giữ chức vụ chủ tịch", filter_value="chủ tịch")
    shot("B học cùng trường với những ai?", "B", "Person", ["studied_at", "^studied_at"], "Person",
         "trường của B, rồi những người cùng học trường đó")
    shot("Những người làm ở công ty con của C?", "C", "Company", ["^subsidiary_of", "^works_for"], "Person",
         "công ty con của C, rồi người làm ở đó")
    shot("Các đồng đội của B còn thi đấu cho đội nào khác?", "B", "Person", ["plays_for", "^plays_for", "plays_for"],
         "Organization", "đội của B, rồi đồng đội, rồi các đội của họ")
    shots.append('"B là ai?" -> {"intent": "overview", "entity": "B", "entity_type": null, "reading": "", "steps": [], '
                 '"answer_type": null, "explanation": "hỏi chung về B"}')
    shot("Tuổi của chủ tịch công ty A?", "A", "Company", ["^works_for"], "Person",
         "người giữ chức chủ tịch ở A, hiện tuổi của họ", filter_value="chủ tịch", attribute="age")
    shots.append('"B sinh năm nào?" -> {"intent": "attribute", "entity": "B", "entity_type": "Person", "reading": "", '
                 '"steps": [], "answer_type": null, "attribute": "birth", "explanation": "hỏi năm sinh"}')
    shots.append('"Hôm nay trời có mưa không?" -> {"intent": "out_of_scope", "entity": "", "entity_type": null, '
                 '"reading": "", "steps": [], "answer_type": null, "explanation": "không liên quan tới graph"}')
    return "\n".join(lines) + "\n\nVí dụ:\n" + "\n".join(shots)


def decoder(ontology):
    """decode(data) cho nl.llm_parse: (chuỗi quan hệ, lỗi). Đổi mã bước thành chuỗi và kiểm loại node đáp án."""
    vocab = vocabulary(ontology)
    by_id = {v["id"].lower(): v["step"] for v in vocab}
    by_step = {v["step"]: v["step"] for v in vocab}
    by_vocab = {v["step"]: v for v in vocab}

    def decode(data):
        raw = data.get("steps") or []
        if isinstance(raw, str):
            raw = [raw]
        chain = []
        for item in raw:
            key = str(item).strip()
            step = by_id.get(key.lower()) or by_step.get(key)
            if step is None:
                return [], f'bước {key!r} không có trong danh sách; chọn mã bước (S1, S2, ...) trong danh sách'
            chain.append(step)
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

    return decode


def pick_parse(question, client, ontology, index=None):
    """Kế hoạch do LLM chọn bước (xem docstring đầu file). Cùng vòng kiểm tra và thử lại với nl.llm_parse."""
    return nl.llm_parse(question, client, ontology, index, system=SYSTEM, context=vocabulary_prompt(ontology, nl.filter_hints(index)),
                        decode=decoder(ontology), parser="pick")
