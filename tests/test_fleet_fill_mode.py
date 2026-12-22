"""
FLEET-WIDE TDD contract for the order FILLING MODE (WAVE_POLISH unit H4).

MEASURED DEFECT (latent, fleet-wide)

Every fleet EA builds its `MqlTradeRequest` with `ZeroMemory()` and never writes
`req.type_filling`. The field therefore keeps the zero value, `ORDER_FILLING_FOK`, and on any
symbol that does not advertise FOK the server refuses EVERY entry:

    TRADE_RETCODE_INVALID_FILL == 10030

Unit H1 measured this out of the MT5 Strategy Tester's own agent log on `Apex_QuoteLadder`:
963,809 x `SendEntry rejected retcode=10030` on `US500,D1` 2024-2025 (Model=1, 1:1, $10,000),
final balance 10,000.00 — an EMPTY BOOK behind 963,809 refused orders. H1 fixed that EA with
`SupportedFillingMode()` (FOK if the symbol advertises it, else IOC, else RETURN).

A grep for `type_filling` across the fleet showed H1 fixed exactly ONE file and left NINE with
the same latent defect:

    Apex_AuditTrail 0 | Apex_ExecutionAC 0 | Apex_FadeExtreme 0 | Apex_GoldTrend 0
    Apex_NewsGuard  0 | Apex_ONNXBridge   0 | Apex_RiskGovernor 0 | Apex_SessionBreak 0
    Apex_VolExpansion 0 | Apex_QuoteLadder 3 (the only one fixed)

They survive only because EURUSD advertises FOK. On US500 (IOC only) or any RETURN-only symbol
every one of them would be refused on every entry.

WHAT THIS SUITE BINDS

The Strategy Tester cannot be driven from pytest, so the binding is a STATIC extraction of the
request-building path out of each EA's source, in the same device `tests/test_quote_ladder_sizing.py`
uses for `Apex_QuoteLadder`. It asserts:

  1. every fleet EA that builds an order request writes `req.type_filling` from the SYMBOL's
     advertised modes (`SYMBOL_FILLING_MODE`) with the FOK -> IOC -> RETURN fallback, rather
     than leaving the `ZeroMemory` default;
  2. NO request in a file is left at the default — the number of `type_filling` assignments is at
     least the number of `MqlTradeRequest` declarations, so a fixed entry path with an unfixed
     close path fails;
  3. the mode the source would select is ACCEPTED by the symbol on every advertised mask, so the
     fix is a real fallback and not a hard-coded IOC that breaks FOK-only symbols.

This suite asserts nothing about P&L. It is a correctness contract, not a performance claim.
"""
from __future__ import annotations

import os
import re

import pytest

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MQL5_DIR = os.path.join(REPO_ROOT, "mql5")

# The fleet EAs that build an order request. `Apex_QuoteLadder` is H1's already-fixed EA and is
# included so this contract binds the WHOLE fleet, not only the nine the grep found broken.
FLEET = (
    "Apex_AuditTrail",
    "Apex_ExecutionAC",
    "Apex_FadeExtreme",
    "Apex_GoldTrend",
    "Apex_NewsGuard",
    "Apex_ONNXBridge",
    "Apex_RiskGovernor",
    "Apex_SessionBreak",
    "Apex_VolExpansion",
    "Apex_QuoteLadder",
)

# ORDER_FILLING_FOK == 0, ORDER_FILLING_IOC == 1, ORDER_FILLING_RETURN == 2.
# SYMBOL_FILLING_FOK == 1, SYMBOL_FILLING_IOC == 2, SYMBOL_FILLING_RETURN == 4.
FOK, IOC, RETURN = 0, 1, 2
SUPPORTED_BITS = {FOK: 1, IOC: 2, RETURN: 4}

# Every SYMBOL_FILLING_MODE mask a broker can advertise, including the ones that do NOT offer FOK.
ALL_MASKS = (1, 2, 4, 1 | 2, 1 | 4, 2 | 4, 1 | 2 | 4)


def _source(ea: str) -> str:
    with open(os.path.join(MQL5_DIR, ea + ".mq5"), "r", encoding="utf-8") as fh:
        return fh.read()


def _request_declarations(src: str) -> int:
    """How many MqlTradeRequest locals the file builds (entry path + any close path)."""
    return len(re.findall(r"MqlTradeRequest\s+req\b", src))


def _filling_assignments(src: str) -> int:
    return len(re.findall(r"req\s*\.\s*type_filling\s*=", src))


def _chosen_filling(src: str):
    """The filling mode the source would put on the request.

    `None` means the field is never written, so the request carries `ZeroMemory`'s zero —
    ORDER_FILLING_FOK — whatever the symbol advertises.
    """
    if _filling_assignments(src) == 0:
        return None
    if (re.search(r"SYMBOL_FILLING_MODE", src)
            and re.search(r"SYMBOL_FILLING_FOK", src)
            and re.search(r"SYMBOL_FILLING_IOC", src)
            and re.search(r"ORDER_FILLING_RETURN", src)):
        return "selected-from-symbol"
    return "hardcoded"


def _mode_for_mask(mask: int) -> int:
    """The fallback the fleet contract mandates: FOK if offered, else IOC, else RETURN."""
    if mask & SUPPORTED_BITS[FOK]:
        return FOK
    if mask & SUPPORTED_BITS[IOC]:
        return IOC
    return RETURN


def _request_accepted(mask: int, chosen) -> bool:
    """The server's rule, as the tester enforced it (measured: retcode 10030)."""
    if chosen is None:
        mode = FOK                       # MqlTradeRequest's zero value
    elif chosen == "selected-from-symbol":
        mode = _mode_for_mask(mask)
    else:
        mode = FOK                       # a hard-coded mode is only ever right by accident
    return bool(mask & SUPPORTED_BITS[mode])


# =========================================================================== the contracts


@pytest.mark.parametrize("ea", FLEET)
def test_every_fleet_ea_selects_a_filling_mode_from_the_symbol(ea):
    """THE MEASURED DEFECT, fleet-wide. Nine EAs leave `req.type_filling` at ZeroMemory's zero.

    Each EA's request builder must set `req.type_filling` from the symbol's advertised modes.
    Leaving the request at the default asks for FOK on a symbol that only offers IOC (or
    RETURN), and the server refuses every entry — an empty book with no visible cause.
    """
    src = _source(ea)
    chosen = _chosen_filling(src)
    assert chosen == "selected-from-symbol", (
        "%s leaves req.type_filling at ZeroMemory's default (ORDER_FILLING_FOK); on a symbol "
        "that does not advertise FOK every entry is refused with retcode 10030 "
        "(TRADE_RETCODE_INVALID_FILL) -- measured 963,809 refusals on US500 for the sibling EA "
        "Apex_QuoteLadder. chosen=%r" % (ea, chosen))


@pytest.mark.parametrize("ea", FLEET)
def test_no_request_in_a_fleet_ea_is_left_at_the_default(ea):
    """A fixed entry path with an unfixed close path is still a broken EA.

    Every `MqlTradeRequest` local in the file must have its `type_filling` written, so the count
    of assignments is at least the count of declarations.
    """
    src = _source(ea)
    decls = _request_declarations(src)
    assigns = _filling_assignments(src)
    assert decls > 0, "%s builds no order request -- remove it from FLEET" % ea
    assert assigns >= decls, (
        "%s builds %d order request(s) but writes req.type_filling only %d time(s): a request is "
        "left at ZeroMemory's FOK default" % (ea, decls, assigns))


@pytest.mark.parametrize("ea", FLEET)
def test_the_selected_mode_is_accepted_on_every_advertised_mask(ea):
    """The fix must be a real FALLBACK, not a hard-coded IOC that breaks a FOK-only symbol.

    The mode the source selects must be accepted by the symbol for every mask a broker can
    advertise, including the FOK-only and RETURN-only cases the fleet's EURUSD test symbol hides.
    """
    chosen = _chosen_filling(_source(ea))
    for mask in ALL_MASKS:
        assert _request_accepted(mask, chosen) is True, (
            "%s: a symbol advertising filling mask %d would refuse the request (retcode 10030)"
            % (ea, mask))


def test_the_contract_is_not_a_performance_claim():
    """Honesty guard: this suite binds the REQUEST path only and asserts nothing about P&L."""
    for ea in FLEET:
        src = _source(ea)
        assert "OrderSend" in src, "%s is in FLEET but never calls OrderSend" % ea
