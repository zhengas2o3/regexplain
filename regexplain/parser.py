"""Hand-written regular expression parser for regexplain.

The parser turns a pattern string into a small AST. It intentionally does
not use :mod:`sre_parse` (private API) so the tool works the same on every
supported Python version. It covers the constructs people actually write:

- literals, ``.``, anchors (``^ $ \\b \\B \\A \\Z``)
- escapes: ``\\d \\D \\w \\W \\s \\S``, ``\\n \\r \\t \\f \\v``, ``\\xHH``,
  ``\\uHHHH``, backreferences (``\\1`` … ``\\9``, ``(?P=name)``)
- character classes, ranges and negation (``[a-z0-9]``, ``[^abc]``)
- quantifiers (``* + ? {m} {m,} {m,n}``) with lazy (``*?``) and
  possessive (``*+``) variants
- groups: capturing, ``(?:…)``, named ``(?P<name>…)``, lookahead and
  lookbehind (positive and negative), inline flags (``(?i)``, ``(?i:…)``)
- alternation (``a|b``)
"""

from __future__ import annotations

from dataclasses import dataclass, field

__all__ = [
    "RegexError",
    "parse",
    "Literal",
    "Dot",
    "Anchor",
    "EscapeClass",
    "CharClass",
    "Group",
    "Backref",
    "Repeat",
    "Sequence",
    "Alternation",
]


class RegexError(ValueError):
    """A syntax error in the pattern, with the offending position."""

    def __init__(self, message, position=None):
        self.position = position
        if position is not None:
            message = f"{message} (at position {position})"
        super().__init__(message)


@dataclass
class Literal:
    char: str


@dataclass
class Dot:
    pass


@dataclass
class Anchor:
    kind: str  # '^', '$', 'b', 'B', 'A', 'Z'


@dataclass
class EscapeClass:
    name: str  # 'd', 'D', 'w', 'W', 's', 'S'


@dataclass
class CharClass:
    negated: bool
    # items: ('char', c) | ('range', lo, hi) | ('class', name)
    items: list = field(default_factory=list)


@dataclass
class Group:
    # 'capture', 'noncapture', 'named', 'lookahead', 'neglookahead',
    # 'lookbehind', 'neglookbehind', 'flags'
    kind: str
    children: list = field(default_factory=list)
    name: str | None = None
    number: int | None = None
    flags: str = ""


@dataclass
class Backref:
    number: int | None = None
    name: str | None = None


@dataclass
class Repeat:
    child: object
    minimum: int
    maximum: int | None  # None means unbounded
    greedy: bool = True
    possessive: bool = False


@dataclass
class Sequence:
    items: list = field(default_factory=list)


@dataclass
class Alternation:
    branches: list = field(default_factory=list)


_FLAG_LETTERS = set("aiLmsux-")
_DIGITS = set("0123456789")


class _Parser:
    def __init__(self, pattern):
        self.pattern = pattern
        self.pos = 0
        self.length = len(pattern)
        self.group_count = 0

    # -- entry point -------------------------------------------------
    def parse(self):
        if not self.pattern:
            raise RegexError("empty pattern", 0)
        node = self._parse_alt()
        if self.pos != self.length:
            if self._peek() == ")":
                raise RegexError("unmatched closing parenthesis", self.pos)
            raise RegexError(f"unexpected character {self._peek()!r}", self.pos)
        return node

    # -- helpers -----------------------------------------------------
    def _peek(self, offset=0):
        i = self.pos + offset
        return self.pattern[i] if i < self.length else ""

    def _advance(self, n=1):
        text = self.pattern[self.pos:self.pos + n]
        self.pos += n
        return text

    # -- grammar -----------------------------------------------------
    def _parse_alt(self):
        branches = [self._parse_seq()]
        while self._peek() == "|":
            self._advance()
            branches.append(self._parse_seq())
        if len(branches) == 1:
            return branches[0]
        return Alternation(branches)

    def _parse_seq(self):
        items = []
        while self.pos < self.length and self._peek() not in "|)":
            items.append(self._parse_item())
        if len(items) == 1:
            return items[0]
        return Sequence(items)

    def _parse_item(self):
        atom = self._parse_atom()
        if self._peek() in ("*", "+", "?"):
            repeat = self._parse_quantifier(atom)
            if self._peek() in ("*", "+", "?") or self._peek() == "{":
                raise RegexError("multiple repeat", self.pos)
            return repeat
        if self._peek() == "{":
            bounds = self._parse_braces()  # consumes only if valid
            if bounds is not None:
                minimum, maximum = bounds
                repeat = self._finish_quantifier(atom, minimum, maximum)
                if self._peek() in ("*", "+", "?") or self._peek() == "{":
                    raise RegexError("multiple repeat", self.pos)
                return repeat
            # Not a valid counted repeat: '{' stays a literal, parsed
            # as the next atom by the enclosing sequence.
        return atom

    def _parse_quantifier(self, child):
        ch = self._peek()
        if ch == "*":
            self._advance()
            minimum, maximum = 0, None
        elif ch == "+":
            self._advance()
            minimum, maximum = 1, None
        else:  # '?'
            self._advance()
            minimum, maximum = 0, 1
        return self._finish_quantifier(child, minimum, maximum)

    def _finish_quantifier(self, child, minimum, maximum):
        greedy = True
        possessive = False
        if self._peek() == "?":
            self._advance()
            greedy = False
        elif self._peek() == "+":
            self._advance()
            possessive = True
        return Repeat(child, minimum, maximum, greedy, possessive)

    def _looks_like_braces(self):
        """True when the text at the cursor is a valid counted repeat."""
        end = self.pattern.find("}", self.pos)
        if end == -1:
            return False
        body = self.pattern[self.pos + 1:end]
        parts = body.split(",")
        if len(parts) == 1:
            return parts[0].isdigit()
        if len(parts) == 2 and parts[0].isdigit():
            if parts[1] == "":
                return True
            return parts[1].isdigit() and int(parts[1]) >= int(parts[0])
        return False

    def _parse_braces(self):
        """Parse ``{m}`` / ``{m,}`` / ``{m,n}`` at the current position.

        Returns ``(minimum, maximum)`` and consumes the text, or returns
        ``None`` without consuming anything when the braces do not form a
        valid counted repeat (in which case ``{`` is a literal, as in
        Python's :mod:`re`).
        """
        end = self.pattern.find("}", self.pos)
        if end == -1:
            return None
        body = self.pattern[self.pos + 1:end]
        parts = body.split(",")
        minimum = maximum = None
        if len(parts) == 1 and parts[0].isdigit():
            minimum = maximum = int(parts[0])
        elif len(parts) == 2 and parts[0].isdigit():
            minimum = int(parts[0])
            maximum = int(parts[1]) if parts[1] else None
            if maximum is not None and maximum < minimum:
                return None
        else:
            return None
        self.pos = end + 1
        return minimum, maximum

    def _parse_atom(self):
        ch = self._peek()
        if ch in ("*", "+", "?"):
            raise RegexError("nothing to repeat", self.pos)
        if ch == "{" and self._looks_like_braces():
            raise RegexError("nothing to repeat", self.pos)
        if ch == "(":
            return self._parse_group()
        if ch == "[":
            return self._parse_class()
        if ch == ".":
            self._advance()
            return Dot()
        if ch in "^$":
            self._advance()
            return Anchor(ch)
        if ch == "\\":
            return self._parse_escape()
        if ch == "":
            raise RegexError("unexpected end of pattern", self.pos)
        self._advance()
        return Literal(ch)

    # -- groups ------------------------------------------------------
    def _parse_group(self):
        start = self.pos
        self._advance()  # consume '('
        kind = "capture"
        name = None
        flags = ""
        if self.pattern[self.pos:self.pos + 2] == "?P":
            if self._peek(2) == "<":
                close = self.pattern.find(">", self.pos)
                if close == -1:
                    raise RegexError("unclosed named group", start)
                name = self.pattern[self.pos + 3:close]
                if not name.isidentifier():
                    raise RegexError(f"bad group name {name!r}", start)
                kind = "named"
                self.pos = close + 1
            elif self._peek(2) == "=":
                close = self.pattern.find(")", self.pos)
                if close == -1:
                    raise RegexError("unclosed backreference", start)
                name = self.pattern[self.pos + 3:close]
                if not name.isidentifier():
                    raise RegexError(f"bad group name {name!r}", start)
                self.pos = close + 1
                return Backref(name=name)
            else:
                raise RegexError("bad group syntax after '?P'", start)
        elif self._peek() == "?":
            self._advance()
            nxt = self._peek()
            if nxt == ":":
                self._advance()
                kind = "noncapture"
            elif nxt == "=":
                self._advance()
                kind = "lookahead"
            elif nxt == "!":
                self._advance()
                kind = "neglookahead"
            elif nxt == "<":
                self._advance()
                nxt2 = self._peek()
                if nxt2 == "=":
                    self._advance()
                    kind = "lookbehind"
                elif nxt2 == "!":
                    self._advance()
                    kind = "neglookbehind"
                else:
                    raise RegexError("bad lookbehind syntax", start)
            elif nxt in _FLAG_LETTERS:
                flag_text = ""
                while self._peek() in _FLAG_LETTERS:
                    flag_text += self._advance()
                if self._peek() == ":":
                    self._advance()
                    kind = "noncapture"
                    flags = flag_text
                elif self._peek() == ")":
                    self._advance()
                    return Group(kind="flags", flags=flag_text)
                else:
                    raise RegexError("bad inline flag group", self.pos)
            else:
                raise RegexError("unknown group extension", start)
        number = None
        if kind in ("capture", "named"):
            self.group_count += 1
            number = self.group_count
        children = self._parse_alt()
        if self._peek() != ")":
            raise RegexError("unbalanced parenthesis: missing ')'", start)
        self._advance()  # consume ')'
        return Group(kind=kind, children=[children], name=name,
                     number=number, flags=flags)

    # -- escapes -----------------------------------------------------
    def _parse_escape(self):
        start = self.pos
        self._advance()  # consume backslash
        ch = self._peek()
        if ch == "":
            raise RegexError("trailing backslash", start)
        if ch in "dDwWsS":
            self._advance()
            return EscapeClass(ch)
        if ch in "bB":
            self._advance()
            return Anchor(ch)
        if ch in "AZ":
            self._advance()
            return Anchor(ch)
        if ch == "z":
            self._advance()
            return Anchor("Z")
        simple = {"n": "\n", "r": "\r", "t": "\t", "f": "\f",
                  "v": "\v", "a": "\a", "0": "\0"}
        if ch in simple:
            self._advance()
            return Literal(simple[ch])
        if ch == "x":
            self._advance()
            hexpart = self.pattern[self.pos:self.pos + 2]
            if len(hexpart) != 2 or any(c not in "0123456789abcdefABCDEF"
                                        for c in hexpart):
                raise RegexError("bad \\x escape: expected two hex digits",
                                 start)
            self._advance(2)
            return Literal(chr(int(hexpart, 16)))
        if ch == "u":
            self._advance()
            hexpart = self.pattern[self.pos:self.pos + 4]
            if len(hexpart) != 4 or any(c not in "0123456789abcdefABCDEF"
                                        for c in hexpart):
                raise RegexError("bad \\u escape: expected four hex digits",
                                 start)
            self._advance(4)
            return Literal(chr(int(hexpart, 16)))
        if ch in _DIGITS:
            digits = ""
            while self._peek() in _DIGITS and len(digits) < 2:
                digits += self._advance()
            return Backref(number=int(digits))
        if ch.isalpha():
            raise RegexError(f"bad escape \\{ch}", start)
        # Escaped punctuation is a literal, e.g. \. \\ \/ \-
        self._advance()
        return Literal(ch)

    # -- character classes -------------------------------------------
    def _parse_class(self):
        start = self.pos
        self._advance()  # consume '['
        negated = False
        if self._peek() == "^":
            negated = True
            self._advance()
        items = []
        first = True
        while True:
            if self.pos >= self.length:
                raise RegexError("unterminated character class", start)
            ch = self._peek()
            if ch == "]" and not first:
                self._advance()
                break
            first = False
            if ch == "\\":
                item = self._parse_class_escape()
            else:
                item = ("char", self._advance())
            # Range? e.g. a-z — only when the next char is '-' and the
            # char after that is not ']'.
            if (item[0] == "char" and self._peek() == "-"
                    and self._peek(1) not in ("", "]")):
                self._advance()  # consume '-'
                if self._peek() == "\\":
                    end_item = self._parse_class_escape()
                else:
                    end_item = ("char", self._advance())
                if end_item[0] != "char":
                    raise RegexError(
                        "bad character range: range end must be a literal",
                        self.pos)
                if ord(item[1]) > ord(end_item[1]):
                    raise RegexError(
                        f"bad character range {item[1]!r}-{end_item[1]!r}: "
                        "start sorts after end",
                        self.pos)
                items.append(("range", item[1], end_item[1]))
            else:
                items.append(item)
        if not items:
            raise RegexError("empty character class", start)
        return CharClass(negated, items)

    def _parse_class_escape(self):
        start = self.pos
        self._advance()  # consume backslash
        ch = self._peek()
        if ch == "":
            raise RegexError("trailing backslash", start)
        if ch in "dDwWsS":
            self._advance()
            return ("class", ch)
        simple = {"n": "\n", "r": "\r", "t": "\t", "f": "\f",
                  "v": "\v", "a": "\a", "0": "\0"}
        if ch in simple:
            self._advance()
            return ("char", simple[ch])
        if ch == "x":
            self._advance()
            hexpart = self.pattern[self.pos:self.pos + 2]
            if len(hexpart) != 2 or any(c not in "0123456789abcdefABCDEF"
                                        for c in hexpart):
                raise RegexError("bad \\x escape: expected two hex digits",
                                 start)
            self._advance(2)
            return ("char", chr(int(hexpart, 16)))
        if ch.isalpha():
            raise RegexError(f"bad escape \\{ch} in character class", start)
        self._advance()
        return ("char", ch)


def parse(pattern):
    """Parse *pattern* into an AST node. Raises :class:`RegexError`."""
    return _Parser(pattern).parse()
