#!/bin/bash
# One MT5 Strategy Tester pass for WAVE_PAIRS / unit T2 (USDCHF).
# USAGE: run_pass_usdchf.sh <EA_NO_EXT> <SYMBOL> <PERIOD_MINUTES> <FROM> <TO> <OUT_HTM>
#
# Feed: Model=1 (1-minute OHLC, bar-modelled) -- NOT tick data. Leverage 1:1, deposit 10,000 USD.
# Must be invoked BEHIND tester_lock.sh:  bash ~/knowledge/mt5-install/tester_lock.sh bash <this> ...
# Exit 75 from the lock means NOT MEASURED (never a bot failure).
set -u
EA="${1:?}"; SYM="${2:?}"; PER="${3:?}"; FROM="${4:?}"; TO="${5:?}"; OUTHTM="${6:?}"

MP="$HOME/Library/Application Support/net.metaquotes.wine.metatrader5/drive_c/Program Files/MetaTrader 5"
WINE="$HOME/Applications/MetaTrader 5.app/Contents/SharedSupport/wine/bin/wine"
export WINEPREFIX="$HOME/Library/Application Support/net.metaquotes.wine.metatrader5"
export WINEDEBUG=-all

# one terminal only; a killed terminal holds memory the next run needs
pkill -9 -f terminal64.exe 2>/dev/null
for _ in $(seq 1 20); do pgrep -f terminal64.exe >/dev/null 2>&1 || break; sleep 1; done
# A SURVIVING wineserver holds the /portable directory, and every pass then exits
# rc=191 with no agent log and NO REPORT. run_pass.sh has this line; these two runners
# were copied from it and dropped it, which is why every pass returned MISSING while
# the identical EA produced reports under run_pass.sh.
pgrep -f wineserver >/dev/null 2>&1 && { pkill -9 -f wineserver 2>/dev/null; sleep 2; }

# STALE REPORT: MT5 caches hard. A leftover report makes a pass print the PREVIOUS result.
rm -f "$MP/T2probe.htm" "$MP/T2probe.png" "$MP/T2probe.gif" 2>/dev/null
rm -rf "$MP"/Tester/Agent-*/logs 2>/dev/null   # per-pass agent logs grow without bound

ini="$MP/../../windows/temp/t2probe.ini"
umask 077
{
  printf '[Tester]\n'
  printf 'Expert=Advisors\\AAH20\\%s.ex5\n' "$EA"
  printf 'Symbol=%s\n' "$SYM"
  printf 'Period=%s\n' "$PER"                 # MINUTES. 60=H1, 240=H4, 1440=D1. An enum is ignored.
  printf 'Model=1\n'
  printf 'FromDate=%s\n' "$FROM"
  printf 'ToDate=%s\n' "$TO"
  printf 'Deposit=10000\n'
  printf 'Currency=USD\n'
  printf 'Leverage=1:1\n'
  printf 'Optimization=0\n'
  printf 'Visual=0\n'
  printf 'Report=T2probe\n'
  printf 'ReplaceReport=1\n'
  printf 'ShutdownTerminal=1\n'
} > "$ini"
chmod 600 "$ini"

# /portable is MANDATORY; /config: MUST be a WINDOWS path.
( cd "$MP" && "$WINE" "$MP/terminal64.exe" /portable "/config:C:\\windows\\temp\\t2probe.ini" \
    >/tmp/t2_run.log 2>&1 )
rc=$?
sleep 2

if [ -f "$MP/T2probe.htm" ]; then
  mkdir -p "$(dirname "$OUTHTM")"
  cp "$MP/T2probe.htm" "$OUTHTM"
  # PRIMARY EVIDENCE for the SNB section: the agent journal carries the REQUESTED sl/tp of every
  # order ("market buy 0.08 USDCHF sl: ... tp: ..."). Without it a report's deal comment cannot be
  # distinguished from the stop the EA asked for.
  _alog=$(ls -t "$MP"/Tester/Agent-*/logs/*.log 2>/dev/null | head -1)
  if [ -n "${_alog:-}" ]; then
    iconv -f UTF-16LE -t UTF-8 "$_alog" > "${OUTHTM%.htm}.journal.log" 2>/dev/null \
      || cp "$_alog" "${OUTHTM%.htm}.journal.log"
  fi
  echo "REPORT $OUTHTM"
else
  echo "NO REPORT (rc=$rc) $EA $SYM period=$PER $FROM..$TO"
  exit 0
fi
