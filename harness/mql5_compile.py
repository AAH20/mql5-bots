"""Compile one .mq5 with MetaEditor, preserving the log so a silent failure is readable.

Follows the mql5-headless-compile-macos skill:
  * MetaEditor wants a WINDOWS path -> winepath -w
  * the log is UTF-16LE
  * the exit code LIES; success = the log's "Result: N errors" AND a fresh .ex5
  * macOS has no `timeout`, so the bound is Python's
"""
import os
import subprocess
import sys
import time

PREFIX = os.path.expanduser(
    "~/Library/Application Support/net.metaquotes.wine.metatrader5")
WINE = os.path.expanduser(
    "~/Applications/MetaTrader 5.app/Contents/SharedSupport/wine/bin/wine")
ME = os.path.join(PREFIX, "drive_c", "Program Files", "MetaTrader 5",
                  "metaeditor64.exe")

env = dict(os.environ)
env["WINEPREFIX"] = PREFIX
env["WINEDEBUG"] = "-all"
env["PATH"] = os.path.dirname(WINE) + os.pathsep + env.get("PATH", "")


def win_path(p):
    r = subprocess.run([WINE, "winepath", "-w", p], env=env,
                       capture_output=True, text=True, timeout=60)
    return r.stdout.strip()


def compile_one(mq5, log):
    if os.path.exists(log):
        os.remove(log)
    wp = win_path(mq5)
    wl = win_path(log)
    print("compiling:", wp)
    print("log      :", wl)
    t0 = time.time()
    try:
        proc = subprocess.run([WINE, ME, "/compile:" + wp, "/log:" + wl],
                              env=env, capture_output=True, text=True, timeout=120)
        print("exit code:", proc.returncode, "(NOT the verdict — the log is)")
    except subprocess.TimeoutExpired:
        print("TIMED OUT after 120s")
        return None
    print("elapsed  : %.1fs" % (time.time() - t0))

    if not os.path.exists(log):
        print("NO LOG WRITTEN -> MetaEditor never compiled")
        return None
    raw = open(log, "rb").read()
    for enc in ("utf-16", "utf-8", "latin-1"):
        try:
            txt = raw.decode(enc)
            if "Result" in txt or "error" in txt.lower() or "compile" in txt.lower():
                print("log decoded as", enc)
                break
        except Exception:
            continue
    else:
        txt = raw.decode("latin-1", "replace")
    lines = [l.rstrip("\r") for l in txt.splitlines() if "generating code" not in l]
    print("\n--- log (%d lines after filtering) ---" % len(lines))
    for l in lines[-40:]:
        print("  ", l)
    return txt


if __name__ == "__main__":
    mq5 = sys.argv[1]
    log = sys.argv[2] if len(sys.argv) > 2 else "/tmp/mql5_compile.log"
    compile_one(mq5, log)
    ex5 = mq5[:-4] + ".ex5"
    print("\n--- artifact check ---")
    print("ex5 path :", ex5)
    print("ex5 exists:", os.path.exists(ex5),
          "| bytes:", os.path.getsize(ex5) if os.path.exists(ex5) else 0)
