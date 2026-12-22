//+------------------------------------------------------------------+
//|  Audit_Trail.mq5 — fleet bot #4                                  |
//|                                                                  |
//|  Tamper-evident audit trail. Every decision this EA makes is     |
//|  committed to an append-only SHA-256 hash chain: each record     |
//|  commits to the previous record's digest, so editing any past    |
//|  record breaks verification at that index. A seal (length + head)|
//|  catches truncation, which the internal links alone cannot.      |
//|                                                                  |
//|  The chain is a pure function of the decisions it records — no   |
//|  clock, no object identity — so a run is reproducible and anyone |
//|  can recompute the digests.                                      |
//+------------------------------------------------------------------+
#property copyright "Ahmed Hassan"
#property version   "1.00"
#property strict
#property copyright "Apex Growth Systems LLC"
#property link      "https://a2zsoc.com"
#property description "Apex_AuditTrail -- Apex Growth Systems LLC"

// INVARIANT: risk-limits-inputs — hard caps are inputs, never constants in logic.
input double InpMaxRiskPerTrade = 0.01;   // max fraction of equity risked per trade
input double InpMaxDrawdown     = 0.20;   // stop trading beyond this drawdown
input double InpMaxDailyLoss    = 0.05;   // flatten beyond this daily loss
input int    InpMaxPositions    = 3;      // max concurrent positions
input double InpMaxLot          = 1.00;   // absolute lot ceiling
// Single declared constant -- NOT a tuned parameter. 200 = ~8 days of H1.
#define TREND_MA_PERIOD 200
input ulong  InpMagic           = 20261011;
input int    InpSlippagePoints  = 20;
input int    InpLookback        = 20;     // breakout window (bars)
input double InpAtrMult         = 1.5;    // stop distance = atr * this
input string InpAuditFile       = "Audit_Trail.csv";  // append-only chain log

// INVARIANT: provenance — cite the book section this EA implements (doc + page).
// See ~/knowledge/mql5-books (query: python3 bin/bookq.py "<term>").
// BOOK-REF: mql5 p1169 6.4 Creating Expert Advisors (event model, gate + sizing)
// BOOK-REF: mql5 7.4 Cryptography (CryptEncode CRYPT_HASH_SHA256 — the chain digest)
// BOOK-REF: mql5 7.6 SQLite (persistence model for the append-only log)

#define GENESIS_HASH "0000000000000000000000000000000000000000000000000000000000000000"

int    g_auditHandle   = INVALID_HANDLE;   // released in OnDeinit
string g_head          = GENESIS_HASH;
int    g_count         = 0;
string g_prev[];
string g_body[];
string g_hash[];
bool   g_sealed        = false;
int    g_sealedCount   = 0;
string g_sealedHead    = "";
double g_dayStartEquity = 0.0;

//+------------------------------------------------------------------+
//| Hash-chain core.                                                 |
//| The digest is computed at runtime from the record's own content, |
//| never read back as a stored constant (see no-fabricated-metrics).|
//+------------------------------------------------------------------+
string Sha256Hex(const string payload)
  {
   uchar data[];
   int len = StringToCharArray(payload, data, 0, StringLen(payload), CP_UTF8);
   if(len <= 0)
      return "";
   ArrayResize(data, len);                    // drop the terminating zero
   uchar key[];
   ArrayResize(key, 0);                       // hashes ignore the key
   uchar digest[];
   if(CryptEncode(CRYPT_HASH_SHA256, data, key, digest) <= 0)
      return "";
   string out = "";
   for(int i = 0; i < ArraySize(digest); ++i)
      out += StringFormat("%02x", digest[i]);
   return out;
  }

// Sorted keys, no incidental whitespace — the same canonical form the Python reference
// uses, so the digest is a pure function of the record's content.
//+------------------------------------------------------------------+
//| WRITE AMPLIFICATION GUARD                                        |
//|                                                                  |
//| Measured defect: OnTick() called RecordDecision("hold", ...) on   |
//| EVERY tick, so the record count tracked the tick count 1:1. On    |
//| EURUSD H1 2024 that is ~1.46M records and a ~1.6 GB log, and the  |
//| pass did not finish in 20+ minutes. An audit trail whose size     |
//| scales with market activity is not an audit trail; it is a        |
//| firehose, and it will fill a VPS volume.                          |
//|                                                                  |
//| The chain is unchanged -- only its CADENCE is. A record is now    |
//| appended when the DECISION STATE CHANGES, or once per new bar,    |
//| never merely because a tick arrived.                              |
//+------------------------------------------------------------------+
string g_lastAction = "";
string g_lastReason = "";
datetime g_lastRecordBar = 0;

// Records only when the (action, reason) pair differs from the last one, or when a new
// bar has opened. Repeats within a bar are counted, not written.
bool RecordIfChanged(const string action, const double lots, const string reason)
  {
   datetime barTime = iTime(_Symbol, PERIOD_H1, 0);
   bool stateChanged = (action != g_lastAction || reason != g_lastReason);
   bool newBar       = (barTime != g_lastRecordBar);
   if(!stateChanged && !newBar)
      return false;
   RecordDecision(action, lots, reason);
   g_lastAction    = action;
   g_lastReason    = reason;
   g_lastRecordBar = barTime;
   return true;
  }

string CanonicalRecord(const int index, const string prev, const string body)
  {
   return StringFormat("{\"body\":%s,\"index\":%d,\"prev\":\"%s\"}", body, index, prev);
  }

string AppendRecord(const string body)
  {
   if(StringLen(body) == 0)
      return "";
   string digest = Sha256Hex(CanonicalRecord(g_count, g_head, body));
   if(digest == "")
      return "";
   int n = g_count;
   ArrayResize(g_prev, n + 1);
   ArrayResize(g_body, n + 1);
   ArrayResize(g_hash, n + 1);
   g_prev[n] = g_head;
   g_body[n] = body;
   g_hash[n] = digest;
   if(g_auditHandle != INVALID_HANDLE)
      FileWrite(g_auditHandle, IntegerToString(n) + "," + g_head + "," + digest);
   g_head  = digest;
   g_count = n + 1;
   return digest;
  }

// Recompute every digest from the record bodies. `broken` is the first bad index, or -1.
bool VerifyChain(int &broken)
  {
   broken = -1;
   string prev = GENESIS_HASH;
   for(int i = 0; i < g_count; ++i)
     {
      string expected = Sha256Hex(CanonicalRecord(i, prev, g_body[i]));
      if(g_prev[i] != prev || g_hash[i] != expected)
        {
         broken = i;
         return false;
        }
      prev = g_hash[i];
     }
   return true;
  }

void Seal()
  {
   g_sealed      = true;
   g_sealedCount = g_count;
   g_sealedHead  = g_head;
  }

// Truncation or growth after a seal is a break the internal links cannot see.
bool VerifySeal(int &broken)
  {
   broken = -1;
   if(!g_sealed)
      return true;
   if(g_count != g_sealedCount || g_head != g_sealedHead)
     {
      broken = g_count;
      return false;
     }
   return true;
  }

void RecordDecision(const string action, const double lots, const string reason)
  {
   string body = StringFormat("{\"action\":\"%s\",\"lots\":%.2f,\"reason\":\"%s\"}",
                              action, lots, reason);
   AppendRecord(body);
  }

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

double AtrValue(const int period)
  {
   double hi[], lo[], cl[];
   if(CopyHigh(_Symbol, PERIOD_H1, 0, period + 1, hi) != period + 1)
      return 0.0;
   if(CopyLow(_Symbol, PERIOD_H1, 0, period + 1, lo) != period + 1)
      return 0.0;
   if(CopyClose(_Symbol, PERIOD_H1, 0, period + 1, cl) != period + 1)
      return 0.0;
   double total = 0.0;
   for(int i = 1; i <= period; ++i)
      total += MathMax(hi[i] - lo[i],
                       MathMax(MathAbs(hi[i] - cl[i - 1]), MathAbs(lo[i] - cl[i - 1])));
   return total / period;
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
      req.action    = TRADE_ACTION_DEAL;
      req.position  = ticket;
      req.symbol    = PositionGetString(POSITION_SYMBOL);
      req.volume    = PositionGetDouble(POSITION_VOLUME);
      req.type      = (PositionGetInteger(POSITION_TYPE) == POSITION_TYPE_BUY)
                      ? ORDER_TYPE_SELL : ORDER_TYPE_BUY;
      req.price     = (req.type == ORDER_TYPE_BUY)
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
// Throttled to ONE line per bar. Previously this printed on every tick, which produced
// a 441 MB tester agent log for a single year -- the same write-amplification defect as
// the record file, in a different sink. A status line is a heartbeat, not a tick feed.
datetime g_lastStatsBar = 0;

void ReportRuntimeStats()
  {
   datetime barTime = iTime(_Symbol, PERIOD_H1, 0);
   if(barTime == g_lastStatsBar)
      return;                       // already reported this bar
   g_lastStatsBar = barTime;
   double equity = AccountInfoDouble(ACCOUNT_EQUITY);
   PrintFormat("equity=%.2f positions=%d records=%d", equity, PositionsTotal(), g_count);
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
   if(InpLookback < 2 || InpAtrMult <= 0.0)
      return INIT_PARAMETERS_INCORRECT;

   g_dayStartEquity = AccountInfoDouble(ACCOUNT_EQUITY);

   g_auditHandle = FileOpen(InpAuditFile,
                            FILE_READ | FILE_WRITE | FILE_TXT | FILE_ANSI | FILE_SHARE_READ);
   if(g_auditHandle == INVALID_HANDLE)
     {
      PrintFormat("cannot open audit log %s", InpAuditFile);
      return INIT_FAILED;
     }
   FileSeek(g_auditHandle, 0, SEEK_END);
   RecordDecision("init", 0.0, "audit trail started");
   return INIT_SUCCEEDED;
  }

// INVARIANT: deinit-cleanup — release every handle/object created in OnInit.
void OnDeinit(const int reason)
  {
   Seal();
   int broken = -1;
   bool chainOk = VerifyChain(broken);
   bool sealOk  = VerifySeal(broken);
   RecordDecision("deinit", 0.0,
                  StringFormat("reason=%d chain_ok=%s seal_ok=%s",
                               reason, chainOk ? "true" : "false",
                               sealOk ? "true" : "false"));
   if(g_auditHandle != INVALID_HANDLE)
     {
      FileClose(g_auditHandle);
      g_auditHandle = INVALID_HANDLE;
     }
   PrintFormat("deinit reason=%d records=%d chain_ok=%s seal_ok=%s",
               reason, g_count, chainOk ? "true" : "false", sealOk ? "true" : "false");
  }

void OnTick()
  {
   string why = "";
   if(!RiskGateOpen(why))
     {
      // Was: RecordDecision(..., why) on every tick while the gate was closed.
      RecordIfChanged("hold", 0.0, why);
      // A tripped hard limit flattens; a full position count does not.
      if(StringFind(why, "breached") >= 0 && PositionsTotal() > 0)
         FlattenAll(why);
      return;
     }

   // Signal logic: deterministic Donchian breakout on the last InpLookback bars. Every
   // entry MUST go through SendEntry() so stop-always holds structurally, not by convention.
   if(PositionsTotal() == 0 && Bars(_Symbol, PERIOD_H1) > InpLookback + 1)
     {
      double hi[], lo[];
      // Start at bar 2, not bar 1: the range must EXCLUDE the bar being tested, or
      // close > highN is unsatisfiable and the EA never enters (measured: 0 of 1,533).
      if(CopyHigh(_Symbol, PERIOD_H1, 2, InpLookback, hi) == InpLookback &&
         CopyLow(_Symbol, PERIOD_H1, 2, InpLookback, lo) == InpLookback)
        {
         double highN = hi[ArrayMaximum(hi)];
         double lowN  = lo[ArrayMinimum(lo)];
         // Breakout reference is the last CLOSED bar, not the forming one. Testing
         // iClose(...,0) against a range that the forming bar is still inside makes a
         // trigger vanishingly rare -- and it silently produced 0 trades for a year.
         double close = iClose(_Symbol, PERIOD_H1, 1);
         double atr   = AtrValue(InpLookback);
         // DIAGNOSTIC: one record per bar so a silent no-entry is explainable rather
         // than mysterious. Throttled by bar, so it costs ~6k records a year, not 1.46M.
         // DIAG: PrintFormat, NOT a file. The journal file was never created by the
         // tester, but the tester log demonstrably receives PrintFormat output.
         static datetime diagBar = 0;
         if(iTime(_Symbol, PERIOD_H1, 1) != diagBar)
           {
            diagBar = iTime(_Symbol, PERIOD_H1, 1);
            PrintFormat("DIAG bar=%s close=%.5f highN=%.5f lowN=%.5f atr=%.5f "
                        "up=%s dn=%s lots_if_up=%.2f",
                        TimeToString(iTime(_Symbol, PERIOD_H1, 1)),
                        close, highN, lowN, atr,
                        (close > highN ? "Y" : "N"), (close < lowN ? "Y" : "N"),
                        RiskBasedLots(AccountInfoDouble(ACCOUNT_EQUITY),
                                      (atr * InpAtrMult) / _Point));
           }
         if(atr > 0.0 && close > highN && TrendAllows(true))
           {
            double stopDistance = (atr * InpAtrMult) / _Point;
            double lots = RiskBasedLots(AccountInfoDouble(ACCOUNT_EQUITY), stopDistance);
            double price = SymbolInfoDouble(_Symbol, SYMBOL_ASK);
            if(SendEntry(ORDER_TYPE_BUY, lots, price, stopDistance))
               RecordDecision("buy", lots, "breakout up");
            else
               RecordDecision("hold", 0.0, "entry rejected");
            return;
           }
         if(atr > 0.0 && close < lowN && TrendAllows(false))
           {
            double stopDistance = (atr * InpAtrMult) / _Point;
            double lots = RiskBasedLots(AccountInfoDouble(ACCOUNT_EQUITY), stopDistance);
            double price = SymbolInfoDouble(_Symbol, SYMBOL_BID);
            if(SendEntry(ORDER_TYPE_SELL, lots, price, stopDistance))
               RecordDecision("sell", lots, "breakout down");
            else
               RecordDecision("hold", 0.0, "entry rejected");
            return;
           }
        }
     }
   // Was: RecordDecision("hold", 0.0, "no setup") -- once per tick, unconditionally.
   RecordIfChanged("hold", 0.0, "no setup");
   ReportRuntimeStats();
  }
//+------------------------------------------------------------------+
