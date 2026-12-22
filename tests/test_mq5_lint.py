"""
TDD contract for harness/mq5_lint.py — the compiler-free static linter.

The fleet's conformance gate (tools/check_mql5.py) runs against a real MetaEditor
under Wine. That gate is the source of truth, but it is slow, external and cannot run
on a fixture. This linter re-encodes the SAME invariants as cheap, hermetic, stdlib-only
static checks so a violation is caught at author time, on any machine, without a compiler.

Each rule below gets its own fixture, plus the mirror case proving the rule is not
simply "flag everything of that shape". The final test is the non-vacuity guard: a
linter that scans zero files passes every fixture test while proving nothing.

Run: pytest tests/test_mq5_lint.py -ra      (no -q: the summary line must survive)
"""
from __future__ import annotations

import os

from harness.mq5_lint import lint_mq5, lint_tree

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MQL5_DIR = os.path.join(REPO, "mql5")


def _write(tmp_path, name, text):
    p = tmp_path / name
    p.write_text(text)
    return p


# --- fixtures -------------------------------------------------------------
# A conformant EA: all three handlers, an entry routed through a wrapper that sets a
# stop, no unbounded loop, no long Sleep, no hardcoded lot/stop/price constant.
CLEAN_EA = """#property strict

input double InpMaxLot = 1.00;

double RiskBasedLots(const double equity, const double stopDistancePoints)
  {
   double lots = (equity * 0.01) / stopDistancePoints;
   return lots;
  }

bool SendEntry(const double price, const double stopDistancePoints)
  {
   double sl = price - stopDistancePoints * _Point;
   MqlTradeRequest req; MqlTradeResult res;
   req.action = TRADE_ACTION_DEAL;
   req.type   = ORDER_TYPE_BUY;
   req.price  = price;
   req.sl     = sl;
   if(!OrderSend(req, res))
      return false;
   return true;
  }

int OnInit() { return INIT_SUCCEEDED; }
void OnDeinit(const int reason) { PrintFormat("deinit %d", reason); }
void OnTick() { SendEntry(Ask, 100.0); }
"""

MISSING_HANDLER_EA = """#property strict

void OnTick()
  {
   Print("tick");
  }
"""

ENTRY_NO_STOP_EA = """#property strict

int OnInit() { return INIT_SUCCEEDED; }
void OnDeinit(const int reason) {}

void OnTick()
  {
   MqlTradeRequest req; MqlTradeResult res;
   req.action = TRADE_ACTION_DEAL;
   req.type   = ORDER_TYPE_BUY;
   OrderSend(req, res);
  }
"""

WHILE_TRUE_NO_BREAK_EA = """#property strict

int OnInit() { return INIT_SUCCEEDED; }
void OnDeinit(const int reason) {}

void OnTick()
  {
   while(true)
     {
      DoWork();
     }
  }
"""

WHILE_TRUE_WITH_BREAK_EA = """#property strict

int OnInit() { return INIT_SUCCEEDED; }
void OnDeinit(const int reason) {}

void OnTick()
  {
   while(true)
     {
      if(Done())
         break;
      DoWork();
     }
  }
"""

FOR_EVER_NO_BREAK_EA = """#property strict

int OnInit() { return INIT_SUCCEEDED; }
void OnDeinit(const int reason) {}

void OnTick()
  {
   for(;;)
     {
      DoWork();
     }
  }
"""

FOR_EVER_WITH_BREAK_EA = """#property strict

int OnInit() { return INIT_SUCCEEDED; }
void OnDeinit(const int reason) {}

void OnTick()
  {
   for(;;)
     {
      if(Done())
         break;
      DoWork();
     }
  }
"""

LONG_SLEEP_EA = """#property strict

int OnInit() { return INIT_SUCCEEDED; }
void OnDeinit(const int reason) {}

void OnTick()
  {
   Sleep(5000);
  }
"""

SHORT_SLEEP_EA = """#property strict

int OnInit() { return INIT_SUCCEEDED; }
void OnDeinit(const int reason) {}

void OnTick()
  {
   Sleep(250);
  }
"""

MAGIC_LOT_EA = """#property strict

int OnInit() { return INIT_SUCCEEDED; }
void OnDeinit(const int reason) {}

void OnTick()
  {
   double maxLot = 5.0;
   DoWork(maxLot);
  }
"""

MAGIC_STOP_EA = """#property strict

int OnInit() { return INIT_SUCCEEDED; }
void OnDeinit(const int reason) {}

void OnTick()
  {
   double stopDistancePoints = 250;
   DoWork(stopDistancePoints);
  }
"""

MAGIC_PRICE_EA = """#property strict

int OnInit() { return INIT_SUCCEEDED; }
void OnDeinit(const int reason) {}

void OnTick()
  {
   double entryPrice = 1.2345;
   DoWork(entryPrice);
  }
"""

INPUT_LOT_EA = """#property strict

input double InpMaxLot = 5.0;

int OnInit() { return INIT_SUCCEEDED; }
void OnDeinit(const int reason) {}
void OnTick() {}
"""

# A close/reduce path: it targets an existing ticket, so it is NOT an entry and needs no stop.
CLOSE_ONLY_EA = """#property strict

int OnInit() { return INIT_SUCCEEDED; }
void OnDeinit(const int reason) {}

void FlattenAll()
  {
   for(int i = PositionsTotal() - 1; i >= 0; --i)
     {
      ulong ticket = PositionGetTicket(i);
      MqlTradeRequest req; MqlTradeResult res;
      ZeroMemory(req); ZeroMemory(res);
      req.action   = TRADE_ACTION_DEAL;
      req.position = ticket;
      req.type     = ORDER_TYPE_SELL;
      OrderSend(req, res);
     }
  }

void OnTick() { FlattenAll(); }
"""

# A zero initialisation is not a magic number.
ZERO_PRICE_INIT_EA = """#property strict

int OnInit() { return INIT_SUCCEEDED; }
void OnDeinit(const int reason) {}

void OnTick()
  {
   double price = 0.0;
   DoWork(price);
  }
"""


# --- rule 1: missing handlers --------------------------------------------
def test_missing_handlers_are_flagged(tmp_path):
    p = _write(tmp_path, "NoHandlers.mq5", MISSING_HANDLER_EA)
    problems = lint_mq5(str(p))
    joined = " ".join(problems)
    assert "OnInit" in joined, "a missing OnInit must be reported: %r" % problems
    assert "OnDeinit" in joined, "a missing OnDeinit must be reported: %r" % problems
    assert len(problems) == 2, "only OnInit and OnDeinit are absent: %r" % problems


def test_all_handlers_present_is_not_flagged(tmp_path):
    p = _write(tmp_path, "Clean.mq5", CLEAN_EA)
    assert lint_mq5(str(p)) == []


# --- rule 2: entry without a stop in the same function --------------------
def test_entry_without_a_stop_is_flagged(tmp_path):
    p = _write(tmp_path, "NakedEntry.mq5", ENTRY_NO_STOP_EA)
    problems = lint_mq5(str(p))
    assert problems, "an OrderSend entry with no sl assignment must be flagged"
    assert any("stop" in m.lower() for m in problems), problems


def test_entry_with_a_stop_is_not_flagged(tmp_path):
    p = _write(tmp_path, "Stopped.mq5", CLEAN_EA)
    assert lint_mq5(str(p)) == []


def test_a_close_that_targets_a_ticket_is_not_an_entry(tmp_path):
    """FlattenAll() sets req.position, so it closes — it needs no stop and must not flag."""
    p = _write(tmp_path, "Flatten.mq5", CLOSE_ONLY_EA)
    assert lint_mq5(str(p)) == []


# --- rule 3: unbounded loop -----------------------------------------------
def test_while_true_without_a_break_is_flagged(tmp_path):
    p = _write(tmp_path, "Spin.mq5", WHILE_TRUE_NO_BREAK_EA)
    problems = lint_mq5(str(p))
    assert len(problems) == 1, problems
    assert "break" in problems[0].lower()


def test_while_true_with_a_break_is_not_flagged(tmp_path):
    p = _write(tmp_path, "Bounded.mq5", WHILE_TRUE_WITH_BREAK_EA)
    assert lint_mq5(str(p)) == []


def test_for_ever_without_a_break_is_flagged(tmp_path):
    p = _write(tmp_path, "ForEver.mq5", FOR_EVER_NO_BREAK_EA)
    problems = lint_mq5(str(p))
    assert len(problems) == 1, problems
    assert "break" in problems[0].lower()


def test_for_ever_with_a_break_is_not_flagged(tmp_path):
    p = _write(tmp_path, "ForBounded.mq5", FOR_EVER_WITH_BREAK_EA)
    assert lint_mq5(str(p)) == []


# --- rule 4: long Sleep ---------------------------------------------------
def test_sleep_over_a_second_is_flagged(tmp_path):
    p = _write(tmp_path, "Slow.mq5", LONG_SLEEP_EA)
    problems = lint_mq5(str(p))
    assert len(problems) == 1, problems
    assert "Sleep" in problems[0]


def test_sleep_at_or_below_a_second_is_not_flagged(tmp_path):
    p = _write(tmp_path, "Fast.mq5", SHORT_SLEEP_EA)
    assert lint_mq5(str(p)) == []


# --- rule 5: hardcoded lot/stop/price -------------------------------------
def test_hardcoded_lot_is_flagged(tmp_path):
    p = _write(tmp_path, "MagicLot.mq5", MAGIC_LOT_EA)
    problems = lint_mq5(str(p))
    assert len(problems) == 1, problems


def test_hardcoded_stop_is_flagged(tmp_path):
    p = _write(tmp_path, "MagicStop.mq5", MAGIC_STOP_EA)
    problems = lint_mq5(str(p))
    assert len(problems) == 1, problems


def test_hardcoded_price_is_flagged(tmp_path):
    p = _write(tmp_path, "MagicPrice.mq5", MAGIC_PRICE_EA)
    problems = lint_mq5(str(p))
    assert len(problems) == 1, problems


def test_an_input_declaration_is_not_a_hardcoded_magic_number(tmp_path):
    """InpMaxLot = 5.0 as an `input` is the CORRECT place for a cap, not a violation."""
    p = _write(tmp_path, "Inputs.mq5", INPUT_LOT_EA)
    assert lint_mq5(str(p)) == []


def test_a_zero_price_initialisation_is_not_a_magic_number(tmp_path):
    """`double price = 0.0;` pre-fills an out-parameter; zero is not a magic number."""
    p = _write(tmp_path, "ZeroInit.mq5", ZERO_PRICE_INIT_EA)
    assert lint_mq5(str(p)) == []


# --- reporting shape ------------------------------------------------------
def test_problems_are_prefixed_with_path_and_line(tmp_path):
    p = _write(tmp_path, "Naked.mq5", ENTRY_NO_STOP_EA)
    problems = lint_mq5(str(p))
    assert problems
    for prob in problems:
        assert prob.startswith(str(p) + ":"), prob
        line = int(prob[len(str(p)) + 1:].split(":")[0])
        assert line >= 1, prob


# --- tree scanning --------------------------------------------------------
def test_template_file_is_excluded_from_the_tree(tmp_path):
    _write(tmp_path, "_TEMPLATE.mq5", MISSING_HANDLER_EA)
    _write(tmp_path, "Good_EA.mq5", CLEAN_EA)
    report = lint_tree(str(tmp_path))
    scanned = [os.path.basename(p) for p in report["scanned"]]
    assert scanned == ["Good_EA.mq5"], "the underscore template must be skipped: %r" % scanned
    assert report["problems"] == [], report["problems"]


def test_tree_recurses_into_subdirectories(tmp_path):
    sub = tmp_path / "nested"
    sub.mkdir()
    (sub / "Deep_EA.mq5").write_text(ENTRY_NO_STOP_EA)
    report = lint_tree(str(tmp_path))
    assert any(p.endswith("Deep_EA.mq5") for p in report["scanned"]), report["scanned"]
    assert report["problems"], "a violation in a subdirectory must still be reported"


def test_real_mql5_tree_scans_at_least_five_files():
    """Non-vacuity: the linter must actually open the fleet, not silently scan nothing."""
    report = lint_tree(MQL5_DIR)
    assert len(report["scanned"]) >= 5, (
        "only %d .mq5 file(s) scanned — the linter is vacuous" % len(report["scanned"]))
    for path in report["scanned"]:
        assert path.endswith(".mq5")
        assert not os.path.basename(path).startswith("_")
