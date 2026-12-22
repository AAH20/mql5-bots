"""
Grounding guard — the anti-fabrication vocabulary, enforced over the repo's own source and docs.

The project's credibility rests on publishing only measured numbers. That discipline is easy to
state and easy to violate: a stray "sub-millisecond" in a README is a falsifiable claim in one
`ping`, and it is the exact defect class this portfolio already spent effort eliminating. So the
vocabulary rule is machine-checked here, over every `.py` and `.md` in the tree, rather than left
to review.

Two things are forbidden:
  * a BANNED PHRASE asserted as a measured fact
        "sub-millisecond", "zero-latency", "institutional-grade", "outperforms", "faster than"
  * a METRIC CLAIM (customer/subscriber/client count, revenue, AUM) quantified with a number

Naming a banned phrase is not the same as making the claim. A rule that forbids the vocabulary
must quote it ("never", "banned", "do not", "NOT", or a backtick-quoted rule), and a quotation
marks the phrase as named rather than asserted. Both are exempt. A future or hypothetical frame
("becomes achievable", "would be faster than") is an aspiration, not a measured fact, and is
exempt too.

Run: pytest tests/test_grounding_guard.py -ra   (no -q: the summary line must survive)
"""
from __future__ import annotations

import os
import re
from typing import List, NamedTuple, Tuple

# --- the forbidden vocabulary -------------------------------------------------
BANNED_PHRASES: Tuple[str, ...] = (
    "sub-millisecond",
    "zero-latency",
    "institutional-grade",
    "outperforms",
    "faster than",
)

# A line that FORBIDS the vocabulary, or quotes a rule in backticks, is a rule — not a claim.
_PROHIBITION = re.compile(r"(never|\bban\w*|do not|don't|\bnot\b)", re.I)
# A future / conditional / aspirational frame is not a measured fact.
_NON_ASSERTIVE = re.compile(
    r"\b(becomes|would|could|will|if|when|once|expect\w*|achievable|target\w*|"
    r"aim\w*|may|might|plan\w*|toward\w*|roadmap|future|aspir\w*)\b",
    re.I,
)

# Metric nouns whose appearance WITH a number asserts a commercial fact.
_METRIC_NOUN = re.compile(
    r"(customers?|subscribers?|clients?|units sold|revenue|\baum\b|\barr\b|\bmrr\b)", re.I
)
_QUANTITY = re.compile(r"(\d[\d,\.]*|\$)")
_NEGATION = re.compile(r"\b(no|not|none|nothing|zero|never|without|any)\b", re.I)

_SKIP_DIRS = frozenset(
    {".venv", "__pycache__", ".git", ".pytest_cache", ".mypy_cache", "node_modules"}
)
_SUFFIXES = (".py", ".md")
_QUOTE_CHARS = "\"'`"


class Violation(NamedTuple):
    path: str
    line_no: int
    kind: str  # "banned_phrase" | "metric_claim"
    token: str
    text: str


class ScanResult(NamedTuple):
    violations: List[Violation]
    files_scanned: int
    py_files: int
    md_files: int


def _is_quoted(line: str, start: int, length: int) -> bool:
    """True when the occurrence is wrapped in quotes/backticks — named, not asserted."""
    before = line[start - 1] if start > 0 else ""
    after = line[start + length] if start + length < len(line) else ""
    if not before or not after:
        return False
    return before == after and before in _QUOTE_CHARS


def _iter_files(root: str, exclude: Tuple[str, ...]):
    excluded = {os.path.abspath(p) for p in exclude}
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if d not in _SKIP_DIRS)
        for name in sorted(filenames):
            if not name.endswith(_SUFFIXES):
                continue
            path = os.path.join(dirpath, name)
            if os.path.abspath(path) in excluded:
                continue
            yield path


def _is_rule(line: str) -> bool:
    """A line that forbids the vocabulary (or quotes a rule in backticks) is not a claim."""
    return bool(_PROHIBITION.search(line)) or "`" in line


def _window(line: str, start: int, length: int, span: int = 40) -> str:
    return line[max(0, start - span):start + length + span]


def _phrase_violations(path: str, line_no: int, line: str) -> List[Violation]:
    """A banned phrase is a violation only where it is ASSERTED as a measured fact."""
    if _is_rule(line):
        return []
    found: List[Violation] = []
    for phrase in BANNED_PHRASES:
        for m in re.finditer(re.escape(phrase), line, re.I):
            if _is_quoted(line, m.start(), len(phrase)):
                continue  # named/quoted, not claimed
            if _NON_ASSERTIVE.search(_window(line, m.start(), len(phrase))):
                continue  # future/hypothetical frame — an aspiration, not a measurement
            found.append(Violation(path, line_no, "banned_phrase", phrase, line.strip()))
    return found


def _metric_violations(path: str, line_no: int, line: str) -> List[Violation]:
    """A customer/revenue/AUM noun quantified with a number asserts a commercial fact."""
    found: List[Violation] = []
    for m in _METRIC_NOUN.finditer(line):
        before = line[max(0, m.start() - 25):m.start()]
        if _NEGATION.search(before):
            continue  # "no customers", "zero revenue" — the honest form
        if _QUANTITY.search(before):
            found.append(Violation(path, line_no, "metric_claim", m.group(0).lower(), line.strip()))
    return found


def scan(root: str, exclude: Tuple[str, ...] = ()) -> ScanResult:
    """Scan every .py/.md under `root`; return the violations and the file census."""
    violations: List[Violation] = []
    files = py = md = 0
    for path in _iter_files(root, exclude):
        files += 1
        if path.endswith(".py"):
            py += 1
        else:
            md += 1
        try:
            with open(path, "r", encoding="utf-8", errors="replace") as fh:
                text = fh.read()
        except OSError:
            continue
        for line_no, line in enumerate(text.splitlines(), 1):
            violations.extend(_phrase_violations(path, line_no, line))
            violations.extend(_metric_violations(path, line_no, line))
    return ScanResult(violations, files, py, md)


# ---------------------------------------------------------------------------
# tests
# ---------------------------------------------------------------------------
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SELF = os.path.abspath(__file__)


def _write(tmp_path, name, body):
    p = tmp_path / name
    p.write_text(body, encoding="utf-8")
    return p


def test_fixture_measured_claim_is_caught(tmp_path):
    """A doc asserting the phrase as a fact is a violation."""
    p = _write(tmp_path, "readme.md", "We are sub-millisecond on every fill.\n")
    res = scan(str(tmp_path))
    assert [v.kind for v in res.violations] == ["banned_phrase"], res.violations
    assert res.violations[0].token == "sub-millisecond"
    assert res.violations[0].path.endswith("readme.md")
    assert res.violations[0].line_no == 1


def test_fixture_whole_line_phrase_is_not_treated_as_quoted(tmp_path):
    """An unquoted phrase spanning the whole line is still a claim: empty neighbours are not quotes."""
    _write(tmp_path, "slo.md", "faster than\n")
    res = scan(str(tmp_path))
    assert [v.token for v in res.violations] == ["faster than"], res.violations


def test_fixture_prohibition_is_not_caught(tmp_path):
    """A rule that FORBIDS the vocabulary quotes it; quoting is not claiming."""
    body = (
        "## Vocabulary rule\n"
        "- Never write \"sub-millisecond\" or \"zero-latency\" as measured fact.\n"
        "- This rule bans `institutional-grade` and `faster than` outright.\n"
        "Do not claim the bot outperforms anything.\n"
    )
    res = scan(str(tmp_path))
    assert res.violations == [], res.violations


def test_fixture_quoted_phrase_inside_a_rule_is_not_caught(tmp_path):
    """Backtick-quoted occurrences are named, not asserted."""
    _write(tmp_path, "rules.md", "The guard rejects `outperforms` everywhere.\n")
    res = scan(str(tmp_path))
    assert res.violations == [], res.violations


def test_fixture_metric_claim_is_caught(tmp_path):
    """A quantified customer/revenue/AUM claim is a violation."""
    _write(tmp_path, "pitch.md", "We already serve 1,200 customers and $50,000 monthly revenue.\n")
    res = scan(str(tmp_path))
    kinds = {v.kind for v in res.violations}
    assert "metric_claim" in kinds, res.violations


def test_fixture_metric_denial_is_not_caught(tmp_path):
    """Stating the absence of customers/revenue is the honest form and must pass."""
    _write(tmp_path, "honest.md", "No customers, no revenue, no AUM, zero subscribers.\n")
    res = scan(str(tmp_path))
    assert res.violations == [], res.violations


def test_real_tree_passes():
    """The shipped tree must contain no banned claim. The guard's own fixtures are excluded."""
    res = scan(ROOT, exclude=(SELF,))
    assert res.violations == [], res.violations[:5]


def test_scan_is_not_vacuous():
    """A green guard is meaningless if it scanned nothing — pin the census."""
    res = scan(ROOT, exclude=(SELF,))
    assert res.files_scanned >= 20, res
    assert res.py_files >= 10, res
    assert res.md_files >= 3, res
    assert res.files_scanned == res.py_files + res.md_files
