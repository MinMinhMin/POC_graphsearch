import unittest

from src.entity import signals


def types(signal):
    return None if signal is None else set(signal.types)


class NameSignal(unittest.TestCase):
    def test_organisation_words_need_a_type_word(self):
        cases = [("Trường THPT Phù Cừ", {"School"}),
                 ("Trường Trung học cơ sở Lê Lợi", {"School"}),
                 ("Đại học Bách khoa Hà Nội", {"School"}),
                 ("Đoàn kịch nói Hải Phòng", {"Organization"}),
                 ("Bức Tường (ban nhạc rock)", {"Organization"}),
                 ("Công ty Cổ phần Ví Dụ", {"Company"}),
                 ("Đoàn Văn Hậu", {"Person"}),
                 ("Cao Thị Ngọc Dung", {"Person"}),
                 ("NSND Lệ Thủy", {"Person"}),
                 ("Phạm Nhật Vượng (Vinhomes)", {"Person"})]
        for name, expected in cases:
            with self.subTest(name=name):
                self.assertEqual(types(signals.name_signal(name)), expected)

    def test_personal_names_starting_with_truong_are_not_schools(self):
        for name in ("Trường Vũ", "Trường Giang"):
            with self.subTest(name=name):
                self.assertIn(types(signals.name_signal(name)), (None, {"Person"}))

    def test_no_signal_for_scenes_and_places(self):
        for name in ("Phơi đồ ngoài ban công", "Hà Nội", "Thái Nguyên", "Áo tơi (áo mưa lá)", ""):
            with self.subTest(name=name):
                self.assertIsNone(signals.name_signal(name))


class DescriptionSignal(unittest.TestCase):
    def test_first_sentence(self):
        cases = [
            ("Cao Thị Ngọc Dung (sinh ngày 8 tháng 10 năm 1957, quê quán tại Quảng Ngãi) là một nữ doanh nhân.",
             {"Person"}),
            ("Nguyễn Chí Thiện là một nhà thơ nổi tiếng của Việt Nam.", {"Person"}),
            ("Bức Tường là một ban nhạc rock Việt Nam.", {"Organization"}),
            ("Trường THPT Phù Cừ là trường trung học phổ thông công lập.", {"School"}),
            ("Ví Dụ là một công ty chuyên về bán lẻ.", {"Company"}),
        ]
        for text, expected in cases:
            with self.subTest(text=text):
                self.assertEqual(types(signals.desc_signal(text)), expected)

    def test_only_the_first_sentence_counts(self):
        self.assertIsNone(signals.desc_signal("Một nét văn hóa lâu đời. Người sáng lập là một ca sĩ."))

    def test_abbreviation_does_not_end_the_sentence(self):
        self.assertEqual(types(signals.desc_signal("Ông A, sống tại TP. Huế, là một nhạc sĩ.")), {"Person"})

    def test_biographies_naming_places_are_not_places(self):
        cases = [
            "Lê Văn An (chữ Hán: 黎文安; 1384-1437) là công thần khai quốc, quê ở xã Mục Sơn nay là huyện Thọ Xuân.",
            "Thiền sư Pháp Hiền (?-626) họ Đỗ, người huyện Chu Diên nay là huyện Gia Lâm.",
        ]
        for text in cases:
            with self.subTest(text=text):
                self.assertEqual(types(signals.desc_signal(text)), {"Person"})

    def test_lifespan_is_weaker_than_an_explicit_kind(self):
        self.assertEqual(types(signals.desc_signal("Nhóm Ví Dụ (2008–2015) là một ban nhạc rock.")), {"Organization"})
        self.assertEqual(types(signals.desc_signal("Trường Ví Dụ (1975-2000) là trường nghề.")), {"School"})

    def test_places_are_still_places(self):
        for text in ("Chùa Ví Dụ là ngôi chùa cổ.", "Khánh An là một xã thuộc tỉnh Cà Mau."):
            with self.subTest(text=text):
                self.assertEqual(types(signals.desc_signal(text)), {"Place"})

    def test_empty(self):
        self.assertIsNone(signals.desc_signal(""))
        self.assertIsNone(signals.desc_signal(None))


class CheapSignals(unittest.TestCase):
    def collect(self, name="x y", group="Person", dang=None, description="", attrs_description="",
                flags=(), node_type=""):
        attrs = {}
        if dang:
            attrs["dang"] = dang
        if attrs_description:
            attrs["description"] = attrs_description
        record = {"id": "r1", "canonical_name": name, "description": description, "attrs": attrs}
        flag = signals.RecordFlag(frozenset(flags), node_type)
        return {s.source: set(s.types) for s in signals.cheap_signals(record, name, group, flag)}

    def test_dang(self):
        self.assertEqual(self.collect(dang="Danh nhân")["dang"], {"Person"})
        self.assertEqual(self.collect(dang="Pháp nhân")["dang"], {"School"})
        self.assertEqual(self.collect(dang="Danh thức")["dang"], {"Artifact"})
        for dang in ("Danh tục", "Danh chủng", None):
            self.assertNotIn("dang", self.collect(dang=dang))

    def test_group_always_present(self):
        self.assertEqual(self.collect(group="Activity"), {"group": {"Activity"}})

    def test_overrides(self):
        self.assertEqual(self.collect(node_type="Event")["override"], {"Event"})
        self.assertEqual(self.collect(flags=("composite_name",))["override"], {"Person"})
        self.assertEqual(self.collect(flags=("composite_name",), node_type="Company")["override"], {"Company"})

    def test_mismatched_description_is_not_read(self):
        text = "Tuần Châu là một ca sĩ."
        self.assertIn("desc", self.collect(description=text))
        self.assertNotIn("desc", self.collect(description=text, flags=("name_description_mismatch",)))

    def test_attrs_description_is_the_fallback(self):
        self.assertEqual(self.collect(attrs_description="X là một ca sĩ.")["desc"], {"Person"})


if __name__ == "__main__":
    unittest.main()
