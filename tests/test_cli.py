"""Tests for the regexplain CLI."""

import json
import subprocess
import sys
import unittest

PROJECT_ROOT = __file__.rsplit("/tests/", 1)[0]


def run_cli(*args):
    return subprocess.run(
        [sys.executable, "-m", "regexplain", *args],
        cwd=PROJECT_ROOT, capture_output=True, text=True, timeout=30)


class TestExplainCommand(unittest.TestCase):
    def test_explain_prints_lines(self):
        result = run_cli("explain", r"^\d{3}-\d{4}$")
        self.assertEqual(0, result.returncode)
        self.assertIn("Pattern: ^\\d{3}-\\d{4}$", result.stdout)
        self.assertIn("exactly 3 of", result.stdout)
        self.assertNotIn("Capture groups", result.stdout)

    def test_explain_with_groups(self):
        result = run_cli("explain", r"(?P<year>\d{4})-(\d{2})")
        self.assertEqual(0, result.returncode)
        self.assertIn("Capture groups: 1 ('year'), 2", result.stdout)

    def test_explain_json(self):
        result = run_cli("explain", r"a+", "--json")
        self.assertEqual(0, result.returncode)
        data = json.loads(result.stdout)
        self.assertEqual("a+", data["pattern"])
        self.assertIn("1 or more of", "\n".join(data["explanation"]))
        self.assertEqual([], data["warnings"])

    def test_explain_invalid_pattern(self):
        result = run_cli("explain", "(abc")
        self.assertEqual(2, result.returncode)
        self.assertIn("error:", result.stderr)

    def test_explain_shows_warnings(self):
        result = run_cli("explain", "(a+)+")
        self.assertEqual(0, result.returncode)
        self.assertIn("Warnings:", result.stdout)
        self.assertIn("nested quantifier", result.stdout)


class TestTestCommand(unittest.TestCase):
    def test_finds_match(self):
        result = run_cli("test", r"\d+", "order 42 ships")
        self.assertEqual(0, result.returncode)
        self.assertIn("match 1: '42' at 6-8", result.stdout)

    def test_no_match(self):
        result = run_cli("test", r"\d+", "no digits here")
        self.assertEqual(0, result.returncode)
        self.assertIn("no match", result.stdout)

    def test_named_groups_shown(self):
        result = run_cli("test", r"(?P<year>\d{4})-(?P<month>\d{2})",
                         "date 2026-12-07")
        self.assertEqual(0, result.returncode)
        self.assertIn("group year='2026'", result.stdout)
        self.assertIn("group month='12'", result.stdout)

    def test_multiple_texts(self):
        result = run_cli("test", r"\d+", "a1", "b22")
        self.assertIn("'1' at 1-2", result.stdout)
        self.assertIn("'22' at 1-3", result.stdout)

    def test_ignore_case(self):
        result = run_cli("test", "abc", "xxABCxx", "-i")
        self.assertEqual(0, result.returncode)
        self.assertIn("'ABC' at 2-5", result.stdout)

    def test_json_output(self):
        result = run_cli("test", r"\w+@\w+\.\w+", "mail a@b.com", "--json")
        self.assertEqual(0, result.returncode)
        data = json.loads(result.stdout)
        self.assertEqual("a@b.com", data[0]["matches"][0]["match"])

    def test_invalid_pattern(self):
        result = run_cli("test", "(bad", "text")
        self.assertEqual(2, result.returncode)


class TestValidateCommand(unittest.TestCase):
    def test_ok_pattern(self):
        result = run_cli("validate", r"^\d+$")
        self.assertEqual(0, result.returncode)
        self.assertIn("OK: no issues found.", result.stdout)

    def test_warns(self):
        result = run_cli("validate", "a|")
        self.assertEqual(0, result.returncode)
        self.assertIn("empty alternative", result.stdout)

    def test_invalid_pattern(self):
        result = run_cli("validate", "[abc")
        self.assertEqual(2, result.returncode)


if __name__ == "__main__":
    unittest.main()
