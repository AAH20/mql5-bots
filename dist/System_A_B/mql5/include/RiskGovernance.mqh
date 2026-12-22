//+------------------------------------------------------------------+
//|  RiskGovernance.mqh — L3 drop-in publication-gate header         |
//|                                                                  |
//|  PLUMBING. Copy this header into MQL5/Include/ and #include it    |
//|  from your own EA's reporting code. It does exactly two things:   |
//|                                                                  |
//|    * the PUBLICATION GATE — RiskGovMayPublish() /                 |
//|      RiskGovGateReason(). It REFUSES to publish a Strategy-       |
//|      Tester report that is missing any required statistic         |
//|      (information ratio, PBO, MinBTL years, cost sweep in bps).   |
//|      A statistic that was not measured is a REFUSAL, never a      |
//|      pass and never 0.0.                                          |
//|                                                                  |
//|    * the CONCENTRATION / BOUNDARY-ARTIFACT DETECTOR —             |
//|      RiskGovTopWinnerIsCarried() / RiskGovIsBoundaryComment() /   |
//|      RiskGovConcentration(). It FLAGS a report whose largest      |
//|      winner was closed by the tester boundary (MT5's              |
//|      'end of test'), i.e. an un-exited position, not a trade the  |
//|      strategy itself closed.                                      |
//|                                                                  |
//|  It is NOT a signal, NOT a strategy, and it contains no AI. It    |
//|  decides nothing about markets; it decides whether a report may   |
//|  be published as evidence. It makes no performance claim.         |
//+------------------------------------------------------------------+
// EVIDENCE BOUNDARY — declared, not implied:
//   * This header is NOT compiled and NOT run on the authoring host:
//     there is no MetaEditor and no Strategy Tester pass here, so it
//     is validated STRUCTURALLY only
//     (tests/test_risk_governance_include.py reads it as source text).
//   * The required-statistics list mirrors the Python publication gate
//     (dccsignals/gate.py); the MQL5 copy has NOT been exercised on a
//     live report on this host.
//   * It makes NO performance claim of any kind and none may be read
//     into it: it is governance plumbing, not a return.
//+------------------------------------------------------------------+
// BOOK-REF: MQL5 Programming for Traders 4.2.4 Changing the character case and trimming spaces p316
//   StringToLower / StringTrimLeft / StringTrimRight — the case-fold + trim the boundary-comment
//   classifier applies before comparing a deal comment with the tester's 'end of test' marker.
// BOOK-REF: MQL5 Programming for Traders 3.1.1 Definition of structures p167
//   The '&' in a function parameter passes a STRUCTURE by reference; this header takes the report
//   by const reference and fills it by reference, so no report is copied on every call.
#ifndef RISKGOVERNANCE_MQH
#define RISKGOVERNANCE_MQH

// The exact comment MT5's Strategy Tester writes on a position it force-closed at the end of the
// test window. A deal carrying it was closed by the TESTER BOUNDARY, not by the strategy.
#define RISKGOV_BOUNDARY_COMMENT "end of test"

// Largest single realised winner's share of realised gross profit at or above which a report is
// treated as CONCENTRATED. Pre-registered (mirrors FREE_SHARE in tools/mql5_concentration_fix.py);
// fixed before any measurement was taken and never tuned to a result.
#define RISKGOV_FREE_SHARE 0.30

// Named refusal reasons returned by RiskGovGateReason(). A refusal is never silent: the caller is
// always handed the NAME of the statistic that was not measured.
#define RISKGOV_OK              ""
#define RISKGOV_REFUSED_IR      "information_ratio NOT MEASURED"
#define RISKGOV_REFUSED_PBO     "pbo NOT MEASURED"
#define RISKGOV_REFUSED_MINBTL  "min_btl_years NOT MEASURED"
#define RISKGOV_REFUSED_COST    "cost_bps NOT MEASURED"
#define RISKGOV_REFUSED_CARRIED "largest winner is boundary-closed (carried, not realised)"
#define RISKGOV_REFUSED_CONC    "concentration NOT MEASURED (no realised winner)"

//+------------------------------------------------------------------+
//|  A statistic that may not have been measured. `measured == false` |
//|  means NOT MEASURED — it is NEVER silently read as 0.0, because   |
//|  0.0 would look like a real value and could pass a gate it must   |
//|  fail. The value is meaningful only when `measured` is true.      |
//+------------------------------------------------------------------+
struct RiskGovStat
  {
   bool   measured;   // true only if `value` was actually computed
   double value;      // meaningful only when measured == true
  };

//+------------------------------------------------------------------+
//|  The report the gate judges. The caller fills it from its own     |
//|  tester output or accounting; the header decides nothing about    |
//|  markets. The four required statistics are the ones the Python    |
//|  gate demands; the book evidence is measured by                    |
//|  RiskGovMeasureBook().                                            |
//+------------------------------------------------------------------+
struct RiskGovReport
  {
   // Required statistics — the gate refuses when any one is NOT MEASURED.
   RiskGovStat information_ratio;          // required
   RiskGovStat pbo;                        // required
   RiskGovStat min_btl_years;              // required
   RiskGovStat cost_bps;                   // required (the cost sweep, in bps)
   // Book evidence, filled by RiskGovMeasureBook().
   int         realized_winners;           // strategy-closed winning deals
   int         carried_winners;            // boundary-closed winning deals
   double      largest_winner_pnl;         // net P&L of the single largest winner (any deal)
   bool        largest_winner_carried;     // true if that largest winner was boundary-closed
   double      largest_realized_winner_pnl; // net P&L of the largest realised winner
   double      realized_gross_profit;      // sum of realised winners (concentration denominator)
  };

// Reason the most recent RiskGovGateReason() call produced in this program. RISKGOV_OK when the
// report may be published; otherwise one of the RISKGOV_REFUSED_* names above.
string g_riskGovLastReason = RISKGOV_OK;

// Read the named reason of the most recent gate call in this program.
string RiskGovLastReason()
  {
   return g_riskGovLastReason;
  }

// True when a statistic was actually measured. `measured == false` is NOT MEASURED.
bool RiskGovMeasured(const RiskGovStat &stat)
  {
   return stat.measured;
  }

//+------------------------------------------------------------------+
//|  RiskGovIsBoundaryComment — classify one closing deal.           |
//|                                                                  |
//|  True when a deal's closing comment is the tester's boundary      |
//|  marker ('end of test'). The comment is trimmed and case-folded   |
//|  first, so ' End of Test ' classifies as boundary-closed too. A   |
//|  boundary-closed deal is CARRIED, never realised profit.          |
//+------------------------------------------------------------------+
bool RiskGovIsBoundaryComment(const string comment)
  {
   string c = comment;
   StringTrimLeft(c);
   StringTrimRight(c);
   StringToLower(c);
   return c == RISKGOV_BOUNDARY_COMMENT;
  }

//+------------------------------------------------------------------+
//|  RiskGovGateReason — the publication gate.                       |
//|                                                                  |
//|  Returns RISKGOV_OK ("") only when EVERY required statistic was   |
//|  measured. Otherwise it returns the NAME of the first required    |
//|  statistic that was not. An unmeasured statistic is a REFUSAL,    |
//|  never a pass: the gate never reads an unmeasured value as 0.0.   |
//+------------------------------------------------------------------+
string RiskGovGateReason(const RiskGovReport &report)
  {
   if(!report.information_ratio.measured)
      g_riskGovLastReason = RISKGOV_REFUSED_IR;
   else if(!report.pbo.measured)
      g_riskGovLastReason = RISKGOV_REFUSED_PBO;
   else if(!report.min_btl_years.measured)
      g_riskGovLastReason = RISKGOV_REFUSED_MINBTL;
   else if(!report.cost_bps.measured)
      g_riskGovLastReason = RISKGOV_REFUSED_COST;
   else
      g_riskGovLastReason = RISKGOV_OK;
   return g_riskGovLastReason;
  }

// True only when the gate raised no refusal. A report missing a required statistic is refused.
bool RiskGovMayPublish(const RiskGovReport &report)
  {
   return StringLen(RiskGovGateReason(report)) == 0;
  }

//+------------------------------------------------------------------+
//|  RiskGovTopWinnerIsCarried — the boundary-artifact detector.     |
//|                                                                  |
//|  True when the report's LARGEST winner was closed by the tester   |
//|  boundary rather than by the strategy. A report whose single      |
//|  biggest winner is an un-exited position is not evidence of       |
//|  realised edge. A report with no winner is NOT flagged (there is  |
//|  nothing to flag) — the caller must not read that as a pass.      |
//+------------------------------------------------------------------+
bool RiskGovTopWinnerIsCarried(const RiskGovReport &report)
  {
   if(report.largest_winner_pnl <= 0.0)
      return false;
   return report.largest_winner_carried;
  }

//+------------------------------------------------------------------+
//|  RiskGovConcentration — largest REALISED winner's share of        |
//|  realised gross profit. Returns a RiskGovStat: `measured == false`|
//|  when there is no realised winner, because that share is NOT      |
//|  MEASURED — a refusal, never 0.0 (0.0 would read as 'perfectly    |
//|  diversified').                                                   |
//+------------------------------------------------------------------+
RiskGovStat RiskGovConcentration(const RiskGovReport &report)
  {
   RiskGovStat stat;
   stat.measured = false;
   stat.value    = 0.0;
   if(report.realized_winners <= 0 || report.realized_gross_profit <= 0.0)
      return stat;                       // no realised winner: NOT MEASURED
   stat.value    = report.largest_realized_winner_pnl / report.realized_gross_profit;
   stat.measured = true;
   return stat;
  }

//+------------------------------------------------------------------+
//|  RiskGovMeasureBook — fill the concentration / boundary evidence  |
//|  from two parallel arrays of the closed book:                     |
//|    pnl[i]     net P&L of closed deal i (Profit + Commission + Swap)|
//|    carried[i] true when deal i was closed by the tester boundary   |
//|  A deal is REALISED when carried[i] is false. The largest winner   |
//|  overall and the largest realised winner are tracked separately:   |
//|  the detector needs the former, concentration needs the latter.    |
//|  A losing deal is neither a winner nor gross profit.              |
//+------------------------------------------------------------------+
void RiskGovMeasureBook(RiskGovReport &report, const double &pnl[], const bool &carried[])
  {
   report.realized_winners            = 0;
   report.carried_winners             = 0;
   report.largest_winner_pnl          = 0.0;
   report.largest_winner_carried      = false;
   report.largest_realized_winner_pnl = 0.0;
   report.realized_gross_profit       = 0.0;

   int n = ArraySize(pnl);
   for(int i = 0; i < n; ++i)
     {
      double p = pnl[i];
      if(p <= 0.0)
         continue;                       // a loser is not a winner and not gross profit
      bool isCarried = (i < ArraySize(carried)) ? carried[i] : false;
      if(p > report.largest_winner_pnl)
        {
         report.largest_winner_pnl     = p;
         report.largest_winner_carried = isCarried;
        }
      if(isCarried)
         report.carried_winners += 1;
      else
        {
         report.realized_winners      += 1;
         report.realized_gross_profit += p;
         if(p > report.largest_realized_winner_pnl)
            report.largest_realized_winner_pnl = p;
        }
     }
  }

#endif // RISKGOVERNANCE_MQH
//+------------------------------------------------------------------+
