#!/usr/bin/env python3
"""Render a logo and its construction sheet from one JSON spec, and check the geometry.

Usage: python3 golden_logo.py spec.json --out OUTDIR
       python3 golden_logo.py selftest

Spec (logo units, y grows downward):
{
  "name": "Brand",
  "shapes": [
    {"id": "stem", "points": [[x, y], ...], "radii": 13 | [r0, r1, ...]},   # polygon, rounded corners
    {"id": "dot", "type": "circle", "center": [x, y], "r": 21},
    {"id": "hook", "type": "arc", "center": [x, y], "r": 110, "inner": 42, "from": 0, "to": 128.17,
     "lead": 220, "radii": 10},              # ring segment with exact arcs; lead = straight stem
    {"id": "eye", "type": "ellipse", "center": [x, y], "rx": 55, "ry": 34, "rotate": 0},
    {"id": "ring", "type": "circle", "center": [x, y], "r": 89,
     "holes": [{"type": "circle", "center": [x, y], "r": 42}]}             # holes: any shape type
  ],
  each shape may have "fill": "#hex" | {"colors": [c1, c2, ...], "from": [x, y], "to": [x, y]}
  and "overlay": {"points": [...], "fill": "#hex"} (a second tone clipped to the shape)

  "grids": ["edges", "box", "phi", "spiral", "square", "diagonal"],  # corner circles always drawn
  "square_grid": {"unit": 21, "origin": [x, y]},     # for "square"; default unit ~ size/13, origin = box corner
  "rings": {"center": [x, y], "radii": [21, 34, 55]},
  "construction": {"circles": [[x, y, r], ...], "ellipses": [[x, y, rx, ry, rot], ...],
                   "lines": [[x1, y1, x2, y2], ...]},  # the guides the logo was built from
  "reference": {"image": "ref.png", "x": 0, "y": 0, "width": 212, "height": 343, "opacity": 0.35},
  "clear_space": 88,
  "background": "#FFFFFF",      # optional: logo.svg and icon.svg are transparent without it
  "levels": {"cap": y, "x": y, "baseline": y, "descender": y},   # named lines on the sheet
  "trace": false,     # true only for an exact copy: silences the "off the golden grid" warning
  "spacing": {...},   # optional, see spacing.py; give the shapes of one letter the same "element"
  "palette": ["#hex", ...],                           # extra swatches for coloring_page.py
  "wordmark": {"text": "Brand", "font": "/path.ttf", "cap_height": 81, "gap": 50, "fill": "#hex"}
}
A round bowl is one polygon vertex where its two tangent edges meet, with a large radius.
Compute positions with geom.py (tangent circles, intersections, golden cuts), not by eye.
"""
import argparse
import base64
import json
import math
import os
import re
import sys
from xml.sax.saxutils import escape

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import geom  # noqa: E402
import spacing  # noqa: E402

PHI = geom.PHI
FIB = geom.FIB
GUIDE, GREY, INK, TEAL = "#E8743B", "#64748B", "#0F172A", "#0F766E"
SPACE = "#BE185D"     # spacing marks between elements


def sub(a, b):
    return (a[0] - b[0], a[1] - b[1])


def unit(v):
    n = math.hypot(*v)
    return (v[0] / n, v[1] / n)


def n2(v):
    return f"{v:.2f}".rstrip("0").rstrip(".")


# ---------------------------------------------------------------- shapes
def n4(v):
    return f"{v:.4f}"


def short_arcs(c, rx, ry, rot, a0, a1, pieces=4):
    """Path data for an elliptical arc in short pieces, from the angle a0 to a1 (radians)."""
    out = ""
    for k in range(1, pieces + 1):
        p = geom.ellipse_point(c, rx, ry, rot, a0 + (a1 - a0) * k / pieces)
        out += f"A{n4(rx)} {n4(ry)} {n4(rot)} 0 {1 if a1 > a0 else 0} {n4(p[0])} {n4(p[1])}"
    return out


def round_polygon(shape, warnings, fine=False):
    """Return (path data, corner circles, straight edges, outline polyline)."""
    n2 = n4 if fine else globals()["n2"]
    pts = [tuple(p) for p in shape["points"]]
    radii = shape.get("radii", 0)
    n = len(pts)
    if not isinstance(radii, list):
        radii = [radii] * n
    if len(radii) != n:
        raise SystemExit(f"{shape.get('id')}: {n} points but {len(radii)} radii")
    keep = [i for i in range(n) if math.dist(pts[i], pts[i - 1]) > 1e-6]     # a repeated point has no direction
    if len(keep) < 3:
        raise SystemExit(f"{shape.get('id')}: a polygon needs at least 3 different points")
    if len(keep) < n:
        warnings.append(f"{shape.get('id')}: repeated point skipped")
        pts, radii, n = [pts[i] for i in keep], [radii[i] for i in keep], len(keep)
    corners = []
    for i in range(n):
        p0, p1, p2 = pts[i - 1], pts[i], pts[(i + 1) % n]
        a, b = unit(sub(p0, p1)), unit(sub(p2, p1))
        th = math.acos(max(-1.0, min(1.0, a[0] * b[0] + a[1] * b[1])))
        r = radii[i]
        if r <= 0 or th < 1e-6 or math.pi - th < 1e-6:
            corners.append(dict(s=p1, e=p1, r=0, d=0, c=None, sweep=0))
            continue
        d = r / math.tan(th / 2)
        bis = unit((a[0] + b[0], a[1] + b[1]))
        dist = r / math.sin(th / 2)
        turn = (p1[0] - p0[0]) * (p2[1] - p1[1]) - (p1[1] - p0[1]) * (p2[0] - p1[0])
        corners.append(dict(
            s=(p1[0] + a[0] * d, p1[1] + a[1] * d),
            e=(p1[0] + b[0] * d, p1[1] + b[1] * d),
            c=(p1[0] + bis[0] * dist, p1[1] + bis[1] * dist),
            r=r, d=d, sweep=1 if turn > 0 else 0, v=p1, a=a, b=b))
    for i in range(n):
        j = (i + 1) % n
        length = math.dist(pts[i], pts[j])
        need = corners[i]["d"] + corners[j]["d"]
        if need > length + 0.01:
            warnings.append(f"{shape.get('id')}: radii at points {i} and {j} overlap "
                            f"(need {need:.1f}, edge is {length:.1f}); use a smaller radius")

    d = f"M{n2(corners[0]['s'][0])} {n2(corners[0]['s'][1])}"
    outline, edges = [], []
    for i, c in enumerate(corners):
        if i:
            d += f"L{n2(c['s'][0])} {n2(c['s'][1])}"
        if c["r"]:
            d += f"A{n2(c['r'])} {n2(c['r'])} 0 0 {c['sweep']} {n2(c['e'][0])} {n2(c['e'][1])}"
            a0 = math.atan2(c["s"][1] - c["c"][1], c["s"][0] - c["c"][0])
            a1 = math.atan2(c["e"][1] - c["c"][1], c["e"][0] - c["c"][0])
            delta = (a1 - a0 + math.pi) % (2 * math.pi) - math.pi
            outline += [(c["c"][0] + c["r"] * math.cos(a0 + delta * k / 48),
                         c["c"][1] + c["r"] * math.sin(a0 + delta * k / 48)) for k in range(49)]
        else:
            outline.append(c["s"])
        nxt = corners[(i + 1) % n]
        if math.dist(c["e"], nxt["s"]) > 1:
            edges.append((c["e"], nxt["s"], shape.get("id")))
    return d + "Z", [c for c in corners if c["r"]], edges, outline


def arc_band(shape, warnings, fine=False):
    """A ring segment with exact arcs, for hooks and open curves: {"type": "arc", "center", "r" (outer),
    "inner", "from", "to" (degrees, clockwise on screen from the +x axis), "lead" (straight stem before
    the start, 0 for none), "radii" (one corner radius)}. The sweep "to" - "from" is under 360 degrees
    and longer than what the corners of the ends take up."""
    (cx, cy), R, r = shape["center"], shape["r"], shape["inner"]
    a0, a1 = math.radians(shape["from"]), math.radians(shape["to"])
    lead, k = shape.get("lead", 0), shape.get("radii", 0)
    at = lambda rad, a: (cx + rad * math.cos(a), cy + rad * math.sin(a))
    move = lambda p, v, s: (p[0] + v[0] * s, p[1] + v[1] * s)
    out_u, fwd = (math.cos(a0), math.sin(a0)), (-math.sin(a0), math.cos(a0))
    if not 0 < r < R or a1 <= a0 or k * 2 > R - r:
        raise SystemExit(f"{shape.get('id')}: an arc needs 0 < inner < r, from < to and radii <= half the band")
    # outside these two limits the path wraps round and draws something else, without any error
    if a1 - a0 >= 2 * math.pi - 1e-9:
        raise SystemExit(f"{shape.get('id')}: an arc sweeps less than 360 degrees, not {n2(shape['to'] - shape['from'])}; "
                         "a full ring is a circle with a hole")
    ends = 1 if lead else 2
    least = ends * math.asin(k / (r + k))
    if k and a1 - a0 <= least:
        raise SystemExit(f"{shape.get('id')}: an arc of {n2(shape['to'] - shape['from'])} degrees cannot hold r{n2(k)} "
                         f"corners; sweep more than {n2(math.degrees(least))} degrees or use a smaller radius")

    def end_corner(angle, sign, outer):
        """(tangent point on the arc, its angle, tangent point on the radial cut, centre)"""
        rad, dist = (R, R - k) if outer else (r, r + k)
        d = math.asin(k / dist) if k else 0.0
        return at(rad, angle + sign * d), angle + sign * d, at(dist * math.cos(d), angle), at(dist, angle + sign * d)

    cmds, outline, edges, corners = [], [], [], []
    pos, num = [None], n4 if fine else n2

    def start(p):
        cmds.append(f"M{num(p[0])} {num(p[1])}")
        outline.append(p)
        pos[0] = p

    def line(p):
        if math.dist(pos[0], p) > 1:
            edges.append((pos[0], p, shape.get("id")))
        cmds.append(f"L{num(p[0])} {num(p[1])}")
        outline.append(p)
        pos[0] = p

    def arc(c, rad, p, sweep=1, fillet=False):
        s = pos[0]
        b0 = math.atan2(s[1] - c[1], s[0] - c[0])
        delta = (math.atan2(p[1] - c[1], p[0] - c[0]) - b0) % (2 * math.pi)
        if not sweep:
            delta -= 2 * math.pi
        if fine and not fillet:
            cmds.append(short_arcs(c, rad, rad, 0, b0, b0 + delta))
        else:
            cmds.append(f"A{num(rad)} {num(rad)} 0 {1 if abs(delta) > math.pi else 0} {sweep} {num(p[0])} {num(p[1])}")
        outline.extend((c[0] + rad * math.cos(b0 + delta * i / 60), c[1] + rad * math.sin(b0 + delta * i / 60))
                       for i in range(1, 61))
        if fillet:
            corners.append(dict(s=s, e=p, c=c, r=rad, d=rad, sweep=sweep))
        pos[0] = p

    o1, i1 = end_corner(a1, -1, True), end_corner(a1, -1, False)
    if lead:
        qo, qi = move(at(R, a0), fwd, -lead), move(at(r, a0), fwd, -lead)
        start(move(qo, out_u, -k))
        if k:
            arc(move(move(qo, out_u, -k), fwd, k), k, move(qo, fwd, k), fillet=True)
        line(at(R, a0))
    else:
        o0, i0 = end_corner(a0, 1, True), end_corner(a0, 1, False)
        start(o0[2])
        if k:
            arc(o0[3], k, o0[0], fillet=True)
    arc((cx, cy), R, o1[0])
    if k:
        arc(o1[3], k, o1[2], fillet=True)
    line(i1[2])
    if k:
        arc(i1[3], k, i1[0], fillet=True)
    if lead:
        arc((cx, cy), r, at(r, a0), sweep=0)
        line(move(qi, fwd, k))
        if k:
            arc(move(move(qi, out_u, k), fwd, k), k, move(qi, out_u, k), fillet=True)
        line(move(qo, out_u, -k))
    else:
        arc((cx, cy), r, i0[0], sweep=0)
        if k:
            arc(i0[3], k, i0[2], fillet=True)
        line(o0[2])
    return "".join(cmds) + "Z", corners, edges, outline


def shape_kind(shape):
    if "type" in shape:
        return shape["type"]
    if "rx" in shape:
        return "ellipse"
    if "r" in shape and "center" in shape:
        return "circle"
    return "polygon"


def render_shape(shape, warnings, sid=None, fine=False):
    """dict(d, corners, edges, outline, holes, curves, evenodd) for any shape type.
    fine: path data for a moving shape, more decimals and no arc longer than 90 degrees."""
    sid = sid or shape.get("id", "shape")
    kind = shape_kind(shape)
    curves = []
    if kind == "polygon":
        d, corners, edges, outline = round_polygon(dict(shape, id=sid), warnings, fine)
    elif kind == "arc":
        d, corners, edges, outline = arc_band(dict(shape, id=sid), warnings, fine)
        curves += [("circle", tuple(shape["center"]), shape[key], "part", shape["from"], shape["to"])
                   for key in ("r", "inner")]            # part of a circle: the angles say which part
    elif kind == "circle":
        (cx, cy), r = shape["center"], shape["r"]
        d = (f"M{n2(cx - r)} {n2(cy)}A{n2(r)} {n2(r)} 0 1 0 {n2(cx + r)} {n2(cy)}"
             f"A{n2(r)} {n2(r)} 0 1 0 {n2(cx - r)} {n2(cy)}Z")
        if fine:
            d = f"M{n4(cx + r)} {n4(cy)}{short_arcs((cx, cy), r, r, 0, 0, 2 * math.pi)}Z"
        outline = [(cx + r * math.cos(k * math.pi / 90), cy + r * math.sin(k * math.pi / 90)) for k in range(180)]
        corners, edges = [], []
        curves.append(("circle", (cx, cy), r))
    elif kind == "ellipse":
        c, rx, ry, rot = tuple(shape["center"]), shape["rx"], shape["ry"], shape.get("rotate", 0)
        a, b = geom.ellipse_point(c, rx, ry, rot, 0), geom.ellipse_point(c, rx, ry, rot, math.pi)
        d = (f"M{n2(a[0])} {n2(a[1])}A{n2(rx)} {n2(ry)} {n2(rot)} 1 1 {n2(b[0])} {n2(b[1])}"
             f"A{n2(rx)} {n2(ry)} {n2(rot)} 1 1 {n2(a[0])} {n2(a[1])}Z")
        if fine:
            d = f"M{n4(a[0])} {n4(a[1])}{short_arcs(c, rx, ry, rot, 0, 2 * math.pi)}Z"
        outline = [geom.ellipse_point(c, rx, ry, rot, k * math.pi / 90) for k in range(180)]
        corners, edges = [], []
        curves.append(("ellipse", c, rx, ry, rot))
    else:
        raise SystemExit(f"{sid}: unknown shape type {kind}")
    holes = []
    for k, h in enumerate(shape.get("holes", [])):
        hr = render_shape(dict(h, holes=[]), warnings, f"{sid}-hole{k}", fine)
        d += hr["d"]
        corners += hr["corners"]
        edges += hr["edges"]
        curves += hr["curves"]
        holes.append(hr["outline"])
    return dict(d=d, corners=corners, edges=edges, outline=outline, holes=holes, curves=curves,
                evenodd=bool(holes), kind=kind)


def inside(p, poly):
    x, y = p
    hit = False
    for i in range(len(poly)):
        (x1, y1), (x2, y2) = poly[i - 1], poly[i]
        if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / (y2 - y1) + x1:
            hit = not hit
    return hit


def tone_test(shapes, rendered):
    """tone(p): the fill seen at p (the topmost shape's), or None where nothing is drawn.

    Overlapping shapes with one fill read as one body, so their hidden edges are not measured;
    two colours side by side keep the edge between them.
    """
    layers = [(json.dumps(s.get("fill", INK), sort_keys=True), bbox(r["outline"]), r)
              for s, r in zip(shapes, rendered)][::-1]

    def tone(p):
        for key, (x0, y0, x1, y1), r in layers:
            if x0 <= p[0] <= x1 and y0 <= p[1] <= y1 and inside(p, r["outline"]) \
                    and not any(inside(p, h) for h in r["holes"]):
                return key
        return None
    return tone


def bbox(points):
    xs, ys = [p[0] for p in points], [p[1] for p in points]
    return min(xs), min(ys), max(xs), max(ys)


def paint(shape, outline, idx, defs):
    fill = shape.get("fill", INK)
    if isinstance(fill, str):
        return fill
    x0, y0, x1, y1 = bbox(outline)
    a = fill.get("from", [x0, y0])
    b = fill.get("to", [x0, y1])
    colors = fill["colors"]
    stops = "".join(f'<stop offset="{n2(k / (len(colors) - 1))}" stop-color="{c}"/>'
                    for k, c in enumerate(colors))
    defs.append(f'<linearGradient id="g{idx}" gradientUnits="userSpaceOnUse" x1="{n2(a[0])}" '
                f'y1="{n2(a[1])}" x2="{n2(b[0])}" y2="{n2(b[1])}">{stops}</linearGradient>')
    return f"url(#g{idx})"


def shape_svg(shape, r, i, defs):
    """One shape as SVG, its overlay included; gradients and clips are added to defs."""
    rule = ' fill-rule="evenodd"' if r["evenodd"] else ""
    out = f'<path d="{r["d"]}"{rule} fill="{paint(shape, r["outline"], i, defs)}"/>'
    over = shape.get("overlay")
    if over:
        clip = ' clip-rule="evenodd"' if r["evenodd"] else ""
        defs.append(f'<clipPath id="c{i}"><path d="{r["d"]}"{clip}/></clipPath>')
        pts = " ".join(f"{n2(x)},{n2(y)}" for x, y in over["points"])
        out += f'<polygon points="{pts}" fill="{over["fill"]}" clip-path="url(#c{i})"/>'
    return out


def logo_body(shapes, rendered):
    defs, body = [], []
    for i, (shape, r) in enumerate(zip(shapes, rendered)):
        body.append(shape_svg(shape, r, i, defs))
    return f"<defs>{''.join(defs)}</defs>", "".join(body)


def compose(spec, warnings):
    """Everything logo.svg is cut from. golden_logo.py and animate_logo.py share it, so the
    animation cannot rest on another drawing than the logo."""
    shapes = spec["shapes"]
    rendered = [render_shape(s, warnings) for s in shapes]
    box = x0, y0, x1, y1 = bbox([p for r in rendered for p in r["outline"]])
    clear = spec.get("clear_space", 2 * round(max(x1 - x0, y1 - y0) * 0.118))
    defs, body = logo_body(shapes, rendered)
    mark, wbox, full, text_report = "", None, box, []
    if spec.get("wordmark"):
        mark, wbox, text_report, text_warnings = wordmark(spec["wordmark"], (x0 + x1) / 2, y1)
        warnings += text_warnings
        if wbox:
            full = bbox([(x0, y0), (x1, y1), wbox[:2], wbox[2:]])
    view = (full[0] - clear, full[1] - clear, full[2] - full[0] + 2 * clear, full[3] - full[1] + 2 * clear)
    return dict(rendered=rendered, box=box, clear=clear, defs=defs, body=body, mark=mark, wbox=wbox,
                view=view, report=text_report)


# ---------------------------------------------------------------- checks
def probe(p, q, tone):
    """'thickness', 'gap' or None for the straight way from boundary point p to boundary point q.

    It counts only when nothing changes on the way and something does at both ends: a hidden edge
    (a stem inside a bowl of the same colour) is not a boundary.
    """
    length = math.dist(p, q)
    if length < 0.5:
        return None
    u, n = unit(sub(q, p)), max(5, min(40, math.ceil(length / 4)))
    at = lambda t: tone((p[0] + u[0] * t, p[1] + u[1] * t))
    seen = at(length / 2)
    if any(at(length * (k + 0.5) / n) != seen for k in range(n)) or at(-0.3) == seen or at(length + 0.3) == seen:
        return None
    return "gap" if seen is None else "thickness"


def parallel_measures(edges, tone):
    """Perpendicular distance between each edge and its nearest visible parallel neighbour on both sides."""
    found = {}
    for i, (p1, p2, _) in enumerate(edges):
        u = unit(sub(p2, p1))
        if u[0] < -1e-9 or (abs(u[0]) <= 1e-9 and u[1] < 0):
            u = (-u[0], -u[1])
        nv = (-u[1], u[0])
        off = nv[0] * p1[0] + nv[1] * p1[1]
        span = sorted((u[0] * p[0] + u[1] * p[1]) for p in (p1, p2))
        near = {True: [], False: []}
        for j, (q1, q2, _) in enumerate(edges):
            if i == j:
                continue
            v = unit(sub(q2, q1))
            if abs(u[0] * v[1] - u[1] * v[0]) > math.sin(math.radians(0.5)):
                continue
            other = sorted((u[0] * q[0] + u[1] * q[1]) for q in (q1, q2))
            lo, hi = max(span[0], other[0]), min(span[1], other[1])
            if hi - lo < max(3.0, 0.1 * min(span[1] - span[0], other[1] - other[0])):
                continue
            dist = nv[0] * (q1[0] + q2[0]) / 2 + nv[1] * (q1[1] + q2[1]) / 2 - off
            if abs(dist) >= 0.5:
                near[dist > 0].append((abs(dist), dist, j, lo, hi))
        for side in near.values():
            for _, dist, j, lo, hi in sorted(side):
                kind = None
                for k in (0.5, 0.25, 0.75, 0.1, 0.9, 0.03, 0.97):       # most of a side may be covered
                    along = lo + (hi - lo) * k
                    p = (u[0] * along + nv[0] * off, u[1] * along + nv[1] * off)
                    kind = kind or probe(p, (p[0] + nv[0] * dist, p[1] + nv[1] * dist), tone)
                if not kind:
                    continue                 # hidden behind another shape: try the next neighbour
                # a distance far beyond the shared run is the length of a bar, not its thickness
                if kind == "gap" or abs(dist) <= 2 * (hi - lo):
                    found[frozenset((i, j))] = (kind, abs(dist), edges[i][2], edges[j][2])
                break
    return list(found.values())


def arcs_of(shapes, rendered):
    """Every circle and circle part of the shapes: dict(c, r, lo, hi, id, corner); lo None = full circle."""
    out = []
    for s, r in zip(shapes, rendered):
        for cv in r["curves"]:
            if cv[0] == "circle":
                lo, hi = (cv[4], cv[5]) if len(cv) > 3 else (None, None)
                out.append(dict(c=cv[1], r=cv[2], lo=lo, hi=hi, id=s.get("id"), corner=None))
        for c in r["corners"]:
            a0 = math.degrees(math.atan2(c["s"][1] - c["c"][1], c["s"][0] - c["c"][0]))
            a1 = math.degrees(math.atan2(c["e"][1] - c["c"][1], c["e"][0] - c["c"][0]))
            turn = (a1 - a0 + 180) % 360 - 180
            out.append(dict(c=c["c"], r=c["r"], lo=min(a0, a0 + turn), hi=max(a0, a0 + turn),
                            id=s.get("id"), corner=c))
    return out


def covers(arc, p, slack=1.0):
    """Is the point at this direction on the drawn part of the circle?"""
    if arc["lo"] is None:
        return True
    a = math.degrees(math.atan2(p[1] - arc["c"][1], p[0] - arc["c"][0]))
    return (a - arc["lo"] + slack) % 360 <= arc["hi"] - arc["lo"] + 2 * slack


def curve_measures(arcs, edges, tone, size, reach):
    """Thickness or gap between two round boundaries, and between a round and a straight one.
    White wider than reach is not a gap somebody drew."""
    out = []
    # small corners only soften a side that is measured already; big ones are bowls and count as curves
    curves = [a for a in arcs if a["corner"] is None or (a["r"] >= size / 10 and a["hi"] - a["lo"] >= 60)]
    for i, one in enumerate(curves):
        for two in curves[i + 1:]:
            (c1, r1), (c2, r2) = (one["c"], one["r"]), (two["c"], two["r"])
            d = math.dist(c1, c2)
            if d < 0.5:
                ways = [(math.cos(math.radians(a)), math.sin(math.radians(a))) for a in range(0, 360, 15)]
                tries = [((c1[0] + w[0] * r1, c1[1] + w[1] * r1), (c2[0] + w[0] * r2, c2[1] + w[1] * r2)) for w in ways]
            elif d >= r1 + r2:
                u = unit(sub(c2, c1))
                tries = [((c1[0] + u[0] * r1, c1[1] + u[1] * r1), (c2[0] - u[0] * r2, c2[1] - u[1] * r2))]
            elif d + min(r1, r2) <= max(r1, r2):
                u = unit(sub(c2, c1) if r1 > r2 else sub(c1, c2))       # towards the thinnest side
                tries = [((c1[0] + u[0] * r1, c1[1] + u[1] * r1), (c2[0] + u[0] * r2, c2[1] + u[1] * r2))]
            else:
                continue
            for p, q in tries:
                if math.dist(p, q) <= size * 0.5 and covers(one, p) and covers(two, q):
                    kind = probe(p, q, tone)
                    if kind == "thickness" or kind and (d < 0.5 or math.dist(p, q) <= reach):
                        out.append((kind, math.dist(p, q), one["id"], two["id"]))
                        break
    for p1, p2, label in edges:
        u, run = unit(sub(p2, p1)), math.dist(p1, p2)
        for arc in curves:
            along = (arc["c"][0] - p1[0]) * u[0] + (arc["c"][1] - p1[1]) * u[1]
            foot = (p1[0] + u[0] * along, p1[1] + u[1] * along)
            d = math.dist(foot, arc["c"])
            length = d - arc["r"]
            if not -0.5 <= along <= run + 0.5 or length < 0.5 or length > size * 0.5:
                continue
            q = tuple(arc["c"][k] + (foot[k] - arc["c"][k]) / d * arc["r"] for k in (0, 1))
            kind = covers(arc, q) and probe(foot, q, tone)
            if kind and length <= (reach if kind == "gap" else 2 * min(2 * arc["r"], run)):
                out.append((kind, length, label, arc["id"]))
    return out


def reach_of(box):
    """Widest white that still counts as a gap: the shorter side of the logo / phi^2."""
    return min(box[2] - box[0], box[3] - box[1]) / PHI ** 2


def near_misses(arcs, sides):
    """Curves that almost touch, or almost share a centre: a hairline gap or a bump on the outline.

    Exact pairs (within 0.05) are what the construction wants; a clear distance is a gap. Only the
    drawn part of a circle and the length of a side count.
    """
    out = []
    for i, one in enumerate(arcs):
        for two in arcs[i + 1:]:
            (c1, r1), (c2, r2) = (one["c"], one["r"]), (two["c"], two["r"])
            d, limit = math.dist(c1, c2), 0.02 * min(r1, r2) + 0.5
            names = f"{one['id']} r{n2(r1)} and {two['id']} r{n2(r2)}"
            if d <= 0.05:
                continue
            if d < limit:
                if covers(one, (c1[0] * 2 - c2[0], c1[1] * 2 - c2[1]), 90) or one["corner"] is None:
                    out.append(f"{names}: centres {n2(d)} apart, almost concentric")
                continue
            u = unit(sub(c2, c1))
            for miss, sign1, sign2 in ((d - r1 - r2, 1, -1), (d - abs(r1 - r2), *((1, 1) if r1 > r2 else (-1, -1)))):
                p = (c1[0] + u[0] * r1 * sign1, c1[1] + u[1] * r1 * sign1)
                q = (c2[0] + u[0] * r2 * sign2, c2[1] + u[1] * r2 * sign2)
                if 0.05 < abs(miss) < limit and covers(one, p) and covers(two, q):
                    out.append(f"{names} (off by {n2(abs(miss))})")
                    break
    for p1, p2, label in sides:
        run = math.dist(p1, p2)
        if run < 1e-6:
            continue
        u = unit(sub(p2, p1))
        for arc in arcs:
            along = (arc["c"][0] - p1[0]) * u[0] + (arc["c"][1] - p1[1]) * u[1]
            if not 0 <= along <= run:
                continue
            foot = (p1[0] + u[0] * along, p1[1] + u[1] * along)
            d = math.dist(foot, arc["c"])
            if 0.05 < abs(d - arc["r"]) < 0.02 * arc["r"] + 0.5 and d > 1e-9 and covers(arc, foot):
                out.append(f"a side of {label} and {arc['id']} r{n2(arc['r'])} (off by {n2(abs(d - arc['r']))})")
    return list(dict.fromkeys(out))


def turns(arcs, tone):
    """Turns of a band or a gap: [(outer corner, inner corner, width t)] as entries of arcs_of.

    Two corners belong to one turn when their sides are parallel at the same distance t. The
    width stays t around the turn only with one centre, so outer r = inner r + t. An outer corner
    of t or less has no concentric partner (the inner one would be sharp) and is only softened.
    """
    out = []
    corners = [a for a in arcs if a["corner"] and "v" in a["corner"]]
    for i, one in enumerate(corners):
        for two in corners[i + 1:]:
            c1, c2 = one["corner"], two["corner"]
            same = lambda u, v: u[0] * v[0] + u[1] * v[1] > 0.99999
            if not (same(c1["a"], c2["a"]) and same(c1["b"], c2["b"])
                    or same(c1["a"], c2["b"]) and same(c1["b"], c2["a"])):
                continue
            w = sub(c2["v"], c1["v"])
            t, t2 = (abs(geom.cross(k, w)) for k in (c1["a"], c1["b"]))
            if abs(t - t2) > 0.1 or t < 0.5:
                continue
            outer, inner = (one, two) if geom.dot(w, geom.add(c1["a"], c1["b"])) > 0 else (two, one)
            bis = unit(geom.add(c1["a"], c1["b"]))
            tip = lambda arc: (arc["c"][0] - bis[0] * arc["r"], arc["c"][1] - bis[1] * arc["r"])
            if probe(tip(outer), tip(inner), tone):
                out.append((outer, inner, t))
    return out


def ellipse_wall(outer, inner, samples=360):
    """(min, max) distance from the outer ellipse to the inner one, sampled along the outer."""
    (c1, rx1, ry1, rot1), (c2, rx2, ry2, rot2) = outer, inner
    ins = [geom.ellipse_point(c2, rx2, ry2, rot2, k * 2 * math.pi / samples) for k in range(samples)]
    walls = [min(math.dist(geom.ellipse_point(c1, rx1, ry1, rot1, k * 2 * math.pi / samples), q) for q in ins)
             for k in range(0, samples, 3)]
    return min(walls), max(walls)


def distinct(values, tol=0.6):
    out = []
    for v in sorted(values):
        if not out or v - out[-1] > tol:
            out.append(v)
    return out


# ---------------------------------------------------------------- drawing helpers
def glyph_contours(glyphs, name, matrix):
    """A glyph as closed polylines, for measuring the space between letters."""
    from fontTools.pens.basePen import BasePen
    from fontTools.pens.transformPen import TransformPen

    class Flatten(BasePen):
        def __init__(self):
            super().__init__(glyphs)
            self.contours, self.current = [], []

        def _moveTo(self, p):
            self.current = [p]

        def _lineTo(self, p):
            self.current.append(p)

        def _curveToOne(self, p1, p2, p3):
            p0 = self.current[-1]
            for k in range(1, 13):
                t, u = k / 12, 1 - k / 12
                self.current.append(tuple(u ** 3 * p0[i] + 3 * u * u * t * p1[i] + 3 * u * t * t * p2[i]
                                          + t ** 3 * p3[i] for i in (0, 1)))

        def _closePath(self):
            if len(self.current) > 2:
                self.contours.append(self.current)
            self.current = []

        _endPath = _closePath

    pen = Flatten()
    glyphs[name].draw(TransformPen(pen, matrix))
    return pen.contours


def wordmark(cfg, cx, top):
    """Outline the text so the logo does not depend on an installed font.

    Returns (svg, box, report lines, warnings). The space between letters is measured optically
    (spacing.py). "kerning": "optical" evens it out; "optical_gap" sets the target.
    "gap" is the distance from the mark to the top of the capitals.
    """
    nothing = ("", None, [], [])
    try:
        from fontTools.pens.boundsPen import BoundsPen
        from fontTools.pens.svgPathPen import SVGPathPen
        from fontTools.pens.transformPen import TransformPen
        from fontTools.ttLib import TTFont
    except ImportError:
        print("WARNING: fontTools is not installed; wordmark skipped")
        return nothing
    if not os.path.exists(cfg["font"]):
        print(f"WARNING: font not found: {cfg['font']}; wordmark skipped")
        return nothing
    font = TTFont(cfg["font"], fontNumber=cfg.get("font_number", 0))
    glyphs, cmap, hmtx = font.getGlyphSet(), font.getBestCmap(), font["hmtx"]
    text_ = cfg["text"]
    missing = [ch for ch in text_ + "H" if ord(ch) not in cmap]
    if missing:
        raise SystemExit(f"font has no glyph for: {''.join(missing)}")

    def top_of(ch):
        probe = BoundsPen(glyphs)
        glyphs[cmap[ord(ch)]].draw(probe)
        return probe.bounds[3]

    scale = cfg["cap_height"] / top_of("H")
    baseline = top + cfg.get("gap", 50) + cfg["cap_height"]
    xs, x = [], 0.0
    for ch in text_:
        xs.append(x)
        x += hmtx[cmap[ord(ch)]][0] * scale
    width = x
    zone = top_of("x") * scale if any(c.islower() for c in text_) and ord("x") in cmap else cfg["cap_height"]

    words, current = [], []
    for i, ch in enumerate(text_ + " "):
        if ch == " ":
            if current:
                words.append(current)
            current = []
        else:
            current.append(i)

    def measure_word(word):
        shapes, rendered = [], []
        for i in word:
            matrix = (scale, 0, 0, -scale, xs[i], baseline)
            for poly in glyph_contours(glyphs, cmap[ord(text_[i])], matrix):
                shapes.append({"id": f"c{len(shapes)}", "element": f"{i:02d}{text_[i]}"})
                rendered.append({"outline": poly, "holes": []})
        if not shapes:
            return None
        return spacing.measure(shapes, rendered, {"band": [baseline - zone, baseline], "symbol": []},
                               cfg.get("optical_gap"))

    report, warnings, carried = [], [], 0.0
    for word in words:
        for i in word:
            xs[i] += carried
        found = measure_word(word) if len(word) > 1 else None
        if not found:
            continue
        if cfg.get("kerning") == "optical":
            last = 0.0
            for i in word:
                last = found["moves"].get(f"{i:02d}{text_[i]}", last)
                xs[i] += last
            carried += last
            width += last
            found = measure_word(word)
        report.append("wordmark spacing, optical/box: " + ", ".join(
            f"{p['a']['name'][2:]}{p['b']['name'][2:]} {spacing.n1(p['optical'])}/{spacing.n1(p['box'])}"
            for p in found["pairs"]))
        off = [p for p in found["pairs"] if abs(p["optical"] - found["target"]) > found["tolerance"]]
        if off:
            warnings.append(f"uneven letter spacing in the wordmark (target {spacing.n1(found['target'])}): "
                            + ", ".join(f"{p['a']['name'][2:]}{p['b']['name'][2:]} {spacing.n1(p['optical'])}"
                                        for p in off)
                            + ('' if cfg.get("kerning") == "optical" else '  ("kerning": "optical" evens it)'))

    ratio = cfg.get("gap", 50) / cfg["cap_height"]
    report.append(f"mark to wordmark: {n2(cfg.get('gap', 50))} = {ratio:.2f} x cap height")
    if not 0.97 / PHI ** 2 <= ratio <= 1.03 * PHI:
        warnings.append(f"the gap from mark to wordmark is {ratio:.2f} x the cap height; "
                        f"keep it between {1 / PHI ** 2:.2f} and {PHI:.2f} x")

    left, out = cx - width / 2, []
    for ch, gx in zip(text_, xs):
        pen = SVGPathPen(glyphs)
        glyphs[cmap[ord(ch)]].draw(TransformPen(pen, (scale, 0, 0, -scale, left + gx, baseline)))
        out.append(f'<path d="{pen.getCommands()}"/>')
    box = (left, top, left + width, baseline + cfg["cap_height"] * 0.3)
    return f'<g fill="{cfg.get("fill", INK)}">{"".join(out)}</g>', box, report, warnings


def golden_spiral(box, stroke):
    x0, y0, x1, y1 = box
    w, h = x1 - x0, y1 - y0
    portrait = h >= w
    long_side = max(w, h, min(w, h) * PHI)
    short_side = long_side / PHI
    x, y, rw, rh = 0.0, 0.0, long_side, short_side
    out, arcs = [], ""
    for i in range(9):
        k = i % 4
        s = rh if k in (0, 2) else rw
        if k == 0:
            sq, start, end = (x, y), (x, y + s), (x + s, y)
            x, rw = x + s, rw - s
        elif k == 1:
            sq, start, end = (x, y), (x, y), (x + s, y + s)
            y, rh = y + s, rh - s
        elif k == 2:
            sq, start, end = (x + rw - s, y), (x + rw, y), (x + rw - s, y + s)
            rw -= s
        else:
            sq, start, end = (x, y + rh - s), (x + rw, y + rh), (x, y + rh - s)
            rh -= s
        out.append(f'<rect x="{n2(sq[0])}" y="{n2(sq[1])}" width="{n2(s)}" height="{n2(s)}" '
                   f'fill="none" stroke="{GREY}" stroke-width="{n2(stroke * 0.7)}"/>')
        arcs += f"M{n2(start[0])} {n2(start[1])}A{n2(s)} {n2(s)} 0 0 1 {n2(end[0])} {n2(end[1])}"
    out.append(f'<path d="{arcs}" fill="none" stroke="{GUIDE}" stroke-width="{n2(stroke)}"/>')
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    if portrait:
        move = f"translate({n2(cx + short_side / 2)} {n2(cy - long_side / 2)}) rotate(90)"
    else:
        move = f"translate({n2(cx - long_side / 2)} {n2(cy - short_side / 2)})"
    return f'<g transform="{move}" opacity="0.75">{"".join(out)}</g>'


def svg(viewbox, inner, label, square=False, px=1000, even=False, background="#FFFFFF"):
    x, y, w, h = viewbox
    if even:        # deliverables: even offsets and sizes, shown at their own size
        x1, y1 = 2 * math.ceil((x + w - 0.1) / 2), 2 * math.ceil((y + h - 0.1) / 2)
        x, y = 2 * math.floor((x + 0.1) / 2), 2 * math.floor((y + 0.1) / 2)
        w, h = x1 - x, y1 - y
        px = max(w, h)
    if square:
        side = max(w, h)
        x, y, w, h = x - (side - w) / 2, y - (side - h) / 2, side, side
    scale = px / max(w, h)
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{n2(x)} {n2(y)} {n2(w)} {n2(h)}" '
            f'width="{n2(w * scale)}" height="{n2(h * scale)}" role="img" aria-label="{escape(label)}">\n'
            + (f'<rect x="{n2(x)}" y="{n2(y)}" width="{n2(w)}" height="{n2(h)}" fill="{background}"/>\n'
               if background else "") + f"{inner}\n</svg>\n")


def circle(c, r, color, width, dash=""):
    extra = f' stroke-dasharray="{dash}"' if dash else ""
    return (f'<circle cx="{n2(c[0])}" cy="{n2(c[1])}" r="{n2(r)}" fill="none" stroke="{color}" '
            f'stroke-width="{n2(width)}"{extra}/>')


def ellipse(c, rx, ry, rot, color, width, dash=""):
    extra = f' stroke-dasharray="{dash}"' if dash else ""
    return (f'<ellipse cx="{n2(c[0])}" cy="{n2(c[1])}" rx="{n2(rx)}" ry="{n2(ry)}" '
            f'transform="rotate({n2(rot)} {n2(c[0])} {n2(c[1])})" fill="none" stroke="{color}" '
            f'stroke-width="{n2(width)}"{extra}/>')


def line(a, b, color, width, dash=""):
    extra = f' stroke-dasharray="{dash}"' if dash else ""
    return (f'<line x1="{n2(a[0])}" y1="{n2(a[1])}" x2="{n2(b[0])}" y2="{n2(b[1])}" stroke="{color}" '
            f'stroke-width="{n2(width)}"{extra}/>')


def text(x, y, s, size, color=INK, bold=False):
    weight = ' font-weight="bold"' if bold else ""
    return (f'<text x="{n2(x)}" y="{n2(y)}" font-family="Arial,sans-serif" font-size="{n2(size)}"'
            f'{weight} fill="{color}">{escape(s)}</text>')


def reference_image(ref, spec_dir, warnings):
    path = ref["image"] if os.path.isabs(ref["image"]) else os.path.join(spec_dir, ref["image"])
    if not os.path.exists(path):
        warnings.append(f"reference image not found: {path}")
        return ""
    ext = os.path.splitext(path)[1].lower().lstrip(".")
    mime = {"jpg": "jpeg", "jpeg": "jpeg", "png": "png", "webp": "webp", "gif": "gif"}.get(ext, "png")
    with open(path, "rb") as fh:
        data = base64.b64encode(fh.read()).decode()
    return (f'<image href="data:image/{mime};base64,{data}" x="{n2(ref.get("x", 0))}" y="{n2(ref.get("y", 0))}" '
            f'width="{n2(ref["width"])}" height="{n2(ref["height"])}" opacity="{ref.get("opacity", 0.35)}" '
            f'preserveAspectRatio="none"/>')


def square_unit(spec, size):
    cfg = spec.get("square_grid", {})
    return cfg.get("unit") or 2 * geom.snap_fib(size / 26)


def sizes_of(shapes, rendered, box, square=None):
    """Measure every design size once, for the report, the warnings and snap_logo.py.

    dict(thickness, gap, corner, circle, ellipse: distinct values; pairs: raw thickness/gap
    measures with their two shape ids; derived: {size: "178 - 26"} for a radius that follows from
    a concentric partner on the grid and a wall on the grid; families: corner radii grouped by
    concentric partners).
    """
    size = max(box[2] - box[0], box[3] - box[1])
    tone, arcs = tone_test(shapes, rendered), arcs_of(shapes, rendered)
    edges = [e for r in rendered for e in r["edges"]]
    pairs = parallel_measures(edges, tone) + curve_measures(arcs, edges, tone, size, reach_of(box))
    pairs = [m for m in pairs if m[0] == "thickness" or m[2] == m[3] or m[1] <= reach_of(box)]
    rounds = [(a["c"], a["r"]) for a in arcs]
    ovals = [cv for r in rendered for cv in r["curves"] if cv[0] == "ellipse"]
    fits = lambda v: geom.on_grid(v) or (square and abs(v * 2 / square - round(v * 2 / square)) * square < 0.1)
    derived, families = {}, [{v} for v in distinct([a["r"] for a in arcs if a["corner"]], 0.05)]
    for i, (c1, r1) in enumerate(rounds):
        for c2, r2 in rounds[i + 1:]:
            if math.dist(c1, c2) > 0.05 or abs(r1 - r2) < 0.05 or not fits(abs(r1 - r2)):
                continue
            for v, base in ((r1, r2), (r2, r1)):
                if fits(base) and not fits(v):
                    derived[round(v, 2)] = f"{n2(base)} {'+' if v > base else '-'} {n2(abs(r1 - r2))}"
            linked = [f for f in families if any(abs(v - r) < 0.06 for v in f for r in (r1, r2))]
            if len(linked) == 2:
                families = [f for f in families if f not in linked] + [linked[0] | linked[1]]
    for a in ovals:
        for b in ovals:
            for k in (2, 3):
                wall = b[k] - a[k]
                if math.dist(a[1], b[1]) < 0.05 and abs(wall) > 0.05 and fits(abs(wall)) and fits(b[k]) and not fits(a[k]):
                    derived[round(a[k], 2)] = f"{n2(b[k])} {'-' if wall > 0 else '+'} {n2(abs(wall))}"
    return dict(pairs=pairs, arcs=arcs, edges=edges, tone=tone, fits=fits, derived=derived, families=families,
                corner=distinct([a["r"] for a in arcs if a["corner"]], 0.05),
                circle=distinct([a["r"] for a in arcs if not a["corner"]], 0.05),
                ellipse=distinct([v for cv in ovals for v in cv[2:4]], 0.05))


def sides_of(shapes):
    """The full straight sides of every polygon (corner point to corner point), holes included."""
    out = []
    for s in shapes:
        if shape_kind(s) == "polygon":
            pts = [tuple(p) for p in s["points"]]
            out += [(a, b, s.get("id")) for a, b in zip(pts, pts[1:] + pts[:1])]
        out += [(a, b, s.get("id")) for a, b, _ in sides_of(s.get("holes", []))]
    return out


# ---------------------------------------------------------------- selftest
def selftest():
    """Known geometry in, known sizes and warnings out."""
    import contextlib
    import io
    import tempfile
    checks = 0

    def run(shapes, **extra):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "spec.json")
            with open(path, "w", encoding="utf-8") as fh:
                json.dump(dict(dict(name="T", shapes=shapes), **extra), fh)
            old, sys.argv, said = sys.argv, ["golden_logo.py", path, "--out", tmp], io.StringIO()
            try:
                with contextlib.redirect_stdout(said):
                    main()
            finally:
                sys.argv = old
            files = {}
            for f in ("logo.svg", "logo-preview.svg", "construction.svg"):
                with open(os.path.join(tmp, f), encoding="utf-8") as fh:
                    files[f] = fh.read()
            return said.getvalue(), files

    def ok(text_, *want, without=()):
        nonlocal checks
        for w in want:
            checks += 1
            assert w in text_, f"missing {w!r} in\n{text_}"
        for w in without:
            checks += 1
            assert w not in text_, f"unexpected {w!r} in\n{text_}"

    bar = lambda i, x0, y0, x1, y1, r=0, **k: dict(id=i, points=[[x0, y0], [x1, y0], [x1, y1], [x0, y1]], radii=r, **k)
    disc = lambda i, x, y, r, *holes: dict(id=i, type="circle", center=[x, y], r=r,
                                           holes=[dict(type="circle", center=[x, y], r=h) for h in holes])
    said, files = run([bar("a", 0, 0, 68, 288, 10), bar("b", 110, 0, 178, 288, 10)])
    ok(said, "thickness: 68 (2 x 34)", "gaps: 42 (2 x 21)", "corner radii: 10", "no warnings")
    ok(files["logo.svg"], "<path", without=("<rect",))            # transparent logo, white preview
    ok(files["logo-preview.svg"], "<rect")
    checks += 1
    assert files["construction.svg"].count(f'r="10" fill="none" stroke="{GUIDE}"') == 8, "each corner circle once"
    ok(run([bar("a", 0, 0, 68, 288)], background="#FFFFFF")[1]["logo.svg"], "<rect")
    # stem and bowl of one colour: the stem's right side is hidden inside the bowl
    stem_ring = [bar("stem", 0, 0, 68, 356, 10), disc("bowl", 110, 246, 110, 42)]
    ok(run(stem_ring)[0], "thickness: 68 (2 x 34)", without=("thickness differs", "almost"))
    # straight side against a circle
    ok(run([bar("a", 0, 0, 68, 220), disc("o", 68 + 26 + 110, 110, 110)])[0], "gaps: 26 (2 x 13)")
    ok(run([bar("a", 0, 0, 68, 220), disc("o", 68 + 1 + 110, 110, 110)])[0], "almost touching", "off by 1")
    ok(run([disc("a", 110, 110, 110), disc("b", 110 + 219, 110, 110)])[0], "almost touching", "off by 1")
    ok(run([disc("a", 110, 110, 110), disc("b", 330, 110, 110)])[0], without=("almost",))
    # sizes of arcs and ellipses are checked like any other
    hook = dict(id="h", type="arc", center=[0, 0], r=110, inner=42, to=180)
    ok(run([dict(hook, **{"from": 0})])[0], "circle radii: 42 (2 x 21), 110 (2 x 55)", "thickness: 68", "no warnings")

    def refused(**change):
        try:
            arc_band(dict(hook, **{"from": 0, **change}), [])
        except SystemExit as e:
            return str(e)
        return "accepted"
    ok(refused(to=360), "less than 360 degrees")
    ok(refused(to=411), "less than 360 degrees", "not 411")
    ok(refused(to=5, radii=10), "cannot hold r10 corners")        # it would draw most of a ring
    ok(refused(to=22, radii=10), "sweep more than 22.17")          # two ends, 11.1 degrees each at inner 42
    ok(refused(to=23, radii=10), "accepted")
    ok(refused(to=12, radii=10, lead=68), "accepted")             # a stem leaves one end to fit
    ok(refused(to=359), "accepted")
    ok(run([dict(hook, r=113, inner=41, **{"from": 0})])[0], "off the golden grid: 41, 72, 113", "not even: 41, 113")
    ok(run([dict(id="e", type="ellipse", center=[0, 0], rx=123, ry=71)])[0], "off the golden grid: 71, 123")
    # concentric partners: a radius that follows from a token and a wall is on the grid
    ok(run([disc("o", 0, 0, 178, 152)])[0], "152 (178 - 26)", without=("off the golden grid",))
    ok(run([disc("o", 0, 0, 178, 150)])[0], "off the golden grid: 28, 150")
    turn = lambda outer, inner: [dict(id="l", points=[[0, 0], [288, 0], [288, 68], [68, 68], [68, 288], [0, 288]],
                                      radii=[outer, 0, 0, inner, 0, 0])]
    ok(run(turn(110, 42))[0], without=("concentric", "corner radii: 42 +"))
    ok(run(turn(110, 26))[0], "not concentric; r110 needs r42")
    ok(run(turn(10, 10))[0], without=("concentric",))
    many = [dict(id="m", points=[[0, 0], [288, 0], [288, 178], [0, 178]], radii=[10, 16, 26, 42])]
    ok(run(many)[0], "more than two corner radii: 10, 16, 26, 42")
    # square mode: whole and half units are the grid
    ok(run([bar("a", 0, 0, 34 * 3, 34 * 8)], grids=["square"], square_grid={"unit": 34})[0],
       "thickness: 102 (3 u)", without=("off the golden grid",))
    # letter gaps tuned by spacing.py are not a grid error
    word = [bar(f"l{i}", x, 0, x + 68, 220) for i, x in enumerate((0, 126, 252, 378))]
    ok(run(word)[0], "set by eye correction, not tokens: 58", without=("off the golden grid",))
    ok(run([dict(id="p", points=[[0, 0], [0, 0], [68, 0], [68, 68], [0, 68]], radii=10)])[0], "repeated point skipped")
    # a bar almost covered by another colour is still measured where it shows
    ok(run([bar("a", 0, 0, 68, 356), bar("b", -110, 42, 178, 356, fill="#222222")])[0], "68 (2 x 34)")
    # two colours side by side keep the edge between them
    ok(run([bar("a", 0, 0, 68, 288, fill="#111111"), bar("b", 68, 0, 178, 288, fill="#222222")])[0],
       "thickness: 68 (2 x 34), 110 (2 x 55)")
    print(f"selftest: all {checks} checks passed")


# ---------------------------------------------------------------- main
def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("spec")
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    with open(args.spec, encoding="utf-8") as fh:
        spec = json.load(fh)
    spec_dir = os.path.dirname(os.path.abspath(args.spec))
    shapes = spec["shapes"]
    name = spec.get("name", "Logo")
    warnings = []
    made = compose(spec, warnings)
    rendered, box, clear, defs, body, mark, view, text_report = (
        made[k] for k in ("rendered", "box", "clear", "defs", "body", "mark", "view", "report"))
    x0, y0, x1, y1 = box
    w, h = x1 - x0, y1 - y0
    size = max(w, h)

    # ---- logo
    os.makedirs(args.out, exist_ok=True)
    icon_view = (x0 - clear, y0 - clear, w + 2 * clear, h + 2 * clear)
    even = spec.get("even", True)
    paper = spec.get("background")         # none: the logo has to work on any colour
    files = {"icon.svg": svg(icon_view, defs + body, name, even=even, background=paper),
             "logo-preview.svg": svg(view, defs + body + mark, name, square=True)}
    files["logo.svg"] = (svg(view, defs + body + mark, name, even=even, background=paper) if mark
                         else files["icon.svg"])

    # ---- construction sheet
    grids = spec.get("grids", ["edges", "box"])
    stroke, font = size / 500, size / 45
    g = [defs]
    if spec.get("reference"):
        g.append(reference_image(spec["reference"], spec_dir, warnings))
    g.append(f'<g opacity="0.18">{body}</g>')
    if "square" in grids:
        unit_ = square_unit(spec, size)
        ox, oy = spec.get("square_grid", {}).get("origin", [x0, y0])
        lo_x, hi_x, lo_y, hi_y = x0 - clear, x1 + clear, y0 - clear, y1 + clear
        k = math.ceil((lo_x - ox) / unit_)
        while ox + k * unit_ <= hi_x:
            g.append(line((ox + k * unit_, lo_y), (ox + k * unit_, hi_y), "#CBD5E1", stroke * 0.7))
            k += 1
        k = math.ceil((lo_y - oy) / unit_)
        while oy + k * unit_ <= hi_y:
            g.append(line((lo_x, oy + k * unit_), (hi_x, oy + k * unit_), "#CBD5E1", stroke * 0.7))
            k += 1
        g.append(text(lo_x + font * 0.3, lo_y - font * 0.4, f"grid {n2(unit_)}", font * 0.8, GREY))
    if "diagonal" in grids:
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        for a, b in (((x0, y0), (x1, y1)), ((x1, y0), (x0, y1)), ((cx, y0), (cx, y1)), ((x0, cy), (x1, cy))):
            g.append(line(a, b, GREY, stroke * 0.7, n2(size / 120)))
    if "box" in grids:
        g.append(f'<rect x="{n2(x0)}" y="{n2(y0)}" width="{n2(w)}" height="{n2(h)}" fill="none" '
                 f'stroke="#94A3B8" stroke-width="{n2(stroke)}" stroke-dasharray="{n2(size / 110)}"/>')
    if "phi" in grids:
        for f in (1 / PHI ** 2, 1 / PHI):
            g.append(line((x0 + w * f, y0 - clear / 2), (x0 + w * f, y1 + clear / 2), GREY, stroke * 0.8, n2(size / 90)))
            g.append(line((x0 - clear / 2, y0 + h * f), (x1 + clear / 2, y0 + h * f), GREY, stroke * 0.8, n2(size / 90)))
    if "spiral" in grids:
        g.append(golden_spiral(box, stroke))
    ext = size * 0.14
    if "edges" in grids:
        for r in rendered:
            for p1, p2, _ in r["edges"]:
                u = unit(sub(p2, p1))
                g.append(line((p1[0] - u[0] * ext, p1[1] - u[1] * ext), (p2[0] + u[0] * ext, p2[1] + u[1] * ext),
                              GREY, stroke * 0.8, n2(size / 140)))
    rings = spec.get("rings")
    if rings:
        for rr in rings["radii"]:
            g.append(circle(rings["center"], rr, GREY, stroke * 0.9, n2(size / 140)))
            g.append(text(rings["center"][0] + size / 150, rings["center"][1] - rr - size / 150, f"r{n2(rr)}", font * 0.8, GREY))
    # every circle a shape is built from (corners, dots, holes, bowls, hooks) is drawn, automatically
    shape_circles, drawn = [], set()
    for r in rendered:
        for cv in r["curves"]:
            if cv[0] == "circle":
                key = (round(cv[1][0], 2), round(cv[1][1], 2), round(cv[2], 2))
                if key not in drawn:
                    drawn.add(key)
                    shape_circles.append((cv[1], cv[2], True))
    for c in (c for r in rendered for c in r["corners"]):
        key = (round(c["c"][0], 2), round(c["c"][1], 2), round(c["r"], 2))
        if key not in drawn:
            drawn.add(key)
            shape_circles.append((c["c"], c["r"], False))      # corner circles: drawn, not labelled
    for (x, y), r, labelled in shape_circles:
        g.append(circle((x, y), r, GUIDE, stroke * 1.2))
        g.append(f'<circle cx="{n2(x)}" cy="{n2(y)}" r="{n2(stroke * 1.8)}" fill="{GUIDE}"/>')
        if labelled:
            g.append(text(x + stroke * 3, y - r - stroke * 3, f"r{n2(r)}", font * 0.7, GUIDE))
    cons = spec.get("construction", {})
    for x, y, r in cons.get("circles", []):
        if (round(x, 2), round(y, 2), round(r, 2)) in drawn:
            continue        # already drawn above from the shape itself
        g.append(circle((x, y), r, TEAL, stroke, n2(size / 160)))
        g.append(f'<circle cx="{n2(x)}" cy="{n2(y)}" r="{n2(stroke * 1.6)}" fill="{TEAL}"/>')
        g.append(text(x + stroke * 3, y - r - stroke * 3, f"r{n2(r)}", font * 0.7, TEAL))
    for x, y, rx, ry, rot in cons.get("ellipses", []):
        g.append(ellipse((x, y), rx, ry, rot, TEAL, stroke, n2(size / 160)))
    for xa, ya, xb, yb in cons.get("lines", []):
        u = unit((xb - xa, yb - ya))
        g.append(line((xa - u[0] * ext, ya - u[1] * ext), (xb + u[0] * ext, yb + u[1] * ext), TEAL, stroke * 0.8, n2(size / 160)))
    for r in rendered:
        for cv in r["curves"]:
            if cv[0] == "ellipse":
                g.append(ellipse(cv[1], cv[2], cv[3], cv[4], GUIDE, stroke * 0.6, n2(size / 160)))
    # ---- checks
    spaced = spacing.measure(shapes, rendered, spec.get("spacing"))
    squares = square_unit(spec, size) if "square" in grids else None
    found = sizes_of(shapes, rendered, box, squares)
    measures = found["pairs"]
    if spaced:      # the space between elements is judged by spacing.py, not as a parallel-side gap
        owner = {shapes[i].get("id"): e["name"] for e in spaced["elements"] for i in e["members"]}
        measures = [m for m in measures if owner.get(m[2]) == owner.get(m[3])]
    thick = distinct([m[1] for m in measures if m[0] == "thickness"], 0.05)
    gaps = distinct([m[1] for m in measures if m[0] == "gap"], 0.05)

    def named_size(v):
        if round(v, 2) in found["derived"]:
            return f"{n2(v)} ({found['derived'][round(v, 2)]})"
        if squares and not geom.on_grid(v) and found["fits"](v):
            return f"{n2(v)} ({n2(round(v * 2 / squares) / 2)} u)"
        return geom.grid_name(v)

    if len(thick) > 1:
        warnings.append("thickness differs between parts: " + ", ".join(n2(v) for v in thick)
                        + " (fine only if intended)")
    if len(gaps) > 1:
        warnings.append("gaps differ: " + ", ".join(n2(v) for v in gaps) + " (fine only if intended)")
    if len(found["families"]) > 2:
        warnings.append("more than two corner radii: " + ", ".join(
            " + ".join(n2(v) for v in sorted(f)) for f in sorted(found["families"], key=min))
            + " (one for small corners, one for large curves; concentric partners count as one)")
    for sid, outer, inner, t in list(dict.fromkeys(
            (a["id"], round(a["r"], 2), round(b["r"], 2), round(t, 2)) for a, b, t in turns(found["arcs"], found["tone"])
            if a["r"] > t + 0.05 and abs(a["r"] - b["r"] - t) > 0.05))[:6]:
        warnings.append(f"{sid}: a turn {n2(t)} wide has corners r{n2(outer)} and r{n2(inner)}, not concentric; "
                        f"r{n2(outer)} needs r{n2(outer - t)} on the inside")
    boxes = [bbox(r["outline"]) for r in rendered]
    for i in range(len(boxes)):
        for j in range(i + 1, len(boxes)):
            for k, side in enumerate(("left", "top", "right", "bottom")):
                diff = abs(boxes[i][k] - boxes[j][k])
                if 0.25 < diff < min(w, h) * 0.03:
                    warnings.append(f"{side} edges of {shapes[i].get('id')} and {shapes[j].get('id')} "
                                    f"are almost flush but differ by {diff:.1f}")
    ratio_name, ratio, ratio_err = geom.nearest_ratio(w, h)
    report = [
        f"box {w:.1f} x {h:.1f}, ratio 1 : {ratio:.3f} (nearest {ratio_name}, {ratio_err:+.1f}%"
        + (")" if abs(ratio_err) <= 0.5 else "; too far to claim it)"),
        "corner radii: " + (", ".join(map(named_size, found["corner"])) or "none"),
    ]
    if found["circle"]:
        report.append("circle radii: " + ", ".join(map(named_size, found["circle"])))
    if found["ellipse"]:
        report.append("ellipse half-axes: " + ", ".join(map(named_size, found["ellipse"])))
    report += ["thickness: " + (", ".join(map(named_size, thick)) or "not measurable"),
               "gaps: " + (", ".join(map(named_size, gaps)) or "not measurable")]

    angles, named = [], {}
    for a, b, _ in sides_of(shapes):
        if math.dist(a, b) < 1e-6:
            continue
        fold, nm = geom.angle_name(math.degrees(math.atan2(b[1] - a[1], b[0] - a[0])))
        angles.append(fold)
        named[round(fold, 1)] = nm
    angle_set = distinct(angles, 0.35)
    if angle_set:
        report.append("edge angles: " + ", ".join(
            f"{n2(a)}°" + (f" ({named.get(round(a, 1))})" if named.get(round(a, 1)) else "") for a in angle_set))
        oblique = [a for a in angle_set if 0.35 < a < 89.65]
        if len(oblique) > 1:
            warnings.append("more than one slanted angle: " + ", ".join(f"{n2(a)}°" for a in oblique)
                            + " (one main angle reads calmer; fine only if intended)")

    for s, r in zip(shapes, rendered):
        ells = [cv for cv in r["curves"] if cv[0] == "ellipse"]
        for cv in ells[:1]:
            nm, rr, err = geom.nearest_ratio(cv[2], cv[3])
            report.append(f"ellipse {s.get('id')}: rx : ry = 1 : {rr:.3f} (nearest {nm}, {err:+.1f}%)")
        if len(ells) >= 2 and math.dist(ells[0][1], ells[1][1]) < 0.5:
            lo, hi = ellipse_wall(ells[0][1:], ells[1][1:])
            report.append(f"ellipse ring thickness {s.get('id')}: {n2(lo)} to {n2(hi)}")
            if hi - lo > 0.02 * hi:
                warnings.append(f"{s.get('id')}: ellipse ring is uneven ({n2(lo)}..{n2(hi)}); an offset ellipse "
                                "is not an ellipse; use geom.oval_from_radius for an even ring")

    if "square" in grids:
        unit_ = square_unit(spec, size)
        ox, oy = spec.get("square_grid", {}).get("origin", [x0, y0])
        pts = [tuple(p) for s in shapes if shape_kind(s) == "polygon" for p in s["points"]]
        pts += [tuple(s["center"]) for s in shapes if shape_kind(s) != "polygon"]
        tol = 0.5 + unit_ * 0.02
        on = [p for p in pts if all(abs(v - round(v)) * unit_ < tol for v in ((p[0] - ox) / unit_, (p[1] - oy) / unit_))]
        report.append(f"square grid unit {geom.grid_name(unit_)}: {len(on)}/{len(pts)} points on the grid")
        if not geom.on_grid(unit_) or not geom.is_even(unit_):
            warnings.append(f"the square unit {n2(unit_)} is not an even token; use {geom.nearest_size(unit_)}")

    cc = cons.get("circles", [])
    if cc:
        touching = sum(bool(geom.tangency(a[:2], a[2], b[:2], b[2], 0.05)) for i, a in enumerate(cc) for b in cc[i + 1:])
        report.append(f"construction circles: {len(cc)}, tangent pairs: {touching}, radii "
                      + ", ".join(map(named_size, distinct([c[2] for c in cc], 0.05))))
    guides = [dict(c=(x, y), r=r, lo=None, hi=None, id=f"construction circle {i}", corner=None)
              for i, (x, y, r) in enumerate(cc)]
    rays = [((a, b), (c, d), f"construction line {i}") for i, (a, b, c, d) in enumerate(cons.get("lines", []))]
    near = near_misses(found["arcs"] + guides, sides_of(shapes) + found["edges"] + rays)
    if near:
        warnings.append("almost touching, but not exact: " + "; ".join(near[:6])
                        + (f"; and {len(near) - 6} more" if len(near) > 6 else "")
                        + " (compute the point with geom.py: tangency, fillet_circles, fillet_line_circle)")

    if spaced:
        lines_, notes = spacing.summary(spaced)
        report += lines_
        warnings += notes
        yy, tick = y1 + size * 0.04, size * 0.012
        for p in spaced["pairs"]:
            g.append(line((p["x0"], yy), (p["x1"], yy), SPACE, stroke * 1.6))
            for x in (p["x0"], p["x1"]):
                g.append(line((x, yy - tick), (x, yy + tick), SPACE, stroke * 1.2))
            label = n2(round(p["box"], 1))
            g.append(text((p["x0"] + p["x1"]) / 2 - len(label) * font * 0.24, yy + font * 1.2, label,
                          font * 0.85, SPACE))

    report += text_report
    if spec.get("even", True):
        typed = []
        for a, b, _ in sides_of(shapes):            # straight sides that were typed in, not computed
            whole = all(abs(v - round(v)) < 1e-6 for v in (*a, *b))
            if whole and (a[0] == b[0]) != (a[1] == b[1]):
                typed.append(math.dist(a, b))
        sizes = found["corner"] + found["circle"] + found["ellipse"] + thick + gaps
        tuned = []
        if spaced:
            even_looking = lambda p: spaced["target"] and not p["symbol"] and \
                abs(p["optical"] - spaced["target"]) <= spaced["tolerance"]
            tuned = [p["box"] for p in spaced["pairs"] if even_looking(p) and not found["fits"](p["box"])]
            sizes += [p["box"] for p in spaced["pairs"] if not even_looking(p)] + [d for _, d in spaced["inner"]]
            if tuned:
                report.append("letter gaps set by eye correction, not tokens: "
                              + ", ".join(n2(v) for v in distinct(tuned, 0.05)))
        if not spec.get("trace"):
            off = distinct([v for v in sizes if not found["fits"](v) and round(v, 2) not in found["derived"]], 0.05)
            if off:
                warnings.append("off the golden grid: " + ", ".join(n2(v) for v in off)
                                + '  (grid first: change the logo, not the grid; "trace": true for an exact copy)')
        odd = distinct([v for v in sizes + typed + tuned if not geom.is_even(v)], 0.05)
        if odd:
            warnings.append("sizes that are not even: " + ", ".join(n2(v) for v in odd)
                            + "  (use the doubled Fibonacci tokens: 10 16 26 42 68 110 178)")
    pad = size * 0.22
    top = y0 - pad
    g.append(text(x0 - pad + font, top + font * 1.6, f"{name} · construction", font * 1.4, INK, True))
    even_box = [2 * math.ceil((v - 0.1) / 2) for v in (w, h)]     # the box the files are cut to
    legend = [f"Box {even_box[0]} × {even_box[1]} = 1 : {ratio:.3f}"]
    for entry in report[1:]:        # the sheet shows sizes; optical measurements stay in the terminal
        if entry.startswith("spacing, optical/box"):
            entry = "space between elements: " + ", ".join(
                f"{p['a']['name']}|{p['b']['name']} {n2(round(p['box'], 1))}" for p in spaced["pairs"])
        elif entry.startswith("symbol gap"):
            entry = "symbol gap =" + entry.split("=", 1)[1]
        legend.append(entry)
    if spec.get("even", True):      # on the sheet, plain sizes only: no "(2 x 21)" breakdowns or counts
        legend = [re.sub(r" \((?:Fibonacci|off grid|[\d.]+ u|\d+ x \d+|[\d.]+ [+-] [\d.]+)\)", "", e) for e in legend]
        legend = [re.sub(r"^construction circles: \d+, tangent pairs: \d+, radii", "construction circle radii:", e)
                  for e in legend if not e.startswith("wordmark spacing")]    # font metrics, not sizes
        legend = [re.sub(r"\d+\.\d+", lambda m: str(2 * round(float(m[0]) / 2))     # 177.99 reads as 178
                         if abs(float(m[0]) - 2 * round(float(m[0]) / 2)) <= 0.05 else m[0], e) for e in legend]
    lv = spec.get("levels") or {}
    if "baseline" in lv:            # any of the named levels may be left out (no descender, no x-height)
        base = lv["baseline"]
        heights = [f"{label} {n2(sign * (base - lv[key]))}" for key, label, sign in
                   (("cap", "cap", 1), ("x", "x-height", 1), ("descender", "descender", -1)) if key in lv]
        if heights:
            ratio_ = f"  (cap : x-height = {(base - lv['cap']) / (base - lv['x']):.3f})" if "cap" in lv and "x" in lv else ""
            legend.insert(1, "heights: " + ", ".join(heights) + ratio_)
    for i, s in enumerate(legend):
        g.append(text(x0 - pad + font, y1 + pad * 0.75 + i * font * 1.5, s, font, "#334155"))
    levels = spec.get("levels")     # {"cap": y, "x": y, "baseline": y, "descender": y}
    if levels:
        for label, y in levels.items():
            g.append(text(x0 - pad + font * 0.4, y - font * 0.35, label, font * 0.8, TEAL))
    sheet_h = (y1 + pad * 0.75 + len(legend) * font * 1.5) - top
    sheet_w = max(w + 2 * pad, font * 34)
    sheet = ((x0 + x1) / 2 - sheet_w / 2, top, sheet_w, sheet_h)
    if sheet[0] < x0 - pad:
        g = [s.replace(f'<text x="{n2(x0 - pad + font)}"', f'<text x="{n2(sheet[0] + font)}"') for s in g]
    inner = "\n".join(g)
    files["construction.svg"] = svg(sheet, inner, f"{name} construction", px=1400)
    files["construction-preview.svg"] = svg(sheet, inner, f"{name} construction", square=True, px=1400)

    for fname, content in files.items():
        with open(os.path.join(args.out, fname), "w", encoding="utf-8") as fh:
            fh.write(content)
    print("\n".join(report))
    for msg in warnings:
        print("WARNING:", msg)
    if not warnings:
        print("no warnings")
    print("written:", ", ".join(sorted(files)))


if __name__ == "__main__":
    selftest() if sys.argv[1:] == ["selftest"] else main()
