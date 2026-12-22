//+------------------------------------------------------------------+
//|  _TEMPLATE.mq5 — frozen EA skeleton for the mql5-bots fleet      |
//|                                                                  |
//|  Every EA in this fleet is generated from this template. Agents  |
//|  must keep every invariant marker intact; tools/check_mql5.py    |
//|  fails the build when one is missing or when a forbidden pattern |
//|  appears. Do not delete the INVARIANT comments.                  |
//+------------------------------------------------------------------+
#property copyright "Ahmed Hassan"
#property version   "1.00"
#property strict
#property copyright "Apex Growth Systems LLC"
#property link      "https://a2zsoc.com"

// INVARIANT: risk-limits-inputs — hard caps are inputs, never constants in logic.
input double InpMaxRiskPerTrade = 0.01;   // max fraction of equity risked per trade
input double InpMaxDrawdown     = 0.20;   // stop trading beyond this drawdown
input int    InpMaxPositions    = 3;      // max concurrent positions
input double InpMaxLot          = 1.00;   // absolute lot ceiling
input ulong  InpMagic           = 20261011;
input int    InpSlippagePoints  = 20;

// INVARIANT: provenance — cite the book section this EA implements (doc + page).
// See ~/knowledge/mql5-books (query: python3 bin/bookq.py "<term>").
// BOOK-REF: mql5 p1169 6.4 Creating Expert Advisors

//+------------------------------------------------------------------+
//| INVARIANT: no-martingale — recovery/grid/martingale is forbidden.|
//| Sizing is risk-based: lots = equity * risk / (stopDistance * pt) |
//+------------------------------------------------------------------+
double RiskBasedLots(const double equity, const double stopDistancePoints)
  {
   if(stopDistancePoints <= 0.0 || equity <= 0.0)
      return 0.0;                                  // never size on a zero stop
   double lots = (equity * InpMaxRiskPerTrade) / (stopDistancePoints * SymbolInfoDouble(_Symbol, SYMBOL_TRADE_TICK_VALUE));
   double step = SymbolInfoDouble(_Symbol, SYMBOL_VOLUME_STEP);
   double minLot = SymbolInfoDouble(_Symbol, SYMBOL_VOLUME_MIN);
   if(step > 0.0)
      lots = MathFloor(lots / step) * step;
   lots = MathMin(lots, MathMin(InpMaxLot, SymbolInfoDouble(_Symbol, SYMBOL_VOLUME_MAX)));
   return (lots < minLot) ? 0.0 : lots;
  }

// INVARIANT: risk-gate — every entry passes this gate before OrderSend.
bool RiskGateOpen()
  {
   double equity = AccountInfoDouble(ACCOUNT_EQUITY);
   double balance = AccountInfoDouble(ACCOUNT_BALANCE);
   if(balance <= 0.0)
      return false;
   double drawdown = (balance - equity) / balance;
   if(drawdown >= InpMaxDrawdown)
      return false;                                // hard stop, not a warning
   if(PositionsTotal() >= InpMaxPositions)
      return false;
   return true;
  }

// INVARIANT: stop-always — no entry is sent without a non-zero stop loss.
bool SendEntry(const ENUM_ORDER_TYPE type, const double lots, const double price,
               const double stopDistancePoints)
  {
   if(lots <= 0.0 || stopDistancePoints <= 0.0)
      return false;
   double sl = (type == ORDER_TYPE_BUY) ? price - stopDistancePoints * _Point
                                        : price + stopDistancePoints * _Point;
   MqlTradeRequest req; MqlTradeResult res;
   ZeroMemory(req); ZeroMemory(res);
   req.action   = TRADE_ACTION_DEAL;
   req.symbol   = _Symbol;
   req.volume   = lots;
   req.type     = type;
   req.price    = price;
   req.sl       = sl;                              // mandatory
   req.deviation= InpSlippagePoints;
   req.magic    = InpMagic;
   if(!OrderSend(req, res) || res.retcode != TRADE_RETCODE_DONE)
      return false;
   return true;
  }

// INVARIANT: no-fabricated-metrics — never hardcode a latency, win-rate, Sharpe or
// return constant and present it as measured. Report only values computed at runtime.
// Throttled to ONE line per bar. Previously this printed on EVERY tick, producing a
// ~300 MB tester log per EA per year (1,458,339 lines measured for Quote_Ladder). The
// pattern originated in _TEMPLATE.mq5 and was inherited by every EA. A status line is a
// heartbeat, not a tick feed.
datetime g_lastStatsBar = 0;

void ReportRuntimeStats()
  {
   datetime barTime = iTime(_Symbol, PERIOD_CURRENT, 0);
   if(barTime == g_lastStatsBar)
      return;                       // already reported this bar
   g_lastStatsBar = barTime;
   double equity = AccountInfoDouble(ACCOUNT_EQUITY);
   PrintFormat("equity=%.2f positions=%d", equity, PositionsTotal());
  }

int OnInit()
  {
   if(InpMaxRiskPerTrade <= 0.0 || InpMaxRiskPerTrade > 0.05)
      return INIT_PARAMETERS_INCORRECT;
   if(InpMaxDrawdown <= 0.0 || InpMaxDrawdown > 1.0)
      return INIT_PARAMETERS_INCORRECT;
   return INIT_SUCCEEDED;
  }

// INVARIANT: deinit-cleanup — release every handle/object created in OnInit.
void OnDeinit(const int reason)
  {
   PrintFormat("deinit reason=%d", reason);
  }

void OnTick()
  {
   if(!RiskGateOpen())
      return;
   // Strategy logic goes here. Every entry MUST go through SendEntry() so the
   // stop-always invariant holds structurally, not by convention.
   ReportRuntimeStats();
  }
//+------------------------------------------------------------------+
