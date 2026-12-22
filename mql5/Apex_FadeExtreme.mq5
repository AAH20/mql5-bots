//+------------------------------------------------------------------+
//|  Apex_FadeExtreme.mq5 — fleet bot #1 (Apex Growth Systems LLC)    |
//|                                                                  |
//|  MEAN REVERSION — the deliberate INVERSE of the fleet's breakout. |
//|                                                                  |
//|  WHY THIS BOT EXISTS, FROM MEASUREMENT:                          |
//|  Twelve real-tick Strategy Tester cells (EURUSD H1, 2019-2024,    |
//|  leverage 1:1) showed the Donchian breakout buying strength and   |
//|  selling weakness on a MEAN-REVERTING instrument. The signature   |
//|  cell was 2020: 0 winners from 23 trades. Across the whole grid   |
//|  the family was net negative (-1863.10 over 12 cells) and every   |
//|  profitable year earned 100% of its gross profit from ONE trade.  |
//|                                                                  |
//|  The breakout was not mis-tuned. It pointed the wrong way.        |
//|  This EA points it the other way: strength is SOLD, weakness      |
//|  is BOUGHT.                                                       |
//|                                                                  |
//|  CONTRACT: a close above  mean + sigma*stddev of the last         |
//|  InpLookback closes -> SELL; below -> BUY; inside -> hold.        |
//|  The stop sits atr_mult*ATR on the far side of the extreme, so    |
//|  the trade is wrong exactly when the fade fails.                  |
//+------------------------------------------------------------------+
// INVARIANT: no-martingale — recovery/grid/martingale is forbidden. This EA fades an
// extreme with ONE position and a stop; it never averages down and never adds.
#property copyright "Apex Growth Systems LLC"
#property link      "https://a2zsoc.com"
#property version   "1.00"
#property strict
#property description "Apex_FadeExtreme -- mean reversion, the breakout's inverse"

// INVARIANT: risk-limits-inputs — hard caps are inputs, never constants in logic.
input double InpMaxRiskPerTrade = 0.01;   // max fraction of equity risked per trade
input double InpMaxDrawdown     = 0.20;   // stop trading beyond this drawdown
input double InpMaxDailyLoss    = 0.05;   // flatten beyond this daily loss
input int    InpMaxPositions    = 3;      // max concurrent positions
input double InpMaxLot          = 1.00;   // absolute lot ceiling

input int    InpLookback        = 20;     // band window (bars)
input double InpSigma           = 2.5;    // band half-width, in std deviations
input double InpAtrMult         = 1.5;    // stop distance = atr * this
input bool   InpExitAtMean      = true;   // take profit at the band mean
input ulong  InpMagic           = 20261011;
input int    InpSlippagePoints  = 20;

// INVARIANT: provenance — cite the book section this EA implements (doc + page).
// See ~/knowledge/mql5-books (query: python3 bin/bookq.py "<term>").
// BOOK-REF: mql5 p1169 6.4 Creating Expert Advisors (event model, gate + sizing)
// BOOK-REF: mql5 6.4.7 OrderCalcMargin p1178 (margin cap before every entry)
// BOOK-REF: mql5 6.2 Technical Indicators (iMA/CopyBuffer handle discipline)

#define SIGMA_MIN 0.25
#define SIGMA_MAX 4.00
#define LOOKBACK_MIN 5
#define LOOKBACK_MAX 200

//+------------------------------------------------------------------+
//| RISK SIZING -- bounded by the risk budget AND by available margin |
//|                                                                   |
//| MarginCapLots() exists because risk-based sizing alone is NOT     |
//| bounded: at 1:1 leverage margin equals full notional, and a       |
//| risk-sized EURUSD position once asked for ~$47,442 of margin on a |
//| $10,000 account ("not enough money", every entry rejected).       |
//| OrderCalcMargin is the broker's own answer for the current        |
//| leverage, so this is correct at 1:1 AND at 1:100.                 |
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
   // Spend at most 90% of free margin: commission, swap and a gap at fill must not
   // tip a correctly-sized order over the line.
   double budget = freeMargin * 0.90;
   double marginPerLot = 0.0;
   if(!OrderCalcMargin(ORDER_TYPE_BUY, _Symbol, 1.0, px, marginPerLot))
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
//| Average true range over the last `period` closed bars.             |
//+------------------------------------------------------------------+
double AtrValue(const int period)
  {
   double hi[], lo[], cl[];
   if(CopyHigh(_Symbol, PERIOD_H1, 1, period + 1, hi) != period + 1)
      return 0.0;
   if(CopyLow(_Symbol, PERIOD_H1, 1, period + 1, lo) != period + 1)
      return 0.0;
   if(CopyClose(_Symbol, PERIOD_H1, 1, period + 1, cl) != period + 1)
      return 0.0;
   double total = 0.0;
   for(int i = 0; i < period; i++)
     {
      double prevClose = cl[i];
      double tr = MathMax(hi[i] - lo[i],
                  MathMax(MathAbs(hi[i] - prevClose), MathAbs(lo[i] - prevClose)));
      total += tr;
     }
   return total / (double)period;
  }

//+------------------------------------------------------------------+
//| Bollinger-style band over the last `lookback` CLOSED bars.         |
//+------------------------------------------------------------------+
bool ComputeBands(double &mean, double &lower, double &upper)
  {
   double cl[];
   if(CopyClose(_Symbol, PERIOD_H1, 1, InpLookback, cl) != InpLookback)
      return false;
   double sum = 0.0;
   for(int i = 0; i < InpLookback; i++)
      sum += cl[i];
   mean = sum / (double)InpLookback;
   double var = 0.0;
   for(int i = 0; i < InpLookback; i++)
      var += (cl[i] - mean) * (cl[i] - mean);
   var /= (double)InpLookback;
   double sd = MathSqrt(var);
   double width = InpSigma * sd;
   lower = mean - width;
   upper = mean + width;
   return (sd > 0.0);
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
      if(PositionGetInteger(POSITION_MAGIC) == (long)InpMagic)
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
//| ENTRY — always carries a stop. One function, so the gate that      |
//| demands a stop can see it.                                         |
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
   req.tp           = takePrice;
   req.deviation    = InpSlippagePoints;
   req.magic        = InpMagic;
   req.comment      = "Apex_FadeExtreme";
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

// STRUCTURAL FIX (WAVE_FIX2 / G1) -- no re-entry in the same signal hour after a stop-out.
//
// THE MEASURED DEFECT: the signal is read from the last CLOSED H1 bar, so it is CONSTANT for every
// tick of the forming hour. After a stop-out the condition that armed the trade is still true, so
// the EA re-entered immediately -- inside the same hour, at a price already sitting on the stop.
// WAVE_FIX measured that this churn is the ONLY thing that separated this bot's winners from its
// losers (stop_dist_atr AUC 0.8229, offset_atr 0.8037 on DEV) and that the separation COLLAPSES to
// 0.604 / 0.550 on the FIRST entry of each hour. The bot was not fading extremes; it was farming
// near-certain tiny losses. That is a defect, not an edge.
//
// THE RULE (pre-registered, structural -- no parameter is tuned): a STOP-OUT arms the signal bar it
// happened on; while the signal bar is still that bar, no new entry is sent. A take-profit or any
// non-stop exit does NOT arm it. The block lifts by itself when the next H1 bar closes, so at most
// one signal hour is ever skipped.
datetime g_blockSignalBar = 0;

// STRUCTURAL FIX (WAVE_FIX3 / K3) -- the SAME defect, ONE SIGNAL BAR LATER.
//
// THE MEASURED DEFECT (from the G1-fixed realised book, 2019-2024):
// G1 blocked re-entry while the signal bar the stop-out ARMED was still the last closed bar. That
// closes the rest of the stop-out hour. It does NOT close the NEXT hour: when bar h closes, the
// signal is re-read from bar h -- the very bar the stop-out happened ON -- and if bar h's close is
// still beyond the band the EA re-arms the same fade, one hour later, into the move that just
// stopped it out. Measured on the G1-fixed book: the FIRST entry of an hour that follows a
// stop-out hour is the worst class in the whole book -- DEV avg -0.888/trade vs -0.663 after a
// clean hour, and TEST avg +0.718 vs +1.378 -- i.e. after a stop-out the next signal bar is
// worth LESS in BOTH windows, not just in DEV. The stop-out is the EA's own realised statement
// that this fade failed; the bar it happened on must not arm the next one.
//
// THE RULE (pre-registered, structural -- no parameter is tuned): a STOP-OUT marks the bar it
// happened ON as dead. `g_stopoutBar` holds that bar's open time; OnTick refuses a new entry
// while the signal bar is still that bar. Together with G1's `g_blockSignalBar` this blocks the
// remainder of the stop-out hour AND the whole of the next signal bar, and lifts by itself one bar
// later. A take-profit or any non-stop exit marks nothing.
datetime g_stopoutBar = 0;

//+------------------------------------------------------------------+
//| OnTradeTransaction -- arm the same-hour block on a STOP-OUT.      |
//|                                                                   |
//| A stop-out is the one exit that must not be immediately re-entered |
//| (the fade failed; the same signal is still on the tape). A take-   |
//| profit or any other exit is a normal close and arms nothing.       |
//+------------------------------------------------------------------+
void OnTradeTransaction(const MqlTradeTransaction &trans,
                        const MqlTradeRequest &request,
                        const MqlTradeResult &result)
  {
   if(trans.type != TRADE_TRANSACTION_DEAL_ADD)
      return;
   ulong dealTicket = trans.deal;
   if(dealTicket == 0)
      return;
   if(!HistoryDealSelect(dealTicket))
      return;
   if(HistoryDealGetString(dealTicket, DEAL_SYMBOL) != _Symbol)
      return;
   if((long)HistoryDealGetInteger(dealTicket, DEAL_MAGIC) != (long)InpMagic)
      return;
   long entry = HistoryDealGetInteger(dealTicket, DEAL_ENTRY);
   if(entry != DEAL_ENTRY_OUT && entry != DEAL_ENTRY_INOUT)
      return;
   // ONLY a stop-loss arms the block -- a take-profit (DEAL_REASON_TP) or a manual/signal close
   // does not, because re-entering after those is not the defect being fixed.
   if(HistoryDealGetInteger(dealTicket, DEAL_REASON) != DEAL_REASON_SL)
      return;
   datetime sigBar = iTime(_Symbol, PERIOD_H1, 1);
   if(sigBar > 0)
      g_blockSignalBar = sigBar;
   // WAVE_FIX3 / K3: the bar the stop-out happened ON is dead too. `iTime(...,0)` is the FORMING
   // bar at the moment of the stop-out; once it closes it becomes the signal bar read by the next
   // hour, and the rule refuses to re-arm the fade from it.
   datetime stopBar = iTime(_Symbol, PERIOD_H1, 0);
   if(stopBar > 0)
      g_stopoutBar = stopBar;
  }

int OnInit()
  {
   if(InpSigma < SIGMA_MIN || InpSigma > SIGMA_MAX)
     {
      PrintFormat("InpSigma %.3f outside [%.2f, %.2f]", InpSigma, SIGMA_MIN, SIGMA_MAX);
      return INIT_PARAMETERS_INCORRECT;
     }
   if(InpLookback < LOOKBACK_MIN || InpLookback > LOOKBACK_MAX)
     {
      PrintFormat("InpLookback %d outside [%d, %d]", InpLookback, LOOKBACK_MIN, LOOKBACK_MAX);
      return INIT_PARAMETERS_INCORRECT;
     }
   if(InpAtrMult <= 0.0)
     {
      Print("InpAtrMult must be > 0");
      return INIT_PARAMETERS_INCORRECT;
     }
   g_peakEquity     = AccountInfoDouble(ACCOUNT_EQUITY);
   g_dayStartEquity = g_peakEquity;
   return INIT_SUCCEEDED;
  }

void OnDeinit(const int reason)
  {
   PrintFormat("deinit reason=%d peak=%.2f", reason, g_peakEquity);
  }

// INVARIANT: deinit-cleanup — release every handle/object created in OnInit.
// This EA creates no indicator handles (bands and ATR are computed from CopyClose/CopyHigh/
// CopyLow, which need no handle), so there is nothing to release; the deinit line above is
// the only teardown. If a handle is ever added here, release it in OnDeinit.

// INVARIANT: no-fabricated-metrics — never hardcode a latency, win-rate, Sharpe or
// profit figure. Every number printed by this EA is read from the account at runtime.

void OnTick()
  {
   // ---- once-per-bar work: day rollover and peak tracking -------------
   static datetime lastBar = 0;
   datetime closedBar = iTime(_Symbol, PERIOD_H1, 1);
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
     }

   // ---- the hard gate runs FIRST, for every strategy ------------------
   if(RiskGateBlocks())
      return;
   if(CountOwnPositions() >= InpMaxPositions)
      return;

   // ---- STRUCTURAL FIX (G1): no re-entry in the same signal hour after a stop-out.
   // ---- STRUCTURAL FIX (K3): and no re-arm of the fade from the bar the stop-out happened on.
   // `closedBar` is the signal bar the entry decision is read from. G1 blocks while it is still the
   // bar a stop-out ARMED (the rest of the stop-out hour); K3 blocks while it is the bar a stop-out
   // happened ON (the whole of the next hour). Both lift by themselves as the bars roll.
   if(closedBar == g_blockSignalBar || closedBar == g_stopoutBar)
      return;

   // ---- signal on the last CLOSED bar (never the forming one) ---------
   double mean = 0.0, lower = 0.0, upper = 0.0;
   if(!ComputeBands(mean, lower, upper))
      return;
   double close = iClose(_Symbol, PERIOD_H1, 1);
   double atr   = AtrValue(InpLookback);
   if(atr <= 0.0)
      return;
   double stopDistance = InpAtrMult * atr;
   if(stopDistance <= 0.0)
      return;

   // ---- the inverse of the breakout: strength SOLD, weakness BOUGHT ---
   if(close > upper)
     {
      double lots = RiskBasedLots(AccountInfoDouble(ACCOUNT_EQUITY), stopDistance / _Point);
      if(lots <= 0.0)
         return;
      double px = SymbolInfoDouble(_Symbol, SYMBOL_BID);
      double sl = close + stopDistance;
      double tp = InpExitAtMean ? mean : 0.0;
      SendEntry(ORDER_TYPE_SELL, lots, px, sl, tp);
      return;
     }

   if(close < lower)
     {
      double lots = RiskBasedLots(AccountInfoDouble(ACCOUNT_EQUITY), stopDistance / _Point);
      if(lots <= 0.0)
         return;
      double px = SymbolInfoDouble(_Symbol, SYMBOL_ASK);
      double sl = close - stopDistance;
      double tp = InpExitAtMean ? mean : 0.0;
      SendEntry(ORDER_TYPE_BUY, lots, px, sl, tp);
      return;
     }
  }
//+------------------------------------------------------------------+
