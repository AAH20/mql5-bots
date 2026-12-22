"""DOM (depth-of-market) package: order-book models and micro-structure signals.

Sibling modules are AUTO-DISCOVERED rather than listed by hand. A hand-maintained
import list is a file every parallel agent must edit -- a merge conflict on every
wave -- and a silent-invisibility bug the moment someone forgets to add their module.

Discovery walks this package's own ``__path__`` with ``pkgutil.iter_modules`` and
imports each sibling with ``importlib``. A sibling that raises on import is RECORDED
in :func:`failed` and skipped, never allowed to take the package down: while a wave is
in flight a sibling may be half-written, and one broken module must not make every
other DOM module unreachable.
"""
from __future__ import annotations

import importlib
import pkgutil
from typing import Dict, List, Tuple


def discover(package_name, path):
    """Import every sibling module found in *path*.

    Returns ``(sorted_names, failed)`` where ``failed`` maps a sibling's short name to
    ``"<ExceptionType>: <message>"``. Names starting with ``_`` are private and skipped.
    Reusable so a probe package can run the same discovery against its own ``__path__``.
    """
    names = []  # type: List[str]
    failed = {}  # type: Dict[str, str]
    for info in pkgutil.iter_modules(path):
        name = info.name
        if name.startswith("_"):
            continue
        try:
            importlib.import_module("%s.%s" % (package_name, name))
        except Exception as exc:          # noqa: BLE001 - recorded, never hidden
            failed[name] = "%s: %s" % (type(exc).__name__, exc)
            continue
        names.append(name)
    return sorted(names), failed


_DISCOVERED, _FAILED = discover(__name__, __path__)  # type: Tuple[List[str], Dict[str, str]]


def discovered():
    """Names of the sibling modules that imported successfully, sorted."""
    return list(_DISCOVERED)


def failed():
    """Sibling modules that failed to import, and why. Never silently dropped."""
    return dict(_FAILED)


__all__ = ["discover", "discovered", "failed"]
