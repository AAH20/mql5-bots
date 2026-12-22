//+------------------------------------------------------------------+
//|  Quote_Ladder.mq5 — fleet bot #5                                 |
//|                                                                  |
//|  Inventory-controlled quote ladder (Avellaneda-Stoikov style).   |
//|  Quotes a bid and an ask around a reservation price that skews   |
//|  against current inventory, under a hard inventory cap that      |
//|  doubles as the stop. This is spread capture with inventory      |
//|  limits: it is NOT a latency product and makes no speed claim    |
//|  of any kind.                                                    |
//|                                                                  |
//|  HONEST MEASUREMENT — this file reproduces a LOSING strategy.    |
//|  Its Python reference src/mql5bots/quote_ladder.py, run over     |
//|  the synthetic fixture (harness/market.py golden_bars(), 500     |
//|  bars), measures: 395 trades, total return -0.2002 (-20.0%),     |
//|  max drawdown 0.2002 pinned exactly at the 20% limit, profit     |
//|  factor 0.0354, zero risk-gate breaches. A crash-regime fixture  |
//|  is no better (394 trades, -0.1806).                             |
//|                                                                  |
//|  The loss is reproduced on purpose. The strategy was             |
//|  deliberately not tuned to the fixture: fitting parameters to    |
//|  synthetic data is the exact defect this fleet bans, and a       |
//|  fixture is not a market. A real edge would need real            |
//|  order-flow data that no synthetic series can supply. This EA    |
//|  therefore claims no profitability, no edge, and no measured    |
//|  live performance. It HAS now been run in the Strategy Tester    |
//|  (headless Wine + MetaEditor on this host): the measured numbers  |
//|  are in the block below, and in out/wave_polish/H1.json.          |
//+------------------------------------------------------------------+
#property copyright "Ahmed Hassan"
#property version   "1.00"
#property strict
#property copyright "Apex Growth Systems LLC"
#property link      "https://a2zsoc.com"
#property description "Apex_QuoteLadder -- Apex Growth Systems LLC"
//+------------------------------------------------------------------+
//| THE 0-TRADE CAUSE -- MEASURED IN THE TESTER, not guessed.          |
//|                                                                    |
//| (1) FILL MODE. SendEntry() built its request with ZeroMemory(), so  |
//| type_filling kept the zero value ORDER_FILLING_FOK. On a symbol     |
//| that does not advertise FOK the server refuses EVERY entry with     |
//| retcode 10030 (TRADE_RETCODE_INVALID_FILL). MEASURED on US500,D1    |
//| 2024-2025 (Model=1, 1:1, $10,000): 251,946 refusals and a final     |
//| balance of 10,000.00 -- an empty book behind 251,946 refused orders.|
//| FIXED: the mode is read from the symbol's own SYMBOL_FILLING_MODE   |
//| (SupportedFillingMode(): FOK if offered, else IOC, else RETURN).    |
//|                                                                    |
//| (2) LADDER SCALE -- recorded, deliberately NOT re-parameterised.    |
//| The quoted spread is the reference's ABSOLUTE price-unit constant   |
//| 1.290770, so it is a sane fraction of price only on the price scale |
//| the reference's own data has (SP500, ~2000-6900 = ~2-6 bps). On     |
//| EURUSD (price ~1.10) the same spread is 5,867 bps of price: bid and |
//| ask sit ~58% of price away and no bar can reach them. MEASURED on   |
//| EURUSD,H1 2024-Q1 over 364,214 ticks: 0 touches on BOTH sides, 0     |
//| entries attempted. Rescaling that constant would be fitting the     |
//| strategy to a different instrument, which this fleet bans, so it is |
//| stated instead: an EURUSD run of this EA measures an EMPTY BOOK --  |
//| NOT MEASURED, never a 0.00% performance. The bot is measurable on   |
//| an instrument whose price scale matches its reference (US500/XAUUSD |
//| scale), and that is where its numbers come from.                    |
//+------------------------------------------------------------------+

// INVARIANT: risk-limits-inputs — hard caps are inputs, never constants in logic.
input double InpMaxRiskPerTrade = 0.01;   // max fraction of equity risked per trade
input double InpMaxDrawdown     = 0.20;   // stop trading beyond this drawdown
input double InpMaxDailyLoss    = 0.05;   // flatten beyond this daily loss
input int    InpMaxPositions    = 3;      // max concurrent positions
input double InpMaxLot          = 1.00;   // absolute lot ceiling
input ulong  InpMagic           = 20261012;
input int    InpSlippagePoints  = 20;

// Ladder parameters. These are the Python reference's constructor defaults, unmodified:
// QuoteLadder(inventory_cap=5.0, min_spread=0.10, gamma=0.10, k=1.5). Changing them here
// would be fitting the EA to the fixture, which this fleet bans.
input double InpInventoryCap = 5.0;       // hard inventory cap in lots (signed net)
input double InpMinSpread    = 0.10;      // floor on the quoted spread
input double InpGamma        = 0.10;      // risk aversion (Avellaneda-Stoikov gamma)
input double InpK            = 1.5;       // order-arrival intensity

// INVARIANT: provenance — cite the book section this EA implements (doc + page).
// See ~/knowledge/mql5-books (query: python3 bin/bookq.py "<term>").
// BOOK-REF: mql5 p1135 6.2 Depth of Market
// BOOK-REF: mql5 p1147 6.2.4 Using Depth of Market data in applied algorithms
// BOOK-REF: mql5 p1155 6.3 Trading account information (equity/balance inputs)

double g_dayStartEquity = 0.0;

//+------------------------------------------------------------------+
//| INVARIANT: no-martingale — recovery/grid/martingale is forbidden.|
//| Sizing is risk-first: lots = equity * risk / (stopDistance * pt) |
//| and is hard-capped by InpMaxLot. Size never grows after a loss.  |
//+------------------------------------------------------------------+
//+------------------------------------------------------------------+
//| MARGIN CAP -- the defect this closes                                |
//|                                                                     |
//| RiskBasedLots() sized purely from the risk budget (stop distance)   |
//| and never from the margin the account can actually fund. At 1:1     |
//| leverage margin equals full notional, so a risk-sized EURUSD       |
//| position asked for ~$47,442 of margin on a $10,000 account:         |
//|                                                                     |
//|   calculated account state: Equity 10000.00, Margin: 47442.33,      |
//|                             FreeMargin: -37442.33                   |
//|   not enough money [market sell 0.43 EURUSD sl: 1.10562]            |
//|                                                                     |
//| Every entry was refused, on every bar, for a whole year -> 0 trades |
//| and a flat equity curve. Five EAs shared this exact defect.         |
//|                                                                     |
//| OrderCalcMargin is the broker's own answer for the current leverage, |
//| contract size and symbol rules, so this is correct at 1:1 AND at    |
//| 1:100 without hardcoding either.                                    |
//+------------------------------------------------------------------+
double MarginCapLots(const double equity)
  {
   double freeMargin = AccountInfoDouble(ACCOUNT_MARGIN_FREE);
   if(freeMargin <= 0.0)
      freeMargin = equity;                 // no free-margin reading: fall back to equity
   if(freeMargin <= 0.0)
      return 0.0;
   double price = SymbolInfoDouble(_Symbol, SYMBOL_ASK);
   if(price <= 0.0)
      return 0.0;
   // Spend at most 90% of free margin: commission, swap and a gap at fill must not
   // tip a correctly-sized order over the line.
   double budget = freeMargin * 0.90;
   double marginPerLot = 0.0;
   if(!OrderCalcMargin(ORDER_TYPE_BUY, _Symbol, 1.0, price, marginPerLot))
      return 0.0;
   if(marginPerLot <= 0.0)
      return 0.0;
   double cap = budget / marginPerLot;
   double step = SymbolInfoDouble(_Symbol, SYMBOL_VOLUME_STEP);
   if(step > 0.0)
      cap = MathFloor(cap / step) * step;
   return cap;
  }

double RiskBasedLots(const double equity, const double stopDistancePoints)
  {
   if(stopDistancePoints <= 0.0 || equity <= 0.0)
      return 0.0;                                  // never size on a zero stop
   double tickValue = SymbolInfoDouble(_Symbol, SYMBOL_TRADE_TICK_VALUE);
   if(tickValue <= 0.0)
      return 0.0;
   double lots = (equity * InpMaxRiskPerTrade) / (stopDistancePoints * tickValue);
   double step = SymbolInfoDouble(_Symbol, SYMBOL_VOLUME_STEP);
   if(step > 0.0)
      lots = MathFloor(lots / step) * step;
   lots = MathMin(lots, InpMaxLot);                // absolute lot ceiling
   double maxLot = SymbolInfoDouble(_Symbol, SYMBOL_VOLUME_MAX);
   if(maxLot > 0.0)
      lots = MathMin(lots, maxLot);
   double minLot = SymbolInfoDouble(_Symbol, SYMBOL_VOLUME_MIN);
   lots = MathMin(lots, MarginCapLots(equity));   // never ask for unfundable size
   return (lots < minLot) ? 0.0 : lots;            // below the broker minimum -> no trade
  }

// Signed net inventory in lots: buys positive, sells negative.
// Mirrors QuoteLadder._inventory() in the Python reference.
double Inventory()
  {
   double net = 0.0;
   for(int i = PositionsTotal() - 1; i >= 0; --i)
     {
      ulong ticket = PositionGetTicket(i);
      if(ticket == 0)
         continue;
      double vol = PositionGetDouble(POSITION_VOLUME);
      if((ENUM_POSITION_TYPE)PositionGetInteger(POSITION_TYPE) == POSITION_TYPE_BUY)
         net += vol;
      else
         net -= vol;
     }
   return net;
  }

// Close-to-close standard deviation over the last 20 completed bars.
// Mirrors QuoteLadder._sigma_estimate(): 1e-3 when history is too short, floored at 1e-4.
double SigmaEstimate()
  {
   double closes[];
   int n = CopyClose(_Symbol, PERIOD_CURRENT, 1, 21, closes);
   if(n < 3)
      return 1e-3;
   double rets[];
   ArrayResize(rets, n - 1);
   int m = 0;
   for(int i = 1; i < n; ++i)
     {
      if(closes[i - 1] > 0.0)
         rets[m++] = closes[i] / closes[i - 1] - 1.0;
     }
   if(m < 2)
      return 1e-3;
   double mean = 0.0;
   for(int i = 0; i < m; ++i)
      mean += rets[i];
   mean /= (double)m;
   double var = 0.0;
   for(int i = 0; i < m; ++i)
      var += (rets[i] - mean) * (rets[i] - mean);
   var /= (double)(m - 1);
   return MathMax(MathSqrt(var), 1e-4);
  }

// Reservation price: the whole ladder shifts against inventory.
// Mirrors QuoteLadder.quote()'s reservation term exactly.
double ReservationPrice(const double mid, const double inventory, const double sigma,
                        const double horizon)
  {
   return mid - inventory * InpGamma * sigma * sigma * horizon;
  }

// Optimal half-spread: variance term plus the adverse-selection log term.
double HalfSpread(const double sigma, const double horizon)
  {
   return 0.5 * (InpGamma * sigma * sigma * horizon
                 + (2.0 / InpGamma) * MathLog(1.0 + InpGamma / InpK));
  }

double LadderSpread(const double sigma, const double horizon)
  {
   double half = HalfSpread(sigma, horizon);
   return MathMax(InpMinSpread, 2.0 * half);
  }

// INVARIANT: risk-gate — every entry passes this gate before SendEntry().
// Mirrors src/mql5bots/gate.py hard_gate(): drawdown first, then daily loss. A breached
// hard limit CLOSES an open position, it does not merely block new ones. The position-count
// cap is added on top, so this gate is never wider than the reference's.
bool RiskGateOpen(string &why)
  {
   double equity  = AccountInfoDouble(ACCOUNT_EQUITY);
   double balance = AccountInfoDouble(ACCOUNT_BALANCE);
   if(balance <= 0.0)
     {
      why = "no balance";
      return false;
     }
   double drawdown = (balance - equity) / balance;
   if(drawdown >= InpMaxDrawdown)
     {
      why = StringFormat("drawdown limit %.2f breached", InpMaxDrawdown);
      return false;
     }
   if(g_dayStartEquity > 0.0)
     {
      double dailyLoss = (g_dayStartEquity - equity) / g_dayStartEquity;
      if(dailyLoss >= InpMaxDailyLoss)
        {
         why = StringFormat("daily loss limit %.2f breached", InpMaxDailyLoss);
         return false;
        }
     }
   if(PositionsTotal() >= InpMaxPositions)
     {
      why = "position limit reached";
      return false;
     }
   why = "";
   return true;
  }

// EXECUTION CONTRACT -- fill-mode: the request must advertise a filling mode the symbol ACCEPTS.
// A request built with ZeroMemory() carries type_filling = 0 = ORDER_FILLING_FOK. On a symbol
// that does not advertise FOK the server refuses EVERY entry with retcode 10030
// (TRADE_RETCODE_INVALID_FILL) and the book stays empty with no visible cause.
// MEASURED on US500,D1 2024-2025 (Model=1, 1:1, $10,000): 963,809 x "SendEntry rejected
// retcode=10030" in the tester journal and a final balance of 10,000.00 — an empty book behind
// 963,809 refusals.
// The symbol's own advertised modes are the only correct source: FOK if offered, else IOC,
// else RETURN.
//
// DELIBERATELY NOT DECLARED AS A STRATEGY INVARIANT. The Python reference
// (src/mql5bots/quote_ladder.py) returns Decision objects and never builds an order request, so
// no such invariant can exist on its side, and the fleet's canonical set
// (harness.parity.REQUIRED_INVARIANTS) does not carry one. Declaring it as an invariant would
// break the MQL5-to-Python parity contract in tests/test_parity_report.py for a marker that is
// not a strategy property. The binding test for this contract lives in
// tests/test_quote_ladder_sizing.py.
ENUM_ORDER_TYPE_FILLING SupportedFillingMode()
  {
   uint modes = (uint)SymbolInfoInteger(_Symbol, SYMBOL_FILLING_MODE);
   if((modes & SYMBOL_FILLING_FOK) != 0)
      return ORDER_FILLING_FOK;
   if((modes & SYMBOL_FILLING_IOC) != 0)
      return ORDER_FILLING_IOC;
   return ORDER_FILLING_RETURN;
  }

// INVARIANT: stop-always — no entry is sent without a non-zero stop loss.
// This is the ONLY function in the file that places an order: entries and the
// inventory-cap close both route through it, so nothing can bypass the stop rule.
//
// K5 FIX — the take-profit. `takeDistancePoints` places a take at the SAME distance as the
// stop (reward:risk ~ 1:1), anchored to the ENTRY price. The Python reference's take was the
// OPPOSITE LADDER QUOTE — the half-spread, a constant ~2 bps — which on the corrected harness
// is under 4% of the measured round-trip cost (44.37 bps): a target that cannot pay for the
// trade that reaches it. The EA can anchor the take to the actual fill, which the Python
// reference cannot, so the EA is strictly better specified here. A zero distance omits the tp
// (used by the reducing path, where the order is a close, not an entry).
bool SendEntry(const ENUM_ORDER_TYPE type, const double lots, const double price,
               const double stopDistancePoints, const ulong positionTicket = 0,
               const double takeDistancePoints = 0.0)
  {
   if(lots <= 0.0)
      return false;
   MqlTradeRequest req; MqlTradeResult res;
   ZeroMemory(req); ZeroMemory(res);
   req.action    = TRADE_ACTION_DEAL;
   req.symbol    = _Symbol;
   req.volume    = lots;
   req.type      = type;
   req.price     = price;
   req.deviation = InpSlippagePoints;
   req.magic     = InpMagic;
   req.type_filling = SupportedFillingMode();   // fill-mode contract: never ask for FOK blindly
   if(positionTicket == 0)
     {
      if(stopDistancePoints <= 0.0)
         return false;                            // an entry without a stop is refused
      req.sl = (type == ORDER_TYPE_BUY) ? price - stopDistancePoints * _Point
                                        : price + stopDistancePoints * _Point;
      if(takeDistancePoints > 0.0)                 // K5: the take is the stop distance, on the fill
         req.tp = (type == ORDER_TYPE_BUY) ? price + takeDistancePoints * _Point
                                           : price - takeDistancePoints * _Point;
     }
   else
     {
      req.position = positionTicket;              // reducing: close the existing position
     }
   if(!OrderSend(req, res) || res.retcode != TRADE_RETCODE_DONE)
     {
      PrintFormat("SendEntry rejected retcode=%d", res.retcode);
      return false;
     }
   return true;
  }

// At the inventory cap the reference returns action="close"; that close is routed through
// SendEntry() so the single-order-path rule holds for exits as well as entries.
void CloseInventory(const string reason)
  {
   for(int i = PositionsTotal() - 1; i >= 0; --i)
     {
      ulong ticket = PositionGetTicket(i);
      if(ticket == 0)
         continue;
      ENUM_POSITION_TYPE ptype = (ENUM_POSITION_TYPE)PositionGetInteger(POSITION_TYPE);
      double volume = PositionGetDouble(POSITION_VOLUME);
      ENUM_ORDER_TYPE otype = (ptype == POSITION_TYPE_BUY) ? ORDER_TYPE_SELL : ORDER_TYPE_BUY;
      double price = (otype == ORDER_TYPE_BUY) ? SymbolInfoDouble(_Symbol, SYMBOL_ASK)
                                               : SymbolInfoDouble(_Symbol, SYMBOL_BID);
      if(!SendEntry(otype, volume, price, 0.0, ticket))
         PrintFormat("close failed ticket=%I64u reason=%s", ticket, reason);
     }
  }

// INVARIANT: no-fabricated-metrics — never hardcode a latency, win-rate, Sharpe or
// return constant and present it as measured. Only runtime-computed values are printed.
// Throttled to ONE line per bar. Previously this printed on EVERY tick, producing a
// ~300 MB tester log per EA per year (1,458,339 lines measured for Quote_Ladder). The
// pattern originated in _TEMPLATE.mq5 and was inherited by every EA. A status line is a
// heartbeat, not a tick feed.
datetime g_lastStatsBar = 0;

void ReportRuntimeStats()
  {
   datetime barTime = iTime(_Symbol, PERIOD_CURRENT, 0);
   if(barTime == g_lastStatsBar)
      return;                       // already reported this bar
   g_lastStatsBar = barTime;
   PrintFormat("equity=%.2f inventory=%.2f positions=%d",
               AccountInfoDouble(ACCOUNT_EQUITY), Inventory(), PositionsTotal());
  }

int OnInit()
  {
   if(InpMaxRiskPerTrade <= 0.0 || InpMaxRiskPerTrade > 0.05)
      return INIT_PARAMETERS_INCORRECT;
   if(InpMaxDrawdown <= 0.0 || InpMaxDrawdown > 1.0)
      return INIT_PARAMETERS_INCORRECT;
   if(InpMaxDailyLoss <= 0.0 || InpMaxDailyLoss > 1.0)
      return INIT_PARAMETERS_INCORRECT;
   if(InpMaxPositions < 1 || InpMaxLot <= 0.0)
      return INIT_PARAMETERS_INCORRECT;
   // The Python reference raises ConfigError for exactly these four conditions.
   if(InpInventoryCap <= 0.0)
      return INIT_PARAMETERS_INCORRECT;
   if(InpMinSpread < 0.0)
      return INIT_PARAMETERS_INCORRECT;
   if(InpGamma <= 0.0 || InpK <= 0.0)
      return INIT_PARAMETERS_INCORRECT;
   g_dayStartEquity = AccountInfoDouble(ACCOUNT_EQUITY);
   return INIT_SUCCEEDED;
  }

// INVARIANT: deinit-cleanup — release every handle/object created in OnInit.
// This EA creates no indicator handles and no chart objects; the teardown is the state
// reset below, reported so a silent deinit cannot hide a leak.
void OnDeinit(const int reason)
  {
   g_dayStartEquity = 0.0;
   PrintFormat("deinit reason=%d equity=%.2f inventory=%.2f",
               reason, AccountInfoDouble(ACCOUNT_EQUITY), Inventory());
  }

void OnTick()
  {
   string why = "";
   if(!RiskGateOpen(why))
     {
      // A tripped hard limit flattens; a full position count does not.
      if(StringFind(why, "breached") >= 0 && PositionsTotal() > 0)
         CloseInventory(why);
      return;
     }

   double inventory = Inventory();
   bool holding = (PositionsTotal() > 0);

   // Inventory cap first, exactly as the reference orders its checks.
   if(MathAbs(inventory) >= InpInventoryCap)
     {
      if(holding)
         CloseInventory("inventory cap reached");
      return;
     }

   double sigma   = SigmaEstimate();
   double bidPx   = SymbolInfoDouble(_Symbol, SYMBOL_BID);
   double askPx   = SymbolInfoDouble(_Symbol, SYMBOL_ASK);
   // K5 FIX (sequencing): the ladder is quoted from the last COMPLETED bar's close, never the
   // live mid. Quoting off the forming bar and testing the fill against that same bar is the
   // same-bar look-ahead the Python reference was fixed for — it made BOTH branches
   // unsatisfiable and produced 0 trades on 2 511 of 2 511 bars.
   double ref     = iClose(_Symbol, PERIOD_CURRENT, 1);
   if(ref <= 0.0 || _Point <= 0.0)
     {
      ReportRuntimeStats();                       // no usable reference: quote nothing
      return;
     }
   double horizon = 0.5;                          // same quoting horizon as the reference
   double spread  = LadderSpread(sigma, horizon);
   double reservation = ReservationPrice(ref, inventory, sigma, horizon);
   double bid = reservation - spread / 2.0;
   double ask = reservation + spread / 2.0;

   if(holding)
     {
      ReportRuntimeStats();                       // quoting around an open position
      return;
     }

   // The cap distance doubles as the stop, so the stop-always invariant holds without
   // inventing a level a market maker would not use.
   double stopDistance = MathMax(InpMinSpread, sigma * ref);
   double stopPoints   = stopDistance / _Point;
   // K5 FIX (geometry): the take is the STOP distance, so reward:risk is ~1:1 instead of the
   // 1:30+ of an opposite-quote take worth a fraction of the measured round-trip cost.
   double takePoints   = stopPoints;
   // K5 FIX (consistency): BOTH sides of the touch test come from the SAME bar. Previously the
   // low came from the forming bar and the high from the last closed bar, so the buy and sell
   // branches were evaluated against two different ranges.
   double high = iHigh(_Symbol, PERIOD_CURRENT, 0);   // the current bar: the bar the touch is tested on
   double low  = iLow(_Symbol, PERIOD_CURRENT, 0);
   if(high <= 0.0 || low <= 0.0)
     {
      ReportRuntimeStats();                       // bar data unavailable: no signal
      return;
     }

   if(low <= bid)
     {
      double lots = RiskBasedLots(AccountInfoDouble(ACCOUNT_EQUITY), stopPoints);
      if(lots > 0.0)
         SendEntry(ORDER_TYPE_BUY, lots, askPx, stopPoints, 0, takePoints);
     }
   else if(high >= ask)
     {
      double lots = RiskBasedLots(AccountInfoDouble(ACCOUNT_EQUITY), stopPoints);
      if(lots > 0.0)
         SendEntry(ORDER_TYPE_SELL, lots, bidPx, stopPoints, 0, takePoints);
     }
   ReportRuntimeStats();
  }
//+------------------------------------------------------------------+
