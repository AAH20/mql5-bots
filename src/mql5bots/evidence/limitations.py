"""Every published number carries its stated boundary."""
from __future__ import annotations
from dataclasses import dataclass
from typing import Dict, List, Sequence

from ..core import ConfigError


@dataclass(frozen=True)
class Limitation:
    code: str
    text: str


STANDARD_LIMITATIONS: Dict[str, Limitation] = {
    "flat_bars": Limitation(
        "flat_bars",
        "close-only series: every bar is flat (open == high == low == close), so "
        "intrabar stop-outs cannot occur and results are optimistic"),
    "no_wire_latency": Limitation(
        "no_wire_latency",
        "software-path measurement only; this is NOT wire, NIC, tick-to-trade or "
        "exchange latency, and a batch duration is not an operation tail"),
    "no_broker_costs": Limitation(
        "no_broker_costs",
        "a declared cost model was applied, not measured broker costs"),
    "single_instrument": Limitation(
        "single_instrument", "one instrument only; no cross-sectional evidence"),
    "no_out_of_sample": Limitation(
        "no_out_of_sample", "no out-of-sample split was applied"),
    "uncontrolled_host": Limitation(
        "uncontrolled_host",
        "host CPU placement and power policy were uncontrolled and the clock "
        "was not calibrated"),
}


def get_limitations(codes: Sequence[str]) -> List[Limitation]:
    out: List[Limitation] = []
    for code in codes:
        if code not in STANDARD_LIMITATIONS:
            raise ConfigError("unknown limitation code: %r (known: %s)"
                              % (code, ", ".join(sorted(STANDARD_LIMITATIONS))))
        out.append(STANDARD_LIMITATIONS[code])
    return out


def describe(codes: Sequence[str]) -> str:
    return "; ".join(l.text for l in get_limitations(codes))
