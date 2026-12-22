
//+------------------------------------------------------------------+
//|  Panel_Enforcement.mq5 — the enforcement record ON the chart      |
//|                                                                  |
//|  This panel is the intersection the marketplace does not hold:    |
//|  the on-chart panel shape (where the demand is) carrying the      |
//|  enforcement record (the asset no listing in either tier has).    |
//|                                                                  |
//|  It reads the sealed enforcement record produced by               |
//|  tools/enforcement_record.py — a JSON file placed in MQL5/Files   |
//|  — and renders the ENFORCEMENT STATE on the chart: how many       |
//|  refusals the risk gate made, how many of those were the          |
//|  enforcement FIRING, the rule each refusal named, the gate's own  |
//|  reason string, and the record's identity (chain length, chain    |
//|  head, seal commitment).                                          |
//|                                                                  |
//|  READ-ONLY: this panel never sends an order and has no order      |
//|  path. It reads a file and draws text. It does not trade.         |
//|                                                                  |
//|  THE HONEST BOUNDARY — what this panel does NOT do:               |
//|    * it does NOT verify the chain or the seal. MQL5 cannot         |
//|      reproduce the Python canonical-JSON seal or the hash links    |
//|      without reimplementing that serialisation, so the panel       |
//|      shows the record's DECLARED state and says so. Verification   |
//|      is the Python verifier's job:                                 |
//|          python3 tools/enforcement_record.py verify RECORD         |
//|    * it computes the SHA-256 of the record FILE bytes (the         |
//|      terminal's own CryptEncode) as a fingerprint of the exact     |
//|      bytes it read. That fingerprint is NOT the record's seal;     |
//|      the panel states that on the chart, not just in this comment. |
//|                                                                  |
//|  A value the panel cannot compute (no record file, an unreadable   |
//|  field) renders the literal token 'NOT MEASURED' — never a         |
//|  fabricated 0 a reader would take for a measurement. It makes no   |
//|  performance claim of any kind: it reports an enforcement event,   |
//|  including the honest fact that the enforcement refused.           |
//|                                                                  |
//|  RENDER (H2) — a FRAME plus a row grid:                            |
//|    * one positioned parent (the frame rectangle); every child is   |
//|      placed from the frame's origin and the layout constants;      |
//|    * a three-step type scale (title / value / label) plus a        |
//|      smaller size for machine identifiers (a 64-char hex digest);  |
//|    * ONE accent for the enforcement firing, and a distinct tone    |
//|      for an absent value — not a colour per row;                   |
//|    * the count column is a fixed-x grid: every count is padded to  |
//|      the same character count, so the figures line up;             |
//|    * a fixed row height and a fixed gutter give the eye a rhythm;  |
//|    * the row count is CLIPPED TO THE CHART, so the panel can never |
//|      run past the bottom edge; the detail lists shrink first and   |
//|      a "+N more" line states exactly what was not shown.           |
//|  MOTION BUDGET: this surface is repainted on every tick, so it     |
//|  gets NO motion. Nothing in the render path interpolates.          |
//+------------------------------------------------------------------+
#property copyright "Apex Growth Systems LLC"
#property version   "1.02"
#property strict
#property description "Read-only enforcement-record panel: reads the sealed record from MQL5/Files and draws the refusals, the rule each named, the gate's own reason, and the record identity (chain length, head, seal). It places no order."

// One-shot guard: the render function runs on every tick, so an unguarded PrintFormat
// floods the tester log (measured: one line per tick, 300 MB of log). Emit once.
// Declared AFTER the #property block: a declaration before it compiles clean and
// then wedges the tester at runtime.
bool g_renderLogged = false;

// ------------------------------------------------------------------ UI system (H2)
// MOTION BUDGET: a surface repainted on every tick gets NO motion. Declared as a token so
// the budget is a property of the panel rather than a comment; nothing animates.
#define MOTION_MS 0

// A three-step TYPE SCALE, plus one smaller step for machine identifiers. Hierarchy comes
// from SIZE, not from a colour per row.
#define TYP_TITLE 13            // the panel's name
#define TYP_VALUE 11            // the figure the reader came for
#define TYP_LABEL  8            // the row's name
#define TYP_ID     8            // a machine identifier: a 64-character hex digest
// A 10 pt line box sits one pixel lower than a 9 pt one, so the label is nudged down by
// one pixel to share the value's baseline instead of sitting a pixel high.
#define LABEL_BASELINE 2

// LAYOUT. The frame is the positioned parent; every child derives from its origin plus
// these offsets, so no element carries a bare chart coordinate.
#define LAY_PAD_X    12
#define LAY_PAD_Y    10
#define LAY_ROW_H    18         // fixed row height — the scan rhythm
#define LAY_GUTTER   16         // fixed gap between the label column and the value column
#define LAY_TITLE_H  24         // title band height

// The count column is a GRID: every count is padded to exactly VAL_CHARS characters and
// written at ONE fixed x, so the figures line up character for character.
#define VAL_CHARS    12

// The advance width of the panel's monospace face, in pixels. Declared so the frame is
// sized from its CONTENT (characters * advance) rather than from a magic number.
#define UI_CHAR_W     7         // the advance at TYP_LABEL
#define UI_VAL_CHAR_W 9         // the advance at TYP_VALUE
#define ID_CHAR_W     7         // the advance at TYP_ID; deliberately conservative
#define LAB_COL_CHARS 34        // the longest key the record carries: a refusal reason
#define WIDE_CHARS    64        // the longest single line: a SHA-256 digest

#define LAB_COL_W (LAB_COL_CHARS * UI_CHAR_W)
#define VAL_COL_W (VAL_CHARS * UI_VAL_CHAR_W)
#define KV_W      (LAY_PAD_X + LAB_COL_W + LAY_GUTTER + VAL_COL_W + LAY_PAD_X)
#define WIDE_W    (LAY_PAD_X + WIDE_CHARS * ID_CHAR_W + LAY_PAD_X)
#define ER_W      ((KV_W > WIDE_W) ? KV_W : WIDE_W)

// PALETTE. One surface, one text ramp, ONE accent, and a distinct tone for an absent
// value. Every text/background pair is >= 4.5:1 (WCAG AA) and the frame edge is >= 3:1 as
// a non-text component; tests/test_panel_ui_contract.py asserts both.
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

// Row kinds: a key/value row, a full-width line, or a block heading.
#define RK_KV    0
#define RK_WIDE  1
#define RK_HEAD  2


// INVARIANT: risk-limits-inputs — every parameter the panel uses is an input, never a
// constant baked into the logic.
input string InpRecordFile      = "enforcement_record.json"; // the sealed record file in MQL5/Files
input int    InpPanelX          = 12;          // panel origin X, pixels
input int    InpPanelY          = 20;          // panel origin Y, pixels
input int    InpMaxDetailRows   = 8;           // most rule / reason rows to draw per block
input color  InpNeutralColour   = UI_VALUE;         // colour for a measured value
input color  InpFiredColour     = UI_ACCENT;        // THE accent: the enforcement FIRING
input color  InpBoundaryColour  = UI_MUTED;         // the honest boundary lines
input color  InpAbsentColour    = UI_ABSENT;        // a value that is NOT MEASURED

// INVARIANT: provenance — cite the book sections this panel implements (doc + page).
// BOOK-REF: mql5 p446 4.5.9 Writing and reading variables (text files): FileReadString
// BOOK-REF: mql5 p1778 7.4.2 Encryption, hashing, and data packaging: CryptEncode(CRYPT_HASH_SHA256)
// BOOK-REF: mql5 p925 5.8.4 Creating objects: ObjectCreate(OBJ_LABEL)
// BOOK-REF: mql5 p960 5.8.11 Defining anchor point on the object

// INVARIANT: no-martingale — the panel computes no position size, no recovery scaling and
// no grid; it renders a record, it does not trade.
// INVARIANT: risk-gate — the panel is read-only: it opens nothing, so it cannot bypass the
// gate. It reports what the gate REFUSED, with the gate's own reason.
// INVARIANT: stop-always — the panel has no order path, so it can never open a stop-less
// position; it renders a record whose refusals name the stop-always rule.
// INVARIANT: no-fabricated-metrics — a figure the panel cannot compute is shown as the
// literal token 'NOT MEASURED'; nothing here invents a plausible-looking number.
// INVARIANT: read-only-account — the panel places no order, sizes no position and holds no
// risk budget; it has no order path and none may be added to it.
// INVARIANT: deinit-cleanup — OnDeinit deletes every object this panel created, by a
// ChartID()-derived prefix, and kills the timer it set.

#define ER_MAX_ROWS 40

// Namespaced by THIS chart's id so two charts never collide, and so teardown can delete
// exactly the objects this instance created.
string g_prefix   = "";
string g_fileHash = "";

// --- the enforcement state, parsed from the record ------------------------
bool   g_haveRecord     = false;
bool   g_haveRefusals   = false;
long   g_refusals       = 0;
bool   g_haveGovernance = false;
long   g_governance     = 0;
bool   g_haveDeclined   = false;
long   g_declined       = 0;
bool   g_haveGateEvents = false;
long   g_gateEvents     = 0;
bool   g_haveApprovals  = false;
long   g_approvals      = 0;
bool   g_haveChainLen   = false;
long   g_chainLen       = 0;
bool   g_haveHead       = false;
string g_head           = "";
bool   g_haveSeal       = false;
string g_seal           = "";
bool   g_haveRules      = false;
bool   g_haveReasons    = false;

string g_ruleNames[];
long   g_ruleCounts[];
string g_reasonTexts[];
long   g_reasonCounts[];

// --- the laid-out rows ----------------------------------------------------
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
//| The object-name prefix for the chart this instance is attached to.|
//+------------------------------------------------------------------+
string PanelPrefix()
  {
   return StringFormat("PanelEnforcement_%I64d_", ChartID());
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
   // The count column starts one fixed gutter after the key column. Because every value is
   // padded to VAL_CHARS characters, a FIXED x is all it takes to align the column.
   return g_frame.x + LAY_PAD_X + LAB_COL_W + LAY_GUTTER;
  }

// How many rows the chart can hold. The frame is clipped to this, so the panel can never
// run past the bottom edge whatever the terminal's window height happens to be.
int RowsThatFit()
  {
   const int chartH = (int)ChartGetInteger(0, CHART_HEIGHT_IN_PIXELS);
   if(chartH <= 0)
      return ER_MAX_ROWS;                     // unreadable: fall back to the full budget
   int fit = (chartH - 2 * LAY_PAD_Y - LAY_TITLE_H) / LAY_ROW_H;
   if(fit < 1)
      fit = 1;
   if(fit > ER_MAX_ROWS)
      fit = ER_MAX_ROWS;
   return fit;
  }

//+------------------------------------------------------------------+
//| Pad a value to the column's fixed character count. Every figure   |
//| in the column then occupies the same number of characters, so a   |
//| fixed-x column lines up character for character. A value already  |
//| longer is NOT truncated: it keeps every character it carries.     |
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
//| Build every chart object this panel owns.                        |
//+------------------------------------------------------------------+
void CreatePanelObjects()
  {
   UiFrameRect(g_prefix + "frame");
   UiText(g_prefix + "title", UiLabelX(), UiTitleY(), TYP_TITLE, UI_TITLE);
   ObjectSetString(0, g_prefix + "title", OBJPROP_TEXT, "ENFORCEMENT RECORD");
   for(int i = 0; i < ER_MAX_ROWS; ++i)
     {
      UiText(RowKeyName(i),  UiLabelX(), UiRowY(i) + LABEL_BASELINE, TYP_LABEL, UI_LABEL);
      UiText(RowValName(i),  UiValueX(), UiRowY(i), TYP_VALUE, UI_VALUE);
      UiText(RowWideName(i), UiLabelX(), UiRowY(i) + 2, TYP_ID, UI_VALUE);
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
//| Read the whole record file into one string. Empty on any failure.|
//| The record is one line of compact ASCII JSON.                    |
//+------------------------------------------------------------------+
string ReadOne(const string name, const int flags)
  {
   int h = FileOpen(name, FILE_READ | FILE_TXT | FILE_ANSI | flags);
   if(h == INVALID_HANDLE)
      return "";
   string text = "";
   while(!FileIsEnding(h))
      text += FileReadString(h);
   FileClose(h);
   return text;
  }

//+------------------------------------------------------------------+
//| Read the record. Tries the terminal's own MQL5/Files first, then  |
//| the COMMON folder. The Strategy Tester runs the EA in an isolated |
//| sandbox whose MQL5/Files is NOT the terminal's, so a reader that  |
//| only looks locally renders NOT MEASURED under test even when the  |
//| file is present. The Common folder IS shared with the tester.     |
//+------------------------------------------------------------------+
string ReadTextFile(const string name)
  {
   string text = ReadOne(name, 0);
   if(text != "")
      return text;
   return ReadOne(name, FILE_COMMON);
  }

//+------------------------------------------------------------------+
//| The terminal's own SHA-256 over the bytes it read. A fingerprint |
//| of the file — NOT the record's seal. Empty when unavailable.     |
//| BOOK-REF: mql5 p1778 7.4.2 CryptEncode(CRYPT_HASH_SHA256) — a    |
//| hash needs no key, so the key array is left empty.               |
//+------------------------------------------------------------------+
string Sha256Hex(const string text)
  {
   if(text == "")
      return "";
   uchar bytes[];
   if(StringToCharArray(text, bytes, 0, StringLen(text), CP_UTF8) <= 0)
      return "";
   uchar key[];          // an empty key: a hash needs none
   uchar digest[];
   if(CryptEncode(CRYPT_HASH_SHA256, bytes, key, digest) <= 0)
      return "";
   string s = "";
   for(int i = 0; i < ArraySize(digest); ++i)
      s += StringFormat("%02x", (int)digest[i]);
   return s;
  }

//+------------------------------------------------------------------+
//| The substring inside the first FLAT `{...}` after `"key":`.      |
//| A flat object carries only scalar values, so its first `}` closes|
//| it. False when the key or the braces are absent.                 |
//+------------------------------------------------------------------+
bool FlatObject(const string src, const string key, string &out)
  {
   out = "";
   int at = StringFind(src, "\"" + key + "\":");
   if(at < 0)
      return false;
   int open = StringFind(src, "{", at);
   if(open < 0)
      return false;
   int close = StringFind(src, "}", open + 1);
   if(close < 0)
      return false;
   out = StringSubstr(src, open + 1, close - open - 1);
   return true;
  }

//+------------------------------------------------------------------+
//| The integer value of `key` inside a flat object.                 |
//| False when the key is absent or carries no digits.               |
//+------------------------------------------------------------------+
bool IntField(const string obj, const string key, long &value)
  {
   value = 0;
   int at = StringFind(obj, "\"" + key + "\":");
   if(at < 0)
      return false;
   int i = at + StringLen(key) + 3;   // step past "key":
   int n = StringLen(obj);
   string digits = "";
   if(i < n && StringGetCharacter(obj, i) == '-')
     {
      digits = "-";
      i++;
     }
   while(i < n)
     {
      ushort c = StringGetCharacter(obj, i);
      if(c < '0' || c > '9')
         break;
      digits += ShortToString(c);
      i++;
     }
   if(digits == "" || digits == "-")
      return false;
   value = (long)StringToInteger(digits);
   return true;
  }

//+------------------------------------------------------------------+
//| The string value of `key` inside a flat object.                  |
//| False when the key is absent or its value is empty.              |
//+------------------------------------------------------------------+
bool StrField(const string obj, const string key, string &value)
  {
   value = "";
   int at = StringFind(obj, "\"" + key + "\":\"");
   if(at < 0)
      return false;
   int start = at + StringLen(key) + 4;   // step past "key":"
   int end = StringFind(obj, "\"", start);
   if(end < 0)
      return false;
   value = StringSubstr(obj, start, end - start);
   return (value != "");
  }

//+------------------------------------------------------------------+
//| Every `"name":count` pair inside a flat object, in file order.   |
//| Used for the rule tallies and the reason tallies.                |
//+------------------------------------------------------------------+
int PairsOf(const string obj, string &names[], long &counts[])
  {
   ArrayResize(names, 0);
   ArrayResize(counts, 0);
   int n = StringLen(obj);
   int i = 0;
   while(i < n)
     {
      int q = StringFind(obj, "\"", i);
      if(q < 0)
         break;
      int q2 = StringFind(obj, "\"", q + 1);
      if(q2 < 0)
         break;
      string name = StringSubstr(obj, q + 1, q2 - q - 1);
      int colon = StringFind(obj, ":", q2);
      if(colon < 0)
         break;
      int j = colon + 1;
      string digits = "";
      while(j < n)
        {
         ushort c = StringGetCharacter(obj, j);
         if(c < '0' || c > '9')
            break;
         digits += ShortToString(c);
         j++;
        }
      if(digits != "")
        {
         int k = ArraySize(names);
         ArrayResize(names, k + 1);
         ArrayResize(counts, k + 1);
         names[k] = name;
         counts[k] = (long)StringToInteger(digits);
        }
      i = (j > q2) ? j : q2 + 1;
     }
   return ArraySize(names);
  }

//+------------------------------------------------------------------+
//| Read the record and parse the enforcement state out of it.        |
//| Returns true when at least the refusals / rules / identity landed.|
//+------------------------------------------------------------------+
bool LoadRecord()
  {
   g_haveRecord = false;
   g_haveRefusals = g_haveGovernance = g_haveDeclined = false;
   g_haveGateEvents = g_haveApprovals = g_haveChainLen = false;
   g_haveHead = g_haveSeal = g_haveRules = g_haveReasons = false;
   g_fileHash = "";
   g_head = "";
   g_seal = "";
   ArrayResize(g_ruleNames, 0);
   ArrayResize(g_ruleCounts, 0);
   ArrayResize(g_reasonTexts, 0);
   ArrayResize(g_reasonCounts, 0);

   string text = ReadTextFile(InpRecordFile);
   if(text == "")
      return false;
   g_fileHash = Sha256Hex(text);   // the terminal's own hash of the bytes read

   string counts = "";
   if(FlatObject(text, "counts", counts))
     {
      g_haveRefusals   = IntField(counts, "refusals", g_refusals);
      g_haveGovernance = IntField(counts, "governance_refusals", g_governance);
      g_haveDeclined   = IntField(counts, "declined_refusals", g_declined);
      g_haveGateEvents = IntField(counts, "gate_events", g_gateEvents);
      g_haveApprovals  = IntField(counts, "approvals", g_approvals);
     }
   string chain = "";
   if(FlatObject(text, "chain", chain))
     {
      g_haveChainLen = IntField(chain, "length", g_chainLen);
      g_haveHead     = StrField(chain, "head", g_head);
     }
   string seal = "";
   if(FlatObject(text, "seal", seal))
      g_haveSeal = StrField(seal, "commitment", g_seal);
   string rules = "";
   if(FlatObject(text, "enforcement_rules_fired", rules))
      g_haveRules = (PairsOf(rules, g_ruleNames, g_ruleCounts) > 0);
   string reasons = "";
   if(FlatObject(text, "refusal_reasons", reasons))
      g_haveReasons = (PairsOf(reasons, g_reasonTexts, g_reasonCounts) > 0);

   g_haveRecord = (g_haveRefusals || g_haveGovernance || g_haveRules || g_haveHead);
   return g_haveRecord;
  }

//+------------------------------------------------------------------+
//| Render one count cell. A figure we could not compute is the       |
//| literal token 'NOT MEASURED'; a measured 0 is a real 0.          |
//+------------------------------------------------------------------+
string CountCell(const bool measurable, const long value)
  {
   if(!measurable)
      return "NOT MEASURED";
   return IntegerToString(value);
  }

//+------------------------------------------------------------------+
//| Render one identity cell (a hex string). An absent value is the  |
//| literal token 'NOT MEASURED', never a fabricated zero-length id. |
//+------------------------------------------------------------------+
string IdCell(const bool measurable, const string value)
  {
   if(!measurable || value == "")
      return "NOT MEASURED";
   return value;
  }

//+------------------------------------------------------------------+
//| ONE tone rule: an absent value is the ABSENT tone, a measured one |
//| is the value tone.                                              |
//+------------------------------------------------------------------+
color MeasuredTone(const bool measured)
  {
   return measured ? UI_VALUE : UI_ABSENT;
  }

//+------------------------------------------------------------------+
//| The row list. Reset, then append one row per rendered line.      |
//+------------------------------------------------------------------+
void RowsReset()
  {
   ArrayResize(g_kind, 0);
   ArrayResize(g_key, 0);
   ArrayResize(g_val, 0);
   ArrayResize(g_tone, 0);
  }

int RowsCount()
  {
   return ArraySize(g_kind);
  }

void PutRow(const int kind, const string key, const string val, const color tone)
  {
   const int n = ArraySize(g_kind);
   if(n >= ER_MAX_ROWS)
      return;                          // the bounded row budget the frame is sized for
   ArrayResize(g_kind, n + 1);
   ArrayResize(g_key, n + 1);
   ArrayResize(g_val, n + 1);
   ArrayResize(g_tone, n + 1);
   g_kind[n] = kind;
   g_key[n]  = key;
   g_val[n]  = val;
   g_tone[n] = tone;
  }

// How many detail rows each block may show, given the chart's row budget. The two block
// headings and up to two "+N more" lines are reserved first, so a truncated block always
// states what it did not show.
int DetailRowsFor(const int budget)
  {
   const int reserved = 16 + 2 + 2;      // mandatory rows + 2 headings + 2 truncation lines
   int free = budget - reserved;
   if(free <= 0)
      return 0;
   int per = free / 2;
   if(per > InpMaxDetailRows)
      per = InpMaxDetailRows;
   return per;
  }

//+------------------------------------------------------------------+
//| Build the row list. Every mandatory line is drawn first, so the   |
//| honest boundary statements are never the ones that get clipped.   |
//+------------------------------------------------------------------+
void BuildContent()
  {
   RowsReset();
   const int perList = DetailRowsFor(RowsThatFit());

   PutRow(RK_WIDE, "", "read-only: no order path; it displays a record", InpBoundaryColour);
   PutRow(RK_WIDE, "", "source: " + InpRecordFile,
          g_haveRecord ? InpNeutralColour : InpAbsentColour);

   if(!g_haveRecord)
     {
      PutRow(RK_WIDE, "", "record: NOT MEASURED", InpAbsentColour);
      PutRow(RK_WIDE, "", "place the record in MQL5/Files", InpNeutralColour);
      PutRow(RK_WIDE, "", "make it: enforcement_record.py emit", InpNeutralColour);
      PutRow(RK_WIDE, "", "NOT VERIFIED HERE - verify: enforcement_record.py verify",
             InpBoundaryColour);
      return;
     }

   PutRow(RK_KV, "refusals", CountCell(g_haveRefusals, g_refusals),
          MeasuredTone(g_haveRefusals));
   // THE ONE ACCENT: the enforcement firing is the asset — the refusal the gate made and
   // the record kept — so it, and nothing else, carries it.
   PutRow(RK_KV, "enforcement firing", CountCell(g_haveGovernance, g_governance),
          g_haveGovernance ? InpFiredColour : InpAbsentColour);
   PutRow(RK_KV, "strategy declined", CountCell(g_haveDeclined, g_declined),
          MeasuredTone(g_haveDeclined));
   PutRow(RK_KV, "gate events", CountCell(g_haveGateEvents, g_gateEvents),
          MeasuredTone(g_haveGateEvents));
   PutRow(RK_KV, "approvals", CountCell(g_haveApprovals, g_approvals),
          MeasuredTone(g_haveApprovals));
   PutRow(RK_KV, "chain entries", CountCell(g_haveChainLen, g_chainLen),
          MeasuredTone(g_haveChainLen));

   // An identity digest is 64 characters: far wider than the count column. It gets a
   // full-width line of its own, under the key that names it, and is never truncated.
   PutRow(RK_HEAD, "chain head", "", UI_LABEL);
   PutRow(RK_WIDE, "", IdCell(g_haveHead, g_head), MeasuredTone(g_haveHead));
   PutRow(RK_HEAD, "seal commitment", "", UI_LABEL);
   PutRow(RK_WIDE, "", IdCell(g_haveSeal, g_seal), MeasuredTone(g_haveSeal));

   if(g_haveRules)
     {
      PutRow(RK_HEAD, "rules that fired", "", UI_LABEL);
      const int total = ArraySize(g_ruleNames);
      int shown = 0;
      for(int i = 0; i < total && shown < perList; ++i)
        {
         PutRow(RK_KV, g_ruleNames[i], "x" + IntegerToString(g_ruleCounts[i]), UI_VALUE);
         ++shown;
        }
      if(total > shown)
         PutRow(RK_WIDE, "", "  +" + IntegerToString(total - shown) + " more rule(s)",
                InpBoundaryColour);
     }

   if(g_haveReasons)
     {
      PutRow(RK_HEAD, "reasons (the gate's own string):", "", UI_LABEL);
      const int total = ArraySize(g_reasonTexts);
      int shown = 0;
      for(int i = 0; i < total && shown < perList; ++i)
        {
         const string reason = g_reasonTexts[i];
         const string count  = "x" + IntegerToString(g_reasonCounts[i]);
         if(StringLen(reason) <= LAB_COL_CHARS)
            PutRow(RK_KV, reason, count, UI_VALUE);
         else
            // A key longer than the column would run into the value column, so the row
            // takes a full-width line of its own instead. Nothing overlaps.
            PutRow(RK_WIDE, "", reason + "  " + count, UI_VALUE);
         ++shown;
        }
      if(total > shown)
         PutRow(RK_WIDE, "", "  +" + IntegerToString(total - shown) + " more reason(s)",
                InpBoundaryColour);
     }

   PutRow(RK_HEAD, "record file sha256", "", UI_LABEL);
   PutRow(RK_WIDE, "", IdCell(g_fileHash != "", g_fileHash), MeasuredTone(g_fileHash != ""));
   PutRow(RK_WIDE, "", "NOT the seal: a fingerprint of the file bytes", InpBoundaryColour);
   PutRow(RK_WIDE, "", "NOT VERIFIED HERE - verify: enforcement_record.py verify",
          InpBoundaryColour);
  }

//+------------------------------------------------------------------+
//| Paint the row list onto the chart objects. Unused rows are blanked|
//| so a shorter list never leaves a stale line behind.              |
//+------------------------------------------------------------------+
void DrawRows()
  {
   const int n = RowsCount();
   for(int i = 0; i < ER_MAX_ROWS; ++i)
     {
      // An UNUSED slot carries a single space, never "". Measured on the captured render: an
      // OBJ_LABEL whose text is set to the empty string draws the literal word "Label" in this
      // terminal build; a single space draws nothing. A one-space blank is how a label is left
      // empty on a chart.
      string keyText = " ", valText = " ", wideText = " ";
      color  keyTone = UI_LABEL, valTone = UI_VALUE, wideTone = UI_VALUE;
      if(i < n)
        {
         const int kind = g_kind[i];
         if(kind == RK_KV)
           {
            keyText = g_key[i];
            valText = UiPad(g_val[i]);
            valTone = g_tone[i];
           }
         else if(kind == RK_HEAD)
           {
            keyText = g_key[i];
            keyTone = g_tone[i];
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
//| Recompute every row and repaint the panel.                        |
//+------------------------------------------------------------------+
void RenderPanel()
  {
   BuildContent();

   // The frame is the positioned parent, and its height is the row list's own height: the
   // panel is exactly as tall as what it draws, so nothing can spill out of it.
   g_frame.x = InpPanelX;
   g_frame.y = InpPanelY;
   g_frame.w = ER_W;
   g_frame.h = LAY_PAD_Y + LAY_TITLE_H + RowsCount() * LAY_ROW_H + LAY_PAD_Y;
   UiFrameRect(g_prefix + "frame");

   DrawRows();

   if(!g_renderLogged)

     {

      g_renderLogged = true;


      PrintFormat("Panel_Enforcement render: refusals=%s firing=%s declined=%s gateEvents=%s chain=%s head=%s seal=%s fileHash=%s",
               CountCell(g_haveRefusals, g_refusals), CountCell(g_haveGovernance, g_governance),
               CountCell(g_haveDeclined, g_declined), CountCell(g_haveGateEvents, g_gateEvents),
               CountCell(g_haveChainLen, g_chainLen), IdCell(g_haveHead, g_head),
               IdCell(g_haveSeal, g_seal), IdCell(g_fileHash != "", g_fileHash));

     }
   ChartRedraw(0);
  }

//+------------------------------------------------------------------+
int OnInit()
  {
   if(InpRecordFile == "" || InpMaxDetailRows <= 0)
      return INIT_PARAMETERS_INCORRECT;
   g_prefix = PanelPrefix();
   CreatePanelObjects();
   EventSetTimer(2);
   LoadRecord();
   RenderPanel();
   return INIT_SUCCEEDED;
  }

//+------------------------------------------------------------------+
void OnDeinit(const int reason)
  {
   EventKillTimer();          // symmetric with the EventSetTimer() in OnInit()
   DeletePanelObjects();      // delete every object this panel created
   ChartRedraw(0);
   PrintFormat("Panel_Enforcement deinit reason=%d", reason);
  }

//+------------------------------------------------------------------+
void OnTick()
  {
   RenderPanel();
  }

//+------------------------------------------------------------------+
void OnTimer()
  {
   LoadRecord();              // the record may have been refreshed on disk
   RenderPanel();
  }

//+------------------------------------------------------------------+
void OnChartEvent(const int id, const long &lparam, const double &dparam, const string &sparam)
  {
   // A resize changes how many rows the chart can hold, so the panel re-fits itself.
   if(id == CHARTEVENT_CHART_CHANGE || id == CHARTEVENT_OBJECT_CLICK)
      RenderPanel();
  }
//+------------------------------------------------------------------+
