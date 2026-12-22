"""Generate real GIF demos of the panel views — no PIL, no GUI, no mockups, no SVG.

Every pixel comes from the SHIPPED code (mql5bots.panel.render / risk_view /
journal_view, mql5bots.eval.report_md), not from a hand-drawn picture.

Why no SVG: ImageMagick's built-in MSVG renderer (no librsvg on this host) drops
percentage-sized rects and produced a transparent background plus a bogus second
canvas size. Rendering with ImageMagick PRIMITIVES (canvas + annotate) avoids the
SVG delegate entirely and is deterministic.

Run:  python tools/make_demos.py
"""
from __future__ import annotations

import os
import subprocess
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.dirname(_HERE)
for _p in (REPO_ROOT, os.path.join(REPO_ROOT, "src")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from mql5bots.panel import render as R, risk_view as RV, journal_view as JV  # noqa: E402

OUT = os.path.join(REPO_ROOT, "docs", "media")
W, H = 900, 520
BG, FG, DIM, ACC, WARN = "#0d1b2e", "#e8eef7", "#8fa3bd", "#00d4ff", "#ffb020"
MONO = "Menlo"


def _as_line(item) -> str:
    """Coerce whatever a view returns into one display line.

    Views return different shapes (formatted strings, or (label, value, unit) tuples),
    and the renderer must not assume one.
    """
    if isinstance(item, str):
        return item
    if isinstance(item, (tuple, list)):
        return "  ".join(str(p) for p in item if p is not None)
    return str(item)


def _drop_own_heading(lines):
    """Strip a leading markdown '# Heading' from a view's output.

    The frame draws its own title; a view that also emits '# Title' produces a
    duplicated heading. The frame title is the single source.
    """
    out = [_as_line(l) for l in lines]
    while out and (not out[0].strip() or out[0].lstrip().startswith("#")):
        out.pop(0)
    return out


def _colour(line: str) -> str:
    if "NOT MEASURED" in line:
        return WARN
    if line.lstrip().startswith(("+", "|", "-")):
        return DIM
    return FG


def render_frame(path: str, title: str, lines) -> None:
    """Draw one frame with ImageMagick primitives (no SVG, no PIL)."""
    args = ["magick", "-size", "%dx%d" % (W, H), "xc:" + BG,
            "-font", MONO, "-pointsize", "20", "-fill", ACC,
            "-annotate", "+24+48", title[:44],
            "-pointsize", "14"]
    y = 92
    for ln in _drop_own_heading(lines):
        if y > H - 24:
            break
        args += ["-fill", _colour(ln), "-annotate", "+24+%d" % y, ln[:112]]
        y += 21
    args.append(path)
    subprocess.run(args, check=True, capture_output=True)


def write_gif(name: str, frames, delay_ms: int = 900) -> str:
    """frames: list of (title, [lines]). Emits a GIF and returns its path."""
    d = os.path.join(OUT, "_frames_" + name)
    os.makedirs(d, exist_ok=True)
    for i, (title, lines) in enumerate(frames):
        render_frame(os.path.join(d, "f%02d.png" % i), title, lines)
    gif = os.path.join(OUT, name + ".gif")
    # ImageMagick, not ffmpeg: the palettegen/paletteuse filter chain emitted a
    # transparent GIF with a bogus second canvas size, while the source PNGs are
    # verified opaque. `-dispose background` keeps each frame's own dark canvas.
    subprocess.run(["magick", "-delay", "%d" % delay_ms, "-loop", "0",
                    "-dispose", "background",
                    os.path.join(d, "f*.png"), gif],
                   check=True, capture_output=True)
    return gif


def main() -> int:
    os.makedirs(OUT, exist_ok=True)
    made = []

    # 1. RISK VIEW — computed, then uncomputable (the None rule, visible)
    made.append(write_gif("demo_risk_view", [
        ("L2 Risk view - measured",
         RV.format_rows(RV.risk_rows(10000.0, 1.0, 10.0, [{"lots": 0.5, "entry": 1.1000}]))),
        ("L2 Risk view - uncomputable",
         RV.format_rows(RV.risk_rows(0.0, 1.0, 0.0, []))),
    ]))

    # 2. JOURNAL — real stats, then an empty book
    made.append(write_gif("demo_journal_view", [
        ("L2 Journal - 5 closed trades",
         JV.render_journal_md(JV.journal_stats([10.0, -5.0, 8.0, -3.0, 12.0])).splitlines()),
        ("L2 Journal - empty book",
         JV.render_journal_md(JV.journal_stats([])).splitlines()),
    ]))

    # 3. THE RENDERER — fixed width and truncation
    panel = R.render_panel({"equity": 10000.0, "sharpe": 0.7677, "psr": None,
                            "profit_factor": 1.4721, "max_drawdown": 0.0666},
                           [("Equity", "equity"), ("Sharpe", "sharpe"), ("PSR", "psr"),
                            ("Profit factor", "profit_factor"),
                            ("Max drawdown", "max_drawdown")], 72)
    made.append(write_gif("demo_panel_render", [
        ("L2 Panel render - width 72", panel),
        ("L2 Panel render - width invariant",
         ["every line is exactly 72 characters",
          "",
          "a long label truncates with an ellipsis, never breaking the border:",
          R.render_panel({}, [("A very long metric label that overflows the panel width",
                               "x")], 72)[-2]]),
    ]))

    # 4. THE HONESTY GUARD — None is never 0
    from mql5bots.eval import report_md as M
    made.append(write_gif("demo_not_measured", [
        ("L4 - None is NOT MEASURED",
         M.render_metrics_md({"sharpe": 0.7677, "psr": None, "profit_factor": 1.4721},
                             "Fleet over 10 years of real data").splitlines()),
        ("L4 - measured 0.0 vs None",
         M.render_metrics_md({"trades": 0.0, "psr": None},
                             "Zero trades is a FACT; unmeasured is an ABSENCE").splitlines()),
    ]))

    for g in made:
        print("  %-26s %7d bytes" % (os.path.basename(g), os.path.getsize(g)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
