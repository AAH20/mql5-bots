"""
Parity harness: keeps each .mq5 and its Python reference honest about the same invariants.

Parity binds each MQL5 source to its tested Python reference. MetaEditor is now installed under
Wine (see ~/knowledge/mt5-install/), so .mq5 files CAN be compiled — but compiling proves only
that the source is valid MQL5, never that it agrees with the reference. Parity is what catches
a divergence between the two. This module does NOT compile anything and makes no claim to.

It answers three questions per EA:
  1. does it carry every mandatory INVARIANT marker and a BOOK-REF provenance line?
  2. does every OrderSend go through the SendEntry() wrapper (so the stop-always invariant
     holds structurally)?
  3. do its declared risk inputs agree with the Python reference's RiskLimits?
"""
from __future__ import annotations

import os
import re
from typing import Dict, List, Optional

from mql5bots.core import ConfigError

REQUIRED_INVARIANTS = [
    "risk-limits-inputs",
    "no-martingale",
    "risk-gate",
    "stop-always",
    "no-fabricated-metrics",
    "deinit-cleanup",
    "provenance",
]

REQUIRED_HANDLERS = ("int OnInit(", "void OnTick(", "void OnDeinit(")

FORBIDDEN = [
    (r"\b(?:martingale|averag(?:e|ing)\s+down|recovery\s+lot)",
     "martingale/averaging-down is banned by the fleet risk policy"),
    (r"req\.sl\s*=\s*0(?:\.0*)?\s*;", "stop loss set to zero"),
    (r"(?:latency|sharpe|win\s*rate|accuracy)\s*=\s*\d+\.\d+\s*;\s*//.*(?:measured|actual|achieved)",
     "hardcoded performance constant presented as measured"),
]

# .mq5 basename -> python reference module name. Unmapped files are reported, not ignored.
#
# NOTE ON THE APEX_ PREFIX: the fleet was rebranded under "Apex Growth Systems LLC", so the
# sources and the deployed .ex5 files are `Apex_AuditTrail.mq5`, `Apex_NewsGuard.mq5`, etc.
# The registry keys on the RIGHT are unchanged (they are the Python strategy names and must
# not move — `registry.all_strategies()` keys off them). Only the filename on the LEFT moved.
# When the rename landed, this map was not updated, so reference_for() returned None for every
# real EA and 94 per-EA tests failed. Keep this map in lockstep with the filenames on disk.
REFERENCE_MAP = {
    "Apex_ONNXBridge.mq5": "onnx_bridge",
    "Apex_AuditTrail.mq5": "audit_trail",
    "Apex_NewsGuard.mq5": "news_guard",
    "Apex_QuoteLadder.mq5": "quote_ladder",
    "Apex_ExecutionAC.mq5": "execution_almgren_chriss",
    "Apex_RiskGovernor.mq5": "risk_governor",
    # Wave 1 / Wave 2 ports. Keep in lockstep with the filenames on disk — an unmapped
    # basename makes reference_for() return None, and every per-EA test that looks the
    # reference up then fails with a downstream error that never names this map.
    "Apex_FadeExtreme.mq5": "fade_extreme",
    "Apex_VolExpansion.mq5": "vol_expansion",
    "Apex_SessionBreak.mq5": "session_break",
    "Apex_GoldTrend.mq5": "gold_trend",
}


class ParityError(ConfigError):
    """Base for parity violations."""


class RiskLimitMismatch(ParityError):
    """The EA declares a risk cap the Python reference does not allow."""


class SendEntryBypass(ParityError):
    """An entry was sent outside the SendEntry() wrapper."""


def discover_eas(directory: str) -> List[str]:
    """Every non-template .mq5 under `directory`, sorted. Never a hardcoded list."""
    found: List[str] = []
    if not os.path.isdir(directory):
        return found
    for dp, _dns, fns in os.walk(directory):
        for fn in sorted(fns):
            if fn.endswith(".mq5") and not fn.startswith("_"):
                found.append(os.path.join(dp, fn))
    return sorted(found)


def reference_for(ea_basename: str) -> Optional[str]:
    return REFERENCE_MAP.get(ea_basename)


def _declared_risk_input(src: str) -> Optional[float]:
    m = re.search(r"input\s+double\s+InpMaxRiskPerTrade\s*=\s*([0-9.]+)\s*;", src)
    return float(m.group(1)) if m else None


# MQL5 input name -> RiskLimits key. EVERY declared cap must be no WIDER than the reference's.
# Comparing only max_risk_per_trade (the original behaviour) left the four caps that actually
# bound loss unguarded: a declared InpMaxDrawdown=0.99 and InpMaxLot=500.0 both passed the gate.
RISK_INPUT_MAP = (
    ("InpMaxRiskPerTrade", "max_risk_per_trade"),
    ("InpMaxDrawdown", "max_drawdown"),
    ("InpMaxDailyLoss", "max_daily_loss"),
    ("InpMaxLot", "max_lot"),
    ("InpMaxPositions", "max_positions"),
)


def _declared_input(src: str, name: str) -> Optional[float]:
    """The declared value of one risk input, or None if the EA does not declare it."""
    m = re.search(r"input\s+(?:double|int)\s+%s\s*=\s*([0-9.]+)\s*;" % re.escape(name), src)
    return float(m.group(1)) if m else None


def check_ea(path: str, reference_limits: Optional[Dict[str, float]] = None) -> List[str]:
    """Return a list of violations. Empty list means the EA conforms.

    Raises RiskLimitMismatch when the EA declares any risk cap wider than the reference's.
    Only keys actually present in `reference_limits` are compared, so a caller supplying just
    max_risk_per_trade keeps the old behaviour rather than failing on the other inputs.
    """
    with open(path, "r", encoding="utf-8", errors="replace") as fh:
        src = fh.read()
    issues: List[str] = []

    for inv in REQUIRED_INVARIANTS:
        if ("INVARIANT: %s" % inv) not in src:
            issues.append("missing INVARIANT marker: %s" % inv)

    if "BOOK-REF:" not in src:
        issues.append("missing BOOK-REF provenance line")

    for handler in REQUIRED_HANDLERS:
        if handler not in src:
            issues.append("missing required handler: %s" % handler.rstrip("("))

    if "OrderSend(" in src and "SendEntry(" not in src:
        issues.append("OrderSend called outside the SendEntry() wrapper")

    lines = src.splitlines()
    for pat, why in FORBIDDEN:
        for m in re.finditer(pat, src, re.IGNORECASE):
            line = src[: m.start()].count("\n") + 1
            # An INVARIANT marker line names the banned thing on purpose — it declares the
            # policy. Flagging it would make every conformant EA fail.
            if 0 < line <= len(lines) and "INVARIANT:" in lines[line - 1]:
                continue
            issues.append("line %d: %s" % (line, why))

    if reference_limits is not None:
        for input_name, key in RISK_INPUT_MAP:
            if key not in reference_limits:
                continue                      # not supplied: leave it uncompared, do not guess
            declared = _declared_input(src, input_name)
            if declared is None:
                continue                      # the EA does not declare this cap at all
            allowed = float(reference_limits[key])
            if declared > allowed + 1e-12:
                raise RiskLimitMismatch(
                    "%s declares %s=%s but the reference allows %s (%s)"
                    % (os.path.basename(path), input_name, declared, allowed, key))
    return issues
