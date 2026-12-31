//+------------------------------------------------------------------+
//|  Apex_OptimalExecutionScheduler.mq5                              |
//|  Work one user-approved parent order over a chosen window using  |
//|  a hyperbolic Almgren-Chriss schedule. Preview before start.      |
//|  This is an execution utility, not a signal or a strategy.       |
//+------------------------------------------------------------------+
#property copyright "Apex Growth Systems LLC"
#property version   "1.00"
#property strict
#property description "Parent-order execution scheduler: Almgren-Chriss slice preview, confirmed start, slice stop and price limit."

#define UI_FONT    "Consolas"
#define UI_BG      C'18,20,26'
#define UI_BORDER  C'96,104,124'
#define UI_TITLE   C'240,243,250'
#define UI_LABEL   C'160,170,192'
#define UI_VALUE   C'228,233,242'
#define UI_ABSENT  C'196,158,94'
#define UI_ACCENT  C'94,158,255'
#define UI_NEG     C'242,54,69'
#define UI_POS     C'8,153,129'
#define UI_MUTED   C'126,134,154'
#define UI_BTN_OFF C'38,42,54'
#define UI_BTN_ON  C'58,106,176'

#define MAX_SLICES 64
#define ROW_COUNT  9
#define ROW_H      20
#define PAD_X      14
#define PAD_Y      10
#define TITLE_H    24
#define BTN_H      24
#define GAP        8
#define PANEL_W    490
#define PANEL_H    (PAD_Y + TITLE_H + ROW_COUNT * ROW_H + GAP + BTN_H + PAD_Y + 18)

// INVARIANT: risk-limits-inputs — every cap is an input, never a constant in logic.
input bool   InpBuy                  = true;   // true = buy side, false = sell side
input double InpTotalLots            = 0.30;   // parent volume, lots
input int    InpSlices               = 5;      // number of child slices
input int    InpDurationSeconds      = 300;    // working window, seconds
input int    InpStartDelaySeconds    = 5;      // delay after START, seconds
input double InpUrgency              = 1.0;    // kappa (0 = even slices, higher = front-loaded)
input double InpMaxSliceLots         = 0.10;   // max volume per child order, lots
input double InpPriceLimitPoints     = 200.0;  // max adverse move from reference, points
input double InpStopPoints           = 200.0;  // protective stop on each child order, points
input double InpMaxRiskPerTrade      = 0.01;   // declared risk envelope fraction (display/context)
input double InpMaxDrawdown          = 0.20;   // stop scheduling beyond this drawdown
input double InpMaxLot               = 1.00;   // absolute lot ceiling
input int    InpMaxPositions         = 3;      // max concurrent positions
input double InpMaxPositionLots      = 1.00;   // max open lots for this symbol
input int    InpSlippagePoints       = 30;     // max deviation, points
input long   InpMagic                = 20261232; // child order magic
input int    InpPanelX               = 12;     // panel left offset, pixels
input int    InpPanelY               = 20;     // panel top offset, pixels

// INVARIANT: provenance — cite the book sections this utility implements.
// BOOK-REF: mql5 p1169 6.4 Creating Expert Advisors
// BOOK-REF: mql5 p1178 6.4.7 Margin calculation for a future order: OrderCalcMargin
// BOOK-REF: mql5 p1616 7.1.10 Application of graphic resources in trading
// BOOK-REF: mql5 p960 5.8.11 Defining anchor point on the object

// INVARIANT: no-martingale — each slice is a fixed, pre-computed part of one parent order;
// there is no recovery, grid or doubling logic.
// INVARIANT: risk-gate — every child passes RiskGateOpen() before SendEntry().
// INVARIANT: stop-always — SendEntry() refuses non-positive stop distance and sets a
// non-zero protective stop on every child.
// INVARIANT: no-fabricated-metrics — sent volume, skipped count and state come from the
// actual execution state; values that cannot be computed are shown as NOT MEASURED.
// INVARIANT: deinit-cleanup — OnDeinit kills the timer and deletes every prefixed object.

const string NOT_MEASURED = "NOT MEASURED";
string g_prefix = "";
int    g_state = 0;             // 0 idle, 1 preview, 2 running, 3 done, 4 stopped
int    g_n = 0;
double g_sliceLots[MAX_SLICES];
datetime g_sliceTimes[MAX_SLICES];
double g_totalNorm = 0.0;
double g_sentVolume = 0.0;
int    g_nextSlot = 0;
int    g_skipped = 0;
double g_refPrice = 0.0;
string g_lastResult = "READY";

string StateName()
  {
   if(g_state == 1) return "PREVIEW";
   if(g_state == 2) return "RUNNING";
   if(g_state == 3) return "DONE";
   if(g_state == 4) return "STOPPED";
   return "IDLE";
  }

string Fmt(const double v) { return DoubleToString(v, 2); }

string Trunc(const string s, const int n)
  {
   if(StringLen(s) <= n) return s;
   return StringSubstr(s, 0, n - 1) + "~";
  }

//+------------------------------------------------------------------+
//| Object helpers                                                   |
//+------------------------------------------------------------------+
void MakeLabel(const string name, const int x, const int y, const int size,
               const color clr, const string text)
  {
   if(ObjectFind(0, name) < 0)
      ObjectCreate(0, name, OBJ_LABEL, 0, 0, 0);
   ObjectSetInteger(0, name, OBJPROP_CORNER, CORNER_LEFT_UPPER);
   ObjectSetInteger(0, name, OBJPROP_XDISTANCE, x);
   ObjectSetInteger(0, name, OBJPROP_YDISTANCE, y);
   ObjectSetInteger(0, name, OBJPROP_FONTSIZE, size);
   ObjectSetString(0, name, OBJPROP_FONT, UI_FONT);
   ObjectSetInteger(0, name, OBJPROP_COLOR, clr);
   ObjectSetInteger(0, name, OBJPROP_SELECTABLE, false);
   ObjectSetInteger(0, name, OBJPROP_HIDDEN, true);
   ObjectSetInteger(0, name, OBJPROP_BACK, false);
   ObjectSetString(0, name, OBJPROP_TEXT, text);
  }

void SetLabel(const string name, const string text, const color clr)
  {
   if(ObjectFind(0, name) < 0) return;
   ObjectSetString(0, name, OBJPROP_TEXT, text);
   ObjectSetInteger(0, name, OBJPROP_COLOR, clr);
  }

void MakeButton(const string name, const int x, const int y, const int w,
                const string text, const color bg)
  {
   if(ObjectFind(0, name) < 0)
      ObjectCreate(0, name, OBJ_BUTTON, 0, 0, 0);
   ObjectSetInteger(0, name, OBJPROP_CORNER, CORNER_LEFT_UPPER);
   ObjectSetInteger(0, name, OBJPROP_XDISTANCE, x);
   ObjectSetInteger(0, name, OBJPROP_YDISTANCE, y);
   ObjectSetInteger(0, name, OBJPROP_XSIZE, w);
   ObjectSetInteger(0, name, OBJPROP_YSIZE, BTN_H);
   ObjectSetString(0, name, OBJPROP_FONT, UI_FONT);
   ObjectSetInteger(0, name, OBJPROP_FONTSIZE, 9);
   ObjectSetInteger(0, name, OBJPROP_COLOR, UI_TITLE);
   ObjectSetInteger(0, name, OBJPROP_BGCOLOR, bg);
   ObjectSetInteger(0, name, OBJPROP_BORDER_COLOR, UI_BORDER);
   ObjectSetInteger(0, name, OBJPROP_STATE, false);
   ObjectSetInteger(0, name, OBJPROP_SELECTABLE, false);
   ObjectSetInteger(0, name, OBJPROP_HIDDEN, true);
   ObjectSetString(0, name, OBJPROP_TEXT, text);
  }

void MakeFrame()
  {
   string name = g_prefix + "bg";
   if(ObjectFind(0, name) < 0)
      ObjectCreate(0, name, OBJ_RECTANGLE_LABEL, 0, 0, 0);
   ObjectSetInteger(0, name, OBJPROP_CORNER, CORNER_LEFT_UPPER);
   ObjectSetInteger(0, name, OBJPROP_XDISTANCE, InpPanelX);
   ObjectSetInteger(0, name, OBJPROP_YDISTANCE, InpPanelY);
   ObjectSetInteger(0, name, OBJPROP_XSIZE, PANEL_W);
   ObjectSetInteger(0, name, OBJPROP_YSIZE, PANEL_H);
   ObjectSetInteger(0, name, OBJPROP_BGCOLOR, UI_BG);
   ObjectSetInteger(0, name, OBJPROP_BORDER_TYPE, BORDER_FLAT);
   ObjectSetInteger(0, name, OBJPROP_COLOR, UI_BORDER);
   ObjectSetInteger(0, name, OBJPROP_BACK, false);
   ObjectSetInteger(0, name, OBJPROP_SELECTABLE, false);
   ObjectSetInteger(0, name, OBJPROP_HIDDEN, true);
  }

string RowL(const int i) { return g_prefix + "rl" + IntegerToString(i); }
string RowV(const int i) { return g_prefix + "rv" + IntegerToString(i); }
string PrevBtn() { return g_prefix + "preview"; }
string StartBtn() { return g_prefix + "start"; }
string StopBtn() { return g_prefix + "stop"; }

void BuildPanel()
  {
   MakeFrame();
   MakeLabel(g_prefix + "title", InpPanelX + PAD_X, InpPanelY + PAD_Y,
             13, UI_TITLE, "Apex Optimal Execution Scheduler");
   MakeLabel(g_prefix + "sub", InpPanelX + PAD_X, InpPanelY + PAD_Y + 17,
             8, UI_MUTED, _Symbol + "  |  parent order  |  schedule preview");
   for(int i = 0; i < ROW_COUNT; ++i)
     {
      int y = InpPanelY + PAD_Y + TITLE_H + i * ROW_H;
      MakeLabel(RowL(i), InpPanelX + PAD_X, y + 2, 9, UI_LABEL, "");
      MakeLabel(RowV(i), InpPanelX + 230, y, 10, UI_VALUE, "");
     }
   int by = InpPanelY + PAD_Y + TITLE_H + ROW_COUNT * ROW_H + GAP;
   MakeButton(PrevBtn(),  InpPanelX + PAD_X,        by, 120, "PREVIEW", UI_BTN_OFF);
   MakeButton(StartBtn(), InpPanelX + PAD_X + 128,  by, 120, "START", UI_BTN_OFF);
   MakeButton(StopBtn(),  InpPanelX + PAD_X + 256,  by, 150, "STOP", UI_BTN_OFF);
  }

//+------------------------------------------------------------------+
//| Sizing / schedule                                                |
//+------------------------------------------------------------------+
double VolumeStep()
  {
   double s = SymbolInfoDouble(_Symbol, SYMBOL_VOLUME_STEP);
   return (s > 0.0) ? s : 0.01;
  }

double NormVolume(const double raw)
  {
   double step = VolumeStep();
   double minv = SymbolInfoDouble(_Symbol, SYMBOL_VOLUME_MIN);
   double maxv = SymbolInfoDouble(_Symbol, SYMBOL_VOLUME_MAX);
   if(raw <= 0.0 || minv <= 0.0 || maxv <= 0.0) return 0.0;
   double v = MathFloor(raw / step + 1e-9) * step;
   v = MathMin(v, MathMin(maxv, InpMaxLot));
   return (v < minv) ? 0.0 : NormalizeDouble(v, 8);
  }

double RemainingFraction(const double t, const double k)
  {
   if(t <= 0.0) return 1.0;
   if(t >= 1.0) return 0.0;
   if(MathAbs(k) < 1e-6)
      return 1.0 - t;
   double den = MathSinh(k);
   if(MathAbs(den) < 1e-12)
      return 1.0 - t;
   return MathSinh(k * (1.0 - t)) / den;
  }

void LogPlan()
  {
   int h = FileOpen("ApexOES_plan.csv", FILE_WRITE | FILE_CSV | FILE_ANSI, ',');
   if(h == INVALID_HANDLE)
      return;
   FileWrite(h, "slice", "time", "lots");
   for(int j = 0; j < g_n; ++j)
      FileWrite(h, IntegerToString(j + 1),
                TimeToString(g_sliceTimes[j], TIME_DATE | TIME_SECONDS),
                DoubleToString(g_sliceLots[j], 2));
   FileClose(h);
  }

bool BuildSchedule()
  {
   g_n = 0;
   g_sentVolume = 0.0;
   g_nextSlot = 0;
   g_skipped = 0;
   g_refPrice = 0.0;
   if(InpSlices < 1 || InpSlices > MAX_SLICES)
     {
      g_lastResult = "INVALID: slice count";
      return false;
     }
   if(InpDurationSeconds < 1 || InpStartDelaySeconds < 0)
     {
      g_lastResult = "INVALID: timing";
      return false;
     }
   if(InpStopPoints <= 0.0 || InpMaxSliceLots <= 0.0 || InpPriceLimitPoints < 0.0)
     {
      g_lastResult = "INVALID: stop or limit";
      return false;
     }
   double step = VolumeStep();
   double minv = SymbolInfoDouble(_Symbol, SYMBOL_VOLUME_MIN);
   if(minv <= 0.0)
     {
      g_lastResult = "INVALID: volume minimum";
      return false;
     }
   g_totalNorm = NormVolume(InpTotalLots);
   if(g_totalNorm <= 0.0)
     {
      g_lastResult = "INVALID: parent volume";
      return false;
     }
   if(SymbolExposureLots() + g_totalNorm > InpMaxPositionLots + 1e-9)
     {
      g_lastResult = "INVALID: position lot cap";
      return false;
     }
   int n = InpSlices;
   if(g_totalNorm < minv * n)
      n = (int)MathFloor(g_totalNorm / minv);
   if(n < 1) n = 1;
   if(n > MAX_SLICES) n = MAX_SLICES;
   double k = MathMax(0.0, MathMin(InpUrgency, 8.0));
   g_n = n;

   double remaining = g_totalNorm;
   for(int j = 0; j < n; ++j)
     {
      double lot = 0.0;
      if(j == n - 1)
         lot = remaining;
      else
        {
         double cum = 1.0 - RemainingFraction((double)(j + 1) / (double)n, k);
         double spentBefore = g_totalNorm - remaining;
         double raw = g_totalNorm * cum - spentBefore;
         lot = MathFloor(raw / step + 1e-9) * step;
         double maxByRest = remaining - (double)(n - 1 - j) * minv;
         if(lot > maxByRest) lot = MathFloor(maxByRest / step + 1e-9) * step;
         if(lot > InpMaxSliceLots) lot = MathFloor(InpMaxSliceLots / step + 1e-9) * step;
         if(lot < minv) lot = minv;
        }
      lot = NormalizeDouble(lot, 8);
      if(lot < minv - 1e-9 || lot > InpMaxSliceLots + 1e-9)
        {
         g_n = 0;
         g_lastResult = "INVALID: slice volume";
         return false;
        }
      g_sliceLots[j] = lot;
      remaining -= lot;
     }
   if(MathAbs(remaining) > step * 0.5)
     {
      g_n = 0;
      g_lastResult = "INVALID: schedule sum";
      return false;
     }

   datetime start = TimeCurrent() + InpStartDelaySeconds;
   for(int j = 0; j < g_n; ++j)
      g_sliceTimes[j] = start + (datetime)((long)j * InpDurationSeconds / g_n);

   double ask = SymbolInfoDouble(_Symbol, SYMBOL_ASK);
   double bid = SymbolInfoDouble(_Symbol, SYMBOL_BID);
   g_refPrice = InpBuy ? ask : bid;
   LogPlan();
   return true;
  }

//+------------------------------------------------------------------+
//| Account / entry helpers                                          |
//+------------------------------------------------------------------+
double SymbolExposureLots()
  {
   double lots = 0.0;
   for(int i = 0; i < PositionsTotal(); ++i)
     {
      ulong ticket = PositionGetTicket(i);
      if(ticket == 0) continue;
      if(PositionGetString(POSITION_SYMBOL) != _Symbol) continue;
      lots += PositionGetDouble(POSITION_VOLUME);
     }
   return lots;
  }

bool DrawdownOK()
  {
   double bal = AccountInfoDouble(ACCOUNT_BALANCE);
   double eq  = AccountInfoDouble(ACCOUNT_EQUITY);
   if(bal <= 0.0) return false;
   return ((bal - eq) / bal) < InpMaxDrawdown;
  }

bool RiskGateOpen(const double lot, string &reason)
  {
   reason = "";
   if(!TerminalInfoInteger(TERMINAL_TRADE_ALLOWED) || !AccountInfoInteger(ACCOUNT_TRADE_ALLOWED))
     {
      reason = "trading not allowed";
      return false;
     }
   if(lot <= 0.0 || lot > InpMaxLot)
     {
      reason = "lot cap";
      return false;
     }
   if(!DrawdownOK())
     {
      reason = "drawdown cap";
      return false;
     }
   if(SymbolExposureLots() + lot > InpMaxPositionLots + 1e-9)
     {
      reason = "position lot cap";
      return false;
     }
   if(PositionsTotal() >= InpMaxPositions && SymbolExposureLots() <= 0.0)
     {
      reason = "position count cap";
      return false;
     }
   return true;
  }

ENUM_ORDER_TYPE_FILLING FillingMode()
  {
   long modes = SymbolInfoInteger(_Symbol, SYMBOL_FILLING_MODE);
   if((modes & SYMBOL_FILLING_FOK) != 0) return ORDER_FILLING_FOK;
   if((modes & SYMBOL_FILLING_IOC) != 0) return ORDER_FILLING_IOC;
   return ORDER_FILLING_RETURN;
  }

bool SendEntry(const ENUM_ORDER_TYPE type, const double lots, const double price,
               const double stopDistancePoints, string &result)
  {
   result = "";
   if(lots <= 0.0 || stopDistancePoints <= 0.0)
     {
      result = "invalid size or stop";
      return false;
     }
   double point = SymbolInfoDouble(_Symbol, SYMBOL_POINT);
   double sl = (type == ORDER_TYPE_BUY)
             ? price - stopDistancePoints * point
             : price + stopDistancePoints * point;
   sl = NormalizeDouble(sl, (int)SymbolInfoInteger(_Symbol, SYMBOL_DIGITS));

   MqlTradeRequest req;
   MqlTradeResult  res;
   ZeroMemory(req);
   ZeroMemory(res);
   req.action       = TRADE_ACTION_DEAL;
   req.symbol       = _Symbol;
   req.volume       = lots;
   req.type         = type;
   req.price        = price;
   req.sl           = sl;
   req.tp           = 0.0;
   req.deviation    = InpSlippagePoints;
   req.magic        = InpMagic;
   req.comment      = "ApexOES";
   req.type_filling = FillingMode();
   if(!OrderSend(req, res))
     {
      result = StringFormat("OrderSend error %d", GetLastError());
      return false;
     }
   if(res.retcode != TRADE_RETCODE_DONE && res.retcode != TRADE_RETCODE_PLACED
      && res.retcode != TRADE_RETCODE_DONE_PARTIAL)
     {
      result = StringFormat("retcode %d", res.retcode);
      return false;
     }
   result = "deal " + IntegerToString((long)res.deal);
   return true;
  }

void LogEvent(const string status, const string detail)
  {
   string fname = "ApexOES_schedule.csv";
   bool exists = FileIsExist(fname);
   int h = FileOpen(fname, (exists ? (FILE_READ | FILE_WRITE) : FILE_WRITE)
                    | FILE_CSV | FILE_ANSI, ',');
   if(h == INVALID_HANDLE) return;
   if(exists) FileSeek(h, 0, SEEK_END);
   else FileWrite(h, "time", "state", "status", "detail", "sent_volume", "skipped");
   string d = detail;
   StringReplace(d, ",", ";");
   FileWrite(h, TimeToString(TimeCurrent(), TIME_DATE | TIME_SECONDS), StateName(),
             status, d, DoubleToString(g_sentVolume, 2), IntegerToString(g_skipped));
   FileClose(h);
  }

void ProcessSchedule()
  {
   if(g_state != 2)
      return;
   double point = SymbolInfoDouble(_Symbol, SYMBOL_POINT);
   while(g_nextSlot < g_n && TimeCurrent() >= g_sliceTimes[g_nextSlot])
     {
      double lot = g_sliceLots[g_nextSlot];
      double price = InpBuy ? SymbolInfoDouble(_Symbol, SYMBOL_ASK)
                            : SymbolInfoDouble(_Symbol, SYMBOL_BID);
      double move = InpBuy ? (price - g_refPrice) / point
                           : (g_refPrice - price) / point;
      if(InpPriceLimitPoints > 0.0 && move > InpPriceLimitPoints)
        {
         ++g_skipped;
         g_lastResult = "SKIPPED: price limit at slice " + IntegerToString(g_nextSlot + 1);
         LogEvent("SKIP_PRICE_LIMIT", g_lastResult);
         ++g_nextSlot;
         continue;
        }
      string reason = "";
      if(!RiskGateOpen(lot, reason))
        {
         g_state = 4;
         g_lastResult = "STOPPED: " + reason;
         LogEvent("STOP_RISK", g_lastResult);
         break;
        }
      string result = "";
      if(!SendEntry(InpBuy ? ORDER_TYPE_BUY : ORDER_TYPE_SELL, lot, price,
                    InpStopPoints, result))
        {
         g_state = 4;
         g_lastResult = "STOPPED: " + result;
         LogEvent("STOP_SEND", g_lastResult);
         break;
        }
      g_sentVolume += lot;
      ++g_nextSlot;
      g_lastResult = "SENT slice " + IntegerToString(g_nextSlot) + "/" +
                     IntegerToString(g_n) + " " + DoubleToString(lot, 2);
      LogEvent("SLICE_SENT", g_lastResult);
     }
   if(g_state == 2 && g_nextSlot >= g_n)
     {
      g_state = 3;
      g_lastResult = "DONE: sent " + DoubleToString(g_sentVolume, 2) + " of " +
                     DoubleToString(g_totalNorm, 2);
      LogEvent("DONE", g_lastResult);
     }
  }

//+------------------------------------------------------------------+
//| UI                                                               |
//+------------------------------------------------------------------+
void SetRow(const int i, const string label, const string value, const color clr)
  {
   SetLabel(RowL(i), label, UI_LABEL);
   SetLabel(RowV(i), value, clr);
  }

void RenderPanel()
  {
   if(g_prefix == "") return;
   color stClr = UI_VALUE;
   if(g_state == 2) stClr = UI_ACCENT;
   if(g_state == 3) stClr = UI_POS;
   if(g_state == 4) stClr = UI_NEG;
   SetRow(0, "State", StateName(), stClr);
   SetRow(1, "Side", InpBuy ? "BUY" : "SELL", InpBuy ? UI_POS : UI_NEG);

   if(g_n > 0)
     {
      SetRow(2, "Parent volume (lots)", Fmt(g_totalNorm), UI_VALUE);
      SetRow(3, "Slices", IntegerToString(g_n), UI_VALUE);
     }
   else
     {
      SetRow(2, "Parent volume (lots)", NOT_MEASURED, UI_ABSENT);
      SetRow(3, "Slices", NOT_MEASURED, UI_ABSENT);
     }
   SetRow(4, "Urgency kappa", DoubleToString(MathMax(0.0, MathMin(InpUrgency, 8.0)), 2), UI_VALUE);
   SetRow(5, "Sent / skipped", Fmt(g_sentVolume) + " / " + IntegerToString(g_skipped),
          g_skipped > 0 ? UI_NEG : UI_VALUE);
   if(g_n > 0 && g_nextSlot < g_n)
      SetRow(6, "Next slice", TimeToString(g_sliceTimes[g_nextSlot], TIME_SECONDS), UI_ACCENT);
   else
      SetRow(6, "Next slice", (g_state == 0 ? NOT_MEASURED : "--"), (g_state == 0 ? UI_ABSENT : UI_MUTED));
   SetRow(7, "Last result", Trunc(g_lastResult, 40), UI_ACCENT);
   SetRow(8, "Stop / price limit", DoubleToString(InpStopPoints, 0) + " / " +
          DoubleToString(InpPriceLimitPoints, 0) + " pts", UI_VALUE);

   if(ObjectFind(0, PrevBtn()) >= 0)
      ObjectSetInteger(0, PrevBtn(), OBJPROP_BGCOLOR, g_state == 2 ? UI_BTN_OFF : UI_BTN_ON);
   if(ObjectFind(0, StartBtn()) >= 0)
      ObjectSetInteger(0, StartBtn(), OBJPROP_BGCOLOR, g_state == 2 ? UI_BTN_OFF : UI_BTN_ON);
   if(ObjectFind(0, StopBtn()) >= 0)
      ObjectSetInteger(0, StopBtn(), OBJPROP_BGCOLOR, g_state == 2 ? UI_NEG : UI_BTN_OFF);
   ChartRedraw();
  }

void ResetButton(const string name)
  {
   if(ObjectFind(0, name) >= 0)
      ObjectSetInteger(0, name, OBJPROP_STATE, false);
  }

//+------------------------------------------------------------------+
//| Event handlers                                                   |
//+------------------------------------------------------------------+
int OnInit()
  {
   if(InpMaxRiskPerTrade <= 0.0 || InpMaxRiskPerTrade > 0.05)
      return INIT_PARAMETERS_INCORRECT;
   if(InpMaxDrawdown <= 0.0 || InpMaxDrawdown > 1.0)
      return INIT_PARAMETERS_INCORRECT;
   if(InpMaxLot <= 0.0 || InpMaxPositions < 1 || InpMaxPositionLots <= 0.0)
      return INIT_PARAMETERS_INCORRECT;
   if(InpSlices < 1 || InpSlices > MAX_SLICES)
      return INIT_PARAMETERS_INCORRECT;
   if(InpDurationSeconds < 1 || InpStartDelaySeconds < 0)
      return INIT_PARAMETERS_INCORRECT;
   if(InpMaxSliceLots <= 0.0 || InpStopPoints <= 0.0 || InpPriceLimitPoints < 0.0)
      return INIT_PARAMETERS_INCORRECT;

   g_prefix = "ApexOES_" + IntegerToString(ChartID()) + "_";
   g_state = 0;
   g_lastResult = "READY";
   BuildPanel();
   RenderPanel();
   EventSetTimer(1);
   return INIT_SUCCEEDED;
  }

void OnTick()
  {
   // The scheduler is driven by its one-second timer; no tick loop work.
  }

void OnTimer()
  {
   if(g_state == 2)
      ProcessSchedule();
   RenderPanel();
  }

void OnDeinit(const int reason)
  {
   EventKillTimer();
   ObjectsDeleteAll(0, g_prefix);
   ChartRedraw();
   PrintFormat("ApexOES deinit reason=%d", reason);
  }

void OnChartEvent(const int id, const long &lparam, const double &dparam, const string &sparam)
  {
   if(id == CHARTEVENT_OBJECT_CLICK)
     {
      if(sparam == PrevBtn())
        {
         ResetButton(PrevBtn());
         if(g_state == 2) return;
         if(BuildSchedule())
           {
            g_state = 1;
            g_lastResult = "PREVIEW: " + IntegerToString(g_n) + " slices ready";
            LogEvent("PREVIEW", g_lastResult);
           }
         else
           {
            g_state = 0;
            LogEvent("PREVIEW_INVALID", g_lastResult);
           }
         RenderPanel();
         return;
        }
      if(sparam == StartBtn())
        {
         ResetButton(StartBtn());
         if(g_state == 2) return;
         if(!BuildSchedule())
           {
            g_state = 0;
            LogEvent("START_INVALID", g_lastResult);
            RenderPanel();
            return;
           }
         g_state = 2;
         g_lastResult = "RUNNING";
         LogEvent("START", "scheduled " + IntegerToString(g_n) + " slices");
         ProcessSchedule();
         RenderPanel();
         return;
        }
      if(sparam == StopBtn())
        {
         ResetButton(StopBtn());
         if(g_state == 2)
           {
            g_state = 4;
            g_lastResult = "STOPPED by user";
            LogEvent("STOP_USER", g_lastResult);
           }
         RenderPanel();
         return;
        }
     }
   if(id == CHARTEVENT_CHART_CHANGE)
      RenderPanel();
  }
//+------------------------------------------------------------------+
