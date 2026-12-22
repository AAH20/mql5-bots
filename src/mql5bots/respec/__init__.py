"""Re-spec records for the WAVE_FIX wave.

This package holds ONE module per unit (`quote_ladder.py` for F6, and its siblings for F1-F5).
It deliberately imports nothing at package level: `mql5bots.registry.discover()` imports every
sibling package, so a package-level strategy import here would silently widen the fleet registry
and break `tests/test_conformance.py`. Each unit's module is imported explicitly by its own test.
"""
from __future__ import annotations

__all__ = []
