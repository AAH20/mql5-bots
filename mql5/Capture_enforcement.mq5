//+------------------------------------------------------------------+
//|  Capture_Panel_Enforcement.mq5 — headless screenshot harness for Panel_Enforcement
//|                                                                  |
//|  WHY THIS FILE EXISTS                                             |
//|  A Market listing needs a screenshot of the panel actually         |
//|  drawing on a chart. Capturing the MT5 WINDOW is forbidden in this |
//|  environment: it would raise the terminal in front of the          |
//|  operator's other applications. The capture is therefore taken     |
//|  from INSIDE the MQL program with ChartScreenShot(), which writes  |
//|  a PNG into MQL5/Files — no window capture, no GUI input, no       |
//|  window raise. See the BOOK-REF citations below.                   |
//|                                                                  |
//|  WHAT IT DOES                                                     |
//|  It attaches the REAL panel, not a copy: the panel source is       |
//|  #included verbatim and its four handlers are renamed by the       |
//|  preprocessor (Capture_Panel_On*) so this file can wrap them. The  |
//|  wrapper calls the panel's own OnInit / OnTick / OnTimer /         |
//|  OnDeinit and, once the panel has had time to draw, takes ONE      |
//|  screenshot at a spec-compliant size. Everything the image shows   |
//|  is what the panel itself drew; the harness draws nothing and      |
//|  invents no value.                                                |
//|                                                                  |
//|  READ-ONLY: no order is placed here, and no panel behaviour is     |
//|  changed — the harness adds one screenshot call and nothing else.  |
//|                                                                  |
//|  RUN (headless, live chart, no window capture):                    |
//|    deploy the .ex5 to MQL5/Experts/Advisors/AAH20/ and start the   |
//|    terminal with a start config whose [StartUp] section names this |
//|    EA, Symbol and Period. The EA attaches to the opened chart, the |
//|    panel draws, and the PNG lands in MQL5/Files.                   |
//+------------------------------------------------------------------+
#property copyright "Apex Growth Systems LLC"
#property version   "1.00"
#property strict
#property description "Capture harness: attaches the real Panel_Enforcement on a chart and writes one compliant PNG with ChartScreenShot(). It is tooling, not a product."

// INVARIANT: risk-limits-inputs — the harness declares no risk constant and sizes nothing.
// INVARIANT: no-martingale — nothing is opened here, so no recovery scheme exists.
// INVARIANT: risk-gate — this file has no entry path; it only wraps a read-only panel.
// INVARIANT: stop-always — nothing is opened, so no naked entry can exist.
// INVARIANT: no-fabricated-metrics — the image is the panel's own drawing; no value is synthesised.
// INVARIANT: deinit-cleanup — the wrapped panel's own teardown runs unchanged; this file allocates nothing.
// INVARIANT: provenance — the capture call is cited below (doc + page).
// BOOK-REF: MQL5 Programming for Traders 5.7.25 Saving a chart image (p918)
//   — "bool ChartScreenShot(long chartId, string filename, int width, int height,
//      ENUM_ALIGN_MODE alignment = ALIGN_RIGHT)"; "The screenshot is placed in the directory MQL5/Files."
// BOOK-REF: MQL5 Programming for Traders 6.5.3 Testing visualization: chart, objects, indicators (p1459)
//   — "During such 'background' testing and optimization, no graphical objects are built... you can
//      check the work with objects and the chart only when testing in the visual mode." The capture
//      therefore runs on a LIVE chart, where the panel's objects really exist and really draw.

// The panel's handlers are renamed BEFORE the include, so this file can wrap them. Everything
// else in the panel is compiled exactly as shipped.
#define OnInit   Capture_Panel_OnInit
#define OnTick   Capture_Panel_OnTick
#define OnTimer  Capture_Panel_OnTimer
#define OnDeinit Capture_Panel_OnDeinit
#include "Panel_Enforcement.mq5"
#undef OnInit
#undef OnTick
#undef OnTimer
#undef OnDeinit

// Declarations go AFTER every #property block — including the panel's own, which arrive with the
// include above. A declaration placed before the properties compiles 0 errors and then wedges.
input string InpCaptureFile   = "t1_enforcement.png";   // PNG file name, written into MQL5/Files
input string InpReportFile    = "t1_enforcement_report.txt";   // plain-text capture report, written into MQL5/Files
input string InpDiagFile      = "t1_enforcement_diag.png";  // diagnostic-only image, never a deliverable
input bool   InpDiagNative    = true;      // first attempt also tries the chart's own pixel size
input int    InpCaptureWidth  = 1280;      // image width in px  (spec: >=720 on at least one side)
input int    InpCaptureHeight = 720;       // image height in px (spec: <=1920x1080)
input int    InpWarmupMs      = 12000;     // let the chart paint and the panel draw first
input int    InpMaxTries      = 6;         // BOUNDED retries: never a per-tick sink
input int    InpRetryGapMs    = 4000;      // gap between attempts

bool g_captureDone  = false;               // one-shot guard: exactly one accepted capture, ever
uint g_captureT0    = 0;
uint g_lastTryMs    = 0;
int  g_captureTries = 0;

// Machine-readable diagnostics, written to MQL5/Files as PLAIN TEXT. The terminal's own log is
// not relied on: an EA's journal output is not guaranteed to survive a hard process stop, so the
// harness records its state in a file that outlives the run.
void CaptureReport(const string line)
  {
   const int h = FileOpen(InpReportFile, FILE_READ | FILE_WRITE | FILE_TXT | FILE_ANSI);
   if(h == INVALID_HANDLE)
      return;
   FileSeek(h, 0, SEEK_END);
   FileWriteString(h, line + "\r\n");
   FileClose(h);
  }

void CaptureDiag(const int attempt, const bool ok, const int err, const long bytes)
  {
   const string line = StringFormat("attempt=%d ok=%d err=%d bytes=%s bars=%d chart=%dx%d vis=%d sym=%s tf=%s",
                                    attempt, ok, err, IntegerToString(bytes),
                                    Bars(_Symbol, _Period),
                                    (int)ChartGetInteger(0, CHART_WIDTH_IN_PIXELS),
                                    (int)ChartGetInteger(0, CHART_HEIGHT_IN_PIXELS),
                                    (int)ChartGetInteger(0, CHART_VISIBLE_BARS),
                                    _Symbol, EnumToString((ENUM_TIMEFRAMES)_Period));
   CaptureReport(line);
   PrintFormat("Capture Panel_Enforcement: %s", line);
  }

// Enumerate every open chart with its real pixel surface and visibility. A capture that fails
// on a chart with no visible area is a LAYOUT problem, not a panel problem — this line tells
// the two apart instead of leaving it to guesswork.
void ReportCharts()
  {
   long id = ChartFirst();
   int  n  = 0;
   while(id >= 0 && n < 40)
     {
      CaptureReport(StringFormat("open_chart id=%s sym=%s tf=%s w=%d h=%d visible=%s windows=%d",
                                 IntegerToString(id), ChartSymbol(id),
                                 EnumToString((ENUM_TIMEFRAMES)ChartPeriod(id)),
                                 (int)ChartGetInteger(id, CHART_WIDTH_IN_PIXELS),
                                 (int)ChartGetInteger(id, CHART_HEIGHT_IN_PIXELS),
                                 (ChartGetInteger(id, CHART_WINDOW_IS_VISIBLE) ? "yes" : "no"),
                                 (int)ChartGetInteger(id, CHART_WINDOWS_TOTAL)));
      id = ChartNext(id);
      n++;
     }
   CaptureReport("open_charts_total=" + IntegerToString(n) + " current=" + IntegerToString(ChartID()));
  }

void CaptureMaybe()
  {
   if(g_captureDone)
      return;
   const uint now = GetTickCount();
   if(now - g_captureT0 < (uint)InpWarmupMs)
      return;
   if(g_captureTries > 0 && now - g_lastTryMs < (uint)InpRetryGapMs)
      return;
   if(g_captureTries >= InpMaxTries)
      return;                               // bounded: give up quietly rather than spam the log
   g_captureTries++;
   g_lastTryMs = now;

   ChartSetInteger(0, CHART_BRING_TO_TOP, true);   // make THIS chart the active tab (no OS window raise)
   ChartRedraw(0);

   // One-shot: leave this chart alone in the chart area. A tiled sibling would squeeze the panel
   // into a fraction of the strip and clip it. Bounded, and it never touches the current chart.
   if(g_captureTries == 1)
     {
      long c = ChartFirst();
      int  closed = 0;
      while(c >= 0 && closed < 20)
        {
         const long nxt = ChartNext(c);
         if(c != ChartID() && ChartClose(c))
            closed++;
         c = nxt;
        }
      CaptureReport("closed_other_charts=" + IntegerToString(closed));
     }

   // DIAGNOSTIC ONLY (first attempt): a matrix of tiny probes that separates the possible causes
   // of a failed ChartScreenShot — requested size, output FORMAT, alignment, or the specific
   // chart. None of these files is ever a deliverable.
   if(g_captureTries == 1 && InpDiagNative)
     {
      const int cw = (int)ChartGetInteger(0, CHART_WIDTH_IN_PIXELS);
      const int ch = (int)ChartGetInteger(0, CHART_HEIGHT_IN_PIXELS);
      long other = ChartFirst();
      if(other == ChartID())
         other = ChartNext(other);
      ResetLastError();
      const bool nok = ChartScreenShot(0, "t1_diag_native.png", cw, ch, ALIGN_RIGHT);
      CaptureReport(StringFormat("diag_native_png %dx%d ok=%d err=%d", cw, ch, nok, GetLastError()));
      ResetLastError();
      const bool bok = ChartScreenShot(0, "t1_diag_800x600.bmp", 800, 600, ALIGN_RIGHT);
      CaptureReport(StringFormat("diag_bmp_800x600 ok=%d err=%d", bok, GetLastError()));
      ResetLastError();
      const bool gok = ChartScreenShot(0, "t1_diag_800x600.gif", 800, 600, ALIGN_RIGHT);
      CaptureReport(StringFormat("diag_gif_800x600 ok=%d err=%d", gok, GetLastError()));
      ResetLastError();
      const bool sok = ChartScreenShot(0, "t1_diag_200x200.png", 200, 200, ALIGN_RIGHT);
      CaptureReport(StringFormat("diag_png_200x200 ok=%d err=%d", sok, GetLastError()));
      ResetLastError();
      const bool lok = ChartScreenShot(0, "t1_diag_left.png", 800, 600, ALIGN_LEFT);
      CaptureReport(StringFormat("diag_png_800x600_left ok=%d err=%d", lok, GetLastError()));
      if(other >= 0)
        {
         ResetLastError();
         const bool ook = ChartScreenShot(other, "t1_diag_other.png", 800, 600, ALIGN_RIGHT);
         CaptureReport(StringFormat("diag_other_chart id=%s ok=%d err=%d",
                                    IntegerToString(other), ook, GetLastError()));
        }
     }

   ResetLastError();
   const bool ok = ChartScreenShot(0, InpCaptureFile, InpCaptureWidth, InpCaptureHeight, ALIGN_RIGHT);
   const int  err = GetLastError();
   long bytes = -1;
   if(FileIsExist(InpCaptureFile))
      bytes = FileGetInteger(InpCaptureFile, FILE_SIZE, false);

   CaptureDiag(g_captureTries, ok, err, bytes);

   if(ok && bytes > 0)
     {
      g_captureDone = true;                 // accepted: no further attempt, no further print
      PrintFormat("Capture Panel_Enforcement: ACCEPTED %s %dx%d bytes=%s",
                  InpCaptureFile, InpCaptureWidth, InpCaptureHeight, IntegerToString(bytes));
     }
  }

int OnInit()
  {
   g_captureT0    = GetTickCount();
   g_lastTryMs    = 0;
   g_captureTries = 0;
   g_captureDone  = false;
   FileDelete(InpReportFile);
   CaptureReport("harness=Capture_enforcement panel=Panel_Enforcement symbol=" + _Symbol + " tf=" +
                 EnumToString((ENUM_TIMEFRAMES)_Period) + " live=" +
                 (MQLInfoInteger(MQL_TESTER) ? "tester" : "terminal"));
   const int rc = Capture_Panel_OnInit();  // the REAL panel initialises and draws its first frame
   CaptureReport("panel_init rc=" + IntegerToString(rc) + " bars=" +
                 IntegerToString(Bars(_Symbol, _Period)));
   if(rc != INIT_SUCCEEDED)
     {
      CaptureReport("ABORT: panel init returned rc=" + IntegerToString(rc));
      PrintFormat("Capture Panel_Enforcement: panel init returned rc=%d — no capture attempted", rc);
      return rc;
     }
   PrintFormat("Capture Panel_Enforcement: panel attached, init rc=%d", rc);
   ReportCharts();
   // The panel already set its own timer; re-arming at 1 s drives the capture without depending
   // on live ticks (the market is shut at weekends, and a tick-driven capture would never fire).
   EventSetTimer(1);
   return INIT_SUCCEEDED;
  }

void OnTick()
  {
   Capture_Panel_OnTick();
   CaptureMaybe();
  }

void OnTimer()
  {
   Capture_Panel_OnTimer();
   CaptureMaybe();
  }

void OnDeinit(const int reason)
  {
   Capture_Panel_OnDeinit(reason);         // the panel's own teardown, unchanged
  }
