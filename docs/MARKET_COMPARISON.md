# Fleet vs. the MT5 Market — a grounded comparison

**Sources:** live MQL5 Market listing pages, fetched 2026-10-13
(`/en/market/mt5/utility`, `/en/market/mt5/expert`, products 23415, 79511).
Catalog sizes from a market survey: MT5 **858 EAs, 1,716 indicators, 14 libraries, 660 utilities**.

---

## 1. What actually sells at the top

### Utilities — the category our risk/execution bots belong in

| product | author | rating (reviews) | price |
|---|---|---|---|
| Forex Trade Manager MT5 | InvestSoft | **4.98 (686)** | $99 |
| Trade Assistant MT5 | Evgeniy Kravchenko | 4.43 (216) | $100 |
| News Trade EA MT5 | Konstantin Kulikov | 4.55 (272) | **$347** |
| Local Trade Copier EA MT5 | Juvenille Emperor | 4.94 (149) | $50 |
| Telegram→MT5 MultiChannel Copier | Sergio Marquez Uroz | 4.63 (19) | $129.99 |
| All In One Trade Management Panel | Kassim A. Banko | — | $199.89 |
| Stratiora Signal Engine MT5 | Duc Hoan Nguyen | — | $199 |

### Experts — the category our signal bots would sit in

| product | author | rating (reviews) | price |
|---|---|---|---|
| Quantum Titan MT5 | Bogdan Ion Puscasu | 4.72 (43) | $1,299.99 |
| Gold Reaper MT5 | Profalgo Limited | 4.49 (109) | $949 |
| My AI Gold | Vitalii Kosov | 5 (7) | $799.95 |
| Quantum Queen X MT5 | Bogdan Ion Puscasu | 4.26 (74) | $1,199.99 |
| MoonDog EA | James V. A. Bianchini | 4.36 (42) | $299 |

**Read the review counts, not the ratings.** 686 reviews at $99 is a *product*; 7 reviews
at $799.95 is a *launch*. Review count is the only public proxy for units sold.

---

## 2. Bot-by-bot: where we stand

| our bot | market comparator | their price | our honest status |
|---|---|---|---|
| `risk_governor` | Trade Assistant MT5 ($100, 216 rev) | $100 | **Feature-comparable** — risk-per-trade sizing, stop enforcement, trailing. Ours is a library; theirs is a GUI panel. **They have a panel; we don't.** |
| `execution_almgren_chriss` | (no direct comparator) | — | Genuinely differentiated — Almgren-Chriss scheduling is institutional. **But 1 trade on real data.** |
| `news_guard` | **News Trade EA MT5 ($347, 272 rev)** | $347 | **Proven category, high price.** Ours *blocks* around news; theirs *trades* it. Blocking is the safer product but the harder sell. |
| `audit_trail` | Trade Journal & Dashboard | ~$50–100 | **Feature-comparable** — hash-chain audit, performance metrics. Theirs is an on-chart panel. |
| `onnx_bridge` | My AI Gold ($799.95) | $799.95 | **NOT comparable.** Theirs is trained; ours is a **deterministic untrained placeholder**. Selling this as AI would be fraud. |
| `quote_ladder` | (no comparator — correctly) | — | **Measured loser** (−20.02% fixture) and **0 trades on real daily data**. Must not be listed as a strategy. |

---

## 3. The gap, stated plainly

**1. We have zero reviews, zero customers, zero units sold.** Every product above has a
track record. We have none. Any comparison is structural, not commercial.

**2. They ship GUI panels; we ship libraries.** Trade Assistant and Forex Trade Manager
are *on-chart panels* a discretionary trader clicks. Our components are engine parts.
**A panel wrapper is the single highest-value thing we could build** — it converts an
invisible library into a $99–$199 product in the category with the most reviews.

**3. They publish live signals.** Gold Reaper, Quantum Titan and MoonDog all link live
signal accounts. MQL5 Market buyers treat a live signal as the proof. **We have no live
signal and cannot produce one without a funded account.**

**4. Their prices are set by scarcity.** "FINAL 6 COPIES", "1,000 lifetime licenses" —
manufactured scarcity is the standard MQL5 playbook. Ours would be launched at $30–$49
with no track record, which is the correct and honest entry point.

**5. The top EAs are all GOLD scalpers.** Quantum, Gold Reaper, MoonDog, My AI Gold —
four of five trade XAUUSD. **Our fleet trades none of this.** The breakout child we test
is instrument-agnostic and untuned for gold.

---

## 4. What this means for the launch

**Do not launch the signal bots.** `onnx_bridge` is untrained, `quote_ladder` is a
measured loser, and the shared breakout child has no live signal. Listing them as
strategies would put us in the $299–$1,999 tier competing on track record — the one
axis where we have nothing.

**Launch the utilities, where the evidence supports us.** `risk_governor` and
`audit_trail` are the two bots with real, verified behaviour:
- **266 trades over 10 years, 0 risk breaches** (this is the headline — a risk tool that
 never breached its own limits is exactly what the product claims)
- corrected Sharpe **0.7677** (was overstated at 3.7610 by the annualisation defect)
- +23.73% over the span, maxDD 6.66%, PF 1.47

At $30–$49 in the `Utilities` category, priced below Trade Assistant ($100) and News
Trade EA ($347), the honest pitch is *"a risk governor that provably never breached its
limits across ten years"* — a claim we can actually defend.

**Highest-leverage build:** a thin on-chart **panel** over `risk_governor` +
`audit_trail` + `news_guard`. That is the shape of every top-reviewed utility, and it is
the only path from "library" to "$99 product" that our evidence supports today.

---

## 5. Numbers we may and may not use

**May use (measured, this host):** 266 trades; 0 breaches; +23.73%; maxDD 6.66%;
PF 1.4721; Sharpe 0.7677 (daily, 252 annualisation); 2,514 real bars; 10.0 years.

**May NOT use:** any comparison to a named competitor's *performance* (we have not run
their code); "institutional-grade"; "AI-driven"; any latency claim; any revenue,
customer or AUM figure; `onnx_bridge`'s +56.71% (one trade, untrained model);
`quote_ladder`'s fixture loss presented as a strategy result.
