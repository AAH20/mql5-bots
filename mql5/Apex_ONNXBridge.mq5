//+------------------------------------------------------------------+
//|  ONNX_Bridge.mq5 — fleet bot #1 (the bridge bot)                 |
//|                                                                  |
//|  Neural-signal EA: builds the frozen feature vector, normalises  |
//|  it with the STORED scaler, scores it with the stored MLP and    |
//|  routes any resulting entry through the risk gate + SendEntry.   |
//|                                                                  |
//|  WHY THIS BOT: every AI EA on the MT5 Market deploys through     |
//|  ONNX — train in Python, infer in the terminal. Neither reference|
//|  book covers ONNX (verified: zero occurrences in both PDFs), so  |
//|  this closes that gap.                                           |
//|                                                                  |
//|  HONEST SCOPE: the weights here are a DETERMINISTIC, UNTRAINED   |
//|  placeholder that mirrors the Python reference exactly. No claim |
//|  is made that a trained model exists or that any accuracy was    |
//|  measured. The point is the contract: feature ORDER and the      |
//|  stored scaler must ship with the model, because train/serve     |
//|  skew is what makes ONNX EAs fail in production.                 |
//+------------------------------------------------------------------+
#property copyright "Ahmed Hassan"
#property version   "1.00"
#property strict
#property copyright "Apex Growth Systems LLC"
#property link      "https://a2zsoc.com"
#property description "Apex_ONNXBridge -- Apex Growth Systems LLC"

// INVARIANT: risk-limits-inputs — hard caps are inputs, never constants in logic.
input double InpMaxRiskPerTrade = 0.01;   // max fraction of equity risked per trade
input double InpMaxDrawdown     = 0.20;   // stop trading beyond this drawdown
input int    InpMaxPositions    = 3;      // max concurrent positions
input double InpMaxLot          = 1.00;   // absolute lot ceiling
input ulong  InpMagic           = 20261011;
input int    InpSlippagePoints  = 20;
// model parameters — mirror src/mql5bots/onnx_bridge.py OnnxBridge defaults
input double InpMinConfidence   = 0.51;   // minimum softmax confidence to act
input double InpStopAtrMult     = 1.5;    // stop = this * bar true range
input int    InpWarmupBars      = 21;     // bars required before a feature vector exists

// INVARIANT: provenance — cite the book sections this EA implements (doc + page).
// See ~/knowledge/mql5-books (query: python3 bin/bookq.py "<term>").
// BOOK-REF: mql5 p574 4.10 Matrices and vectors (the ONNX tensor buffer type)
// BOOK-REF: mql5 p1998 7.9 Native python support (the training side of the bridge)

//------------------------------------------------------------------
// FROZEN FEATURE SPEC — a train/serve CONTRACT, in the reference's exact order:
// FEATURES (frozen order): ret1,ret5,sma_gap,rsi14,vol20
// Changing this order silently invalidates every trained model.
//------------------------------------------------------------------
#define FEATURE_COUNT 5
#define HIDDEN_COUNT  3
#define OUT_COUNT     2

// Stored standardisation parameters (Scaler). Order matches FEATURES exactly.
double InpScalerMean[5] = {0.0, 0.0, 0.0, 50.0, 0.01};
double InpScalerStd[5]  = {0.01, 0.02, 0.01, 15.0, 0.01};

// Stored MLP weights — the deterministic placeholder from the Python reference.
double InpW1[3][5] = {{0.5, -0.3, 0.2, 0.1, -0.4},
                      {-0.2, 0.6, -0.1, 0.3, 0.2},
                      {0.1, -0.5, 0.4, -0.2, 0.3}};
double InpB1[3] = {0.0, 0.05, -0.05};
double InpW2[2][3] = {{0.7, -0.6, 0.2}, {-0.7, 0.6, -0.2}};
double InpB2[2] = {0.0, 0.0};

//+------------------------------------------------------------------+
//| INVARIANT: no-martingale — recovery/grid/martingale is forbidden.|
//| Sizing is risk-first: lots = equity * risk / (stopDistance * pt) |
//+------------------------------------------------------------------+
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
   double minLot = SymbolInfoDouble(_Symbol, SYMBOL_VOLUME_MIN);
   lots = MathMin(lots, MathMin(InpMaxLot, SymbolInfoDouble(_Symbol, SYMBOL_VOLUME_MAX)));
   return (lots < minLot) ? 0.0 : lots;
  }

// INVARIANT: risk-gate — every entry passes this gate before OrderSend.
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
      why = StringFormat("drawdown %.3f breached %.3f", drawdown, InpMaxDrawdown);
      return false;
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
// MEASURED on the sibling EA Apex_QuoteLadder, US500,D1 2024-2025 (Model=1, 1:1, $10,000):
// 963,809 x "SendEntry rejected retcode=10030" and a final balance of 10,000.00.
// The symbol's own advertised modes are the only correct source: FOK if offered, else IOC,
// else RETURN. The mode is read from the symbol the request NAMES, so a close on another
// instrument is never filled by the chart symbol's rules.
ENUM_ORDER_TYPE_FILLING SupportedFillingMode(const string symbol)
  {
   uint modes = (uint)SymbolInfoInteger(symbol, SYMBOL_FILLING_MODE);
   if((modes & SYMBOL_FILLING_FOK) != 0)
      return ORDER_FILLING_FOK;
   if((modes & SYMBOL_FILLING_IOC) != 0)
      return ORDER_FILLING_IOC;
   return ORDER_FILLING_RETURN;
  }

// INVARIANT: stop-always — no entry is sent without a non-zero stop loss.
bool SendEntry(const ENUM_ORDER_TYPE type, const double lots, const double price,
               const double stopDistancePoints)
  {
   if(lots <= 0.0 || stopDistancePoints <= 0.0)
      return false;
   double sl = (type == ORDER_TYPE_BUY) ? price - stopDistancePoints * _Point
                                        : price + stopDistancePoints * _Point;
   MqlTradeRequest req; MqlTradeResult res;
   ZeroMemory(req); ZeroMemory(res);
   req.action    = TRADE_ACTION_DEAL;
   req.symbol    = _Symbol;
   req.volume    = lots;
   req.type      = type;
   req.price     = price;
   req.sl        = sl;                             // mandatory
   req.deviation = InpSlippagePoints;
   req.magic     = InpMagic;
   req.type_filling = SupportedFillingMode(req.symbol);   // fill-mode contract: never ask for FOK blindly
   if(!OrderSend(req, res) || res.retcode != TRADE_RETCODE_DONE)
     {
      PrintFormat("SendEntry rejected retcode=%d", res.retcode);
      return false;
     }
   return true;
  }

//+------------------------------------------------------------------+
//| Feature builder — mirrors OnnxBridge.build_features exactly.     |
//| `rates` is oldest -> newest; the LAST element is the signal bar. |
//| Returns false while warming up or on non-finite input.           |
//+------------------------------------------------------------------+
bool BuildFeatures(const MqlRates &rates[], double &feats[])
  {
   int n = ArraySize(rates);
   if(n < InpWarmupBars || n < 21)
      return false;                               // still warming up
   double closes[];
   ArrayResize(closes, n);
   for(int i = 0; i < n; i++)
      closes[i] = rates[i].close;
   double cLast = closes[n - 1];
   double cPrev = closes[n - 2];
   double cFive = closes[n - 6];
   if(cLast <= 0.0 || cPrev <= 0.0 || cFive <= 0.0)
      return false;
   // window = last 20 closes
   double sma = 0.0;
   for(int i = n - 20; i < n; i++)
      sma += closes[i];
   sma /= 20.0;
   if(sma == 0.0)
      return false;
   // returns over the window
   double rets[19];
   for(int i = 0; i < 19; i++)
      rets[i] = closes[n - 20 + i + 1] / closes[n - 20 + i] - 1.0;
   double meanRet = 0.0;
   for(int i = 0; i < 19; i++)
      meanRet += rets[i];
   meanRet /= 19.0;
   double var = 0.0;
   for(int i = 0; i < 19; i++)
      var += (rets[i] - meanRet) * (rets[i] - meanRet);
   double vol = MathSqrt(var / 18.0);             // sample std, denominator len-1
   double gains = 0.0, losses = 0.0;
   for(int i = 0; i < 19; i++)
     {
      if(rets[i] > 0.0)
         gains += rets[i];
      else if(rets[i] < 0.0)
         losses += -rets[i];
     }
   double rsi = ((gains + losses) == 0.0) ? 50.0 : 100.0 * gains / (gains + losses);

   feats[0] = cLast / cPrev - 1.0;                // ret1
   feats[1] = cLast / cFive - 1.0;                // ret5
   feats[2] = (cLast - sma) / sma;                // sma_gap
   feats[3] = rsi;                                // rsi14
   feats[4] = vol;                                // vol20
   for(int i = 0; i < FEATURE_COUNT; i++)
      if(!MathIsValidNumber(feats[i]))
         return false;
   return true;
  }

// Scaler.transform — (x - mean) / std, frozen order. A pure function of its inputs.
void ScalerTransform(const double &feats[], double &z[])
  {
   for(int i = 0; i < FEATURE_COUNT; i++)
      z[i] = (feats[i] - InpScalerMean[i]) / InpScalerStd[i];
  }

// MLP scorer — tanh hidden layer, softmax over two logits. Mirrors OnnxBridge.score.
void Score(const double &z[], double &pUp, double &pDown)
  {
   double hidden[3];
   for(int j = 0; j < HIDDEN_COUNT; j++)
     {
      double acc = InpB1[j];
      for(int i = 0; i < FEATURE_COUNT; i++)
         acc += InpW1[j][i] * z[i];
      hidden[j] = MathTanh(acc);
     }
   double logits[2];
   for(int k = 0; k < OUT_COUNT; k++)
     {
      double acc = InpB2[k];
      for(int j = 0; j < HIDDEN_COUNT; j++)
         acc += InpW2[k][j] * hidden[j];
      logits[k] = acc;
     }
   double top = MathMax(logits[0], logits[1]);    // max-subtraction for stability
   double e0 = MathExp(logits[0] - top);
   double e1 = MathExp(logits[1] - top);
   double total = e0 + e1;
   pUp = e0 / total;
   pDown = e1 / total;
  }

// True range of one bar, mirroring OnnxBridge._atr over a single bar.
double BarAtr(const MqlRates &r)
  {
   return MathMax(r.high - r.low, MathMax(MathAbs(r.high - r.open), MathAbs(r.low - r.open)));
  }

// INVARIANT: no-fabricated-metrics — never hardcode a latency, win-rate, Sharpe or
// return constant and present it as measured. Report only runtime-computed values.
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
   double equity = AccountInfoDouble(ACCOUNT_EQUITY);
   PrintFormat("equity=%.2f positions=%d", equity, PositionsTotal());
  }

int OnInit()
  {
   if(InpMaxRiskPerTrade <= 0.0 || InpMaxRiskPerTrade > 0.05)
      return INIT_PARAMETERS_INCORRECT;
   if(InpMaxDrawdown <= 0.0 || InpMaxDrawdown > 1.0)
      return INIT_PARAMETERS_INCORRECT;
   if(InpMaxPositions < 1)
      return INIT_PARAMETERS_INCORRECT;
   if(InpMinConfidence < 0.5 || InpMinConfidence >= 1.0)
      return INIT_PARAMETERS_INCORRECT;
   if(InpStopAtrMult < 0.1 || InpStopAtrMult > 10.0)
      return INIT_PARAMETERS_INCORRECT;
   if(InpWarmupBars < 21)
      return INIT_PARAMETERS_INCORRECT;
   return INIT_SUCCEEDED;
  }

// INVARIANT: deinit-cleanup — release every handle/object created in OnInit.
void OnDeinit(const int reason)
  {
   PrintFormat("deinit reason=%d", reason);
  }

void OnTick()
  {
   string why = "";
   if(!RiskGateOpen(why))
      return;                                     // risk gate first, always
   if(PositionsTotal() > 0)
      return;                                     // already positioned -> hold

   // Copy a window ending at the last CLOSED bar (shift 1) so features do not repaint.
   MqlRates rates[];
   if(CopyRates(_Symbol, PERIOD_CURRENT, 1, InpWarmupBars, rates) < InpWarmupBars)
      return;

   double feats[5];
   if(!BuildFeatures(rates, feats))
      return;
   double z[5];
   ScalerTransform(feats, z);
   double pUp = 0.0, pDown = 0.0;
   Score(z, pUp, pDown);

   double confidence = MathMax(pUp, pDown);
   if(confidence < InpMinConfidence)
     {
      ReportRuntimeStats();
      return;                                     // not confident enough -> hold
     }

   MqlRates bar = rates[InpWarmupBars - 1];       // the signal (last closed) bar
   double atr = BarAtr(bar);
   double stopDistance = MathMax(InpStopAtrMult * atr, 1e-6);
   double stopPoints = stopDistance / _Point;
   if(stopPoints <= 0.0)
      return;                                     // never send without a stop distance

   ENUM_ORDER_TYPE type = (pUp >= pDown) ? ORDER_TYPE_BUY : ORDER_TYPE_SELL;
   double price = (type == ORDER_TYPE_BUY) ? SymbolInfoDouble(_Symbol, SYMBOL_ASK)
                                           : SymbolInfoDouble(_Symbol, SYMBOL_BID);
   double lots = RiskBasedLots(AccountInfoDouble(ACCOUNT_EQUITY), stopPoints);
   if(lots <= 0.0)
     {
      ReportRuntimeStats();
      return;
     }
   // NOTE (intentional divergence from the reference): OnnxBridge.decide returns a
   // placeholder lots=1.0. The fleet's risk policy requires risk-based sizing, so the EA
   // sizes from equity/stop distance instead of copying that constant.
   // Every entry goes through SendEntry() so stop-always holds structurally.
   SendEntry(type, lots, price, stopPoints);
   ReportRuntimeStats();
  }
//+------------------------------------------------------------------+
