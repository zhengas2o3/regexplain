"""Tests for the regexplain parser."""

import unittest

from regexplain.parser import (
    Alternation,
    Anchor,
    Backref,
    CharClass,
    Dot,
    EscapeClass,
    Group,
    Literal,
    RegexError,
    Repeat,
    Sequence,
    parse,
)


class TestLiteralsAndAtoms(unittest.TestCase):
    def test_plain_literals(self):
        node = parse("abc")
        self.assertIsInstance(node, Sequence)
        self.assertEqual([Literal("a"), Literal("b"), Literal("c")],
                         node.items)

    def test_dot_and_anchors(self):
        node = parse("^.$")
        self.assertEqual([Anchor("^"), Dot(), Anchor("$")], node.items)

    def test_escape_classes(self):
        node = parse(r"\d\D\w\W\s\S")
        self.assertEqual(
            [EscapeClass(c) for c in "dDwWsS"], node.items)

    def test_word_boundary_anchors(self):
        node = parse(r"\bfoo\B")
        self.assertEqual([Anchor("b"), Literal("f"), Literal("o"),
                          Literal("o"), Anchor("B")], node.items)

    def test_escaped_punctuation_is_literal(self):
        node = parse(r"\.\*\\")
        self.assertEqual([Literal("."), Literal("*"), Literal("\\")],
                         node.items)

    def test_control_escapes(self):
        node = parse(r"\n\t\r")
        self.assertEqual([Literal("\n"), Literal("\t"), Literal("\r")],
                         node.items)

    def test_hex_and_unicode_escapes(self):
        node = parse(r"\x41\u00e9")
        self.assertEqual([Literal("A"), Literal("é")], node.items)


class TestQuantifiers(unittest.TestCase):
    def test_star_plus_question(self):
        self.assertEqual(parse("a*"),
                         Repeat(Literal("a"), 0, None, True, False))
        self.assertEqual(parse("a+"),
                         Repeat(Literal("a"), 1, None, True, False))
        self.assertEqual(parse("a?"),
                         Repeat(Literal("a"), 0, 1, True, False))

    def test_counted_repeats(self):
        self.assertEqual(parse("a{3}"),
                         Repeat(Literal("a"), 3, 3, True, False))
        self.assertEqual(parse("a{2,}"),
                         Repeat(Literal("a"), 2, None, True, False))
        self.assertEqual(parse("a{2,5}"),
                         Repeat(Literal("a"), 2, 5, True, False))

    def test_lazy_and_possessive(self):
        node = parse("a*?")
        self.assertFalse(node.greedy)
        self.assertFalse(node.possessive)
        node = parse("a++")
        self.assertTrue(node.greedy)
        self.assertTrue(node.possessive)

    def test_lone_brace_is_literal(self):
        node = parse("a{")
        self.assertEqual([Literal("a"), Literal("{")], node.items)

    def test_invalid_brace_range_is_literal(self):
        node = parse("a{2,1}b")
        # {2,1} is not a valid counted repeat: '{' stays literal.
        self.assertEqual([Literal("a"), Literal("{"), Literal("2"),
                          Literal(","), Literal("1"), Literal("}"),
                          Literal("b")], node.items)

    def test_multiple_repeat_is_error(self):
        with self.assertRaises(RegexError):
            parse("a**")
        with self.assertRaises(RegexError):
            parse("*a")
        with self.assertRaises(RegexError):
            parse("a{2}{3}")


class TestGroups(unittest.TestCase):
    def test_capture_group_numbering(self):
        node = parse("(a)(b)(?:c)(?P<name>d)")
        items = node.items
        self.assertEqual(items[0].number, 1)
        self.assertEqual(items[0].kind, "capture")
        self.assertEqual(items[1].number, 2)
        self.assertEqual(items[2].kind, "noncapture")
        self.assertIsNone(items[2].number)
        self.assertEqual(items[3].kind, "named")
        self.assertEqual(items[3].name, "name")
        self.assertEqual(items[3].number, 3)

    def test_lookarounds(self):
        node = parse(r"foo(?=bar)(?!baz)(?<=qux)(?<!zap)")
        kinds = [item.kind for item in node.items[3:]]
        self.assertEqual(["lookahead", "neglookahead", "lookbehind",
                          "neglookbehind"], kinds)

    def test_inline_flags_group(self):
        node = parse("(?i)abc")
        self.assertEqual(node.items[0].kind, "flags")
        self.assertEqual(node.items[0].flags, "i")

    def test_scoped_flags_group(self):
        group = parse("(?i:abc)")
        self.assertEqual(group.kind, "noncapture")
        self.assertEqual(group.flags, "i")

    def test_backreferences(self):
        node = parse(r"(a)\1(?P=x)")
        self.assertEqual(node.items[1], Backref(number=1))
        self.assertEqual(node.items[2], Backref(name="x"))


class TestClassesAndAlternation(unittest.TestCase):
    def test_class_ranges(self):
        cls = parse("[a-z0-9_]")
        self.assertIsInstance(cls, CharClass)
        self.assertFalse(cls.negated)
        self.assertEqual([("range", "a", "z"), ("range", "0", "9"),
                          ("char", "_")], cls.items)

    def test_negated_class_with_escape_class(self):
        cls = parse(r"[^\d\s]")
        self.assertTrue(cls.negated)
        self.assertEqual([("class", "d"), ("class", "s")], cls.items)

    def test_leading_bracket_is_literal(self):
        cls = parse("[]a]")
        self.assertEqual([("char", "]"), ("char", "a")], cls.items)

    def test_alternation(self):
        node = parse("cat|dog|bird")
        self.assertIsInstance(node, Alternation)
        self.assertEqual(3, len(node.branches))
        self.assertEqual([Literal("c"), Literal("a"), Literal("t")],
                         node.branches[0].items)

    def test_empty_alternative(self):
        node = parse("a|")
        self.assertEqual(2, len(node.branches))
        self.assertEqual([], node.branches[1].items)


class TestErrors(unittest.TestCase):
    def test_unclosed_group(self):
        with self.assertRaises(RegexError):
            parse("(abc")

    def test_unmatched_close_paren(self):
        with self.assertRaises(RegexError):
            parse("abc)")

    def test_unterminated_class(self):
        with self.assertRaises(RegexError):
            parse("[abc")

    def test_bad_range(self):
        with self.assertRaises(RegexError):
            parse("[z-a]")

    def test_trailing_backslash(self):
        with self.assertRaises(RegexError):
            parse("abc\\")

    def test_bad_escape(self):
        with self.assertRaises(RegexError):
            parse(r"\q")

    def test_bad_group_name(self):
        with self.assertRaises(RegexError):
            parse("(?P<9x>a)")

    def test_empty_pattern(self):
        with self.assertRaises(RegexError):
            parse("")

    def test_bad_hex_escape(self):
        with self.assertRaises(RegexError):
            parse(r"\x4")


if __name__ == "__main__":
    unittest.main()
