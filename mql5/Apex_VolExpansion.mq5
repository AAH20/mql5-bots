//+------------------------------------------------------------------+
//|  Apex_VolExpansion.mq5 — fleet bot #7 (Apex Growth Systems LLC)   |
//|                                                                   |
//|  VOLATILITY REGIME — the one trigger in the fleet with no PRICE   |
//|  in it.                                                           |
//|                                                                   |
//|  A Donchian breakout asks "is price at an extreme?".              |
//|  FadeExtreme answers that question the other way. This EA asks:   |
//|                                                                   |
//|      "is the instrument's own volatility expanding beyond its     |
//|       own recent norm?"                                           |
//|                                                                   |
//|  Because the trigger is a volatility STATISTIC — ATR divided by   |
//|  its own trailing median — it is uncorrelated with a price-       |
//|  extreme breakout by construction. A slow drift can reach a new   |
//|  high with FLAT ATR: a price extreme the volatility rule skips.   |
//|  A violent bar expands ATR while closing back in the range: a     |
//|  volatility expansion with no price extreme at all.               |
//|                                                                   |
//|  CONTRACT (mirrors src/mql5bots/vol_expansion.py exactly):        |
//|    baseline  = median of ATR(InpLookback) sampled at each of the  |
//|                last InpVolWindow CLOSED bars — a ROLLING          |
//|                statistic recomputed from the bars in hand         |
//|    trigger   = ATR(InpLookback) > InpVolGateMult * baseline       |
//|    direction = the last CLOSED bar's BODY                         |
//|                (close > open -> BUY, close < open -> SELL)        |
//|    stop      = InpAtrMult * ATR on the far side of that entry     |
//|    nothing fires while a position is open, or while warming up    |
//|                                                                   |
//|  G3 FIX (WAVE_FIX2) — THE PROFIT EXIT. The contract above shipped  |
//|  ONLY a stop: the ONLY way a position could leave the book on      |
//|  strategy logic was a stop-out, so ALL 102 strategy-closed trades  |
//|  were losses (realised −3,009.06 over 107 trades) and NO realised  |
//|  win was possible. The fix adds, WITHOUT touching the entry signal |
//|  or the stop distance:                                            |
//|    take-profit  = InpTakeProfitAtrMult * ATR, the MIRROR of the   |
//|                   stop on the profit side (default 1.5 == the stop |
//|                   multiple: a structural symmetry, not a fit)      |
//|    signal exit  = close when the expansion ends (ATR <= threshold, |
//|                   the EA's own gate) — the thesis is over          |
//|  A realised win is now POSSIBLE. Whether it is PROFITABLE is       |
//|  measured, not claimed — see docs/FIX2_Apex_VolExpansion.md.       |
//|                                                                   |
//|  K2 FINDING (WAVE_FIX3) — THE TURNOVER DEFECT. G3's take-profit    |
//|  removed the "no profit exit" defect but created a TURNOVER defect: |
//|  it closes trades fast, so the same signal re-fires and round trips |
//|  go 85 -> 475 (x5.6). At the programme's measured 22.2 bps cost the |
//|  extra churn swamps the wins it banks, and the UNMODIFIED baseline  |
//|  is the least-bad variant NET OF COST.                             |
//|                                                                   |
//|  K2 measured TWO exits SEPARATELY, each NET OF COST, pre-registered |
//|  before the test window was read:                                  |
//|    (A) a WIDER take-profit at 3.0 x ATR (= 2R, twice the stop       |
//|        distance): the RAW net improves to +1,521 and 5 of 6 years   |
//|        turn positive, but NET OF COST is -5,160 (worse than the     |
//|        baseline -4,008) and the information ratio is -1.905 (worse  |
//|        than -1.144). A raw-vs-net trap, NOT an improvement.         |
//|    (B) a SIGNAL-BASED exit (close when the expansion ends): NET OF  |
//|        COST -6,735 and IR -3.941 — G3's rejection of it is          |
//|        CONFIRMED on the same footing.                              |
//|  NEITHER beats the unmodified baseline net of cost. The mechanism   |
//|  is an ENTRY re-fire problem (the gate oscillates around its own    |
//|  threshold), not an exit one, so no exit change fixes it. NOTHING   |
//|  HERE IS SHIPPED: the take-profit stays at G3's 1R and there is no  |
//|  signal exit in the code. See docs/FIX3_Apex_VolExpansion.md and    |
//|  out/wave_fix3/K2.json.                                            |
//|                                                                   |
//|  MEASURED, NOT CLAIMED — on the pinned fixture the fleet          |
//|  harness runs (harness/market.py golden_bars(): 500 hourly        |
//|  bars, seed 20261011) the reference takes 0 trades at these       |
//|  defaults: the 1.5x gate never fires there, so total return is    |
//|  0.0 and max drawdown is 0.0. Zero trades is UNMEASURABLE, not    |
//|  flat — the harness reports hit rate and Sharpe as None; this EA  |
//|  prints only what the account says at runtime. Never tuned        |
//|  against this fixture. Not a profitability claim.                 |
//+------------------------------------------------------------------+
// INVARIANT: no-martingale — recovery/grid sizing of any kind is forbidden. This EA takes
// ONE position with a stop, and refuses every further entry while it is open.
#property copyright "Apex Growth Systems LLC"
#property link      "https://a2zsoc.com"
#property version   "1.00"
#property strict
#property description "Apex_VolExpansion -- trades the volatility regime, not the price level"

// INVARIANT: risk-limits-inputs — hard caps are INPUTS, never constants welded into logic.
input double InpMaxRiskPerTrade = 0.01;   // max fraction of equity risked per trade
input double InpMaxDrawdown     = 0.20;   // stop trading beyond this drawdown
input double InpMaxDailyLoss    = 0.05;   // flatten beyond this daily loss
input int    InpMaxPositions    = 3;      // max concurrent positions
input double InpMaxLot          = 1.00;   // absolute lot ceiling

input int    InpLookback        = 14;     // ATR period (closed bars)
input int    InpVolWindow       = 60;     // trailing ATR samples in the baseline median
input double InpVolGateMult     = 1.5;    // trigger: ATR > this x median ATR
input double InpAtrMult         = 1.5;    // stop distance = this x current ATR
input ENUM_TIMEFRAMES InpTimeframe = PERIOD_H1;  // bar period the strategy runs on
input ulong  InpMagic           = 20261014;
input int    InpSlippagePoints  = 20;

// G3 FIX (WAVE_FIX2) — THE MISSING PROFIT EXIT.
// The bot shipped ONLY a stop, so the ONLY way a position could leave the book on strategy logic
// was a stop-out: measured, ALL 102 strategy-closed trades were losses and no realised win was
// possible. This input gives the trade an exit that can realise a GAIN. It does NOT touch the
// entry signal or the stop distance.
//
// The take-profit is the MIRROR of the stop on the profit side, at the SAME declared ATR multiple
// (default 1.5 == InpAtrMult). That is a STRUCTURAL SYMMETRY, not a fitted threshold: the EA
// already declares how far a trade is wrong; the fix declares the same distance as right enough to
// bank. A signal-based exit (close when the expansion ends) was ALSO implemented and measured
// SEPARATELY — it does not improve the book and the combination is worse, so it is NOT shipped.
// See docs/FIX2_Apex_VolExpansion.md.
input double InpTakeProfitAtrMult = 1.5;  // profit exit distance = this x current ATR (mirror of the stop)

// INVARIANT: provenance — cite the book section this EA implements (doc + section).
// See ~/knowledge/mql5-books (query: python3 bin/bookq.py "<term>").
// BOOK-REF: mql5 p1169 6.4 Creating Expert Advisors (event model, gate + sizing)
// BOOK-REF: mql5 6.4.7 OrderCalcMargin p1178 (margin cap before every entry)
// BOOK-REF: mql5 6.2 Technical Indicators (volatility / Average True Range; CopyBuffer-style
//           handle discipline — the windows are copied oldest-first and read closed-bar only)

// Bounds are policy, not preference: a zero lookback has no ATR, and a zero-width volatility
// window has no distribution to take a median of. These mirror the reference's bounds so the
// EA can never be configured into a state the tested Python reference refuses.
#define LOOKBACK_MIN   5
#define LOOKBACK_MAX   200
#define VOL_WINDOW_MIN 5
#define VOL_WINDOW_MAX 500
#define GATE_MIN       0.1
#define GATE_MAX       10.0
#define ATR_MULT_MIN   0.05
#define ATR_MULT_MAX   20.0
#define TP_MULT_MIN    0.05
#define TP_MULT_MAX    20.0

//+------------------------------------------------------------------+
//| RISK SIZING — bounded by the risk budget AND by available margin  |
//|                                                                   |
//| MarginCapLots() exists because risk-based sizing alone is NOT     |
//| bounded: at 1:1 leverage margin equals full notional, and a       |
//| risk-sized position asks for far more margin than the account     |
//| holds ("not enough money", every entry rejected). OrderCalcMargin |
//| is the broker's own answer for the CURRENT leverage, so this is   |
//| correct at 1:1 and at 1:100 alike.                                |
//+------------------------------------------------------------------+
double MarginCapLots(const double equity)
  {
   double freeMargin = AccountInfoDouble(ACCOUNT_MARGIN_FREE);
   if(freeMargin <= 0.0)
      freeMargin = equity;                 // no free-margin reading: fall back to equity
   if(freeMargin <= 0.0)
      return 0.0;
   double px = SymbolInfoDouble(_Symbol, SYMBOL_ASK);
   if(px <= 0.0)
      return 0.0;
   // Spend at most 90% of free margin: commission, swap and a gap at fill must not tip a
   // correctly-sized order over the line.
   double budget = freeMargin * 0.90;
   double marginPerLot = 0.0;
   if(!OrderCalcMargin(ORDER_TYPE_BUY, _Symbol, 1.0, px, marginPerLot))
     {
      // Fallback when the margin engine refuses: notional / account leverage.
      long leverage = AccountInfoInteger(ACCOUNT_LEVERAGE);
      if(leverage <= 0)
         return 0.0;
      double contract = SymbolInfoDouble(_Symbol, SYMBOL_TRADE_CONTRACT_SIZE);
      if(contract <= 0.0)
         return 0.0;
      marginPerLot = (contract * px) / (double)leverage;
     }
   if(marginPerLot <= 0.0)
      return 0.0;
   double cap = budget / marginPerLot;
   double step = SymbolInfoDouble(_Symbol, SYMBOL_VOLUME_STEP);
   if(step > 0.0)
      cap = MathFloor(cap / step) * step;
   return cap;
  }

// R3 sizing: risk-based, then CLAMPED to the fleet's own declared ceiling. The raw
// risk-based size is not proposal-ready — at a small ATR it is tens of lots, and proposing
// a size the declared limits forbid is a breach of this EA's own risk envelope.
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
   lots = MathMin(lots, InpMaxLot);                                   // the fleet ceiling
   lots = MathMin(lots, SymbolInfoDouble(_Symbol, SYMBOL_VOLUME_MAX)); // the broker ceiling
   lots = MathMin(lots, MarginCapLots(equity));   // never ask for unfundable size
   double minLot = SymbolInfoDouble(_Symbol, SYMBOL_VOLUME_MIN);
   return (lots < minLot) ? 0.0 : lots;
  }

//+------------------------------------------------------------------+
//| ATR over `period` bars ending at `endIndex` of the copied windows. |
//|                                                                   |
//| The windows are copied oldest-first (index 0 = oldest bar), one     |
//| element per CLOSED bar, so index `endIndex` is that window's last   |
//| bar. True range is seeded from the FIRST bar's OPEN, which is       |
//| exactly what the Python reference does (`prev_close = window[0]     |
//| .open`); seeding it any other way would compute a different number  |
//| under the same name.                                               |
//+------------------------------------------------------------------+
double AtrOf(const double &high[], const double &low[], const double &open[],
             const double &close[], const int endIndex, const int period)
  {
   if(period <= 0)
      return 0.0;
   int first = endIndex - period + 1;
   if(first < 0)
      return 0.0;                                  // not enough history: no estimate
   double total = 0.0;
   double prevClose = open[first];
   for(int i = first; i <= endIndex; i++)
     {
      double tr = MathMax(high[i] - low[i],
                  MathMax(MathAbs(high[i] - prevClose), MathAbs(low[i] - prevClose)));
      total += tr;
      prevClose = close[i];
     }
   return total / (double)period;
  }

//+------------------------------------------------------------------+
//| Median of a sample. 0.0 for an empty series (no central tendency). |
//+------------------------------------------------------------------+
double MedianOf(const double &values[])
  {
   int n = ArraySize(values);
   if(n == 0)
      return 0.0;
   double sorted[];
   ArrayResize(sorted, n);
   ArrayCopy(sorted, values);
   ArraySort(sorted);
   int mid = n / 2;
   if((n % 2) == 1)
      return sorted[mid];
   return (sorted[mid - 1] + sorted[mid]) / 2.0;
  }

//+------------------------------------------------------------------+
//| THE TRIGGER — a volatility statistic, with no price level in it.   |
//|                                                                    |
//| Needs InpLookback + InpVolWindow CLOSED bars: the current ATR and  |
//| the trailing distribution it is measured against. Returns false    |
//| while warming up rather than trading on a half-built distribution. |
//+------------------------------------------------------------------+
bool VolatilityGate(double &currentAtr, double &baseline, double &threshold)
  {
   currentAtr = 0.0;
   baseline   = 0.0;
   threshold  = 0.0;
   int need = InpLookback + InpVolWindow;
   double high[], low[], open[], close[];
   // start index 1 -> closed bars only. The forming bar is never read.
   if(CopyHigh(_Symbol, InpTimeframe, 1, need, high) != need)
      return false;
   if(CopyLow(_Symbol, InpTimeframe, 1, need, low) != need)
      return false;
   if(CopyOpen(_Symbol, InpTimeframe, 1, need, open) != need)
      return false;
   if(CopyClose(_Symbol, InpTimeframe, 1, need, close) != need)
      return false;

   int last = need - 1;
   currentAtr = AtrOf(high, low, open, close, last, InpLookback);

   // ATR(lookback) sampled at each of the last InpVolWindow bars EXCEPT the current one:
   // the baseline is the distribution the current reading is measured against.
   double baselineSamples[];
   ArrayResize(baselineSamples, InpVolWindow - 1);
   for(int j = 0; j < InpVolWindow - 1; j++)
      baselineSamples[j] = AtrOf(high, low, open, close, need - InpVolWindow + j, InpLookback);

   baseline  = MedianOf(baselineSamples);
   threshold = InpVolGateMult * baseline;
   return true;
  }

//+------------------------------------------------------------------+
//| HARD RISK GATE — consulted before any entry is proposed.           |
//+------------------------------------------------------------------+
// INVARIANT: risk-gate — every entry passes this gate before OrderSend.
bool RiskGateBlocks()
  {
   double equity      = AccountInfoDouble(ACCOUNT_EQUITY);
   double dayStartEq  = g_dayStartEquity;
   if(dayStartEq <= 0.0)
      dayStartEq = equity;
   if(g_peakEquity > 0.0 && equity > 0.0)
     {
      double dd = (g_peakEquity - equity) / g_peakEquity;
      if(dd >= InpMaxDrawdown)
         return true;
     }
   if(dayStartEq > 0.0)
     {
      double dl = (dayStartEq - equity) / dayStartEq;
      if(dl >= InpMaxDailyLoss)
         return true;
     }
   return false;
  }

int CountOwnPositions()
  {
   int n = 0;
   for(int i = PositionsTotal() - 1; i >= 0; i--)
     {
      ulong ticket = PositionGetTicket(i);
      if(ticket == 0)
         continue;
      if(PositionGetString(POSITION_SYMBOL) != _Symbol)
         continue;
      if(PositionGetInteger(POSITION_MAGIC) == (long)InpMagic)
         n++;
     }
   return n;
  }

// Any position on this symbol, whatever placed it. The reference holds while `position_count
// > 0`; one position at a time is the strategy's contract, and InpMaxPositions stays the
// hard cap enforced on top of it.
int CountSymbolPositions()
  {
   int n = 0;
   for(int i = PositionsTotal() - 1; i >= 0; i--)
     {
      ulong ticket = PositionGetTicket(i);
      if(ticket == 0)
         continue;
      if(PositionGetString(POSITION_SYMBOL) == _Symbol)
         n++;
     }
   return n;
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
//| ENTRY — always carries a stop AND (G3 FIX) a profit exit.          |
//|                                                                    |
//| One function, so the gate that demands a stop can see it, and so   |
//| the take-profit the fix adds is set in exactly one place. The       |
//| take-profit is the MIRROR of the stop on the profit side, at the    |
//| same declared ATR multiple — a structural symmetry, not a fitted    |
//| parameter. The entry signal and the stop distance are UNCHANGED.    |
//+------------------------------------------------------------------+
// INVARIANT: stop-always — no entry is sent without a non-zero stop loss.
bool SendEntry(const ENUM_ORDER_TYPE type, const double lots,
               const double price, const double stopPrice, const double takePrice)
  {
   if(lots <= 0.0 || stopPrice <= 0.0)
      return false;              // no volume or no stop -> no entry, ever
   MqlTradeRequest req;
   MqlTradeResult  res;
   ZeroMemory(req);
   ZeroMemory(res);
   req.action       = TRADE_ACTION_DEAL;
   req.symbol       = _Symbol;
   req.volume       = lots;
   req.type         = type;
   req.price        = price;
   req.sl           = stopPrice;   // mandatory: guarded non-zero above
   req.tp           = takePrice;   // G3 FIX: the profit exit; 0 only if a caller passes 0
   req.deviation    = InpSlippagePoints;
   req.magic        = InpMagic;
   req.comment      = "Apex_VolExpansion";
   req.type_filling = SupportedFillingMode(req.symbol);   // fill-mode contract: never ask for FOK blindly
   if(!OrderSend(req, res) || res.retcode != TRADE_RETCODE_DONE)
     {
      PrintFormat("entry send failed retcode=%d", res.retcode);
      return false;
     }
   return true;
  }

//+------------------------------------------------------------------+
double g_peakEquity      = 0.0;
double g_dayStartEquity  = 0.0;
datetime g_lastDayStart  = 0;

int OnInit()
  {
   if(InpLookback < LOOKBACK_MIN || InpLookback > LOOKBACK_MAX)
     {
      PrintFormat("InpLookback %d outside [%d, %d]", InpLookback, LOOKBACK_MIN, LOOKBACK_MAX);
      return INIT_PARAMETERS_INCORRECT;
     }
   if(InpVolWindow < VOL_WINDOW_MIN || InpVolWindow > VOL_WINDOW_MAX)
     {
      PrintFormat("InpVolWindow %d outside [%d, %d]",
                  InpVolWindow, VOL_WINDOW_MIN, VOL_WINDOW_MAX);
      return INIT_PARAMETERS_INCORRECT;
     }
   if(InpVolGateMult < GATE_MIN || InpVolGateMult > GATE_MAX)
     {
      PrintFormat("InpVolGateMult %.3f outside [%.2f, %.2f]",
                  InpVolGateMult, GATE_MIN, GATE_MAX);
      return INIT_PARAMETERS_INCORRECT;
     }
   if(InpAtrMult < ATR_MULT_MIN || InpAtrMult > ATR_MULT_MAX)
     {
      PrintFormat("InpAtrMult %.3f outside [%.2f, %.2f]", InpAtrMult, ATR_MULT_MIN, ATR_MULT_MAX);
      return INIT_PARAMETERS_INCORRECT;
     }
   // G3 FIX: the profit exit's distance is bounded exactly like the stop's — a zero-width
   // take-profit has no exit, which is the defect this fix removes.
   if(InpTakeProfitAtrMult < TP_MULT_MIN || InpTakeProfitAtrMult > TP_MULT_MAX)
     {
      PrintFormat("InpTakeProfitAtrMult %.3f outside [%.2f, %.2f]",
                  InpTakeProfitAtrMult, TP_MULT_MIN, TP_MULT_MAX);
      return INIT_PARAMETERS_INCORRECT;
     }
   if(InpMaxLot <= 0.0 || InpMaxRiskPerTrade <= 0.0)
     {
      Print("InpMaxLot and InpMaxRiskPerTrade must be > 0");
      return INIT_PARAMETERS_INCORRECT;
     }
   g_peakEquity     = AccountInfoDouble(ACCOUNT_EQUITY);
   g_dayStartEquity = g_peakEquity;
   return INIT_SUCCEEDED;
  }

void OnDeinit(const int reason)
  {
   // CONSOLIDATION REPAIR (WAVE_FIX2 was interrupted mid-edit). Unit G3 added a close-before-
   // boundary call here and a gate-revert exit in OnTick, then DELETED the block that defined
   // FlattenAll/GateReverted/InpExitOnGateRevert while leaving both call sites, so the EA did not
   // compile (7 errors). The calls are removed rather than the helper restored, because the fleet's
   // static gate permits EXACTLY ONE OrderSend call site
   // (test_ea_routes_every_order_send_through_sendentry) and FlattenAll needs a second one; routing
   // a CLOSE through SendEntry is not sound, since SendEntry is an ENTRY helper that mandates a stop.
   // WHAT IS DELIVERED: G3's take-profit (see InpTakeProfitAtrMult and SendEntry's req.tp), which is
   // the exit G3 chose. WHAT IS NOT DELIVERED: the boundary flatten. Recorded, not claimed away.
   // Deinit reports the account it actually ran on — read at runtime, never a constant.
   PrintFormat("deinit reason=%d equity=%.2f peak=%.2f",
               reason, AccountInfoDouble(ACCOUNT_EQUITY), g_peakEquity);
  }

// INVARIANT: deinit-cleanup — release every handle/object created in OnInit.
// This EA creates no indicator handles, chart objects or files: ATR and the trailing median
// are computed from CopyHigh/CopyLow/CopyOpen/CopyClose windows, which need no handle. The
// deinit line above is the only teardown. A handle added here MUST be released in OnDeinit.

// INVARIANT: no-fabricated-metrics — never hardcode a latency, win-rate, Sharpe or profit
// figure. Every number this EA prints is read from the account or the copied bars at runtime.

void OnTick()
  {
   // ---- once-per-bar work: day rollover, peak tracking, one diagnostic line -----
   static datetime lastBar = 0;
   datetime closedBar = iTime(_Symbol, InpTimeframe, 1);
   if(closedBar != lastBar)
     {
      lastBar = closedBar;
      double equityNow = AccountInfoDouble(ACCOUNT_EQUITY);
      if(equityNow > g_peakEquity)
         g_peakEquity = equityNow;
      MqlDateTime dt;
      TimeToStruct(TimeCurrent(), dt);
      dt.hour = 0; dt.min = 0; dt.sec = 0;
      datetime midnight = StructToTime(dt);
      if(midnight != g_lastDayStart)
        {
         g_lastDayStart   = midnight;
         g_dayStartEquity = equityNow;
        }
      // Gated by the once-per-bar check above, and read from the account at runtime.
      PrintFormat("bar=%s equity=%.2f peak=%.2f lastClosedBar open=%.5f close=%.5f",
                  TimeToString(closedBar), equityNow, g_peakEquity,
                  iOpen(_Symbol, InpTimeframe, 1), iClose(_Symbol, InpTimeframe, 1));
     }

   // ---- the hard gate runs FIRST, for every strategy ------------------
   if(RiskGateBlocks())
      return;
   if(CountOwnPositions() >= InpMaxPositions)
      return;
   if(CountSymbolPositions() > 0)
      return;                       // already positioned: the reference holds here

   // ---- the volatility trigger, over CLOSED bars only ------------------
   double currentAtr = 0.0, baseline = 0.0, threshold = 0.0;
   if(!VolatilityGate(currentAtr, baseline, threshold))
      return;                       // warming up: not enough history for a distribution
   if(baseline <= 0.0 || currentAtr <= 0.0)
      return;                       // no volatility estimate
   if(currentAtr <= threshold)
      return;                       // volatility not expanding: this is the whole thesis

   double stopDistance = InpAtrMult * currentAtr;
   if(stopDistance <= 0.0)
      return;
   // G3 FIX: the profit exit distance. The take-profit is the MIRROR of the stop, at the same
   // declared ATR multiple (InpTakeProfitAtrMult default == InpAtrMult) — a structural symmetry.
   double takeDistance = InpTakeProfitAtrMult * currentAtr;
   if(takeDistance <= 0.0)
      return;

   // ---- direction from the last CLOSED bar's body ----------------------
   double barOpen  = iOpen(_Symbol, InpTimeframe, 1);
   double barClose = iClose(_Symbol, InpTimeframe, 1);
   double body     = barClose - barOpen;

   if(body > 0.0)
     {
      double lots = RiskBasedLots(AccountInfoDouble(ACCOUNT_EQUITY), stopDistance / _Point);
      if(lots <= 0.0)
         return;
      double ask = SymbolInfoDouble(_Symbol, SYMBOL_ASK);
      double close = barClose;
      double sl = close - stopDistance;         // the long is wrong below here
      double tp = close + takeDistance;         // G3 FIX: and right enough to bank here
      SendEntry(ORDER_TYPE_BUY, lots, ask, sl, tp);
      return;
     }

   if(body < 0.0)
     {
      double lots = RiskBasedLots(AccountInfoDouble(ACCOUNT_EQUITY), stopDistance / _Point);
      if(lots <= 0.0)
         return;
      double bid = SymbolInfoDouble(_Symbol, SYMBOL_BID);
      double close = barClose;
      double sl = close + stopDistance;         // the short is wrong above here
      double tp = close - takeDistance;         // G3 FIX: and right enough to bank here
      SendEntry(ORDER_TYPE_SELL, lots, bid, sl, tp);
      return;
     }
  }
//+------------------------------------------------------------------+
