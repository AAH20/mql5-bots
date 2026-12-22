"""
ONNX export + train/serve parity harness for bot #1 (the bridge bot).

WHAT THIS DOES: takes the stored MLP weights and the stored scaler from
`mql5bots.onnx_bridge.OnnxBridge` and emits them as ONE deterministic, JSON-serialisable
descriptor of plain arrays that a `.mq5` can embed directly — no torch, no onnxruntime, no
numpy, nothing but dict/list/str/int/float. It then re-runs the forward pass from that
descriptor ALONE and asserts it reproduces the Python scorer's outputs within a stated
tolerance (`PARITY_TOLERANCE`), reporting the measured max deviation.

WHY IT EXISTS: train/serve skew is the failure mode that makes ONNX EAs fail in production —
if the weights or the scaler that ship are not the ones the scorer used, the terminal trades a
different model than the one that was validated. That failure is fully detectable without any
ML runtime, which is exactly why this harness is buildable here.

WHAT IS NOT DONE HERE — read before trusting anything: torch and onnxruntime are NOT installed
on this host (a torch wheel is ~2 GB; 5.2 GB free) and must not be added. So this module does
NOT produce a real `.onnx` graph and does NOT execute one. It produces the numeric payload a
real exporter (`torch.onnx.export` / `skl2onnx`) or a hand-written `.mq5` would consume, and
proves the numbers are faithful. Real `.onnx` graph export and onnxruntime execution are
UNVERIFIED here and the test that would cover them skips, naming the missing module.

The feature order is the train/serve contract and is IMPORTED from the frozen bridge module,
never restated — a local copy would drift silently.
"""
from __future__ import annotations

import copy
import json
import math
from typing import Any, Dict, List, Sequence

from mql5bots.core import ConfigError
from mql5bots.onnx_bridge import FEATURES as _FROZEN_FEATURES

# Re-exported, not redefined: the authoritative train/serve contract lives in the bridge module.
FEATURES = _FROZEN_FEATURES

DESCRIPTOR_FORMAT = "mql5bots.onnx_export"
DESCRIPTOR_VERSION = 1

# The stated numeric tolerance for exported-weights vs Python-scorer parity. A softmax
# probability is compared on this scale; 1e-6 is the acceptance bar for this bot.
PARITY_TOLERANCE = 1e-6

_LAYER_NAMES = ("w1", "b1", "w2", "b2")
_OUTPUT_DIM = 2


class ExportError(ConfigError):
    """The model cannot be exported faithfully (bad shape, non-finite value, wrong spec)."""


class ParitySkew(ExportError):
    """The exported weights do not reproduce the Python scorer within tolerance.

    This is the train/serve-skew alarm. It is never swallowed.
    """


# --------------------------------------------------------------------------- helpers


def _as_float(value: Any, where: str) -> float:
    """Coerce to float and refuse non-finite values — a NaN must never ship in a descriptor."""
    try:
        out = float(value)
    except (TypeError, ValueError):
        raise ExportError("%s is not numeric: %r" % (where, value))
    if not math.isfinite(out):
        raise ExportError("%s is not finite: %r" % (where, value))
    return out


def _matrix(rows: Any, name: str, cols: int) -> List[List[float]]:
    if not isinstance(rows, (list, tuple)) or not rows:
        raise ExportError("%s must be a non-empty list of rows" % name)
    out: List[List[float]] = []
    for r, row in enumerate(rows):
        if not isinstance(row, (list, tuple)):
            raise ExportError("%s[%d] must be a list" % (name, r))
        if len(row) != cols:
            raise ExportError("%s[%d] has %d columns, expected %d" % (name, r, len(row), cols))
        out.append([_as_float(v, "%s[%d][%d]" % (name, r, c)) for c, v in enumerate(row)])
    return out


def _vector(values: Any, name: str, length: int) -> List[float]:
    if not isinstance(values, (list, tuple)):
        raise ExportError("%s must be a list" % name)
    if len(values) != length:
        raise ExportError("%s has length %d, expected %d" % (name, len(values), length))
    return [_as_float(v, "%s[%d]" % (name, i)) for i, v in enumerate(values)]


def _feature_ordered(node: Any, where: str) -> List[float]:
    """Accept either a FEATURES-keyed mapping (Scaler.to_dict) or a FEATURES-ordered sequence.

    The descriptor stores the ordered-list form because that is what the .mq5 embeds; the
    bridge's own Scaler stores the keyed form. Both must be accepted and must agree on order.
    """
    if isinstance(node, dict):
        missing = [k for k in FEATURES if k not in node]
        if missing:
            raise ExportError("%s missing keys: %s" % (where, ", ".join(missing)))
        return [_as_float(node[k], "%s[%s]" % (where, k)) for k in FEATURES]
    if isinstance(node, (list, tuple)):
        if len(node) != len(FEATURES):
            raise ExportError("%s has length %d, expected %d" % (where, len(node), len(FEATURES)))
        return [_as_float(v, "%s[%d]" % (where, i)) for i, v in enumerate(node)]
    raise ExportError("%s must be a mapping or a sequence, got %r" % (where, type(node)))


def _scaler_params(scaler: Any) -> Dict[str, List[float]]:
    """Accept a Scaler object or either dict form; return mean/std as FEATURES-ordered lists."""
    if hasattr(scaler, "to_dict"):
        raw = scaler.to_dict()
    elif isinstance(scaler, dict):
        raw = scaler
    else:
        raise ExportError("scaler must be a Scaler or its dict form, got %r" % type(scaler))
    if not isinstance(raw, dict) or "mean" not in raw or "std" not in raw:
        raise ExportError("scaler must carry 'mean' and 'std'")
    mean = _feature_ordered(raw["mean"], "scaler.mean")
    std = _feature_ordered(raw["std"], "scaler.std")
    for k, s in zip(FEATURES, std):
        if s == 0.0:
            raise ExportError("scaler.std[%s] is zero — normalisation would divide by zero" % k)
    return {"mean": mean, "std": std}


def _layers_from_weights(weights: Any) -> Dict[str, Any]:
    """Validate and copy the raw MLP weights into plain nested lists."""
    if not isinstance(weights, dict):
        raise ExportError("weights must be a dict, got %r" % type(weights))
    missing = [k for k in _LAYER_NAMES if k not in weights]
    if missing:
        raise ExportError("weights missing keys: %s" % ", ".join(missing))

    n_features = len(FEATURES)
    w1 = _matrix(weights["w1"], "w1", n_features)
    b1 = _vector(weights["b1"], "b1", len(w1))
    w2 = _matrix(weights["w2"], "w2", len(w1))
    b2 = _vector(weights["b2"], "b2", len(w2))
    if len(w2) != _OUTPUT_DIM:
        raise ExportError("w2 must have %d output rows, got %d" % (_OUTPUT_DIM, len(w2)))
    return {"w1": w1, "b1": b1, "w2": w2, "b2": b2}


# --------------------------------------------------------------------------- export


def export_from_parts(weights: Any, scaler: Any) -> Dict[str, Any]:
    """Build the descriptor from an explicit (weights, scaler) pair."""
    layers = _layers_from_weights(weights)
    params = _scaler_params(scaler)
    return {
        "format": DESCRIPTOR_FORMAT,
        "format_version": DESCRIPTOR_VERSION,
        "feature_order": list(FEATURES),
        "input_shape": [1, len(FEATURES)],
        "output_labels": ["p_up", "p_down"],
        "hidden_activation": "tanh",
        "output_activation": "softmax",
        "hidden_width": len(layers["b1"]),
        "scaler": params,
        "layers": layers,
        "mql5_embedding_hint": (
            "Embed scaler.mean/std and layers.w1/b1/w2/b2 as plain double arrays in the .mq5 "
            "(use mql5_arrays() for flat row-major form). Normalise each raw feature with "
            "(x - mean[i]) / std[i] in feature_order, then tanh, then softmax. Ship the scaler "
            "with the weights or serving will not normalise as training did."),
    }


def export_descriptor(bridge: Any) -> Dict[str, Any]:
    """Build the descriptor from an OnnxBridge (or anything exposing .weights/.scaler).

    NOTE: the bridge on this host holds a deterministic UNTRAINED placeholder model. This
    function makes no claim that a trained model exists; it exports whatever weights it is
    given, faithfully.
    """
    if not hasattr(bridge, "weights") or not hasattr(bridge, "scaler"):
        raise ExportError("export_descriptor needs an object with .weights and .scaler")
    return export_from_parts(bridge.weights, bridge.scaler)


def to_json(blob: Dict[str, Any], indent: Any = None) -> str:
    """Deterministic serialisation: sorted keys, no whitespace drift, NaN refused."""
    try:
        return json.dumps(blob, sort_keys=True, separators=(",", ":"),
                          allow_nan=False, indent=indent)
    except ValueError as exc:
        raise ExportError("descriptor is not JSON-serialisable: %s" % exc)


# --------------------------------------------------------------------------- validation


def validate_descriptor(blob: Any) -> Dict[str, Any]:
    """Raise ExportError unless the descriptor matches the frozen spec and is self-consistent."""
    if not isinstance(blob, dict):
        raise ExportError("descriptor must be a dict, got %r" % type(blob))
    if blob.get("format") != DESCRIPTOR_FORMAT:
        raise ExportError("unknown descriptor format: %r" % (blob.get("format"),))
    if blob.get("format_version") != DESCRIPTOR_VERSION:
        raise ExportError("unsupported descriptor version: %r" % (blob.get("format_version"),))
    if blob.get("feature_order") != list(FEATURES):
        raise ExportError("descriptor feature order does not match the frozen spec: %r"
                          % (blob.get("feature_order"),))
    if blob.get("input_shape") != [1, len(FEATURES)]:
        raise ExportError("descriptor input_shape must be [1, %d]" % len(FEATURES))

    # Both helpers fully re-validate: shape consistency, every value finite, non-zero std.
    _scaler_params(blob.get("scaler"))
    _layers_from_weights(blob.get("layers"))
    return blob


# --------------------------------------------------------------------------- scoring


def score_normalized_from_descriptor(blob: Dict[str, Any],
                                     normalized: Dict[str, float]) -> Dict[str, float]:
    """Forward pass from the descriptor alone, over an ALREADY-normalised feature dict.

    Mirrors the frozen scorer's arithmetic exactly (same order of operations) so that parity
    is a statement about the exported numbers, not about a rewritten formula.
    """
    order = blob["feature_order"]
    x = [float(normalized[k]) for k in order]
    layers = blob["layers"]
    hidden = [math.tanh(sum(w * v for w, v in zip(row, x)) + bias)
              for row, bias in zip(layers["w1"], layers["b1"])]
    logits = [sum(w * v for w, v in zip(row, hidden)) + bias
              for row, bias in zip(layers["w2"], layers["b2"])]
    top = max(logits)
    exps = [math.exp(l - top) for l in logits]
    total = sum(exps)
    return {"p_up": exps[0] / total, "p_down": exps[1] / total}


def score_raw_from_descriptor(blob: Dict[str, Any],
                              raw: Dict[str, float]) -> Dict[str, float]:
    """Full serving path from the descriptor: normalise with the embedded scaler, then score."""
    order = blob["feature_order"]
    mean = blob["scaler"]["mean"]
    std = blob["scaler"]["std"]
    normalized = {k: (float(raw[k]) - mean[i]) / std[i] for i, k in enumerate(order)}
    return score_normalized_from_descriptor(blob, normalized)


# --------------------------------------------------------------------------- parity


def max_deviation(bridge: Any, blob: Dict[str, Any],
                  vectors: Sequence[Dict[str, float]]) -> float:
    """Max absolute difference between the Python scorer and the exported descriptor.

    Measured over every supplied raw feature vector, both output probabilities. Returns the
    observed number — never a constant.
    """
    validate_descriptor(blob)
    worst = 0.0
    for raw in vectors:
        reference = bridge.score(bridge.scaler.transform(raw))
        exported = score_raw_from_descriptor(blob, raw)
        worst = max(worst,
                    abs(reference["p_up"] - exported["p_up"]),
                    abs(reference["p_down"] - exported["p_down"]))
    return worst


def assert_parity(bridge: Any, blob: Dict[str, Any],
                  vectors: Sequence[Dict[str, float]],
                  tol: float = PARITY_TOLERANCE) -> float:
    """Assert the exported weights reproduce the Python scorer within `tol`.

    Returns the measured max deviation on success; raises ParitySkew on breach.
    """
    if not vectors:
        raise ExportError("assert_parity needs at least one feature vector to compare")
    deviation = max_deviation(bridge, blob, vectors)
    if deviation > tol:
        raise ParitySkew(
            "exported weights deviate %.6e from the Python scorer over %d vectors — "
            "exceeds tolerance %.1e (train/serve skew)"
            % (deviation, len(vectors), tol))
    return deviation


# --------------------------------------------------------------------------- .mq5 embedding form


def mql5_arrays(blob: Dict[str, Any]) -> Dict[str, Any]:
    """Flat, row-major arrays + explicit dims — the form a `.mq5` can embed as literals."""
    validate_descriptor(blob)
    layers = blob["layers"]
    w1, b1, w2, b2 = layers["w1"], layers["b1"], layers["w2"], layers["b2"]
    return {
        "feature_order": list(blob["feature_order"]),
        "w1_rows": len(w1), "w1_cols": len(w1[0]),
        "w1": [v for row in w1 for v in row],
        "b1": list(b1),
        "w2_rows": len(w2), "w2_cols": len(w2[0]),
        "w2": [v for row in w2 for v in row],
        "b2": list(b2),
        "mean": list(blob["scaler"]["mean"]),
        "std": list(blob["scaler"]["std"]),
    }


def layers_from_mql5_arrays(arrays: Dict[str, Any]) -> Dict[str, Any]:
    """Reconstruct the nested layer dict from the flat embedding form. Inverse of the above."""

    def rows(flat: Any, nrows: Any, ncols: Any, name: str) -> List[List[float]]:
        nrows_i, ncols_i = int(nrows), int(ncols)
        if ncols_i <= 0:
            raise ExportError("%s: ncols must be > 0" % name)
        if not isinstance(flat, (list, tuple)) or len(flat) != nrows_i * ncols_i:
            raise ExportError("%s flat length %s does not match %dx%d"
                              % (name, len(flat) if hasattr(flat, "__len__") else "?", nrows_i, ncols_i))
        return [[_as_float(flat[i * ncols_i + c], "%s[%d]" % (name, i * ncols_i + c))
                 for c in range(ncols_i)] for i in range(nrows_i)]

    w1 = rows(arrays["w1"], arrays["w1_rows"], arrays["w1_cols"], "w1")
    w2 = rows(arrays["w2"], arrays["w2_rows"], arrays["w2_cols"], "w2")
    return {"w1": w1,
            "b1": [_as_float(v, "b1") for v in arrays["b1"]],
            "w2": w2,
            "b2": [_as_float(v, "b2") for v in arrays["b2"]]}


# --------------------------------------------------------------------------- reduced precision


def quantize_descriptor(blob: Dict[str, Any], sig: int) -> Dict[str, Any]:
    """Round every number to `sig` significant digits — measures the cost of embedding decimals.

    The `.mq5` ships decimal literals, so this answers how many digits the embedding needs.
    """
    if sig < 1:
        raise ExportError("sig must be >= 1")
    out = copy.deepcopy(blob)

    def q(v: float) -> float:
        return float("%.*g" % (sig, float(v)))

    out["scaler"]["mean"] = [q(v) for v in out["scaler"]["mean"]]
    out["scaler"]["std"] = [q(v) for v in out["scaler"]["std"]]
    for name in _LAYER_NAMES:
        node = out["layers"][name]
        if node and isinstance(node[0], list):
            out["layers"][name] = [[q(v) for v in row] for row in node]
        else:
            out["layers"][name] = [q(v) for v in node]
    return out
