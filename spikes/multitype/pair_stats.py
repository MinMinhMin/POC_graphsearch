"""THROWAWAY. Candidate pairs by type pair and by how close the two names are, from ner_segments.json (no grouping)."""
import json, sys, collections, itertools
sys.path.insert(0, ".")
from contract import ids
from src.entity import names
TYPES = ("PERSON", "ORGANIZATION", "LOCATION")
SHORT = {"PERSON": "Người", "ORGANIZATION": "Tổ chức", "LOCATION": "Địa điểm"}
d = json.load(open("out/spike/multitype/ner_segments.json"))
def norm(n): return ids.normalize_name(names.strip_honorific(n))
nodes = collections.Counter()
raw = collections.Counter()           # (type pair, closeness) -> record-level pairs
for rid, segs in d.items():
    ents = {}                          # (type, name) -> set of segment indexes
    for i, (field, seg, spans) in enumerate(segs):
        for lab, a, b, sc in spans:
            if lab not in TYPES: continue
            n = norm(seg[a:b])
            if len(n) < 2: continue
            ents.setdefault((lab, n), set()).add(i)
    for (lab, n) in ents: nodes[lab] += 1
    for (x, sx), (y, sy) in itertools.combinations(sorted(ents.items()), 2):
        pair = tuple(sorted((x[0], y[0])))
        close = "same_segment" if sx & sy else "same_record_other_segment"
        raw[(pair, close)] += 1
print("nodes (per record, by type):", dict(nodes), "total", sum(nodes.values()))
tot = collections.Counter()
for (pair, close), n in sorted(raw.items(), key=lambda kv: -kv[1]):
    print(f"{SHORT[pair[0]]}-{SHORT[pair[1]]:9s} {close:26s} {n}")
    tot[pair] += n
print("total pairs", sum(raw.values()), "same segment", sum(n for (p, c), n in raw.items() if c == "same_segment"))
json.dump({"nodes": nodes, "raw": {f"{p[0]}|{p[1]}|{c}": n for (p, c), n in raw.items()}}, open("out/spike/multitype/pair_stats.json", "w"))
