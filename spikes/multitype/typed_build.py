"""THROWAWAY. Add Organization and Location nodes (from the NlpHUST all-label output) next to the real nodes, write to
out/spike/multitype/typed/, and run contract.check on it to list what the contract rejects."""
import json, sys, shutil, collections
from pathlib import Path
sys.path.insert(0, ".")
import yaml
from contract import ids
from contract.check import check_directory
from src.entity import build, extract, files, names
records = {r["id"]: r for r in extract.load_records("data/branch_B.jsonl")}
d = json.load(open("out/spike/multitype/ner_segments.json"))
nodes = files.read_rows("out/nodes.jsonl"); id_map = files.read_rows("out/id_map.jsonl")
flags = collections.defaultdict(list)
for r in id_map: flags[r["record_id"]] = r["flags"]
PREFIX = {"ORGANIZATION": ("o", "Organization"), "LOCATION": ("l", "Location")}
def norm(n): return ids.normalize_name(names.strip_honorific(n))
new_nodes, new_rows, title_types = [], [], collections.Counter()
other_ids = {n["node_id"] for n in nodes if n["node_type"] == "Other"}
for rid, segs in d.items():
    made = {}
    for i, (field, seg, spans) in enumerate(segs):
        for lab, a, b, sc in spans:
            if lab not in PREFIX: continue
            key = (lab, norm(seg[a:b]))
            if len(key[1]) < 2: continue
            made.setdefault(key, {"name": seg[a:b].strip(" .,;:()-"), "mentions": [], "score": sc})["mentions"].append(
                {"field": field, "start": a, "end": b, "text": seg, "score": sc})
    counters = collections.Counter()
    for (lab, _), e in made.items():
        counters[lab] += 1
        short, typ = PREFIX[lab]
        node_id = f"{rid}~{short}{counters[lab]}"
        new_nodes.append(build._node(node_id, typ, e["name"], [], records[rid], {"extracted_by": "nlphust", "mentions": e["mentions"]}))
        new_rows.append({"record_id": rid, "node_id": node_id, "method": "rule", "confidence": e["score"], "reason": "tách bằng NlpHUST",
                         "flags": flags[rid], "role": "mentioned"})
    if rid in other_ids:
        in_title = {lab for (lab, _), e in made.items() if any(m["field"] == "canonical_name" for m in e["mentions"])}
        title_types["+".join(sorted(in_title)) or "none"] += 1
print("new nodes", collections.Counter(n["node_type"] for n in new_nodes))
print("Other record-nodes by what the title contains:", dict(title_types))
out = Path("out/spike/multitype/typed"); out.mkdir(parents=True, exist_ok=True)
files.write_files({out / "nodes.jsonl": files.jsonl(nodes + new_nodes), out / "id_map.jsonl": files.jsonl(id_map + new_rows)})
onto = Path("out/spike/multitype/typed_ontology"); shutil.copytree("ontology", onto, dirs_exist_ok=True)
nt = yaml.safe_load(open(onto / "node_types.yaml"))
for typ in ("Organization", "Location"):
    nt.append({"name": typ, "origin": "data", "domain": None, "meaning": "", "attributes": [], "path_groups": [], "record_count": 0, "example_record_ids": []})
(onto / "node_types.yaml").write_text(yaml.safe_dump(nt, allow_unicode=True, sort_keys=False, width=1000), encoding="utf-8")
result = check_directory(out, onto, "data/branch_B.jsonl", "contract/record_flags.csv")
msgs = collections.Counter(e.split(":", 1)[-1].strip()[:90] for e in result.errors)
print("contract errors", len(result.errors)); [print(" ", n, m) for m, n in msgs.most_common(6)]
