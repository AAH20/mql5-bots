"""
TDD contract for bot #6' — Apex_EMBasket, the MACRO ALLOCATOR.

Written BEFORE the implementation. The module import is deliberately LAZY (inside `_cls`
and friends): in the RED run the module does not exist, `registry.all_strategies()` has no
`em_basket`, and every test fails with an AssertionError that NAMES the missing behaviour —
never a bare ModuleNotFoundError that would hide whether the assertions have teeth.

WHAT THIS FILE PINS
  1. REGISTRATION — @register, `name == "em_basket"`, valid RiskLimits.
  2. IT IS AN ALLOCATOR, NOT A TIMING SWITCH — `weight_for(name)` returns a float in
     [0.0, 1.0] and weights a risk-on macro regime HIGHER than a risk-off one, and that
     weight SCALES the delegated position size. This is the refuted-idea regression: a
     sustained inversion (2019/2020 *lost* while not inverted; 2022/2024 were inverted and
     *profitable*) must NOT be used to block trading in a winning year. It scales, it does
     not switch.
  3. FAIL CLOSED — with no injected regime the allocator HOLDS and never delegates. A
     missing macro read must not silently run the child as if the regime were risk-on.
  4. DELEGATE ONLY WHEN RISK-ON — with a risk-on regime and an injected child, on_bar
     forwards the child's entry (resized through `core.position_size`).
  5. IRON INVARIANTS — R3: every size is `position_size(...)` clamped to `limits.max_lot`;
     R4: no entry without a stop over every fixture bar, and a stopless child entry is
     refused rather than forwarded.
  6. THE HARD GATE IS CONSULTED FIRST (R2) and its Decision wins even in a risk-on regime.
  7. DETERMINISM (R5), PARAMS round-trip and ConfigError on unknown/out-of-range (R6).
  8. E2E clean over `make_bars(n=200, seed=7005, regime="chop")`: no errors, no breaches.

Run: pytest tests/test_em_basket.py -ra   (no -q: the summary line must survive)
"""
from __future__ import annotations

from typing import List

import pytest

from harness.market import make_bars
from mql5bots import registry
from mql5bots.core import AccountState, Bar, ConfigError, Decision, Position, RiskLimits

NAME = "em_basket"

# The two macro reads the allocator is handed. `inverted` is the yield-curve flag the
# measurement is about; `vix` is the companion stress reading.
RISK_ON = {"inverted": False, "vix": 14.0}
RISK_OFF = {"inverted": True, "vix": 38.0}


def _missing() -> AssertionError:
    return AssertionError(
        "em_basket is not registered: src/mql5bots/em_basket.py is missing, or the class it "
        "defines is not decorated with @register under name %r" % NAME)


def _cls():
    """The registered class. Raises a NAMED AssertionError while the module is unwritten."""
    if NAME not in registry.all_strategies():
        raise _missing()
    return registry.get(NAME)


class _AlwaysBuy:
    """Injected child: always proposes a fully-stopped long. Stateless and deterministic."""

    name = "always_buy_child"

    def __init__(self, stop_distance: float = 5.0) -> None:
        self._stop_distance = float(stop_distance)

    def on_bar(self, bar, history, account):
        return Decision(action="buy", lots=1.0, stop=bar.close - self._stop_distance,
                        reason="always buy child")

    def params(self):
        return {"stop_distance": float(self._stop_distance)}

    def set_params(self, params):
        if "stop_distance" in params:
            self._stop_distance = float(params["stop_distance"])


class _NakedChild:
    """A deliberately defective child: an entry with NO stop. Must never be forwarded."""

    name = "naked_child"

    def on_bar(self, bar, history, account):
        return Decision(action="buy", lots=1.0, stop=None, reason="naked entry")

    def params(self):
        return {"unused": 0.0}

    def set_params(self, params):
        return None


def _acct(equity: float = 10_000.0, positions: int = 0, peak: float = None) -> AccountState:
    a = AccountState(balance=equity, equity=equity, day_start_equity=equity,
                     peak_equity=peak)
    for i in range(positions):
        a.positions.append(Position(symbol="EURUSD", side="buy", lots=0.1,
                                    entry=1.10, stop=1.09, ticket=i + 1))
    return a


def _bar(price: float = 2000.0) -> Bar:
    return Bar(time=1_760_000_000, open=price, high=price + 1.0, low=price - 1.0,
               close=price)


def _bars(n: int = 200) -> List[Bar]:
    return make_bars(n=n, seed=7005, regime="chop")


# ------------------------------------------------------------------ registration

def test_em_basket_is_registered():
    assert NAME in registry.all_strategies(), (
        "module must register itself via @register — auto-discovery imports the sibling and "
        "the conformance suite parametrizes over the registry, so a missing entry is visible")


def test_exposes_name_and_valid_limits():
    cls = _cls()
    assert cls.name == NAME
    assert isinstance(cls.limits, RiskLimits)
    cls.limits.validate()


# ------------------------------------------------------------------ the allocator (the thesis)

def test_weight_for_is_bounded_and_favours_risk_on():
    cls = _cls()
    on = cls(regime=dict(RISK_ON))
    off = cls(regime=dict(RISK_OFF))
    closed = cls()

    w_on = on.weight_for("fade_extreme")
    w_off = off.weight_for("fade_extreme")
    w_closed = closed.weight_for("fade_extreme")

    for label, w in (("risk_on", w_on), ("risk_off", w_off), ("no_regime", w_closed)):
        assert isinstance(w, float), "%s weight must be a float, got %r" % (label, type(w))
        assert 0.0 <= w <= 1.0, "%s weight %r escaped [0.0, 1.0]" % (label, w)

    assert w_on > w_off, (
        "the allocator must weight a risk-on regime ABOVE a risk-off one; got on=%r off=%r"
        % (w_on, w_off))


def test_weight_depends_on_the_regime_not_the_strategy_name():
    a = _cls()(regime=dict(RISK_ON))
    assert a.weight_for("anything") == a.weight_for("something_else")


def test_risk_on_weight_scales_the_delegated_size():
    """The regime SCALES size — the refuted idea was to use it as an on/off switch."""
    cls = _cls()
    limits = RiskLimits(max_lot=100.0)          # wide cap so the risk budget binds
    full = cls(regime=dict(RISK_ON), child=_AlwaysBuy(stop_distance=5.0), limits=limits)
    half = cls(regime=dict(RISK_ON), child=_AlwaysBuy(stop_distance=5.0), limits=limits)
    half.set_params({"risk_on_scale": 0.5, "risk_off_scale": 0.25})

    acct = _acct(equity=1_000.0)
    bar = _bar()
    d_full = full.on_bar(bar, _bars(60), acct)
    d_half = half.on_bar(bar, _bars(60), acct)

    assert d_full.action == "buy" and d_half.action == "buy"
    assert d_half.lots < d_full.lots, (
        "a half risk-on scale must allocate a strictly smaller size (%r vs %r)"
        % (d_half.lots, d_full.lots))


# ------------------------------------------------------------------ fail closed & delegation

def test_holds_when_no_regime_is_supplied():
    """Fail CLOSED: no macro read must not silently delegate to the child."""
    s = _cls()(child=_AlwaysBuy())
    d = s.on_bar(_bar(), _bars(60), _acct())
    assert d.action == "hold", (
        "with no injected regime the allocator must HOLD, got %r" % d.action)
    assert d.lots == 0.0, "a fail-closed hold must not carry lots"


def test_holds_in_a_risk_off_regime():
    s = _cls()(child=_AlwaysBuy(), regime=dict(RISK_OFF))
    d = s.on_bar(_bar(), _bars(60), _acct())
    assert d.action == "hold", (
        "a risk-off regime must not delegate to the child, got %r" % d.action)


def test_delegates_to_the_child_only_when_risk_on():
    s = _cls()(child=_AlwaysBuy(stop_distance=5.0), regime=dict(RISK_ON))
    bar = _bar()
    d = s.on_bar(bar, _bars(60), _acct())
    assert d.action == "buy", (
        "a risk-on regime with an injected child must forward the child's entry, got %r"
        % d.action)
    assert d.stop is not None and d.stop < bar.close, "the long's stop must sit below entry"
    assert d.lots > 0.0


def test_hard_gate_wins_even_in_a_risk_on_regime():
    """R2: the hard gate is consulted FIRST; its Decision is returned unchanged."""
    s = _cls()(child=_AlwaysBuy(), regime=dict(RISK_ON))
    breached = _acct(equity=7_000.0, positions=1, peak=10_000.0)   # drawdown 30% > 20%
    d = s.on_bar(_bar(), _bars(60), breached)
    assert d.action == "close", (
        "the drawdown gate must fire before delegation, got %r" % d.action)


# ------------------------------------------------------------------ iron invariants

def test_never_emits_a_naked_entry_over_every_fixture_bar():
    s = _cls()(child=_AlwaysBuy(stop_distance=5.0), regime=dict(RISK_ON))
    hist: List[Bar] = []
    entries = 0
    for b in _bars(150):
        d = s.on_bar(b, hist, _acct())
        assert isinstance(d, Decision)
        if d.action in ("buy", "sell"):
            entries += 1
            assert d.stop is not None, "naked entry at %r" % (b,)
            assert d.lots > 0.0
        d.validate()
        hist.append(b)
    assert entries > 0, "the fixture never produced an entry, so R4 was not exercised"


def test_refuses_a_child_entry_that_carries_no_stop():
    s = _cls()(child=_NakedChild(), regime=dict(RISK_ON))
    d = s.on_bar(_bar(), _bars(60), _acct())
    assert d.action == "hold", (
        "a stopless child entry must be refused, not forwarded; got %r" % d.action)


def test_never_exceeds_limits_max_lot():
    limits = RiskLimits(max_lot=0.1)
    s = _cls()(child=_AlwaysBuy(stop_distance=5.0), regime=dict(RISK_ON), limits=limits)
    # A huge equity with a tight stop makes position_size() propose a size far above the cap.
    d = s.on_bar(_bar(), _bars(60), _acct(equity=10_000_000.0))
    assert d.action == "buy"
    assert d.lots <= limits.max_lot, (
        "R3: proposed %r lots, above the %r cap — the strategy sized past its own limits"
        % (d.lots, limits.max_lot))


# ------------------------------------------------------------------ determinism

def test_is_deterministic():
    """R5: no clock, no RNG — identical inputs give an identical decision sequence."""
    a = _cls()(child=_AlwaysBuy(stop_distance=5.0), regime=dict(RISK_ON))
    b = _cls()(child=_AlwaysBuy(stop_distance=5.0), regime=dict(RISK_ON))
    hist: List[Bar] = []
    for bar in _bars(90):
        da = a.on_bar(bar, hist, _acct())
        db = b.on_bar(bar, hist, _acct())
        assert da == db, "same inputs diverged at bar %r" % (bar,)
        hist.append(bar)


# ------------------------------------------------------------------ params

def test_params_are_a_non_empty_search_space_and_roundtrip():
    s = _cls()()
    p = dict(s.params())
    assert p, "params() must expose a search space for the evolution harness"
    for k, v in p.items():
        assert isinstance(k, str) and isinstance(v, float)
    s.set_params(p)
    assert s.params() == p
    with pytest.raises(ConfigError):
        s.set_params({"__no_such_param__": 1.0})


def test_rejects_out_of_range_parameters():
    cls = _cls()
    with pytest.raises(ConfigError):
        cls(risk_on_scale=1.5)      # above the [0, 1] band
    with pytest.raises(ConfigError):
        cls(risk_off_scale=-0.1)    # below the [0, 1] band
    with pytest.raises(ConfigError):
        cls().set_params({"risk_on_scale": 2.0})


# ------------------------------------------------------------------ e2e through the fleet

def test_runs_clean_end_to_end_and_breaches_nothing():
    from harness.evaluate import run_e2e
    res = run_e2e(_cls(), make_bars(n=200, seed=7005, regime="chop"))
    assert res.errors == [], "strategy raised during e2e: %s" % res.errors[:3]
    assert res.risk_breaches == 0, "risk gate failed %d time(s)" % res.risk_breaches
