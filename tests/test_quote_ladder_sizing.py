"""
TDD contract for `Apex_QuoteLadder`'s ENTRY path — the path that decides whether the bot can
open a position at all.

MEASURED DEFECT (WAVE_POLISH item H1)

The EA opened 0 trades in all 28 measured years, so its record carries `net = None` and
MaxDD = not measured. Its own header states that the Python reference
(`src/mql5bots/quote_ladder.py`, NOT modified by this unit) measures 395 trades / -20.0% on the
synthetic fixture, so the port does not reproduce the reference.

The cause was MEASURED out of the MT5 Strategy Tester's own agent log, not guessed. Two
independent blockers, both in this file's entry path:

 1. FILLING MODE. `SendEntry()` builds an `MqlTradeRequest` with `ZeroMemory()` and never sets
    `req.type_filling`. The field therefore keeps the zero value, `ORDER_FILLING_FOK`, and every
    entry on a symbol that does not advertise FOK is refused by the server. Measured on
    `US500,D1` 2024-2025 (Model=1, 1:1, $10,000) where the quoted ladder IS reached:
        251,946 x  `SendEntry rejected retcode=10030`   (TRADE_RETCODE_INVALID_FILL)
    and a final balance of 10,000.00 — an EMPTY BOOK with 251,946 refused orders behind it.

 2. LADDER SCALE (not fixable here without re-parameterising, and reported as such). The quoted
    spread is the reference's absolute price-unit constant 1.290770, so on EURUSD (price ~1.10)
    the bid and ask sit +-58% of price away and no bar can ever reach them. Measured on
    `EURUSD,H1` 2024-Q1 over 364,214 ticks: 0 touches on both sides, 0 entries attempted.

WHAT THIS SUITE BINDS

The Strategy Tester cannot be driven from pytest, so the binding is a TRANSLATION of the EA's
entry path out of `mql5/Apex_QuoteLadder.mq5`, driven by the numeric inputs READ OUT OF THE
SOURCE and by the account/symbol state the tester actually serves (recorded in
`out/wave_30y/Y1.json` and re-measured in the agent log). A mirror is not the EA; the source
extraction is what keeps the two honest about the same numbers — the device
`tests/test_quote_ladder_ea.py` already uses for the quoting path.

Iron rules honoured: nothing is weakened to reach green; `None` stays NOT MEASURED and a
measured zero stays 0.00; no performance claim is made or implied.
"""
from __future__ import annotations

import math
import os
import re

import pytest

from harness.market import golden_bars
from mql5bots.quote_ladder import QuoteLadder

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EA_PATH = os.path.join(REPO_ROOT, "mql5", "Apex_QuoteLadder.mq5")

REFERENCE = QuoteLadder()          # the reference's constructor defaults, unmodified


# --------------------------------------------------------------------------- source extraction


def _source() -> str:
    with open(EA_PATH, "r", encoding="utf-8") as fh:
        return fh.read()


def _input_double(src: str, name: str) -> float:
    m = re.search(r"input\s+double\s+%s\s*=\s*([0-9.]+)\s*;" % re.escape(name), src)
    assert m is not None, "EA must declare input double %s" % name
    return float(m.group(1))


_SRC = _source()
EA_RISK = _input_double(_SRC, "InpMaxRiskPerTrade")
EA_MAX_LOT = _input_double(_SRC, "InpMaxLot")
EA_MIN_SPREAD = _input_double(_SRC, "InpMinSpread")
EA_GAMMA = _input_double(_SRC, "InpGamma")
EA_K = _input_double(_SRC, "InpK")

# The reference's constructor defaults, which the EA mirrors (asserted in
# tests/test_quote_ladder_ea.py). Asserted here too: the mirrors below are only mirrors of the
# EA if these are the reference's numbers.
assert EA_MIN_SPREAD == REFERENCE.min_spread
assert EA_GAMMA == REFERENCE.gamma
assert EA_K == REFERENCE.k


# --------------------------------------------------------------------------- the served symbols
#
# Symbol rules as the tester reports them (read from the EA's own diagnostic line in the agent
# log, 20261017: `pt=... tickval=... minlot=... step=... mpl=...`).
class Symbol:
    def __init__(self, name, point, tick_value, step, min_lot, max_lot, contract, leverage,
                 filling_mask):
        self.name = name
        self.point = point
        self.tick_value = tick_value
        self.step = step
        self.min_lot = min_lot
        self.max_lot = max_lot
        self.contract = contract
        self.leverage = leverage
        self.filling_mask = filling_mask       # SYMBOL_FILLING_MODE bitmask

    def margin_per_lot(self, price: float) -> float:
        return price * self.contract / float(self.leverage)


# SYMBOL_FILLING_FOK == 1, SYMBOL_FILLING_IOC == 2.
EURUSD = Symbol("EURUSD", point=1e-5, tick_value=1.0, step=0.01, min_lot=0.01, max_lot=100.0,
                contract=100_000.0, leverage=1, filling_mask=1 | 2)
US500 = Symbol("US500", point=0.01, tick_value=0.01, step=0.1, min_lot=0.1, max_lot=100.0,
               contract=1.0, leverage=1, filling_mask=2)          # IOC only: FOK is NOT offered
DEPOSIT = 10_000.0


# --------------------------------------------------------------------------- the EA's entry path
# Translated from mql5/Apex_QuoteLadder.mq5. Every early `return 0.0` in the source has its
# counterpart here, and so does every `MathFloor(... / step) * step`.

def margin_cap_lots(equity: float, free_margin: float, price: float,
                    margin_per_lot: float, step: float) -> float:
    """Translation of MarginCapLots()."""
    if free_margin <= 0.0:
        free_margin = equity                 # no free-margin reading: fall back to equity
    if free_margin <= 0.0:
        return 0.0
    if price <= 0.0:
        return 0.0
    budget = free_margin * 0.90
    if margin_per_lot <= 0.0:                # OrderCalcMargin failed, or answered 0
        return 0.0
    cap = budget / margin_per_lot
    if step > 0.0:
        cap = math.floor(cap / step) * step
    return cap


def risk_based_lots(equity: float, stop_points: float, symbol: Symbol, price: float,
                    free_margin: float) -> float:
    """Translation of RiskBasedLots()."""
    if stop_points <= 0.0 or equity <= 0.0:
        return 0.0
    if symbol.tick_value <= 0.0:
        return 0.0
    lots = (equity * EA_RISK) / (stop_points * symbol.tick_value)
    if symbol.step > 0.0:
        lots = math.floor(lots / symbol.step) * symbol.step
    lots = min(lots, EA_MAX_LOT)                                   # absolute lot ceiling
    if symbol.max_lot > 0.0:
        lots = min(lots, symbol.max_lot)
    lots = min(lots, margin_cap_lots(equity, free_margin, price,
                                     symbol.margin_per_lot(price), symbol.step))
    return 0.0 if lots < symbol.min_lot else lots                  # below broker min -> no trade


def ea_stop_points(ref: float, sigma: float, symbol: Symbol) -> float:
    """The EA's own stop distance (OnTick): the inventory cap distance doubles as the stop."""
    return max(EA_MIN_SPREAD, sigma * ref) / symbol.point


def ea_ladder_spread(sigma: float, horizon: float = 0.5) -> float:
    """The EA's own quoting arithmetic (HalfSpread/LadderSpread), translated from the source."""
    half = 0.5 * (EA_GAMMA * sigma * sigma * horizon
                  + (2.0 / EA_GAMMA) * math.log(1.0 + EA_GAMMA / EA_K))
    return max(EA_MIN_SPREAD, 2.0 * half)


# --------------------------------------------------------------------------- filling mode
#
# ORDER_FILLING_FOK == 0, ORDER_FILLING_IOC == 1, ORDER_FILLING_RETURN == 2.
# `ZeroMemory(req)` leaves `req.type_filling == 0 == ORDER_FILLING_FOK`, and the server refuses
# any request whose filling mode the symbol does not advertise:
#     TRADE_RETCODE_INVALID_FILL == 10030.
FOK, IOC, RETURN = 0, 1, 2
SUPPORTED_BITS = {FOK: 1, IOC: 2, RETURN: 4}


def _chosen_filling(src: str):
    """The filling mode the EA's SendEntry() would put on the request, read from the source.

    `None` means the field is never written, so the request carries `ZeroMemory`'s zero —
    ORDER_FILLING_FOK — no matter what the symbol advertises.
    """
    if not re.search(r"req\s*\.\s*type_filling\s*=", src):
        return None
    if (re.search(r"SYMBOL_FILLING_MODE", src)
            and re.search(r"SYMBOL_FILLING_FOK", src)
            and re.search(r"SYMBOL_FILLING_IOC", src)
            and re.search(r"ORDER_FILLING_RETURN", src)):
        return "selected-from-symbol"
    return "hardcoded"


def request_accepted(symbol: Symbol, chosen) -> bool:
    """The server's rule, as the tester enforced it (measured: 251,946 x retcode 10030)."""
    if chosen is None:
        mode = FOK                       # MqlTradeRequest's zero value
    elif chosen == "selected-from-symbol":
        mode = FOK if symbol.filling_mask & SUPPORTED_BITS[FOK] else IOC
    else:
        mode = FOK
    return bool(symbol.filling_mask & SUPPORTED_BITS[mode])


# =========================================================================== the contracts


def test_the_entry_path_selects_a_filling_mode_the_symbol_accepts():
    """THE MEASURED DEFECT. 251,946 entries were refused with retcode 10030 on US500.

    `SendEntry()` must set `req.type_filling` from the symbol's advertised modes. Leaving the
    request at `ZeroMemory`'s default asks for FOK on a symbol that only offers IOC, and the
    server refuses every single entry — an empty book with no visible cause.
    """
    chosen = _chosen_filling(_SRC)
    assert chosen == "selected-from-symbol", (
        "SendEntry() leaves req.type_filling at ZeroMemory's default (ORDER_FILLING_FOK); on a "
        "symbol that does not advertise FOK every entry is refused with retcode 10030 "
        "(TRADE_RETCODE_INVALID_FILL) -- measured 251,946 refusals on US500,D1 2024-2025 with a "
        "final balance of 10,000.00. chosen=%r" % (chosen,))


def test_the_mirrored_request_is_accepted_on_both_served_symbols():
    """The mirror of the EA's request must be ACCEPTED by both symbols the fleet serves.

    US500 advertises IOC only (the measured case); EURUSD advertises both. A request the symbol
    cannot fill is a trade the bot cannot take, whatever its sizing says.
    """
    chosen = _chosen_filling(_SRC)
    assert request_accepted(US500, chosen) is True, (
        "the EA's request would be refused on US500 (IOC-only): retcode 10030, the measured "
        "251,946 refusals")
    assert request_accepted(EURUSD, chosen) is True


def test_the_ea_sizes_a_tradeable_position_on_both_served_symbols():
    """The sizing path is NOT the blocker — measured, and asserted so it stays that way.

    Tester ground truth (agent log 20261017): EURUSD cap=0.0800 lots=0.010000; US500
    cap=259.6000 lots=1.000000. `MarginCapLots` never returns 0.0 at 1:1 leverage on a $10,000
    account, and `RiskBasedLots` returns a legal, step-aligned lot on both symbols.
    """
    cases = ((EURUSD, 1.10, 1e-4, 0.01), (US500, 6929.40, 0.00547715, 1.0))
    for symbol, ref, sigma, expect in cases:
        stop_points = ea_stop_points(ref, sigma, symbol)
        lots = risk_based_lots(DEPOSIT, stop_points, symbol, price=ref, free_margin=DEPOSIT)
        assert lots == pytest.approx(expect), (
            "%s: sizing must return %s lots (measured), got %s" % (symbol.name, expect, lots))
        assert lots >= symbol.min_lot
        assert abs(round(lots / symbol.step) - lots / symbol.step) < 1e-9, "not on the lot step"


def test_the_ea_never_sizes_above_its_risk_cap():
    """Risk-first sizing is a FLEET invariant, and it is why a zero is sometimes the right answer.

    When the risk budget cannot fund one broker lot step at the stop distance, `RiskBasedLots`
    returns 0.0 — no trade. That refusal is CORRECT (trading the broker minimum there would risk
    far more than `InpMaxRiskPerTrade`), so it is asserted as the contract rather than fixed.
    """
    for stop_points in (100.0, 1_000.0, 10_000.0, 100_000.0, 963_454.8):
        lots = risk_based_lots(DEPOSIT, stop_points, EURUSD, price=1.10, free_margin=DEPOSIT)
        if lots == 0.0:
            continue
        risk = lots * stop_points * EURUSD.tick_value
        assert risk <= DEPOSIT * EA_RISK + 1e-9, (
            "sized %.4f lots at a %.0f-point stop = $%.2f risk on a $%.0f account, above the "
            "%.2f%% cap" % (lots, stop_points, risk, DEPOSIT, EA_RISK * 100.0))


def test_the_quoted_ladder_is_reachable_on_the_instrument_the_reference_is_calibrated_for():
    """The second blocker, stated as a measurement rather than hidden.

    The quoted spread is the reference's ABSOLUTE price-unit constant, so it is a small fraction
    of price only on the price scale the reference's own data has (SP500, ~2000-6900). Measured
    reachability: on `US500,D1` the ask IS reached (`touchS=1`); on `EURUSD,H1` neither side is
    reached in 364,214 ticks, because the spread is 5,867 bps of a 1.10 price.
    """
    spread = ea_ladder_spread(1e-4)
    assert spread / 6929.40 * 10_000.0 < 10.0, "unreachable on the reference's own price scale"
    assert spread / 1.10 * 10_000.0 > 1000.0, (
        "the same absolute spread is thousands of bps of an EURUSD price -- the reason a EURUSD "
        "run cannot fill, recorded so it is never mistaken for a 0.00% performance")


def test_the_sizing_contract_is_not_a_profitability_claim():
    """Honesty guard: this suite binds the ENTRY path only. It asserts nothing about P&L, and the
    reference it binds to is a measured LOSER (395 trades, -20.0%)."""
    assert REFERENCE.requires_intrabar_range is True
    assert REFERENCE.limits.max_risk_per_trade == pytest.approx(EA_RISK)
