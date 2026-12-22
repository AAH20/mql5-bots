"""The pre-registration must be unpickable after the fact.

A forward test is only worth one trial if the hypothesis was frozen BEFORE the data arrived. These
tests make that structural: the frozen vector is hashed into the record, so editing the parameters
after seeing a forward result breaks the suite rather than quietly improving the story.

They also check the registration describes a hypothesis the CODE can actually run — a frozen
vector naming an input the EA does not declare would be a plan, not a pre-registration.
"""
import json
import os

import pytest

from tools.preregister import PARAMS, param_hash

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RECORD = os.path.join(ROOT, "out", "wave_params", "PREREG_session_break.json")
EA = os.path.join(ROOT, "mql5", "Apex_SessionBreak.mq5")
PRESET = os.path.join(ROOT, "mql5", "Apex_SessionBreak_WAVE_PARAMS.set")
R6 = os.path.join(ROOT, "out", "wave_params", "R6_candidate_gate.json")

needs_record = pytest.mark.skipif(not os.path.exists(RECORD), reason="PREREG record not written")


def _load(p):
    with open(p) as fh:
        return json.load(fh)


def _read(p):
    # a bare open(...).read() leaks a handle and pytest reports it as an unraisable warning
    with open(p) as fh:
        return fh.read()


@needs_record
def test_the_frozen_vector_hashes_to_the_recorded_hash():
    # THE PIN: edit PARAMS after a forward result and this fails
    assert _load(RECORD)["param_hash_sha256"] == param_hash(PARAMS)


@needs_record
def test_the_frozen_vector_is_the_measured_candidate():
    if not os.path.exists(R6):
        pytest.skip("R6 not present")
    cand = _load(R6)["candidate"]["params"]
    mapping = {
        "InpOpenHour": "open_hour",
        "InpSessionHours": "session_hours",
        "InpRangeBars": "range_bars",
        "InpAtrMult": "atr_mult",
        "InpHoldBars": "hold_bars",
        "InpMirroredTarget": "mirrored_target",
    }
    for ea_name, sweep_name in mapping.items():
        assert PARAMS[ea_name] == cand[sweep_name], ea_name


def test_editing_a_parameter_changes_the_hash():
    # the pin has teeth only if the digest moves
    tweaked = dict(PARAMS)
    tweaked["InpAtrMult"] = PARAMS["InpAtrMult"] + 1.0
    assert param_hash(tweaked) != param_hash(PARAMS)


def test_every_frozen_input_is_declared_by_the_ea():
    src = _read(EA)
    for name in PARAMS:
        assert ("input " in src and name in src), "EA does not declare %s" % name


def test_the_preset_carries_the_frozen_values():
    text = _read(PRESET)
    for name, value in PARAMS.items():
        want = "false" if value is False else ("true" if value is True else str(value))
        assert ("%s=%s" % (name, want)) in text, "preset missing %s=%s" % (name, want)


@needs_record
def test_the_registration_declares_one_trial_and_its_own_weaknesses():
    rec = _load(RECORD)
    assert rec["declared_trials_at_registration"] == 1
    assert rec["selection_cost_disclosed"]["cells_searched"] == 4785
    # a registration that hides its own cost is not a registration
    weaknesses = " ".join(rec["known_weaknesses_stated_at_registration"]).lower()
    assert "no historical window is uncontaminated" in weaknesses
    assert "fails" in weaknesses


@needs_record
def test_the_registration_points_at_code_that_compiles():
    rec = _load(RECORD)
    assert rec["artifacts"]["ea_compiles"] == "0 errors, 0 warnings"
    assert rec["code_consistency"]["frozen_inputs_missing_from_ea"] == []
    assert rec["code_consistency"]["frozen_inputs_missing_from_preset"] == []


@needs_record
def test_the_shipped_defaults_are_not_the_candidate():
    """The EA's OWN defaults must remain the measured loser; the preset is loaded explicitly.

    Checked as VALUES, not as prose: the shipped default of each frozen input is read off the
    declaration and must differ from the frozen vector wherever the sweep changed it.
    """
    import re
    src = _read(EA)
    defaults = {}
    for m in re.finditer(r"input\s+\w+\s+(\w+)\s*=\s*([^;]+);", src):
        defaults[m.group(1)] = m.group(2).strip()
    changed = [k for k, v in PARAMS.items()
               if k in defaults and defaults[k] != ("false" if v is False else str(v))]
    assert changed, "the candidate equals the shipped defaults: nothing was changed"
    # and the record must SAY that the shipped defaults are unchanged
    assert "unchanged" in _load(RECORD)["shipped_defaults_unchanged"].lower()
