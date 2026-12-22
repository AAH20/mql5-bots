//+------------------------------------------------------------------+
//|  DOM_Recorder.mq5 — L6 Depth-of-Market capture artifact           |
//|                                                                  |
//|  WHAT THIS IS                                                    |
//|  A recorder, not a strategy. It subscribes to Depth of Market    |
//|  (DOM) events for one symbol, reads the live book on every       |
//|  OnBookEvent, and appends ONE snapshot record per event to a     |
//|  newline-delimited JSON file (JSON Lines, .jsonl) that an        |
//|  offline replayer reads back with mql5bots.dom.recorder          |
//|  .read_snapshots() and feeds to the Python DOM model             |
//|  (src/mql5bots/dom/book_model.py) via the replayer               |
//|  (src/mql5bots/dom/replay.py).                                   |
//|                                                                  |
//|  WHY A RECORDER IS THE ONLY ROUTE TO TESTING AN ORDER-BOOK       |
//|  STRATEGY — stated plainly: Depth of Market is broadcast online  |
//|  only and is NOT available in the Strategy Tester, and a broker  |
//|  keeps no DOM archive on the server. A strategy that reads the   |
//|  book therefore cannot be backtested at all: inside the tester   |
//|  the book arrives EMPTY, and an empty book read as "no           |
//|  imbalance" is a fabricated measurement — the exact defect this  |
//|  fleet refuses. This recorder is the ONLY route to testing an    |
//|  order-book strategy: capture the book ONLINE, then replay the   |
//|  recorded file OFFLINE against the strategy.                     |
//+------------------------------------------------------------------+
#property copyright "Ahmed Hassan"
#property version   "1.00"
#property strict
#property description "Records Depth of Market snapshots to a replayable JSON Lines file."
#property copyright "Apex Growth Systems LLC"
#property link      "https://a2zsoc.com"

// INVARIANT: provenance — cite the book section this artifact implements (doc + page).
// BOOK-REF: MQL5 Programming for Traders 6.2.1 p1136
// Verbatim: "the Depth of Market is only broadcast online and is not available in the
// tester. A broker does not have an archive of Depth of Market data on the server. To
// emulate the behavior of the order book in the tester, you should collect the Depth of
// Market history online and then read it from the MQL program running in the tester."
//
// PLAINLY: Depth of Market is unavailable in the Strategy Tester, so this recorder is
// the ONLY route to testing an order-book strategy. Record online, replay offline.

// INVARIANT: risk-limits-inputs — every tunable cap is an input, never a constant.
input string InpSymbol    = "";                  // symbol to record ("" = chart symbol)
input string InpFileName  = "dom_recorder.jsonl";// output file under MQL5/Files
input int    InpMaxLevels = 20;                  // max book levels recorded per side
input ulong  InpMagic     = 20261013;            // provenance tag for the capture

// INVARIANT: no-martingale — no orders and no sizing here, so there is no recovery, grid or averaging-down path to ban.
//
// OUTPUT FORMAT — newline-delimited JSON, EXACTLY the shape of
// mql5bots.dom.recorder.DomSnapshot.to_dict(), one object per OnBookEvent:
//   {"timestamp_ms":<int ms>,"symbol":"<sym>","bids":[[price,vol],...],"asks":[[price,vol],...]}
// bids/asks are (price, volume) pairs, best price first. NO header line: read_snapshots()
// treats every line as a snapshot and raises on any line that is not a JSON object.

string g_symbol     = "";                        // symbol actually subscribed
int    g_fileHandle = INVALID_HANDLE;            // open capture file, or INVALID_HANDLE
long   g_seq        = 0;                         // snapshot counter (one per event)
bool   g_subscribed = false;                     // did MarketBookAdd succeed?

// INVARIANT: risk-gate — no order path exists here, so nothing can bypass a gate; the
// artifact only observes the book. The marker is kept so the fleet contract is uniform.
//
// INVARIANT: stop-always — this artifact sends no order, so there is no entry to attach a
// stop to; the invariant holds vacuously and is kept for a uniform fleet contract.

// Format one side of the book as JSON [[price,volume],...], best price first.
// `wantBid` selects the buy side; the caller passes the cap so no constant leaks in.
string FormatLevels(const MqlBookInfo &book[], const int total,
                    const bool wantBid, const int maxLevels)
  {
   string out = "[";
   int count = 0;
   for(int i = 0; i < total; ++i)                // bounded by the snapshot size
     {
      bool isBid = (book[i].type == BOOK_TYPE_BUY || book[i].type == BOOK_TYPE_BUY_MARKET);
      if(isBid != wantBid)
         continue;
      if(count >= maxLevels)
         break;                                  // cap reached: stop reading this side
      double vol = (book[i].volume_real > 0.0) ? book[i].volume_real : (double)book[i].volume;
      if(count > 0)
         out += ",";
      out += StringFormat("[%.5f,%.2f]", book[i].price, vol);
      count++;
     }
   out += "]";
   return out;
  }

// Read the current book and append one JSON-line record. Returns without writing when the
// book cannot be read or is empty, so an absent book is never recorded as a real snapshot.
void RecordSnapshot()
  {
   MqlBookInfo book[];
   if(!MarketBookGet(g_symbol, book))
      return;                                    // no book for this symbol: record nothing
   int total = ArraySize(book);
   if(total <= 0)
      return;                                    // empty book: NOT a measured snapshot
   g_seq++;
   long stampMs = (long)TimeCurrent() * 1000 + (long)(GetTickCount64() % 1000);
   string line = StringFormat("{\"timestamp_ms\":%I64d,\"symbol\":\"%s\",\"bids\":%s,\"asks\":%s}",
                              stampMs, g_symbol,
                              FormatLevels(book, total, true,  InpMaxLevels),
                              FormatLevels(book, total, false, InpMaxLevels));
   FileWrite(g_fileHandle, line);
   FileFlush(g_fileHandle);                      // persist now: one record per event
  }

// DOM event handler: the terminal calls this when the subscribed book changes.
void OnBookEvent(const string &symbol)
  {
   if(symbol != g_symbol)
      return;                                    // another symbol's book: not ours
   if(g_fileHandle == INVALID_HANDLE)
      return;                                    // capture file not open: nothing to write
   RecordSnapshot();
  }

int OnInit()
  {
   g_symbol = (InpSymbol == "") ? _Symbol : InpSymbol;
   if(!SymbolSelect(g_symbol, true))
     {
      PrintFormat("DOM_Recorder: cannot select symbol %s", g_symbol);
      return INIT_FAILED;
     }
   if(MQLInfoInteger(MQL_TESTER))
     {
      // Depth of Market is broadcast online only and is NOT available in the tester
      // (BOOK-REF p1136). The subscription below will therefore fail here; that is
      // reported, not hidden, so a tester run can never be mistaken for a recording.
      Print("DOM_Recorder: running in the Strategy Tester — DOM is unavailable here.");
     }
   g_fileHandle = FileOpen(InpFileName, FILE_WRITE|FILE_TXT|FILE_ANSI);
   if(g_fileHandle == INVALID_HANDLE)
     {
      PrintFormat("DOM_Recorder: cannot open %s (err=%d)", InpFileName, GetLastError());
      return INIT_FAILED;
     }
   g_subscribed = MarketBookAdd(g_symbol);       // subscribe: paired with OnDeinit release
   if(!g_subscribed)
     {
      PrintFormat("DOM_Recorder: MarketBookAdd failed for %s (err=%d)",
                  g_symbol, GetLastError());
      FileClose(g_fileHandle);
      g_fileHandle = INVALID_HANDLE;
      return INIT_FAILED;
     }
   PrintFormat("DOM_Recorder: subscribed to %s, writing %s", g_symbol, InpFileName);
   return INIT_SUCCEEDED;
  }

// INVARIANT: deinit-cleanup — release every handle/resource created in OnInit.
// MarketBookRelease MUST mirror MarketBookAdd: MQL5 keeps a per-chart subscription
// counter that cannot be read, so an unmatched add leaks the subscription for the life
// of the chart. This release is the exact inverse of the add in OnInit.
void OnDeinit(const int reason)
  {
   if(g_subscribed)
     {
      MarketBookRelease(g_symbol);               // symmetric with MarketBookAdd in OnInit
      g_subscribed = false;
     }
   if(g_fileHandle != INVALID_HANDLE)
     {
      FileClose(g_fileHandle);
      g_fileHandle = INVALID_HANDLE;
     }
   PrintFormat("DOM_Recorder: deinit reason=%d records=%d", reason, g_seq);
  }

// INVARIANT: no-fabricated-metrics — only runtime-computed values are reported; this
// artifact records what the book actually broadcast and invents no number.
void OnTick()
  {
   // DOM is event-driven: snapshots are captured in OnBookEvent, never here. OnTick is
   // declared only because the fleet's static gate requires the handler; it does no work.
  }
//+------------------------------------------------------------------+
