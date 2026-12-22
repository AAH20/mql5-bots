#!/bin/bash
# One MT5 Strategy Tester pass for WAVE_PAIRS / unit T1.
# USAGE: run_pass_pairs.sh <EA_NO_EXT> <SYMBOL> <PERIOD_MINUTES> <FROM> <TO> <OUT_HTM>
#
# Feed: Model=1 (1-minute OHLC, bar-modelled) -- NOT a tick feed. Leverage 1:1, deposit 10,000 USD.
# Must be invoked BEHIND tester_lock.sh:  bash ~/knowledge/mt5-install/tester_lock.sh bash <this> ...
# Exit 75 from the lock means NOT MEASURED (never a bot failure).
#
# SHUTDOWN: `ShutdownTerminal=1`, i.e. the proven shape that produced this programme's US500 grid.
# A faster variant (ShutdownTerminal=0 + kill) was tried and REVERTED: killing terminal64.exe hard
# after every pass left the tester unable to start an agent at all (no line in Tester/logs, every
# cell NO REPORT). State, not the tooling -- the same trap the skill names. The ~55 s clean shutdown
# per pass is the price of a pass that runs.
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
rm -f "$MP/P1probe.htm" "$MP/P1probe.png" "$MP/P1probe.gif" 2>/dev/null
rm -rf "$MP"/Tester/Agent-*/logs 2>/dev/null   # per-pass agent logs grow without bound

ini="$MP/../../windows/temp/p1probe.ini"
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
  printf 'Report=P1probe\n'
  printf 'ReplaceReport=1\n'
  printf 'ShutdownTerminal=1\n'
} > "$ini"
chmod 600 "$ini"

# /portable is MANDATORY; /config: MUST be a WINDOWS path.
( cd "$MP" && "$WINE" "$MP/terminal64.exe" /portable "/config:C:\\windows\\temp\\p1probe.ini" \
    >/tmp/t1_run.log 2>&1 )
rc=$?
sleep 2

if [ -f "$MP/P1probe.htm" ]; then
  mkdir -p "$(dirname "$OUTHTM")"
  cp "$MP/P1probe.htm" "$OUTHTM"
  rm -f "$MP/P1probe.htm" 2>/dev/null
  echo "REPORT $OUTHTM"
else
  echo "NO REPORT (rc=$rc) $EA $SYM period=$PER $FROM..$TO"
fi
exit 0
