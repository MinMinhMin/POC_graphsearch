import unittest

from src.entity.grouping import inputs


def mention(text, name, field="description", at=0):
    start = text.index(name, at)
    return {"field": field, "start": start, "end": start + len(name), "text": text, "score": 0.9}


def node(record, number, name, mentions=(), title=None, node_type="Person"):
    title = title or name
    return {"node_id": f"{record}~p{number}", "node_type": node_type, "name": name, "aliases": [],
            "attributes": {"mentions": list(mentions), "record": {"canonical_name": title}}, "source_ids": [record]}


def row(node_id, flags=()):
    return {"record_id": node_id.split("~")[0], "node_id": node_id, "flags": list(flags)}


class Kinds(unittest.TestCase):
    def organization(self, record, number, name, mentions=(), title=None):
        return dict(node(record, number, name, mentions, title, "Organization"), node_id=f"{record}~o{number}")

    def test_items_of_a_kind_are_only_nodes_of_that_kind_and_companions_are_the_same_kind(self):
        nodes = [self.organization("r", 1, "Công ty A"), self.organization("r", 2, "Công ty B"),
                 node("r", 1, "Lê An")]
        found = inputs.items(nodes, [], "Organization")
        self.assertEqual([item.node_id for item in found], ["r~o1", "r~o2"])
        self.assertEqual(found[0].others, ("Công ty B",))
        self.assertEqual([item.node_id for item in inputs.items(nodes, [])], ["r~p1"])

    def test_an_organization_that_is_only_its_record_title_is_not_compared(self):
        title = "Trường THCS Tân Hà (Lâm Hà, Lâm Đồng)"
        school = self.organization("s", 1, title, [mention(title, "Trường THCS Tân Hà", "canonical_name")], title)
        (found,) = inputs.items([school], [], "Organization")
        self.assertEqual(found.status, "name_only")


class Render(unittest.TestCase):
    def test_name_title_companions_and_marked_sentence(self):
        sentence = "Sau này từ chức đi tu, theo Trần Nhân Tông lên Trúc Lâm."
        nodes = [node("r", 3, "Trần Nhân Tông", [mention(sentence, "Trần Nhân Tông")], "Huyền Quang"),
                 node("r", 1, "Huyền Quang", [mention("Huyền Quang", "Huyền Quang", "canonical_name")]),
                 node("r", 2, "Lý Tái Đạo", title="Huyền Quang")]
        found = {item.name: item for item in inputs.items(nodes, [row(n["node_id"]) for n in nodes])}
        self.assertEqual(inputs.render(found["Trần Nhân Tông"]),
                         "[M] Trần Nhân Tông [/M] | Tiêu đề: Huyền Quang | Cùng dòng: Huyền Quang, Lý Tái Đạo | "
                         "Sau này từ chức đi tu, theo [M] Trần Nhân Tông [/M] lên Trúc Lâm.")

    def test_empty_parts_are_left_out(self):
        item = inputs.items([node("r", 1, "A", title="B")], [])[0]
        self.assertEqual(inputs.render(item), "[M] A [/M] | Tiêu đề: B")

    def test_every_mention_of_a_sentence_is_marked_once_and_overlaps_are_dropped(self):
        sentence = "Lê Lợi gặp lại Lê Lợi."
        twice = [mention(sentence, "Lê Lợi"), mention(sentence, "Lê Lợi", at=5),
                 {"field": "description", "start": 3, "end": 9, "text": sentence}]
        item = inputs.items([node("r", 1, "Lê Lợi", twice)], [])[0]
        self.assertEqual(len(item.sentences), 1)
        self.assertEqual(inputs.render(item), "[M] Lê Lợi [/M] | Tiêu đề: Lê Lợi | [M] Lê Lợi [/M] gặp lại [M] Lê Lợi [/M].")

    def test_name_mentions_are_not_sentences_but_attrs_description_is(self):
        mentions = [mention("Lê Lợi", "Lê Lợi", "canonical_name"),
                    mention("Vua Lê Lợi.", "Lê Lợi", "attrs.description")]
        item = inputs.items([node("r", 1, "Lê Lợi", mentions)], [])[0]
        self.assertEqual([sentence for sentence, _ in item.sentences], ["Vua Lê Lợi."])


class Status(unittest.TestCase):
    def status(self, nodes, flags=()):
        return inputs.items(nodes, [row(n["node_id"], flags) for n in nodes])[0].status

    def test_a_bare_name_is_name_only(self):
        self.assertEqual(self.status([node("r", 1, "Lê Lợi", title="  lê  LỢI ")]), "name_only")

    def test_a_companion_or_another_title_gives_content(self):
        self.assertEqual(self.status([node("r", 1, "A", title="A"), node("r", 2, "B", title="A")]), "")
        self.assertEqual(self.status([node("r", 1, "A", title="A (diễn viên)")]), "")

    def test_test_records_are_marked(self):
        self.assertEqual(self.status([node("r", 1, "A", title="B")], ["test_record"]), "test_record")


class Items(unittest.TestCase):
    def test_only_people_sorted_by_node_id_and_companions_unique(self):
        nodes = [node("b", 1, "C"), node("a", 2, "Y"), node("a", 1, "X"), node("a", 3, "Y"),
                 node("a", 4, "Công ty", node_type="Other")]
        found = inputs.items(nodes, [])
        self.assertEqual([item.node_id for item in found], ["a~p1", "a~p2", "a~p3", "b~p1"])
        self.assertEqual(found[0].others, ("Y",))
        self.assertEqual(found[1].others, ("X", "Y"))


if __name__ == "__main__":
    unittest.main()
