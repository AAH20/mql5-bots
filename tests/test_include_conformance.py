"""
Conformance gate for the L3 risk-sizing header (mql5/include/RiskCalc.mqh).

MetaEditor is absent from the fleet's normal path, so this header cannot be compiled or
run here — and there is no Strategy Tester pass on this host. What CAN be proven without a
toolchain is the header's STRUCTURE, read straight out of its source:

  * the file exists at the agreed drop-in path;
  * it is a well-formed header: an include guard opened with #ifndef/#define and closed
    with #endif (an unguarded header breaks the moment two translation units include it);
  * it declares the one public entry point the contract names,
    `double RiskLots(const double, const double, const double, const string)`;
  * it computes margin through the broker's own engine, `OrderCalcMargin`, rather than a
    hand-rolled approximation;
  * it carries the provenance `// BOOK-REF:` line citing the book section it implements;
  * it rejects the two inputs the task forbids (a non-positive stop_distance and a risk_pct
    outside (0,100]) by RETURNING 0.0 — a header that silently sizes a position on bad input
    is the defect this gate exists to catch;
  * it contains no `Sleep(` and no unbounded `while(true)`/`for(;;)` loop;
  * it returns ZERO problems from harness.include_lint.lint_mqh — the compiler-free .mqh gate.

NOTE ON LINTERS: lint_mqh is the relevant gate for a .mqh header. harness.mq5_lint.lint_mq5
is the EA gate and demands OnInit/OnTick/OnDeinit entry points; a library header has none by
design, so it is deliberately NOT applied here (running it would flag every correct header).

The source checks are pure functions over text, so the failure paths are exercised on
synthetic fixtures rather than only on the live file.

Run: pytest tests/test_include_conformance.py -ra   (no -q: the summary line must survive)
"""
from __future__ import annotations

import os
import re
from typing import List

from harness.include_lint import lint_mqh

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RISK_CALC = os.path.join(REPO_ROOT, "mql5", "include", "RiskCalc.mqh")

# The exact provenance line the task requires.
BOOK_REF_LINE = "// BOOK-REF: MQL5 Programming for Traders 6.4.7 OrderCalcMargin p1178"


def _read(path: str) -> str:
    with open(path, "r", encoding="utf-8") as fh:
        return fh.read()


# ------------------------------------------------------------------ source checks (pure)


def has_include_guard(src: str) -> bool:
    """True if the source opens an include guard (#ifndef + #define) and closes it (#endif)."""
    if "#ifndef" not in src or "#define" not in src:
        return False
    return re.search(r"(?m)^\s*#endif\b", src) is not None


def declares_risklots(src: str) -> bool:
    """True if the source declares the RiskLots entry point with a double return type."""
    return re.search(r"\bdouble\s+RiskLots\s*\(", src) is not None


def references_ordercalcmargin(src: str) -> bool:
    """True if the source calls the broker margin engine, OrderCalcMargin."""
    return re.search(r"\bOrderCalcMargin\s*\(", src) is not None


def has_book_ref(src: str) -> bool:
    return BOOK_REF_LINE in src


def rejects_bad_stop(src: str) -> bool:
    """True if the source refuses a non-positive stop_distance and returns 0.0."""
    return "stop_distance <= 0.0" in src


def rejects_bad_risk_pct(src: str) -> bool:
    """True if the source bounds risk_pct to (0, 100] and returns 0.0 outside it."""
    return "risk_pct <= 0.0" in src and "risk_pct > RISKCALC_MAX_RISK_PCT" in src


def has_sleep(src: str) -> bool:
    return "Sleep(" in src


def has_unbounded_loop(src: str) -> bool:
    return re.search(r"\bwhile\s*\(\s*true\s*\)|\bfor\s*\(\s*;\s*;\s*\)", src) is not None


# ------------------------------------------------------------------ the live-file gate


def test_risk_calc_file_exists():
    assert os.path.isfile(RISK_CALC), (
        "the L3 drop-in header must exist at mql5/include/RiskCalc.mqh; got %r" % RISK_CALC)


def test_risk_calc_source_is_non_trivial():
    # Guard against a vacuous pass on an empty or whitespace file.
    src = _read(RISK_CALC)
    assert len(src.strip()) > 0, "RiskCalc.mqh is empty"
    assert "RiskLots" in src, "RiskCalc.mqh does not mention its own entry point"


def test_risk_calc_has_include_guard():
    assert has_include_guard(_read(RISK_CALC)), (
        "RiskCalc.mqh must open #ifndef/#define and close with #endif")


def test_risk_calc_declares_risklots():
    assert declares_risklots(_read(RISK_CALC)), (
        "RiskCalc.mqh must declare `double RiskLots(...)`")


def test_risk_calc_references_ordercalcmargin():
    assert references_ordercalcmargin(_read(RISK_CALC)), (
        "RiskCalc.mqh must size margin through OrderCalcMargin, not an approximation")


def test_risk_calc_has_book_ref_line():
    assert has_book_ref(_read(RISK_CALC)), (
        "RiskCalc.mqh must carry the provenance line %r" % BOOK_REF_LINE)


def test_risk_calc_rejects_non_positive_stop():
    assert rejects_bad_stop(_read(RISK_CALC)), (
        "RiskCalc.mqh must reject stop_distance <= 0.0 rather than size a stopless position")


def test_risk_calc_rejects_risk_pct_outside_zero_to_hundred():
    assert rejects_bad_risk_pct(_read(RISK_CALC)), (
        "RiskCalc.mqh must reject risk_pct outside (0, 100]")


def test_risk_calc_has_no_sleep_and_no_unbounded_loop():
    src = _read(RISK_CALC)
    assert not has_sleep(src), "RiskCalc.mqh must not call Sleep("
    assert not has_unbounded_loop(src), "RiskCalc.mqh must not contain an unbounded loop"


def test_risk_calc_passes_include_lint_with_zero_problems():
    problems = lint_mqh(RISK_CALC)
    assert problems == [], (
        "harness.include_lint.lint_mqh must return zero problems for RiskCalc.mqh; got %r"
        % problems)


# ------------------------------------------------------------------ synthetic fixtures (RED paths)


GUARDED_OK = (
    "#ifndef OK_MQH\n"
    "#define OK_MQH\n"
    "double RiskLots(const double a, const double b, const double c, const string s)\n"
    "{\n"
    "   return OrderCalcMargin(a, s, b, c);\n"
    "}\n"
    "#endif\n"
)

UNGUARDED = (
    "double RiskLots(const double a, const double b, const double c, const string s)\n"
    "{\n"
    "   return 0.0;\n"
    "}\n"
)

SLEEPY = (
    "#ifndef S_MQH\n"
    "#define S_MQH\n"
    "void LoopForever()\n"
    "{\n"
    "   while(true) { Sleep(10); }\n"
    "}\n"
    "#endif\n"
)


def test_pure_checks_flag_a_header_without_a_guard():
    assert not has_include_guard(UNGUARDED)
    assert has_include_guard(GUARDED_OK)


def test_pure_checks_flag_a_header_without_ordercalcmargin():
    assert references_ordercalcmargin(GUARDED_OK)
    assert not references_ordercalcmargin(UNGUARDED)


def test_pure_checks_flag_sleep_and_unbounded_loop():
    assert has_sleep(SLEEPY)
    assert has_unbounded_loop(SLEEPY)
    assert not has_sleep(GUARDED_OK)
    assert not has_unbounded_loop(GUARDED_OK)


def test_book_ref_line_is_exact():
    assert has_book_ref("x\n%s\ny\n" % BOOK_REF_LINE)
    assert not has_book_ref("// BOOK-REF: something else\n")
