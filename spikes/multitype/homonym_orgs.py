"""THROWAWAY. 85 different schools called 'Trường THCS Nguyễn Trãi': does the person-tuned encoder merge them?"""
import json, sys, numpy as np
sys.path.insert(0, ".")
from contract import ids
from src.entity import extract, names
from src.entity.grouping import encoder, evaluate, inputs, cluster, run
d = json.load(open("out/spike/multitype/ner_segments.json"))
records = {r["id"]: r for r in extract.load_records("data/branch_B.jsonl")}
def norm(n): return ids.normalize_name(names.strip_honorific(n))
chosen = {}
for target in ("trường thcs nguyễn trãi", "trường thcs lê quý đôn", "trường thcs chu văn an"):
    items = []
    for rid, segs in d.items():
        for field, seg, spans in segs:
            if field != "canonical_name": continue
            for lab, a, b, sc in spans:
                if lab == "ORGANIZATION" and norm(seg[a:b]) == target and ids.normalize_name(records[rid]["canonical_name"]).startswith(target):
                    items.append(inputs.Item(f"{rid}~o1", rid, seg[a:b], records[rid]["canonical_name"], (), (), ""))
    chosen[target] = items
    print(target, len(items))
settings = run.settings("out/entity/grouping-model", "out/entity/grouping/eval.json")
print("person merge threshold", settings["merge"], "suggest", settings["suggest"])
res = {}
for label, enc in (("person-tuned", encoder.Encoder(evaluate.TUNED, "out/entity/grouping-model", "cuda", pooling=settings["pooling"])),
                   ("ORG-tuned", encoder.Encoder(evaluate.TUNED, "out/spike/multitype/model-ORG", "cuda", pooling="mean"))):
    for target, items in chosen.items():
        v = enc.encode(items)
        pairs = np.array([(i, j) for i in range(len(items)) for j in range(i+1, len(items))])
        sc = (v[pairs[:, 0]] * v[pairs[:, 1]]).sum(1)
        thr = {"person-tuned": settings["merge"], "ORG-tuned": 0.8193}[label]
        row = {"pairs": len(pairs), "mean": float(sc.mean()), "p90": float(np.quantile(sc, .9)), "max": float(sc.max())}
        if thr is not None:
            labels = cluster.agglomerate(v, pairs, thr)
            row["clusters_at_person_threshold"] = int(len(set(labels.tolist())))
            row["pairs_ge_threshold"] = int((sc >= thr).sum())
        print(label, target, len(items), json.dumps(row))
    del enc
