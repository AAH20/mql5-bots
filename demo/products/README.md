# Product demo GIFs (unit G1, WAVE_DEMO)

One GIF per product. Every value on every frame is a **return value of the shipped code**, not a
string typed into a template. Regenerate the whole set with one command:

```
python3 tools/render_product_demo.py
```

That command re-imports the real formatters, re-renders every frame, re-verifies every intermediate
PNG (exact size, opaque background corner pixel), assembles each GIF with
`magick -delay 1000 -loop 0 -dispose background`, re-reads the assembled GIF's canvas size, frame
count and corner pixel, and rewrites `out/wave_demo/G1.json`. Nothing here is hand-maintained, so
nothing here can drift from the product.

## What each GIF shows

| gif | product | frames |
|---|---|---|
| `panel_risk/panel_risk.gif` | `Panel_Risk` | measured account · risk 0% (a measured `0.00` beside `NOT MEASURED`) · nothing to measure · a losing account (`LOSS -123.45`) · live-chart capture |
| `panel_journal/panel_journal.gif` | `Panel_Journal` | Performance over 5 closed trades · the same page over an empty book · Distribution over a book with no winners · Timing over a book nobody timed · live-chart capture |
| `panel_news/panel_news.gif` | `Panel_News` | blackout window OPEN · the window CLEAR · the calendar unreadable (`NOT MEASURED`, never an invented CLEAR) · blocked with an unknown lift time · live-chart capture |
| `panel_enforcement/panel_enforcement.gif` | `Panel_Enforcement` | what the guard refused · the rules that fired · the gate's own reason strings · the counters the session did not move · the record identity and the honest boundary · live-chart capture |
| `system/system.gif` | The System | the operator console · the long-horizon verdict · the chassis and the gate refusing · one governed run through the chassis · the verification instrument · `Panel_Core` capture |

## The two shapes that carry the claim

**The contrast.** A measured value beside the *same* value `NOT MEASURED`. A GIF of one static table
says nothing a screenshot would not; the pair is what makes the absence legible. `NOT MEASURED` is
drawn in a warning tone so it reads as a deliberate state, and a genuinely measured zero keeps the
normal colour at `0.00` — `Panel_Risk` frame 2 and `Panel_Journal` frame 3 put both on screen at
once.

**The unflattering state.** The gate refusing an order (698 refusals, and the broker refusing a
forged receipt), the empty book, the news window reading `CLEAR` with nothing to report, a row
honestly `NOT MEASURED`, and the verification instrument returning `loses-to-alternative`.

## Provenance, on every frame

Each frame's own footer says what it is:

* `RENDERED FROM SHIPPED CODE` — drawn by this tool from the formatters' return values, with the
  exact call expression printed underneath.
* `SCREEN CAPTURE` — the real MT5 terminal pixels produced by unit T1
  (`dist/*/assets/screenshot_1.png`, 1286x562, recorded in `out/wave_ship/T1.json`). Used unchanged;
  a rendered frame is never passed off as a capture.

## Where the values come from

`out/wave_demo/G1.json` carries, per product and per frame: the frame's title and state, its
provenance, the code paths behind it, the exact call expression, every displayed line, and every
`(row, value)` pair **parsed back out of the rendered text** rather than retyped. If a shipped
formatter changes a number, the frame and the record change together.

## No claim

No performance claim is made anywhere in these artifacts, and none is implied. The long-horizon
frame reports all 14 bots WITHHELD; the verification-instrument frame reports a bot that is NOT
CERTIFIED. These GIFs document a measured state; they do not sell.
