"""THE CLASS OF DEFECT, MADE STRUCTURALLY DETECTABLE (WAVE_UNITS unit U4).

WHY A SCAN AND NOT ONE MORE PINNED SITE
---------------------------------------
The deflated Sharpe is not scale-invariant in the Sharpe: ``z`` carries ``sqrt(T - 1)``, so an
ANNUALISED Sharpe handed to a statistic documented as taking a PER-PERIOD one inflates ``z`` by
roughly ``sqrt(periods_per_year)``, and the moment term ``1 - skew*SR + ((kurt-1)/4)*SR^2``
disagrees as well because it is a function of the Sharpe itself. Three waves found that defect one
call site at a time, and each time the fix left the next site standing: U3 closed the gate path and
named nine more. Fixing them individually would have made the same class of defect *twice* fixed
and *never detected*.

So this file does not test a number. It enumerates every deflated-Sharpe call site in
``src/mql5bots/`` syntactically and refuses any that does not DECLARE its basis. A new call site
added tomorrow fails this file whether or not anyone remembers this defect, which is the difference
between a policy and a guard.

THE THREE SHAPES THAT ARE REFUSED
---------------------------------
1. **A direct import of ``signalterm``'s deflated statistic outside the deflator.** A module that
   imports the statistic itself has bypassed the adapter, so no units contract applies to it at
   all. Exactly one module may hold that import: ``mql5bots/loop/deflator.py``, which is the
   workspace's single wiring point for the statistic.
2. **A call to a deflated-Sharpe entry point with no ``units=`` keyword.** The statistic's default
   is ``per_period`` and is correct for a per-period input, so an omission is invisible at runtime
   and silently wrong for an annualised one. The declaration is therefore required even when it
   restates the default.
3. **``units=SHARPE_UNITS_ANNUALISED`` with no ``periods_per_year=``.** An annualised reading with
   no period factor cannot be normalised, so the deflator raises on it -- but a call site that will
   raise at runtime is a defect a static scan can catch before it is run.

WHAT IS EXEMPT, AND WHY IT IS THE PREFERRED ROUTE RATHER THAN A LOOPHOLE
-----------------------------------------------------------------------
``deflated_sharpe_from_series`` derives the per-period Sharpe and ``T`` from ONE array, so the two
inputs cannot disagree and the basis cannot be misdeclared. It is what every site with a return
series in hand should use; the scan treats it as satisfying the contract by construction.

NO FROZEN COUNTS OF TODAY'S TREE
--------------------------------
The scan asserts a FLOOR (it must find call sites at all -- a guard whose key is empty refuses
nothing) and then asserts the PROPERTY. It does not assert "exactly nine offenders", because a
corrected tree has zero and a new module would legitimately add sites.

Run: env -u PYTHONPATH /usr/bin/python3 -m pytest tests/test_deflator_call_sites.py -ra
"""
from __future__ import annotations

import ast
import os

import pytest

#: The entry points that take a Sharpe and therefore need a declared basis. ``deflation_bar`` is
#: included because a bar inverted in one basis and compared against a Sharpe in another is a
#: THIRD number, neither the per-period bar nor its annualisation.
BASIS_TAKING_CALLS = frozenset({
    "deflated_sharpe_for",
    "deflated_sharpe_probability",
    "deflation_bar_for",
    "deflation_bar",
})

#: The shape in which the defect is inexpressible: Sharpe and T come from one array.
EXEMPT_CALLS = frozenset({"deflated_sharpe_from_series"})

#: The ONE module allowed to import ``signalterm``'s deflated statistic. Everything else reaches it
#: through this wiring point.
DIRECT_IMPORT_ALLOWED = frozenset({os.path.join("src", "mql5bots", "loop", "deflator.py")})

#: Sites this unit FOUND, could not declare, and left SUPPRESSED so the tree was never painted green
#: over an undeclared basis. Each entry is (path, line) -> (why it is not declared, the exact fix,
#: who owns it). The test below asserts this set is EXACTLY what the scan suppresses: a new entry
#: cannot be added without being visible here, and an entry that no longer suppresses anything fails
#: the test rather than lingering as a dead exemption.
#:
#: IT IS NOW EMPTY, AND THAT IS THE POINT. Both entries this file used to carry were closed by unit
#: WAVE_REBASE R1, which owns all three modules named here (``loop/deflator.py``,
#: ``shape/cross_sectional.py``, and ``out/wave_alpha/measure_a1.py``). Deleting an entry is the HALF
#: OF THE FIX that makes the other half verifiable: the moment the site declares its basis, an entry
#: left behind becomes a live hole that would suppress a FUTURE undeclared call at the same
#: (path, line). The empty dict is kept rather than deleted so the structure -- and the stale-entry
#: assertion that polices it -- survives for the next unit that has to record one.
OUT_OF_SCOPE = {}



#: The declared-value tokens that mean "this reading is per YEAR". Matched on the AST source text of
#: the ``units`` argument, never on a resolved runtime value, because the scan must not import the
#: module it is judging.
ANNUALISED_TOKENS = ("ANNUALISED", "ANNUALIZED", "'annualised'", '"annualised"',
                     "'annualized'", '"annualized"')

TRADING_DAYS = 252.0


def _repo_root() -> str:
    """The repository root, located by walking up to the marker that EXISTS.

    ``__file__`` may be relative under pytest, so a directory count is unreliable; ``conftest.py``
    beside ``src/`` is the marker this repo actually ships.
    """
    here = os.path.abspath(os.path.dirname(__file__))
    while True:
        if os.path.isfile(os.path.join(here, "conftest.py")) and \
                os.path.isdir(os.path.join(here, "src")):
            return here
        parent = os.path.dirname(here)
        if parent == here:
            raise AssertionError("could not locate the repository root above %s" % (__file__,))
        here = parent


def _call_name(node: ast.Call) -> str:
    """The bare name a call targets: ``xs.deflated_sharpe_for(...)`` -> ``deflated_sharpe_for``."""
    func = node.func
    if isinstance(func, ast.Attribute):
        return func.attr
    if isinstance(func, ast.Name):
        return func.id
    return ""


def _segment(source: str, node: ast.AST) -> str:
    """The source text of a node, for reading a declaration without resolving it."""
    try:
        return ast.get_source_segment(source, node) or ""
    except (AttributeError, TypeError):        # pragma: no cover - defensive on odd nodes
        return ""


def scan_source(source: str, filename: str = "<string>") -> list:
    """Every basis defect in one module's source, as ``(filename, line, kind, detail)`` rows.

    Pure over text, so it can be pointed at a snippet in the self-test below and at the whole
    ``src/`` tree by the real assertions. Four kinds:

    * ``direct_import``   -- the whole statistic was imported past the deflator;
    * ``undeclared_basis`` -- a call with no ``units=``;
    * ``annualised_without_periods`` -- ``units=annualised`` with no ``periods_per_year=``;
    * ``undeclared_bar``  -- a bar call with no ``units=`` (reported separately so the message names
      which of the two is wrong).
    """
    tree = ast.parse(source, filename=filename)
    offenders = []

    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):
            module = node.module or ""
            if not module.startswith("signalterm"):
                continue
            for alias in node.names:
                name = alias.name or ""
                if "deflated" in name or name == "expected_max_sharpe":
                    offenders.append((filename, node.lineno, "direct_import",
                                      "%s.%s imported past the deflator" % (module, name)))
        elif isinstance(node, ast.Import):
            for alias in node.names:
                module = alias.name or ""
                if module.startswith("signalterm") and "deflated" in module:
                    offenders.append((filename, node.lineno, "direct_import",
                                      "%s imported past the deflator" % (module,)))

    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        name = _call_name(node)
        if name in EXEMPT_CALLS or name not in BASIS_TAKING_CALLS:
            continue
        keywords = {kw.arg: kw.value for kw in node.keywords if kw.arg is not None}
        has_splat = any(kw.arg is None for kw in node.keywords)
        units = keywords.get("units")
        if units is None:
            kind = "undeclared_basis"
            if name in ("deflation_bar", "deflation_bar_for"):
                kind = "undeclared_bar"
            detail = ("%s(...) declares no units%s" %
                      (name, " (only **kwargs, so the caller's basis is not stated here)"
                       if has_splat else ""))
            offenders.append((filename, node.lineno, kind, detail))
            continue
        declared = _segment(source, units)
        if any(token in declared for token in ANNUALISED_TOKENS):
            if "periods_per_year" not in keywords:
                offenders.append((
                    filename, node.lineno, "annualised_without_periods",
                    "%s(...) declares an ANNUALISED basis (%s) with no periods_per_year"
                    % (name, declared.strip())))
    return offenders


def scan_tree(root: str) -> tuple:
    """Scan every ``.py`` under ``<root>/src/mql5bots``; return ``(offenders, n_call_sites)``.

    ``n_call_sites`` counts the basis-taking calls the scan actually SAW, declared or not, so the
    caller can prove the scan was not looking at an empty tree.
    """
    base = os.path.join(root, "src", "mql5bots")
    offenders = []
    seen = 0
    for dirpath, dirnames, filenames in os.walk(base):
        dirnames[:] = sorted(d for d in dirnames if d != "__pycache__")
        for filename in sorted(filenames):
            if not filename.endswith(".py"):
                continue
            path = os.path.join(dirpath, filename)
            rel = os.path.relpath(path, root)
            with open(path, encoding="utf-8") as handle:
                source = handle.read()
            offenders.extend(
                row for row in scan_source(source, rel)
                if not (row[2] == "direct_import" and rel in DIRECT_IMPORT_ALLOWED))
            tree = ast.parse(source, filename=rel)
            for node in ast.walk(tree):
                if isinstance(node, ast.Call) and _call_name(node) in BASIS_TAKING_CALLS:
                    seen += 1
    return offenders, seen


def _format(offenders) -> str:
    return "\n".join("  %s:%d  [%s] %s" % (f, line, kind, detail)
                     for f, line, kind, detail in offenders)


# ------------------------------------------------------------------ the property, on the real tree

def test_the_repository_root_was_located():
    """A mislocated root must fail LOUDLY, not silently scan nothing."""
    root = _repo_root()
    assert os.path.isdir(os.path.join(root, "src", "mql5bots")), root


def test_the_scan_finds_deflated_sharpe_call_sites_at_all():
    """A guard whose key is empty refuses nothing, so the scan proves it saw the tree."""
    _, seen = scan_tree(_repo_root())
    assert seen >= 8, ("the scan found only %d basis-taking deflated-Sharpe call sites; a scan that "
                       "sees almost nothing certifies almost anything" % (seen,))


def test_no_module_imports_the_deflated_statistic_past_the_deflator():
    """Class A: a direct import has no units contract at all, so no call-site check can reach it."""
    offenders = [row for row in scan_tree(_repo_root())[0] if row[2] == "direct_import"]
    assert not offenders, (
        "the deflated statistic is imported DIRECTLY, past mql5bots.loop.deflator, at:\n%s\n"
        "a module holding the statistic itself is outside every units check; route it through the "
        "deflator (or through deflated_sharpe_from_series, which derives Sharpe and T from one "
        "array)" % _format(offenders))


def test_every_deflated_sharpe_call_site_declares_its_basis():
    """Classes B and C, structurally: a call with no ``units=`` is the defect, whatever it passes."""
    rows = [row for row in scan_tree(_repo_root())[0] if row[2] != "direct_import"]
    suppressed = {(row[0], row[1]) for row in rows} & set(OUT_OF_SCOPE)
    unexpected = [row for row in rows if (row[0], row[1]) not in OUT_OF_SCOPE]
    assert not unexpected, (
        "deflated-Sharpe call sites that do not DECLARE their basis:\n%s\n"
        "an omitted basis is the statistic's per-period default, which is invisible at runtime and "
        "wrong by ~sqrt(periods_per_year) in z for an annualised input; declare units= (and "
        "periods_per_year= for an annualised reading) or use deflated_sharpe_from_series"
        % _format(unexpected))
    stale = set(OUT_OF_SCOPE) - suppressed
    assert not stale, (
        "the recorded OUT-OF-SCOPE entries below no longer suppress anything -- the site was fixed, "
        "so the exemption is a dead hole and must be deleted from this file:\n%s"
        % "\n".join("  %s:%d  %s" % (f, line, OUT_OF_SCOPE[(f, line)]["fix"])
                    for f, line in sorted(stale)))



# ------------------------------------------------------------------ the detector's own teeth

def test_the_scanner_flags_an_undeclared_call():
    """A detector that cannot see the defect it exists for is decoration. This feeds it one."""
    source = (
        "def f(xs):\n"
        "    return xs.deflated_sharpe_for(0.19, n_trials=25, trial_sharpe_variance=0.0038,\n"
        "                                 sample_length=9569.0, skew=12.1, kurtosis=607.4)\n")
    rows = scan_source(source, "snippet.py")
    assert len(rows) == 1, rows
    assert rows[0][2] == "undeclared_basis"
    assert rows[0][1] == 2


def test_the_scanner_accepts_a_declared_call_in_each_basis():
    per_period = (
        "def f(xs, d):\n"
        "    return xs.deflated_sharpe_for(0.012, n_trials=25, trial_sharpe_variance=1e-5,\n"
        "                                 sample_length=9569.0, skew=0.1, kurtosis=4.0,\n"
        "                                 units=d.SHARPE_UNITS_PER_PERIOD)\n")
    annualised = (
        "def f(xs, d):\n"
        "    return xs.deflated_sharpe_for(0.19, n_trials=25, trial_sharpe_variance=0.0038,\n"
        "                                 sample_length=9569.0, skew=12.1, kurtosis=607.4,\n"
        "                                 units=d.SHARPE_UNITS_ANNUALISED, periods_per_year=252.0)\n")
    series = (
        "def f(d, series):\n"
        "    return d.deflated_sharpe_from_series(series, n_trials=25,\n"
        "                                        trial_sharpe_variance=1e-5, skew=None,\n"
        "                                        kurtosis=None)\n")
    for source in (per_period, annualised, series):
        assert scan_source(source, "snippet.py") == [], source


def test_the_scanner_flags_an_annualised_basis_with_no_period_factor():
    source = (
        "def f(xs, d):\n"
        "    return xs.deflated_sharpe_for(0.19, n_trials=25, trial_sharpe_variance=0.0038,\n"
        "                                 sample_length=9569.0, skew=12.1, kurtosis=607.4,\n"
        "                                 units=d.SHARPE_UNITS_ANNUALISED)\n")
    rows = scan_source(source, "snippet.py")
    assert [r[2] for r in rows] == ["annualised_without_periods"], rows


def test_the_scanner_flags_a_direct_import_past_the_deflator():
    source = ("from signalterm.backtest.metrics.deflated import "
              "deflated_sharpe_probability as _dsr\n")
    rows = scan_source(source, "snippet.py")
    assert [r[2] for r in rows] == ["direct_import"], rows


def test_the_scanner_flags_an_undeclared_bar_call_too():
    """The bar is the other half of the same contract: inverted in a basis it was not declared in."""
    source = ("def f(xs):\n"
              "    return xs.deflation_bar_for(n_trials=25, trial_sharpe_variance=0.0038,\n"
              "                                sample_length=9569.0, skew=12.1, kurtosis=607.4)\n")
    rows = scan_source(source, "snippet.py")
    assert [r[2] for r in rows] == ["undeclared_bar"], rows


def test_the_two_honest_bases_agree_on_a_synthetic_series():
    """The invariant behind every re-pointed test: the bases are interchangeable when DECLARED.

    Computed live from one generated series, never from a frozen number, so the invariant cannot go
    stale. If this ever fails, the deflator's normalisation has drifted, not the call sites.
    """
    from mql5bots.loop import deflator as df

    series = [(0.0004 + 0.0007 * ((i * 37) % 11 - 5) / 5.0) for i in range(600)]
    n = float(len(series))
    mean = sum(series) / n
    sd = (sum((x - mean) ** 2 for x in series) / (n - 1.0)) ** 0.5
    per_period = mean / sd
    variance_pp = 1e-4

    from_series = df.deflated_sharpe_from_series(
        series, n_trials=25, trial_sharpe_variance=variance_pp, skew=0.0, kurtosis=3.0)
    declared = df.deflated_sharpe_probability(
        per_period * TRADING_DAYS ** 0.5, n_trials=25,
        trial_sharpe_variance=variance_pp * TRADING_DAYS, sample_length=n,
        skew=0.0, kurtosis=3.0,
        units=df.SHARPE_UNITS_ANNUALISED, periods_per_year=TRADING_DAYS)
    assert from_series == pytest.approx(declared, rel=1e-12)


def test_an_undeclared_basis_is_refused_at_runtime_as_well():
    """The scan is static; the runtime contract must still refuse, so neither is load-bearing alone."""
    from mql5bots.loop import deflator as df

    with pytest.raises(ValueError):
        df.deflated_sharpe_probability(0.19, n_trials=25, trial_sharpe_variance=0.0038,
                                       sample_length=9569.0, skew=12.1, kurtosis=607.4,
                                       units=df.SHARPE_UNITS_ANNUALISED)
    with pytest.raises(ValueError):
        df.deflated_sharpe_probability(0.19, n_trials=25, trial_sharpe_variance=0.0038,
                                       sample_length=9569.0, skew=12.1, kurtosis=607.4,
                                       units="per_year")


# ------------------------------------------ the kill rule must STATE the basis it inverts in
#
# ``apply_kill_rule`` is the one call site INSIDE the deflator, so it is the one place the static
# scan can only see the omission, never the correct declaration: the basis is the CALLER's contract,
# and until the parameter existed there was nowhere for the caller to state it. These tests move the
# contract from "recorded as un-declarable" to "declared and forwarded", and they pin the three
# outcomes that make the difference load-bearing rather than cosmetic.

#: The programme's own measured nuisance parameters, READ from its record rather than invented
#: (the same convention ``tests/test_loop_deflator.py`` uses). Per-session basis: A1's trial
#: variance is annualised in the record, so the per-session figure is that over 252.
_A1_NUISANCE_ANNUALISED = {
    "trial_sharpe_variance": 0.009900264662162655,
    "sample_length": 5438.0,
    "skew": -0.2729400310846381,
    "kurtosis": 12.25936299080604,
}


def _failing_registry():
    """A two-candidate registry plus a result whose gate FAILED, so the kill rule has work to do."""
    from mql5bots.loop.registry import Candidate, Registry

    reg = Registry([Candidate(id="loser", hypothesis="the spread mean-reverts after a session gap",
                              registered_at="2026-01-01T00:00:00+00:00"),
                    Candidate(id="other", hypothesis="a different, unrelated hypothesis",
                              registered_at="2026-01-01T00:00:00+00:00")])
    results = [{"candidate": {"id": "loser"},
                "gate_evidence": {"gate_passed": False, "checks": {"positive_net": False}}}]
    return reg, results


def test_apply_kill_rule_states_the_basis_it_inverts_the_bar_in():
    """The bar cannot be declared for the caller -- so the caller must be able to declare it."""
    import inspect

    from mql5bots.loop import deflator as df

    params = inspect.signature(df.apply_kill_rule).parameters
    assert "units" in params, (
        "apply_kill_rule takes no ``units``; the caller supplying the nuisance parameters has "
        "nowhere to state whether they are per-period or annualised")
    assert params["units"].default == df.SHARPE_UNITS_PER_PERIOD, (
        "the default must restate the statistic's documented basis (%r), not invent a third one"
        % (df.SHARPE_UNITS_PER_PERIOD,))
    assert "periods_per_year" in params, (
        "an ANNUALISED declaration is unusable without its period factor")


def test_apply_kill_rule_forwards_each_basis_and_the_bases_agree():
    """Declared, the two honest bases are the SAME number; that is what makes the declaration safe."""
    from mql5bots.loop import deflator as df

    nuisance = _A1_NUISANCE_ANNUALISED
    per_session_variance = nuisance["trial_sharpe_variance"] / TRADING_DAYS

    reg_pp, results_pp = _failing_registry()
    (ret_pp,) = df.apply_kill_rule(reg_pp, results_pp, nuisance=dict(
        nuisance, trial_sharpe_variance=per_session_variance),
        units=df.SHARPE_UNITS_PER_PERIOD)

    expected_pp = df.deflation_bar(
        n_trials=2.0, trial_sharpe_variance=per_session_variance,
        sample_length=nuisance["sample_length"], skew=nuisance["skew"],
        kurtosis=nuisance["kurtosis"], units=df.SHARPE_UNITS_PER_PERIOD)
    assert ret_pp.deflated_sharpe_bar is not None
    assert ret_pp.deflated_sharpe_bar == pytest.approx(expected_pp, rel=1e-12)

    reg_ann, results_ann = _failing_registry()
    (ret_ann,) = df.apply_kill_rule(reg_ann, results_ann, nuisance=dict(nuisance),
                                    units=df.SHARPE_UNITS_ANNUALISED,
                                    periods_per_year=TRADING_DAYS)
    assert ret_ann.deflated_sharpe_bar is not None
    assert ret_ann.deflated_sharpe_bar == pytest.approx(expected_pp * TRADING_DAYS ** 0.5,
                                                        rel=1e-9), (
        "an ANNUALISED declaration must invert on the per-session scale and EXPRESS the bar by "
        "sqrt(periods_per_year); any other ratio means the basis was not forwarded")


def test_apply_kill_rule_refuses_an_annualised_basis_with_no_period_factor():
    """The declaration must not be a comment: an unnormalisable basis raises rather than passes."""
    from mql5bots.loop import deflator as df

    reg, results = _failing_registry()
    with pytest.raises(ValueError):
        df.apply_kill_rule(reg, results, nuisance=dict(_A1_NUISANCE_ANNUALISED),
                           units=df.SHARPE_UNITS_ANNUALISED)
    with pytest.raises(ValueError):
        df.apply_kill_rule(_failing_registry()[0], _failing_registry()[1],
                           nuisance=dict(_A1_NUISANCE_ANNUALISED), units="per_year")


# --------------------------------------------------- the ONE live caller outside ``src/``
#
# ``out/wave_alpha/measure_a1.py`` is the caller every docstring above names, and it is the site
# that actually shipped the defect: an ANNUALISED Sharpe handed to the statistic with a SESSION
# count. It lives outside ``src/``, so the tree scan does not reach it -- and a wiring contract that
# stops at the package boundary protects everything except the evidence it was built for. This is
# the same detector pointed at that one named file: no widening of the scan's scope, and no second
# copy of the rules.

A1_MEASUREMENT = os.path.join("out", "wave_alpha", "measure_a1.py")


def test_the_a1_measurement_caller_declares_its_basis_too():
    """The live caller outside ``src/`` is held to the same contract as the package's own modules."""
    root = _repo_root()
    path = os.path.join(root, A1_MEASUREMENT)
    assert os.path.isfile(path), (
        "%s is the caller the deflator's contract is written for; it must exist to be judged, and "
        "its absence is a MISSING artifact rather than a passing test" % (A1_MEASUREMENT,))
    with open(path, encoding="utf-8") as handle:
        source = handle.read()
    offenders = scan_source(source, A1_MEASUREMENT)
    assert not offenders, (
        "the A1 gate measurement hands the deflated statistic its inputs without declaring their "
        "basis:\n%s\nit holds the book's own net return series, so the per-period Sharpe and T can "
        "be derived from ONE array -- use deflator.deflated_sharpe_from_series" % _format(offenders))
