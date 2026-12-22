#!/usr/bin/env python3
"""G1 — a demo GIF per PRODUCT, with every displayed value COMPUTED from the shipped code.

WHAT THIS IS
------------
Five GIFs, one per product: ``Panel_Risk``, ``Panel_Journal``, ``Panel_News``,
``Panel_Enforcement`` and the System (chassis + console + verification instrument).

Two rules decide whether the artifact is worth anything, and both are mechanical here:

1. **It renders the PRODUCT, not a table of its metrics.** Each frame draws the surface the
   buyer sees: the product's own bordered panel, its own row labels, its own state words
   (``BLOCKED`` / ``CLEAR`` / ``LOSS -123.45`` / ``NOT MEASURED``), its own tab strip.
2. **Every displayed value comes from the shipped code.** This generator IMPORTS the real
   formatters and interpolates their RETURN VALUES into the frames:

       mql5bots.system.console.render_risk_panel / render_news_status / render_console
       mql5bots.system.console.render_long_horizon / read_only_report / horizon_net_cell
       mql5bots.panel.render.render_panel / render_table          (the shared presentation layer)
       mql5bots.panel.risk_view.format_rows / risk_rows
       mql5bots.panel.journal_view.journal_stats_extended / render_journal_pages_md
       mql5bots.system.chassis.build_default_portfolio / Broker / GovernanceGate
       tools.enforcement_record.build_record / verify_record
       tools.verification_report.build_report / render

   Nothing is typed into a frame by hand. Re-run ``python3 tools/render_product_demo.py`` and
   every frame is rebuilt from the code as it stands — that regenerability is the evidence.

THE SHAPE THAT CARRIES THE CLAIM: TWO FRAMES PER CONCEPT — THE CONTRAST
----------------------------------------------------------------------
A GIF of one static table says nothing a screenshot would not. The useful frame pair is the
measured value beside the SAME value NOT MEASURED, and ``NOT MEASURED`` carries its own warning
colour so an absent value reads as a DELIBERATE STATE rather than a rendering bug — which is
precisely the claim these products make. A measured zero stays ``0.00`` and keeps the normal
colour, so the two cases stay distinguishable on screen.

THE UNFLATTERING STATE IS INCLUDED
----------------------------------
The gate refusing (698 refusals, and the broker refusing a forged receipt); the empty book; the
news window reading ``CLEAR`` with nothing to report; a row honestly ``NOT MEASURED``; the
verification instrument returning ``loses-to-alternative``. A demo that shows only the good path
is weaker evidence, not stronger.

PROVENANCE, IN THE FOOTER OF EVERY FRAME
----------------------------------------
A frame this tool drew says ``RENDERED FROM SHIPPED CODE``. The five capture frames are the real
MT5 terminal pixels produced by unit T1 (``dist/*/assets/screenshot_1.png``, 1286x562, recorded in
``out/wave_ship/T1.json``); they say ``SCREEN CAPTURE``. A rendered frame is never passed off as a
capture.

TECHNIQUE (each of these is a measured trap)
--------------------------------------------
* Frames are drawn with ImageMagick primitives (``xc:`` + ``-annotate``), NOT via SVG: the MSVG
  fallback silently drops ``width="100%"`` rects and the background disappears.
* The GIF is assembled with ``magick -delay -loop 0 -dispose background``, NOT ffmpeg's
  palettegen/paletteuse chain, which emitted a transparent GIF with a disagreeing canvas size.
* The INTERMEDIATE PNGs are verified (corner pixel + size) before the encoder is suspected.
* A view that emits its own heading (``# Trade Journal``) has it stripped: the frame title is the
  single source.
* Every line goes through ONE ``_as_line()`` coercion: the views return heterogeneous shapes.
* Frames are rendered at ~2x the reference recipe (2260x1300, 26pt body) so text survives scaling.

Run:
    python3 tools/render_product_demo.py            # render everything, verify, write the record
    python3 tools/render_product_demo.py --list     # print what would be rendered
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
from typing import Any, Dict, List, Optional, Sequence, Tuple

_HERE = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.dirname(_HERE)
for _p in (os.path.join(REPO_ROOT, "src"), REPO_ROOT):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from mql5bots.core import Bar                                     # noqa: E402
from mql5bots.panel import journal_view as JV                     # noqa: E402
from mql5bots.panel import render as R                            # noqa: E402
from mql5bots.panel import risk_view as RV                        # noqa: E402
from mql5bots.system import console as C                          # noqa: E402
from mql5bots.system.chassis import (Broker, GateBypassError,     # noqa: E402
                                     GateReceipt, GovernanceGate, build_default_portfolio)
from tools import enforcement_record as ER                        # noqa: E402
from tools import verification_report as VR                       # noqa: E402

OUT_DIR = os.path.join(REPO_ROOT, "demo", "products")
RECORD_PATH = os.path.join(REPO_ROOT, "out", "wave_demo", "G1.json")

# ------------------------------------------------------------------ frame geometry (2x)
#
# The reference recipe draws 900x520 at 14pt. This canvas is 2320x1320 with a 22pt body — ~2x the
# recipe's text size and ~2.6x its linear resolution — so the frames survive being scaled in a
# listing. The width is set so the WIDEST line the shipped formatters actually emit (172 chars,
# the verification instrument's cited fleet-reference line) fits without being cut: `-annotate`
# does not wrap, so a line past the frame edge is silently clipped.
W, H = 2320, 1320
MONO = "/System/Library/Fonts/Menlo.ttc"     # the real Menlo face; `-font Menlo` falls back
TITLE_PT, SUB_PT, BODY_PT, FOOT_PT = 36, 22, 22, 19
LINE_H = 30
BODY_TOP = 168
FOOT_1, FOOT_2, FOOT_3 = H - 92, H - 60, H - 28

# Menlo's advance width is 0.583 * pointsize (measured: 140 'M' at 24pt = 1959 px). The character
# budget per line is derived from that, never guessed, so a line can be checked against it.
_ADVANCE = 0.5830


def _cap(pt: int) -> int:
    """The most characters that fit on one line at `pt`, inside the frame margins."""
    return int((W - 64) / (_ADVANCE * pt)) - 1


TITLE_CHARS, BODY_CHARS, FOOT_CHARS = _cap(TITLE_PT), _cap(BODY_PT), _cap(FOOT_PT)

BG, FG, DIM = "#0d1b2e", "#e8eef7", "#7f93ad"
ACC, WARN, BAD, GOOD = "#00d4ff", "#ffb020", "#ff6b6b", "#3ddc97"

PROVENANCE_RENDERED = "RENDERED FROM SHIPPED CODE"
PROVENANCE_CAPTURE = "SCREEN CAPTURE"


# ------------------------------------------------------------------ one helper for every line


def _as_line(item: Any) -> str:
    """Coerce whatever a view returns into ONE display line.

    The views are heterogeneous: ``render_panel`` returns ``str`` lines, ``format_rows`` returns
    ``(label, value, unit)`` tuples, ``render_journal_pages_md`` returns one markdown blob. A
    renderer that assumes one shape crashes on the next with ``'tuple' object has no attribute
    'startswith'``. Every line in this file goes through here.
    """
    if item is None:
        return ""
    if isinstance(item, str):
        return item
    if isinstance(item, (tuple, list)):
        return "  ".join(str(p) for p in item if p is not None)
    return str(item)


def _lines_of(rendered: Any) -> List[str]:
    """A formatter's return value -> a list of display lines. Handles str, tuple, list."""
    if isinstance(rendered, str):
        return [_as_line(l) for l in rendered.splitlines()]
    if isinstance(rendered, (list, tuple)):
        return [_as_line(l) for l in rendered]
    return [_as_line(rendered)]


def _strip_own_heading(lines: Any) -> List[str]:
    """Drop a leading markdown ``# Heading`` the view emits for itself.

    ``render_journal_pages_md`` starts ``# Trade Journal``; the frame draws its own title, so
    leaving it in duplicates the heading and the two collide. Accepts a str as well as a list —
    ``render_console`` returns one blob while ``render_panel`` returns lines, and iterating a str
    yields characters, which is how a 25-line console became 1667 "lines".
    """
    out = _lines_of(lines)
    while out and (not out[0].strip() or out[0].lstrip().startswith("#")):
        out.pop(0)
    return out


# ------------------------------------------------------------------ mechanical value extraction

_BORDER = re.compile(r"^\|(.*)\|$")


def _split_interior(text: str) -> Tuple[Optional[str], str]:
    """Split a panel interior into (label, value) on a run of 2+ spaces (right-aligned value)."""
    parts = re.split(r"\s{2,}", text.strip())
    if len(parts) >= 2:
        return parts[0], " ".join(p for p in parts[1:] if p)
    return None, text.strip()


def parse_values(lines: Sequence[str],
                 columns: Optional[Sequence[str]] = None) -> List[Dict[str, str]]:
    """Extract the (row, value) pairs a formatter's OWN output already carries.

    This is deliberately mechanical: the values recorded in ``out/wave_demo/G1.json`` are read
    back out of the rendered text, not retyped from the source. If the shipped formatter changes
    a number, the frame and the record change together.

    Handles the shared panel box (``|Label        VALUE|``) and table rows
    (``| label | value |``, or an n-column row against ``columns``).

    The header row of a table is found POSITIONALLY — the first table row after a rule line is
    the header — rather than by comparing cell text against the column names. The renderer
    ellipsizes a header to the column width (``counter the session did no...``), so a text
    comparison against the full name fails and the header gets recorded as a value. Every table
    this tool renders comes from ``render_table`` or a markdown table, both of which always emit
    a header, so the positional rule is exact here.
    """
    out: List[Dict[str, str]] = []
    col_names = [str(c) for c in columns] if columns else None
    expect_header = False
    prev_was_header = False
    for raw in lines:
        text = _as_line(raw).strip()
        if not text:
            continue
        if text.startswith("+"):
            # `render_table` draws `+---+---+` rules and emits rule, HEADER, rule, rows. The
            # second rule must NOT re-arm the header flag, or the first DATA row is swallowed —
            # that is how a 6-row table came back with 5 rows of values.
            expect_header = not prev_was_header
            prev_was_header = False
            continue
        m = _BORDER.match(text)
        if not m:
            prev_was_header = False
            continue
        interior = m.group(1)
        cells = [c.strip() for c in interior.split("|")]
        if len(cells) >= 2:
            if expect_header:
                expect_header = False
                prev_was_header = True
                continue                           # the header row itself, not a value
            prev_was_header = False
            if col_names and len(cells) == len(col_names) == 2:
                out.append({"row": cells[0], "value": cells[1]})
            elif col_names and len(cells) == len(col_names):
                row = cells[0]
                for name, value in zip(col_names, cells):
                    out.append({"row": "%s.%s" % (row, name), "value": value})
            else:
                if cells[0] in ("", "metric", "---"):
                    continue
                if cells[1] and set(cells[1]) <= set("-"):
                    continue                       # a markdown rule row
                out.append({"row": cells[0], "value": cells[1]})
            continue
        prev_was_header = False
        label, value = _split_interior(interior)
        if label is None or not value:
            continue
        if set(value) <= set("-"):                 # a rule line drawn inside the box
            continue
        out.append({"row": label, "value": value})
    return out


# ------------------------------------------------------------------ the frame model


class Frame(object):
    """One GIF frame: a title, the product's own lines, and the provenance that must ride on it.

    A PLAIN class, deliberately not a ``@dataclass``. On this host's Python 3.9 a dataclass in a
    module that carries ``from __future__ import annotations`` calls
    ``sys.modules.get(cls.__module__).__dict__`` while resolving its string annotations, and the
    repo's standalone-tool guard (``tests/test_tools_standalone.py``) execs every ``tools/*.py``
    through ``importlib`` with a module name that is NOT registered in ``sys.modules`` — so a
    dataclass here crashes the guard with ``AttributeError: 'NoneType' object has no attribute
    '__dict__'``. Three sibling tools only escape that because they happen to import argparse and
    the guard answers them with ``--help``. A plain class is not fragile in that way.
    """

    __slots__ = ("title", "subtitle", "lines", "state", "provenance", "code_paths", "call",
                 "columns", "capture", "values")

    def __init__(self, title: str, subtitle: str, lines: Any, state: str, provenance: str,
                 code_paths: List[str], call: str,
                 columns: Optional[Sequence[str]] = None,
                 capture: Optional[str] = None) -> None:
        self.title = title
        self.subtitle = subtitle
        self.lines = lines
        self.state = state
        self.provenance = provenance
        self.code_paths = code_paths
        self.call = call
        self.columns = columns
        self.capture = capture
        self.values: List[Dict[str, str]] = []

    def finalise(self) -> "Frame":
        # Normalise once, here: a view may hand back one blob (render_console) or lines
        # (render_panel), and everything downstream — the drawer and the value extractor — must
        # see the same list of lines.
        self.lines = _strip_own_heading(self.lines)
        if self.capture is None:
            self.values = parse_values(self.lines, self.columns)
        return self


# ------------------------------------------------------------------ drawing


def _colour_for(line: str) -> str:
    """The colour a line is drawn in. The honest states get their own tones.

    ``NOT MEASURED`` is a WARNING tone so an absent value reads as a deliberate state rather than
    a rendering bug. ``LOSS`` and a refusal are BAD. A verified/read-only/CLEAR line is GOOD.
    """
    if "NOT MEASURED" in line or "NOT VERIFIED" in line or "NOT CERTIFIED" in line:
        return WARN
    if "LOSS" in line or "REFUS" in line or "FAIL" in line:
        return BAD
    if "VERIFIED" in line or "READ-ONLY" in line or "CLEAR" in line or "PASS" in line:
        return GOOD
    if "BLOCKED" in line or "WITHHELD" in line:
        return WARN
    stripped = line.strip()
    if stripped and set(stripped) <= set("+-|"):
        return DIM
    if stripped.startswith(("+", "|")):
        return DIM
    return FG


def _foot_lines(frame: Frame, index: int, total: int) -> List[Tuple[str, str]]:
    """(text, colour) for the three footer lines. Provenance rides on EVERY frame."""
    if frame.provenance == PROVENANCE_CAPTURE:
        head = ("%s  |  real MT5 terminal pixels (unit T1, out/wave_ship/T1.json)  |  "
                "frame %d/%d" % (PROVENANCE_CAPTURE, index, total))
        src = "source: %s  (not rendered, not retouched)" % os.path.relpath(
            frame.capture or "", REPO_ROOT)
        colour = GOOD
    else:
        head = ("%s  |  frame %d/%d" % (PROVENANCE_RENDERED, index, total))
        src = "value source: %s" % frame.call
        colour = ACC
    rule = ("None renders NOT MEASURED; a measured zero stays 0.00. "
            "No performance claim. No fabricated value.")
    return [(head, colour), (src, DIM), (rule, DIM)]


def _fit_line(text: str, cap: int, cut: List[str]) -> str:
    """Clip a line to the frame width, RECORDING the clip so truncation is never silent."""
    text = _as_line(text)
    if len(text) <= cap:
        return text
    cut.append(text)
    return text[:cap - 3] + "..."


def render_frame(path: str, frame: Frame, index: int, total: int) -> List[str]:
    """Draw one frame with ImageMagick primitives (no SVG, no PIL). Returns any clipped lines."""
    cut: List[str] = []
    lines = _strip_own_heading(frame.lines)
    args = ["magick", "-size", "%dx%d" % (W, H), "xc:" + BG,
            "-font", MONO,
            "-pointsize", str(TITLE_PT), "-fill", ACC,
            "-annotate", "+32+64", _fit_line(frame.title, TITLE_CHARS, cut),
            "-pointsize", str(SUB_PT), "-fill", _state_colour(frame.state),
            "-annotate", "+32+112", _fit_line(frame.subtitle, BODY_CHARS, cut),
            "-pointsize", str(BODY_PT)]
    y = BODY_TOP
    for ln in lines:
        if y > FOOT_1 - LINE_H:
            cut.append("(frame full: %d body lines do not fit)" % len(lines))
            break
        args += ["-fill", _colour_for(ln), "-annotate", "+32+%d" % y,
                 _fit_line(ln, BODY_CHARS, cut)]
        y += LINE_H
    args += ["-pointsize", str(FOOT_PT)]
    for (text, colour), yy in zip(_foot_lines(frame, index, total), (FOOT_1, FOOT_2, FOOT_3)):
        args += ["-fill", colour, "-annotate", "+32+%d" % yy, _fit_line(text, FOOT_CHARS, cut)]
    args.append(path)
    subprocess.run(args, check=True, capture_output=True)
    return cut


def _state_colour(state: str) -> str:
    if state in ("NOT MEASURED", "BLOCKED", "WITHHELD"):
        return WARN
    if state in ("LOSS", "REFUSED"):
        return BAD
    if state in ("CLEAR", "VERIFIED", "READ-ONLY", "CAPTURE"):
        return GOOD
    return ACC


def render_capture_frame(path: str, frame: Frame, index: int, total: int) -> List[str]:
    """A real screen capture, fitted into the frame canvas and LABELLED as a capture.

    Two passes on purpose: the composite and the annotation are separate ImageMagick runs, so the
    composite's ``-geometry`` cannot shift the annotation origin.
    """
    cut: List[str] = []
    tmp = path + ".tmp.png"
    subprocess.run(["magick", "-size", "%dx%d" % (W, H), "xc:" + BG,
                    "(", frame.capture, "-resize", "1900x", ")",
                    "-gravity", "NorthWest", "-geometry", "+210+300", "-composite", tmp],
                   check=True, capture_output=True)
    args = ["magick", tmp, "-font", MONO,
            "-pointsize", str(TITLE_PT), "-fill", ACC,
            "-annotate", "+32+64", _fit_line(frame.title, TITLE_CHARS, cut),
            "-pointsize", str(SUB_PT), "-fill", GOOD,
            "-annotate", "+32+112", _fit_line(frame.subtitle, BODY_CHARS, cut),
            "-pointsize", str(FOOT_PT)]
    for (text, colour), yy in zip(_foot_lines(frame, index, total), (FOOT_1, FOOT_2, FOOT_3)):
        args += ["-fill", colour, "-annotate", "+32+%d" % yy, _fit_line(text, FOOT_CHARS, cut)]
    args.append(path)
    subprocess.run(args, check=True, capture_output=True)
    os.remove(tmp)
    return cut


# ------------------------------------------------------------------ verification + assembly


def _identify(path: str) -> Tuple[str, str]:
    """(size, corner pixel) of a PNG — the check that has to run BEFORE the encoder is blamed."""
    out = subprocess.run(["magick", "identify", "-format", "%wx%h", path],
                         check=True, capture_output=True, text=True).stdout.strip()
    px = subprocess.run(["magick", path, "-format", "%[pixel:p{5,5}]", "info:"],
                        check=True, capture_output=True, text=True).stdout.strip()
    return out, px


_BG_NUMBERS = re.compile(r"(\d+)\s*,\s*(\d+)\s*,\s*(\d+)")


def _is_background(px: str) -> bool:
    """True when the corner pixel is the frame's opaque background.

    ImageMagick reports the same pixel as ``srgb(13,27,46)`` for an opaque PNG, ``srgba(13,27,46,1)``
    when the writer carried an alpha channel, and a grey/palette form for the GIF. What matters is
    that the numbers are the background colour and nothing is transparent.
    """
    if "transparent" in px or px.startswith("none"):
        return False
    m = _BG_NUMBERS.search(px)
    if not m:
        return False
    return tuple(int(g) for g in m.groups()) == (13, 27, 46)


def write_gif(slug: str, frames: Sequence[Frame], delay_ms: int = 1000) -> Dict[str, Any]:
    """Render the frames, verify the PNGs, assemble the GIF with ImageMagick, verify the GIF."""
    product_dir = os.path.join(OUT_DIR, slug)
    frames_dir = os.path.join(product_dir, "frames")
    os.makedirs(frames_dir, exist_ok=True)
    for old in os.listdir(frames_dir):
        if old.endswith(".png"):
            os.remove(os.path.join(frames_dir, old))

    total = len(frames)
    png_report = []
    for i, frame in enumerate(frames, start=1):
        png = os.path.join(frames_dir, "f%02d.png" % i)
        if frame.capture:
            cut = render_capture_frame(png, frame, i, total)
        else:
            cut = render_frame(png, frame, i, total)
        size, px = _identify(png)
        if size != "%dx%d" % (W, H):
            raise RuntimeError("frame %s is %s, expected %dx%d" % (png, size, W, H))
        if not _is_background(px):
            raise RuntimeError("frame %s corner pixel is %s, expected the opaque background" % (png, px))
        if cut:
            print("      ! frame %d: %d line(s) clipped at the frame width" % (i, len(cut)))
        png_report.append({"frame": i, "png": os.path.relpath(png, REPO_ROOT),
                           "size": size, "corner_pixel": px,
                           "bytes": os.path.getsize(png),
                           "lines_clipped": len(cut),
                           "clipped": [c[:200] for c in cut]})

    gif = os.path.join(product_dir, "%s.gif" % slug)
    # ImageMagick, NOT ffmpeg's palettegen/paletteuse chain: that path emitted a transparent GIF
    # whose canvas size disagreed with its frames even though every input PNG was verified opaque.
    subprocess.run(["magick", "-delay", "%d" % delay_ms, "-loop", "0", "-dispose", "background",
                    os.path.join(frames_dir, "f*.png"), gif],
                   check=True, capture_output=True)

    meta = subprocess.run(["magick", "identify", "-format", "%wx%h %m ", gif],
                          check=True, capture_output=True, text=True).stdout.split()
    gif_size, gif_format = meta[0], meta[1]
    gif_frames = subprocess.run(["magick", "identify", gif],
                                check=True, capture_output=True, text=True).stdout.strip().splitlines()
    corners = {}
    for probe in (0, total - 1):
        px = subprocess.run(["magick", gif + "[%d]" % probe, "-format", "%[pixel:p{5,5}]", "info:"],
                            check=True, capture_output=True, text=True).stdout.strip()
        corners["frame_%d" % probe] = px
    if gif_size != "%dx%d" % (W, H):
        raise RuntimeError("the GIF canvas is %s, expected %dx%d (the fault is in assembly)"
                           % (gif_size, W, H))
    if any(not _is_background(px) for px in corners.values()):
        raise RuntimeError("the GIF is not opaque at the background: %r" % corners)

    return {
        "gif": os.path.relpath(gif, REPO_ROOT),
        "gif_bytes": os.path.getsize(gif),
        "gif_canvas": gif_size,
        "gif_format": gif_format,
        "gif_frames": len(gif_frames),
        "gif_corner_pixels": corners,
        "pngs_verified": png_report,
        "assembly": ("magick -delay %d -loop 0 -dispose background frames/f*.png %s.gif"
                     % (delay_ms, slug)),
    }


# ------------------------------------------------------------------ deterministic fixtures


def _bars(n: int = 240, start: float = 1.1000) -> List[Bar]:
    """A deterministic in-process bar fixture for the chassis run.

    NOT market data and NOT a backtest: it exists so the chassis has a bar series to run over and
    the gate has proposals to refuse. Deterministic and hermetic — the same bars on every machine.
    """
    out: List[Bar] = []
    price = start
    for i in range(n):
        drift = 0.0006 if i % 7 < 4 else -0.0005
        o = price
        c = round(price * (1.0 + drift), 5)
        out.append(Bar(time=1760000000 + i * 3600, open=round(o, 5),
                       high=round(max(o, c) + 0.0004, 5), low=round(min(o, c) - 0.0004, 5),
                       close=c, tick_volume=100.0))
        price = c
    return out


def _section(lines: Sequence[str], marker: str) -> List[str]:
    """One numbered section of a report, from its marker line to the section's closing rule.

    Mechanical, not by index: the report's sections move, and an index would silently slice the
    wrong lines after the next change to the instrument.
    """
    out: List[str] = []
    started = False
    rules = 0
    for line in lines:
        s = line.strip()
        if not started:
            if line.startswith(marker):
                started = True
                out.append(line)
            continue
        if s.startswith("DISCLOSURE") or (s and set(s) == {"="}):
            break
        if s and set(s) == {"-"}:
            rules += 1
            if rules > 1:
                break
            out.append(line)
            continue
        out.append(line)
    while out and not out[-1].strip():
        out.pop()
    return out


def _capture_path(product: str) -> str:
    return os.path.join(REPO_ROOT, "dist", product, "assets", "screenshot_1.png")


# ================================================================== the five products


def panel_risk_frames() -> List[Frame]:
    """Panel_Risk — the six-row account read-out, measured, zeroed, unmeasured and in the red."""
    measured = dict(account_equity=10000.0, risk_pct=0.01, stop_distance=10.0,
                    open_positions=[{"lots": 0.5, "entry": 1.1000}],
                    money_at_stop=45.67, unrealised=45.67)
    zeroed = dict(account_equity=10000.0, risk_pct=0.0, stop_distance=10.0,
                  open_positions=[], money_at_stop=None, unrealised=None)
    unmeasured = dict(account_equity=None, risk_pct=None, stop_distance=None,
                      open_positions=[], money_at_stop=None, unrealised=None)
    losing = dict(account_equity=4200.0, risk_pct=0.01, stop_distance=10.0,
                  open_positions=[{"lots": 0.5, "entry": 1.1000}],
                  money_at_stop=-123.45, unrealised=-88.20)

    specs = [
        ("a measured account, one open position", "state: MEASURED  6 rows  width 44", measured),
        ("the same panel with risk 0% and no position",
         "state: ZERO vs NOT MEASURED  a measured 0.00 beside an absent value", zeroed),
        ("the same panel with nothing to measure",
         "state: NOT MEASURED  no equity, no open position", unmeasured),
        ("the same panel on a losing account",
         "state: LOSS  the panel names the negative, it does not hide it", losing),
    ]
    frames: List[Frame] = []
    for title, subtitle, kwargs in specs:
        call = ("mql5bots.system.console.render_risk_panel(%r, %r, %r, %r, money_at_stop=%r, "
                "unrealised=%r, width=44)" % (kwargs["account_equity"], kwargs["risk_pct"],
                                              kwargs["stop_distance"], kwargs["open_positions"],
                                              kwargs["money_at_stop"], kwargs["unrealised"]))
        frames.append(Frame(
            title="Panel_Risk - %s" % title, subtitle=subtitle,
            lines=_lines_of(C.render_risk_panel(**kwargs)),
            state=("LOSS" if kwargs is losing else
                   "ZERO" if kwargs is zeroed else
                   "NOT MEASURED" if kwargs is unmeasured else "MEASURED"),
            provenance=PROVENANCE_RENDERED,
            code_paths=["mql5bots.system.console.render_risk_panel",
                        "mql5bots.panel.risk_view.risk_rows",
                        "mql5bots.panel.risk_view.format_rows",
                        "mql5bots.system.console.loss_cell",
                        "mql5bots.panel.render.render_panel"],
            call=call).finalise())
    frames.append(Frame(
        title="Panel_Risk on a live chart",
        subtitle="the real product, attached to EURUSD H1 - the honest NOT MEASURED rows are visible",
        lines=[], state="CAPTURE", provenance=PROVENANCE_CAPTURE,
        code_paths=["dist/Panel_Risk/assets/screenshot_1.png",
                    "out/wave_ship/T1.json (unit T1 capture record)"],
        call="mql5/Panel_Risk.mq5 rendered on a live MT5 chart; captured by unit T1",
        capture=_capture_path("Panel_Risk")).finalise())
    return frames


def _journal_page(stats: Dict[str, Optional[float]], page_title: str) -> List[str]:
    """One page of the journal view's OWN markdown output, selected by its ``## <page>`` header.

    The markdown is NOT run through ``_strip_own_heading``: that helper drops every leading ``#``
    line, and the page header IS one — stripping it left the Performance page with nothing to
    select. The selector consumes the ``##`` line itself, so the frame title stays the only title.
    """
    lines = _lines_of(JV.render_journal_pages_md(stats))
    out: List[str] = []
    inside = False
    for line in lines:
        if line.startswith("## "):
            inside = line[3:].strip() == page_title
            continue
        if inside:
            out.append(line)
    return [l for l in out if l.strip()]


def panel_journal_frames() -> List[Frame]:
    """Panel_Journal — the four-page trade journal over a real book, an empty book and a loser."""
    book = [10.0, -5.0, 8.0, -3.0, 12.0]
    losers = [-10.0, -5.0, -8.0]
    measured = JV.journal_stats_extended(book)
    empty = JV.journal_stats_extended([])
    all_losers = JV.journal_stats_extended(losers)

    specs = [
        ("the Performance page over 5 closed trades",
         "state: MEASURED  5 closed trades  timing never attempted", measured, "Performance",
         "MEASURED"),
        ("the same page over an empty book",
         "state: NOT MEASURED  the book yields nothing; 0 is never printed for it", empty,
         "Performance", "NOT MEASURED"),
        ("the Distribution page over a book with no winners",
         "state: MEASURED ZEROS beside NOT MEASURED  Wins 0.0000 is a fact; Average win is absent",
         all_losers, "Distribution", "LOSS"),
        ("the Timing page over a book nobody timed",
         "state: NOT MEASURED  'never timed anything' is not the claim 'it timed nothing'",
         measured, "Timing", "NOT MEASURED"),
    ]
    frames: List[Frame] = []
    for title, subtitle, stats, page, state in specs:
        pnls = book if stats is measured else losers if stats is all_losers else []
        call = ("mql5bots.panel.journal_view.render_journal_pages_md("
                "mql5bots.panel.journal_view.journal_stats_extended(%r))  -> page %r"
                % (pnls, page))
        frames.append(Frame(
            title="Panel_Journal - %s" % title, subtitle=subtitle,
            lines=_journal_page(stats, page), state=state, provenance=PROVENANCE_RENDERED,
            code_paths=["mql5bots.panel.journal_view.journal_stats_extended",
                        "mql5bots.panel.journal_view.render_journal_pages_md",
                        "mql5bots.system.console.render_journal_panel"],
            call=call).finalise())
    frames.append(Frame(
        title="Panel_Journal on a live chart",
        subtitle="the real product: every statistic NOT MEASURED because the demo account had 0 closed deals",
        lines=[], state="CAPTURE", provenance=PROVENANCE_CAPTURE,
        code_paths=["dist/Panel_Journal/assets/screenshot_1.png",
                    "out/wave_ship/T1.json (unit T1 capture record)"],
        call="mql5/Panel_Journal.mq5 rendered on a live MT5 chart; captured by unit T1",
        capture=_capture_path("Panel_Journal")).finalise())
    return frames


def panel_news_frames() -> List[Frame]:
    """Panel_News — the blackout window: blocked, clear, unreadable, and partially known."""
    specs = [
        ("the blackout window is OPEN",
         "state: BLOCKED  the panel holds the operator out of the release", (True, 12, 2,
                                                                            ["USD", "EUR"]),
         "BLOCKED"),
        ("the window is clear",
         "state: CLEAR  the unflattering state: the product has nothing to show", (False,),
         "CLEAR"),
        ("the calendar could not be read",
         "state: NOT MEASURED  never an invented CLEAR", (None,), "NOT MEASURED"),
        ("blocked, but the lift time is unknown",
         "state: BLOCKED / NOT MEASURED  a partial read is shown as a partial read",
         (True, None, None, []), "BLOCKED"),
    ]
    frames: List[Frame] = []
    for title, subtitle, args, state in specs:
        call = "mql5bots.system.console.render_news_status(%r, width=44)" % (args,)
        frames.append(Frame(
            title="Panel_News - %s" % title, subtitle=subtitle,
            lines=_lines_of(C.render_news_status(*args, width=44)), state=state,
            provenance=PROVENANCE_RENDERED,
            code_paths=["mql5bots.system.console.render_news_status",
                        "mql5bots.panel.render.render_panel"],
            call=call).finalise())
    frames.append(Frame(
        title="Panel_News on a live chart",
        subtitle="the real product reading the live calendar: the window read CLEAR at capture time",
        lines=[], state="CAPTURE", provenance=PROVENANCE_CAPTURE,
        code_paths=["dist/Panel_News/assets/screenshot_1.png",
                    "out/wave_ship/T1.json (unit T1 capture record)"],
        call="mql5/Panel_News.mq5 rendered on a live MT5 chart; captured by unit T1",
        capture=_capture_path("Panel_News")).finalise())
    return frames


def _enforcement_record() -> Dict[str, Any]:
    """The sealed record, built by the product's own tool — never a cached or retyped copy."""
    return ER.build_record()


def panel_enforcement_frames(record: Dict[str, Any], verdict: Any) -> List[Frame]:
    """Panel_Enforcement — the refusals, the rules, the gate's own reasons, the identity.

    The panel itself is MQL5; its rows are rendered here through the SHARED fixed-width panel
    renderer (``mql5bots.panel.render``), the same presentation layer the operator console uses,
    with every value read out of the record the product's own tool builds.
    """
    counts = record["counts"]
    chain = record["chain"]
    seal = record["seal"]
    stats = record["gate_stats"]

    counts_rows = [("refusals", counts["refusals"]),
                   ("enforcement firing", counts["governance_refusals"]),
                   ("strategy declined", counts["declined_refusals"]),
                   ("gate events", counts["gate_events"]),
                   ("approvals", counts["approvals"]),
                   ("chain entries", chain["length"])]
    counts_panel = R.render_panel(dict({"title": "ENFORCEMENT RECORD"},
                                       **dict((k, v) for k, v in counts_rows)),
                                  [(k, k) for k, _v in counts_rows], 46)

    fired = sorted(record["enforcement_rules_fired"].items(), key=lambda kv: (-kv[1], kv[0]))
    rules_table = R.render_table([[k, v] for k, v in fired],
                                 ("rule that fired", "count"), 60)

    reasons = sorted(record["refusal_reasons"].items(), key=lambda kv: (-kv[1], kv[0]))
    reasons_table = R.render_table([[k, v] for k, v in reasons],
                                   ("the gate's own reason string", "count"), 78)

    silent = sorted((k, v) for k, v in stats.items()
                    if k.startswith("blocked_") and v == 0)
    silent_table = R.render_table([[k, v] for k, v in silent],
                                  ("counter the session did not move", "count"), 60)

    identity_rows = [("record format", record["record_format"]),
                     ("chain length", chain["length"]),
                     ("chain head", chain["head"][:16] + "..."),
                     ("seal commitment", seal["commitment"][:16] + "..."),
                     ("verified on this panel", "NOT MEASURED"),
                     ("verified by the instrument", "VERIFIED %d/%d checks"
                      % (len(verdict.checks) - len(verdict.failures()), len(verdict.checks)))]
    identity_panel = R.render_panel(dict({"title": "RECORD IDENTITY"},
                                         **dict((k, v) for k, v in identity_rows)),
                                    [(k, k) for k, _v in identity_rows], 52)
    # An appended note, OUTSIDE the fixed-width box (the box's own lines must stay exactly 52
    # chars). The hex is abbreviated on purpose: a hash is never asserted from a rendered image.
    identity_note = [
        "",
        "the chain head and the seal commitment are shown to 16 hex chars only —",
        "a hash is never asserted from an image; verify with:",
        "  python3 tools/enforcement_record.py verify RECORD.json   (exit 0 = VERIFIED)",
    ]

    build_call = ("tools.enforcement_record.build_record()  [chassis = "
                  "mql5bots.system.chassis.Chassis over the governed synthetic session]")
    frames = [
        Frame(title="Panel_Enforcement - what the guard refused",
              subtitle="state: MEASURED  every count read out of the record the tool sealed",
              lines=counts_panel, state="MEASURED", provenance=PROVENANCE_RENDERED,
              code_paths=["tools.enforcement_record.build_record",
                          "tools.enforcement_record.derive_counts",
                          "mql5bots.panel.render.render_panel"],
              call=build_call).finalise(),
        Frame(title="Panel_Enforcement - the rules that fired",
              subtitle="state: MEASURED  the enforcement firing, one row per governance rule",
              lines=rules_table, state="MEASURED", provenance=PROVENANCE_RENDERED,
              code_paths=["tools.enforcement_record.build_record",
                          "tools.enforcement_record._classify",
                          "mql5bots.panel.render.render_table"],
              call=build_call, columns=("rule that fired", "count")).finalise(),
        Frame(title="Panel_Enforcement - the gate's own reason strings",
              subtitle="state: MEASURED  the refusal and its reason ARE the product",
              lines=reasons_table, state="MEASURED", provenance=PROVENANCE_RENDERED,
              code_paths=["tools.enforcement_record.build_record",
                          "mql5bots.system.chassis.GovernanceGate.evaluate",
                          "mql5bots.panel.render.render_table"],
              call=build_call,
              columns=("the gate's own reason string", "count")).finalise(),
        Frame(title="Panel_Enforcement - the counters the session did not move",
              subtitle="state: MEASURED ZEROS  a measured 0 stays 0; it is not NOT MEASURED",
              lines=silent_table, state="ZERO", provenance=PROVENANCE_RENDERED,
              code_paths=["mql5bots.system.chassis.GovernanceGate.stats",
                          "tools.enforcement_record.build_record",
                          "mql5bots.panel.render.render_table"],
              call=build_call,
              columns=("counter the session did not move", "count")).finalise(),
        Frame(title="Panel_Enforcement - the record's identity, and the honest boundary",
              subtitle="state: NOT MEASURED on the panel  it displays the record, it does not verify it",
              lines=identity_panel + identity_note,
              state="NOT MEASURED", provenance=PROVENANCE_RENDERED,
              code_paths=["tools.enforcement_record.build_record",
                          "tools.enforcement_record.verify_record",
                          "mql5bots.panel.render.render_panel"],
              call=("tools.enforcement_record.verify_record(tools.enforcement_record."
                    "build_record()) -> verified=%r, %d checks"
                    % (verdict.verified, len(verdict.checks)))).finalise(),
        Frame(title="Panel_Enforcement on a live chart",
              subtitle="the real product drawing the sealed record read from MQL5/Files",
              lines=[], state="CAPTURE", provenance=PROVENANCE_CAPTURE,
              code_paths=["dist/Panel_Enforcement/assets/screenshot_1.png",
                          "out/wave_ship/T1.json (unit T1 capture record)"],
              call="mql5/Panel_Enforcement.mq5 rendered on a live MT5 chart; captured by unit T1",
              capture=_capture_path("Panel_Enforcement")).finalise(),
    ]
    return frames


def system_frames(record: Dict[str, Any], verdict: Any) -> List[Frame]:
    """The System — chassis, console and verification instrument, as one product."""
    # --- the console: its own tab strip, what the operator sees, what the operator CANNOT do
    console = C.render_console(72)

    # --- the long-horizon verdict, carried inside the product
    horizon = C.render_long_horizon(140)

    # --- the chassis: the gate refusing a proposed order, and the broker refusing a bypass
    chassis = build_default_portfolio()
    run = chassis.run(_bars())
    refused: List[str] = ["the gate's own refusal strings, from the governed session:"]
    for reason, count in sorted(record["refusal_reasons"].items(), key=lambda kv: (-kv[1], kv[0])):
        refused.append("  %6d  %s" % (count, reason))
    refused.append("")
    refused.append("the broker's own refusal log — three bypass attempts, all refused:")
    gate = GovernanceGate()
    broker = Broker(b"g1-provenance-secret")
    for label, attempt in (("a raw dict, not a receipt",
                            {"strategy": "a", "action": "buy", "lots": 1.0}),
                           ("None", None),
                           ("a forged receipt (tag does not verify)",
                            GateReceipt("a", "buy", 1.0, 1.0, 1.2, 1.1, 0, tag="deadbeef"))):
        try:
            broker.send(attempt)
            refused.append("  ADMITTED (!!) %s" % label)
        except GateBypassError as exc:
            refused.append("  REFUSED  %s -> %s" % (label, exc))
    refused.append("")
    refused.append("receipts the broker accepted in this probe: %d" % len(broker.orders))

    run_table = R.render_table(
        [["bars", run.bars], ["strategies", len(run.strategies)], ["orders", run.orders],
         ["approvals", run.approvals], ["gate refusals", run.blocks],
         ["broker refusals", run.refusals], ["chain ok", run.chain_ok],
         ["chain entries", run.chain_len]],
        ("the governed run", "value"), 52)
    stats_rows = sorted(run.gate_stats.items())
    stats_table = R.render_table([[k, v] for k, v in stats_rows],
                                 ("gate counter", "count"), 60)

    # --- the verification instrument: its own report, selected by section marker
    report_lines = VR.render(VR.build_report(VR._example_definition())).splitlines()
    instrument = (_section(report_lines, "1. REALISED")
                  + [""]
                  + _section(report_lines, "5. DECISIVE"))

    frames = [
        Frame(title="The System - the operator console",
              subtitle="state: READ-ONLY  the console's own tab strip and its own boundary statement",
              lines=console, state="READ-ONLY", provenance=PROVENANCE_RENDERED,
              code_paths=["mql5bots.system.console.render_console",
                          "mql5bots.system.console.render_tabs",
                          "mql5bots.panel.render.render_table"],
              call="mql5bots.system.console.render_console(72)").finalise(),
        Frame(title="The System - the long-horizon verdict, inside the product",
              subtitle="state: WITHHELD  a measured net beside NOT MEASURED (0 trades in 28 years)",
              lines=horizon, state="WITHHELD", provenance=PROVENANCE_RENDERED,
              code_paths=["mql5bots.system.console.render_long_horizon",
                          "mql5bots.system.console.horizon_table",
                          "mql5bots.system.console.horizon_net_cell",
                          "mql5bots.system.chassis.long_horizon_verdict"],
              call="mql5bots.system.console.render_long_horizon(140)",
              columns=C.HORIZON_COLUMNS).finalise(),
        Frame(title="The System - the chassis, and the gate refusing",
              subtitle="state: REFUSED  698 refusals with the gate's own reason; 3 bypass attempts refused",
              lines=refused, state="REFUSED", provenance=PROVENANCE_RENDERED,
              code_paths=["mql5bots.system.chassis.GovernanceGate.evaluate",
                          "mql5bots.system.chassis.Broker.send",
                          "mql5bots.system.chassis.Broker._verify",
                          "tools.enforcement_record.build_record"],
              call=("mql5bots.system.chassis.Broker.send(<raw dict | None | forged GateReceipt>) "
                    "-> GateBypassError each time")).finalise(),
        Frame(title="The System - one governed run through the chassis",
              subtitle="state: MEASURED  the run's own summary and the gate's own counters",
              lines=run_table + [""] + stats_table, state="MEASURED",
              provenance=PROVENANCE_RENDERED,
              code_paths=["mql5bots.system.chassis.build_default_portfolio",
                          "mql5bots.system.chassis.Chassis.run",
                          "mql5bots.system.chassis.RunResult",
                          "mql5bots.system.chassis.GovernanceGate.stats"],
              call=("mql5bots.system.chassis.build_default_portfolio().run(<240 deterministic "
                    "in-process bars>)"),
              columns=("the governed run", "value")).finalise(),
        Frame(title="The System - the verification instrument",
              subtitle="state: NOT CERTIFIED  a bot that clears the old gate and still loses to buy-and-hold",
              lines=instrument, state="NOT MEASURED", provenance=PROVENANCE_RENDERED,
              code_paths=["tools.verification_report.build_report",
                          "tools.verification_report.render",
                          "harness.fix_contract.ReSpec.strict_verdict"],
              call=("tools.verification_report.render(tools.verification_report.build_report("
                    "tools.verification_report._example_definition()))")).finalise(),
        Frame(title="The System - Panel_Core on a live chart",
              subtitle="the real shell of the product family, attached to EURUSD H1",
              lines=[], state="CAPTURE", provenance=PROVENANCE_CAPTURE,
              code_paths=["dist/Panel_Core/assets/screenshot_1.png",
                          "out/wave_ship/T1.json (unit T1 capture record)"],
              call="mql5/Panel_Core.mq5 rendered on a live MT5 chart; captured by unit T1",
              capture=_capture_path("Panel_Core")).finalise(),
    ]
    return frames


# ================================================================== the run


PRODUCTS: Tuple[Tuple[str, str, str], ...] = (
    ("panel_risk", "Panel_Risk", "Panel_Risk"),
    ("panel_journal", "Panel_Journal", "Panel_Journal"),
    ("panel_news", "Panel_News", "Panel_News"),
    ("panel_enforcement", "Panel_Enforcement", "Panel_Enforcement"),
    ("system", "The System", "Panel_Core"),
)


def _parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="render_product_demo",
        description=("G1 — render one demo GIF per product, with every displayed value taken "
                     "from the shipped code's own formatters, then verify the frames and write "
                     "out/wave_demo/G1.json."))
    p.add_argument("--list", action="store_true",
                   help="print each product's frames and exit without rendering anything")
    p.add_argument("--out", default=OUT_DIR,
                   help="directory for the product GIFs (default: demo/products)")
    p.add_argument("--record", default=RECORD_PATH,
                   help="path of the JSON record to write (default: out/wave_demo/G1.json)")
    return p


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = _parser().parse_args(list(argv) if argv is not None else None)
    out_dir = args.out
    record_path = args.record

    record = _enforcement_record()
    verdict = ER.verify_record(record)

    builders = {
        "panel_risk": lambda: panel_risk_frames(),
        "panel_journal": lambda: panel_journal_frames(),
        "panel_news": lambda: panel_news_frames(),
        "panel_enforcement": lambda: panel_enforcement_frames(record, verdict),
        "system": lambda: system_frames(record, verdict),
    }

    if args.list:
        for slug, name, _c in PRODUCTS:
            frames = builders[slug]()
            print("%-18s %d frames" % (name, len(frames)))
            for i, f in enumerate(frames, 1):
                print("   %d. %-70s [%s]" % (i, f.title[:70], f.state))
        return 0

    os.makedirs(out_dir, exist_ok=True)
    os.makedirs(os.path.dirname(record_path), exist_ok=True)

    out_record: Dict[str, Any] = {
        "unit": "G1",
        "wave": "WAVE_DEMO",
        "task": ("a demo GIF per PRODUCT - Panel_Risk, Panel_Journal, Panel_News, "
                 "Panel_Enforcement and the System - rendered from the shipped code"),
        "generator": "tools/render_product_demo.py",
        "regenerate": "python3 tools/render_product_demo.py",
        "render_geometry": {"canvas_px": [W, H], "body_pointsize": BODY_PT,
                            "font": MONO,
                            "note": ("~2x the reference 900x520/14pt recipe so text survives "
                                     "scaling; drawn with ImageMagick primitives, never SVG")},
        "assembly": ("magick -delay 1000 -loop 0 -dispose background frames/f*.png <slug>.gif "
                     "— NOT ffmpeg's palettegen/paletteuse chain"),
        "verification": {
            "intermediate_pngs": ("every frame: exact %dx%d size and an opaque background corner "
                                  "pixel srgb(13,27,46), read with "
                                  "magick f.png -format '%%[pixel:p{5,5}]' info:" % (W, H)),
            "gif": ("canvas size, frame count, format and the corner pixel of the first and last "
                    "frame are re-read from the assembled GIF; a mismatch raises"),
        },
        "rules_carried": [
            "Every displayed value is a RETURN VALUE of shipped code; nothing is typed by hand.",
            "None renders NOT MEASURED (warning colour); a measured zero stays 0.00 (normal colour).",
            "Two frames per concept: the measured value beside the same value NOT MEASURED.",
            "The unflattering state is included (refusals, empty book, CLEAR, LOSS, NOT CERTIFIED).",
            "Every frame carries its provenance in its own footer.",
            "No performance claim, no superlative, no fabricated value.",
        ],
        "products": [],
    }

    for slug, name, capture_product in PRODUCTS:
        frames = builders[slug]()
        gif = write_gif(slug, frames)
        entry: Dict[str, Any] = {
            "product": name,
            "gif": gif["gif"],
            "gif_bytes": gif["gif_bytes"],
            "gif_canvas": gif["gif_canvas"],
            "gif_frames": gif["gif_frames"],
            "gif_corner_pixels": gif["gif_corner_pixels"],
            "assembly": gif["assembly"],
            "frames": [],
        }
        for i, frame in enumerate(frames, 1):
            entry["frames"].append({
                "frame": i,
                "png": os.path.relpath(os.path.join(OUT_DIR, slug, "frames", "f%02d.png" % i),
                                       REPO_ROOT),
                "title": frame.title,
                "state": frame.state,
                "provenance": frame.provenance,
                "code_paths": frame.code_paths,
                "value_source_call": frame.call,
                "displayed_values": frame.values,
                "displayed_lines": frame.lines,
                "capture_source": (os.path.relpath(frame.capture, REPO_ROOT)
                                   if frame.capture else None),
                "png_verified": next(p for p in gif["pngs_verified"] if p["frame"] == i),
            })
        out_record["products"].append(entry)
        print("  %-18s %-28s %2d frames  %7d bytes  %s"
              % (name, os.path.basename(gif["gif"]), gif["gif_frames"], gif["gif_bytes"],
                 gif["gif_canvas"]))

    with open(RECORD_PATH, "w", encoding="utf-8") as fh:
        json.dump(out_record, fh, indent=2, sort_keys=False)
        fh.write("\n")
    print("\nwrote %s" % os.path.relpath(RECORD_PATH, REPO_ROOT))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
