"""THROWAWAY. NlpHUST with all four labels, kept per text segment with offsets and scores. Output out/spike/multitype/ner_segments.json"""
import json, sys, time
sys.path.insert(0, ".")
from src.entity import extract, models, text
records = extract.load_records("data/branch_B.jsonl")
flags = extract.read_flags("contract/record_flags.csv")
spec = models.MODELS["nlphust"]
from transformers import AutoModelForTokenClassification, AutoTokenizer, pipeline
folder = models._snapshot(spec)
run = pipeline("token-classification", model=AutoModelForTokenClassification.from_pretrained(folder, use_safetensors=True),
               tokenizer=AutoTokenizer.from_pretrained(folder), device="cuda", aggregation_strategy="first")
inputs = {r["id"]: text.segments(r, flags.get(r["id"], frozenset())) for r in records}
uniq = sorted({v for segs in inputs.values() for _, v in segs}, key=lambda v: (len(v), v))
found = {}
for s in range(0, len(uniq), 2048):
    chunk = uniq[s:s+2048]
    for tx, ents in zip(chunk, run(chunk, batch_size=32), strict=True):
        spans = []
        for e in sorted(ents, key=lambda e: e["start"]):
            lab = e["entity_group"].split("-")[-1]
            if spans and spans[-1][0] == lab and not tx[spans[-1][2]:e["start"]].strip():
                spans[-1][2] = int(e["end"]); spans[-1][3] = min(spans[-1][3], round(float(e["score"]), 4))
            else:
                spans.append([lab, int(e["start"]), int(e["end"]), round(float(e["score"]), 4)])
        found[tx] = spans
out = {rid: [[field, seg, found[seg]] for field, seg in segs] for rid, segs in inputs.items()}
json.dump(out, open("out/spike/multitype/ner_segments.json", "w"), ensure_ascii=False)
print("done")
