DIRECT CHANNEL OFFER — products sold outside the MQL5 Market service
=====================================================================

Two products in this programme cannot be submitted to the MQL5 Market
service, for different reasons. Both are sold instead through the direct
channel: a2zsoc.com, the broker channel, and direct buyer arrangement.

--------------------------------------------------------------------------
PRODUCT 1: Apex_SessionBreak (Expert Advisor, MT5)
--------------------------------------------------------------------------

Why not MQL5 Market:
  mql5/Apex_SessionBreak.mq5 line 29 carries
    #property link "https://a2zsoc.com"
  Rule §IV.10 of the Rules of Using the Market Service forbids third-party
  links in #property link. The EA source hash is pinned by
  PREREG_session_break_amendment1.json
  (ea_source_sha256_after = baabca94…9d8049d6), so removing the link
  invalidates the pre-registration. The EA stays as-is and is sold direct.

What it is:
  A clock-gated opening-range breakout Expert Advisor for MetaTrader 5.
  Opens at the session open hour, gates on the session breakout range, and
  exits on stop, time stop, or end of test.

The preset is MANDATORY:
  The EA's compiled defaults are the MEASURED LOSER: 5,940 trades,
  0.385 net bps, t 1.77 (out/wave_params/R47_ea_parity.json,
  shipped_default_vector.mirrored_target).
  The pre-registered frozen vector earns 561 trades, 27.666 gross bps,
  t 3.71 (R47, arms.baseline_no_target) — but still does NOT clear the
  programme's cost barrier (44.37 bps gross edge per round trip required
  per round trip; the venue's actual quoted spread is 0.089–0.7145 bps,
  so cost is not the binding constraint — the rule simply does not have
  enough edge to certify).

  The preset file mql5/Apex_SessionBreak_WAVE_PARAMS.set
  (sha256 4201f3bb…c749e6) MUST be loaded into the Inputs tab BEFORE the
  EA is attached. Without it, the EA trades the measured loser.

Performance claim: NONE.
  The listing makes no performance claim. The researched rule is not a
  certified alpha. It fails the programme's own deflated-Sharpe bar
  (Φ 0.000 at 4,785 cells; Φ 0.4708 at n_eff 14.90). It is sold as a
  rule implementation, not as an edge.

Verification before sale:
  env -u PYTHONPATH /usr/bin/python3 tools/ea_preflight.py
  Exit 0 (DEPLOYABLE) confirms: preset sha256 matches pre-registration,
  EA source sha256 matches pre-registration, all six frozen inputs are
  present in the preset at their frozen values.

Install:
  See mql5/INSTALL_Apex_SessionBreak.md — load the .set first, then
  attach the EA. Never attach first and correct inputs afterwards.

Price: direct-channel price set at sale time (not published on MQL5
  Market; no 20% Market commission applies).

--------------------------------------------------------------------------
PRODUCT 2: System_A_B (governance chassis + operator console + verification report)
--------------------------------------------------------------------------

Why not MQL5 Market:
  The product payload is Python (governance chassis, operator console,
  verification report) plus an MQL5 include header and an uncompiled
  MQL5 panel source file. Rule I.1 limits the Market service to programs
  written in MQL5/MQL4. Rule IV.1 requires a compiled EX5/EX4 file.
  No compiled EX5 or EX4 exists for the product itself. It cannot be
  submitted as assembled.

What it is:
  1. The governance chassis — a single gate that decides what reaches the
     broker; every verdict and refusal in one SHA-256 hash-chained log;
     portfolio-level caps (position count, correlation, total open risk,
     per-strategy drawdown budget, latched kill-switch).
  2. The operator console — four read-only on-chart panels (shell, trade
     journal, economic-calendar blackout, six-row risk read-out).
  3. The verification report — one command, any bot, an honest report
     including when the answer is no.

Delivery shape:
  - src/mql5bots/system/chassis.py      (Python)
  - src/mql5bots/system/console.py      (Python)
  - tools/verification_report.py        (Python)
  - mql5/include/RiskGovernance.mqh     (MQL5 include header, source only)
  - mql5/panel/RiskGovernancePanel.mq5  (MQL5 panel source, uncompiled)
  - Panel_Core.ex5, Panel_Journal.ex5, Panel_News.ex5, Panel_Risk.ex5
    (compiled console panel tabs; Panel_Core is bundled, not sold alone)

Price: 39 USD, direct channel.

Performance claim: NONE.
  It is a developer tool, not a signal, not an EA, not a strategy. It
  makes no performance claim for itself or for any strategy it governs.

--------------------------------------------------------------------------
DIRECT CHANNEL TERMS (apply to both products)
--------------------------------------------------------------------------

- Sale via a2zsoc.com or the broker channel; buyer arranges payment
  directly with Apex Growth Systems LLC (Arizona, ACC 25121151;
  EIN 61-2391219; contact aah@a2zsoc.com).
- No 20% MQL5 Market commission; seller receives the full price.
- Delivered as a download bundle (EX5 for the EA, Python + MQL5 sources
  for System_A_B), not through the Market installer.
- Buyer installs the .ex5 into MQL5\\Experts manually (or the Market
  installs it if the EA is ever re-submitted without the #property link
  and with a new pre-registration amendment).
- The .set preset for Apex_SessionBreak is included in the bundle and
  must be loaded before attaching (mandatory).
- No performance claim, no moderation claim, no commercial claim
  (no revenue/customer figures exist), no latency claim, no comparison
  claim.
- Every number the buyer can verify is backed by a re-runnable command
  in out/wave_params/.

--------------------------------------------------------------------------
ROAD TO MQL5 MARKET (if ever pursued)
--------------------------------------------------------------------------

Apex_SessionBreak:
  1. Remove #property link from mql5/Apex_SessionBreak.mq5.
  2. Record the new EA source sha256.
  3. File a pre-registration amendment (new ea_source_sha256_after,
     new preset sha256 if the .set changes).
  4. Produce a compliant screenshot (human step on real desktop).
  5. Submit to MQL5 Market with no performance claim.

System_A_B:
  1. Compile the MQL5 include header and panel shape to EX5, or wrap the
     Python tools in a compiled MQL5 front-end.
  2. Produce compliant screenshots.
  3. Submit to MQL5 Market (category: Libraries) with no performance claim.

Both compiles and captures are human steps, not faked here.
