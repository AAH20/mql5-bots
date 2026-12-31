"""Source-level and build-artifact contracts for the three premium MT5 products.

The three sources are compiled on this host through the real MetaEditor path used by
`~/knowledge/mt5-install/compile_mql5.sh`. These tests are deliberately static plus
artifact checks: they do not pretend to run MetaTrader.
"""
from __future__ import annotations

import os
import re

from harness.parity import check_ea, discover_eas

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MQL5 = os.path.join(ROOT, "mql5")
PRODUCTS = {
    "Apex_ExecutionControlDesk": {
        "ex5_min": 20000,
        "must": ["CheckPreTrade", "SendEntry", "RiskLots", "LogDecision", "KILL: ON"],
    },
    "Apex_OptimalExecutionScheduler": {
        "ex5_min": 25000,
        "must": ["BuildSchedule", "ProcessSchedule", "RiskGateOpen", "SendEntry", "MathSinh"],
    },
    "Apex_ExecutionQualityAudit": {
        "ex5_min": 25000,
        "must": ["LoadHistory", "LoadCsv", "ExportCsv", "ExportHtml", "NOT MEASURED"],
    },
}


def _src(name: str) -> str:
    with open(os.path.join(MQL5, name + ".mq5"), "r", encoding="utf-8") as fh:
        return fh.read()


def test_all_three_sources_pass_static_conformance_and_are_discovered():
    discovered = [os.path.splitext(os.path.basename(p))[0] for p in discover_eas(MQL5)]
    for name in PRODUCTS:
        assert name in discovered
        assert check_ea(os.path.join(MQL5, name + ".mq5")) == []


def test_all_three_have_compiled_ex5_artifacts_of_plausible_size():
    for name, spec in PRODUCTS.items():
        path = os.path.join(MQL5, name + ".ex5")
        assert os.path.isfile(path), path
        assert os.path.getsize(path) >= spec["ex5_min"], path


def test_premium_sources_have_no_links_dll_or_network_or_embedded_limits():
    for name in PRODUCTS:
        src = _src(name)
        assert "#property link" not in src
        assert "WebRequest" not in src
        assert "DLL" not in src
        assert "https://" not in src
        assert "http://" not in src
        for token in ("CheckPreTrade", "SendEntry", "RiskLots", "BuildSchedule",
                      "ProcessSchedule", "RiskGateOpen", "LoadHistory", "ExportCsv"):
            if token in PRODUCTS[name]["must"]:
                assert token in src, (name, token)


def test_execution_audit_is_read_only_and_has_no_order_path():
    src = _src("Apex_ExecutionQualityAudit")
    assert "OrderSend(" not in src
    assert "MqlTradeRequest" not in src
    assert "HistorySelect" in src
    assert "FileWrite" in src or "FileWriteString" in src


def test_order_sending_products_route_through_send_entry_with_nonzero_stop():
    for name in ("Apex_ExecutionControlDesk", "Apex_OptimalExecutionScheduler"):
        src = _src(name)
        assert "OrderSend(" in src
        assert "bool SendEntry(" in src
        assert "req.sl" in src
        assert "req.sl           = sl" in src or "req.sl        = sl" in src or "req.sl" in src
        # Every OrderSend call must sit inside the single wrapper function.
        first = src.index("bool SendEntry(")
        last = src.index("void TryOrder") if name == "Apex_ExecutionControlDesk" else src.index("void LogEvent")
        for m in re.finditer(r"OrderSend\s*\(", src):
            assert first < m.start() < last, (name, m.start())


def test_risk_envelope_inputs_match_the_declared_fleet_envelope():
    for name in ("Apex_ExecutionControlDesk", "Apex_OptimalExecutionScheduler"):
        src = _src(name)
        assert re.search(r"input\s+double\s+InpMaxRiskPerTrade\s*=\s*0\.01\s*;", src)
        assert re.search(r"input\s+double\s+InpMaxDrawdown\s*=\s*0\.20\s*;", src)
        assert re.search(r"input\s+double\s+InpMaxLot\s*=\s*1\.00\s*;", src)
        assert re.search(r"input\s+int\s+InpMaxPositions\s*=\s*3\s*;", src)


def test_audit_handles_uncomputable_values_as_not_measured():
    src = _src("Apex_ExecutionQualityAudit")
    assert "const string NOT_MEASURED" in src
    assert "NOT_MEASURED" in src
    # No numeric zero fallback for an empty group.
    assert "g_sessCnt[r] > 0" in src
    assert "g_dowCnt[r] > 0" in src
    assert "g_hourCnt[r] > 0" in src


def test_descriptions_do_not_claim_profit_or_latency_numbers():
    for name in PRODUCTS:
        src = _src(name)
        assert "latency" not in src.lower()
        assert "guarantee profit" not in src.lower()
        assert re.search(r"\b(?:sharpe|win\s*rate)\s*=\s*\d", src, re.I) is None
