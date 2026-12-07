"""Command-line interface for regexplain."""

from __future__ import annotations

import argparse
import json
import re
import sys

from .explain import collect_groups, explain, validate
from .parser import RegexError, parse

__all__ = ["main"]


def _build_parser():
    parser = argparse.ArgumentParser(
        prog="regexplain",
        description="Explain, test and lint regular expressions in "
                    "plain English.")
    sub = parser.add_subparsers(dest="command", required=True)

    p_explain = sub.add_parser(
        "explain", help="explain what a pattern matches, line by line")
    p_explain.add_argument("pattern", help="the regular expression")
    p_explain.add_argument("--json", action="store_true",
                           help="emit the explanation as JSON")

    p_test = sub.add_parser(
        "test", help="run a pattern against text and show the matches")
    p_test.add_argument("pattern", help="the regular expression")
    p_test.add_argument("text", nargs="+",
                        help="text to search (one or more strings)")
    p_test.add_argument("-i", "--ignore-case", action="store_true",
                        help="case-insensitive matching")
    p_test.add_argument("--json", action="store_true",
                        help="emit matches as JSON")

    p_validate = sub.add_parser(
        "validate", help="check a pattern for common mistakes")
    p_validate.add_argument("pattern", help="the regular expression")
    return parser


def _compile(pattern, ignore_case=False):
    flags = re.IGNORECASE if ignore_case else 0
    try:
        return re.compile(pattern, flags)
    except re.error as exc:
        print(f"error: invalid pattern: {exc}", file=sys.stderr)
        return None


def _cmd_explain(args):
    try:
        node = parse(args.pattern)
    except RegexError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    lines = explain(node)
    groups = collect_groups(node)
    warnings = validate(node)
    if args.json:
        print(json.dumps({
            "pattern": args.pattern,
            "groups": [{"number": n, "name": name} for n, name in groups],
            "explanation": lines,
            "warnings": warnings,
        }, indent=2, ensure_ascii=False))
        return 0
    print(f"Pattern: {args.pattern}")
    for line in lines:
        print(line)
    if groups:
        named = ", ".join(f"{n} ('{name}')" if name else str(n)
                          for n, name in groups)
        print(f"\nCapture groups: {named}")
    if warnings:
        print("\nWarnings:")
        for warning in warnings:
            print(f"  ! {warning}")
    return 0


def _cmd_test(args):
    compiled = _compile(args.pattern, args.ignore_case)
    if compiled is None:
        return 2
    results = []
    for text in args.text:
        matches = []
        for match in compiled.finditer(text):
            groups = {}
            for name, value in match.groupdict().items():
                groups[name] = value
            for i, value in enumerate(match.groups(), 1):
                groups[str(i)] = value
            matches.append({
                "text": text,
                "match": match.group(0),
                "span": [match.start(), match.end()],
                "groups": groups,
            })
        results.append({"text": text, "matches": matches})
    if args.json:
        print(json.dumps(results, indent=2, ensure_ascii=False))
        return 0
    for result in results:
        print(f"Text: {result['text']!r}")
        if not result["matches"]:
            print("  no match")
            continue
        for i, match in enumerate(result["matches"], 1):
            start, end = match["span"]
            print(f"  match {i}: {match['match']!r} at {start}-{end}")
            shown = []
            for key, value in match["groups"].items():
                shown.append(f"group {key}={value!r}")
            if shown:
                print(f"    {', '.join(shown)}")
    return 0


def _cmd_validate(args):
    try:
        node = parse(args.pattern)
    except RegexError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    warnings = validate(node)
    try:
        re.compile(args.pattern)
    except re.error as exc:  # pragma: no cover - parser usually catches it
        print(f"error: invalid pattern: {exc}", file=sys.stderr)
        return 2
    if not warnings:
        print("OK: no issues found.")
        return 0
    print("Warnings:")
    for warning in warnings:
        print(f"  ! {warning}")
    return 0


def main(argv=None):
    parser = _build_parser()
    args = parser.parse_args(argv)
    if args.command == "explain":
        return _cmd_explain(args)
    if args.command == "test":
        return _cmd_test(args)
    if args.command == "validate":
        return _cmd_validate(args)
    parser.error(f"unknown command: {args.command}")
    return 2


if __name__ == "__main__":
    sys.exit(main())
