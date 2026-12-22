
//+------------------------------------------------------------------+
//|  Panel_Core.mq5 — L1/L2 on-chart panel framework (mql5-bots)     |
//|                                                                  |
//|  The shared SHELL of the fleet's on-chart trade panel. It draws a |
//|  bordered, screen-anchored panel and routes button clicks, but it |
//|  owns no tab of its own: the risk, journal and news tabs are      |
//|  separate modules that register through PanelRegisterTab() and    |
//|  install their click handling through PanelSetActionHandler().    |
//|                                                                  |
//|  Every object this file creates is named with a ChartID()-derived |
//|  prefix, so several panels can run on several charts at once      |
//|  without colliding, and ObjectsDeleteAll() can only ever touch    |
//|  this chart's own objects.                                        |
//|                                                                  |
//|  RENDER (H2) — a FRAME plus a row grid, the same system the five  |
//|  sibling panels use:                                             |
//|    * one positioned parent (the frame rectangle); every child is   |
//|      placed from the frame's origin and the layout constants, so   |
//|      no element carries a bare chart coordinate;                   |
//|    * a three-step type scale (title / value / label);              |
//|    * one accent, and a distinct tone for an absent value;          |
//|    * the value column is a fixed-x grid: every value is padded to  |
//|      the same character count, so the figures line up;             |
//|    * a fixed row height and a fixed gutter give the eye a rhythm.  |
//|  MOTION BUDGET: this surface is repainted on every tick, so it     |
//|  gets NO motion. Nothing in the render path interpolates.          |
//+------------------------------------------------------------------+
#property version   "1.10"
#property strict
#property description "L1/L2 on-chart panel shell: bordered panel, sticky tab buttons, name-routed clicks."
#property description "Tabs (risk / journal / news) are registered by sibling modules via PanelRegisterTab()."
#property copyright "Apex Growth Systems LLC"

// One-shot guard: the render function runs on every tick, so an unguarded PrintFormat
// floods the tester log (measured: one line per tick, 300 MB of log). Emit once.
// Declared AFTER the #property block: a declaration before it compiles clean and
// then wedges the tester at runtime.
bool g_renderLogged = false;

// INVARIANT: risk-limits-inputs — hard caps are inputs, never constants in logic.
// (This shell sizes and places no order; it carries the marker because every fleet .mq5
//  answers to the same static gate. The risk caps themselves live in the trading EAs.)
// INVARIANT: no-martingale — the panel never sizes or places an order, so no recovery scheme exists.
// INVARIANT: risk-gate — no entry is ever sent from a panel; the gate lives in the EAs.
// INVARIANT: stop-always — the panel never opens a position, so no naked entry can exist.
// INVARIANT: no-fabricated-metrics — the panel shows only values read from the terminal at runtime.
// INVARIANT: deinit-cleanup — every object and every subscription is released in OnDeinit.
// INVARIANT: provenance — cite the book section this file implements (doc + page).

// BOOK-REF: MQL5 Programming for Traders 7.1.10 Application of graphic resources in trading (p1616)
//   — "the button 'sticks' in the pressed state"; the panel is driven by the OnChartEvent handler;
//     "the editor includes the plot ID (ChartID) in the names of the generated resources. This
//     allows to run the editor in parallel on several charts."
// BOOK-REF: MQL5 Programming for Traders 5.8 Graphical objects (p925)
//   — OBJ_BUTTON / OBJ_LABEL / OBJ_RECTANGLE_LABEL are screen-coordinate objects; OBJPROP_STATE
//     is the boolean pressed/released toggle (5.8.21 p998).
// BOOK-REF: MQL5 Programming for Traders 5.8.11 Defining anchor point on the object (p960)
//   — OBJ_LABEL carries OBJPROP_ANCHOR, which the row grid is laid out against.
// BOOK-REF: MQL5 Programming for Traders 6.2.1 Managing subscriptions to Depth of Market events (p1136)
//   — the terminal keeps a per-symbol, per-chart subscription COUNTER that "MQL5 does not allow
//     you to find out"; every MarketBookAdd must be matched by a MarketBookRelease. Same for the
//     timer pair EventSetTimer / EventKillTimer (5.6.1 p837): an unmatched add is an invisible leak.

// ------------------------------------------------------------------ UI system (H2)
// MOTION BUDGET: a surface repainted on every tick gets NO motion. Declared as a token so the
// budget is a property of the panel rather than a comment; nothing animates.
#define MOTION_MS 0

// The TYPE SCALE. Hierarchy comes from SIZE, not from a colour per row.
#define TYP_TITLE 13            // the panel's name
#define TYP_VALUE 11            // the figure the reader came for
#define TYP_LABEL  8            // the row's name
// An 11 pt line box sits two pixels lower than a 9 pt one, so the label is nudged down by
// two pixels to share the value's baseline instead of sitting high in its row.
#define LABEL_BASELINE 2

// LAYOUT. The frame is the positioned parent; every child derives from its origin plus these
// offsets, so no element carries a bare chart coordinate.
#define PANEL_ORIGIN_X    12
#define PANEL_ORIGIN_Y    20
#define LAY_PAD_X         12         // inner padding, left and right
#define LAY_PAD_Y         10         // inner padding, top and bottom
#define LAY_ROW_H         18         // fixed row height — the scan rhythm
#define LAY_GUTTER        16         // fixed gap between the label column and the value column
#define LAY_TITLE_H       40         // title band: the name plus the guidance line
#define LAY_GAP            8         // gap between the last row and the tab strip
#define PANEL_TAB_H       20
#define PANEL_TAB_W       72
#define PANEL_TAB_GAP      4
#define PANEL_MAX_TABS     8
#define PANEL_REFRESH_SEC  1
#define CORE_ROWS          2         // chart, tabs

// The value column is a GRID: every value is padded to exactly VAL_CHARS characters and
// written at ONE fixed x, so the figures line up character for character.
#define VAL_CHARS    12

// The advance width of the panel's monospace face, in pixels. Declared so the frame is sized
// from its CONTENT (characters * advance) rather than from a magic number.
#define UI_CHAR_W     7         // the advance at TYP_LABEL
#define UI_VAL_CHAR_W 9         // the advance at TYP_VALUE
#define LAB_COL_CHARS 8         // the longest key: "chart" / "tabs"

#define LAB_COL_W (LAB_COL_CHARS * UI_CHAR_W)
#define VAL_COL_W (VAL_CHARS * UI_VAL_CHAR_W)
#define PANEL_WIDTH (LAY_PAD_X + LAB_COL_W + LAY_GUTTER + VAL_COL_W + LAY_PAD_X)

// PALETTE. One surface, one text ramp, ONE accent, and a distinct tone for an absent value.
// Every text/background pair is >= 4.5:1 (WCAG AA) and the frame edge is >= 3:1 as a
// non-text component; tests/test_panel_ui_contract.py asserts both.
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

// Optional Depth of Market subscription. The shell needs no book data, so it stays off by
// default; when enabled the subscription is released symmetrically in OnDeinit.
input bool InpSubscribeDepthOfMarket = false;   // subscribe to DOM events for the chart symbol

// A sibling tab module installs its click handling through PanelSetActionHandler().
typedef void (*PanelActionHandler)(const string);

int                g_tabCount       = 0;
int                g_activeTab      = -1;
bool               g_bookSubscribed = false;
string             g_tabLabel[PANEL_MAX_TABS];
string             g_tabAction[PANEL_MAX_TABS];
PanelActionHandler g_actionHandler  = NULL;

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
//| The ChartID()-derived object-name prefix. Every generated object  |
//| carries it (MQL5 7.1.10 p1616), so the panel is safe to run on    |
//| several charts at once and teardown can never reach another chart.|
//+------------------------------------------------------------------+
string PanelPrefix()
  {
   return "Pnl_" + (string)ChartID() + "_";
  }

string PanelObjectName(const string suffix)
  {
   return PanelPrefix() + suffix;
  }

//+------------------------------------------------------------------+
//| LAYOUT PRIMITIVES. Each one answers "where does this child go" in |
//| terms of the frame and the layout constants — never a literal.    |
//+------------------------------------------------------------------+
int UiTitleY()
  {
   return g_frame.y + LAY_PAD_Y;
  }

int UiGuideY()
  {
   return g_frame.y + LAY_PAD_Y + TYP_TITLE + 5;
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
   // The value column starts one fixed gutter after the label column. Because every value is
   // padded to VAL_CHARS characters, a FIXED x is all it takes to align the column.
   return g_frame.x + LAY_PAD_X + LAB_COL_W + LAY_GUTTER;
  }

int UiTabY()
  {
   return g_frame.y + LAY_PAD_Y + LAY_TITLE_H + CORE_ROWS * LAY_ROW_H + LAY_GAP;
  }

int UiFrameH()
  {
   return LAY_PAD_Y + LAY_TITLE_H + CORE_ROWS * LAY_ROW_H
          + LAY_GAP + PANEL_TAB_H + LAY_PAD_Y;
  }

//+------------------------------------------------------------------+
//| Pad a value to the column's fixed character count, so every figure |
//| in the column occupies the same number of characters and the fixed-|
//| x column lines up. A longer value is NOT truncated.                |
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
//| REGISTRATION HOOK — the one entry point sibling tab modules call. |
//| Register a tab's label and the action name its click routes to;   |
//| the build routine then draws a sticky button for it. The shell    |
//| owns no tab of its own: risk, journal and news live in siblings.  |
//+------------------------------------------------------------------+
bool PanelRegisterTab(const string label, const string action)
  {
   if(g_tabCount >= PANEL_MAX_TABS)
      return false;
   g_tabLabel[g_tabCount]  = label;
   g_tabAction[g_tabCount] = action;
   g_tabCount++;
   return true;
  }

// A sibling module calls this once to receive every non-shell tab action.
void PanelSetActionHandler(PanelActionHandler handler)
  {
   g_actionHandler = handler;
  }

//+------------------------------------------------------------------+
//| Object factories. Each one creates the object if absent, then     |
//| (re)applies every screen-coordinate property it needs.            |
//+------------------------------------------------------------------+
bool PanelRect(const string suffix, const int x, const int y, const int w, const int h)
  {
   const string name = PanelObjectName(suffix);
   if(ObjectFind(0, name) < 0)
      ObjectCreate(0, name, OBJ_RECTANGLE_LABEL, 0, 0, 0);
   ObjectSetInteger(0, name, OBJPROP_CORNER, CORNER_LEFT_UPPER);
   ObjectSetInteger(0, name, OBJPROP_XDISTANCE, x);
   ObjectSetInteger(0, name, OBJPROP_YDISTANCE, y);
   ObjectSetInteger(0, name, OBJPROP_XSIZE, w);
   ObjectSetInteger(0, name, OBJPROP_YSIZE, h);
   ObjectSetInteger(0, name, OBJPROP_BGCOLOR, UI_BG);
   ObjectSetInteger(0, name, OBJPROP_COLOR, UI_BORDER);
   ObjectSetInteger(0, name, OBJPROP_BORDER_TYPE, BORDER_FLAT);
   ObjectSetInteger(0, name, OBJPROP_BACK, false);
   ObjectSetInteger(0, name, OBJPROP_SELECTABLE, false);
   ObjectSetInteger(0, name, OBJPROP_SELECTED, false);
   ObjectSetInteger(0, name, OBJPROP_HIDDEN, true);
   ObjectSetInteger(0, name, OBJPROP_ZORDER, 0);
   return true;
  }

bool PanelLabel(const string suffix, const int x, const int y, const string text,
                const color clr, const int size)
  {
   const string name = PanelObjectName(suffix);
   if(ObjectFind(0, name) < 0)
      ObjectCreate(0, name, OBJ_LABEL, 0, 0, 0);
   ObjectSetInteger(0, name, OBJPROP_CORNER, CORNER_LEFT_UPPER);
   ObjectSetInteger(0, name, OBJPROP_XDISTANCE, x);
   ObjectSetInteger(0, name, OBJPROP_YDISTANCE, y);
   ObjectSetInteger(0, name, OBJPROP_ANCHOR, ANCHOR_LEFT_UPPER);
   ObjectSetString(0, name, OBJPROP_TEXT, text);
   ObjectSetString(0, name, OBJPROP_FONT, UI_FONT);
   ObjectSetInteger(0, name, OBJPROP_FONTSIZE, size);
   ObjectSetInteger(0, name, OBJPROP_COLOR, clr);
   ObjectSetInteger(0, name, OBJPROP_SELECTABLE, false);
   ObjectSetInteger(0, name, OBJPROP_HIDDEN, true);
   ObjectSetInteger(0, name, OBJPROP_ZORDER, 1);
   return true;
  }

// A tab button. `pressed` drives OBJPROP_STATE, the terminal's boolean "sticks" toggle.
bool PanelButton(const string suffix, const int x, const int y, const int w, const int h,
                 const string text, const bool pressed)
  {
   const string name = PanelObjectName(suffix);
   if(ObjectFind(0, name) < 0)
      ObjectCreate(0, name, OBJ_BUTTON, 0, 0, 0);
   ObjectSetInteger(0, name, OBJPROP_CORNER, CORNER_LEFT_UPPER);
   ObjectSetInteger(0, name, OBJPROP_XDISTANCE, x);
   ObjectSetInteger(0, name, OBJPROP_YDISTANCE, y);
   ObjectSetInteger(0, name, OBJPROP_XSIZE, w);
   ObjectSetInteger(0, name, OBJPROP_YSIZE, h);
   ObjectSetString(0, name, OBJPROP_TEXT, text);
   ObjectSetString(0, name, OBJPROP_FONT, UI_FONT);
   ObjectSetInteger(0, name, OBJPROP_FONTSIZE, TYP_LABEL);
   ObjectSetInteger(0, name, OBJPROP_COLOR, UI_TITLE);
   ObjectSetInteger(0, name, OBJPROP_BGCOLOR, pressed ? UI_TAB_ON : UI_TAB_OFF);
   ObjectSetInteger(0, name, OBJPROP_BORDER_COLOR, UI_BORDER);
   ObjectSetInteger(0, name, OBJPROP_STATE, pressed);   // the button "sticks" pressed (5.8.21 p998)
   ObjectSetInteger(0, name, OBJPROP_SELECTABLE, false);
   ObjectSetInteger(0, name, OBJPROP_HIDDEN, true);
   ObjectSetInteger(0, name, OBJPROP_ZORDER, 2);
   return true;
  }

// ------------------------------------------------------------------ rendering
string PanelStatusText()
  {
   return "chart=" + (string)ChartID() + "  tabs=" + (string)g_tabCount;
  }

void PanelDrawTabs()
  {
   for(int i = 0; i < g_tabCount; ++i)
     {
      const int x = UiLabelX() + PANEL_TAB_GAP + i * (PANEL_TAB_W + PANEL_TAB_GAP);
      PanelButton(StringFormat("tab_%d", i), x, UiTabY(), PANEL_TAB_W, PANEL_TAB_H,
                  g_tabLabel[i], (i == g_activeTab));
     }
  }

void PanelBuild()
  {
   g_frame.x = PANEL_ORIGIN_X;
   g_frame.y = PANEL_ORIGIN_Y;
   g_frame.w = PANEL_WIDTH;
   g_frame.h = UiFrameH();

   PanelRect("bg", g_frame.x, g_frame.y, g_frame.w, g_frame.h);
   PanelLabel("title", UiLabelX(), UiTitleY(),
              "mql5-bots panel", UI_TITLE, TYP_TITLE);
   // The first-run guidance line. This shell is the panel a buyer meets FIRST, so it says
   // what the reader is looking at and that it is read-only — the same statement the sibling
   // panels carry ("read-only: no order path; it displays a record", "-- read-only, ...").
   // It is a chart label drawn on every build, never a per-tick print, so it cannot flood
   // the tester log. No order path is added: the shell still sizes nothing and trades nothing.
   PanelLabel("guide", UiLabelX(), UiGuideY(),
              "read-only panel: places no trades", UI_MUTED, TYP_LABEL);

   // The status, as the same two-column grid the sibling panels use. The chart id is the
   // panel's own identity and carries the panel's single accent; the tab count is a figure
   // in the aligned value column.
   for(int i = 0; i < CORE_ROWS; ++i)
     {
      PanelLabel(StringFormat("rowLabel%d", i), UiLabelX(), UiRowY(i) + LABEL_BASELINE,
                 "", UI_LABEL, TYP_LABEL);
      PanelLabel(StringFormat("rowValue%d", i), UiValueX(), UiRowY(i),
                 "", UI_VALUE, TYP_VALUE);
     }
   PanelLabel("rowLabel0", UiLabelX(), UiRowY(0) + LABEL_BASELINE,
              "chart", UI_ACCENT, TYP_LABEL);
   PanelLabel("rowValue0", UiValueX(), UiRowY(0),
              UiPad((string)ChartID()), UI_VALUE, TYP_VALUE);
   PanelLabel("rowLabel1", UiLabelX(), UiRowY(1) + LABEL_BASELINE,
              "tabs", UI_LABEL, TYP_LABEL);
   PanelLabel("rowValue1", UiValueX(), UiRowY(1),
              UiPad((string)g_tabCount), UI_VALUE, TYP_VALUE);

   PanelDrawTabs();
   if(!g_renderLogged)
     {
      g_renderLogged = true;

      // The Journal line reads the guidance label back off the chart object, so the rendered
      // state is machine-readable from the tester log without a screenshot: it prints what
      // the terminal actually stored for the guidance line. Emitted ONCE, never per tick.
      PrintFormat("Panel_Core render: status=%s guide=%s",
                  PanelStatusText(),
                  ObjectGetString(0, PanelObjectName("guide"), OBJPROP_TEXT));
     }
  }

//+------------------------------------------------------------------+
//| Teardown. ObjectsDeleteAll() with the ChartID()-derived prefix    |
//| removes every object this panel created — and nothing on any      |
//| other chart, because the prefix embeds this chart's id.           |
//+------------------------------------------------------------------+
void PanelDeleteObjects()
  {
   ObjectsDeleteAll(0, PanelPrefix(), 0);
  }

void PanelRefresh()
  {
   PanelBuild();
   ChartRedraw(0);
  }

// ------------------------------------------------------------------ click routing
// Hit-test by OBJECT NAME: sparam carries the clicked object's name (5.9.6 p1039).
int PanelTabIndex(const string objectName)
  {
   for(int i = 0; i < g_tabCount; ++i)
     {
      if(objectName == PanelObjectName(StringFormat("tab_%d", i)))
         return i;
     }
   return -1;
  }

void PanelApplyAction(const string action)
  {
   if(action == "refresh")
     {
      PanelRefresh();
      return;
     }
   if(g_actionHandler != NULL)   // every non-shell tab action goes to the sibling handler
      g_actionHandler(action);
  }

void PanelOnClick(const string objectName)
  {
   if(StringFind(objectName, PanelPrefix()) != 0)   // not this chart's panel: leave it alone
      return;
   const int idx = PanelTabIndex(objectName);
   if(idx < 0)
      return;                                       // clicked the frame, not a tab
   g_activeTab = idx;
   PanelApplyAction(g_tabAction[idx]);
   PanelDrawTabs();                                 // re-stick the pressed button
   ChartRedraw(0);
  }

void PanelRegisterDefaults()
  {
   // The shell registers only shell-level controls. Risk, journal and news tabs are
   // registered by their own sibling modules through PanelRegisterTab().
   PanelRegisterTab("Refresh", "refresh");
  }

void PanelDefaultAction(const string action)
  {
   PrintFormat("Panel_Core: no handler for tab action '%s' on chart %s",
               action, (string)ChartID());
  }

// ------------------------------------------------------------------ event handlers
int OnInit()
  {
   g_actionHandler = PanelDefaultAction;
   PanelRegisterDefaults();        // siblings add their tabs here, then call PanelBuild()
   PanelBuild();

   if(InpSubscribeDepthOfMarket)
     {
      g_bookSubscribed = MarketBookAdd(_Symbol);
      if(!g_bookSubscribed)
         PrintFormat("Panel_Core: MarketBookAdd(%s) failed on chart %s",
                     _Symbol, (string)ChartID());
     }

   if(!EventSetTimer(PANEL_REFRESH_SEC))
      PrintFormat("Panel_Core: EventSetTimer failed on chart %s", (string)ChartID());

   ChartRedraw(0);
   return INIT_SUCCEEDED;
  }

void OnDeinit(const int reason)
  {
   EventKillTimer();               // symmetric with EventSetTimer in OnInit
   if(g_bookSubscribed)            // symmetric with MarketBookAdd in OnInit
     {
      if(!MarketBookRelease(_Symbol))
         PrintFormat("Panel_Core: MarketBookRelease(%s) failed on chart %s",
                     _Symbol, (string)ChartID());
      g_bookSubscribed = false;
     }
   PanelDeleteObjects();           // no object survives the panel
   ChartRedraw(0);
   PrintFormat("Panel_Core: deinit reason=%d chart=%s", reason, (string)ChartID());
  }

void OnTick()
  {
   // The panel is event-driven: clicks arrive in OnChartEvent, refresh in OnTimer.
   // OnTick exists because the fleet contract requires it; it does no per-tick work.
  }

void OnTimer()
  {
   PanelRefresh();
  }

void OnBookEvent(const string &symbol)
  {
   if(symbol == _Symbol)
      PanelRefresh();
  }

void OnChartEvent(const int id, const long &lparam, const double &dparam, const string &sparam)
  {
   if(id == CHARTEVENT_OBJECT_CLICK)
     {
      PanelOnClick(sparam);        // sparam carries the clicked object's name
      return;
     }
   if(id == CHARTEVENT_CHART_CHANGE)
     {
      PanelRefresh();              // the chart was resized or restyled: re-anchor the panel
      return;
     }
  }
//+------------------------------------------------------------------+
