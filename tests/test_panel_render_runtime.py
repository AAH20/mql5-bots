"""
THE RUNTIME RENDER GUARD for the five on-chart panels (WAVE_POLISH unit H6).

WHY THIS FILE EXISTS
--------------------
Unit H5 fixed two rendering defects that no source-level guard can see:

  H5-D1  MT5 paints chart objects in CREATION order. In Panel_News the row labels were
         created in OnInit and the frame (OBJ_RECTANGLE_LABEL) later, on the first render,
         so the frame painted OVER the rows. The panel showed its title, status, detail and
         button and NO row text at all. The source is byte-identical to the working one.

  H5-D2  In this terminal build an OBJ_LABEL whose OBJPROP_TEXT is the EMPTY string draws
         the literal word "Label". DrawRows() initialised every unused per-row object to
         "", so each unused slot painted the word into the value column, on top of the row.

H5 concluded that "both are runtime rendering properties that a source-level guard cannot
see". That is true of a SOURCE guard, and it is the wrong conclusion: H5 found both defects
by MEASURING PIXELS, so the guard is a pixel measurement. This file is that measurement.

WHAT IS ASSERTED
----------------
For every panel, on a real capture of the terminal window:

  1. the panel's own background fill forms a rectangle that is FOUND in the image;
  2. every declared ROW BAND carries at least ROW_INK_FLOOR non-background pixels
     (H5-D1 makes every row band empty: the frame covers them);
  3. the panel's whole area carries at least TOTAL_INK_FLOOR non-background pixels;
  4. no row band carries a PHANTOM blob in the value column -- a short run that begins at
     the value column's own start and does not reach its right-aligned edge. A value is
     right-aligned, so it ends at the column's right edge; the word "Label" is a ~35 px
     blob sitting at the column's left edge and is the only ink that can look like this
     (H5-D2).

The guard never reads a panel's source to decide WHAT is on screen; it reads the source only
for the DECLARED LAYOUT (where the rows and the value column are), and measures the PIXELS
for what is actually there. `test_declared_layout_table_matches_the_source` holds the
layout table to the source so it cannot drift.

VISION IS NOT PROOF
-------------------
On the pre-fix Panel_News capture, vision reported "a full set of rows" on an image whose
pixels provably contained no row text at all. Every assertion here is a NUMBER.

HERMETIC vs INTEGRATION
-----------------------
The four capture predicates are hermetic: their input is the shipped PNG, so they run in the
canonical gate. Their teeth are on the CAPTURE -- regenerating it after a UI change (which
the wave's own rule requires) is what puts a regression in front of them, and
`test_live_render_*` closes the loop on a live render when a terminal capture is available
(marker: integration; skipped with a stated reason otherwise).

The predicates are additionally proved non-vacuous here on synthetic images: a capture whose
row region is blanked, and one carrying a painted phantom blob, must both be REJECTED.

Run: pytest tests/test_panel_render_runtime.py -ra   (no -q: the summary line must survive)
"""
from __future__ import annotations

import os
import re
from typing import Dict, List, Optional, Sequence, Tuple

import numpy as np
import pytest
from PIL import Image

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MQL5_DIR = os.path.join(REPO_ROOT, "mql5")
DIST_DIR = os.path.join(REPO_ROOT, "dist")

# The panel's own background fill, UI_BG = C'18,20,26'. Measured on every shipped capture
# as the exact colour (19,20,25) -- one step off the token, which is the terminal's own
# colour management, and it is the LARGEST uniform dark region in each image.
FILL_RGB = (19, 20, 25)
FILL_LUM_MIN, FILL_LUM_MAX = 12, 40
# A fill pixel survives only with at least this many of its 25 neighbours also filled: the
# chart's own antialiasing shares the colour but never forms a solid block.
SOLID_NEED = 20

# The frame's own EDGE, UI_BORDER = C'96,104,124', has luminance 108. It is a 1 px line and
# is NOT content, so it must not be counted as ink (measured: it produced a full-height
# "ink" column on Panel_Enforcement's capture).
BORDER_RGB = (96, 104, 124)
BORDER_TOL = 20

# INK. The panel's text tones are UI_LABEL C'160,170,192' (lum 174), UI_MUTED C'126,134,154'
# (lum 138) and UI_VALUE C'228,233,242' (lum 234); the fill is lum 21. 90 sits between the
# fill and the dimmest text tone, so it takes the dimmest glyph and rejects the surface.
INK_LUM = 90.0

# A horizontal gap wider than this ends one ink run. The panel's monospace advance is ~6-8 px
# and the gap between the label column and the value column is LAY_GUTTER = 16 px, so 12
# keeps a word's own inter-glyph gaps together while splitting the two columns.
RUN_GAP = 12

# PHANTOM. A value is right-aligned inside the value column, so its ink ENDS at the column's
# right edge (VAL_COL_W = 108 px from the column's start). The word "Label" is ~5 glyphs at
# the label size (~35 px) and is drawn LEFT-aligned at the column's start. So a phantom is a
# SHORT run that begins at the column's start and stops well before the column's right edge.
#   * SLACK = LAY_GUTTER (16 px): a run that begins no earlier than the value column's own
#     gutter is IN the value column. The panel's declared UI_CHAR_W (7) understates the real
#     monospace advance, so a value drawn at the DECLARED column x can land a few px either
#     side of it; the gutter covers that, and it is far short of the label column (>= 56 px).
#   * MAX_W = 60 px: less than half of VAL_COL_W (108), so a right-aligned value -- which
#     must reach vcl + 108 -- can never satisfy it.
PHANTOM_SLACK = 16
PHANTOM_MAX_W = 60
# A sub-8-pixel speck in a 18 px band is antialiasing, not a glyph: a single 8 pt glyph
# carries >= 20 ink pixels (measured on the working captures).
MIN_RUN_INK = 8

# CONTENT FLOOR. Measured on the five WORKING captures (unit H6, see out/wave_polish/H6.json)
# the per-row-band ink, in non-background pixels, is:
#   Panel_Core [624, 103]  Panel_Journal [404..485]  Panel_News [184..418]
#   Panel_Enforcement [83..1552]  Panel_Risk [162..526]
# The sparsest measured working row band is Panel_Enforcement's 83 px. The floor is HALF of
# it (rounded down): 40. It is deliberately half, not nine-tenths, because a row band is
# 18 px tall and a short row ("tabs 1", "+4 more rule(s)") is legitimately sparse -- and it
# still has all the teeth it needs, because H5-D1 leaves every row band at ZERO.
ROW_INK_FLOOR = 40

# The whole-panel floor is the same measurement over the panel's area. The lowest total ink
# among the five working panels is Panel_Core's 1918; the floor is 900 (47% of it).
TOTAL_INK_FLOOR = 900

# The listing spec the captures must satisfy (out/wave_ship/T1.json, H5's capture_method).
CAPTURE_MIN_SIDE = 720
CAPTURE_MAX_W, CAPTURE_MAX_H = 1920, 1080
CAPTURE_MAX_BYTES = 2 * 1024 * 1024

PANELS = ("Panel_Core", "Panel_Journal", "Panel_News", "Panel_Enforcement", "Panel_Risk")

# The DECLARED LAYOUT of each panel, read from its own #define / const block. Only WHERE
# things are -- never WHAT is there. `test_declared_layout_table_matches_the_source` parses
# the sources and fails if this table drifts from them.
#
#   pad_x / pad_y / row_h / gutter / val_chars / char_w / val_char_w  are the same token in
#   all five panels; title_h is LAY_TITLE_H in four and HEAD_HEIGHT in Panel_Journal;
#   lab_col_chars is LAB_COL_CHARS; rows is the panel's own row count, and Panel_Enforcement
#   computes it from the chart height, so it is derived from the measured panel height here.
LAYOUT: Dict[str, Dict[str, object]] = {
    "Panel_Core":        dict(pad_x=12, pad_y=10, row_h=18, gutter=16, title_h=40,
                              lab_col_chars=8,  val_chars=12, char_w=7, val_char_w=9,
                              rows=2,  rows_define="CORE_ROWS"),
    "Panel_Journal":     dict(pad_x=12, pad_y=10, row_h=18, gutter=16, title_h=48,
                              lab_col_chars=27, val_chars=12, char_w=7, val_char_w=9,
                              rows=8,  rows_define="ROW_COUNT"),
    "Panel_News":        dict(pad_x=12, pad_y=10, row_h=18, gutter=16, title_h=58,
                              lab_col_chars=28, val_chars=12, char_w=7, val_char_w=9,
                              rows=7,  rows_define="NEWS_ROWS"),
    "Panel_Enforcement": dict(pad_x=12, pad_y=10, row_h=18, gutter=16, title_h=24,
                              lab_col_chars=34, val_chars=12, char_w=7, val_char_w=9,
                              rows=None, rows_define=None),   # (chartH - 2*pad_y - title_h)/row_h
    "Panel_Risk":        dict(pad_x=12, pad_y=10, row_h=18, gutter=16, title_h=24,
                              lab_col_chars=15, val_chars=12, char_w=7, val_char_w=9,
                              rows=7,  rows_define="RISK_ROW_COUNT"),   # RISK_TOTAL_ROWS = +1
}


# --------------------------------------------------------------------------- measurement

def _read_source(panel: str) -> str:
    with open(os.path.join(MQL5_DIR, panel + ".mq5"), "r", encoding="utf-8") as fh:
        return fh.read()


def _const_int(src: str, name: str) -> Optional[int]:
    """Read an integer constant declared as `#define NAME v` or `const int NAME = v;`."""
    m = re.search(r"(?m)^\s*#define\s+%s\s+(\d+)\b" % re.escape(name), src)
    if m:
        return int(m.group(1))
    m = re.search(r"(?m)^\s*const\s+int\s+%s\s*=\s*(\d+)\s*;" % re.escape(name), src)
    if m:
        return int(m.group(1))
    return None


def _panel_fill_and_bbox(a: np.ndarray, lum: np.ndarray):
    """The panel is the largest SOLID uniform dark-but-not-black region in the capture.

    The fill colour also appears in the chart's own antialiasing, as isolated pixels. A
    pixel is kept only when at least SOLID_NEED of its 5x5 neighbourhood carry the fill, so
    a lone speck cannot drag the bounding box off the panel.
    """
    cand = (lum >= FILL_LUM_MIN) & (lum <= FILL_LUM_MAX)
    if not cand.any():
        return None, None
    cols, counts = np.unique(a[cand].reshape(-1, 3), axis=0, return_counts=True)
    fill = tuple(int(v) for v in cols[int(np.argmax(counts))])
    mask = np.all(a == np.array(fill), axis=2)
    r = 2
    padded = np.pad(mask, r, mode="constant")
    k = np.zeros_like(mask, dtype=np.int32)
    for dy in range(2 * r + 1):
        for dx in range(2 * r + 1):
            k += padded[dy:dy + mask.shape[0], dx:dx + mask.shape[1]]
    solid = mask & (k >= SOLID_NEED)
    rows = np.nonzero(solid.any(axis=1))[0]
    colss = np.nonzero(solid.any(axis=0))[0]
    if not len(rows) or not len(colss):
        return fill, None
    return fill, (int(colss.min()), int(rows.min()), int(colss.max()), int(rows.max()))


def _runs(colmask: np.ndarray, gap: int = RUN_GAP) -> List[Tuple[int, int]]:
    nz = np.nonzero(colmask)[0]
    if not len(nz):
        return []
    out, start, prev = [], nz[0], nz[0]
    for c in nz[1:]:
        if c - prev > gap:
            out.append((int(start), int(prev)))
            start = c
        prev = c
    out.append((int(start), int(prev)))
    return out


class PanelRender:
    """The measured facts about one capture of one panel. All numbers, no adjectives."""

    def __init__(self, panel: str, bbox, total_ink: int, vcl: int, vcr: int,
                 bands: List[Tuple[int, int, int, List[Tuple[Tuple[int, int], int]]]],
                 phantoms: List[Tuple[int, Tuple[int, int], int]]):
        self.panel = panel
        self.bbox = bbox
        self.total_ink = total_ink
        self.value_col = (vcl, vcr)
        self.bands = bands                  # (y0, y1, ink, [(run, ink), ...])
        self.phantoms = phantoms            # (y0, run, ink)
        self.row_ink = [b[2] for b in bands]


def measure_capture(png_path: str, panel: str) -> Optional[PanelRender]:
    """Measure one capture. Returns None when the panel's own fill is not in the image."""
    g = LAYOUT[panel]
    a = np.asarray(Image.open(png_path).convert("RGB")).astype(int)
    lum = a.mean(axis=2)
    is_border = np.abs(a - np.array(BORDER_RGB)).sum(axis=2) <= BORDER_TOL
    fill, bbox = _panel_fill_and_bbox(a, lum)
    if bbox is None:
        return None
    px0, py0, px1, py1 = bbox
    sub = lum[py0:py1 + 1, px0:px1 + 1]
    ink = (sub > INK_LUM) & ~is_border[py0:py1 + 1, px0:px1 + 1]

    vcl = int(g["pad_x"]) + int(g["lab_col_chars"]) * int(g["char_w"]) + int(g["gutter"])
    vcr = vcl + int(g["val_chars"]) * int(g["val_char_w"])
    row_top = int(g["pad_y"]) + int(g["title_h"])
    rows = g["rows"]
    if rows is None:      # Panel_Enforcement: RowsCount() = (chartH - 2*pad_y - title_h)/row_h
        rows = (sub.shape[0] - 2 * int(g["pad_y"]) - int(g["title_h"])) // int(g["row_h"])

    bands, phantoms = [], []
    for i in range(int(rows)):
        y0 = row_top + i * int(g["row_h"])
        y1 = min(y0 + int(g["row_h"]), sub.shape[0])
        band = ink[y0:y1]
        rink = [((r, int(band[:, r[0]:r[1] + 1].sum()))) for r in _runs(band.sum(axis=0) > 0)]
        for (r, n) in rink:
            if n >= MIN_RUN_INK and r[0] >= vcl - PHANTOM_SLACK and r[1] < vcl + PHANTOM_MAX_W:
                phantoms.append((py0 + y0, r, n))
        bands.append((py0 + y0, py0 + y1 - 1, int(band.sum()), rink))
    return PanelRender(panel, bbox, int(ink.sum()), px0 + vcl, px0 + vcr, bands, phantoms)


def capture_path(panel: str) -> str:
    return os.path.join(DIST_DIR, panel, "assets", "screenshot_1.png")


# --------------------------------------------------------------------------- the guard

def test_declared_layout_table_matches_the_source():
    """The layout table is the guard's only input about WHERE; it must not drift from the code."""
    for panel in PANELS:
        src = _read_source(panel)
        g = LAYOUT[panel]
        for name, key in (("LAY_PAD_X", "pad_x"), ("LAY_PAD_Y", "pad_y"),
                          ("LAY_ROW_H", "row_h"), ("LAY_GUTTER", "gutter"),
                          ("VAL_CHARS", "val_chars"), ("UI_CHAR_W", "char_w"),
                          ("UI_VAL_CHAR_W", "val_char_w"), ("LAB_COL_CHARS", "lab_col_chars")):
            declared = _const_int(src, name)
            assert declared is not None, "%s: %s is not declared in the source" % (panel, name)
            assert declared == g[key], "%s: %s is %d in the source, %r in the table" % (
                panel, name, declared, g[key])
        title = _const_int(src, "LAY_TITLE_H")
        if title is None:
            title = _const_int(src, "HEAD_HEIGHT")
        assert title == g["title_h"], "%s: title band is %r in the source, %r in the table" % (
            panel, title, g["title_h"])
        if g["rows_define"] is not None:
            declared_rows = _const_int(src, g["rows_define"])
            assert declared_rows is not None, "%s: %s not declared" % (panel, g["rows_define"])
            if panel == "Panel_Risk":          # RISK_TOTAL_ROWS = RISK_ROW_COUNT + 1
                declared_rows += 1
            assert declared_rows == g["rows"], "%s: %d rows in the source, %r in the table" % (
                panel, declared_rows, g["rows"])
        else:
            assert "RowsCount()" in src, "%s: rows=None means the panel must compute RowsCount()" % panel


@pytest.mark.parametrize("panel", PANELS)
def test_capture_is_present_and_inside_the_listing_spec(panel):
    path = capture_path(panel)
    assert os.path.isfile(path), "no shipped capture at %s" % path
    size = os.path.getsize(path)
    assert size <= CAPTURE_MAX_BYTES, "%s: %d bytes exceeds the 2 MB listing cap" % (panel, size)
    with Image.open(path) as im:
        assert im.format == "PNG", "%s: %s is not a PNG" % (panel, im.format)
        w, h = im.size
    assert max(w, h) >= CAPTURE_MIN_SIDE, "%s: %dx%d is under the 720 px minimum side" % (panel, w, h)
    assert w <= CAPTURE_MAX_W and h <= CAPTURE_MAX_H, "%s: %dx%d exceeds 1920x1080" % (panel, w, h)


@pytest.mark.parametrize("panel", PANELS)
def test_panel_fill_is_found_in_the_capture(panel):
    """A capture in which the panel's own background cannot be located is not evidence."""
    r = measure_capture(capture_path(panel), panel)
    assert r is not None, ("%s: the panel's background fill %s is not present in the capture, "
                           "so no render can be measured" % (panel, FILL_RGB))
    x0, y0, x1, y1 = r.bbox
    assert x1 - x0 >= 100 and y1 - y0 >= 60, "%s: measured panel is %dx%d" % (
        panel, x1 - x0 + 1, y1 - y0 + 1)


@pytest.mark.parametrize("panel", PANELS)
def test_every_row_band_carries_content_pixels(panel):
    """H5-D1: the frame painted over the rows leaves every row band at ZERO ink."""
    r = measure_capture(capture_path(panel), panel)
    assert r is not None, panel
    assert len(r.bands) >= 2, "%s: only %d row bands were measured" % (panel, len(r.bands))
    sparse = [(b[0], b[1], b[2]) for b in r.bands if b[2] < ROW_INK_FLOOR]
    assert not sparse, (
        "%s: %d of %d declared row bands carry fewer than %d non-background pixels "
        "(y0,y1,ink)=%s -- a row band that is empty is the frame painting over its own rows "
        "(H5-D1). Measured working bands for this panel: %s"
        % (panel, len(sparse), len(r.bands), ROW_INK_FLOOR, sparse[:4], r.row_ink))


@pytest.mark.parametrize("panel", PANELS)
def test_panel_carries_a_minimum_of_content_ink(panel):
    r = measure_capture(capture_path(panel), panel)
    assert r is not None, panel
    assert r.total_ink >= TOTAL_INK_FLOOR, (
        "%s: %d non-background pixels inside the panel, floor %d" % (
            panel, r.total_ink, TOTAL_INK_FLOOR))


@pytest.mark.parametrize("panel", PANELS)
def test_no_phantom_label_blob_in_the_value_column(panel):
    """H5-D2: an unused OBJ_LABEL set to "" draws the literal word "Label".

    A value is right-aligned and so ends at the value column's right edge; the phantom is a
    short blob at the column's LEFT edge. Any such blob is ink the panel's layout does not
    account for, and it is drawn OVER the row text.
    """
    r = measure_capture(capture_path(panel), panel)
    assert r is not None, panel
    vcl, vcr = r.value_col
    assert not r.phantoms, (
        "%s: %d value-column blob(s) that are not a right-aligned value -- value column "
        "[%d,%d]. Each is (band_y0, run, ink): %s. This is the signature of the literal word "
        "'Label' drawn by an unused label whose text is the empty string (H5-D2)."
        % (panel, len(r.phantoms), vcl, vcr, r.phantoms[:4]))


# ------------------------------------------------------- non-vacuity of the measurement

def _copy_with_blanked_rows(panel: str, tmp_path) -> str:
    """A capture whose row region is the bare background: exactly what H5-D1 produced."""
    g = LAYOUT[panel]
    a = np.asarray(Image.open(capture_path(panel)).convert("RGB")).astype(int).copy()
    r = measure_capture(capture_path(panel), panel)
    assert r is not None
    x0, y0, x1, y1 = r.bbox
    top = y0 + int(g["pad_y"]) + int(g["title_h"])
    bottom = y1 - int(g["pad_y"])
    a[top:bottom + 1, x0:x1 + 1] = np.array(FILL_RGB)
    out = os.path.join(str(tmp_path), panel + "_blanked.png")
    Image.fromarray(a.astype("uint8")).save(out, "PNG")
    return out


def _copy_with_painted_phantom(panel: str, tmp_path) -> str:
    """A capture carrying the phantom: a ~35 px blob at the value column's left edge.

    The value column's own ink is cleared first, so the blob is an ISOLATED run -- which is
    what the real defect produces on a wide row whose sentence stops short of the column.
    """
    a = np.asarray(Image.open(capture_path(panel)).convert("RGB")).astype(int).copy()
    r = measure_capture(capture_path(panel), panel)
    assert r is not None
    vcl, vcr = r.value_col
    height = max(6, int(LAYOUT[panel]["row_h"]) - 8)
    for (y0, _y1, _ink, _runs) in r.bands:
        a[y0:y0 + int(LAYOUT[panel]["row_h"]), vcl - 20:vcr + 2] = np.array(FILL_RGB)
        a[y0 + 4:y0 + 4 + height, vcl:vcl + 35] = np.array((228, 233, 242))   # UI_VALUE
    out = os.path.join(str(tmp_path), panel + "_phantom.png")
    Image.fromarray(a.astype("uint8")).save(out, "PNG")
    return out


@pytest.mark.parametrize("panel", PANELS)
def test_guard_rejects_a_blanked_row_region(panel, tmp_path):
    """NON-VACUITY. A guard that has never failed is not a guard."""
    r = measure_capture(_copy_with_blanked_rows(panel, tmp_path), panel)
    assert r is not None, "%s: the sabotaged capture lost the panel itself" % panel
    assert min(r.row_ink) < ROW_INK_FLOOR, (
        "%s: the measurement accepted a capture whose row region is the bare background "
        "(row-band ink %s, floor %d)" % (panel, r.row_ink, ROW_INK_FLOOR))


@pytest.mark.parametrize("panel", PANELS)
def test_guard_rejects_a_painted_phantom_blob(panel, tmp_path):
    """NON-VACUITY. A value-column blob that is not a right-aligned value must be rejected."""
    r = measure_capture(_copy_with_painted_phantom(panel, tmp_path), panel)
    assert r is not None, "%s: the sabotaged capture lost the panel itself" % panel
    assert r.phantoms, (
        "%s: the measurement accepted a capture carrying a %d px blob at the value column's "
        "left edge (%d) -- the phantom rule is vacuous" % (panel, 35, r.value_col[0]))


# ---------------------------------------------------------------- integration (live render)

LIVE_DIR_ENV = "H6_LIVE_CAPTURE_DIR"


@pytest.mark.integration
@pytest.mark.parametrize("panel", PANELS)
def test_live_render_of_the_panel_has_content_and_no_phantom(panel):
    """The same predicates against a capture taken from a RUNNING terminal.

    REQUIRES THE TERMINAL. Producing the input means launching MT5 with the panel attached
    and taking a background pixel read of its window (unit H5's path in
    out/wave_polish/H2.json: `h5_capture.sh start <Panel>` then a pixel read, NO window
    raise and no synthetic input). ChartScreenShot is non-functional in this Wine build
    (err 4110, measured by unit T1) and is not used.

    Point H6_LIVE_CAPTURE_DIR at a directory of <Panel>.png files to run it; without one the
    test SKIPS with this reason rather than passing vacuously.
    """
    live_dir = os.environ.get(LIVE_DIR_ENV)
    if not live_dir:
        pytest.skip("%s is not set: a live render needs a running MT5 terminal and a "
                    "background pixel read of its window (H5's capture path); no live "
                    "capture is available here, so this is NOT MEASURED" % LIVE_DIR_ENV)
    path = os.path.join(live_dir, panel + ".png")
    if not os.path.isfile(path):
        pytest.skip("no live capture at %s" % path)
    r = measure_capture(path, panel)
    assert r is not None, "%s: the panel is not in the live capture %s" % (panel, path)
    sparse = [b for b in r.bands if b[2] < ROW_INK_FLOOR]
    assert not sparse, "%s: live capture row bands below the floor: %s" % (panel, sparse[:4])
    assert not r.phantoms, "%s: live capture carries phantom value-column ink: %s" % (
        panel, r.phantoms[:4])
