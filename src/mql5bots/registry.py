"""
Strategy registry with auto-discovery.

WHY AUTO-DISCOVERY: an explicit `from . import a, b, c` list is a file every parallel agent
must edit — a merge conflict, and a silent-invisibility bug the moment one forgets. Discovery
walks this package and imports every sibling, so a new strategy registers itself. Paired with
tests/test_conformance.py, which pins the expected registry, a module cannot be added
invisibly either.
"""
from __future__ import annotations

import importlib
import os
import pkgutil
from typing import Dict, List, Type

from .core import BotStrategy, ConfigError

_REGISTRY: Dict[str, Type] = {}
_PKG_DIR = os.path.dirname(os.path.abspath(__file__))
_PKG_NAME = __name__.rpartition(".")[0]      # 'mql5bots.registry' -> 'mql5bots'


def register(cls: Type) -> Type:
    """Class decorator: add a strategy to the fleet registry."""
    name = getattr(cls, "name", None)
    if not name:
        raise ConfigError("strategy %r has no .name" % (cls,))
    if name in _REGISTRY and _REGISTRY[name] is not cls:
        raise ConfigError("duplicate strategy name %r" % (name,))
    _REGISTRY[name] = cls
    return cls


def discover() -> List[str]:
    """Import every sibling module so each registers itself. Idempotent."""
    for info in pkgutil.iter_modules([_PKG_DIR]):
        if info.name.startswith("_") or info.name in ("core", "registry"):
            continue
        importlib.import_module("%s.%s" % (_PKG_NAME, info.name))
    return sorted(_REGISTRY)


def all_strategies() -> Dict[str, Type]:
    discover()
    return dict(_REGISTRY)


def get(name: str) -> Type:
    discover()
    if name not in _REGISTRY:
        raise ConfigError("unknown strategy %r (have: %s)"
                          % (name, ", ".join(sorted(_REGISTRY)) or "none"))
    return _REGISTRY[name]


def clear() -> None:
    """Test helper only."""
    _REGISTRY.clear()
