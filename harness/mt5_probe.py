"""Can MT5 launch headless under Wine on this host? Decisive, cheap probe.

Writes a minimal config whose only job is to start and immediately shut down, runs
terminal64.exe /config:..., and reports:
  * the process exit code (read un-piped),
  * whether the terminal DATA folder / logs appeared,
  * the MQL5/Logs contents.

macOS has no `timeout`, so the bound is enforced in Python (per the
mql5-headless-compile-macos skill).
"""
import os
import subprocess
import time

PREFIX = os.path.expanduser(
    "~/Library/Application Support/net.metaquotes.wine.metatrader5")
WINE = os.path.expanduser(
    "~/Applications/MetaTrader 5.app/Contents/SharedSupport/wine/bin/wine")
TERMINAL = os.path.join(PREFIX, "drive_c", "Program Files", "MetaTrader 5",
                        "terminal64.exe")
DATA = os.path.join(PREFIX, "drive_c", "Program Files", "MetaTrader 5")

ini_dir = os.path.join(DATA, "config")
os.makedirs(ini_dir, exist_ok=True)
ini = os.path.join(ini_dir, "probe.ini")
with open(ini, "w", newline="\r\n") as fh:
    fh.write("[Common]\n")
    fh.write("Login=\n")
    fh.write("ProxyEnable=0\n")
    fh.write("[Charts]\n")
    fh.write("ProfileLast=default\n")
    fh.write("MaxBars=50000\n")
    fh.write("[Experts]\n")
    fh.write("AllowLiveTrading=0\n")
    fh.write("Enabled=0\n")
    fh.write("[StartUp]\n")
    fh.write("ShutdownTerminal=1\n")

print("terminal exists:", os.path.exists(TERMINAL))
print("config written :", ini)

env = dict(os.environ)
env["WINEPREFIX"] = PREFIX
env["WINEDEBUG"] = "-all"
env["PATH"] = os.path.dirname(WINE) + os.pathsep + env.get("PATH", "")

before_logs = set()
logdir = os.path.join(DATA, "MQL5", "Logs")
if os.path.isdir(logdir):
    before_logs = set(os.listdir(logdir))

t0 = time.time()
try:
    proc = subprocess.run([WINE, TERMINAL, "/config:" + ini],
                          env=env, capture_output=True, text=True, timeout=120)
    print("exit code      :", proc.returncode)
    print("elapsed        : %.1fs" % (time.time() - t0))
    if proc.stdout.strip():
        print("stdout         :", proc.stdout.strip()[:400])
    if proc.stderr.strip():
        print("stderr         :", proc.stderr.strip()[:400])
except subprocess.TimeoutExpired:
    print("TIMED OUT after 120s (terminal did not shut down)")

print("\n--- did the terminal initialise? ---")
print("config dir now :", sorted(os.listdir(ini_dir))[:10])
print("MQL5/Logs      :", os.path.isdir(logdir))
if os.path.isdir(logdir):
    now = set(os.listdir(logdir))
    new = sorted(now - before_logs)
    print("new log files  :", new)
    for name in new[:2]:
        path = os.path.join(logdir, name)
        try:
            with open(path, "r", encoding="utf-16", errors="replace") as fh:
                body = fh.read()
        except Exception:
            with open(path, "r", errors="replace") as fh:
                body = fh.read()
        print("\n--- %s (last 25 lines) ---" % name)
        print("\n".join(body.splitlines()[-25:]))
