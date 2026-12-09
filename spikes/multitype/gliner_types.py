"""THROWAWAY. GLiNER zero-shot with several type labels on a random sample of the texts the entity stage reads."""
import json, random, sys, collections
sys.path.insert(0, ".")
from src.entity import extract, models, text
records = extract.load_records("data/branch_B.jsonl")
flags = extract.read_flags("contract/record_flags.csv")
texts = sorted({v for r in records for _, v in text.segments(r, flags.get(r["id"], frozenset()))})
random.seed(7)
sample = random.sample(texts, 3000)
labels = ["tên người", "tổ chức", "địa điểm", "sự kiện", "dự án", "công ty"]
import torch
from gliner import GLiNER
net = GLiNER.from_pretrained(str(models.gliner_directory()), local_files_only=True).to("cuda").eval()
out = []
with torch.no_grad():
    for s in range(0, len(sample), 16):
        chunk = sample[s:s+16]
        found = net.inference(chunk, labels, threshold=0.3, batch_size=8)
        for t, ents in zip(chunk, found):
            out.append({"text": t, "spans": [[e["label"], t[e["start"]:e["end"]], round(float(e["score"]), 3)] for e in ents]})
json.dump(out, open("out/spike/multitype/gliner_types.json", "w"), ensure_ascii=False)
c = collections.Counter(l for o in out for l, _, sc in o["spans"] if sc >= 0.5)
print("spans >=0.5 per label", c)
