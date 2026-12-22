"""TDD tests for the L6 panel package: auto-discovery of sibling modules.

Written BEFORE the implementation: importing the package must not raise, must find
its siblings without a hand-maintained list, and must survive a sibling that is
deliberately broken (the parallel-agent failure mode).
"""
from __future__ import annotations

import importlib
import os
import pathlib
import sys

import pytest

_HERE = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.dirname(_HERE)
for _p in (REPO_ROOT, os.path.join(REPO_ROOT, "src")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

# A bare import is the first contract: it must not raise. No importorskip, so a
# broken package surfaces as a real failure rather than a silent skip.
import mql5bots.panel as panel


# ------------------------------------------------------------------ import + shape

def test_importing_the_package_does_not_raise():
    assert importlib.import_module("mql5bots.panel") is panel


def test_discovered_and_failed_have_the_documented_shapes():
    assert isinstance(panel.discovered(), list)
    assert isinstance(panel.failed(), dict)
    assert panel.discovered() == sorted(panel.discovered()), "discovery must be ordered"


# ------------------------------------------------------------------ real siblings

def test_discovered_includes_the_known_siblings():
    names = panel.discovered()
    assert "panel_model" in names
    assert "layout" in names


def test_discovery_is_not_vacuous():
    assert len(panel.discovered()) >= 4, "discovery is vacuous"


# ------------------------------------------------------------------ broken sibling

def test_a_broken_sibling_does_not_prevent_discovery_of_the_others(tmp_path):
    """The core tolerance rule, exercised against the package's real source.

    We re-run the *actual* discovery code inside a throwaway package that contains
    one good sibling and one that raises on import; the good one must still be found.
    """
    source = pathlib.Path(panel.__file__).read_text(encoding="utf-8")
    probe = tmp_path / "panel_broken_probe"
    probe.mkdir()
    (probe / "__init__.py").write_text(source, encoding="utf-8")
    (probe / "good_sibling.py").write_text("VALUE = 1\n", encoding="utf-8")
    (probe / "broken_sibling.py").write_text(
        "raise RuntimeError('deliberately broken sibling')\n", encoding="utf-8")

    sys.path.insert(0, str(tmp_path))
    try:
        mod = importlib.import_module("panel_broken_probe")
        assert "good_sibling" in mod.discovered()
        assert "broken_sibling" not in mod.discovered()
        assert "broken_sibling" in mod.failed()
        assert "RuntimeError" in mod.failed()["broken_sibling"]
    finally:
        sys.path.remove(str(tmp_path))
        sys.modules.pop("panel_broken_probe", None)
        sys.modules.pop("panel_broken_probe.good_sibling", None)
        sys.modules.pop("panel_broken_probe.broken_sibling", None)
