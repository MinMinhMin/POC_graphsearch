"""Tổng hợp các lần chấm tập fresh vòng 3 (r1..r3 x 4 selector): trung bình, khoảng, số câu lật giữa các lần, nhãn lỗi.

  python eval/graph/bench/realb/fresh2-once/summarize.py   # in bảng markdown, ghi summary.md cạnh file này
"""
import json
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
SELECTORS = ("fixed", "semantic", "vir2", "graph_vir2")


def load():
    runs = defaultdict(dict)  # (mode, selector) -> {rep: {id: passed}}
    labels = defaultdict(Counter)  # (mode, selector) -> nhãn lỗi chính, cộng mọi lần
    by_variant = defaultdict(lambda: defaultdict(list))
    for rep_dir in sorted(HERE.glob("r[0-9]")):
        for sel in SELECTORS:
            path = rep_dir / sel / "nlbench.json"
            if not path.exists():
                continue
            data = json.loads(path.read_text(encoding="utf-8"))
            for mode, block in data["modes"].items():
                key = (mode, sel)
                runs[key][rep_dir.name] = {r["id"]: r["passed"] for r in block["results"]}
                for r in block["results"]:
                    if not r["passed"]:
                        labels[key][r["primary"]] += 1
                for variant in ("dau", "khong_dau"):
                    rows = [r for r in block["results"] if r["variant"] == variant]
                    by_variant[key][variant].append(sum(r["passed"] for r in rows))
    return runs, labels, by_variant


def main():
    runs, labels, by_variant = load()
    n = len(next(iter(next(iter(runs.values())).values())))
    lines = [f"# Tập fresh vòng 3 (`fresh_questions.yaml`, {n} câu), dataset realb, gpt-4o-mini", "",
             "Mỗi ô: trung bình số câu đạt qua các lần chạy [thấp nhất–cao nhất], (số lần chạy). "
             "Lật: số câu đạt ở lần này mà trượt ở lần khác (dao động giữa các lần chạy, code không đổi).", "",
             "| Chế độ | " + " | ".join(SELECTORS) + " |", "|---|" + "---|" * len(SELECTORS)]
    for mode in ("rules", "auto", "llm", "pick"):
        cells = []
        for sel in SELECTORS:
            reps = runs.get((mode, sel))
            if not reps:
                cells.append("-")
                continue
            scores = [sum(v.values()) for v in reps.values()]
            ids = set().union(*[set(v) for v in reps.values()])
            flips = sum(1 for i in ids if len({v[i] for v in reps.values()}) > 1)
            cell = f"{sum(scores) / len(scores):.1f} [{min(scores)}–{max(scores)}] ({len(scores)})"
            if len(scores) > 1:
                cell += f", lật {flips}"
            cells.append(cell)
        lines.append(f"| {mode} | " + " | ".join(cells) + " |")
    lines += ["", "Có dấu / không dấu (trung bình, 38 câu mỗi loại):", "",
              "| Chế độ | " + " | ".join(SELECTORS) + " |", "|---|" + "---|" * len(SELECTORS)]
    for mode in ("rules", "auto", "llm", "pick"):
        cells = []
        for sel in SELECTORS:
            v = by_variant.get((mode, sel))
            cells.append("-" if not v else " / ".join(f"{sum(x) / len(x):.1f}" for x in (v["dau"], v["khong_dau"])))
        lines.append(f"| {mode} | " + " | ".join(cells) + " |")
    lines += ["", "Nhãn lỗi chính (cộng mọi lần chạy):", ""]
    for mode in ("rules", "auto", "llm", "pick"):
        for sel in SELECTORS:
            if labels.get((mode, sel)):
                lines.append(f"- {mode}/{sel}: " + ", ".join(f"{k} {v}" for k, v in labels[(mode, sel)].most_common()))
    text = "\n".join(lines) + "\n"
    (HERE / "summary.md").write_text(text, encoding="utf-8")
    print(text)


if __name__ == "__main__":
    main()
