"""
Bot #1 — ONNX-deployed neural signal EA (the bridge bot).

THE POINT OF THIS BOT: every AI EA on the MT5 Market deploys through ONNX (train in Python,
infer in the terminal). Neither reference book covers it — verified: zero occurrences of
"ONNX" in both PDFs. This closes that gap.

WHAT IS AND IS NOT RUN HERE — read before trusting anything below:
  torch and onnxruntime are NOT installed (a torch wheel is ~2 GB and this host had 5.2 GB
  free). So this module provides:
    * a frozen feature spec and a STORED scaler — train/serve skew is the failure mode that
      makes ONNX EAs fail in production, and it is fully testable without any ML runtime
    * a pure-Python MLP scorer with JSON-serialisable weights
    * an ONNX export descriptor (input shape, feature order, hint) for an external exporter
  The model is a deterministic, untrained placeholder: it demonstrates the plumbing and the
  contracts. NO claim is made that a trained model exists or that any accuracy was measured.

Book A (MQL5 Programming for Traders) §4.10 Matrices and vectors is the buffer type the real
EA uses for ONNX input/output tensors; §7.9 Native python support is the training side.
"""
from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Sequence

from .core import AccountState, Bar, ConfigError, Decision, RiskLimits, BotStrategy
from .gate import hard_gate
from .news_guard import _BreakoutChild
from .registry import register

# The feature order is a train/serve CONTRACT. Changing it silently invalidates every trained
# model, so tests pin it exactly.
FEATURES = ("ret1", "ret5", "sma_gap", "rsi14", "vol20")

_WARMUP = 21
_DEFAULT_MEAN = {"ret1": 0.0, "ret5": 0.0, "sma_gap": 0.0, "rsi14": 50.0, "vol20": 0.01}
_DEFAULT_STD = {"ret1": 0.01, "ret5": 0.02, "sma_gap": 0.01, "rsi14": 15.0, "vol20": 0.01}


class Scaler:
    """Stored standardisation parameters. A pure function of its own constants."""

    def __init__(self, mean: Dict[str, float], std: Dict[str, float]) -> None:
        missing = set(FEATURES) - set(mean) | (set(FEATURES) - set(std))
        if missing:
            raise ConfigError("scaler missing keys: %s" % ", ".join(sorted(missing)))
        for key in FEATURES:
            if std[key] == 0.0:
                raise ConfigError("scaler std for %r must be non-zero" % key)
        self.mean = {k: float(mean[k]) for k in FEATURES}
        self.std = {k: float(std[k]) for k in FEATURES}

    def transform(self, feats: Dict[str, float]) -> Dict[str, float]:
        return {k: (float(feats[k]) - self.mean[k]) / self.std[k] for k in FEATURES}

    def to_dict(self) -> Dict[str, Any]:
        return {"mean": dict(self.mean), "std": dict(self.std)}

    @classmethod
    def from_dict(cls, blob: Dict[str, Any]) -> "Scaler":
        return cls(blob["mean"], blob["std"])


def _default_weights() -> Dict[str, Any]:
    """Deterministic placeholder weights — small, fixed, JSON-safe."""
    return {"w1": [[0.5, -0.3, 0.2, 0.1, -0.4],
                   [-0.2, 0.6, -0.1, 0.3, 0.2],
                   [0.1, -0.5, 0.4, -0.2, 0.3]],
            "b1": [0.0, 0.05, -0.05],
            "w2": [[0.7, -0.6, 0.2], [-0.7, 0.6, -0.2]],
            "b2": [0.0, 0.0]}


@register
class OnnxBridge:
    """Signal bot that consumes a normalised feature vector and scores it."""

    name = "onnx_bridge"
    limits = RiskLimits()

    def __init__(self, scaler: Optional[Scaler] = None, weights: Optional[Dict[str, Any]] = None,
                 min_confidence: float = 0.51, stop_atr_mult: float = 1.5,
                 limits: Optional[RiskLimits] = None) -> None:
        self.limits = (limits or RiskLimits()).validate()
        self.scaler = scaler or Scaler(_DEFAULT_MEAN, _DEFAULT_STD)
        self.weights = weights or _default_weights()
        self.min_confidence = float(min_confidence)
        self.stop_atr_mult = float(stop_atr_mult)
        self._child: BotStrategy = _BreakoutChild()

    # ------------------------------------------------------------------ features

    @staticmethod
    def _atr(history: Sequence[Bar], n: int = 14) -> float:
        window = list(history[-n:])
        if not window:
            return 0.0
        total = 0.0
        prev_close = window[0].open
        for b in window:
            total += max(b.high - b.low, abs(b.high - prev_close), abs(b.low - prev_close))
            prev_close = b.close
        return total / len(window)

    def build_features(self, bars: Sequence[Bar]) -> Optional[Dict[str, float]]:
        """Frozen-order feature vector, or None while warming up / on non-finite input."""
        series = list(bars)
        if len(series) < _WARMUP:
            return None
        closes = [b.close for b in series]
        if closes[-1] <= 0.0 or closes[-2] <= 0.0 or closes[-6] <= 0.0:
            return None
        window = closes[-20:]
        sma = sum(window) / len(window)
        if sma == 0.0:
            return None
        rets = [window[i] / window[i - 1] - 1.0 for i in range(1, len(window))]
        mean_ret = sum(rets) / len(rets)
        vol = math.sqrt(sum((r - mean_ret) ** 2 for r in rets) / max(len(rets) - 1, 1))
        gains = sum(r for r in rets if r > 0)
        losses = -sum(r for r in rets if r < 0)
        rsi = 50.0 if (gains + losses) == 0 else 100.0 * gains / (gains + losses)

        feats = {"ret1": closes[-1] / closes[-2] - 1.0,
                 "ret5": closes[-1] / closes[-6] - 1.0,
                 "sma_gap": (closes[-1] - sma) / sma,
                 "rsi14": rsi,
                 "vol20": vol}
        if any(not math.isfinite(v) for v in feats.values()):
            return None
        return feats

    # ------------------------------------------------------------------ inference

    def score(self, feats: Dict[str, float]) -> Dict[str, float]:
        """Softmax over two logits from the stored weights. Pure function of its inputs."""
        x = [float(feats[k]) for k in FEATURES]
        w1, b1 = self.weights["w1"], self.weights["b1"]
        hidden = [math.tanh(sum(w * v for w, v in zip(row, x)) + bias)
                  for row, bias in zip(w1, b1)]
        w2, b2 = self.weights["w2"], self.weights["b2"]
        logits = [sum(w * v for w, v in zip(row, hidden)) + bias
                  for row, bias in zip(w2, b2)]
        top = max(logits)
        exps = [math.exp(l - top) for l in logits]
        total = sum(exps)
        return {"p_up": exps[0] / total, "p_down": exps[1] / total}

    def export_weights(self) -> Dict[str, Any]:
        """JSON-serialisable weights plus the ONNX export descriptor."""
        return {"input_shape": [1, len(FEATURES)],
                "feature_order": list(FEATURES),
                "scaler": self.scaler.to_dict(),
                "layers": dict(self.weights),
                "onnx_export_hint": (
                    "Export from Python with skl2onnx/torch.onnx.export using "
                    "input shape %s and feature order %s; the scaler parameters must ship "
                    "with the model so serving normalises exactly as training did."
                    % ([1, len(FEATURES)], list(FEATURES)))}

    def load_weights(self, blob: Dict[str, Any]) -> None:
        if blob.get("feature_order") != list(FEATURES):
            raise ConfigError("weight blob feature order does not match the frozen spec")
        self.weights = dict(blob["layers"])
        self.scaler = Scaler.from_dict(blob["scaler"])

    # ------------------------------------------------------------------ params

    def params(self) -> Dict[str, float]:
        return {"min_confidence": float(self.min_confidence),
                "stop_atr_mult": float(self.stop_atr_mult)}

    def set_params(self, params: Dict[str, float]) -> None:
        known = {"min_confidence", "stop_atr_mult"}
        unknown = set(params) - known
        if unknown:
            raise ConfigError("unknown parameter(s): %s" % ", ".join(sorted(unknown)))
        if "min_confidence" in params:
            mc = float(params["min_confidence"])
            if not 0.5 <= mc < 1.0:
                raise ConfigError("min_confidence must be in [0.5, 1.0)")
            self.min_confidence = mc
        if "stop_atr_mult" in params:
            am = float(params["stop_atr_mult"])
            if not 0.1 <= am <= 10.0:
                raise ConfigError("stop_atr_mult must be in [0.1, 10]")
            self.stop_atr_mult = am

    # ------------------------------------------------------------------ decisions

    def decide(self, feats: Optional[Dict[str, float]], bar: Bar,
               account: AccountState) -> Decision:
        """Map a feature vector to a decision. Never guesses on bad input."""
        if feats is None:
            return Decision(action="hold", reason="features unavailable (warming up)")
        if any(not math.isfinite(float(v)) for v in feats.values()):
            return Decision(action="hold", reason="feature vector contains nan — not guessing")
        if account.position_count() > 0:
            return Decision(action="hold", reason="already positioned")

        scores = self.score(self.scaler.transform(feats))
        confidence = max(scores["p_up"], scores["p_down"])
        if confidence < self.min_confidence:
            return Decision(action="hold", reason="confidence %.3f below %.3f"
                            % (confidence, self.min_confidence))

        atr = self._atr([bar], 1) or max(bar.high - bar.low, 1e-6)
        stop_distance = max(self.stop_atr_mult * atr, 1e-6)
        if scores["p_up"] >= scores["p_down"]:
            return Decision(action="buy", lots=1.0, stop=bar.close - stop_distance,
                            reason="p_up=%.3f" % scores["p_up"])
        return Decision(action="sell", lots=1.0, stop=bar.close + stop_distance,
                        reason="p_down=%.3f" % scores["p_down"])

    def on_bar(self, bar: Bar, history: Sequence[Bar], account: AccountState) -> Decision:
        gate = hard_gate(account, self.limits)
        if gate is not None:
            return gate
        feats = self.build_features(list(history) + [bar])
        return self.decide(feats, bar, account)
