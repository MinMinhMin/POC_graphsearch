"""Hướng E của ranker: LLM chọn MỘT kế hoạch trong top-K ứng viên đã xếp hạng (choose_plan), kèm xác suất logprobs.

Menu ứng viên mô tả mỗi kế hoạch bằng nhãn bước có chiều sinh từ ontology (vocabulary, compound_vocabulary); chỉ nhãn danh từ
ở STEP_NOUNS (lexicon.yaml) là viết tay. Chế độ "pick" cũ (LLM tự chọn từng bước trong danh sách) đã gỡ: rank + hướng E thay nó.
"""
import math
import re

from src.graph import edgefilter, nl, query, semantic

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
