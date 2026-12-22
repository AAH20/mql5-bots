"""
The H2 UI contract for the five on-chart panels (mql5/Panel_*.mq5).

WHAT THIS SUITE GOVERNS
-----------------------
Wave H2 lifts the panels' on-chart rendering to a TradingView-grade standard. The panels
currently render in MT5's default idiom: near-uniform text sizes, a colour per row, values
written inline after their label so a column of figures jitters by digit width, and no
frame. Every one of those is a claim about the SOURCE, so every one of them is guarded here
against the source text -- no compiler and no terminal are driven.

The guards, and why each has teeth:

  * CONTRAST. Every colour token is measured against the panel's own background with the
    WCAG 2.1 relative-luminance formula. Text needs 4.5:1; the frame edge is a non-text
    component and needs 3:1. A palette is verified, never eyeballed.
  * TYPE SCALE. Title > value > label, and a value larger than its label. A panel that
    flattens back to one size fails.
  * ONE ACCENT, ONE ABSENT TONE. Exactly one accent token, and an absent-value tone that
    differs from the value, label, background and accent tones -- so NOT MEASURED can never
    be confused with a measurement, on screen or in a palette.
  * ROW RHYTHM. A fixed row height and a fixed gutter, and every row's y derived from them
    through ONE primitive. A row placed at an ad-hoc pitch fails.
  * ALIGNMENT. The value column is ONE fixed x, every value is padded to the same character
    count, and the column's x is an expression over the layout constants -- not a literal.
  * NO BARE COORDINATES. No child-placement call may pass an integer literal as its x.
    Children derive from the positioned parent (the frame).
  * FRAME SIZED FROM CONTENT. The frame's width is the label column + gutter + value column
    + padding, computed from the declared constants, and the value column must fit inside it.
    A static label that does not fit the label column fails; a panel whose keys are DYNAMIC
    must carry the runtime width guard instead.
  * MOTION BUDGET. A surface repainted every tick gets NO motion: the token is 0 and no
    animation or interpolation vocabulary appears in the render path.
  * READ-ONLY. The panels carry no order path at all -- 0 order-path lines.

Every predicate is a pure function over source text, so its failure path is exercised on a
synthetic fixture rather than trusted. A guard that passes vacuously is not a guard.

Run: pytest tests/test_panel_ui_contract.py -ra   (no -q: the summary line must survive)
"""
from __future__ import annotations

import os
import re
from typing import Dict, List, Optional, Tuple

import pytest

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MQL5_DIR = os.path.join(REPO_ROOT, "mql5")

PANELS = ("Panel_Core", "Panel_Risk", "Panel_Journal", "Panel_News", "Panel_Enforcement")

# The shared ramp every panel must declare. One surface, one text ramp, ONE accent, and a
# distinct tone for an absent value.
PALETTE_TOKENS = ("UI_FONT", "UI_BG", "UI_BORDER", "UI_TITLE", "UI_LABEL", "UI_VALUE",
                  "UI_ABSENT", "UI_ACCENT", "UI_POS", "UI_NEG", "UI_MUTED",
                  "UI_TAB_ON", "UI_TAB_OFF")

# Colours that are BACKGROUNDS rather than text. Text drawn on them is checked instead.
BACKGROUND_TOKENS = ("UI_BG", "UI_TAB_ON", "UI_TAB_OFF")

# A frame edge is a non-text UI component: WCAG 1.4.11 asks for 3:1, not 4.5:1.
BORDER_MIN_RATIO = 3.0
TEXT_MIN_RATIO = 4.5

# The child-placement factories, by the argument index that carries x. Every one of them
# takes the object's name first and its x second.
PLACEMENT_CALLS = {
    "Panel_Core": (("PanelRect", 1), ("PanelLabel", 1), ("PanelButton", 1)),
    "Panel_Risk": (("UiText", 1),),
    "Panel_Journal": (("CreateLabel", 1), ("CreateButton", 1)),
    "Panel_News": (("CreateLabel", 1), ("CreateButton", 1)),
    "Panel_Enforcement": (("UiText", 1),),
}

# The token each panel declares as its frame width.
WIDTH_TOKEN = {
    "Panel_Core": "PANEL_WIDTH",
    "Panel_Risk": "RISK_W",
    "Panel_Journal": "PANEL_WIDTH",
    "Panel_News": "NEWS_W",
    "Panel_Enforcement": "ER_W",
}

# An order path, in any of its forms. The panels are read-only: none of these may appear.
ORDER_PATH = ("OrderSend", "OrderSendAsync", "PositionOpen", "PositionClose", "CTrade",
              "TRADE_ACTION_DEAL", "trade.Buy", "trade.Sell")

# Motion vocabulary that would mean the render path animates. A tick-rate surface gets none.
MOTION_WORDS = ("animate", "animation", "transition", "keyframe", "tween", "fade",
                "easing", "interpolate")
MOTION_CALLS = ("MathSin", "MathCos", "MathPow", "Sleep(")


# ------------------------------------------------------------------ reading + pure helpers


def source(panel: str) -> str:
    path = os.path.join(MQL5_DIR, panel + ".mq5")
    assert os.path.isfile(path), "expected the panel source at %s" % path
    with open(path, "r", encoding="utf-8") as fh:
        return fh.read()


def colour_tokens(src: str) -> Dict[str, Tuple[int, int, int]]:
    """Every `#define NAME C'r,g,b'` in the source, as an (r, g, b) tuple."""
    out: Dict[str, Tuple[int, int, int]] = {}
    for m in re.finditer(r"(?m)^#define\s+([A-Z_][A-Z0-9_]*)\s+C'(\d+),(\d+),(\d+)'", src):
        out[m.group(1)] = (int(m.group(2)), int(m.group(3)), int(m.group(4)))
    return out


def _srgb_to_linear(c: float) -> float:
    c = c / 255.0
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def relative_luminance(rgb: Tuple[int, int, int]) -> float:
    r, g, b = (_srgb_to_linear(v) for v in rgb)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast_ratio(fg: Tuple[int, int, int], bg: Tuple[int, int, int]) -> float:
    """The WCAG 2.1 contrast ratio between two colours."""
    a, b = relative_luminance(fg), relative_luminance(bg)
    hi, lo = max(a, b), min(a, b)
    return (hi + 0.05) / (lo + 0.05)


def failing_text_colours(src: str) -> List[str]:
    """Palette tokens whose text does not reach 4.5:1 against the panel background.

    A background token is skipped: what matters for it is the text drawn ON it, which is
    checked separately by `failing_tab_text`.
    """
    tokens = colour_tokens(src)
    bg = tokens.get("UI_BG")
    if bg is None:
        return ["UI_BG is not declared, so no contrast can be measured"]
    bad: List[str] = []
    for name, rgb in sorted(tokens.items()):
        if name in BACKGROUND_TOKENS:
            continue
        if name == "UI_BORDER":
            continue                      # a frame edge: 3:1, checked by its own test
        ratio = contrast_ratio(rgb, bg)
        if ratio < TEXT_MIN_RATIO:
            bad.append("%s %s on UI_BG is %.2f:1 (needs %.1f)" % (name, rgb, ratio, TEXT_MIN_RATIO))
    return bad


def failing_tab_text(src: str) -> List[str]:
    """Text drawn on a button background must reach 4.5:1 too."""
    tokens = colour_tokens(src)
    bad: List[str] = []
    for bg_name in ("UI_TAB_ON", "UI_TAB_OFF"):
        if bg_name not in tokens or "UI_TITLE" not in tokens:
            continue
        ratio = contrast_ratio(tokens["UI_TITLE"], tokens[bg_name])
        if ratio < TEXT_MIN_RATIO:
            bad.append("UI_TITLE on %s is %.2f:1" % (bg_name, ratio))
    return bad


def input_colour_defaults(src: str) -> Dict[str, Tuple[int, int, int]]:
    """Every `input color NAME = <literal or token>;` resolved to an (r, g, b) tuple."""
    tokens = colour_tokens(src)
    out: Dict[str, Tuple[int, int, int]] = {}
    for m in re.finditer(r"(?m)^input\s+color\s+(\w+)\s*=\s*([^;]+);", src):
        name, val = m.group(1), m.group(2).split("//")[0].strip()
        lit = re.match(r"C'(\d+),(\d+),(\d+)'$", val)
        if lit:
            out[name] = (int(lit.group(1)), int(lit.group(2)), int(lit.group(3)))
        elif val in tokens:
            out[name] = tokens[val]
    return out


def failing_input_colours(src: str) -> List[str]:
    tokens = colour_tokens(src)
    bg = tokens.get("UI_BG")
    if bg is None:
        return ["UI_BG is not declared"]
    bad: List[str] = []
    for name, rgb in sorted(input_colour_defaults(src).items()):
        ratio = contrast_ratio(rgb, bg)
        if ratio < TEXT_MIN_RATIO:
            bad.append("%s %s on UI_BG is %.2f:1" % (name, rgb, ratio))
    return bad


def define_int(src: str, name: str) -> Optional[int]:
    """The integer a `#define NAME N` or a `const int NAME = N;` carries, or None."""
    m = re.search(r"(?m)^#define\s+%s\s+(\d+)\s*(?://[^\n]*)?$" % re.escape(name), src)
    if m:
        return int(m.group(1))
    m = re.search(r"const\s+int\s+%s\s*=\s*(\d+)\s*;" % re.escape(name), src)
    return int(m.group(1)) if m else None


def collect_constants(src: str) -> Dict[str, str]:
    """Every `#define NAME <expr>` and `const int NAME = <expr>;`, as raw expression text."""
    out: Dict[str, str] = {}
    for m in re.finditer(r"(?m)^#define\s+([A-Z_][A-Z0-9_]*)\s+(.*?)\s*$", src):
        out[m.group(1)] = m.group(2).split("//")[0].strip()
    for m in re.finditer(r"(?m)^const\s+int\s+([A-Z_][A-Z0-9_]*)\s*=\s*([^;]*);", src):
        out[m.group(1)] = m.group(2).strip()
    return out


def reachable(expr: str, constants: Dict[str, str]) -> str:
    """`expr` plus the definition of every constant it names, transitively, joined.

    The terms a guard cares about (LAB_COL_W, LAY_ROW_H, ...) are NAMES. Substituting them
    for numbers would erase exactly the evidence being looked for, so the reachable set keeps
    each definition as written and the guard searches that.
    """
    seen: Dict[str, str] = {}
    frontier = [expr]
    for _ in range(20):
        nxt: List[str] = []
        for text in frontier:
            for name in set(re.findall(r"\b([A-Z_][A-Z0-9_]*)\b", text)):
                if name in constants and name not in seen:
                    seen[name] = constants[name]
                    nxt.append(constants[name])
        if not nxt:
            break
        frontier = nxt
    return expr + "\n" + "\n".join(seen.values())


def expand(expr: str, constants: Dict[str, str]) -> str:
    """Substitute every declared constant into `expr`, transitively, and return the result."""
    e = expr
    for _ in range(40):
        changed = False
        for name, val in constants.items():
            new = re.sub(r"\b%s\b" % re.escape(name), "(%s)" % val, e)
            if new != e:
                e = new
                changed = True
        if not changed:
            break
    return e


def evaluate(expr: str, constants: Dict[str, str]) -> Optional[int]:
    """Evaluate a C-preprocessor arithmetic expression built from the file's own constants.

    Returns None when a name cannot be resolved, so an unparseable width is an ERROR rather
    than a silent pass -- the false-green this suite exists to prevent.
    """
    e = expand(expr, constants)
    # a C ternary, after substitution, is a plain arithmetic choice. The branches are
    # themselves arithmetic over parentheses, so the pattern must allow them.
    e = re.sub(r"\(\s*([^?:]+?)\s*\?\s*([^:]+?)\s*:\s*([^:]+?)\s*\)",
               r"((\2) if (\1) else (\3))", e)
    stripped = re.sub(r"\b(if|else)\b", " ", e)
    if re.search(r"[A-Za-z_]", stripped):
        return None
    if re.search(r"[^0-9\s()+\-*/.<>!=]", stripped):
        return None
    try:
        return int(eval(e))                      # noqa: S307 - digits and arithmetic only
    except Exception:
        return None


def call_args(src: str, fname: str) -> List[List[str]]:
    """The top-level argument lists of every call to `fname`, paren-balanced.

    A regex cannot do this: an argument such as `UiRowY(i) + LABEL_BASELINE` carries parens,
    and a naive `[^)]*` stops inside it. The scanner tracks depth so the arguments are split
    where the compiler splits them.
    """
    calls: List[List[str]] = []
    for m in re.finditer(r"\b%s\s*\(" % re.escape(fname), src):
        i = m.end()
        depth, args, cur = 1, [], ""
        while i < len(src) and depth > 0:
            ch = src[i]
            if ch in "([{":
                depth += 1
            elif ch in ")]}":
                depth -= 1
                if depth == 0:
                    break
            if ch == "," and depth == 1:
                args.append(cur.strip())
                cur = ""
            else:
                cur += ch
            i += 1
        args.append(cur.strip())
        calls.append(args)
    return calls


def function_body(src: str, name: str) -> Optional[str]:
    """The brace-matched body of the function `name`."""
    m = re.search(r"\b%s\s*\([^;{}]*\)\s*\{" % re.escape(name), src)
    if m is None:
        return None
    open_brace = src.find("{", m.end() - 1)
    depth = 0
    for i in range(open_brace, len(src)):
        if src[i] == "{":
            depth += 1
        elif src[i] == "}":
            depth -= 1
            if depth == 0:
                return src[open_brace + 1:i]
    return None


def bare_coordinate_children(src: str, placements) -> List[str]:
    """Child-placement calls that pass an INTEGER LITERAL as their x coordinate.

    A child derives from the positioned parent. A literal x is the defect this catches: it
    is what makes a panel overlap or clip the moment the frame moves or grows.
    """
    bad: List[str] = []
    for fname, x_index in placements:
        for args in call_args(src, fname):
            if len(args) <= x_index:
                continue
            x = args[x_index]
            if re.fullmatch(r"-?\d+", x):
                bad.append("%s(..., x=%s, ...)" % (fname, x))
    return bad


def static_row_labels(src: str) -> List[str]:
    """The labels the panel writes into its label column as plain string literals."""
    labels: List[str] = []
    labels += re.findall(r'RowLabelName\(\d+\)\s*,\s*OBJPROP_TEXT\s*,\s*"([^"]*)"', src)
    labels += re.findall(r'SetRowLabel\(\s*\d+\s*,\s*"([^"]*)"\s*\)', src)
    for args in call_args(src, "PanelLabel"):
        if args and args[0].startswith('"rowLabel') and len(args) > 3:
            labels.append(args[3].strip().strip('"'))
    return [l for l in labels if l]


def oversized_static_labels(src: str) -> List[str]:
    limit = define_int(src, "LAB_COL_CHARS")
    if limit is None:
        return ["LAB_COL_CHARS is not declared"]
    return ["%r is %d chars, over the %d-char label column" % (l, len(l), limit)
            for l in static_row_labels(src) if len(l) > limit]


def unwrapped_wide_literals(src: str) -> List[str]:
    """Full-width literal lines longer than the frame's wide-line budget."""
    limit = define_int(src, "WIDE_CHARS")
    if limit is None:
        return []
    bad: List[str] = []
    for args in call_args(src, "PutRow"):
        if len(args) >= 4 and args[0] == "RK_WIDE":
            val = args[2]
            lit = re.fullmatch(r'"([^"]*)"', val)
            if lit and len(lit.group(1)) > limit:
                bad.append("%r is %d chars, over WIDE_CHARS=%d"
                           % (lit.group(1), len(lit.group(1)), limit))
    return bad


def order_path_lines(src: str) -> List[str]:
    """Every LINE carrying an order-path token, with its number."""
    out: List[str] = []
    for n, line in enumerate(src.splitlines(), 1):
        code = line.split("//")[0]
        for tok in ORDER_PATH:
            if tok in code:
                out.append("%d: %s" % (n, line.strip()))
                break
    return out


# ------------------------------------------------------------------ the files exist


def test_all_five_panel_sources_exist():
    for panel in PANELS:
        path = os.path.join(MQL5_DIR, panel + ".mq5")
        assert os.path.isfile(path), "expected the panel source at %s" % path


def test_the_panels_are_not_stubs():
    """Non-vacuity: every guard below must inspect a real panel, not an empty file."""
    for panel in PANELS:
        src = source(panel)
        assert len(src) > 5000, "%s is suspiciously small (%d bytes)" % (panel, len(src))


# ------------------------------------------------------------------ the read-only claim


def test_no_panel_carries_an_order_path():
    """0 order-path lines is the product's core claim, and it survives the render rewrite."""
    for panel in PANELS:
        hits = order_path_lines(source(panel))
        assert hits == [], "%s carries an order path:\n%s" % (panel, "\n".join(hits))


# ------------------------------------------------------------------ palette: contrast


def test_every_panel_declares_the_shared_palette():
    for panel in PANELS:
        tokens = colour_tokens(source(panel))
        missing = [t for t in PALETTE_TOKENS if t not in tokens and t != "UI_FONT"]
        assert missing == [], "%s does not declare %r" % (panel, missing)


def test_every_text_colour_meets_wcag_aa():
    """Verified, never eyeballed: 4.5:1 for every text tone against its own background."""
    for panel in PANELS:
        bad = failing_text_colours(source(panel))
        assert bad == [], "%s fails WCAG AA:\n  %s" % (panel, "\n  ".join(bad))


def test_the_frame_edge_meets_the_non_text_component_ratio():
    for panel in PANELS:
        tokens = colour_tokens(source(panel))
        assert "UI_BORDER" in tokens and "UI_BG" in tokens, panel
        ratio = contrast_ratio(tokens["UI_BORDER"], tokens["UI_BG"])
        assert ratio >= BORDER_MIN_RATIO, (
            "%s: the frame edge is %.2f:1 against the panel, under %.1f:1"
            % (panel, ratio, BORDER_MIN_RATIO))


def test_text_on_a_button_meets_wcag_aa():
    for panel in PANELS:
        bad = failing_tab_text(source(panel))
        assert bad == [], "%s: %s" % (panel, "; ".join(bad))


def test_every_input_colour_default_meets_wcag_aa():
    """An input may retint a state, but its DEFAULT must already be legible."""
    for panel in PANELS:
        bad = failing_input_colours(source(panel))
        assert bad == [], "%s: %s" % (panel, "; ".join(bad))


def test_the_contrast_check_has_teeth():
    """Mirror case: a tone below the floor must be reported, and a passing one must not."""
    low = "#define UI_BG C'18,20,26'\n#define UI_VALUE C'30,32,40'\n"
    assert failing_text_colours(low) != [], "a near-background tone must be flagged"
    good = "#define UI_BG C'18,20,26'\n#define UI_VALUE C'228,233,242'\n"
    assert failing_text_colours(good) == []


def test_the_contrast_formula_matches_known_values():
    """White on black is 21:1 and black on black is 1:1 -- the formula is not invented."""
    assert abs(contrast_ratio((255, 255, 255), (0, 0, 0)) - 21.0) < 0.01
    assert abs(contrast_ratio((0, 0, 0), (0, 0, 0)) - 1.0) < 0.01


# ------------------------------------------------------------------ palette: semantics


def test_there_is_exactly_one_accent_and_it_is_used():
    for panel in PANELS:
        src = source(panel)
        accents = [t for t in colour_tokens(src) if t.endswith("ACCENT")]
        assert len(accents) == 1, "%s declares %d accent tokens: %r" % (panel, len(accents), accents)
        assert re.search(r"\b%s\b" % re.escape(accents[0]), src.split("#define", 2)[-1]), (
            "%s declares %s but never paints with it" % (panel, accents[0]))


def test_the_absent_tone_is_distinct_and_used():
    """NOT MEASURED must be a tone of its own -- never the value, label or accent tone."""
    for panel in PANELS:
        src = source(panel)
        tokens = colour_tokens(src)
        assert "UI_ABSENT" in tokens, panel
        for other in ("UI_VALUE", "UI_LABEL", "UI_ACCENT", "UI_BG"):
            assert tokens["UI_ABSENT"] != tokens[other], (
                "%s: UI_ABSENT is the same tone as %s" % (panel, other))
        assert re.search(r"UI_ABSENT|InpAbsentColour", src.split("#define", 2)[-1]), (
            "%s declares the absent tone but never uses it" % panel)


def test_the_type_scale_has_hierarchy():
    """A title size, a value size, a label size -- and the value is bigger than its label."""
    for panel in PANELS:
        src = source(panel)
        title, value, label = (define_int(src, "TYP_TITLE"), define_int(src, "TYP_VALUE"),
                               define_int(src, "TYP_LABEL"))
        assert None not in (title, value, label), "%s does not declare the type scale" % panel
        assert title > value > label >= 8, (
            "%s: title=%s value=%s label=%s is not a hierarchy" % (panel, title, value, label))
        # A step the eye cannot see is not a hierarchy. Measured on the captured render, a
        # 2 pt step between the value and its label did not read at all; a step of at least a
        # quarter of the smaller size does.
        assert (value - label) * 4 >= label, (
            "%s: the value/label step (%d pt) is under a quarter of the label size (%d pt) "
            "and does not read on screen" % (panel, value - label, label))


# ------------------------------------------------------------------ layout: rhythm


def test_the_row_rhythm_is_fixed_and_derived():
    """A fixed row height and a fixed gutter, with every row's y coming from ONE primitive."""
    for panel in PANELS:
        src = source(panel)
        row_h, gutter = define_int(src, "LAY_ROW_H"), define_int(src, "LAY_GUTTER")
        assert row_h and row_h > 0, "%s declares no LAY_ROW_H" % panel
        assert gutter and gutter > 0, "%s declares no LAY_GUTTER" % panel
        body = function_body(src, "UiRowY")
        assert body is not None, "%s has no UiRowY layout primitive" % panel
        assert "index * LAY_ROW_H" in body, (
            "%s: UiRowY does not derive the row pitch from LAY_ROW_H: %r" % (panel, body.strip()))
        assert len(call_args(src, "UiRowY")) >= 2, (
            "%s: UiRowY is declared but the rows are not placed through it" % panel)


def frame_height_derives_from_row_height(src: str) -> bool:
    """True when the frame's height is built from the row height, however it is factored.

    Panels express this three ways: inline (`... ROWS * LAY_ROW_H ...`), through a named
    width/height constant (Risk's RISK_H), or through ONE named helper (Core's UiFrameH()).
    All three derive the height; a literal does not. The check follows each route rather
    than demanding one spelling.
    """
    m = re.search(r"g_frame\.h\s*=\s*([^;]*);", src)
    if m is None:
        return False
    expr = m.group(1).strip()
    if "LAY_ROW_H" in expr:
        return True
    helper = re.fullmatch(r"(\w+)\(\)", expr)
    if helper:
        body = function_body(src, helper.group(1))
        if body and "LAY_ROW_H" in body:
            return True
    return "LAY_ROW_H" in reachable(expr, collect_constants(src))


def test_the_frame_height_is_derived_from_the_row_count():
    for panel in PANELS:
        assert frame_height_derives_from_row_height(source(panel)), (
            "%s: the frame height is not derived from the row count and the row height" % panel)


def test_the_frame_height_check_has_teeth():
    literal = "void f(){ g_frame.h = 170; }\n"
    assert not frame_height_derives_from_row_height(literal)
    derived = "void f(){ g_frame.h = LAY_PAD_Y + ROWS * LAY_ROW_H + LAY_PAD_Y; }\n"
    assert frame_height_derives_from_row_height(derived)
    via_const = "#define H (LAY_PAD_Y + ROWS * LAY_ROW_H)\nvoid f(){ g_frame.h = H; }\n"
    assert frame_height_derives_from_row_height(via_const)
    via_helper = "int Hh(){ return ROWS * LAY_ROW_H; }\nvoid f(){ g_frame.h = Hh(); }\n"
    assert frame_height_derives_from_row_height(via_helper)


def test_no_child_carries_a_bare_coordinate():
    """Children derive from the positioned parent; an integer-literal x is the defect."""
    for panel in PANELS:
        src = source(panel)
        bad = bare_coordinate_children(src, PLACEMENT_CALLS[panel])
        assert bad == [], "%s places children at literal coordinates: %s" % (panel, "; ".join(bad))
        placed = sum(len(call_args(src, f)) for f, _ in PLACEMENT_CALLS[panel])
        assert placed >= 3, "%s: only %d placement calls found -- the guard would be vacuous" % (
            panel, placed)


def test_the_bare_coordinate_check_has_teeth():
    fixture = '#define A 1\nvoid f(){ CreateLabel("x", 10, 20, 9, clr); }\n'
    assert bare_coordinate_children(fixture, (("CreateLabel", 1),)) != []
    clean = 'void f(){ CreateLabel("x", UiLabelX(), 20, 9, clr); }\n'
    assert bare_coordinate_children(clean, (("CreateLabel", 1),)) == []


def test_every_panel_declares_a_positioned_parent():
    """The frame is the one object whose coordinates are the panel's, and it is named."""
    for panel in PANELS:
        src = source(panel)
        assert "struct UiFrame" in src and "UiFrame g_frame" in src, (
            "%s has no positioned-parent frame" % panel)
        assert re.search(r"g_frame\.x\s*=\s*[A-Za-z_]", src), (
            "%s: the frame's own origin is not taken from an input or a named constant" % panel)


# ------------------------------------------------------------------ layout: alignment


def test_the_value_column_is_one_fixed_x():
    """The numeric column's x is an expression over the layout constants, never a literal."""
    for panel in PANELS:
        src = source(panel)
        body = function_body(src, "UiValueX")
        assert body is not None, "%s has no UiValueX layout primitive" % panel
        for term in ("g_frame.x", "LAY_PAD_X", "LAB_COL_W", "LAY_GUTTER"):
            assert term in body, "%s: UiValueX does not build on %s" % (panel, term)


def test_every_value_is_padded_to_the_column_width():
    """A column of figures jitters unless every figure is the same character count."""
    for panel in PANELS:
        src = source(panel)
        assert "UiPad" in src, "%s has no value-padding helper" % panel
        body = function_body(src, "UiPad")
        assert body is not None and "VAL_CHARS" in body, (
            "%s: the padding helper does not pad to VAL_CHARS" % panel)
        # The writer that puts text on a row-value object must pad it. Core writes its
        # values inline through PanelLabel, so its build routine is checked instead.
        writers = [n for n in ("SetRowValue", "SetRowText", "DrawRows", "PanelBuild")
                   if function_body(src, n) is not None]
        padded = [n for n in writers if "UiPad(" in (function_body(src, n) or "")]
        assert padded, "%s: no routine that writes a row value pads it" % panel


# ------------------------------------------------------------------ layout: the frame fits


def test_the_frame_width_is_sized_from_its_content():
    for panel in PANELS:
        src = source(panel)
        constants = collect_constants(src)
        for name, expr in (("LAB_COL_W", "LAB_COL_CHARS * UI_CHAR_W"),
                           ("VAL_COL_W", "VAL_CHARS * UI_VAL_CHAR_W")):
            assert name in constants, "%s declares no %s" % (panel, name)
            got = evaluate(constants[name], constants)
            want = evaluate(expr, constants)
            assert got is not None and got == want, (
                "%s: %s is %r, not %s" % (panel, name, constants[name], expr))
        width_expr = constants.get(WIDTH_TOKEN[panel])
        assert width_expr, "%s declares no %s" % (panel, WIDTH_TOKEN[panel])
        terms = reachable(width_expr, constants)
        for term in ("LAB_COL_W", "VAL_COL_W", "LAY_GUTTER", "LAY_PAD_X"):
            assert term in terms, (
                "%s: %s does not build on %s (reachable: %r)"
                % (panel, WIDTH_TOKEN[panel], term, terms))


def test_the_value_column_is_sized_from_the_value_face():
    """The column must be sized from the size the VALUES are drawn at, not the labels'."""
    for panel in PANELS:
        src = source(panel)
        assert define_int(src, "UI_VAL_CHAR_W"), (
            "%s declares no advance for the value face" % panel)
        assert define_int(src, "UI_VAL_CHAR_W") > define_int(src, "UI_CHAR_W"), (
            "%s: the value face is larger than the label face, so its advance must be too" % panel)


def test_the_value_column_fits_inside_the_frame():
    """Arithmetic, not eyeballing: the column must end inside the frame's inner edge."""
    for panel in PANELS:
        src = source(panel)
        constants = collect_constants(src)
        width = evaluate(constants[WIDTH_TOKEN[panel]], constants)
        pad_x = define_int(src, "LAY_PAD_X")
        col_w = evaluate("LAY_PAD_X + LAB_COL_W + LAY_GUTTER + VAL_COL_W", constants)
        assert width is not None and col_w is not None, (
            "%s: the frame width could not be evaluated -- treat that as an ERROR" % panel)
        assert col_w + pad_x <= width, (
            "%s: the value column ends at %d but the frame is only %d wide"
            % (panel, col_w + pad_x, width))


def test_a_static_label_cannot_outgrow_its_column():
    for panel in ("Panel_Core", "Panel_Risk", "Panel_Journal"):
        src = source(panel)
        labels = static_row_labels(src)
        assert labels, "%s: no static row label found -- the guard would be vacuous" % panel
        bad = oversized_static_labels(src)
        assert bad == [], "%s: %s" % (panel, "; ".join(bad))


def test_the_static_label_check_has_teeth():
    fixture = '#define LAB_COL_CHARS 5\n#define UI_VALUE C\'228,233,242\'\n' \
              'void f(){ SetRowLabel(0, "a very long label"); }\n'
    assert oversized_static_labels(fixture) != []
    ok = '#define LAB_COL_CHARS 40\nvoid f(){ SetRowLabel(0, "short"); }\n'
    assert oversized_static_labels(ok) == []


def test_a_panel_with_dynamic_keys_carries_the_runtime_width_guard():
    """Enforcement and News take their keys from data, so the check must be in the CODE."""
    guards = {
        "Panel_Enforcement": ("StringLen(reason) <= LAB_COL_CHARS",),
        "Panel_News": ("StringLen(key) <= LAB_COL_CHARS", "StringLen(val) <= VAL_CHARS"),
    }
    for panel, needles in guards.items():
        src = source(panel)
        for needle in needles:
            assert needle in src, (
                "%s: a key or value wider than its column would collide -- missing %r"
                % (panel, needle))


def test_the_dynamic_width_guard_has_teeth():
    """The needle must be the real guard, not a phrase that merely looks like one."""
    without = "void f(){ PutRow(RK_KV, g_reasonTexts[i], count, UI_VALUE); }\n"
    assert "StringLen(reason) <= LAB_COL_CHARS" not in without


def test_a_full_width_literal_line_fits_the_frame():
    for panel in PANELS:
        bad = unwrapped_wide_literals(source(panel))
        assert bad == [], "%s: %s" % (panel, "; ".join(bad))


def test_a_digest_is_sized_for_rather_than_cut():
    """A SHA-256 is 64 characters; the frame must be declared for it, not truncate it."""
    src = source("Panel_Enforcement")
    assert define_int(src, "WIDE_CHARS") >= 64, (
        "Panel_Enforcement: WIDE_CHARS must hold a 64-character digest")
    assert "UiFit(" in src, "Panel_Enforcement must bound the lines it does not size for"


def test_a_panel_with_a_dynamic_row_count_is_clipped_to_the_chart():
    """The record panel draws as many rows as the record has; it must fit the chart."""
    src = source("Panel_Enforcement")
    assert "CHART_HEIGHT_IN_PIXELS" in src, (
        "Panel_Enforcement must read the chart height to fit its rows")
    assert function_body(src, "RowsThatFit") is not None, (
        "Panel_Enforcement must clip its row count to the chart")
    assert re.search(r"g_frame\.h\s*=\s*[^;]*RowsCount\(\)", src), (
        "Panel_Enforcement's frame height must be its drawn row count, not a fixed budget")


# ------------------------------------------------------------------ motion budget


def test_the_motion_budget_is_none():
    """A surface repainted on every tick gets NO animation. The token says so."""
    for panel in PANELS:
        src = source(panel)
        assert define_int(src, "MOTION_MS") == 0, (
            "%s: MOTION_MS must be 0 on a tick-rate surface" % panel)


def test_the_render_path_carries_no_animation_or_interpolation():
    for panel in PANELS:
        src = source(panel)
        code = "\n".join(l.split("//")[0] for l in src.splitlines())
        for word in MOTION_WORDS:
            assert word not in code.lower(), "%s: the render path names %r" % (panel, word)
        for call in MOTION_CALLS:
            assert call not in code, "%s: the render path calls %s" % (panel, call)


# ------------------------------------------------------------------ the linter still agrees


def test_every_panel_still_passes_the_static_mq5_linter():
    from harness.mq5_lint import lint_mq5
    for panel in PANELS:
        problems = lint_mq5(os.path.join(MQL5_DIR, panel + ".mq5"))
        assert problems == [], "%s: %s" % (panel, problems)


def test_the_suite_is_not_vacuous():
    """The panels are the subject; an empty discovery would make every guard above a pass."""
    assert len(PANELS) == 5
    for panel in PANELS:
        assert source(panel).strip(), panel
    with pytest.raises(AssertionError):
        source("Panel_DoesNotExist")
