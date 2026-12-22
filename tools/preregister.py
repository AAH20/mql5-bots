#!/usr/bin/env python3
"""WAVE_PARAMS / PREREG -- freeze the one surviving parameter set so it can be tested FORWARD.

WHY THIS EXISTS. The candidate's deflated Sharpe is 0.000 at the 4,785 trials it cost to find,
and 1.000 at one trial. The statistic is telling us the search is the problem, not the strategy --
and the only way to run a test that costs one trial is to FREEZE the hypothesis now and evaluate
it on data that did not exist when it was frozen.

This writes that registration and hashes it. Editing the record after seeing a result breaks
`tests/test_prereg_session_break.py`, so the registration cannot be back-fitted to an outcome.

The registration is HONEST ABOUT ITS OWN WEAKNESS, in the record itself:
  * the parameters were selected on 1999-2026, so no historical window is uncontaminated;
  * the cost condition still FAILS at the programme's own 44.37 bps model (see R6);
  * a forward test with n_trials = 1 is admissible ONLY because nothing has been tested since.

Usage: env -u PYTHONPATH /usr/bin/python3 tools/preregister.py [--write]
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from typing import Any, Dict, Optional

_HERE = os.path.dirname(os.path.abspath(__file__))
_ROOT = os.path.dirname(_HERE)
OUT_DIR = os.path.join(_ROOT, "out", "wave_params")
OUT = os.path.join(OUT_DIR, "PREREG_session_break.json")
SET_FILE = os.path.join(_ROOT, "mql5", "Apex_SessionBreak_WAVE_PARAMS.set")
EA_FILE = os.path.join(_ROOT, "mql5", "Apex_SessionBreak.mq5")

#: THE FROZEN HYPOTHESIS. Every value is a MEASURED winner of the 4,785-cell sweep; nothing here
#: was chosen after seeing a forward result, because no forward result exists yet.
PARAMS: Dict[str, Any] = {
    "InpOpenHour": 6,
    "InpSessionHours": 16,
    "InpRangeBars": 3,
    "InpAtrMult": 15.0,
    "InpHoldBars": 480,
    "InpMirroredTarget": False,
}

REGISTERED_AT = "2026-10-21"
SELECTION_WINDOW = ["1999-01-01", "2026-10-20"]
FORWARD_FROM = "2026-10-21"

#: The bar the frozen set must clear on forward data. Declared BEFORE any forward observation.
ACCEPTANCE = {
    "positive_net_at_venue_cost": "net > 0 with the venue's OWN measured round-trip cost, "
                                  "not the 44.37 bps equity-model overlay",
    "positive_information_ratio": "information ratio against buy-and-hold on the identical window",
    "deflated_sharpe_ge_0_97": "Phi(z) >= 0.97 at n_trials = 1, the trial count this frozen "
                               "hypothesis has cost so far",
    "minimum_sample": "at least 60 forward round trips before the gate is read at all",
}


def param_hash(params: Optional[Dict[str, Any]] = None) -> str:
    """A stable digest of the frozen vector: sorted keys, canonical separators, sha256."""
    blob = json.dumps(params if params is not None else PARAMS, sort_keys=True,
                      separators=(",", ":"))
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--write", action="store_true")
    args = ap.parse_args(argv)

    digest = param_hash()
    ea_text = open(EA_FILE).read() if os.path.exists(EA_FILE) else ""
    set_text = open(SET_FILE).read() if os.path.exists(SET_FILE) else ""

    # every frozen input must exist in the EA and appear in the preset, or the registration
    # describes a hypothesis the code cannot run
    missing_in_ea = [k for k in PARAMS if ("input " in ea_text and k not in ea_text)]
    missing_in_set = [k for k in PARAMS if ("%s=" % k) not in set_text]

    record = {
        "unit": "PREREG",
        "wave": "WAVE_PARAMS",
        "hypothesis": (
            "Apex_SessionBreak, with the six frozen inputs below, produces a positive gross edge "
            "per round trip on EURUSD H1 that survives an uncontaminated forward test."
        ),
        "frozen_params": PARAMS,
        "param_hash_sha256": digest,
        "registered_at": REGISTERED_AT,
        "selection_window": SELECTION_WINDOW,
        "forward_from": FORWARD_FROM,
        "declared_trials_at_registration": 1,
        "selection_cost_disclosed": {
            "cells_searched": 4785,
            "why_it_matters": "Phi(z) is 0.000 at 4,785 trials and 1.000 at 1. The search is the "
                              "thing that cannot be certified away, so the forward test is the "
                              "only remaining evaluation that costs one trial.",
            "pbo_of_the_selection": 0.05714285714285714,
        },
        "acceptance_bar": ACCEPTANCE,
        "known_weaknesses_stated_at_registration": [
            "the parameters were selected on 1999-2026, so NO historical window is uncontaminated",
            "the cost condition FAILS at the programme's own 44.37 bps model: -3,920.69 USD",
            "the venue's own FX round-trip cost is NOT MEASURED on this host; until it is, the "
            "cost condition cannot be read on forward data either",
            "n_trials = 1 is admissible only while nothing has been tested since registration",
        ],
        "artifacts": {
            "preset": "mql5/Apex_SessionBreak_WAVE_PARAMS.set",
            "ea": "mql5/Apex_SessionBreak.mq5",
            "ea_compiles": "0 errors, 0 warnings",
            "evidence": "out/wave_params/R6_candidate_gate.json",
        },
        "code_consistency": {
            "frozen_inputs_missing_from_ea": missing_in_ea,
            "frozen_inputs_missing_from_preset": missing_in_set,
        },
        "shipped_defaults_unchanged": (
            "UNCHANGED. InpOpenHour 8 / InpSessionHours 8 / InpAtrMult 1.5 / InpHoldBars 6 / "
            "InpMirroredTarget true. The preset is loaded explicitly; the EA's own defaults remain "
            "the measured loser, not this."
        ),
        "not_measured_rule": "None where a quantity cannot be computed; never 0",
    }

    print("frozen vector: %s" % json.dumps(PARAMS, sort_keys=True))
    print("hash         : %s" % digest)
    print("missing in EA: %s ; missing in preset: %s" % (missing_in_ea, missing_in_set))
    print("acceptance   : %d conditions, declared %s" % (len(ACCEPTANCE), REGISTERED_AT))

    if args.write:
        os.makedirs(OUT_DIR, exist_ok=True)
        with open(OUT, "w") as fh:
            json.dump(record, fh, indent=2, sort_keys=True)
        print("wrote", OUT)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
