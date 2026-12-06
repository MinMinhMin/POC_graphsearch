"""THROWAWAY. Group experiment for a non-person type using the existing training and evaluation code.
usage: typed_group.py train TYPE      -> fine-tune on this type's train split (person-specific augmentations switched off)
       typed_group.py eval TYPE KIND  -> KIND in base | person | typed ; prints the numbers the person gate uses"""
import json, sys, random
from dataclasses import replace
from pathlib import Path
import numpy as np
sys.path.insert(0, ".")
from src.entity.grouping import encoder, evaluate, inputs, train, wiki
mode, TYPE = sys.argv[1], sys.argv[2]
DATA = f"out/spike/multitype/{TYPE}.nodes.jsonl"
MODEL_OUT = f"out/spike/multitype/model-{TYPE}"
items, truth = wiki.read_nodes(DATA)
items = [replace(i, status=inputs.status(i.name, i.title, i.others, i.sentences, ())) for i in items]
split = [wiki.split_of(t[0]) for t in truth]
def part(name): 
    idx = [i for i, s in enumerate(split) if s == name]
    return [items[i] for i in idx], [truth[i] for i in idx]
if mode == "train":
    tr_items, tr_truth = part("train")
    nodes = [(i, p, r) for i, (p, r) in zip(tr_items, tr_truth) if not i.status]
    for k in ("shorten", "honorific"): train.RATES[k] = 0.0          # person-only variants off (given name, honorifics)
    print("train nodes", len(nodes), "pages", len({p for _, p, _ in nodes}), flush=True)
    summary = train.train(nodes, encoder.directory(), MODEL_OUT, "mean", epochs=2, device="cuda",
                          progress=lambda l: print(l, flush=True), about={"type": TYPE})
    print("trained", summary["steps"], "steps", summary["seconds"], "s")
else:
    kind = sys.argv[3]
    if kind == "base": enc = encoder.Encoder("mean", encoder.directory(), "cuda")
    elif kind == "person":
        pooling = json.load(open("out/entity/grouping-model/train.json"))["pooling"]
        enc = encoder.Encoder("marked", "out/entity/grouping-model", "cuda", pooling=pooling)
    else: enc = encoder.Encoder("marked", MODEL_OUT, "cuda", pooling="mean")
    sets = {}
    for name in ("val", "test"):
        it, tt = part(name)
        chosen = evaluate.compared(it)
        v = np.zeros((len(it), enc.net.config.hidden_size), dtype=np.float32)
        v[chosen] = enc.encode([it[i] for i in chosen])
        sets[name] = (it, tt, v)
        print(name, "nodes", len(it), "compared", len(chosen), "pages", len({p for p, _ in tt}), flush=True)
    del enc
    import torch; torch.cuda.empty_cache()
    result = evaluate.evaluate(sets["val"], sets["test"], device="cpu", progress=print)
    it, tt, _ = sets["test"]
    base = evaluate.by_name(it, tt)
    def row(r): 
        a = r["pairs"]["all"]; return {"precision": a["precision"], "recall": a["recall"], "homonym_merged": r["homonym_merge_rate"], "threshold": r["threshold"]}
    out = {"kind": kind, "type": TYPE, "gate_merge_threshold": result["merge_threshold"], "all_only_threshold": result["all_only_threshold"],
           "test_at_all_only": row(result["test"]["at_all_only"]), "test_at_precision_only": row(result["test"]["at_precision_only"]),
           "name_match_baseline": row(base)}
    print(json.dumps(out, ensure_ascii=False))
    Path("out/spike/multitype").joinpath(f"eval_{TYPE}_{kind}.json").write_text(json.dumps(out, ensure_ascii=False, indent=1))
