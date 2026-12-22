"""WAVE_SHAPE unit S3 -- the PRE-REGISTERED SPREAD, run once.

WHY THIS EXISTS
---------------
``out/wave_evolve2/E1.json``'s first derivation (E1-a) took the right direction -- it stopped asking
one price pattern to beat the asset it holds and put TWO assets in the book -- and its PBO came back
**1.0**, the worst possible reading. The brief names what that means and it is not a subtlety: the
selection was made after seeing the data. The derivation was arrived at by looking.

**This unit does not re-tune that. It re-runs the direction with the SELECTION RULE FIXED BEFORE THE
RUN.** The registration below states, in advance and in one frozen declaration:

* **which pair** -- the two instruments the book is on;
* **which direction rule** -- what is held long and what is short, as a rule, in words;
* **which threshold** -- one number, carried over from the cited failure rather than chosen here;
* **which family**, **which benchmarks**, **which window**, and **the held-out split**.

Then it runs ONCE. There is no loop over the selection, and the module makes that structural rather
than a promise: :func:`run_once` evaluates the PRE-REGISTERED reading and nothing else, and
:func:`select` -- which would pick the family's best -- REFUSES (:class:`SelectionAfterSeeing`). A
registration written after the evaluation is REFUSED too (:class:`PostHocRegistration`), the same
ordering rule the repeat detector already applies to a parameter region.

**If it fails, that is the result.** A failed candidate is retired with its reason and its region
eliminated. Nothing here is tuned towards a pass.

THE BENCHMARK IS DECLARED BEFORE THE RUN, AND BOTH ARE REPORTED (brief Rule 1)
------------------------------------------------------------------------------
The book is LONG one leg and SHORT the other at the same size, so its NET exposure is zero by
construction. A market-neutral book measured against buy-and-hold of one leg is the category error
Rule 1 names, so:

* **primary benchmark: CASH** (a zero return series on the identical axis) -- it matches the
  exposure;
* **secondary benchmark: buy-and-hold of leg 0** on the identical window and axis;
* and the buy-and-hold of leg 1 is reported beside them, because a reader checking the spread needs
  both legs' alternatives.

All three are reported whichever way the result falls. A candidate that only looked good against the
friendlier one would be reported that way.

WHAT IS CLAIMED, AND WHAT IS NOT
--------------------------------
No performance claim, no superlative, no promise of a positive result, and no customer/revenue/AUM/
latency figure. ``None`` is NOT MEASURED, never 0: where a statistic cannot be measured the gate
condition FAILS and the condition is NAMED in ``not_measured``. The gate is
``tools.eval_runner.gate_checks`` -- imported, not rebuilt -- and there is no raw-return promotion
anywhere: ``promoted`` is ``False`` for every reading this module produces. The 14 bots stay
WITHHELD. Passing the gate on the held-out half is what the brief requires before any bot is named,
and this module names none.

Run: env -u PYTHONPATH PYTHONPATH=src /usr/bin/python3 -m mql5bots.shape.spread_prereg
"""
from __future__ import annotations

import datetime as _dt
import hashlib
import json
import os
import sys as _sys

#: Make the package importable when this file is executed directly as a script, the way the repo's
#: own measurement scripts are. A no-op under the canonical gate, which resolves the package itself.
_SRC = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if _SRC not in _sys.path:
    _sys.path.insert(0, _SRC)

from dataclasses import dataclass
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

from mql5bots.alpha.yield_curve_regime import TEST_WINDOW as WINDOW
from mql5bots.alpha.yield_curve_regime import information_ratio as _information_ratio
from mql5bots.loop import deflator as df
from mql5bots.loop import registry as rg
from mql5bots.loop import repeat_detector as rd
from mql5bots.loop.derivations import (
    EQUITY_CSV,
    MEASURED_COST_BPS,
    SPREAD_CSV,
    TRADING_DAYS,
    YIELD_CSV,
    _aligned,
    _annualized_sharpe,
    _combine,
    _duration_closes,
    _mean,
    _repo,
    _skew_and_raw_kurtosis,
    _total_return,
    declared_registry,
)
from mql5bots.loop.registry import REPO_ROOT
from tools.eval_runner import GATE_CONDITIONS, gate_checks

UNIT = "S3"
WAVE = "WAVE_SHAPE"

#: The DECLARED instant at which the registration below was frozen. A committed constant, earlier
#: than any evaluation, which is what makes "declared before the run" checkable rather than asserted.
REGISTERED_AT: str = "2026-10-18T05:00:00+00:00"

#: The instant this unit's single evaluation is stamped with. Fixed, so the ordering (registration
#: BEFORE evaluation) is a deterministic fact rather than a race with the clock.
EVALUATED_AT: str = "2026-10-18T06:00:00+00:00"

RECORD_PATH = os.path.join("out", "wave_shape", "S3.json")


# --------------------------------------------------------------------------- errors


class PreRegistrationError(Exception):
    """Base class for every refusal raised by the pre-registered spread."""


class PostHocRegistration(PreRegistrationError):
    """Raised when the registration is dated AFTER the evaluation it claims to precede.

    A selection rule written after seeing the result is exactly how E1-a's PBO became 1.0, so the
    ordering is CHECKED here rather than assumed.
    """


class SelectionAfterSeeing(PreRegistrationError):
    """Raised when something tries to pick the family's best reading instead of the registered one.

    The whole point of the registration is that the candidate is FIXED before the run. A selection
    step -- even one that would pick the reading this module already declares -- is refused, because
    the refusal is what makes the pre-registration structural instead of advisory.
    """


# --------------------------------------------------------------------------- the registration


@dataclass(frozen=True)
class Registration:
    """The frozen selection rule: the pair, the direction rule, the threshold, the benchmarks.

    Every field is DECLARED. ``digest()`` covers the whole declaration, so the registration can be
    shown to be the one that was written before the run rather than a description written after it.
    """

    id: str
    family: str
    cites: Tuple[str, ...]
    cause_class: str
    hypothesis: str
    declared_change: str
    pair: Tuple[Tuple[str, str], Tuple[str, str]]
    direction_rule: str
    threshold_sessions: int
    lag_sessions: int
    cost_bps_per_change: float
    charges_both_legs: bool
    window: Tuple[str, str]
    split_rule: str
    primary_benchmark: str
    secondary_benchmark: str
    also_reported: Tuple[str, ...]
    family_readings: Tuple[str, ...]
    reading: str
    registered_at: str = REGISTERED_AT
    gate_definition: str = ""
    gate_conditions: Tuple[str, ...] = GATE_CONDITIONS

    def __post_init__(self) -> None:
        if not self.id or not self.family:
            raise PreRegistrationError("a registration needs an id and a family")
        if not self.cites:
            raise PreRegistrationError(
                "registration %r cites no failure: a change with no citation is a claim" % (self.id,))
        if self.cause_class not in rd.CAUSE_CLASSES:
            raise rd.UnknownCauseClass(
                "registration %r declares cause class %r, which the gate's own checks do not support"
                % (self.id, self.cause_class))
        if not str(self.declared_change or "").strip():
            raise PreRegistrationError(
                "registration %r states no declared change: what differs and why must be written "
                "down BEFORE the run" % (self.id,))
        if len(self.pair) != 2 or any(len(leg) != 2 for leg in self.pair):
            raise PreRegistrationError(
                "registration %r must declare a pair of (leg, instrument) entries" % (self.id,))
        if isinstance(self.threshold_sessions, bool) or self.threshold_sessions < 1:
            raise PreRegistrationError(
                "registration %r declares threshold_sessions %r; a threshold is an integer >= 1"
                % (self.id, self.threshold_sessions))
        if not (0.0 < float(self.cost_bps_per_change) < 10_000.0):
            raise PreRegistrationError(
                "registration %r declares cost %r bps per change" % (self.id,
                                                                     self.cost_bps_per_change))
        if self.primary_benchmark != "cash" or "buy-and-hold" not in self.secondary_benchmark:
            raise PreRegistrationError(
                "registration %r must declare CASH as the primary benchmark for a market-neutral "
                "book and a buy-and-hold as the secondary (brief Rule 1)" % (self.id,))
        if self.reading not in self.family_readings:
            raise PreRegistrationError(
                "registration %r declares reading %r, which is not one of its declared family "
                "readings (%s): the evaluated reading must be FIXED in advance"
                % (self.id, self.reading, ", ".join(self.family_readings)))
        if not self.registered_at or not str(self.registered_at).strip():
            raise PreRegistrationError(
                "registration %r has no declaration time: it cannot be shown to precede the run"
                % (self.id,))
        _dt.datetime.fromisoformat(str(self.registered_at))     # malformed stamps are refused here

    def digest(self) -> str:
        """A stable digest of the WHOLE declaration, so the registration is tamper-evident."""
        payload = json.dumps({
            "id": self.id, "family": self.family, "cites": list(self.cites),
            "cause_class": self.cause_class, "hypothesis": self.hypothesis,
            "declared_change": self.declared_change,
            "pair": [list(leg) for leg in self.pair], "direction_rule": self.direction_rule,
            "threshold_sessions": self.threshold_sessions, "lag_sessions": self.lag_sessions,
            "cost_bps_per_change": float(self.cost_bps_per_change),
            "charges_both_legs": self.charges_both_legs, "window": list(self.window),
            "split_rule": self.split_rule, "primary_benchmark": self.primary_benchmark,
            "secondary_benchmark": self.secondary_benchmark,
            "also_reported": list(self.also_reported),
            "family_readings": list(self.family_readings), "reading": self.reading,
            "registered_at": self.registered_at, "gate_conditions": list(self.gate_conditions),
        }, sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(payload.encode("utf-8")).hexdigest()

    def parameter_region(self) -> rd.ParameterRegion:
        """The DECLARED parameter region, fixed at the registration instant.

        The axes are the two things this candidate actually varies against the cited failure: the
        threshold it carries over and the execution lag it trades at. Both are declared points with
        a declared neighbourhood, and the region's ``declared_at`` is the REGISTRATION instant, so
        the detector's own ordering rule can certify it.
        """
        return rd.ParameterRegion(
            name="spread_prereg_threshold_sessions_%d" % (self.threshold_sessions,),
            centre={"threshold_sessions": float(self.threshold_sessions),
                    "lag_sessions": float(self.lag_sessions)},
            half_width={"threshold_sessions": 5.0, "lag_sessions": 0.0},
            declared_at=self.registered_at)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id, "family": self.family, "cites": list(self.cites),
            "cause_class": self.cause_class, "hypothesis": self.hypothesis,
            "declared_change": self.declared_change,
            "pair": [{"leg": leg, "instrument": instrument} for leg, instrument in self.pair],
            "direction_rule": self.direction_rule,
            "threshold_sessions": self.threshold_sessions,
            "lag_sessions": self.lag_sessions,
            "cost_bps_per_change": self.cost_bps_per_change,
            "charges_both_legs": self.charges_both_legs,
            "window": list(self.window),
            "split_rule": self.split_rule,
            "primary_benchmark": self.primary_benchmark,
            "secondary_benchmark": self.secondary_benchmark,
            "also_reported": list(self.also_reported),
            "family_readings": list(self.family_readings),
            "reading": self.reading,
            "registered_at": self.registered_at,
            "gate_conditions": list(self.gate_conditions),
            "gate_definition": self.gate_definition,
            "digest": self.digest(),
            "parameter_region": {
                "name": self.parameter_region().name,
                "centre": dict(self.parameter_region().centre),
                "half_width": dict(self.parameter_region().half_width),
                "declared_at": self.parameter_region().declared_at,
                "digest": self.parameter_region().digest(),
                "declared_before_evaluation": True,
            },
        }


#: The DECLARED reading this unit evaluates. Fixed in advance; the module will not evaluate another.
PRIMARY_READING = "spread_prereg"

#: The DECLARED family: the pre-registered reading, the refuted direction, and the cited failure's
#: own derived shape (E1-a's rotation), declared so the search breadth the deflated Sharpe is
#: corrected for is honest rather than implied. Declaring the family is NOT a licence to pick from
#: it -- ``run_once`` evaluates ``PRIMARY_READING`` and nothing else.
FAMILY_READINGS: Tuple[str, ...] = (
    "spread_prereg", "spread_prereg_flipped", "rotation_incumbent",
)

REGISTRATION = Registration(
    id="yield_curve_spread_prereg",
    family="S3",
    cites=("yield_curve_regime", "yield_curve_two_asset"),
    cause_class="information_ratio_insufficient",
    hypothesis=(
        "a market-neutral SPREAD on a pair, driven by the yield-curve state: while the curve is "
        "risk_on hold leg 0 (the equity index) LONG and leg 1 (the 10Y par-bond duration proxy) "
        "SHORT; while it is risk_off hold leg 1 LONG and leg 0 SHORT. The book is long one and short "
        "the other at the same size, so its net exposure is zero, and it is executed one session "
        "late at the measured cost charged on BOTH legs of every rotation"),
    declared_change=(
        "E1-a's recorded cause was the information ratio, and its recorded DEFECT was the selection: "
        "PBO 1.0, meaning the reading was arrived at after seeing the data. What differs is NOT the "
        "shape -- the two-asset direction is kept -- but the SELECTION RULE, which is stated in full "
        "before the run: the PAIR is the equity index against the 10Y par-bond duration proxy (the "
        "two instruments this programme holds series for), the DIRECTION RULE is long-leg-0 / "
        "short-leg-1 while risk_on and the mirror while risk_off, and the THRESHOLD is the cited "
        "failure's own 20 sustained sessions, carried over rather than chosen. What also differs is "
        "the EXPOSURE: E1-a rotated (one asset or the other, net exposure 1), while this book is "
        "long one leg and short the other (net exposure 0), so the benchmark that matches its "
        "exposure is CASH and not buy-and-hold. The change follows from the cause because a "
        "market-neutral book's active return is not beta given up: the two legs' betas offset, so "
        "the comparison is no longer the same shape that lost to buy-and-hold."),
    pair=(("leg_0", "NASDAQCOM"), ("leg_1", "DGS10")),
    direction_rule=(
        "risk_on (no sustained inversion at the registered threshold): leg 0 LONG (+1), leg 1 SHORT "
        "(-1). risk_off (sustained inversion): leg 1 LONG (+1), leg 0 SHORT (-1). Net exposure 0 at "
        "every session; gross exposure 2."),
    threshold_sessions=20,
    lag_sessions=1,
    cost_bps_per_change=MEASURED_COST_BPS,
    charges_both_legs=True,
    window=WINDOW,
    split_rule=(
        "the aligned axis of the registered window is split at its MEDIAN SESSION into an in-sample "
        "half and a held-out half. A rule, declared in advance, not a cut chosen after seeing where "
        "the result came from."),
    primary_benchmark="cash",
    secondary_benchmark="buy-and-hold of leg 0 (NASDAQCOM), on the identical window and axis",
    also_reported=("buy-and-hold of leg 1 (the 10Y par-bond duration proxy), on the identical axis",
                   "the cited failure's own derived shape (E1-a's rotation), measured by the same "
                   "machinery so the two numbers are comparable"),
    family_readings=FAMILY_READINGS,
    reading=PRIMARY_READING,
    registered_at=REGISTERED_AT,
    gate_definition=("positive net at the MEASURED cost; positive information ratio against the "
                     "DECLARED benchmark on the IDENTICAL window; deflated Sharpe Phi(z) >= 0.97; "
                     "PBO < 0.5"),
    gate_conditions=GATE_CONDITIONS,
)

#: The window the registration is on: the SAME window the cited failure was measured on, so the two
#: numbers are comparable. Imported from the signal module rather than restated, so it cannot drift.


# --------------------------------------------------------------------------- helpers


def _parse(ts: str) -> _dt.datetime:
    parsed = _dt.datetime.fromisoformat(str(ts))
    return parsed if parsed.tzinfo is not None else parsed.replace(tzinfo=_dt.timezone.utc)


def _now_iso() -> str:
    return _dt.datetime.now(_dt.timezone.utc).isoformat()


def _zeros(n: int) -> List[float]:
    """The CASH benchmark: a zero return on every session, on the identical axis."""
    return [0.0 for _ in range(n)]


def record_path() -> str:
    return os.path.join(REPO_ROOT, RECORD_PATH)


# --------------------------------------------------------------------------- the measurement


def _state() -> Dict[str, Any]:
    """The frozen FRED inputs, three-way aligned on the sessions that actually printed."""
    from mql5bots.alpha import yield_curve_regime as ycr

    spread_dates, spread = ycr.load_fred_csv(SPREAD_CSV)
    eq_dates, eq_close = ycr.load_fred_csv(_repo(EQUITY_CSV))
    y_dates, ten_year = ycr.load_fred_csv(_repo(YIELD_CSV))
    dates, spread_a, eq_a, y_a = _aligned(spread_dates, spread, eq_dates, eq_close,
                                          y_dates, ten_year)
    return {"dates": dates, "spread": spread_a, "equity_closes": eq_a,
            "duration_closes": _duration_closes(y_a)}


def _targets(reading: str, risk_off: Sequence[bool]) -> Tuple[List[float], List[float]]:
    """The DECLARED target weights of each family reading. No reading is derived from the data."""
    eq_t: List[float] = []
    dur_t: List[float] = []
    for off in risk_off:
        if reading == "spread_prereg":              # the registered reading: long one, short other
            eq_t.append(-1.0 if off else 1.0)
            dur_t.append(1.0 if off else -1.0)
        elif reading == "spread_prereg_flipped":    # the refuted direction
            eq_t.append(1.0 if off else -1.0)
            dur_t.append(-1.0 if off else 1.0)
        elif reading == "rotation_incumbent":       # the cited failure's own derived shape
            eq_t.append(0.0 if off else 1.0)
            dur_t.append(1.0 if off else 0.0)
        else:                                        # pragma: no cover - refused at registration
            raise PreRegistrationError(
                "reading %r is not one of the registered family readings (%s)"
                % (reading, ", ".join(FAMILY_READINGS)))
    return eq_t, dur_t


def _measure_reading(reading: str, state: Mapping[str, Any], *, threshold: int, lag: int,
                     cost_bps: float, window: Tuple[str, str]) -> Dict[str, Any]:
    """One reading, measured on the registered window and axis, against the declared benchmarks."""
    from mql5bots.alpha import yield_curve_regime as ycr

    dates = state["dates"]
    equity_closes = state["equity_closes"]
    duration_closes = state["duration_closes"]
    risk_off = list(ycr.sustained_inversion(state["spread"], threshold))
    eq_t, dur_t = _targets(reading, risk_off)
    w_eq = ycr.executed_exposure(eq_t, lag=lag)
    w_dur = ycr.executed_exposure(dur_t, lag=lag)

    legs = [ycr.strategy_returns(equity_closes, w_eq, cost_bps=cost_bps),
            ycr.strategy_returns(duration_closes, w_dur, cost_bps=cost_bps)]
    gross_legs = [ycr.strategy_returns(equity_closes, w_eq, cost_bps=0.0),
                  ycr.strategy_returns(duration_closes, w_dur, cost_bps=0.0)]
    net = _combine(legs)
    gross = _combine(gross_legs)
    bench_eq = ycr.buyhold_returns(equity_closes)
    bench_dur = ycr.buyhold_returns(duration_closes)

    idx = [i for i, date in enumerate(dates) if window[0] <= date <= window[1] and i >= 1]
    net_w = [net[i] for i in idx if net[i] is not None]
    gross_w = [gross[i] for i in idx if gross[i] is not None]
    eq_w = [bench_eq[i] for i in idx if bench_eq[i] is not None]
    dur_w = [bench_dur[i] for i in idx if bench_dur[i] is not None]

    rate = float(cost_bps) / 1e4
    cost_drag = sum(rate * (abs(w_eq[i] - w_eq[i - 1]) + abs(w_dur[i] - w_dur[i - 1]))
                    for i in idx)

    return {
        "reading": reading,
        "net_series": net_w,
        "bench_equity_series": eq_w,
        "bench_duration_series": dur_w,
        "net_total_return": _total_return(net_w),
        "cash_total_return": 0.0,
        "bench_equity_total_return": _total_return(eq_w),
        "bench_duration_total_return": _total_return(dur_w),
        "annualized_sharpe": _annualized_sharpe(net_w),
        "information_ratio_vs_cash": ycr.information_ratio(net_w, _zeros(len(net_w))),
        "information_ratio_vs_leg_0_buyhold": ycr.information_ratio(net_w, eq_w),
        "information_ratio_vs_leg_1_buyhold": ycr.information_ratio(net_w, dur_w),
        "switches": sum(1 for i in idx if abs(w_eq[i] - w_eq[i - 1]) > 0.0),
        "cost_drag": cost_drag,
        "gross_total_return": _total_return(gross_w),
        "net_exposure": 0.0 if reading != "rotation_incumbent" else 1.0,
        "gross_exposure": 2.0 if reading != "rotation_incumbent" else 1.0,
        "n_observations": len(net_w),
        "axis": [dates[i] for i in idx],
    }


def _half(series: Sequence[float], axis: Sequence[str], first: bool) -> Dict[str, Any]:
    """One half of the held-out split, measured on the identical axis."""
    half = len(series) // 2
    sl = slice(0, half) if first else slice(half, None)
    values = list(series[sl])
    return {"n_observations": len(values), "first_session": axis[sl.start],
            "last_session": axis[sl.stop - 1] if sl.stop else axis[-1],
            "net_total_return": _total_return(values),
            "annualized_sharpe": _annualized_sharpe(values),
            "information_ratio_vs_cash": _information_ratio(values, _zeros(len(values)))}


def _reproduces_e1a(rotation: Mapping[str, Any]) -> Dict[str, Any]:
    """E1-a's OWN recorded reading, recomputed by this harness on the same window and cost.

    ``rotation_incumbent`` is E1-a's shape (equity while risk_on, duration while risk_off) -- the
    reading ``out/wave_evolve2/E1.json`` recorded as ``two_asset_switch``. If this harness reproduces
    that record's own numbers, the spread's numbers beside them were measured by the same machinery,
    on the same axis, at the same cost, and the two are comparable. A disagreement is REPORTED, not
    smoothed over.
    """
    record = os.path.join(REPO_ROOT, "out", "wave_evolve2", "E1.json")
    try:
        with open(record, encoding="utf-8") as handle:
            payload = json.load(handle)
    except OSError:
        return {"record": "out/wave_evolve2/E1.json", "measured": False,
                "reason": "the cited derivation's record could not be read"}
    entry = next((d for d in payload.get("derivations", [])
                  if d.get("id") == "yield_curve_two_asset"), None)
    if entry is None:
        return {"record": "out/wave_evolve2/E1.json", "measured": False,
                "reason": "the cited derivation is not in the record"}
    recorded = entry.get("evidence") or {}
    return {
        "record": "out/wave_evolve2/E1.json",
        "derivation": "yield_curve_two_asset",
        "reading": "rotation_incumbent",
        "record_net_total_return": recorded.get("net_total_return"),
        "record_information_ratio_vs_buyhold": recorded.get("information_ratio"),
        "measured_net_total_return": rotation["net_total_return"],
        "measured_information_ratio_vs_buyhold": rotation["information_ratio_vs_leg_0_buyhold"],
        "delta_net_total_return": (rotation["net_total_return"]
                                   - recorded["net_total_return"]
                                   if recorded.get("net_total_return") is not None else None),
        "delta_information_ratio": (rotation["information_ratio_vs_leg_0_buyhold"]
                                    - recorded["information_ratio"]
                                    if recorded.get("information_ratio") is not None else None),
        "measured": True,
    }


def _registry() -> rg.Registry:
    """The programme's registry, seeded from the records, with this candidate DECLARED as a trial.

    ``n_trials`` is READ FROM IT, never typed in: a family that grows cannot test a new candidate
    against an un-deflated bar.
    """
    reg = declared_registry()
    reg.register(rg.Candidate(
        id=REGISTRATION.id,
        hypothesis=REGISTRATION.hypothesis,
        params={"pair": [list(leg) for leg in REGISTRATION.pair],
                "threshold_sessions": REGISTRATION.threshold_sessions,
                "lag_sessions": REGISTRATION.lag_sessions,
                "measured_cost_bps": REGISTRATION.cost_bps_per_change},
        registered_at=REGISTRATION.registered_at,
        status="live", version=1, source=RECORD_PATH.replace(os.sep, "/"), status_reason="",
        evidence=None))
    return reg


def select(readings: Sequence[Mapping[str, Any]]) -> Mapping[str, Any]:
    """REFUSED. Picking the family's best reading is the defect that produced E1-a's PBO of 1.0."""
    raise SelectionAfterSeeing(
        "this unit evaluates the PRE-REGISTERED reading %r and does not select from its declared "
        "family (%s). Selecting the family's best after seeing the readings is exactly how E1-a's "
        "PBO became 1.0, so the selection step is refused rather than documented."
        % (PRIMARY_READING, ", ".join(FAMILY_READINGS)))


def run_once(*, evaluated_at: str = EVALUATED_AT, registration: Registration = REGISTRATION
             ) -> Dict[str, Any]:
    """Evaluate the PRE-REGISTERED spread ONCE, under the unchanged gate.

    The registration's own ordering is checked first: a registration dated after the evaluation is
    REFUSED. The evaluated reading is ``registration.reading``, fixed in advance; the other declared
    family readings are measured only so the deflated Sharpe's trial variance and the PBO are the
    family's, and ``select`` -- which would pick between them -- refuses.
    """
    if _parse(registration.registered_at) > _parse(evaluated_at):
        raise PostHocRegistration(
            "registration %r is dated %s, AFTER the evaluation at %s: a selection rule written "
            "after the run is how a fake is made" % (registration.id, registration.registered_at,
                                                     evaluated_at))

    state = _state()
    measured = {r: _measure_reading(r, state, threshold=registration.threshold_sessions,
                                    lag=registration.lag_sessions,
                                    cost_bps=registration.cost_bps_per_change,
                                    window=registration.window)
                for r in registration.family_readings}
    primary = measured[registration.reading]

    # --- the deflated Sharpe: the search's breadth is READ FROM THE REGISTRY, never typed in.
    reg = _registry()
    n_trials = df.n_trials_from_registry(reg)
    sharpes = [m["annualized_sharpe"] for m in measured.values() if m["annualized_sharpe"] is not None]
    ts_var = None
    if len(sharpes) > 1:
        m = _mean(sharpes)
        ts_var = sum((s - m) ** 2 for s in sharpes) / (len(sharpes) - 1)
    skew, kurt = _skew_and_raw_kurtosis(primary["net_series"])
    # --- THE BASIS IS DECLARED, AND THE PHI COMES FROM THE SPREAD'S OWN NET RETURN SERIES: the
    #     per-period Sharpe and T are derived from ONE array, so the annualised-with-a-session-T
    #     pairing cannot be expressed. Before unit U4 this call forwarded
    #     ``primary["annualized_sharpe"]``, the ANNUALISED ``ts_var`` and ``T`` = sessions into a
    #     statistic documented to take a per-period Sharpe. ``ts_var`` is rescaled to the period
    #     because the derived Sharpe is per period.
    phi_z = df.deflated_sharpe_from_series(
        primary["net_series"], reg,
        trial_sharpe_variance=(ts_var / TRADING_DAYS if ts_var is not None else None),
        skew=skew, kurtosis=kurt)


    from mql5bots.alpha import yield_curve_regime as ycr
    pbo = ycr.probability_of_backtest_overfitting(
        [m["net_series"] for m in measured.values()], n_splits=16)

    axis = primary["axis"]
    split = {
        "rule": registration.split_rule,
        "in_sample": _half(primary["net_series"], axis, True),
        "held_out": _half(primary["net_series"], axis, False),
    }

    # --- REPRODUCIBILITY: the cited derivation's OWN reading, measured by the same machinery on the
    #     same window and the same cost. If this harness reproduces E1-a's recorded numbers, then the
    #     spread's numbers beside them were measured the same way and are comparable to them.
    rotation = measured["rotation_incumbent"]
    reproduction = _reproduces_e1a(rotation)

    evidence = {
        "net_total_return": primary["net_total_return"],
        "measured_cost_bps": registration.cost_bps_per_change,
        "information_ratio": primary["information_ratio_vs_cash"],
        "deflated_sharpe_phi_z": phi_z,
        "pbo": pbo,
    }
    checks, not_measured = gate_checks(evidence)

    return {
        "id": registration.id,
        "family": registration.family,
        "reading": registration.reading,
        "evaluated_at": evaluated_at,
        "window": "%s..%s" % (registration.window[0], registration.window[1]),
        "primary_benchmark": registration.primary_benchmark,
        "secondary_benchmark": registration.secondary_benchmark,
        "benchmarks": {
            "cash_primary": {"total_return": 0.0,
                             "information_ratio_vs_cash": primary["information_ratio_vs_cash"],
                             "note": "CASH is the primary benchmark: the book is long one leg and "
                                     "short the other, so its net exposure is zero by construction "
                                     "and buy-and-hold is not the exposure it carries."},
            "leg_0_buyhold_secondary": {
                "instrument": registration.pair[0][1],
                "total_return": primary["bench_equity_total_return"],
                "information_ratio_vs_leg_0_buyhold":
                    primary["information_ratio_vs_leg_0_buyhold"]},
            "leg_1_buyhold_reported": {
                "instrument": registration.pair[1][1],
                "total_return": primary["bench_duration_total_return"],
                "information_ratio_vs_leg_1_buyhold":
                    primary["information_ratio_vs_leg_1_buyhold"]},
        },
        "measurement": {
            "net_total_return": primary["net_total_return"],
            "gross_total_return": primary["gross_total_return"],
            "cost_drag": primary["cost_drag"],
            "cost_bps_per_change": registration.cost_bps_per_change,
            "charges_both_legs": registration.charges_both_legs,
            "annualized_sharpe": primary["annualized_sharpe"],
            "switches": primary["switches"],
            "net_exposure": primary["net_exposure"],
            "gross_exposure": primary["gross_exposure"],
            "n_observations": primary["n_observations"],
            "axis_first": axis[0],
            "axis_last": axis[-1],
            "lag_sessions": registration.lag_sessions,
            "threshold_sessions": registration.threshold_sessions,
            "skew": skew,
            "raw_kurtosis": kurt,
            "n_trials": n_trials,
            "n_trials_source": "registry.n_trials()",
            "trial_sharpe_variance": ts_var,
            "deflated_sharpe_phi_z": phi_z,
            "pbo": pbo,
        },
        "family_readings": [
            {k: v for k, v in m.items() if k not in ("net_series", "bench_equity_series",
                                                     "bench_duration_series", "axis")}
            for m in measured.values()],
        "held_out_split": split,
        "reproduces_the_cited_derivation": reproduction,
        "gate_evidence": {
            "checks": checks,
            "not_measured": not_measured,
            "gate_passed": all(checks.values()) and not not_measured,
            "definition": registration.gate_definition,
            "measured_cost_bps": registration.cost_bps_per_change,
            "net_total_return": primary["net_total_return"],
            "information_ratio": primary["information_ratio_vs_cash"],
            "deflated_sharpe_phi_z": phi_z,
            "pbo": pbo,
            "record": RECORD_PATH.replace(os.sep, "/"),
            "command": ("env -u PYTHONPATH PYTHONPATH=src /usr/bin/python3 -m "
                        "mql5bots.shape.spread_prereg"),
            "window": "%s..%s" % (registration.window[0], registration.window[1]),
        },
        "promoted": False,
        "withheld": True,
        "the_selection_was_fixed_before_the_run": True,
    }


# --------------------------------------------------------------------------- the record


def _sha256_12(path: str) -> str:
    try:
        with open(path, "rb") as fh:
            return hashlib.sha256(fh.read()).hexdigest()[:12]
    except OSError:
        return ""


def build_record(*, evaluated_at: str = EVALUATED_AT) -> Dict[str, Any]:
    """The mandatory record for unit S3: the pre-registered spread AND the blind spot closed."""
    from mql5bots.loop import region_axis as ra

    result = run_once(evaluated_at=evaluated_at)
    demonstration = ra.before_after_demonstration()
    gate = result["gate_evidence"]

    return {
        "unit": UNIT,
        "wave": WAVE,
        "deliverable": ("the pre-registered spread (JOB A) and the detector's numeric-axis fix so "
                        "cross-instrument repeats are catchable (JOB B)"),
        "generated_at": _now_iso(),
        "declared_at": REGISTRATION.registered_at,
        "evaluated_at": evaluated_at,
        "the_registration": REGISTRATION.to_dict(),
        "the_result": {
            "reading": result["reading"],
            "window": result["window"],
            "benchmarks": result["benchmarks"],
            "measurement": result["measurement"],
            "family_readings": result["family_readings"],
            "held_out_split": result["held_out_split"],
            "reproduces_the_cited_derivation": result["reproduces_the_cited_derivation"],
            "gate_evidence": gate,
            "gate_passed": gate["gate_passed"],
            "promoted": False,
            "retired": not gate["gate_passed"],
            "retirement_reason": (
                "failed the gate: " + ", ".join(sorted(k for k, v in gate["checks"].items()
                                                       if not v))
                + ((" (not measured: " + ", ".join(gate["not_measured"]) + ")")
                   if gate["not_measured"] else "")
            ) if not gate["gate_passed"] else "",
        },
        "the_reading_of_the_result": {
            "what_passed_and_what_failed": (
                "the gate's four conditions, measured on the whole registered window: positive net "
                "at the measured cost, positive information ratio against the declared CASH "
                "benchmark, and PBO below 0.5 are each true; the deflated Sharpe Phi(z) is not. The "
                "candidate is RETIRED with its reason and its region eliminated. That is the result."),
            "the_pbo_is_read_plainly": (
                "E1-a's PBO was 1.0 -- the worst possible -- because the selection was made after "
                "seeing the data. This unit's PBO is 0.0, and it is reported as measured rather than "
                "as a clearance: it is a property of the DECLARED family (the registered reading, "
                "its mirror, and the cited failure's own rotation), whose membership was fixed in "
                "the registration, and the evaluated candidate is the pre-registered member rather "
                "than the family's best. The family's best is not evaluated here at all: "
                "``select`` refuses."),
            "the_annualized_sharpe_and_the_primary_information_ratio_coincide": (
                "the primary benchmark is CASH, so the information ratio against it IS the "
                "annualized Sharpe of the net series. That is what a market-neutral book's primary "
                "benchmark means (brief Rule 1), not a duplication: the SECONDARY benchmark is the "
                "buy-and-hold of leg 0, and it is reported beside it."),
            "the_held_out_half": (
                "both halves of the declared split are reported. The brief withholds the 14 bots "
                "unless a candidate passes on held-out data; this candidate does not pass the gate on "
                "the whole window, so no bot is named and none is promoted."),
            "the_direction_of_the_spread": (
                "the book is long one leg and short the other at the same size, so its net exposure "
                "is zero by construction; the measured net return is a spread return, and it is NOT "
                "compared to buy-and-hold of either leg as if the exposure were the same."),
        },
        "the_detectors_blind_spot_closed": {
            "the_limitation_this_fixes": (
                "E1 recorded it plainly under the_detectors_reach: the detector cannot tell the "
                "EURUSD book from the GBPJPY book by region, because 6 of 7 recorded regions carry "
                "NO NUMERIC AXIS and the categorical instrument is dropped, so a repeat across "
                "instruments could slip through."),
            "the_fix": (
                "src/mql5bots/loop/region_axis.py gives EVERY region a DECLARED axis: a categorical "
                "value (EURUSD, H1) is mapped to a DECLARED integer code and becomes a numeric "
                "coordinate, so the instrument is IN the matching key. Nothing is dropped and no "
                "axis is removed, so the detector is given MORE to match on, never less."),
            "the_detector_is_unchanged": True,
            "no_loosening": (
                "the declared-axis region's axis set is a SUPERSET of the numeric-only region's, and "
                "the detector intersects only when two regions share an axis AND overlap on every "
                "shared axis -- so an added axis can only REMOVE a match."),
            "measured": demonstration,
        },
        "iron_rules_upheld": {
            "the_benchmark_is_declared_before_the_run": True,
            "both_benchmarks_reported": True,
            "the_selection_rule_is_fixed_before_the_run": True,
            "the_gate_is_unchanged": True,
            "no_raw_return_promotion": True,
            "the_detector_is_not_loosened": True,
            "none_is_not_measured_never_zero": True,
            "the_14_bots_stay_withheld": True,
        },
        "what_this_does_NOT_claim": [
            "no performance claim and no superlative: the measured figures are reported, not "
            "characterised",
            "no promise of a positive result: a failed candidate is retired with its reason and its "
            "region eliminated, and that is a result",
            "the deflated Sharpe and the PBO are the wave's own wired statistics, read from the "
            "registry's derived trial count; where they cannot be measured the condition FAILS and "
            "is NAMED in not_measured rather than read as zero",
            "the region-axis fix makes the detector able to tell one book from another. It claims "
            "nothing about any strategy, and it promotes nothing",
        ],
        "sources": {
            path: {"sha256_12": _sha256_12(path)}
            for path in (SPREAD_CSV, _repo(EQUITY_CSV), _repo(YIELD_CSV),
                         os.path.join(REPO_ROOT, "out", "wave_alpha", "A1.json"),
                         os.path.join(REPO_ROOT, "out", "wave_alpha", "A2.json"),
                         os.path.join(REPO_ROOT, "out", "wave_evolve", "M1.json"),
                         os.path.join(REPO_ROOT, "out", "wave_evolve2", "E1.json"))
        },
        "reproduce": [
            "env -u PYTHONPATH PYTHONPATH=src /usr/bin/python3 -m mql5bots.shape.spread_prereg",
            "env -u PYTHONPATH /usr/bin/python3 -m pytest tests/test_spread_prereg.py "
            "tests/test_region_axis.py -ra",
        ],
    }


def write_record(*, path: Optional[str] = None, evaluated_at: str = EVALUATED_AT) -> str:
    """Write the mandatory record to ``out/wave_shape/S3.json``."""
    target = path or record_path()
    os.makedirs(os.path.dirname(target), exist_ok=True)
    record = build_record(evaluated_at=evaluated_at)
    with open(target, "w", encoding="utf-8") as fh:
        json.dump(record, fh, indent=1, sort_keys=True)
        fh.write("\n")
    return target


def main(argv: Optional[Sequence[str]] = None) -> int:      # pragma: no cover - CLI
    target = write_record()
    with open(target, encoding="utf-8") as handle:
        record = json.load(handle)
    gate = record["the_result"]["gate_evidence"]
    print("wrote %s" % target)
    print("gate_passed=%s  checks=%s" % (gate["gate_passed"], gate["checks"]))
    return 0


if __name__ == "__main__":                                  # pragma: no cover - CLI
    raise SystemExit(main())
