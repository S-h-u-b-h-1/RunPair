from contextlib import redirect_stdout, redirect_stderr
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import runpair as rp

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"


class ReportTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.a = self.root / "a.xml"
        self.b = self.root / "b.xml"

    def compare(self, first, second):
        self.a.write_text(f'<testsuite name="unit">{first}</testsuite>', encoding="utf8")
        self.b.write_text(f'<testsuite name="unit">{second}</testsuite>', encoding="utf8")
        return rp.compare(rp.read_report(self.a), rp.read_report(self.b))

    def cli(self, *args):
        with redirect_stdout(StringIO()), redirect_stderr(StringIO()):
            return rp.main([str(a) for a in args])

    def test_green_suite_still_needs_review(self):
        a, b = EXAMPLES / "before.xml", EXAMPLES / "after.xml"
        result = rp.compare(rp.read_report(a), rp.read_report(b))
        counts, flags = rp.summary(result)
        self.assertEqual(counts, {"Fixed": 2, "Missing": 1, "Now skipped": 1,
                                  "Ambiguous": 1, "Added": 1, "Unchanged": 4})
        self.assertEqual(flags, 3)
        self.assertEqual(self.cli(a, b, "--check"), 1)
        self.assertEqual(self.cli(a, b), 0)

    def test_only_unambiguous_passes_are_fixes(self):
        outcomes = ["failed", "error", "skipped", "absent", "passed", "retried",
                    "2 results", "unknown"]
        for old in outcomes:
            for new in outcomes:
                with self.subTest(old=old, new=new):
                    self.assertEqual(rp.classify(old, new) == "Fixed",
                                     old in {"failed", "error"} and new == "passed")

    def test_parameterized_cases_stay_separate(self):
        cases = '<testcase name="p[1]"/><testcase name="p[2]"><failure/></testcase>'
        rows = self.compare(cases, cases.replace("<failure/>", ""))
        self.assertEqual([r.category for r in rows], ["Fixed", "Unchanged"])
        self.assertEqual(self.cli(self.a, self.b, "--check"), 0)

    def test_identical_names_in_distinct_classes(self):
        rows = self.compare('<testcase classname="C" name="same"><error/></testcase>',
                            '<testcase classname="D" name="same"/>')
        self.assertEqual({r.category for r in rows}, {"Missing", "Added"})

    def test_duplicates_are_ambiguous_in_both_directions(self):
        case = '<testcase name="x"/>'
        for pair in [(case, case * 2), (case * 2, case)]:
            self.assertEqual(self.compare(*pair)[0].category, "Ambiguous")

    def test_namespace_and_nested_suites(self):
        self.a.write_text('<testsuites xmlns="urn:tests"><testsuite><testsuite name="a">'
                          '<testcase name="x"><error/></testcase></testsuite>'
                          '</testsuite></testsuites>', encoding="utf8")
        self.assertEqual(rp.read_report(self.a), {("a", "x"): ["error"]})

    def test_failure_precedes_skipped_and_retries(self):
        rows = self.compare('<testcase name="x"/>',
                            '<testcase name="x"><skipped/><rerunFailure/><failure/></testcase>')
        self.assertEqual(rows[0].category, "Regressed")

    def test_retry_is_not_a_clean_pass(self):
        rows = self.compare('<testcase name="x"><failure/></testcase>',
                            '<testcase name="x"><flakyFailure/></testcase>')
        self.assertEqual(rows[0].category, "Retried")

    def test_status_variations(self):
        old = '<testcase name="x" status="failed"/>'
        for value, expected in [("notrun", "Now skipped"), ("unrecognized", "Ambiguous"),
                                ("passed", "Fixed"), ("error", "Still failing")]:
            with self.subTest(value=value):
                new = f'<testcase name="x" status="{value}"/>'
                self.assertEqual(self.compare(old, new)[0].category, expected)

    def test_no_failure_text_or_identifiers_in_summary(self):
        rows = self.compare('<testcase name="private"><failure>raw-output</failure></testcase>',
                            '<testcase name="private"/>')
        self.assertNotIn("raw-output", rp.report(rows))
        self.assertNotIn("private", rp.markdown(rows))
        self.assertIn("1 fixed", rp.markdown(rows))

    def test_html_escapes_labels(self):
        case = '<testcase name="&lt;b&gt;demo&lt;/b&gt;"/>'
        html = rp.report(self.compare(case, case))
        self.assertIn("&lt;b&gt;demo&lt;/b&gt;", html)
        self.assertNotIn("<b>demo</b>", html)

    def test_empty_broken_or_unsupported_input(self):
        for source in ["<testsuite/>", "<a/>", "<testsuite>", "<testsuite><testcase/></testsuite>",
                       '<!DOCTYPE testsuite><testsuite/>']:
            with self.subTest(source=source):
                self.a.write_text(source, encoding="utf8")
                self.assertEqual(self.cli(self.a, EXAMPLES / "after.xml"), 2)

    def test_guard_input_paths(self):
        self.compare('<testcase name="x"/>', '<testcase name="x"/>')
        old = self.a.read_bytes()
        self.assertEqual(self.cli(self.a, self.b, "--html", self.a), 2)
        self.assertEqual(self.a.read_bytes(), old)

    def test_both_exports(self):
        html, md = self.root / "r.html", self.root / "r.md"
        args = EXAMPLES / "before.xml", EXAMPLES / "after.xml"
        self.assertEqual(self.cli(*args, "--html", html, "--markdown", md), 0)
        self.assertIn("3 to review", html.read_text(encoding="utf8"))
        self.assertIn("2 fixed", md.read_text(encoding="utf8"))


if __name__ == "__main__":
    unittest.main()
