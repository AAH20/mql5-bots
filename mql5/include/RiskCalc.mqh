//+------------------------------------------------------------------+
//|  RiskCalc.mqh — L3 drop-in risk-sizing header                     |
//|                                                                  |
//|  Turns (equity, risk_pct, stop_distance, symbol) into a lot size  |
//|  sized against the BROKER'S OWN margin engine, not a hand-rolled  |
//|  approximation. Drop this header into any EA and call RiskLots()  |
//|  before every entry; a rejected call returns 0.0 and records a    |
//|  reason readable through RiskCalcLastError() — it NEVER silently  |
//|  sizes a position.                                                |
//|                                                                  |
//+------------------------------------------------------------------+
// BOOK-REF: MQL5 Programming for Traders 6.4.7 OrderCalcMargin p1178
//+------------------------------------------------------------------+
//|  ORDERCALCMARGIN IS EA/SCRIPT-ONLY. The book states it "can only  |
//|  be used in Expert Advisors and scripts" (6.4.7, p1178) and that  |
//|  an indicator must fall back to an alternative implementation.    |
//|  This header therefore targets EAs and scripts only.              |
//+------------------------------------------------------------------+
#ifndef __RISK_CALC_MQH__
#define __RISK_CALC_MQH__

// Documented last-error codes, read back through RiskCalcLastError():
//   RISKCALC_OK           (0) sizing succeeded; the returned lots are usable
//   RISKCALC_ERR_EQUITY   (1) equity <= 0
//   RISKCALC_ERR_RISK_PCT (2) risk_pct outside (0, 100]
//   RISKCALC_ERR_STOP     (3) stop_distance <= 0 — a stopless entry is refused
//   RISKCALC_ERR_SYMBOL   (4) symbol quote metadata unusable (tick size/value)
//   RISKCALC_ERR_MARGIN   (5) OrderCalcMargin refused the one-lot probe
//   RISKCALC_ERR_VOLUME   (6) sized volume fell below the broker minimum
#define RISKCALC_OK            0
#define RISKCALC_ERR_EQUITY    1
#define RISKCALC_ERR_RISK_PCT  2
#define RISKCALC_ERR_STOP      3
#define RISKCALC_ERR_SYMBOL    4
#define RISKCALC_ERR_MARGIN    5
#define RISKCALC_ERR_VOLUME    6

// risk_pct is a percentage, so its open upper bound is one hundred.
#define RISKCALC_MAX_RISK_PCT  100.0

// The margin engine is probed with a single lot and the result scaled: the
// book notes OrderCalcMargin prices "a single new position or order" (6.4.7,
// p1178), and margin is linear in volume, so this recovers the per-lot cost.
#define RISKCALC_PROBE_VOLUME  1.0

// Reason the most recent RiskLots() call rejected a request in this program.
// Set on every call: RISKCALC_OK on success, otherwise one of the codes above.
int g_riskCalcLastError = RISKCALC_OK;

// Read the documented last-error code of the most recent RiskLots() call.
int RiskCalcLastError()
  {
   return g_riskCalcLastError;
  }

// Risk budget in account currency: equity * risk_pct / 100.
// Returns 0.0 for any input the caller should have rejected (mirrors RiskLots).
double RiskCalcBudget(const double equity, const double risk_pct)
  {
   if(equity <= 0.0 || risk_pct <= 0.0 || risk_pct > RISKCALC_MAX_RISK_PCT)
      return 0.0;
   return equity * risk_pct / RISKCALC_MAX_RISK_PCT;
  }

//+------------------------------------------------------------------+
//|  RiskLots — the L3 entry point.                                  |
//|                                                                  |
//|  Sizes a position so that a hit stop costs at most `risk_pct` %   |
//|  of `equity`, then caps it by the margin the BROKER requires for  |
//|  that volume (OrderCalcMargin, 6.4.7, p1178). The result is       |
//|  normalised to the symbol's volume step and clamped to its        |
//|  min/max.                                                         |
//|                                                                  |
//|  Rejections (return 0.0, reason in RiskCalcLastError()):          |
//|    * equity <= 0                                                   |
//|    * risk_pct outside (0, 100]                                     |
//|    * stop_distance <= 0  (a stopless entry is never sized)         |
//|    * symbol tick metadata unusable / OrderCalcMargin refused       |
//|    * sized volume below SYMBOL_VOLUME_MIN                          |
//|  A non-zero return is always a legal, step-aligned lot size.       |
//+------------------------------------------------------------------+
double RiskLots(const double equity, const double risk_pct, const double stop_distance,
                const string symbol)
  {
   g_riskCalcLastError = RISKCALC_OK;

   if(equity <= 0.0)
     {
      g_riskCalcLastError = RISKCALC_ERR_EQUITY;
      return 0.0;
     }
   if(risk_pct <= 0.0 || risk_pct > RISKCALC_MAX_RISK_PCT)
     {
      g_riskCalcLastError = RISKCALC_ERR_RISK_PCT;
      return 0.0;
     }
   if(stop_distance <= 0.0)
     {
      g_riskCalcLastError = RISKCALC_ERR_STOP;
      return 0.0;
     }

   double tickSize  = SymbolInfoDouble(symbol, SYMBOL_TRADE_TICK_SIZE);
   double tickValue = SymbolInfoDouble(symbol, SYMBOL_TRADE_TICK_VALUE);
   if(tickSize <= 0.0 || tickValue <= 0.0)
     {
      g_riskCalcLastError = RISKCALC_ERR_SYMBOL;
      return 0.0;
     }

   // Money lost per one lot if the stop is hit, in the account currency.
   double lossPerLot = (stop_distance / tickSize) * tickValue;
   if(lossPerLot <= 0.0)
     {
      g_riskCalcLastError = RISKCALC_ERR_SYMBOL;
      return 0.0;
     }

   // Risk-first size: the stop may cost at most the budget in account currency.
   double budget    = RiskCalcBudget(equity, risk_pct);
   double lotsByRisk = budget / lossPerLot;

   // Broker margin ceiling. OrderCalcMargin prices ONE proposed position
   // (6.4.7, p1178); probe a single lot and scale, so the cap comes from the
   // broker's own engine rather than a leverage guess.
   double ask          = SymbolInfoDouble(symbol, SYMBOL_ASK);
   double marginPerLot = 0.0;
   if(!OrderCalcMargin(ORDER_TYPE_BUY, symbol, RISKCALC_PROBE_VOLUME, ask, marginPerLot)
      || marginPerLot <= 0.0)
     {
      g_riskCalcLastError = RISKCALC_ERR_MARGIN;
      return 0.0;
     }
   double lotsByMargin = equity / marginPerLot;

   double lots = MathMin(lotsByRisk, lotsByMargin);

   double step = SymbolInfoDouble(symbol, SYMBOL_VOLUME_STEP);
   if(step > 0.0)
      lots = MathFloor(lots / step) * step;

   double minLot = SymbolInfoDouble(symbol, SYMBOL_VOLUME_MIN);
   double maxLot = SymbolInfoDouble(symbol, SYMBOL_VOLUME_MAX);
   lots = MathMin(lots, maxLot);
   if(lots < minLot)
     {
      g_riskCalcLastError = RISKCALC_ERR_VOLUME;
      return 0.0;
     }

   g_riskCalcLastError = RISKCALC_OK;
   return lots;
  }

#endif // __RISK_CALC_MQH__
//+------------------------------------------------------------------+
