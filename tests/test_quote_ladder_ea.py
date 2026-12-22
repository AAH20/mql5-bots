"""
TDD contract for the Inventory-Capped Quote-Ladder EA (.mq5) — fleet bot #5.

Written BEFORE mql5/Quote_Ladder.mq5 exists. MetaEditor is absent from the fleet's normal
test path, so this suite binds the .mq5 to tested behaviour the only way available (see
harness/parity.py):

  1. structural parity — the EA carries every mandatory INVARIANT/handler, routes its single
     OrderSend through SendEntry(), and carries a BOOK-REF provenance line;
  2. numeric parity — the ladder constants (inventory cap, min spread, gamma, k) and the
     fleet risk caps are READ OUT OF THE .mq5 SOURCE and must equal the Python reference's;
  3. behavioural parity — a Python mirror of the .mq5's documented reservation-price /
     half-spread arithmetic, driven by the constants extracted from the source, must
     reproduce QuoteLadder.quote() exactly;
  4. honesty — the EA header must state the reference's MEASURED loss plainly, and a real
     run_e2e() of the reference must reproduce the figures the header quotes. No tuning, no
     profitability claim, no latency/HFT claim.

The mirror is not the EA. It is a translation of the EA's source-level algorithm, and the
constant extraction is what keeps the two honest about the same numbers.
"""
from __future__ import annotations

import math
import os
import re
from typing import Dict

import pytest

from harness.evaluate import run_e2e
from harness.market import golden_bars
from harness.parity import check_ea
from mql5bots.core import RiskLimits
from mql5bots.quote_ladder import QuoteLadder

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EA_PATH = os.path.join(REPO_ROOT, "mql5", "Apex_QuoteLadder.mq5")
COMPILE_SCRIPT = os.path.expanduser("~/knowledge/mt5-install/compile_mql5.sh")

REFERENCE = QuoteLadder()
REFERENCE_LIMITS = {"max_risk_per_trade": REFERENCE.limits.max_risk_per_trade}

# Banned in the EA source exactly as in tests/test_quote_ladder.py: this bot is spread
# capture with a hard inventory cap, never a latency product.
BANNED_CLAIMS = ("microsecond", "nanosecond", "ultra-low-latency", "hft", "colocation")


def _source() -> str:
    with open(EA_PATH, "r", encoding="utf-8") as fh:
        return fh.read()


def _input_double(src: str, name: str) -> float:
    m = re.search(r"input\s+double\s+%s\s*=\s*([0-9.]+)\s*;" % re.escape(name), src)
    assert m is not None, "EA must declare input double %s" % name
    return float(m.group(1))


def _input_int(src: str, name: str) -> int:
    m = re.search(r"input\s+int\s+%s\s*=\s*([0-9]+)\s*;" % re.escape(name), src)
    assert m is not None, "EA must declare input int %s" % name
    return int(m.group(1))


# ---------------------------------------------------------------- structural parity


def test_ea_source_exists():
    assert os.path.exists(EA_PATH), "mql5/Quote_Ladder.mq5 has not been written yet"


def test_ea_passes_the_parity_gate():
    """Every INVARIANT/handler present, OrderSend behind SendEntry(), cap <= reference."""
    assert check_ea(EA_PATH, reference_limits=REFERENCE_LIMITS) == []


def test_ea_routes_every_order_send_through_sendeentry():
    src = _source()
    assert "OrderSend(" in src
    assert "SendEntry(" in src
    # Exactly one OrderSend call: the SendEntry() wrapper. Nothing else may place an order,
    # including the inventory-cap close (which goes through the same wrapper).
    assert src.count("OrderSend(") == 1


def test_ea_carries_a_book_ref_provenance_line():
    assert re.search(r"//\s*BOOK-REF:\s*\S+", _source()) is not None


def test_ea_declares_the_required_handlers():
    src = _source()
    for handler in ("int OnInit(", "void OnTick(", "void OnDeinit("):
        assert handler in src, "missing required handler %s" % handler


# ---------------------------------------------------------------- numeric parity


def test_ladder_constants_match_the_python_reference():
    src = _source()
    ref_params = REFERENCE.params()
    assert _input_double(src, "InpInventoryCap") == pytest.approx(ref_params["inventory_cap"])
    assert _input_double(src, "InpMinSpread") == pytest.approx(ref_params["min_spread"])
    assert _input_double(src, "InpGamma") == pytest.approx(ref_params["gamma"])


def test_k_matches_the_python_reference():
    """QuoteLadder's k is 1.5 and is not in params(); the EA must still use the same value."""
    assert _input_double(_source(), "InpK") == pytest.approx(QuoteLadder().k)


def test_risk_caps_match_the_frozen_risk_limits():
    src = _source()
    lim = RiskLimits()
    assert _input_double(src, "InpMaxRiskPerTrade") == pytest.approx(lim.max_risk_per_trade)
    assert _input_double(src, "InpMaxDrawdown") == pytest.approx(lim.max_drawdown)
    assert _input_int(src, "InpMaxPositions") == lim.max_positions
    assert _input_double(src, "InpMaxLot") == pytest.approx(lim.max_lot)


def test_ea_does_not_widen_the_risk_cap():
    """A cap above the reference's must be impossible to ship (RiskLimitMismatch, not a pass)."""
    from harness.parity import RiskLimitMismatch
    src = _source()
    assert _input_double(src, "InpMaxRiskPerTrade") <= REFERENCE.limits.max_risk_per_trade + 1e-12
    wide = src.replace("input double InpMaxRiskPerTrade = 0.01;",
                       "input double InpMaxRiskPerTrade = 0.50;")
    assert wide != src, "fixture replacement must actually change the source"
    import tempfile
    with tempfile.TemporaryDirectory() as d:
        path = os.path.join(d, "Wide_Quote_Ladder.mq5")
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(wide)
        with pytest.raises(RiskLimitMismatch):
            check_ea(path, reference_limits=REFERENCE_LIMITS)


# ---------------------------------------------------------------- algorithm structure


def test_ea_defines_the_reservation_price_and_spread_helpers():
    src = _source()
    assert re.search(r"double\s+ReservationPrice\s*\(", src), "EA must define ReservationPrice()"
    assert re.search(r"double\s+LadderSpread\s*\(", src), "EA must define LadderSpread()"


def test_ea_skews_the_reservation_price_against_inventory():
    """reservation = mid - inventory * gamma * sigma^2 * horizon (Avellaneda-Stoikov)."""
    assert re.search(
        r"mid\s*-\s*inventory\s*\*\s*InpGamma\s*\*\s*sigma\s*\*\s*sigma\s*\*\s*horizon",
        _source())


def test_ea_enforces_the_inventory_cap_structurally():
    src = _source()
    assert re.search(r"MathAbs\s*\(\s*inventory\s*\)\s*>=\s*InpInventoryCap", src), \
        "the inventory cap must gate the decision"
    assert re.search(r"MathMax\s*\(\s*InpMinSpread\s*,\s*2\.0\s*\*\s*half", src), \
        "spread must be max(min_spread, 2*half)"


def test_ea_sizes_by_risk_and_never_above_the_reference_lot():
    """Fleet sizing policy: risk-based, hard-capped. The reference quotes 1.0 lot; the EA may
    be more conservative, never larger."""
    src = _source()
    assert re.search(r"RiskBasedLots\s*\(", src), "EA must size entries by risk"
    assert re.search(r"MathMin\s*\(\s*[A-Za-z_][A-Za-z0-9_]*\s*,\s*InpMaxLot\s*\)", src)


def test_ea_never_sends_a_naked_entry():
    """SendEntry() refuses lots<=0 or a non-positive stop distance on the entry path."""
    src = _source()
    assert re.search(r"stopDistancePoints\s*<=\s*0\.0", src)
    assert re.search(r"req\.sl\s*=\s*\(type\s*==\s*ORDER_TYPE_BUY\)", src)


# ---------------------------------------------------------------- behavioural parity (mirror)


def _mirror_quote(cap: float, min_spread: float, gamma: float, k: float, horizon: float,
                  mid: float, inventory: float, sigma: float) -> Dict[str, float]:
    """Python translation of the .mq5 ReservationPrice()/LadderSpread() arithmetic.

    Constants are passed in after extraction from the EA source, so this binds the EA's
    numbers rather than introducing a second reference.
    """
    if mid <= 0.0:
        raise ValueError("mid must be > 0")
    if sigma <= 0.0:
        raise ValueError("sigma must be > 0")
    if horizon <= 0.0:
        raise ValueError("horizon must be > 0")
    reservation = mid - inventory * gamma * sigma * sigma * horizon
    half = 0.5 * (gamma * sigma * sigma * horizon
                  + (2.0 / gamma) * math.log(1.0 + gamma / k))
    spread = max(min_spread, 2.0 * half)
    return {"reservation": reservation,
            "bid": reservation - spread / 2.0,
            "ask": reservation + spread / 2.0,
            "spread": spread}


def _mirror_from_source():
    src = _source()
    cap = _input_double(src, "InpInventoryCap")
    min_spread = _input_double(src, "InpMinSpread")
    gamma = _input_double(src, "InpGamma")
    k = _input_double(src, "InpK")
    m = re.search(r"double\s+horizon\s*=\s*([0-9.]+)", src)
    assert m is not None, "EA must declare the quoting horizon as a literal"
    horizon = float(m.group(1))

    def quote(mid: float, inventory: float, sigma: float) -> Dict[str, float]:
        return _mirror_quote(cap, min_spread, gamma, k, horizon, mid, inventory, sigma)
    return quote


def test_mirror_reproduces_the_reference_quote_exactly():
    """The EA's extracted constants + arithmetic must equal QuoteLadder.quote() output."""
    src = _source()
    quote = _mirror_from_source()
    ref = QuoteLadder(inventory_cap=_input_double(src, "InpInventoryCap"),
                      min_spread=_input_double(src, "InpMinSpread"),
                      gamma=_input_double(src, "InpGamma"),
                      k=_input_double(src, "InpK"))
    m = re.search(r"double\s+horizon\s*=\s*([0-9.]+)", src)
    horizon = float(m.group(1))
    for mid, inv, sigma in ((2000.0, 0.0, 0.02), (2000.0, 5.0, 0.02),
                            (2000.0, -5.0, 0.02), (2000.0, 2.0, 0.05),
                            (1234.5, -1.5, 0.008)):
        assert quote(mid, inv, sigma) == pytest.approx(
            ref.quote(mid=mid, inventory=inv, sigma=sigma, horizon=horizon),
            rel=1e-12, abs=1e-12)


def test_mirror_skews_with_inventory_and_widens_with_volatility():
    quote = _mirror_from_source()
    flat = quote(2000.0, 0.0, 0.02)
    long = quote(2000.0, 5.0, 0.02)
    short = quote(2000.0, -5.0, 0.02)
    assert long["bid"] < flat["bid"] and long["ask"] < flat["ask"]
    assert short["bid"] > flat["bid"] and short["ask"] > flat["ask"]
    assert quote(2000.0, 0.0, 0.05)["spread"] > quote(2000.0, 0.0, 0.005)["spread"]
    assert flat["ask"] > flat["bid"]


# ---------------------------------------------------------------- honesty gate


def test_header_states_the_measured_loss_plainly():
    """The reference loses on the fixture. The EA must say so, with the measured numbers."""
    src = _source()
    lowered = src.lower()
    assert "-0.2002" in src, "header must quote the measured total return"
    assert "395" in src, "header must quote the measured trade count"
    assert "loss" in lowered, "the loss must be named as a loss, not softened"
    assert re.search(r"not\s+tuned|never\s+tuned|deliberately\s+not\s+tuned", lowered), \
        "header must state the fixture was not tuned against"


def test_a_real_run_reproduces_the_figures_the_header_quotes():
    """The header's numbers are a claim; this is the run that backs it."""
    res = run_e2e(QuoteLadder, golden_bars())
    assert res.trades == 395
    assert res.metrics["total_return"] == pytest.approx(-0.2002, abs=5e-5)
    assert res.metrics["max_drawdown"] == pytest.approx(0.2002, abs=5e-5)
    assert res.risk_breaches == 0


def test_ea_source_makes_no_latency_or_hft_claim():
    src = _source().lower()
    for banned in BANNED_CLAIMS:
        assert banned not in src, "banned claim %r in Quote_Ladder.mq5" % banned


def test_ea_hardcodes_no_performance_constant():
    """No fabricated metric: any number the EA reports must be computed at runtime."""
    src = _source()
    for pat in (r"\bsharpe\s*=\s*-?\d+\.\d+",
                r"\bwin_?rate\s*=\s*\d+\.\d+",
                r"\blatency\s*=\s*\d+\.\d+"):
        assert re.search(pat, src, re.IGNORECASE) is None, \
            "hardcoded performance constant: %s" % pat


def test_ea_implements_on_deinit_cleanup():
    src = _source()
    body = src.split("void OnDeinit(", 1)[1]
    assert "PrintFormat" in body or "Print(" in body, "OnDeinit must report its teardown"


# ---------------------------------------------------------------- compile gate (opt-in)


@pytest.mark.skipif(os.environ.get("MQL5_COMPILE_TESTS") != "1",
                    reason="set MQL5_COMPILE_TESTS=1 to run the Wine/MetaEditor compile")
def test_ea_compiles_with_metaeditor():
    """Opt-in: compiling needs the Wine prefix, which is slow and host-memory-bound.

    BLOCKED as of this wave: the shared Wine prefix is wedged (a hung
    `rundll32 InstallHinfSection` blocks every Wine call, so `winepath` never returns and
    MetaEditor never starts). Compilation is deferred to a serialized fleet compile after
    the parent repairs the prefix. The subprocess timeout below exists so this opt-in test
    can never hang a suite the way the prefix hangs Wine.
    """
    import subprocess
    assert os.path.exists(COMPILE_SCRIPT), "compile helper missing: %s" % COMPILE_SCRIPT
    try:
        proc = subprocess.run([COMPILE_SCRIPT, EA_PATH], capture_output=True, text=True,
                              timeout=180)
    except subprocess.TimeoutExpired:
        pytest.fail("compile helper hung for 180s — the Wine prefix is wedged, not the EA")
    combined = (proc.stdout or "") + (proc.stderr or "")
    assert proc.returncode == 0, "compile failed (exit %d):\n%s" % (proc.returncode, combined)
    assert ".ex5" in combined, "no .ex5 reported:\n%s" % combined
