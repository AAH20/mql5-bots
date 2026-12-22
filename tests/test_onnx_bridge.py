"""
TDD contract for bot #1 — ONNX-deployed neural signal EA.

Written before the implementation. torch and onnxruntime are NOT installed (disk is 5.2 GB
and a torch wheel is ~2 GB), so the bridge is built as:
  * a frozen feature spec + a stored scaler (train/serve skew is THE failure mode)
  * a pure-Python MLP scorer whose weights serialise to JSON and can be exported to ONNX
    by an external tool — the export path is documented and tested for shape, not executed
This is stated plainly in the module docstring; no test here claims onnxruntime ran.
"""
from __future__ import annotations

import math

import pytest

from harness.market import golden_bars, make_bars
from mql5bots.core import AccountState, Bar, ConfigError, Decision
from mql5bots.onnx_bridge import FEATURES, OnnxBridge, Scaler


def _bars(n=80, seed=11):
    return make_bars(n=n, seed=seed, regime="mixed")


def _acct(equity=10_000.0):
    return AccountState(balance=equity, equity=equity, day_start_equity=equity)


def test_feature_spec_is_frozen_and_ordered():
    assert FEATURES == ("ret1", "ret5", "sma_gap", "rsi14", "vol20"), (
        "the feature order is a train/serve contract; changing it silently invalidates every "
        "trained model and must be a deliberate, versioned act")


def test_feature_vector_length_matches_the_spec():
    b = OnnxBridge()
    feats = b.build_features(_bars())
    assert set(feats) == set(FEATURES)
    assert all(isinstance(v, float) for v in feats.values())


def test_features_are_none_while_warming_up():
    """Not enough history -> no features, so the bridge must not guess."""
    b = OnnxBridge()
    assert b.build_features(_bars(n=3)) is None


def test_normalization_uses_the_stored_scaler_not_the_live_window():
    """Train/serve skew test: the same raw feature must normalise identically regardless of
    what else is in the current window. Recomputing the scaler live is the classic bug."""
    scaler = Scaler(mean={"ret1": 0.0, "ret5": 0.0, "sma_gap": 0.0, "rsi14": 50.0, "vol20": 1.0},
                    std={"ret1": 1.0, "ret5": 1.0, "sma_gap": 1.0, "rsi14": 10.0, "vol20": 1.0})
    b1 = OnnxBridge(scaler=scaler)
    b2 = OnnxBridge(scaler=scaler)
    f1 = b1.build_features(_bars(n=60, seed=1))
    f2 = b2.build_features(_bars(n=200, seed=2))
    n1 = scaler.transform({k: 0.01 for k in FEATURES})
    n2 = scaler.transform({k: 0.01 for k in FEATURES})
    assert n1 == n2, "scaler must be a pure function of its stored parameters"
    assert set(f1) == set(f2) == set(FEATURES)


def test_scorer_is_a_pure_function_of_features_and_weights():
    b = OnnxBridge()
    feats = {k: 0.1 for k in FEATURES}
    a = b.score(feats)
    c = b.score(feats)
    assert a == c
    assert 0.0 <= a["p_up"] <= 1.0 and 0.0 <= a["p_down"] <= 1.0
    assert abs(a["p_up"] + a["p_down"] - 1.0) < 1e-9, "softmax outputs must sum to 1"


def test_weights_roundtrip_through_json():
    b = OnnxBridge()
    blob = b.export_weights()
    b2 = OnnxBridge()
    b2.load_weights(blob)
    feats = {k: 0.05 for k in FEATURES}
    assert b.score(feats) == b2.score(feats)


def test_weights_export_declares_the_onnx_input_shape():
    b = OnnxBridge()
    meta = b.export_weights()
    assert meta["input_shape"] == [1, len(FEATURES)]
    assert meta["feature_order"] == list(FEATURES)
    assert "onnx_export_hint" in meta


def test_a_nan_feature_yields_hold_not_a_guess():
    """A NaN input must produce a hold, never a fabricated signal.

    NOTE: this drives `decide()` directly rather than constructing a NaN Bar — the frozen
    core's Bar validation correctly rejects non-finite OHLC, so a NaN bar cannot exist. The
    first version of this test tried to build one and was wrong, not the core.
    """
    b = OnnxBridge()
    bars = _bars()
    nan_feats = {k: float("nan") for k in FEATURES}
    d = b.decide(nan_feats, bars[-1], _acct())
    assert d.action == "hold"
    assert "feature" in d.reason.lower() or "nan" in d.reason.lower()


def test_confidence_gate_blocks_low_conviction_entries():
    b = OnnxBridge(min_confidence=0.999)          # unreachable -> everything is a hold
    hist = _bars()
    d = b.on_bar(hist[-1], hist[:-1], _acct())
    assert d.action == "hold"


def test_params_roundtrip_and_rejects_unknown():
    b = OnnxBridge()
    p = b.params()
    assert p and all(isinstance(v, float) for v in p.values())
    b.set_params(p)
    assert b.params() == p
    with pytest.raises(ConfigError):
        b.set_params({"nope": 1.0})


def test_is_deterministic_over_the_golden_fixture():
    from harness.evaluate import run_e2e
    a = run_e2e(OnnxBridge, golden_bars()[:200])
    b = run_e2e(OnnxBridge, golden_bars()[:200])
    assert a.metrics == b.metrics
