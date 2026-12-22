#!/usr/bin/env python3
"""Build the WAVE_SHIP upload bundles: one self-contained directory per marketplace product.

Run from the repo root:
    env -u PYTHONPATH /usr/bin/python3 dist/_generator/build_ship_bundles.py

Owned by unit S1. Writes dist/<Product>/ for five products and out/wave_ship/S1.json.
Aligned to unit S6's Name and Screenshot fields and its logo set by unit S7 (WAVE_SHIP): the
generator is idempotent and deletes nothing under dist/: it preserves every file it does not
itself generate (unit S7 preserved dist/<Product>/assets/ specifically; unit T3 generalised that
to every file type after a rebuild had deleted the QUICKSTARTs and the screenshots).
listing.txt is structured as one labelled block per marketplace form field, so it can be
pasted field by field with zero editing. ASCII only. No performance claim, no moderation
claim, no invented economics, no net-of-commission figure in any buyer-facing file.
"""

import hashlib
import json
import os
import shutil

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
DIST = os.path.join(REPO, "dist")
OUT = os.path.join(REPO, "out", "wave_ship")
DEMO = os.path.join(REPO, "docs", "demo")
MQL5 = os.path.join(REPO, "mql5")

MT5_BUILD = "6259"
NAME_LIMIT = 50          # published: MetaTrader 5 Help, "How to Become a Seller", Name field
SHORT_MAIN_LIMIT = 255   # NOT published; the most common cap seen on live listings. UNVERIFIED.
SHORT_ALT_LIMIT = 160    # NOT published; a conservative fallback. UNVERIFIED.

SHORT_LIMIT_NOTE = (
    "NOTE - DO NOT PASTE THIS NOTE.\n"
    "Character count of the text above: {n}.\n"
    "The published field limits I could find: MetaTrader 5 Help, How to Become a Seller, documents\n"
    "the Name field (max 50 characters) and the screenshot spec (640 x 480 pixels, up to 12 images,\n"
    "English text). It does NOT publish a short-description character limit, and I could not find one\n"
    "anywhere on mql5.com. Third-party submission drafts circulating on live product pages cite 100,\n"
    "150, 160, 250, 255 and 300, so the limit is UNVERIFIED. If the form caps the field below {n}\n"
    "characters, paste this fallback instead (character count {m}):\n\n{alt}\n"
)

# ------------------------------------------------------------------ listing copy
# Paste-ready plain text. ASCII only. No markdown syntax. No superlative, no guarantee,
# no promise or hint of profits, no competitor figure, no net-of-commission figure, no
# moderation claim, no invented economics.

RISK = dict(
    product="Panel_Risk",
    dirname="Panel_Risk",
    ex5="Panel_Risk.ex5",
    price=49,
    version="1.01",
    name="MT5 Read Only Risk Panel with Live Loss",
    category="Market > MetaTrader 5 > Utilities > Risk management",
    product_category="Auxiliary utility",
    type_field="Expert Advisor",
    category_alt="Panels",
    tags="risk management, position size, risk read-out, money at stop, unrealised loss, MT5 panel",
    prop_desc="Read-only risk panel: risk amount, position size, exposure, margin estimate, money at the stop and the live unrealised loss.",
    short_main=(
        "A read-only MT5 panel that draws six rows over the account's own state: risk amount, "
        "position size, exposure, margin estimate, money at the stop, and the live unrealised result, "
        "named LOSS when it is a loss. A row it cannot compute says NOT MEASURED."
    ),
    short_alt=(
        "Read-only MT5 panel drawing six account rows, including the live unrealised result named LOSS "
        "when it is one. It places no order and sizes nothing."
    ),
    full="""Panel_Risk is a read-only on-chart panel for MetaTrader 5. Attach it to any chart and it draws immediately, with no configuration and nothing to set up. It reads the account's own state and draws six rows over the chart.

The six rows

Risk amount - equity multiplied by the risk percent the user has entered. It is the currency budget that input implies.

Position size - the risk-first lot size, computed as equity multiplied by the risk percent, divided by the stop distance multiplied by the tick value. It is arithmetic on the user's own input, not a pending order.

Exposure - the summed notional of the open positions.

Margin estimate - the sum of OrderCalcMargin over the open positions, read from the terminal's own margin model.

Money at stop - the currency result if every open position's own stop is hit. It is a loss by construction.

Unrealised P/L - the live result, named LOSS when it is one.

Look first at the Unrealised P/L row. It names the losing state, for example: Unrealised P/L: LOSS -123.45. The loss is not hidden behind a bare negative that a reader has to interpret, and it is coloured as a loss.

The NOT MEASURED contract

A row the panel cannot compute renders the literal text NOT MEASURED. It is never a fabricated 0.00 that a reader would take for a measurement. A genuinely measured zero still renders 0.00, so the two stay distinguishable on screen.

Money at stop is all-or-nothing, on purpose

The row is the currency result if every open position's own stop is hit. It is computed per leg and summed. A leg with no stop, or a leg whose tick data cannot be read, voids the whole row. It is not skipped, because reporting the remaining legs would present a partial sum as the total. With nothing open, the row says NOT MEASURED, never 0.00.

Read-only

The panel contains no order path. It does not call OrderSend, PositionOpen, TRADE_ACTION_DEAL or CTrade. It cannot open, close or modify anything. It sizes no position on the account and holds no risk budget. A surface that cannot act cannot be talked into acting.

What this panel is not

It is not a signal, not an Expert Advisor that trades and not a strategy. It makes no performance claim of any kind. It does not know, and does not say, where price is going. It does not itself write an audit record.

Evidence boundary

The panel was compiled with a bundled Wine and MetaEditor toolchain: 0 errors, 0 warnings, and a compiled file was produced. The compiled file is not byte-reproducible: four compiles of the same unchanged source produced four different artifacts, so a byte count or a hash identifies one build, not the source. The panel was not attached to a chart and not run, and no Strategy Tester pass was made, so the runtime arithmetic of the two money rows is not exercised. No live account was traded and no demo account was traded. No order was ever sent, because the panel has no order path. The MT5 build is 6259, read from the terminal's own log.

No performance claim is made for this panel. It reports a read-out of the account's own state, not a return.""",
    upload_order="""1 of 4. Upload Panel_Journal first (see its bundle). Panel_Risk goes second, at 49 USD.

Why second, not first: it is the flagship and it sits in the highest-volume category measured, so it
carries the most demand of the four. It still follows the acquisition listing, because the lowest
priced listing carries the least purchase friction and is the faster path to a first sale, and its
first reviews seed the account's review base. Upload it once that first listing has at least one
review, so this listing does not open with a zero-review profile across the whole account.

It does not enter at the category's modal price, because the modal is what the most-reviewed
listings clear at and a zero-review listing cannot open there.""",
)

JOURNAL = dict(
    product="Panel_Journal",
    dirname="Panel_Journal",
    ex5="Panel_Journal.ex5",
    price=39,
    version="1.10",
    name="MT5 Read Only Trade Journal Panel",
    category="Market > MetaTrader 5 > Utilities > Analyzers",
    product_category="Auxiliary utility",
    type_field="Expert Advisor",
    category_alt="Panels",
    tags="trade journal, win rate, profit factor, drawdown, deal history, MT5 panel",
    prop_desc="Read-only on-chart trade-journal panel; four paged metric pages; uncomputable statistics show NOT MEASURED.",
    short_main=(
        "A read-only MT5 panel that renders a trade journal over the account's own closed deals, in "
        "four pages of eight rows. Every figure is recomputed at runtime from the deal book; an "
        "uncomputable statistic says NOT MEASURED."
    ),
    short_alt=(
        "Read-only MT5 panel: a trade journal over the account's own closed deals, four pages of eight "
        "rows, every figure recomputed at runtime."
    ),
    full="""Panel_Journal is a read-only on-chart panel for MetaTrader 5. It renders a trade journal over the account's own closed deals: four pages of eight rows each, switched with the panel's own Prev and Next buttons.

The four pages

Performance - Win rate, Profit factor, Expectancy, Net realised, Gross profit, Gross loss, Payoff ratio, Closed trades.

Distribution - Wins, Losses, Break-even, Average win, Average loss, Largest win, Largest loss, Median trade.

Streaks and drawdown - Max consecutive wins, Max consecutive losses, Max realised drawdown, Recovery factor, Peak realised P&L, Trough realised P&L, Current streak, Closed trades.

Timing - Average trade duration (s), Average win duration (s), Average loss duration (s), Longest trade duration (s), Shortest trade duration (s), Trades timed, Trades untimed, Closed trades.

The names above are the labels the panel draws. They are metric names, not a claim about this product.

Every figure is derived, not stored

Each row is recomputed at runtime from the account's own deal history. Nothing is read from a stored snapshot that the seller controls. A journal whose numbers are typed into a stored figure can be edited to look better; a journal recomputed from the account's own deal book cannot.

It refuses to fabricate

A statistic the deal book genuinely cannot yield renders the literal text NOT MEASURED. A genuinely measured zero still renders 0.0000, so the two stay distinguishable on screen. The rule is structural: every row is written through one function, and that function returns the NOT MEASURED constant for any statistic whose measured flag is false.

Read-only

The panel contains no order path. It does not call OrderSend, OrderClose, OrderModify, OrderDelete, PositionOpen, PositionClose, PositionModify or CTrade. It opens nothing, closes nothing and modifies nothing. It sizes nothing and holds no risk budget.

What this panel is not

It is not a signal, not an Expert Advisor that trades and not a strategy. It makes no performance claim of any kind. It does not write or verify a hash chain; the record it shows is derived from the account's own book at runtime.

Evidence boundary

The panel was compiled with a bundled Wine and MetaEditor toolchain, and the compile log line reads: 0 errors, 0 warnings. The panel has not been attached to a chart on the authoring host, and no Strategy Tester run was made. Its deal-history path has never executed against a real terminal, so the MQL5 arithmetic has not run. No live or demo account was traded, and no order was ever sent, because the panel has no order path. The MT5 build is 6259, read from the terminal's own log.

No performance claim is made for this panel.""",
    upload_order="""1 of 4. Upload Panel_Journal FIRST, at 39 USD.

Why first: it is the lowest-priced listing of the four and it is the acquisition surface. The lowest
price carries the least purchase friction, so it is the fastest path to a first sale, which is the
sequencing rule this launch uses. A paid listing also accrues the reviews that every later price
step depends on, and this listing's category is the lowest-volume of the four, so one early review
moves its ranking the most.

The whole MQL5 sequence in one line: Panel_Journal, then Panel_Risk, then Panel_Enforcement, then
Panel_News. The System A and System B bundle is NOT in this sequence: it is Python and has no
compiled EX5, so it cannot be submitted to the MQL5 Market service. See its bundle README.""",
)

NEWS = dict(
    product="Panel_News",
    dirname="Panel_News",
    ex5="Panel_News.ex5",
    price=79,
    version="1.00",
    name="MT5 Read Only News Blackout Panel",
    category="Market > MetaTrader 5 > Utilities > Informers",
    product_category="Auxiliary utility",
    type_field="Expert Advisor",
    category_alt="Risk management",
    tags="news blackout, economic calendar, high impact news, news filter, calendar window, MT5 panel",
    prop_desc="Economic-calendar window panel: BLOCKED / CLEAR / NOT MEASURED. Shows when the blackout lifts and which currencies are blocked. Reads the terminal calendar; places no orders. Live chart only.",
    short_main=(
        "A read-only MT5 panel whose one product is the BLOCKED state. It reads the terminal's "
        "economic calendar, holds the trader out of the window around a high-importance event, and "
        "shows when the blackout lifts and which currencies hold it."
    ),
    short_alt=(
        "Read-only MT5 panel. It reads the economic calendar and holds the trader out of the window "
        "around a high-importance event, showing when the blackout lifts."
    ),
    full="""Panel_News is a read-only on-chart panel for MetaTrader 5. Its one product is the BLOCKED state. It reads the terminal's economic calendar, holds the trader out of the window around a high-importance event, and answers the three questions a blocked trader has.

The three states

BLOCKED - a high-importance event sits inside the window.

CLEAR - the calendar is readable and no high-importance event is inside the window.

NOT MEASURED - the calendar could not be read at all. A missing calendar is unknown, never nothing scheduled, and it is rendered NOT MEASURED rather than as a clear window or a fabricated event.

The rows

blackout lifts in N min - when the blackout ends. This is the headline row when the state is BLOCKED.

blackout events: N - how many high-importance events are holding the block.

blocked currencies: USD EUR - which currencies are holding the block, read from each event's own country record, never guessed from the chart's symbol.

detail and window - the holding events and their currencies, the look-ahead in minutes, and the panel's current time.

book - the live book from the DOM subscription, or NOT MEASURED.

calendar changes since poll: N - calendar revisions seen since the last poll.

The cooldown is declared, not implied

The blackout window is an input, so the window opens ahead of the release and stays shut for a declared cooldown after it.

Read-only

The panel contains no order path. It opens nothing, modifies nothing and closes nothing. It only reads and draws. It places no orders, sizes no position and holds no risk budget.

The honest inversion, stated plainly

The category's proven product trades the news event: it takes a position into the release. This panel blocks around it. It holds the trader out of the window and shows when the block lifts. The two are not the same product, and this listing says so rather than pretending they are. This panel removes the trader from the window where spread widens and fills slip, and it makes no claim about the direction of the release. A trader who wants the release is not the buyer; a trader who has been stopped out by one is. This listing sells the veto, not a return.

What this panel is not

It is not a signal, not an Expert Advisor that trades and not a strategy. It makes no performance claim of any kind.

Evidence boundary

The panel was compiled with a bundled Wine and MetaEditor toolchain: 0 errors, 0 warnings. The panel has not been attached to a chart. The calendar path is not exercised: the calendar API is forbidden in the Strategy Tester, so the panel runs on a live chart only. No live or demo account was traded, and no order was ever sent, because the panel has no order path. The MT5 build is 6259, read from the terminal's own log.

No performance claim is made for this panel.""",
    upload_order="""4 of 4. Upload Panel_News LAST, at 79 USD.

Why last: it is the hardest sell of the four. It blocks around the news event where the category
leader trades it, so the buyer has to be the trader who has been stopped out by a release rather
than the one who wants to trade it. That buyer is worth waiting for: this category anchors highest
of the four, so the listing is worth the wait for the review base the earlier three listings build.

The whole MQL5 sequence in one line: Panel_Journal, then Panel_Risk, then Panel_Enforcement, then
Panel_News. The System A and System B bundle is NOT in this sequence: it is Python and has no
compiled EX5, so it cannot be submitted to the MQL5 Market service. See its bundle README.""",
)

ENF = dict(
    product="Panel_Enforcement",
    dirname="Panel_Enforcement",
    ex5="Panel_Enforcement.ex5",
    price=59,
    version="1.00",
    name="MT5 Read Only Enforcement Record Panel",
    category="Market > MetaTrader 5 > Utilities > Risk management",
    product_category="Auxiliary utility",
    type_field="Expert Advisor",
    category_alt="Panels",
    tags="risk enforcement, refusal record, audit chain, governance, risk management, MT5 panel",
    prop_desc="Read-only enforcement-record panel: reads the sealed record from MQL5/Files and draws the refusals, the rule each named, the gate's own reason, and the record identity (chain length, head, seal). It places no order.",
    short_main=(
        "A read-only MT5 panel that reads a sealed enforcement record and draws the enforcement "
        "state: the refusals, the rule each named, the gate's own reason, and the record's identity. "
        "A value it cannot compute says NOT MEASURED."
    ),
    short_alt=(
        "Read-only MT5 panel: it draws the refusals in a sealed enforcement record, each rule named "
        "with the gate's own reason."
    ),
    full="""Panel_Enforcement is a read-only on-chart panel for MetaTrader 5. It reads one file and draws the enforcement state on the chart: the refusals, the rule each named, the gate's own reason string, and the record's identity.

What it draws

refusals - every gate refusal in the record.

enforcement firing - the refusals that are the enforcement firing, that is, a governance rule.

strategy declined - a hold, a strategy that declined rather than the guard firing.

gate events and approvals - every gate verdict, and the orders that reached the broker.

chain entries - the length of the SHA-256 hash chain.

rules that fired - one row per governance rule, with its count.

reasons - one row per refusal reason, the gate's own string, with its count.

chain head and seal commitment - the record's identity.

record file sha256 - the terminal's own SHA-256 of the bytes it read.

Look first at the refusals row and the reasons below it. That is the product: the record that the guard fired, each refusal carrying the gate's own reason string, not a paraphrase.

The NOT MEASURED contract

A value the panel cannot compute renders the literal text NOT MEASURED. It is never a fabricated 0 that a reader would take for a measurement. A genuinely measured zero still renders 0, so the two stay distinguishable.

Read-only

The panel contains no order path. It does not call OrderSend, PositionOpen, TRADE_ACTION_DEAL or CTrade. It reads a file and draws text. It sizes no position on the account and holds no risk budget.

It displays the record; it does not verify it

The panel is MQL5 and the sealed chain is Python. MQL5 cannot reproduce the Python canonical-JSON seal or the hash links without reimplementing that exact serialisation, so the panel renders the record's declared state. Verification is the verifier's job, and the panel draws that line on the chart. The record file sha256 row is not the seal: it is the SHA-256 of the record file bytes, computed by the terminal's own hash function. It is a fingerprint that binds the displayed state to the exact bytes the panel read, but it is a different object from the record's seal commitment, and the panel labels the row NOT the seal on the chart.

What this panel is not

It is not a signal, not an Expert Advisor that trades and not a strategy. It makes no performance claim of any kind. It does not know, and does not say, where price is going. It does not prove that the record is genuine; the verifier is what proves it.

Evidence boundary

The panel was compiled with a bundled Wine and MetaEditor toolchain: 0 errors, 0 warnings, and a compiled file was produced. The panel was not attached to a chart and not run, and no Strategy Tester pass was made, so the runtime file read and the runtime render are not exercised. No live account was traded and no demo account was traded, because the panel has no order path. The terminal's own hash computation is not exercised on the authoring host. The MT5 build is 6259, read from the terminal's own log.

No performance claim is made for this panel. It reports an enforcement event, not a return.""",
    upload_order="""3 of 4. Upload Panel_Enforcement third, at 59 USD.

Why third: it carries the differentiator that no listing in either measured tier carries, the
enforcement record drawn on the chart. It follows Panel_Risk so the risk-management category
already holds one listing of ours with reviews, which is the category it shares.

It enters above the volume tier's cleared floor and below the category's modal price. The modal is
what the most-reviewed listings clear at, and a zero-review listing cannot open there.

The whole MQL5 sequence in one line: Panel_Journal, then Panel_Risk, then Panel_Enforcement, then
Panel_News. The System A and System B bundle is NOT in this sequence: it is Python and has no
compiled EX5, so it cannot be submitted to the MQL5 Market service. See its bundle README.""",
)

SYS = dict(
    product="System_A_B",
    dirname="System_A_B",
    ex5=None,
    price=39,
    version="1.00",
    name="Verifiable Risk Governance for MT5",
    category="Market > MetaTrader 5 > Libraries",
    product_category="Library for expanding program functionality during development",
    type_field="Library",
    category_alt="Utilities > Risk management (if submitted as a utility instead)",
    tags="risk governance, audit chain, verification report, boundary detection, overfitting, MT5 library",
    prop_desc="No compiled file exists for this product, so it carries no #property description. The MQL5 include header declares the gate and the detector as an importable library.",
    short_main=(
        "A developer tool for MT5: one gate that decides what reaches the broker, every verdict and "
        "refusal in one hash-chained log, a read-only console, and a verification report for any bot "
        "including when the answer is no."
    ),
    short_alt=(
        "A developer tool for MT5: one gate deciding what reaches the broker, every verdict and "
        "refusal in one hash-chained log, and a verification report for any bot."
    ),
    full="""This is a developer tool for MT5. It is not a signal, not an Expert Advisor and not a strategy. It does not tell anyone what to trade, and it does not promise a return.

It has three parts.

1. The governance chassis

Strategies propose; a single gate decides; the broker accepts nothing else. An order reaches the broker only as a receipt minted by the gate, and the receipt carries a keyed tag over its own fields, so a receipt for a small order cannot be reused for a large one. Every verdict, approved and blocked, and every fill lands in one SHA-256 hash-chained log, so the refusals are as inspectable as the trades. Six bypass vectors are attempted by the test suite and refused. The chassis never opens a trade of its own and has no opinion on direction: it decides whether what was proposed is allowed. The positive case is proven too: the number of orders equals the number of approved gate events in the chain, so there are no orphan orders. Portfolio-level caps that no single strategy can see include a shared position-count cap, a correlation cap, a total-open-risk cap, a per-strategy drawdown budget, and a latched kill-switch.

2. The operator console

Four read-only on-chart panels integrated as one console: a shell, a trade journal over the account's own closed deals, an economic-calendar blackout panel, and a six-row risk read-out. The console states exactly what the operator cannot do: place an order, size a position on the account, hold or widen a risk budget, close or modify a position, trade a news event, or change any value the account holds. No panel has an order path.

3. The verification report

One command, any bot, an honest report, including when the answer is no. Point it at a bot definition and it prints, in a fixed order: where the profit came from, separating realised trades from positions the tester force-closed at the window boundary; whether any measurable feature separates winners from losers; what cost was charged for that basket; what the bot did out of sample after cost; and whether it beat simply holding the basket. A definition that does not declare its cost is refused rather than defaulted. It does not run an Expert Advisor, start a Strategy Tester grid, fetch market data, or place a trade. It reads the bot's own book. A report that loses says so and exits non-zero.

The measured finding the detector carries

Run over an archived fleet of reports, the concentration and boundary detector found carried profit of 16,405.81 on a realised loss of 19,684.62, a ratio of 5.00 times the reported net. That is a defect the detector caught in archived reports, quoted here as the reason the detector exists. It is not a claim about any bot's returns, and no bot's returns are for sale here.

NOT MEASURED

Where a value cannot be computed, the literal text NOT MEASURED is printed, never a fabricated 0.00 that reads as broke even.

Read-only

The verification report reads a bot definition and prints. It places no trade, runs no Expert Advisor and starts no Strategy Tester grid. The console is read-only and has no order path. The chassis places no order of its own and transmits nothing; an order reaches the broker only through its own gate, in process, and the broker is an in-process record, not a broker connection.

Delivery shape

The chassis, the console and the verification report are Python modules. The MQL5 side is an include header and a panel source file. This is not an Expert Advisor and it is not a signal.

Evidence boundary

The chassis and the verification instrument are Python and do not need a compiler. No live or demo account was traded. The panels compile with 0 errors and 0 warnings, but no panel was attached to a chart, and no Strategy Tester pass was made. The MQL5 include header is validated by reading its source text only: no compiler and no run have touched it on the authoring host, so the MQL5 gate is a translation of a measured Python gate, not a re-measurement. No latency figure is claimed; none was measured. The MT5 build is 6259, read from the terminal's own log.

No performance claim is made for this product or for any strategy it governs.""",
    upload_order="""NOT IN THE MQL5 UPLOAD SEQUENCE. Do not submit this bundle to the MQL5 Market service.

Why: the payload is Python (the chassis, the console and the verification report) plus an MQL5
include header, and no compiled EX5 or EX4 exists for any of it. Rules of Using the Market Service,
section I.1, limits the Market to programs written in MQL5 or MQL4, and section IV.1 says the
Product offered through the Market service can be provided only as a compiled file with the EX5 or
EX4 extension. It cannot be submitted as assembled.

It is priced at 39 USD and needs either a different distribution channel for the Python tool or a
compiled MQL5 wrapper. That compile is a human step and is not faked here.

The MQL5 upload sequence for the other four products: Panel_Journal, then Panel_Risk, then
Panel_Enforcement, then Panel_News. The lowest-priced listing goes first, because it carries the
least purchase friction and is the fastest path to a first sale.""",
)


def field_block(title, body):
    bar = "=" * 72
    return bar + "\n[" + title + "]\n" + bar + "\n" + body + "\n"


SHOTS_HEAD = (
    "STATUS: BLOCKED - no compliant screenshot of this product exists.\n"
    "\n"
    "The only image assets on disk are the three demo renders in screenshots/. They show a\n"
    "withheld bot's recorded backtest trade, carrying positive currency figures at the target\n"
    "levels. That is the WRONG SUBJECT for a read-only panel listing, and a screenshot of a\n"
    "strategy's backtest trade with plus figures on this listing is a rule IV.3 exposure\n"
    "(\"present trading strategy backtest results as real trading results\", and \"hint at profits\n"
    "through the Product name, logo, screenshots or description\"). They are NOT used here and\n"
    "must not be uploaded.\n"
    "\n"
    "Published screenshot requirements - two live MetaQuotes pages disagree; verified this unit\n"
    "(2026-10-16):\n"
    "  - MetaTrader 5 Help, \"How to Become a Seller\": \"The required screenshot size is 640 * 480\n"
    "    pixels.\"\n"
    "  - MQL5 article 385 and article 999 (both MetaQuotes): minimum 720 pixels on at least one\n"
    "    side, maximum 1920x1080, maximum file size 2 MB, formats GIF/PNG/JPG/JPEG, up to 12\n"
    "    images, all text in English and well readable.\n"
    "The 720-minimum spec is the current one: article 999 and a 2023 moderator thread\n"
    "(mql5.com/en/forum/446528) state the 640x480 rule was the older form (\"no more and no less\")\n"
    "and has been replaced. If the live form still enforces exactly 640x480, re-capture at that\n"
    "size - flagged as a conflict to confirm at submit time.\n"
    "\n"
    "Recommended capture: one PNG of the live MetaTrader 5 chart at 1280x720 (within the\n"
    "1920x1080 maximum and at least 720 pixels on both sides), English text, under 2 MB.\n"
    "\n"
)

SHOTS_TAIL = (
    "WHY BLOCKED ON THIS HOST: MetaTrader 5 runs under Wine here and launching the terminal\n"
    "crashes the Wine server, so the panel cannot be attached to a chart and captured. The capture\n"
    "is a human step on a real desktop; it is not faked and not substituted with an unrelated\n"
    "image.\n"
    "\n"
    "LOGO SET: assets/logo_200x200.png, assets/logo_140x140.png, assets/logo_60x60.png in this\n"
    "bundle (see docs/ASSET_SPEC.md)."
)

SHOTS_SLOT = {

    "Panel_Risk": (
    "a live MetaTrader 5 chart with Panel_Risk attached and drawing its six rows - risk\n"
    "amount, position size, exposure, margin estimate, money at stop, and the live unrealised\n"
    "result. The capture must include the \"Unrealised P/L: LOSS <value>\" row (the product names\n"
    "the losing state) and at least one row reading \"NOT MEASURED\". No order ticket, no\n"
    "position-opening control and no profit figure may appear: the panel is read-only and the\n"
    "capture must show only the read-out."
),

    "Panel_Journal": (
    "a live MetaTrader 5 chart with Panel_Journal attached and drawing its trade journal over\n"
    "the account's own closed deals - four pages of eight rows, with the Prev and Next buttons\n"
    "visible. Show at least one full page (for example the Distribution page). The metric names\n"
    "are row labels, not a performance claim; no order ticket and no profit claim may appear."
),

    "Panel_News": (
    "a live MetaTrader 5 chart with Panel_News attached and showing the BLOCKED state, the\n"
    "\"blackout lifts in N min\" row and the blocked currencies. This capture can only be taken on\n"
    "a LIVE chart: the calendar API is forbidden in the Strategy Tester (FUNCTION_NOT_ALLOWED\n"
    "4014), so a tester capture is impossible."
),

    "Panel_Enforcement": (
    "a live MetaTrader 5 chart with Panel_Enforcement attached, a record file present in\n"
    "the terminal's MQL5/Files folder, and the refusals row with the gate's own reason\n"
    "strings and the record identity (chain length, head, seal) drawn below it."
),

    "System_A_B": (
    "NOT APPLICABLE YET - this bundle has no compiled EX5 or EX4 file (its MQL5 shapes are an\n"
    "uncompiled panel and an include header; the rest is Python). Rules I.1 and IV.1 admit only\n"
    "compiled MQL5/MQL4 programs, so this product cannot be uploaded to the MQL5 Market service\n"
    "as assembled. If it is ever given a compiled form, capture the read-only operator console the\n"
    "same way as the panels above."
),

}



def shots_field(s):
    return (SHOTS_HEAD + "SLOT 1 (required): " + SHOTS_SLOT[s["product"]]
            + "\n\n" + SHOTS_TAIL)


def listing_txt(s):
    n_main = len(s["short_main"])
    n_alt = len(s["short_alt"])
    assert n_main <= SHORT_MAIN_LIMIT, (s["product"], "short_main", n_main)
    assert n_alt <= SHORT_ALT_LIMIT, (s["product"], "short_alt", n_alt)
    assert len(s["name"]) <= NAME_LIMIT, (s["product"], "name", len(s["name"]))
    assert all(ord(c) < 128 for c in s["name"]), (s["product"], "name not ascii")

    short_note = SHORT_LIMIT_NOTE.format(n=n_main, m=n_alt, alt=s["short_alt"])

    shots_part = ("=" * 72 + "\n[SCREENSHOTS]\n" + "=" * 72 + "\n" + shots_field(s))

    parts = [
        "MQL5 MARKET SUBMISSION - ONE BLOCK PER FORM FIELD",
        "Product id (bundle name): " + s["product"],
        "Paste each block into the matching field of the marketplace product form. No markdown.",
        "No editing required. ASCII only. Every block below is exactly what goes in the field.",
        "",
        field_block("PRODUCT NAME",
                    s["name"] + "\n\n"
                    "Character count: " + str(len(s["name"])) + " of the published maximum of "
                    + str(NAME_LIMIT) + ".\n\n"
                    "Published name rules (MetaTrader 5 Help, How to Become a Seller): the name should\n"
                    "start with a capital letter and be clear for non-professionals; only Latin\n"
                    "characters and numbers are allowed; the length should not exceed 50 characters;\n"
                    "do not insert the version number; do not overuse abbreviations.\n\n"
                    "NOTE - DO NOT PASTE THIS NOTE. The product id " + s["product"] + " uses an\n"
                    "underscore. The published name rule admits Latin characters and numbers, so the\n"
                    "underscore is written as a space here. The product id stays the bundle name."),
        field_block("SHORT DESCRIPTION",
                    s["short_main"] + "\n\n" + short_note +
                    "\nNOTE - DO NOT PASTE THIS NOTE. The compiled file also carries its own short\n"
                    "description, set by the #property description directive inside it, which the\n"
                    "terminal shows at program start:\n\n" + s["prop_desc"]),
        field_block("FULL DESCRIPTION", s["full"]),
        field_block("CATEGORY",
                    "Exact category path to submit under:\n\n" + s["category"] + "\n\n"
                    "Product category radio: " + s["product_category"] + "\n"
                    "Type: " + s["type_field"] + "\n"
                    "Closest alternative filter: " + s["category_alt"] + "\n\n"
                    "The utility filter names are the published MetaTrader 5 Market utility types:\n"
                    "Order management, Risk management, Chart management, Informers, Data export,\n"
                    "Graphical objects, Analyzers, Panels, Games. The Type field offers only Expert\n"
                    "Advisor, Indicator or Script; these panels are not indicators and not scripts.\n"
                    "Confirm the filter and the Type at submit time."),
        field_block("TAGS / KEYWORDS",
                    s["tags"] + "\n\n"
                    "NOTE - DO NOT PASTE THIS NOTE. The submission form documented in MetaTrader 5\n"
                    "Help lists Name, Product category, Account type, Type, Utility type, Price,\n"
                    "activations, Logo, Description, Screenshots and Version. It documents no tags or\n"
                    "keywords field. This list is therefore for the description text and for search,\n"
                    "not for a dedicated field."),
        shots_part,
        field_block("PRICE",
                    str(s["price"]) + " USD, for unlimited use.\n\n"
                    "Published price facts (MetaTrader 5 Help, How to Become a Seller): the minimum\n"
                    "price for all Market products is 30 USD, and the Market service commission of\n"
                    "20 percent is charged on purchases."),
        field_block("WHAT IT DOES NOT CLAIM",
                    "READ-ONLY. The product places no order. It has no order path: no OrderSend, no\n"
                    "PositionOpen, no TRADE_ACTION_DEAL, no CTrade. It sizes nothing on the account\n"
                    "and holds no risk budget. That is the product, not a limitation.\n\n"
                    "NO PERFORMANCE CLAIM. It makes no performance claim of any kind: no return, no\n"
                    "profit factor, no win rate as a claim, no drawdown improvement, no edge. It is\n"
                    "not a signal and not a strategy. It does not predict price. The metric names the\n"
                    "panel displays are labels, not claims.\n\n"
                    "NO MODERATION CLAIM. Only the marketplace operator can pass moderation. Nothing\n"
                    "here is a moderation pass.\n\n"
                    "NO COMMERCIAL CLAIM. No revenue, customer, retention, cost-of-acquisition or\n"
                    "unit-economics figure is claimed. There are none to claim.\n\n"
                    "NO LATENCY CLAIM. No latency figure is claimed, because none was measured.\n\n"
                    "NO COMPARISON CLAIM. No comparison with another seller's product is claimed; we\n"
                    "have not run their code."),
        field_block("UPLOAD ORDER - NOT A FORM FIELD", s["upload_order"]),
    ]
    return "\n".join(parts)


def readme(s, extra=""):
    return (
        "BUNDLE: " + s["product"] + "\n"
        "PRODUCT KIND: " + s["product_category"] + "\n"
        "LIST PRICE: " + str(s["price"]) + " USD\n"
        "VERSION: " + s["version"] + "\n"
        "MT5 BUILD: " + MT5_BUILD + "\n"
        "CATEGORY: " + s["category"] + "\n\n"
        "WHAT THIS BUNDLE IS\n\n"
        "The upload kit for the " + s["product"] + " product listing. It holds the product file, the\n"
        "asset the listing uses, the paste-ready submission text, the changelog and the version\n"
        "record. listing.txt is one labelled block per marketplace form field. Nothing here needs\n"
        "editing before upload.\n\n"
        "FILES\n\n"
        "listing.txt      one labelled block per form field: name, short description, full description,\n"
        "                 category, tags, screenshots, price, what it does not claim, upload order\n"
        "changelog.md     the version record of this build\n"
        "version.txt      the version number of the product file\n"
        "README.txt       this file\n"
        + extra +
        "\nWHY THERE IS NO .mq5 SOURCE IN THIS BUNDLE\n\n"
        "The marketplace accepts only a compiled EX5 file. Rule IV.1 of the Rules of Using the Market\n"
        "Service: the Product offered through the Market service can be provided only as a compiled\n"
        "file with the EX5/EX4 extension. No marketplace category requires source. Source is therefore\n"
        "not included, and adding it would not make the bundle more uploadable.\n\n"
        "WHAT THIS PRODUCT DOES NOT CLAIM\n\n"
        "- It makes no performance claim of any kind. No return, no profit factor, no win rate as a\n"
        "  claim, no drawdown improvement, no edge.\n"
        "- It is not a signal, not a trading Expert Advisor and not a strategy. It does not predict price.\n"
        "- It is read-only: it places no order. It has no order path.\n"
        "- No moderation pass is claimed. Only the marketplace operator can pass moderation. This\n"
        "  bundle is a self-check, not a pass.\n"
        "- No revenue, customer, retention, cost-of-acquisition or unit-economics figure is claimed.\n"
        "  There are none to claim.\n"
        "- No latency figure is claimed. None was measured.\n"
        "- No comparison against another seller's product is claimed. We have not run their code.\n\n"
        "THE PRODUCT IS READ-ONLY\n\n"
        "It places no trade. There is no order path in it: no OrderSend, no PositionOpen, no\n"
        "TRADE_ACTION_DEAL, no CTrade. It sizes nothing on the account and holds no risk budget.\n"
        "That is the product, not a limitation.\n"
    )


def changelog(s, note):
    return (
        "# Changelog - " + s["product"] + "\n\n"
        "## " + s["version"] + " - initial public listing build\n\n"
        "- First listing build of this product. No earlier public version exists.\n"
        "- The version number is the declared version of the product source, not an invented history.\n"
        "- " + note + "\n\n"
        "No performance claim is made in this changelog, and no feature history is invented.\n"
    )


DEMO_NOTE = """THE IMAGE FILES IN THIS screenshots/ DIRECTORY, AND WHAT THEY ARE NOT

This directory carries the programme's demo renders, copied here unchanged from docs/demo/:

  position_render_buy.png     a render of a real BUY position, in the red
  position_render_sell.png    the same treatment for a real SELL position, also in the red
  levels_and_money_card.png   the standalone levels-and-money card for the buy position

WHAT THEY ARE NOT

- They are NOT a screenshot of the product in this bundle. None of them shows the panel.
- They render a single recorded trade of a withheld bot, carrying positive currency figures at the
  target levels. That is the WRONG SUBJECT for a read-only panel listing, and a rule IV.3 exposure
  ("present trading strategy backtest results as real trading results", and "hint at profits through
  the Product name, logo, screenshots or description").
- They are therefore NOT to be uploaded to the marketplace with this listing. They are left here as
  the programme's own render, not as a submission asset.

THE SCREENSHOT REQUIREMENT (settled; see the [SCREENSHOTS] block of listing.txt and docs/ASSET_SPEC.md)

- Current spec (MQL5 articles 385 and 999): at least 720 pixels on one side, at most 1920x1080, at
  most 2 MB, PNG, English text, up to 12 images. Recommended capture: 1280x720.
- The MetaTrader 5 Help page still says 640x480. The two disagree, and 640x480 has neither side
  >=720, so they are mutually exclusive. The 720-minimum reading is the current one (a 2023 moderator
  thread records the change). If the live form still enforces exactly 640x480, re-capture at that
  size; the conflict is flagged for the operator to confirm at submit time.

The compliant capture is a human step on a real desktop. MetaTrader 5 runs under Wine on the
authoring host and launching the terminal crashes the Wine server, so no panel can be attached to a
chart and captured here; the capture is not faked and not substituted.
"""

SYS_ADMISSION = """THE DELIVERY SHAPE, AND MARKETPLACE ADMISSION - READ BEFORE UPLOAD

This product is a developer tool. Its payload is:

  src/mql5bots/system/chassis.py      the governance chassis (Python)
  src/mql5bots/system/console.py      the operator console (Python)
  tools/verification_report.py        the verification report (Python)
  mql5/include/RiskGovernance.mqh     the MQL5 include header shape of the chassis
  mql5/panel/RiskGovernancePanel.mq5  the MQL5 panel shape of the chassis
  Panel_Core.ex5                      the console's shared panel shell, bundled here and not sold
                                      separately
  Panel_Journal.ex5                   the console's journal tab
  Panel_News.ex5                      the console's news tab
  Panel_Risk.ex5                      the console's risk tab

Rules of Using the Market Service, section I.1: the Market section of mql5.com is a service for safe
purchasing and selling of programs written in the MQL5/MQL4 language. Section IV.1: the Product
offered through the Market service can be provided only as a compiled file with the EX5/EX4
extension. The chassis, the console and the verification report are Python, and no compiled EX5 or
EX4 exists for them. The MQL5 panel shape in this bundle has never been compiled: no compiler and no
run have touched it.

Therefore this bundle as assembled CANNOT be uploaded to the MQL5 Market service as a product. It
needs either a different distribution channel for the Python tool, or an MQL5 wrapper that is
compiled to EX5 first. That compile is a human step and is not faked here.

PANEL_CORE IS BUNDLED, NOT SOLD SEPARATELY

Panel_Core is the shared panel shell. The launch plan states it is plumbing and is not a product
alone, and the console document states the console integrates Panel_Core with Panel_Journal,
Panel_News and Panel_Risk. It is therefore bundled into this System A and System B bundle and has no
bundle of its own.
"""


def write(path, text):
    with open(path, "w", encoding="ascii") as fh:
        fh.write(text)


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def copy(src, dst):
    shutil.copy2(src, dst)


# ------------------------------------------------------- non-destructive scaffolding
# This generator owns dist/ but NOT every file in it. It generates a fixed set of files
# and must never destroy anything else. It used to rmtree each bundle directory first,
# which silently deleted files it did not recognise: unit S6's 15 logo PNGs, unit T1's
# five screenshots and unit T2's five QUICKSTART.txt were each wiped by a rebuild. That
# silent deletion of the unrecognised is the defect, not any one file type.
#
# Remedy chosen: (b) PRESERVE every file the generator did not itself generate. Nothing
# under dist/ is deleted by this script. Files that existed before a run and were not
# regenerated are collected and reported LOUDLY at the end, so an unrecognised file is
# neither destroyed nor silently kept.
#
# Why (b) and not the alternatives:
#   (a) generating the QUICKSTARTs from embedded text would fix one file type only; the
#       next unrecognised file (a screenshot, a licence, a signature) would still be
#       deleted. It does not fix the class.
#   (c) failing loudly on an unexpected file would refuse to run in the normal case:
#       T1's screenshots and T2's QUICKSTARTs are legitimately extra files, so the
#       generator would stop working exactly when it should keep working.
#   (b) fixes the class for every file type and keeps the generator usable.

GENERATED = set()  # repo-relative paths this run wrote


def wrote(path):
    """Record a file this run generated, so the preserved set can be computed exactly."""
    GENERATED.add(os.path.relpath(path, REPO))


def existing_files(root):
    """Repo-relative paths of every file currently under root (empty set if absent)."""
    found = set()
    if os.path.isdir(root):
        for r, _dirs, names in os.walk(root):
            for n in names:
                found.add(os.path.relpath(os.path.join(r, n), REPO))
    return found


def build(s, files_note, changelog_note, demo_assets):
    d = os.path.join(DIST, s["dirname"])
    # Nothing under dist/ is deleted. The bundle directory is created if absent and the
    # generator's own files are written in place; every other file is left untouched. So
    # dist/<Product>/assets/ (unit S6's logo set), dist/<Product>/assets/screenshot_*.png
    # (unit T1) and dist/<Product>/QUICKSTART.txt (unit T2) all survive a rebuild.
    os.makedirs(os.path.join(d, "screenshots"), exist_ok=True)
    if s["ex5"]:
        p = os.path.join(d, s["ex5"])
        copy(os.path.join(MQL5, s["ex5"]), p)
        wrote(p)
    if demo_assets:
        for png in ("position_render_buy.png", "position_render_sell.png",
                    "levels_and_money_card.png"):
            p = os.path.join(d, "screenshots", png)
            copy(os.path.join(DEMO, png), p)
            wrote(p)
        p = os.path.join(d, "screenshots", "README.txt")
        write(p, DEMO_NOTE)
        wrote(p)
    else:
        p = os.path.join(d, "screenshots", "README.txt")
        write(p,
              "NO SCREENSHOT OF THIS PANEL HAS BEEN PRODUCED.\n\n"
              "Read the [SCREENSHOTS] block of listing.txt for what the screenshot must show, and\n"
              "for the published size requirement. It is a human step before upload.\n\n"
              "A substituted image is not placed here. The programme's demo render is a\n"
              "risk-legibility drawing of a position, not a picture of this panel.\n")
        wrote(p)
    p = os.path.join(d, "listing.txt")
    write(p, listing_txt(s))
    wrote(p)
    p = os.path.join(d, "changelog.md")
    write(p, changelog(s, changelog_note))
    wrote(p)
    p = os.path.join(d, "version.txt")
    write(p, s["product"] + "\n" + s["version"] + "\nMT5 build " + MT5_BUILD + "\n")
    wrote(p)
    p = os.path.join(d, "README.txt")
    write(p, readme(s, extra=files_note))
    wrote(p)
    return d


def ex5_note(s):
    return ("PRODUCT FILE\n\n"
            + s["ex5"] + "   the compiled product file. It is the only file uploaded as the\n"
            "                 product.\n\n")


# Snapshot every file under dist/ BEFORE this run, so the preserved set is exact: a file
# present now and not regenerated by this run is a file the generator must not touch.
BEFORE = existing_files(DIST)

bundles = []

bundles.append(build(
    RISK,
    files_note=ex5_note(RISK) +
    "screenshots/     the programme's demo renders (copied from docs/demo/), with a note stating\n"
    "                 what they are and what they are NOT. They are not a capture of this panel:\n"
    "                 they show a withheld bot's recorded trade, so they must not be uploaded. A\n"
    "                 compliant capture is a human step; see the [SCREENSHOTS] block.\n\n",
    changelog_note="Source of the version number: the #property version directive in mql5/Panel_Risk.mq5.",
    demo_assets=True))

bundles.append(build(
    JOURNAL,
    files_note=ex5_note(JOURNAL) +
    "screenshots/     NO SCREENSHOT OF THIS PANEL HAS BEEN PRODUCED. Read\n"
    "                 screenshots/README.txt and the [SCREENSHOTS] block of listing.txt. The capture\n"
    "                 is a human step before upload and is not faked here.\n\n",
    changelog_note="Source of the version number: the #property version directive in mql5/Panel_Journal.mq5.",
    demo_assets=False))

bundles.append(build(
    ENF,
    files_note=ex5_note(ENF) +
    "screenshots/     NO SCREENSHOT OF THIS PANEL HAS BEEN PRODUCED. Read\n"
    "                 screenshots/README.txt and the [SCREENSHOTS] block of listing.txt. The capture\n"
    "                 must show the panel with a record file present, and is a human step before\n"
    "                 upload. It is not faked here.\n\n",
    changelog_note="Source of the version number: the #property version directive in mql5/Panel_Enforcement.mq5.",
    demo_assets=False))

bundles.append(build(
    NEWS,
    files_note=ex5_note(NEWS) +
    "screenshots/     NO SCREENSHOT OF THIS PANEL HAS BEEN PRODUCED. Read\n"
    "                 screenshots/README.txt and the [SCREENSHOTS] block of listing.txt. Note also\n"
    "                 that the calendar path is forbidden in the Strategy Tester, so the capture can\n"
    "                 only be taken on a live chart. It is a human step and is not faked here.\n\n",
    changelog_note="Source of the version number: the #property version directive in mql5/Panel_News.mq5.",
    demo_assets=False))

d = build(
    SYS,
    files_note=(
        "PRODUCT PAYLOAD\n\n"
        "src/mql5bots/system/chassis.py      the governance chassis (Python)\n"
        "src/mql5bots/system/console.py      the operator console (Python)\n"
        "tools/verification_report.py        the verification report (Python)\n"
        "mql5/include/RiskGovernance.mqh     the MQL5 include header shape of the chassis\n"
        "mql5/panel/RiskGovernancePanel.mq5  the MQL5 panel shape of the chassis\n"
        "Panel_Core.ex5                      the console's shared panel shell, bundled here and not\n"
        "                                    sold separately\n"
        "Panel_Journal.ex5, Panel_News.ex5, Panel_Risk.ex5\n"
        "                                    the console's three panel tabs\n\n"
        "There is NO compiled EX5 or EX4 for the chassis, the console or the verification report.\n\n"
        "screenshots/                        the programme's demo renders (copied from docs/demo/),\n"
        "                                    with a note stating what they are and what they are NOT.\n"
        "                                    They are not a capture of this product: they show a\n"
        "                                    withheld bot's recorded trade, so they must not be\n"
        "                                    uploaded. A compliant capture is a human step.\n\n"
        + SYS_ADMISSION + "\n"),
    changelog_note=("Components: the governance chassis, the operator console, the verification report, "
                    "the MQL5 include header and the MQL5 panel shape."),
    demo_assets=True)
for name in ("Panel_Core.ex5", "Panel_Journal.ex5", "Panel_News.ex5", "Panel_Risk.ex5"):
    p = os.path.join(d, name)
    copy(os.path.join(MQL5, name), p)
    wrote(p)
os.makedirs(os.path.join(d, "src", "mql5bots", "system"), exist_ok=True)
p = os.path.join(d, "src", "mql5bots", "system", "chassis.py")
copy(os.path.join(REPO, "src", "mql5bots", "system", "chassis.py"), p)
wrote(p)
p = os.path.join(d, "src", "mql5bots", "system", "console.py")
copy(os.path.join(REPO, "src", "mql5bots", "system", "console.py"), p)
wrote(p)
os.makedirs(os.path.join(d, "tools"), exist_ok=True)
p = os.path.join(d, "tools", "verification_report.py")
copy(os.path.join(REPO, "tools", "verification_report.py"), p)
wrote(p)
os.makedirs(os.path.join(d, "mql5", "include"), exist_ok=True)
os.makedirs(os.path.join(d, "mql5", "panel"), exist_ok=True)
p = os.path.join(d, "mql5", "include", "RiskGovernance.mqh")
copy(os.path.join(REPO, "mql5", "include", "RiskGovernance.mqh"), p)
wrote(p)
p = os.path.join(d, "mql5", "panel", "RiskGovernancePanel.mq5")
copy(os.path.join(REPO, "mql5", "panel", "RiskGovernancePanel.mq5"), p)
wrote(p)
bundles.append(d)

# ------------------------------------------------------------------- record
os.makedirs(OUT, exist_ok=True)
manifest = []
for b in bundles:
    files = []
    for root, _dirs, names in os.walk(b):
        for n in sorted(names):
            fp = os.path.join(root, n)
            files.append({
                "path": os.path.relpath(fp, REPO),
                "bytes": os.path.getsize(fp),
                "sha256": sha256(fp),
            })
    manifest.append({"bundle": os.path.relpath(b, REPO), "file_count": len(files), "files": files})

# ------------------------------------------------------- preserved (not generated) report
# Every file that existed under dist/ before this run and was NOT regenerated by it. These
# are the files the old generator silently deleted. They are preserved now, and listed here
# so their survival is visible rather than silent.
preserved = sorted(
    p for p in (BEFORE - GENERATED) if not p.startswith("dist/_generator/")
)

print("")
print("PRESERVED - existed before this run, not generated by this script, NOT deleted:")
for p in preserved:
    print("  " + p)
print("preserved files: " + str(len(preserved)))
if not preserved:
    print("  (none - every file under dist/ was regenerated by this run)")

record = {
    "unit": "S1",
    "wave": "WAVE_SHIP",
    "deliverable": "the upload bundle, one directory per product, with the exact submission text per field",
    "command": "env -u PYTHONPATH /usr/bin/python3 dist/_generator/build_ship_bundles.py",
    "cwd": REPO,
    "products_and_prices_usd": {
        "Panel_Risk": 49, "Panel_Journal": 39, "Panel_News": 79,
        "Panel_Enforcement": 59, "System_A_B": 39,
    },
    "upload_sequence": {
        "order": ["Panel_Journal", "Panel_Risk", "Panel_Enforcement", "Panel_News"],
        "excluded": "System_A_B",
        "rule": ("the acquisition surface, the lowest-priced listing, goes first: the lowest price "
                 "carries the least purchase friction, so it is the fastest path to a first sale, and "
                 "a paid listing accrues the reviews every later price step depends on."),
        "why_each": {
            "Panel_Journal": "39 USD, the acquisition surface and the lowest price of the four.",
            "Panel_Risk": "49 USD, the flagship, in the highest-volume category measured; goes second so it does not open on a zero-review account profile.",
            "Panel_Enforcement": "59 USD, carries the enforcement-record differentiator; shares the risk-management category with Panel_Risk, which by then has reviews.",
            "Panel_News": "79 USD, the hardest sell (blocks where the category leader trades); its category anchors highest, so it waits for the review base.",
        },
    },
    "seller_account": {
        "state": "CONFIRMED READY by the owner this turn: a verified MQL5 seller account exists and is ready to submit.",
        "note": ("Seller registration, identity check and KYC are therefore no longer blockers. They were "
                 "the asked-not-assumed item in the wave brief. Moderation is still the operator's and "
                 "is not claimed."),
    },
    "field_limits_verified": {
        "product_name": {
            "limit": NAME_LIMIT, "verified": True,
            "source": "MetaTrader 5 Help, How to Become a Seller, Name field",
            "quote": ("A product name should start with a capital letter and be clear for "
                      "non-professionals. Only Latin characters and numbers are allowed. The length "
                      "should not exceed 50 characters. Do not insert the version number."),
            "action": ("every PRODUCT NAME block is within 50 characters and states its count. "
                       "The names carried by the generator are unit S6's (WAVE_SHIP), read from the "
                       "bundle listing.txt: MT5 Read Only Risk Panel with Live Loss; MT5 Read Only "
                       "Trade Journal Panel; MT5 Read Only News Blackout Panel; MT5 Read Only "
                       "Enforcement Record Panel; Verifiable Risk Governance for MT5."),
        },
        "short_description": {
            "limit": None, "verified": False,
            "finding": ("No short-description character limit is published in MetaTrader 5 Help or on "
                        "mql5.com that I could reach. Third-party submission drafts on live product "
                        "pages cite 100, 150, 160, 250, 255 and 300, so the limit is UNVERIFIED."),
            "action": ("every SHORT DESCRIPTION block states its exact character count, says the limit "
                       "is unverified, and supplies a fallback of at most 160 characters."),
        },
        "screenshots": {
            "verified": True,
            "source": "MetaTrader 5 Help, How to Become a Seller",
            "quote": ("The required screenshot size is 640 * 480 pixels. You can upload up to 12 "
                      "images. Text in the screenshots should be in English."),
            "gap": ("the settled requirement is at least 720 pixels on one side (MQL5 articles 385 "
                    "and 999); the MetaTrader 5 Help page still says 640 x 480 and the two disagree. "
                    "No compliant capture exists yet, so a capture is a human step. The only image "
                    "assets on disk are the three demo renders, which are the wrong subject and are "
                    "not used."),
        },
        "logo": {
            "verified": True,
            "source": "MetaTrader 5 Help, How to Become a Seller",
            "quote": "You will need images with three different sizes: 200x200, 140x140 and 60x60.",
            "gap": ("unit S6 (WAVE_SHIP) produced 15 logo PNGs at 200x200, 140x140 and 60x60 under "
                    "dist/<Product>/assets/, one set per bundle (see docs/ASSET_SPEC.md). The "
                    "generator deletes nothing under dist/, so that set survives a rebuild."),
        },
        "tags": {
            "verified": True,
            "finding": ("the documented submission form lists Name, Product category, Account type, "
                        "Type, Utility type, Price, activations, Logo, Description, Screenshots and "
                        "Version. It documents no tags or keywords field."),
            "action": "a TAGS / KEYWORDS block is supplied for description text and search, and says it is not a dedicated field.",
        },
        "category_tree": {
            "verified": True,
            "source": "MQL5 Market utility browse filter (mql5.com/en/market/mt5/utility)",
            "utility_types": ["Order management", "Risk management", "Chart management", "Informers",
                              "Data export", "Graphical objects", "Analyzers", "Panels", "Games"],
            "chosen": {
                "Panel_Risk": "Market > MetaTrader 5 > Utilities > Risk management",
                "Panel_Journal": "Market > MetaTrader 5 > Utilities > Analyzers",
                "Panel_News": "Market > MetaTrader 5 > Utilities > Informers",
                "Panel_Enforcement": "Market > MetaTrader 5 > Utilities > Risk management",
                "System_A_B": "Market > MetaTrader 5 > Libraries",
            },
        },
    },
    "source_requirement_verification": {
        "question": "does any marketplace category require the .mq5 source in the bundle",
        "answer": "no",
        "citation_rule": ("Rules of Using the Market Service, IV.1: The Product offered through the "
                          "Market service can be provided only as a compiled file with the EX5/EX4 "
                          "extension."),
        "citation_publish_guide": ("MQL5 article How to publish a product on the Market, Versions "
                                   "section: upload the compiled product file, EX4 or EX5. You can "
                                   "upload only one compiled EX5 file. A product can only be presented "
                                   "as one EX4 or EX5 file."),
        "citation_compiler": ("MetaEditor Help, Compilation: Only files compiled under X64 Regular can "
                              "be uploaded to the Market."),
        "conclusion": ("The marketplace accepts a compiled EX5 only and accepts no source for any "
                       "category. No .mq5 is included in any bundle. Including it would not make a "
                       "bundle more uploadable."),
    },
    "panel_core": {
        "sold_separately": False,
        "bundled_into": "System_A_B",
        "why": ("Panel_Core is the shared panel shell. docs/LAUNCH_PLAN.md: it is plumbing and is not "
                "a product alone. docs/SYSTEM_A_CONSOLE.md: the console integrates Panel_Core with "
                "Panel_Journal, Panel_News and Panel_Risk. It is therefore bundled into the System A+B "
                "bundle and has no bundle of its own."),
    },
    "commission": {
        "rule": "Rules of Using the Market Service, VII.4: the 20% commission fee is charged automatically.",
        "basis": "flat 20 percent",
        "worked": {"49": 39.20, "39": 31.20, "79": 63.20, "59": 47.20},
        "note": ("49 USD nets 39.20 USD; 39 nets 31.20; 79 nets 63.20; 59 nets 47.20. These net "
                 "figures are recorded here only. They are deliberately NOT in any listing.txt or any "
                 "other buyer-facing file in any bundle."),
    },
    "removal_risk_rules_applied": {
        "IV.3": ("No superlative, no guarantee, no promise or hint of profits in the name, the "
                 "description or the screenshot copy. Words such as ultimate, dominating, best, "
                 "guaranteed, profitable and any win-rate claim as a claim are absent from every "
                 "listing.txt. Metric NAMES the panels display (Win rate, Profit factor, Gross "
                 "profit) are labels, not claims, and are kept."),
        "no_competitor_figures": ("Competitor prices and review counts are structural context for the "
                                  "seller and are NOT in buyer-facing copy. No comparison with another "
                                  "seller's product is claimed."),
        "read_only_stated": ("Every listing.txt states plainly that the product places no order and has "
                             "no order path. Verified true: 0 real order-path lines across the five "
                             "panels."),
        "demo_shows_a_loss": ("The demo renders show a real position in the red, not a winner, and are "
                              "labelled a render from measured data, not a live capture. They remain the "
                              "wrong subject for a read-only panel listing and are not used."),
        "no_economics": "No revenue, CAC, LTV, retention or unit-economics figure anywhere.",
        "no_moderation_claim": ("No file claims a moderation pass. Every README and listing.txt states "
                                "that only the marketplace operator can pass moderation."),
        "no_net_figure_in_buyer_copy": ("The net-of-commission figures live only in this record, not in "
                                        "any bundle file."),
        "ascii_only": ("listing.txt files are ASCII only, to avoid the rule against special characters, "
                       "icons and emojis."),
    },
    "known_gaps_stated_not_hidden": [
        "No compliant screenshot exists for any of the five bundles. Each carries an honest notice and a per-product capture brief (the [SCREENSHOTS] block of its listing.txt) instead of a substituted image. A screenshot is a human step before upload.",
        "The only image assets on disk are the three demo renders (1650 x 990 and 768 x 768 pixels). They show a withheld bot's recorded trade and are the wrong subject for a read-only panel listing; they are not used and must not be uploaded. The settled screenshot spec is at least 720 pixels on one side (MQL5 articles 385 and 999); the MetaTrader 5 Help page's 640 x 480 is the older, conflicting form, flagged for the operator to confirm at submit time.",
        "CLOSED (unit S6, WAVE_SHIP): 15 logo PNGs now exist at the published sizes (200x200, 140x140 and 60x60) under dist/<Product>/assets/, one set per bundle. The generator deletes nothing under dist/, so they survive a rebuild.",
        "System_A_B has no compiled EX5 or EX4: its payload is Python plus an MQL5 include header, and the MQL5 panel shape has never been compiled. Rules I.1 and IV.1 admit only compiled MQL5/MQL4 programs, so this bundle cannot be uploaded to the MQL5 Market service as assembled. It needs another channel or a compiled MQL5 wrapper.",
        "CLOSED (unit S5, WAVE_SHIP): every mql5/Panel_*.mq5 carried a #property link to an external site (https://a2zsoc.com), and Panel_Core.mq5, Panel_Journal.mq5 and Panel_News.mq5 each carried two #property copyright lines. Rule IV.10 forbids links to third-party resources and names the exact pattern (custom panels with links to third-party resources); two copyright lines in one property block is a defect. S5 removed the external link and the duplicate copyright from all five panels, recompiled them (MetaEditor: 0 errors, 0 warnings each) and re-ran this generator. The .ex5 shipped in these bundles now contain neither the external link nor a duplicate copyright: the strings a2zsoc and Ahmed Hassan are absent from every .ex5, and Apex Growth Systems LLC appears once per .ex5.",
        "The short-description character limit is UNVERIFIED: no authoritative published value was found, so each SHORT DESCRIPTION block states its count and supplies a 160-character fallback.",
        "The Type field (Expert Advisor, Indicator or Script) has no panel option. Expert Advisor was chosen for the four panels because they are continuously loaded .mq5 programs; confirm it at submit time.",
        "The .ex5 files are not byte-reproducible, so the recorded SHA-256 values identify these exact builds only, not the sources.",
        "No panel was attached to a chart, no Strategy Tester pass was made, and no account was traded. Every listing.txt states this in its evidence boundary.",
    ],
    "test_gate": {
        "canonical": "env -u PYTHONPATH /usr/bin/python3 -m pytest",
        "baseline": "2307 passed, 6 skipped, 1 xfailed",
        "run_by_this_unit": False,
        "why": ("This unit writes only files under dist/ and out/wave_ship/. It changes no Python, "
                "MQL5 or test source, so the suite result is unaffected. The gate was not re-run in "
                "the foreground because a full-suite run exceeds the tool timeout and must be "
                "backgrounded."),
    },
    "non_destructive_contract": {
        "remedy": "(b) PRESERVE every file the generator did not itself generate.",
        "what_changed": ("build() no longer rmtree's the bundle directory. It creates the directory "
                         "if absent, writes only its own files in place, and deletes nothing under "
                         "dist/. The old fresh(d) helper is gone."),
        "why_b_not_a_or_c": ("(a) generating the QUICKSTARTs from embedded text fixes one file type "
                             "only; the next unrecognised file type would still be deleted. (c) "
                             "failing loudly on an unexpected file would refuse to run in the normal "
                             "case, because the screenshots and the QUICKSTARTs are legitimately "
                             "extra files. (b) fixes the class for every file type and keeps the "
                             "generator usable."),
        "loud_not_silent": ("every file present before a run and not regenerated by it is listed "
                            "under PRESERVED at the end of the run and recorded in the "
                            "preserved_not_generated field below, so an unrecognised file is neither "
                            "destroyed nor silently kept."),
        "defect_history": ("a rebuild had silently deleted unit S6's 15 logo PNGs, unit T1's five "
                           "screenshots and unit T2's five QUICKSTART.txt across three separate "
                           "units. S7 had special-cased dist/*/assets/ only; this unit replaced that "
                           "special case with the general rule."),
    },
    "preserved_not_generated": {
        "count": len(preserved),
        "paths": preserved,
    },
    "bundles": manifest,
}

with open(os.path.join(OUT, "S1.json"), "w", encoding="ascii") as fh:
    json.dump(record, fh, indent=2, sort_keys=False)
    fh.write("\n")

for s in (RISK, JOURNAL, NEWS, ENF, SYS):
    print("%-18s name=%2d  short_main=%3d  short_alt=%3d" % (
        s["product"], len(s["name"]), len(s["short_main"]), len(s["short_alt"])))
print("built " + str(len(bundles)) + " bundles")
for m in manifest:
    print("  " + m["bundle"] + ": " + str(m["file_count"]) + " files")
print("record: out/wave_ship/S1.json")
