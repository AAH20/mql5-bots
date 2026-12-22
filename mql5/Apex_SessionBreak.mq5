//+------------------------------------------------------------------+
//|  Apex_SessionBreak.mq5 — fleet bot (Apex Growth Systems LLC)      |
//|                                                                  |
//|  OPENING-RANGE BREAKOUT — the edge is in the SESSION OPEN, not    |
//|  in the candle.                                                   |
//|                                                                  |
//|  WHY THIS BOT EXISTS: every other strategy in this fleet is a     |
//|  function of a PRICE PATTERN (a Donchian channel, a Bollinger      |
//|  band, an imbalanced book), so their entries cluster on the same  |
//|  bars and their P&L is correlated. This one is CLOCK-driven.      |
//|                                                                  |
//|  CONTRACT: a session is an (open_hour .. open_hour+8) window in    |
//|  server time. The EA records the high/low of the first             |
//|  InpRangeBars in-session bars — the OPENING RANGE — and enters     |
//|  on a close beyond it: a close ABOVE the range high -> BUY, a      |
//|  close BELOW the range low -> SELL, a close INSIDE -> hold. The    |
//|  stop sits InpAtrMult x ATR beyond the entry, the MIRRORED         |
//|  take-profit the same distance on the other side of it, and a time |
//|  stop flattens the position after InpHoldBars bars. NO more than   |
//|  ONE breakout per session direction (no same-session re-entry).    |
//|                                                                  |
//|  The hour is read from the BAR's own time (iTime/TimeHour), never  |
//|  from a wall clock: a strategy whose thesis is the clock cannot be |
//|  tested if it reads the clock.                                     |
//+------------------------------------------------------------------+
// INVARIANT: no-martingale — recovery/grid/martingale is forbidden. This EA takes ONE
// position per session direction with an explicit stop; it never adds to a loser.
#property copyright "Apex Growth Systems LLC"
#property link      "https://a2zsoc.com"
#property version   "1.00"
#property strict
#property description "Apex_SessionBreak -- clock-gated opening-range breakout"

// INVARIANT: risk-limits-inputs — hard caps are inputs, never constants in logic.
input double InpMaxRiskPerTrade = 0.01;   // max fraction of equity risked per trade
input double InpMaxDrawdown     = 0.20;   // stop trading beyond this drawdown
input double InpMaxDailyLoss    = 0.05;   // flatten beyond this daily loss
input int    InpMaxPositions    = 3;      // max concurrent positions
input double InpMaxLot          = 1.00;   // absolute lot ceiling

input int    InpOpenHour        = 8;      // session open hour (server time)
input int    InpSessionHours    = 8;      // session window length, in hours (2-24)
input int    InpRangeBars       = 3;      // opening-range length, in bars
input double InpAtrMult         = 1.5;    // stop distance = atr * this
input int    InpHoldBars        = 6;      // time stop after this many bars
input bool   InpMirroredTarget  = true;   // entry carries the mirrored take-profit
input ulong  InpMagic           = 20261014;
input int    InpSlippagePoints  = 20;
// FORWARD-TEST INSTRUMENTATION (added 2026-10-21, before any forward fill existed).
// The pre-registered hypothesis and every frozen parameter are UNCHANGED; this only records
// the fills the forward gate must read. Guarded off in the Strategy Tester so no backtest
// run is altered by it.
input bool   InpForwardJournal  = true;    // write closed fills to MQL5/Files
input string InpJournalFile     = "apex_forward_fills.csv";  // one row per closing deal

// INVARIANT: provenance — cite the book section this EA implements (doc + page).
// See ~/knowledge/mql5-books (query: python3 bin/bookq.py "<term>").
// BOOK-REF: mql5 p1169 6.4 Creating Expert Advisors (event model, gate + sizing)
// BOOK-REF: mql5 6.4.7 OrderCalcMargin p1178 (margin cap before every entry)
// BOOK-REF: mql5 6.2 Technical Indicators / timeseries access (iTime/CopyHigh/CopyLow)
// BOOK-REF: src/mql5bots/session_break.py — opening-range breakout, time-based session model
//          (the Python reference this EA mirrors; hour = bar.time // 3600, session [open, open+8))

// Session policy bounds — mirror session_break.py's _check() ranges.
#define SESSION_HOURS_MIN 2
#define SESSION_HOURS_MAX 24
#define OPEN_HOUR_MIN   0
#define OPEN_HOUR_MAX   (24 - InpSessionHours)
#define RANGE_BARS_MIN  1
#define RANGE_BARS_MAX  (InpSessionHours - 1)
#define ATR_MULT_MIN    0.1
#define ATR_MULT_MAX    50.0
#define HOLD_BARS_MIN   1
#define HOLD_BARS_MAX   2000

#define ATR_LOOKBACK      14
#define RANGE_SCAN_BARS   32
#define SECONDS_PER_HOUR  3600
#define SECONDS_PER_DAY   86400

//+------------------------------------------------------------------+
//| Session clock — derived from a BAR's time, never a wall clock.     |
//+------------------------------------------------------------------+
// hour(bar) = (bar.time // 3600) % 24, a pure function of the bar.
// The hour is decoded straight off the bar's timestamp in server time — the MT5 session
// clock — never a wall clock. MQL5 has no MQL4-style TimeHour(); use TimeToStruct.
int HourOfBar(const datetime barTime)
  {
   MqlDateTime dt;
   TimeToStruct(barTime, dt);
   return dt.hour;
  }

// Half-open membership: open_hour <= hour < open_hour + SESSION_HOURS. No wrap.
bool InSession(const int hour)
  {
   return (hour >= InpOpenHour && hour < InpOpenHour + InpSessionHours);
  }

// bar.time // 86400 — the same day index the Python reference uses.
long SessionDay(const datetime barTime)
  {
   return (long)barTime / (long)SECONDS_PER_DAY;
  }

//+------------------------------------------------------------------+
//| OPENING RANGE — high/low of the FIRST InpRangeBars in-session bars |
//| of the signal bar's day. None until that many exist (mirrors        |
//| SessionBreak._opening_range).                                       |
//+------------------------------------------------------------------+
bool OpeningRange(const datetime signalTime, double &rangeHigh, double &rangeLow)
  {
   datetime tm[];
   double   hi[], lo[];
   if(CopyTime(_Symbol, PERIOD_H1, 2, RANGE_SCAN_BARS, tm) != RANGE_SCAN_BARS)
      return false;
   if(CopyHigh(_Symbol, PERIOD_H1, 2, RANGE_SCAN_BARS, hi) != RANGE_SCAN_BARS)
      return false;
   if(CopyLow(_Symbol, PERIOD_H1, 2, RANGE_SCAN_BARS, lo) != RANGE_SCAN_BARS)
      return false;
   // index 0 == most recent (highest shift) after ArraySetAsSeries(...,true).
   ArraySetAsSeries(tm, true);
   ArraySetAsSeries(hi, true);
   ArraySetAsSeries(lo, true);

   long day = SessionDay(signalTime);
   int  idx[];
   ArrayResize(idx, 0);
   // Walk oldest -> newest so `idx` is in ascending time order, exactly like
   // sorted(in_session, key=time) in the reference.
   for(int k = RANGE_SCAN_BARS - 1; k >= 0; k--)
     {
      if(SessionDay(tm[k]) != day)
         continue;
      if(!InSession(HourOfBar(tm[k])))
         continue;
      int n = ArraySize(idx);
      ArrayResize(idx, n + 1);
      idx[n] = k;
     }
   if(ArraySize(idx) < InpRangeBars)
      return false;                     // opening range not yet formed

   rangeHigh = -DBL_MAX;
   rangeLow  =  DBL_MAX;
   for(int i = 0; i < InpRangeBars; i++)
     {
      int k = idx[i];
      if(hi[k] > rangeHigh)
         rangeHigh = hi[k];
      if(lo[k] < rangeLow)
         rangeLow = lo[k];
     }
   return true;
  }

//+------------------------------------------------------------------+
//| Average true range over the last `period` CLOSED bars preceding the |
//| signal bar. Mirrors session_break._atr (prev_close walks bar to bar).|
//+------------------------------------------------------------------+
double AtrValue(const int period)
  {
   double hi[], lo[], cl[], op[];
   int need = period + 1;               // period history bars + the newest close
   if(CopyHigh(_Symbol, PERIOD_H1, 1, need, hi) != need)
      return 0.0;
   if(CopyLow(_Symbol, PERIOD_H1, 1, need, lo) != need)
      return 0.0;
   if(CopyClose(_Symbol, PERIOD_H1, 1, need, cl) != need)
      return 0.0;
   if(CopyOpen(_Symbol, PERIOD_H1, 1, need, op) != need)
      return 0.0;
   ArraySetAsSeries(hi, true);
   ArraySetAsSeries(lo, true);
   ArraySetAsSeries(cl, true);
   ArraySetAsSeries(op, true);
   // history window = shifts [2 .. period+1]; index 0 == shift 1 (newest).
   // Ascending time: index `period` (oldest, shift period+1) down to index 1 (shift 2).
   double total = 0.0;
   double prevClose = op[period];       // window[0].open in the reference
   for(int k = period; k >= 1; k--)
     {
      double tr = MathMax(hi[k] - lo[k],
                  MathMax(MathAbs(hi[k] - prevClose), MathAbs(lo[k] - prevClose)));
      total += tr;
      prevClose = cl[k];
     }
   return total / (double)period;
  }

//+------------------------------------------------------------------+
//| RISK SIZING -- bounded by the risk budget AND by available margin  |
//|                                                                    |
//| Mirror of the fleet sizing policy: raw = equity*risk / (stop*tick) |
//| then MathMin(raw, MarginCapLots) and MathMin(raw, InpMaxLot). Risk- |
//| based sizing alone is unbounded at 1:1 leverage, so the broker's    |
//| own margin figure (OrderCalcMargin) is the second cap.              |
//+------------------------------------------------------------------+
double MarginCapLots(const double equity)
  {
   double freeMargin = AccountInfoDouble(ACCOUNT_MARGIN_FREE);
   if(freeMargin <= 0.0)
      freeMargin = equity;
   if(freeMargin <= 0.0)
      return 0.0;
   double px = SymbolInfoDouble(_Symbol, SYMBOL_ASK);
   if(px <= 0.0)
      return 0.0;
   double budget = freeMargin * 0.90;         // room for commission/swap/gap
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
      return 0.0;                              // never size on a zero stop
   double tickValue = SymbolInfoDouble(_Symbol, SYMBOL_TRADE_TICK_VALUE);
   if(tickValue <= 0.0)
      return 0.0;
   double lots = (equity * InpMaxRiskPerTrade) / (stopDistancePoints * tickValue);
   double step = SymbolInfoDouble(_Symbol, SYMBOL_VOLUME_STEP);
   if(step > 0.0)
      lots = MathFloor(lots / step) * step;
   double minLot = SymbolInfoDouble(_Symbol, SYMBOL_VOLUME_MIN);
   lots = MathMin(lots, MarginCapLots(equity));  // never ask for unfundable size
   lots = MathMin(lots, InpMaxLot);              // never exceed the declared lot ceiling
   lots = MathMin(lots, SymbolInfoDouble(_Symbol, SYMBOL_VOLUME_MAX));
   return (lots < minLot) ? 0.0 : lots;
  }

//+------------------------------------------------------------------+
//| HARD RISK GATE — consulted before any entry is proposed.           |
//+------------------------------------------------------------------+
// INVARIANT: risk-gate — every entry passes this gate before OrderSend.
bool RiskGateBlocks()
  {
   double equity     = AccountInfoDouble(ACCOUNT_EQUITY);
   double dayStartEq = g_dayStartEquity;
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
//| The single ORDER SENDER. Every deal — entry OR close — goes here.  |
//|                                                                    |
//| WHY `position` EXISTS (WAVE_FIX2 unit G4). This tester's account is |
//| a HEDGING account: two opposite positions are held at once (the    |
//| archived reports prove it — a sell and a buy are each closed 'out'  |
//| separately). On a hedging account a TRADE_ACTION_DEAL that names NO |
//| position is a NEW POSITION even when its volume equals an open      |
//| opposite position's, so the close path below used to OPEN a naked   |
//| hedged position instead of closing anything. That is the measured   |
//| defect: the time stop "never fired" (0 of 21 exits), the trade it   |
//| meant to flatten was left to its stop or to the end of the test,    |
//| the accidental position carried NO stop (a close passes 0.0), and   |
//| the pair then blocked OnTick for the rest of the year. Naming the   |
//| ticket is what makes a close a close. 0 == an ENTRY, never a close. |
//|                                                                    |
//| WHY `takePrice` EXISTS (WAVE_FIX3 unit K4). The bot shipped ONE     |
//| price exit — the stop — and one CLOCK exit. Measured on its own     |
//| realised book (1,401 trades, EURUSD H1, 2019-2024, this tester):    |
//| 818 of 1,401 exits (58.4%) were the full InpAtrMult x ATR stop      |
//| loss, and the ONLY way a trade could win was to survive to the      |
//| clock (583 exits, mean +19.84 pips). Against a 34.6% win rate and a |
//| realised payoff of 1.30:1 the book needs 43.5% to break even and    |
//| achieved 41.6%: a profit that can ONLY arrive at the clock is not a |
//| profit exit at all — the market is never asked for it. The mirrored |
//| target is therefore an ORDER FIELD, not a second order: same        |
//| OrderSend, same one call site. A close passes 0.0, exactly as it    |
//| passes a zero stop, because a closing deal carries neither.         |
//+------------------------------------------------------------------+
bool SendDeal(const ENUM_ORDER_TYPE type, const double lots,
              const double price, const double stopPrice,
              const ulong position = 0, const double takePrice = 0.0)
  {
   MqlTradeRequest req;
   MqlTradeResult  res;
   ZeroMemory(req);
   ZeroMemory(res);
   req.action    = TRADE_ACTION_DEAL;
   req.symbol    = _Symbol;
   req.volume    = lots;
   req.type      = type;
   req.price     = price;
   req.sl        = stopPrice;   // entries carry it non-zero; the close passes 0.0
   req.tp        = takePrice;   // entries carry the mirrored target; the close passes 0.0
   req.position  = position;    // 0 on an entry; the ticket on a CLOSE (hedging account)
   req.deviation = InpSlippagePoints;
   req.magic     = InpMagic;
   req.comment   = "Apex_SessionBreak";
   req.type_filling = SupportedFillingMode(req.symbol);   // fill-mode contract: never ask for FOK blindly
   if(!OrderSend(req, res) || res.retcode != TRADE_RETCODE_DONE)
     {
      PrintFormat("send failed retcode=%d", res.retcode);
      return false;
     }
   return true;
  }

// INVARIANT: stop-always — no ENTRY is sent without a non-zero stop loss, and the stop must be on
// the correct side of the entry price: a BUY's stop strictly below it, a SELL's strictly above.
// INVARIANT: target-always — an entry carries its mirrored profit target, and that target must sit
// on the PROFIT side of the entry price (a BUY's above it, a SELL's below). A target on the wrong
// side is not a target: the server rejects the whole order, so the trade that would be SENT is not
// the trade the rule specifies. Both legs are refused here for the same reason — "every entry
// carries a stop AND a target" is true of the ORDER THAT IS SENT, not merely of the request.
// The target is MIRRORED about the same entry reference the stop uses (the signal bar's close),
// so the two legs are symmetric in the EA's own terms and the stop's own geometry is unchanged.
bool SendEntry(const ENUM_ORDER_TYPE type, const double lots,
               const double price, const double stopPrice, const double takePrice)
  {
   if(lots <= 0.0 || stopPrice <= 0.0)
      return false;              // no volume or no stop -> no entry, ever
   // A stop on the WRONG side is not a stop. The server rejects such an order; refusing it here
   // keeps "every entry carries a stop" true of the ORDER THAT IS SENT, not merely of the
   // request, so the EA can never be positioned believing it is protected when it is not.
   if(type == ORDER_TYPE_BUY && stopPrice >= price)
      return false;
   if(type == ORDER_TYPE_SELL && stopPrice <= price)
      return false;
   // WAVE_PARAMS: the mirrored target is an INPUT now. With InpMirroredTarget = false the entry
   // carries the stop and no profit target, and the position leaves the book on the time stop
   // alone. The invariant above still holds for every entry that DOES carry a target, and the
   // SHIPPED default is true, so the shipped order is byte-for-byte what it was.
   if(InpMirroredTarget)
     {
      if(takePrice <= 0.0)
         return false;           // no target -> no entry, on the same terms as no stop
      if(type == ORDER_TYPE_BUY && takePrice <= price)
         return false;           // a BUY's target must be ABOVE the fill
      if(type == ORDER_TYPE_SELL && takePrice >= price)
         return false;           // a SELL's target must be BELOW the fill
      return SendDeal(type, lots, price, stopPrice, 0, takePrice);   // position 0: an entry
     }
   return SendDeal(type, lots, price, stopPrice, 0, 0.0);   // time-stop exit only
  }

// INVARIANT: close-names-its-position — a close passes the position's own ticket, so on a hedging
// account it CLOSES that position instead of opening an opposite one.
// The time stop flattens what we own; a closing deal needs no stop of its own.
void CloseOwnPositions()
  {
   for(int i = PositionsTotal() - 1; i >= 0; i--)
     {
      ulong ticket = PositionGetTicket(i);
      if(ticket == 0)
         continue;
      if(PositionGetInteger(POSITION_MAGIC) != (long)InpMagic)
         continue;
      string sym  = PositionGetString(POSITION_SYMBOL);
      long   ptyp = PositionGetInteger(POSITION_TYPE);
      double vol  = PositionGetDouble(POSITION_VOLUME);
      ENUM_ORDER_TYPE opposite = (ptyp == POSITION_TYPE_BUY) ? ORDER_TYPE_SELL : ORDER_TYPE_BUY;
      double px = (opposite == ORDER_TYPE_BUY) ? SymbolInfoDouble(sym, SYMBOL_ASK)
                                               : SymbolInfoDouble(sym, SYMBOL_BID);
      SendDeal(opposite, vol, px, 0.0, ticket);
     }
  }

//+------------------------------------------------------------------+
// FORWARD JOURNAL: append-only CSV of closing deals. No behaviour depends on it.
int      g_journal      = INVALID_HANDLE;
ulong    g_lastDealTicket = 0;

void JournalOpen()
  {
   if(!InpForwardJournal)
      return;
   if(MQLInfoInteger(MQL_TESTER))
      return;                       // a backtest must not write forward evidence
   g_journal = FileOpen(InpJournalFile,
                        FILE_READ | FILE_WRITE | FILE_CSV | FILE_ANSI | FILE_SHARE_READ,
                        '\t');
   if(g_journal == INVALID_HANDLE)
     {
      PrintFormat("journal open failed err=%d", GetLastError());
      return;
     }
   FileSeek(g_journal, 0, SEEK_END);
   if(FileTell(g_journal) == 0)
      FileWrite(g_journal, "close_time", "symbol", "magic", "position_id", "deal",
                "type", "volume", "price", "profit", "swap", "commission", "comment");
  }

void JournalClose()
  {
   if(g_journal != INVALID_HANDLE)
     {
      FileFlush(g_journal);
      FileClose(g_journal);
      g_journal = INVALID_HANDLE;
     }
  }

void JournalFill(ulong ticket)
  {
   if(g_journal == INVALID_HANDLE)
      return;
   if(!HistoryDealSelect(ticket))
      return;
   if(HistoryDealGetInteger(ticket, DEAL_MAGIC) != (long)InpMagic)
      return;
   FileWrite(g_journal,
             TimeToString((datetime)HistoryDealGetInteger(ticket, DEAL_TIME),
                          TIME_DATE | TIME_SECONDS),
             HistoryDealGetString(ticket, DEAL_SYMBOL),
             IntegerToString(HistoryDealGetInteger(ticket, DEAL_MAGIC)),
             IntegerToString(HistoryDealGetInteger(ticket, DEAL_POSITION_ID)),
             IntegerToString(HistoryDealGetInteger(ticket, DEAL_TICKET)),
             IntegerToString(HistoryDealGetInteger(ticket, DEAL_TYPE)),
             DoubleToString(HistoryDealGetDouble(ticket, DEAL_VOLUME), 2),
             DoubleToString(HistoryDealGetDouble(ticket, DEAL_PRICE),
                            (int)SymbolInfoInteger(_Symbol, SYMBOL_DIGITS)),
             DoubleToString(HistoryDealGetDouble(ticket, DEAL_PROFIT), 2),
             DoubleToString(HistoryDealGetDouble(ticket, DEAL_SWAP), 2),
             DoubleToString(HistoryDealGetDouble(ticket, DEAL_COMMISSION), 2),
             HistoryDealGetString(ticket, DEAL_COMMENT));
   FileFlush(g_journal);
  }

// Every closing deal arrives here. Entries and exits are both DEAL_ADD, so the journal records
// both; the forward gate pairs them by position_id and reads the exit row's profit.
void OnTradeTransaction(const MqlTradeTransaction &trans,
                        const MqlTradeRequest &request,
                        const MqlTradeResult &result)
  {
   if(trans.type != TRADE_TRANSACTION_DEAL_ADD)
      return;
   g_lastDealTicket = trans.deal;
   JournalFill(trans.deal);
  }

double g_peakEquity     = 0.0;
double g_dayStartEquity = 0.0;
datetime g_lastDayStart = 0;
datetime g_entryTime    = 0;      // bar time of the last entry, for the time stop
long   g_lastLongDay    = -1;     // session day of the last BUY  (no same-session re-entry)
long   g_lastShortDay   = -1;     // session day of the last SELL

int OnInit()
  {
   if(InpOpenHour < OPEN_HOUR_MIN || InpOpenHour > OPEN_HOUR_MAX)
     {
      PrintFormat("InpOpenHour %d outside [%d, %d]", InpOpenHour, OPEN_HOUR_MIN, OPEN_HOUR_MAX);
      return INIT_PARAMETERS_INCORRECT;
     }
   if(InpSessionHours < SESSION_HOURS_MIN || InpSessionHours > SESSION_HOURS_MAX)
     {
      PrintFormat("InpSessionHours %d outside [%d, %d]",
                  InpSessionHours, SESSION_HOURS_MIN, SESSION_HOURS_MAX);
      return INIT_PARAMETERS_INCORRECT;
     }
   if(InpRangeBars < RANGE_BARS_MIN || InpRangeBars > RANGE_BARS_MAX)
     {
      PrintFormat("InpRangeBars %d outside [%d, %d]", InpRangeBars, RANGE_BARS_MIN, RANGE_BARS_MAX);
      return INIT_PARAMETERS_INCORRECT;
     }
   if(InpAtrMult < ATR_MULT_MIN || InpAtrMult > ATR_MULT_MAX)
     {
      PrintFormat("InpAtrMult %.3f outside [%.2f, %.2f]", InpAtrMult, ATR_MULT_MIN, ATR_MULT_MAX);
      return INIT_PARAMETERS_INCORRECT;
     }
   if(InpHoldBars < HOLD_BARS_MIN || InpHoldBars > HOLD_BARS_MAX)
     {
      PrintFormat("InpHoldBars %d outside [%d, %d]", InpHoldBars, HOLD_BARS_MIN, HOLD_BARS_MAX);
      return INIT_PARAMETERS_INCORRECT;
     }
   g_peakEquity     = AccountInfoDouble(ACCOUNT_EQUITY);
   g_dayStartEquity = g_peakEquity;
   g_entryTime      = 0;
   g_lastLongDay    = -1;
   g_lastShortDay   = -1;
   g_lastDealTicket = 0;
   JournalOpen();
   return INIT_SUCCEEDED;
  }

void OnDeinit(const int reason)
  {
   JournalClose();
   PrintFormat("deinit reason=%d peak=%.2f", reason, g_peakEquity);
  }

// INVARIANT: deinit-cleanup — release every handle/object created in OnInit.
// This EA creates no indicator handles (ATR and the opening range are computed from
// CopyHigh/CopyLow/CopyClose/CopyOpen/CopyTime, which need no handle), so there is nothing
// to release; the deinit line above is the only teardown. If a handle is ever added, release
// it here.

// INVARIANT: no-fabricated-metrics — never hardcode a latency, win-rate, Sharpe or profit
// figure. Every number printed by this EA is read from the account at runtime.

void OnTick()
  {
   datetime signalTime = iTime(_Symbol, PERIOD_H1, 1);   // last CLOSED bar
   if(signalTime <= 0)
      return;

   // ---- once-per-bar work: day rollover and peak tracking -------------
   static datetime lastBar = 0;
   bool isNewBar = (signalTime != lastBar);
   if(isNewBar)
     {
      lastBar = signalTime;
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

   // The time stop must be able to fire WHILE positioned, so it is checked before the
   // flat-market signal path.
   if(CountOwnPositions() > 0)
     {
      datetime nowBar = iTime(_Symbol, PERIOD_H1, 0);
      if(g_entryTime > 0
         && (long)(nowBar - g_entryTime) >= (long)InpHoldBars * SECONDS_PER_HOUR)
        {
         CloseOwnPositions();
         g_entryTime = 0;
        }
      return;
     }
   if(CountOwnPositions() >= InpMaxPositions)
      return;

   // ---- evaluate the signal once per closed bar ----------------------
   if(!isNewBar)
      return;

   // Clock gate: the edge is WHEN, so a breakout outside the session is ignored.
   if(!InSession(HourOfBar(signalTime)))
      return;

   double rangeHigh = 0.0, rangeLow = 0.0;
   if(!OpeningRange(signalTime, rangeHigh, rangeLow))
      return;                              // opening range not yet formed
   double atr = AtrValue(ATR_LOOKBACK);
   if(atr <= 0.0)
      return;                              // no volatility estimate
   double stopDistance = InpAtrMult * atr;
   if(stopDistance <= 0.0)
      return;                              // zero stop distance

   double close = iClose(_Symbol, PERIOD_H1, 1);
   long   day   = SessionDay(signalTime);

   if(close > rangeHigh)
     {
      if(g_lastLongDay == day)
         return;                           // one breakout per session direction: long done
      double lots = RiskBasedLots(AccountInfoDouble(ACCOUNT_EQUITY), stopDistance / _Point);
      if(lots <= 0.0)
         return;
      double px = SymbolInfoDouble(_Symbol, SYMBOL_ASK);
      // The two price legs are MIRRORED about the signal bar's close — the same reference the
      // stop already uses — so the target costs no new parameter and the stop's own measured
      // geometry is untouched. (WAVE_FIX3 K4: a profit that can only arrive at the clock is not
      // a profit exit; 58.4% of this book's exits were the full stop loss and the only winners
      // were the ones that survived to the clock.)
      if(SendEntry(ORDER_TYPE_BUY, lots, px, close - stopDistance, close + stopDistance))
        {
         g_lastLongDay = day;
         g_entryTime   = signalTime;
        }
      return;
     }

   if(close < rangeLow)
     {
      if(g_lastShortDay == day)
         return;                           // one breakout per session direction: short done
      double lots = RiskBasedLots(AccountInfoDouble(ACCOUNT_EQUITY), stopDistance / _Point);
      if(lots <= 0.0)
         return;
      double px = SymbolInfoDouble(_Symbol, SYMBOL_BID);
      if(SendEntry(ORDER_TYPE_SELL, lots, px, close + stopDistance, close - stopDistance))
        {
         g_lastShortDay = day;
         g_entryTime    = signalTime;
        }
      return;
     }
   // inside the opening range -> hold
  }
//+------------------------------------------------------------------+
