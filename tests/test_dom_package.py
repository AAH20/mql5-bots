"""TDD tests for the ``mql5bots.dom`` package: auto-discovery of sibling modules.

Written BEFORE the implementation. The package must find its own siblings by walking
its own ``__path__`` with ``pkgutil`` + ``importlib`` -- never a hand-maintained import
list, which is both a merge conflict every parallel agent has to edit and a
silent-invisibility bug the moment one module is forgotten.

A sibling that fails to import must be RECORDED and skipped, never allowed to kill the
package import: a half-written module in a parallel wave must not take the package down.
"""
from __future__ import annotations

import importlib
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.dirname(_HERE)
for _p in (REPO_ROOT, os.path.join(REPO_ROOT, "src")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

# Hard import on purpose: a missing package must FAIL, not skip. (A skip here would let
# the package silently not exist while the suite still reports green.)
import mql5bots.dom as dom  # noqa: E402


# --------------------------------------------------------------------- import safety

def test_importing_the_package_does_not_raise():
    assert dom is not None


def test_the_public_surface_is_callable():
    assert callable(dom.discovered)
    assert callable(dom.failed)


# --------------------------------------------------------------------- real siblings

def test_discovery_finds_the_required_siblings():
    names = dom.discovered()
    assert "book_model" in names, "book_model not discovered: %r" % (names,)
    assert "imbalance" in names, "imbalance not discovered: %r" % (names,)


def test_discovery_is_not_vacuous():
    names = dom.discovered()
    assert len(names) >= 4, "discovery is vacuous: %r" % (names,)


def test_discovered_names_are_sorted_and_unique():
    names = dom.discovered()
    assert names == sorted(names)
    assert len(names) == len(set(names))


def test_discovered_returns_a_defensive_copy():
    names = dom.discovered()
    names.append("__mutated__")
    assert "__mutated__" not in dom.discovered()


def test_failed_returns_a_mapping():
    assert isinstance(dom.failed(), dict)


# --------------------------------------------------------------------- broken sibling

def _write_temp_package(root):
    """Build a throwaway package on disk: two good siblings and one that explodes."""
    pkg = root / "dom_probe_pkg"
    pkg.mkdir()
    (pkg / "__init__.py").write_text(
        "from mql5bots.dom import discover\n"
        "_discovered, _failed = discover(__name__, __path__)\n"
        "def discovered():\n"
        "    return list(_discovered)\n"
        "def failed():\n"
        "    return dict(_failed)\n",
        encoding="utf-8",
    )
    (pkg / "alpha.py").write_text("VALUE = 1\n", encoding="utf-8")
    (pkg / "beta.py").write_text("VALUE = 2\n", encoding="utf-8")
    (pkg / "broken.py").write_text(
        "raise RuntimeError('deliberately broken sibling')\n", encoding="utf-8")
    return pkg


def _purge(name):
    for mod in list(sys.modules):
        if mod == name or mod.startswith(name + "."):
            del sys.modules[mod]


def test_discovery_tolerates_a_broken_sibling_in_a_temporary_directory(tmp_path):
    _write_temp_package(tmp_path)
    sys.path.insert(0, str(tmp_path))
    _purge("dom_probe_pkg")
    try:
        # Import must NOT raise even though one sibling raises on import.
        probe = importlib.import_module("dom_probe_pkg")
        names = probe.discovered()
        bad = probe.failed()
        assert "alpha" in names and "beta" in names, names
        assert "broken" not in names, names
        assert "broken" in bad, bad
        assert "deliberately broken sibling" in bad["broken"]
    finally:
        sys.path.remove(str(tmp_path))
        _purge("dom_probe_pkg")
