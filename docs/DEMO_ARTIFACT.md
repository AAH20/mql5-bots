# M5 — The demo artifact: a position drawn from measured levels

**What this is.** A render of **real, archived positions** taken from this fleet's own
Strategy Tester reports: the entry / take-profit / stop-loss levels the bot itself recorded,
the real H1 price path it traded through, a shaded profit zone above entry and a loss zone
below, a **currency figure at every level**, and positions **currently in the red, shown
anyway**.

**What this is NOT.** It is **not a live session capture.** It is a **render from measured
data**, and it is labelled as one on every image and in `out/wave_market/M5.json`
(`"is_a_live_capture": false`, `"kind": "render"`). The top listings' screenshots are live
captures — a running terminal with a position drawn on the chart. **That shape cannot be
produced on this host:** MetaTrader 5 runs under Wine here and launching `terminal64.exe`
crashes `wineserver`, so no live chart can be screenshotted. A capture therefore cannot be
produced, and it must not be faked. What *can* be done — and is done here — is to render the
same drawing from the levels the bots actually recorded, and to say so.

## Why the shape matters more than the medium

The listing screenshots that win show one thing: **legibility of risk**. A live chart with
the position drawn on it, entry / take-profit / stop-loss lines, a shaded profit zone above
entry and a loss zone below, a currency figure at each level — and, the most instructive
detail on the page, **a position currently in the red, shown anyway**. The promise is not a
run of winners; it is that the loss is **bounded and legible** — the stop is visible and so
is the money at the stop. A demo that shows only winners is weaker evidence, not stronger.

This render reproduces that shape from measured data. Every number on every image comes from
a record a stranger can re-open:

| what is drawn | where it comes from |
|---|---|
| entry / take-profit / stop-loss prices, side, lots, entry & exit time, realised P/L | the archived reports `docs/multi_year_fade/Apex_FadeExtreme_<year>.htm`, parsed by the **frozen** parser `mql5bots.respec.fade_extreme.load_all_trades` |
| the price path (H1 bars, wicks + closes) | the terminal's own EURUSD `.hcc` history — the **same feed the Strategy Tester ran on** — decoded by `mql5bots.respec.fade_extreme.load_h1_bars` |
| the currency figure at each level | `direction × (level − entry) × lots × 100000`, the identity the report itself satisfies |
| the "position in the red" mark | a **real H1 bar close** from the feed, sitting between entry and the stop |

Nothing is invented. Nothing is drawn by hand. The tool selects the position by a written
rule, not by eye.

## The artifacts

| file | what it shows |
|---|---|
| `docs/demo/position_render_buy.png` | A real **BUY** position, in the red, drawn on its real H1 chart with all three levels, both zones, and the money at each level. |
| `docs/demo/position_render_sell.png` | A real **SELL** position, in the red (profit zone below entry, loss zone above), same treatment. |
| `docs/demo/levels_and_money_card.png` | The standalone levels-and-money card (the on-chart panel shape) for the buy position. |

The images carry, on their face: the honest label **"RENDER FROM MEASURED DATA · NOT A LIVE
SESSION CAPTURE"**, the provenance of every figure, the note that the live capture is blocked,
and **"NO PERFORMANCE CLAIM."**

## The two positions, in numbers (all measured)

Both are **real stop-outs** — losing positions that ran into their own recorded stop. Each is
the **largest realised loss** among positions on its side that were held at least 8 hours and
whose take-profit and stop were each at least 25 pips from entry (so both zones are legible).
The rule is written down in `tools/demo_render.py::select_trade` and is deterministic: the
render shows the **least flattering** real positions, not the most flattering.

### Buy — `Apex_FadeExtreme`, EURUSD H1, 0.07 lots, opened 2020.03.10 08:00

| level | price | money at the level |
|---|---|---|
| Take profit | 1.14202 | **+$54.81** |
| Entry | 1.13419 | **$0.00** |
| Mark (in the red) — real H1 bar close 21:00 | 1.12998 | **−$29.47** |
| Stop loss | 1.12813 | **−$42.42** |
| Worst measured excursion (lowest real bar low) | 1.12743 | **−$47.32** |

Reward : risk **1.29 : 1** · risk at the stop **0.42%** of the report's $10,000 deposit ·
closed at the stop, realised **−$42.42**. Source: `docs/multi_year_fade/Apex_FadeExtreme_2020.htm`.

### Sell — `Apex_FadeExtreme`, EURUSD H1, 0.08 lots, opened 2022.11.30 22:00

| level | price | money at the level |
|---|---|---|
| Take profit | 1.03529 | **+$48.48** |
| Entry | 1.04135 | **$0.00** |
| Mark (in the red) — real H1 bar close 07:00 | 1.04458 | **−$25.84** |
| Stop loss | 1.04549 | **−$33.12** |
| Worst measured excursion (highest real bar high) | 1.04564 | **−$34.32** |

Reward : risk **1.46 : 1** · risk at the stop **0.33%** of the report's $10,000 deposit ·
closed at the stop, realised **−$33.36**. Source: `docs/multi_year_fade/Apex_FadeExtreme_2022.htm`.

Both images show the position **underwater with its stop still ahead** — that is the "in the
red, shown anyway" state — and annotate where it actually ended.

## The check that the money is real

The per-level currency figure is not a separate model. The identity
`direction × (level − entry) × lots × 100000` reproduces the report's **own Profit field** for
each trade exactly, so the same formula prices any level. The tool asserts this on every
render (`cross_check_gross_matches_report`), and both positions pass (`true` in `M5.json`).

## The evidence boundary

- **RUN HERE:** the frozen report parser, the `.hcc` H1 decoder, the selection rule, the
  money-at-a-level identity and its cross-check against the report's Profit field.
- **READ, NOT RE-RUN:** the archived `.htm` reports and the terminal's `.hcc` history. No
  Strategy Tester grid was started, no EA was re-run, and no `terminal64.exe` was launched.
- **BLOCKED, NOT FAKED:** the live session capture. MT5 under Wine crashes `wineserver` when
  the terminal is launched, so a capture is impossible on this host. The render stands in for
  the drawing, and says so.

## No performance claim

This is **one position** (twice, one per side) drawn to make risk legible. It is **not** a
track record, **not** a backtest curve, **not** an equity curve, and **not** evidence of an
edge. The fleet's 14 bots are **withheld**: four waves measured them and found no edge, a
negative information ratio, on a feed that understates cost. Nothing here changes that, and
nothing here should be read as a claim about it. A render is weaker evidence than a live
capture — a capture is the thing the listing wants, and it is the thing this host cannot
produce — so it is offered as what it is, and labelled as what it is.

## Reproduce

```
/usr/bin/python3 tools/demo_render.py
```

Writes `docs/demo/*.png` and `out/wave_market/M5.json`. Deterministic: same inputs, same
positions, same figures.

## Record

`out/wave_market/M5.json` carries, per position: every level, the money at every level, the
mark and how it was chosen, the measured adverse excursion, the reward:risk, the risk of the
report's deposit, the realised net, the cross-check result, and the **record paths** for the
levels, the price path and the money identity.
