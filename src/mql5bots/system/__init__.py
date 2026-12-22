"""mql5bots.system — the System A orchestration layer (the governance chassis).

This package holds the layer that turns the fleet's COMPONENTS (strategies, the hard risk
gate, risk-based sizing, the tamper-evident audit chain) into ONE runnable SYSTEM. It is
NOT a strategy package: nothing here is registered in the strategy registry, and nothing
here makes a performance claim.

Keep this module import-light: ``mql5bots.registry.discover()`` imports every sibling
module of the ``mql5bots`` package (including this subpackage), so an import-time side
effect here runs on a bare ``import mql5bots``.
"""
from __future__ import annotations
