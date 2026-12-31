//+------------------------------------------------------------------+
//|  Apex_ExecutionControlDesk.mq5                                   |
//|  Manual order desk with pre-trade checks.                        |
//|  Read the risk controls before every order: kill switch, price   |
//|  collar, size, notional, position, drawdown and spread limits.   |
//|  This is an execution utility, not a trading strategy.           |
//+------------------------------------------------------------------+
#property copyright "Apex Growth Systems LLC"
#property version   "1.00"
#property strict
#property description "Manual order desk with pre-trade price, size, notional, position, spread and drawdown checks."

#define UI_FONT    "Consolas"
#define UI_BG      C'18,20,26'
#define UI_BORDER  C'96,104,124'
#define UI_TITLE   C'240,243,250'
#define UI_LABEL   C'160,170,192'
#define UI_VALUE   C'228,233,242'
#define UI_ABSENT  C'196,158,94'
#define UI_ACCENT  C'94,158,255'
#define UI_POS     C'8,153,129'
#define UI_NEG     C'242,54,69'
#define UI_MUTED   C'126,134,154'
#define UI_BTN     C'38,42,54'
#define UI_BTN_ON  C'58,106,176'

#define ROW_COUNT  9
#define ROW_H      20
#define PAD_X      14
#define PAD_Y      10
#define TITLE_H    24
#define BTN_H      24
#define GAP        8
#define PANEL_W    472
#define PANEL_H    (PAD_Y + TITLE_H + ROW_COUNT * ROW_H + GAP + BTN_H + PAD_Y + 18)

// INVARIANT: risk-limits-inputs — every risk cap is an input, never a constant in logic.
input double InpMaxRiskPerTrade = 0.01;   // max fraction of equity risked per trade
input double InpMaxDrawdown     = 0.20;   // stop allowing entries beyond this drawdown
input double InpMaxLot          = 1.00;   // absolute lot ceiling
input int    InpMaxPositions    = 3;      // max concurrent open positions
input double InpStopPoints      = 200.0;  // protective stop distance, in points
input double InpMaxNotional     = 200000.0; // max order notional in account currency
input double InpMaxPositionLots = 1.00;   // max open lots for this symbol
input double InpCollarPct       = 2.0;    // max distance from previous daily close, percent
input int    InpMaxSpreadPoints = 30;     // max current spread, in points
input int    InpSlippagePoints  = 20;     // max deviation, in points
input long   InpMagic           = 20261231; // order magic number
input bool   InpStartKilled     = false;  // start with the kill switch enabled
input int    InpPanelX          = 12;     // panel left offset, pixels
input int    InpPanelY          = 20;     // panel top offset, pixels

// INVARIANT: provenance — cite the book sections this utility implements.
// BOOK-REF: mql5 p1169 6.4 Creating Expert Advisors
// BOOK-REF: mql5 p1178 6.4.7 Margin calculation for a future order: OrderCalcMargin
// BOOK-REF: mql5 p1616 7.1.10 Application of graphic resources in trading
// BOOK-REF: mql5 p960 5.8.11 Defining anchor point on the object

// INVARIANT: no-martingale — sizing is risk-first; no recovery, grid or doubling logic.
// INVARIANT: risk-gate — every entry passes CheckPreTrade() before SendEntry().
// INVARIANT: stop-always — SendEntry() refuses a non-positive stop distance and sets a
// non-zero stop on every entry.
// INVARIANT: no-fabricated-metrics — every displayed figure is read or computed at runtime;
// a value that cannot be computed is shown as NOT MEASURED, never as a made-up zero.
// INVARIANT: deinit-cleanup — OnDeinit kills the timer and deletes every prefixed object.

const string NOT_MEASURED = "NOT MEASURED";
string g_prefix = "";
bool   g_killed = false;
string g_lastDecision = "READY";
bool   g_dirty = true;

//+------------------------------------------------------------------+
//| Small formatting helpers                                         |
//+------------------------------------------------------------------+
string FmtMoney(const double v)
  {
   return DoubleToString(v, 2);
  }

string FmtLots(const double v)
  {
   return DoubleToString(v, 2);
  }

string AccountCurrency()
  {
   string c = AccountInfoString(ACCOUNT_CURRENCY);
   return (c == "") ? "USD" : c;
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
   if(ObjectFind(0, name) >= 0)
     {
      ObjectSetString(0, name, OBJPROP_TEXT, text);
      ObjectSetInteger(0, name, OBJPROP_COLOR, clr);
     }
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

string RowLabelName(const int i) { return g_prefix + "rl" + IntegerToString(i); }
string RowValueName(const int i) { return g_prefix + "rv" + IntegerToString(i); }
string KillName()                { return g_prefix + "kill"; }
string BuyName()                 { return g_prefix + "buy"; }
string SellName()                { return g_prefix + "sell"; }

void BuildPanel()
  {
   MakeFrame();
   MakeLabel(g_prefix + "title", InpPanelX + PAD_X, InpPanelY + PAD_Y,
             13, UI_TITLE, "Apex Execution Control Desk");
   MakeLabel(g_prefix + "subtitle", InpPanelX + PAD_X, InpPanelY + PAD_Y + 17,
             8, UI_MUTED, _Symbol + "  |  manual orders  |  pre-trade checks");
   for(int i = 0; i < ROW_COUNT; ++i)
     {
      int y = InpPanelY + PAD_Y + TITLE_H + i * ROW_H;
      MakeLabel(RowLabelName(i), InpPanelX + PAD_X, y + 2, 9, UI_LABEL, "");
      MakeLabel(RowValueName(i), InpPanelX + 230, y, 10, UI_VALUE, "");
     }
   int by = InpPanelY + PAD_Y + TITLE_H + ROW_COUNT * ROW_H + GAP;
   MakeButton(BuyName(),  InpPanelX + PAD_X, by, 120, "BUY", UI_BTN);
   MakeButton(SellName(), InpPanelX + PAD_X + 128, by, 120, "SELL", UI_BTN);
   MakeButton(KillName(), InpPanelX + PAD_X + 256, by, 174, "KILL: OFF", UI_BTN);
  }

//+------------------------------------------------------------------+
//| Account / instrument measurements                                |
//+------------------------------------------------------------------+
double SpreadPoints()
  {
   double point = SymbolInfoDouble(_Symbol, SYMBOL_POINT);
   if(point <= 0.0)
      return 0.0;
   double ask = SymbolInfoDouble(_Symbol, SYMBOL_ASK);
   double bid = SymbolInfoDouble(_Symbol, SYMBOL_BID);
   return (ask - bid) / point;
  }

double SymbolExposureLots()
  {
   double lots = 0.0;
   for(int i = 0; i < PositionsTotal(); ++i)
     {
      ulong ticket = PositionGetTicket(i);
      if(ticket == 0)
         continue;
      if(PositionGetString(POSITION_SYMBOL) != _Symbol)
         continue;
      lots += PositionGetDouble(POSITION_VOLUME);
     }
   return lots;
  }

double UnrealisedPL()
  {
   double pl = 0.0;
   for(int i = 0; i < PositionsTotal(); ++i)
     {
      ulong ticket = PositionGetTicket(i);
      if(ticket == 0)
         continue;
      pl += PositionGetDouble(POSITION_PROFIT) + PositionGetDouble(POSITION_SWAP);
     }
   return pl;
  }

double RiskAmount()
  {
   return AccountInfoDouble(ACCOUNT_EQUITY) * InpMaxRiskPerTrade;
  }

double NormaliseVolume(const double raw)
  {
   double step = SymbolInfoDouble(_Symbol, SYMBOL_VOLUME_STEP);
   double minv = SymbolInfoDouble(_Symbol, SYMBOL_VOLUME_MIN);
   double maxv = SymbolInfoDouble(_Symbol, SYMBOL_VOLUME_MAX);
   if(step <= 0.0 || minv <= 0.0 || maxv <= 0.0 || raw <= 0.0)
      return 0.0;
   double v = MathFloor(raw / step + 1e-12) * step;
   v = MathMin(v, MathMin(maxv, InpMaxLot));
   int digits = 0;
   double s = step;
   while(s < 1.0 && digits < 8)
     {
      s *= 10.0;
      ++digits;
     }
   v = NormalizeDouble(v, digits);
   return (v < minv) ? 0.0 : v;
  }

double RiskLots()
  {
   double equity = AccountInfoDouble(ACCOUNT_EQUITY);
   double tickSize = SymbolInfoDouble(_Symbol, SYMBOL_TRADE_TICK_SIZE);
   double tickValue = SymbolInfoDouble(_Symbol, SYMBOL_TRADE_TICK_VALUE);
   if(equity <= 0.0 || tickSize <= 0.0 || tickValue <= 0.0 || InpStopPoints <= 0.0)
      return 0.0;
   double point = SymbolInfoDouble(_Symbol, SYMBOL_POINT);
   double riskPerLot = (InpStopPoints * point / tickSize) * tickValue;
   if(riskPerLot <= 0.0)
      return 0.0;
   return NormaliseVolume((equity * InpMaxRiskPerTrade) / riskPerLot);
  }

ENUM_ORDER_TYPE_FILLING FillingMode()
  {
   long modes = SymbolInfoInteger(_Symbol, SYMBOL_FILLING_MODE);
   if((modes & SYMBOL_FILLING_FOK) != 0)
      return ORDER_FILLING_FOK;
   if((modes & SYMBOL_FILLING_IOC) != 0)
      return ORDER_FILLING_IOC;
   return ORDER_FILLING_RETURN;
  }

//+------------------------------------------------------------------+
//| Pre-trade checks                                                 |
//+------------------------------------------------------------------+
bool DrawdownOK()
  {
   double balance = AccountInfoDouble(ACCOUNT_BALANCE);
   double equity  = AccountInfoDouble(ACCOUNT_EQUITY);
   if(balance <= 0.0)
      return false;
   return ((balance - equity) / balance) < InpMaxDrawdown;
  }

bool CollarOK(const double price, string &reason)
  {
   if(InpCollarPct <= 0.0)
      return true;
   double ref = iClose(_Symbol, PERIOD_D1, 1);
   if(ref <= 0.0)
     {
      reason = "collar reference NOT MEASURED";
      return false;
     }
   double dist = MathAbs(price - ref) / ref * 100.0;
   if(dist > InpCollarPct)
     {
      reason = StringFormat("price collar %.2f%% > %.2f%%", dist, InpCollarPct);
      return false;
     }
   return true;
  }

bool CheckPreTrade(const bool isBuy, const double lots, const double price, string &reason)
  {
   reason = "";
   if(g_killed)
     {
      reason = "kill switch ON";
      return false;
     }
   if(!TerminalInfoInteger(TERMINAL_TRADE_ALLOWED) || !AccountInfoInteger(ACCOUNT_TRADE_ALLOWED))
     {
      reason = "trading not allowed";
      return false;
     }
   if(lots <= 0.0)
     {
      reason = "volume below minimum";
      return false;
     }
   if(lots > InpMaxLot)
     {
      reason = "lot cap";
      return false;
     }
   if(InpStopPoints <= 0.0)
     {
      reason = "stop distance required";
      return false;
     }
   double point = SymbolInfoDouble(_Symbol, SYMBOL_POINT);
   long stopLevel = SymbolInfoInteger(_Symbol, SYMBOL_TRADE_STOPS_LEVEL);
   if(stopLevel > 0 && InpStopPoints < (double)stopLevel)
     {
      reason = "stop below broker minimum";
      return false;
     }
   double contract = SymbolInfoDouble(_Symbol, SYMBOL_TRADE_CONTRACT_SIZE);
   if(contract <= 0.0)
     {
      reason = "contract size NOT MEASURED";
      return false;
     }
   double notional = lots * contract * price;
   if(notional > InpMaxNotional)
     {
      reason = StringFormat("notional %.2f > cap", notional);
      return false;
     }
   if(SymbolExposureLots() + lots > InpMaxPositionLots + 1e-9)
     {
      reason = "position lot cap";
      return false;
     }
   if(PositionsTotal() >= InpMaxPositions && SymbolExposureLots() <= 0.0)
     {
      reason = "position count cap";
      return false;
     }
   if(!DrawdownOK())
     {
      reason = "drawdown cap";
      return false;
     }
   if(InpMaxSpreadPoints > 0 && SpreadPoints() > (double)InpMaxSpreadPoints)
     {
      reason = "spread cap";
      return false;
     }
   if(!CollarOK(price, reason))
      return false;
   return true;
  }

//+------------------------------------------------------------------+
//| Audit CSV                                                        |
//+------------------------------------------------------------------+
void LogDecision(const bool isBuy, const double lots, const double price,
                 const string status, const string reason)
  {
   string fname = "ApexECD_decisions.csv";
   bool exists = FileIsExist(fname);
   int h = FileOpen(fname, (exists ? (FILE_READ | FILE_WRITE) : FILE_WRITE)
                    | FILE_CSV | FILE_ANSI, ',');
   if(h == INVALID_HANDLE)
      return;
   if(exists)
      FileSeek(h, 0, SEEK_END);
   else
      FileWrite(h, "time", "symbol", "side", "volume", "price", "stop_points",
                "status", "reason");
   string r = reason;
   StringReplace(r, ",", ";");
   FileWrite(h, TimeToString(TimeCurrent(), TIME_DATE | TIME_SECONDS), _Symbol,
             (isBuy ? "BUY" : "SELL"), DoubleToString(lots, 2),
             DoubleToString(price, (int)SymbolInfoInteger(_Symbol, SYMBOL_DIGITS)),
             DoubleToString(InpStopPoints, 1), status, r);
   FileClose(h);
  }

//+------------------------------------------------------------------+
//| Entry wrapper — the only place OrderSend is called               |
//+------------------------------------------------------------------+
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
   req.comment      = "ApexECD";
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

void TryOrder(const bool isBuy)
  {
   double price = isBuy ? SymbolInfoDouble(_Symbol, SYMBOL_ASK)
                        : SymbolInfoDouble(_Symbol, SYMBOL_BID);
   double lots = RiskLots();
   string reason = "";
   if(!CheckPreTrade(isBuy, lots, price, reason))
     {
      g_lastDecision = "BLOCKED: " + reason;
      LogDecision(isBuy, lots, price, "BLOCKED", reason);
      g_dirty = true;
      return;
     }
   string result = "";
   bool ok = SendEntry(isBuy ? ORDER_TYPE_BUY : ORDER_TYPE_SELL, lots, price,
                       InpStopPoints, result);
   g_lastDecision = (ok ? "SENT " : "REJECTED ") + result;
   LogDecision(isBuy, lots, price, ok ? "SENT" : "REJECTED", result);
   g_dirty = true;
  }

//+------------------------------------------------------------------+
//| Render                                                           |
//+------------------------------------------------------------------+
string Truncate(const string s, const int maxLen)
  {
   if(StringLen(s) <= maxLen)
      return s;
   return StringSubstr(s, 0, maxLen - 1) + "~";
  }

void SetRow(const int i, const string label, const string value, const color valueClr)
  {
   SetLabel(RowLabelName(i), label, UI_LABEL);
   SetLabel(RowValueName(i), value, valueClr);
  }

void RenderPanel()
  {
   if(g_prefix == "")
      return;
   double point = SymbolInfoDouble(_Symbol, SYMBOL_POINT);
   double ask = SymbolInfoDouble(_Symbol, SYMBOL_ASK);
   double ref = iClose(_Symbol, PERIOD_D1, 1);
   double riskLots = RiskLots();
   double exposure = SymbolExposureLots();

   string killTxt = g_killed ? "ON" : "OFF";
   color  killClr = g_killed ? UI_NEG : UI_POS;
   SetRow(0, "Kill switch", killTxt, killClr);

   SetRow(1, "Risk amount (" + AccountCurrency() + ")", FmtMoney(RiskAmount()), UI_VALUE);
   SetRow(2, "Position size (lots)",
          (riskLots > 0.0 ? FmtLots(riskLots) : NOT_MEASURED),
          (riskLots > 0.0 ? UI_ACCENT : UI_ABSENT));

   if(point > 0.0)
      SetRow(3, "Spread (points)", IntegerToString((int)MathRound(SpreadPoints())),
             SpreadPoints() > InpMaxSpreadPoints && InpMaxSpreadPoints > 0 ? UI_NEG : UI_VALUE);
   else
      SetRow(3, "Spread (points)", NOT_MEASURED, UI_ABSENT);

   if(ref > 0.0 && point > 0.0)
     {
      double px = (ask > 0.0 ? ask : SymbolInfoDouble(_Symbol, SYMBOL_BID));
      double dist = MathAbs(px - ref) / ref * 100.0;
      bool ok = (InpCollarPct <= 0.0 || dist <= InpCollarPct);
      SetRow(4, "Price collar", DoubleToString(dist, 2) + "% " + (ok ? "OK" : "BLOCK"),
             ok ? UI_VALUE : UI_NEG);
     }
   else
     {
      SetRow(4, "Price collar", (InpCollarPct <= 0.0 ? "OFF" : NOT_MEASURED),
             InpCollarPct <= 0.0 ? UI_VALUE : UI_ABSENT);
     }

   if(riskLots > 0.0 && ask > 0.0)
     {
      double contract = SymbolInfoDouble(_Symbol, SYMBOL_TRADE_CONTRACT_SIZE);
      double notional = riskLots * contract * ask;
      SetRow(5, "Order notional", FmtMoney(notional),
             notional > InpMaxNotional ? UI_NEG : UI_VALUE);
     }
   else
      SetRow(5, "Order notional", NOT_MEASURED, UI_ABSENT);

   SetRow(6, "Open positions / lots", IntegerToString(PositionsTotal()) + " / " + FmtLots(exposure),
          exposure + 1e-9 > InpMaxPositionLots ? UI_NEG : UI_VALUE);
   double upl = UnrealisedPL();
   SetRow(7, "Unrealised P/L", FmtMoney(upl), upl < 0.0 ? UI_NEG : (upl > 0.0 ? UI_POS : UI_VALUE));
   SetRow(8, "Last decision", Truncate(g_lastDecision, 36), UI_ACCENT);

   SetLabel(KillName(), g_killed ? "KILL: ON" : "KILL: OFF", g_killed ? UI_NEG : UI_TITLE);
   if(ObjectFind(0, KillName()) >= 0)
      ObjectSetInteger(0, KillName(), OBJPROP_BGCOLOR, g_killed ? UI_NEG : UI_BTN);
   if(ObjectFind(0, BuyName()) >= 0)
      ObjectSetInteger(0, BuyName(), OBJPROP_BGCOLOR, g_killed ? UI_BTN : UI_BTN_ON);
   if(ObjectFind(0, SellName()) >= 0)
      ObjectSetInteger(0, SellName(), OBJPROP_BGCOLOR, g_killed ? UI_BTN : UI_BTN_ON);
   ChartRedraw();
   g_dirty = false;
  }

void Refresh()
  {
   if(g_dirty)
      RenderPanel();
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
   if(InpMaxLot <= 0.0 || InpMaxPositions < 1)
      return INIT_PARAMETERS_INCORRECT;
   if(InpStopPoints <= 0.0 || InpMaxNotional <= 0.0 || InpMaxPositionLots <= 0.0)
      return INIT_PARAMETERS_INCORRECT;
   if(InpCollarPct < 0.0 || InpMaxSpreadPoints < 0 || InpSlippagePoints < 0)
      return INIT_PARAMETERS_INCORRECT;

   g_prefix = "ApexECD_" + IntegerToString(ChartID()) + "_";
   g_killed = InpStartKilled;
   g_lastDecision = "READY";
   g_dirty = true;
   BuildPanel();
   RenderPanel();
   EventSetTimer(1);
   return INIT_SUCCEEDED;
  }

void OnTick()
  {
   // The desk reads account state on its one-second timer and on clicks; no tick loop work.
  }

void OnTimer()
  {
   g_dirty = true;
   Refresh();
  }

void OnDeinit(const int reason)
  {
   EventKillTimer();
   ObjectsDeleteAll(0, g_prefix);
   ChartRedraw();
   PrintFormat("ApexECD deinit reason=%d", reason);
  }

void OnChartEvent(const int id, const long &lparam, const double &dparam, const string &sparam)
  {
   if(id == CHARTEVENT_OBJECT_CLICK)
     {
      if(sparam == BuyName())
        {
         ResetButton(BuyName());
         TryOrder(true);
         Refresh();
         return;
        }
      if(sparam == SellName())
        {
         ResetButton(SellName());
         TryOrder(false);
         Refresh();
         return;
        }
      if(sparam == KillName())
        {
         ResetButton(KillName());
         g_killed = !g_killed;
         g_lastDecision = g_killed ? "Kill switch enabled" : "Kill switch released";
         LogDecision(false, 0.0, 0.0, g_killed ? "KILL_ON" : "KILL_OFF", "");
         g_dirty = true;
         Refresh();
         return;
        }
     }
   if(id == CHARTEVENT_CHART_CHANGE)
     {
      g_dirty = true;
      Refresh();
     }
  }
//+------------------------------------------------------------------+
