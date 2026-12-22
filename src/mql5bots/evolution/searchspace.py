"""Declared parameter search space for strategy evolution.

A search space is a *declaration*: every gene an evolution is allowed to touch is
named here, with the closed interval it may range over and the kind of value it is.
Nothing samples from an undeclared name, so a reported best-parameter set can always
be checked back against the space that produced it.

Sampling is driven ENTIRELY by a caller-supplied ``random.Random`` instance, never the
global ``random`` module: two runs seeded identically reproduce byte-for-byte, and
concurrent evolution runs cannot perturb one another's draws.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Dict, List, Sequence

from ..core import ConfigError

PARAM_KINDS = ("float", "int")


@dataclass(frozen=True)
class Param:
    """One declared gene: a closed interval ``[low, high]`` and a value kind."""
    name: str
    low: float
    high: float
    kind: str = "float"

    def validate(self) -> "Param":
        if self.kind not in PARAM_KINDS:
            raise ConfigError("param %r has unknown kind %r; expected one of %s"
                              % (self.name, self.kind, ", ".join(PARAM_KINDS)))
        if not self.low < self.high:
            raise ConfigError("param %r has an empty interval: low=%r >= high=%r"
                              % (self.name, self.low, self.high))
        return self

    def draw(self, rng) -> object:
        """Draw one value from a PASSED ``random.Random`` instance."""
        if self.kind == "int":
            lo = int(math.ceil(self.low))
            hi = int(math.floor(self.high))
            if lo > hi:
                raise ConfigError("param %r declares no integer in [%r, %r]"
                                  % (self.name, self.low, self.high))
            return rng.randint(lo, hi)
        return rng.uniform(self.low, self.high)

    def clamp(self, value: float) -> object:
        """Bring ``value`` into ``[low, high]`` (as an int for integer params)."""
        if value < self.low:
            value = self.low
        elif value > self.high:
            value = self.high
        return int(value) if self.kind == "int" else float(value)


class SearchSpace:
    """An ordered collection of :class:`Param` declarations."""

    def __init__(self, params: Sequence[Param]) -> None:
        self.params: List[Param] = list(params)

    def validate(self) -> "SearchSpace":
        if not self.params:
            raise ConfigError("a search space must declare at least one parameter")
        for param in self.params:
            param.validate()
        return self

    def sample(self, rng, n: int) -> List[Dict[str, object]]:
        """Return ``n`` deterministic parameter dicts drawn from ``rng``."""
        self.validate()
        return [{p.name: p.draw(rng) for p in self.params} for _ in range(n)]

    def clip(self, params: Dict[str, object]) -> Dict[str, object]:
        """Clamp each declared name in ``params`` into range; leave others untouched."""
        self.validate()
        by_name = {p.name: p for p in self.params}
        return {name: (by_name[name].clamp(value) if name in by_name else value)
                for name, value in params.items()}
