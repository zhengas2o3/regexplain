"""Turn a regex AST into plain-English explanations, and lint it.

The explainer walks the tree produced by :mod:`regexplain.parser` and
emits one indented line per construct, so a pattern reads like a recipe.
The validator flags constructs that are legal but usually a mistake.
"""

from __future__ import annotations

from .parser import (
    Alternation,
    Anchor,
    Backref,
    CharClass,
    Dot,
    EscapeClass,
    Group,
    Literal,
    Repeat,
    Sequence,
)

__all__ = ["explain", "collect_groups", "validate"]

_ESCAPE_CLASS_TEXT = {
    "d": "a digit (0-9)",
    "D": "a character that is NOT a digit",
    "w": "a word character (letter, digit or _)",
    "W": "a character that is NOT a word character",
    "s": "a whitespace character (space, tab, newline, …)",
    "S": "a character that is NOT whitespace",
}

_ANCHOR_TEXT = {
    "^": "the start of the string (or the start of a line with MULTILINE)",
    "$": "the end of the string (or the end of a line with MULTILINE)",
    "b": "a word boundary",
    "B": "not a word boundary",
    "A": "the start of the string",
    "Z": "the end of the string",
}

_FLAG_NAMES = {
    "i": "IGNORECASE",
    "m": "MULTILINE",
    "s": "DOTALL",
    "x": "VERBOSE",
    "a": "ASCII",
    "L": "LOCALE",
    "u": "UNICODE",
}

_CONTROL_NAMES = {
    "\n": "\\n (newline)",
    "\r": "\\r (carriage return)",
    "\t": "\\t (tab)",
    "\f": "\\f (form feed)",
    "\v": "\\v (vertical tab)",
    "\a": "\\a (bell)",
    "\0": "\\0 (NUL)",
}


def _describe_literal(char):
    if char in _CONTROL_NAMES:
        return f"the character {_CONTROL_NAMES[char]}"
    if char == " ":
        return 'a space " "'
    return f'the literal character "{char}"'


def _describe_char_class_item(item):
    kind = item[0]
    if kind == "char":
        char = item[1]
        if char in _CONTROL_NAMES:
            return _CONTROL_NAMES[char]
        return f'"{char}"'
    if kind == "range":
        return f"{item[1]}-{item[2]}"
    return _ESCAPE_CLASS_TEXT[item[1]]


def _quantifier_text(repeat):
    minimum, maximum = repeat.minimum, repeat.maximum
    if minimum == 0 and maximum is None:
        text = "0 or more of"
    elif minimum == 1 and maximum is None:
        text = "1 or more of"
    elif minimum == 0 and maximum == 1:
        text = "optionally"
    elif maximum is not None and minimum == maximum:
        text = f"exactly {minimum} of" if minimum != 1 else "exactly 1 of"
    elif maximum is None:
        text = f"at least {minimum} of"
    else:
        text = f"between {minimum} and {maximum} of"
    if repeat.possessive:
        text += " (possessive — never gives characters back)"
    elif not repeat.greedy:
        text += " (lazy — match as few as possible)"
    return text


def _is_zero_width(node):
    if isinstance(node, Anchor):
        return True
    if isinstance(node, Group):
        return node.kind in ("lookahead", "neglookahead",
                             "lookbehind", "neglookbehind", "flags")
    if isinstance(node, Sequence):
        return all(_is_zero_width(item) for item in node.items)
    return False


def _unwrapped_repeat(node):
    """If *node* is (or wraps) a single Repeat, return it, else None.

    Unwraps groups and single-item sequences, so ``(a+)+`` and
    ``((a+))+`` are recognised as nested quantifiers.
    """
    if isinstance(node, Repeat):
        return node
    if isinstance(node, Group) and node.kind in (
            "capture", "named", "noncapture"):
        inner = node.children[0] if node.children else None
        return _unwrapped_repeat(inner) if inner is not None else None
    if isinstance(node, Sequence) and len(node.items) == 1:
        return _unwrapped_repeat(node.items[0])
    return None


def _describe(node, depth, lines):
    indent = "  " * depth
    if isinstance(node, Literal):
        lines.append(f"{indent}- {_describe_literal(node.char)}")
    elif isinstance(node, Dot):
        lines.append(f"{indent}- any character except a newline")
    elif isinstance(node, Anchor):
        lines.append(f"{indent}- {_ANCHOR_TEXT[node.kind]}")
    elif isinstance(node, EscapeClass):
        lines.append(f"{indent}- {_ESCAPE_CLASS_TEXT[node.name]}")
    elif isinstance(node, CharClass):
        parts = ", ".join(_describe_char_class_item(i) for i in node.items)
        if node.negated:
            lines.append(f"{indent}- one character that is NOT any of: {parts}")
        else:
            lines.append(f"{indent}- one character from: {parts}")
    elif isinstance(node, Backref):
        if node.name:
            lines.append(f"{indent}- the same text matched by group "
                         f"'{node.name}'")
        else:
            lines.append(f"{indent}- the same text matched by group "
                         f"{node.number}")
    elif isinstance(node, Repeat):
        lines.append(f"{indent}- {_quantifier_text(node)}:")
        _describe(node.child, depth + 1, lines)
    elif isinstance(node, Sequence):
        if not node.items:
            lines.append(f"{indent}- (nothing — matches the empty string)")
        for item in node.items:
            _describe(item, depth, lines)
    elif isinstance(node, Alternation):
        lines.append(f"{indent}- one of the following alternatives:")
        for i, branch in enumerate(node.branches, 1):
            lines.append(f"{indent}  alternative {i}:")
            _describe(branch, depth + 2, lines)
    elif isinstance(node, Group):
        if node.kind == "capture":
            lines.append(f"{indent}- capture group {node.number}:")
        elif node.kind == "named":
            lines.append(f"{indent}- capture group {node.number} "
                         f"(named '{node.name}'):")
        elif node.kind == "noncapture":
            lines.append(f"{indent}- a group (not captured):")
        elif node.kind == "lookahead":
            lines.append(f"{indent}- followed by (lookahead):")
        elif node.kind == "neglookahead":
            lines.append(f"{indent}- NOT followed by (negative lookahead):")
        elif node.kind == "lookbehind":
            lines.append(f"{indent}- preceded by (lookbehind):")
        elif node.kind == "neglookbehind":
            lines.append(f"{indent}- NOT preceded by (negative lookbehind):")
        elif node.kind == "flags":
            names = ", ".join(_FLAG_NAMES.get(c, c) for c in node.flags
                              if c != "-")
            lines.append(f"{indent}- set flags {names} "
                         f"for the rest of the pattern")
            return
        for child in node.children:
            _describe(child, depth + 1, lines)
    else:  # pragma: no cover - defensive
        raise TypeError(f"unknown AST node: {node!r}")


def explain(node):
    """Return a list of explanation lines for the AST *node*."""
    lines = []
    _describe(node, 0, lines)
    return lines


def collect_groups(node, groups=None):
    """Collect ``(number, name)`` for every capturing group, in order."""
    if groups is None:
        groups = []
    if isinstance(node, Group):
        if node.kind in ("capture", "named"):
            groups.append((node.number, node.name))
        for child in node.children:
            collect_groups(child, groups)
    elif isinstance(node, (Sequence, Alternation)):
        for child in (node.items if isinstance(node, Sequence)
                      else node.branches):
            collect_groups(child, groups)
    elif isinstance(node, Repeat):
        collect_groups(node.child, groups)
    return groups


def _walk(node):
    """Yield every node in the tree (pre-order)."""
    yield node
    if isinstance(node, Group):
        for child in node.children:
            yield from _walk(child)
    elif isinstance(node, Sequence):
        for item in node.items:
            yield from _walk(item)
    elif isinstance(node, Alternation):
        for branch in node.branches:
            yield from _walk(branch)
    elif isinstance(node, Repeat):
        yield from _walk(node.child)


def validate(node):
    """Return a list of warnings for constructs that are usually mistakes."""
    warnings = []
    defined = {number for number, _ in collect_groups(node)}
    for child in _walk(node):
        if isinstance(child, Repeat):
            if _unwrapped_repeat(child.child) is not None:
                warnings.append(
                    "nested quantifier (e.g. (a+)+): the inner and outer "
                    "repeats can interact and cause catastrophic "
                    "backtracking on some inputs")
            elif _is_zero_width(child.child):
                warnings.append(
                    "quantifier applied to a zero-width assertion "
                    "(anchor or lookaround): it has no effect")
        elif isinstance(child, Group):
            inner = child.children[0] if child.children else None
            if child.kind in ("capture", "named", "noncapture") \
                    and isinstance(inner, Sequence) and not inner.items:
                warnings.append("empty group () matches the empty string")
        elif isinstance(child, Alternation):
            for branch in child.branches:
                if isinstance(branch, Sequence) and not branch.items:
                    warnings.append(
                        "empty alternative branch (a trailing or doubled "
                        "'|' matches the empty string)")
        elif isinstance(child, Backref):
            if child.number is not None and child.number not in defined:
                warnings.append(
                    f"backreference \\{child.number} refers to group "
                    f"{child.number}, which is not defined in this pattern")
    # De-duplicate while preserving order.
    seen = set()
    unique = []
    for warning in warnings:
        if warning not in seen:
            seen.add(warning)
            unique.append(warning)
    return unique
