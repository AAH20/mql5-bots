"""mql5bots — the bot fleet. A bare `import mql5bots` populates the registry."""
from __future__ import annotations

from . import registry
from .core import (AccountState, Bar, BookRef, BotError, BotStrategy, ConfigError,
                   Decision, Position, RiskBreach, RiskLimits, Tick, UnsupportedSymbol,
                   position_size)

# Import side-effect: discovery walks this package and imports every sibling, so a new
# strategy module registers itself with no edit here. tests/test_conformance.py asserts the
# registry is non-empty after a bare package import — the defect class where every
# per-module test passes while the package-level registry stays empty.
registry.discover()

__all__ = [
    "AccountState", "Bar", "BookRef", "BotError", "BotStrategy", "ConfigError",
    "Decision", "Position", "RiskBreach", "RiskLimits", "Tick", "UnsupportedSymbol",
    "position_size", "registry",
]
