# regexplain

[![Python 3.9+](https://img.shields.io/badge/python-3.9%2B-blue.svg)](https://www.python.org/downloads/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)
[![Dependencies: none](https://img.shields.io/badge/dependencies-none-brightgreen.svg)](https://github.com/zhengas2o3/regexplain)
[![Tests](https://img.shields.io/badge/tests-64%20passing-brightgreen.svg)](https://github.com/zhengas2o3/regexplain)

Explain, test and lint regular expressions in plain English. `regexplain` parses a pattern with a hand-written parser (no private `sre_parse` API) and tells you, line by line, what it matches — plus it can run the pattern against sample text and warn about constructs that are usually mistakes. Pure Python standard library, **zero third-party dependencies**.

## Features

- **`explain`** — line-by-line plain-English explanation of a pattern: literals, character classes, quantifiers (greedy / lazy / possessive), groups, named groups, lookahead/lookbehind, anchors, backreferences, alternation; `--json` output for scripting
- **`test`** — run a pattern against one or more texts and show every match with its span and captured groups; `-i` for case-insensitive matching, `--json` output
- **`validate`** — lint a pattern for common mistakes: nested quantifiers (`(a+)+`, a classic catastrophic-backtracking shape), quantifiers on zero-width assertions, empty groups, empty alternation branches, backreferences to undefined groups
- **Hand-written parser** — covers `.` `^` `$` `\b` `\A` `\Z`, escapes (`\d \w \s`, `\n \t`, `\xHH`, `\uHHHH`), character classes and ranges, counted repeats (`{m,n}`), groups (`(?:…)` `(?P<name>…)` `(?=…)` `(?!…)` `(?<=…)` `(?<!…)` `(?i)`), and alternation — with clear error messages that name the offending position

## Installation

Requires Python 3.9 or later. No dependencies to install.

```bash
pip install regexplain
```

Or install from source:

```bash
git clone https://github.com/zhengas2o3/regexplain.git
cd regexplain
pip install .
```

You can also just run it from a checkout without installing:

```bash
python -m regexplain --help
```

## Quickstart

Explain a date pattern:

```console
$ python -m regexplain explain '^(?P<year>\d{4})-(?P<month>\d{2})-(?P<day>\d{2})$'
Pattern: ^(?P<year>\d{4})-(?P<month>\d{2})-(?P<day>\d{2})$
- the start of the string (or the start of a line with MULTILINE)
- capture group 1 (named 'year'):
  - exactly 4 of:
    - a digit (0-9)
- the literal character "-"
- capture group 2 (named 'month'):
  - exactly 2 of:
    - a digit (0-9)
- the literal character "-"
- capture group 3 (named 'day'):
  - exactly 2 of:
    - a digit (0-9)
- the end of the string (or the end of a line with MULTILINE)

Capture groups: 1 ('year'), 2 ('month'), 3 ('day')
```

A simpler pattern, and a password rule with lookaheads:

```console
$ python -m regexplain explain '^\d{3}-\d{4}$'
Pattern: ^\d{3}-\d{4}$
- the start of the string (or the start of a line with MULTILINE)
- exactly 3 of:
  - a digit (0-9)
- the literal character "-"
- exactly 4 of:
  - a digit (0-9)
- the end of the string (or the end of a line with MULTILINE)

$ python -m regexplain explain '(?=.*[A-Z])(?=.*\d)[A-Za-z\d]{8,}'
Pattern: (?=.*[A-Z])(?=.*\d)[A-Za-z\d]{8,}
- followed by (lookahead):
  - 0 or more of:
    - any character except a newline
  - one character from: A-Z
- followed by (lookahead):
  - 0 or more of:
    - any character except a newline
  - a digit (0-9)
- at least 8 of:
  - one character from: A-Z, a-z, a digit (0-9)
```

Test a pattern against real text:

```console
$ python -m regexplain test '\b\w+@\w+\.\w+\b' 'contact alice@example.com or bob@test.org'
Text: 'contact alice@example.com or bob@test.org'
  match 1: 'alice@example.com' at 8-25
  match 2: 'bob@test.org' at 29-41
```

Lint a suspicious pattern:

```console
$ python -m regexplain validate '(a+)+'
Warnings:
  ! nested quantifier (e.g. (a+)+): the inner and outer repeats can interact and cause catastrophic backtracking on some inputs

$ python -m regexplain validate '^\d+$'
OK: no issues found.
```

JSON output for scripts:

```console
$ python -m regexplain explain 'cat|dog' --json
{
  "pattern": "cat|dog",
  "groups": [],
  "explanation": [
    "- one of the following alternatives:",
    "  alternative 1:",
    "    - the literal character \"c\"",
    "    - the literal character \"a\"",
    "    - the literal character \"t\"",
    "  alternative 2:",
    "    - the literal character \"d\"",
    "    - the literal character \"o\"",
    "    - the literal character \"g\""
  ],
  "warnings": []
}
```

Invalid patterns fail with the position of the problem:

```console
$ python -m regexplain explain '(abc'
error: unbalanced parenthesis: missing ')' (at position 0)
```

## Using it as a library

```python
from regexplain import parse, explain, validate

tree = parse(r"^(?P<year>\d{4})-\d{2}$")
print("\n".join(explain(tree)))
print(validate(r"(a+)+"))  # ['nested quantifier (e.g. (a+)+): ...']
```

## Project Structure

```text
regexplain/
├── regexplain/
│   ├── __init__.py   # public API, __version__
│   ├── __main__.py   # `python -m regexplain`
│   ├── parser.py     # hand-written regex parser -> AST
│   ├── explain.py    # plain-English explainer + validator
│   └── cli.py        # argparse CLI, entry point main()
├── tests/
│   ├── test_parser.py   # grammar, groups, classes, error cases
│   ├── test_explain.py  # explanation wording, validator warnings
│   └── test_cli.py      # end-to-end CLI behaviour
├── examples/
│   └── date-pattern.txt
├── pyproject.toml
├── README.md
└── LICENSE
```

## Roadmap

- [ ] `generate` command: produce sample strings that match a pattern
- [ ] Backtracking-risk scoring beyond nested quantifiers
- [ ] Explain the difference between two patterns (`diff` command)
- [ ] Verbose (`(?x)`) mode rendering with inline comments preserved
- [ ] A complexity estimate (states / branches) for a pattern

## License

MIT — see [LICENSE](LICENSE).
