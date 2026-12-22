"""
TDD contract for the ONNX export + train/serve parity harness (bot #1, agent-02).

WHY THIS FILE EXISTS: an ONNX-deployed EA has two runtimes — the Python trainer and the MT5
terminal. If the weights and the scaler that ship are not the ones the scorer used, the EA
silently trades a different model. That is train/serve skew, and it is the failure mode that
makes AI EAs fail in production. It is fully testable with no ML runtime at all.

torch and onnxruntime are NOT installed on this host (a torch wheel is ~2 GB; 5.2 GB free) and
must NOT be added. So this harness cannot produce or execute a real .onnx graph, and no test
here claims it did. What it CAN do, and what is asserted below:

  * export the stored weights + scaler as a DETERMINISTIC, JSON-serialisable descriptor of
    plain arrays (no torch / onnxruntime / numpy type may leak into it) that the .mq5 can
    embed directly, and
  * prove the exported numbers reproduce the Python scorer's outputs within a stated numeric
    tolerance, reporting the tolerance AND the max observed deviation as measured numbers, and
  * prove a deliberate skew (scaler or weight mismatch) makes that parity assertion FAIL — a
    suite that cannot fail is indistinguishable from one that asserts nothing.

The feature spec is imported from the frozen bridge module and is never restated here.
"""
from __future__ import annotations

import json
from typing import Any, Dict, List

import pytest

from harness.market import golden_bars, stress_bars
from mql5bots import onnx_bridge as ob
from mql5bots.core import ConfigError
from mql5bots.onnx_bridge import FEATURES, OnnxBridge, Scaler

import harness.onnx_export as oe


# --------------------------------------------------------------------------- helpers

def _bridge() -> OnnxBridge:
    return OnnxBridge()


def _raw_vectors(limit: int = 300) -> List[Dict[str, float]]:
    """Deterministic raw (un-normalised) feature vectors from the shared fixtures."""
    out: List[Dict[str, float]] = []
    for bars in (golden_bars(), stress_bars()):
        b = OnnxBridge()
        for k in range(21, len(bars) + 1):
            feats = b.build_features(bars[:k])
            if feats is not None:
                out.append(feats)
            if len(out) >= limit:
                return out
    return out


_ALLOWED_JSON_TYPES = (dict, list, str, int, float, bool, type(None))


def _assert_plain_json(node: Any, path: str = "$") -> None:
    """Every node must be a JSON-native type. A framework object here is a defect."""
    assert isinstance(node, _ALLOWED_JSON_TYPES), (
        "non-JSON type %r at %s — a framework type leaked into the descriptor"
        % (type(node).__name__, path))
    if isinstance(node, dict):
        for k, v in node.items():
            assert isinstance(k, str), "non-string key %r at %s" % (k, path)
            _assert_plain_json(v, "%s.%s" % (path, k))
    elif isinstance(node, list):
        for i, v in enumerate(node):
            _assert_plain_json(v, "%s[%d]" % (path, i))


# --------------------------------------------------------------------------- feature spec

def test_feature_spec_is_imported_from_the_frozen_bridge_not_redefined():
    """The exporter must re-export the authoritative tuple, never restate it.

    `is` (not `==`) is the assertion: a copy would pass `==` and drift later.
    """
    assert oe.FEATURES is ob.FEATURES, (
        "harness/onnx_export.py must import FEATURES from mql5bots.onnx_bridge; a local copy "
        "would silently diverge from the frozen train/serve contract")


def test_descriptor_feature_order_is_the_frozen_order():
    blob = oe.export_descriptor(_bridge())
    assert blob["feature_order"] == list(ob.FEATURES)
    assert blob["input_shape"] == [1, len(ob.FEATURES)]


# --------------------------------------------------------------------------- shape of the artifact

def test_descriptor_is_plain_json_with_no_framework_types():
    blob = oe.export_descriptor(_bridge())
    _assert_plain_json(blob)
    text = oe.to_json(blob)
    assert json.loads(text) == blob, "descriptor must survive a JSON text round-trip exactly"


def test_export_is_deterministic():
    a = oe.export_descriptor(_bridge())
    b = oe.export_descriptor(_bridge())
    assert a == b
    assert oe.to_json(a) == oe.to_json(b), "two exports of the same model must be byte-identical"


def test_descriptor_is_versioned():
    blob = oe.export_descriptor(_bridge())
    assert blob["format"] == oe.DESCRIPTOR_FORMAT
    assert blob["format_version"] == oe.DESCRIPTOR_VERSION


def test_descriptor_carries_scaler_and_weights_as_plain_arrays():
    bridge = _bridge()
    blob = oe.export_descriptor(bridge)
    assert blob["scaler"]["mean"] == [bridge.scaler.mean[k] for k in ob.FEATURES]
    assert blob["scaler"]["std"] == [bridge.scaler.std[k] for k in ob.FEATURES]

    w1, b1 = blob["layers"]["w1"], blob["layers"]["b1"]
    w2, b2 = blob["layers"]["w2"], blob["layers"]["b2"]
    assert len(w1) == len(b1) == 3
    assert all(len(row) == len(ob.FEATURES) for row in w1)
    assert len(w2) == len(b2) == 2
    assert all(len(row) == len(b1) for row in w2)
    assert b1 == bridge.weights["b1"] and b2 == bridge.weights["b2"]


# --------------------------------------------------------------------------- the parity assertion

def test_exported_weights_reproduce_the_python_scorer_within_tolerance():
    """The core contract: the descriptor alone must score exactly what the Python scorer does."""
    bridge = _bridge()
    blob = oe.export_descriptor(bridge)
    vectors = _raw_vectors()
    assert len(vectors) >= 100, "need a real sample of feature vectors, got %d" % len(vectors)

    worst = 0.0
    for raw in vectors:
        ref = bridge.score(bridge.scaler.transform(raw))
        got = oe.score_raw_from_descriptor(blob, raw)
        worst = max(worst, abs(ref["p_up"] - got["p_up"]), abs(ref["p_down"] - got["p_down"]))
    assert worst <= oe.PARITY_TOLERANCE, (
        "exported weights deviate %.6e from the scorer (tolerance %.1e)" % (worst, oe.PARITY_TOLERANCE))


def test_max_deviation_reports_a_measured_number_over_a_real_sample():
    bridge = _bridge()
    blob = oe.export_descriptor(bridge)
    dev = oe.max_deviation(bridge, blob, _raw_vectors())
    assert isinstance(dev, float)
    assert dev >= 0.0
    assert dev <= oe.PARITY_TOLERANCE


def test_assert_parity_returns_the_measured_deviation_on_success():
    bridge = _bridge()
    blob = oe.export_descriptor(bridge)
    dev = oe.assert_parity(bridge, blob, _raw_vectors(60))
    assert dev <= oe.PARITY_TOLERANCE


def test_parity_survives_a_json_text_round_trip():
    """The .mq5 embeds the serialised text, so parity must hold on the parsed text."""
    bridge = _bridge()
    text = oe.to_json(oe.export_descriptor(bridge))
    reparsed = json.loads(text)
    dev = oe.max_deviation(bridge, reparsed, _raw_vectors(120))
    assert dev <= oe.PARITY_TOLERANCE


# --------------------------------------------------------------------------- skew must fail

def test_a_deliberate_scaler_skew_makes_parity_fail():
    """Acceptance criterion: a scaler mismatch MUST break parity. Prove the suite has teeth."""
    bridge = _bridge()
    blob = json.loads(oe.to_json(oe.export_descriptor(bridge)))
    vectors = _raw_vectors(60)
    blob["scaler"]["mean"][0] += 0.5          # ret1 mean moved half a training sigma
    dev = oe.max_deviation(bridge, blob, vectors)
    assert dev > oe.PARITY_TOLERANCE, (
        "a 0.5-sigma scaler skew produced only %.3e deviation — parity has no teeth" % dev)
    with pytest.raises(oe.ParitySkew):
        oe.assert_parity(bridge, blob, vectors)


def test_a_deliberate_weight_tamper_makes_parity_fail():
    bridge = _bridge()
    blob = json.loads(oe.to_json(oe.export_descriptor(bridge)))
    vectors = _raw_vectors(60)
    blob["layers"]["w2"][0][0] += 0.25
    with pytest.raises(oe.ParitySkew):
        oe.assert_parity(bridge, blob, vectors)


def test_parity_skew_is_a_config_error():
    assert issubclass(oe.ParitySkew, ConfigError)
    assert issubclass(oe.ExportError, ConfigError)


# --------------------------------------------------------------------------- validation

def test_validate_rejects_a_tampered_feature_order():
    blob = oe.export_descriptor(_bridge())
    blob["feature_order"] = list(reversed(blob["feature_order"]))
    with pytest.raises(oe.ExportError):
        oe.validate_descriptor(blob)


def test_validate_rejects_inconsistent_layer_shapes():
    blob = oe.export_descriptor(_bridge())
    blob["layers"]["w1"] = blob["layers"]["w1"][:2]     # 2 rows but b1 still has 3
    with pytest.raises(oe.ExportError):
        oe.validate_descriptor(blob)


def test_export_refuses_non_finite_weights():
    """A NaN weight must fail loudly, never ship as a descriptor that scores garbage."""
    bridge = _bridge()
    weights = json.loads(json.dumps(bridge.weights))
    weights["w1"][0][0] = float("nan")
    with pytest.raises(oe.ExportError):
        oe.export_from_parts(weights, bridge.scaler)


def test_export_refuses_a_non_finite_scaler():
    """A zero std must fail loudly — normalisation would divide by zero at serve time."""
    bridge = _bridge()
    scaler = json.loads(json.dumps(bridge.scaler.to_dict()))
    scaler["std"]["rsi14"] = 0.0          # Scaler.to_dict() is keyed by feature, not indexed
    with pytest.raises(oe.ExportError):
        oe.export_from_parts(bridge.weights, scaler)


# --------------------------------------------------------------------------- .mq5 embedding form

def test_flat_arrays_round_trip_to_the_nested_layers():
    """The .mq5 cannot hold nested arrays conveniently, so flat + dims must reconstruct them."""
    blob = oe.export_descriptor(_bridge())
    arrays = oe.mql5_arrays(blob)
    _assert_plain_json(arrays)
    assert arrays["w1_rows"] == 3 and arrays["w1_cols"] == len(ob.FEATURES)
    assert arrays["w2_rows"] == 2 and arrays["w2_cols"] == 3
    assert len(arrays["w1"]) == 3 * len(ob.FEATURES)
    assert oe.layers_from_mql5_arrays(arrays) == blob["layers"]


def test_export_and_parity_are_not_hardcoded_to_the_placeholder_width():
    """A different hidden width must export and score with no code change."""
    weights = {"w1": [[0.1 * (r + 1) - 0.2 * c for c in range(len(ob.FEATURES))] for r in range(5)],
               "b1": [0.01 * r for r in range(5)],
               "w2": [[0.3 - 0.1 * r for _ in range(5)] for r in range(2)],
               "b2": [0.0, 0.02]}
    bridge = OnnxBridge(weights=weights)
    blob = oe.export_descriptor(bridge)
    assert len(blob["layers"]["b1"]) == 5
    assert oe.max_deviation(bridge, blob, _raw_vectors(40)) <= oe.PARITY_TOLERANCE


# --------------------------------------------------------------------------- reduced precision

def _fixture_model(seed: int = 20261012, hidden: int = 8):
    """A deterministic FIXTURE model with FULL float entropy — NOT a trained model.

    It exists only to measure how many decimal digits the .mq5 embedding needs. It was fitted
    to nothing and carries no accuracy claim. The placeholder bridge weights are short decimals
    (0.5, -0.3, 0.01, 50.0 …) that survive 4-digit rounding untouched, so they cannot answer a
    precision question — this fixture is the reason the digit floor below is measurable at all.
    """
    state = [seed & 0xFFFFFFFF]

    def nxt() -> float:
        state[0] = (1103515245 * state[0] + 12345) & 0x7FFFFFFF
        return state[0] / 0x7FFFFFFF

    def w(scale: float) -> float:
        return (nxt() - 0.5) * 2.0 * scale

    weights = {"w1": [[w(0.7) for _ in range(len(ob.FEATURES))] for _ in range(hidden)],
               "b1": [w(0.05) for _ in range(hidden)],
               "w2": [[w(0.9) for _ in range(hidden)] for _ in range(2)],
               "b2": [w(0.05) for _ in range(2)]}
    mean = {"ret1": w(0.001), "ret5": w(0.002), "sma_gap": w(0.001),
            "rsi14": 50.0 + w(3.0), "vol20": 0.01 + w(0.002)}
    std = {"ret1": 0.01 + abs(w(0.003)), "ret5": 0.02 + abs(w(0.004)),
           "sma_gap": 0.01 + abs(w(0.003)), "rsi14": 15.0 + abs(w(2.0)),
           "vol20": 0.01 + abs(w(0.003))}
    return OnnxBridge(weights=weights, scaler=Scaler(mean, std))


def _fixture_vectors(n: int = 300) -> List[Dict[str, float]]:
    """Deterministic raw vectors spread around the fixture model's training scale."""
    return [{"ret1": 0.0021 * (i % 7 - 3) / 3.0, "ret5": 0.0043 * (i % 5 - 2) / 2.0,
             "sma_gap": 0.0017 * (i % 11 - 5) / 5.0, "rsi14": 50.0 + (i % 40) - 20,
             "vol20": 0.0129 + 0.002 * (i % 13 - 6) / 6.0}
            for i in range(n)]


def test_full_entropy_fixture_model_exports_and_scores_faithfully():
    """The placeholder model has short decimals; this one exercises real float entropy."""
    bridge = _fixture_model()
    blob = oe.export_descriptor(bridge)
    assert blob["hidden_width"] == 8
    dev = oe.max_deviation(bridge, blob, _fixture_vectors())
    assert dev <= oe.PARITY_TOLERANCE, "full-entropy fixture deviates %.3e" % dev


def test_embedding_precision_floor_is_measured_not_guessed():
    """How many decimal digits may the .mq5 embed? Measure the floor against the tolerance.

    Asserted both ways: the floor digit count must pass AND the digit below it must FAIL, or
    the floor is an untested claim rather than a measured one.
    """
    bridge = _fixture_model()
    blob = oe.export_descriptor(bridge)
    vectors = _fixture_vectors()
    dev6 = oe.max_deviation(bridge, oe.quantize_descriptor(blob, 6), vectors)
    dev5 = oe.max_deviation(bridge, oe.quantize_descriptor(blob, 5), vectors)
    assert dev6 <= oe.PARITY_TOLERANCE, "6 significant digits must suffice, measured %.3e" % dev6
    assert dev5 > oe.PARITY_TOLERANCE, (
        "5 significant digits measured %.3e and did NOT break parity — the floor is untested" % dev5)


# --------------------------------------------------------------------------- missing runtime

def test_onnxruntime_absent_is_a_stated_skip_not_a_hidden_pass():
    """The descriptor path runs on stdlib alone; the real .onnx step must skip WITH A REASON."""
    descriptor = oe.export_descriptor(_bridge())
    assert oe.to_json(descriptor)          # export path works with no ML runtime installed
    try:
        import onnxruntime  # noqa: F401
    except ImportError:
        pytest.skip("onnxruntime is not installed on this disk-constrained host: the descriptor "
                    "path above ran on stdlib only; real .onnx graph export/execution is unverified")
    else:  # pragma: no cover - unreachable while onnxruntime is intentionally absent
        assert onnxruntime.__version__
