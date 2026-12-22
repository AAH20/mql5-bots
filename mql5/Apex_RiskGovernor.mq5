//+------------------------------------------------------------------+
//|  Risk_Governor.mq5 — fleet bot #2                                |
//|                                                                  |
//|  The risk overlay every other bot runs behind. Blocks entries on |
//|  drawdown / daily-loss / position-count, CLOSES an open position |
//|  when a hard limit trips, and sizes every entry by risk.         |
//+------------------------------------------------------------------+
#property copyright "Ahmed Hassan"
#property version   "1.00"
#property strict
#property copyright "Apex Growth Systems LLC"
#property link      "https://a2zsoc.com"
#property description "Apex_RiskGovernor -- Apex Growth Systems LLC"
//+------------------------------------------------------------------+
//| GOVERNANCE LAYER -- NOT A STRATEGY.                              |
//|                                                                    |
//| OnTick() deliberately contains no entry logic: it enforces the     |
//| risk gate (drawdown / daily-loss / position-count), flattens on a  |
//| breach, and reports runtime state. That is the product.           |
//|                                                                    |
//| It therefore makes ZERO trades by construction, and a backtest     |
//| showing 0 trades is the CORRECT result -- not a failure, and not   |
//| a performance of 0.00%. Do not list it in a strategy category.     |
//+------------------------------------------------------------------+

// INVARIANT: risk-limits-inputs — hard caps are inputs, never constants in logic.
input double InpMaxRiskPerTrade = 0.01;   // max fraction of equity risked per trade
input double InpMaxDrawdown     = 0.20;   // stop trading beyond this drawdown
input double InpMaxDailyLoss    = 0.05;   // flatten beyond this daily loss
input int    InpMaxPositions    = 3;      // max concurrent positions
input double InpMaxLot          = 1.00;   // absolute lot ceiling
input ulong  InpMagic           = 20261011;
input int    InpSlippagePoints  = 20;

// INVARIANT: provenance — cite the book section this EA implements (doc + page).
// See ~/knowledge/mql5-books (query: python3 bin/bookq.py "<term>").
// BOOK-REF: mql5 p1169 6.4 Creating Expert Advisors (risk gate + sizing pattern)
// BOOK-REF: mql5 p1155 6.3 Trading account information (equity/balance inputs)

double g_dayStartEquity = 0.0;

//+------------------------------------------------------------------+
//| INVARIANT: no-martingale — recovery/grid/martingale is forbidden.|
//| Sizing is risk-first: lots = equity * risk / (stopDistance * pt) |
//+------------------------------------------------------------------+
//+------------------------------------------------------------------+
//| MARGIN CAP -- the defect this closes                                |
//|                                                                     |
//| RiskBasedLots() sized purely from the risk budget (stop distance)   |
//| and never from the margin the account can actually fund. At 1:1     |
//| leverage margin equals full notional, so a risk-sized EURUSD       |
//| position asked for ~$47,442 of margin on a $10,000 account:         |
//|                                                                     |
//|   calculated account state: Equity 10000.00, Margin: 47442.33,      |
//|                             FreeMargin: -37442.33                   |
//|   not enough money [market sell 0.43 EURUSD sl: 1.10562]            |
//|                                                                     |
//| Every entry was refused, on every bar, for a whole year -> 0 trades |
//| and a flat equity curve. Five EAs shared this exact defect.         |
//|                                                                     |
//| OrderCalcMargin is the broker's own answer for the current leverage, |
//| contract size and symbol rules, so this is correct at 1:1 AND at    |
//| 1:100 without hardcoding either.                                    |
//+------------------------------------------------------------------+
double MarginCapLots(const double equity)
  {
   double freeMargin = AccountInfoDouble(ACCOUNT_MARGIN_FREE);
   if(freeMargin <= 0.0)
      freeMargin = equity;                 // no free-margin reading: fall back to equity
   if(freeMargin <= 0.0)
      return 0.0;
   double price = SymbolInfoDouble(_Symbol, SYMBOL_ASK);
   if(price <= 0.0)
      return 0.0;
   // Spend at most 90% of free margin: commission, swap and a gap at fill must not
   // tip a correctly-sized order over the line.
   double budget = freeMargin * 0.90;
   double marginPerLot = 0.0;
   if(!OrderCalcMargin(ORDER_TYPE_BUY, _Symbol, 1.0, price, marginPerLot))
      return 0.0;
   if(marginPerLot <= 0.0)
      return 0.0;
   double cap = budget / marginPerLot;
   double step = SymbolInfoDouble(_Symbol, SYMBOL_VOLUME_STEP);
   if(step > 0.0)
      cap = MathFloor(cap / step) * step;
   return cap;
  }

double RiskBasedLots(const double equity, const double stopDistancePoints)
  {
   if(stopDistancePoints <= 0.0 || equity <= 0.0)
      return 0.0;                                  // never size on a zero stop
   double tickValue = SymbolInfoDouble(_Symbol, SYMBOL_TRADE_TICK_VALUE);
   if(tickValue <= 0.0)
      return 0.0;
   double lots = (equity * InpMaxRiskPerTrade) / (stopDistancePoints * tickValue);
   double step = SymbolInfoDouble(_Symbol, SYMBOL_VOLUME_STEP);
   if(step > 0.0)
      lots = MathFloor(lots / step) * step;
   double minLot = SymbolInfoDouble(_Symbol, SYMBOL_VOLUME_MIN);
   lots = MathMin(lots, MarginCapLots(equity));   // never ask for unfundable size
   lots = MathMin(lots, MathMin(InpMaxLot, SymbolInfoDouble(_Symbol, SYMBOL_VOLUME_MAX)));
   return (lots < minLot) ? 0.0 : lots;
  }

// INVARIANT: risk-gate — every entry passes this gate before OrderSend.
bool RiskGateOpen(string &why)
  {
   double equity  = AccountInfoDouble(ACCOUNT_EQUITY);
   double balance = AccountInfoDouble(ACCOUNT_BALANCE);
   if(balance <= 0.0)
     {
      why = "no balance";
      return false;
     }
   double drawdown = (balance - equity) / balance;
   if(drawdown >= InpMaxDrawdown)
     {
      why = StringFormat("drawdown %.3f breached %.3f", drawdown, InpMaxDrawdown);
      return false;
     }
   if(g_dayStartEquity > 0.0)
     {
      double dailyLoss = (g_dayStartEquity - equity) / g_dayStartEquity;
      if(dailyLoss >= InpMaxDailyLoss)
        {
         why = StringFormat("daily loss %.3f breached %.3f", dailyLoss, InpMaxDailyLoss);
         return false;
        }
     }
   if(PositionsTotal() >= InpMaxPositions)
     {
      why = "position limit reached";
      return false;
     }
   why = "";
   return true;
  }

// EXECUTION CONTRACT -- fill-mode: the request must advertise a filling mode the symbol ACCEPTS.
// A request built with ZeroMemory() carries type_filling = 0 = ORDER_FILLING_FOK. On a symbol
// that does not advertise FOK the server refuses EVERY entry with retcode 10030
// (TRADE_RETCODE_INVALID_FILL) and the book stays empty with no visible cause.
// MEASURED on the sibling EA Apex_QuoteLadder, US500,D1 2024-2025 (Model=1, 1:1, $10,000):
// 963,809 x "SendEntry rejected retcode=10030" and a final balance of 10,000.00.
// The symbol's own advertised modes are the only correct source: FOK if offered, else IOC,
// else RETURN. The mode is read from the symbol the request NAMES, so a close on another
// instrument is never filled by the chart symbol's rules.
ENUM_ORDER_TYPE_FILLING SupportedFillingMode(const string symbol)
  {
   uint modes = (uint)SymbolInfoInteger(symbol, SYMBOL_FILLING_MODE);
   if((modes & SYMBOL_FILLING_FOK) != 0)
      return ORDER_FILLING_FOK;
   if((modes & SYMBOL_FILLING_IOC) != 0)
      return ORDER_FILLING_IOC;
   return ORDER_FILLING_RETURN;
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
   req.action    = TRADE_ACTION_DEAL;
   req.symbol    = _Symbol;
   req.volume    = lots;
   req.type      = type;
   req.price     = price;
   req.sl        = sl;                             // mandatory
   req.deviation = InpSlippagePoints;
   req.magic     = InpMagic;
   req.type_filling = SupportedFillingMode(req.symbol);   // fill-mode contract: never ask for FOK blindly
   if(!OrderSend(req, res) || res.retcode != TRADE_RETCODE_DONE)
     {
      PrintFormat("SendEntry rejected retcode=%d", res.retcode);
      return false;
     }
   return true;
  }

// Flatten everything when a hard limit trips. Blocking entries alone still lets an
// open loser travel past the limit.
void FlattenAll(const string reason)
  {
   for(int i = PositionsTotal() - 1; i >= 0; --i)
     {
      ulong ticket = PositionGetTicket(i);
      if(ticket == 0)
         continue;
      MqlTradeRequest req; MqlTradeResult res;
      ZeroMemory(req); ZeroMemory(res);
      req.action   = TRADE_ACTION_DEAL;
      req.position = ticket;
      req.symbol   = PositionGetString(POSITION_SYMBOL);
      req.volume   = PositionGetDouble(POSITION_VOLUME);
      req.type     = (PositionGetInteger(POSITION_TYPE) == POSITION_TYPE_BUY)
                     ? ORDER_TYPE_SELL : ORDER_TYPE_BUY;
      req.price    = (req.type == ORDER_TYPE_BUY)
                     ? SymbolInfoDouble(req.symbol, SYMBOL_ASK)
                     : SymbolInfoDouble(req.symbol, SYMBOL_BID);
      req.deviation = InpSlippagePoints;
      req.magic     = InpMagic;
      req.type_filling = SupportedFillingMode(req.symbol);   // fill-mode contract: never ask for FOK blindly
      if(!OrderSend(req, res))
         PrintFormat("flatten failed ticket=%I64u reason=%s", ticket, reason);
     }
  }

// INVARIANT: no-fabricated-metrics — never hardcode a latency, win-rate, Sharpe or
// return constant and present it as measured. Report only runtime-computed values.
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
   if(InpMaxDailyLoss <= 0.0 || InpMaxDailyLoss > 1.0)
      return INIT_PARAMETERS_INCORRECT;
   if(InpMaxPositions < 1)
      return INIT_PARAMETERS_INCORRECT;
   g_dayStartEquity = AccountInfoDouble(ACCOUNT_EQUITY);
   return INIT_SUCCEEDED;
  }

// INVARIANT: deinit-cleanup — release every handle/object created in OnInit.
void OnDeinit(const int reason)
  {
   PrintFormat("deinit reason=%d", reason);
  }

void OnTick()
  {
   string why = "";
   if(!RiskGateOpen(why))
     {
      // A tripped hard limit flattens; a full position count does not.
      if(StringFind(why, "breached") >= 0 && PositionsTotal() > 0)
         FlattenAll(why);
      return;
     }
   // Signal logic goes here. Every entry MUST go through SendEntry() so the
   // stop-always invariant holds structurally, not by convention.
   ReportRuntimeStats();
  }
//+------------------------------------------------------------------+
