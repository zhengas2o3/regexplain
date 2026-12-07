"""regexplain — explain, test and lint regular expressions."""

from .explain import collect_groups, explain, validate
from .parser import RegexError, parse

__version__ = "0.1.0"

__all__ = ["parse", "explain", "validate", "collect_groups",
           "RegexError", "__version__"]
