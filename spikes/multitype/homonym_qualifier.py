"""THROWAWAY. Same 'Trường THCS ...' schools, but the node name keeps the qualifier in parentheses (district, province)."""
import json, sys, numpy as np
sys.path.insert(0, ".")
from contract import ids
from src.entity import extract, names
from src.entity.grouping import encoder, evaluate, inputs, cluster
d = json.load(open("out/spike/multitype/ner_segments.json"))
records = {r["id"]: r for r in extract.load_records("data/branch_B.jsonl")}
def norm(n): return ids.normalize_name(names.strip_honorific(n))
sets = {}
for target in ("trường thcs nguyễn trãi", "trường thcs lê quý đôn", "trường thcs chu văn an"):
    items = []
    for rid, segs in d.items():
        for field, seg, spans in segs:
            if field != "canonical_name": continue
            for lab, a, b, sc in spans:
                if lab == "ORGANIZATION" and norm(seg[a:b]) == target and ids.normalize_name(records[rid]["canonical_name"]).startswith(target):
                    full = records[rid]["canonical_name"]
                    items.append(inputs.Item(f"{rid}~o1", rid, full, full, (), (), ""))     # name = whole title with qualifier
    sets[target] = items
for label, enc, thr in (("person-tuned", encoder.Encoder(evaluate.TUNED, "out/entity/grouping-model", "cuda", pooling="mean"), 0.7982),
                        ("ORG-tuned", encoder.Encoder(evaluate.TUNED, "out/spike/multitype/model-ORG", "cuda", pooling="mean"), 0.8193)):
    for target, items in sets.items():
        # name==title makes the item look name-only; status is not used when encoding, so it is encoded anyway
        v = enc.encode(items)
        pairs = np.array([(i, j) for i in range(len(items)) for j in range(i+1, len(items))])
        sc = (v[pairs[:, 0]] * v[pairs[:, 1]]).sum(1)
        labels = cluster.agglomerate(v, pairs, thr)
        print(label, target, len(items), "mean cos", round(float(sc.mean()), 3), "clusters at its threshold:", len(set(labels.tolist())), "of", len(items))
