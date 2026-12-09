"""THROWAWAY. For each type pair: sample record-level pairs from ner_segments.json, build the passage with the
existing pairs.py helpers, score with the local relation filter using type-pair label lists, then ask Jev the
yes/no question for a few that pass. Measures pass rates only (cost model); no quality claim.
Output: out/spike/multitype/relation_sample.json"""
import json, sys, random, itertools, collections, datetime
sys.path.insert(0, ".")
from contract import ids
from src.entity import extract, names
from src.entity.cache import JsonlCache
from src.relation import jev, local, pairs, relations

N_PER = int(sys.argv[1]) if len(sys.argv) > 1 else 120
JEV_PER = int(sys.argv[2]) if len(sys.argv) > 2 else 40
random.seed(11)
d = json.load(open("out/spike/multitype/ner_segments.json"))
records = {r["id"]: r for r in extract.load_records("data/branch_B.jsonl")}
NAME = {"PERSON": "người", "ORGANIZATION": "tổ chức", "LOCATION": "địa điểm"}
LABELS = {
    ("PERSON", "PERSON"): list(relations.LOCAL_LABELS),
    ("ORGANIZATION", "PERSON"): ["làm việc cho", "sở hữu", "thành lập", "là thành viên của", "học tại", "lãnh đạo"],
    ("LOCATION", "PERSON"): ["sinh ra tại", "sống tại", "làm việc tại", "cai quản"],
    ("ORGANIZATION", "ORGANIZATION"): ["là công ty con của", "trực thuộc", "hợp tác với", "sáp nhập với", "cạnh tranh với"],
    ("LOCATION", "ORGANIZATION"): ["đặt tại", "hoạt động tại", "thuộc"],
    ("LOCATION", "LOCATION"): ["thuộc", "nằm cạnh"],
}
def norm(n): return ids.normalize_name(names.strip_honorific(n))
pool = collections.defaultdict(list)
for rid, segs in d.items():
    ents = {}
    for i, (field, seg, spans) in enumerate(segs):
        for lab, a, b, sc in spans:
            if lab in NAME and len(norm(seg[a:b])) >= 2:
                ents.setdefault((lab, norm(seg[a:b])), {}).setdefault(i, []).append((a, b, seg[a:b]))
    for (x, ix), (y, iy) in itertools.combinations(sorted(ents.items()), 2):
        key = tuple(sorted((x[0], y[0])))
        pool[key].append((rid, x, ix, y, iy))
def make(rid, x, ix, y, iy, key):
    """Pair-like object with text and spans, A = first type in key."""
    if x[0] != key[0]: x, ix, y, iy = y, iy, x, ix
    entries = {}
    for side, (e, idx) in enumerate(((x, ix), (y, iy))):
        for i, spans in idx.items():
            field, seg, _ = d[rid][i]
            slot = entries.setdefault((field, seg), (set(), set()))
            for a, b, _ in spans: slot[side].add((a, b))
    record = records[rid]
    keys = pairs._chosen(record, entries)
    if keys is None: return None
    parts, text, spans = pairs._assemble(entries, keys)
    n = [[text[a:b] for a, b in spans[s]] for s in pairs.SIDES]
    if not all(n): return None
    return {"rid": rid, "types": [x[0], y[0]], "text": text, "spans": spans,
            "name_a": min(n[0], key=lambda v: -len(v)), "name_b": min(n[1], key=lambda v: -len(v)),
            "passage": __import__("re").sub(r"\.?\s+\.(\s+|$)", ". ", text).strip()}
sample = {}
for key, rows in pool.items():
    random.shuffle(rows)
    out = []
    for r in rows:
        p = make(*r, key)
        if p: out.append(p)
        if len(out) == N_PER: break
    sample[key] = out
    print(key, "pool", len(rows), "sampled", len(out), flush=True)
# ---- local scorer with per type-pair labels
import torch
from gliner import GLiNER
model = GLiNER.from_pretrained(local._snapshot(True), local_files_only=True).to("cuda").eval()
def score(item, key):
    labels, text, spans = LABELS[key], item["text"], item["spans"]
    marked = [{"start": s, "end": e} for side in "AB" for s, e in spans[side]]
    prepared = model.prepare_batch([text], [NAME[key[0]], NAME[key[1]]], [marked], labels)
    words = prepared["word_input_spans"][0]
    if len(words) < 2: return 0.0
    batch = model.collate_batch(prepared["input_x"], prepared["entity_types"], model.create_collator(), prepared["relation_types"])
    batch["span_idx"] = torch.tensor([[[w[0], w[1]] for w in words]])
    batch["span_mask"] = torch.ones(1, len(words), dtype=torch.long)
    out = model.run_batch(batch, threshold=0.5, adjacency_threshold=0.0)
    scores = torch.sigmoid(out.rel_logits[0].float()).cpu()
    chars = [(prepared["start_token_map"][0][w[0]], prepared["end_token_map"][0][w[1]]) for w in words]
    sides = [next((s for s in "AB" for a, b in spans[s] if a < l and f < b), None) for f, l in chars]
    best = 0.0
    for n, (h, t) in enumerate(out.rel_idx[0].tolist()):
        if not bool(out.rel_mask[0][n]) or h < 0 or t < 0 or not (sides[h] and sides[t]) or sides[h] == sides[t]: continue
        best = max(best, float(scores[n, :len(labels)].max()))
    return round(best, 4)
with torch.no_grad():
    for key, items in sample.items():
        for it in items: it["local"] = score(it, key)
        print(key, "local>=0.5:", sum(i["local"] >= 0.5 for i in items), "/", len(items), flush=True)
del model; torch.cuda.empty_cache()
# ---- Jev yes/no for a few that pass the local filter
RULE = ("Mỗi câu hỏi kèm một đoạn văn tiếng Việt và hai tên A, B (người, tổ chức hoặc địa điểm). Chỉ dựa vào đoạn "
        "văn. Quan hệ trực tiếp là điều đoạn văn nói rõ nối A với B: gia đình, công việc, sở hữu, thành lập, thành viên, "
        "lãnh đạo, trực thuộc, đặt tại, sinh ra hoặc sống tại. Không phải quan hệ trực tiếp: chỉ được kể tên chung một "
        "danh sách; chỉ nhắc cùng đoạn; A và B là cùng một thực thể; phải suy qua bên thứ ba.")
answers, calls = JsonlCache("out/spike/multitype/jev_gate.jsonl"), JsonlCache("out/spike/multitype/jev_gate_calls.jsonl")
send = jev.http_transport(jev.load_key())
questions, owner = {}, {}
for key, items in sample.items():
    passed = [i for i in items if i["local"] >= 0.5][:JEV_PER]
    for n, it in enumerate(passed):
        q = f"{key[0][:3]}|{key[1][:3]}|{n}"
        questions[q] = relations.gate_question(it["passage"], it["name_a"], it["name_b"]); owner[q] = it
now = lambda: datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")
got = jev.ask(questions, RULE, send, answers, calls, "gate", now)
for q, (ans, at) in got.items(): owner[q]["gate"] = ans["noul"]
print("jev tokens", jev.spent(calls))
summary = {}
for key, items in sample.items():
    loc = [i for i in items if i["local"] >= 0.5]; g = [i for i in loc if "gate" in i]
    summary["|".join(key)] = {"sampled": len(items), "local_pass": len(loc), "jev_asked": len(g),
                              "gate_pass_0.8": sum(i["gate"] >= 0.8 for i in g)}
print(json.dumps(summary, ensure_ascii=False, indent=1))
json.dump({"summary": summary, "sample": {"|".join(k): v for k, v in sample.items()}}, open("out/spike/multitype/relation_sample.json", "w"), ensure_ascii=False)
