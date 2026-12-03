import unittest

from src.entity import levels
from src.entity.signals import Signal


def sig(source, *types):
    return Signal(source, frozenset(types))


def g(node_type):
    return sig("group", node_type)


class Decide(unittest.TestCase):
    TABLE = [
        ([sig("override", "Company"), g("Person"), sig("dang", "Person")], ("Company", "E1")),
        ([g("Person"), sig("dang", "Person")], ("Person", "E2")),
        ([g("Person")], ("Person", "E4")),
        ([g("Person"), sig("ner", "Person")], ("Person", "E3")),
        ([g("School"), sig("ner", "School", "Organization", "Company")], ("School", "E3")),
        ([g("Person"), sig("name", "Organization")], ("Person", "C")),
        ([g("Person"), sig("name", "Organization"), sig("desc", "Organization")], ("Organization", "C")),
        ([g("Person"), sig("name", "Organization"), sig("desc", "Organization"), sig("ner", "Person")],
         ("Organization", "C")),
        ([g("Person"), sig("cls", "Activity")], ("Person", "C")),
        ([g("Person"), sig("ner", "Person"), sig("cls", "Activity")], ("Person", "C")),
        ([g("Person"), sig("cls", "Activity"), sig("llm", "Person")], ("Person", "L")),
        ([g("Person"), sig("name", "Organization"), sig("llm", "Organization")], ("Organization", "L")),
        ([g("Person"), sig("name", "Organization"), sig("llm", "Place")], ("Person", "C")),
        ([g("Person"), sig("dang", "Person"), sig("llm", "Activity")], ("Person", "E2")),
    ]

    def test_table(self):
        for found, expected in self.TABLE:
            with self.subTest(found=[(s.source, sorted(s.types)) for s in found]):
                decision = levels.decide(found)
                self.assertEqual((decision.node_type, decision.level), expected)
                self.assertEqual(decision.signals, tuple(found))

    def test_weakness_order(self):
        self.assertEqual(levels.WEAKNESS, ("E1", "E2", "E3", "E4", "L", "C"))

    def test_llm_alone_never_upgrades_a_group_only_record(self):
        decision = levels.decide([g("Person"), sig("llm", "Person")])
        self.assertEqual((decision.node_type, decision.level), ("Person", "E4"))


if __name__ == "__main__":
    unittest.main()
