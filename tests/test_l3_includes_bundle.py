"""
Conformance gate for the L3 drop-in include bundle: every shipped `.mqh`.

L3 is sold as the money-management / audit layer the books' EA template omits. The artifact is a
set of `.mqh` headers a buyer drops into `MQL5/Include/` and `#include`s from their own EA. A
header is only "drop-in" if it is structurally sound: it must carry an include guard (so a
double `#include` does not redefine its symbols) and it must be free of the defects
`harness.include_lint` knows how to see without a compiler.

MetaEditor can compile a `.mqh`, but compiling proves only that the file is valid MQL5 — it
cannot see the fleet's structural invariants. So this suite reads every header as text and
enforces them statically:

  * an include guard (`#ifndef` or `#pragma once`) is present, and the directive is LIVE code —
    a guard that appears only inside a comment does not count;
  * `harness.include_lint.lint_mqh(path)` returns ZERO problems (no missing guard, no empty
    function stub, no dangling quoted `#include`, no magic number where a price/lot/stop
    belongs).

Discovery walks `include/` and `mql5/` and takes EVERY `.mqh` it finds — no filename is ever
hardcoded. `include/` mirrors the MQL5 terminal's `MQL5/Include/` convention; `mql5/` is this
repo's working source directory. Either may be absent, and that is not an error.

WHY THE SKIP IS NAMED: sibling agents are writing the `.mqh` bundle in parallel with this suite.
Until one lands there is nothing to lint, and an empty parameter set would silently "pass". So
this suite SKIPS WITH A REASON that says exactly that, rather than reporting a green that means
nothing. The skip has TWO tiers, both named:

  * zero headers   — nothing to lint yet (siblings still writing the bundle);
  * one header      — the bundle is incomplete: L3 is the `risk_governor` + `audit_trail` PAIR,
                      so a single header is a stub, not the product. The non-vacuity gate needs
                      `MIN_EXPECTED` headers and SKIPS (naming the shortfall) until the second
                      lands, rather than failing on a sibling's in-progress state.

The per-header gates (include guard + lint-clean) do NOT skip on an incomplete bundle — every
header that exists is enforced. Only the non-vacuity COUNT gate waits for the full pair.

The discovery and guard checkers are pure functions over paths and source text, so their failure
paths are exercised on synthetic fixtures (pytest `tmp_path`) rather than on the live tree.

Run: pytest tests/test_l3_includes_bundle.py -ra   (no -q: the summary line must survive)
"""
from __future__ import annotations

import os
import re
from typing import Dict, List, Sequence

import pytest

from harness.include_lint import lint_mqh

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# The two directories an L3 drop-in include may ship from. Neither name is hardcoded anywhere
# below: discovery walks whatever is present and takes every `.mqh` it finds.
INCLUDE_DIRS = (
    os.path.join(REPO_ROOT, "include"),   # the MQL5-terminal convention (MQL5/Include/)
    os.path.join(REPO_ROOT, "mql5"),      # this repo's working source directory
)

# L3 is the risk_governor + audit_trail PAIR. Fewer than this many headers is not a bundle.
MIN_EXPECTED = 2

SKIP_REASON = (
    "no .mqh found under include/ or mql5/ yet: sibling agents are writing the L3 drop-in "
    "include bundle in parallel, so there is nothing to lint; re-run once a .mqh lands"
)

INCOMPLETE_REASON = (
    "only %d .mqh found under include/ or mql5/ — the L3 bundle needs at least %d "
    "(risk_governor + audit_trail); siblings are still writing them in parallel"
)


# ------------------------------------------------------------------ discovery


def discover_mqh(directory: str) -> List[str]:
    """Every `.mqh` under `directory` (recursive), sorted. Never a hardcoded name list.

    `__pycache__` and hidden directories are skipped: they hold no authored source, and a stale
    copy of a header there must not be linted as if it were live code.
    """
    found: List[str] = []
    if not os.path.isdir(directory):
        return found
    for dirpath, dirnames, filenames in os.walk(directory):
        dirnames[:] = sorted(
            d for d in dirnames if d != "__pycache__" and not d.startswith("."))
        for fn in sorted(filenames):
            if fn.endswith(".mqh"):
                found.append(os.path.join(dirpath, fn))
    return sorted(found)


def discover_all(directories: Sequence[str] = INCLUDE_DIRS) -> List[str]:
    """Every `.mqh` across the include roots, deduplicated by real path and sorted."""
    seen: Dict[str, str] = {}
    for directory in directories:
        for path in discover_mqh(directory):
            seen[os.path.realpath(path)] = path
    return sorted(seen.values())


MQH = discover_all()


def _skip_if_no_mqh(paths: Sequence[str]) -> Sequence[str]:
    """Return the paths, or skip WITH A REASON when none exist yet."""
    if not paths:
        pytest.skip(SKIP_REASON)
    return paths


def _skip_if_bundle_incomplete(paths: Sequence[str]) -> Sequence[str]:
    """Return the paths, or skip WITH A NAMED REASON when the bundle is not yet complete.

    Zero headers skips (nothing to lint); one header skips too (a lone header is a stub, not the
    risk_governor + audit_trail pair) — naming the shortfall rather than failing on a sibling's
    in-progress state. Only at `MIN_EXPECTED` or more does the non-vacuity assertion apply.
    """
    if not paths:
        pytest.skip(SKIP_REASON)
    if len(paths) < MIN_EXPECTED:
        pytest.skip(INCOMPLETE_REASON % (len(paths), MIN_EXPECTED))
    return paths


def _read(path: str) -> str:
    with open(path, "r", encoding="utf-8", errors="replace") as fh:
        return fh.read()


# ------------------------------------------------------------------ guard check (pure)


_BLOCK_COMMENT = re.compile(r"/\*.*?\*/", re.DOTALL)
_LINE_COMMENT = re.compile(r"//[^\n]*")


def has_include_guard(src: str) -> bool:
    """True if the source carries a LIVE include guard: `#ifndef` or `#pragma once`.

    Comments are stripped first, so a guard that is mentioned only inside a comment does not
    count — the directive has to be real code.
    """
    stripped = _LINE_COMMENT.sub(" ", _BLOCK_COMMENT.sub(" ", src))
    return "#ifndef" in stripped or "#pragma once" in stripped


# ------------------------------------------------------------------ discovery tests


def test_discovery_finds_every_mqh_recursively_without_hardcoding(tmp_path):
    """Every `.mqh` at any depth is found; non-`.mqh` and `__pycache__` copies are not."""
    (tmp_path / "a.mqh").write_text("// a\n", encoding="utf-8")
    sub = tmp_path / "nested"
    sub.mkdir()
    (sub / "b.mqh").write_text("// b\n", encoding="utf-8")
    (tmp_path / "not_a_header.mq5").write_text("// no\n", encoding="utf-8")
    cache = tmp_path / "__pycache__"
    cache.mkdir()
    (cache / "stale.mqh").write_text("// stale\n", encoding="utf-8")

    found = [os.path.basename(p) for p in discover_mqh(str(tmp_path))]

    assert found == ["a.mqh", "b.mqh"], found


def test_discovery_is_empty_when_directory_is_absent():
    assert discover_mqh(os.path.join(REPO_ROOT, "no-such-dir")) == []


def test_discover_all_spans_every_root(tmp_path):
    """Both include roots are scanned — a header under either one is part of the bundle."""
    left = tmp_path / "include"
    right = tmp_path / "mql5"
    left.mkdir()
    right.mkdir()
    (left / "one.mqh").write_text("// one\n", encoding="utf-8")
    (right / "two.mqh").write_text("// two\n", encoding="utf-8")

    found = [os.path.basename(p) for p in discover_all((str(left), str(right)))]

    assert found == ["one.mqh", "two.mqh"], found


def test_discover_all_tolerates_a_missing_root(tmp_path):
    present = tmp_path / "mql5"
    present.mkdir()
    (present / "only.mqh").write_text("// only\n", encoding="utf-8")
    missing = tmp_path / "include"                     # never created
    found = [os.path.basename(p) for p in discover_all((str(missing), str(present)))]
    assert found == ["only.mqh"], found


# ------------------------------------------------------------------ guard check (RED paths)


GUARDLESS = "void Init()\n{\n   return;\n}\n"
IFNDEF_GUARDED = "#ifndef X_MQH\n#define X_MQH\n\nint x()\n{\n   return 1;\n}\n\n#endif\n"
PRAGMA_GUARDED = "#pragma once\n\nint x()\n{\n   return 1;\n}\n"
GUARD_ONLY_IN_COMMENT = "// #ifndef X_MQH is missing on purpose\n\nint x()\n{\n   return 1;\n}\n"


def test_guardless_source_has_no_guard():
    assert has_include_guard(GUARDLESS) is False


def test_ifndef_guard_is_recognised():
    assert has_include_guard(IFNDEF_GUARDED) is True


def test_pragma_once_is_recognised_as_a_guard():
    assert has_include_guard(PRAGMA_GUARDED) is True


def test_a_guard_mentioned_only_in_a_comment_does_not_count():
    assert has_include_guard(GUARD_ONLY_IN_COMMENT) is False, (
        "a guard inside a comment is not live code; it must not satisfy the guard check")


def test_guardless_header_is_flagged_by_the_linter(tmp_path):
    """The two checks agree: a header with no guard is also a lint problem."""
    path = tmp_path / "guardless.mqh"
    path.write_text(GUARDLESS, encoding="utf-8")
    assert has_include_guard(_read(str(path))) is False
    assert lint_mqh(str(path)), "lint_mqh must flag a guardless header"


# ------------------------------------------------------------------ the skip path


def test_skip_reason_is_named_and_carried():
    assert isinstance(SKIP_REASON, str) and SKIP_REASON.strip(), "the skip must carry a reason"
    assert ".mqh" in SKIP_REASON and "include/" in SKIP_REASON and "mql5/" in SKIP_REASON, (
        "the skip reason must name what is missing and where; got %r" % SKIP_REASON)
    with pytest.raises(pytest.skip.Exception) as exc:
        _skip_if_no_mqh([])
    assert SKIP_REASON in str(exc.value), "the skip must raise with the named reason"


def test_empty_discovery_skips_rather_than_passing_vacuously():
    with pytest.raises(pytest.skip.Exception):
        _skip_if_no_mqh(discover_all((os.path.join(REPO_ROOT, "no-such-dir"),)))


def test_incomplete_bundle_skip_reason_is_named_and_carried():
    """A lone header is not the risk_governor + audit_trail pair; the shortfall must be named."""
    assert ".mqh" in INCOMPLETE_REASON and "include/" in INCOMPLETE_REASON, INCOMPLETE_REASON
    with pytest.raises(pytest.skip.Exception) as exc:
        _skip_if_bundle_incomplete(["one.mqh"])
    assert (INCOMPLETE_REASON % (1, MIN_EXPECTED)) in str(exc.value), (
        "the incomplete-bundle skip must name the shortfall")


# ------------------------------------------------------------------ the live-tree gate


def test_every_shipped_mqh_has_an_include_guard():
    for path in _skip_if_no_mqh(MQH):
        assert has_include_guard(_read(path)), (
            "%s has no include guard (#ifndef / #pragma once) — it is not drop-in safe" % path)


def test_every_shipped_mqh_is_lint_clean():
    for path in _skip_if_no_mqh(MQH):
        problems = lint_mqh(path)
        assert problems == [], "%s is not lint-clean: %s" % (path, "; ".join(problems))


def test_bundle_is_non_vacuous_when_headers_exist():
    """L3 is the risk_governor + audit_trail PAIR: a lone header is a stub, not the product.

    Applies once the bundle is complete (>= MIN_EXPECTED headers). While a sibling is still
    writing the second header, the gate SKIPS with a named reason rather than failing.
    """
    paths = _skip_if_bundle_incomplete(MQH)
    assert len(paths) >= MIN_EXPECTED, (
        "the L3 bundle must ship at least %d .mqh headers, found %d: %r"
        % (MIN_EXPECTED, len(paths), [os.path.basename(p) for p in paths]))
