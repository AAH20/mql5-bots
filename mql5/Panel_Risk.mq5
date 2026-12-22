
//+------------------------------------------------------------------+
//|  Panel_Risk.mq5 — the read-only risk panel (PRODUCT)              |
//|                                                                  |
//|  Draws a six-row risk read-out for the account:                   |
//|    Risk amount      equity * risk%                               |
//|    Position size    risk-based lot size (risk-first, no grid)    |
//|    Exposure         sum(lots * current price) over open trades   |
//|    Margin estimate  OrderCalcMargin() over the open positions    |
//|    Money at stop    the currency result if EVERY open position's  |
//|                     stop is hit — a loss by construction          |
//|    Unrealised P/L   the LIVE result, named LOSS when it is one    |
//|                                                                  |
//|  The unrealised row is the product. The marketplace's top-listed  |
//|  experts show no drawdown, no stop and no losing state; this      |
//|  panel renders the honest losing one instead of hiding it.        |
//|                                                                  |
//|  READ-ONLY: this panel never sends an order and has no order      |
//|  path. Its whole contract is that a value it CANNOT compute is    |
//|  shown as the literal token 'NOT MEASURED' — never a fabricated   |
//|  0 that a reader would take for a measurement. A genuinely        |
//|  measured zero still shows 0.00, so the two stay distinguishable. |
//|                                                                  |
//|  It is not a signal, not an EA and not a strategy. It makes no    |
//|  performance claim of any kind: it reports what the account       |
//|  already holds.                                                   |
//|                                                                  |
//|  RENDER (H2) — the panel is a FRAME plus a two-column GRID:       |
//|    * one positioned parent (the frame rectangle); every child is   |
//|      placed from the frame's own origin and the layout constants,  |
//|      never from a bare chart coordinate;                          |
//|    * a three-step type scale (title / value / label);              |
//|    * one accent for the row that matters most, and a distinct      |
//|      tone for an absent value — not a colour per row;              |
//|    * the numeric column is a fixed-x grid: every value is padded to |
//|      the same character count, so the figures line up;             |
//|    * a fixed row height and a fixed gutter give the eye a rhythm.  |
//|  MOTION BUDGET: this surface is repainted on every tick, so it     |
//|  gets NO motion. Nothing in the render path interpolates: each     |
//|  state is written in one step and ChartRedraw() paints it.         |
//+------------------------------------------------------------------+
#property copyright "Apex Growth Systems LLC"
#property version   "1.02"
#property strict
#property description "Read-only risk panel: risk amount, position size, exposure, margin estimate, money at the stop and the live unrealised loss."

// One-shot guard: the render function runs on every tick, so an unguarded PrintFormat
// floods the tester log (measured: one line per tick, 300 MB of log). Emit once.
// Declared AFTER the #property block: a declaration before it compiles clean and
// then wedges the tester at runtime.
bool g_renderLogged = false;

// ------------------------------------------------------------------ UI system (H2)
// MOTION BUDGET: a surface repainted on every tick gets NO motion. Declared as a token so
// the budget is a property of the panel rather than a comment; nothing reads it because
// nothing animates.
#define MOTION_MS 0

// A three-step TYPE SCALE. Hierarchy comes from SIZE, not from a colour per row.
#define TYP_TITLE 13            // the panel's name
#define TYP_VALUE 11            // the figure the reader came for
#define TYP_LABEL  8            // the row's name
// A 10 pt line box sits one pixel lower than a 9 pt one, so the label is nudged down by
// one pixel to share the value's baseline instead of sitting a pixel high.
#define LABEL_BASELINE 2

// LAYOUT. The frame is the positioned parent; every child derives from its origin plus
// these offsets, so no element carries a bare chart coordinate and the row rhythm is
// fixed in exactly one place.
#define LAY_PAD_X    12         // inner padding, left and right
#define LAY_PAD_Y    10         // inner padding, top and bottom
#define LAY_ROW_H    18         // fixed row height — the scan rhythm
#define LAY_GUTTER   16         // fixed gap between the label column and the value column
#define LAY_TITLE_H  24         // title band height

// The numeric column is a GRID: every value is padded to exactly VAL_CHARS characters and
// written at ONE fixed x, so the figures line up character for character however their
// magnitudes differ — "1000.00" and "10.00" put their decimal points in the same place.
#define VAL_CHARS    12

// The advance width of the panel's monospace face, in pixels. Declared so the frame is
// sized from its CONTENT (characters * advance) rather than from a magic number.
#define UI_CHAR_W     7         // the advance at TYP_LABEL
#define UI_VAL_CHAR_W 9         // the advance at TYP_VALUE
#define LAB_COL_CHARS 15        // the longest label: "Margin estimate"
#define LAB_COL_W     (LAB_COL_CHARS * UI_CHAR_W)
#define VAL_COL_W     (VAL_CHARS * UI_VAL_CHAR_W)

#define RISK_W (LAY_PAD_X + LAB_COL_W + LAY_GUTTER + VAL_COL_W + LAY_PAD_X)
#define RISK_H (LAY_PAD_Y + LAY_TITLE_H + RISK_TOTAL_ROWS * LAY_ROW_H + LAY_PAD_Y)

// PALETTE. One surface, one text ramp, ONE accent, and a distinct tone for an absent
// value. Every text/background pair below is >= 4.5:1 (WCAG AA); the frame edge is
// >= 3:1 as a non-text component. Contrast is asserted by tests/test_panel_ui_contract.py.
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
#define UI_TAB_ON  C'58,106,176'
#define UI_TAB_OFF C'38,42,54'


// INVARIANT: risk-limits-inputs — every parameter the panel uses is an input, never a
// constant baked into the logic.
input double InpRiskPct         = 1.0;         // risk per trade as a PERCENT of account equity
input double InpStopDistancePts = 100.0;       // assumed stop distance, in points
input int    InpPanelX          = 12;          // panel origin X, pixels
input int    InpPanelY          = 20;          // panel origin Y, pixels
input color  InpNeutralColour   = UI_VALUE;         // colour for a measured value
input color  InpLossColour      = UI_NEG;           // colour for a losing money row
input color  InpProfitColour    = UI_POS;           // colour for a gaining money row
input color  InpAbsentColour    = UI_ABSENT;        // colour for a value that is NOT MEASURED

// INVARIANT: provenance — cite the book section this panel implements (doc + page).
// BOOK-REF: mql5 p1178 6.4.7 Margin calculation for a future order: OrderCalcMargin
// BOOK-REF: mql5 p1616 7.1.10 Application of graphic resources in trading
// BOOK-REF: mql5 p960 5.8.11 Defining anchor point on the object — OBJ_LABEL carries
//           OBJPROP_ANCHOR, which the row grid is laid out against.

// INVARIANT: no-martingale — the size shown is risk-first (equity * risk / stop); there is
// no recovery scaling, no grid, no doubling after a loss.
// INVARIANT: risk-gate — this panel is read-only: it opens nothing, so it cannot bypass the
// gate. It only reports what the gate would size and what the account already holds.
// INVARIANT: stop-always — the size shown always assumes a non-zero stop; a missing stop
// yields 'NOT MEASURED' rather than a naked, stop-less lot figure. The money-at-stop row
// holds the same line: a leg with no stop voids the WHOLE row, because a partial sum
// presented as the total would be a fabricated number.
// INVARIANT: no-fabricated-metrics — a figure the panel cannot compute is shown as the
// literal token 'NOT MEASURED'; nothing here invents a plausible-looking number.
// INVARIANT: read-only-account — the panel places no order, sizes no position and holds no
// risk budget; it has no order path and none may be added to it.
// INVARIANT: deinit-cleanup — OnDeinit deletes every object this panel created, by a
// ChartID()-derived prefix, and kills the timer it set.

#define RISK_ROW_COUNT  6
#define RISK_FOOTER_ROW RISK_ROW_COUNT          // the read-only boundary line's row slot
#define RISK_TOTAL_ROWS (RISK_ROW_COUNT + 1)

// Namespaced by THIS chart's id so two charts never collide, and so teardown can delete
// exactly the objects this instance created.
string g_prefix = "";

// The positioned parent. Every child's coordinates are derived from it.
struct UiFrame
  {
   int x;
   int y;
   int w;
   int h;
  };
UiFrame g_frame;

//+------------------------------------------------------------------+
//| The object-name prefix for the chart this instance is attached to.|
//+------------------------------------------------------------------+
string PanelPrefix()
  {
   return StringFormat("PanelRisk_%I64d_", ChartID());
  }

//+------------------------------------------------------------------+
//| LAYOUT PRIMITIVES. Each one answers "where does this child go"   |
//| in terms of the frame and the layout constants — never a literal. |
//+------------------------------------------------------------------+
int UiTitleY()
  {
   return g_frame.y + LAY_PAD_Y;
  }

int UiRowY(const int index)
  {
   return g_frame.y + LAY_PAD_Y + LAY_TITLE_H + index * LAY_ROW_H;
  }

int UiLabelX()
  {
   return g_frame.x + LAY_PAD_X;
  }

int UiValueX()
  {
   // The numeric column starts one fixed gutter after the label column. Because every value
   // is padded to VAL_CHARS characters, a FIXED x is all it takes to align the column.
   return g_frame.x + LAY_PAD_X + LAB_COL_W + LAY_GUTTER;
  }

//+------------------------------------------------------------------+
//| Pad a value to the numeric column's fixed character count. Every  |
//| figure in the column then occupies the same number of characters, |
//| so a right-anchored column lines up digit for digit. A value that |
//| is already longer is NOT truncated: it keeps every character it   |
//| carries and simply extends leftwards.                             |
//+------------------------------------------------------------------+
string UiPad(const string text)
  {
   const int n = StringLen(text);
   if(n >= VAL_CHARS)
      return text;
   string pad = "";
   for(int i = n; i < VAL_CHARS; ++i)
      pad += " ";
   return pad + text;
  }

//+------------------------------------------------------------------+
//| Create (or reuse) one text label owned by this panel.            |
//+------------------------------------------------------------------+
void UiText(const string name, const int x, const int y, const int size, const color clr)
  {
   if(ObjectFind(0, name) < 0)
      ObjectCreate(0, name, OBJ_LABEL, 0, 0, 0);
   ObjectSetInteger(0, name, OBJPROP_CORNER, CORNER_LEFT_UPPER);
   ObjectSetInteger(0, name, OBJPROP_XDISTANCE, x);
   ObjectSetInteger(0, name, OBJPROP_YDISTANCE, y);
   ObjectSetInteger(0, name, OBJPROP_ANCHOR, ANCHOR_LEFT_UPPER);
   ObjectSetString(0, name, OBJPROP_FONT, UI_FONT);
   ObjectSetInteger(0, name, OBJPROP_FONTSIZE, size);
   ObjectSetInteger(0, name, OBJPROP_COLOR, clr);
   ObjectSetInteger(0, name, OBJPROP_SELECTABLE, false);
   ObjectSetInteger(0, name, OBJPROP_HIDDEN, true);
   ObjectSetInteger(0, name, OBJPROP_BACK, false);
   ObjectSetInteger(0, name, OBJPROP_ZORDER, 1);
  }

// The frame itself: the one object whose coordinates ARE the panel's, and therefore the
// positioned parent every other object is placed against.
void UiFrameRect(const string name)
  {
   if(ObjectFind(0, name) < 0)
      ObjectCreate(0, name, OBJ_RECTANGLE_LABEL, 0, 0, 0);
   ObjectSetInteger(0, name, OBJPROP_CORNER, CORNER_LEFT_UPPER);
   ObjectSetInteger(0, name, OBJPROP_XDISTANCE, g_frame.x);
   ObjectSetInteger(0, name, OBJPROP_YDISTANCE, g_frame.y);
   ObjectSetInteger(0, name, OBJPROP_XSIZE, g_frame.w);
   ObjectSetInteger(0, name, OBJPROP_YSIZE, g_frame.h);
   ObjectSetInteger(0, name, OBJPROP_BGCOLOR, UI_BG);
   ObjectSetInteger(0, name, OBJPROP_BORDER_TYPE, BORDER_FLAT);
   ObjectSetInteger(0, name, OBJPROP_COLOR, UI_BORDER);
   ObjectSetInteger(0, name, OBJPROP_BACK, false);
   ObjectSetInteger(0, name, OBJPROP_SELECTABLE, false);
   ObjectSetInteger(0, name, OBJPROP_HIDDEN, true);
   ObjectSetInteger(0, name, OBJPROP_ZORDER, 0);
  }

string RowLabelName(const int index)
  {
   return g_prefix + "RowLabel" + IntegerToString(index);
  }

string RowValueName(const int index)
  {
   return g_prefix + "RowValue" + IntegerToString(index);
  }

//+------------------------------------------------------------------+
//| Build every chart object this panel owns.                        |
//+------------------------------------------------------------------+
void CreatePanelObjects()
  {
   UiFrameRect(g_prefix + "frame");
   UiText(g_prefix + "title", UiLabelX(), UiTitleY(), TYP_TITLE, UI_TITLE);
   ObjectSetString(0, g_prefix + "title", OBJPROP_TEXT, "RISK PANEL");

   for(int i = 0; i < RISK_ROW_COUNT; ++i)
     {
      UiText(RowLabelName(i), UiLabelX(), UiRowY(i) + LABEL_BASELINE, TYP_LABEL, UI_LABEL);
      UiText(RowValueName(i), UiValueX(), UiRowY(i), TYP_VALUE, UI_VALUE);
     }

   ObjectSetString(0, RowLabelName(0), OBJPROP_TEXT, "Risk amount");
   ObjectSetString(0, RowLabelName(1), OBJPROP_TEXT, "Position size");
   ObjectSetString(0, RowLabelName(2), OBJPROP_TEXT, "Exposure");
   ObjectSetString(0, RowLabelName(3), OBJPROP_TEXT, "Margin estimate");
   ObjectSetString(0, RowLabelName(4), OBJPROP_TEXT, "Money at stop");
   ObjectSetString(0, RowLabelName(5), OBJPROP_TEXT, "Unrealised P/L");
   // THE ONE ACCENT: the live unrealised row is the product — the losing state the
   // marketplace's top listings do not show — so it, and nothing else, carries it.
   ObjectSetInteger(0, RowLabelName(5), OBJPROP_COLOR, UI_ACCENT);

   // The read-only boundary, stated on the chart rather than only in a comment.
   UiText(g_prefix + "footer", UiLabelX(), UiRowY(RISK_FOOTER_ROW) + LABEL_BASELINE,
          TYP_LABEL, UI_MUTED);
   ObjectSetString(0, g_prefix + "footer", OBJPROP_TEXT, "read-only: no order path");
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
//| Render one risk cell. A value we could not compute is the literal |
//| token 'NOT MEASURED'; a measured zero is a real 0.00 and is kept  |
//| distinguishable from "never measured".                           |
//+------------------------------------------------------------------+
string RiskCell(const bool measurable, const double value)
  {
   if(!measurable)
      return "NOT MEASURED";
   return DoubleToString(value, 2);
  }

//+------------------------------------------------------------------+
//| Render one MONEY cell. A figure we could not compute is the       |
//| literal token 'NOT MEASURED'; a negative figure is NAMED a LOSS   |
//| so a reader cannot mistake a live drawdown for an ordinary number.|
//+------------------------------------------------------------------+
string LossCell(const bool measurable, const double value)
  {
   if(!measurable)
      return "NOT MEASURED";
   if(value < 0.0)
      return "LOSS " + DoubleToString(value, 2);
   return DoubleToString(value, 2);
  }

//+------------------------------------------------------------------+
//| Risk amount = equity * risk%. False when equity is unknown.      |
//+------------------------------------------------------------------+
bool RiskAmount(double &amount)
  {
   amount = 0.0;
   double equity = AccountInfoDouble(ACCOUNT_EQUITY);
   if(equity <= 0.0 || InpRiskPct < 0.0)
      return false;
   amount = equity * (InpRiskPct / 100.0);
   return true;
  }

//+------------------------------------------------------------------+
//| Risk-based position size in lots. False on a zero/unknown stop,  |
//| unknown equity, or a size below the broker minimum.             |
//+------------------------------------------------------------------+
bool PositionSize(double &size)
  {
   size = 0.0;
   double equity = AccountInfoDouble(ACCOUNT_EQUITY);
   if(equity <= 0.0 || InpRiskPct <= 0.0 || InpStopDistancePts <= 0.0)
      return false;
   double tickValue = SymbolInfoDouble(_Symbol, SYMBOL_TRADE_TICK_VALUE);
   if(tickValue <= 0.0)
      return false;
   double riskCash = equity * (InpRiskPct / 100.0);
   double lots = riskCash / (InpStopDistancePts * tickValue);
   double step = SymbolInfoDouble(_Symbol, SYMBOL_VOLUME_STEP);
   if(step > 0.0)
      lots = MathFloor(lots / step) * step;
   double minLot = SymbolInfoDouble(_Symbol, SYMBOL_VOLUME_MIN);
   if(lots < minLot)
      return false;
   size = lots;
   return true;
  }

//+------------------------------------------------------------------+
//| Exposure = sum(lots * current price) over the open positions.    |
//| False when there is nothing open, or a leg cannot be read.       |
//+------------------------------------------------------------------+
bool OpenExposure(double &exposure)
  {
   exposure = 0.0;
   int total = PositionsTotal();
   if(total <= 0)
      return false;
   double sum = 0.0;
   for(int i = 0; i < total; ++i)
     {
      ulong ticket = PositionGetTicket(i);
      if(ticket == 0 || !PositionSelectByTicket(ticket))
         return false;
      double volume = PositionGetDouble(POSITION_VOLUME);
      double price  = PositionGetDouble(POSITION_PRICE_CURRENT);
      if(volume <= 0.0 || price <= 0.0)
         return false;
      sum += volume * price;
     }
   exposure = sum;
   return true;
  }

//+------------------------------------------------------------------+
//| Margin estimate via the terminal's own model.                    |
//| BOOK-REF: mql5 p1178 6.4.7 OrderCalcMargin — the same call the   |
//| book uses to price a future order's margin before sending it.    |
//| False when nothing is open or the terminal refuses the calc.     |
//+------------------------------------------------------------------+
bool OpenMargin(double &marginValue)
  {
   marginValue = 0.0;
   int total = PositionsTotal();
   if(total <= 0)
      return false;
   double sum = 0.0;
   for(int i = 0; i < total; ++i)
     {
      ulong ticket = PositionGetTicket(i);
      if(ticket == 0 || !PositionSelectByTicket(ticket))
         return false;
      ENUM_POSITION_TYPE ptype = (ENUM_POSITION_TYPE)PositionGetInteger(POSITION_TYPE);
      ENUM_ORDER_TYPE otype = (ptype == POSITION_TYPE_BUY) ? ORDER_TYPE_BUY : ORDER_TYPE_SELL;
      double volume = PositionGetDouble(POSITION_VOLUME);
      double price  = PositionGetDouble(POSITION_PRICE_CURRENT);
      double oneLeg = 0.0;
      if(!OrderCalcMargin(otype, PositionGetString(POSITION_SYMBOL), volume, price, oneLeg))
         return false;
      sum += oneLeg;
     }
   marginValue = sum;
   return true;
  }

//+------------------------------------------------------------------+
//| MONEY AT THE STOP — the currency result if EVERY open position's  |
//| own stop is hit:                                                  |
//|     direction * ((stop - entry) / tickSize) * tickValue * lots     |
//| It is a loss by construction, so it renders as a negative figure   |
//| named a LOSS.                                                     |
//|                                                                   |
//| ALL-OR-NOTHING, deliberately: a leg with no stop, or a leg whose   |
//| tick data cannot be read, voids the WHOLE row. Skipping that leg   |
//| and reporting the rest would present a PARTIAL SUM as the total —  |
//| a fabricated figure, which is exactly the defect this panel exists |
//| to refuse. Nothing open means the row is NOT MEASURED, never 0.00. |
//+------------------------------------------------------------------+
bool MoneyAtStop(double &money)
  {
   money = 0.0;
   int total = PositionsTotal();
   if(total <= 0)
      return false;
   double sum = 0.0;
   for(int i = 0; i < total; ++i)
     {
      ulong ticket = PositionGetTicket(i);
      if(ticket == 0 || !PositionSelectByTicket(ticket))
         return false;                      // a leg we cannot read voids the row
      string symbol    = PositionGetString(POSITION_SYMBOL);
      double lots      = PositionGetDouble(POSITION_VOLUME);
      double entry     = PositionGetDouble(POSITION_PRICE_OPEN);
      double stopLevel = PositionGetDouble(POSITION_SL);
      if(lots <= 0.0 || stopLevel <= 0.0)
         return false;                      // no stop: the row is NOT MEASURED
      double tickValue = SymbolInfoDouble(symbol, SYMBOL_TRADE_TICK_VALUE);
      double tickSize  = SymbolInfoDouble(symbol, SYMBOL_TRADE_TICK_SIZE);
      if(tickValue <= 0.0 || tickSize <= 0.0)
         return false;
      bool isBuy = ((ENUM_POSITION_TYPE)PositionGetInteger(POSITION_TYPE) == POSITION_TYPE_BUY);
      double direction = isBuy ? 1.0 : -1.0;
      sum += direction * ((stopLevel - entry) / tickSize) * tickValue * lots;
     }
   money = sum;
   return true;
  }

//+------------------------------------------------------------------+
//| THE PRODUCT — the LIVE unrealised result over the open positions, |
//| straight from the terminal's own figures (profit + swap).         |
//| Nothing open means NOT MEASURED, never a fabricated 0.00.         |
//+------------------------------------------------------------------+
bool UnrealisedTotal(double &money)
  {
   money = 0.0;
   int total = PositionsTotal();
   if(total <= 0)
      return false;
   double sum = 0.0;
   for(int i = 0; i < total; ++i)
     {
      ulong ticket = PositionGetTicket(i);
      if(ticket == 0 || !PositionSelectByTicket(ticket))
         return false;
      sum += PositionGetDouble(POSITION_PROFIT) + PositionGetDouble(POSITION_SWAP);
     }
   money = sum;
   return true;
  }

//+------------------------------------------------------------------+
//| Write one rendered VALUE onto its row, in the tone asked for.    |
//| The value is padded to the column's fixed character count, so the |
//| column stays a grid.                                             |
//+------------------------------------------------------------------+
void SetRowValue(const int index, const string text, const color clr)
  {
   const string name = RowValueName(index);
   if(ObjectFind(0, name) < 0)
      return;
   ObjectSetString(0, name, OBJPROP_TEXT, UiPad(text));
   ObjectSetInteger(0, name, OBJPROP_COLOR, clr);
  }

//+------------------------------------------------------------------+
//| Recompute every row and repaint the panel.                       |
//| ONE tone rule for the whole panel: an absent value is the ABSENT  |
//| tone, a measured one is the value tone, and only the two money    |
//| rows carry a state colour. Nothing is written in two steps, so    |
//| there is no transition to animate.                               |
//+------------------------------------------------------------------+
void RenderPanel()
  {
   double amount = 0.0, size = 0.0, exposure = 0.0, marginValue = 0.0;
   double atStop = 0.0, live = 0.0;
   bool haveAmount   = RiskAmount(amount);
   bool haveSize     = PositionSize(size);
   bool haveExposure = OpenExposure(exposure);
   bool haveMargin   = OpenMargin(marginValue);
   bool haveAtStop   = MoneyAtStop(atStop);
   bool haveLive     = UnrealisedTotal(live);

   SetRowValue(0, RiskCell(haveAmount, amount),
               haveAmount ? InpNeutralColour : InpAbsentColour);
   SetRowValue(1, RiskCell(haveSize, size),
               haveSize ? InpNeutralColour : InpAbsentColour);
   SetRowValue(2, RiskCell(haveExposure, exposure),
               haveExposure ? InpNeutralColour : InpAbsentColour);
   SetRowValue(3, RiskCell(haveMargin, marginValue),
               haveMargin ? InpNeutralColour : InpAbsentColour);
   SetRowValue(4, LossCell(haveAtStop, atStop),
               haveAtStop ? ((atStop < 0.0) ? InpLossColour : InpNeutralColour) : InpAbsentColour);
   SetRowValue(5, LossCell(haveLive, live),
               haveLive ? ((live < 0.0) ? InpLossColour : InpProfitColour) : InpAbsentColour);

   // The Journal line carries the SAME strings the chart shows, so the rendered state is
   // machine-readable from the tester log without a screenshot. It prints what was drawn.
   if(!g_renderLogged)
     {
      g_renderLogged = true;

      PrintFormat("Panel_Risk render: amount=%s size=%s exposure=%s margin=%s atStop=%s live=%s",
               RiskCell(haveAmount, amount), RiskCell(haveSize, size), RiskCell(haveExposure, exposure),
               RiskCell(haveMargin, marginValue), LossCell(haveAtStop, atStop), LossCell(haveLive, live));
     }

   ChartRedraw(0);
  }

//+------------------------------------------------------------------+
int OnInit()
  {
   if(InpRiskPct < 0.0 || InpRiskPct > 100.0)
      return INIT_PARAMETERS_INCORRECT;
   if(InpStopDistancePts <= 0.0)
      return INIT_PARAMETERS_INCORRECT;
   g_prefix = PanelPrefix();
   // The frame: the panel's own coordinates, from which every child is derived.
   g_frame.x = InpPanelX;
   g_frame.y = InpPanelY;
   g_frame.w = RISK_W;
   g_frame.h = RISK_H;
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
   PrintFormat("Panel_Risk deinit reason=%d", reason);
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
