"""Channel coverage for the ICP attraction map (ILLUSTRATIVE planning arithmetic).

Everything here is derived from what is already declared in ``icp.py``: each ICP's
``channels`` strings and its attraction score. No reach, cost, response rate or sales
figure is invented; a channel's "attraction mass" is the sum of the scores of the ICPS
its raw entries name, and a share above 100 % simply means more than one channel
reaches the same ICP.

Canonical channels (matched by substring on the raw channel strings):
  MQL5 Market search, MQL5 blog / CodeBase, WhatsApp / Facebook (MENA),
  Prop-firm communities, Broker channel, Prop networks, Systematic-trading communities,
  Terminal showcase, Educator referrals, Direct channel.
"""
from __future__ import annotations

from typing import Any, Dict, List, Tuple

from .icp import ICPS, attraction_index

# (substrings that identify the channel, canonical name). Order matters only where one
# raw string could match two rules; none of the declared strings do.
CHANNEL_RULES: Tuple[Tuple[Tuple[str, ...], str], ...] = (
    (("MQL5 Market search", "seller's other products"), "MQL5 Market search"),
    (("CodeBase", "MQL5 blog"), "MQL5 blog / CodeBase"),
    (("WhatsApp", "Facebook"), "WhatsApp / Facebook (MENA)"),
    (("prop-firm community",), "Prop-firm communities"),
    (("broker channel",), "Broker channel"),
    (("prop networks",), "Prop networks"),
    (("systematic-trading communities",), "Systematic-trading communities"),
    (("terminal showcase",), "Terminal showcase"),
    (("educator referrals",), "Educator referrals"),
    (("direct channel",), "Direct channel"),
)


def channel_of(raw: str) -> str:
    """Canonical channel name for one declared ``channels`` string (raises KeyError)."""
    for needles, name in CHANNEL_RULES:
        if any(n.lower() in raw.lower() for n in needles):
            return name
    raise KeyError(raw)


def icp_channels(icp: Dict[str, Any]) -> List[str]:
    """Canonical, de-duplicated channel names for one ICP (declaration order kept)."""
    out: List[str] = []
    for raw in icp["channels"]:
        name = channel_of(raw)
        if name not in out:
            out.append(name)
    return out


def coverage() -> Dict[str, Any]:
    """Per-channel reach over the 8 ICP records, plus the ICP -> channel matrix."""
    scored = []
    for icp in ICPS:
        a = attraction_index(icp)
        scored.append({
            "icp_id": icp["id"], "name": icp["name"], "score": a["score"],
            "tier": a["tier"], "channels": icp_channels(icp),
        })
    total_score = sum(r["score"] for r in scored)
    total_memberships = sum(len(r["channels"]) for r in scored)

    by_channel: Dict[str, List[Dict[str, Any]]] = {}
    for r in scored:
        for ch in r["channels"]:
            by_channel.setdefault(ch, []).append(r)

    rows = []
    for ch, members in by_channel.items():
        mass = sum(m["score"] for m in members)
        rows.append({
            "channel": ch,
            "icps": [m["icp_id"] for m in members],
            "icp_count": len(members),
            "attraction_mass": mass,
            "mass_share": round(mass / total_score, 4),
            "tier_a_icps": [m["icp_id"] for m in members if m["tier"] == "A"],
            "top_icp": max(members, key=lambda m: (m["score"], m["icp_id"]))["icp_id"],
            "unique_to_channel": [m["icp_id"] for m in members
                                  if len(m["channels"]) == 1],
        })
    rows.sort(key=lambda r: (-r["attraction_mass"], -r["icp_count"], r["channel"]))

    matrix = [{
        "icp_id": r["icp_id"], "name": r["name"], "score": r["score"], "tier": r["tier"],
        "channels": r["channels"], "channel_count": len(r["channels"]),
    } for r in scored]
    matrix.sort(key=lambda r: (-r["score"], r["icp_id"]))

    single = [r["icp_id"] for r in scored if len(r["channels"]) == 1]
    return {
        "illustrative": True,
        "rules": [{"needles": list(n), "channel": c} for n, c in CHANNEL_RULES],
        "rows": rows,
        "icp_matrix": matrix,
        "totals": {
            "icps": len(scored),
            "channels": len(rows),
            "memberships": total_memberships,
            "mean_channels_per_icp": round(total_memberships / len(scored), 2),
            "score_total": total_score,
            "single_channel_icps": single,
            "tier_a_icps": [r["icp_id"] for r in scored if r["tier"] == "A"],
            "max_mass_channel": rows[0]["channel"] if rows else None,
            "max_membership_overlap": max(len(r["channels"]) for r in scored),
        },
        "note": ("ILLUSTRATIVE - channel reach is derived from the declared channels on each "
                 "ICP record and the attraction score; no reach, cost or response rate is "
                 "measured. mass_share is relative to the summed ICP scores, so shares sum "
                 "above 100 % where channels overlap."),
    }
