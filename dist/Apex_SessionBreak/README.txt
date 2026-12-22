BUNDLE: Apex_SessionBreak
PRODUCT KIND: Expert Advisor (MetaTrader 5)
LIST PRICE: direct-channel price set at sale time (not published on MQL5 Market)
VERSION: 1.00
MT5 BUILD: 6259
CATEGORY: Direct channel only — NOT submitted to MQL5 Market service

WHAT THIS BUNDLE IS

The direct-channel upload kit for the Apex_SessionBreak Expert Advisor.
It holds the compiled product file, the mandatory preset, the paste-ready
listing text, the changelog and the version record.

FILES

Apex_SessionBreak.ex5   the compiled Expert Advisor. It is the only file
                        uploaded/installed as the product.
Apex_SessionBreak_WAVE_PARAMS.set
                        the pre-registered frozen preset (sha256
                        4201f3bbff623e972ad3ace2dbb8b93484efe008001b77d10d4b3d6408c749e6).
                        MUST be loaded into the Inputs tab BEFORE the EA
                        is attached. Without it, the EA runs its compiled
                        defaults, which are the measured loser.
listing.txt             one labelled block per direct-channel field.
changelog.md            the version record of this build.
version.txt             the version number of the product file.
README.txt              this file.
screenshots/            no compliant screenshot exists (human step; see
                        screenshots/README.txt).
assets/                 logo set placeholder (see screenshots/README.txt).

WHY THIS PRODUCT IS NOT ON MQL5 MARKET

mql5/Apex_SessionBreak.mq5 line 29 carries
    #property link "https://a2zsoc.com"

Rule §IV.10 of the Rules of Using the Market Service forbids third-party
links in #property link. The EA source hash is pinned by
PREREG_session_break_amendment1.json (ea_source_sha256_after =
baabca94…9d8049d6), so removing the link invalidates the pre-registration.
The EA stays as-is and is sold through the direct channel: a2zsoc.com,
the broker channel, and direct buyer arrangement.

See dist/DIRECT_CHANNEL_OFFER.md for full terms.

THE PRESET IS MANDATORY — READ BEFORE INSTALLING

The EA's compiled defaults differ from the frozen vector on 5 of its 6
pre-registered inputs:

| input     | shipped default | frozen | differs? |
|-----------|----------------|--------|----------|
| InpOpenHour      | 8       | 6      | yes      |
| InpSessionHours  | 8       | 16     | yes      |
| InpRangeBars     | 3       | 3      | no       |
| InpAtrMult       | 1.5     | 15.0   | yes      |
| InpHoldBars      | 6       | 480    | yes      |
| InpMirroredTarget| true    | false  | yes      |

Measured on the identical history the research used:

|                         | trades | gross bps | net bps | t (gross) | t (net) |
|-------------------------|--------|-----------|---------|-----------|---------|
| shipped defaults (no preset) | 5,940  | 0.563     | 0.385   | 1.77      | 1.21    |
| preset loaded           | 561    | 27.666    | 27.488  | 3.71      | 3.68    |

Source: out/wave_params/R47_ea_parity.json
(arms.shipped_default_vector.mirrored_target and arms.baseline_no_target).
The difference is -27.103 net bps, direction downward (worse). The vector
is the reason, not the target.

After attaching, five of the six inputs read plausibly and nothing on
screen is red. Load the preset first, then attach.

PERFORMANCE CLAIM: NONE

This Expert Advisor makes no performance claim of any kind.

The researched rule (preset loaded, 561 trades, 27.666 gross bps) does
NOT clear the programme's cost barrier: 44.37 bps of gross edge per round
trip are required (22.185 one-leg), and the rule's edge is below that.
It is not a certified alpha. It fails the programme's deflated-Sharpe
bar (Φ 0.000 at 4,785 cells; Φ 0.4708 at n_eff 14.90).

It is sold as a rule implementation, not as an edge.

VERIFICATION BEFORE INSTALL

    env -u PYTHONPATH /usr/bin/python3 tools/ea_preflight.py

Exit 0 (DEPLOYABLE) confirms:
  - the preset on disk is the pre-registered preset
    (sha256 4201f3bb…c749e6),
  - it carries all six frozen inputs at their frozen values,
  - the EA source is the source the pre-registration pins
    (sha256 baabca94…9d8049d6).

The record is out/wave_params/R64_ea_preflight.json.

The preflight certifies files, not a running terminal. It cannot see
whether the .set was actually loaded in MT5. The control that would
catch that (an OnInit guard inside the EA) is not in this source,
because editing the EA would invalidate the pre-registration hash.

INSTALL

Strategy Tester:
  1. Open the Inputs tab → Load → select
     Apex_SessionBreak_WAVE_PARAMS.set
  2. Confirm the six frozen inputs read:
     InpOpenHour 6, InpSessionHours 16, InpRangeBars 3,
     InpAtrMult 15.0, InpHoldBars 480, InpMirroredTarget false
  3. Then attach Apex_SessionBreak.

Live / demo chart:
  1. Drag Apex_SessionBreak onto the chart.
  2. In the Inputs tab press Load, select the same .set.
  3. Click OK.

Do NOT attach first and correct the inputs afterwards: every OnTick
before the correction runs the shipped defaults (the measured loser).

SCREENSHOTS

STATUS: BLOCKED — no compliant screenshot of this product exists.

The programme's demo renders show a withheld bot's recorded backtest
trade with positive currency figures — that is the WRONG SUBJECT for
this listing and a rule §IV.3 exposure ("present trading strategy
backtest results as real trading results", "hint at profits through
the Product name, logo, screenshots or description"). They must not
be uploaded.

A compliant capture is a human step on a real desktop. MetaTrader 5
runs under Wine on the authoring host and launching the terminal
crashes the Wine server, so the EA cannot be attached to a chart and
captured here. The capture is not faked and not substituted.

WHAT THIS PRODUCT DOES NOT CLAIM

- NO PERFORMANCE CLAIM. No return, no profit factor, no win rate as a
  claim, no drawdown improvement, no edge. It is not a signal and not
  a strategy that is sold as profitable. It does not predict price.
- NO MODERATION CLAIM. Only the marketplace operator can pass
  moderation. This bundle is a self-check, not a pass.
- NO COMMERCIAL CLAIM. No revenue, customer, retention,
  cost-of-acquisition or unit-economics figure is claimed. There are
  none to claim.
- NO LATENCY CLAIM. No latency figure is claimed, because none was
  measured.
- NO COMPARISON CLAIM. No comparison with another seller's product is
  claimed; we have not run their code.
- NO MQL5 MARKET CLAIM. This product is not submitted to, and cannot
  be submitted to, the MQL5 Market service (see WHY NOT ON MQL5
  MARKET above).

THE PRODUCT IS AN EXPERT ADVISOR THAT TRADES

Unlike the read-only panels (Panel_Risk, Panel_Journal, Panel_News,
Panel_Enforcement), Apex_SessionBreak opens and manages positions
according to its inputs. It is not read-only. It has an order path.
Buyers must load the mandatory preset before attaching; otherwise the
EA trades the measured loser (5,940 trades, 0.385 net bps, t 1.77).
