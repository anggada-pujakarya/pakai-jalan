"""Pakai Jalan app icon: a sneaker outsole print stamped on asphalt, over a sonar/radar sweep.

One source of truth → Android vector drawables (adaptive icon background / foreground / monochrome,
header mark) + an SVG preview. Run: python3 tools/icon/make_icon.py  (writes into android/app/src/main/res).
"""
from __future__ import annotations

import math
import os
import random

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
RES = os.path.join(ROOT, "android", "app", "src", "main", "res")

ASPHALT = "#121416"
ASPHALT_2 = "#1B1E21"
LIME = "#C8FF1A"
PAPER = "#F2EFE6"
C = 54.0  # centre of the 108 x 108 adaptive canvas

# --------------------------------------------------------------------------- geometry
SOLE = ("M55,23 C63.5,23 68.5,30.5 68.5,39.5 C68.5,48.5 63.6,53.8 62.6,59.6 C62,63.6 65.6,68 65.6,74.2 "
        "C65.6,80.8 60.6,85.6 54.8,85.6 C49,85.6 44.4,80.8 44.4,74.6 C44.4,68.6 47.4,63.6 47.4,58.2 "
        "C47.4,52.2 41,47.8 41,38.8 C41,29.8 47,23 55,23 Z")
FOREFOOT_CLIP = "M30,18 L80,18 L80,57 L30,57 Z"
HEEL_CLIP = "M30,64.5 L80,64.5 L80,92 L30,92 Z"


def herringbone(y0: float, y1: float, step: float = 3.5) -> str:
    """Zig-zag lugs across the forefoot (classic court-shoe herringbone)."""
    parts = []
    y = y0
    while y <= y1:
        pts = []
        x = 36.0
        up = True
        while x <= 74:
            pts.append(f"{x:.1f},{y + (0 if up else 1.9):.1f}")
            x += 2.6
            up = not up
        parts.append("M" + " L".join(pts))
        y += step
    return " ".join(parts)


def heel_bars(y0: float, y1: float, step: float = 3.3) -> str:
    parts = []
    y = y0
    while y <= y1:
        parts.append(f"M36,{y:.1f} L74,{y - 1.6:.1f}")
        y += step
    return " ".join(parts)


def arc_wedge(cx, cy, r, a0, a1) -> str:
    """Pie slice from angle a0 to a1 (degrees, 0 = up, clockwise)."""
    def pt(a):
        rad = math.radians(a - 90)
        return cx + r * math.cos(rad), cy + r * math.sin(rad)
    x0, y0 = pt(a0)
    x1, y1 = pt(a1)
    large = 1 if (a1 - a0) % 360 > 180 else 0
    return f"M{cx},{cy} L{x0:.2f},{y0:.2f} A{r},{r} 0 {large},1 {x1:.2f},{y1:.2f} Z"


def circle(cx, cy, r) -> str:
    return f"M{cx - r:.2f},{cy:.2f} A{r},{r} 0 1,1 {cx + r:.2f},{cy:.2f} A{r},{r} 0 1,1 {cx - r:.2f},{cy:.2f} Z"


def grain(seed: int = 7, n: int = 140, box=(0, 0, 108, 108), rmin=0.25, rmax=0.7) -> str:
    rnd = random.Random(seed)
    x0, y0, x1, y1 = box
    return " ".join(circle(round(rnd.uniform(x0, x1), 1), round(rnd.uniform(y0, y1), 1), round(rnd.uniform(rmin, rmax), 2))
                    for _ in range(n))


# --------------------------------------------------------------------------- layers (shape dicts)
def background() -> list[dict]:
    shapes = [
        {"d": "M0,0 H108 V108 H0 Z", "fill": ASPHALT},
        {"d": grain(), "fill": "#FFFFFF", "alpha": 0.045},
        {"d": grain(11, 90), "fill": "#000000", "alpha": 0.35},
    ]
    # sonar sweep: trailing wedges fade out behind the leading edge
    lead = 58.0
    for span, alpha in ((70, 0.07), (45, 0.10), (24, 0.16), (10, 0.24)):
        shapes.append({"d": arc_wedge(C, C, 47, lead - span, lead), "fill": LIME, "alpha": alpha})
    for r, a in ((14, 0.35), (25, 0.28), (36, 0.22), (47, 0.16)):
        shapes.append({"d": circle(C, C, r), "stroke": LIME, "width": 1.1, "alpha": a})
    shapes.append({"d": f"M{C},6 V102 M6,{C} H102", "stroke": LIME, "width": 0.6, "alpha": 0.12})
    rad = math.radians(lead - 90)
    shapes.append({"d": f"M{C},{C} L{C + 47 * math.cos(rad):.2f},{C + 47 * math.sin(rad):.2f}",
                   "stroke": LIME, "width": 1.6, "alpha": 0.9, "cap": "round"})
    return shapes


def footprint(mono: bool = False) -> list[dict]:
    """The outsole print, stamped slightly rotated (mid-stride)."""
    ink = "#FFFFFF" if mono else PAPER
    cut = ASPHALT
    group = {"group": True, "rotate": -22, "px": C, "py": C + 1, "tx": 1.5, "ty": 0, "children": []}
    ch = group["children"]
    ch.append({"d": SOLE, "fill": ink})
    if not mono:
        # tread: lugs cut out of the print (forefoot herringbone, heel bars, arch gap)
        ch.append({"clip": SOLE, "children": [
            {"clip": FOREFOOT_CLIP, "children": [
                {"d": herringbone(27.0, 55.5), "stroke": cut, "width": 1.0, "join": "round"}]},
            # arch doesn't touch the ground: forefoot and heel print separately
            {"d": "M30,56.8 L80,56.8 L80,64.2 L30,64.2 Z", "fill": cut},
            {"clip": HEEL_CLIP, "children": [
                {"d": heel_bars(68.0, 86.5), "stroke": cut, "width": 1.05}]},
            # worn, stamped-ink texture
            {"d": grain(23, 110, box=(38, 20, 72, 88), rmin=0.2, rmax=0.65), "fill": cut, "alpha": 0.85},
            {"d": SOLE, "stroke": cut, "width": 1.4},
        ]})
    return [group]


def blips() -> list[dict]:
    out = []
    for (x, y, r) in ((78.5, 33.5, 2.4), (31.5, 71.5, 1.7), (73.5, 77.0, 1.3)):
        out.append({"d": circle(x, y, r * 2.4), "fill": LIME, "alpha": 0.18})
        out.append({"d": circle(x, y, r), "fill": LIME})
    return out


# --------------------------------------------------------------------------- writers
def _svg_shape(s: dict, defs: list[str], counter: list[int]) -> str:
    if s.get("group"):
        inner = "".join(_svg_shape(c, defs, counter) for c in s["children"])
        return (f'<g transform="translate({s.get("tx", 0)},{s.get("ty", 0)}) '
                f'rotate({s.get("rotate", 0)} {s.get("px", C)} {s.get("py", C)})">{inner}</g>')
    if "clip" in s:
        counter[0] += 1
        cid = f"c{counter[0]}"
        defs.append(f'<clipPath id="{cid}"><path d="{s["clip"]}"/></clipPath>')
        inner = "".join(_svg_shape(c, defs, counter) for c in s["children"])
        return f'<g clip-path="url(#{cid})">{inner}</g>'
    a = s.get("alpha", 1)
    if "stroke" in s:
        return (f'<path d="{s["d"]}" fill="none" stroke="{s["stroke"]}" stroke-width="{s["width"]}" '
                f'stroke-opacity="{a}" stroke-linecap="{s.get("cap", "butt")}" stroke-linejoin="{s.get("join", "miter")}"/>')
    return f'<path d="{s["d"]}" fill="{s["fill"]}" fill-opacity="{a}"/>'


def svg(layers: list[dict], size: int = 108, view: tuple = (0, 0, 108, 108), mask_circle: bool = False) -> str:
    defs: list[str] = []
    counter = [0]
    body = "".join(_svg_shape(s, defs, counter) for s in layers)
    if mask_circle:
        defs.append('<clipPath id="mask"><circle cx="54" cy="54" r="36"/></clipPath>')
        body = f'<g clip-path="url(#mask)">{body}</g>'
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{size}" height="{size}" '
            f'viewBox="{" ".join(map(str, view))}"><defs>{"".join(defs)}</defs>{body}</svg>')


def _vd_shape(s: dict, ind: str) -> str:
    if s.get("group"):
        inner = "".join(_vd_shape(c, ind + "    ") for c in s["children"])
        return (f'{ind}<group android:rotation="{s.get("rotate", 0)}" android:pivotX="{s.get("px", C)}" '
                f'android:pivotY="{s.get("py", C)}" android:translateX="{s.get("tx", 0)}" '
                f'android:translateY="{s.get("ty", 0)}">\n{inner}{ind}</group>\n')
    if "clip" in s:
        inner = "".join(_vd_shape(c, ind + "    ") for c in s["children"])
        return (f'{ind}<group>\n{ind}    <clip-path android:pathData="{s["clip"]}" />\n{inner}{ind}</group>\n')
    a = s.get("alpha", 1)
    if "stroke" in s:
        cap = s.get("cap", "butt")
        join = s.get("join", "miter")
        return (f'{ind}<path android:pathData="{s["d"]}" android:strokeColor="{s["stroke"]}" '
                f'android:strokeWidth="{s["width"]}" android:strokeAlpha="{a}" android:strokeLineCap="{cap}" '
                f'android:strokeLineJoin="{join}" android:fillColor="#00000000" />\n')
    return f'{ind}<path android:pathData="{s["d"]}" android:fillColor="{s["fill"]}" android:fillAlpha="{a}" />\n'


def vector(layers: list[dict], comment: str, size_dp: int = 108, viewport: int = 108, offset: float = 0) -> str:
    inner = "".join(_vd_shape(s, "        ") for s in layers)
    return (f'<?xml version="1.0" encoding="utf-8"?>\n<!-- {comment} (generated by tools/icon/make_icon.py) -->\n'
            f'<vector xmlns:android="http://schemas.android.com/apk/res/android"\n'
            f'    android:width="{size_dp}dp"\n    android:height="{size_dp}dp"\n'
            f'    android:viewportWidth="{viewport}"\n    android:viewportHeight="{viewport}">\n'
            f'    <group android:translateX="{-offset}" android:translateY="{-offset}">\n{inner}    </group>\n</vector>\n')


def main() -> None:
    bg, fg = background(), footprint() + blips()
    d = os.path.join(RES, "drawable")
    os.makedirs(d, exist_ok=True)
    files = {
        "ic_launcher_background.xml": vector(bg, "Asphalt + sonar rings + radar sweep"),
        "ic_launcher_foreground.xml": vector(fg, "Sneaker outsole print + radar blips"),
        "ic_launcher_monochrome.xml": vector(footprint(mono=True), "Themed-icon silhouette"),
        # header mark: the visible (safe-zone) part of the adaptive icon, as one drawable
        "ic_brand_mark.xml": vector(bg + fg, "Header app mark", size_dp=48, viewport=72, offset=18),
    }
    for name, text in files.items():
        with open(os.path.join(d, name), "w") as fh:
            fh.write(text)
    prev = os.path.join(ROOT, "tools", "icon")
    with open(os.path.join(prev, "preview_full.svg"), "w") as fh:
        fh.write(svg(bg + fg, 432))
    with open(os.path.join(prev, "preview_masked.svg"), "w") as fh:
        fh.write(svg(bg + fg, 432, mask_circle=True))
    with open(os.path.join(prev, "preview_mark.svg"), "w") as fh:
        fh.write(svg(bg + fg, 144, view=(18, 18, 72, 72)))
    print("icon written")


if __name__ == "__main__":
    main()
