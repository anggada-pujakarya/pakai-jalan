"""Pakai Jalan app icon: a sneaker outsole print as a sticker over a sonar with a halftone radar sweep (3 colours).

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
# Streetwear take, three colours: black, acid lime, off-white. Halftone radar sweep, clean sonar rings,
# and the outsole print as a sticker (acid lime, black tread, white die-cut border).
BLACK = "#0B0B0C"
ORANGE = "#FF5A1F"
ACID = "#D7FF1F"
WHITE = "#F7F5EE"
LEAD = 52.0  # radar sweep leading edge (degrees, 0 = up)


def ring_segments(r: float, gaps: list[tuple[float, float]]) -> str:
    """A ring drawn as arcs with gaps (stencil / spray look). gaps = [(start_deg, end_deg)] to leave out."""
    def pt(a):
        rad = math.radians(a - 90)
        return C + r * math.cos(rad), C + r * math.sin(rad)
    segs, cur = [], 0.0
    for g0, g1 in sorted(gaps) + [(360.0, 360.0)]:
        if g0 > cur:
            x0, y0 = pt(cur)
            x1, y1 = pt(g0)
            large = 1 if g0 - cur > 180 else 0
            segs.append(f"M{x0:.2f},{y0:.2f} A{r},{r} 0 {large},1 {x1:.2f},{y1:.2f}")
        cur = g1
    return " ".join(segs)


def halftone_sweep(lead: float, span: float = 95.0, r_max: float = 49.0, step: float = 3.0) -> str:
    dots = []
    y = C - r_max
    while y <= C + r_max:
        x = C - r_max
        while x <= C + r_max:
            dx, dy = x - C, y - C
            dist = max(abs(dx), abs(dy))  # square radar: dots fill out to the tile edge
            if 4 < dist <= r_max:
                ang = (math.degrees(math.atan2(dy, dx)) + 90) % 360
                behind = (lead - ang) % 360
                if behind <= span:
                    t = 1 - behind / span
                    rad = 1.45 * t ** 1.3
                    if rad >= 0.28:
                        dots.append(circle(round(x, 2), round(y, 2), round(rad, 2)))
            x += step
        y += step
    return " ".join(dots)


def drips(r: float = 31.0) -> str:
    """Spray-paint drips running down from the middle ring (lower left, inside the icon mask)."""
    out = []
    for ang, length, w in ((204, 5.5, 1.3), (214, 3.0, 1.0), (226, 6.5, 1.4), (238, 3.5, 1.0)):
        rad = math.radians(ang - 90)
        x, top = C + r * math.cos(rad), C + r * math.sin(rad) - 0.6
        out.append(f"M{x - w / 2:.2f},{top:.2f} L{x + w / 2:.2f},{top:.2f} L{x + w / 2:.2f},{top + length:.2f} "
                   f"A{w / 2},{w / 2} 0 0,1 {x - w / 2:.2f},{top + length:.2f} Z")
        out.append(circle(round(x, 2), round(top + length + 0.3, 2), round(w * 0.8, 2)))
    return " ".join(out)


def rsquare(h: float, r: float) -> str:
    """Rounded square centred on the canvas, half-size h, corner radius r."""
    a, b = C - h, C + h
    return (f"M{a + r:.2f},{a:.2f} H{b - r:.2f} A{r},{r} 0 0,1 {b:.2f},{a + r:.2f} V{b - r:.2f} "
            f"A{r},{r} 0 0,1 {b - r:.2f},{b:.2f} H{a + r:.2f} A{r},{r} 0 0,1 {a:.2f},{b - r:.2f} "
            f"V{a + r:.2f} A{r},{r} 0 0,1 {a + r:.2f},{a:.2f} Z")


def background() -> list[dict]:
    """Three colours only: black, acid lime, off-white. Square sonar frames, halftone sweep, nothing else."""
    ux, uy = math.cos(math.radians(LEAD - 90)), math.sin(math.radians(LEAD - 90))
    reach = 47 / max(abs(ux), abs(uy))  # sweep arm runs to the square edge
    edge = (C + reach * ux, C + reach * uy)
    return [
        {"d": "M0,0 H108 V108 H0 Z", "fill": BLACK},
        {"d": halftone_sweep(LEAD, span=90, r_max=47), "fill": ACID},
        {"d": f"M{C},{C} L{edge[0]:.2f},{edge[1]:.2f}", "stroke": ACID, "width": 2.6, "cap": "round"},
        {"d": rsquare(31.5, 7.0), "stroke": WHITE, "width": 2.2},
        {"d": rsquare(22.0, 5.0), "stroke": WHITE, "width": 1.6, "alpha": 0.55},
        {"d": rsquare(12.5, 3.0), "stroke": WHITE, "width": 1.2, "alpha": 0.35},
    ]


def footprint(mono: bool = False) -> list[dict]:
    """The outsole print as a sticker: white die-cut border, acid-lime print, black tread."""
    group = {"group": True, "rotate": -24, "px": C, "py": C + 1, "tx": 1.5, "ty": -0.5, "scale": 0.86, "children": []}
    ch = group["children"]
    if mono:
        ch.append({"d": SOLE, "fill": "#FFFFFF"})
        return [group]
    ch.append({"d": SOLE, "stroke": WHITE, "width": 6.0, "join": "round"})
    ch.append({"d": SOLE, "fill": ACID})
    ch.append({"clip": SOLE, "children": [
        {"clip": FOREFOOT_CLIP, "children": [
            {"d": herringbone(27.0, 55.5), "stroke": BLACK, "width": 1.3, "join": "round"}]},
        {"d": "M30,56.8 L80,56.8 L80,64.2 L30,64.2 Z", "fill": BLACK},
        {"clip": HEEL_CLIP, "children": [
            {"d": heel_bars(68.0, 86.5), "stroke": BLACK, "width": 1.35}]},
    ]})
    ch.append({"d": SOLE, "stroke": BLACK, "width": 1.6, "join": "round"})
    return [group]


def blips() -> list[dict]:
    return [{"d": circle(77.0, 30.5, 2.6), "fill": ACID}, {"d": circle(77.0, 30.5, 4.6), "stroke": ACID, "width": 1.0, "alpha": 0.6}]


# --------------------------------------------------------------------------- writers
def _svg_shape(s: dict, defs: list[str], counter: list[int]) -> str:
    if s.get("group"):
        inner = "".join(_svg_shape(c, defs, counter) for c in s["children"])
        sc = s.get("scale", 1)
        px, py = s.get("px", C), s.get("py", C)
        return (f'<g transform="translate({s.get("tx", 0)},{s.get("ty", 0)}) '
                f'rotate({s.get("rotate", 0)} {px} {py}) translate({px},{py}) scale({sc}) translate({-px},{-py})">{inner}</g>')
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


def svg(layers: list[dict], size: int = 108, view: tuple = (0, 0, 108, 108), mask_circle: bool = False) -> str:  # noqa: E501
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
        sc = s.get("scale", 1)
        return (f'{ind}<group android:rotation="{s.get("rotate", 0)}" android:pivotX="{s.get("px", C)}" '
                f'android:pivotY="{s.get("py", C)}" android:scaleX="{sc}" android:scaleY="{sc}" '
                f'android:translateX="{s.get("tx", 0)}" android:translateY="{s.get("ty", 0)}">\n{inner}{ind}</group>\n')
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
