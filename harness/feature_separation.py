"""FEATURE SEPARATION — does any measurable feature separate winners from losers?

Distinct from `mql5bots.eval.attribution`, which reconciles declared COSTS. This module answers a
different question, and it is the question that decides whether a re-spec is admissible:

    is there a measurable feature that separates the winning trades from the losing ones?

A re-spec must be motivated by a feature that measurably separates. If nothing separates, the bot
cannot be fixed by re-speccing it, and the honest answer is "not fixable this way" rather than a
new parameter tuned until the equity curve looks better.

`auc` is the probability a randomly chosen winner scores above a randomly chosen loser
(Mann-Whitney U / n_win*n_loss), ties counting a half. 0.5 is no separation; 1.0 or 0.0 is perfect.
`auc is None` means NOT MEASURED — a feature with no variation, or a sample with only one class —
and it is never reported as 0.0 or 0.5.

No latency claim. No broker-fill measurement. This reads a caller's own trade table.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple


@dataclass(frozen=True)
class Separation:
    """One feature's separation between winners and losers. `auc is None` = NOT MEASURED."""

    auc: Optional[float]
    n_win: int
    n_loss: int

    def separates(self, threshold: float = 0.6) -> bool:
        """True when the feature separates either way by at least `threshold` from 0.5."""
        if self.auc is None:
            return False
        return abs(self.auc - 0.5) >= (threshold - 0.5)


class SeparationReport(Dict[str, Separation]):
    """The per-feature separations, plus a ranking by how strongly each one separates."""

    def ranked(self) -> List[Tuple[str, Separation]]:
        """Best separator first. Unmeasured features sort last, never first."""
        def key(item: Tuple[str, Separation]) -> float:
            auc = item[1].auc
            return -1.0 if auc is None else abs(auc - 0.5)

        return sorted(self.items(), key=key, reverse=True)

    def measured(self) -> List[Tuple[str, Separation]]:
        return [(n, s) for n, s in self.ranked() if s.auc is not None]


def _auc_pairwise(winners: Sequence[float], losers: Sequence[float]) -> Optional[float]:
    """The pairwise definition of `auc`, kept verbatim as the SPECIFICATION.

    It enumerates every win/loss pair and is O(n_win*n_loss), so it is not the path the harness
    uses. It is retained because it is the definition the fast path is proven against, and because
    it is the only form that reproduces NaN's incomparable arithmetic exactly (`a > b` and
    `a == b` are both False, which no total order can imitate) — see `_auc`.
    """
    if not winners or not losers:
        return None
    values = list(winners) + list(losers)
    if len(set(values)) == 1:
        return None                      # no variation: nothing to separate on
    wins = 0.0
    for a in winners:
        for b in losers:
            if a > b:
                wins += 1.0
            elif a == b:
                wins += 0.5
    return wins / (len(winners) * len(losers))


def _auc(winners: Sequence[float], losers: Sequence[float]) -> Optional[float]:
    """P(winner > loser) over every win/loss pair. None when it cannot be measured.

    VALUE-IDENTICAL to `_auc_pairwise`, computed in O(n log n). With midranks the Mann-Whitney U
    statistic is `U = R_win - n_win*(n_win+1)/2`, where `R_win` is the sum of the winners' ranks,
    and `auc = U / (n_win*n_loss)`. A tie shares the AVERAGE of the tied ranks, so it contributes
    exactly the half credit the pairwise form gives it: `0.5` per tied pair, never `0` or `1`.

    The numerator is accumulated as the integer `2U` and halved before the division, so `U` is
    built exactly (a multiple of 0.5, well inside float precision) and the final division is the
    same single `U / (n_win*n_loss)` the pairwise form performs — the returned float is
    bit-identical, not merely close.
    """
    if not winners or not losers:
        return None
    values = list(winners) + list(losers)
    if len(set(values)) == 1:
        return None                      # no variation: nothing to separate on
    for v in values:
        if v != v:
            # NaN: incomparable, so `a > b` and `a == b` are both False and the pair scores 0.
            # That is not a total order (a NaN can be neither below nor above another value), so
            # the rank form cannot express it — the reference keeps the value exact.
            return _auc_pairwise(winners, losers)

    n_win = len(winners)
    n_loss = len(losers)
    tagged = [(v, True) for v in winners] + [(v, False) for v in losers]
    tagged.sort(key=lambda t: t[0])
    n = len(tagged)
    twice_rank_sum = 0                   # sum of 2*midrank over the winners
    i = 0
    while i < n:
        v = tagged[i][0]
        j = i
        while j + 1 < n and tagged[j + 1][0] == v:
            j += 1
        # This tie group occupies the 1-based ranks i+1 .. j+1; their average is (i+j+2)/2, so
        # 2*midrank = i + j + 2. Ties that include a winner therefore credit half a pair each.
        twice_midrank = i + j + 2
        for p in range(i, j + 1):
            if tagged[p][1]:
                twice_rank_sum += twice_midrank
        i = j + 1
    twice_u = twice_rank_sum - n_win * (n_win + 1)
    wins = twice_u / 2.0                 # exact: twice_u is an integer, halving is lossless
    return wins / (n_win * n_loss)


def separation(features: Sequence[Mapping[str, Any]],
               wins: Sequence[bool]) -> SeparationReport:
    """Per-feature separation of winners from losers.

    `features` is one mapping per trade; `wins` is the same-length list of that trade's outcome.
    A length mismatch is a CALLER BUG and raises ValueError — it is not a finding.
    """
    if len(features) != len(wins):
        raise ValueError(
            "features has %d rows but wins has %d — a length mismatch is a caller bug, not a "
            "finding" % (len(features), len(wins)))

    keys: List[str] = []
    for row in features:
        for k in row:
            if k not in keys:
                keys.append(k)

    report = SeparationReport()
    for k in keys:
        w: List[float] = []
        l: List[float] = []
        for row, won in zip(features, wins):
            v = row.get(k)
            if v is None:
                continue
            try:
                fv = float(v)
            except (TypeError, ValueError):
                continue
            (w if won else l).append(fv)
        report[k] = Separation(auc=_auc(w, l), n_win=len(w), n_loss=len(l))
    return report
