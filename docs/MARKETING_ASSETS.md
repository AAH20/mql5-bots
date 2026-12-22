# Marketing assets: what the products do, and the calibration warning

This is source copy for the marketplace listings and the direct-channel offer. It sells the products,
not a result, because there is no result to sell. Every figure below is copied from a record on disk or
from a command that was run, and section 9 lists each figure with its source. A number that is not in
that table does not belong in an asset.

## 1. The panels

Five MQL5 programs that draw on an MT5 chart. All five are read-only. None has an order path.

`Panel_Risk` reports the account's risk: the risk amount, the position size, the exposure, the margin
estimate, the money at the stop, and the live unrealised loss. `Panel_Journal` reports the closed book
across four pages: performance, distribution, streaks and drawdown, timing. `Panel_News` reads the
terminal's economic calendar and shows whether a blackout window is open or clear, when it lifts, and
which currencies are blocked. `Panel_Enforcement` reads a sealed record and draws the refusals, the rule
each refusal names, the gate's own reason string, and the record's identity. `Panel_Core` is the shell
that draws the frame and exposes the registration call the tab modules use.

All four product panels compile clean on this host, 0 errors and 0 warnings: `Panel_Risk` at 14,794
bytes, `Panel_Journal` at 26,780, `Panel_News` at 21,624, `Panel_Core` at 16,276. `Panel_Journal`'s
`.ex5` is not byte-reproducible (four compiles of identical source produced four sizes), so its size is
recorded and no hash is pinned to it.

The panels render an uncomputable value as the literal token `NOT MEASURED`. A value that genuinely
cannot be computed stays unmeasured, and a zero that was actually measured prints as `0.00`. The
distinction is the product. A risk panel with no open position has nothing to size against, and it says
so rather than printing a fabricated `0.00`. An empty journal is an absence of trades, not a win rate of
zero.

## 2. The systems

Four Python artifacts, standard library only, no compiler and no DLL. Nothing here compiles MQL5.

The governance chassis (`src/mql5bots/system/chassis.py`) runs a portfolio of strategies behind one
gate. An order reaches its in-process broker only as a `GateReceipt` the gate minted, the receipt is
tagged with an HMAC-SHA256 over its own fields, and its sequence number is spent on first use. A raw
order, a dict, a forged receipt, a replayed receipt and a tampered receipt are each refused with a
recorded error. Every verdict, approved or blocked, appends to one SHA-256 hash chain. The module holds
exactly one broker call site, asserted over the source.

The console (`src/mql5bots/system/console.py`) is the read-only operator view. It renders the panels'
shapes and reports the long-horizon verdict for the fleet. It has no order path, and that boundary is
asserted by its own `read_only_violations()` check.

The verification instrument (`tools/verification_report.py`) takes a bot definition and prints five
sections in a fixed order: the realised and carried split, the attribution table, the cost model, the
out-of-sample result, and the decisive gate. It runs on a bot it has never seen, because the bot is
data rather than a hard-coded id. It exits 0 only when the decisive gate certifies the bot, and 3
otherwise. A non-zero exit is the feature: the instrument is useful when the answer is that the bot does
not beat its alternative.

The enforcement record tool (`tools/enforcement_record.py`) drives a governed synthetic session through
the chassis and seals the refusals into a hash chain with a top-level commitment over the chain length
and head. One run produced 702 chain entries, 700 gate events, 2 approvals and 698 refusals. Of those
refusals, 404 are the risk enforcement firing and 294 are a strategy declining a setup. The chain head is
`f0774ab9926e8f5b18c83258b573d7d961fe30c37113531547d4837391da9094` and the seal commitment is
`0068c2ef8fa9a40895f2041d601b0f6d0d6ed1267f25b99d847c91b96f3acfca`. A second command, `verify`,
recomputes the chain and the seal from the record's own bytes and cross-checks every rule count against
the gate's own counters. The test suite mutates the record thirteen ways and requires verification to
fail on each.

The four suites ship with the artifacts: 34 tests on the chassis, 24 on the verification instrument, 27
on the enforcement record, 125 across the four.

## 3. The warning: a calibration mistake turns a bot into a loser

This section is the centrepiece, not a footnote.

The same code, with a mis-calibrated cost assumption or a mis-sized position, produces a losing book.
That is not a hedge. It is what the measurements show, and here are the measurements.

**The cost assumption was 4.44 times too optimistic.** The swept cost model charged 5 bps. The measured
mean is 22.185 bps at $1M notional, with a maximum of 77.1 bps. Divide the measured mean by the swept
figure and the ratio is 4.44. Every result measured against the 5 bps assumption was measured against a
cost that is not the cost.

**`Apex_FadeExtreme` is a fair bet minus the spread.** It realised a 37.62% hit rate against a 36.97%
break-even and a 39.71% geometric-fair rate. The gap between what it needed and what it
got is 0.919 pips of spread. The rules are not broken and they are not wrong. They are uncompensated.
There is no edge to remove and the cost is real.

**A take-profit multiplied turnover by 5.59 and the net got worse.** On `Apex_VolExpansion` the 1R
take-profit moved round trips from 85 to 475, a factor of 5.59. Net after cost went from −4,007.78 to
−9,147.78. On the only measure that charges for the churn the change creates, the unmodified bot is the
better of the two.

**A lever that improves raw return while worsening the information ratio is not an improvement.** The
same bot's 2R take-profit lifted the raw realised net from −2,631.67 to +1,521.04 and turned 5 of 6 years
positive. Net of cost it was worse (−5,160.33 against −4,007.78) and its information ratio was worse too
(−1.905 against −1.144). It was not shipped. The shape is the trap: a change that looks like progress on
the headline and is a loss once the cost is charged.

**The out-of-sample odds were against the fleet.** The 8 DCC phase signals (PRICE-ONLY) carry a
probability of backtest overfitting of 0.657 and 0.699, and a minimum backtest length of 33.1 years
against 6.0 years observed.

**And the fleet's reported profit was carried, not earned.** The reported net of −3,278.81 USD decomposes
into +16,405.81 USD of positions the Strategy Tester force-closed at the window boundary, sitting on a
realised loss of −19,684.62 USD. That is a 5.00× carried-to-reported ratio, with 28 of 50 report cells
flagged as having their top winner carried.

Put together: a bot is not made by its rules alone. It is made by its rules and its cost assumption and
its position size, and the last two are easy to get wrong in a way that turns a fair bet into a losing
book. A listing that does not name its cost model leaves that question open.

## 4. What is withheld

All 14 strategy bots are withheld, at any price. Every one is a measured loser, or for the tooling
entries not a signal at all, and nothing here bridges a return for any of them.

The reasons are measured rather than asserted. The fleet's profit is a tester artifact (section 3). The
out-of-sample information ratio is negative on all 8 DCC signals (PRICE-ONLY), between −0.574 and −0.978,
so they lose to simply holding their own basket. The minimum backtest length is 33.1 years against 6.0
observed. And
every fleet backtest ran on a 1-minute-OHLC feed, which understates cost, so the numbers that do exist
are optimistic.

Over the full horizon the tester can serve, `Apex_QuoteLadder` opened 0 trades in all 28 measured years.
Its tester net of 0.00 is an empty book, not a profit and not a loss, and it is reported as
NOT MEASURED. `Apex_GoldTrend` has no data for 1999 to 2003 because gold history begins in 2004, so those
years are MISSING rather than zero.

What launches is the management layer and the verification tools. What is withheld is the signals.

## 5. The demo artifacts

The GIFs under `demo/products/` cover `Panel_Risk`, `Panel_Journal`, `Panel_News`, `Panel_Enforcement`
and the system as a whole. Every value on every frame is a return value of the shipped code, not a string
typed into a template, and each frame's footer states whether it is rendered from shipped code or is a
real screen capture.

The two shapes worth showing are the contrast and the unflattering state. The contrast is a measured
value beside the same value reading `NOT MEASURED`, on the same screen. The unflattering state is the
gate refusing an order, the broker refusing a forged receipt, the empty book, and the verification
instrument returning `loses-to-alternative`.

The rendered position images under `docs/demo/` are drawn from real archived positions in the fleet's own
Strategy Tester reports, including two positions that ran into their own recorded stops. They carry the
label `RENDER FROM MEASURED DATA · NOT A LIVE SESSION CAPTURE` on their face. A live session capture is
blocked on this host because MetaTrader 5 runs under Wine here and launching the terminal crashes the
wine server, so no live chart can be screenshotted. The render stands in for the drawing and says so. It
is weaker evidence than a capture, and it is offered as what it is.

## 6. The DCC run

The 8 DCC phase signals are measured in `~/knowledge/dcc-phase-signals/out/wave_30y/Y2.json`. That record
is labelled PRICE-ONLY, and the label travels with every number taken from it: the variant reads only
daily OHLCV, and no module under `src/dccsignals/` reads Form 4 or 13F.

The record states that no filing input exists before 2020-02-14, so any pre-2020 window is a strictly
weaker, price-only strategy. The filing-driven variant is NOT MEASURED because it does not exist in the
codebase. It is not zero.

The figures quoted from this run elsewhere in this document are the information ratio range, the
probability of backtest overfitting, and the minimum backtest length. Each of them is a price-only
measurement and must never be presented as a filing-driven one.

## 7. Regulatory frameworks

MiFID II RTS 6, DORA, ISO/IEC 42001 and the EU AI Act all name risk controls and record keeping, and the
shape of the enforcement record is relevant to obligations of that kind. The systems are DESIGNED TO
SUPPORT an evidence obligation of that kind.

They are not certified, not achieved and not compliant with any of them, and no regulator or standards
body has assessed them. "Designed to support" is the whole of the claim.

## 8. What this asset does not say

No performance claim, no profit hint and no superlative appears above, and none may be added. Section
IV.3 of the MQL5 Market rules makes an aggressive listing a removal rather than a bold choice.

There is no customer, no subscriber, no testimonial, no case study, no logo, no revenue figure and no
assets under management. None of them exists for anything built here, and none is named. There is no
latency figure either, because none was measured on this host, and a latency figure would describe one
machine rather than a capability.

No competitor is claimed to be beaten. Where a competitor appears in the pricing record it is quoted from
their own published listing figures and labelled as theirs. No competitor's code was run.

## 9. Where every figure comes from

| figure | value | source |
|---|---|---|
| swept cost model | 5 bps | `docs/SYSTEM_PACKAGING_AND_ICP_PLAN.md` §1, §6; `~/knowledge/dcc-phase-signals/out/wave_30y/Y2.json` (`cost_convention.published_flat_bps`) |
| measured mean cost | 22.185 bps at $1M notional, max 77.1 bps | `docs/SYSTEM_PACKAGING_AND_ICP_PLAN.md` §1; `docs/LISTING_COPY.md`; `Y2.json` (`cost_convention.measured_mean_bps`) |
| cost optimism ratio | 4.44× (22.185 ÷ 5) | `docs/SYSTEM_PACKAGING_AND_ICP_PLAN.md` §6; `docs/LISTING_COPY.md` |
| `Apex_FadeExtreme` realised hit rate | 37.62% | `docs/WAVE_FIX3_VERDICT.md` (The decisive finding); `docs/FIX_FadeExtreme_windows.md`; `docs/SYSTEM_C_BRIDGE.md` §3 |
| its break-even hit rate | 36.97% | same three sources |
| its geometric-fair rate | 39.71% | same three sources |
| its implied spread | 0.919 pips | same three sources |
| `Apex_VolExpansion` round trips | 85 → 475 (×5.59) | `docs/FIX3_Apex_VolExpansion.md` §1, §10 |
| its net after cost, baseline vs 1R take-profit | −4,007.78 vs −9,147.78 | `docs/FIX3_Apex_VolExpansion.md` §1 |
| its 2R take-profit, raw net | −2,631.67 → +1,521.04, 5 of 6 years positive | `docs/FIX3_Apex_VolExpansion.md` §3, §4 |
| its 2R take-profit, net after cost | −5,160.33 against −4,007.78 | `docs/FIX3_Apex_VolExpansion.md` §3, §4 |
| its 2R take-profit, information ratio | −1.905 against −1.144 | `docs/FIX3_Apex_VolExpansion.md` §3, §4 |
| probability of backtest overfitting | 0.657 / 0.699 (PRICE-ONLY) | `docs/WITHHELD_AND_WHY.md`; `docs/SYSTEM_PACKAGING_AND_ICP_PLAN.md` §6 |
| minimum backtest length | 33.1 y against 6.0 y observed (PRICE-ONLY) | `docs/WITHHELD_AND_WHY.md`; `docs/SYSTEM_PACKAGING_AND_ICP_PLAN.md` §6 |
| fleet decomposition | carried +16,405.81 on realised −19,684.62, reported −3,278.81, ratio 5.00× | `docs/MQL5_CONCENTRATION_FIX.md`; re-derived by `tools/verification_report.py --fleet` |
| report cells flagged | 28 of 50 | `docs/MQL5_CONCENTRATION_FIX.md` |
| DCC information ratio | −0.574 to −0.978, all 8 (PRICE-ONLY) | `docs/WITHHELD_AND_WHY.md`; `Y2.json` (labelled PRICE-ONLY) |
| panel compile result | 0 errors, 0 warnings | `docs/WITHHELD_AND_WHY.md`; `~/knowledge/mt5-install/compile_mql5.sh` |
| panel sizes | 14,794 / 26,780 / 21,624 / 16,276 bytes | `docs/WITHHELD_AND_WHY.md` |
| enforcement record counts | 702 entries, 700 gate events, 2 approvals, 698 refusals (404 firing, 294 declined) | `tools/enforcement_record.py`; `docs/DIRECT_CHANNEL_OFFER.md` §2.4, §7 |
| chain head | `f0774ab9…da9094` | `tools/enforcement_record.py`; `docs/DIRECT_CHANNEL_OFFER.md` §2.4 |
| seal commitment | `0068c2ef…f3acfca` | `tools/enforcement_record.py`; `docs/DIRECT_CHANNEL_OFFER.md` §2.4 |
| test counts | 34 / 24 / 27 / 125 | `docs/DIRECT_CHANNEL_OFFER.md` §2.1, §7 |
| `Apex_QuoteLadder` over 28 years | 0 trades, NOT MEASURED | `out/wave_30y/Y1.json`; `docs/WAVE_30Y_FX.md` |
| `Apex_GoldTrend` missing years | 1999–2003 MISSING | `out/wave_30y/Y1.json`; `docs/WAVE_30Y_FX.md` |
| entry prices | $49 / $39 / $79 / $59 / $39 | `docs/PRICING_DECISION.md` §4, §8 |
| marketplace commission | flat 20%; $49 nets $39.20, $100 nets $80 | `docs/PRICING_DECISION.md` §3 (rules §VII.4, §IV.13) |
| regulatory posture | designed to support RTS 6, DORA, ISO/IEC 42001, EU AI Act | `docs/DIRECT_CHANNEL_OFFER.md` §5 |
| the 14 bots | withheld at any price | `docs/WITHHELD_AND_WHY.md`; `docs/DIRECT_CHANNEL_OFFER.md` §1.3 |
| demo artifacts | `demo/products/*.gif`, `docs/demo/*.png` | `demo/products/README.md`; `docs/DEMO_ARTIFACT.md`; `docs/DEMO_COMPARISON.md` |
