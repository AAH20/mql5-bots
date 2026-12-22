"""
Suite self-metrics: turn a pytest run's own final summary line into a gated quantity.

The suite is the instrument every other measurement rides on, so its own health is a metric like
any other — it has to be read from a run, not asserted. This module reads the ONE line pytest
prints at the end of a run and extracts the counts a gate can compare across runs.

Why a MISSING summary line is None and never 0: pytest's quiet modes can suppress the final
summary line entirely (the repo's pytest.ini carries a standing warning about `-q`). When that
line is absent the run told us NOTHING about its counts, so every count is None — "not measured".
Defaulting to 0 there would report a silent, summary-less run as a perfect zero-fail suite, which
is precisely the fabricated-metric defect this module exists to catch. An absent CATEGORY within
a PRESENT summary, by contrast, really is zero — the summary just did not mention it.

Comparator direction is declared as DATA (CEILING_PARAMETERS), never an if-branch: a guessed
direction reports an improvement as a regression, fails a green build, and teaches everyone to
ignore the gate.
"""
from __future__ import annotations

import re
from typing import Dict, Optional

# Counts where a HIGHER value is worse. Every other tracked count is a floor (higher is better).
CEILING_PARAMETERS = frozenset({"failed", "skipped"})

# The categories this parser reports. A category absent from a PRESENT summary is 0.
CATEGORIES = ("passed", "failed", "skipped", "xfailed")

# "N passed", "N failed", "N skipped", "N xfailed" in any combination. The digit+space prefix
# keeps "xfailed" from being read as "failed" (there is no space between the digit and "failed"
# inside "N xfailed"), so the two categories stay disjoint.
_COUNT_RE = re.compile(r"(\d+)\s+(passed|failed|skipped|xfailed)\b")


def _summary_line(text: str) -> Optional[str]:
    """The last line carrying a recognised count token, or None if the run printed no summary.

    Scanning from the end picks pytest's final summary rather than a per-test line above it.
    Output with no count token at all (e.g. a `-qq` run) has no summary line and returns None.
    """
    if not text:
        return None
    for line in reversed(text.splitlines()):
        if _COUNT_RE.search(line):
            return line
    return None


def parse_pytest_summary(text: str) -> Dict[str, Optional[int]]:
    """Counts from pytest's final summary line.

    Returns ``{passed, failed, skipped, xfailed}``. A category absent from a present summary is
    0; if no summary line is present at all, EVERY count is None (never 0).
    """
    line = _summary_line(text)
    if line is None:
        return {name: None for name in CATEGORIES}
    counts = {name: 0 for name in CATEGORIES}
    for match in _COUNT_RE.finditer(line):
        counts[match.group(2)] = int(match.group(1))
    return counts


def regression_check(before: Dict[str, Optional[int]],
                     after: Dict[str, Optional[int]]) -> bool:
    """True when any tracked count moved the WRONG way from ``before`` to ``after``.

    Ceiling metrics (failed, skipped) regress when they rise; every other count is a floor and
    regresses when it falls. A count that is None on either side is NOT MEASURED and cannot be a
    regression — an unknown is neither an improvement nor a failure.
    """
    for name in set(before) | set(after):
        old = before.get(name)
        new = after.get(name)
        if old is None or new is None:
            continue
        if name in CEILING_PARAMETERS:
            if new > old:
                return True
        elif new < old:
            return True
    return False
