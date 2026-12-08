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
# Hướng E: LLM viết lại câu hỏi ở "restate" (có [đáp án]) rồi chọn mã kế hoạch ứng viên ở "choice"

CHOICE_SYSTEM = """Bạn chọn ĐÚNG MỘT kế hoạch truy vấn khớp nghĩa nhất với câu hỏi tiếng Việt từ danh sách ứng viên P1, P2, ...
Trả về JSON theo đúng thứ tự khóa: "restate" trước, rồi "choice", rồi "reason":
{"restate": "<câu hỏi viết lại thành câu khẳng định, thay từ hỏi bằng [đáp án]>", "choice": "P1", "reason": "<một câu ngắn>"}
Nếu câu hỏi hợp phạm vi nhưng chưa có ứng viên đúng trong danh sách này, trả "choice": "NONE".
Nếu câu hỏi ngoài phạm vi graph hoặc mang nghĩa phủ định ("không phải", "chưa từng"...), trả "choice": "OUT_OF_SCOPE".

Mỗi ứng viên có phần "nghĩa là" viết thành câu đầy đủ, nêu rõ ai là chủ thể và ai là đối tượng; [đáp án] là thứ câu hỏi cần tìm.
Hãy viết lại câu hỏi vào "restate" thành câu khẳng định có [đáp án] ở chỗ từ hỏi (ai, nào, đâu...), rồi chọn ứng viên có câu
"nghĩa là" CÙNG NGHĨA với "restate", kể cả chiều ("A là cấp trên của B" khác "B là cấp trên của A"):
- "Diễn viên nào đã đóng vai Khuê?" -> restate: "[đáp án] đóng vai Khuê" (chọn "người đóng vai đó", nghĩa là "[đáp án] đóng vai \"Khuê\"").
- "Các nhân vật mà diễn viên X từng thể hiện?" -> restate: "X đóng vai [đáp án]" (chọn "nhân vật được đóng", không nhầm sang tác phẩm/bài hát).
- "Ai là người sở hữu công ty X?" -> restate: "[đáp án] sở hữu X" (chọn "chủ sở hữu").
- "X phục vụ dưới ai?" -> restate: "[đáp án] là cấp trên của X" (chọn "cấp trên"); ngược lại "Ai phục vụ dưới X?" -> restate: "X là cấp trên của [đáp án]" (chọn "cấp dưới")."""


def _normalize_probs(raw_scores):
    if not raw_scores:
        return None
    mx = max(raw_scores.values())
    exps = {k: math.exp(v - mx) for k, v in raw_scores.items()}
    total = sum(exps.values()) or 1.0
    return {k: round(v / total, 4) for k, v in sorted(exps.items(), key=lambda kv: -kv[1])}


def _find_choice_key_index(token_logprobs):
    """Vị trí khóa JSON 'choice' (tránh nhầm chữ 'choice' xuất hiện bên trong nội dung chuỗi 'restate')."""
    candidates = []
    for idx, item in enumerate(token_logprobs):
        tok = (item.get("token") or "").lower()
        if "choice" not in tok:
            continue
        window = "".join((t.get("token") or "") for t in token_logprobs[idx:idx + 3])
        if ":" in window:
            candidates.append(idx)
    if candidates:
        return candidates[-1]
    for idx, item in enumerate(token_logprobs):
        if "choice" in (item.get("token") or "").lower():
            return idx
    return None


def _choice_probs(token_logprobs, valid_ids):
    """Trích phân phối xác suất (từ top_logprobs của token giá trị `choice`) cho tập mã hợp lệ (P1..Pk, NONE, OUT_OF_SCOPE)."""
    if not token_logprobs:
        return None
    valid = {vid.upper(): vid for vid in valid_ids}
    key_idx = _find_choice_key_index(token_logprobs)
    if key_idx is None:
        return None
    for idx in range(key_idx + 1, len(token_logprobs)):
        item = token_logprobs[idx]
        tok = item.get("token") or ""
        cleaned = re.sub(r'[^A-Za-z0-9_]', '', tok).upper()
        if not cleaned:
            continue
        if cleaned in valid:
            # Trường hợp mã ứng viên là một token trọn vẹn (vd "P1", "P12", "NONE")
            raw_scores = {}
            for cand_tok, lp in item.get("top") or [(tok, item.get("logprob", 0.0))]:
                key = re.sub(r'[^A-Za-z0-9_]', '', cand_tok).upper()
                if key in valid:
                    raw_scores[valid[key]] = max(raw_scores.get(valid[key], -1e9), float(lp))
            return _normalize_probs(raw_scores)
        if cleaned == "P" and idx + 1 < len(token_logprobs):
            # Trường hợp tokenizer tách "P" và các token chữ số ("1", hoặc "1" + "2" cho "P12")
            digit_indices = []
            j = idx + 1
            while j < len(token_logprobs):
                d = re.sub(r'[^0-9]', '', token_logprobs[j].get("token") or "")
                if not d:
                    break
                digit_indices.append((j, d))
                j += 1
            if not digit_indices:
                return None
            prefix = "".join(d for _, d in digit_indices[:-1])
            last_idx = digit_indices[-1][0]
            nxt = token_logprobs[last_idx]
            raw_scores = {}
            for cand_tok, lp in nxt.get("top") or [(nxt.get("token", ""), nxt.get("logprob", 0.0))]:
                num = re.sub(r'[^0-9]', '', cand_tok)
                key = f"P{prefix}{num}" if num else ""
                if key in valid:
                    raw_scores[valid[key]] = max(raw_scores.get(valid[key], -1e9), float(lp))
            return _normalize_probs(raw_scores)
        if cleaned.startswith("OUT"):
            # "OUT_OF_SCOPE" bị tách nhiều token: không đọc nhầm sang mã P*
            return None
    return None


_TYPE_NOUNS = {"Person": "người", "Organization": "tổ chức", "Company": "công ty", "School": "trường",
               "Location": "địa điểm", "Event": "sự kiện", "Project": "dự án"}


def _type_noun(types):
    return " hoặc ".join(dict.fromkeys(_TYPE_NOUNS.get(t, "đối tượng") for t in types)) or "đối tượng"


def _verb(name, ontology):
    labels = nl.RELATION_LABELS.get(name)
    return labels[0] if labels else (ontology.relations[name].get("meaning") or name.replace("_", " "))


def canonical_sentence(chain, ontology, entity=None):
    """Câu chuẩn của một chuỗi: mỗi bước thành một mệnh đề "chủ thể <nhãn quan hệ> đối tượng", [đáp án] ở cuối chuỗi.

    Theo hướng "semantic parsing via paraphrasing" (Berant & Liang 2014) và Pangu: thay vì để LLM đoán chiều từ nhãn danh từ
    ngắn, ta sinh câu chuẩn từ ontology rồi để LLM so nghĩa câu hỏi với câu chuẩn. Chỉ dùng nhãn quan hệ có sẵn (RELATION_LABELS),
    không có luật theo cụm từ. None khi không có chuỗi hoặc chuỗi không hợp kiểu.
    """
    chain = list(chain or [])
    if not chain or ontology is None:
        return None
    try:
        types = query.position_types(chain, ontology)
    except (ValueError, KeyError):
        return None
    start = f'"{entity}"' if entity else "[thực thể]"
    if len(chain) == 2 and chain[1] == "^" + chain[0]:
        return f"{start} và [đáp án] cùng {_verb(chain[0], ontology)} một {_type_noun(types[1])} (đáp án là {_type_noun(types[2])})"
    nodes = [start] + [f"[{_type_noun(types[i])} trung gian]" for i in range(1, len(chain))] + ["[đáp án]"]
    facts = []
    for i, step in enumerate(chain):
        reverse, name = step.startswith("^"), step.lstrip("^")
        subject, target = (nodes[i + 1], nodes[i]) if reverse else (nodes[i], nodes[i + 1])
        facts.append(f"{subject} {_verb(name, ontology)} {target}")
    return "; ".join(facts) + f" (đáp án là {_type_noun(types[-1])})"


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
    sentence = canonical_sentence(chain, ontology, candidate.get("entity")) if intent == "relation" else None
    if sentence:
        base = f"{base}; nghĩa là: {sentence}"
    extras = []
    if candidate.get("entity") and not sentence:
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


def choose_plan(question, candidates, client, ontology=None, top_logprobs=5, entity=None):
    """Hướng E: LLM viết lại câu hỏi ở "restate" rồi chọn 1 mã ứng viên P1..Pk (hoặc NONE / OUT_OF_SCOPE),
    trả xếp hạng kèm xác suất logprobs & biên top1-top2.

    candidates: list dict (ít nhất có "chain" hoặc "label").
    Trả dict: {"choice_id", "chosen", "ranked": [(candidate, prob), ...], "margin", "reason", "restate", "used_logprobs"}.
    """
    if not candidates:
        return {"choice_id": "NONE", "chosen": None, "ranked": [], "margin": 0.0, "reason": "không có ứng viên",
                "restate": "", "used_logprobs": False}
    indexed = [(f"P{i}", cand) for i, cand in enumerate(candidates, 1)]
    valid_ids = [cid for cid, _ in indexed] + ["NONE", "OUT_OF_SCOPE"]
    by_cid = {cid: cand for cid, cand in indexed}
    menu = "\n".join(f"{cid}: {describe_candidate(dict(cand, entity=cand.get('entity') or entity), ontology)}"
                     for cid, cand in indexed)
    user = f"Danh sách ứng viên:\n{menu}\n\nCâu hỏi: {question.strip()}"
    if hasattr(client, "complete_json_meta"):
        data, token_logprobs = client.complete_json_meta(CHOICE_SYSTEM, user, top_logprobs=top_logprobs)
    else:
        data, token_logprobs = client.complete_json(CHOICE_SYSTEM, user), None
    choice_id = str(data.get("choice") or "NONE").strip().upper()
    if choice_id not in by_cid and choice_id not in ("NONE", "OUT_OF_SCOPE"):
        choice_id = "NONE"
    probs = _choice_probs(token_logprobs, valid_ids)
    used_logprobs = bool(probs)
    if probs:
        # Đảm bảo lựa chọn chính của JSON luôn có mặt và xếp theo xác suất giảm dần
        ranked = [(by_cid[cid], probs.get(cid, 0.0)) for cid, _ in indexed]
        ranked.sort(key=lambda pair: (-pair[1], 0 if pair[0] is by_cid.get(choice_id) else 1))
        top1 = ranked[0][1]
        top2 = ranked[1][1] if len(ranked) > 1 else max(probs.get("NONE", 0.0), probs.get("OUT_OF_SCOPE", 0.0))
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
        "restate": data.get("restate") or "",
        "used_logprobs": used_logprobs,
    }
