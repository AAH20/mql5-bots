"""
Bot #4 — Tamper-Evident Audit Trail.

A hash chain over trade records: each record commits to the previous record's digest, so
editing any past record breaks verification at that index. Truncation cannot be caught by
internal links alone, so `seal()` snapshots (length, head) and `verify()` compares against it.

The chain is a pure function of its content — no timestamps, no object identity — so two
fresh trails built from the same records hash identically. That is what makes it auditable:
anyone can recompute it.

Book A (MQL5 Programming for Traders) §7.4 Cryptography is the MQL5-side primitive; §7.6
SQLite is where the chain is persisted in the EA.
"""
from __future__ import annotations

import hashlib
import json
from typing import Any, Dict, List, Optional, Sequence, Tuple

from mql5bots.core import (AccountState, Bar, ConfigError, Decision, RiskLimits,
                           position_size)
from mql5bots.gate import hard_gate
from mql5bots.registry import register

GENESIS = "0" * 64


def canonical_json(obj: Any) -> str:
    """Deterministic serialisation: sorted keys, no incidental whitespace."""
    return json.dumps(obj, sort_keys=True, separators=(",", ":"))


def _digest(index: int, prev: str, body: Dict[str, Any]) -> str:
    payload = canonical_json({"index": index, "prev": prev, "body": body})
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


class AuditTrail:
    """Append-only hash chain with tamper and truncation detection."""

    GENESIS = GENESIS

    def __init__(self) -> None:
        self.records: List[Dict[str, Any]] = []
        self._sealed: Optional[Tuple[int, str]] = None

    # ------------------------------------------------------------------ write

    def append(self, body: Dict[str, Any]) -> str:
        """Append a record. Returns its digest. An empty body is rejected."""
        if not body:
            raise ValueError("refusing to append an empty record")
        index = len(self.records)
        prev = self.head()
        record = {"index": index, "prev": prev, "hash": _digest(index, prev, body),
                  "body": dict(body)}
        self.records.append(record)
        return record["hash"]

    def seal(self) -> Tuple[int, str]:
        """Snapshot (length, head) so later truncation or growth is detectable."""
        self._sealed = (len(self.records), self.head())
        return self._sealed

    # ------------------------------------------------------------------ read

    def head(self) -> str:
        return self.records[-1]["hash"] if self.records else GENESIS

    def verify(self) -> Tuple[bool, int]:
        """(ok, first_broken_index). -1 when the chain is intact."""
        prev = GENESIS
        for i, rec in enumerate(self.records):
            expected = _digest(i, prev, rec["body"])
            if rec.get("prev") != prev or rec.get("hash") != expected:
                return (False, i)
            prev = rec["hash"]
        if self._sealed is not None:
            length, head = self._sealed
            if len(self.records) != length or self.head() != head:
                return (False, len(self.records))
        return (True, -1)

    def export(self) -> List[Dict[str, Any]]:
        return [{"index": r["index"], "prev": r["prev"], "hash": r["hash"],
                 "body": dict(r["body"])} for r in self.records]

    # ------------------------------------------------------------------ io

    def to_json(self) -> str:
        return canonical_json({"records": self.records, "sealed": self._sealed})

    @classmethod
    def from_json(cls, blob: str) -> "AuditTrail":
        data = json.loads(blob)
        trail = cls()
        trail.records = list(data.get("records", []))
        sealed = data.get("sealed")
        trail._sealed = tuple(sealed) if sealed else None      # type: ignore[assignment]
        return trail


# --------------------------------------------------------------------------- strategy


def _atr(history: Sequence[Bar], n: int) -> float:
    """Average true range over the last `n` bars. Pure function of the history."""
    window = list(history[-n:])
    if not window:
        return 0.0
    total = 0.0
    prev_close = window[0].open
    for b in window:
        tr = max(b.high - b.low, abs(b.high - prev_close), abs(b.low - prev_close))
        total += tr
        prev_close = b.close
    return total / len(window)


@register
class AuditTrailStrategy:
    """Bot #4 — tamper-evident audit trail.

    It is a normal fleet strategy (risk gate first, risk-based sizing, stop on every entry)
    whose distinguishing job is that EVERY decision it makes is appended to an
    :class:`AuditTrail` hash chain. The chain is a pure function of the decisions — no clock,
    no RNG, no object identity — so a run is reproducible and anyone can recompute the
    digests and detect an edited or truncated history.

    Provenance: gate/sizing/event structure from Book A §6.4; the digest primitive mirrors the
    MQL5-side `CryptEncode(CRYPT_HASH_SHA256, ...)` of §7.4; the append-only persistence mirrors
    §7.6.
    """

    name = "audit_trail"
    limits = RiskLimits()

    def __init__(self, limits: Optional[RiskLimits] = None,
                 trail: Optional[AuditTrail] = None) -> None:
        self.limits = (limits or RiskLimits()).validate()
        self.trail = trail if trail is not None else AuditTrail()
        self._risk_frac = self.limits.max_risk_per_trade
        self._lookback = 20.0
        self._atr_mult = 1.5

    # ---------------------------------------------------------------- params

    def params(self) -> Dict[str, float]:
        return {"risk_frac": float(self._risk_frac),
                "lookback": float(self._lookback),
                "atr_mult": float(self._atr_mult)}

    def set_params(self, params: Dict[str, float]) -> None:
        known = {"risk_frac", "lookback", "atr_mult"}
        unknown = set(params) - known
        if unknown:
            raise ConfigError("unknown parameter(s): %s" % ", ".join(sorted(unknown)))
        if "risk_frac" in params:
            rf = float(params["risk_frac"])
            if not 0.0 < rf <= self.limits.max_risk_per_trade:
                raise ConfigError("risk_frac %.4f outside (0, %.4f]"
                                  % (rf, self.limits.max_risk_per_trade))
            self._risk_frac = rf
        if "lookback" in params:
            lb = float(params["lookback"])
            if not 2.0 <= lb <= 200.0:
                raise ConfigError("lookback must be in [2, 200]")
            self._lookback = lb
        if "atr_mult" in params:
            am = float(params["atr_mult"])
            if not 0.1 <= am <= 10.0:
                raise ConfigError("atr_mult must be in [0.1, 10]")
            self._atr_mult = am

    # ---------------------------------------------------------------- signal

    def _signal(self, bar: Bar, history: Sequence[Bar],
                account: AccountState) -> Decision:
        """Deterministic Donchian breakout with an ATR-scaled stop."""
        n = int(self._lookback)
        if len(history) < n + 1:
            return Decision(action="hold", reason="warming up")
        window = list(history[-n:])
        high_n = max(b.high for b in window)
        low_n = min(b.low for b in window)
        atr = _atr(window, n)
        if atr <= 0.0:
            return Decision(action="hold", reason="no volatility estimate")

        holding = account.position_count() > 0
        if not holding and bar.close > high_n:
            stop = bar.close - self._atr_mult * atr
            return Decision(action="buy", lots=1.0, stop=stop,
                            take=bar.close + 2.0 * self._atr_mult * atr,
                            reason="breakout up")
        if not holding and bar.close < low_n:
            stop = bar.close + self._atr_mult * atr
            return Decision(action="sell", lots=1.0, stop=stop,
                            take=bar.close - 2.0 * self._atr_mult * atr,
                            reason="breakout down")
        return Decision(action="hold", reason="no setup")

    # ---------------------------------------------------------------- decision

    def _decide(self, bar: Bar, history: Sequence[Bar],
                account: AccountState) -> Decision:
        # 1. the shared hard gate runs FIRST — drawdown / daily-loss are enforced centrally.
        gated = hard_gate(account, self.limits)
        if gated is not None:
            return gated

        proposed = self._signal(bar, history, account)
        if proposed.action not in ("buy", "sell"):
            return proposed

        # 2. position-count gate
        if account.position_count() >= self.limits.max_positions:
            return Decision(action="hold", reason="position limit %d reached"
                            % self.limits.max_positions)

        # 3. stop-always gate — a naked entry becomes a hold, never a naked fill
        if proposed.stop is None:
            return Decision(action="hold", reason="entry without stop rejected")

        # 4. risk-based sizing
        stop_distance = abs(bar.close - proposed.stop)
        try:
            lots = position_size(account.equity, self._risk_frac, stop_distance)
        except ConfigError:
            return Decision(action="hold", reason="zero stop distance")
        lots = min(lots, self.limits.max_lot)
        if lots <= 0.0:
            return Decision(action="hold", reason="risk budget sizes to zero lots")

        return Decision(action=proposed.action, lots=lots, stop=proposed.stop,
                        take=proposed.take,
                        reason="%s | risk %.4f -> %.2f lots"
                               % (proposed.reason, self._risk_frac, lots))

    def on_bar(self, bar: Bar, history: Sequence[Bar],
               account: AccountState) -> Decision:
        """Decide, then commit the decision to the tamper-evident chain."""
        decision = self._decide(bar, history, account)
        self.trail.append({
            "i": len(self.trail.records),
            "t": int(bar.time),
            "action": decision.action,
            "lots": float(decision.lots),
            "stop": None if decision.stop is None else float(decision.stop),
            "reason": decision.reason,
        })
        return decision
