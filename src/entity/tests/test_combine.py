import unittest

from src.entity import build, combine, text
from src.entity.tests import support


def people(sentence, *spans_by_model):
    """Người của hai model trên một bản ghi chỉ có tên; spans là các chuỗi con model đánh dấu."""
    record = support.record("x", sentence)
    found = []
    for model, marked in zip(("nlphust", "gliner"), spans_by_model):
        raw = [{"spans": [[sentence.index(s), sentence.index(s) + len(s), 0.9] for s in marked]}]
        found.append(build.persons(record, frozenset(), model, raw))
    return record, found


def combined(sentence, nlphust, gliner, **options):
    record, (first, second) = people(sentence, nlphust, gliner)
    return combine.combine(first, second, text.segments(record), **options)


def summary(found):
    return [(p.name, p.aliases, p.found_by) for p in found]


class Combine(unittest.TestCase):
    BOTH, N, G = ["gliner", "nlphust"], ["nlphust"], ["gliner"]

    def test_same_name_from_both_is_one_person(self):
        self.assertEqual(summary(combined("Trấn Thành hát", ["Trấn Thành"], ["Trấn Thành"])),
                         [("Trấn Thành", [], self.BOTH)])

    def test_title_is_dropped_when_the_other_model_has_the_bare_name(self):
        self.assertEqual(summary(combined("NSND Mỹ Uyên diễn", ["Mỹ Uyên"], ["NSND Mỹ Uyên"])),
                         [("Mỹ Uyên", ["NSND Mỹ Uyên"], self.BOTH)])
        self.assertEqual(summary(combined("Lương Y Đỗ Tất Lợi", ["Đỗ Tất Lợi"], ["Lương Y Đỗ Tất Lợi"])),
                         [("Đỗ Tất Lợi", ["Lương Y Đỗ Tất Lợi"], self.BOTH)])

    def test_a_single_word_gives_way_to_the_longer_name(self):
        self.assertEqual(summary(combined("Chuyết Sơn tụng kinh", ["Sơn"], ["Chuyết Sơn"])),
                         [("Chuyết Sơn", ["Sơn"], self.BOTH)])

    def test_a_wide_span_over_two_names_is_dropped(self):
        found = combined("Khang Vy & Hồng Thanh", ["Khang Vy", "Hồng Thanh"], ["Khang Vy & Hồng Thanh"])
        self.assertEqual(summary(found), [("Khang Vy", [], self.N), ("Hồng Thanh", [], self.N)])
        found = combined("Khang Vy & Hồng Thanh", ["Khang Vy & Hồng Thanh"], ["Khang Vy", "Hồng Thanh"])
        self.assertEqual([p.name for p in found], ["Khang Vy", "Hồng Thanh"])

    def test_a_short_name_under_two_different_long_spans_is_not_lost(self):
        record = support.record("x", "Gia đình Trấn Thành – Hari Won du lịch", "Gia đình Trấn Thành là nghệ sĩ.")
        segments = text.segments(record)

        def found(model, marked):
            raw = [{"spans": [[s.index(m), s.index(m) + len(m), 0.9] for m in marked[i]]}
                   for i, (_, s) in enumerate(segments)]
            return build.persons(record, frozenset(), model, raw)
        people = combine.combine(found("nlphust", [["Trấn Thành", "Hari Won"], ["Trấn Thành"]]),
                                 found("gliner", [["Gia đình Trấn Thành – Hari Won"], ["Gia đình Trấn Thành"]]),
                                 segments)
        self.assertEqual(summary(people), [("Trấn Thành", ["Gia đình Trấn Thành"], self.BOTH),
                                           ("Hari Won", [], self.N)])
        self.assertEqual(len(people[0].mentions), 3)

    def test_a_long_name_holding_more_than_the_short_ones_is_kept(self):
        found = combined("Nguyễn Phúc (Phước) Vĩnh Thụy", ["Nguyễn Phúc", "Phước"], ["Nguyễn Phúc (Phước) Vĩnh Thụy"])
        self.assertEqual(sorted(p.name for p in found), ["Nguyễn Phúc", "Nguyễn Phúc (Phước) Vĩnh Thụy", "Phước"])
        self.assertTrue(all(len(p.found_by) == 1 for p in found))

    def test_two_one_word_names_joined_by_a_connector_are_split(self):
        found = combined("Lan và Điệp", ["Lan", "Điệp"], ["Lan và Điệp"])
        self.assertEqual([p.name for p in found], ["Lan", "Điệp"])

    def test_people_who_only_share_a_given_name_stay_apart(self):
        found = combined("Ông Ba và Bà Ba", ["Ông Ba"], ["Bà Ba"])
        self.assertEqual(summary(found), [("Ông Ba", [], self.N), ("Bà Ba", [], self.G)])

    def test_each_mention_says_which_model_and_the_order_follows_the_text(self):
        [first, second] = combined("Hari Won và Trấn Thành", ["Trấn Thành"], ["Hari Won"])
        self.assertEqual((first.name, second.name, first.mentions[0]["by"]), ("Hari Won", "Trấn Thành", "gliner"))

    def test_generic_roles_seen_only_by_gliner_can_be_dropped(self):
        marked = ["Người vô gia cư", "phi tần", "Pat Metheny", "TikToker"]
        sentence = " và ".join(marked)
        self.assertEqual(len(combined(sentence, [], marked)), 4)
        found = combined(sentence, [], marked, drop_gliner_roles=True)
        self.assertEqual([p.name for p in found], ["Pat Metheny", "TikToker"])
        self.assertEqual(len(combined(sentence, ["Người vô gia cư"], marked, drop_gliner_roles=True)), 3)


if __name__ == "__main__":
    unittest.main()
