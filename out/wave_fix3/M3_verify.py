"""M3 evidence: measure the OLD vs NEW _auc on a real-sized book, and confirm equality there.

Builds a 16,877-row feature/label table from the repo's OWN real EURUSD H1 bars (not synthetic),
then times the pairwise reference against the rank implementation — both the single _auc call and
the full public separation() call over a 7-feature table, which is the shape the brief measured.

Run:  /usr/bin/python3 /Users/ahmedhassan/.hermes/cache/scratch/m3_verify.py
"""
from __future__ import annotations

import csv
import os
import random
import sys
import time

REPO = "/Users/ahmedhassan/knowledge/mql5-bots"
sys.path.insert(0, REPO)
sys.path.insert(0, os.path.join(REPO, "src"))

from harness.feature_separation import _auc, _auc_pairwise, separation  # noqa: E402

CSV = os.path.join(REPO, "src/mql5bots/respec/data/eurusd_h1_bars.csv")
TARGET_ROWS = 16877


def real_feature_table(n_rows=TARGET_ROWS, n_features=7):
    """One row per H1 bar: momentum/vol features; label = the NEXT bar closed up (a 'win')."""
    closes = []
    with open(CSV, newline="", encoding="utf-8") as fh:
        rdr = csv.reader(fh)
        header = next(rdr)
        for row in rdr:
            closes.append(float(row[4]))          # close
    if len(closes) < n_rows + 100:
        raise SystemExit("not enough bars: %d" % len(closes))
    feats, wins = [], []
    for i in range(60, 60 + n_rows):
        ret = [closes[i - k] / closes[i - k - 1] - 1.0 for k in (1, 2, 3)]
        mom = closes[i] / closes[i - 20] - 1.0
        vol20 = sum(r * r for r in (closes[i - k] / closes[i - k - 1] - 1.0
                                    for k in range(1, 21))) / 20.0
        feats.append({
            "ret_1": ret[0], "ret_2": ret[1], "ret_3": ret[2],
            "momentum_20": mom, "realised_vol_20": vol20,
            "close_level": closes[i], "bar_index": float(i),
        })
        wins.append(closes[i + 1] > closes[i])
    assert len(feats) == n_rows and len(wins) == n_rows
    assert len(feats[0]) == n_features
    return feats, wins


def timeit(fn, *a, **kw):
    t0 = time.perf_counter()
    out = fn(*a, **kw)
    return time.perf_counter() - t0, out


def main():
    print("python:", sys.version.split()[0])
    feats, wins = real_feature_table()
    n_win = sum(1 for w in wins if w)
    n_loss = len(wins) - n_win
    print("rows: %d  (n_win=%d n_loss=%d  pairs=%d)"
          % (len(feats), n_win, n_loss, n_win * n_loss))
    print("header of the source CSV:", end=" ")
    with open(CSV, encoding="utf-8") as fh:
        print(fh.readline().strip())

    # --- one feature, the raw _auc call: old vs new -------------------------------------
    w = [f["momentum_20"] for f, y in zip(feats, wins) if y]
    l = [f["momentum_20"] for f, y in zip(feats, wins) if not y]

    t_old, auc_old = timeit(_auc_pairwise, w, l)
    t_new, auc_new = timeit(_auc, w, l)
    print("_auc      old: %.4f s  ->  %r" % (t_old, auc_old))
    print("_auc      new: %.6f s  ->  %r" % (t_new, auc_new))
    print("_auc      EQUAL (bit-identical):", auc_old == auc_new)
    print("_auc      speedup: %.1fx" % (t_old / t_new if t_new else float("inf")))

    # --- the full public call over a 7-feature table ------------------------------------
    # `separation` resolves the module-global `_auc` at call time, so the "before" figure is taken
    # by temporarily pointing that name at the pairwise reference.
    import harness.feature_separation as fs
    real = fs._auc
    fs._auc = fs._auc_pairwise
    t_old2, rep_old = timeit(separation, feats, wins)
    fs._auc = real
    t_new2, rep_new = timeit(separation, feats, wins)
    print("separation old: %.4f s   new: %.6f s" % (t_old2, t_new2))
    same = all(rep_old[k].auc == rep_new[k].auc
               and rep_old[k].n_win == rep_new[k].n_win
               and rep_old[k].n_loss == rep_new[k].n_loss for k in rep_old)
    print("separation IDENTICAL on every feature:", same)
    for k in sorted(rep_new):
        print("   %-16s auc=%r n_win=%d n_loss=%d"
              % (k, rep_new[k].auc, rep_new[k].n_win, rep_new[k].n_loss))

    # --- equality on this exact real book, per feature ----------------------------------
    for k in sorted(rep_new):
        wk = [f[k] for f, y in zip(feats, wins) if y]
        lk = [f[k] for f, y in zip(feats, wins) if not y]
        assert _auc(wk, lk) == _auc_pairwise(wk, lk), k
    print("per-feature equality on the real book: OK")

    # --- a tie-heavy real-sized book (rounded to 2 dp forces many ties) ------------------
    rng = random.Random(4242)
    wt = [round(rng.gauss(0, 1), 2) for _ in range(n_win)]
    lt = [round(rng.gauss(0, 1), 2) for _ in range(n_loss)]
    t_old3, a_old3 = timeit(_auc_pairwise, wt, lt)
    t_new3, a_new3 = timeit(_auc, wt, lt)
    print("tie-heavy old: %.4f s -> %r   new: %.6f s -> %r   EQUAL: %s"
          % (t_old3, a_old3, t_new3, a_new3, a_old3 == a_new3))


if __name__ == "__main__":
    main()
