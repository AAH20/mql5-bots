"""Contract test for the L4 evaluation package's public interface.

This file is a CONTRACT, not a unit test. It pins the small public surface the rest of the
fleet depends on, so that a change to it is a deliberate, reviewable one:

  * the package exposes ``discovered()``, and discovery is deterministic;
  * every module discovery reports actually imports without raising -- and no module on
    disk is silently invisible to discovery (a hidden import failure);
  * the metric functions ``sharpe`` / ``max_drawdown`` / ``profit_factor`` have ONE home,
    ``harness/evaluate.py``, and are NOT redefined inside any ``mql5bots.eval`` module;
  * every public callable in the package that returns a metric can report NOT MEASURED,
    i.e. its declared return annotation is ``Optional[...]``.

The eval package is authored by a sibling agent in parallel. If it is not on disk yet this
module SKIPS cleanly with an explicit reason (never errors), so this file is safe to land
first and to run while the package is still in flux.
"""
from __future__ import annotations

import importlib
import inspect
import os
import re
import sys

import pytest

# conftest.py already puts src/ and the repo root on sys.path; repeat it defensively so the
# file also runs standalone.
_HERE = os.path.dirname(os.path.abspath(__file__))
_REPO_ROOT = os.path.dirname(_HERE)
for _p in (os.path.join(_REPO_ROOT, "src"), _REPO_ROOT):
    if _p not in sys.path:
        sys.path.insert(0, _p)

# SKIP, never error, when the sibling's package is not on disk yet. The explicit reason is
# the whole point: a skip here reads as "not built yet", not "broken".
ev = pytest.importorskip(
    "mql5bots.eval",
    reason="src/mql5bots/eval does not exist yet (built by a sibling agent in parallel)",
)
harness_evaluate = pytest.importorskip(
    "harness.evaluate",
    reason="harness/evaluate.py (the frozen single source of metrics) is not importable",
)

# The metrics whose definition MUST have exactly one home: harness/evaluate.py.
SINGLE_SOURCE_METRICS = ("sharpe", "max_drawdown", "profit_factor")

# Non-vacuity floor: the package is a package, not a single stub module.
MIN_EVAL_MODULES = 4

# The interface this contract pins. Pinning the CORE set (not the exact set) keeps additions
# legal while making a rename or a removal a deliberate, reviewable change.
PINNED_CORE_MODULES = frozenset(
    {"gate", "metrics_ratios", "metrics_risk", "metrics_trade", "overfit", "report_md"}
)

# Public callables that return a plain number BY CONSTRUCTION -- they are total, never None.
# They are helpers/penalties, not measurements that can be NOT MEASURED, so they are exempt
# from the Optional-return rule. Adding a NEW bare-numeric return without listing it here
# fails the contract on purpose: that is exactly how a metric that forgot Optional is caught.
TOTAL_NUMERIC_HELPERS = frozenset({"deflated_haircut"})

_NUMERIC_TYPES = ("float", "int")


# ------------------------------------------------------------------ annotation helpers

def _return_annotation_str(fn):
    """The declared return annotation as a plain string ('' when absent).

    ``from __future__ import annotations`` makes annotations strings; a module without it
    hands back real typing objects. Normalise both to e.g. ``'Optional[float]'`` / ``'float'``.
    """
    try:
        annotation = inspect.signature(fn).return_annotation
    except (TypeError, ValueError):
        return ""
    if annotation is inspect.Signature.empty:
        return ""
    if isinstance(annotation, str):
        return annotation
    return str(annotation).replace("typing.", "")


def _is_numeric_metric(annotation):
    """True when the annotation names a numeric measurement (possibly Optional / None)."""
    if not annotation:
        return False
    inner = annotation
    if inner.startswith("Optional[") and inner.endswith("]"):
        inner = inner[len("Optional["):-1]
    head = inner.split("[")[0].strip()
    if head in _NUMERIC_TYPES:
        return True
    # e.g. Optional[Tuple[float, float]] -- a numeric tuple is still a metric.
    return head in ("Tuple", "Sequence") and any(t in inner for t in _NUMERIC_TYPES)


def _public_functions(module):
    """Names of functions DEFINED in ``module`` (not imported ones, not typing aliases)."""
    found = []
    for name, obj in vars(module).items():
        if name.startswith("_"):
            continue
        if inspect.isfunction(obj) and getattr(obj, "__module__", None) == module.__name__:
            found.append(name)
    return sorted(found)


def _eval_modules_on_disk():
    """Module stems in the eval package dir, mirroring the package __init__'s own rule."""
    package_dir = os.path.dirname(os.path.abspath(ev.__file__))
    stems = set()
    for entry in os.listdir(package_dir):
        if not entry.endswith(".py"):
            continue
        stem = entry[:-3]
        if stem.startswith("_") or stem == "registry":
            continue
        stems.add(stem)
    return stems


def _import_eval(name):
    return importlib.import_module("%s.%s" % (ev.__name__, name))


# ------------------------------------------------------------------ (a) discovered()

def test_package_exposes_a_callable_discovered():
    assert callable(getattr(ev, "discovered", None)), (
        "mql5bots.eval must expose a callable discovered()")


def test_discovered_is_deterministic():
    assert ev.discovered() == ev.discovered(), (
        "discovered() is not stable across calls; the interface is not pinned")
    assert ev.discovered() == sorted(ev.discovered()), (
        "discovered() must be sorted so the interface is order-stable")


def test_at_least_four_modules_are_discovered():
    names = ev.discovered()
    assert isinstance(names, (list, tuple)), "discovered() must return a sequence"
    assert len(names) >= MIN_EVAL_MODULES, (
        "non-vacuity floor: expected >=%d discovered eval modules, got %r"
        % (MIN_EVAL_MODULES, names))


def test_pinned_core_modules_are_still_present():
    missing = PINNED_CORE_MODULES - set(ev.discovered())
    assert missing == set(), (
        "pinned eval modules disappeared from discovery (a silent interface change): %s"
        % sorted(missing))


# ------------------------------------------------------------------ (b) imports

def test_every_discovered_module_imports_without_raising():
    names = list(ev.discovered())
    assert names, "non-vacuity floor: discovered() returned nothing"
    for name in names:
        module = _import_eval(name)  # any exception propagates and fails this test
        assert module.__name__ == "%s.%s" % (ev.__name__, name)
    # The package's own contract: a sibling that fails to import is surfaced, never
    # silently dropped (silent invisibility is the bug this guards).
    if hasattr(ev, "failed"):
        assert ev.failed() == {}, (
            "eval modules failed to import and were hidden: %r" % (ev.failed(),))


def test_discovery_reflects_the_package_directory_not_a_hardcoded_list():
    """No real module on disk may be silently invisible to discovery."""
    on_disk = _eval_modules_on_disk()
    missing = on_disk - set(ev.discovered())
    assert missing == set(), (
        "modules exist on disk but discovery omitted them (a hidden import failure): %s"
        % sorted(missing))


# ------------------------------------------------------------------ (c) single source

def test_metric_functions_live_in_harness_evaluate():
    for name in SINGLE_SOURCE_METRICS:
        fn = getattr(harness_evaluate, name, None)
        assert callable(fn), "harness.evaluate must define %s" % name
        assert getattr(fn, "__module__", None) == harness_evaluate.__name__, (
            "%s must be DEFINED in harness.evaluate, found in %r"
            % (name, getattr(fn, "__module__", None)))


def test_metric_functions_are_not_redefined_in_eval():
    for module_name in ev.discovered():
        module = _import_eval(module_name)
        for name in SINGLE_SOURCE_METRICS:
            fn = getattr(module, name, None)
            if fn is None:
                continue
            # A re-export from harness.evaluate is fine; a local def is not.
            assert getattr(fn, "__module__", "") != module.__name__, (
                "%s.%s redefines %s; it must stay in harness.evaluate"
                % (module_name, name, name))
            assert not getattr(fn, "__module__", "").startswith("mql5bots.eval"), (
                "%s.%s defines %s inside the eval package"
                % (module_name, name, name))


def test_metric_functions_are_not_redefined_in_eval_source():
    """Source-level check: catches a redefinition even in a module that fails to import."""
    package_dir = os.path.dirname(os.path.abspath(ev.__file__))
    pattern = re.compile(
        r"^[ \t]*def[ \t]+(sharpe|max_drawdown|profit_factor)[ \t]*\(", re.MULTILINE)
    for entry in sorted(os.listdir(package_dir)):
        if not entry.endswith(".py"):
            continue
        with open(os.path.join(package_dir, entry), "r", encoding="utf-8") as handle:
            text = handle.read()
        match = pattern.search(text)
        assert match is None, (
            "%s defines %s locally; the metric's single source is harness/evaluate.py"
            % (entry, match.group(1) if match else "?"))


# ------------------------------------------------------------------ (d) Optional returns

def test_every_public_callable_annotates_its_return():
    """No public callable may omit its return annotation.

    Without this the Optional rule below is escapable: an unannotated function is not
    recognisably numeric, so a metric that simply forgot ``-> Optional[float]`` would slip
    past. Requiring an annotation on every public callable closes that gap.
    """
    unannotated = []
    for module_name in ev.discovered():
        module = _import_eval(module_name)
        for func_name in _public_functions(module):
            if _return_annotation_str(getattr(module, func_name)) == "":
                unannotated.append("%s.%s" % (module_name, func_name))
    assert unannotated == [], (
        "public callables must declare a return annotation: %s" % unannotated)


def test_metric_returners_annotate_their_return_as_optional():
    offenders = []
    examined = 0
    for module_name in ev.discovered():
        module = _import_eval(module_name)
        for func_name in _public_functions(module):
            annotation = _return_annotation_str(getattr(module, func_name))
            if not _is_numeric_metric(annotation):
                continue
            examined += 1
            if annotation.startswith("Optional"):
                continue
            if func_name in TOTAL_NUMERIC_HELPERS:
                continue
            offenders.append("%s.%s -> %s" % (module_name, func_name, annotation))
    assert offenders == [], (
        "metric returners must be Optional[...] so NOT MEASURED is representable; "
        "bare numeric returns found: %s" % offenders)
    # Non-vacuity: the rule must actually have examined metric returners.
    assert examined >= 8, (
        "the Optional rule examined only %d metric returner(s); it is vacuous" % examined)
