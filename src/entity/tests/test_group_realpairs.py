"""Bộ đo bước gom trên data thật: rút cặp, đo một cách gom theo cặp đã có nhãn, chọn ngưỡng."""
import unittest

from src.entity.grouping import inputs, realpairs


def item(node, name, record, sentences=True, status=""):
    found = (("câu có tên", ((0, 3),)),) if sentences else ()
    return inputs.Item(node, record, name, f"dòng {record}", (), found, status)


def world():
    """Bốn tên trùng mỗi tên ở 16 dòng (đủ để mỗi phần có vài dòng của mỗi tên), một node không đem so, và hai tên cùng một dòng mỗi dòng."""
    items = []
    for name in ("Trường An", "Quốc hội", "Mai Linh", "Bách Khoa"):
        for row in range(16):
            items.append(item(f"{name}-{row}", name, f"r-{name}-{row}"))
            items.append(item(f"{name}-{row}-b", f"Khoa {name} {row}", f"r-{name}-{row}"))
    items.append(item("bare", "Trường An", "r-bare", sentences=False, status="name_only"))
    return items


def neighbours_of(items):
    """Mỗi node coi ba node kế sau nó là hàng xóm."""
    return [[(i + step) % len(items) for step in (1, 2, 3)] for i in range(len(items))]


class Drawing(unittest.TestCase):
    def setUp(self):
        self.items = world()
        self.parts = realpairs.find_pairs(self.items, neighbours_of(self.items), per_stratum=4, seed=1)

    def pairs(self, part):
        return [(stratum, self.items[a], self.items[b]) for stratum, a, b in self.parts[part]]

    def test_the_two_parts_share_no_node(self):
        used = [{node.node_id for _, a, b in self.pairs(part) for node in (a, b)} for part in realpairs.PARTS]
        self.assertTrue(all(used))
        self.assertEqual(used[0] & used[1], set())

    def test_each_stratum_holds_the_pairs_it_names_and_only_compared_nodes(self):
        for part in realpairs.PARTS:
            for stratum, a, b in self.pairs(part):
                with self.subTest(stratum=stratum, a=a.node_id, b=b.node_id):
                    self.assertEqual((a.status, b.status), ("", ""))
                    self.assertEqual(a.record_id == b.record_id, stratum == "cùng dòng")
                    if stratum != "cùng dòng":
                        self.assertEqual(a.name == b.name, stratum == "cùng tên, khác dòng")

    def test_names_take_turns_so_one_big_name_cannot_fill_a_stratum(self):
        for part in realpairs.PARTS:
            named = [a.name for stratum, a, _ in self.pairs(part) if stratum == "cùng tên, khác dòng"]
            self.assertEqual(len(named), 4)
            self.assertGreaterEqual(len(set(named)), 3)

    def test_no_pair_is_drawn_twice_or_again_after_being_excluded(self):
        drawn = [frozenset((a.node_id, b.node_id)) for part in realpairs.PARTS for _, a, b in self.pairs(part)]
        self.assertEqual(len(drawn), len(set(drawn)))
        again = realpairs.find_pairs(self.items, neighbours_of(self.items), per_stratum=4, seed=1,
                                     skip=set(drawn))
        later = {frozenset((self.items[a].node_id, self.items[b].node_id))
                 for part in realpairs.PARTS for _, a, b in again[part]}
        self.assertEqual(later & set(drawn), set())

    def test_nodes_already_used_for_choosing_never_reach_the_test_part(self):
        used = {node.node_id for _, a, b in self.pairs("test") for node in (a, b)}
        again = realpairs.find_pairs(self.items, neighbours_of(self.items), per_stratum=4, seed=1, held=used)
        later = {self.items[i].node_id for _, a, b in again["test"] for i in (a, b)}
        self.assertTrue(later)
        self.assertEqual(later & used, set())

    def test_the_same_seed_draws_the_same_pairs(self):
        self.assertEqual(self.parts, realpairs.find_pairs(self.items, neighbours_of(self.items), per_stratum=4, seed=1))


class Measuring(unittest.TestCase):
    ITEMS = [item("a", "Trường An", "r1"), item("b", "Trường An", "r2"), item("c", "Trường An", "r3"),
             item("d", "VCCorp", "r4", sentences=False), item("e", "Công ty VCCorp", "r5"),
             item("f", "Khoa Toán", "r1")]

    def measured(self, merged, labelled, famous=0):
        position = {found.node_id: i for i, found in enumerate(self.ITEMS)}
        labels = [position[found.node_id] for found in self.ITEMS]
        for group in merged:
            for node in group:
                labels[position[node]] = position[group[0]]
        return realpairs.measure(self.ITEMS, labels, labelled, famous=famous)

    def test_precision_is_counted_in_every_group_a_merged_pair_belongs_to_and_unsure_is_set_aside(self):
        found = self.measured([("a", "b", "c"), ("d", "e"), ], [
            ("find", "a", "b", "same"), ("find", "a", "c", "different"), ("find", "b", "c", "unsure"),
            ("find", "d", "e", "same"), ("find", "a", "f", "different")])
        groups = found["groups"]
        self.assertEqual(groups["cùng tên, khác dòng"], {"right": 1, "wrong": 1, "unsure": 1, "precision": 0.5})
        self.assertEqual(groups["khác tên"], {"right": 1, "wrong": 0, "unsure": 0, "precision": 1.0})
        self.assertEqual(groups["ít thông tin"]["right"], 1)
        self.assertEqual(groups["cùng dòng"], {"right": 0, "wrong": 0, "unsure": 0, "precision": None})

    def test_found_counts_true_pairs_of_the_model_free_sample_against_merging_equal_names(self):
        found = self.measured([("d", "e")], [
            ("find", "a", "b", "same"), ("find", "d", "e", "same"), ("find", "a", "c", "different"),
            ("merged", "b", "c", "same"), ("control", "a", "c", "same")])
        self.assertEqual((found["same"], found["found"], found["found_by_name"]), (2, 1, 1))

    def test_pairs_of_the_biggest_clusters_form_their_own_group(self):
        found = self.measured([("a", "b", "c"), ("d", "e")],
                              [("merged", "a", "b", "same"), ("merged", "d", "e", "different")], famous=1)
        self.assertEqual(found["groups"]["được nhắc nhiều"], {"right": 1, "wrong": 0, "unsure": 0, "precision": 1.0})


def measured(precisions, found=5, by_name=3):
    return {"groups": {name: {"precision": value, "right": 0, "wrong": 0, "unsure": 0}
                       for name, value in precisions.items()}, "found": found, "found_by_name": by_name, "same": 9}


class Choosing(unittest.TestCase):
    def test_the_threshold_finding_most_among_those_where_every_group_is_above_the_bar(self):
        table = [(0.9, measured({"khác tên": 1.0}, found=4)), (0.8, measured({"khác tên": 0.9}, found=7)),
                 (0.7, measured({"khác tên": 0.9, "cùng dòng": 0.8}, found=8))]
        self.assertEqual(realpairs.choose(table, goal=0.85), 0.8)

    def test_exactly_the_bar_is_not_above_it(self):
        self.assertIsNone(realpairs.choose([(0.9, measured({"khác tên": 0.85}))], goal=0.85))

    def test_a_threshold_finding_less_than_equal_names_does_not_count(self):
        table = [(0.95, measured({"khác tên": 1.0}, found=2, by_name=3))]
        self.assertIsNone(realpairs.choose(table, goal=0.85))

    def test_when_only_precision_counts_a_threshold_finding_less_than_equal_names_can_be_chosen(self):
        table = [(0.95, measured({"khác tên": 1.0}, found=1, by_name=3)),
                 (0.9, measured({"khác tên": 0.9}, found=2, by_name=3)),
                 (0.8, measured({"khác tên": 0.8}, found=3, by_name=3))]
        self.assertEqual(realpairs.choose(table, goal=0.85, require_found=False), 0.9)

    def test_a_tie_goes_to_the_higher_threshold(self):
        table = [(0.9, measured({"khác tên": 0.9}, found=7)), (0.8, measured({"khác tên": 0.9}, found=7))]
        self.assertEqual(realpairs.choose(table, goal=0.85), 0.9)


def told(node, name, record, title, *sentences):
    return inputs.Item(node, record, name, title, (), tuple((sentence, ()) for sentence in sentences), "")


def rows_in(part, count):
    return [name for name in (f"row-{n}" for n in range(400)) if realpairs.part_of(name) == part][:count]


class Leakage(unittest.TestCase):
    """Ranh giới giữa bộ dạy và bộ đo: không chung dòng, tên dòng, câu, và (khi dạy) tên."""

    def setUp(self):
        r = rows_in("calibration", 5)
        self.items = [
            told("đo", "Bộ Công an", r[0], "Dòng Một", "Câu một."),
            told("cùng-dòng", "Khác", r[0], "Dòng Hai", "x1"),
            told("cùng-tên-dòng", "Khác 2", r[1], "dòng một", "x2"),
            told("cùng-câu", "Khác 3", r[2], "Dòng Ba", "câu  một."),
            told("cùng-tên", "bộ công an", r[3], "Dòng Bốn", "x3"),
            told("sạch", "Bộ Y tế", r[4], "Dòng Năm", "x4")]

    def test_a_node_is_tainted_by_a_shared_row_title_sentence_or_name(self):
        self.assertEqual(realpairs.tainted(self.items, {"đo"}),
                         {"đo", "cùng-dòng", "cùng-tên-dòng", "cùng-câu", "cùng-tên"})
        self.assertEqual(realpairs.tainted(self.items, {"đo"}, names=False),
                         {"đo", "cùng-dòng", "cùng-tên-dòng", "cùng-câu"})
        self.assertEqual(realpairs.tainted(self.items, ()), set())

    def test_training_may_only_use_clean_compared_nodes_outside_the_gate_part(self):
        gate = told("cổng", "Sở Mới", rows_in("test", 1)[0], "Dòng Sáu", "x5")
        bare = inputs.Item("trơ", rows_in("calibration", 6)[5], "Hội Mới", "Dòng Bảy", (), (), "name_only")
        items = [*self.items, gate, bare]
        chosen = realpairs.train_pool(items, measured={"đo"})
        self.assertEqual([items[i].node_id for i in chosen], ["sạch"])


if __name__ == "__main__":
    unittest.main()
