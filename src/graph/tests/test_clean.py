"""src/graph/clean.py: từng luật làm sạch trên một bộ dữ liệu nhỏ bịa ra, và load_dir không ghi sổ cái."""
import json
import tempfile
import unittest
from pathlib import Path

from src.graph import build, clean
from src.graph.cli import load_dir
from src.graph.store import MemoryStore

ROOT = Path(__file__).resolve().parents[3]


def mention(text, word):
    start = text.index(word)
    return {"field": "description", "start": start, "end": start + len(word), "text": text}


class Dataset:
    """Dựng nhanh một thư mục dữ liệu theo contract: mỗi mention là một node của một bản ghi riêng."""

    def __init__(self):
        self.nodes, self.edges, self.groups = [], [], {"Person": {}, "Organization": {}, "Location": {}}

    def node(self, key, node_type, name, group=None, mentions=None):
        node_id = f"{key}~{node_type[0].lower()}1"
        self.nodes.append({"node_id": node_id, "node_type": node_type, "name": name, "aliases": [],
                           "attributes": {"mentions": mentions or []}, "source_ids": [key]})
        if node_type != "Other":
            gid = group or node_id
            row = self.groups[node_type].setdefault(gid, {"name": name, "node_ids": []})
            row["node_ids"].append(node_id)
        return node_id

    def edge(self, relation, source, target):
        self.edges.append({"relation_type": relation, "source": {"node_id": source}, "target": {"node_id": target},
                           "attributes": {}, "provenance": {"record_id": source.split("~")[0], "field": "description",
                                                            "evidence": "câu", "method": "model", "confidence": 0.9,
                                                            "extracted_at": "2026-01-01"}})

    def write(self, directory):
        def dump(name, rows):
            (directory / f"{name}.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows),
                                                     encoding="utf-8")
        dump("nodes", self.nodes)
        dump("edges", self.edges)
        dump("id_map", [{"record_id": n["source_ids"][0], "node_id": n["node_id"]} for n in self.nodes])
        for node_type, (members, groups, key) in clean.GROUPED.items():
            dump(groups, [{key: gid, "name": row["name"], "aliases": [], "node_ids": row["node_ids"],
                           "source_ids": [i.split("~")[0] for i in row["node_ids"]]}
                          for gid, row in self.groups[node_type].items()])
            dump(members, [{"node_id": i, key: gid} for gid, row in self.groups[node_type].items() for i in row["node_ids"]])


class CleanTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.src, self.out = Path(self.tmp.name) / "raw", Path(self.tmp.name) / "clean"
        self.src.mkdir()
        self.data = Dataset()

    def run_clean(self):
        self.data.write(self.src)
        before = {p.name: p.read_text(encoding="utf-8") for p in self.src.iterdir()}
        report = clean.run(self.src, self.out)
        self.assertEqual({p.name: p.read_text(encoding="utf-8") for p in self.src.iterdir()}, before)  # gốc không đổi
        rows = lambda name: [json.loads(line) for line in (self.out / name).read_text(encoding="utf-8").splitlines()]
        names = {}
        for _, groups, key in clean.GROUPED.values():
            for row in rows(f"{groups}.jsonl") if groups != "persons" else []:
                for member in row["node_ids"]:
                    names[member] = (row[key], row["name"])
        return report, rows("edges.jsonl"), names, rows("dropped_edges.jsonl")

    def test_same_unambiguous_place_is_merged_with_synonyms(self):
        d = self.data
        people = [d.node(f"p{i}", "Person", f"Người {i}") for i in range(3)]
        places = [d.node("a", "Location", "Việt Nam"), d.node("b", "Location", "VN"), d.node("c", "Location", "Việt Nam")]
        for person, place in zip(people, places):
            d.edge("born_in", person, place)
        _, edges, names, _ = self.run_clean()
        self.assertEqual(len({names[p][0] for p in places}), 1)
        self.assertEqual(names[places[0]][1], "Việt Nam")
        self.assertEqual(len(edges), 3)

    def test_same_name_places_need_the_same_narrow_parent(self):
        d = self.data
        nghe_an, ha_tinh = d.node("na", "Location", "Nghệ An"), d.node("ht", "Location", "Hà Tĩnh")
        viet_nam = d.node("vn", "Location", "Việt Nam")
        same_1, same_2 = d.node("x1", "Location", "xã Tân Lập"), d.node("x2", "Location", "Xã Tân Lập")
        other = d.node("x3", "Location", "xã Tân Lập")
        only_country_1, only_country_2 = d.node("y1", "Location", "xã Hòa Sơn"), d.node("y2", "Location", "xã Hòa Sơn")
        for child, parent in ((same_1, nghe_an), (same_2, nghe_an), (other, ha_tinh),
                              (only_country_1, viet_nam), (only_country_2, viet_nam)):
            d.edge("located_in", child, parent)
        _, _, names, _ = self.run_clean()
        self.assertEqual(names[same_1][0], names[same_2][0])
        self.assertNotEqual(names[same_1][0], names[other][0])
        self.assertNotEqual(names[only_country_1][0], names[only_country_2][0])

    def test_province_with_a_village_parent_is_not_merged_into_the_province(self):
        d = self.data
        person = d.node("p", "Person", "Người A")
        province, village = d.node("h1", "Location", "Hòa Bình"), d.node("h2", "Location", "Hòa Bình")
        district = d.node("d", "Location", "huyện Kiến Xương")
        d.edge("born_in", person, province)
        d.edge("located_in", village, district)
        _, _, names, _ = self.run_clean()
        self.assertNotEqual(names[province][0], names[village][0])

    def test_truncated_place_mention_is_dropped(self):
        d = self.data
        person = d.node("p", "Person", "Người A")
        for i in range(2):  # "Việt Nam" là địa danh đã biết
            d.edge("born_in", d.node(f"q{i}", "Person", f"Người {i}"), d.node(f"v{i}", "Location", "Việt Nam"))
        cut = d.node("n", "Location", "Nam", mentions=[mention("Ông sinh tại Việt Nam.", "Nam")])
        d.edge("born_in", person, cut)
        report, edges, _, dropped = self.run_clean()
        self.assertEqual(len(edges), 2)
        self.assertIn("mảnh địa danh bị cắt", report["dropped"])
        self.assertEqual(dropped[0]["edge"]["target"]["node_id"], cut)

    def test_other_generic_and_listed_non_person_edges_are_dropped(self):
        d = self.data
        person = d.node("p", "Person", "Người A")
        other = d.node("o", "Other", "Một sản phẩm")
        generic = d.node("g", "Organization", "Bộ")
        fake = d.node("f", "Person", "Hòa Phát")
        company = d.node("c", "Organization", "Tập đoàn Hòa Phát")
        # người thật làm chủ công ty mang tên mình: KHÔNG bị bỏ
        eponym = d.node("e", "Person", "Bình An")
        own = d.node("c2", "Organization", "Công ty Bình An")
        for source, target in ((person, other), (person, generic), (fake, company), (eponym, own)):
            d.edge("works_for", source, target)
        _, edges, _, _ = self.run_clean()
        self.assertEqual([(e["source"]["node_id"], e["target"]["node_id"]) for e in edges], [(eponym, own)])

    def test_wrong_group_member_is_split_but_spelling_variants_stay(self):
        d = self.data
        people = [d.node(f"p{i}", "Person", f"Người {i}") for i in range(4)]
        wrong_2 = d.node("a", "Location", "An Giang", group="a~l1")
        wrong_1 = d.node("b", "Location", "Kiên Giang", group="a~l1")
        # mention mang mã nhóm lại là mention sai tên: phần đúng tên phải nhận mã khác và id_remap ghi lại
        holder = d.node("f", "Location", "Quảng Nam", group="f~l1")
        kept = d.node("g", "Location", "Nam Định", group="f~l1")
        d.groups["Location"]["f~l1"]["name"] = "Nam Định"
        d.edge("born_in", d.node("p8", "Person", "Người 8"), holder)
        d.edge("born_in", d.node("p9", "Person", "Người 9"), kept)
        variant_1 = d.node("c", "Location", "TX Nghi Sơn", group="c~l1")
        variant_2 = d.node("e", "Location", "Thị xã Nghi Sơn", group="c~l1")
        for person, place in zip(people, (wrong_1, wrong_2, variant_1, variant_2)):
            d.edge("born_in", person, place)
        _, _, names, _ = self.run_clean()
        self.assertEqual(names[wrong_1][1], "Kiên Giang")
        self.assertEqual(names[wrong_2], ("a~l1", "An Giang"))  # mã nhóm gốc giữ cho phần đúng tên
        self.assertEqual(names[variant_1][0], names[variant_2][0])
        self.assertEqual((names[holder], names[kept]), (("f~l1", "Quảng Nam"), ("g~l1", "Nam Định")))
        self.assertEqual(json.loads((self.out / "id_remap.json").read_text(encoding="utf-8")), {"f~l1": "g~l1"})

    def test_mentions_without_edges_leave_the_group_and_self_loops_are_dropped(self):
        d = self.data
        person = d.node("p", "Person", "Người A")
        used = d.node("a", "Location", "Hà Nội", group="a~l1")
        idle = d.node("b", "Location", "Hà Nội", group="a~l1")
        twin = d.node("c", "Location", "thành phố Hà Nội")
        d.edge("born_in", person, used)
        d.edge("located_in", twin, used)  # gộp xong thì tự nối chính nó
        _, edges, names, _ = self.run_clean()
        self.assertNotIn(idle, names)
        self.assertEqual(len(edges), 1)

    def test_organizations_merge_only_when_listed(self):
        d = self.data
        people = [d.node(f"p{i}", "Person", f"Người {i}") for i in range(4)]
        orgs = [d.node("a", "Organization", "Vingroup"), d.node("b", "Organization", "Vingroup"),
                d.node("c", "Organization", "Trường THCS Lê Hồng Phong"),
                d.node("e", "Organization", "Trường THCS Lê Hồng Phong")]
        for person, org in zip(people, orgs):
            d.edge("works_for", person, org)
        _, _, names, _ = self.run_clean()
        self.assertEqual(names[orgs[0]][0], names[orgs[1]][0])
        self.assertNotEqual(names[orgs[2]][0], names[orgs[3]][0])

    def test_aliases_naming_another_entity_are_removed(self):
        d = self.data
        people = [d.node(f"p{i}", "Person", f"Người {i}") for i in range(6)]
        province = d.node("nd", "Location", "Nam Định", group="nd~l1")
        stray = d.node("vn", "Location", "Việt Nam", group="nd~l1")
        spelled = d.node("nd2", "Location", "tỉnh Nam Định", group="nd~l1")
        group_co = d.node("vg", "Organization", "Vingroup", group="vg~o1")
        school = d.node("vs", "Organization", "Vinschool", group="vg~o1")
        car = d.node("g1", "Organization", "Công ty GSM", group="g1~o1")
        idle = d.node("g2", "Organization", "Vingroup", group="g1~o1")  # không có cạnh, chỉ để lại alias
        station = d.node("tv", "Organization", "Đài Truyền hình Việt Nam", group="tv~o1")
        short = d.node("vtv", "Organization", "VTV")
        for person, target in zip(people, (province, spelled, group_co, school, car, station)):
            d.edge("works_for", person, target)
        d.edge("works_for", people[0], short)
        self.data.write(self.src)
        for name, rows in (("locations", {"nd~l1": ["Việt Nam", "tỉnh Nam Định", "tỉnh"]}),
                           ("organizations", {"vg~o1": ["Vinschool", "Tập đoàn Vingroup"], "g1~o1": ["Vingroup", "GSM"],
                                              "tv~o1": ["VTV"]})):
            path = self.src / f"{name}.jsonl"
            groups = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
            for row in groups:
                row["aliases"] = rows.get(row[f"{name[:-1]}_id"], [])
            path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in groups), encoding="utf-8")
        clean.run(self.src, self.out)
        found = {}
        for name in ("locations", "organizations"):
            for line in (self.out / f"{name}.jsonl").read_text(encoding="utf-8").splitlines():
                row = json.loads(line)
                for member in row["node_ids"]:
                    found[member] = (row["name"], row["aliases"])
        self.assertEqual(found[province], ("Nam Định", ["tỉnh Nam Định"]))
        self.assertEqual(found[stray][0], "Việt Nam")
        self.assertEqual(found[group_co], ("Vingroup", ["Tập đoàn Vingroup"]))
        self.assertEqual(found[school][0], "Vinschool")  # tổ chức khác trong danh sách: tách khỏi nhóm
        self.assertEqual(found[car], ("Công ty GSM", ["GSM"]))
        self.assertEqual(found[station], found[short])  # viết tắt đã khai: một node
        self.assertEqual(found[station], ("Đài Truyền hình Việt Nam", ["VTV"]))
        self.assertNotIn(idle, found)  # mention không có cạnh rời nhóm

    def test_cleaned_folder_builds_and_loads_without_ledger(self):
        d = self.data
        person = d.node("p", "Person", "Người A")
        d.node("x", "Other", "Sản phẩm")
        d.edge("born_in", person, d.node("a", "Location", "Hà Nội"))
        self.run_clean()
        store = MemoryStore()
        with self.assertRaises(ValueError):  # không sổ cái thì phải reset
            load_dir(store, self.out, ROOT / "ontology", reset=False, records=None, ledger=False)
        graph, rejected, _ = load_dir(store, self.out, ROOT / "ontology", reset=True, records=None, connected_only=True,
                                      ledger=False)
        self.assertEqual(sorted(n["node_type"] for n in graph["nodes"]), ["Location", "Person"])
        self.assertEqual(rejected, [])
        self.assertEqual(store.read_state(), build.empty_state())
        with self.assertRaises(ValueError):  # database không có sổ cái: không cho nạp tiếp
            load_dir(store, self.out, ROOT / "ontology", reset=False, records=None)


if __name__ == "__main__":
    unittest.main()
