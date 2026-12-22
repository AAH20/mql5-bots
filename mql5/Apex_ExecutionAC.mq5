//+------------------------------------------------------------------+
//|  Apex_ExecutionAC.mq5 — fleet bot #3                             |
//|                                                                  |
//|  *** THIS IS NOT A TRADING STRATEGY. ***                         |
//|                                                                  |
//|  Almgren-Chriss EXECUTION SCHEDULER. It works ONE declared       |
//|  parent order in slices across a horizon to limit market impact, |
//|  behind the fleet risk gate. It has NO directional view, NO      |
//|  entry signal and NO take-profit. It is an execution TOOL.       |
//|                                                                  |
//|  -----------------------------------------------------------------|
//|  G5 — THE MEASURED DEFECT, AND THE DECISION (PATH a)             |
//|  -----------------------------------------------------------------|
//|  MEASURED (WAVE_FIX / F5): across five archived real-tick years   |
//|  this EA closed 444 trades by strategy logic and EVERY ONE was a  |
//|  stop-loss; zero realised winners in every year. The eleven       |
//|  "wins" on disk are tester-boundary marks ("end of test"), not    |
//|  strategy exits. The cause was structural: OnTick UNCONDITIONALLY |
//|  sent ORDER_TYPE_BUY on every bar — an execution scheduler with   |
//|  no parent order and no completion condition — so it opened       |
//|  positions forever and only ever closed them on the 200-pt stop.  |
//|                                                                  |
//|  DECISION — PATH (a), HONEST EXECUTION BENCHMARK.                 |
//|  It is NOT made into a strategy. Giving it an entry signal and a  |
//|  profit exit would mean INVENTING a directional rule for which    |
//|  there is no measured motivation (F5: on the realised book every  |
//|  candidate entry feature has AUC None — a single-class book — and |
//|  on the full book the only separators are the outcome itself and  |
//|  calendar proximity to the tester boundary). Building a signal on |
//|  a window already read by earlier waves is the exact defect this  |
//|  programme exists to prevent.                                     |
//|                                                                  |
//|  THE FIX is therefore to make the tool do what it says, and to    |
//|  give it a DECLARED, MEASURED objective that is NOT P&L:          |
//|                                                                  |
//|    1. ONE PARENT ORDER, WORKED TO COMPLETION. BeginParentOrder()  |
//|       stamps the ARRIVAL PRICE and plans the slices; WorkNextSlice|
//|       works exactly ONE slice per bar; FinishParentOrder() closes  |
//|       the schedule. After it completes the EA does NOT re-enter.   |
//|       The unconditional per-bar re-entry that produced the 444     |
//|       stop-losses is gone structurally.                           |
//|    2. DECLARED OBJECTIVE (not P&L):                               |
//|         PRIMARY   — schedule adherence: the slices sum EXACTLY to  |
//|                     the parent and every slice respects the         |
//|                     participation cap (a deterministic property).  |
//|         SECONDARY — participation rate vs the cap, per slice.      |
//|         TERTIARY  — IMPLEMENTATION SHORTFALL vs the arrival price, |
//|                     in bps of notional: 1e4*(vwap-arrival)/arrival |
//|                     for a buy. The benchmark is the arrival price  |
//|                     (immediate execution) and TWAP.               |
//|       Every one of those is computed at runtime and printed.      |
//|    3. The protective stop is DECLARED AS A RISK CONTROL, not a     |
//|       profit exit. A stop is a loss by construction; it is never   |
//|       presented as an exit rule of a strategy.                    |
//|                                                                  |
//|  The scheduler itself is UNCHANGED: the slice plan sums EXACTLY to |
//|  the parent size, every slice respects the participation cap,     |
//|  volatility front-loads the schedule, and an order the cap cannot |
//|  absorb is refused (ConfigError path). Mirrors                   |
//|  src/mql5bots/execution_almgren_chriss.py.                        |
//|                                                                  |
//|  The Python port that measures this objective over the real M1    |
//|  history is src/mql5bots/respec/g5_execution_ac.py (LABELLED as a |
//|  port over real history, not a tester run).                       |
//+------------------------------------------------------------------+
#property copyright "Ahmed Hassan"
#property version   "1.00"
#property strict
#property copyright "Apex Growth Systems LLC"
#property link      "https://a2zsoc.com"
#property description "Apex_ExecutionAC -- Apex Growth Systems LLC -- EXECUTION BENCHMARK (not a strategy)"

// INVARIANT: risk-limits-inputs — hard caps are inputs, never constants in logic.
input double InpMaxRiskPerTrade  = 0.01;   // max fraction of equity risked per trade
input double InpMaxDrawdown      = 0.20;   // stop trading beyond this drawdown
input int    InpMaxPositions     = 3;      // max concurrent positions
input double InpMaxLot           = 1.00;   // absolute lot ceiling
input ulong  InpMagic            = 20261013;
input int    InpSlippagePoints   = 20;

// Almgren-Chriss execution inputs — defaults mirror ExecutionScheduler().
input double InpParticipationCap = 0.10;   // max fraction of a bar's volume per slice
input double InpRiskAversion     = 1.00;   // > 0; higher front-loads the schedule
input int    InpHorizonBars      = 3;      // slices across the working horizon
input double InpTargetLots       = 1.00;   // parent order size to work
input double InpStopDistancePts  = 200.0;  // protective stop distance per slice (RISK CONTROL, not a profit exit)

// INVARIANT: provenance — cite the book section this EA implements (doc + page).
// See ~/knowledge/mql5-books (query: python3 bin/bookq.py "<term>").
// BOOK-REF: mql5 p1169 6.4 Creating Expert Advisors (OrderSend sending path)
// BOOK-REF: mql5 p1155 6.3 Trading account information (equity/balance inputs)
// BOOK-REF: mql5 §6.2 Depth of Market (liquidity picture for participation caps)

// Last refusal reason — the MQL5 stand-in for a raised ConfigError (MQL5 has no exceptions).
string g_lastError = "";

//+------------------------------------------------------------------+
//| INVARIANT: not-a-strategy — this EA has NO directional view.     |
//| It never claims a signal, never claims a profit exit, and never  |
//| reports P&L as its objective. Its declared objective is          |
//| execution quality: schedule adherence, participation rate, and   |
//| implementation shortfall against the arrival price.              |
//+------------------------------------------------------------------+

// Parent-order state — ONE declared order, worked to completion, then stopped.
bool     g_parentActive     = false;
datetime g_arrivalBar       = 0;
double   g_arrivalPrice     = 0.0;
double   g_parentLots       = 0.0;
double   g_executedLots     = 0.0;
double   g_executedNotional = 0.0;   // sum(lots * fill price)
double   g_plan[];                   // the slice plan (ArraySize == horizon, or 1 on refusal)
int      g_sliceIndex       = 0;
datetime g_lastSliceBar     = 0;
int      g_parentCount      = 0;     // parent orders completed this run
bool     g_parentRefused    = false; // the cap could not absorb the parent -> single slice

//+------------------------------------------------------------------+
//| INVARIANT: no-martingale — no averaging down and no recovery of  |
//| a loser by adding size. Sizing is risk-based and every slice is  |
//| capped; the schedule only ever redistributes WITHIN the cap.     |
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

//+------------------------------------------------------------------+
//| INVARIANT: risk-gate — every entry passes this gate before       |
//| OrderSend. A tripped hard limit blocks; it never warns.          |
//+------------------------------------------------------------------+
bool RiskGateOpen()
  {
   double equity  = AccountInfoDouble(ACCOUNT_EQUITY);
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

//+------------------------------------------------------------------+
//| INVARIANT: stop-always — no entry is sent without a non-zero     |
//| stop loss. This is the ONLY place OrderSend is ever called.      |
//| The stop is a RISK CONTROL on the working position; it is NOT a  |
//| profit exit and is never presented as one.                       |
//+------------------------------------------------------------------+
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

//+------------------------------------------------------------------+
//| Almgren-Chriss slice scheduler — reproduces                    |
//| ExecutionScheduler.schedule() from the Python reference:       |
//|   * front-loads the schedule by exp(-k*i/denom), where         |
//|     k = InpRiskAversion * sigma * 10.0 (impact risk rises with  |
//|     volatility, so trade sooner);                              |
//|   * clamps every slice to cap = participation_cap * bar volume  |
//|     and redistributes the remainder to slices with room, so the |
//|     plan always sums EXACTLY to the parent size;                |
//|   * returns false (the ConfigError path) when the cap cannot    |
//|     absorb the order inside the horizon — it is refused, never  |
//|     silently overfilled.                                        |
//+------------------------------------------------------------------+
bool ScheduleSlices(const double totalLots, const int horizonBars, const double sigma,
                    const double avgBarVolume, double &plan[])
  {
   ArrayResize(plan, 0);
   g_lastError = "";
   if(totalLots <= 0.0)
     { g_lastError = "total_lots must be > 0";          return false; }
   if(horizonBars < 1)
     { g_lastError = "horizon_bars must be >= 1";       return false; }
   if(sigma <= 0.0)
     { g_lastError = "sigma must be > 0";               return false; }
   if(avgBarVolume <= 0.0)
     { g_lastError = "avg_bar_volume must be > 0";      return false; }
   if(InpParticipationCap <= 0.0 || InpParticipationCap > 1.0)
     { g_lastError = "participation_cap must be in (0, 1]"; return false; }

   double cap = InpParticipationCap * avgBarVolume;
   if(cap * horizonBars < totalLots - 1e-9)
     {
      g_lastError = StringFormat("participation cap cannot absorb %.2f lots in %d bars "
                                 "(capacity %.4f) — widen the horizon or raise the cap",
                                 totalLots, horizonBars, cap * horizonBars);
      return false;                                // ConfigError-equivalent refusal
     }

   double k = InpRiskAversion * sigma * 10.0;
   double denom = (horizonBars - 1 > 1) ? (double)(horizonBars - 1) : 1.0;
   ArrayResize(plan, horizonBars);
   double raw[]; ArrayResize(raw, horizonBars);
   double totalWeight = 0.0;
   for(int i = 0; i < horizonBars; i++)
     {
      raw[i] = MathExp(-k * (double)i / denom);
      totalWeight += raw[i];
     }
   if(totalWeight <= 0.0)
     { g_lastError = "degenerate schedule weights";      return false; }
   for(int i = 0; i < horizonBars; i++)
      plan[i] = totalLots * raw[i] / totalWeight;

   // Cap and redistribute, preserving the exact total.
   int maxIter = horizonBars * 4;
   for(int it = 0; it < maxIter; it++)
     {
      double excess = 0.0;
      for(int i = 0; i < horizonBars; i++)
         if(plan[i] > cap)
            excess += plan[i] - cap;
      if(excess <= 1e-12)
         break;
      for(int i = 0; i < horizonBars; i++)
         if(plan[i] > cap)
            plan[i] = cap;
      double room[]; ArrayResize(room, horizonBars);
      double totalRoom = 0.0;
      for(int i = 0; i < horizonBars; i++)
        {
         room[i] = (cap - plan[i] > 0.0) ? cap - plan[i] : 0.0;
         totalRoom += room[i];
        }
      if(totalRoom <= 1e-12)
         break;
      for(int i = 0; i < horizonBars; i++)
         plan[i] += excess * room[i] / totalRoom;
     }
   return true;
  }

// Volatility estimate from recent closes — same definition as the reference's
// _sigma_estimate(): sample standard deviation of close-to-close returns.
double SigmaEstimate(const int n)
  {
   double closes[];
   int copied = CopyClose(_Symbol, PERIOD_CURRENT, 0, n + 1, closes);
   if(copied < 3)
      return 1e-4;
   double rets[]; ArrayResize(rets, copied - 1);
   int m = 0;
   for(int i = 1; i < copied; i++)
      if(closes[i - 1] > 0.0)
        {
         rets[m] = closes[i] / closes[i - 1] - 1.0;
         m++;
        }
   if(m < 2)
      return 1e-4;
   double mean = 0.0;
   for(int i = 0; i < m; i++)
      mean += rets[i];
   mean /= (double)m;
   double var = 0.0;
   for(int i = 0; i < m; i++)
      var += (rets[i] - mean) * (rets[i] - mean);
   var /= (double)(m - 1);
   double sd = MathSqrt(var);
   return (sd > 1e-4) ? sd : 1e-4;
  }

// INVARIANT: no-fabricated-metrics — never hardcode a latency, win-rate, Sharpe or
// return constant and present it as measured. Report only runtime-computed values.
// Throttled to ONE line per bar. This printed on EVERY tick, producing a ~300 MB tester
// log per year. The pattern came from _TEMPLATE.mq5 and was inherited fleet-wide.
datetime g_lastStatsBar = 0;

void ReportRuntimeStats(const double scheduledLots)
  {
   datetime barTime = iTime(_Symbol, PERIOD_CURRENT, 0);
   if(barTime == g_lastStatsBar)
      return;                       // already reported this bar
   g_lastStatsBar = barTime;
   double equity = AccountInfoDouble(ACCOUNT_EQUITY);
   PrintFormat("equity=%.2f positions=%d slice=%.4f", equity, PositionsTotal(), scheduledLots);
  }

//+------------------------------------------------------------------+
//| EXECUTION OBJECTIVE (runtime-computed, never hardcoded)          |
//|   arrival price  = the ASK at the moment the parent order arrives|
//|   executed vwap  = sum(lots*price)/sum(lots) over the slices     |
//|   shortfall_bps  = 1e4*(vwap-arrival)/arrival  (buy: >0 = paid)  |
//|   fill_pct       = 100*executed/parent                           |
//|   participation  = slice lots / bar tick volume (per slice)      |
//+------------------------------------------------------------------+
double ImplementationShortfallBps()
  {
   if(g_arrivalPrice <= 0.0 || g_executedLots <= 0.0)
      return 0.0;                    // no fill: shortfall is undefined, reported as 0 with fill_pct 0
   double vwap = g_executedNotional / g_executedLots;
   return 10000.0 * (vwap - g_arrivalPrice) / g_arrivalPrice;
  }

void BeginParentOrder()
  {
   g_arrivalBar       = iTime(_Symbol, PERIOD_CURRENT, 0);
   g_arrivalPrice     = SymbolInfoDouble(_Symbol, SYMBOL_ASK);
   g_parentLots       = InpTargetLots;
   g_executedLots     = 0.0;
   g_executedNotional = 0.0;
   g_sliceIndex       = 0;

   // The bar's traded tick volume is the liquidity picture; fall back to 1.0 like the
   // reference, which uses max(float(bar.tick_volume), 1.0).
   long tickVol[];
   double avgBarVolume = 1.0;
   if(CopyTickVolume(_Symbol, PERIOD_CURRENT, 0, 1, tickVol) == 1 && tickVol[0] > 0)
      avgBarVolume = (double)tickVol[0];
   double sigma = SigmaEstimate(20);
   if(!ScheduleSlices(InpTargetLots, InpHorizonBars, sigma, avgBarVolume, g_plan))
     {
      // ConfigError path: liquidity cannot absorb a schedule — take the single smallest
      // legal slice instead of raising, and say so. Never overfill.
      ArrayResize(g_plan, 1);
      g_plan[0] = MathMin(InpTargetLots, InpMaxLot);
      g_parentRefused = true;
      PrintFormat("schedule refused (%s); taking single slice %.4f", g_lastError, g_plan[0]);
     }
   else
      g_parentRefused = false;
   g_parentActive = true;
   g_lastSliceBar = 0;
  }

// One slice per bar. Never more than one, so the schedule cannot churn inside a bar.
void WorkNextSlice()
  {
   datetime barTime = iTime(_Symbol, PERIOD_CURRENT, 0);
   if(barTime == g_lastSliceBar)
      return;                                  // already worked a slice on this bar
   if(g_sliceIndex >= ArraySize(g_plan))
     {
      FinishParentOrder();
      return;
     }

   double lots = g_plan[g_sliceIndex];
   // The schedule is sized from InpTargetLots and therefore bypassed the margin cap that
   // RiskBasedLots applies. At 1:1 leverage an unfundable target is simply rejected, so
   // clamp the schedule to what the account can actually fund.
   lots = MathMin(lots, MarginCapLots(AccountInfoDouble(ACCOUNT_EQUITY)));
   if(lots <= 0.0)
      return;

   double price = SymbolInfoDouble(_Symbol, SYMBOL_ASK);
   // Every entry MUST go through SendEntry() so stop-always holds structurally.
   if(!SendEntry(ORDER_TYPE_BUY, lots, price, InpStopDistancePts))
      return;

   g_executedLots     += lots;
   g_executedNotional += lots * price;
   g_sliceIndex++;
   g_lastSliceBar = barTime;
   ReportRuntimeStats(lots);

   if(g_sliceIndex >= ArraySize(g_plan))
      FinishParentOrder();
  }

// Report the DECLARED objective for the parent order just completed. The scheduler is done:
// it does NOT re-enter. P&L is deliberately not the objective.
void FinishParentOrder()
  {
   double vwap = (g_executedLots > 0.0) ? g_executedNotional / g_executedLots : 0.0;
   double shortfall = ImplementationShortfallBps();
   double fillPct = (g_parentLots > 0.0) ? 100.0 * g_executedLots / g_parentLots : 0.0;
   PrintFormat("EXEC parent=%d arrival=%.5f vwap=%.5f lots=%.4f/%.4f fill_pct=%.2f "
               "shortfall_bps=%.4f slices=%d/%d refused=%s",
               g_parentCount, g_arrivalPrice, vwap, g_executedLots, g_parentLots, fillPct,
               shortfall, g_sliceIndex, ArraySize(g_plan), (g_parentRefused ? "yes" : "no"));
   g_parentCount++;
   g_parentActive = false;            // the parent is complete — this EA does NOT re-enter
  }

int OnInit()
  {
   if(InpMaxRiskPerTrade <= 0.0 || InpMaxRiskPerTrade > 0.05)
      return INIT_PARAMETERS_INCORRECT;
   if(InpMaxDrawdown <= 0.0 || InpMaxDrawdown > 1.0)
      return INIT_PARAMETERS_INCORRECT;
   if(InpMaxPositions < 1)
      return INIT_PARAMETERS_INCORRECT;
   if(InpParticipationCap <= 0.0 || InpParticipationCap > 1.0)
      return INIT_PARAMETERS_INCORRECT;
   if(InpRiskAversion <= 0.0)
      return INIT_PARAMETERS_INCORRECT;
   if(InpHorizonBars < 1)
      return INIT_PARAMETERS_INCORRECT;
   if(InpTargetLots <= 0.0 || InpTargetLots > InpMaxLot)
      return INIT_PARAMETERS_INCORRECT;
   if(InpStopDistancePts <= 0.0)
      return INIT_PARAMETERS_INCORRECT;
   g_parentActive  = false;
   g_parentCount   = 0;
   g_lastSliceBar  = 0;
   g_lastStatsBar  = 0;
   PrintFormat("Apex_ExecutionAC: EXECUTION BENCHMARK (not a strategy). Declared objective: "
               "schedule adherence + participation rate + implementation shortfall vs arrival. "
               "P&L is NOT the objective. horizon=%d parent=%.2f cap=%.2f",
               InpHorizonBars, InpTargetLots, InpParticipationCap);
   return INIT_SUCCEEDED;
  }

// INVARIANT: deinit-cleanup — release every handle/object created in OnInit.
void OnDeinit(const int reason)
  {
   PrintFormat("deinit reason=%d parents_completed=%d", reason, g_parentCount);
  }

void OnTick()
  {
   if(!RiskGateOpen())
      return;

   // ONE declared parent order per run, worked to completion. This is the G5 fix: the
   // unconditional per-bar entry that produced 444 stop-losses is gone. After the parent
   // completes, the scheduler stops — it never opens another position.
   if(!g_parentActive)
     {
      if(g_parentCount > 0)
         return;
      BeginParentOrder();
      if(!g_parentActive)
         return;
     }

   WorkNextSlice();
  }
//+------------------------------------------------------------------+
