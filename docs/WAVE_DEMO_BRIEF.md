# WAVE_DEMO — a GIF demo for every product and every bot, carrying the REAL results

## The two honesty rules that govern this wave

**1. The results are losses, and the demo says so.** The 14 bots are measured losers over the longest horizon the data supports. A demo GIF that shows a winning equity curve would be the single most damaging artifact this programme could produce — it would be the fabricated benchmark, rendered as video. **The demos show the measured numbers.** The skill is explicit that a demo showing only the good path is *weaker* evidence, not stronger.

**2. Label rendered vs captured.** From `screenshots-to-gif-demo`: *"Say on the image what it is. If it is a rendered layout rather than a screen capture, label it in the frame's own footer."* Every frame carries its provenance in the footer. The panel captures **are** real screen pixels (unit T1) and may say so; a rendered frame must say `RENDERED FROM SHIPPED CODE`.

## The measured facts

| thing | state |
|---|---|
| per-year MT5 reports | **168**, 51 MB, **UTF-16LE** — a plain `grep` returns nothing on them (false negative) |
| per-deal table inside a report | **EXISTS** — 763 datetime stamps in one file |
| `Take Profit` / `Stop Loss` as labels | **ABSENT** — so a "trailing take-profit" series is NOT extractable |
| toolchain | `magick` ✓, `ffmpeg` ✓, **Pillow 12.3.0** ✓, Chrome ✓ |

## Terminology — stated, not assumed

**"TTPs" is read here as the TRADE-LEVEL RECORD**: each deal with its time, symbol, volume, price and result, aggregated into the tactics the bot actually executed. This is the defensible reading because `Take Profit` and `Stop Loss` do not appear as labels in the reports. If the intent was *trailing take-profit*, that data does not exist in this corpus and the unit must say so rather than synthesise it.

## Units

| id | deliverable |
|---|---|
| **G1** | **A demo GIF per PRODUCT** — `Panel_Risk`, `Panel_Journal`, `Panel_News`, `Panel_Enforcement`, and the System. Rendered from the **shipped code**, never a hand-typed value: a generator imports the real panel/console formatters and interpolates their output. Two frames per concept — the **contrast** (a measured value beside the same value `NOT MEASURED`) is the useful shape. Colour the honest state (give `NOT MEASURED` its own warning tone so it reads as deliberate, not as a bug). Include the unflattering state: the gate refusing, the empty book, the blackout `CLEAR`. |
| **G2** | **A demo GIF per BOT** — the 6 FX bots and the 8 DCC signals, showing the **real** results: per-year net, worst MaxDD, positive-year ratio, the trade-level detail from the reports, and the verdict. `Apex_QuoteLadder` must render `NOT MEASURED` with **0 trades in 28 years** — an empty book is not a P&L of zero. `Apex_FadeExtreme` must show **−14,235.04 over 28 years, 5/28 positive** — the bot once called closest to launchable. The DCC 8 carry the **PRICE-ONLY** label and the negative information ratio. |
| **G3** | **Verdict + index** — every GIF, what it shows, and the provenance of each frame. |

## Iron rules

- **Every displayed value is computed from the shipped code or read from the records.** A hardcoded string proves nothing. The demo must be regenerable by one command — that is the evidence.
- **Render at 2x** so text survives scaling in a listing.
- **No `0.00` for an absent measurement.** `None` = `NOT MEASURED`, coloured distinctly.
- **No performance claim, no superlative.** These demos document a measured state; they do not sell.
- **No fabricated trade.** If the trade-level detail cannot be extracted for a bot, say so — do not invent deals.
- **Assemble with `magick -delay -loop 0 -dispose background`**, not ffmpeg's palette chain (it emits a transparent GIF with wrong canvas size even when the inputs are correct).
- **Verify the pixels**: read a corner pixel of a frame (`magick f.png -format '%[pixel:p{5,5}]' info:`) and check the size. If the PNGs are right and the GIF is not, the fault is assembly.
- **Never render via SVG** — ImageMagick's MSVG fallback silently drops `width="100%"` rects and the background disappears.
- Canonical gate: `env -u PYTHONPATH /usr/bin/python3 -m pytest`. Background any full-suite run.
- **Record path MANDATORY:** `out/wave_demo/<ID>.json`.

## Owned paths

- G1: `demo/products/**`, `tools/render_product_demo.py`, `out/wave_demo/G1.json`
- G2: `demo/bots/**`, `tools/render_bot_demo.py`, `out/wave_demo/G2.json`
- G3: `docs/WAVE_DEMO_VERDICT.md`, `out/wave_demo/G3.json`
