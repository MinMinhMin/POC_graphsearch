import csv
import re
import unittest
from pathlib import Path

from contract.make_path_groups import read_jsonl
from src.entity import names

ROOT = Path(__file__).resolve().parents[3]
DATA = ROOT / "data" / "branch_B.jsonl"
FLAGS = ROOT / "contract" / "record_flags.csv"


def record(name, record_id="r1", aliases=()):
    return {"id": record_id, "canonical_name": name, "aliases": list(aliases), "attrs": {}}


class CleanName(unittest.TestCase):
    CASES = [
        ("Hồ Ngọc Hà (giữ)", "Hồ Ngọc Hà"),
        ("Only C (trùng leaf 39)", "Only C"),
        ("A (Sun HT giữ)", "A (Sun HT)"),
        ("A (Trần Văn Sang, giữ)", "A (Trần Văn Sang)"),
        ("A (an ninh - nếu trùng bỏ)", "A (an ninh)"),
        ("A (Da LAB, KOL? bỏ)", "A (Da LAB)"),
        ("Trường Trường THCS Liên Đồng (Diễn Châu, Nghệ An)", "Trường THCS Liên Đồng (Diễn Châu, Nghệ An)"),
        ("Trường PTDTNT THCS Con Cuông (40000E17) (Con Cuông, Nghệ An)",
         "Trường PTDTNT THCS Con Cuông (Con Cuông, Nghệ An)"),
        ("Trường Trường PTDTBT TH&amp;THCS Tà Cạ (Kỳ Sơn, Nghệ An)",
         "Trường PTDTBT TH&THCS Tà Cạ (Kỳ Sơn, Nghệ An)"),
    ]

    def test_noisy_names_are_cleaned(self):
        for raw, expected in self.CASES:
            with self.subTest(raw=raw):
                self.assertEqual(names.clean_name(record(raw), True, {}), expected)

    def test_unflagged_name_only_gets_unicode_and_space_normalisation(self):
        self.assertEqual(names.clean_name(record("Hồ  Ngọc Hà (giữ)"), False, {}), "Hồ Ngọc Hà (giữ)")
        decomposed = "Hà"
        self.assertEqual(names.clean_name(record(decomposed), False, {}), "Hà")

    def test_html_entities_are_decoded_even_without_flag(self):
        self.assertEqual(names.clean_name(record("TH&amp;THCS"), False, {}), "TH&THCS")

    def test_entity_that_lost_its_ampersand(self):
        cases = [("Trường THamp;THCS Vũ Trung", "Trường TH&THCS Vũ Trung"),
                 ("Trường THCSamp;THPT Xuân Trường", "Trường THCS&THPT Xuân Trường"),
                 ("Trường TH amp; THCS Gia Bắc", "Trường TH & THCS Gia Bắc"),
                 ("Bootcamp; Hà Nội", "Bootcamp; Hà Nội")]
        for raw, expected in cases:
            with self.subTest(raw=raw):
                self.assertEqual(names.clean_name(record(raw), False, {}), expected)

    def test_name_is_never_empty(self):
        self.assertEqual(names.clean_name(record("(trùng)"), True, {}), "(trùng)")
        self.assertEqual(names.clean_name(record("", aliases=["Bé Bi"]), False, {}), "Bé Bi")
        self.assertEqual(names.clean_name(record("   "), True, {}), "r1")

    def test_manual_fix_wins_over_rules(self):
        self.assertEqual(names.clean_name(record("DJ Gатsby (giữ)"), True, {"r1": "DJ Gatsby"}), "DJ Gatsby")


class SplitAndHonorific(unittest.TestCase):
    def test_split_qualifier(self):
        self.assertEqual(names.split_qualifier("Phạm Nhật Vượng (Vinhomes)"), ("Phạm Nhật Vượng", ["Vinhomes"]))
        self.assertEqual(names.split_qualifier("A (x) (y)"), ("A", ["x", "y"]))
        self.assertEqual(names.split_qualifier("A"), ("A", []))
        self.assertEqual(names.split_qualifier("(trùng)"), ("(trùng)", []))

    def test_strip_honorific(self):
        cases = [("NSND Lệ Thủy", "Lệ Thủy"), ("Nghệ sĩ ưu tú Kim Tử Long", "Kim Tử Long"),
                 ("GS. Hoàng Tụy", "Hoàng Tụy"), ("PGS.TS Nguyễn Văn A", "Nguyễn Văn A"),
                 ("Thầy tào", "Thầy tào"), ("NSND", "NSND"), ("Hoa hậu Nguyễn Thúc Thùy Tiên", "Nguyễn Thúc Thùy Tiên"),
                 ("Cao Thị Ngọc Dung", "Cao Thị Ngọc Dung")]
        for raw, expected in cases:
            with self.subTest(raw=raw):
                self.assertEqual(names.strip_honorific(raw), expected)

    def test_honorifics_found(self):
        self.assertEqual(names.honorifics("PGS.TS Nguyễn Văn A"), ["PGS", "TS"])
        self.assertEqual(names.honorifics("Thầy tào"), [])


class Fixes(unittest.TestCase):
    def test_load_fixes(self):
        fixes = names.load_fixes()
        self.assertTrue(fixes)
        self.assertTrue(all(not re.search("[Ѐ-ӿ]", value) for value in fixes.values()))

    @unittest.skipUnless(DATA.is_file(), "không có data/branch_B.jsonl")
    def test_flagged_names_in_data_are_clean(self):
        with open(FLAGS, encoding="utf-8-sig", newline="") as f:
            noisy = {row["record_id"] for row in csv.DictReader(f) if "name_noise" in row["flags"].split("|")}
        fixes = names.load_fixes()
        dirty = re.compile("[Ѐ-ӿ]|\\(giữ\\)|\\(trùng|Trường Trường|\\([0-9]{3,}[A-Z]?[0-9]*\\)")
        bad = []
        for item in read_jsonl(DATA):
            if item["id"] in noisy:
                cleaned = names.clean_name(item, True, fixes)
                if dirty.search(cleaned) or not cleaned:
                    bad.append((item["id"], cleaned))
        self.assertEqual(bad, [])


if __name__ == "__main__":
    unittest.main()
