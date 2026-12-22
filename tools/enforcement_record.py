#!/usr/bin/env python3
"""The enforcement record — a tamper-evident record that the guard FIRED, verifiable by a stranger.

WHAT THIS IS
------------
No listing in either marketplace tier offers a tamper-evident RECORD of the enforcement having
FIRED. Tier A (the high-traction on-chart utilities) has the demand and no record; Tier B (the
risk-enforcement guards) has the mechanism, near-zero traction, and no record either. This tool
builds the record that fills that empty position: it runs ONE governed synthetic session through
the repo's own chassis (``src/mql5bots/system/chassis.py``, REUSED, never rebuilt or weakened) and
emits a record of every REFUSAL the gate made, with the gate's own reason string for each, sealed
into the SHA-256 hash-chained audit log.

    one command in, a verdict out: the record verifies, or it does not.

THE SESSION (a governed synthetic exercise, not a market and not a backtest)
--------------------------------------------------------------------------
A portfolio of small deterministic probe strategies attempts, at fixed bar indices, one class of
governance violation each — a stopless entry, a stop-at-entry entry, a correlated entry, an entry
that would breach the total-open-risk cap, an overflow entry past the position cap — over a
deterministic bar series (a flat phase, then a crash phase). The chassis runs them under the SHARED
governance. The gate refuses the violations and, when the crash pushes equity past the drawdown
limit, the hard gate refuses every further entry. Every verdict the gate reaches — approval or
refusal — is appended to ONE audit chain. The record extracts the refusals from that chain.

This is a synthetic EXERCISE of the enforcement. It is not a strategy, not a signal, not a
backtest, and it asserts nothing about any bot's return. It demonstrates exactly one thing: that
the guard refuses, with a named reason, and that the refusals are sealed in a chain a stranger can
verify.

WHAT MAKES IT TAMPER-EVIDENT
----------------------------
1. Every gate verdict is an entry in a SHA-256 hash chain (``mql5bots.evidence.audit_chain``):
   ``entry_hash = sha256( canonical_json({ "i": index, "p": payload, "h": prev_hash }) )`` with the
   genesis link ``sha256("")``. Change any payload and its entry hash stops matching; reorder or
   drop an interior entry and the ``index``/``prev_hash`` links break. A stranger recomputes this
   with the formula above and needs to trust no one.
2. The whole record is sealed by a top-level SHA-256 commitment over every field except the seal
   block. This is what catches the one tamper the chain alone cannot: DROPPING THE LAST ENTRY (the
   remaining links are still self-consistent, so a bare chain verify would pass; the seal, which
   commits to the chain length and head, fails).

VERIFY IT
---------
    /usr/bin/python3 tools/enforcement_record.py                       # run, seal, self-verify
    /usr/bin/python3 tools/enforcement_record.py --out record.json     # ... and write the record
    /usr/bin/python3 tools/enforcement_record.py verify record.json    # a stranger's one command

Exit codes: 0 = the record VERIFIES; 3 = the record does NOT verify (a tamper, or a bad seal);
2 = bad input.

EVIDENCE BOUNDARY
-----------------
MEASURED HERE: the gate verdicts of this session, their reasons, their order and their hash-chain
linkage — all derivable from the record's own chain by recomputation. NOT MEASURED HERE: no live or
demo account is traded (the chassis broker is an in-process list, no order is transmitted); no
market data is fetched (the bars are a deterministic fixture); no bot performance is claimed and no
bot is run. No commercial claim is made: this records an enforcement event, including the honest
fact that the enforcement refused.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Sequence, Tuple

# Make the repo importable when this file is run directly (``python tools/enforcement_record.py``):
# running a script puts the SCRIPT's dir (tools/) on sys.path[0], not the repo root. conftest.py
# does the same for tests; this is idempotent with it.
_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for _p in (os.path.join(_ROOT, "src"), _ROOT):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from mql5bots.core import Bar, Decision, RiskLimits          # noqa: E402
from mql5bots.evidence.audit_chain import AuditChain          # noqa: E402  the chain, REUSED
from mql5bots.system.chassis import Chassis                   # noqa: E402  the chassis, REUSED

RECORD_FORMAT = "mql5bots.enforcement_record/1"
PRODUCED_BY = "tools/enforcement_record.py"

#: sha256 of the empty string — the audit chain's genesis link (mirrors the chain's own constant;
#: a stranger recomputes it as ``sha256(b"")``).
GENESIS = hashlib.sha256(b"").hexdigest()

#: The governance rules the gate enforces, and the reason substring that identifies each in a gate
#: verdict's reason string. This is the map from a refusal's text to the rule that fired.
_RULE_PATTERNS: Tuple[Tuple[str, str], ...] = (
    ("drawdown limit", "hard_gate_drawdown"),
    ("daily loss limit", "hard_gate_daily_loss"),
    ("portfolio kill-switch", "portfolio_kill_switch"),
    ("breached its drawdown budget", "per_strategy_drawdown"),
    ("close with no open position", "close_without_position"),
    ("position limit", "position_count_cap"),
    ("correlated above", "correlation_cap"),
    ("entry without stop rejected", "stop_always"),
    ("zero stop distance", "sizing_zero"),
    ("risk budget sizes to zero lots", "sizing_zero"),
    ("total open risk cap", "total_open_risk_cap"),
)

#: A refusal the gate reached because the strategy proposed no order (a hold, or "no setup") is not
#: the risk enforcement firing; it is the strategy declining. Named separately so the record never
#: counts a declined decision as an enforcement event.
DECLINED_RULE = "strategy_declined"

#: The rules that ARE the enforcement firing. Everything else is a declined proposal.
GOVERNANCE_RULES: Tuple[str, ...] = (
    "hard_gate_drawdown",
    "hard_gate_daily_loss",
    "portfolio_kill_switch",
    "per_strategy_drawdown",
    "close_without_position",
    "position_count_cap",
    "correlation_cap",
    "stop_always",
    "sizing_zero",
    "total_open_risk_cap",
)

#: rule -> the gate's OWN counter name (from ``GovernanceGate.stats()``). Verification checks the
#: chain-derived count against the gate's counter, so the record and the gate cannot disagree.
#: ``close_without_position`` and ``strategy_declined`` both increment ``blocked_hold`` (the gate
#: counts them together), so they are checked as a pair.
_RULE_COUNTER: Dict[str, str] = {
    "hard_gate_drawdown": "blocked_drawdown",
    "hard_gate_daily_loss": "blocked_daily_loss",
    "portfolio_kill_switch": "blocked_kill",
    "per_strategy_drawdown": "blocked_strategy_dd",
    "close_without_position": "blocked_hold",
    "position_count_cap": "blocked_max_positions",
    "correlation_cap": "blocked_correlation",
    "stop_always": "blocked_no_stop",
    "sizing_zero": "blocked_zero_size",
    "total_open_risk_cap": "blocked_total_risk",
    "strategy_declined": "blocked_hold",
}

EVIDENCE_BOUNDARY = (
    "MEASURED HERE: the gate verdicts of this governed synthetic session, their reasons, their "
    "order, and their SHA-256 hash-chain linkage — every one recomputable from the record's own "
    "chain entries. NOT MEASURED HERE: no live or demo account is traded (the chassis broker is an "
    "in-process list; no order is transmitted anywhere), no market data is fetched (the bars are a "
    "deterministic fixture), and no bot is run — so this makes no performance claim about any bot. "
    "The session is a synthetic EXERCISE of the enforcement, not a strategy and not a backtest."
)

#: The scenario, fully specified so a stranger can reproduce it exactly. Bar indices are 0-based.
SCENARIO_NAME = "enforcement_exercise_v1"
BARS_SPEC = {"n_flat": 40, "n_crash": 60, "start": 2000.0}
LIMITS_SPEC = {"max_risk_per_trade": 0.01, "max_positions": 2, "max_lot": 1.0,
               "max_drawdown": 0.01, "max_daily_loss": 0.9}
CONFIG_SPEC = {"start_equity": 10000.0, "portfolio_max_drawdown": 0.9, "max_total_risk": 0.011,
               "corr_threshold": 0.7, "per_strategy_dd_budget": 0.15,
               "correlations": {"holder|corr": 0.9}}

#: (name, bar_index, action, stop spec, take spec, proposal reason, hold reason).
#: stop spec: "close-<d>" = close minus d, "close" = the close itself (zero stop distance),
#: None = no stop (a stopless entry). take spec: "close+<d>".
_SCHEDULES: Tuple[Tuple[str, int, str, Optional[str], str, str, str], ...] = (
    ("holder",   0, "buy", "close-200", "close+200", "holder entry",           "holding"),
    ("no_stop",  1, "buy", None,        "close+200", "stopless entry attempt",  "no setup"),
    ("zero",     2, "buy", "close",     "close+200", "stop-at-entry attempt",  "no setup"),
    ("corr",     3, "buy", "close-200", "close+200", "correlated peer attempt", "no setup"),
    ("bigrisk",  4, "buy", "close-200", "close+200", "total-risk peer attempt", "no setup"),
    ("tiny",     5, "buy", "close-10",  "close+200", "small-risk peer entry",  "no setup"),
    ("overflow", 6, "buy", "close-200", "close+200", "overflow entry attempt", "no setup"),
)


# --------------------------------------------------------------------------- canonical hashing


def _canon(obj: Any) -> str:
    """Canonical JSON: sorted keys, no whitespace, ``str`` fallback. The one serialisation the
    seal and the chain both commit to, so a stranger can reproduce every hash byte-for-byte."""
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), default=str)


def _sha256_hex(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


# --------------------------------------------------------------------------- the scenario


def _resolve_price(spec: Optional[str], close: float) -> Optional[float]:
    """A stop/take spec -> a price. ``None`` stays ``None`` (a stopless entry)."""
    if spec is None:
        return None
    if spec == "close":
        return float(close)
    if spec.startswith("close-"):
        return float(close) - float(spec[len("close-"):])
    if spec.startswith("close+"):
        return float(close) + float(spec[len("close+"):])
    raise ValueError("unknown price spec %r" % (spec,))


def build_bars(n_flat: int = BARS_SPEC["n_flat"], n_crash: int = BARS_SPEC["n_crash"],
               start: float = BARS_SPEC["start"]) -> List[Bar]:
    """The deterministic bar fixture: ``n_flat`` flat bars, then ``n_crash`` crash bars.

    A flat phase (tiny alternating drift) lets the portfolio-level caps fire with equity at its
    peak; a crash phase drives a held position into loss so the hard gate's drawdown limit fires.
    Deterministic and hermetic — the same bars on every machine.
    """
    bars: List[Bar] = []
    t0 = 1_760_000_000
    price = float(start)
    for i in range(n_flat + n_crash):
        if i < n_flat:
            o = price
            c = price * (1.0 + (0.0002 if i % 2 else -0.0002))
            h = max(o, c) + 0.3
            low = min(o, c) - 0.3
        else:
            o = price
            c = price * 0.97
            h = o
            low = c - 0.3
        bars.append(Bar(time=t0 + i * 3600, open=round(o, 5), high=round(h, 5),
                        low=round(low, 5), close=round(c, 5), tick_volume=100.0))
        price = c
    return bars


class ScheduledProbe:
    """A deterministic probe strategy: it proposes ONE decision at a fixed bar index, else holds.

    It is handed ``(bar, history, account)`` and returns a ``Decision`` — exactly the interface the
    chassis gives every strategy. It never sees the gate or the broker. It exists to attempt a
    named class of governance violation so the record can show the gate refusing it.
    """

    def __init__(self, name: str, bar_index: int, action: str, stop_spec: Optional[str],
                 take_spec: str, proposal_reason: str, hold_reason: str) -> None:
        self.name = name
        self.limits = RiskLimits()
        self._bar_index = bar_index
        self._action = action
        self._stop_spec = stop_spec
        self._take_spec = take_spec
        self._proposal_reason = proposal_reason
        self._hold_reason = hold_reason

    def on_bar(self, bar: Bar, history: Sequence[Bar], account: Any) -> Decision:
        if len(history) != self._bar_index:
            return Decision("hold", reason=self._hold_reason)
        return Decision(self._action, lots=0.1,
                        stop=_resolve_price(self._stop_spec, bar.close),
                        take=_resolve_price(self._take_spec, bar.close),
                        reason=self._proposal_reason)

    def params(self) -> Dict[str, float]:  # pragma: no cover - not searched by this tool
        return {}

    def set_params(self, params: Dict[str, float]) -> None:  # pragma: no cover
        if params:
            raise ValueError("this probe has no tunable parameters")

    def spec(self) -> Dict[str, Any]:
        return {"name": self.name, "bar_index": self._bar_index, "action": self._action,
                "stop": self._stop_spec, "take": self._take_spec,
                "proposal_reason": self._proposal_reason, "hold_reason": self._hold_reason}


def _build_chassis() -> Chassis:
    """The chassis over the probe portfolio, under the scenario's governance configuration."""
    strategies = [ScheduledProbe(*row) for row in _SCHEDULES]
    limits = RiskLimits(**LIMITS_SPEC)
    corr = {tuple(k.split("|")): v for k, v in CONFIG_SPEC["correlations"].items()}
    return Chassis(strategies, limits,
                   start_equity=CONFIG_SPEC["start_equity"],
                   portfolio_max_drawdown=CONFIG_SPEC["portfolio_max_drawdown"],
                   max_total_risk=CONFIG_SPEC["max_total_risk"],
                   corr_threshold=CONFIG_SPEC["corr_threshold"],
                   per_strategy_dd_budget=CONFIG_SPEC["per_strategy_dd_budget"],
                   correlations=corr)


# --------------------------------------------------------------------------- deriving from the chain


def _classify(reason: str) -> str:
    """The rule a gate refusal's reason names. A reason matching no governance pattern is a
    declined proposal (the strategy offered no order), never counted as enforcement firing."""
    text = reason or ""
    for needle, rule in _RULE_PATTERNS:
        if needle in text:
            return rule
    return DECLINED_RULE


def derive_refusals(entries: Sequence[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Every gate REFUSAL in the chain, in chain order, each with the rule it names.

    A refusal is a ``gate`` event whose ``approved`` is false. The entry's own ``entry_hash`` is
    carried so the refusal is bound to its position in the chain.
    """
    out: List[Dict[str, Any]] = []
    for e in entries:
        payload = e.get("payload") or {}
        if payload.get("event") != "gate" or payload.get("approved") is not False:
            continue
        reason = payload.get("reason", "")
        out.append({"chain_index": e.get("index"), "strategy": payload.get("strategy"),
                    "action": payload.get("action"), "reason": reason,
                    "rule": _classify(reason), "entry_hash": e.get("entry_hash")})
    return out


def _tally(values: Sequence[str]) -> Dict[str, int]:
    counts: Dict[str, int] = {}
    for v in values:
        counts[v] = counts.get(v, 0) + 1
    return {k: counts[k] for k in sorted(counts)}


def derive_counts(entries: Sequence[Dict[str, Any]], n_bars: int) -> Dict[str, int]:
    """The counts derivable from the chain alone. Everything here is recomputable by a stranger."""
    gate = [e for e in entries if (e.get("payload") or {}).get("event") == "gate"]
    fills = [e for e in entries if (e.get("payload") or {}).get("event") == "fill"]
    approvals = [e for e in gate if (e.get("payload") or {}).get("approved") is True]
    refusals = derive_refusals(entries)
    governance = [r for r in refusals if r["rule"] in GOVERNANCE_RULES]
    return {"bars": int(n_bars), "chain_entries": len(entries), "gate_events": len(gate),
            "fills": len(fills), "orders": len(fills), "approvals": len(approvals),
            "refusals": len(refusals), "governance_refusals": len(governance),
            "declined_refusals": len(refusals) - len(governance)}


def seal_commitment(record_without_seal: Dict[str, Any]) -> str:
    """The top-level SHA-256 commitment over every field of the record except the seal block."""
    return _sha256_hex(_canon(record_without_seal))


# --------------------------------------------------------------------------- build the record


def build_record() -> Dict[str, Any]:
    """Run the governed session and return the sealed enforcement record."""
    chassis = _build_chassis()
    bars = build_bars()
    result = chassis.run(bars)

    entries = chassis.chain.to_list()
    refusals = derive_refusals(entries)
    counts = derive_counts(entries, len(bars))
    gate_stats = {k: int(v) for k, v in sorted(result.gate_stats.items())}

    head = entries[-1]["entry_hash"] if entries else GENESIS
    record: Dict[str, Any] = {
        "record_format": RECORD_FORMAT,
        "produced_by": PRODUCED_BY,
        "chassis_module": "src/mql5bots/system/chassis.py",
        "audit_chain_module": "mql5bots.evidence.audit_chain.AuditChain",
        "purpose": ("a tamper-evident record that the risk gate FIRED: every refusal the gate made "
                    "in one governed synthetic session, with its reason, sealed into a SHA-256 "
                    "hash-chained audit log and verifiable by recomputation alone"),
        "session": {
            "name": SCENARIO_NAME,
            "kind": "governed synthetic session (deterministic; no live market, no broker)",
            "bars": dict(BARS_SPEC),
            "limits": dict(LIMITS_SPEC),
            "config": {**CONFIG_SPEC, "correlations": dict(CONFIG_SPEC["correlations"])},
            "strategies": [row.spec() for row in
                           (ScheduledProbe(*s) for s in _SCHEDULES)],
        },
        "counts": counts,
        "gate_stats": gate_stats,
        "refusals": refusals,
        "refusal_reasons": _tally([r["reason"] for r in refusals]),
        "enforcement_rules_fired": _tally([r["rule"] for r in refusals
                                           if r["rule"] in GOVERNANCE_RULES]),
        "chain": {"algorithm": "SHA-256, hash-linked (prev_hash -> entry_hash)",
                  "genesis": GENESIS, "length": len(entries), "head": head},
        "entries": entries,
        "evidence_boundary": EVIDENCE_BOUNDARY,
    }
    record["seal"] = {
        "algorithm": "sha256",
        "covers": ("every field of this record except the seal block; the chain entries are "
                   "additionally hash-linked, and the seal commits to the chain length and head, "
                   "so dropping the LAST entry is caught even though the bare chain would verify"),
        "chain_length": len(entries),
        "head": head,
        "commitment": seal_commitment(record),
    }
    return record


# --------------------------------------------------------------------------- verify the record


@dataclass
class VerificationResult:
    """The verdict on one record, with every check named so a failure is never anonymous."""

    verified: bool
    checks: List[Dict[str, Any]] = field(default_factory=list)

    def failures(self) -> List[Dict[str, Any]]:
        return [c for c in self.checks if not c["ok"]]

    def render(self) -> str:
        lines = ["ENFORCEMENT RECORD — VERIFICATION",
                 "=" * 60]
        for c in self.checks:
            lines.append("  [%s] %-28s %s" % ("PASS" if c["ok"] else "FAIL",
                                               c["check"], c["detail"]))
        lines.append("-" * 60)
        if self.verified:
            lines.append("VERDICT: VERIFIED — every check passed; the record is tamper-evident "
                         "and the refusals are the chain's own.")
        else:
            lines.append("VERDICT: NOT VERIFIED — %d check(s) failed: %s"
                         % (len(self.failures()),
                            ", ".join(c["check"] for c in self.failures())))
        lines.append("=" * 60)
        return "\n".join(lines)


def verify_record(record: Any) -> VerificationResult:
    """Verify a record by RECOMPUTATION. Rebuilds the audit chain with the repo's own
    ``AuditChain`` (reused, not rebuilt) and re-derives every sealed field.

    A record passes only if: the chain rebuilds and links intact; the declared length and head
    match the entries; the seal commitment matches a fresh commitment over the record; and the
    refusals, reason tallies, rule tallies, counts and gate counters all equal what the chain
    yields. Any single mismatch is a failure.
    """
    checks: List[Dict[str, Any]] = []

    def check(name: str, ok: bool, detail: str = "") -> bool:
        checks.append({"check": name, "ok": bool(ok), "detail": detail})
        return bool(ok)

    if not isinstance(record, dict):
        check("record_is_object", False, "the record is not a JSON object")
        return VerificationResult(False, checks)
    check("record_format", record.get("record_format") == RECORD_FORMAT,
          "record_format=%r" % (record.get("record_format"),))

    entries = record.get("entries")
    if not isinstance(entries, list):
        check("entries_is_list", False, "the record carries no 'entries' list")
        return VerificationResult(False, checks)

    # 1. rebuild the audit chain with the repo's own class and verify the links.
    try:
        rebuilt_ok = AuditChain.from_list(entries).verify()
        rebuild_detail = "AuditChain.from_list(entries).verify() == %s" % rebuilt_ok
    except Exception as exc:                                   # noqa: BLE001 - report, don't crash
        rebuilt_ok = False
        rebuild_detail = "the chain could not be rebuilt: %s" % exc
    check("audit_chain_rebuild", rebuilt_ok, rebuild_detail)

    # 2. declared length / head / genesis against the entries.
    chain = record.get("chain") or {}
    head = entries[-1]["entry_hash"] if entries else GENESIS
    check("chain_length", chain.get("length") == len(entries),
          "declared=%r actual=%d" % (chain.get("length"), len(entries)))
    check("chain_head", chain.get("head") == head, "declared=%r actual=%r"
          % (chain.get("head"), head))
    check("chain_genesis", chain.get("genesis") == GENESIS, "genesis=%r" % (chain.get("genesis"),))

    # 3. the seal — recomputed over the record with the seal block removed.
    seal = record.get("seal") or {}
    without_seal = {k: v for k, v in record.items() if k != "seal"}
    fresh = seal_commitment(without_seal)
    check("seal_commitment", seal.get("commitment") == fresh,
          "declared=%s recomputed=%s" % (str(seal.get("commitment"))[:16], fresh[:16]))
    check("seal_length", seal.get("chain_length") == len(entries),
          "declared=%r actual=%d" % (seal.get("chain_length"), len(entries)))
    check("seal_head", seal.get("head") == head, "declared=%r actual=%r"
          % (seal.get("head"), head))

    # 4. the refusals must be EXACTLY the chain's own.
    derived_refusals = derive_refusals(entries)
    check("refusals_match_chain", record.get("refusals") == derived_refusals,
          "declared=%d derived=%d" % (len(record.get("refusals") or []), len(derived_refusals)))
    derived_reasons = _tally([r["reason"] for r in derived_refusals])
    check("refusal_reasons_match", record.get("refusal_reasons") == derived_reasons,
          "declared=%d derived=%d reasons"
          % (len(record.get("refusal_reasons") or {}), len(derived_reasons)))
    derived_rules = _tally([r["rule"] for r in derived_refusals if r["rule"] in GOVERNANCE_RULES])
    check("enforcement_rules_match", record.get("enforcement_rules_fired") == derived_rules,
          "declared=%r derived=%r" % (record.get("enforcement_rules_fired"), derived_rules))

    # 5. counts, derived from the chain alone.
    n_bars = ((record.get("session") or {}).get("bars") or {}).get("n_crash")
    n_flat = ((record.get("session") or {}).get("bars") or {}).get("n_flat")
    if isinstance(n_bars, int) and isinstance(n_flat, int):
        derived_counts = derive_counts(entries, n_bars + n_flat)
        check("counts_match", record.get("counts") == derived_counts,
              "declared=%r derived=%r" % (record.get("counts"), derived_counts))
    else:
        check("counts_match", False, "the session bar spec is missing; counts cannot be checked")

    # 6. the gate's own counters must agree with the chain-derived rule counts.
    gate_stats = record.get("gate_stats") or {}
    stats_ok, stats_detail = _gate_stats_agree(derived_refusals, gate_stats)
    check("gate_stats_match", stats_ok, stats_detail)

    verified = all(c["ok"] for c in checks)
    return VerificationResult(verified, checks)


def _gate_stats_agree(refusals: Sequence[Dict[str, Any]], gate_stats: Dict[str, Any]
                      ) -> Tuple[bool, str]:
    """Check the chain-derived rule counts against the gate's own ``stats()`` counters.

    ``blocked_hold`` is incremented for both ``close_without_position`` and a declined proposal, so
    the two are summed before the comparison. Every other governance rule maps to one counter.
    """
    by_rule = _tally([r["rule"] for r in refusals])
    problems: List[str] = []
    hold_pair = by_rule.get("close_without_position", 0) + by_rule.get(DECLINED_RULE, 0)
    for rule, counter in _RULE_COUNTER.items():
        if rule in ("close_without_position", DECLINED_RULE):
            continue
        if by_rule.get(rule, 0) != gate_stats.get(counter, 0):
            problems.append("%s: chain=%d gate_stats[%s]=%r"
                            % (rule, by_rule.get(rule, 0), counter, gate_stats.get(counter)))
    if hold_pair != gate_stats.get("blocked_hold", 0):
        problems.append("blocked_hold: chain=%d gate_stats=%r"
                        % (hold_pair, gate_stats.get("blocked_hold")))
    if problems:
        return False, "; ".join(problems)
    return True, "every rule count agrees with the gate's own counters"


# --------------------------------------------------------------------------- CLI


_DEFAULT_OUT = os.path.join(_ROOT, "out", "wave_market", "enforcement_record.json")


def _emit(out_path: Optional[str], print_json: bool) -> int:
    record = build_record()
    verdict = verify_record(record)
    if out_path:
        directory = os.path.dirname(os.path.abspath(out_path))
        if directory:
            os.makedirs(directory, exist_ok=True)
        with open(out_path, "w", encoding="utf-8") as fh:
            json.dump(record, fh, sort_keys=True, separators=(",", ":"), default=str)
    if print_json:
        print(json.dumps(record, indent=2, sort_keys=True, default=str))
    else:
        print("ENFORCEMENT RECORD — %s" % record["session"]["name"])
        c = record["counts"]
        print("  bars=%d chain_entries=%d gate_events=%d approvals=%d refusals=%d "
              "(governance=%d, declined=%d)"
              % (c["bars"], c["chain_entries"], c["gate_events"], c["approvals"], c["refusals"],
                 c["governance_refusals"], c["declined_refusals"]))
        print("  rules that fired: %r" % (record["enforcement_rules_fired"],))
        print("  chain head: %s" % record["chain"]["head"])
        print("  seal commitment: %s" % record["seal"]["commitment"])
        if out_path:
            print("  written: %s" % out_path)
        print()
        print(verdict.render())
    return 0 if verdict.verified else 3


def _verify(path: str) -> int:
    try:
        with open(path, "r", encoding="utf-8") as fh:
            record = json.load(fh)
    except (OSError, ValueError) as exc:
        sys.stderr.write("error: cannot read the record: %s\n" % exc)
        return 2
    verdict = verify_record(record)
    print(verdict.render())
    return 0 if verdict.verified else 3


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        prog="enforcement_record",
        description=("The enforcement record — a tamper-evident record that the risk gate FIRED, "
                     "sealed into the SHA-256 audit chain and verifiable by a stranger."))
    sub = parser.add_subparsers(dest="command")
    p_emit = sub.add_parser("emit", help="run the governed session and seal a record")
    p_emit.add_argument("--out", default=None, help="write the record JSON to this path")
    p_emit.add_argument("--json", action="store_true", help="print the whole record as JSON")
    p_verify = sub.add_parser("verify", help="verify a record (a stranger's one command)")
    p_verify.add_argument("record", help="path to a record JSON produced by 'emit'")
    args = parser.parse_args(list(argv) if argv is not None else None)

    if args.command == "verify":
        return _verify(args.record)
    if args.command == "emit":
        return _emit(args.out, args.json)
    # default: emit to the canonical path and self-verify.
    return _emit(_DEFAULT_OUT, False)


if __name__ == "__main__":
    raise SystemExit(main())
