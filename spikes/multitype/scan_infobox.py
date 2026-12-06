"""THROWAWAY. First infobox-like template name per article (anywhere in the first 12000 chars)."""
import json, re, sys, collections
sys.path.insert(0, ".")
from src.entity.grouping import wiki
dump = "data/external/viwiki-20261201/viwiki-20261201-pages-articles.xml.bz2"
box = re.compile(r"\{\{\s*((?:infobox|thông tin|hộp thông tin|bảng thông tin)[^|{}\n]{0,60}?)\s*(?:\||\n|\}\})", re.I)
pages, redirects, count = {}, {}, collections.Counter()
for n, (title, target, content) in enumerate(wiki.pages(dump)):
    if target:
        redirects[title] = target; continue
    m = box.search(content[:12000])
    name = m.group(1).lower().strip() if m else ""
    pages[title] = name; count[name] += 1
    if n % 300000 == 0: print(n, flush=True)
json.dump({"pages": pages, "redirects": redirects}, open("out/spike/multitype/infobox.json", "w"), ensure_ascii=False)
json.dump(count.most_common(400), open("out/spike/multitype/infobox_counts.json", "w"), ensure_ascii=False)
print("done")
