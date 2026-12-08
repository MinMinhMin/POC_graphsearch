"""Chuyển đáp án của một bộ câu hỏi sang graph ĐÃ LÀM SẠCH đang nạp trong Neo4j, để debug trên đúng graph đó.

  python load_real_data.py --clean --reset
  python eval/graph/bench/rebase_answers.py eval/graph/bench/contract/questions.yaml --split dev

Đổi mã node theo out/clean/data/id_remap.json, rồi tính lại đáp án của câu quan hệ bằng cách chạy CHUỖI ĐÚNG (chain, filters,
node_filters đã ghi trong câu) từ node xuất phát. Vì đáp án do chính engine tính, bộ này chỉ đo phần HIỂU CÂU HỎI (kế hoạch và
phân giải tên), không kiểm được phần sinh Cypher. Câu không còn dùng được (mất node, tên nay trùng) được ghi `excluded`.
Kết quả ghi vào out/clean/bench/ (gitignore: chứa tên người thật). File gốc không đổi.
"""
import argparse
import json
import sys
from collections import Counter
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))

from contract.validate import load_ontology  # noqa: E402
from src.graph import engine, nlbench, resolve  # noqa: E402
from src.graph.llm import load_env  # noqa: E402
from src.graph.store import Neo4jStore  # noqa: E402


def rebase(q, remap, store, ontology, nodes, index):
    q = dict(q)
    q["start"] = list(dict.fromkeys(remap.get(i, i) for i in q["start"]))
    if any(i not in nodes for i in q["start"]):
        return {**q, "excluded": "node xuất phát không còn trong graph sạch"}
    if q["kind"] == "ambiguous":
        return q if len(q["start"]) > 1 else {**q, "excluded": "các node trùng tên đã được gộp"}
    if q["kind"] == "out_of_scope" or not q["start"]:
        return q
    names = q.get("start_names") or []
    if names:
        found = {c["node_id"] for c in index.find(names[0])}
        if q["start"][0] not in found:
            return {**q, "excluded": f"tên {names[0]!r} không còn trỏ tới node xuất phát"}
        if len(found) > 1:
            return {**q, "excluded": f"tên {names[0]!r} nay trùng {len(found)} node: engine hỏi lại là đúng"}
    if q["kind"] in ("answer", "empty"):
        result = engine.run_chain(store, q["chain"], q["start"][0], ontology, limit=100000, paths=1,
                                  filters=q.get("filters"), node_filters=q.get("node_filters"),
                                  min_confidence=q.get("min_confidence", engine.DEFAULT_MIN_CONFIDENCE))
        q["expected"] = [row["node_id"] for row in result["rows"]]
        q["expected_names"] = [row["name"] for row in result["rows"]]
        q["kind"] = "answer" if q["expected"] else "empty"
    else:
        q["expected"] = [remap.get(i, i) for i in q.get("expected") or []]
    return q


def main(argv=None):
    parser = argparse.ArgumentParser(description="Chuyển đáp án bộ câu hỏi sang graph sạch đang nạp.")
    parser.add_argument("questions")
    parser.add_argument("--split", default="all")
    parser.add_argument("--remap", default=str(ROOT / "out/clean/data/id_remap.json"))
    parser.add_argument("--out", help="mặc định out/clean/bench/<tên thư mục bộ câu hỏi>.yaml")
    args = parser.parse_args(argv)
    remap = json.loads(Path(args.remap).read_text(encoding="utf-8"))
    ontology = load_ontology(ROOT / "ontology")
    load_env()
    store = Neo4jStore()
    try:
        nodes = {r["id"] for r in store.read("MATCH (n:Entity) RETURN n.node_id AS id")}
        index = resolve.StoreIndex(store)
        rows = [rebase(q, remap, store, ontology, nodes, index)
                for q in nlbench.load_questions(args.questions, args.split)]
    finally:
        store.close()
    for q in rows:
        q.setdefault("expected", [])
        q.setdefault("expected_names", [])
    out = Path(args.out or ROOT / "out/clean/bench" / f"{Path(args.questions).resolve().parent.name}.yaml")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(yaml.safe_dump(rows, allow_unicode=True, sort_keys=False), encoding="utf-8")
    kept = [q for q in rows if not q.get("excluded")]
    print(f"{out}: {len(kept)}/{len(rows)} câu dùng được; loại: "
          f"{dict(Counter(q['excluded'].split(':')[0].split(chr(39))[0].strip() for q in rows if q.get('excluded')))}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
