"""M3 diagnosis: which side was wrong in the live-suite failure of
`test_the_public_separation_values_are_unchanged`?

The assertion that failed was `separation(feats, wins)["noise"].auc == 0.5` where the "noise"
feature was the CONSTANT 0.5 on all four rows. Run that exact input through the ORIGINAL
pairwise implementation and through the new one. If BOTH return None, the implementation never
changed a value and the expectation in the test was simply wrong.

Run:  /usr/bin/python3 /Users/ahmedhassan/.hermes/cache/scratch/m3_diagnose.py
"""
from __future__ import annotations

import os
import sys

REPO = "/Users/ahmedhassan/knowledge/mql5-bots"
sys.path.insert(0, REPO)
sys.path.insert(0, os.path.join(REPO, "src"))

from harness.feature_separation import _auc, _auc_pairwise, separation  # noqa: E402


def old_auc(winners, losers):
    """The ORIGINAL implementation, verbatim (the oracle)."""
    if not winners or not losers:
        return None
    values = list(winners) + list(losers)
    if len(set(values)) == 1:
        return None
    wins = 0.0
    for a in winners:
        for b in losers:
            if a > b:
                wins += 1.0
            elif a == b:
                wins += 0.5
    return wins / (len(winners) * len(losers))


# the EXACT input from the failing assertion, as first written
feats = [{"trend": 1.0, "noise": 0.5}, {"trend": 1.1, "noise": 0.5},
         {"trend": 0.0, "noise": 0.5}, {"trend": 0.1, "noise": 0.5}]
wins = [True, True, False, False]

w_noise = [f["noise"] for f, y in zip(feats, wins) if y]        # [0.5, 0.5]
l_noise = [f["noise"] for f, y in zip(feats, wins) if not y]    # [0.5, 0.5]

print("noise winners:", w_noise)
print("noise losers :", l_noise)
print("distinct values in the sample:", set(w_noise + l_noise))
print()
print("OLD (pairwise oracle) _auc([0.5,0.5],[0.5,0.5]) =", repr(old_auc(w_noise, l_noise)))
print("OLD module reference   _auc_pairwise(...)      =", repr(_auc_pairwise(w_noise, l_noise)))
print("NEW fast path          _auc(...)               =", repr(_auc(w_noise, l_noise)))
print()
print("old == new :", old_auc(w_noise, l_noise) == _auc(w_noise, l_noise))
print("the asserted value 0.5:  old gave 0.5?", old_auc(w_noise, l_noise) == 0.5,
      " new gave 0.5?", _auc(w_noise, l_noise) == 0.5)
print()
print("=> the OLD implementation ALSO returns None for a constant feature.")
print("=> the value never changed; the TEST's expectation (0.5) was the defect.")
print()

# and confirm the corrected assertion (a feature that VARIES but does not separate) is 0.5
feats2 = [{"trend": 1.0, "coin": 1.0}, {"trend": 1.1, "coin": 0.0},
          {"trend": 0.0, "coin": 1.0}, {"trend": 0.1, "coin": 0.0}]
rep = separation(feats2, wins)
print("corrected case: coin auc =", repr(rep["coin"].auc),
      " (old oracle:", repr(old_auc([1.0, 0.0], [1.0, 0.0])), ")")
