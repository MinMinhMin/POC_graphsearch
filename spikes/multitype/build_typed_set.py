"""THROWAWAY. Build a Wikipedia mention set for one entity type (pages chosen by infobox template), same node shape
as the person data (inputs.Item), written to out/spike/multitype/<TYPE>.nodes.jsonl. Needs templates.json and
type_templates.json ({"ORG": [template names], "LOC": [...]})."""
import hashlib, json, sys, random
from collections import defaultdict
sys.path.insert(0, ".")
from src.entity import files
from src.entity.grouping import wiki
TYPE = sys.argv[1]
PAGE_SHARE = float(sys.argv[2]) if len(sys.argv) > 2 else 0.2
PER_PAGE = 30
dump = "data/external/viwiki-20261201/viwiki-20261201-pages-articles.xml.bz2"
t = json.load(open("out/spike/multitype/infobox.json"))
wanted = set(json.load(open("out/spike/multitype/type_templates.json"))[TYPE])
def bucket(title):
    return int(hashlib.sha1(title.encode("utf-8")).hexdigest()[:8], 16) % 1000 / 1000
pages = {title for title, tpl in t["pages"].items() if tpl in wanted and bucket(title) < PAGE_SHARE}
steps = t["redirects"]
redirects = {}
for title in steps:
    cur, seen = title, set()
    while cur in steps and cur not in seen:
        seen.add(cur); cur = steps[cur]
    if cur in pages: redirects[title] = cur
print(TYPE, "pages", len(pages), "redirects", len(redirects), flush=True)
named = wiki.person_names(pages, redirects)
kept = defaultdict(list)
read = 0
for title, target, content in wiki.pages(dump):
    if target: continue
    read += 1
    for row in wiki.rows(title, content, pages, redirects, named):
        for item, page, role in row:
            if role: continue
            rank = int(hashlib.sha1(item.node_id.encode("utf-8")).hexdigest()[:15], 16)
            if len(kept[page]) < PER_PAGE: kept[page].append((rank, item))
            else:
                kept[page].sort(key=lambda x: x[0])
                if rank < kept[page][-1][0]: kept[page][-1] = (rank, item)
    if read % 200000 == 0: print(read, len(kept), flush=True)
nodes = sorted(((item, page, False) for page, found in kept.items() for _, item in found), key=lambda n: n[0].node_id)
files.write_files({f"out/spike/multitype/{TYPE}.nodes.jsonl": files.jsonl(wiki._record(*n) for n in nodes)})
two = sum(1 for v in kept.values() if len({i.record_id for _, i in v}) > 1)
print(TYPE, "nodes", len(nodes), "pages with a mention", len(kept), "pages with >=2 rows", two)
