"""Parse the per-EA multi-year grids into a table plus the EIGHT_BOT_SPEC gate verdicts.

Every number is read from the UTF-16LE .htm reports. Nothing is estimated.
"""
import glob
import html
import os
import re

ROOT = os.path.expanduser("~/knowledge/mql5-bots/docs")
GRIDS = [("Apex_GoldTrend", "multi_year_goldtrend", "XAUUSD H4"),
         ("Apex_VolExpansion", "multi_year_volexpansion", "GBPJPY H1"),
         ("Apex_SessionBreak", "multi_year_sessionbreak", "EURUSD H1 (spec: M15)")]


def cells(path):
    b = open(path, "rb").read()
    t = b.decode("utf-16") if b[:2] in (b"\xff\xfe", b"\xfe\xff") else b.decode("utf-8", "replace")
    for pat, rep in ((r"<script.*?</script>", " "), (r"<style.*?</style>", " ")):
        t = re.sub(pat, rep, t, flags=re.S | re.I)
    t = re.sub(r"</t[dh]>", "\t", t, flags=re.I)
    t = re.sub(r"<[^>]+>", " ", t)
    t = html.unescape(t).replace("\xa0", " ")
    return [re.sub(r"\s+", " ", s).strip() for s in re.split(r"[\t\r\n]+", t) if s.strip()]


def num(s):
    if not s:
        return None
    m = re.search(r"-?\d[\d ]*\.?\d*", s.replace(",", "."))
    return float(m.group(0).replace(" ", "")) if m else None


WANT = ["Total Net Profit", "Profit Factor", "Total Trades", "Gross Profit",
        "Largest profit trade", "Balance Drawdown Maximal", "Sharpe Ratio"]

for ea, sub, label in GRIDS:
    files = sorted(glob.glob(os.path.join(ROOT, sub, "%s_*.htm" % ea)))
    print("=" * 74)
    print(" %s  --  %s   (%d reports)" % (ea, label, len(files)))
    print("=" * 74)
    print("  %-6s %7s %11s %7s %9s %9s" % ("YEAR", "TRADES", "NET", "PF", "1-TRADE%", "MAXDD%"))
    cum = 0.0
    pos = 0
    concs = []
    for f in files:
        yr = re.search(r"_(\d{4})\.htm$", f).group(1)
        c = cells(f)
        rec = {}
        for i, x in enumerate(c):
            k = x.rstrip(":")
            if k in WANT and k not in rec and i + 1 < len(c):
                rec[k] = c[i + 1]
        net = num(rec.get("Total Net Profit")) or 0.0
        gp = num(rec.get("Gross Profit"))
        lpt = num(rec.get("Largest profit trade"))
        dd = rec.get("Balance Drawdown Maximal", "")
        ddpct = (re.search(r"\(([\d.]+)%\)", dd) or [None, None])[1]
        conc = (100.0 * lpt / gp) if (gp and lpt and gp > 0) else None
        if conc is not None:
            concs.append(conc)
        cum += net
        pos += 1 if net > 0 else 0
        print("  %-6s %7s %11.2f %7s %9s %9s" % (
            yr, rec.get("Total Trades", "?"), net, rec.get("Profit Factor", "?"),
            ("%.0f%%" % conc) if conc is not None else "-", ddpct or "-"))
    worst_conc = max(concs) if concs else None
    print("  " + "-" * 62)
    print("  cumulative net: %+.2f USD   |   positive years: %d/%d" % (cum, pos, len(files)))
    print("  Gate 1 (>=4/6 positive): %s" % ("PASS" if pos >= 4 else "FAIL"))
    print("  Gate 3 (largest trade <30%% of gross profit): %s (worst year %s)" % (
        "PASS" if (worst_conc is not None and worst_conc < 30) else "FAIL",
        ("%.0f%%" % worst_conc) if worst_conc is not None else "n/a"))
    print()
