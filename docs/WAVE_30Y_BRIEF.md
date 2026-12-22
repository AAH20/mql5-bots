# WAVE_30Y — extending the horizon, and the honest limit on "30 years"

## The constraint, measured first

**"30 years for all 14 bots" is not achievable, and the reason is data, not effort.**

| the bot | what it requires | what exists | max horizon |
|---|---|---|---|
| **6 FX bots** (MQL5) | broker M1/tick history for EURUSD/XAUUSD | the tester's own log: **`EURUSD: history data begins from 2017.05.22`** | **~9 years (2017–2026)** |
| **8 DCC signals** (Python) | equity prices **+ SEC filings** (Form 4 / 13F) | prices **1970-01-02 → 2026-10-12** ✓; filings only **50 Form 4 / 8 13F** (2013+) | **30+ years price-only**, 13 years with filings |

Two hard facts to carry into every unit:

1. **The FX fleet cannot be run over 30 years.** The broker's history starts **2017-05-22**, and EURUSD as a currency pair only began in 1999. Asking the tester for 1994 returns nothing — a `NO REPORT` year is **absence of data, not a losing year**, and must never be averaged or compared.
2. **The DCC can go back 30 years only if it drops its filing inputs.** The phase signals consume 13F/Form 4 holdings; those do not exist before 2013. A pre-2013 run is therefore a **declared VARIANT — "price-only" — not the same strategy**, and must be labelled as such everywhere it is reported.

**No unit may present a price-only run as the filing-driven signal.** That is the whole risk of this wave.

## What this wave actually does

| id | deliverable |
|---|---|
| **Y1** | **FX: extend to the full available history.** Re-run the 6 bots over **2017-01-01 → 2026-10-12** (the tester's real span, 9 years, not 6). Per-year net, PF, **MaxDD absolute and relative**, trades. This is a genuine +50% horizon extension and it is the only honest way to "use more data" on the FX side. |
| **Y2** | **DCC: the 30-year price-only variant.** Run the 8 clusters over the longest span the **price** data supports (1970→2026 where the file allows, else the longest common window), with the filing-dependent inputs **explicitly disabled and named**. Report net, Sharpe, **MaxDD**, trades, and the buy-and-hold gap. |
| **Y3** | **The horizon verdict.** What the extension changed and what it did not; the per-bot table; and the statement of which horizon each number belongs to. |

## Iron rules

- **A `NO REPORT` year is MISSING, never a loss.** Report it as MISSING; never average it, never compare against it.
- **Label every horizon.** A number from 2017–2026 and a number from 2019–2024 are different measurements; never mix them in one column without saying so.
- **Serialize every tester run** behind `bash ~/knowledge/mt5-install/tester_lock.sh <cmd>`. `Killed: 9` = OOM, not a result.
- **`Model=1` (1-minute OHLC)** is what the fleet uses — say so; do not call it tick data.
- **No performance claim.** These are measured losers until a held-out window says otherwise. A bot is listable only on a **positive held-out result WITH a positive information ratio**, on a feed that does not understate cost.
- **Record path MANDATORY:** `out/wave_30y/<ID>.json`.
- **`/usr/bin/python3`**; suite stays green at **2248 passed / 0 failed**.
- Compile any modified `.mq5` and quote the log's `Result: N errors` line.

## The one thing that would change the answer

If the broker's history is deeper than the log reports, or another symbol carries a longer series, the FX ceiling moves — **check, do not assume**, and report the measured start date rather than the one in this brief.
