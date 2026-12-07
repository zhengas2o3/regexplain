"""Tests for the regexplain explainer and validator."""

import unittest

from regexplain.explain import collect_groups, explain, validate
from regexplain.parser import parse


def explained(pattern):
    return "\n".join(explain(parse(pattern)))


class TestExplain(unittest.TestCase):
    def test_phone_like_pattern(self):
        text = explained(r"^\d{3}-\d{4}$")
        self.assertIn("start of the string", text)
        self.assertIn("exactly 3 of", text)
        self.assertIn("a digit (0-9)", text)
        self.assertIn('the literal character "-"', text)
        self.assertIn("exactly 4 of", text)
        self.assertIn("end of the string", text)

    def test_quantifier_words(self):
        self.assertIn("0 or more of", explained("a*"))
        self.assertIn("1 or more of", explained("a+"))
        self.assertIn("optionally", explained("a?"))
        self.assertIn("between 2 and 5 of", explained("a{2,5}"))
        self.assertIn("at least 2 of", explained("a{2,}"))
        self.assertIn("lazy", explained("a*?"))
        self.assertIn("possessive", explained("a++"))

    def test_named_group(self):
        text = explained(r"(?P<year>\d{4})-(\d{2})")
        self.assertIn("capture group 1 (named 'year')", text)
        self.assertIn("capture group 2", text)

    def test_alternation(self):
        text = explained("cat|dog")
        self.assertIn("one of the following alternatives", text)
        self.assertIn("alternative 1", text)
        self.assertIn("alternative 2", text)

    def test_lookarounds(self):
        text = explained(r"foo(?=bar)(?!baz)")
        self.assertIn("followed by (lookahead)", text)
        self.assertIn("NOT followed by (negative lookahead)", text)

    def test_character_class(self):
        text = explained("[a-z0-9]")
        self.assertIn("one character from", text)
        self.assertIn("a-z", text)
        self.assertIn("0-9", text)
        text = explained("[^abc]")
        self.assertIn("one character that is NOT any of", text)

    def test_dot_and_anchors(self):
        text = explained("^.$")
        self.assertIn("any character except a newline", text)
        self.assertIn("start of the string", text)
        self.assertIn("end of the string", text)

    def test_backreference(self):
        text = explained(r"(\w+)\s+\1")
        self.assertIn("the same text matched by group 1", text)

    def test_flags_group(self):
        text = explained("(?i)abc")
        self.assertIn("set flags IGNORECASE", text)

    def test_collect_groups(self):
        groups = collect_groups(parse(r"(a)(?:b)(?P<x>c)"))
        self.assertEqual([(1, None), (2, "x")], groups)


class TestValidate(unittest.TestCase):
    def test_clean_pattern_has_no_warnings(self):
        self.assertEqual([], validate(parse(r"^\d{3}-\d{4}$")))

    def test_nested_quantifier(self):
        warnings = validate(parse("(a+)+"))
        self.assertTrue(any("nested quantifier" in w for w in warnings))

    def test_quantifier_on_anchor(self):
        warnings = validate(parse("^*$"))
        self.assertTrue(any("zero-width" in w for w in warnings))

    def test_empty_group(self):
        warnings = validate(parse("a()b"))
        self.assertTrue(any("empty group" in w for w in warnings))

    def test_empty_alternative(self):
        warnings = validate(parse("a|"))
        self.assertTrue(any("empty alternative" in w for w in warnings))

    def test_undefined_backreference(self):
        warnings = validate(parse(r"(a)\2"))
        self.assertTrue(any("not defined" in w for w in warnings))

    def test_warnings_are_deduplicated(self):
        warnings = validate(parse("(a+)+(b+)+"))
        nested = [w for w in warnings if "nested quantifier" in w]
        self.assertEqual(1, len(nested))


if __name__ == "__main__":
    unittest.main()
