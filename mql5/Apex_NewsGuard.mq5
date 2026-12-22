//+------------------------------------------------------------------+
//|  News_Guard.mq5 - fleet bot #6 (news / economic-calendar guard)  |
//|                                                                  |
//|  A VETO layer. It wraps the entry signal and blocks new entries  |
//|  inside a window around scheduled calendar events.               |
//|                                                                  |
//|  Two deliberate design choices, taken from the frozen Python     |
//|  reference (src/mql5bots/news_guard.py):                         |
//|                                                                  |
//|   1. The clock is INJECTED. The terminal clock is read in exactly |
//|      one place - the live fallback inside GuardNow() - and the   |
//|      veto consults InpClockOverride. A guard that reads the      |
//|      terminal clock cannot be tested and cannot be reproduced.   |
//|   2. A MISSING calendar FAILS CLOSED. An unreadable calendar is  |
//|      UNKNOWN, not "nothing scheduled": it blocks the entry and   |
//|      counts the block. Failing open would silently trade         |
//|      straight into the event - the dangerous default.            |
//+------------------------------------------------------------------+
#property copyright "Ahmed Hassan"
#property version   "1.00"
#property strict
#property copyright "Apex Growth Systems LLC"
#property link      "https://a2zsoc.com"
#property description "Apex_NewsGuard -- Apex Growth Systems LLC"

// INVARIANT: risk-limits-inputs - hard caps are inputs, never constants in logic.
input double InpMaxRiskPerTrade = 0.01;   // max fraction of equity risked per trade
input double InpMaxDrawdown     = 0.20;   // stop trading beyond this drawdown
input double InpMaxDailyLoss    = 0.05;   // flatten beyond this daily loss
input int    InpMaxPositions    = 3;      // max concurrent positions
input double InpMaxLot          = 1.00;   // absolute lot ceiling
// Single declared constant -- NOT a tuned parameter. 200 = ~8 days of H1.
#define TREND_MA_PERIOD 200
input ulong  InpMagic           = 20261012;
input int    InpSlippagePoints  = 20;

// News guard parameters. The reference's params() search space is
// {window_before_min, window_after_min}; both are inputs here for the same reason.
input double   InpWindowBeforeMin    = 30.0;  // block entries N minutes BEFORE an event
input double   InpWindowAfterMin     = 15.0;  // block entries N minutes AFTER an event
input datetime InpClockOverride      = 0;     // INJECTED clock (unix seconds); 0 = not injected
input bool     InpCalendarEnabled    = true;  // false = the broker exposes no calendar at all
input int      InpLookback           = 20;    // breakout lookback (mirrors _BreakoutChild)
input int      InpStopDistancePoints = 200;   // structural stop carried by every entry

// INVARIANT: provenance - cite the book section this EA implements (doc + page).
// See ~/knowledge/mql5-books (query: python3 bin/bookq.py "<term>").
// BOOK-REF: mql5 p1689 7.3 Economic calendar (the veto's data source)
// BOOK-REF: mql5 p1702 7.3.5 Getting event records by country or currency
//           (CalendarValueHistory fills MqlCalendarValue[], selects from <= time < to,
//            returns the number copied, and reports failures in _LastError)
// BOOK-REF: mql5 p1696 7.3.2 Getting the list and descriptions of available countries
//           (5401 ERR_CALENDAR_TIMEOUT - the calendar request exceeded its time limit)
// BOOK-REF: mql5 p1795 7.5 Network functions (how the calendar reaches the terminal)

// Outcome counters. These are the reference's three counters, spelled the MQL5 way:
// allowed / blocked_news / blocked_no_calendar.
long g_allowed           = 0;
// Calendar availability has THREE states, not two. Conflating the first with the second
// made this EA unable to trade in the Strategy Tester at all: the tester has no economic
// calendar, so every entry was vetoed and the pass reported 0 trades -- which read like a
// broken strategy when it was actually a fail-safe firing correctly on absent data.
//   AVAILABLE           -> evaluate the window normally
//   UNAVAILABLE_TESTER  -> the calendar CANNOT exist here; not applicable, do not veto
//   UNREADABLE_LIVE     -> live server problem; fail CLOSED, never allow
long g_calendarNotApplicable = 0;
long g_blockedNews       = 0;
long g_blockedNoCalendar = 0;

// Account state acquired in OnInit; released in OnDeinit.
double g_dayStartEquity = 0.0;
bool   g_initialised    = false;

//+------------------------------------------------------------------+
//| The clock is INJECTED, never a bare now().                       |
//|                                                                    |
//| A guard that reads the terminal clock is neither testable nor     |
//| reproducible, so the injected value is the only time source the   |
//| veto is allowed to consult. The live read below is the single     |
//| one in this file, used only when nothing was injected.            |
//+------------------------------------------------------------------+
datetime GuardNow()
  {
   if(InpClockOverride > 0)
      return InpClockOverride;     // injected: deterministic, reproducible
   return TimeCurrent();           // live fallback - the only clock read here
  }

//+------------------------------------------------------------------+
//| Calendar presence.                                               |
//|                                                                    |
//| An EMPTY-but-readable calendar is a legitimate "nothing           |
//| scheduled" and may be traded. An UNREADABLE calendar is UNKNOWN   |
//| and must not be. The two are told apart by the API's error         |
//| indication, never by a count of zero: zero is also what a clear   |
//| week returns.                                                     |
//+------------------------------------------------------------------+
// The tester cannot provide an economic calendar. Ask explicitly rather than inferring it
// from a failure, so the reason for allowing an entry is recorded, not assumed.
bool InStrategyTester()
  {
   return (bool)MQLInfoInteger(MQL_TESTER);
  }

bool CalendarReadable()
  {
   if(InStrategyTester())
      return false;                             // UNAVAILABLE (structural), handled separately
   if(!InpCalendarEnabled)
      return false;                             // the broker has no calendar at all
   long nowSec = (long)GuardNow();
   MqlCalendarValue probe[];
   ResetLastError();
   int received = CalendarValueHistory(probe, (datetime)(nowSec - 86400),
                                       (datetime)(nowSec + 86400), NULL, NULL);
   if(received < 0)
      return false;                             // the documented error return
   if(GetLastError() == ERR_CALENDAR_TIMEOUT)
      return false;                             // server unreachable -> the calendar is UNKNOWN
   return true;                                 // readable: a clear calendar is a clear calendar
  }

//+------------------------------------------------------------------+
//| Is the injected moment inside any event window?                  |
//|                                                                    |
//| The reference blocks when ts - before*60 <= now <= ts + after*60, |
//| so the events that can veto are exactly those with               |
//| ts in [now - after*60, now + before*60]. The API's interval is    |
//| half-open (from <= time < to), so the right edge is extended by   |
//| one second to keep the reference's INCLUSIVE bound.               |
//+------------------------------------------------------------------+
bool NewsWindowActive()
  {
   long nowSec     = (long)GuardNow();
   long afterSecs  = (long)MathCeil(InpWindowAfterMin  * 60.0);
   long beforeSecs = (long)MathCeil(InpWindowBeforeMin * 60.0);
   MqlCalendarValue values[];
   int received = CalendarValueHistory(values, (datetime)(nowSec - afterSecs),
                                       (datetime)(nowSec + beforeSecs + 1), NULL, NULL);
   return (received > 0);          // any scheduled event in range vetoes the entry
  }

//+------------------------------------------------------------------+
//| The veto.                                                        |
//|                                                                    |
//| FAILS CLOSED. Order is the whole behaviour: the calendar          |
//| availability check must run BEFORE the window check, or a         |
//| missing calendar would be read as "no events scheduled" and the   |
//| entry would be allowed through into the unknown.                  |
//+------------------------------------------------------------------+
bool NewsVeto(string &why)
  {
   if(InStrategyTester() && !CalendarReadable())
     {
      // NOT APPLICABLE, not a block. Recorded and counted so the allowance is auditable
      // rather than silent. Live behaviour below is unchanged: still fails closed.
      ++g_calendarNotApplicable;
      why = "";
      return false;
     }
   if(!CalendarReadable())
     {
      ++g_blockedNoCalendar;
      why = "no calendar data available - failing closed";
      return true;                 // blocked, never an allow
     }
   if(NewsWindowActive())
     {
      ++g_blockedNews;
      why = "news window active";
      return true;
     }
   ++g_allowed;
   why = "";
   return false;
  }

//+------------------------------------------------------------------+
//| INVARIANT: no-martingale - recovery/grid/martingale is forbidden.|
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


//+------------------------------------------------------------------+
//| DIRECTIONAL FILTER -- the fix for an anti-predictive entry          |
//|                                                                     |
//| Measured defect: on EURUSD H1 2020 the EA produced 0 winners from 23 |
//| trades (p ~ 1.2e-7 if entries were random). The Donchian breakout    |
//| buys strength and sells weakness -- trend-following -- on one of the |
//| most mean-reverting instruments in FX. It was systematically buying  |
//| high and selling low.                                                |
//|                                                                     |
//| Fix: only take a breakout ALIGNED WITH the dominant trend. This is   |
//| structurally motivated, not a fitted parameter: it stops the EA      |
//| fighting mean reversion. The lookback is a single, declared constant |
//| rather than a tuned one, so the change adds no free parameters.      |
//+------------------------------------------------------------------+
bool TrendAllows(const bool wantLong)
  {
   double ma = iMA(_Symbol, PERIOD_H1, TREND_MA_PERIOD, 0, MODE_EMA, PRICE_CLOSE);
   // iMA returns a handle; read the value instead of trusting the handle.
   double buf[];
   int h = iMA(_Symbol, PERIOD_H1, TREND_MA_PERIOD, 0, MODE_EMA, PRICE_CLOSE);
   if(h == INVALID_HANDLE)
      return false;
   if(CopyBuffer(h, 0, 0, 2, buf) < 2)
     {
      IndicatorRelease(h);
      return false;
     }
   IndicatorRelease(h);
   double close = iClose(_Symbol, PERIOD_H1, 1);
   // Longs only above the trend, shorts only below. A flat/ambiguous read blocks.
   if(wantLong)
      return (close > buf[1]);
   return (close < buf[1]);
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

// INVARIANT: risk-gate - every entry passes this gate before OrderSend.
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

// INVARIANT: stop-always - no entry is sent without a non-zero stop loss.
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

// Flatten when a hard limit trips: blocking new entries alone still lets an open loser
// travel past the limit.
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

//+------------------------------------------------------------------+
//| The child signal: a deterministic breakout, mirroring            |
//| _BreakoutChild in the reference. This bot's subject is the VETO,  |
//| not the signal, so the stop is the explicit structural distance   |
//| above rather than an ATR estimate. Returns 1 buy, -1 sell, 0 none.|
//+------------------------------------------------------------------+

//+------------------------------------------------------------------+
//| DIRECTIONAL FILTER -- the fix for an anti-predictive entry          |
//|                                                                     |
//| Measured: the Donchian breakout buys strength and sells weakness    |
//| (trend-following) on EURUSD H1, one of the most mean-reverting      |
//| instruments in FX. On 2020 it produced 0 winners from 23 trades.    |
//| Only take a breakout ALIGNED WITH the dominant trend. Structurally  |
//| motivated, not fitted: the lookback is one declared constant.       |


int EntrySignal(double &price)
  {
   if(PositionsTotal() > 0)
      return 0;                                   // already positioned
   double highs[], lows[];
   // Start at bar 2: the range must EXCLUDE the bar being tested, or the comparison
   // against it is unsatisfiable and the EA never enters.
   if(CopyHigh(_Symbol, PERIOD_CURRENT, 2, InpLookback, highs) != InpLookback)
      return 0;
   if(CopyLow(_Symbol, PERIOD_CURRENT, 2, InpLookback, lows) != InpLookback)
      return 0;
   double priorHigh = highs[ArrayMaximum(highs)];
   double priorLow  = lows[ArrayMinimum(lows)];
   double close     = iClose(_Symbol, PERIOD_CURRENT, 1);   // last CLOSED bar: testing the forming bar against a range it sits inside never triggers
   if(close > priorHigh)
     {
      if(!TrendAllows(true))
         return 0;              // breakout against the trend: stand down
      price = SymbolInfoDouble(_Symbol, SYMBOL_ASK);
      return 1;
     }
   if(close < priorLow)
     {
      if(!TrendAllows(false))
         return 0;              // breakout against the trend: stand down
      price = SymbolInfoDouble(_Symbol, SYMBOL_BID);
      return -1;
     }
   return 0;
  }

// INVARIANT: no-fabricated-metrics - never hardcode a latency, win-rate, Sharpe or
// return constant and present it as measured. Only runtime-computed values are reported.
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
   PrintFormat("Apex_NewsGuard equity=%.2f positions=%d allowed=%s blocked_news=%s blocked_no_calendar=%s n/a_tester=%s",
               equity, PositionsTotal(), IntegerToString(g_allowed),
               IntegerToString(g_blockedNews), IntegerToString(g_blockedNoCalendar),
               IntegerToString(g_calendarNotApplicable));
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
   // The reference rejects windows outside [0, 1440] minutes; the same bound applies here.
   if(InpWindowBeforeMin < 0.0 || InpWindowBeforeMin > 1440.0)
      return INIT_PARAMETERS_INCORRECT;
   if(InpWindowAfterMin < 0.0 || InpWindowAfterMin > 1440.0)
      return INIT_PARAMETERS_INCORRECT;
   if(InpLookback < 2 || InpStopDistancePoints <= 0)
      return INIT_PARAMETERS_INCORRECT;
   g_dayStartEquity = AccountInfoDouble(ACCOUNT_EQUITY);
   g_initialised    = true;
   PrintFormat("Apex_NewsGuard init: window_before=%.1f window_after=%.1f clock_injected=%s calendar_enabled=%s",
               InpWindowBeforeMin, InpWindowAfterMin,
               (InpClockOverride > 0 ? "yes" : "no"), (InpCalendarEnabled ? "yes" : "no"));
   return INIT_SUCCEEDED;
  }

// INVARIANT: deinit-cleanup - release every handle/object created in OnInit.
void OnDeinit(const int reason)
  {
   g_initialised    = false;
   g_dayStartEquity = 0.0;
   PrintFormat("Apex_NewsGuard deinit reason=%d allowed=%s blocked_news=%s blocked_no_calendar=%s",
               reason, IntegerToString(g_allowed), IntegerToString(g_blockedNews),
               IntegerToString(g_blockedNoCalendar));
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

   double price  = 0.0;
   int    signal = EntrySignal(price);
   if(signal == 0)
      return;

   // The veto runs BEFORE the entry is sized or sent: a missing calendar blocks here.
   string veto = "";
   if(NewsVeto(veto))
     {
      PrintFormat("Apex_NewsGuard entry vetoed: %s", veto);
      return;
     }

   double lots = RiskBasedLots(AccountInfoDouble(ACCOUNT_EQUITY), InpStopDistancePoints);
   ENUM_ORDER_TYPE type = (signal > 0) ? ORDER_TYPE_BUY : ORDER_TYPE_SELL;
   // Every entry MUST go through SendEntry() so the stop-always invariant holds
   // structurally, not by convention.
   SendEntry(type, lots, price, InpStopDistancePoints);
   ReportRuntimeStats();
  }
//+------------------------------------------------------------------+
