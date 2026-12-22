//+------------------------------------------------------------------+
//|  Apex_GoldTrend.mq5 — fleet bot (Apex Growth Systems LLC)         |
//|                                                                  |
//|  THE SIGNAL-vs-INSTRUMENT EXPERIMENT.                            |
//|                                                                  |
//|  Twelve real-tick grid cells (EURUSD H1, 2019-2024, leverage 1:1) |
//|  measured the fleet's Donchian breakout buying strength and       |
//|  selling weakness on a MEAN-REVERTING instrument; the signature   |
//|  cell was 2020: 0 winners from 23 trades. FadeExtreme answers one |
//|  half of that by INVERTING the signal. This EA answers the other  |
//|  half by holding the SIGNAL fixed and changing the INSTRUMENT:    |
//|  the identical Donchian breakout, pointed at gold (XAUUSD, H4), a |
//|  TRENDING asset instead of an FX pair.                            |
//|                                                                  |
//|  *** DO NOT "IMPROVE" THIS EA ***                                |
//|  This is deliberately the UNFILTERED breakout. NO trend filter,   |
//|  NO confirmation gate, NO volatility-regime switch, NO           |
//|  time-of-day veto, and NO extra entry condition of any kind.      |
//|  Every one of those would change the signal under test and        |
//|  CONFOUND the very experiment this bot exists to isolate. The     |
//|  mechanism is parametrically identical to the frozen reference    |
//|  src/mql5bots/gold_trend.py; the ONLY intended difference is      |
//|  instrument + timeframe. tests/test_gold_trend_ea.py pins that.   |
//|                                                                  |
//|  CONTRACT: a close above the highest high of the prior `lookback` |
//|  bars -> BUY (buy strength); a close below the lowest low -> SELL |
//|  (sell weakness); inside the range, or already positioned -> hold.|
//|  The stop sits atr_mult*ATR beyond entry (BELOW a long, ABOVE a   |
//|  short), so the trade is wrong precisely when the breakout fails. |
//|                                                                  |
//|  F4 BOUNDARY-EXIT (the one sanctioned change): a maximum holding  |
//|  period. The unfiltered breakout can hold a position across the   |
//|  Strategy Tester window, and the tester then force-closes it at   |
//|  the boundary ("end of test") — a CARRIED mark-to-market at an    |
//|  arbitrary calendar date, not a realised trade. InpMaxHoldingBars |
//|  gives the position a deterministic strategy exit, so no position |
//|  is ever carried. This is a HOLD-RULE change, NOT a signal filter:|
//|  the entry condition (the unfiltered Donchian breakout) is        |
//|  untouched, so the signal-vs-instrument experiment is preserved.  |
//|                                                                  |
//|  G2 PROFIT EXIT (the second sanctioned change). MEASURED DEFECT:  |
//|  on the DEV window (XAUUSD H4, 2019-2022) the realised book is 87 |
//|  trades and ZERO winners — every one of the 87 closing deals      |
//|  carries the comment `sl`. The cause is structural, not           |
//|  stochastic: both entry branches passed takePrice = 0.0, so the   |
//|  ONLY price-based exit this EA owned was the stop, and a stop is  |
//|  a loss by construction. A position could therefore never close   |
//|  in profit on price; the F4 age exit closes on AGE, so any win it |
//|  produces is incidental, never the outcome of a profit rule.      |
//|  THE FIX: the take-profit MIRRORS the stop — takeDistance =       |
//|  InpAtrMult * ATR, the SAME distance on the opposite side of the  |
//|  same reference close. Risk:reward is therefore 1:1 BY            |
//|  CONSTRUCTION and NO NEW PARAMETER IS INTRODUCED, so there is     |
//|  nothing here to tune. The entry signal is untouched (still the   |
//|  unfiltered Donchian breakout), and the F4 boundary exit is kept. |
//|                                                                  |
//|  K1 CHURN FIX (the third sanctioned change). MEASURED DEFECT:     |
//|  on the G2 book (XAUUSD H4, 2020-2024) the median holding was     |
//|  THREE MINUTES, one clock hour carried EIGHTEEN entries and 444   |
//|  entries re-entered inside the SAME H4 signal bar that a stop-out |
//|  had just happened on. The signal is read from the last CLOSED H4 |
//|  bar, so `close > highestHigh` is CONSTANT for every tick of the  |
//|  forming H4 bar; after a stop-out the stop it re-arms is the SAME |
//|  level (close - stopDistance), and the entry fills right on it, so|
//|  the EA farms near-certain tiny losses. This is the SAME CHURN     |
//|  CLASS unit G1 fixed in Apex_FadeExtreme (same-hour stop-outs      |
//|  2,599 -> 0). THE FIX: OnTradeTransaction arms g_blockSignalBar    |
//|  with the current signal bar on a DEAL_REASON_SL close, and OnTick |
//|  refuses a NEW ENTRY while closedBar == g_blockSignalBar. A take-  |
//|  profit or the F4 maxhold exit arms nothing, and the block lifts   |
//|  by itself when the next H4 bar closes, so at most one signal bar  |
//|  is ever skipped. No parameter is introduced or tuned.            |
//|                                                                  |
//|  F2 RESIDUAL CHURN FIX (the fourth sanctioned change). MEASURED   |
//|  DEFECT: K1 took same-bar re-entries 444 -> 0, but the FIXED      |
//|  book's worst clock hour is now EIGHTEEN `tp` re-entries at ONE   |
//|  price (2024-07-05 18:00, all buy, all closed at the SAME take-   |
//|  profit 2385.07) and 589 entries re-entered inside the SAME H4    |
//|  signal bar that a TAKE-PROFIT had just closed on. The cause is   |
//|  the SAME as K1's, on the OPPOSITE exit: the take-profit is       |
//|  `close + stopDistance` read from the last CLOSED bar, so it is   |
//|  CONSTANT within the forming bar; after a take-profit the EA      |
//|  re-arms the SAME level and re-enters on it, farming near-zero    |
//|  round trips at one price. THE FIX: OnTradeTransaction ALSO arms  |
//|  g_blockSignalBar on a DEAL_REASON_TP close, exactly as it does   |
//|  on DEAL_REASON_SL. The K1 stop arming is KEPT; the F4 maxhold    |
//|  and boundary exits still arm nothing, and the block lifts when   |
//|  the next H4 bar closes. No parameter is introduced or tuned.     |
//|  The G2 take-profit and the F4 boundary exit are KEPT.           |
//+------------------------------------------------------------------+
// INVARIANT: no-martingale — recovery, grid and martingale sizing are forbidden. One breakout, one position, one stop: this EA never adds to a loser.
#property copyright "Apex Growth Systems LLC"
#property link      "https://a2zsoc.com"
#property version   "1.00"
#property strict
#property description "Apex_GoldTrend -- unfiltered Donchian breakout on XAUUSD H4 (signal-vs-instrument)"

// INVARIANT: risk-limits-inputs — hard caps are inputs, never constants in logic.
input string        InpSymbol         = "XAUUSD";    // instrument (the experiment: gold)
input ENUM_TIMEFRAMES InpTimeframe    = PERIOD_H4;   // timeframe (the experiment: H4)
input double InpMaxRiskPerTrade = 0.01;   // max fraction of equity risked per trade
input double InpMaxDrawdown     = 0.20;   // stop trading beyond this drawdown
input double InpMaxDailyLoss    = 0.05;   // flatten beyond this daily loss
input int    InpMaxPositions    = 1;      // max concurrent positions (reference holds at one)
input double InpMaxLot          = 1.00;   // absolute lot ceiling

input int    InpLookback        = 20;     // channel window (bars)
input double InpAtrMult         = 1.5;    // stop distance = atr * this
input int    InpMaxHoldingBars  = 24;     // F4 boundary-exit: close a position held this many bars
input ulong  InpMagic           = 20261014;
input int    InpSlippagePoints  = 20;

// INVARIANT: provenance — cite the book section this EA implements (doc + page).
// See ~/knowledge/mql5-books (query: python3 bin/bookq.py "<term>").
// BOOK-REF: mql5 — Donchian channel breakout: highest-high / lowest-low channel of the prior
//           `lookback` bars (technical-indicator section).
// BOOK-REF: mql5 p1169 6.4 Creating Expert Advisors (event model, gate + sizing)
// BOOK-REF: mql5 6.4.7 OrderCalcMargin p1178 (margin cap before every entry)

//+------------------------------------------------------------------+
//| RISK SIZING — bounded by the risk budget AND by available margin  |
//|                                                                   |
//| MarginCapLots() exists because risk-based sizing alone is NOT     |
//| bounded: at 1:1 leverage margin equals full notional, and a       |
//| risk-sized gold position once asked for more margin than the      |
//| account held ("not enough money", every entry rejected).          |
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
   double px = SymbolInfoDouble(InpSymbol, SYMBOL_ASK);
   if(px <= 0.0)
      return 0.0;
   // Spend at most 90% of free margin: commission, swap and a gap at fill must not
   // tip a correctly-sized order over the line.
   double budget = freeMargin * 0.90;
   double marginPerLot = 0.0;
   if(!OrderCalcMargin(ORDER_TYPE_BUY, InpSymbol, 1.0, px, marginPerLot))
      return 0.0;
   if(marginPerLot <= 0.0)
      return 0.0;
   double cap = budget / marginPerLot;
   double step = SymbolInfoDouble(InpSymbol, SYMBOL_VOLUME_STEP);
   if(step > 0.0)
      cap = MathFloor(cap / step) * step;
   return cap;
  }

double RiskBasedLots(const double equity, const double stopDistancePoints)
  {
   if(stopDistancePoints <= 0.0 || equity <= 0.0)
      return 0.0;                                  // never size on a zero stop
   double tickValue = SymbolInfoDouble(InpSymbol, SYMBOL_TRADE_TICK_VALUE);
   if(tickValue <= 0.0)
      return 0.0;
   double lots = (equity * InpMaxRiskPerTrade) / (stopDistancePoints * tickValue);
   double step = SymbolInfoDouble(InpSymbol, SYMBOL_VOLUME_STEP);
   if(step > 0.0)
      lots = MathFloor(lots / step) * step;
   double minLot = SymbolInfoDouble(InpSymbol, SYMBOL_VOLUME_MIN);
   lots = MathMin(lots, MarginCapLots(equity));   // never ask for unfundable size
   lots = MathMin(lots, MathMin(InpMaxLot, SymbolInfoDouble(InpSymbol, SYMBOL_VOLUME_MAX)));
   return (lots < minLot) ? 0.0 : lots;
  }

//+------------------------------------------------------------------+
//| DONCHIAN CHANNEL over the prior `lookback` bars, plus the ATR      |
//| used for the stop.                                                 |
//|                                                                    |
//| The tested bar is bar 1 (the last CLOSED bar). Its channel is the  |
//| prior `lookback` CLOSED bars, bars 2..lookback+1 — bar 1 must NOT  |
//| contribute to its own channel, so the copy starts at offset 2.     |
//| This mirrors gold_trend.py's `window = history[-lookback:]` and    |
//| `_atr(window)`, which also exclude the bar under test.            |
//+------------------------------------------------------------------+
bool ComputeChannel(double &highestHigh, double &lowestLow, double &atr)
  {
   int n = InpLookback;
   double hi[], lo[], cl[], op[];
   // Copy* arrays are ordered OLDEST-first: index 0 is the oldest bar of the window, which
   // is exactly the reference's window[0].
   if(CopyHigh(InpSymbol, InpTimeframe, 2, n, hi) != n)
      return false;
   if(CopyLow(InpSymbol, InpTimeframe, 2, n, lo) != n)
      return false;
   if(CopyClose(InpSymbol, InpTimeframe, 2, n, cl) != n)
      return false;
   if(CopyOpen(InpSymbol, InpTimeframe, 2, n, op) != n)
      return false;
   highestHigh = hi[0];
   lowestLow   = lo[0];
   double total = 0.0;
   double prevClose = op[0];                     // `_atr` seeds with window[0].open
   for(int i = 0; i < n; i++)
     {
      if(hi[i] > highestHigh)
         highestHigh = hi[i];
      if(lo[i] < lowestLow)
         lowestLow = lo[i];
      double tr = MathMax(hi[i] - lo[i],
                  MathMax(MathAbs(hi[i] - prevClose), MathAbs(lo[i] - prevClose)));
      total += tr;
      prevClose = cl[i];
     }
   atr = total / (double)n;
   return (atr > 0.0);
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
//| demands a stop can see it.                                        |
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
   req.symbol       = InpSymbol;      // the instrument is an INPUT, never a literal here
   req.volume       = lots;
   req.type         = type;
   req.price        = price;
   req.sl           = stopPrice;      // mandatory: guarded non-zero above
   req.tp           = takePrice;
   req.deviation    = InpSlippagePoints;
   req.magic        = InpMagic;
   req.comment      = "Apex_GoldTrend";
   req.type_filling = SupportedFillingMode(req.symbol);   // fill-mode contract: never ask for FOK blindly
   if(!OrderSend(req, res) || res.retcode != TRADE_RETCODE_DONE)
     {
      PrintFormat("entry send failed retcode=%d", res.retcode);
      return false;
     }
   return true;
  }

//+------------------------------------------------------------------+
//| F4 BOUNDARY-EXIT — is any own position past its maximum holding   |
//| period? Age is measured in CLOSED bars since the position opened  |
//| (POSITION_TIME -> iBarShift), never in wall-clock seconds, so the |
//| exit is deterministic and calendar-independent.                   |
//+------------------------------------------------------------------+
bool AnyOwnPositionOverdue()
  {
   for(int i = PositionsTotal() - 1; i >= 0; --i)
     {
      ulong ticket = PositionGetTicket(i);
      if(ticket == 0)
         continue;
      if(PositionGetInteger(POSITION_MAGIC) != (long)InpMagic)
         continue;
      datetime opened = (datetime)PositionGetInteger(POSITION_TIME);
      int held = iBarShift(InpSymbol, InpTimeframe, opened, false);
      if(held >= InpMaxHoldingBars)
         return true;
     }
   return false;
  }

//+------------------------------------------------------------------+
//| F4 BOUNDARY-EXIT — close every own position NOW, on STRATEGY      |
//| logic. This is the close-only path (as in Risk_Governor.mq5 /     |
//| News_Guard.mq5): it is NOT an entry, so it does not go through    |
//| the stop-requiring SendEntry wrapper, and it never sets a new     |
//| stop. The deal carries a STRATEGY comment, so the closed trade is |
//| REALISED — it can never be the tester's 'end of test' carry.      |
//+------------------------------------------------------------------+
void FlattenAll(const string reason)
  {
   for(int i = PositionsTotal() - 1; i >= 0; --i)
     {
      ulong ticket = PositionGetTicket(i);
      if(ticket == 0)
         continue;
      if(PositionGetInteger(POSITION_MAGIC) != (long)InpMagic)
         continue;
      MqlTradeRequest req; MqlTradeResult res;
      ZeroMemory(req); ZeroMemory(res);
      req.action    = TRADE_ACTION_DEAL;
      req.position  = ticket;
      req.symbol    = InpSymbol;      // the instrument is an INPUT, never a literal here
      req.volume    = PositionGetDouble(POSITION_VOLUME);
      req.type      = (PositionGetInteger(POSITION_TYPE) == POSITION_TYPE_BUY)
                      ? ORDER_TYPE_SELL : ORDER_TYPE_BUY;
      req.price     = (req.type == ORDER_TYPE_BUY)
                      ? SymbolInfoDouble(InpSymbol, SYMBOL_ASK)
                      : SymbolInfoDouble(InpSymbol, SYMBOL_BID);
      req.deviation = InpSlippagePoints;
      req.magic     = InpMagic;
      req.comment   = reason;         // a STRATEGY comment, never the tester boundary comment
      req.type_filling = SupportedFillingMode(req.symbol);   // fill-mode contract: never ask for FOK blindly
      if(!OrderSend(req, res) || res.retcode != TRADE_RETCODE_DONE)
         PrintFormat("boundary-exit close failed ticket=%I64u retcode=%d reason=%s",
                     ticket, res.retcode, reason);
     }
  }

//+------------------------------------------------------------------+
//| K1+F2 CHURN GUARD — the signal bar a PRICE EXIT happened on.       |
//|                                                                   |
//| THE RULE (pre-registered, structural — no parameter is tuned): a  |
//| STOP-OUT (K1) or a TAKE-PROFIT (F2) arms the signal bar it        |
//| happened on; while that bar is still the last CLOSED bar, no new  |
//| entry is sent. Both price exits sit at a CONSTANT level derived   |
//| from the last closed bar (close -/+ stopDistance), so re-entering |
//| after either one puts the entry on the level that just closed it. |
//| The F4 maxhold exit and the boundary exit arm NOTHING. The block  |
//| lifts by itself when the next H4 bar closes, so at most one       |
//| signal bar is ever skipped.                                       |
//+------------------------------------------------------------------+
datetime g_blockSignalBar = 0;

//+------------------------------------------------------------------+
//| OnTradeTransaction — arm the same-signal-bar block on a PRICE exit.|
//|                                                                   |
//| A STOP-OUT (the breakout failed) and a TAKE-PROFIT (the price is  |
//| sitting on the constant profit level) are BOTH exits at a level   |
//| derived from the same closed signal bar, so neither must be       |
//| immediately re-entered: the same signal is still on the tape. The |
//| F4 maxhold exit and any other close arm nothing.                  |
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
   if(HistoryDealGetString(dealTicket, DEAL_SYMBOL) != InpSymbol)
      return;
   if((long)HistoryDealGetInteger(dealTicket, DEAL_MAGIC) != (long)InpMagic)
      return;
   long entry = HistoryDealGetInteger(dealTicket, DEAL_ENTRY);
   if(entry != DEAL_ENTRY_OUT && entry != DEAL_ENTRY_INOUT)
      return;
   // ONLY a price exit arms the block -- a STOP-OUT (DEAL_REASON_SL, the K1 fix) or a
   // TAKE-PROFIT (DEAL_REASON_TP, the F2 fix). The F4 maxhold close and a manual/signal close
   // do NOT, because re-entering after those is not the defect fixed here.
   long reason = HistoryDealGetInteger(dealTicket, DEAL_REASON);
   if(reason != DEAL_REASON_SL && reason != DEAL_REASON_TP)
      return;
   datetime sigBar = iTime(InpSymbol, InpTimeframe, 1);
   if(sigBar > 0)
      g_blockSignalBar = sigBar;
  }

double g_peakEquity      = 0.0;
double g_dayStartEquity  = 0.0;
datetime g_lastDayStart  = 0;

int OnInit()
  {
   if(InpSymbol == "")
     {
      Print("InpSymbol must name an instrument");
      return INIT_PARAMETERS_INCORRECT;
     }
   if(InpLookback < 5 || InpLookback > 200)
     {
      PrintFormat("InpLookback %d outside [5, 200]", InpLookback);
      return INIT_PARAMETERS_INCORRECT;
     }
   if(InpAtrMult < 0.1 || InpAtrMult > 10.0)
     {
      PrintFormat("InpAtrMult %.3f outside [0.10, 10.00]", InpAtrMult);
      return INIT_PARAMETERS_INCORRECT;
     }
   if(InpMaxRiskPerTrade <= 0.0 || InpMaxRiskPerTrade > 1.0)
     {
      Print("InpMaxRiskPerTrade must be in (0, 1]");
      return INIT_PARAMETERS_INCORRECT;
     }
   if(InpMaxDrawdown <= 0.0 || InpMaxDrawdown > 1.0)
     {
      Print("InpMaxDrawdown must be in (0, 1]");
      return INIT_PARAMETERS_INCORRECT;
     }
   if(InpMaxDailyLoss <= 0.0 || InpMaxDailyLoss > 1.0)
     {
      Print("InpMaxDailyLoss must be in (0, 1]");
      return INIT_PARAMETERS_INCORRECT;
     }
   if(InpMaxPositions < 1)
     {
      Print("InpMaxPositions must be >= 1");
      return INIT_PARAMETERS_INCORRECT;
     }
   if(InpMaxLot <= 0.0)
     {
      Print("InpMaxLot must be > 0");
      return INIT_PARAMETERS_INCORRECT;
     }
   if(InpMaxHoldingBars < 1)
     {
      PrintFormat("InpMaxHoldingBars %d must be >= 1", InpMaxHoldingBars);
      return INIT_PARAMETERS_INCORRECT;
     }
   g_peakEquity     = AccountInfoDouble(ACCOUNT_EQUITY);
   g_dayStartEquity = g_peakEquity;
   return INIT_SUCCEEDED;
  }

void OnDeinit(const int reason)
  {
   // F4 BOUNDARY-EXIT: if any position is still open when the test window ends, the tester
   // force-closes it and writes 'end of test' on the deal — a carried mark-to-market. Close it
   // here, on strategy logic, so the boundary cannot manufacture a winner. Best-effort: if the
   // tester rejects the request the failed send is logged (see FlattenAll) and reported.
   if(MQLInfoInteger(MQL_TESTER))
      FlattenAll("boundary");
   PrintFormat("deinit reason=%d peak=%.2f", reason, g_peakEquity);
  }

// INVARIANT: deinit-cleanup — release every handle/object created in OnInit.
// This EA creates no indicator handles (the channel and ATR are computed from CopyHigh/CopyLow/
// CopyClose/CopyOpen, which need no handle), so there is nothing to release; the deinit line
// above is the only teardown. If a handle is ever added here, release it in OnDeinit.

// INVARIANT: no-fabricated-metrics — never hardcode a latency, win-rate, Sharpe or profit
// figure. Every number printed by this EA is read from the account at runtime.

void OnTick()
  {
   // ---- once-per-bar work: day rollover and peak tracking -------------
   static datetime lastBar = 0;
   datetime closedBar = iTime(InpSymbol, InpTimeframe, 1);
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

   // ---- F4 BOUNDARY-EXIT: close on strategy logic, never on the boundary ----
   // A maximum holding period is the deterministic exit. Without it MT5's Strategy Tester
   // force-closes the position when the window ends and writes 'end of test' on the deal — a
   // CARRIED mark-to-market at an arbitrary calendar date, not a realised trade. This runs
   // BEFORE the entry gate: a tripped hard limit blocks ENTRIES, it must never block an EXIT.
   if(AnyOwnPositionOverdue())
      FlattenAll("maxhold");

   // ---- the hard gate runs FIRST, for every strategy ------------------
   if(RiskGateBlocks())
      return;
   if(CountOwnPositions() >= InpMaxPositions)
      return;                    // already positioned -> hold (the reference holds at one)

   // ---- K1 CHURN GUARD: no re-entry in the signal bar a stop-out happened on ----
   // `closedBar` is the signal bar the entry decision is read from; while it is still the bar a
   // stop-out armed, the same (failed) signal is on the tape and re-entering it is the measured
   // defect. The block lifts by itself when the next H4 bar closes. Exits above already ran.
   if(closedBar == g_blockSignalBar)
      return;

   // ---- signal on the last CLOSED bar (never the forming one) ---------
   double highestHigh = 0.0, lowestLow = 0.0, atr = 0.0;
   if(!ComputeChannel(highestHigh, lowestLow, atr))
      return;
   double close = iClose(InpSymbol, InpTimeframe, 1);
   if(close <= 0.0)
      return;
   double stopDistance = InpAtrMult * atr;
   if(stopDistance <= 0.0)
      return;

   // ---- THE UNFILTERED BREAKOUT: buy strength, sell weakness ----------
   // No filter is applied here: adding one would confound the signal-vs-instrument experiment.
   if(close > highestHigh)
     {
      double lots = RiskBasedLots(AccountInfoDouble(ACCOUNT_EQUITY),
                                  stopDistance / SymbolInfoDouble(InpSymbol, SYMBOL_POINT));
      if(lots <= 0.0)
         return;
      double px = SymbolInfoDouble(InpSymbol, SYMBOL_ASK);
      double sl = close - stopDistance;             // stop BELOW the long
      // G2 PROFIT EXIT: the take-profit MIRRORS the stop. Same distance, same reference
      // close, opposite side -> risk:reward 1:1 by construction, no new parameter to tune.
      // Before this fix takePrice was 0.0, so the stop was the ONLY price exit the EA had
      // and a realised win was structurally impossible.
      double tp = close + stopDistance;             // take-profit ABOVE the long
      SendEntry(ORDER_TYPE_BUY, lots, px, sl, tp);
      return;
     }

   if(close < lowestLow)
     {
      double lots = RiskBasedLots(AccountInfoDouble(ACCOUNT_EQUITY),
                                  stopDistance / SymbolInfoDouble(InpSymbol, SYMBOL_POINT));
      if(lots <= 0.0)
         return;
      double px = SymbolInfoDouble(InpSymbol, SYMBOL_BID);
      double sl = close + stopDistance;             // stop ABOVE the short
      // G2 PROFIT EXIT: mirror of the stop (see the long branch). 1:1 by construction.
      double tp = close - stopDistance;             // take-profit BELOW the short
      SendEntry(ORDER_TYPE_SELL, lots, px, sl, tp);
      return;
     }
  }
//+------------------------------------------------------------------+
