# WAVE_30Y / Y1 — the 6 FX bots over the FULL tester-available horizon

**Unit Y1. What this is:** the 6 FX bots re-measured over the full span the MT5 Strategy Tester
can actually serve — not the 6 years (2019-2024) of the earlier reports, and not the ~9 years the
wave brief assumed.

**Feed, stated once:** MT5 Strategy Tester `Model=1` (**1-minute OHLC, bar-modelled** — *not* a tick feed),
`Leverage=1:1`, deposit **10,000 USD**, `Optimization=0` (no parameter search), `Period` given in
minutes (60=H1, 240=H4). Every run serialized behind `bash ~/knowledge/mt5-install/tester_lock.sh`.
Every number below is read from a per-year `.htm` report on this host; the machine-readable record
is `out/wave_30y/Y1.json` and the raw progress log is `out/wave_30y/Y1_progress.jsonl`.

**No performance claim.** These are measured numbers on a 1-minute-OHLC feed; nothing here is a
claim that any bot is profitable or listable.

---

## 1. The measured horizon — the brief's floor was stale

The brief carried a log line, `EURUSD: history data begins from 2017.05.22`, and inferred a ~9-year
ceiling. **That line was the LOCAL `.hcc` cache floor at the time, not the server's.** The
MetaQuotes-Demo tester downloads M1 history on demand, and when asked for earlier windows it
served them. Measured floors, each backed by the earliest served year's own report:

| symbol | measured first year | bars in that year | ticks | history quality | first year |
|---|---:|---:|---:|---:|---|
| **EURUSD** | **1999** | 6151 | 976631 | 100% | full year |
| **XAUUSD** | **2004** | 714 | 163637 | 97% | PARTIAL first year |
| **GBPJPY** | **1999** | 6081 | 664659 | 100% | full year |

So the FX fleet is measurable over **~28 years (1999-2026)** on EURUSD and GBPJPY, and **23 years
(2004-2026)** on XAUUSD (gold's first served year, 2004, is **partial** — ~714 H4 bars against a
~1,500-bar median year). **A `NO REPORT` year is absence of data, never a losing year.**

### Exclusions (each is NOT a result)

- **`NO REPORT` → MISSING.** The tester returned nothing for that window; it is recorded MISSING,
  never summed, never averaged, never compared against.
- **`bars=0` → NOT MEASURED.** A report the tester emits with `Bars: 0` measures nothing.
  Evidence: XAUUSD **2001** and **2003** returned reports with `bars=0.0` (gold history is absent
  before 2004). They are excluded, not read as flat years.
- **0 trades → NOT MEASURED.** `Apex_QuoteLadder` opened **0 trades in all 28 measured years**
  (with full data — e.g. 6,151 bars in 1999). Its tester net `0.00` is an **empty book**, not a
  P&L; it is reported NOT MEASURED, never 0.

### Where this disagrees with the brief / the task note

The task note stated floors of *EURUSD ~2016, XAUUSD ~2007, GBPJPY ~1999*. **Two of the three are
shallower than what the tester actually served here** (EURUSD 1999, XAUUSD 2004). The measurement
is reported as measured; the divergence is flagged rather than smoothed.

---

## 2. Per-bot results

Per year: **trades**, **net profit (USD)**, **profit factor**, **MaxDD absolute and relative**
(balance *and* equity), over the span each bot's symbol supports. MaxDD is MT5's
`Balance/Equity Drawdown Maximal` — absolute in USD with the relative % in parentheses.

### Apex_FadeExtreme — EURUSD H1

| Year | Trades | Net USD | PF | MaxDD bal (USD) | MaxDD bal % | MaxDD eq (USD) | MaxDD eq % |
|---|---:|---:|---:|---:|---:|---:|---:|
| 1999 | 420 | -1053.88 | 0.71 | 1273.51 | 12.69 | 1286.81 | 12.81 |
| 2000 | 483 | -1509.37 | 0.69 | 1808.58 | 18.09 | 1865.7 | 18.63 |
| 2001 | 547 | -1803.19 | 0.62 | 2052.08 | 20.02 | 2065.88 | 20.13 |
| 2002 | 394 | -1757.45 | 0.53 | 1798.49 | 17.98 | 1855.63 | 18.47 |
| 2003 | 394 | -1684.91 | 0.59 | 1848.8 | 18.26 | 1862.0 | 18.39 |
| 2004 | 446 | -1186.32 | 0.69 | 1208.18 | 12.06 | 1216.58 | 12.13 |
| 2005 | 367 | -152.84 | 0.95 | 717.68 | 6.97 | 727.4 | 7.07 |
| 2006 | 399 | -1084.64 | 0.63 | 1217.59 | 12.02 | 1223.89 | 12.08 |
| 2007 | 429 | -616.08 | 0.71 | 677.84 | 6.74 | 694.64 | 6.89 |
| 2008 | 378 | -471.86 | 0.87 | 681.67 | 6.77 | 751.11 | 7.44 |
| 2009 | 323 | -682.13 | 0.81 | 791.89 | 7.87 | 828.68 | 8.21 |
| 2010 | 355 | -78.09 | 0.98 | 614.14 | 5.97 | 626.72 | 6.08 |
| 2011 | 320 | -405.43 | 0.88 | 1063.8 | 10.52 | 1081.02 | 10.69 |
| 2012 | 413 | -658.32 | 0.75 | 832.47 | 8.32 | 845.58 | 8.46 |
| 2013 | 454 | -26.40 | 0.99 | 386.63 | 3.85 | 390.83 | 3.89 |
| 2014 | 536 | 363.77 | 1.18 | 155.6 | 1.49 | 175.28 | 1.67 |
| 2015 | 430 | 20.85 | 1.01 | 658.98 | 6.5 | 664.66 | 6.55 |
| 2016 | 349 | -500.49 | 0.8 | 684.71 | 6.72 | 775.68 | 7.56 |
| 2017 | 446 | -22.14 | 0.99 | 339.39 | 3.29 | 363.74 | 3.52 |
| 2018 | 385 | -746.76 | 0.69 | 886.85 | 8.8 | 917.55 | 9.09 |
| 2019 | 410 | -122.74 | 0.92 | 343.35 | 3.42 | 355.25 | 3.54 |
| 2020 | 394 | -303.28 | 0.87 | 489.63 | 4.87 | 510.57 | 5.07 |
| 2021 | 518 | -1.71 | 1.0 | 232.88 | 2.32 | 267.9 | 2.66 |
| 2022 | 398 | 200.24 | 1.07 | 367.39 | 3.52 | 454.79 | 4.32 |
| 2023 | 511 | 539.63 | 1.22 | 267.92 | 2.61 | 288.17 | 2.81 |
| 2024 | 448 | 93.03 | 1.05 | 384.43 | 3.78 | 412.2 | 4.04 |
| 2025 | 453 | -325.98 | 0.85 | 631.81 | 6.15 | 659.7 | 6.41 |
| 2026 | 321 | -258.55 | 0.81 | 370.21 | 3.69 | 389.33 | 3.88 |

**Totals over 28 measured years (1999-2026):** net **-14,235.04 USD**, positive years **5/28**, trades **11,721**, worst MaxDD balance **2,052.08 USD (20.02%)**, worst MaxDD equity **2,065.88 USD (20.13%)**.

### Apex_GoldTrend — XAUUSD H4

| Year | Trades | Net USD | PF | MaxDD bal (USD) | MaxDD bal % | MaxDD eq (USD) | MaxDD eq % |
|---|---:|---:|---:|---:|---:|---:|---:|
| 2004 | 47 | -405.14 | 0.75 | 531.19 | 5.25 | 609.96 | 6.0 |
| 2005 | 131 | 275.43 | 1.08 | 635.22 | 6.25 | 655.4 | 6.44 |
| 2006 | 121 | 718.04 | 1.12 | 1115.05 | 9.46 | 1197.79 | 10.11 |
| 2007 | 124 | -520.30 | 0.87 | 833.54 | 8.33 | 939.46 | 9.32 |
| 2008 | 139 | 2276.66 | 1.27 | 848.51 | 7.17 | 946.91 | 7.99 |
| 2009 | 121 | -602.36 | 0.89 | 1247.68 | 11.77 | 1286.79 | 12.14 |
| 2010 | 123 | 341.98 | 1.09 | 399.38 | 3.8 | 439.13 | 4.17 |
| 2011 | 135 | 659.64 | 1.15 | 535.53 | 5.32 | 640.08 | 6.35 |
| 2012 | 119 | -529.06 | 0.86 | 812.93 | 7.98 | 885.92 | 8.64 |
| 2013 | 124 | 6.92 | 1.0 | 844.72 | 7.95 | 1002.6 | 9.3 |
| 2014 | 114 | -454.38 | 0.87 | 647.62 | 6.38 | 724.49 | 7.1 |
| 2015 | 108 | -1141.36 | 0.69 | 1412.86 | 13.76 | 1507.65 | 14.55 |
| 2016 | 115 | -140.35 | 0.96 | 826.08 | 7.92 | 907.45 | 8.65 |
| 2017 | 142 | 368.53 | 1.12 | 434.98 | 4.11 | 466.93 | 4.41 |
| 2018 | 111 | -235.47 | 0.9 | 369.07 | 3.66 | 399.21 | 3.95 |
| 2019 | 132 | -255.00 | 0.92 | 571.41 | 5.6 | 663.63 | 6.46 |
| 2020 | 131 | 335.28 | 1.07 | 625.12 | 5.85 | 701.72 | 6.54 |
| 2021 | 109 | -938.78 | 0.73 | 1194.5 | 11.65 | 1210.05 | 11.78 |
| 2022 | 123 | -39.15 | 0.99 | 768.43 | 7.38 | 842.04 | 8.07 |
| 2023 | 118 | -465.53 | 0.85 | 814.91 | 8.15 | 866.62 | 8.63 |
| 2024 | 127 | 173.63 | 1.05 | 461.31 | 4.59 | 488.27 | 4.86 |
| 2025 | 149 | 2072.98 | 1.52 | 400.27 | 3.7 | 462.67 | 4.25 |
| 2026 | 104 | 509.14 | 1.09 | 758.84 | 6.78 | 897.83 | 8.18 |

**Totals over 23 measured years (2004-2026):** net **2,011.35 USD**, positive years **11/23**, trades **2,767**, worst MaxDD balance **1,412.86 USD (13.76%)**, worst MaxDD equity **1,507.65 USD (14.55%)**.
**MISSING years:** 1999, 2000, 2001, 2002, 2003 — no data served.

### Apex_VolExpansion — GBPJPY H1

| Year | Trades | Net USD | PF | MaxDD bal (USD) | MaxDD bal % | MaxDD eq (USD) | MaxDD eq % |
|---|---:|---:|---:|---:|---:|---:|---:|
| 1999 | 24 | -1685.21 | 0.05 | 1772.19 | 17.72 | 1815.41 | 18.15 |
| 2000 | 8 | -776.19 | 0.0 | 776.19 | 7.76 | 1317.16 | 12.53 |
| 2001 | 16 | -293.83 | 0.4 | 487.3 | 4.87 | 1138.27 | 10.72 |
| 2002 | 12 | -438.75 | 0.03 | 450.56 | 4.51 | 593.63 | 5.86 |
| 2003 | 9 | -421.96 | 0.0 | 421.96 | 4.22 | 445.15 | 4.44 |
| 2004 | 17 | -602.08 | 0.0 | 602.08 | 6.02 | 607.21 | 6.07 |
| 2005 | 6 | 201.38 | 2.19 | 169.65 | 1.7 | 485.89 | 4.58 |
| 2006 | 10 | -234.65 | 0.0 | 234.65 | 2.35 | 275.56 | 2.74 |
| 2007 | 15 | 461.18 | 2.37 | 336.09 | 3.36 | 862.01 | 8.21 |
| 2008 | 1 | 3821.19 | 0.0 | 0.0 | 0.0 | 1331.58 | 9.93 |
| 2009 | 8 | 197.75 | 1.45 | 436.01 | 4.36 | 1198.27 | 10.99 |
| 2010 | 13 | 334.12 | 1.56 | 591.81 | 5.92 | 685.95 | 6.83 |
| 2011 | 26 | -747.10 | 0.14 | 870.76 | 8.71 | 1045.5 | 10.33 |
| 2012 | 2 | 1146.44 | 48.47 | 24.15 | 0.24 | 872.79 | 8.04 |
| 2013 | 15 | 717.98 | 2.03 | 695.78 | 6.96 | 757.29 | 7.53 |
| 2014 | 29 | -315.49 | 0.53 | 672.75 | 6.73 | 779.33 | 7.72 |
| 2015 | 7 | 374.86 | 3.27 | 164.78 | 1.65 | 666.7 | 6.35 |
| 2016 | 1 | 1588.58 | 0.0 | 0.0 | 0.0 | 2079.41 | 15.45 |
| 2017 | 7 | 497.76 | 2.79 | 277.46 | 2.77 | 493.54 | 4.81 |
| 2018 | 38 | -1267.84 | 0.0 | 1267.84 | 12.68 | 1341.67 | 13.32 |
| 2019 | 11 | 473.73 | 2.63 | 291.05 | 2.91 | 774.29 | 7.4 |
| 2020 | 52 | -1432.69 | 0.0 | 1432.69 | 14.33 | 1449.67 | 14.47 |
| 2021 | 1 | 592.93 | 0.0 | 0.0 | 0.0 | 479.44 | 4.46 |
| 2022 | 25 | -671.50 | 0.13 | 773.06 | 7.73 | 1128.61 | 10.95 |
| 2023 | 6 | 793.55 | 4.08 | 257.62 | 2.58 | 438.9 | 3.95 |
| 2024 | 12 | 316.77 | 2.24 | 254.64 | 2.55 | 829.58 | 7.88 |
| 2025 | 21 | -612.83 | 0.0 | 612.83 | 6.13 | 738.05 | 7.3 |
| 2026 | 41 | -599.73 | 0.28 | 837.57 | 8.38 | 875.58 | 8.72 |

**Totals over 28 measured years (1999-2026):** net **1,418.37 USD**, positive years **14/28**, trades **433**, worst MaxDD balance **1,772.19 USD (17.72%)**, worst MaxDD equity **2,079.41 USD (15.45%)**.

### Apex_SessionBreak — EURUSD H1

| Year | Trades | Net USD | PF | MaxDD bal (USD) | MaxDD bal % | MaxDD eq (USD) | MaxDD eq % |
|---|---:|---:|---:|---:|---:|---:|---:|
| 1999 | 186 | -601.90 | 0.71 | 704.67 | 6.98 | 720.19 | 7.12 |
| 2000 | 198 | -592.75 | 0.76 | 825.8 | 8.19 | 852.8 | 8.45 |
| 2001 | 180 | -902.90 | 0.64 | 902.9 | 9.03 | 902.9 | 9.03 |
| 2002 | 179 | -1113.16 | 0.51 | 1155.27 | 11.52 | 1186.87 | 11.82 |
| 2003 | 180 | -341.97 | 0.83 | 499.89 | 4.94 | 520.39 | 5.14 |
| 2004 | 202 | -504.90 | 0.78 | 642.61 | 6.34 | 667.43 | 6.58 |
| 2005 | 201 | -239.95 | 0.86 | 363.19 | 3.63 | 383.19 | 3.83 |
| 2006 | 201 | -226.59 | 0.86 | 386.36 | 3.83 | 399.97 | 3.96 |
| 2007 | 209 | -152.50 | 0.87 | 169.96 | 1.7 | 173.5 | 1.73 |
| 2008 | 211 | -321.05 | 0.87 | 598.06 | 5.93 | 663.18 | 6.57 |
| 2009 | 226 | -280.42 | 0.89 | 485.92 | 4.79 | 516.58 | 5.08 |
| 2010 | 211 | -267.86 | 0.88 | 426.02 | 4.21 | 431.18 | 4.26 |
| 2011 | 216 | -23.61 | 0.99 | 249.96 | 2.45 | 285.0 | 2.78 |
| 2012 | 211 | 333.08 | 1.24 | 168.53 | 1.68 | 184.88 | 1.84 |
| 2013 | 219 | -130.54 | 0.9 | 264.28 | 2.62 | 272.86 | 2.7 |
| 2014 | 213 | -161.04 | 0.84 | 260.32 | 2.58 | 273.05 | 2.71 |
| 2015 | 227 | 25.23 | 1.01 | 317.04 | 3.07 | 331.04 | 3.2 |
| 2016 | 204 | 63.06 | 1.04 | 182.32 | 1.78 | 229.44 | 2.24 |
| 2017 | 213 | 40.23 | 1.03 | 130.24 | 1.3 | 154.48 | 1.54 |
| 2018 | 237 | 29.92 | 1.02 | 212.98 | 2.08 | 222.64 | 2.17 |
| 2019 | 229 | -143.29 | 0.85 | 177.75 | 1.77 | 183.63 | 1.83 |
| 2020 | 227 | 371.13 | 1.28 | 163.68 | 1.6 | 208.64 | 2.03 |
| 2021 | 246 | 3.09 | 1.0 | 248.78 | 2.45 | 257.04 | 2.53 |
| 2022 | 221 | -292.33 | 0.85 | 308.49 | 3.08 | 324.41 | 3.23 |
| 2023 | 237 | -53.84 | 0.96 | 117.76 | 1.17 | 140.8 | 1.4 |
| 2024 | 241 | -249.46 | 0.8 | 361.46 | 3.57 | 372.26 | 3.68 |
| 2025 | 217 | -404.31 | 0.75 | 433.08 | 4.33 | 435.6 | 4.36 |
| 2026 | 180 | -66.20 | 0.92 | 118.98 | 1.19 | 128.64 | 1.28 |

**Totals over 28 measured years (1999-2026):** net **-6,204.83 USD**, positive years **7/28**, trades **5,922**, worst MaxDD balance **1,155.27 USD (11.52%)**, worst MaxDD equity **1,186.87 USD (11.82%)**.

### Apex_ExecutionAC — EURUSD H1

| Year | Trades | Net USD | PF | MaxDD bal (USD) | MaxDD bal % | MaxDD eq (USD) | MaxDD eq % |
|---|---:|---:|---:|---:|---:|---:|---:|
| 1999 | 297 | -1610.74 | 0.03 | 1667.89 | 16.68 | 1720.68 | 17.13 |
| 2000 | 300 | -667.52 | 0.63 | 1821.33 | 18.21 | 2096.86 | 20.35 |
| 2001 | 171 | -762.95 | 0.39 | 1241.36 | 12.41 | 1413.28 | 13.91 |
| 2002 | 75 | 1745.16 | 5.11 | 424.1 | 4.24 | 727.46 | 6.36 |
| 2003 | 24 | 1800.13 | 12.38 | 158.19 | 1.58 | 1058.75 | 9.4 |
| 2004 | 158 | 607.07 | 1.75 | 810.28 | 8.1 | 860.59 | 8.43 |
| 2005 | 266 | -1207.78 | 0.1 | 1337.47 | 13.37 | 1363.97 | 13.62 |
| 2006 | 7 | 1060.34 | 34.14 | 32.0 | 0.32 | 421.78 | 3.87 |
| 2007 | 40 | 1138.40 | 6.35 | 212.65 | 2.13 | 527.18 | 4.65 |
| 2008 | 211 | -211.77 | 0.85 | 1412.12 | 14.12 | 2199.99 | 20.2 |
| 2009 | 168 | 417.39 | 1.48 | 878.64 | 8.79 | 963.14 | 9.55 |
| 2010 | 217 | -519.15 | 0.65 | 1497.26 | 14.97 | 1619.39 | 15.96 |
| 2011 | 133 | -439.44 | 0.1 | 488.2 | 4.88 | 1683.11 | 15.06 |
| 2012 | 85 | 266.89 | 1.45 | 598.22 | 5.98 | 997.02 | 9.59 |
| 2013 | 56 | 426.69 | 2.49 | 286.67 | 2.87 | 650.02 | 6.28 |
| 2014 | 190 | -954.87 | 0.02 | 970.04 | 9.7 | 1153.04 | 11.33 |
| 2015 | 200 | -742.26 | 0.32 | 1098.31 | 10.98 | 1078.44 | 10.77 |
| 2016 | 66 | -322.29 | 0.32 | 475.94 | 4.76 | 1138.55 | 10.68 |
| 2017 | 24 | 1332.90 | 11.25 | 130.07 | 1.3 | 488.11 | 4.27 |
| 2018 | 102 | -436.34 | 0.26 | 588.26 | 5.88 | 1026.94 | 9.84 |
| 2019 | 55 | -175.65 | 0.58 | 416.68 | 4.17 | 531.9 | 5.26 |
| 2020 | 56 | 953.32 | 2.94 | 490.98 | 4.91 | 722.66 | 7.03 |
| 2021 | 138 | -624.78 | 0.13 | 720.09 | 7.2 | 817.4 | 8.11 |
| 2022 | 144 | -321.11 | 0.76 | 1338.06 | 13.38 | 1454.28 | 14.39 |
| 2023 | 32 | 315.17 | 2.59 | 198.43 | 1.98 | 747.57 | 7.09 |
| 2024 | 62 | -514.59 | 0.11 | 575.49 | 5.75 | 727.57 | 7.17 |
| 2025 | 19 | 1359.05 | 11.41 | 130.61 | 1.31 | 509.29 | 4.55 |
| 2026 | 90 | -451.29 | 0.07 | 484.21 | 4.84 | 755.91 | 7.36 |

**Totals over 28 measured years (1999-2026):** net **1,459.98 USD**, positive years **12/28**, trades **3,386**, worst MaxDD balance **1,821.33 USD (18.21%)**, worst MaxDD equity **2,199.99 USD (20.2%)**.

### Apex_QuoteLadder — EURUSD H1

> **NOT MEASURED** — NOT MEASURED (the EA opened 0 trades in every measured year).

| Year | Trades | Net USD | PF | MaxDD bal (USD) | MaxDD bal % | MaxDD eq (USD) | MaxDD eq % |
|---|---:|---:|---:|---:|---:|---:|---:|
| 1999 | 0 | 0.00 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 |
| 2000 | 0 | 0.00 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 |
| 2001 | 0 | 0.00 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 |
| 2002 | 0 | 0.00 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 |
| 2003 | 0 | 0.00 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 |
| 2004 | 0 | 0.00 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 |
| 2005 | 0 | 0.00 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 |
| 2006 | 0 | 0.00 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 |
| 2007 | 0 | 0.00 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 |
| 2008 | 0 | 0.00 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 |
| 2009 | 0 | 0.00 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 |
| 2010 | 0 | 0.00 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 |
| 2011 | 0 | 0.00 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 |
| 2012 | 0 | 0.00 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 |
| 2013 | 0 | 0.00 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 |
| 2014 | 0 | 0.00 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 |
| 2015 | 0 | 0.00 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 |
| 2016 | 0 | 0.00 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 |
| 2017 | 0 | 0.00 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 |
| 2018 | 0 | 0.00 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 |
| 2019 | 0 | 0.00 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 |
| 2020 | 0 | 0.00 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 |
| 2021 | 0 | 0.00 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 |
| 2022 | 0 | 0.00 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 |
| 2023 | 0 | 0.00 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 |
| 2024 | 0 | 0.00 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 |
| 2025 | 0 | 0.00 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 |
| 2026 | 0 | 0.00 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 |

**Totals over 28 measured years (1999-2026):** net **NOT MEASURED**, positive years **0/28**, trades **0**, worst MaxDD balance **n/a**, worst MaxDD equity **n/a**.

---

## 3. Summary table

| Bot | Symbol | TF | Served | Years | Total net USD | Positive years | Trades | Worst MaxDD bal | Worst MaxDD eq |
|---|---|---|---|---:|---:|---:|---:|---:|---:|
| Apex_FadeExtreme | EURUSD | H1 | 1999-2026 | 28 | -14,235.04 | 5/28 | 11,721 | 2,052.08 (20.02%) | 2,065.88 (20.13%) |
| Apex_GoldTrend | XAUUSD | H4 | 2004-2026 | 23 | 2,011.35 | 11/23 | 2,767 | 1,412.86 (13.76%) | 1,507.65 (14.55%) |
| Apex_VolExpansion | GBPJPY | H1 | 1999-2026 | 28 | 1,418.37 | 14/28 | 433 | 1,772.19 (17.72%) | 2,079.41 (15.45%) |
| Apex_SessionBreak | EURUSD | H1 | 1999-2026 | 28 | -6,204.83 | 7/28 | 5,922 | 1,155.27 (11.52%) | 1,186.87 (11.82%) |
| Apex_ExecutionAC | EURUSD | H1 | 1999-2026 | 28 | 1,459.98 | 12/28 | 3,386 | 1,821.33 (18.21%) | 2,199.99 (20.2%) |
| Apex_QuoteLadder | EURUSD | H1 | 1999-2026 | 28 | NOT MEASURED | 0/28 | 0 | n/a | n/a |

---

## 4. Method (the command behind every number)

```
# one pass (serialized):
bash ~/knowledge/mt5-install/tester_lock.sh bash ~/.hermes/cache/scratch/run_pass30y.sh \
     <EA> <SYMBOL> <PERIOD_MINUTES> <FROM> <TO> <OUT.htm>
# the whole grid (skips cached years; a MISSING year is re-run, never read as a loss):
/usr/bin/python3 tools/extend_fx_horizon.py --years 1999 2026
# fold the cached reports into the record (NO tester runs):
/usr/bin/python3 -c "import sys;sys.path.insert(0,'tools');import extend_fx_horizon as E;E.aggregate()"
```
Runner config: `Model=1`, `Period` in **minutes** (60/240), `Deposit=10000`, `Currency=USD`,
`Leverage=1:1`, `Optimization=0`. Reports land in `out/wave_30y/reports/`.

**A harness gotcha, measured:** MT5's tester `Period` takes **minutes**; passing the enum
`16388` (H4) is *silently rejected and falls back to H1*. The first GoldTrend pass was caught
doing exactly that (H1 bars, 131 trades) and was re-run with `Period=240` (H4, ~1,540 bars).

**Reproduction check:** `Apex_VolExpansion` GBPJPY 2019 re-measured **identically** to the older
`docs/multi_year_volexpansion/Apex_VolExpansion_2019.htm` (11 trades, +473.73, PF 2.63), so the
harness reproduces the historical measurement where the deployed binary is unchanged.

---

## 5. What this does and does not say

- **Does:** puts every one of the 6 FX bots on the longest horizon its symbol actually supports,
  with net, PF, MaxDD (absolute *and* relative) and trade counts, all from real tester reports.
- **Does not:** re-tune, re-spec, or re-price anything. The bots' logic was not modified.
- **Does not:** claim any horizon is virgin. 2019-2024 were read by earlier waves; 1999-2018 and
  2025-2026 are newly measured here.
- **Label:** a number from 1999-2026 and a number from 2019-2024 are **different measurements** and
  are never mixed in one column.
