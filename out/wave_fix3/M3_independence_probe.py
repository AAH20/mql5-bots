"""Pytest plugin: make harness.feature_separation._auc BOOM if anything calls it.

If K3's two failing tests still fail with their own assertion messages while this plugin is
active, they never call the module M3 changed — so M3 cannot be their cause.
"""
import harness.feature_separation as fs


def _boom(*a, **kw):
    raise AssertionError("M3 PROBE: _auc was CALLED")


fs._auc = _boom
fs._auc_pairwise = _boom
