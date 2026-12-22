"""FROZEN contract for the bot-fix wave — the re-spec RECORD.

WHY THIS EXISTS
---------------
Every bot in this programme is a measured loser, and the defect that would "fix" them is the one
this programme exists to prevent: selecting the rule that looks best on the same window it is
evaluated on. A re-spec is therefore only admissible if it is PRE-REGISTERED — the rule frozen in
writing BEFORE the test window is read, exactly once.

This module makes that structural rather than a promise:

* ``test_result()`` refuses to return anything for a rule that was not frozen first, so the banned
  defect cannot be expressed through this API.
* a test window that overlaps the development window is refused at construction.
* ``verdict()`` is DERIVED from the measurements, so a re-spec that fails out-of-sample cannot
  claim success by declaration.

BEATING THE ALTERNATIVE — a DECISIVE condition, and OPT-IN (WAVE_FIX3 unit M1)
------------------------------------------------------------------------------
The gate above tests PROFITABILITY: positive net after cost, enough positive years, concentration
below 100%. It does not test whether the rule beats simply holding the basket — so a rule that
loses to buy-and-hold passes it. That is measured, not hypothetical: C3 cleared the literal gate on
TEST (+98.47% at 5 bps, +62.14% at the measured 22.2 bps cost) and lost to buy-and-hold on the same
window and axis by **1150.35 pp** (+1212.48%).

Beating the alternative is therefore a condition *in* the gate, not a note beside it::

    r.record_alternative_test(total_return=12.1248)          # buy-and-hold, same window/axis
    r.verdict(require_beating_alternative=True)              # -> "loses-to-alternative"

It is **OPT-IN**, because five sibling units pin the existing tokens: the default ``verdict()``
returns exactly the strings it returned before, and every refusal branch is unchanged. With the flag
on, a gate pass is decisive in both directions:

* ``loses-to-alternative`` — the gate passed, but the rule did not beat the alternative (a tie is
  not beating it). Not a pass, whatever the baseline says.
* ``alternative-not-measured`` — the gate passed and no alternative was recorded. A pass against an
  unmeasured alternative cannot be certified, so it is refused rather than silently granted.
* otherwise the existing ladder applies unchanged (``fixed`` requires the baseline too).

``None`` means NOT MEASURED, never 0.0.

EVIDENCE BOUNDARY
-----------------
IMPLEMENTED: this contract and its tests. NOT IMPLEMENTED HERE: any strategy, any backtest, any
market data. This module holds a record; it computes no performance figure.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, Optional, Tuple


class NotPreRegistered(Exception):
    """Raised when a test-window result is asked for before the rule was frozen."""


class AlreadyPreRegistered(Exception):
    """Raised when a frozen rule is re-written. One pre-registration per re-spec."""


class WindowOverlap(Exception):
    """Raised when the test window overlaps the development window."""


@dataclass(frozen=True)
class Result:
    """One measured outcome. Every field is Optional; None is NOT MEASURED, never 0.0."""

    total_return: Optional[float] = None
    sharpe: Optional[float] = None
    gate_passed: Optional[bool] = None


@dataclass
class ReSpec:
    """A pre-registered re-specification of one bot, with its dev and test measurements."""

    bot_id: str
    dev: Tuple[str, str]
    test: Tuple[str, str]
    rule: Optional[str] = None
    params: Dict[str, Any] = field(default_factory=dict)
    attribution: Optional[Dict[str, Any]] = None
    _dev: Optional[Result] = None
    _test: Optional[Result] = None
    _baseline: Optional[Result] = None
    #: The ALTERNATIVE (buy-and-hold, same basket) measured on the SAME test window and date axis.
    #: None until ``record_alternative_test`` is called — NOT MEASURED, never 0.0.
    _alternative: Optional[Result] = None

    def __post_init__(self) -> None:
        if self._overlaps():
            raise WindowOverlap(
                "test window %s..%s overlaps development window %s..%s"
                % (self.test[0], self.test[1], self.dev[0], self.dev[1]))

    def _overlaps(self) -> bool:
        # ISO dates compare lexicographically == chronologically
        return self.test[0] <= self.dev[1] and self.dev[0] <= self.test[1]

    def is_pre_registered(self) -> bool:
        return self.rule is not None

    def pre_register(self, rule: str, params: Optional[Dict[str, Any]] = None,
                     attribution: Optional[Dict[str, Any]] = None) -> None:
        if self.is_pre_registered():
            raise AlreadyPreRegistered(
                "bot %s already pre-registered with %r" % (self.bot_id, self.rule))
        if attribution is not None and attribution.get("separation") is None:
            raise NotPreRegistered(
                "attribution carries no measured separation — a re-spec must say WHICH measured "
                "feature motivated it, or it is a guess")
        self.rule = rule
        self.params = dict(params or {})
        self.attribution = attribution

    def record_dev(self, total_return: Optional[float] = None, sharpe: Optional[float] = None,
                   gate_passed: Optional[bool] = None) -> None:
        if not self.is_pre_registered():
            raise NotPreRegistered("bot %s: dev result before pre-registration" % self.bot_id)
        self._dev = Result(total_return, sharpe, gate_passed)

    def record_test(self, total_return: Optional[float] = None, sharpe: Optional[float] = None,
                    gate_passed: Optional[bool] = None,
                    attribution: Optional[Dict[str, Any]] = None) -> None:
        if not self.is_pre_registered():
            raise NotPreRegistered(
                "bot %s: the test window cannot be read before the rule is frozen" % self.bot_id)
        if attribution is not None and attribution.get("separation") is None:
            raise NotPreRegistered(
                "bot %s: attribution carries no measured separation" % self.bot_id)
        self._test = Result(total_return, sharpe, gate_passed)

    def record_baseline_test(self, total_return: Optional[float] = None,
                             sharpe: Optional[float] = None,
                             gate_passed: Optional[bool] = None) -> None:
        """The UNMODIFIED rule's result on the same test window.

        Required to claim `fixed`. Without it, a re-spec that clears the gate only because the
        original already cleared it would be mislabelled a fix — which is exactly what happened to
        C5, whose re-spec made the bot WORSE by 0.07 pp and still derived `fixed`.
        """
        self._baseline = Result(total_return, sharpe, gate_passed)

    def record_alternative_test(self, total_return: Optional[float] = None,
                                sharpe: Optional[float] = None,
                                gate_passed: Optional[bool] = None) -> None:
        """The ALTERNATIVE's result on the SAME test window and date axis — i.e. buy-and-hold.

        Required to certify a pass under ``verdict(require_beating_alternative=True)``. A gate pass
        is only meaningful against the alternative it could have been spent on instead: C3 cleared
        the literal gate and still lost to buy-and-hold by 1150.35 pp on the same axis.

        Refuses before pre-registration for the same reason ``record_test`` does — the test window
        is not read before the rule is frozen.
        """
        if not self.is_pre_registered():
            raise NotPreRegistered(
                "bot %s: the alternative cannot be read on the test window before the rule is "
                "frozen" % self.bot_id)
        self._alternative = Result(total_return, sharpe, gate_passed)

    def test_result(self) -> Result:
        if not self.is_pre_registered():
            raise NotPreRegistered(
                "bot %s: no frozen rule — there is no admissible test result" % self.bot_id)
        return self._test if self._test is not None else Result()

    def dev_result(self) -> Result:
        return self._dev if self._dev is not None else Result()

    def alternative_result(self) -> Result:
        """The alternative's measurement. An empty Result means NOT MEASURED, never 0.0."""
        return self._alternative if self._alternative is not None else Result()

    def beats_alternative(self) -> Optional[bool]:
        """Did the re-spec beat the alternative? ``None`` when either side is NOT MEASURED.

        A tie is NOT beating it.
        """
        t = self.test_result().total_return
        a = self.alternative_result().total_return
        if t is None or a is None:
            return None
        return bool(t > a)

    def alternative_gap_pp(self) -> Optional[float]:
        """The gap to the alternative in percentage points: ``(test - alternative) * 100``.

        Negative means the re-spec LOST to the alternative. ``None`` when either side is NOT
        MEASURED — never 0.0.
        """
        t = self.test_result().total_return
        a = self.alternative_result().total_return
        if t is None or a is None:
            return None
        return (t - a) * 100.0

    def verdict(self, require_beating_alternative: bool = False) -> str:
        """Derived, never declared. A failed out-of-sample result cannot be reported as a win.

        `fixed` means the re-spec cleared the gate AND BEAT THE BASELINE. It is not enough to clear
        the gate: an unmodified rule that already clears it would make every no-op re-spec a "fix".

        ``require_beating_alternative=True`` opts IN to the WAVE_FIX3/M1 decisive condition: a gate
        pass must ALSO beat the alternative measured on the same window and axis, or it is refused
        (`loses-to-alternative`, or `alternative-not-measured` when no alternative was recorded).
        The default is False, so the behaviour every sibling unit pins is UNCHANGED.
        """
        if not self.is_pre_registered():
            return "not-measured"          # no frozen rule -> no result. NOT an exception.
        t = self.test_result()
        if t.gate_passed is None and t.total_return is None:
            return "not-measured"
        if t.gate_passed is True:
            if require_beating_alternative:
                # The decisive condition, applied exactly where a pass could otherwise be claimed.
                alt = self.alternative_result().total_return
                if alt is None:
                    return "alternative-not-measured"
                if t.total_return is None or not (t.total_return > alt):
                    return "loses-to-alternative"
            b = self._baseline
            if b is None or b.total_return is None:
                return "passes-gate-unverified"
            if t.total_return is not None and t.total_return > b.total_return:
                return "fixed"
            return "improved-not-passing" if (t.total_return or 0.0) > 0.0 else "still-losing"
        if t.total_return is not None and t.total_return > 0.0:
            return "improved-not-passing"
        return "still-losing"

    def strict_verdict(self) -> str:
        """``verdict(require_beating_alternative=True)``, spelled out for the fan-in."""
        return self.verdict(require_beating_alternative=True)
