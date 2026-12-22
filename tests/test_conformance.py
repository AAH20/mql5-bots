"""
Fleet conformance tests — ONE parametrized suite over the registry.

Per-implementation tests prove each strategy's happy path; only a registry-parametrized suite
proves the CONTRACT. Every strategy that registers itself is checked here, so a new module is
either conformant or visibly failing — it cannot be added invisibly.

Run: pytest tests/ -ra        (no -q: the summary line must survive)
"""
from __future__ import annotations

import pytest

from harness.evaluate import run_e2e, walk_forward
from harness.market import golden_bars, make_bars, stress_bars
from mql5bots import registry
from mql5bots.core import AccountState, Bar, ConfigError, Decision, RiskBreach, RiskLimits

BARS = golden_bars()

# Strategies the fleet is expected to ship. Missing ones are reported as XFAIL with a
# reason (a known limitation), never silently absent and never deleted to inflate a pass rate.
EXPECTED_FLEET = [
    "risk_governor",
    "onnx_bridge",
    "execution_almgren_chriss",
    "audit_trail",
    "news_guard",
    "quote_ladder",
]


def _strategies():
    found = registry.all_strategies()
    return sorted(found.items())


def test_registry_autodiscovers_at_least_one_strategy():
    found = registry.all_strategies()
    assert found, ("registry is EMPTY after a bare package import — auto-discovery is broken. "
                   "Every per-module test would pass while the package-level registry stays empty.")


@pytest.mark.parametrize("name,cls", _strategies())
def test_strategy_has_name_and_limits(name, cls):
    assert cls.name == name
    limits = getattr(cls, "limits", None)
    assert isinstance(limits, RiskLimits), "strategy must expose RiskLimits"
    limits.validate()


@pytest.mark.parametrize("name,cls", _strategies())
def test_params_roundtrip(name, cls):
    s = cls()
    original = dict(s.params())
    assert original, "params() must expose a non-empty search space for the evolution harness"
    for k, v in original.items():
        assert isinstance(k, str) and isinstance(v, float)
    s.set_params(original)
    assert s.params() == original
    with pytest.raises(ConfigError):
        s.set_params({"__no_such_param__": 1.0})


@pytest.mark.parametrize("name,cls", _strategies())
def test_never_returns_a_naked_entry(name, cls):
    """The iron invariant: no entry decision without a stop. Checked over every fixture bar."""
    s = cls()
    bars = make_bars(n=120, seed=99, regime="mixed")
    acct = AccountState(balance=10_000.0, equity=10_000.0, day_start_equity=10_000.0)
    hist = []
    for b in bars:
        d = s.on_bar(b, hist, acct)
        assert isinstance(d, Decision)
        if d.action in ("buy", "sell"):
            assert d.stop is not None, "%s emitted a naked entry on %r" % (name, b)
            assert d.lots > 0
        d.validate()
        hist.append(b)


@pytest.mark.parametrize("name,cls", _strategies())
def test_is_deterministic(name, cls):
    """Same input, same output — a strategy that reads a clock or RNG is untestable."""
    a = run_e2e(cls, BARS[:150])
    b = run_e2e(cls, BARS[:150])
    assert a.metrics == b.metrics, "%s is not deterministic" % name


@pytest.mark.parametrize("name,cls", _strategies())
def test_e2e_runs_clean_on_the_golden_fixture(name, cls):
    res = run_e2e(cls, BARS)
    assert res.bars == len(BARS)
    assert len(res.equity) == len(BARS)
    assert res.errors == [], "strategy raised during e2e: %s" % res.errors[:3]
    assert res.risk_breaches == 0, "risk gate failed %d time(s)" % res.risk_breaches


@pytest.mark.parametrize("name,cls", _strategies())
def test_drawdown_gate_fires_on_the_crash_fixture(name, cls):
    """On a crash series the strategy must stop opening positions, not average down."""
    res = run_e2e(cls, stress_bars())
    assert res.errors == []
    assert res.risk_breaches == 0
    assert res.metrics["max_drawdown"] is not None
    assert res.metrics["max_drawdown"] <= cls().limits.max_drawdown * 1.5, (
        "%s drew down %.3f, beyond the %.3f limit" % (name, res.metrics["max_drawdown"],
                                                      cls().limits.max_drawdown))


@pytest.mark.parametrize("name", EXPECTED_FLEET)
def test_expected_fleet_strategy_is_registered(name):
    found = registry.all_strategies()
    if name not in found:
        pytest.xfail("not implemented yet — expected fleet member %r" % name)
    assert name in found


def test_walk_forward_folds_are_disjoint_and_ordered():
    folds = walk_forward(300, folds=3)
    assert folds, "expected at least one fold"
    for (ts, te), (vs, ve) in folds:
        assert ts < te <= vs < ve, "train/test ranges must not overlap"


def test_metrics_return_none_rather_than_inventing_a_number():
    """A degenerate series has no Sharpe. It must be None, not 0.0 or a plausible figure."""
    from harness.evaluate import sharpe
    assert sharpe([]) is None
    assert sharpe([0.01]) is None
    assert sharpe([0.0, 0.0, 0.0, 0.0]) is None
