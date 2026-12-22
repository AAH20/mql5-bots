"""L6 panel package: presentation models and layout for the bot fleet.

Sibling modules are AUTO-DISCOVERED rather than listed by hand: a hand-maintained
import list is a file every parallel agent must edit, which is both a merge conflict
and a silent-invisibility bug the moment someone forgets to add their module.

A sibling that fails to import is RECORDED (see :func:`failed`) and skipped, never
allowed to abort discovery of the others: with many agents landing modules in
parallel, one half-written file must not blank the whole package.
"""
from __future__ import annotations

import importlib
import pkgutil

_FAILED: dict = {}


def _discover():
    names = []
    for info in pkgutil.iter_modules(__path__):
        if info.name.startswith("_") or info.name == "registry":
            continue
        try:
            importlib.import_module("%s.%s" % (__name__, info.name))
            names.append(info.name)
        except Exception as exc:          # noqa: BLE001 - recorded, never hidden
            _FAILED[info.name] = "%s: %s" % (type(exc).__name__, exc)
    return sorted(names)


_DISCOVERED = _discover()


def discovered():
    """Names of the sibling modules that imported successfully, sorted."""
    return list(_DISCOVERED)


def failed():
    """Sibling modules that failed to import, and why. Never silently dropped."""
    return dict(_FAILED)
