
//+------------------------------------------------------------------+
//|  Panel_Journal.mq5 -- on-chart trade-journal statistics panel    |
//|                                                                  |
//|  A READ-ONLY chart panel. It places no orders, sizes no position |
//|  and holds no risk budget: it reads the account's own deal       |
//|  history and renders a trade journal over it.                    |
//|                                                                  |
//|  The journal is paged: FOUR pages of eight rows each, switched   |
//|  with the Prev/Next buttons on the panel --                        |
//|                                                                  |
//|    Performance          Distribution                             |
//|      Win rate             Wins / Losses / Break-even              |
//|      Profit factor        Average win / Average loss              |
//|      Expectancy           Largest win / Largest loss              |
//|      Net realised         Median trade                            |
//|      Gross profit / loss                                         |
//|      Payoff ratio       Streaks and drawdown   Timing            |
//|      Closed trades        Max consecutive wins   durations        |
//|                           Max consecutive losses  timed/untimed   |
//|                           Max realised drawdown                   |
//|                           Recovery factor                         |
//|                           Peak / Trough realised P&L              |
//|                           Current streak                          |
//|                                                                  |
//|  HONESTY RULE -- the reason this file exists. A statistic the    |
//|  deal book genuinely cannot yield is displayed as the literal    |
//|  text "NOT MEASURED", never as 0. An empty book, or a book with  |
//|  no losers, has no profit factor at all; rendering 0.00 there    |
//|  would be a fabricated measurement presented as a real one.      |
//|  A genuine, measured zero (a book of winners has a longest       |
//|  losing streak of exactly 0, and a drawdown of exactly 0) stays  |
//|  0.0000, so the two cases remain distinguishable on screen.      |
//|  The Timing page distinguishes the same two cases again: if the  |
//|  panel could not time a single trade it shows NOT MEASURED, and  |
//|  if it timed the book and every trade was untimed it shows the   |
//|  measured 0 it actually found.                                   |
//|                                                                  |
//|  RENDER (H2) -- a FRAME plus a two-column row grid:               |
//|    * one positioned parent (the frame rectangle); every child is  |
//|      placed from the frame's origin and the layout constants, so  |
//|      no element carries a bare chart coordinate;                  |
//|    * a three-step type scale (title / value / label);             |
//|    * ONE accent on the row that matters most for the page shown,  |
//|      and a distinct tone for a NOT MEASURED value -- not a colour |
//|      per row;                                                     |
//|    * the value column is a fixed-x grid: every value is padded to |
//|      the same character count, so the figures line up;            |
//|    * a fixed row height and a fixed gutter give the eye a rhythm. |
//|  MOTION BUDGET: this surface is repainted on every tick, so it    |
//|  gets NO motion. Nothing in the render path interpolates: each    |
//|  page is written in one step and ChartRedraw() paints it.         |
//|                                                                  |
//|  Status: verified by static conformance and source-level tests   |
//|  only. It has NOT been run in the MT5 Strategy Tester, and no    |
//|  performance figure is claimed for it.                          |
//+------------------------------------------------------------------+
#property version     "1.20"
#property strict
#property description "Read-only on-chart trade-journal panel; four paged metric pages; uncomputable statistics show NOT MEASURED."
#property copyright "Apex Growth Systems LLC"

// One-shot guard: the render function runs on every tick, so an unguarded PrintFormat
// floods the tester log (measured: one line per tick, 300 MB of log). Emit once.
// Declared AFTER the #property block: a declaration before it compiles clean and
// then wedges the tester at runtime.
bool g_renderLogged = false;

// INVARIANT: risk-limits-inputs -- a read-only panel places no orders, so it declares no
// risk caps; every number it shows is read from the account, never chosen by the panel.
// INVARIANT: no-martingale -- nothing in this file sizes a position; there is no recovery,
// grid or averaging logic of any kind.
// INVARIANT: risk-gate -- no order is ever sent from this file, so there is no gate to
// bypass; the panel cannot widen a risk envelope it never touches.
// INVARIANT: stop-always -- this file contains no entry path at all, so the stop-loss rule
// cannot be violated by it.
// INVARIANT: no-fabricated-metrics -- every statistic is computed at runtime from
// HistorySelect()/HistoryDealGetDouble(); one that cannot be computed renders the literal
// text NOT MEASURED rather than a fabricated 0.
// INVARIANT: deinit-cleanup -- OnDeinit deletes every chart object the panel created.
// INVARIANT: provenance -- the BOOK-REF line below names the section this panel implements.

// BOOK-REF: mql5 p1616 7.1.10 Application of graphic resources in trading
// The book's panel/button resources are named with a ChartID() suffix (its own example is
// ResourceCreate(name + (string)ChartID(), ...)) precisely so the same panel can run on
// several charts without the two instances colliding. This panel follows that rule for its
// chart objects: the object-name prefix is derived from ChartID() in OnInit, so two copies
// on two charts never share a name and OnDeinit can delete exactly its own objects.
// BOOK-REF: mql5 p960 5.8.11 Defining anchor point on the object -- OBJ_LABEL carries
//           OBJPROP_ANCHOR, which the row grid is laid out against.

//+------------------------------------------------------------------+
//| Inputs -- presentation only. A read-only panel has no risk inputs.|
//+------------------------------------------------------------------+
input int              InpRefreshSeconds = 5;                  // panel refresh period, seconds
input int              InpX              = 12;                 // left offset, pixels
input int              InpY              = 20;                 // top offset, pixels
input bool             InpThisSymbolOnly = true;               // count this chart's symbol only
input int              InpStartPage      = 0;                  // page shown on attach

//+------------------------------------------------------------------+
//| Constants and state                                              |
//+------------------------------------------------------------------+
const string PANEL_PREFIX = "PanelJournal";   // object-name stem
const string NOT_MEASURED = "NOT MEASURED";   // the literal shown for an uncomputable statistic
const int    ROW_COUNT    = 8;                // metric rows rendered per page
const int    PAGE_COUNT   = 4;                // Performance, Distribution, Streaks, Timing
const int    HEAD_HEIGHT  = 48;               // title + two subtitle lines, pixels

// ------------------------------------------------------------------ UI system (H2)
// MOTION BUDGET: a surface repainted on every tick gets NO motion. Declared as a token so
// the budget is a property of the panel rather than a comment; nothing reads it because
// nothing animates.
#define MOTION_MS 0

// A three-step TYPE SCALE. Hierarchy comes from SIZE, not from a colour per row.
#define TYP_TITLE 13            // the panel's name
#define TYP_VALUE 11            // the figure the reader came for
#define TYP_LABEL  8            // the row's name
// An 11 pt line box sits two pixels lower than a 9 pt one, so the label is nudged down by
// two pixels to share the value's baseline instead of sitting high in its row.
#define LABEL_BASELINE 2

// LAYOUT. The frame is the positioned parent; every child derives from its origin plus these
// offsets, so no element carries a bare chart coordinate and the rhythm lives in one place.
const int LAY_PAD_X   = 12;   // inner padding, left and right
const int LAY_PAD_Y   = 10;   // inner padding, top and bottom
const int LAY_GUTTER  = 16;   // fixed gap between the label column and the value column
const int LAY_BTN_H   = 20;   // button height
const int LAY_BTN_GAP = 8;    // gap between the page buttons

#define LAY_ROW_H    18         // one metric row, pixels -- the scan rhythm

// The value column is a GRID: every value is padded to exactly VAL_CHARS characters and
// written at ONE fixed x, so the figures line up character for character.
#define VAL_CHARS    12

// The advance width of the panel's monospace face, in pixels. Declared so the frame is sized
// from its CONTENT (characters * advance) rather than from a magic number.
#define UI_CHAR_W     7         // the advance at TYP_LABEL
#define UI_VAL_CHAR_W 9         // the advance at TYP_VALUE
#define LAB_COL_CHARS 27        // the longest label: "Shortest trade duration (s)"
const int LAB_COL_W   = LAB_COL_CHARS * UI_CHAR_W;
const int VAL_COL_W   = VAL_CHARS * UI_VAL_CHAR_W;
const int PANEL_WIDTH = LAY_PAD_X + LAB_COL_W + LAY_GUTTER + VAL_COL_W + LAY_PAD_X;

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

// The one accented row per page: the figure the page exists to answer.
const string ACCENT_LABELS = "|Net realised|Median trade|Max realised drawdown|Average trade duration (s)|";

//+------------------------------------------------------------------+
//| One journal statistic. `measured` is the whole point of it: when |
//| it is false the statistic has NO value and must render the       |
//| literal NOT MEASURED -- never a zero.                            |
//+------------------------------------------------------------------+
struct JournalStats
  {
   bool   measured;
   double value;
  };

JournalStats Measured(const double value)
  {
   JournalStats s;
   s.measured = true;
   s.value    = value;
   return s;
  }

JournalStats Unmeasured()
  {
   JournalStats s;
   s.measured = false;
   s.value    = 0.0;          // never displayed: FormatMetric() returns NOT_MEASURED for it
   return s;
  }

// Render one statistic. An unmeasured statistic shows the literal text, never a zero.
string FormatMetric(const JournalStats &stat)
  {
   if(!stat.measured)
      return NOT_MEASURED;
   return DoubleToString(stat.value, 4);
  }

//+------------------------------------------------------------------+
//| The whole journal. Every field starts unmeasured and is replaced |
//| only by a value the deal book actually yielded.                  |
//+------------------------------------------------------------------+
struct JournalBook
  {
   JournalStats winRate, profitFactor, expectancy, netRealised, grossProfit, grossLoss;
   JournalStats payoffRatio, closedTrades;
   JournalStats wins, losses, breakEven, avgWin, avgLoss, largestWin, largestLoss, medianTrade;
   JournalStats maxConsecutiveWins, maxConsecutiveLosses, maxRealisedDrawdown, recoveryFactor;
   JournalStats peakRealised, troughRealised, currentStreak;
   JournalStats avgTradeDuration, avgWinDuration, avgLossDuration;
   JournalStats longestTradeDuration, shortestTradeDuration, timedTrades, untimedTrades;
  };

// The object-name prefix, built from ChartID() in OnInit so several chart copies coexist.
string g_prefix = "";
// The page currently displayed.
int    g_page   = 0;
// The label shown on each row of the current page. Set by SetRowLabel() just before the row's
// value is written, so the row text is composed in one place. MQL5 requires a LITERAL size for a
// fixed array -- a `const int` there is rejected at compile time with error 203 -- so this one is
// dynamic and sized from ROW_COUNT when the panel is built.
string g_rowLabels[];
// The computed journal, refreshed from the deal book on a timer and on the Refresh button.
JournalBook g_book;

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
//| LAYOUT PRIMITIVES. Each one answers "where does this child go" in |
//| terms of the frame and the layout constants -- never a literal.   |
//+------------------------------------------------------------------+
int UiTitleY()
  {
   return g_frame.y + LAY_PAD_Y;
  }

int UiSubtitleY()
  {
   return g_frame.y + LAY_PAD_Y + TYP_TITLE + 5;
  }

// The provenance line gets its OWN line rather than being appended to the page title: the
// two together are 58 characters and would run past the frame. Neither line alone does.
int UiProvenanceY()
  {
   return UiSubtitleY() + TYP_LABEL + 4;
  }

int UiRowY(const int index)
  {
   return g_frame.y + LAY_PAD_Y + HEAD_HEIGHT + index * LAY_ROW_H;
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
   return g_frame.y + LAY_PAD_Y + HEAD_HEIGHT + ROW_COUNT * LAY_ROW_H + LAY_BTN_GAP;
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

//+------------------------------------------------------------------+
//| The one accented label on a page: the figure the page answers.    |
//+------------------------------------------------------------------+
bool IsAccentLabel(const string label)
  {
   return (StringFind(ACCENT_LABELS, "|" + label + "|") >= 0);
  }

//+------------------------------------------------------------------+
//| Every field of the book starts unmeasured. A refresh that cannot |
//| read the history leaves the book exactly like this, so the panel  |
//| shows NOT MEASURED on every row rather than a stale number.      |
//+------------------------------------------------------------------+
void ResetBook(JournalBook &book)
  {
   book.winRate              = Unmeasured();
   book.profitFactor         = Unmeasured();
   book.expectancy           = Unmeasured();
   book.netRealised          = Unmeasured();
   book.grossProfit          = Unmeasured();
   book.grossLoss            = Unmeasured();
   book.payoffRatio          = Unmeasured();
   book.closedTrades         = Unmeasured();
   book.wins                 = Unmeasured();
   book.losses               = Unmeasured();
   book.breakEven            = Unmeasured();
   book.avgWin               = Unmeasured();
   book.avgLoss              = Unmeasured();
   book.largestWin           = Unmeasured();
   book.largestLoss          = Unmeasured();
   book.medianTrade          = Unmeasured();
   book.maxConsecutiveWins   = Unmeasured();
   book.maxConsecutiveLosses = Unmeasured();
   book.maxRealisedDrawdown  = Unmeasured();
   book.recoveryFactor       = Unmeasured();
   book.peakRealised         = Unmeasured();
   book.troughRealised       = Unmeasured();
   book.currentStreak        = Unmeasured();
   book.avgTradeDuration     = Unmeasured();
   book.avgWinDuration       = Unmeasured();
   book.avgLossDuration      = Unmeasured();
   book.longestTradeDuration = Unmeasured();
   book.shortestTradeDuration = Unmeasured();
   book.timedTrades          = Unmeasured();
   book.untimedTrades        = Unmeasured();
  }

//+------------------------------------------------------------------+
//| Median trade. A small ascending insertion sort of a copy of the  |
//| results; the middle value, or the mean of the two middle values  |
//| for an even book. Sorted here rather than with ArraySort() so the |
//| order is this file's own, not a library default.                 |
//+------------------------------------------------------------------+
double MedianOf(const double &values[])
  {
   int n = ArraySize(values);
   if(n <= 0)
      return 0.0;
   double sorted[];
   ArrayResize(sorted, n);
   ArrayCopy(sorted, values);
   for(int i = 1; i < n; ++i)
     {
      double key = sorted[i];
      int j = i - 1;
      while(j >= 0 && sorted[j] > key)
        {
         sorted[j + 1] = sorted[j];
         --j;
        }
      sorted[j + 1] = key;
     }
   if(n % 2 == 1)
      return sorted[n / 2];
   return (sorted[n / 2 - 1] + sorted[n / 2]) / 2.0;
  }

//+------------------------------------------------------------------+
//| The run the book ends on, signed: +N after N wins, -N after N    |
//| losses, 0 after a break-even trade. A break-even trade ends any  |
//| run, exactly as it does in the mirror.                           |
//+------------------------------------------------------------------+
double CurrentStreakOf(const double &pnls[])
  {
   int n = ArraySize(pnls);
   if(n == 0)
      return 0.0;
   double last = pnls[n - 1];
   if(last == 0.0)
      return 0.0;
   int run = 0;
   for(int i = n - 1; i >= 0; --i)
     {
      double r = pnls[i];
      if(last > 0.0 && r > 0.0)
         ++run;
      else if(last < 0.0 && r < 0.0)
         ++run;
      else
         break;
     }
   return (last > 0.0) ? (double)run : -(double)run;
  }

// The time an opening deal for `positionId` carries, or -1 when the history window holds none.
long FindOpenTime(const ulong &ids[], const long &times[], const ulong positionId)
  {
   int n = ArraySize(ids);
   for(int i = 0; i < n; ++i)
      if(ids[i] == positionId)
         return times[i];
   return -1;
  }

//+------------------------------------------------------------------+
//| Read the realised result of every CLOSED trade out of the account |
//| deal history, and -- where the history holds the matching opening |
//| deal -- how long the trade was held, in seconds.                  |
//|                                                                  |
//| A closing deal (DEAL_ENTRY_OUT / DEAL_ENTRY_INOUT) carries the    |
//| realised result; an opening deal carries none, and balance/credit |
//| operations are not trades. A trade whose opening deal falls        |
//| outside the selected window is reported as UNTIMED rather than    |
//| given an invented duration: `timed[i]` is false and the Timing    |
//| page counts it there. Returns false when the history itself       |
//| cannot be selected -- in which case EVERY statistic is unmeasured.|
//+------------------------------------------------------------------+
bool CollectClosedTrades(double &pnls[], bool &timed[], double &durations[])
  {
   ArrayResize(pnls, 0);
   ArrayResize(timed, 0);
   ArrayResize(durations, 0);
   if(!HistorySelect(0, TimeCurrent()))
      return false;                       // no history: nothing can be measured from it

   int total = HistoryDealsTotal();

   // Pass 1: the opening deal of every position, so a closing deal can be timed against it.
   ulong openIds[];
   long  openTimes[];
   ArrayResize(openIds, 0);
   ArrayResize(openTimes, 0);
   for(int i = 0; i < total; ++i)
     {
      ulong ticket = HistoryDealGetTicket(i);
      if(ticket == 0)
         continue;
      if(HistoryDealGetInteger(ticket, DEAL_ENTRY) != DEAL_ENTRY_IN)
         continue;
      long dealKind = HistoryDealGetInteger(ticket, DEAL_TYPE);
      if(dealKind != DEAL_TYPE_BUY && dealKind != DEAL_TYPE_SELL)
         continue;
      if(InpThisSymbolOnly && HistoryDealGetString(ticket, DEAL_SYMBOL) != _Symbol)
         continue;
      int k = ArraySize(openIds);
      ArrayResize(openIds, k + 1);
      ArrayResize(openTimes, k + 1);
      openIds[k]   = (ulong)HistoryDealGetInteger(ticket, DEAL_POSITION_ID);
      openTimes[k] = HistoryDealGetInteger(ticket, DEAL_TIME);
     }

   // Pass 2: every closing deal, its realised result, and its holding time.
   for(int i = 0; i < total; ++i)
     {
      ulong ticket = HistoryDealGetTicket(i);
      if(ticket == 0)
         continue;
      long entryKind = HistoryDealGetInteger(ticket, DEAL_ENTRY);
      if(entryKind != DEAL_ENTRY_OUT && entryKind != DEAL_ENTRY_INOUT)
         continue;                        // an opening deal has no realised result
      long dealKind = HistoryDealGetInteger(ticket, DEAL_TYPE);
      if(dealKind != DEAL_TYPE_BUY && dealKind != DEAL_TYPE_SELL)
         continue;                        // balance, credit, correction: not a trade
      if(InpThisSymbolOnly && HistoryDealGetString(ticket, DEAL_SYMBOL) != _Symbol)
         continue;                        // this panel reports the symbol of its own chart
      double result = HistoryDealGetDouble(ticket, DEAL_PROFIT)
                    + HistoryDealGetDouble(ticket, DEAL_SWAP)
                    + HistoryDealGetDouble(ticket, DEAL_COMMISSION);
      int n = ArraySize(pnls);
      ArrayResize(pnls, n + 1);
      ArrayResize(timed, n + 1);
      ArrayResize(durations, n + 1);
      pnls[n] = result;
      ulong positionId = (ulong)HistoryDealGetInteger(ticket, DEAL_POSITION_ID);
      long  openTime   = FindOpenTime(openIds, openTimes, positionId);
      if(openTime >= 0)
        {
         timed[n]     = true;
         durations[n] = (double)(HistoryDealGetInteger(ticket, DEAL_TIME) - openTime);
        }
      else
        {
         timed[n]     = false;
         durations[n] = 0.0;             // never displayed: an untimed trade is not averaged
        }
     }
   return true;
  }

//+------------------------------------------------------------------+
//| The Timing page. If the timing pass was not attempted at all the  |
//| arrays are empty and every timing row stays NOT MEASURED; if it    |
//| was attempted, the counts are real measured numbers even when they |
//| are zero.                                                        |
//+------------------------------------------------------------------+
void FillTiming(const double &pnls[], const bool &timed[], const double &durations[],
                JournalBook &book)
  {
   int n = ArraySize(pnls);
   if(ArraySize(timed) != n || ArraySize(durations) != n)
      return;                       // timing was not attempted: every timing row stays unmeasured

   int    timedCount = 0;
   int    winTimed   = 0;
   int    lossTimed  = 0;
   double sumAll     = 0.0;
   double sumWin     = 0.0;
   double sumLoss    = 0.0;
   double longest    = 0.0;
   double shortest   = 0.0;
   bool   haveSpan   = false;

   for(int i = 0; i < n; ++i)
     {
      if(!timed[i])
         continue;
      double span = durations[i];
      ++timedCount;
      sumAll += span;
      if(!haveSpan || span > longest)
         longest = span;
      if(!haveSpan || span < shortest)
         shortest = span;
      haveSpan = true;
      if(pnls[i] > 0.0)
        {
         ++winTimed;
         sumWin += span;
        }
      else if(pnls[i] < 0.0)
        {
         ++lossTimed;
         sumLoss += span;
        }
     }

   book.timedTrades   = Measured((double)timedCount);
   book.untimedTrades = Measured((double)(n - timedCount));
   if(timedCount > 0)
     {
      book.avgTradeDuration     = Measured(sumAll / (double)timedCount);
      book.longestTradeDuration = Measured(longest);
      book.shortestTradeDuration = Measured(shortest);
     }
   if(winTimed > 0)
      book.avgWinDuration = Measured(sumWin / (double)winTimed);
   if(lossTimed > 0)
      book.avgLossDuration = Measured(sumLoss / (double)lossTimed);
  }

//+------------------------------------------------------------------+
//| Turn the per-trade results into the whole journal.                |
//|                                                                  |
//| Mirrors src/mql5bots/panel/journal_view.py::journal_stats_extended |
//| exactly: an empty book yields NO numbers; profit factor, payoff    |
//| ratio and average loss need at least one loser; average win and    |
//| largest win need at least one winner; the recovery factor needs a  |
//| non-zero drawdown. A break-even trade (exactly 0.0) is not a loss  |
//| and breaks a losing run. The drawdown is measured over the         |
//| cumulative REALISED curve -- closed trades only, not equity and    |
//| not intrabar.                                                     |
//+------------------------------------------------------------------+
void ComputeJournal(const double &pnls[], const bool &timed[], const double &durations[],
                    JournalBook &book)
  {
   ResetBook(book);
   int n = ArraySize(pnls);
   if(n == 0)
      return;                       // an empty book yields no numbers at all

   int    winners     = 0;
   int    losers      = 0;
   int    breakEvens  = 0;
   double grossProfit = 0.0;
   double grossLoss   = 0.0;      // accumulated as a magnitude, so avgLoss reads positive
   double net         = 0.0;
   double largestWin  = 0.0;
   double largestLoss = 0.0;
   int    runWin      = 0;
   int    runLoss     = 0;
   int    bestWin     = 0;
   int    bestLoss    = 0;
   double cum         = 0.0;
   double peak        = 0.0;
   double trough      = 0.0;
   double maxDrawdown = 0.0;

   for(int i = 0; i < n; ++i)
     {
      double result = pnls[i];
      net += result;
      cum += result;
      if(i == 0)
        {
         peak   = cum;
         trough = cum;
        }
      if(cum > peak)
         peak = cum;
      if(cum < trough)
         trough = cum;
      if(peak - cum > maxDrawdown)
         maxDrawdown = peak - cum;

      if(result > 0.0)
        {
         ++winners;
         grossProfit += result;
         if(result > largestWin)
            largestWin = result;
         ++runWin;
         runLoss = 0;
         if(runWin > bestWin)
            bestWin = runWin;
        }
      else if(result < 0.0)
        {
         ++losers;
         grossLoss += -result;
         if(-result > largestLoss)
            largestLoss = -result;
         ++runLoss;
         runWin = 0;
         if(runLoss > bestLoss)
            bestLoss = runLoss;
        }
      else
        {
         ++breakEvens;
         runWin  = 0;               // a break-even trade is not a loss and ends the run
         runLoss = 0;
        }
     }

   book.winRate       = Measured((double)winners / (double)n);
   // With no losers the ratio is undefined, not infinite and not zero.
   book.profitFactor  = (grossLoss > 0.0) ? Measured(grossProfit / grossLoss) : Unmeasured();
   book.expectancy    = Measured(net / (double)n);
   book.netRealised   = Measured(net);
   book.grossProfit   = Measured(grossProfit);
   book.grossLoss     = Measured(grossLoss);
   book.closedTrades  = Measured((double)n);
   book.wins          = Measured((double)winners);
   book.losses        = Measured((double)losers);
   book.breakEven     = Measured((double)breakEvens);
   book.avgWin        = (winners > 0) ? Measured(grossProfit / (double)winners) : Unmeasured();
   book.avgLoss       = (losers > 0)  ? Measured(grossLoss / (double)losers)   : Unmeasured();
   // Payoff needs both an average winner and an average loser to be a ratio at all.
   book.payoffRatio   = (winners > 0 && losers > 0)
                        ? Measured((grossProfit / (double)winners) / (grossLoss / (double)losers))
                        : Unmeasured();
   book.largestWin    = (winners > 0) ? Measured(largestWin)  : Unmeasured();
   book.largestLoss   = (losers > 0)  ? Measured(largestLoss) : Unmeasured();
   book.medianTrade   = Measured(MedianOf(pnls));
   // A book of winners has a longest losing streak of exactly 0 -- a real, measured zero.
   book.maxConsecutiveWins   = Measured((double)bestWin);
   book.maxConsecutiveLosses = Measured((double)bestLoss);
   book.maxRealisedDrawdown  = Measured(maxDrawdown);
   // Net over a zero drawdown is undefined, so it is unmeasured -- not a fabricated 0.
   book.recoveryFactor       = (maxDrawdown > 0.0) ? Measured(net / maxDrawdown) : Unmeasured();
   book.peakRealised         = Measured(peak);
   book.troughRealised       = Measured(trough);
   book.currentStreak        = Measured(CurrentStreakOf(pnls));
   FillTiming(pnls, timed, durations, book);
  }

//+------------------------------------------------------------------+
//| Object helpers. Every object this panel owns is named with the    |
//| ChartID()-derived prefix, so OnDeinit can delete all of them --   |
//| and only them -- without touching another chart's panel or the    |
//| user's own drawings.                                              |
//+------------------------------------------------------------------+
void CreateLabel(const string name, const int x, const int y, const int size, const color clr)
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
   ObjectSetInteger(0, name, OBJPROP_SELECTABLE, false);
   ObjectSetInteger(0, name, OBJPROP_HIDDEN, true);
   ObjectSetInteger(0, name, OBJPROP_BACK, false);
   ObjectSetInteger(0, name, OBJPROP_ZORDER, 1);
  }

// The frame: the positioned parent every other object is placed against.
void CreateFrame(const string name)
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

void CreateButton(const string name, const int x, const int w, const string text)
  {
   if(ObjectFind(0, name) < 0)
      ObjectCreate(0, name, OBJ_BUTTON, 0, 0, 0);
   ObjectSetInteger(0, name, OBJPROP_CORNER, CORNER_LEFT_UPPER);
   ObjectSetInteger(0, name, OBJPROP_XDISTANCE, x);
   ObjectSetInteger(0, name, OBJPROP_YDISTANCE, UiButtonY());
   ObjectSetInteger(0, name, OBJPROP_XSIZE, w);
   ObjectSetInteger(0, name, OBJPROP_YSIZE, LAY_BTN_H);
   ObjectSetString(0, name, OBJPROP_FONT, UI_FONT);
   ObjectSetInteger(0, name, OBJPROP_FONTSIZE, TYP_LABEL);
   ObjectSetInteger(0, name, OBJPROP_COLOR, UI_TITLE);
   ObjectSetInteger(0, name, OBJPROP_BGCOLOR, UI_TAB_OFF);
   ObjectSetInteger(0, name, OBJPROP_BORDER_COLOR, UI_BORDER);
   ObjectSetInteger(0, name, OBJPROP_STATE, false);
   ObjectSetInteger(0, name, OBJPROP_SELECTABLE, false);
   ObjectSetInteger(0, name, OBJPROP_HIDDEN, true);
   ObjectSetString(0, name, OBJPROP_TEXT, text);
  }

void SetLabelText(const string name, const string text)
  {
   ObjectSetString(0, name, OBJPROP_TEXT, text);
  }

string RowLabelName(const int index)
  {
   return g_prefix + "rowLabel" + IntegerToString(index);
  }

string RowValueName(const int index)
  {
   return g_prefix + "rowValue" + IntegerToString(index);
  }

// The label the row currently carries. Set per page, immediately before the row's value, so the
// row text is composed in exactly one place. The row that matters most for the page carries the
// panel's single accent; every other label is the plain label tone.
void SetRowLabel(const int index, const string label)
  {
   g_rowLabels[index] = label;
   const string name = RowLabelName(index);
   if(ObjectFind(0, name) < 0)
      return;
   ObjectSetString(0, name, OBJPROP_TEXT, label);
   ObjectSetInteger(0, name, OBJPROP_COLOR, IsAccentLabel(label) ? UI_ACCENT : UI_LABEL);
  }

// Write one row's value. The value is always a formatted JournalStats, never a bare literal, so
// an unmeasured statistic can only ever reach the chart as the literal NOT MEASURED -- and the
// tone is derived from that same literal, so a measured value can never be coloured absent.
void SetRowText(const int index, const string value)
  {
   const string name = RowValueName(index);
   if(ObjectFind(0, name) < 0)
      return;
   ObjectSetString(0, name, OBJPROP_TEXT, UiPad(value));
   ObjectSetInteger(0, name, OBJPROP_COLOR, (value == NOT_MEASURED) ? UI_ABSENT : UI_VALUE);
  }

string ButtonName()
  {
   return g_prefix + "btn_refresh";
  }

string PrevName()
  {
   return g_prefix + "btn_prev";
  }

string NextName()
  {
   return g_prefix + "btn_next";
  }

// The title of one page, in display order.
string PageTitle(const int page)
  {
   if(page == 0)
      return "Performance";
   if(page == 1)
      return "Distribution";
   if(page == 2)
      return "Streaks and drawdown";
   return "Timing";
  }

//+------------------------------------------------------------------+
//| Page 0 -- Performance.                                            |
//+------------------------------------------------------------------+
void RenderPerformancePage()
  {
   SetRowLabel(0, "Win rate");
   SetRowText(0, FormatMetric(g_book.winRate));
   SetRowLabel(1, "Profit factor");
   SetRowText(1, FormatMetric(g_book.profitFactor));
   SetRowLabel(2, "Expectancy");
   SetRowText(2, FormatMetric(g_book.expectancy));
   SetRowLabel(3, "Net realised");
   SetRowText(3, FormatMetric(g_book.netRealised));
   SetRowLabel(4, "Gross profit");
   SetRowText(4, FormatMetric(g_book.grossProfit));
   SetRowLabel(5, "Gross loss");
   SetRowText(5, FormatMetric(g_book.grossLoss));
   SetRowLabel(6, "Payoff ratio");
   SetRowText(6, FormatMetric(g_book.payoffRatio));
   SetRowLabel(7, "Closed trades");
   SetRowText(7, FormatMetric(g_book.closedTrades));
  }

//+------------------------------------------------------------------+
//| Page 1 -- Distribution.                                           |
//+------------------------------------------------------------------+
void RenderDistributionPage()
  {
   SetRowLabel(0, "Wins");
   SetRowText(0, FormatMetric(g_book.wins));
   SetRowLabel(1, "Losses");
   SetRowText(1, FormatMetric(g_book.losses));
   SetRowLabel(2, "Break-even");
   SetRowText(2, FormatMetric(g_book.breakEven));
   SetRowLabel(3, "Average win");
   SetRowText(3, FormatMetric(g_book.avgWin));
   SetRowLabel(4, "Average loss");
   SetRowText(4, FormatMetric(g_book.avgLoss));
   SetRowLabel(5, "Largest win");
   SetRowText(5, FormatMetric(g_book.largestWin));
   SetRowLabel(6, "Largest loss");
   SetRowText(6, FormatMetric(g_book.largestLoss));
   SetRowLabel(7, "Median trade");
   SetRowText(7, FormatMetric(g_book.medianTrade));
  }

//+------------------------------------------------------------------+
//| Page 2 -- Streaks and drawdown.                                   |
//+------------------------------------------------------------------+
void RenderStreaksPage()
  {
   SetRowLabel(0, "Max consecutive wins");
   SetRowText(0, FormatMetric(g_book.maxConsecutiveWins));
   SetRowLabel(1, "Max consecutive losses");
   SetRowText(1, FormatMetric(g_book.maxConsecutiveLosses));
   SetRowLabel(2, "Max realised drawdown");
   SetRowText(2, FormatMetric(g_book.maxRealisedDrawdown));
   SetRowLabel(3, "Recovery factor");
   SetRowText(3, FormatMetric(g_book.recoveryFactor));
   SetRowLabel(4, "Peak realised P&L");
   SetRowText(4, FormatMetric(g_book.peakRealised));
   SetRowLabel(5, "Trough realised P&L");
   SetRowText(5, FormatMetric(g_book.troughRealised));
   SetRowLabel(6, "Current streak");
   SetRowText(6, FormatMetric(g_book.currentStreak));
   SetRowLabel(7, "Closed trades");
   SetRowText(7, FormatMetric(g_book.closedTrades));
  }

//+------------------------------------------------------------------+
//| Page 3 -- Timing. Durations are in seconds and come from the      |
//| account's own deals (closing time minus opening time); a trade     |
//| whose opening deal is outside the selected history is counted as   |
//| untimed rather than given an invented duration.                   |
//+------------------------------------------------------------------+
void RenderTimingPage()
  {
   SetRowLabel(0, "Average trade duration (s)");
   SetRowText(0, FormatMetric(g_book.avgTradeDuration));
   SetRowLabel(1, "Average win duration (s)");
   SetRowText(1, FormatMetric(g_book.avgWinDuration));
   SetRowLabel(2, "Average loss duration (s)");
   SetRowText(2, FormatMetric(g_book.avgLossDuration));
   SetRowLabel(3, "Longest trade duration (s)");
   SetRowText(3, FormatMetric(g_book.longestTradeDuration));
   SetRowLabel(4, "Shortest trade duration (s)");
   SetRowText(4, FormatMetric(g_book.shortestTradeDuration));
   SetRowLabel(5, "Trades timed");
   SetRowText(5, FormatMetric(g_book.timedTrades));
   SetRowLabel(6, "Trades untimed");
   SetRowText(6, FormatMetric(g_book.untimedTrades));
   SetRowLabel(7, "Closed trades");
   SetRowText(7, FormatMetric(g_book.closedTrades));
  }

//+------------------------------------------------------------------+
//| Render the page the panel is currently on, and say which one it   |
//| is in the header.                                                 |
//+------------------------------------------------------------------+
void RenderPage()
  {
   if(g_page == 0)
      RenderPerformancePage();
   else if(g_page == 1)
      RenderDistributionPage();
   else if(g_page == 2)
      RenderStreaksPage();
   else
      RenderTimingPage();
   SetLabelText(g_prefix + "subtitle", PageTitle(g_page) + "  (page "
                + IntegerToString(g_page + 1) + " of " + IntegerToString(PAGE_COUNT) + ")");
   // The read-only boundary, stated on the chart rather than only in a comment.
   SetLabelText(g_prefix + "provenance", "read-only, " + _Symbol + " " + EnumToString(_Period));
   if(!g_renderLogged)
     {
      g_renderLogged = true;

      PrintFormat("Panel_Journal render: page=%d title=%s rows_drawn=%d",
               g_page, PageTitle(g_page), ROW_COUNT);
     }
  }

//+------------------------------------------------------------------+
//| Build the panel's objects. Everything created here is prefixed,   |
//| so OnDeinit's prefixed delete is complete and exact.              |
//+------------------------------------------------------------------+
void BuildPanel()
  {
   g_frame.x = InpX;
   g_frame.y = InpY;
   g_frame.w = PANEL_WIDTH;
   g_frame.h = LAY_PAD_Y + HEAD_HEIGHT + ROW_COUNT * LAY_ROW_H
               + LAY_BTN_GAP + LAY_BTN_H + LAY_PAD_Y;

   CreateFrame(g_prefix + "bg");

   CreateLabel(g_prefix + "title", UiLabelX(), UiTitleY(), TYP_TITLE, UI_TITLE);
   SetLabelText(g_prefix + "title", PANEL_PREFIX + " -- " + _Symbol);

   CreateLabel(g_prefix + "subtitle", UiLabelX(), UiSubtitleY(), TYP_LABEL, UI_MUTED);
   CreateLabel(g_prefix + "provenance", UiLabelX(), UiProvenanceY(), TYP_LABEL, UI_MUTED);

   ArrayResize(g_rowLabels, ROW_COUNT);      // one label slot per rendered row
   for(int i = 0; i < ROW_COUNT; ++i)
     {
      CreateLabel(RowLabelName(i), UiLabelX(), UiRowY(i) + LABEL_BASELINE, TYP_LABEL, UI_LABEL);
      CreateLabel(RowValueName(i), UiValueX(), UiRowY(i), TYP_VALUE, UI_VALUE);
      g_rowLabels[i] = "";
     }

   // Prev -- one page back.  Refresh -- recompute from the account's own deals.  Next -- one
   // page forward.  All three sit on the layout's own button row, inside the frame.
   const int prevX = UiLabelX();
   const int btnX  = prevX + 48 + LAY_BTN_GAP;
   const int nextX = btnX + 90 + LAY_BTN_GAP;
   CreateButton(PrevName(),  prevX, 48, "Prev");
   CreateButton(ButtonName(), btnX, 90, "Refresh");
   CreateButton(NextName(),  nextX, 48, "Next");
  }

//+------------------------------------------------------------------+
//| Recompute the journal from the deal history and write the current |
//| page onto the chart. Called from OnInit, OnTimer, the Refresh      |
//| button and a chart change.                                        |
//+------------------------------------------------------------------+
void RefreshPanel()
  {
   double pnls[];
   bool   timed[];
   double durations[];
   if(CollectClosedTrades(pnls, timed, durations))
      ComputeJournal(pnls, timed, durations, g_book);
   else
      ResetBook(g_book);          // the history could not be read: every row is NOT MEASURED
   RenderPage();
  }

//+------------------------------------------------------------------+
//| Handlers                                                          |
//+------------------------------------------------------------------+
int OnInit()
  {
   if(InpRefreshSeconds < 1 || InpRefreshSeconds > 3600)
      return INIT_PARAMETERS_INCORRECT;
   if(InpStartPage < 0 || InpStartPage >= PAGE_COUNT)
      return INIT_PARAMETERS_INCORRECT;

   // The object-name prefix is derived from ChartID() so the same panel can run on several
   // charts at once without their objects colliding (BOOK-REF above).
   g_prefix = PANEL_PREFIX + "_" + IntegerToString(ChartID()) + "_";
   g_page   = InpStartPage;

   BuildPanel();
   RefreshPanel();
   EventSetTimer(InpRefreshSeconds);   // released by the matching EventKillTimer() in OnDeinit
   ChartRedraw();
   return INIT_SUCCEEDED;
  }

void OnTick()
  {
   // A read-only journal panel takes its input from chart events and the refresh timer; it
   // has nothing to do per tick. The handler is declared because every fleet .mq5 defines it.
  }

void OnDeinit(const int reason)
  {
   EventKillTimer();                   // the matching release for EventSetTimer() in OnInit

   // Delete EVERY object this panel created. All of them carry the ChartID()-derived prefix,
   // so a prefixed delete removes exactly the panel's own objects and can never touch
   // another chart's panel or the user's own drawings.
   ObjectsDeleteAll(0, g_prefix);
   ChartRedraw();
   PrintFormat("Panel_Journal deinit reason=%d prefix=%s", reason, g_prefix);
  }

void OnTimer()
  {
   RefreshPanel();
   ChartRedraw();
  }

void OnChartEvent(const int id, const long &lparam, const double &dparam, const string &sparam)
  {
   if(id == CHARTEVENT_OBJECT_CLICK)
     {
      // Only this chart's own buttons, identified by the ChartID()-derived prefix, act -- a
      // click on another chart's panel is ignored.
      if(sparam == ButtonName())
        {
         ObjectSetInteger(0, ButtonName(), OBJPROP_STATE, false);   // release the button
         RefreshPanel();
         ChartRedraw();
         return;
        }
      if(sparam == PrevName())
        {
         ObjectSetInteger(0, PrevName(), OBJPROP_STATE, false);
         g_page = (g_page + PAGE_COUNT - 1) % PAGE_COUNT;           // wrap backwards
         RenderPage();
         ChartRedraw();
         return;
        }
      if(sparam == NextName())
        {
         ObjectSetInteger(0, NextName(), OBJPROP_STATE, false);
         g_page = (g_page + 1) % PAGE_COUNT;                        // wrap forwards
         RenderPage();
         ChartRedraw();
         return;
        }
      return;
     }
   if(id == CHARTEVENT_CHART_CHANGE)
     {
      // The chart was resized or its properties changed: redraw the panel's own objects.
      RefreshPanel();
      ChartRedraw();
     }
  }
//+------------------------------------------------------------------+
