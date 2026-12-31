//+------------------------------------------------------------------+
//|  Apex_ExecutionQualityAudit.mq5                                  |
//|  Read-only execution-cost audit for MetaTrader 5 account history. |
//|  Separates gross, commission, swap and fees; pages by symbol,     |
//|  session, hour and weekday; exports CSV and self-contained HTML.  |
//|  It places no order and makes no strategy or profit claim.        |
//+------------------------------------------------------------------+
#property copyright "Apex Growth Systems LLC"
#property version   "1.00"
#property strict
#property description "Read-only execution quality audit: cost decomposition, breakdown pages, CSV and HTML export."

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

#define ROW_COUNT   8
#define ROW_H       20
#define PAD_X       14
#define PAD_Y       10
#define TITLE_H     40
#define BTN_H       24
#define GAP         8
#define PANEL_W     520
#define PANEL_H     (PAD_Y + TITLE_H + ROW_COUNT * ROW_H + GAP + BTN_H + PAD_Y + 10)
#define MAX_TRADES  5000
#define MAX_POS     5000
#define MAX_SYMBOLS 64
#define PAGE_COUNT  5

// INVARIANT: risk-limits-inputs — this is a read-only audit; it takes no order and has no
// risk cap to widen. Its display window is an input.
input int    InpDays             = 30;   // history window, days
input bool   InpThisSymbolOnly   = false; // restrict history to this chart's symbol
input string InpImportCsv        = "";   // optional CSV under MQL5/Files (export layout)
input int    InpRefreshSeconds   = 5;    // refresh period, seconds
input int    InpStartPage        = 0;    // page shown on attach
input int    InpPanelX           = 12;   // panel left offset, pixels
input int    InpPanelY           = 20;   // panel top offset, pixels

// INVARIANT: provenance — cite the book sections this utility implements.
// BOOK-REF: mql5 p1169 6.4 Creating Expert Advisors
// BOOK-REF: mql5 p1616 7.1.10 Application of graphic resources in trading
// BOOK-REF: mql5 p960 5.8.11 Defining anchor point on the object

// INVARIANT: no-martingale — this file has no sizing or order path at all.
// INVARIANT: risk-gate — no order is ever sent, so there is no risk envelope to bypass.
// INVARIANT: stop-always — no entry exists in this file, so the stop rule cannot be
// violated by it.
// INVARIANT: no-fabricated-metrics — every displayed statistic is computed from selected
// deals, an imported CSV, or the literal NOT MEASURED. Empty groups render NOT MEASURED.
// INVARIANT: deinit-cleanup — OnDeinit kills the timer and deletes every prefixed object.
// INVARIANT: read-only-account — no OrderSend call exists in this file.

const string NOT_MEASURED = "NOT MEASURED";
string g_prefix = "";
int    g_page = 0;
string g_lastAction = "READY";
string g_source = "MT5 history";

// Trade rows (closed positions).
string   g_tSymbol[MAX_TRADES];
int      g_tSide[MAX_TRADES];          // +1 buy, -1 sell
double   g_tVolume[MAX_TRADES];
datetime g_tOpen[MAX_TRADES];
datetime g_tClose[MAX_TRADES];
double   g_tEntry[MAX_TRADES];
double   g_tExit[MAX_TRADES];
double   g_tGross[MAX_TRADES];
double   g_tComm[MAX_TRADES];
double   g_tSwap[MAX_TRADES];
double   g_tFee[MAX_TRADES];
double   g_tNet[MAX_TRADES];
int      g_tradeCount = 0;

// Position aggregation while reading deals.
long     g_pId[MAX_POS];
string   g_pSymbol[MAX_POS];
int      g_pSide[MAX_POS];
datetime g_pOpen[MAX_POS];
datetime g_pClose[MAX_POS];
double   g_pGross[MAX_POS];
double   g_pComm[MAX_POS];
double   g_pSwap[MAX_POS];
double   g_pFee[MAX_POS];
double   g_pVolIn[MAX_POS];
double   g_pVolOut[MAX_POS];
double   g_pEntryNotional[MAX_POS];
double   g_pExitNotional[MAX_POS];
bool     g_pHasOut[MAX_POS];
int      g_pCount = 0;

// Summary and group totals.
double g_totalGross = 0.0;
double g_totalComm  = 0.0;
double g_totalSwap  = 0.0;
double g_totalFee   = 0.0;
double g_totalNet   = 0.0;
int    g_wins = 0;
int    g_losses = 0;
bool   g_haveHistory = false;

string g_symName[MAX_SYMBOLS];
double g_symNet[MAX_SYMBOLS];
int    g_symCnt[MAX_SYMBOLS];
int    g_symN = 0;

string g_sessName[4] = {"Asia  00-07", "London 08-12", "New York 13-17", "Late  18-23"};
double g_sessNet[4];
int    g_sessCnt[4];

string g_hourName[6] = {"00-03", "04-07", "08-11", "12-15", "16-19", "20-23"};
double g_hourNet[6];
int    g_hourCnt[6];

string g_dowName[6] = {"Mon", "Tue", "Wed", "Thu", "Fri", "Weekend"};
double g_dowNet[6];
int    g_dowCnt[6];

//+------------------------------------------------------------------+
//| Formatting / resets                                              |
//+------------------------------------------------------------------+
string Fmt(const double v) { return DoubleToString(v, 2); }

string Trunc(const string s, const int n)
  {
   if(StringLen(s) <= n) return s;
   return StringSubstr(s, 0, n - 1) + "~";
  }

void ResetAll()
  {
   g_tradeCount = 0;
   g_pCount = 0;
   g_symN = 0;
   g_totalGross = 0.0;
   g_totalComm = 0.0;
   g_totalSwap = 0.0;
   g_totalFee = 0.0;
   g_totalNet = 0.0;
   g_wins = 0;
   g_losses = 0;
   g_haveHistory = false;
   for(int i = 0; i < 4; ++i) { g_sessNet[i] = 0.0; g_sessCnt[i] = 0; }
   for(int i = 0; i < 6; ++i) { g_hourNet[i] = 0.0; g_hourCnt[i] = 0; g_dowNet[i] = 0.0; g_dowCnt[i] = 0; }
   for(int i = 0; i < MAX_SYMBOLS; ++i) { g_symName[i] = ""; g_symNet[i] = 0.0; g_symCnt[i] = 0; }
  }

int SessionBucket(const int hour)
  {
   if(hour < 8) return 0;
   if(hour < 13) return 1;
   if(hour < 18) return 2;
   return 3;
  }

int HourBucket(const int hour)
  {
   int b = hour / 4;
   if(b < 0) return 0;
   if(b > 5) return 5;
   return b;
  }

int DowBucket(const int dow)
  {
   if(dow >= 1 && dow <= 5) return dow - 1;
   return 5;
  }

int FindSymbolGroup(const string symbol)
  {
   for(int i = 0; i < g_symN; ++i)
      if(g_symName[i] == symbol) return i;
   if(g_symN >= MAX_SYMBOLS) return -1;
   g_symName[g_symN] = symbol;
   g_symNet[g_symN] = 0.0;
   g_symCnt[g_symN] = 0;
   ++g_symN;
   return g_symN - 1;
  }

void AddTrade(const string symbol, const int side, const double volume,
              const datetime openTime, const datetime closeTime,
              const double entry, const double exitPrice,
              const double gross, const double comm, const double swap, const double fee)
  {
   if(g_tradeCount >= MAX_TRADES) return;
   double net = gross + comm + swap + fee;
   int i = g_tradeCount++;
   g_tSymbol[i] = symbol;
   g_tSide[i] = side;
   g_tVolume[i] = volume;
   g_tOpen[i] = openTime;
   g_tClose[i] = closeTime;
   g_tEntry[i] = entry;
   g_tExit[i] = exitPrice;
   g_tGross[i] = gross;
   g_tComm[i] = comm;
   g_tSwap[i] = swap;
   g_tFee[i] = fee;
   g_tNet[i] = net;

   g_totalGross += gross;
   g_totalComm += comm;
   g_totalSwap += swap;
   g_totalFee += fee;
   g_totalNet += net;
   if(net > 0.0) ++g_wins;
   else if(net < 0.0) ++g_losses;

   int s = FindSymbolGroup(symbol);
   if(s >= 0) { g_symNet[s] += net; ++g_symCnt[s]; }

   datetime t = (closeTime > 0 ? closeTime : openTime);
   if(t > 0)
     {
      MqlDateTime dt;
      TimeToStruct(t, dt);
      int sb = SessionBucket(dt.hour);
      g_sessNet[sb] += net; ++g_sessCnt[sb];
      int hb = HourBucket(dt.hour);
      g_hourNet[hb] += net; ++g_hourCnt[hb];
      int db = DowBucket(dt.day_of_week);
      g_dowNet[db] += net; ++g_dowCnt[db];
     }
  }

//+------------------------------------------------------------------+
//| History and CSV readers                                          |
//+------------------------------------------------------------------+
int FindPosition(const long positionId)
  {
   for(int i = 0; i < g_pCount; ++i)
      if(g_pId[i] == positionId) return i;
   if(g_pCount >= MAX_POS) return -1;
   int i = g_pCount++;
   g_pId[i] = positionId;
   g_pSymbol[i] = "";
   g_pSide[i] = 0;
   g_pOpen[i] = 0;
   g_pClose[i] = 0;
   g_pGross[i] = 0.0;
   g_pComm[i] = 0.0;
   g_pSwap[i] = 0.0;
   g_pFee[i] = 0.0;
   g_pVolIn[i] = 0.0;
   g_pVolOut[i] = 0.0;
   g_pEntryNotional[i] = 0.0;
   g_pExitNotional[i] = 0.0;
   g_pHasOut[i] = false;
   return i;
  }

bool LoadHistory()
  {
   g_source = "MT5 history";
   datetime to = TimeCurrent();
   datetime from = to - (datetime)InpDays * 86400;
   if(!HistorySelect(from, to))
      return false;
   int total = HistoryDealsTotal();
   for(int i = 0; i < total; ++i)
     {
      ulong ticket = HistoryDealGetTicket(i);
      if(ticket == 0) continue;
      long entry = HistoryDealGetInteger(ticket, DEAL_ENTRY);
      if(entry != DEAL_ENTRY_IN && entry != DEAL_ENTRY_OUT && entry != DEAL_ENTRY_INOUT)
         continue;
      long kind = HistoryDealGetInteger(ticket, DEAL_TYPE);
      if(kind != DEAL_TYPE_BUY && kind != DEAL_TYPE_SELL)
         continue;
      string sym = HistoryDealGetString(ticket, DEAL_SYMBOL);
      if(InpThisSymbolOnly && sym != _Symbol)
         continue;
      long pid = HistoryDealGetInteger(ticket, DEAL_POSITION_ID);
      int p = FindPosition(pid);
      if(p < 0) continue;
      if(g_pSymbol[p] == "") g_pSymbol[p] = sym;
      double vol = HistoryDealGetDouble(ticket, DEAL_VOLUME);
      double price = HistoryDealGetDouble(ticket, DEAL_PRICE);
      double pl = HistoryDealGetDouble(ticket, DEAL_PROFIT);
      double comm = HistoryDealGetDouble(ticket, DEAL_COMMISSION);
      double swap = HistoryDealGetDouble(ticket, DEAL_SWAP);
      double fee = HistoryDealGetDouble(ticket, DEAL_FEE);
      datetime dt = (datetime)HistoryDealGetInteger(ticket, DEAL_TIME);

      g_pGross[p] += pl;
      g_pComm[p] += comm;
      g_pSwap[p] += swap;
      g_pFee[p] += fee;

      if(entry == DEAL_ENTRY_IN)
        {
         if(g_pOpen[p] == 0) g_pOpen[p] = dt;
         if(g_pSide[p] == 0) g_pSide[p] = (kind == DEAL_TYPE_BUY ? 1 : -1);
         g_pVolIn[p] += vol;
         g_pEntryNotional[p] += price * vol;
        }
      else
        {
         g_pClose[p] = dt;
         g_pVolOut[p] += vol;
         g_pExitNotional[p] += price * vol;
         g_pHasOut[p] = true;
        }
     }
   for(int p = 0; p < g_pCount; ++p)
     {
      if(!g_pHasOut[p] || g_pVolOut[p] <= 0.0)
         continue;
      double entry = g_pVolIn[p] > 0.0 ? g_pEntryNotional[p] / g_pVolIn[p] : 0.0;
      double exitp = g_pExitNotional[p] / g_pVolOut[p];
      AddTrade(g_pSymbol[p], g_pSide[p], g_pVolOut[p], g_pOpen[p], g_pClose[p],
               entry, exitp, g_pGross[p], g_pComm[p], g_pSwap[p], g_pFee[p]);
     }
   return true;
  }

bool LoadCsv()
  {
   g_source = "CSV " + InpImportCsv;
   if(!FileIsExist(InpImportCsv))
      return false;
   int h = FileOpen(InpImportCsv, FILE_READ | FILE_CSV | FILE_ANSI, ',');
   if(h == INVALID_HANDLE)
      return false;
   bool first = true;
   while(!FileIsEnding(h))
     {
      string sym = FileReadString(h);
      string sideTxt = FileReadString(h);
      string volTxt = FileReadString(h);
      string openTxt = FileReadString(h);
      string closeTxt = FileReadString(h);
      string entryTxt = FileReadString(h);
      string exitTxt = FileReadString(h);
      string grossTxt = FileReadString(h);
      string commTxt = FileReadString(h);
      string swapTxt = FileReadString(h);
      string feeTxt = FileReadString(h);
      if(first)
        {
         first = false;
         if(sym == "symbol") continue;
        }
      if(sym == "" || volTxt == "") continue;
      int side = (StringFind(sideTxt, "SELL") >= 0 ? -1 : 1);
      double vol = StringToDouble(volTxt);
      if(vol <= 0.0) continue;
      AddTrade(sym, side, vol, StringToTime(openTxt), StringToTime(closeTxt),
               StringToDouble(entryTxt), StringToDouble(exitTxt),
               StringToDouble(grossTxt), StringToDouble(commTxt),
               StringToDouble(swapTxt), StringToDouble(feeTxt));
     }
   FileClose(h);
   return true;
  }

void LoadData()
  {
   ResetAll();
   bool ok = false;
   if(InpImportCsv != "")
      ok = LoadCsv();
   else
      ok = LoadHistory();
   g_haveHistory = ok;
   if(!ok && InpImportCsv != "")
      g_source = "CSV MISSING: " + InpImportCsv;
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
string BPrev() { return g_prefix + "prev"; }
string BNext() { return g_prefix + "next"; }
string BExport() { return g_prefix + "export"; }
string BRefresh() { return g_prefix + "refresh"; }

void BuildPanel()
  {
   MakeFrame();
   MakeLabel(g_prefix + "title", InpPanelX + PAD_X, InpPanelY + PAD_Y,
             13, UI_TITLE, "Apex Execution Quality Audit");
   MakeLabel(g_prefix + "sub", InpPanelX + PAD_X, InpPanelY + PAD_Y + 19,
             8, UI_MUTED, "");
   for(int i = 0; i < ROW_COUNT; ++i)
     {
      int y = InpPanelY + PAD_Y + TITLE_H + i * ROW_H;
      MakeLabel(RowL(i), InpPanelX + PAD_X, y + 2, 9, UI_LABEL, "");
      MakeLabel(RowV(i), InpPanelX + 230, y, 10, UI_VALUE, "");
     }
   int by = InpPanelY + PAD_Y + TITLE_H + ROW_COUNT * ROW_H + GAP;
   MakeButton(BPrev(),    InpPanelX + PAD_X,       by, 82, "PREV", UI_BTN_OFF);
   MakeButton(BNext(),    InpPanelX + PAD_X + 90,  by, 82, "NEXT", UI_BTN_OFF);
   MakeButton(BRefresh(), InpPanelX + PAD_X + 180, by, 96, "REFRESH", UI_BTN_OFF);
   MakeButton(BExport(),  InpPanelX + PAD_X + 284, by, 150, "EXPORT", UI_BTN_ON);
  }

//+------------------------------------------------------------------+
//| Render / export                                                  |
//+------------------------------------------------------------------+
void SetRow(const int i, const string label, const string value, const color clr)
  {
   SetLabel(RowL(i), label, UI_LABEL);
   SetLabel(RowV(i), value, clr);
  }

string PageTitle()
  {
   if(g_page == 0) return "Summary";
   if(g_page == 1) return "By symbol";
   if(g_page == 2) return "By session (server time)";
   if(g_page == 3) return "By hour (server time)";
   return "By weekday";
  }

string SafeMoney(const double v, const bool measured)
  {
   return measured ? Fmt(v) : NOT_MEASURED;
  }

void RenderPage()
  {
   if(g_prefix == "") return;
   string sub = g_source + "  |  last " + IntegerToString(InpDays) + " d  |  page " +
                IntegerToString(g_page + 1) + "/" + IntegerToString(PAGE_COUNT);
   if(g_lastAction != "")
      sub += "  |  " + g_lastAction;
   SetLabel(g_prefix + "sub", Trunc(sub, 72), UI_MUTED);

   if(g_page == 0)
     {
      bool m = (g_tradeCount > 0);
      SetRow(0, "Closed trades", (g_haveHistory ? IntegerToString(g_tradeCount) : NOT_MEASURED),
             g_haveHistory ? UI_VALUE : UI_ABSENT);
      SetRow(1, "Gross P/L", SafeMoney(g_totalGross, m), m ? (g_totalGross < 0 ? UI_NEG : UI_VALUE) : UI_ABSENT);
      SetRow(2, "Commission cost", SafeMoney(-g_totalComm, m), m ? UI_VALUE : UI_ABSENT);
      SetRow(3, "Swap", SafeMoney(-g_totalSwap, m), m ? UI_VALUE : UI_ABSENT);
      SetRow(4, "Fees", SafeMoney(-g_totalFee, m), m ? UI_VALUE : UI_ABSENT);
      SetRow(5, "Net P/L", SafeMoney(g_totalNet, m), m ? (g_totalNet < 0 ? UI_NEG : (g_totalNet > 0 ? UI_POS : UI_VALUE)) : UI_ABSENT);
      SetRow(6, "Win rate", (m ? DoubleToString(100.0 * (double)g_wins / (double)g_tradeCount, 2) + "%" : NOT_MEASURED),
             m ? UI_VALUE : UI_ABSENT);
      SetRow(7, "Average net / trade", SafeMoney(m ? g_totalNet / (double)g_tradeCount : 0.0, m),
             m ? UI_VALUE : UI_ABSENT);
     }
   else if(g_page == 1)
     {
      int idx[MAX_SYMBOLS];
      for(int i = 0; i < g_symN; ++i) idx[i] = i;
      for(int i = 0; i < g_symN; ++i)
         for(int j = i + 1; j < g_symN; ++j)
            if(g_symNet[idx[j]] > g_symNet[idx[i]])
              {
               int tmp = idx[i]; idx[i] = idx[j]; idx[j] = tmp;
              }
      for(int r = 0; r < ROW_COUNT; ++r)
        {
         if(r < g_symN)
           {
            int k = idx[r];
            string val = Fmt(g_symNet[k]) + "  (" + IntegerToString(g_symCnt[k]) + ")";
            SetRow(r, g_symName[k], val, g_symNet[k] < 0 ? UI_NEG : UI_VALUE);
           }
         else
            SetRow(r, "", "", UI_MUTED);
        }
     }
   else if(g_page == 2)
     {
      for(int r = 0; r < ROW_COUNT; ++r)
        {
         if(r < 4)
           {
            bool has = g_sessCnt[r] > 0;
            string val = has ? Fmt(g_sessNet[r]) + "  (" + IntegerToString(g_sessCnt[r]) + ")" : NOT_MEASURED;
            SetRow(r, g_sessName[r], val, has ? (g_sessNet[r] < 0 ? UI_NEG : UI_VALUE) : UI_ABSENT);
           }
         else
            SetRow(r, "", "", UI_MUTED);
        }
     }
   else if(g_page == 3)
     {
      for(int r = 0; r < ROW_COUNT; ++r)
        {
         if(r < 6)
           {
            bool has = g_hourCnt[r] > 0;
            string val = has ? Fmt(g_hourNet[r]) + "  (" + IntegerToString(g_hourCnt[r]) + ")" : NOT_MEASURED;
            SetRow(r, g_hourName[r], val, has ? (g_hourNet[r] < 0 ? UI_NEG : UI_VALUE) : UI_ABSENT);
           }
         else
            SetRow(r, "", "", UI_MUTED);
        }
     }
   else
     {
      for(int r = 0; r < ROW_COUNT; ++r)
        {
         if(r < 6)
           {
            bool has = g_dowCnt[r] > 0;
            string val = has ? Fmt(g_dowNet[r]) + "  (" + IntegerToString(g_dowCnt[r]) + ")" : NOT_MEASURED;
            SetRow(r, g_dowName[r], val, has ? (g_dowNet[r] < 0 ? UI_NEG : UI_VALUE) : UI_ABSENT);
           }
         else
            SetRow(r, "", "", UI_MUTED);
        }
     }
   ChartRedraw();
  }

string Stamp()
  {
   MqlDateTime dt;
   TimeToStruct(TimeCurrent(), dt);
   return StringFormat("%04d%02d%02d_%02d%02d%02d", dt.year, dt.mon, dt.day, dt.hour, dt.min, dt.sec);
  }

string CsvField(string s)
  {
   StringReplace(s, ",", ";");
   return s;
  }

bool ExportCsv(string &fname)
  {
   fname = "execution_audit_" + Stamp() + ".csv";
   int h = FileOpen(fname, FILE_WRITE | FILE_CSV | FILE_ANSI, ',');
   if(h == INVALID_HANDLE) return false;
   FileWrite(h, "symbol", "side", "volume", "open_time", "close_time", "entry_price",
             "exit_price", "gross", "commission", "swap", "fee");
   for(int i = 0; i < g_tradeCount; ++i)
      FileWrite(h, CsvField(g_tSymbol[i]), (g_tSide[i] > 0 ? "BUY" : "SELL"),
                DoubleToString(g_tVolume[i], 2),
                TimeToString(g_tOpen[i], TIME_DATE | TIME_SECONDS),
                TimeToString(g_tClose[i], TIME_DATE | TIME_SECONDS),
                DoubleToString(g_tEntry[i], 8), DoubleToString(g_tExit[i], 8),
                DoubleToString(g_tGross[i], 2), DoubleToString(g_tComm[i], 2),
                DoubleToString(g_tSwap[i], 2), DoubleToString(g_tFee[i], 2));
   FileClose(h);
   return true;
  }

string HtmlEscape(string s)
  {
   StringReplace(s, "&", "&amp;");
   StringReplace(s, "<", "&lt;");
   StringReplace(s, ">", "&gt;");
   return s;
  }

bool ExportHtml(string &fname)
  {
   fname = "execution_audit_" + Stamp() + ".html";
   int h = FileOpen(fname, FILE_WRITE | FILE_TXT | FILE_ANSI);
   if(h == INVALID_HANDLE) return false;
   FileWriteString(h, "<!doctype html><html><head><meta charset=\"utf-8\"><title>Execution Quality Audit</title>");
   FileWriteString(h, "<style>body{font-family:Consolas,monospace;background:#12141a;color:#e4e9f2;padding:20px}h1{color:#f0f3fa}table{border-collapse:collapse;margin:12px 0}td,th{border:1px solid #60687c;padding:5px 8px;text-align:left}th{background:#262a36}.neg{color:#f23645}.pos{color:#089981}</style></head><body>");
   FileWriteString(h, "<h1>Apex Execution Quality Audit</h1>");
   FileWriteString(h, "<p>Source: " + HtmlEscape(g_source) + " &nbsp; Window: " + IntegerToString(InpDays) + " days &nbsp; Trades: " + IntegerToString(g_tradeCount) + "</p>");
   FileWriteString(h, "<h2>Summary</h2><table><tr><th>Metric</th><th>Value</th></tr>");
   bool m = (g_tradeCount > 0);
   FileWriteString(h, "<tr><td>Gross P/L</td><td>" + (m ? Fmt(g_totalGross) : NOT_MEASURED) + "</td></tr>");
   FileWriteString(h, "<tr><td>Commission cost</td><td>" + (m ? Fmt(-g_totalComm) : NOT_MEASURED) + "</td></tr>");
   FileWriteString(h, "<tr><td>Swap</td><td>" + (m ? Fmt(-g_totalSwap) : NOT_MEASURED) + "</td></tr>");
   FileWriteString(h, "<tr><td>Fees</td><td>" + (m ? Fmt(-g_totalFee) : NOT_MEASURED) + "</td></tr>");
   FileWriteString(h, "<tr><td>Net P/L</td><td>" + (m ? Fmt(g_totalNet) : NOT_MEASURED) + "</td></tr>");
   FileWriteString(h, "<tr><td>Win rate</td><td>" + (m ? DoubleToString(100.0 * (double)g_wins / (double)g_tradeCount, 2) + "%" : NOT_MEASURED) + "</td></tr></table>");
   FileWriteString(h, "<h2>By session</h2><table><tr><th>Session</th><th>Net</th><th>Trades</th></tr>");
   for(int i = 0; i < 4; ++i)
      FileWriteString(h, "<tr><td>" + g_sessName[i] + "</td><td>" + (g_sessCnt[i] > 0 ? Fmt(g_sessNet[i]) : NOT_MEASURED) + "</td><td>" + IntegerToString(g_sessCnt[i]) + "</td></tr>");
   FileWriteString(h, "</table><h2>Closed trades</h2><table><tr><th>Symbol</th><th>Side</th><th>Volume</th><th>Open</th><th>Close</th><th>Gross</th><th>Commission</th><th>Swap</th><th>Fee</th><th>Net</th></tr>");
   for(int i = 0; i < g_tradeCount; ++i)
     {
      FileWriteString(h, "<tr><td>" + HtmlEscape(g_tSymbol[i]) + "</td><td>" + (g_tSide[i] > 0 ? "BUY" : "SELL") +
                       "</td><td>" + DoubleToString(g_tVolume[i], 2) + "</td><td>" +
                       TimeToString(g_tOpen[i], TIME_DATE | TIME_SECONDS) + "</td><td>" +
                       TimeToString(g_tClose[i], TIME_DATE | TIME_SECONDS) + "</td><td>" +
                       Fmt(g_tGross[i]) + "</td><td>" + Fmt(g_tComm[i]) + "</td><td>" +
                       Fmt(g_tSwap[i]) + "</td><td>" + Fmt(g_tFee[i]) + "</td><td>" +
                       Fmt(g_tNet[i]) + "</td></tr>");
     }
   FileWriteString(h, "</table><p>Generated from local account history or imported CSV. NOT MEASURED denotes an unavailable value. This report is a cost audit, not investment advice.</p></body></html>");
   FileClose(h);
   return true;
  }

void DoExport()
  {
   string f1 = "", f2 = "";
   bool ok1 = ExportCsv(f1);
   bool ok2 = ExportHtml(f2);
   if(ok1 && ok2) g_lastAction = "exported " + f1 + " + HTML";
   else if(ok1) g_lastAction = "exported " + f1;
   else if(ok2) g_lastAction = "exported " + f2;
   else g_lastAction = "EXPORT FAILED (see Experts log)";
   PrintFormat("ApexEQA export csv=%d %s html=%d %s", ok1, f1, ok2, f2);
  }

void Refresh()
  {
   LoadData();
   RenderPage();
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
   if(InpDays < 1 || InpDays > 3650) return INIT_PARAMETERS_INCORRECT;
   if(InpRefreshSeconds < 1 || InpRefreshSeconds > 3600) return INIT_PARAMETERS_INCORRECT;
   if(InpStartPage < 0 || InpStartPage >= PAGE_COUNT) return INIT_PARAMETERS_INCORRECT;

   g_prefix = "ApexEQA_" + IntegerToString(ChartID()) + "_";
   g_page = InpStartPage;
   g_lastAction = "READY";
   BuildPanel();
   Refresh();
   EventSetTimer(InpRefreshSeconds);
   return INIT_SUCCEEDED;
  }

void OnTick()
  {
   // Read-only audit is refreshed on its timer and buttons; no per-tick work.
  }

void OnTimer()
  {
   Refresh();
  }

void OnDeinit(const int reason)
  {
   EventKillTimer();
   ObjectsDeleteAll(0, g_prefix);
   ChartRedraw();
   PrintFormat("ApexEQA deinit reason=%d", reason);
  }

void OnChartEvent(const int id, const long &lparam, const double &dparam, const string &sparam)
  {
   if(id == CHARTEVENT_OBJECT_CLICK)
     {
      if(sparam == BPrev())
        {
         ResetButton(BPrev());
         g_page = (g_page + PAGE_COUNT - 1) % PAGE_COUNT;
         RenderPage();
         return;
        }
      if(sparam == BNext())
        {
         ResetButton(BNext());
         g_page = (g_page + 1) % PAGE_COUNT;
         RenderPage();
         return;
        }
      if(sparam == BRefresh())
        {
         ResetButton(BRefresh());
         g_lastAction = "REFRESHED";
         Refresh();
         return;
        }
      if(sparam == BExport())
        {
         ResetButton(BExport());
         DoExport();
         RenderPage();
         return;
        }
     }
   if(id == CHARTEVENT_CHART_CHANGE)
      RenderPage();
  }
//+------------------------------------------------------------------+
