//+------------------------------------------------------------------+
//|  RiskGovernancePanel.mq5 — per-position risk read-out panel       |
//|                                                                   |
//|  System A, PANEL SHAPE. This is plumbing + presentation, not a     |
//|  signal: it opens nothing, sizes nothing and predicts nothing.     |
//|                                                                   |
//|  For every OPEN position on the account it draws one block:        |
//|      entry                 the fill price                          |
//|      stop                  the protective level                    |
//|      take-profit           the target level                        |
//|      money at stop         the loss if the stop is hit             |
//|      money at take-profit  the gain if the target is hit           |
//|      unrealised            the LIVE result, named LOSS when it is  |
//|                            a loss — the honest losing state        |
//|                                                                   |
//|  The unrealised line is the whole product. The marketplace's top-  |
//|  listed experts show no drawdown, no stop and no balance; this     |
//|  panel shows the loss instead of hiding it.                        |
//|                                                                   |
//|  READ-ONLY. A value it cannot compute is the literal token         |
//|  'NOT MEASURED' — never a fabricated 0 a reader takes for a number.|
//+------------------------------------------------------------------+
#property copyright "Apex Growth Systems LLC"
#property link      "https://a2zsoc.com"
#property version   "1.00"
#property strict
#property description "Per open position: entry, stop, take-profit, money at each level, and the live unrealised loss when there is one."

// INVARIANT: risk-limits-inputs — every parameter this panel reads is an input, never a
// constant baked into the logic.
input int    InpPanelX        = 10;           // panel origin X, pixels
input int    InpPanelY        = 20;           // panel origin Y, pixels
input int    InpMaxPositions  = 5;            // most positions to draw
input int    InpFontSize      = 9;            // label font size
input color  InpLossColour    = clrTomato;    // colour for a losing line
input color  InpProfitColour  = clrLimeGreen; // colour for a gaining line
input color  InpNeutralColour = clrSilver;    // colour for a level / neutral line

// INVARIANT: no-martingale — read-only: no scaling, no grid, no averaging down, no recovery.
// INVARIANT: risk-gate — read-only: the panel opens nothing, so it cannot bypass the gate; it
// only reports what the account already holds.
// INVARIANT: stop-always — a position with no stop renders money-at-stop as 'NOT MEASURED',
// never a naked figure that would read as if a stop existed.
// INVARIANT: no-fabricated-metrics — a value this panel cannot compute is the literal token
// 'NOT MEASURED'; a measured zero stays a real 0.00 and is kept distinguishable from it.
// INVARIANT: deinit-cleanup — OnDeinit deletes EVERY object this instance created, by a
// ChartID()-derived prefix, and kills the timer it set.
// INVARIANT: provenance — the BOOK-REF lines below cite the sections implemented.

// BOOK-REF: mql5 p1178 6.4.7 Margin calculation for a future order: OrderCalcMargin
// BOOK-REF: mql5 p1616 7.1.10 Application of graphic resources in trading

#define RGP_ROWS_PER_POSITION 7

// Namespaced by THIS chart's id so two charts never collide, and so teardown can delete
// exactly the objects this instance created.
string g_prefix = "";

//+------------------------------------------------------------------+
//| The object-name prefix for the chart this instance is attached to.|
//+------------------------------------------------------------------+
string PanelPrefix()
  {
   return StringFormat("RiskGovernancePanel_%I64d_", ChartID());
  }

//+------------------------------------------------------------------+
//| Create (or reuse) one text label owned by this panel.            |
//+------------------------------------------------------------------+
void CreateLabel(const string name, const int x, const int y, const string text)
  {
   if(ObjectFind(0, name) < 0)
      ObjectCreate(0, name, OBJ_LABEL, 0, 0, 0);
   ObjectSetInteger(0, name, OBJPROP_CORNER, CORNER_LEFT_UPPER);
   ObjectSetInteger(0, name, OBJPROP_XDISTANCE, x);
   ObjectSetInteger(0, name, OBJPROP_YDISTANCE, y);
   ObjectSetInteger(0, name, OBJPROP_COLOR, InpNeutralColour);
   ObjectSetInteger(0, name, OBJPROP_FONTSIZE, InpFontSize);
   ObjectSetInteger(0, name, OBJPROP_SELECTABLE, false);
   ObjectSetString(0, name, OBJPROP_TEXT, text);
  }

//+------------------------------------------------------------------+
//| Build every chart object this panel owns: a title plus one row    |
//| per position, each position taking RGP_ROWS_PER_POSITION rows.    |
//+------------------------------------------------------------------+
void CreatePanelObjects()
  {
   CreateLabel(g_prefix + "Title", InpPanelX, InpPanelY, "RISK GOVERNANCE PANEL");
   for(int p = 0; p < InpMaxPositions; ++p)
     {
      for(int r = 0; r < RGP_ROWS_PER_POSITION; ++r)
        {
         int row = p * RGP_ROWS_PER_POSITION + r;
         CreateLabel(g_prefix + "Row" + IntegerToString(row),
                     InpPanelX, InpPanelY + 18 + row * 14, "");
        }
     }
  }

//+------------------------------------------------------------------+
//| INVARIANT: deinit-cleanup — delete EVERY object this panel made. |
//| The prefix is ChartID()-derived, so this removes exactly this     |
//| chart's objects and never touches another chart's.               |
//+------------------------------------------------------------------+
void DeletePanelObjects()
  {
   for(int i = ObjectsTotal(0) - 1; i >= 0; --i)
     {
      string name = ObjectName(0, i);
      if(StringFind(name, g_prefix) == 0)
         ObjectDelete(0, name);
     }
   ObjectsDeleteAll(0, g_prefix);   // belt-and-braces sweep of the same prefix
  }

//+------------------------------------------------------------------+
//| Render a price level. A level we could not read is the literal    |
//| token 'NOT MEASURED'.                                            |
//+------------------------------------------------------------------+
string LevelCell(const bool measurable, const double value, const int digits)
  {
   if(!measurable)
      return "NOT MEASURED";
   return DoubleToString(value, digits);
  }

//+------------------------------------------------------------------+
//| Render money at a level. A figure we could not compute is the     |
//| literal token 'NOT MEASURED'; a measured zero is a real 0.00.     |
//+------------------------------------------------------------------+
string MoneyCell(const bool measurable, const double value)
  {
   if(!measurable)
      return "NOT MEASURED";
   return DoubleToString(value, 2);
  }

//+------------------------------------------------------------------+
//| THE PRODUCT: the live unrealised result for a position. A         |
//| negative value is named a LOSS — the panel must show the honest,  |
//| losing state rather than an unlabelled negative number.           |
//+------------------------------------------------------------------+
string UnrealisedCell(const bool measurable, const double value)
  {
   if(!measurable)
      return "NOT MEASURED";
   if(value < 0.0)
      return "LOSS " + DoubleToString(value, 2);
   return DoubleToString(value, 2);
  }

//+------------------------------------------------------------------+
//| Money at a price level, signed by direction:                      |
//|     direction * ((level - entry) / tickSize) * tickValue * lots   |
//| False when the level is absent or the broker tick data is         |
//| unavailable — never a fabricated figure.                          |
//+------------------------------------------------------------------+
bool MoneyAtLevel(const double entry, const double level, const double lots,
                  const bool isBuy, const string symbol, double &money)
  {
   money = 0.0;
   if(level <= 0.0 || lots <= 0.0)
      return false;
   double tickValue = SymbolInfoDouble(symbol, SYMBOL_TRADE_TICK_VALUE);
   double tickSize  = SymbolInfoDouble(symbol, SYMBOL_TRADE_TICK_SIZE);
   if(tickValue <= 0.0 || tickSize <= 0.0)
      return false;
   double direction = isBuy ? 1.0 : -1.0;
   money = direction * ((level - entry) / tickSize) * tickValue * lots;
   return true;
  }

//+------------------------------------------------------------------+
//| The live unrealised result for one ticket, straight from the      |
//| terminal's own figures (profit + swap). False when the position   |
//| cannot be selected — never a fabricated number.                   |
//+------------------------------------------------------------------+
bool UnrealisedMoney(const ulong ticket, double &money)
  {
   money = 0.0;
   if(ticket == 0 || !PositionSelectByTicket(ticket))
      return false;
   money = PositionGetDouble(POSITION_PROFIT) + PositionGetDouble(POSITION_SWAP);
   return true;
  }

//+------------------------------------------------------------------+
//| Write one rendered row onto its label, colouring it as asked.     |
//+------------------------------------------------------------------+
void SetRow(const int index, const string text, const color clr)
  {
   string name = g_prefix + "Row" + IntegerToString(index);
   if(ObjectFind(0, name) < 0)
      return;
   ObjectSetString(0, name, OBJPROP_TEXT, text);
   ObjectSetInteger(0, name, OBJPROP_COLOR, clr);
  }

//+------------------------------------------------------------------+
//| Draw one open position: entry, stop, take-profit, the money at    |
//| each level, and the live unrealised result. The selected position |
//| is assumed already loaded by the caller.                          |
//+------------------------------------------------------------------+
void RenderPosition(const int baseRow)
  {
   string symbol    = PositionGetString(POSITION_SYMBOL);
   ulong  ticket    = PositionGetInteger(POSITION_TICKET);
   bool   isBuy     = ((ENUM_POSITION_TYPE)PositionGetInteger(POSITION_TYPE) == POSITION_TYPE_BUY);
   double lots      = PositionGetDouble(POSITION_VOLUME);
   double entry     = PositionGetDouble(POSITION_PRICE_OPEN);
   double stopLevel = PositionGetDouble(POSITION_SL);
   double takeLevel = PositionGetDouble(POSITION_TP);
   int    digits    = (int)SymbolInfoInteger(symbol, SYMBOL_DIGITS);
   string side      = isBuy ? "BUY" : "SELL";

   SetRow(baseRow + 0,
          StringFormat("%s #%I64u %s %.2f lots", symbol, ticket, side, lots),
          InpNeutralColour);

   SetRow(baseRow + 1, "entry: " + LevelCell(true, entry, digits), InpNeutralColour);

   bool haveStop = (stopLevel > 0.0);
   SetRow(baseRow + 2, "stop: " + LevelCell(haveStop, stopLevel, digits),
          haveStop ? InpNeutralColour : InpLossColour);

   bool haveTake = (takeLevel > 0.0);
   SetRow(baseRow + 3, "take-profit: " + LevelCell(haveTake, takeLevel, digits),
          haveTake ? InpNeutralColour : InpLossColour);

   double atStop = 0.0;
   double atTake = 0.0;
   bool haveAtStop = haveStop && MoneyAtLevel(entry, stopLevel, lots, isBuy, symbol, atStop);
   bool haveAtTake = haveTake && MoneyAtLevel(entry, takeLevel, lots, isBuy, symbol, atTake);

   SetRow(baseRow + 4, "money at stop: " + MoneyCell(haveAtStop, atStop),
          haveAtStop ? InpLossColour : InpNeutralColour);
   SetRow(baseRow + 5, "money at take-profit: " + MoneyCell(haveAtTake, atTake),
          haveAtTake ? InpProfitColour : InpNeutralColour);

   double live = 0.0;
   bool haveLive = UnrealisedMoney(ticket, live);
   SetRow(baseRow + 6, "unrealised: " + UnrealisedCell(haveLive, live),
          (haveLive && live < 0.0) ? InpLossColour : InpProfitColour);
  }

//+------------------------------------------------------------------+
//| Recompute every block and repaint the panel. Unused slots are     |
//| blanked so a stale block never lingers after a position closes.   |
//+------------------------------------------------------------------+
void RenderPanel()
  {
   int total = PositionsTotal();
   int shown = 0;

   for(int i = 0; i < total && shown < InpMaxPositions; ++i)
     {
      ulong ticket = PositionGetTicket(i);
      if(ticket == 0 || !PositionSelectByTicket(ticket))
         continue;
      RenderPosition(shown * RGP_ROWS_PER_POSITION);
      ++shown;
     }

   for(int p = shown; p < InpMaxPositions; ++p)
     {
      int base = p * RGP_ROWS_PER_POSITION;
      for(int r = 0; r < RGP_ROWS_PER_POSITION; ++r)
         SetRow(base + r, "", InpNeutralColour);
     }

   if(total <= 0)
      SetRow(0, "no open positions", InpNeutralColour);

   ChartRedraw(0);
  }

//+------------------------------------------------------------------+
int OnInit()
  {
   if(InpMaxPositions < 1)
      return INIT_PARAMETERS_INCORRECT;
   g_prefix = PanelPrefix();
   CreatePanelObjects();
   EventSetTimer(1);
   RenderPanel();
   return INIT_SUCCEEDED;
  }

//+------------------------------------------------------------------+
void OnDeinit(const int reason)
  {
   EventKillTimer();          // symmetric with the EventSetTimer() in OnInit()
   DeletePanelObjects();      // delete every object this panel created
   ChartRedraw(0);
   PrintFormat("RiskGovernancePanel deinit reason=%d", reason);
  }

//+------------------------------------------------------------------+
void OnTick()
  {
   RenderPanel();
  }

//+------------------------------------------------------------------+
void OnTimer()
  {
   RenderPanel();
  }

//+------------------------------------------------------------------+
void OnChartEvent(const int id, const long &lparam, const double &dparam, const string &sparam)
  {
   if(id == CHARTEVENT_CHART_CHANGE || id == CHARTEVENT_OBJECT_CLICK)
      RenderPanel();
  }
//+------------------------------------------------------------------+
