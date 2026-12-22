"""
Claim audit -- run the repo's grounding rules over one document, or a tree of them.

``tests/test_grounding_guard.py`` enforces the anti-fabrication vocabulary over the whole tree as
a build gate. This module is the *auditing* counterpart: hand it a single document (or a tree) and
it returns human-readable problems, so a draft can be checked before it is committed, or a
document that lives outside this repo can be checked at all.

Three rules:

  1. BANNED CLAIM AS MEASURED FACT. The forbidden vocabulary is `sub-millisecond`, `zero-latency`,
     `institutional-grade`, `outperforms` and `faster than`. Naming a phrase is not asserting it:
     an occurrence inside a line that FORBIDS the vocabulary (the line contains "never",
     "banned", "do not", "NOT", or a backtick-quoted rule) is a quotation, not a claim, and is
     not reported. A quoted occurrence and a future/hypothetical frame are exempt for the same
     reason -- neither is a measurement.

  2. QUANTIFIED COMMERCIAL CLAIM. A customer / subscriber / client / revenue / AUM / ARR / MRR
     noun with a number attached and no negation asserts a commercial fact. "No customers, no
     revenue" is the honest form and passes.

  3. UNLAYERED LATENCY FIGURE. A latency number that does not name the layer it measures
     (software-path, wire, tick-to-trade) can be misread as a wire or tick-to-trade claim, which
     is exactly the defect this rule exists to prevent.

Every problem is a string of the form ``<path>:<line>: <kind>: <detail>``.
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

# The layers a latency figure may be attributed to. A figure with none of these
# on its line cannot be attributed and is reported.
LAYERS: Tuple[str, ...] = ("software-path", "wire", "tick-to-trade")

KINDS: Tuple[str, ...] = ("banned-claim", "commercial-claim", "unlayered-latency")

# --- rule 1: a line that forbids / quotes a rule is not a claim ---------------
# A line carrying any of these markers is a rule about the vocabulary, so a
# forbidden phrase on it is being NAMED, not asserted.
_PROHIBITION = re.compile(r"(never|\bban\w*|do not|don't|\bnot\b)", re.I)
# A future / conditional / aspirational frame is not a measured fact.
_NON_ASSERTIVE = re.compile(
    r"\b(becomes|would|could|will|if|when|once|expect\w*|achievable|target\w*|"
    r"aim\w*|may|might|plan\w*|toward\w*|roadmap|future|aspir\w*)\b",
    re.I,
)
_QUOTE_CHARS = "\"'`"

# --- rule 2: a quantified commercial claim ------------------------------------
_METRIC_NOUN = re.compile(
    r"(customers?|subscribers?|clients?|revenue|\baum\b|\barr\b|\bmrr\b)", re.I
)
_QUANTITY = re.compile(r"(\d[\d,\.]*|\$)")
_NEGATION = re.compile(r"\b(no|not|none|nothing|zero|never|without|any)\b", re.I)

# --- rule 3: an unlayered latency figure --------------------------------------
_LATENCY_FIGURE = re.compile(
    r"\d[\d.,]*\s*(?:ms|milliseconds?|us|microseconds?|ns|nanoseconds?)\b", re.I
)
_LATENCY_CONTEXT = re.compile(
    r"\b(latency|rtt|round[- ]?trip|response time|delay|tick[- ]?to[- ]?trade)\b", re.I
)
_LAYER = re.compile(r"(software[- ]path|\bwire\b|tick[- ]?to[- ]?trade)", re.I)

# --- tree walking -------------------------------------------------------------
_SKIP_DIRS = frozenset(
    {".venv", "__pycache__", ".git", ".pytest_cache", ".mypy_cache", "node_modules"}
)
_SUFFIXES = (".md", ".py")


class Finding(NamedTuple):
    path: str
    line_no: int
    kind: str  # one of KINDS
    token: str
    detail: str


def _is_rule(line: str) -> bool:
    """A line that forbids the vocabulary (or quotes a rule in backticks) is not a claim."""
    return bool(_PROHIBITION.search(line)) or "`" in line


def _is_quoted(line: str, start: int, length: int) -> bool:
    """True when the occurrence is wrapped in quotes/backticks -- named, not asserted."""
    before = line[start - 1] if start > 0 else ""
    after = line[start + length] if start + length < len(line) else ""
    if not before or not after:
        return False
    return before == after and before in _QUOTE_CHARS


def _window(line: str, start: int, length: int, span: int = 40) -> str:
    return line[max(0, start - span):start + length + span]


def _banned_findings(path: str, line_no: int, line: str) -> List[Finding]:
    """A banned phrase is a finding only where it is ASSERTED as a measured fact."""
    if _is_rule(line):
        return []  # a rule that forbids the phrase quotes it; quoting is not claiming
    found: List[Finding] = []
    for phrase in BANNED_PHRASES:
        for m in re.finditer(re.escape(phrase), line, re.I):
            if _is_quoted(line, m.start(), len(phrase)):
                continue  # named/quoted, not claimed
            if _NON_ASSERTIVE.search(_window(line, m.start(), len(phrase))):
                continue  # future/hypothetical frame -- an aspiration, not a measurement
            found.append(
                Finding(
                    path,
                    line_no,
                    "banned-claim",
                    phrase,
                    "banned phrase '%s' asserted as measured fact" % phrase,
                )
            )
    return found


def _metric_findings(path: str, line_no: int, line: str) -> List[Finding]:
    """A customer/revenue/AUM noun quantified with a number asserts a commercial fact."""
    found: List[Finding] = []
    for m in _METRIC_NOUN.finditer(line):
        before = line[max(0, m.start() - 25):m.start()]
        if _NEGATION.search(before):
            continue  # "no customers", "zero revenue" -- the honest form
        if not _QUANTITY.search(before):
            continue  # the noun carries no number
        noun = m.group(0).lower()
        found.append(
            Finding(
                path,
                line_no,
                "commercial-claim",
                noun,
                "quantified '%s' claim with no negation" % noun,
            )
        )
    return found


def _latency_findings(path: str, line_no: int, line: str) -> List[Finding]:
    """A latency figure that names no layer can be misread as a wire or tick-to-trade claim."""
    if _is_rule(line):
        return []  # a line that disclaims a layer ("not wire") is not making the claim
    if _LAYER.search(line):
        return []  # the figure is attributed to a named layer
    if not _LATENCY_CONTEXT.search(line):
        return []  # not a latency figure at all -- a bare "10 ms" sleep is not a claim
    m = _LATENCY_FIGURE.search(line)
    if not m:
        return []
    figure = m.group(0)
    return [
        Finding(
            path,
            line_no,
            "unlayered-latency",
            figure,
            "latency figure '%s' does not name its layer (%s)"
            % (figure, ", ".join(LAYERS)),
        )
    ]


def _findings_for_text(text: str, path: str) -> List[Finding]:
    """Every finding in one document, in line order."""
    out: List[Finding] = []
    for line_no, line in enumerate(text.splitlines(), 1):
        out.extend(_banned_findings(path, line_no, line))
        out.extend(_metric_findings(path, line_no, line))
        out.extend(_latency_findings(path, line_no, line))
    return out


def _render(finding: Finding) -> str:
    return "%s:%d: %s: %s" % (finding.path, finding.line_no, finding.kind, finding.detail)


def audit_text(text: str, path: str = "<text>") -> List[str]:
    """Audit one document's text. Returns problem strings; an empty list means it is clean."""
    return [_render(f) for f in _findings_for_text(text, path)]


def audit_file(path: str) -> List[str]:
    """Audit one file. Returns problem strings prefixed with the file path."""
    with open(path, "r", encoding="utf-8", errors="replace") as fh:
        text = fh.read()
    return audit_text(text, path)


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


def audit_tree(root: str, exclude: Tuple[str, ...] = ()) -> List[str]:
    """Audit every .md/.py under `root`. Each problem is prefixed with its file path."""
    problems: List[str] = []
    for path in _iter_files(root, exclude):
        problems.extend(audit_file(path))
    return problems
