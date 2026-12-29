import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from checker.analyse import GREEN, RED, YELLOW, analyse, load_rules  # noqa: E402
from checker.circulars import extract_links  # noqa: E402
from checker.extract import course_blocks, parse_courses, read_pdf  # noqa: E402
from checker.redact import mask  # noqa: E402
from checker.report import build_pdf  # noqa: E402


class CheckerTests(unittest.TestCase):
    def test_sample_end_to_end(self):
        rules = load_rules()
        raw, tables = read_pdf(ROOT / "sample_data" / "sample_ug_curriculum.pdf")
        text, _ = mask(raw)
        courses = parse_courses(text, tables, rules["category_keywords"])
        self.assertEqual(len(courses), 34)
        self.assertNotIn("Unclassified", {c["Category"] for c in courses})
        result = analyse(courses, course_blocks(text, [c["Code"] for c in courses]), text,
                         "3-year UG Degree", rules)
        status = {r["Check"]: r["Status"] for r in result["programme"]}
        self.assertEqual(status["Total credits"], YELLOW)  # 115 of 120
        self.assertEqual(status["Major credits"], GREEN)
        self.assertEqual(status["SEC credits"], YELLOW)
        self.assertTrue(all(result["tally"].values()))  # all three colours appear
        self.assertTrue(build_pdf(result, "B.Com").startswith(b"%PDF"))

    def test_missing_everything_is_red(self):
        result = analyse([{"Code": "AB101", "Title": "", "Category": "Major", "Credits": 0}], {}, "",
                         "3-year UG Degree", load_rules())
        self.assertEqual(result["courses"][0]["Overall"], RED)

    def test_masking(self):
        out, _ = mask("Sunrise Demo College, Dr. A. Kumar, a@b.ac.in, 98765 43210")
        for secret in ("Sunrise", "Kumar", "a@b", "98765"):
            self.assertNotIn(secret, out)

    def test_course_no_layout_with_languages_and_electives(self):
        rules = load_rules()
        tables = [[["Course No", "Title", "Hours", "Marks", "Credits"],
                   ["ABC 101", "Accounting I", "4", "100", "3"], ["LAN", "English-I", "4", "100", "3"],
                   ["ABC 541A\nABC 542A", "Elective I\nFinance\nTax", "4\n4", "100\n100", "3\n3"]]]
        courses = parse_courses("", tables, rules["category_keywords"])
        self.assertEqual([c["Code"] for c in courses], ["ABC 101", "LAN-1", "ABC 541A", "ABC 542A"])
        self.assertEqual(courses[0]["Title"], "Accounting I")
        self.assertEqual(courses[1]["Category"], "AEC")
        text = "ABC101 : Accounting\nObjective: basics\nBooks for Reference:\n1. A book\n"
        self.assertIn("Books for Reference", course_blocks(text, ["ABC 101"])["ABC 101"])

    def test_link_extraction(self):
        html = '<a href="/x.pdf">Circular on NEP curriculum implementation</a><a href="/y">Pension notice for staff</a>'
        self.assertEqual(extract_links(html, "https://www.ugc.gov.in/Notices"),
                         [{"Title": "Circular on NEP curriculum implementation", "Link": "https://www.ugc.gov.in/x.pdf"}])


if __name__ == "__main__":
    unittest.main()
