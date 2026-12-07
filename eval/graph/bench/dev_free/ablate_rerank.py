"""Giới hạn của phép trộn điểm tầng 1.5 (src/graph/ranker.py), đo bằng reranker GIẢ. Đây KHÔNG phải số của model nào.

  tầng 1       không có reranker
  phẳng        mọi ứng viên cùng điểm: phải trùng tầng 1
  hoàn hảo     1 cho mô tả đúng đáp án, 0 cho phần còn lại: trần mà phép trộn cho phép
  ngẫu nhiên   điểm đều trong [0, 1] (trung bình 5 seed): model vô dụng
  cố tình sai  0 cho mô tả đúng, 1 cho phần còn lại: sàn

Chạy từ gốc repo:  python eval/graph/bench/dev_free/ablate_rerank.py
Chỉ dùng bộ dev (dev_free, contract split dev). Không dùng multitype/.
"""
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT))

from contract.validate import load_ontology  # noqa: E402
from src.graph import nl, nlbench, ranker, retrieval  # noqa: E402

SETS = (("dev_free", "eval/graph/bench/dev_free/questions.yaml", "all"),
        ("contract dev", "eval/graph/bench/contract/questions.yaml", "dev"))
WEIGHTS = (0.4, 0.8, 1.2)
SEEDS = range(5)


def gold_documents(questions, ontology):
    """câu hỏi đã che tên -> mô tả của chuỗi đúng."""
    out, clashes = {}, 0
    for q in questions:
        if not q.get("chain") or any(s.lstrip("^") not in ontology.relations for s in q["chain"]):
            continue
        span = retrieval._span(q["question"], q.get("start_names"))
        names = [q["question"][span[0]:span[1]]] if span else []
        masked = ranker.mask_entities(q["question"], span, names)
        chain = tuple(nl.canonical_chain(q["chain"], ontology))
        doc, = ranker.candidate_documents([ranker.CandidatePlan(chain, "", "gold")], ontology)
        clashes += out.get(masked, doc) != doc
        out[masked] = doc
    return out, clashes


def run(questions, ontology, reranker):
    report = retrieval.evaluate(questions, ontology, modes=("fixed",), reranker=reranker)
    key = "ranker_rerank" if reranker else "ranker"
    categories = {name: c["path@1_rerank" if reranker else "path@1"] for name, c in report.get("categories", {}).items()}
    return {**report[key], "categories": categories}


def average(results):
    out = {k: round(sum(r[k] for r in results) / len(results), 3) for k in ("path@1", "path@3", "auto_rate", "auto_acc")}
    out["categories"] = {k: round(sum(r["categories"][k] for r in results) / len(results), 3)
                         for k in results[0]["categories"]}
    return out


def row(name, result):
    cells = [name, *(str(result.get(k, "")) for k in ("path@1", "path@3", "auto_rate", "auto_acc", "rerank_rate"))]
    cells += [str(v) for v in result["categories"].values()]
    return "| " + " | ".join(cells) + " |"


def main():
    ontology = retrieval.grounded_from_edges(load_ontology(ROOT / "ontology"), ROOT / "data" / "edges.jsonl")
    default_weight = ranker.RERANK_WEIGHT
    for title, path, split in SETS:
        questions = nlbench.load_questions(ROOT / path, split)
        gold, clashes = gold_documents(questions, ontology)
        oracle = lambda q, docs: [1.0 if d == gold.get(q) else 0.0 for d in docs]  # noqa: E731
        wrong = lambda q, docs: [0.0 if d == gold.get(q) else 1.0 for d in docs]  # noqa: E731
        flat = lambda q, docs: [0.5] * len(docs)  # noqa: E731

        def noise(seed):
            rng = random.Random(seed)
            return lambda q, docs: [rng.random() for _ in docs]

        base = run(questions, ontology, None)
        names = list(base["categories"])
        print(f"\n## {title} (câu che tên trùng nhưng khác đáp án: {clashes})\n")
        print("| biến thể | " + " | ".join(["path@1", "path@3", "auto_rate", "auto_acc", "rerank_rate", *names]) + " |")
        print("|" + "---|" * (6 + len(names)))
        print(row("tầng 1", base))
        for weight in WEIGHTS:
            ranker.RERANK_WEIGHT = weight
            suffix = f" (W={weight})"
            if weight == default_weight:
                print(row("phẳng" + suffix, run(questions, ontology, flat)))
            print(row("hoàn hảo" + suffix, run(questions, ontology, oracle)))
            print(row("ngẫu nhiên" + suffix, average([run(questions, ontology, noise(s)) for s in SEEDS])))
            print(row("cố tình sai" + suffix, run(questions, ontology, wrong)))
        ranker.RERANK_WEIGHT = default_weight


if __name__ == "__main__":
    main()
