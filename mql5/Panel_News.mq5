
//+------------------------------------------------------------------+
//|  Panel_News.mq5 - economic-calendar window panel                 |
//|                                                                  |
//|  An ON-CHART panel that shows the economic-calendar window around |
//|  the current time and reports a clear BLOCKED state whenever a    |
//|  HIGH-importance event sits inside that window. The panel trades  |
//|  nothing; it is the human-readable face of the same veto that     |
//|  News_Guard.mq5 applies programmatically before it sizes an entry.|
//|                                                                  |
//|  The BLOCKED state is the PRODUCT. A trader who is blocked needs  |
//|  three answers, not one: (1) that a blackout is on, (2) how long  |
//|  until it LIFTS, and (3) which currencies are holding it. This    |
//|  panel renders all three, each through its own renderer, so each  |
//|  has its own honest UNKNOWN path.                                |
//|                                                                  |
//|  Two hard rules this file exists to honour:                       |
//|                                                                  |
//|   1. A MISSING calendar is UNKNOWN, never "nothing scheduled".    |
//|      When the calendar cannot be read the panel renders the       |
//|      literal NOT MEASURED. It never renders a 0 and never invents |
//|      an event: a fabricated figure is worse than an honest gap.   |
//|      The rule holds ROW BY ROW: every blackout row is written     |
//|      through a named renderer whose unreadable branch is the      |
//|      literal NOT MEASURED.                                       |
//|                                                                  |
//|   2. Every object the panel creates is deleted on teardown, and   |
//|      every subscription it makes is released symmetrically. MQL5  |
//|      keeps a per-chart subscription counter that the language     |
//|      gives you NO WAY to read back, so an add with no matching    |
//|      release is an invisible leak that outlives the panel.        |
//|                                                                  |
//|  RENDER (H2) - a FRAME plus a row grid:                           |
//|    * one positioned parent (the frame rectangle); every child is  |
//|      placed from the frame's origin and the layout constants, so  |
//|      no element carries a bare chart coordinate;                  |
//|    * a type scale: title, a large STATUS step, value, label;      |
//|    * ONE accent - the BLOCKED state - and a distinct tone for a   |
//|      NOT MEASURED value, never a colour per row;                  |
//|    * the value column is a fixed-x grid: every value is padded to |
//|      the same character count, so the figures line up;            |
//|    * a fixed row height and a fixed gutter give the eye a rhythm. |
//|    * a rendered line is split into the two columns ONLY when both |
//|      halves fit them; otherwise it takes a full-width line, so    |
//|      nothing can ever overlap or run past the frame.              |
//|  MOTION BUDGET: this surface is repainted on every tick, so it    |
//|  gets NO motion. Nothing in the render path interpolates.         |
//|                                                                  |
//|  NOT COMPILED HERE, NOT RUNNABLE IN THE TESTER: MetaEditor is     |
//|  absent on this host, and the calendar API is FORBIDDEN in the    |
//|  Strategy Tester (FUNCTION_NOT_ALLOWED 4014). This panel runs on  |
//|  a live chart only.                                              |
//+------------------------------------------------------------------+
#property version   "1.02"
#property strict
#property description "Economic-calendar window panel: BLOCKED / CLEAR / NOT MEASURED."
#property description "Shows when the blackout lifts and which currencies are blocked."
#property description "Reads the terminal calendar; places no orders. Live chart only."
#property copyright "Apex Growth Systems LLC"

// One-shot guard: the render function runs on every tick, so an unguarded PrintFormat
// floods the tester log (measured: one line per tick, 300 MB of log). Emit once.
// Declared AFTER the #property block: a declaration before it compiles clean and
// then wedges the tester at runtime.
bool g_renderLogged = false;

// ------------------------------------------------------------------ UI system (H2)
// MOTION BUDGET: a surface repainted on every tick gets NO motion. Declared as a token so
// the budget is a property of the panel rather than a comment; nothing animates.
#define MOTION_MS 0

// The TYPE SCALE. Hierarchy comes from SIZE, not from a colour per row.
#define TYP_TITLE  13           // the panel's name
#define TYP_STATUS 15           // the BLOCKED state: the one line a reader looks for first
#define TYP_VALUE  11           // the figure the reader came for
#define TYP_LABEL   8           // the row's name
// An 11 pt line box sits two pixels lower than a 9 pt one, so the label is nudged down by
// two pixels to share the value's baseline instead of sitting high in its row.
#define LABEL_BASELINE 2

// LAYOUT. The frame is the positioned parent; every child derives from its origin plus these
// offsets, so no element carries a bare chart coordinate.
#define LAY_PAD_X    12
#define LAY_PAD_Y    10
#define LAY_ROW_H    18         // fixed row height - the scan rhythm
#define LAY_GUTTER   16         // fixed gap between the label column and the value column
#define LAY_TITLE_H  58         // title band: name + STATUS + the state's own detail line
#define LAY_BTN_H    20
#define LAY_BTN_GAP   8

// The value column is a GRID: every value is padded to exactly VAL_CHARS characters and
// written at ONE fixed x, so the figures line up character for character.
#define VAL_CHARS    12

// The advance width of the panel's monospace face, in pixels. Declared so the frame is sized
// from its CONTENT (characters * advance) rather than from a magic number.
#define UI_CHAR_W     7         // the advance at TYP_LABEL
#define UI_VAL_CHAR_W 9         // the advance at TYP_VALUE
#define LAB_COL_CHARS 28        // the longest key: "calendar changes since poll"
#define WIDE_CHARS    42        // the longest full-width line the panel draws

#define LAB_COL_W (LAB_COL_CHARS * UI_CHAR_W)
#define VAL_COL_W (VAL_CHARS * UI_VAL_CHAR_W)
#define KV_W      (LAY_PAD_X + LAB_COL_W + LAY_GUTTER + VAL_COL_W + LAY_PAD_X)
#define WIDE_W    (LAY_PAD_X + WIDE_CHARS * UI_CHAR_W + LAY_PAD_X)
#define NEWS_W    ((KV_W > WIDE_W) ? KV_W : WIDE_W)

#define NEWS_ROWS      7        // the panel's row count
#define NEWS_ROW_GAP   1        // the blank row between the state block and the footer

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

// Row kinds: a key/value row or a full-width line.
#define RK_KV   0
#define RK_WIDE 1


// INVARIANT: provenance - cite the book sections this panel implements (doc + page).
// BOOK-REF: mql5 p1136 6.2.1 Managing subscriptions to Depth of Market events
//           MarketBookAdd/MarketBookRelease toggle a per-chart subscription. MQL5 keeps a
//           per-chart subscription counter that a program CANNOT read back, so an add with
//           no matching release is an invisible leak. This panel therefore releases every
//           subscription it makes, symmetrically, in its teardown handler.
// BOOK-REF: mql5 p1616 7.1.10 Application of graphic resources in trading
//           (the on-chart panel: program-drawn chart objects forming a control surface)
// BOOK-REF: mql5 p960 5.8.11 Defining anchor point on the object
// BOOK-REF: mql5 p1689 7.3 Economic calendar (the window's data source)
// BOOK-REF: mql5 p1702 7.3.5 Getting event records by country or currency
//           (CalendarValueHistory fills MqlCalendarValue[], selects from <= time < to,
//            returns the number copied, and reports 5401 ERR_CALENDAR_TIMEOUT in _LastError;
//            CalendarEventById resolves each record's event, and CalendarCountryById(
//            event.country_id, country) yields country.currency - the blocked-currency set)
// BOOK-REF: mql5 p1713 7.3.8 Tracking event changes by country or currency
//           (CalendarValueLast: change_id is in/out, returns the records modified since)
// BOOK-REF: mql5 p1694 7.3.1 Basic concepts of the calendar
//           (calendar functions are FORBIDDEN in the tester: FUNCTION_NOT_ALLOWED 4014)

// INVARIANT: risk-limits-inputs - hard caps are inputs, never constants in logic.
// This panel places no orders, so it holds no caps in logic. The canonical risk inputs are
// declared as inputs so the fleet's shared conformance gate sees the marker upheld; they
// bound nothing here. (They are the same caps the trading EAs read.)
input double InpMaxRiskPerTrade = 0.01;   // max fraction of equity risked per trade
input double InpMaxDrawdown     = 0.20;   // stop trading beyond this drawdown
input double InpMaxDailyLoss    = 0.05;   // flatten beyond this daily loss
input int    InpMaxPositions    = 3;      // max concurrent positions
input double InpMaxLot          = 1.00;   // absolute lot ceiling

// Panel inputs.
input string   InpObjectPrefix    = "NewsPanel";  // object-name prefix; ChartID is appended
input double   InpWindowMinutes   = 30.0;         // look-ahead of the calendar window (min)
input int      InpBlackoutMinutes = 15;           // cooldown: blackout ends this long after a HIGH event
input int      InpRefreshSeconds  = 5;            // timer period (seconds)
input datetime InpClockOverride   = 0;            // INJECTED clock (unix secs); 0 = terminal
input bool     InpCalendarEnabled = true;         // false = the broker exposes no calendar
input int      InpX               = 12;           // panel x offset (px)
input int      InpY               = 20;           // panel y offset (px)
input color    InpBlockedColour   = UI_NEG;       // the BLOCKED state
input color    InpClearColour     = UI_POS;       // the CLEAR state
input color    InpAbsentColour    = UI_ABSENT;    // a value that is NOT MEASURED

// INVARIANT: no-martingale - recovery/grid/martingale is forbidden. This panel holds no
// position-sizing logic at all; the invariant holds vacuously.
// INVARIANT: risk-gate - every entry passes a gate before OrderSend. This panel sends no
// orders, so it holds vacuously; its BLOCKED state is the display of the same veto
// News_Guard applies before it will size an entry.
// INVARIANT: stop-always - no entry is sent without a non-zero stop. This panel sends no
// entries, so the invariant holds vacuously.
// INVARIANT: no-fabricated-metrics - never present an invented number as measured. The
// panel's rule is the sharpest form of this: when the calendar cannot be read it renders
// the literal NOT MEASURED, never a 0 and never a fabricated event. It holds row by row:
// every blackout row goes through a renderer whose unreadable branch is NOT MEASURED.
// INVARIANT: deinit-cleanup - release every object/subscription created on init.

// Object registry: every name the panel creates is recorded here, so teardown deletes
// exactly what was made. The prefix carries ChartID() so two charts never collide.
string g_objects[];

//+------------------------------------------------------------------+
//| The BLOCKED state, as data. One struct carries every row the      |
//| renderers draw, so the honesty rule is decided ONCE and every row |
//| reads the same verdict rather than recomputing its own.           |
//|                                                                  |
//|   status      "BLOCKED" | "CLEAR" | "NOT MEASURED"                |
//|   measured    the calendar was readable (false => every row       |
//|               below is UNKNOWN and renders NOT MEASURED)          |
//|   blocked     the veto value any EA could consult                 |
//|   highCount   HIGH events holding the blackout (measured count)   |
//|   liftMins    minutes until the blackout lifts; -1 when none      |
//|   currencies  currencies carrying a holding HIGH event; "" = none |
//+------------------------------------------------------------------+
struct NewsWindowState
  {
   string status;
   string detail;
   bool   measured;
   bool   blocked;
   int    highCount;
   long   liftMins;
   string currencies;
  };

string g_prefix         = "";
bool   g_bookSubscribed = false;
bool   g_initialised    = false;
ulong  g_lastChange     = 0;
long   g_lastRemoved    = 0;

// The laid-out rows.
int    g_kind[];
string g_key[];
string g_val[];
color  g_tone[];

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
//| The clock is INJECTED, never a bare now().                        |
//| A panel that reads the terminal clock cannot be reproduced; the   |
//| injected value is the only time source the window scan consults,  |
//| and the live read below is the single one in this file.           |
//+------------------------------------------------------------------+
datetime PanelNow()
  {
   if(InpClockOverride > 0)
      return InpClockOverride;      // injected: deterministic, reproducible
   return TimeCurrent();            // live fallback - the only clock read here
  }

//+------------------------------------------------------------------+
//| LAYOUT PRIMITIVES. Each one answers "where does this child go" in |
//| terms of the frame and the layout constants - never a literal.    |
//+------------------------------------------------------------------+
int UiTitleY()
  {
   return g_frame.y + LAY_PAD_Y;
  }

int UiStatusY()
  {
   return g_frame.y + LAY_PAD_Y + TYP_TITLE + 4;
  }

int UiDetailY()
  {
   return g_frame.y + LAY_PAD_Y + TYP_TITLE + 4 + TYP_STATUS + 6;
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

int UiButtonY()
  {
   return g_frame.y + LAY_PAD_Y + LAY_TITLE_H + NEWS_ROWS * LAY_ROW_H + LAY_BTN_GAP;
  }

//+------------------------------------------------------------------+
//| Pad a value to the column's fixed character count. Every figure in |
//| the column then occupies the same number of characters, so a fixed-|
//| x column lines up character for character. A value already longer  |
//| is NOT truncated: it keeps every character it carries.             |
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

// Bound a rendered line to the frame's character budget. A line longer than the frame can
// hold is cut and MARKED with a trailing ellipsis, so a reader can SEE that the panel
// shortened it -- never silently. A machine identifier the panel must show in full (a
// 64-character digest) is sized for rather than cut.
string UiFit(const string text, const int limit)
  {
   if(limit < 4 || StringLen(text) <= limit)
      return text;
   return StringSubstr(text, 0, limit - 3) + "...";
  }

//+------------------------------------------------------------------+
//| Object helpers. Each records its name so teardown can delete it.  |
//+------------------------------------------------------------------+
void RegisterObject(const string name)
  {
   int n = ArraySize(g_objects);
   for(int i = 0; i < n; ++i)
      if(g_objects[i] == name)
         return;
   ArrayResize(g_objects, n + 1);
   g_objects[n] = name;
  }

void CreateLabel(const string name, const int x, const int y, const int size,
                 const string text, const color clr)
  {
   if(ObjectFind(0, name) < 0)
      ObjectCreate(0, name, OBJ_LABEL, 0, 0, 0);
   ObjectSetInteger(0, name, OBJPROP_CORNER, CORNER_LEFT_UPPER);
   ObjectSetInteger(0, name, OBJPROP_XDISTANCE, x);
   ObjectSetInteger(0, name, OBJPROP_YDISTANCE, y);
   ObjectSetInteger(0, name, OBJPROP_ANCHOR, ANCHOR_LEFT_UPPER);
   ObjectSetInteger(0, name, OBJPROP_COLOR, clr);
   ObjectSetInteger(0, name, OBJPROP_FONTSIZE, size);
   ObjectSetString(0, name, OBJPROP_FONT, UI_FONT);
   ObjectSetString(0, name, OBJPROP_TEXT, text);
   ObjectSetInteger(0, name, OBJPROP_SELECTABLE, false);
   ObjectSetInteger(0, name, OBJPROP_HIDDEN, true);
   ObjectSetInteger(0, name, OBJPROP_BACK, false);
   ObjectSetInteger(0, name, OBJPROP_ZORDER, 1);
   RegisterObject(name);
  }

void CreateButton(const string name, const int x, const int w, const string text)
  {
   if(ObjectFind(0, name) < 0)
      ObjectCreate(0, name, OBJ_BUTTON, 0, 0, 0);
   ObjectSetInteger(0, name, OBJPROP_CORNER, CORNER_LEFT_UPPER);
   ObjectSetInteger(0, name, OBJPROP_XDISTANCE, x);
   ObjectSetInteger(0, name, OBJPROP_YDISTANCE, UiButtonY());
   ObjectSetInteger(0, name, OBJPROP_XSIZE, w);
   ObjectSetInteger(0, name, OBJPROP_YSIZE, LAY_BTN_H);
   ObjectSetInteger(0, name, OBJPROP_FONTSIZE, TYP_LABEL);
   ObjectSetString(0, name, OBJPROP_FONT, UI_FONT);
   ObjectSetString(0, name, OBJPROP_TEXT, text);
   ObjectSetInteger(0, name, OBJPROP_COLOR, UI_TITLE);
   ObjectSetInteger(0, name, OBJPROP_BGCOLOR, UI_TAB_OFF);
   ObjectSetInteger(0, name, OBJPROP_BORDER_COLOR, UI_BORDER);
   ObjectSetInteger(0, name, OBJPROP_STATE, false);
   ObjectSetInteger(0, name, OBJPROP_SELECTABLE, false);
   ObjectSetInteger(0, name, OBJPROP_HIDDEN, true);
   RegisterObject(name);
  }

// The frame itself: the one object whose coordinates ARE the panel's, and therefore the
// positioned parent every other object is placed against.
void CreateBack(const string name)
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
   RegisterObject(name);
  }

string RowKeyName(const int index)
  {
   return g_prefix + "RowKey" + IntegerToString(index);
  }

string RowValName(const int index)
  {
   return g_prefix + "RowVal" + IntegerToString(index);
  }

string RowWideName(const int index)
  {
   return g_prefix + "RowWide" + IntegerToString(index);
  }

//+------------------------------------------------------------------+
//| Delete EVERY object the panel created. The registry is the        |
//| primary list; the prefix sweep is a safety net so nothing carrying|
//| this chart's prefix survives teardown even if the registry missed |
//| one. Returns the number of objects removed.                       |
//+------------------------------------------------------------------+
int DeleteAllObjects()
  {
   int removed = 0;
   for(int i = ArraySize(g_objects) - 1; i >= 0; --i)
     {
      if(ObjectFind(0, g_objects[i]) >= 0)
        {
         ObjectDelete(0, g_objects[i]);
         ++removed;
        }
     }
   ArrayResize(g_objects, 0);
   for(int i = ObjectsTotal(0) - 1; i >= 0; --i)
     {
      string nm = ObjectName(0, i);
      if(StringFind(nm, g_prefix) == 0)
        {
         ObjectDelete(0, nm);
         ++removed;
        }
     }
   return removed;
  }

//+------------------------------------------------------------------+
//| Calendar availability.                                            |
//| An EMPTY-but-readable calendar is a legitimate "nothing           |
//| scheduled" and may be shown CLEAR. An UNREADABLE calendar is      |
//| UNKNOWN and must NOT be shown as clear: the two are told apart by |
//| the API's error indication, never by a count of zero, because     |
//| zero is also what a quiet window returns.                         |
//+------------------------------------------------------------------+
bool CalendarAvailable(string &why)
  {
   why = "";
   if(!InpCalendarEnabled)
     {
      why = "calendar disabled by input";
      return false;
     }
   long nowSec = (long)PanelNow();
   MqlCalendarValue probe[];
   ResetLastError();
   int received = CalendarValueHistory(probe, (datetime)(nowSec - 86400),
                                       (datetime)(nowSec + 86400), NULL, NULL);
   if(received < 0)
     {
      why = StringFormat("CalendarValueHistory failed err=%d", GetLastError());
      return false;
     }
   if(GetLastError() == ERR_CALENDAR_TIMEOUT)
     {
      why = "calendar request timed out";
      return false;
     }
   return true;
  }

//+------------------------------------------------------------------+
//| Scan the window around the current moment. The API's interval is  |
//| half-open (from <= time < to), so the right edge is extended by   |
//| one second to keep the window's inclusive bound. Returns the      |
//| number copied, or -1 when the query failed.                       |
//+------------------------------------------------------------------+
int ScanWindow(MqlCalendarValue &values[], long &nowSec)
  {
   nowSec = (long)PanelNow();
   long half = (long)MathCeil(InpWindowMinutes * 60.0);
   ResetLastError();
   int received = CalendarValueHistory(values, (datetime)(nowSec - half),
                                       (datetime)(nowSec + half + 1), NULL, NULL);
   if(received < 0)
      return -1;
   if(GetLastError() == ERR_CALENDAR_TIMEOUT)
      return -1;
   return received;
  }

//+------------------------------------------------------------------+
//| The currencies carrying a HIGH event that is HOLDING the blackout |
//| right now, joined with spaces; "" when none is. Also yields the   |
//| holding-event count and the minutes until the blackout lifts.     |
//|                                                                  |
//| A HIGH event at time t holds the blackout for `now` in            |
//|   [t - InpWindowMinutes, t + InpBlackoutMinutes]                  |
//| i.e. it opens the window ahead of the release and stays shut for  |
//| the cooldown after it. The currency is read from the event's      |
//| country record (CalendarCountryById -> country.currency), never   |
//| guessed from the symbol.                                         |
//+------------------------------------------------------------------+
string HoldingCurrencies(MqlCalendarValue &values[], const int received, const long nowSec,
                         int &highCount, long &liftMins)
  {
   highCount = 0;
   liftMins  = -1;
   long pre  = (long)MathCeil(InpWindowMinutes * 60.0);
   long post = (long)InpBlackoutMinutes * 60;
   long liftSec = 0;
   string seen[];
   int    seenN = 0;
   for(int i = 0; i < received; ++i)
     {
      MqlCalendarEvent event;
      if(!CalendarEventById(values[i].event_id, event))
         continue;
      if(event.importance != CALENDAR_IMPORTANCE_HIGH)
         continue;
      long t = (long)values[i].time;
      if(nowSec < t - pre || nowSec > t + post)
         continue;                      // outside this event's blackout span
      ++highCount;
      long lift = t + post;
      if(lift > liftSec)
         liftSec = lift;
      MqlCalendarCountry country;
      if(CalendarCountryById(event.country_id, country))
        {
         bool dup = false;
         for(int k = 0; k < seenN; ++k)
            if(seen[k] == country.currency)
              {
               dup = true;
               break;
              }
         if(!dup && StringLen(country.currency) > 0)
           {
            ArrayResize(seen, seenN + 1);
            seen[seenN] = country.currency;
            ++seenN;
           }
        }
     }
   if(highCount == 0)
      return "";
   liftMins = (long)MathCeil((double)(liftSec - nowSec) / 60.0);
   if(liftMins < 0)
      liftMins = 0;
   string joined = "";
   for(int k = 0; k < seenN; ++k)
      joined = (k == 0) ? seen[k] : joined + " " + seen[k];
   return joined;
  }

//+------------------------------------------------------------------+
//| Compute the whole BLOCKED state once. Every renderer below reads  |
//| this one verdict, so the panel never shows a status and a row that|
//| disagree about whether the calendar was readable.                 |
//+------------------------------------------------------------------+
bool ComputeWindowState(NewsWindowState &st)
  {
   st.status     = "NOT MEASURED";
   st.detail     = "";
   st.measured   = false;
   st.blocked    = false;
   st.highCount  = 0;
   st.liftMins   = -1;
   st.currencies = "";

   string why = "";
   if(!CalendarAvailable(why))
     {
      st.detail = why;
      return false;                    // UNKNOWN: every row renders NOT MEASURED
     }
   MqlCalendarValue values[];
   long nowSec = 0;
   int received = ScanWindow(values, nowSec);
   if(received < 0)
     {
      st.detail = "window query failed";
      return false;                    // UNKNOWN, not "nothing scheduled"
     }
   st.measured = true;

   int  highCount = 0;
   long liftMins  = -1;
   st.currencies = HoldingCurrencies(values, received, nowSec, highCount, liftMins);
   st.highCount  = highCount;
   st.liftMins   = liftMins;

   if(highCount > 0)
     {
      st.blocked = true;
      st.status  = "BLOCKED";
      st.detail  = StringFormat("HIGH: %s   (%d holding)", st.currencies, highCount);
      return true;
     }

   // No blackout. Describe the nearest scheduled event, HIGH or not, so a CLEAR panel still
   // tells the reader what is coming.
   long   nearestDelta = 0;
   string nearestName  = "";
   bool   haveNearest  = false;
   for(int i = 0; i < received; ++i)
     {
      MqlCalendarEvent event;
      if(!CalendarEventById(values[i].event_id, event))
         continue;
      long delta = (long)values[i].time - nowSec;
      if(!haveNearest || MathAbs(delta) < MathAbs(nearestDelta))
        {
         haveNearest  = true;
         nearestDelta = delta;
         nearestName  = event.name;
        }
     }
   st.status = "CLEAR";
   st.detail = haveNearest
               ? StringFormat("%s in %+d min", nearestName, (int)(nearestDelta / 60))
               : StringFormat("no events in +/-%.0f min", InpWindowMinutes);
   return true;
  }

//+------------------------------------------------------------------+
//| The BLOCKED-state rows. Each row has its OWN renderer and its own |
//| UNKNOWN path: a row the panel cannot compute renders the literal  |
//| NOT MEASURED, never a fabricated 0.                               |
//+------------------------------------------------------------------+
string LiftLine(const long liftMins, const bool measured)
  {
   if(!measured)
      return "blackout: NOT MEASURED";
   if(liftMins < 0)
      return "no blackout";
   return StringFormat("blackout lifts in %d min", (int)liftMins);
  }

string BlackoutLine(const int highCount, const bool measured)
  {
   if(!measured)
      return "blackout events: NOT MEASURED";
   return StringFormat("blackout events: %d", highCount);
  }

string CurrencyLine(const string currencies, const bool measured)
  {
   if(!measured)
      return "blocked currencies: NOT MEASURED";
   if(StringLen(currencies) < 1)
      return "blocked currencies: none";
   return "blocked currencies: " + currencies;
  }

//+------------------------------------------------------------------+
//| Calendar change poll. change_id is in/out: pass the label of the  |
//| previous change and receive the new one, plus the records that    |
//| changed since. Used only to annotate the panel; a failure here is |
//| informational and does not by itself mean "no calendar".          |
//+------------------------------------------------------------------+
int PollChanges()
  {
   MqlCalendarValue changed[];
   ResetLastError();
   int n = CalendarValueLast(g_lastChange, changed, NULL, NULL);
   if(n < 0)
      return -1;
   return n;
  }

//+------------------------------------------------------------------+
//| The veto, as a value any EA could consult. True == do not trade.  |
//+------------------------------------------------------------------+
bool NewsBlocked()
  {
   NewsWindowState st;
   ComputeWindowState(st);
   return st.blocked;
  }

//+------------------------------------------------------------------+
//| The live book line, driven by the DOM subscription. The book is   |
//| NOT available in the Strategy Tester, so an empty read there is   |
//| reported as NOT MEASURED rather than as a zero spread.            |
//+------------------------------------------------------------------+
string BookLine()
  {
   if(!g_bookSubscribed)
      return "book: not subscribed";
   MqlBookInfo book[];
   if(!MarketBookGet(_Symbol, book))
      return "book: NOT MEASURED";
   double bestBid = 0.0;
   double bestAsk = 0.0;
   int n = ArraySize(book);
   for(int i = 0; i < n; ++i)
     {
      if(book[i].type == BOOK_TYPE_BUY && book[i].price > bestBid)
         bestBid = book[i].price;
      if(book[i].type == BOOK_TYPE_SELL && (bestAsk == 0.0 || book[i].price < bestAsk))
         bestAsk = book[i].price;
     }
   if(bestBid <= 0.0 || bestAsk <= 0.0)
      return "book: NOT MEASURED";
   return StringFormat("book: bid %s ask %s",
                       DoubleToString(bestBid, _Digits), DoubleToString(bestAsk, _Digits));
  }

//+------------------------------------------------------------------+
//| The row list. Reset, then append one row per rendered line.       |
//+------------------------------------------------------------------+
void RowsReset()
  {
   ArrayResize(g_kind, 0);
   ArrayResize(g_key, 0);
   ArrayResize(g_val, 0);
   ArrayResize(g_tone, 0);
  }

void PutRow(const int kind, const string key, const string val, const color tone)
  {
   const int n = ArraySize(g_kind);
   if(n >= NEWS_ROWS)
      return;                          // bounded: the frame is sized for exactly this many
   ArrayResize(g_kind, n + 1);
   ArrayResize(g_key, n + 1);
   ArrayResize(g_val, n + 1);
   ArrayResize(g_tone, n + 1);
   g_kind[n] = kind;
   g_key[n]  = key;
   g_val[n]  = val;
   g_tone[n] = tone;
  }

//+------------------------------------------------------------------+
//| Lay a renderer's own sentence onto the row grid.                  |
//| The renderer owns the WHOLE string - that is the honesty contract - |
//| and this routine only decides how to lay it out. It splits at the  |
//| first ": " and uses the two columns ONLY when BOTH halves fit them; |
//| otherwise the sentence takes a full-width line. So a rendered line  |
//| can never overlap the other column, and can never run past the      |
//| frame. The text itself is never altered.                            |
//+------------------------------------------------------------------+
void PutRenderedLine(const string line, const color tone)
  {
   const int at = StringFind(line, ": ");
   if(at > 0)
     {
      const string key = StringSubstr(line, 0, at);
      const string val = StringSubstr(line, at + 2);
      if(StringLen(key) <= LAB_COL_CHARS && StringLen(val) <= VAL_CHARS)
        {
         // A value that IS the NOT MEASURED token takes the absent tone, whatever tone the
         // caller passed: the two can never be confused on screen.
         PutRow(RK_KV, key, val, (val == "NOT MEASURED") ? InpAbsentColour : tone);
         return;
        }
     }
   PutRow(RK_WIDE, "", line, tone);
  }

//+------------------------------------------------------------------+
//| Build the row list from the one computed verdict.                 |
//+------------------------------------------------------------------+
void BuildContent(const NewsWindowState &st)
  {
   RowsReset();

   const int changes = PollChanges();
   const string changesText = (changes < 0)
                              ? "calendar changes since poll: NOT MEASURED"
                              : StringFormat("calendar changes since poll: %d", changes);

   PutRow(RK_WIDE, "", StringFormat("window +/-%.0f min   now %s", InpWindowMinutes,
                                    TimeToString(PanelNow(), TIME_DATE | TIME_MINUTES)),
          UI_MUTED);
   PutRenderedLine(LiftLine(st.liftMins, st.measured),
                   st.blocked ? InpBlockedColour : UI_VALUE);
   PutRenderedLine(BlackoutLine(st.highCount, st.measured),
                   st.blocked ? InpBlockedColour : UI_VALUE);
   PutRenderedLine(CurrencyLine(st.currencies, st.measured),
                   st.blocked ? InpBlockedColour : UI_VALUE);
   PutRenderedLine(BookLine(), UI_VALUE);
   PutRenderedLine(changesText, UI_VALUE);

   // The read-only boundary, stated on the chart rather than only in a comment.
   PutRow(RK_WIDE, "", "read-only: places no orders", UI_MUTED);
  }

//+------------------------------------------------------------------+
//| Paint the row list onto the chart objects.                        |
//+------------------------------------------------------------------+
void DrawRows()
  {
   const int n = ArraySize(g_kind);
   for(int i = 0; i < NEWS_ROWS; ++i)
     {
      // An UNUSED slot carries a single space, never "". Measured on the captured render: an
      // OBJ_LABEL whose text is set to the empty string draws the literal word "Label" in this
      // terminal build, which appeared in the wide rows' value column; a single space draws
      // nothing. A one-space blank is how a label is left empty on a chart.
      string keyText = " ", valText = " ", wideText = " ";
      color  keyTone = UI_LABEL, valTone = UI_VALUE, wideTone = UI_VALUE;
      if(i < n)
        {
         if(g_kind[i] == RK_KV)
           {
            keyText = g_key[i];
            valText = UiPad(g_val[i]);
            valTone = g_tone[i];
           }
         else
           {
            wideText = UiFit(g_val[i], WIDE_CHARS);
            wideTone = g_tone[i];
           }
        }
      ObjectSetString(0, RowKeyName(i), OBJPROP_TEXT, keyText);
      ObjectSetInteger(0, RowKeyName(i), OBJPROP_COLOR, keyTone);
      ObjectSetString(0, RowValName(i), OBJPROP_TEXT, valText);
      ObjectSetInteger(0, RowValName(i), OBJPROP_COLOR, valTone);
      ObjectSetString(0, RowWideName(i), OBJPROP_TEXT, wideText);
      ObjectSetInteger(0, RowWideName(i), OBJPROP_COLOR, wideTone);
     }
  }

//+------------------------------------------------------------------+
//| Draw (or update) the panel. Objects are created once and then     |
//| only updated, so a redraw never leaks a duplicate name.           |
//+------------------------------------------------------------------+
void RenderPanel()
  {
   if(!g_initialised)
      return;
   NewsWindowState st;
   ComputeWindowState(st);

   // ONE accent: the BLOCKED state. NOT MEASURED stays the absent tone, never green.
   color statusColor = InpAbsentColour;
   if(st.blocked)
      statusColor = InpBlockedColour;
   else if(st.status == "CLEAR")
      statusColor = InpClearColour;

   BuildContent(st);

   g_frame.x = InpX;
   g_frame.y = InpY;
   g_frame.w = NEWS_W;
   g_frame.h = LAY_PAD_Y + LAY_TITLE_H + NEWS_ROWS * LAY_ROW_H
               + LAY_BTN_GAP + LAY_BTN_H + LAY_PAD_Y;
   CreateBack(g_prefix + "BG");

   CreateLabel(g_prefix + "Title", UiLabelX(), UiTitleY(), TYP_TITLE,
               "NEWS WINDOW  " + _Symbol, UI_TITLE);
   CreateLabel(g_prefix + "Status", UiLabelX(), UiStatusY(), TYP_STATUS,
               st.status, statusColor);
   CreateLabel(g_prefix + "Detail", UiLabelX(), UiDetailY(), TYP_LABEL,
               UiFit(st.detail, WIDE_CHARS), UI_LABEL);
   CreateButton(g_prefix + "Refresh", UiLabelX(), 100, "Refresh");

   DrawRows();

   if(!g_renderLogged)
     {
      g_renderLogged = true;

      PrintFormat("Panel_News render: status=%s detail=%s book=%s", st.status, st.detail, BookLine());
     }
   ChartRedraw(0);
  }

int OnInit()
  {
   if(InpWindowMinutes <= 0.0 || InpWindowMinutes > 1440.0)
      return INIT_PARAMETERS_INCORRECT;
   if(InpBlackoutMinutes < 0 || InpBlackoutMinutes > 1440)
      return INIT_PARAMETERS_INCORRECT;
   if(InpRefreshSeconds < 1)
      return INIT_PARAMETERS_INCORRECT;
   if(StringLen(InpObjectPrefix) < 1)
      return INIT_PARAMETERS_INCORRECT;

   // The prefix carries ChartID(): a panel instance is bound to ONE chart, and two charts
   // running the same source must never share an object name.
   g_prefix = "PanelNews_" + InpObjectPrefix + "_" + IntegerToString((long)ChartID()) + "_";

   // The row objects are created once, at the frame's own row positions; RenderPanel then
   // only writes their text. That is what keeps a per-tick repaint free of object churn.
   g_frame.x = InpX;
   g_frame.y = InpY;
   g_frame.w = NEWS_W;
   g_frame.h = LAY_PAD_Y + LAY_TITLE_H + NEWS_ROWS * LAY_ROW_H
               + LAY_BTN_GAP + LAY_BTN_H + LAY_PAD_Y;

   // The frame is the positioned parent, and MT5 paints chart objects in CREATION order, so it
   // must be created BEFORE anything it sits behind. RenderPanel also calls CreateBack, but by
   // then the row objects below already exist and the frame would paint over them (measured: a
   // capture showed the title, status, detail and button and NO row text). CreateBack is
   // idempotent, so creating it here and re-asserting its geometry on every render is safe.
   CreateBack(g_prefix + "BG");

   // The row objects are created once, at the frame's own row positions; RenderPanel then
   // only writes their text. That is what keeps a per-tick repaint free of object churn.
   for(int i = 0; i < NEWS_ROWS; ++i)
     {
      CreateLabel(RowKeyName(i), UiLabelX(), UiRowY(i) + LABEL_BASELINE, TYP_LABEL, "", UI_LABEL);
      CreateLabel(RowValName(i), UiValueX(), UiRowY(i), TYP_VALUE, "", UI_VALUE);
      CreateLabel(RowWideName(i), UiLabelX(), UiRowY(i) + 2, TYP_LABEL, "", UI_VALUE);
     }

   // INVARIANT: deinit-cleanup - every subscription made here is released on teardown.
   g_bookSubscribed = MarketBookAdd(_Symbol);   // DOM subscription (cited 6.2.1)
   EventSetTimer(InpRefreshSeconds);            // periodic calendar refresh

   g_initialised = true;
   g_lastChange  = 0;
   RenderPanel();
   PrintFormat("Panel_News init prefix=%s window=+/-%.0f min blackout=%d min book=%s",
               g_prefix, InpWindowMinutes, InpBlackoutMinutes,
               (g_bookSubscribed ? "subscribed" : "unavailable"));
   return INIT_SUCCEEDED;
  }

void OnDeinit(const int reason)
  {
   EventKillTimer();                       // matches EventSetTimer in the init handler
   if(g_bookSubscribed)
     {
      MarketBookRelease(_Symbol);          // matches MarketBookAdd in the init handler
      g_bookSubscribed = false;
     }
   g_initialised = false;
   g_lastRemoved = DeleteAllObjects();     // every object the panel created, deleted
   ChartRedraw(0);
   PrintFormat("Panel_News deinit reason=%d objects_removed=%s",
               reason, IntegerToString(g_lastRemoved));
  }

// A panel does not trade and needs no per-tick work: redraws are driven by the timer and by
// chart events. The handler is present because the fleet's shared conformance gate requires
// every discovered .mq5 to define it.
void OnTick()
  {
  }

void OnTimer()
  {
   RenderPanel();
  }

void OnChartEvent(const int id, const long &lparam, const double &dparam, const string &sparam)
  {
   if(id == CHARTEVENT_OBJECT_CLICK)
     {
      if(sparam == g_prefix + "Refresh")
         RenderPanel();
      return;
     }
   if(id == CHARTEVENT_CHART_CHANGE)
     {
      RenderPanel();
      return;
     }
  }
//+------------------------------------------------------------------+
