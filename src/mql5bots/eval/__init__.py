"""L4 evaluation package: metrics, overfitting diagnostics, reporting and gates.

Siblings are AUTO-DISCOVERED: a hand-maintained import list is a merge conflict every
parallel agent must edit, and a silent-invisibility bug the moment one is forgotten.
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
    return list(_DISCOVERED)


def failed():
    return dict(_FAILED)
