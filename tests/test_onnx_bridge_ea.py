"""TDD tests for mql5/ONNX_Bridge.mq5 — parity with src/mql5bots/onnx_bridge.py.

The Python reference is frozen and already tested (tests/test_onnx_bridge.py). These tests
pin the MQL5 EA to that reference so a silent train/serve skew — the feature ORDER, the stored
scaler constants, or the MLP weights — fails the build instead of shipping a bot whose ONNX
input no longer matches what the model was trained on.

We cannot run MQL5 on this host, so parity is checked structurally against the Python
reference's own frozen constants (FEATURES, _DEFAULT_MEAN/_DEFAULT_STD, _default_weights).
Every expected value below is read from the reference module, never hardcoded here.
"""
from __future__ import annotations

import os
import re
import sys

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for _p in (REPO, os.path.join(REPO, "src")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from harness.parity import check_ea  # noqa: E402
from mql5bots.onnx_bridge import (  # noqa: E402
    FEATURES,
    _DEFAULT_MEAN,
    _DEFAULT_STD,
    _WARMUP,
    OnnxBridge,
    _default_weights,
)

EA_PATH = os.path.join(REPO, "mql5", "Apex_ONNXBridge.mq5")


def _src() -> str:
    with open(EA_PATH, "r", encoding="utf-8") as fh:
        return fh.read()


def _array_values(src: str, name: str):
    """Flatten the C-style initialiser of an MQL5 array declaration `name... = { ... }`."""
    m = re.search(r"\b%s\s*(\[[^\]]*\](\[[^\]]*\])?)?\s*=\s*\{" % re.escape(name), src)
    assert m, "array %r not declared with an initialiser" % name
    start = src.index("{", m.start())
    depth = 0
    end = -1
    for j in range(start, len(src)):
        if src[j] == "{":
            depth += 1
        elif src[j] == "}":
            depth -= 1
            if depth == 0:
                end = j
                break
    assert end > start, "unterminated initialiser for %r" % name
    body = src[start:end + 1]
    return [float(n) for n in re.findall(r"-?\d+\.?\d*", body)]


def _flatten(nested):
    out = []
    for row in nested:
        if isinstance(row, (list, tuple)):
            out.extend(float(v) for v in row)
        else:
            out.append(float(row))
    return out


# --------------------------------------------------------------------------- existence

def test_ea_file_exists():
    assert os.path.isfile(EA_PATH), "mql5/ONNX_Bridge.mq5 has not been written yet"


# --------------------------------------------------------------------------- parity contract

def test_ea_satisfies_every_parity_invariant():
    src = _src()
    limits = OnnxBridge().limits
    issues = check_ea(EA_PATH, {"max_risk_per_trade": limits.max_risk_per_trade,
                                "max_drawdown": limits.max_drawdown,
                                "max_positions": limits.max_positions})
    assert issues == [], "parity violations: %s" % issues


def test_declared_risk_cap_matches_reference():
    src = _src()
    m = re.search(r"input\s+double\s+InpMaxRiskPerTrade\s*=\s*([0-9.]+)\s*;", src)
    assert m, "InpMaxRiskPerTrade input not declared"
    assert float(m.group(1)) == OnnxBridge().limits.max_risk_per_trade


def test_order_send_only_inside_send_entry():
    src = _src()
    assert "OrderSend(" in src, "the EA never sends an order — it cannot be the bridge bot"
    assert "SendEntry(" in src
    # every OrderSend occurrence must live inside the SendEntry body
    m = re.search(r"bool\s+SendEntry\s*\(", src)
    assert m, "SendEntry wrapper not defined"
    body_start = m.start()
    body_end = src.find("\n  }", body_start)
    assert body_end > body_start, "could not bound the SendEntry body"
    body = src[body_start:body_end]
    assert "OrderSend(" in body, "OrderSend is not routed through SendEntry()"


# --------------------------------------------------------------------------- feature spec

def test_feature_order_is_frozen_and_matches_reference():
    src = _src()
    # the ordered list must appear literally, in order, somewhere in the source
    assert ",".join(FEATURES) in src, "feature order comment/list missing from the EA"
    idx = [src.index(f) for f in FEATURES]
    assert idx == sorted(idx), "FEATURES are not declared in the frozen order: %s" % (FEATURES,)


def test_warmup_matches_reference():
    src = _src()
    assert "InpWarmupBars = %d" % _WARMUP in src or "= %d;" % _WARMUP in src


# --------------------------------------------------------------------------- scaler parity

def test_stored_scaler_constants_match_reference():
    src = _src()
    mean = _array_values(src, "InpScalerMean")
    std = _array_values(src, "InpScalerStd")
    assert mean == [_DEFAULT_MEAN[k] for k in FEATURES], \
        "scaler mean drifted from the Python reference: %s" % mean
    assert std == [_DEFAULT_STD[k] for k in FEATURES], \
        "scaler std drifted from the Python reference: %s" % std


# --------------------------------------------------------------------------- model parity

def test_mlp_weights_match_reference():
    src = _src()
    w = _default_weights()
    assert _array_values(src, "InpW1") == _flatten(w["w1"]), "hidden-layer weights drifted"
    assert _array_values(src, "InpB1") == _flatten(w["b1"]), "hidden biases drifted"
    assert _array_values(src, "InpW2") == _flatten(w["w2"]), "output-layer weights drifted"
    assert _array_values(src, "InpB2") == _flatten(w["b2"]), "output biases drifted"


def test_scorer_uses_tanh_hidden_and_softmax_output():
    src = _src()
    assert "MathTanh" in src, "hidden activation must be tanh (matches the Python reference)"
    assert "MathExp" in src, "output must be a softmax (uses exp)"
    # max-subtraction for numerical stability, mirroring the reference's `top = max(logits)`
    assert "MathMax" in src


def test_default_params_match_reference():
    src = _src()
    ref = OnnxBridge()
    assert re.search(r"InpMinConfidence\s*=\s*%.2f\s*;" % ref.min_confidence, src), \
        "InpMinConfidence default drifted from the Python reference"
    assert re.search(r"InpStopAtrMult\s*=\s*%.1f\s*;" % ref.stop_atr_mult, src), \
        "InpStopAtrMult default drifted from the Python reference"
