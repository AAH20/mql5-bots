#!/bin/bash
# WAVE_PAIRS / T2 driver: the SNB window first (it is the deliverable's core), then the USDCHF span.
# Every tester pass inside run_usdchf.py goes through ~/knowledge/mt5-install/tester_lock.sh.
#
# THE SPAN IS 2010-2026, AND THAT IS A DECLARED CHOICE, NOT THE DATA'S LIMIT.
# USDCHF is served from 1999 (measured: 1999 -> 6,114 bars at 2.21 ticks/bar-minute; 2000 -> 6,210
# bars at 100% quality; 1997/1998 -> 259 bars at 0% quality, a stub). The span stops at 2010 because
# one Wine tester runs at a time on a host shared with unit T1, and a 28-year six-bot grid does not
# fit the wall clock. 1999-2009 is recorded as NOT MEASURED with that reason, never as a loss.
set -u
cd /Users/ahmedhassan/knowledge/mql5-bots || exit 1
LOG=out/wave_pairs/driver.log
echo "=== START $(date -u +%FT%TZ) free=$(df -k /System/Volumes/Data | tail -1 | awk '{print $4}')" >> "$LOG"

echo "--- SNB window $(date -u +%FT%TZ)" >> "$LOG"
/usr/bin/python3 tools/run_usdchf.py --snb >> "$LOG" 2>&1

echo "--- SPAN 2010-2026 $(date -u +%FT%TZ)" >> "$LOG"
/usr/bin/python3 tools/run_usdchf.py --span 2010 2026 >> "$LOG" 2>&1

echo "=== DONE $(date -u +%FT%TZ) free=$(df -k /System/Volumes/Data | tail -1 | awk '{print $4}')" >> "$LOG"
