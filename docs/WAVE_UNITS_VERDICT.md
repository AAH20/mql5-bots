# WAVE_UNITS verdict: the gate fed an annualised Sharpe to a per-period statistic, and the programme's only measured pass is 0.6778 under the units the statistic documents

**Wave:** WAVE_UNITS. **Unit:** U2 (the units verdict).
**Written:** 2026-10-20.
**Records behind every figure:** `out/wave_control/C1.json` (sha256 prefix `8ff769046faf4f`),
`out/wave_control/C2.json` (`af637a3bdc5dda`), `out/wave_control/C3.json` (`44bc73074e508c`),
`out/wave_alpha/A1.json` (`d1856e426e5a83`), `out/wave_evolve2/E1.json` (`cfa9398c99a59d`),
`out/wave_integrity/W2.json` (`2d5424562914b8`), `out/wave_sharpe/V1.json` (`ddabe60f1d94372f`),
`out/wave_sharpe/V2.json` (`99e480d415b8b131`), `out/wave_units/U1.json` (`301c962476412ccd`), and the
two command files named in section 5.
**Labels:** FETCHED (read from a record, or produced by the command named beside it), INFERRED (an
arithmetic or causal reading of FETCHED values), UNVERIFIED (no record behind it).

This document makes no performance claim and no superlative. The 14 bots are **WITHHELD**.

**Every recorded gate pass changes.** The records carry two of them, and they are one measurement
reached by two units: C2's panel A primary and W2's S2-corrected reading, both the same book with
the same numbers. Both read PASS at `Phi(z)` 0.9995192509072118 as the gate computes it, and both
read 0.6777939676688332 under the units the statistic documents, below the 0.97 threshold. Nothing
else changes direction: the four remaining readings in U1's re-measurement fail before and after,
and three of those four read higher under matched units, so the defect does not uniformly flatter.

---

## 1. The defect

### 1a. What was fed, and what the statistic requires

The gate does not compute the deflated Sharpe. It reads a `deflated_sharpe_phi_z` that the shape
modules compute upstream, and the generic gate only applies a threshold to it. FETCHED,
`tools/eval_runner.py:102-106` (`dsr = ev.get("deflated_sharpe_phi_z")`, then
`dsr >= DEFLATED_SHARPE_THRESHOLD`).

The computation is one function call, and two of its three inputs are on the wrong scale for the
statistic they are passed to. FETCHED, `src/mql5bots/shape/cross_sectional.py:916-925`:

```
trial_sharpes = [s for s in (_annualized_sharpe(row) for row in aligned.values()) ...]
trial_variance = _sample_variance(trial_sharpes) ...
raw_sharpe = primary["annualized_sharpe"]
phi_z = deflated_sharpe_for(raw_sharpe, registry=reg, trial_sharpe_variance=trial_variance,
                            sample_length=float(primary["n_observations"] or 0) or None, ...)
```

`deflated_sharpe_for` (line 712) forwards `sharpe` unchanged to `signalterm`'s function. FETCHED.

The statistic's own contract is stated in its docstring. FETCHED,
`~/knowledge/signal-terminal/src/signalterm/backtest/metrics/deflated.py:12-15,28`:

- `sharpe` is "the observed Sharpe of the *selected* strategy, per period";
- `trial_sharpe_variance` is "V[SR], the variance of the trial Sharpe ratios", so it carries the same
  period as the Sharpe;
- `sample_length` is "T, the number of return observations behind `sharpe`";
- and the z-score is `(SR - SR0) * sqrt(T - 1) / sqrt(1 - skew*SR + ((kurtosis - 1)/4)*SR^2)`.

| input | fed for the passing reading | required | value as fed |
|---|---|---|---|
| `sharpe` | annualised, `mean/sd*sqrt(252)` | per period (per session) | 0.19312265646915852 |
| `trial_sharpe_variance` | annualised, from annualised trial Sharpes | per session | 0.0037977227980718047 |
| `sample_length` | the session count | the same count, which is correct | 9569 |

The first two rows are the defect and the third is not. `T` is right; the Sharpe and its variance
are 252 sessions' worth of drift divided into one "period", so `sqrt(T - 1)` multiplies a per-year
quantity as though each of the 9569 sessions were an independent annual observation. FETCHED for the
values (`C2.json :: primary`, `primary.measurement`), INFERRED for the characterisation.

The engine's own annualisation factor is 252, so the conversion back is exact and needs no
assumption. FETCHED, `src/mql5bots/shape/cross_sectional.py:239-246`
(`_annualized_sharpe` returns `mean/sqrt(var)*sqrt(TRADING_DAYS)`, `TRADING_DAYS = 252.0`).

### 1b. The size of the distortion

The distortion is not a rescaling, because the correction term in the denominator is a function of
the Sharpe itself. Both terms move, in opposite directions. MEASURED by this unit and, independently,
by U1's script (section 5), on `C2.json`'s own inputs:

| quantity | as the gate computes it | under the documented units |
|---|---|---|
| Sharpe | 0.19312265646915852 | 0.01216558384641792 |
| z | 3.301556935430991 | 0.461538836720431 |
| Phi(z) | 0.9995192509072118 | 0.6777939676688332 |
| the moment term `sqrt(1 - skew*SR + ((kurt-1)/4)*SR^2)` | 2.0753010398439886 | 0.9351717375950148 |
| the bar the same statistic implies | 0.15501132292528974 | 0.024859217733810342 per session, 0.39462784746761304 annualised-equivalent |
| Sharpe divided by its bar | 1.2458616107820535 | 0.48937919031425686 |

The z inflation decomposes exactly: `sqrt(252)` is 15.874507866387544 and the two moment terms are
in ratio 0.4506197990751822, so the product is 7.153367545169012, which is the observed ratio of the
two z values. MEASURED. The numerator inflation is the units error; the denominator shrink is the
fat-tailed correction responding to a Sharpe that is 15.9 times too large for the sample it is
credited to.

The basis-independence of the honest comparison is worth stating, because it forecloses the reading
that the bar was converted wrongly. Sharpe divided by its bar is the same number in both coherent
bases, per candidate: 0.4894 and 0.4894 for this book, and 0.3012, 0.1721, 0.2515 and 0.3235 for the
other four, each identical across the pairings. FETCHED, `out/wave_units/U1.json ::
the_re_measurement.the_invariant_that_settles_it`. Only the artefact pairing differs, and it differs
by a factor that varies per candidate (6.2356 for this book, 5.3086 for C1, 18.2293 for V1), so no
single conversion relates it to either honest basis. MEASURED.

**The recorded bar is on a third scale.** It is not the per-session bar and not an annualised one:
0.15501132292528974 divided by 0.024859217733810342 is 6.2355672083141656, where a genuine
annualisation would be 15.874507866387544. A bar inverted with an annualised Sharpe against that
same Sharpe's moment term sits on no scale a candidate's Sharpe can be quoted in, which is why the
records' "1.2459x the bar" cannot be compared to anything. MEASURED (1.2458616107820535), and U1's
script records the same figure at `out/wave_units/remeasure_units.py` run output.

**The brief's arithmetic, checked.** The brief states that `bar_per_session` 0.04176487251837442
annualises to roughly 0.663 against a book at 0.1931. Both halves reproduce: 0.04176487251837442
multiplied by `sqrt(252)` is 0.6629967973316078, and the primary book's annualised Sharpe is
0.19312265646915852, which is 0.2912874651075657 of that bar. FETCHED for the bar and the Sharpe
(`C2.json :: controls.reversed_series.matched_units_deflation.bar_per_session`, `C2.json :: primary`),
MEASURED for the product and the ratio. One correction to the brief's sentence: 0.04176487251837442
is the **reversed control's** per-session bar, computed from that series' own moments, so the pairing
of it against the book's Sharpe crosses two readings and illustrates scale rather than measuring the
book against its own bar. The book's own pair is in the table above, 0.01216558384641792 against
0.024859217733810342.

### 1c. The other consistent pairing fails too, and one bar is NOT MEASURED

Three pairings of this statistic are arithmetically coherent. All three put the passing reading below
the threshold, so the finding does not turn on which one is preferred. MEASURED:

| pairing | Sharpe | T | Phi(z) | bar |
|---|---|---|---|---|
| programme: annualised Sharpe, T = sessions | 0.19312265646915852 | 9569 | 0.9995192509072118 | 0.15501132292528974 |
| documented: per-period Sharpe, T = observations | 0.01216558384641792 | 9569 | 0.6777939676688332 | 0.024859217733810342 |
| annualised Sharpe, T = years | 0.19312265646915852 | 37.97222222222222 | 0.5813047329913568 | NOT MEASURED |

The third row's bar is NOT MEASURED, and the reason is a property of the book rather than of the
code: with raw kurtosis 607.4504118791879 the moment term grows like the Sharpe, so z saturates.
At a Sharpe of 1000 the same inputs give z 0.49378066654333946 and Phi 0.6892694557440027, so 0.97
is unreachable for this book under that pairing and the inversion has no root. MEASURED. A bar
returned as `None` here is an absence, not a zero.

---

## 2. Which recorded verdicts change

U1 re-measured every candidate that carries its own nuisance parameters under both pairings, and its
script reproduces each record's own `Phi` and bar before re-deriving anything (6 readings, 5 distinct
measurements, all reproduced). FETCHED, `out/wave_units/U1.json` (sha256 prefix `301c962476412ccd`)
`:: verdicts_changed`, produced by `out/wave_units/remeasure_units.py`: `recorded_gate_passes` 2,
`gate_passes_under_matched_units` 0, `how_many_change` 2, `failures_that_became_passes` 0. U1 labels
its own claim that this is the programme's only pass as INFERRED, read off the six records it
re-measured rather than off every record in the tree; section 1c and the A1/E1 table below are what
extends the count.

| # | reading | Phi(z) as recorded | Phi(z) matched units | verdict as recorded | verdict under matched units |
|---|---|---|---|---|---|
| 1 | C2 primary, panel A (the corpus as it stands) | 0.9995192509072118 | 0.6777939676688332 | **PASS** | **fail** |
| 2 | S2 corrected, `W2.json :: both_readings.corrected` (same book, same numbers as row 1) | 0.9995192509072118 | 0.6777939676688332 | **PASS** | **fail** |
| 3 | C1 candidate, `xs_spliced_lk252_ns10_rb21` | 0.7008927151713181 | 0.5135852604197528 | fail | fail |
| 4 | S2 as recorded, the defective turnover read | 1.4287991156934089e-33 | 0.21594308124893566 | fail | fail |
| 5 | V1 `xs_vol_lk252_ns10_rb21` | 0.0002136361672228827 | 0.29824907240375464 | fail | fail |
| 6 | V2 `xs_lk252_ns10_rb21_band10pct_of_position` | 0.002237308691775548 | 0.37774909754802805 | fail | fail |

FETCHED, the `recorded_pairing` and `matched_pairing` blocks of each row of the run above. Rows 1 and
2 are the same measurement and the records treat them as one book; counting them as two passes is
counting one.

Two readings outside U1's set also carry a deflation condition that reads true, and they are the
reason this document does not say the units error destroys every pass in the tree. MEASURED by this
unit with the same functions and the same conversion (`mql5bots.loop.deflator`):

| reading | Phi(z) as recorded | Phi(z) matched units | deflation condition | gate verdict |
|---|---|---|---|---|
| A1 yield-curve dial, n_trials 8, T 5438, skew -0.2729400310846381, kurtosis 12.25936299080604 | 1.0 | 0.9747988180747342 | true, still true | fail, on `positive_information_ratio` (-0.35400809628144414). Unchanged |
| E1 two-asset switch, n_trials 13, T 5438, skew -0.2654116531606347, kurtosis 11.782897016034278 | 1.0 | 0.9900771646554444 | true, still true | fail, on `positive_information_ratio` (-0.3378564371634332) and `pbo_below_0.5` (1.0). Unchanged |

FETCHED for the recorded values (`A1.json :: gate_evidence`, `E1.json :: derivations[0].measurement`),
MEASURED for the matched readings. Both books sit near a Sharpe of 0.57 with kurtosis around 12, so
the correction term does not blow up and the matched reading stays above the threshold by 0.0048 and
0.0201. The defect is not a uniform discount; it is a discount large enough to matter exactly where a
book's Sharpe is small relative to its own search bar.

**Where the pass is carried.** Nine gate blocks in `out/` read `deflated_sharpe_ge_0.97` true. They
rest on three distinct readings: row 1 in `C2.json :: primary.gate` and
`:: primary.gate_secondary_benchmark`; A1's in `A1.json :: gate_evidence` and
`out/wave_loop/results/yield_curve_regime.json :: gate_evidence`, restated in `L1.json`,
`L3.json` and `loop_log.json`; E1's in `E1.json` and restated in `E3.json`. FETCHED, a walk over
every JSON under `out/` for a `checks` block with that key true. Eight of the nine already fail
another condition. The ninth is row 1, and it is the one that changes.

The pass is restated as a live reading in eight places across six files, each carrying the same pair
of numbers, 0.9995192509072118 and 0.6777939676688332: `C2.json :: primary.gate` and
`:: survival_verdict`, `C3.json :: controls.panel_A_corpus_as_it_stands.primary` and
`:: verdict.the_one_gate_pass_in_the_wave`, `W2.json :: both_readings.corrected`,
`W3.json :: the_honest_paragraph`, and `docs/WAVE_INTEGRITY_VERDICT.md:338-341`.
`docs/WAVE_CONTROL_VERDICT.md` already qualifies its own section 2 table in section 2b. FETCHED, by
grep for the figure across `out/` and `docs/`.

---

## 3. Why the controls did not catch it

C2 ran the primary and both controls through one function, with one gate, one cost and one book
logic, and says so in its own record: "there is no branch in this module that treats a control
differently from the primary -- all three readings come out of ONE function". FETCHED,
`C2.json :: identical_conditions`.

That is the best available design for the question the controls were built to answer, and it is
exactly why they could not see this defect. The deflation condition is computed per reading,
upstream of any comparison, so the same wrong units were applied to the treatment and to both
controls. **A wrong ruler applied to both sides of a comparison cancels in the comparison and
survives in the level.** Every reading's Phi was inflated by its own factor; the controls still came
out negative and the primary still came out positive, so the contrast between them looked exactly as
it would have under matched units.

The arithmetic shows the control column is identical under both conventions, which is the second
reason nobody looked:

| control | Phi(z) as the gate computes it | Phi(z) matched units | verdict either way |
|---|---|---|---|
| reversed series | 0.0 | 0.0006110423402795776 | fail |
| zero-drift random walk | 0.0 | 0.0037863942931781426 | fail |

FETCHED, `C2.json :: units_finding.controls_phi_z_matched_units`. Both controls failed on net total
return (-0.602439125538313 and -0.7628607841771892), so the deflation condition never decided their
verdict and the two conventions had nothing to disagree about in that column.

The two tests ask different questions, and this is the part worth carrying:

- **The controls ask whether an EDGE exists.** Is this P&L manufactured out of a driftless walk, or
  out of the sample's own drift? `NOT_FALSIFIED` is the answer to that, and it means the two cheapest
  ways to manufacture a pass were tried on this data and neither reproduced this one.
- **The units check asks whether the MEASUREMENT is comparable.** Is the number handed to the
  statistic on the scale the statistic defines?

A clean control result does not validate a statistic computed in the wrong units. The controls vary
the data and hold the measurement fixed; the defect is in the measurement, so no variation of the
data can expose it. The temptation to treat one guard as covering the other is the reason this
survived a full wave of controls that were run correctly and reported honestly: the wave asked
whether the engine could manufacture a pass, got a defensible no, and never asked whether the number
it was defending had been computed in the right units. C2's own words in its `survival_verdict` are
the correct reading: "That is an artefact of the engine, not an edge, and it is independent of what
the controls found."

---

## 4. The honest paragraph

The gate did not fail to find an alpha here. It certified one that does not exist under its own
statistic's units. The only reading the programme passed, on the corpus as it stands, is a
deflated-Sharpe probability of 0.6777939676688332 once the Sharpe and its trial variance are placed
on the period the statistic documents, against a threshold of 0.97. Nothing about the book changed
in that sentence; only the units it was measured in.

So the record now has one fewer pass than it had, and the pass it loses is the one two verdict
documents cite as the only reading that satisfied the gate. The candidate on the repaired corpus
(row 3) fails under every pairing and was already retired on `deflated_sharpe_ge_0.97`. The two
readings whose deflation condition survives matched units, A1 and E1, fail on the information ratio
against buy-and-hold, which no units convention touches. The 14 bots stay WITHHELD.

What this changes in practice: the recorded deflated Sharpe cannot be read as the statistic's output
until its call sites declare a basis, and every bar quoted from the records is on a third scale that
is neither per-session nor annualised, so the structural claims built on those bars (that the moments
set the bar, that the search size does) were made about numbers that cannot be compared with a
Sharpe. The correction also runs the other way for two books: V1's and V2's recorded Phi rises under
matched units and both still fail, so the defect is not a one-directional discount anyone can net out.

---

## 5. State, NOT MEASURED, and the gate

**State of the code at the time of writing, because it moved while this unit worked.** The deflator
module now carries a units contract: `SHARPE_UNITS_PER_PERIOD`, `SHARPE_UNITS_ANNUALISED`,
`sharpe_per_period`, `sharpe_annualised`, `normalise_sharpe_inputs` and
`deflated_sharpe_from_series`, with the default basis per-period passthrough. U1 landed that at
04:07:52 and its test, `tests/test_deflator_units.py` (17 tests, passing against the new module), at
04:08:08. FETCHED, `out/wave_units/U1.json :: the_fix`, file mtimes, and the module's sha256
prefix `5193a0734d8ed858`.

**The call sites are not migrated.** `grep -rn "units=" src/mql5bots/shape/*.py` returns nothing, and
`cross_sectional.py:916-925` still reads `primary["annualized_sharpe"]` with
`sample_length=n_observations`. The deflator's per-period default passes such a call through
unchanged, so the gate still produces 0.9995192509072118 for the row 1 inputs. FETCHED, both greps
and a re-run of this unit's script against the new module, which returned byte-identical readings.

**NOT MEASURED.** A re-run of the affected shape modules to regenerate their records under matched
units: the records under `out/` are immutable against this unit and the regenerating module belongs
to another unit. A matched-units bar for the primary under the annualised-Sharpe-with-T-in-years
pairing: the target is unreachable at these moments and `deflation_bar` returns `None`. Any matched
units reading for a record that does not carry its own skew, raw kurtosis, trial-Sharpe variance and
observation count together. Any fleet bot re-run, any MQL5 compile, any live or paper trading, any
promotion. Each is an absence with a stated cause, not a zero.

**NOT DONE, listed rather than implied.** The call-site migration and the gate change are another
unit's path; this document reports the numbers and does not touch `src/` or `tools/`. The records
that restate the pass are not edited here; they are immutable and are superseded by this document
rather than rewritten. The `Phi(z)` values in section 2 are re-derivations from each record's own
recorded inputs, not fresh measurements of the books.

**Contamination.** Every window in this programme has been read by earlier waves. The protocol is a
discipline (constants frozen before the evaluation), not a claim of uncontaminated out-of-sample data.

**Record currency.** `C1.json` and `C2.json` were both regenerated after `docs/WAVE_CONTROL_VERDICT.md`
was written (mtimes 03:44:01 and 03:32:36 against the document's 03:36:35). Every value quoted here
was re-read from the current files and agrees with that document's tables; the hashes of the versions
read are in this document's header. FETCHED.

**The canonical gate.** `env -u PYTHONPATH /usr/bin/python3 -m pytest` returned **3147 passed,
11 skipped, 1 xfailed, 0 failed in 344.07s** with this document in the tree, run in the background
and read from its output. The brief's 3130 is stale by 17, the difference being tests a sibling
unit landed while this one worked, `tests/test_deflator_units.py` among them. FETCHED.

**Disk.** 2330612 KB available on `/System/Volumes/Data` before this document was written, and
2298208 KB while the canonical suite ran afterwards. FETCHED, `df -k`.

**Reproduce.** The shadow record `out/wave_units/U2.json` carries every input and every computed
value in this document, including the alternative pairings and the two readings outside U1's set.

```bash
# U1's re-measurement, read-only against out/, prints its own JSON
env -u PYTHONPATH PYTHONPATH=src /usr/bin/python3 out/wave_units/remeasure_units.py

# the units test that pins the contract
env -u PYTHONPATH /usr/bin/python3 -m pytest tests/test_deflator_units.py -ra

# the canonical gate
env -u PYTHONPATH /usr/bin/python3 -m pytest
```

**What this document does not say.** It does not say the corpus is clean, and it does not revise any
sibling record. It does not say the rule in row 1 has no edge; it says the gate's pass was computed
in the wrong units and does not survive the right ones. It does not resolve which of the two coherent
pairings the programme should adopt, because the passing reading fails both.

This document was generated by AI agents. All claims should be verified before external use.
