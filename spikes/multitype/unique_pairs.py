"""THROWAWAY. Unique pairs (asked once even when seen in many records) by type pair, by normalized name."""
import json, sys, itertools, collections
sys.path.insert(0, ".")
from contract import ids
from src.entity import names
d = json.load(open("out/spike/multitype/ner_segments.json"))
def norm(n): return ids.normalize_name(names.strip_honorific(n))
T = ("PERSON", "ORGANIZATION", "LOCATION")
uniq = {}
for rid, segs in d.items():
    ents = {}
    for i, (field, seg, spans) in enumerate(segs):
        for lab, a, b, sc in spans:
            if lab in T and len(norm(seg[a:b])) >= 2: ents.setdefault((lab, norm(seg[a:b])), set()).add(i)
    for (x, sx), (y, sy) in itertools.combinations(sorted(ents.items()), 2):
        k = (x, y)
        close = bool(sx & sy)
        uniq[k] = uniq.get(k, False) or close
res = collections.Counter(); resS = collections.Counter()
for (x, y), close in uniq.items():
    key = "|".join(sorted((x[0], y[0])))
    res[key] += 1
    if close: resS[key] += 1
print("unique pairs", dict(res), sum(res.values())); print("unique same-segment", dict(resS), sum(resS.values()))
json.dump({"unique": res, "unique_same_segment": resS}, open("out/spike/multitype/unique_pairs.json", "w"))
