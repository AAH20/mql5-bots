# Launch Strategy — Book-Grounded, Market-Correlated

**Inputs:** the two MetaQuotes books (`~/knowledge/mql5-books/`, cited by page), live MQL5 Market
listings fetched 2026-10-13, and our own measured results (`docs/FLEET_REAL_DATA.md`).

---

## 1. The thesis: sell into the gap the book itself names

The Neural Networks book builds an EA template around a trained model — and then says plainly
(`nn` p654):

> "the Expert Advisor **completely lacks a money management block**. For simplicity, we use a fixed Lot."

The MQL5 book's own EA chapter devotes §6.4.7 (p1178–1189) to `OrderCalcMargin` — margin, risk per
order, "how much to increase the risk to get to the minimum".

**That gap is our product.** The books teach model-building and order mechanics; neither ships a
complete, tested money-management layer. Our `risk_governor` is exactly that layer, and it has the one
thing no competitor's copy has: **266 trades over 10 years with 0 risk-limit breaches.**

**Positioning statement:** *the money-management and audit layer for MQL5 EAs* — sold as a
**utility**, to the people building the EAs the books teach. That is a defensible, book-anchored,
evidence-backed niche, and it is not the gold-scalper knife fight.

---

## 2. Three pillars, each anchored

### Pillar A — The Panel (highest value, book gives the recipe)
Every top-reviewed utility is an **on-chart panel**: Forex Trade Manager (4.98, **686 reviews**, $99),
Trade Assistant (4.43, **216**, $100), All In One Trade Management Panel ($199.89).

The MQL5 book §7.1.10 (p1616) is a **panel tutorial**: buttons that "stick" pressed, `OnChartEvent` for
clicks, `OBJ_BITMAP_LABEL`, and resources suffixed with `ChartID` "to run the editor in parallel on
several charts". §5.8 (p925) covers `OBJ_BUTTON` and screen-bound objects.

**Build:** a panel over `risk_governor` + `audit_trail` + `news_guard`. Position, size, stop, and a
live audit trail — the three things the panel competitors charge $99–$199 for, backed by our
zero-breach record. **This is the single highest-leverage artifact.**

### Pillar B — Risk & Audit as a sellable library (evidence already in hand)
266 trades / 10 years / **0 breaches** / corrected Sharpe **0.7677**. §6.4.7's `OrderCalcMargin` is the
book-legal API for the sizing maths. Sellable to EA developers as a drop-in include (`.mqh`).

### Pillar C — News (proven, *high-priced* category)
News Trade EA MT5 is **$347 with 272 reviews** — the highest-priced utility in the category.
Note the inversion: **theirs trades the news; ours blocks around it.** Blocking is the safer,
more honest product but the harder sell. Worth entering *after* Pillar A, positioned as the
defensive counterpart, not the aggressive one.

---

## 3. What the books just proved about `quote_ladder` — and the opportunity

MQL5 book §6.2.1 (p1136), verbatim:

> "In contrast, the Depth of Market is **only broadcast online and is not available in the tester**. A
> broker does not have an archive of Depth of Market data on the server. **To emulate the behavior of
> the order book in the tester, you should collect the Depth of Market history online** and then read it
> from the MQL program running in the tester. **You can find ready-made products in the MQL5 Market.**"

Three consequences:

1. **`quote_ladder` is not testable on our FRED data — but it IS testable in MT5's tester.**
Measured: it filled **529 trades on US500 Daily 2024–2025** (Model=1, unit H1), which refutes the
earlier "untestable in the tester, full stop" reading. My flat-bar finding was correct for
close-only FRED data, and the book's point survives in a narrower form: the tester has **no DOM
history**, and on **EURUSD the ladder's quoted spread is 5,867 bps of price**, so the touch test
never fires and the book is empty there. It must never be listed as a strategy.
2. **The correct fix is `MarketBookAdd` / `OnBookEvent` / `MarketBookGet`** (p1136), with the
 subscription-counter discipline the book spells out — matching `MarketBookAdd` and
 `MarketBookRelease` calls so events stop when the program unloads.
3. **A market exists for exactly what we lack.** The book points at DOM-history collectors as
 off-the-shelf products. A DOM **recorder** — subscribe, persist to file, replay into the tester —
 is a legitimate utility we could build *and* the thing that would make `quote_ladder` testable.
 That is a product hiding inside our own blocker.

---

## 4. What the books say about testing — and it validates our process

`nn` p654 on the strategy tester:

> "The built-in **forward testing** feature helps eliminate 'over-optimization' or parameter fitting...
> If the trading robot efficiency is equally high in both segments, it means that the trading system has
> the best parameters and parameter fitting is practically eliminated."

That is precisely our `walk_forward(3 folds, 70/30)`. Our `audit_trail`/`risk_governor` returned
**+4.25% / +3.97% / +3.70%** out-of-sample — consistent across all three folds, which is the exact
signature the book describes as "practically eliminated" fitting. **We can cite the book to defend our
own methodology.**

The same page also warns the template "is **not intended for use on real accounts**" and that EAs
should be "validate[d] across various modes in the strategy tester **and on demo accounts**". Honest
marketing follows the source: demo-first, forward-tested, no live-signal claims.

---

## 5. Correlation with the market leaders

| dimension | market leaders | us | verdict |
|---|---|---|---|
| Product shape | on-chart panel | libraries | **must close** (Pillar A) |
| Price | $99–$347 (utilities) | unset | launch $30–$49 |
| Proof | live signals, 100s of reviews | none | **cannot close now** |
| Category | 660 utilities | 6 bots, mostly tools | correct category |
| Instrument | gold (4 of top 5 EAs) | instrument-agnostic | neutral |
| Review count | 686 / 272 / 216 | 0 | **the real gap** |

**The honest read:** we cannot win on track record, so we must win on **category, specificity and
evidence quality**. A utility that provably never breached its limits in 10 years is a *different kind
of claim* from "8% monthly" — and it is one we can substantiate. That is the only lane open to us.

---

## 6. Launch sequence

**Phase 1 (now → 2 weeks) — make one product real.**
1. Build the **panel** (Pillar A) per §7.1.10 / §5.8. TDD the event handling; a panel that
 mis-handles `OnChartEvent` is worse than no panel.
2. Wire `risk_governor` sizing through `OrderCalcMargin` (§6.4.7) so the maths is broker-correct,
 not our approximation.
3. Ship with the audit trail visible on-chart — the *evidence* is the product.

**Phase 2 — publish to `Utilities` at $30–$49.**
Cheapest credible entry, below every comparator. Lead with: *"266 trades, 10 years, 0 risk-limit
breaches."* That claim is measured and defensible.

**Phase 3 — build the DOM recorder.**
It converts our own blocker into a product, and it is the prerequisite for ever validating
`quote_ladder`.

**Phase 4 — reconsider signals.** Only after an MT5 tester pass and a demo track record exist.

---

## 7. What we must never claim

- **No performance comparison to a named competitor** — we have not run their code.
- **`onnx_bridge` is an untrained placeholder.** Never "AI", never its +56.71% (one trade).
- **`quote_ladder` is not a strategy** — but it **IS testable in MT5's tester**: measured, 529
  trades on US500 Daily 2024–2025 (Model=1, unit H1). What it cannot be tested against is **DOM
  history**, which does not exist for it (§6.2.1); and on **EURUSD the quoted spread is 5,867 bps
  of price**, so the touch test never fires and the book is empty.
- **No live signal, no revenue, no customers, no AUM.**
- **No latency claim.** The book is explicit that DOM is broadcast-only and retail execution has no
 queue position.
- **Sharpe must always carry its annualisation** (252 for daily — the 4.9× defect is fixed and the
 fix is tested).

---

## 8. The one-line answer

**Stop trying to sell signals into a market where the leaders own the track record. Sell the
money-management and audit layer the books teach people to build but never finish — as an on-chart
panel, at the entry price, backed by ten years and zero breaches.**
