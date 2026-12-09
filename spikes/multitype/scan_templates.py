"""THROWAWAY. One pass over viwiki: first template name of each article, redirects, link counts. Output: JSON."""
import json, re, sys, collections
sys.path.insert(0, ".")
from src.entity.grouping import wiki, wikitext
dump = "data/external/viwiki-20261201/viwiki-20261201-pages-articles.xml.bz2"
first = re.compile(r"\{\{\s*([^|{}\n]{2,60}?)\s*(?:\||\n|\}\})")
pages, redirects = {}, {}
count = collections.Counter()
for n, (title, target, content) in enumerate(wiki.pages(dump)):
    if target:
        redirects[title] = target
        continue
    head = content[:4000]
    m = first.search(head)
    name = m.group(1).lower() if m else ""
    pages[title] = name
    count[name] += 1
    if n % 200000 == 0:
        print(n, len(pages), flush=True)
json.dump({"pages": pages, "redirects": redirects}, open("out/spike/multitype/templates.json", "w"), ensure_ascii=False)
print(json.dumps(count.most_common(80), ensure_ascii=False))
