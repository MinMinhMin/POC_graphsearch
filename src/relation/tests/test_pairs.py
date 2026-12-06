"""Cặp người ứng viên: sinh từ node cùng dòng, gộp theo người, kèm đoạn văn và câu bằng chứng."""
import unittest

from src.entity.kinds import LOCATION, ORGANIZATION, PERSON
from src.relation import pairs
from src.relation.tests.support import DESCRIPTION, MOTHER, NAME, Data, family, record, workplace

ALL = (PERSON, ORGANIZATION, LOCATION)


def found(data, **options):
    return pairs.candidates(data.records, data.nodes, data.membership, data.id_rows, **options)


class Candidates(unittest.TestCase):
    def test_two_people_of_a_row_make_a_pair_with_the_row_name_and_their_sentence(self):
        [pair], counts = found(family())
        self.assertEqual((pair.end_a, pair.end_b, pair.record_id), ("p-hoan", "p-tong", "r1"))
        self.assertEqual((pair.node_a, pair.node_b), (("r1~p1",), ("r1~p2",)))
        self.assertEqual(pairs.passage(pair), f"Ngọc Hoan. {MOTHER}")
        self.assertEqual((pair.name_a, pair.name_b), ("Ngọc Hoan", "Trịnh Tông"))
        self.assertEqual([[pair.text[a:b] for a, b in pair.spans[side]] for side in "AB"],
                         [["Ngọc Hoan", "Ngọc Hoan"], ["Trịnh Tông"]])
        self.assertEqual(counts["pairs"], 1)

    def test_the_person_the_row_is_about_is_always_a(self):
        data = Data().add(record("r1", "Trịnh Tông", MOTHER))
        data.person("p-hoan", "Ngọc Hoan", (DESCRIPTION, MOTHER))
        data.person("p-tong", "Trịnh Tông", (NAME, "Trịnh Tông"), (DESCRIPTION, MOTHER), subject=True)
        [pair], _ = found(data)
        self.assertEqual((pair.end_a, pair.name_a, pair.name_b), ("p-tong", "Trịnh Tông", "Ngọc Hoan"))

    def test_two_nodes_of_one_person_are_not_a_pair(self):
        data = Data().add(record("r1", "Ngọc Hoan", MOTHER))
        data.person("p1", "Ngọc Hoan", (NAME, "Ngọc Hoan"), subject=True)
        data.person("p1", "Trịnh Tông", (DESCRIPTION, MOTHER))
        self.assertEqual(found(data)[0], [])

    def test_a_pair_seen_in_two_rows_is_judged_once_from_the_row_naming_both_in_one_sentence(self):
        data = Data().add(record("r1", "Ca đoàn", "An hát ở đây. Bình cũng đến."))
        data.person("p-an", "An", (DESCRIPTION, "An hát ở đây."))
        data.person("p-binh", "Bình", (DESCRIPTION, "Bình cũng đến."))
        data.add(record("r2", "Đôi bạn", "An là bạn của Bình."))
        data.person("p-an", "An", (DESCRIPTION, "An là bạn của Bình."))
        data.person("p-binh", "Bình", (DESCRIPTION, "An là bạn của Bình."))
        [pair], counts = found(data)
        self.assertEqual((pair.record_id, pair.records, pair.shared), ("r2", 2, "sentence"))
        self.assertEqual(counts["pairs_in_several_rows"], 1)

    def test_the_description_of_a_flagged_row_is_not_used(self):
        data = Data().add(record("r1", "An và Bình", "An là bạn của Bình."), flags=["name_description_mismatch"])
        data.person("p-an", "An", (NAME, "An và Bình"), (DESCRIPTION, "An là bạn của Bình."))
        data.person("p-binh", "Bình", (NAME, "An và Bình"), (DESCRIPTION, "An là bạn của Bình."))
        [pair], _ = found(data)
        self.assertEqual((pairs.passage(pair), pair.shared), ("An và Bình.", "title"))

    def test_test_rows_give_no_pair(self):
        data = Data().add(record("r1", "An và Bình"), flags=["test_record"])
        data.person("p-an", "An", (NAME, "An và Bình"))
        data.person("p-binh", "Bình", (NAME, "An và Bình"))
        pairs_found, counts = found(data)
        self.assertEqual((pairs_found, counts["rows_skipped"]), ([], 1))

    def test_three_sentences_at_most_and_both_names_always_in_the_passage(self):
        shared = [f"An gặp Bình lần {number}." for number in range(1, 5)]
        data = Data().add(record("r1", "Chuyện cũ", " ".join(shared)))
        data.person("p-an", "An", *((DESCRIPTION, s) for s in shared))
        data.person("p-binh", "Bình", *((DESCRIPTION, s) for s in shared))
        [pair], _ = found(data)
        self.assertEqual(pairs.passage(pair), " ".join(shared[:3]))
        alone = [f"Bình làm việc {number}." for number in range(1, 4)]
        data = Data().add(record("r1", "Chuyện cũ", " ".join([*alone, "An đến sau."])))
        data.person("p-an", "An", (DESCRIPTION, "An đến sau."))
        data.person("p-binh", "Bình", *((DESCRIPTION, s) for s in alone))
        [pair], _ = found(data)
        self.assertEqual(pairs.passage(pair), "Bình làm việc 1. Bình làm việc 2. An đến sau.")


class Kinds(unittest.TestCase):
    def test_every_row_of_the_workplace_gives_one_pair_of_its_own_profile_with_a_the_earlier_kind(self):
        found_pairs, counts = found(workplace(), kinds=ALL)
        self.assertEqual([(p.pair_id, p.kind_a, p.kind_b, p.profile, p.end_a, p.end_b) for p in found_pairs], [
            ("o-mailinh|p-hung", PERSON, ORGANIZATION, "Person-Organization", "p-hung", "o-mailinh"),
            ("l-lamha|o-tanha", ORGANIZATION, LOCATION, "Organization-Location", "o-tanha", "l-lamha"),
            ("l-lamdong|l-lamha", LOCATION, LOCATION, "Location-Location", "l-lamdong", "l-lamha")])
        self.assertEqual((counts["pairs"], counts["rows_with_two_entities"]), (3, 3))

    def test_the_person_is_a_even_when_the_row_is_about_the_organization(self):
        [pair, _, _] = found(workplace(), kinds=ALL)[0]
        self.assertEqual((pair.name_a, pair.name_b, pair.node_a, pair.node_b),
                         ("Hùng", "Mai Linh", ("w1~p1",), ("w1~o1",)))

    def test_two_nodes_of_one_group_are_not_a_pair_and_a_pair_is_not_repeated_across_nodes(self):
        data = Data().add(record("r1", "Lâm Hà", "Lâm Hà và huyện Lâm Hà gần Bảo Lộc."))
        data.location("l-a", "Lâm Hà", (DESCRIPTION, "Lâm Hà và huyện Lâm Hà gần Bảo Lộc."))
        data.location("l-a", "huyện Lâm Hà", (DESCRIPTION, "Lâm Hà và huyện Lâm Hà gần Bảo Lộc."))
        data.location("l-b", "Bảo Lộc", (DESCRIPTION, "Lâm Hà và huyện Lâm Hà gần Bảo Lộc."))
        [pair], counts = found(data, kinds=ALL)
        self.assertEqual((pair.pair_id, pair.node_a, pair.node_b, counts["pairs"]),
                         ("l-a|l-b", ("r1~l1", "r1~l2"), ("r1~l3",), 1))

    def test_kinds_not_chosen_are_ignored_and_need_no_grouping(self):
        data = workplace()
        data.membership = [row for row in data.membership if "person_id" in row]
        self.assertEqual(found(data)[0], [])

    def test_a_chosen_kind_without_grouping_says_which_group_command_to_run(self):
        data = workplace()
        data.membership = [row for row in data.membership if "organization_id" not in row]
        with self.assertRaisesRegex(pairs.PairError, "group --type Organization"):
            found(data, kinds=(PERSON, ORGANIZATION))

    def test_only_the_chosen_kinds_make_pairs(self):
        found_pairs, _ = found(workplace(), kinds=(ORGANIZATION, LOCATION))
        self.assertEqual([p.profile for p in found_pairs], ["Organization-Location", "Location-Location"])


class Evidence(unittest.TestCase):
    def test_the_sentence_naming_both_is_copied_exactly_as_the_row_writes_it(self):
        data = family()
        [pair], _ = found(data)
        self.assertEqual(pairs.evidence(pair, data.records["r1"]),
                         ("description", "Ngọc Hoan là mẹ của  Trịnh Tông."))

    def test_names_in_different_sentences_give_the_sentence_of_the_other_person(self):
        data = Data().add(record("r1", "Ngọc Hoan", "Con trai bà là Trịnh Tông."))
        data.person("p-hoan", "Ngọc Hoan", (NAME, "Ngọc Hoan"), subject=True)
        data.person("p-tong", "Trịnh Tông", (DESCRIPTION, "Con trai bà là Trịnh Tông."))
        [pair], _ = found(data)
        self.assertEqual(pairs.evidence(pair, data.records["r1"]), ("description", "Con trai bà là Trịnh Tông."))

    def test_the_row_name_is_evidence_when_it_names_both(self):
        data = Data().add(record("r1", "Đám cưới An và Bình"))
        data.person("p-an", "An", (NAME, "Đám cưới An và Bình"))
        data.person("p-binh", "Bình", (NAME, "Đám cưới An và Bình"))
        [pair], _ = found(data)
        self.assertEqual(pairs.evidence(pair, data.records["r1"]), ("canonical_name", "Đám cưới An và Bình"))

    def test_a_description_kept_in_attrs_names_that_field(self):
        item = record("r1", "Chuyện cũ", description="")
        item["attrs"]["description"] = "An là bạn của Bình."
        data = Data().add(item)
        data.person("p-an", "An", ("attrs.description", "An là bạn của Bình."))
        data.person("p-binh", "Bình", ("attrs.description", "An là bạn của Bình."))
        [pair], _ = found(data)
        self.assertEqual(pairs.evidence(pair, item), ("attrs.description", "An là bạn của Bình."))

    def test_no_evidence_when_the_row_no_longer_holds_the_sentence(self):
        data = family()
        [pair], _ = found(data)
        self.assertIsNone(pairs.evidence(pair, record("r1", "Khác", "Chữ khác hẳn.")))


if __name__ == "__main__":
    unittest.main()
