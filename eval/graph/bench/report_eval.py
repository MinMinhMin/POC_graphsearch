"""[graph-query] Số đo cho báo cáo POC: các chế độ trên giao diện, chấm đầu-cuối bằng nlbench.classify, ghi thêm tầng đã hiểu câu.

    PYTHONPATH=. PYTHONUTF8=1 .venv/bin/python eval/graph/bench/report_eval.py rules,no_llm,balanced,balanced_rr,llm

Câu có `excluded` hoặc review=rejected bị bỏ (nlbench.load_questions), cũng như câu mà đáp án nhắc node không còn trong graph.
Không ghi vào ngân hàng câu ví dụ (learn=False, ngân hàng đóng băng). Reranker tắt ở mọi cấu hình trừ balanced_rr.
Kết quả từng câu ghi ở out/reports/report_eval.json (có tên người thật: không commit). Cần Neo4j; cấu hình có LLM cần CLOUD_*.
"""
import json
import sys
from pathlib import Path

from contract.validate import load_ontology
from src.graph import engine, llm, nlbench, qbank, rerank, store as graph_store

SETS = {"dev_free": "out/clean/bench/dev_free.yaml", "multitype": "eval/graph/bench/multitype/questions.yaml",
        "fresh_r2": "eval/graph/bench/contract/fresh_round2.yaml", "fresh_r3": "eval/graph/bench/contract/fresh_round3.yaml",
        "diverse200": "out/clean/bench/diverse200.yaml"}
# tên cấu hình -> (mode của engine, dùng LLM, bật reranker)
CONFIGS = {"rules": ("rules", False, False), "no_llm": ("rank", False, False), "balanced": ("rank", True, False),
           "balanced_rr": ("rank", True, True), "llm": ("llm", True, False)}
OUT = Path("out/reports/report_eval.json")


class Counting:
    def __init__(self, client):
        self.client, self.calls = client, 0

    def complete_json(self, *args, **kwargs):
        self.calls += 1
        return self.client.complete_json(*args, **kwargs)

    def complete_json_meta(self, *args, **kwargs):
        self.calls += 1
        return self.client.complete_json_meta(*args, **kwargs)


def outcome(verdict, status):
    """dung | sai (đưa ra câu trả lời sai) | dung_lai (từ chối, không thấy hoặc hỏi lại không đúng chỗ)."""
    if verdict["passed"]:
        return "dung"
    return "sai" if status == "answered" else "dung_lai"


def main(names):
    llm.load_env()
    store = graph_store.open_store("neo4j")
    meta = store.get_meta() or {}
    ontology = load_ontology(meta.get("ontology_dir") or "ontology")
    bank = qbank.Bank.load(qbank.BANK)
    bank.frozen = True
    qbank.set_default(bank)
    questions, skipped = [], {}
    for name, path in SETS.items():
        everything = nlbench.load_questions(path, include_rejected=True)
        kept = nlbench.load_questions(path)
        ids = sorted({i for q in kept for i in q["start"] + q["expected"]})
        found = {r["id"] for r in store.read("MATCH (n:Entity) WHERE n.node_id IN $ids RETURN n.node_id AS id", {"ids": ids})}
        usable = [q for q in kept if all(i in found for i in q["start"] + q["expected"])]
        skipped[name] = {"tong": len(everything), "loai_san": len(everything) - len(kept),
                         "thieu_node": len(kept) - len(usable), "cham": len(usable)}
        questions += [(name, q) for q in usable]
    print(json.dumps(skipped, ensure_ascii=False), flush=True)
    real = rerank.Reranker.from_env(cache_path=None) if "balanced_rr" in names else None
    if "balanced_rr" in names and real is None:
        raise SystemExit("balanced_rr cần RERANK_* trong .env và model")
    report = json.loads(OUT.read_text(encoding="utf-8")) if OUT.exists() else {"results": {}}
    report.update(skipped=skipped, dataset=meta.get("dataset"), loaded_at=meta.get("loaded_at"), bank_size=len(bank.entries))
    for name in names:
        mode, use_llm, use_rr = CONFIGS[name]
        rerank.default_reranker = (lambda: real) if use_rr else (lambda: None)
        client = Counting(llm.ChatClient.from_env()) if use_llm else None
        rows = []
        for i, (set_name, q) in enumerate(questions):
            before = client.calls if client else 0
            try:
                out = engine.answer(q["question"], store, ontology, client, mode, limit=q.get("limit") or engine.DEFAULT_LIMIT,
                                    min_confidence=q.get("min_confidence", engine.DEFAULT_MIN_CONFIDENCE), learn=False)
            except Exception as error:  # noqa: BLE001 - một câu văng lỗi không làm mất cả lượt đo
                out = {"status": "crash", "plan": None, "error": f"{type(error).__name__}: {error}", "timings": {}}
            verdict = nlbench.classify(q, out)
            plan = out.get("plan") or {}
            route = plan.get("route") or {}
            rows.append({"set": set_name, "id": q["id"], "kind": q["kind"], "variant": q.get("variant"), "hops": q.get("hops"),
                         "question": q["question"], "status": out["status"], "passed": verdict["passed"],
                         "primary": verdict["primary"], "outcome": outcome(verdict, out["status"]),
                         "stage": route.get("stage") or plan.get("parser"), "knn": route.get("knn"),
                         "chain": plan.get("chain"), "gold": q.get("chain"), "entity": plan.get("entity"),
                         "llm_calls": (client.calls - before) if client else 0,
                         "ms": (out.get("timings") or {}).get("total_ms"), "error": out.get("error")})
            if (i + 1) % 100 == 0:
                print(f"{name}: {i + 1}/{len(questions)}", flush=True)
        report["results"][name] = rows
        OUT.parent.mkdir(parents=True, exist_ok=True)
        OUT.write_text(json.dumps(report, ensure_ascii=False), encoding="utf-8")
        passed = sum(r["passed"] for r in rows)
        print(f"XONG {name}: {passed}/{len(rows)} = {passed / len(rows):.1%}, gọi LLM {sum(r['llm_calls'] for r in rows)}", flush=True)


if __name__ == "__main__":
    main(sys.argv[1].split(",") if len(sys.argv) > 1 else list(CONFIGS))
