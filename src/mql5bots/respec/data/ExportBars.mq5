//+------------------------------------------------------------------+
//|  ExportBars.mq5 — dump real H1 bars to CSV for offline feature    |
//|  analysis. Read-only: no trading, no orders.                      |
//|  NOTE: #property script_show_inputs is deliberately ABSENT — with |
//|  it a headless [StartUp] run blocks on the inputs dialog.         |
//+------------------------------------------------------------------+
#property strict

input string          InpSymbol = "GBPJPY";
input ENUM_TIMEFRAMES InpTf     = PERIOD_H1;
input string          InpFrom   = "2018.01.01 00:00";
input string          InpTo     = "2025.12.31 23:59";
input string          InpOut    = "gbpjpy_h1.csv";

void OnStart()
  {
   SymbolSelect(InpSymbol, true);
   MqlRates r[];
   datetime from = StringToTime(InpFrom);
   datetime to   = StringToTime(InpTo);
   int n = CopyRates(InpSymbol, InpTf, from, to, r);
   if(n <= 0)
     {
      PrintFormat("ExportBars: CopyRates returned %d (err=%d)", n, GetLastError());
      return;
     }
   int fh = FileOpen(InpOut, FILE_WRITE | FILE_CSV | FILE_ANSI, ',');
   if(fh == INVALID_HANDLE)
     {
      PrintFormat("ExportBars: cannot open %s (err=%d)", InpOut, GetLastError());
      return;
     }
   FileWrite(fh, "time", "open", "high", "low", "close", "tick_volume", "spread");
   for(int i = 0; i < n; i++)
      FileWrite(fh, (string)(long)r[i].time, DoubleToString(r[i].open, 3),
                DoubleToString(r[i].high, 3), DoubleToString(r[i].low, 3),
                DoubleToString(r[i].close, 3), (string)(long)r[i].tick_volume,
                (string)r[i].spread);
   FileClose(fh);
   PrintFormat("ExportBars: wrote %d bars to %s", n, InpOut);
  }
//+------------------------------------------------------------------+
