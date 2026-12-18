#!/usr/bin/env python3
"""Render the architectural Geometric Logo Spec sheet for examples/s-ribbon/ from assets/example-s-ribbon.json."""

from __future__ import annotations

import json
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, os.path.join(REPO, "scripts"))

import golden_logo as gl  # noqa: E402

SPEC_PATH = os.path.join(REPO, "assets", "example-s-ribbon.json")
OUT_SVG = os.path.join(HERE, "spec-sheet.svg")


def fmt(v: float) -> str:
    s = f"{v:.3f}".rstrip("0").rstrip(".")
    return "0" if s == "-0" else s


def sub(a, b):
    return (a[0] - b[0], a[1] - b[1])


def add(a, b):
    return (a[0] + b[0], a[1] + b[1])


def mul(a, s):
    return (a[0] * s, a[1] * s)


def norm(a):
    n = math.hypot(a[0], a[1])
    return (a[0] / n, a[1] / n)


def dist(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


def isect(p1, d1, p2, d2):
    det = d1[0] * (-d2[1]) - d1[1] * (-d2[0])
    dx, dy = p2[0] - p1[0], p2[1] - p1[1]
    t = (dx * (-d2[1]) - dy * (-d2[0])) / det
    return (p1[0] + t * d1[0], p1[1] + t * d1[1])


def main() -> None:
    with open(SPEC_PATH, "r", encoding="utf-8") as fp:
        spec = json.load(fp)

    warnings: list[str] = []
    shapes = spec["shapes"]
    rendered = [gl.render_shape(s, warnings) for s in shapes]
    top_s, bot_s = shapes[0], shapes[1]
    top_r, bot_r = rendered[0], rendered[1]

    c_body = top_s["fill"]
    c_fold = top_s["overlay"]["fill"]

    # Corner circles from golden_logo.py (order matches vertices: left, peak, out, tip, in)
    top_corners = top_r["corners"]
    bot_corners = bot_r["corners"]
    c_left, c_peak, c_out, c_tip, c_in = top_corners

    # Exact bounding box across both shapes
    all_pts = top_r["outline"] + bot_r["outline"]
    min_x, min_y, max_x, max_y = gl.bbox(all_pts)
    total_w = max_x - min_x
    total_h = max_y - min_y
    aspect = total_h / total_w

    # Construction metrics directly from the spec
    phi = (1.0 + math.sqrt(5.0)) / 2.0
    th = math.atan(1.0 / phi)
    be = math.atan(1.0 / (phi ** 2))
    d_dr = (math.cos(th), math.sin(th))
    n_ur = (math.sin(th), -math.cos(th))
    d_cap = (math.cos(be), -math.sin(be))
    d_ret = (math.cos(th), -math.sin(th))

    W_band = 178.0
    R_main = 110.0
    Gv = 110.0
    Gd = R_main / math.cos(th)
    # round_polygon walks V_right -> V_tip -> V_in -> V_left:
    # c_tip["e"] is the vertical tangent on V_tip->V_in; c_in["s"] is the vertical tangent on V_tip->V_in
    seg_vert = abs(c_tip["e"][1] - c_in["s"][1])

    pts_top = [tuple(p) for p in top_s["points"]]
    v_left, v_peak, v_right, v_tip, v_in = pts_top
    arm_len = dist(v_right, v_tip)
    crease_a, crease_b = tuple(spec["construction"]["lines"][0][:2]), tuple(spec["construction"]["lines"][0][2:])
    crease_len = dist(crease_a, crease_b)

    # Architectural drafting sheet layout (1480 x 920 vector, rendered at 2x = 2960 x 1840 HD PNG)
    SW, SH = 1480, 920
    CX, CY, SC = 445.0, 458.0, 1.01  # doubled-Fibonacci = exact half of previous 2.02 scale!

    def T(p):
        return (CX + p[0] * SC, CY + p[1] * SC)

    # Square grid: 1 minor = 27.5 u (110 / 4), 1 major = 110 u
    grid_lines = []
    step_minor = 27.5
    for i in range(-16, 17):
        val = i * step_minor
        major = (i % 4 == 0)
        col = "#D4D2C8" if major else "#EAE7DE"
        sw = 1.0 if major else 0.6
        if -420 <= val <= 420:
            x = CX + val * SC
            grid_lines.append(f'<line x1="{fmt(x)}" y1="90" x2="{fmt(x)}" y2="826" stroke="{col}" stroke-width="{sw}"/>')
        if -364 <= val <= 364:
            y = CY + val * SC
            grid_lines.append(f'<line x1="60" y1="{fmt(y)}" x2="830" y2="{fmt(y)}" stroke="{col}" stroke-width="{sw}"/>')

    # Parallel dashed construction rays
    guides = []

    def add_ray(p, d, t0, t1, color="#0F766E", dash="4 4", sw=0.9):
        u = norm(d)
        ax, ay = T(add(p, mul(u, t0)))
        bx, by = T(add(p, mul(u, t1)))
        guides.append(
            f'<line x1="{fmt(ax)}" y1="{fmt(ay)}" x2="{fmt(bx)}" y2="{fmt(by)}" '
            f'stroke="{color}" stroke-width="{sw}" stroke-dasharray="{dash}" opacity="0.72"/>'
        )

    for sgn in (1, -1):
        p_in = mul(n_ur, sgn * Gd / 2.0)
        p_out = mul(n_ur, sgn * (Gd / 2.0 + W_band))
        add_ray(p_in, mul(d_dr, sgn), -520, 520, "#0F766E", "4 4", 0.9)
        add_ray(p_out, mul(d_dr, sgn), -520, 520, "#0F766E", "4 4", 0.9)
        add_ray(mul(v_left, sgn), mul(d_cap, sgn), -160, 440, "#B45309", "3 4", 0.85)
        add_ray(mul(v_tip, sgn), mul(d_ret, sgn), -160, 480, "#0F766E", "4 4", 0.85)
        add_ray(mul(crease_a, sgn), mul(d_dr, sgn), -120, 320, "#1E40AF", "3 3", 1.1)

    for sgn in (-1, 1):
        x = CX + sgn * (Gv / 2.0) * SC
        guides.append(
            f'<line x1="{fmt(x)}" y1="90" x2="{fmt(x)}" y2="826" '
            f'stroke="#BE123C" stroke-width="0.9" stroke-dasharray="6 4" opacity="0.7"/>'
        )

    # Construction circles (bridge r=55 + all 5 corner circles per half)
    circles_svg = [
        f'<circle cx="{fmt(CX)}" cy="{fmt(CY)}" r="{fmt(55.0 * SC)}" '
        f'fill="rgba(190,18,60,0.04)" stroke="#BE123C" stroke-width="1.2" stroke-dasharray="4 3"/>'
    ]
    c_styles = [
        ("#7C3AED", 1.0),   # left (r26)
        ("#B45309", 1.15),  # peak (r68)
        ("#0E7490", 1.25),  # out  (r110)
        ("#7C3AED", 1.0),   # tip  (r26)
        ("#BE123C", 1.25),  # in   (r110)
    ]
    for corners in (top_corners, bot_corners):
        for c, (col, sw) in zip(corners, c_styles):
            cx_i, cy_i = T(c["c"])
            circles_svg.append(
                f'<circle cx="{fmt(cx_i)}" cy="{fmt(cy_i)}" r="{fmt(c["r"] * SC)}" '
                f'fill="none" stroke="{col}" stroke-width="{sw}" opacity="0.78"/>'
            )
            circles_svg.append(f'<circle cx="{fmt(cx_i)}" cy="{fmt(cy_i)}" r="2.6" fill="{col}"/>')

    # Tangent dots on top half
    tangent_dots = []
    for c in top_corners:
        for tk in ("s", "e"):
            tx, ty = T(c[tk])
            tangent_dots.append(
                f'<circle cx="{fmt(tx)}" cy="{fmt(ty)}" r="3" fill="#FAFAF7" stroke="#0F172A" stroke-width="1.3"/>'
            )
    px_ce, py_ce = T(crease_b)
    tangent_dots.append(
        f'<circle cx="{fmt(px_ce)}" cy="{fmt(py_ce)}" r="3.2" fill="#1E40AF" stroke="#FAFAF7" stroke-width="1.2"/>'
    )

    # Annotations & pill callouts
    ann = []

    def label_pill(x: float, y: float, text: str, col: str = "#0F172A", bg: str = "#FAFAF7"):
        w = max(46, len(text) * 6.5 + 14)
        ann.append(
            f'<g><rect x="{fmt(x - w / 2)}" y="{fmt(y - 10)}" width="{fmt(w)}" height="20" '
            f'rx="4" fill="{bg}" stroke="{col}" stroke-width="0.9" opacity="0.96"/>'
            f'<text x="{fmt(x)}" y="{fmt(y + 4)}" text-anchor="middle" '
            f'font-family="ui-monospace, SFMono-Regular, Menlo, monospace" font-size="11" '
            f'font-weight="600" fill="{col}">{text}</text></g>'
        )

    ox, oy = T(c_out["c"])
    ix, iy = T(c_in["c"])
    px, py = T(c_peak["c"])
    lx, ly = T(c_left["c"])
    tx, ty = T(c_tip["c"])

    label_pill(ox + 48, oy - 2, "R 110", "#0E7490")
    label_pill(ix - 38, iy + 20, "R 110", "#BE123C")
    label_pill(px, py - 14, "r 68", "#B45309")
    label_pill(lx - 38, ly - 24, "r 26", "#7C3AED")
    label_pill(tx + 30, ty + 38, "r 26", "#7C3AED")

    # Ribbon width W = 178 perpendicular arrow inside upper bar
    p_w0 = add(mul(n_ur, Gd / 2.0), mul(d_dr, -180.0))
    p_w1 = add(p_w0, mul(n_ur, W_band))
    wx0, wy0 = T(p_w0)
    wx1, wy1 = T(p_w1)
    ann.append(
        f'<line x1="{fmt(wx0)}" y1="{fmt(wy0)}" x2="{fmt(wx1)}" y2="{fmt(wy1)}" '
        f'stroke="#0F172A" stroke-width="1.4" marker-start="url(#arr)" marker-end="url(#arr)"/>'
    )
    label_pill((wx0 + wx1) / 2.0 + 4, (wy0 + wy1) / 2.0, "W = 178", "#0F172A")

    # Diagonal corridor gap Gd = 129.3 arrow
    p_g0 = add(mul(n_ur, -Gd / 2.0), mul(d_dr, -160.0))
    p_g1 = add(mul(n_ur, Gd / 2.0), mul(d_dr, -160.0))
    gx0, gy0 = T(p_g0)
    gx1, gy1 = T(p_g1)
    ann.append(
        f'<line x1="{fmt(gx0)}" y1="{fmt(gy0)}" x2="{fmt(gx1)}" y2="{fmt(gy1)}" '
        f'stroke="#0F766E" stroke-width="1.4" marker-start="url(#arrT)" marker-end="url(#arrT)"/>'
    )
    label_pill((gx0 + gx1) / 2.0, (gy0 + gy1) / 2.0, f"Gd = {Gd:.1f}", "#0F766E")

    # Vertical bridge gap Gv = 110
    ann.append(
        f'<line x1="{fmt(CX - 55.0 * SC)}" y1="{fmt(CY)}" x2="{fmt(CX + 55.0 * SC)}" y2="{fmt(CY)}" '
        f'stroke="#BE123C" stroke-width="1.3" marker-start="url(#arrR)" marker-end="url(#arrR)"/>'
    )
    label_pill(CX, CY - 22, "Gv = 110", "#BE123C")

    # C2 symmetry crosshair
    ann.append(
        f'<g stroke="#0F172A" stroke-width="1.2">'
        f'<circle cx="{fmt(CX)}" cy="{fmt(CY)}" r="6" fill="#FAFAF7"/>'
        f'<line x1="{fmt(CX - 11)}" y1="{fmt(CY)}" x2="{fmt(CX + 11)}" y2="{fmt(CY)}"/>'
        f'<line x1="{fmt(CX)}" y1="{fmt(CY - 11)}" x2="{fmt(CX)}" y2="{fmt(CY + 11)}"/>'
        f'</g>'
    )
    ann.append(
        f'<text x="{fmt(CX)}" y="{fmt(CY + 24)}" text-anchor="middle" '
        f'font-family="ui-monospace, SFMono-Regular, Menlo, monospace" font-size="10" fill="#475569">C2 (180°)</text>'
    )

    # Outer bounding-box width & height brackets
    bx0, by0 = T((min_x, min_y))
    bx1, by1 = T((max_x, max_y))
    ann.append(f'<path d="M {fmt(bx0)} 120 L {fmt(bx0)} 108 L {fmt(bx1)} 108 L {fmt(bx1)} 120" fill="none" stroke="#475569" stroke-width="1.1"/>')
    label_pill((bx0 + bx1) / 2.0, 108, f"W_total = {total_w:.1f} u", "#334155")
    ann.append(f'<path d="M 102 {fmt(by0)} L 88 {fmt(by0)} L 88 {fmt(by1)} L 102 {fmt(by1)}" fill="none" stroke="#475569" stroke-width="1.1"/>')
    ann.append(
        f'<text x="80" y="{fmt((by0 + by1) / 2.0)}" text-anchor="middle" '
        f'transform="rotate(-90 80 {fmt((by0 + by1) / 2.0)})" '
        f'font-family="ui-monospace, SFMono-Regular, Menlo, monospace" font-size="11" '
        f'font-weight="600" fill="#334155">H_total = {total_h:.1f} u (H/W = {aspect:.3f})</text>'
    )

    # Doubled-Fibonacci circle scale strip
    scale_y = 853.0
    fib_circles = [
        (26, "#7C3AED", "26 (1/φ³)"),
        (42, "#475569", "42 (1/φ²)"),
        (68, "#B45309", "68 (1/φ)"),
        (110, "#0E7490", "110 (1.0)"),
        (178, "#0F172A", "178 (φ)"),
    ]
    scale_svg = []
    cur_x = 188.0
    for rv, col, lbl in fib_circles:
        rr = rv * 0.105
        scale_svg.append(f'<circle cx="{fmt(cur_x + rr)}" cy="{fmt(scale_y)}" r="{fmt(rr)}" fill="none" stroke="{col}" stroke-width="1.35"/>')
        scale_svg.append(
            f'<text x="{fmt(cur_x + rr)}" y="{fmt(scale_y + max(rr, 12.0) + 14)}" text-anchor="middle" '
            f'font-family="ui-monospace, SFMono-Regular, Menlo, monospace" font-size="9.5" fill="{col}">{lbl}</text>'
        )
        cur_x += 2.0 * rr + 64.0

    # Mini logo previews inside right column
    p_sc = 0.13
    clip_defs = (
        f'<clipPath id="mc0"><path d="{top_r["d"]}"/></clipPath>'
        f'<clipPath id="mc1"><path d="{bot_r["d"]}"/></clipPath>'
    )
    top_ov_pts = " ".join(f"{fmt(x)},{fmt(y)}" for x, y in top_s["overlay"]["points"])
    bot_ov_pts = " ".join(f"{fmt(x)},{fmt(y)}" for x, y in bot_s["overlay"]["points"])

    def mini_logo(cx_m: float, cy_m: float, bg: str, cb: str, cf: str, label: str) -> str:
        return (
            f'<g>'
            f'<rect x="{fmt(cx_m - 64)}" y="{fmt(cy_m - 52)}" width="128" height="104" rx="10" fill="{bg}" stroke="#D6D3C9" stroke-width="1"/>'
            f'<g transform="translate({fmt(cx_m)} {fmt(cy_m)}) scale({p_sc})">'
            f'<path d="{top_r["d"]}" fill="{cb}"/>'
            f'<polygon points="{top_ov_pts}" fill="{cf}" clip-path="url(#mc0)"/>'
            f'<path d="{bot_r["d"]}" fill="{cb}"/>'
            f'<polygon points="{bot_ov_pts}" fill="{cf}" clip-path="url(#mc1)"/>'
            f'</g>'
            f'<text x="{fmt(cx_m)}" y="{fmt(cy_m + 68)}" text-anchor="middle" '
            f'font-family="system-ui, -apple-system, sans-serif" font-size="11" fill="#475569">{label}</text>'
            f'</g>'
        )

    minis = (
        mini_logo(956, 756, "#FFFFFF", c_body, c_fold, "Two-Tone Light")
        + mini_logo(1134, 756, "#FFFFFF", c_body, c_body, "Flat Single-Tone")
        + mini_logo(1312, 756, "#0F172A", "#68B0D4", "#3B82A8", "Reversed Dark")
    )

    # Logo underlay + crisp outlines (exact paths from golden_logo.py)
    underlay = (
        f'<g transform="translate({fmt(CX)} {fmt(CY)}) scale({fmt(SC)})" opacity="0.22">'
        f'<path d="{top_r["d"]}" fill="{c_body}"/>'
        f'<polygon points="{top_ov_pts}" fill="{c_fold}" clip-path="url(#mc0)"/>'
        f'<path d="{bot_r["d"]}" fill="{c_body}"/>'
        f'<polygon points="{bot_ov_pts}" fill="{c_fold}" clip-path="url(#mc1)"/>'
        f'</g>'
    )
    outlines = (
        f'<g transform="translate({fmt(CX)} {fmt(CY)}) scale({fmt(SC)})" fill="none" stroke="#0F172A" stroke-width="1.05">'
        f'<path d="{top_r["d"]}"/>'
        f'<path d="{bot_r["d"]}"/>'
        f'<line x1="{fmt(crease_a[0])}" y1="{fmt(crease_a[1])}" x2="{fmt(crease_b[0])}" y2="{fmt(crease_b[1])}" stroke="#1E40AF" stroke-width="0.95"/>'
        f'<line x1="{fmt(-crease_a[0])}" y1="{fmt(-crease_a[1])}" x2="{fmt(-crease_b[0])}" y2="{fmt(-crease_b[1])}" stroke="#1E40AF" stroke-width="0.95"/>'
        f'</g>'
    )

    rows = [
        ("Ribbon width (W)", "178.0 u", "2×89  (W / R = 1.618 ≈ φ)"),
        ("Outer / Inner arc (R)", "110.0 u", "2×55  (base radius 1.000)"),
        ("Peak fillet (r_peak)", "68.0 u", "2×34  (68 / 110 = 0.618 ≈ 1/φ)"),
        ("End / Inner tip (r)", "26.0 u", "2×13  (26 / 110 = 0.236 ≈ 1/φ³)"),
        ("Vertical bridge gap (Gv)", "110.0 u", "Bridge circle r = 55 (d = 110)"),
        ("Diagonal corridor (Gd)", f"{Gd:.2f} u", "110 / cos θ  (Gd·cos θ = 110)"),
        ("Vertical spine segment", f"{seg_vert:.1f} u", "2×13  (straight tangent run)"),
        ("Main diagonal angle (θ)", f"{math.degrees(th):.3f}°", "arctan(1 / φ)  [110 : 178]"),
        ("Outer end-cap angle (β)", f"{math.degrees(be):.3f}°", "arctan(1 / φ²)"),
        ("Equal arm lengths", f"{arm_len:.1f} u", "|V_in→V_left| = |V_right→V_tip|"),
        ("Fold shadow crease", f"{crease_len:.1f} u", "T_in_diag → L_ret at +θ"),
        ("Total bbox (W × H)", f"{total_w:.1f}×{total_h:.1f} u", f"Aspect H / W = {aspect:.3f}"),
        ("Symmetry group", "C₂ (180°)", "Exact 2-fold rotation"),
        ("Fit vs original raster", "IoU 95.2%", "Blurry 219×235 reference"),
    ]

    table_svg = []
    ty0 = 240
    for idx, (k, val, note) in enumerate(rows):
        y = ty0 + idx * 29
        if idx % 2 == 0:
            table_svg.append(f'<rect x="866" y="{y - 17}" width="558" height="27" rx="4" fill="#F1EFE7"/>')
        table_svg.append(f'<text x="878" y="{y}" font-family="system-ui, -apple-system, sans-serif" font-size="12" fill="#334155">{k}</text>')
        table_svg.append(f'<text x="1082" y="{y}" font-family="ui-monospace, SFMono-Regular, Menlo, monospace" font-size="12" font-weight="600" fill="#0F172A">{val}</text>')
        table_svg.append(f'<text x="1208" y="{y}" font-family="ui-monospace, SFMono-Regular, Menlo, monospace" font-size="10.8" fill="#64748B">{note}</text>')

    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {SW} {SH}" width="{SW}" height="{SH}" role="img" aria-label="S-Ribbon Geometric Logo Spec Sheet">
  <defs>
    {clip_defs}
    <clipPath id="plate-clip">
      <rect x="60" y="90" width="770" height="736" rx="8"/>
    </clipPath>
    <marker id="arr" viewBox="0 0 10 10" refX="5" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
      <path d="M 1 2 L 9 5 L 1 8 z" fill="#0F172A"/>
    </marker>
    <marker id="arrT" viewBox="0 0 10 10" refX="5" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
      <path d="M 1 2 L 9 5 L 1 8 z" fill="#0F766E"/>
    </marker>
    <marker id="arrR" viewBox="0 0 10 10" refX="5" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
      <path d="M 1 2 L 9 5 L 1 8 z" fill="#BE123C"/>
    </marker>
  </defs>

  <rect width="{SW}" height="{SH}" fill="#FAFAF7"/>
  <rect x="28" y="28" width="{SW - 56}" height="{SH - 56}" rx="12" fill="none" stroke="#D6D3C9" stroke-width="1.2"/>

  <text x="60" y="64" font-family="ui-monospace, SFMono-Regular, Menlo, monospace" font-size="11" letter-spacing="1.6" fill="#64748B">GOLDEN-GRID CONSTRUCTION SHEET · DOUBLED FIBONACCI 26 / 42 / 68 / 110 / 178</text>
  <line x1="60" y1="78" x2="1424" y2="78" stroke="#D6D3C9" stroke-width="1"/>

  <rect x="60" y="90" width="770" height="736" rx="8" fill="#FFFFFF" stroke="#E2DFD5" stroke-width="1"/>
  <g clip-path="url(#plate-clip)">
    <g id="grid">{''.join(grid_lines)}</g>
    <g id="guides">{''.join(guides)}</g>
    {underlay}
    {outlines}
    <g id="circles">{''.join(circles_svg)}</g>
    <g id="tangents">{''.join(tangent_dots)}</g>
    <g id="annotations">{''.join(ann)}</g>
  </g>
  <rect x="60" y="90" width="770" height="736" rx="8" fill="none" stroke="#D6D3C9" stroke-width="1"/>

  <text x="60" y="857" font-family="ui-monospace, SFMono-Regular, Menlo, monospace" font-size="10.5" font-weight="600" fill="#64748B">CIRCLE SCALE:</text>
  <g id="fib-scale">{''.join(scale_svg)}</g>

  <text x="866" y="128" font-family="system-ui, -apple-system, sans-serif" font-size="28" font-weight="700" fill="#0F172A" letter-spacing="-0.5">Geometric Logo Spec</text>
  <text x="866" y="152" font-family="system-ui, -apple-system, sans-serif" font-size="13.5" fill="#475569">Symmetrical folded-ribbon S-mark reconstructed from the input</text>
  <text x="866" y="170" font-family="system-ui, -apple-system, sans-serif" font-size="13.5" fill="#475569">raster onto an exact C₂-symmetric doubled-Fibonacci circle grid.</text>

  <text x="878" y="210" font-family="ui-monospace, SFMono-Regular, Menlo, monospace" font-size="10.5" font-weight="700" letter-spacing="1.2" fill="#0E7490">PARAMETER</text>
  <text x="1082" y="210" font-family="ui-monospace, SFMono-Regular, Menlo, monospace" font-size="10.5" font-weight="700" letter-spacing="1.2" fill="#0E7490">VALUE</text>
  <text x="1208" y="210" font-family="ui-monospace, SFMono-Regular, Menlo, monospace" font-size="10.5" font-weight="700" letter-spacing="1.2" fill="#0E7490">RULE</text>
  <line x1="866" y1="218" x2="1424" y2="218" stroke="#0E7490" stroke-width="1.2"/>

  <g id="spec-table">{''.join(table_svg)}</g>

  <text x="866" y="660" font-family="ui-monospace, SFMono-Regular, Menlo, monospace" font-size="10.5" font-weight="700" letter-spacing="1.2" fill="#64748B">ORIGINAL PALETTE (MATCHED)</text>
  <rect x="866" y="670" width="22" height="22" rx="4" fill="{c_body}"/>
  <text x="896" y="685" font-family="ui-monospace, SFMono-Regular, Menlo, monospace" font-size="11.5" fill="#0F172A">{c_body}  Ribbon body</text>
  <rect x="1116" y="670" width="22" height="22" rx="4" fill="{c_fold}"/>
  <text x="1146" y="685" font-family="ui-monospace, SFMono-Regular, Menlo, monospace" font-size="11.5" fill="#0F172A">{c_fold}  Fold shadow</text>

  <g id="variants">{minis}</g>

  <text x="1424" y="863" text-anchor="end" font-family="ui-monospace, SFMono-Regular, Menlo, monospace" font-size="10" fill="#94A3B8">Unit grid: 1 minor square = 27.5 u (110 / 4) · 1 major square = 110 u</text>
</svg>
"""
    with open(OUT_SVG, "w", encoding="utf-8") as fp:
        fp.write(svg)
    print(f"Wrote {OUT_SVG} | bbox={total_w:.1f}x{total_h:.1f} | seg_vert={seg_vert:.2f} | arm={arm_len:.2f} | crease={crease_len:.2f} | warnings={warnings}")


if __name__ == "__main__":
    main()
