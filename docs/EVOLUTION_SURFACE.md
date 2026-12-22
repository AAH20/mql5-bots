# The evolution surface — the loop's own state, carried by the product

**What this is.** The failure ledger, the refusals, the lineage and the eliminated regions exist in
the loop's records (`out/wave_evolve*/`, `out/wave_loop/`). Before this surface no report read them,
so the product could not show its own evolution — and the thing this product sells is *governance*.
A governance product that cannot show its own evolution is missing the thing it sells.

The surface reads those records and produces one state:

* the **failure ledger by cause class**, with the gate's own failing check behind each class,
* the **refusals**, counted, each with the guard that made it and the reason it recorded,
* the **lineage edges** — which candidate came from which failure, and what happened to it,
* the **eliminated regions and cells**,
* the current **`n_trials`** and the **deflated-Sharpe bar** that N implies.

**Run it.**

```bash
/usr/bin/python3 tools/verification_report.py --evolution            # the surface, as text
/usr/bin/python3 tools/verification_report.py --evolution --json     # the same state, as JSON
/usr/bin/python3 tools/verification_report.py --evolution /path/to/repo
```

`ROOT` defaults to this repo. It is a flag on the **one** verification instrument, in the same
pattern as `--long-horizon` and `--dcc`: the reader lives in `tools/evolution_surface.py`, the
report is `tools/verification_report.py`. There is no second reporting mechanism — two sources of
truth for one report is a defect this repo has already been bitten by.

A panel can carry the same state: `tools/evolution_surface.py:panel_rows()` returns label/value rows
that obey the console's own rule — a value that cannot be computed renders the literal
`NOT MEASURED`, never a fabricated `0.00`, while a genuinely measured zero still renders `0`.

---

## What the surface shows, and where each number comes from

| section | what is shown | where the number comes from |
|---|---|---|
| sources | each artifact, with its canonical SHA-256 digest | the file, digested by `tools/enforcement_record.py:_canon` + `_sha256_hex` (reused, not rebuilt) |
| 1. failure ledger | per cause class: candidate count, cell count, region count, the failing check, the sub-kind | `out/wave_evolve/M1.json :: ledger` — each failure's own `cause_classes` and `region`, re-derived by this surface |
| 1. MISSING years | `MISSING <candidate>: 1999, 2000, ...` | `out/wave_evolve/M1.json :: ledger[*].parameters.missing_years` |
| 1. NOT MEASURED | the candidates whose gate conditions were never measured | `out/wave_evolve/M1.json :: ledger_meta.not_measured_rule` and the `not measured` cause class |
| 2. eliminated | cells eliminated, regions eliminated, and per region its cells, cause classes and candidates | derived from `out/wave_evolve/M1.json :: ledger` — a **cell** is one `(cause class, parameter region)` pair with a recorded failure |
| 3. refusals | per guard: count, the guard, the record, and every reason string | repeat detector: `out/wave_evolve/M2.json :: refusal_records`; re-entry guard: `out/wave_evolve/M3.json :: refusals.landed_reentry_guard.refusals`; raw-return promotion: `out/wave_loop/L3.json :: never_promotes_on_raw_return.cases` |
| 4. lineage | the edges, then the counts of detector / re-entry / admission / registry-citation edges | detector and admission edges: `out/wave_evolve/M2.json`; re-entry edge: `out/wave_evolve/M3.json`; registry-citation edges: `mql5bots.loop.registry:default_registry() :: params.reentry_of` |
| 5. deflation | `n_trials`, the gate threshold, the bar, the expected max Sharpe, the ladder, the recorded movement | `n_trials` from `registry.n_trials()` (derived, never typed); the bar recomputed live by `mql5bots.loop.deflator.deflation_bar`; the nuisance parameters from `out/wave_alpha/A1.json :: gate_evidence.deflated_sharpe_inputs`; the recorded movement from `out/wave_loop/L2.json :: bar_movement` |
| 6. the honest limit | the limit statement, the withheld count, the cross-check verdict | the ledger's own `withheld` block and this surface's own cross-check against the counts the loop published |

**The cross-check.** The surface derives its numbers from the primary records; the loop published its
own counts in `out/wave_evolve/M1.json :: ledger_meta` and `out/wave_evolve/M3.json`. Where both
exist the two must agree — failure count, cells eliminated, regions eliminated, detector edge count,
registry edge count, repeat-detector refusals, and the bar at the recorded `n_trials`. A
disagreement is reported as a disagreement, not smoothed over.

---

## The bar, and why it rises

The gate's deflated-Sharpe condition is `Phi(z) >= 0.97`. The **bar** is the *raw* annualised Sharpe
a candidate must reach for that condition to hold at the current family size, holding the measured
nuisance parameters fixed. It is not a constant and it is not typed in: it is obtained by inverting
`signalterm`'s own deflated-Sharpe probability, and it **rises as the family grows**.

`n_trials` is the number the deflation is fed, and it is **derived** from the registry
(`registry.n_trials()`, the count of declared candidates) — never hand-entered. That is what makes
the movement structural: registering one more declared candidate moves the bar without anyone
remembering to update it.

The loop measured that movement (`out/wave_loop/L2.json :: bar_movement`, nuisance parameters held
fixed):

| `n_trials` | deflated-Sharpe bar | expected max Sharpe under the null |
|---|---|---|
| 7 (the registry's seed) | 0.16499844737783087 | 0.13798416102845287 |
| 8 (+1 declared candidate) | 0.17229346254086703 | 0.14517200815501977 |

Adding one candidate raised the raw Sharpe needed to clear the gate by 0.007295015163036156. The
surface **recomputes** both bars live with the repo's own deflator and asserts they equal the
recorded values; if they did not, the cross-check would report a disagreement.

The surface's ladder carries every *real* family size the artifacts and the live registry hold — the
seed, the recorded before/after, the admitted re-entry, and the live `registry.n_trials()` — each
labelled with the record it came from. It never invents an `n_trials` to draw a curve.

---

## The honest limit

**The surface reports what has been TRIED and ELIMINATED — not a result.**

* A larger eliminated region is the loop working. It is **not** a performance claim, and nothing
  here says the remainder is profitable.
* **No candidate is promoted.** The 14 bots stay **WITHHELD**.
* The surface re-tunes nothing, evaluates no candidate, runs no backtest and fetches no market data.
  It is a **reader** of the loop's own records.
* Every failure in the ledger was measured on an MT5 Strategy Tester **Model=1 (1-minute OHLC,
  bar-modelled)** run, charged the measured cost. That is the feed the cited numbers come from, and
  the surface states it rather than implying a finer one.

### `None` is NOT MEASURED, never 0

Three cases where a zero would be a lie, and what the surface does instead:

1. **An absent artifact.** Point `--evolution` at a root with no loop artifacts and every section
   reads `NOT MEASURED` with the reason stated — the CLI exits `2`. The surface does not fall back
   to a number from an unrelated tree, and it does not print `0`. The same holds *part by part*: if
   only the detector record is present, its two refusal edges are measured and the re-entry edge
   count is `NOT MEASURED` (named in `not_measured_categories`), never `0`. A genuinely measured
   zero — the empty admission-edge set — is still reported as `0`, so the two stay distinguishable.
2. **A MISSING year.** `Apex_GoldTrend` has no XAUUSD data before 2004, so its five years are
   printed `MISSING` (absence of data), never as losses. It is also why `sample insufficient` is a
   recorded cause class.
3. **An EMPTY lineage.** No candidate has yet been **admitted** as a derivation of a failure: the
   admission-edge set is empty. The surface prints `EMPTY (0)` for it and names it in
   `empty_categories` — an empty set is reported as empty, never omitted. The same applies to the
   registry-citation edge set, which is empty because no live candidate carries `params.reentry_of`.

The same rule governs the ledger's own `not measured` class: a candidate whose gate condition had no
input is named NOT MEASURED, never read as a passing `0`. An empty book is not a P&L of zero.

---

## What it reuses (and does not rebuild)

* **The hash chain** — `tools/enforcement_record.py`: `_canon`, `_sha256_hex`, `seal_commitment` and
  `AuditChain`. This surface defines no hashing, no linking and no seal of its own
  (`SECOND_AUDIT_MECHANISM_BUILT = False`). Its digests are the repo's one canonical digest, so a
  reader can see which bytes each number came from.
* **The registry** — `mql5bots.loop.registry:default_registry()` / `Registry.n_trials()`. The trial
  count is a property of the data structure.
* **The deflator** — `mql5bots.loop.deflator.deflation_bar` / `expected_max_sharpe`, fed the
  measured nuisance parameters. The bar is a measurement, not a constant.
* **The claim audit** — `harness/claim_audit.py` audits the rendered surface in the tests, so a
  banned phrase cannot be introduced into it.

## Reproduce

```bash
env -u PYTHONPATH /usr/bin/python3 -m pytest tests/test_evolution_surface.py -ra
env -u PYTHONPATH /usr/bin/python3 -m pytest          # the canonical gate
```
