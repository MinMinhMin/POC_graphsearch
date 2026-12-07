"""Sinh tập giữ kín nhiều loại node (dataset data/) cho một lần chấm: python eval/graph/bench/multitype/make_multitype.py

Chạy SAU khi code đã đóng băng. Cần Neo4j đang chứa data/ (chỉ đọc) và LLM trong .env.
  - Node xuất phát: tên chỉ khớp đúng một node ở mọi mức (không trùng tên), có cạnh đủ tin cậy cho chuỗi.
  - Đáp án: Cypher viết thẳng ở đây, không đi qua nl.py hay query.py.
  - Câu hỏi: LLM viết từ mô tả TIẾNG ANH (không mớm từ vựng tiếng Việt của luật), chỉ thấy chữ X thay tên: không gửi dữ liệu
    graph đi. Bản không dấu sinh bằng cách bỏ dấu.
  - Câu sai nghĩa: người/Claude đọc rồi ghi `excluded: <lý do>` vào câu đó trong questions.yaml (nlbench bỏ qua) TRƯỚC khi
    chạy chấm, không sửa câu.
Hạn chế: người viết câu và bộ phân tích LLM là cùng một model (lợi cho llm/pick); đáp án theo cạnh do model trích, chưa người duyệt.
"""
import json
import random
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT))
from src.graph import llm, resolve  # noqa: E402
from src.graph.store import Neo4jStore  # noqa: E402

OUT = Path(__file__).with_name("questions.yaml")
SEED, PER_CELL, MAX_ANSWERS, MIN_CONFIDENCE = 20261207, 2, 25, 0.5
SYMMETRIC = {"spouse_of", "collaborates_with", "same_group_as", "confronts"}

# (chuỗi, loại node xuất phát, mô tả tiếng Anh của điều cần hỏi về X)
CELLS = [
    (["born_in"], "Person", "the place where person X was born"),
    (["^born_in"], "Location", "which people were born in the place X"),
    (["lives_in"], "Person", "the place where person X resides now"),
    (["^lives_in"], "Location", "which people reside in the place X"),
    (["located_in"], "Organization", "the place where organization X is situated"),
    (["^located_in"], "Location", "which organizations or places are situated inside the place X"),
    (["member_of"], "Person", "which organizations person X belongs to as a member"),
    (["^member_of"], "Organization", "who the members of organization X are"),
    (["works_for"], "Person", "which organization person X is employed by"),
    (["^works_for"], "Organization", "who is employed by organization X"),
    (["owns"], "Person", "which companies or organizations person X owns"),
    (["^owns"], "Organization", "who owns organization X"),
    (["spouse_of"], "Person", "whom person X is married to (do not reveal X's or the spouse's gender)"),
    (["mentor_of"], "Person", "whom person X has taught or trained"),
    (["^mentor_of"], "Person", "who taught or trained person X"),
    (["superior_of"], "Person", "who serves under person X's command"),
    (["^superior_of"], "Person", "who person X serves under"),
    (["successor_of"], "Person", "whom person X took over from in a position"),
    (["^successor_of"], "Person", "who took over person X's position after X"),
    (["collaborates_with"], "Person", "who has worked together with person X on an activity or work"),
    (["same_group_as"], "Person", "who is in the same named group or band as person X"),
    (["confronts"], "Person", "who has fought or competed against person X"),
    (["portrays"], "Person", "which characters actor X has played"),
    (["^portrays"], "Person", "which actors have played the character X"),
    (["performs_work_of"], "Person", "whose works singer or artist X has performed"),
    (["^performs_work_of"], "Person", "who has performed the works of author X"),
    (["spouse_of", "born_in"], "Person", "the birthplace of the person X is married to (do not reveal gender)"),
    (["works_for", "located_in"], "Person", "the place where the organization that employs person X is situated"),
    (["born_in", "^born_in"], "Person", "which people share the same birthplace as person X"),
]

def pattern(chain):
    text, previous = "(n0:Entity)", "n0"
    for i, step in enumerate(chain):
        name, reverse = step.lstrip("^"), step.startswith("^")
        edge = f"[r{i}:{name}]"
        arrow = f"-{edge}-" if name in SYMMETRIC else (f"<-{edge}-" if reverse else f"-{edge}->")
        text += f"{arrow}(n{i + 1}:Entity)"
    where = " AND ".join(f"coalesce(r{i}.max_confidence, 1.0) >= $c" for i in range(len(chain)))
    return text, where


def sample(store, index, chain, node_type, rng):
    text, where = pattern(chain)
    last = f"n{len(chain)}"
    rows = store.read(
        f"MATCH {text} WHERE n0.node_type = $t AND {where} AND {last} <> n0 "
        f"WITH n0, collect(DISTINCT [{last}.node_id, {last}.name]) AS found "
        "WHERE size(found) <= $m RETURN n0.node_id AS id, n0.name AS name, found ORDER BY id",
        {"t": node_type, "c": MIN_CONFIDENCE, "m": MAX_ANSWERS})
    rows = [dict(r) for r in rows]
    rng.shuffle(rows)
    picked = []
    for row in rows:
        name = row["name"]
        if "(" in name or len(name) < 4:
            continue
        if [c["node_id"] for c in resolve.candidates_all(index, name)] == [row["id"]]:
            picked.append(row)
        if len(picked) == PER_CELL:
            break
    return picked


def write_questions(client, description, count):
    data = client.complete_json(
        "You write questions as Vietnamese users would type them into a search box. Reply with JSON only: "
        '{"questions": ["...", ...]}. Questions are in Vietnamese with full diacritics, casual and varied in wording and '
        "word order. Refer to the subject only as the single letter X (never invent a name).",
        f"Write {count} different Vietnamese questions that each ask exactly this: {description}.")
    return [q.strip() for q in data.get("questions", []) if q.count("X") == 1][:count]


def main():
    llm.load_env()
    client = llm.ChatClient.from_env()
    store = Neo4jStore()
    index = resolve.StoreIndex(store)
    rng = random.Random(SEED)
    out, group = [], 0
    for chain, node_type, description in CELLS:
        starts = sample(store, index, chain, node_type, rng)
        if not starts:
            print("không có node đủ điều kiện:", chain, file=sys.stderr)
            continue
        texts = write_questions(client, description, len(starts))
        for start, text in zip(starts, texts):
            group += 1
            question = text.replace("X", start["name"])
            for variant, value in (("dau", question), ("khong_dau", resolve.fold(question).lower())):
                out.append({
                    "id": f"M{group:03d}-{1 if variant == 'dau' else 2}", "dataset": "data", "group": f"M{group:03d}",
                    "split": "fresh", "kind": "answer", "variant": variant, "question": value, "hops": len(chain),
                    "direction": "mixed" if len({s.startswith('^') for s in chain}) > 1 else
                    ("reverse" if chain[0].startswith("^") else "forward"),
                    "start": [start["id"]], "start_names": [start["name"]], "chain": chain,
                    "expected": [i for i, _ in start["found"]], "expected_names": [n for _, n in start["found"]],
                    "review": "llm-generated", "frame": json.dumps(chain)})
    OUT.write_text("# [graph-query] Tập giữ kín nhiều loại node, sinh bằng make_multitype.py. KHÔNG chỉnh code theo lỗi trên tập này.\n"
                   + yaml.safe_dump(out, allow_unicode=True, sort_keys=False), encoding="utf-8")
    print(f"{len(out)} câu, {group} nhóm -> {OUT}")


if __name__ == "__main__":
    main()
