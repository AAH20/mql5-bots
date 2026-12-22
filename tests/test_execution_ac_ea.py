"""
TDD contract for the Almgren-Chriss EXECUTION EA (.mq5) — fleet bot #3.

Written BEFORE mql5/Execution_AC.mq5 exists. MetaEditor cannot run MQL5 here, so this suite
binds the .mq5 to tested behaviour the only way available (per harness/parity.py):

  1. structural parity — the EA carries every mandatory INVARIANT/handler and routes every
     OrderSend through SendEntry();
  2. numeric parity — the participation cap / risk-aversion / front-load factor / capacity
     tolerance are READ OUT OF THE .mq5 SOURCE and must equal the Python reference's defaults;
  3. behavioural parity — a Python mirror of the .mq5's documented ScheduleSlices() algorithm,
     driven by the constants extracted from the source, must reproduce
     ExecutionScheduler.schedule() exactly (slices sum to the parent size, every slice under the
     participation cap, higher volatility front-loads, and an unfillable order raises).

The mirror is not the EA — it is a translation of the EA's source-level algorithm; the constant
extraction is what keeps the two honest about the same numbers.
"""
from __future__ import annotations

import math
import os
import re
from typing import List, Tuple

import pytest

from harness.parity import check_ea
from mql5bots.core import ConfigError
from mql5bots.execution_almgren_chriss import ExecutionScheduler

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EA_PATH = os.path.join(REPO_ROOT, "mql5", "Apex_ExecutionAC.mq5")

REFERENCE_LIMITS = {"max_risk_per_trade": 0.01}


def _source() -> str:
    with open(EA_PATH, "r", encoding="utf-8") as fh:
        return fh.read()


def _input_double(src: str, name: str) -> float:
    m = re.search(r"input\s+double\s+%s\s*=\s*([0-9.]+)\s*;" % re.escape(name), src)
    assert m is not None, "EA must declare input double %s" % name
    return float(m.group(1))


# ---------------------------------------------------------------- structural parity


def test_ea_source_exists():
    assert os.path.exists(EA_PATH), "mql5/Execution_AC.mq5 has not been written yet"


def test_ea_passes_the_parity_gate():
    """Every INVARIANT/handler present, OrderSend behind SendEntry(), cap <= reference."""
    assert check_ea(EA_PATH, reference_limits=REFERENCE_LIMITS) == []


def test_ea_routes_every_order_send_through_sendeentry():
    src = _source()
    assert "OrderSend(" in src
    assert "SendEntry(" in src
    # The only OrderSend call must live inside the SendEntry() wrapper.
    assert src.count("OrderSend(") == 1


def test_ea_carries_a_book_ref_provenance_line():
    assert re.search(r"//\s*BOOK-REF:\s*\S+", _source()) is not None


def test_ea_has_the_almgren_chriss_inputs():
    src = _source()
    for name in ("InpParticipationCap", "InpRiskAversion", "InpHorizonBars", "InpTargetLots"):
        assert re.search(r"input\s+\w+\s+%s\b" % name, src), "missing AC input %s" % name


# ---------------------------------------------------------------- numeric parity


def test_participation_cap_matches_the_python_reference():
    ref = ExecutionScheduler()
    assert _input_double(_source(), "InpParticipationCap") == pytest.approx(ref.participation_cap)


def test_risk_aversion_matches_the_python_reference():
    ref = ExecutionScheduler()
    assert _input_double(_source(), "InpRiskAversion") == pytest.approx(ref.risk_aversion)


def test_front_load_factor_matches_the_reference():
    """Reference k = risk_aversion * sigma * 10.0 — the EA must use the same factor."""
    m = re.search(r"InpRiskAversion\s*\*\s*sigma\s*\*\s*([0-9.]+)", _source())
    assert m is not None, "EA must compute k = InpRiskAversion * sigma * <factor>"
    assert float(m.group(1)) == pytest.approx(10.0)


# ---------------------------------------------------------------- algorithm structure


def test_ea_defines_a_slice_scheduler():
    assert re.search(r"bool\s+ScheduleSlices\s*\(", _source()), "EA must define ScheduleSlices()"


def test_ea_enforces_the_participation_cap_structurally():
    src = _source()
    assert re.search(r"cap\s*=\s*InpParticipationCap\s*\*\s*avgBarVolume", src)
    assert re.search(r"plan\[i\]\s*=\s*cap", src), "each slice must be clamped to the cap"


def test_ea_redistributes_the_remainder():
    src = _source()
    assert re.search(r"excess\s*\*\s*room\[i\]\s*/\s*totalRoom", src), \
        "remainder must be redistributed to slices with room"


def test_ea_has_a_configerror_equivalent_path_for_an_unfillable_order():
    src = _source()
    # capacity check: cap*horizon < total - tol  => refuse (MQL5 has no exceptions)
    assert re.search(r"cap\s*\*\s*horizonBars\s*<\s*totalLots\s*-\s*[0-9.]+", src)
    assert "cannot absorb" in src
    assert "g_lastError" in src, "the refusal must be surfaced, not swallowed"


# ---------------------------------------------------------------- behavioural parity (mirror)


def _mirror_schedule(participation_cap: float, risk_aversion: float, k_factor: float,
                     tol: float, total_lots: float, horizon_bars: int, sigma: float,
                     avg_bar_volume: float) -> List[float]:
    """Python translation of the .mq5 ScheduleSlices() algorithm.

    Constants are passed in after being extracted from the EA source, so this is a binding on
    the EA's numbers, not a second reference.
    """
    if total_lots <= 0.0:
        raise ConfigError("total_lots must be > 0")
    if horizon_bars < 1:
        raise ConfigError("horizon_bars must be >= 1")
    if sigma <= 0.0:
        raise ConfigError("sigma must be > 0")
    if avg_bar_volume <= 0.0:
        raise ConfigError("avg_bar_volume must be > 0")
    cap = participation_cap * avg_bar_volume
    if cap * horizon_bars < total_lots - tol:
        raise ConfigError("participation cap cannot absorb the order")
    k = risk_aversion * sigma * k_factor
    denom = max(horizon_bars - 1, 1)
    raw = [math.exp(-k * i / denom) for i in range(horizon_bars)]
    total_weight = sum(raw)
    plan = [total_lots * x / total_weight for x in raw]
    for _ in range(horizon_bars * 4):
        excess = sum(max(0.0, x - cap) for x in plan)
        if excess <= 1e-12:
            break
        plan = [min(x, cap) for x in plan]
        room = [max(0.0, cap - x) for x in plan]
        total_room = sum(room)
        if total_room <= 1e-12:
            break
        plan = [x + excess * r / total_room for x, r in zip(plan, room)]
    return plan


def _mirror_from_source() -> "object":
    src = _source()
    cap = _input_double(src, "InpParticipationCap")
    ra = _input_double(src, "InpRiskAversion")
    kf = float(re.search(r"InpRiskAversion\s*\*\s*sigma\s*\*\s*([0-9.]+)", src).group(1))
    tol = float(re.search(r"cap\s*\*\s*horizonBars\s*<\s*totalLots\s*-\s*([0-9.]+)", src).group(1))

    def sched(total_lots, horizon_bars, sigma, avg_bar_volume):
        return _mirror_schedule(cap, ra, kf, tol, total_lots, horizon_bars, sigma, avg_bar_volume)
    return sched


def test_slices_sum_exactly_to_the_parent_size():
    sched = _mirror_from_source()
    plan = sched(total_lots=10.0, horizon_bars=5, sigma=0.02, avg_bar_volume=1000.0)
    assert len(plan) == 5
    assert sum(plan) == pytest.approx(10.0, rel=1e-6)


def test_every_slice_respects_the_participation_cap():
    sched = _mirror_from_source()
    plan = sched(total_lots=10.0, horizon_bars=4, sigma=0.01, avg_bar_volume=100.0)
    cap = _input_double(_source(), "InpParticipationCap") * 100.0
    assert max(plan) <= cap + 1e-9


def test_higher_volatility_front_loads_the_schedule():
    sched = _mirror_from_source()
    calm = sched(10.0, 6, sigma=0.005, avg_bar_volume=1e9)
    wild = sched(10.0, 6, sigma=0.05, avg_bar_volume=1e9)
    assert wild[0] > calm[0]
    assert sum(wild) == pytest.approx(sum(calm), rel=1e-6)


def test_unfillable_order_raises_the_configerror_equivalent():
    sched = _mirror_from_source()
    with pytest.raises(ConfigError):
        sched(total_lots=1000.0, horizon_bars=2, sigma=0.02, avg_bar_volume=100.0)


def test_mirror_reproduces_the_reference_schedule_exactly():
    """The EA's extracted constants + algorithm must equal ExecutionScheduler's output."""
    sched = _mirror_from_source()
    ref = ExecutionScheduler(
        participation_cap=_input_double(_source(), "InpParticipationCap"),
        risk_aversion=_input_double(_source(), "InpRiskAversion"))
    cases: List[Tuple[float, int, float, float]] = [
        (10.0, 5, 0.02, 1000.0),
        (7.0, 5, 0.02, 500.0),
        (10.0, 8, 0.03, 1e9),
        (10.0, 6, 0.005, 1e9),
    ]
    for total, horizon, sigma, vol in cases:
        assert sched(total, horizon, sigma, vol) == pytest.approx(
            ref.schedule(total, horizon, sigma, vol), rel=1e-9, abs=1e-9)
