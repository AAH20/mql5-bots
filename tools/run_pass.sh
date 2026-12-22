#!/usr/bin/env bash
# Durable in-repo MT5 tester runner for WAVE_30Y / unit Y1.
#
# The wave's original runner lived at ~/.hermes/cache/scratch/run_pass30y.sh, which
# Hermes prunes after 24h. This is the durable copy; its printf block is byte-equivalent
# to that runner's proven block (and to run_f3_pass.sh, which produced F3's verified grids).
#
# BACKSLASH FORM (the trap that cost F3 a smoke run): the printf FORMAT carries ESCAPED
# backslashes, so the EMITTED ini carries SINGLE backslashes:
#   Expert=Advisors\AAH20\<EA>.ex5
#   /config:C:\windows\temp\tester.ini
# A DOUBLED form in the format string emits TWO backslashes and the tester then silently
# falls back to the built-in example EA ("Moving Average") -- that report is NOT the bot.
# Verified by eval-ing this file's own printf block: it emits single backslashes.
#
# Model=1 is 1-minute OHLC (bar-modelled) -- never a tick feed. lev 1:1, 10000 USD.
# Usage: run_pass.sh <EA> <SYMBOL> <PERIOD_NUM> <FROM> <TO> <OUT_HTM_PATH>
set -uo pipefail
EA="${1:?}"; SYM="${2:?}"; PER="${3:?}"; FROM="${4:?}"; TO="${5:?}"; OUT="${6:?}"
MP="$HOME/Library/Application Support/net.metaquotes.wine.metatrader5/drive_c/Program Files/MetaTrader 5"
WINE="$HOME/Applications/MetaTrader 5.app/Contents/SharedSupport/wine/bin/wine"
export WINEPREFIX="$HOME/Library/Application Support/net.metaquotes.wine.metatrader5"
export WINEDEBUG=-all
TAG="$(basename "$OUT" .htm)"
REPORT="Y1R"

pkill -9 -f terminal64.exe 2>/dev/null
for i in $(seq 1 20); do pgrep -f terminal64.exe >/dev/null 2>&1 || break; sleep 2; done
pgrep -f wineserver >/dev/null 2>&1 && { pkill -9 -f wineserver 2>/dev/null; sleep 3; }

rm -f "$MP/${REPORT}.htm" 2>/dev/null
umask 077
{ printf '[Tester]\n'
  printf 'Expert=Advisors\\AAH20\\%s.ex5\n' "$EA"
  printf 'Symbol=%s\n' "$SYM"; printf 'Period=%s\n' "$PER"; printf 'Model=1\n'
  printf 'FromDate=%s\n' "$FROM"; printf 'ToDate=%s\n' "$TO"
  printf 'Deposit=10000\n'; printf 'Currency=USD\n'; printf 'Leverage=1:1\n'
  printf 'Optimization=0\n'; printf 'Visual=0\n'
  printf 'Report=%s\n' "$REPORT"; printf 'ReplaceReport=1\n'; printf 'ShutdownTerminal=1\n'
} > "$MP/../../windows/temp/tester.ini"
chmod 600 "$MP/../../windows/temp/tester.ini"

( cd "$MP" && "$WINE" "$MP/terminal64.exe" /portable \
    "/config:C:\\windows\\temp\\tester.ini" >"/tmp/y1_${TAG}.log" 2>&1 )
sleep 2

if [ -f "$MP/${REPORT}.htm" ]; then
  mkdir -p "$(dirname "$OUT")"
  cp "$MP/${REPORT}.htm" "$OUT"
  echo "REPORT $OUT"
  exit 0
else
  echo "NO_REPORT $TAG"
  exit 4
fi
