#!/usr/bin/env python3
"""Click-to-fill HTML page: the logo's construction split into areas the user can colour.

Usage:
  python3 coloring_page.py spec.json --out OUTDIR
      writes OUTDIR/coloring.html from the same spec as golden_logo.py. The areas are cut by the
      logo's edge lines, corner circles, circle/ellipse shapes, the canvas circle and the spec's
      "construction" curves; "Fine areas" adds phi lines, axes, canvas circles, rings and, when
      "square" is in grids, the square grid. Optional spec "palette": ["#hex", ...] adds swatches.
  python3 coloring_page.py --read OUTDIR/coloring.html 'LOGO-COLORS logo="X" mode=shapes #12b58a: 61' --out OUTDIR
      explains a selection (copied from the page, or returned by selectionCode() in the page):
      prints what differs from the original logo, and writes OUTDIR/selection.svg and
      OUTDIR/selection.json: the chosen areas merged per colour, with exact arcs, in logo units.
"""
import argparse
import base64
import html
import json
import math
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import geom  # noqa: E402
import golden_logo as gl  # noqa: E402

PHI = geom.PHI
SIDE = 555.0          # geometry is normalised to this square so the tolerances below hold
TOL, CELL = 0.08, 8.0
TEMPLATE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "assets", "coloring-template.html")


def fmt(v):
    s = f"{v:.2f}".rstrip("0").rstrip(".")
    return "0" if s == "-0" else s


# ---------------------------------------------------------------- spec scaling
def scale_shape(s, k):
    s = dict(s)
    mul = lambda p: [p[0] * k, p[1] * k]
    if "points" in s:
        s["points"] = [mul(p) for p in s["points"]]
        radii = s.get("radii", 0)
        s["radii"] = [r * k for r in radii] if isinstance(radii, list) else radii * k
    for key in ("center",):
        if key in s:
            s[key] = mul(s[key])
    for key in ("r", "rx", "ry", "inner", "lead"):
        if key in s:
            s[key] = s[key] * k
    if s.get("type") == "arc":
        s["radii"] = s.get("radii", 0) * k
    if isinstance(s.get("fill"), dict):
        s["fill"] = {key: (mul(v) if key in ("from", "to") else v) for key, v in s["fill"].items()}
    if s.get("overlay"):
        s["overlay"] = dict(s["overlay"], points=[mul(p) for p in s["overlay"]["points"]])
    if s.get("holes"):
        s["holes"] = [scale_shape(h, k) for h in s["holes"]]
    return s


# ---------------------------------------------------------------- curves and arrangement
def clip_line(p, d, ox, oy, side):
    """Infinite line through p with direction d, clipped to the square."""
    t0, t1 = -1e9, 1e9
    for axis, lo in ((0, ox), (1, oy)):
        hi = lo + side
        if abs(d[axis]) < 1e-9:
            if not lo <= p[axis] <= hi:
                return None
            continue
        a, b = (lo - p[axis]) / d[axis], (hi - p[axis]) / d[axis]
        t0, t1 = max(t0, min(a, b)), min(t1, max(a, b))
    if t1 <= t0 + 1e-9:
        return None
    return ((p[0] + d[0] * t0, p[1] + d[1] * t0), (p[0] + d[0] * t1, p[1] + d[1] * t1))


class Curves:
    """Deduplicated lines (clipped to the square), circles and ellipses."""

    def __init__(self, ox, oy, side):
        self.ox, self.oy, self.side = ox, oy, side
        self.items = []

    def line(self, p, d):
        seg = clip_line(p, geom.unit(d), self.ox, self.oy, self.side)
        if not seg:
            return
        u = geom.unit(geom.sub(seg[1], seg[0]))
        for it in self.items:
            if it["t"] == "line":
                v = geom.unit(geom.sub(it["q"], it["p"]))
                if abs(geom.cross(u, v)) < 1e-4 and abs(geom.point_line_distance(seg[0], it["p"], v)) < 0.05:
                    return
        self.items.append({"t": "line", "p": list(seg[0]), "q": list(seg[1])})

    def circle(self, c, r):
        if r < 0.5:
            return
        for it in self.items:
            if it["t"] == "circle" and math.dist(it["c"], c) < 0.05 and abs(it["r"] - r) < 0.05:
                return
        self.items.append({"t": "circle", "c": list(c), "r": r})

    def ellipse(self, c, rx, ry, rot):
        for it in self.items:
            if (it["t"] == "ellipse" and math.dist(it["c"], c) < 0.05 and abs(it["rx"] - rx) < 0.05
                    and abs(it["ry"] - ry) < 0.05 and abs(it["rot"] - rot) < 0.05):
                return
        self.items.append({"t": "ellipse", "c": list(c), "rx": rx, "ry": ry, "rot": rot})

    def copy(self):
        other = Curves(self.ox, self.oy, self.side)
        other.items = [dict(it) for it in self.items]
        return other


def on_segment(q, a, b, tol=1e-6):
    d = geom.sub(b, a)
    t = geom.dot(geom.sub(q, a), d) / geom.dot(d, d)
    return -tol <= t <= 1 + tol


def special_points(curves):
    """Exact intersection and tangency points for each curve, so arcs meet at true points."""
    sp = [[] for _ in curves]
    for i, a in enumerate(curves):
        for j in range(i + 1, len(curves)):
            b = curves[j]
            pts = []
            kinds = {a["t"], b["t"]}
            if kinds == {"line"}:
                q = geom.intersect_lines(a["p"], geom.sub(a["q"], a["p"]), b["p"], geom.sub(b["q"], b["p"]))
                if q and on_segment(q, a["p"], a["q"]) and on_segment(q, b["p"], b["q"]):
                    pts = [q]
            elif kinds == {"line", "circle"}:
                ln, ci = (a, b) if a["t"] == "line" else (b, a)
                d = geom.sub(ln["q"], ln["p"])
                off = abs(geom.point_line_distance(ci["c"], ln["p"], d))
                if abs(off - ci["r"]) < 0.4:
                    pts = [geom.project(ci["c"], ln["p"], d)]
                else:
                    pts = geom.circle_line(ci["c"], ci["r"], ln["p"], d)
                pts = [q for q in pts if on_segment(q, ln["p"], ln["q"])]
            elif kinds == {"circle"}:
                d = math.dist(a["c"], b["c"])
                if d > 0.5 and (abs(d - a["r"] - b["r"]) < 0.4 or abs(d - abs(a["r"] - b["r"])) < 0.4):
                    u = geom.unit(geom.sub(b["c"], a["c"]))
                    s = 1 if abs(d - a["r"] - b["r"]) < 0.4 or a["r"] > b["r"] else -1
                    pts = [geom.add(a["c"], geom.mul(u, s * a["r"]))]
                else:
                    pts = geom.circle_circle(a["c"], a["r"], b["c"], b["r"])
            elif kinds == {"line", "ellipse"}:
                ln, el = (a, b) if a["t"] == "line" else (b, a)
                pts = [q for q in geom.ellipse_line(el["c"], el["rx"], el["ry"], el["rot"], ln["p"],
                                                    geom.sub(ln["q"], ln["p"])) if on_segment(q, ln["p"], ln["q"])]
            for q in pts:
                sp[i].append(q)
                sp[j].append(q)
    return sp


def sample(curve, specials):
    """Polyline of the curve through its special points; returns closed or open point list."""
    if curve["t"] == "line":
        return [tuple(curve["p"]), tuple(curve["q"])], False
    if curve["t"] == "circle":
        c, r = curve["c"], curve["r"]
        n = max(96, int(r * 3))
        sa = [math.atan2(q[1] - c[1], q[0] - c[0]) % (2 * math.pi) for q in specials]
        gap = 0.3 / r
        base = [2 * math.pi * k / n for k in range(n)]
        base = [a for a in base if all(min(abs(a - s), 2 * math.pi - abs(a - s)) > gap for s in sa)]
        angles = sorted(set(base + sa))
        return [(c[0] + r * math.cos(a), c[1] + r * math.sin(a)) for a in angles], True
    c, rx, ry, rot = curve["c"], curve["rx"], curve["ry"], curve["rot"]
    n = max(96, int(max(rx, ry) * 3))
    st = [geom.ellipse_param(c, rx, ry, rot, q) % (2 * math.pi) for q in specials]
    gap = 0.3 / max(rx, ry)
    base = [2 * math.pi * k / n for k in range(n)]
    base = [t for t in base if all(min(abs(t - s), 2 * math.pi - abs(t - s)) > gap for s in st)]
    ts = sorted(set(base + st))
    return [geom.ellipse_point(c, rx, ry, rot, t) for t in ts], True


def area_of(poly):
    return sum(poly[i - 1][0] * poly[i][1] - poly[i][0] * poly[i - 1][1] for i in range(len(poly))) / 2


def faces_of(curves, ox, oy, side):
    """Faces of the planar arrangement: nodes, and faces with outer loop, holes and edge sources."""
    frame = [(ox, oy), (ox + side, oy), (ox + side, oy + side), (ox, oy + side)]
    curves = list(curves) + [{"t": "line", "p": list(frame[i]), "q": list(frame[(i + 1) % 4]), "frame": True}
                             for i in range(4)]
    specials = special_points(curves)
    segs = []
    for ci, cv in enumerate(curves):
        pts, closed = sample(cv, specials[ci])
        rng = range(len(pts)) if closed else range(len(pts) - 1)
        segs += [(pts[k], pts[(k + 1) % len(pts)], ci) for k in rng]

    def keys_along(p, q):
        steps = max(1, int(math.dist(p, q) / (CELL / 2)) + 1)
        keys = set()
        for k in range(steps + 1):
            x = p[0] + (q[0] - p[0]) * k / steps
            y = p[1] + (q[1] - p[1]) * k / steps
            for dx in (-1, 0, 1):
                for dy in (-1, 0, 1):
                    keys.add((int(x // CELL) + dx, int(y // CELL) + dy))
        return keys

    buckets = {}
    for i, (p, q, _) in enumerate(segs):
        for key in keys_along(p, q):
            buckets.setdefault(key, []).append(i)
    pairs = set()
    for members in buckets.values():
        for a in range(len(members)):
            for b in range(a + 1, len(members)):
                pairs.add((members[a], members[b]))

    points = [p for s in segs for p in s[:2]] + [q for sp in specials for q in sp]
    for i, j in pairs:
        (p, p2, ci), (q, q2, cj) = segs[i], segs[j]
        if ci == cj:
            continue
        r = (p2[0] - p[0], p2[1] - p[1])
        s = (q2[0] - q[0], q2[1] - q[1])
        den = r[0] * s[1] - r[1] * s[0]
        if abs(den) < 1e-9:
            continue
        t = ((q[0] - p[0]) * s[1] - (q[1] - p[1]) * s[0]) / den
        u = ((q[0] - p[0]) * r[1] - (q[1] - p[1]) * r[0]) / den
        if -1e-6 <= t <= 1 + 1e-6 and -1e-6 <= u <= 1 + 1e-6:
            points.append((p[0] + r[0] * t, p[1] + r[1] * t))

    nodes, grid = [], {}
    for p in points:
        if not (ox - 0.5 <= p[0] <= ox + side + 0.5 and oy - 0.5 <= p[1] <= oy + side + 0.5):
            continue
        kx, ky = int(p[0] // 0.5), int(p[1] // 0.5)
        if any(math.dist(nodes[n], p) < TOL
               for dx in (-1, 0, 1) for dy in (-1, 0, 1) for n in grid.get((kx + dx, ky + dy), [])):
            continue
        nodes.append(p)
        grid.setdefault((kx, ky), []).append(len(nodes) - 1)
    node_cells = {}
    for n, p in enumerate(nodes):
        node_cells.setdefault((int(p[0] // CELL), int(p[1] // CELL)), []).append(n)

    adj, src = {}, {}
    for p, q, ci in segs:
        d = (q[0] - p[0], q[1] - p[1])
        length2 = d[0] ** 2 + d[1] ** 2
        if length2 < 1e-12:
            continue
        on = []
        for key in keys_along(p, q):
            for n in node_cells.get(key, []):
                x, y = nodes[n]
                t = ((x - p[0]) * d[0] + (y - p[1]) * d[1]) / length2
                # measure to the segment itself: where 3+ curves meet, a merged node can sit just past the
                # end of a very short segment, and rejecting it drops the whole arc (areas then leak)
                tc = min(1.0, max(0.0, t))
                if math.hypot(p[0] + d[0] * tc - x, p[1] + d[1] * tc - y) < TOL:
                    on.append((t, n))
        on.sort()
        for (_, a), (_, b) in zip(on, on[1:]):
            if a != b:
                adj.setdefault(a, set()).add(b)
                adj.setdefault(b, set()).add(a)
                src[(a, b)] = src[(b, a)] = ci

    stack = [n for n in adj if len(adj[n]) == 1]
    while stack:                            # drop dangling ends
        n = stack.pop()
        if len(adj[n]) != 1:
            continue
        m = adj[n].pop()
        adj[m].discard(n)
        if len(adj[m]) == 1:
            stack.append(m)

    order = {n: sorted(v, key=lambda m: math.atan2(nodes[m][1] - nodes[n][1], nodes[m][0] - nodes[n][0]))
             for n, v in adj.items() if v}
    used, positive, negative = set(), [], []
    for a in order:
        for b in order[a]:
            if (a, b) in used:
                continue
            u, v, loop = a, b, []
            while (u, v) not in used:
                used.add((u, v))
                loop.append(u)
                nb = order[v]
                u, v = v, nb[(nb.index(u) - 1) % len(nb)]
            poly = [nodes[n] for n in loop]
            ar = area_of(poly)
            rec = dict(loop=loop, srcs=[src[(loop[k], loop[(k + 1) % len(loop)])] for k in range(len(loop))],
                       poly=poly, area=ar)
            if ar > 0.02:
                positive.append(rec)
            elif ar < -0.02 and -ar < 0.99 * side * side:
                negative.append(rec)
    faces = [dict(loops=[f["loop"]], srcs=[f["srcs"]], poly=f["poly"], holes=[], area=f["area"])
             for f in sorted(positive, key=lambda f: -f["area"])]
    for neg in negative:                    # a separate component sits in the smallest face around it
        probe = neg["poly"][0]
        best = None
        for f in faces:
            if f["area"] > -neg["area"] + 1 and gl.inside(probe, f["poly"]) and (best is None or f["area"] < best["area"]):
                best = f
        if best:
            best["loops"].append(neg["loop"])
            best["srcs"].append(neg["srcs"])
            best["holes"].append(neg["poly"])
            best["area"] += neg["area"]
    return nodes, curves, faces


# ---------------------------------------------------------------- paths with exact arcs
def loop_path(loop, srcs, nodes, curves, k=1.0):
    """SVG path of one closed loop; runs on one circle/ellipse become A commands, runs on one line one L."""
    n = len(loop)
    start = next((i for i in range(n) if srcs[i] != srcs[i - 1]), 0)
    loop, srcs = loop[start:] + loop[:start], srcs[start:] + srcs[:start]
    P = lambda i: nodes[loop[i % n]]
    out = [f"M{fmt(P(0)[0] * k)} {fmt(P(0)[1] * k)}"]
    arcs = []
    i = 0
    while i < n:
        s = srcs[i]
        j = i
        while j + 1 < n and srcs[j + 1] == s:
            j += 1
        cv = curves[s]
        if cv["t"] == "line":
            q = P(j + 1)
            out.append(f"L{fmt(q[0] * k)} {fmt(q[1] * k)}")
        else:
            idx = list(range(i, j + 2))
            if cv["t"] == "circle":
                par = lambda p: math.atan2(p[1] - cv["c"][1], p[0] - cv["c"][0])
            else:
                par = lambda p: geom.ellipse_param(cv["c"], cv["rx"], cv["ry"], cv["rot"], p)
            ang = [par(P(m)) for m in idx]
            deltas = [((ang[m + 1] - ang[m] + math.pi) % (2 * math.pi)) - math.pi for m in range(len(ang) - 1)]
            total = sum(deltas)
            cuts = [0, len(deltas)]
            if abs(total) > 1.9 * math.pi:
                cuts = [0, len(deltas) // 2, len(deltas)]
            for a, b in zip(cuts, cuts[1:]):
                part = sum(deltas[a:b])
                q = P(idx[b])
                large = 1 if abs(part) > math.pi else 0
                sweep = 1 if part > 0 else 0
                if cv["t"] == "circle":
                    rr = cv["r"] * k
                    out.append(f"A{fmt(rr)} {fmt(rr)} 0 {large} {sweep} {fmt(q[0] * k)} {fmt(q[1] * k)}")
                    arcs.append(("circle", rr))
                else:
                    out.append(f"A{fmt(cv['rx'] * k)} {fmt(cv['ry'] * k)} {fmt(cv['rot'])} {large} {sweep} "
                               f"{fmt(q[0] * k)} {fmt(q[1] * k)}")
                    arcs.append(("ellipse", cv["rx"] * k, cv["ry"] * k))
        i = j + 1
    return "".join(out) + "Z", arcs


def edge_dist(p, poly):
    best = 1e9
    for i in range(len(poly)):
        a, b = poly[i - 1], poly[i]
        d = (b[0] - a[0], b[1] - a[1])
        length2 = d[0] ** 2 + d[1] ** 2 or 1e-12
        t = max(0, min(1, ((p[0] - a[0]) * d[0] + (p[1] - a[1]) * d[1]) / length2))
        best = min(best, math.hypot(a[0] + d[0] * t - p[0], a[1] + d[1] * t - p[1]))
    return best


def in_face(p, poly, holes):
    return gl.inside(p, poly) and not any(gl.inside(p, h) for h in holes)


def inner_point(poly, holes):
    cands = [(sum(p[0] for p in poly) / len(poly), sum(p[1] for p in poly) / len(poly))]
    for ring in [poly] + holes:
        step = max(1, len(ring) // 24)
        for i in range(0, len(ring), step):
            a, b = ring[i - 1], ring[i]
            u = math.dist(a, b) or 1e-9
            nx, ny = -(b[1] - a[1]) / u, (b[0] - a[0]) / u
            mx, my = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
            cands += [(mx + nx * s * kk, my + ny * s * kk) for kk in (0.4, 1.5, 4, 9) for s in (1, -1)]
    good = [c for c in cands if in_face(c, poly, holes)]
    if not good:
        return cands[0]
    return max(good, key=lambda c: min(edge_dist(c, r) for r in [poly] + holes))


# ---------------------------------------------------------------- build
def build(spec_path, out):
    with open(spec_path, encoding="utf-8") as fh:
        spec = json.load(fh)
    spec_dir = os.path.dirname(os.path.abspath(spec_path))
    raw = [gl.render_shape(s, []) for s in spec["shapes"]]
    x0, y0, x1, y1 = gl.bbox([p for r in raw for p in r["outline"]])
    k = SIDE / (max(x1 - x0, y1 - y0) * PHI)   # the logo's long side is 1/phi of the square
    shapes = [scale_shape(s, k) for s in spec["shapes"]]
    rend = [gl.render_shape(s, []) for s in shapes]
    cx, cy = (x0 + x1) / 2 * k, (y0 + y1) / 2 * k
    ox, oy = cx - SIDE / 2, cy - SIDE / 2

    grads, fills = [], []
    for i, (shape, r) in enumerate(zip(shapes, rend)):
        fills.append(gl.paint(shape, r["outline"], i, grads))

    shapes_c = Curves(ox, oy, SIDE)
    for r in rend:
        for p1, p2, _ in r["edges"]:
            shapes_c.line(p1, geom.sub(p2, p1))
    for r in rend:
        for c in r["corners"]:
            shapes_c.circle(c["c"], c["r"])
        for cv in r["curves"]:
            if cv[0] == "circle":
                shapes_c.circle(cv[1], cv[2])
            else:
                shapes_c.ellipse(cv[1], cv[2], cv[3], cv[4])
    shapes_c.circle((cx, cy), SIDE / PHI / 2)
    cons = spec.get("construction", {})
    for x, y, r in cons.get("circles", []):
        shapes_c.circle((x * k, y * k), r * k)
    for x, y, rx, ry, rot in cons.get("ellipses", []):
        shapes_c.ellipse((x * k, y * k), rx * k, ry * k, rot)
    for xa, ya, xb, yb in cons.get("lines", []):
        shapes_c.line((xa * k, ya * k), (xb - xa, yb - ya))

    fine_c = shapes_c.copy()
    for f in (1 / PHI ** 2, 1 / PHI):
        fine_c.line((ox + SIDE * f, cy), (0, 1))
        fine_c.line((cx, oy + SIDE * f), (1, 0))
    half = math.sqrt(.5)
    for d in ((0, 1), (1, 0), (half, half), (half, -half)):
        fine_c.line((cx, cy), d)
    fine_c.circle((cx, cy), SIDE / PHI ** 2 / 2)
    fine_c.circle((cx, cy), SIDE / 2 - 0.01)
    if spec.get("rings"):
        for r in spec["rings"]["radii"]:
            fine_c.circle((spec["rings"]["center"][0] * k, spec["rings"]["center"][1] * k), r * k)
    if "square" in spec.get("grids", []):
        size = max(x1 - x0, y1 - y0)
        unit = spec.get("square_grid", {}).get("unit") or 2 * geom.snap_fib(size / 26)
        gox, goy = spec.get("square_grid", {}).get("origin", [x0, y0])
        u, gx, gy = unit * k, gox * k, goy * k
        for axis_start, horizontal in ((gx, False), (gy, True)):
            lo = (oy if horizontal else ox)
            m = math.ceil((lo - axis_start) / u)
            while axis_start + m * u < lo + SIDE:
                v = axis_start + m * u
                fine_c.line((cx, v) if horizontal else (v, cy), (1, 0) if horizontal else (0, 1))
                m += 1

    def original(p):
        fill, part = "", ""
        for shape, r, base in zip(shapes, rend, fills):
            if in_face(p, r["outline"], r["holes"]):
                over = shape.get("overlay")
                on_over = over and gl.inside(p, [tuple(q) for q in over["points"]])
                fill, part = (over["fill"] if on_over else base), shape.get("id", "shape")
        return fill, part

    data = {}
    for key, cset in (("shapes", shapes_c), ("fine", fine_c)):
        nodes, curves, faces = faces_of(cset.items, ox, oy, SIDE)
        items = []
        for f in faces:
            pt = inner_point(f["poly"], f["holes"])
            d = "".join(loop_path(lp, sr, nodes, curves)[0] for lp, sr in zip(f["loops"], f["srcs"]))
            fill, part = original(pt)
            items.append(dict(d=d, pt=[round(pt[0], 2), round(pt[1], 2)], orig=fill, part=part,
                              area=round(f["area"], 2), loops=f["loops"], srcs=f["srcs"],
                              _poly=f["poly"], _holes=f["holes"]))
        guides = []
        for cv in cset.items:
            if cv["t"] == "line":
                guides.append(f'<line x1="{fmt(cv["p"][0])}" y1="{fmt(cv["p"][1])}" x2="{fmt(cv["q"][0])}" '
                              f'y2="{fmt(cv["q"][1])}"/>')
            elif cv["t"] == "circle":
                guides.append(f'<circle cx="{fmt(cv["c"][0])}" cy="{fmt(cv["c"][1])}" r="{fmt(cv["r"])}"/>')
            else:
                guides.append(f'<ellipse cx="{fmt(cv["c"][0])}" cy="{fmt(cv["c"][1])}" rx="{fmt(cv["rx"])}" '
                              f'ry="{fmt(cv["ry"])}" transform="rotate({fmt(cv["rot"])} {fmt(cv["c"][0])} '
                              f'{fmt(cv["c"][1])})"/>')
        data[key] = dict(faces=items, nodes=[[round(x, 3), round(y, 3)] for x, y in nodes],
                         curves=[{kk: (round(v, 4) if isinstance(v, float) else v) for kk, v in cv.items()}
                                 for cv in curves], guides="".join(guides))
        print(f"{key}: {len(items)} areas, {sum(1 for i in items if i['part'])} inside the logo")

    # every fine area lies inside exactly one large area (the fine curves include all large ones)
    big = data["shapes"]["faces"]
    for f in data["fine"]["faces"]:
        f["parent"] = next((i for i, b in enumerate(big) if in_face(tuple(f["pt"]), b["_poly"], b["_holes"])), -1)
    orphans = sum(1 for f in data["fine"]["faces"] if f["parent"] < 0)
    if orphans:
        print(f"note: {orphans} fine areas have no large area around them")
    for key in data:
        for f in data[key]["faces"]:
            f.pop("_poly")
            f.pop("_holes")

    colors, have = [], set()

    def add(name, paint, css, code):
        if paint not in have:
            have.add(paint)
            colors.append(dict(name=name, paint=paint, css=css, code=code))

    for shape, value in zip(shapes, fills):
        fill = shape.get("fill")
        if isinstance(fill, dict):
            sid = shape.get("id", "shape")
            add(f"{sid[:1].upper() + sid[1:]} gradient", value, f"linear-gradient(160deg,{','.join(fill['colors'])})", f"gradient({sid})")
    for shape in shapes:
        fill = shape.get("fill")
        for c in (fill["colors"] if isinstance(fill, dict) else [fill or gl.INK]):
            add(c.upper(), c.upper(), c, c.lower())
        if shape.get("overlay"):
            c = shape["overlay"]["fill"]
            add(c.upper(), c.upper(), c, c.lower())
    for c in spec.get("palette", []):
        add(c.upper(), c.upper(), c, c.lower())
    add("Dark", "#0F172A", "#0F172A", "#0f172a")
    add("White", "#FFFFFF", "#FFFFFF", "#ffffff")
    colors.append(dict(name="Eraser", paint="", css="#FFFFFF", code=""))
    # original paints must match swatch paints exactly
    for key in data:
        for f in data[key]["faces"]:
            if f["orig"].startswith("#"):
                f["orig"] = f["orig"].upper()

    ref = None
    if spec.get("reference"):
        rcfg = spec["reference"]
        path = rcfg["image"] if os.path.isabs(rcfg["image"]) else os.path.join(spec_dir, rcfg["image"])
        if os.path.exists(path):
            ext = os.path.splitext(path)[1].lower().lstrip(".")
            mime = {"jpg": "jpeg", "jpeg": "jpeg"}.get(ext, ext or "png")
            with open(path, "rb") as fh:
                href = f"data:image/{mime};base64," + base64.b64encode(fh.read()).decode()
            ref = dict(href=href, x=rcfg.get("x", 0) * k, y=rcfg.get("y", 0) * k, w=rcfg["width"] * k,
                       h=rcfg["height"] * k, opacity=rcfg.get("opacity", 0.35))
        else:
            print(f"note: reference image not found: {path}")

    name = spec.get("name", "Logo")
    js = lambda v: json.dumps(v, separators=(",", ":")).replace("</", "<\\/")
    with open(TEMPLATE, encoding="utf-8") as fh:
        page = fh.read()
    for key, value in (("__TITLE__", html.escape(name)), ("__NAME__", js(name)), ("__VIEW__", js([ox, oy, SIDE])),
                       ("__SCALE__", js(k)), ("__DEFS__", js("".join(grads))), ("__COLORS__", js(colors)),
                       ("__REF__", js(ref)), ("__DATA__", js(data))):
        page = page.replace(key, value)
    os.makedirs(out, exist_ok=True)
    target = os.path.join(out, "coloring.html")
    with open(target, "w", encoding="utf-8") as fh:
        fh.write(page)
    print("written:", target)


# ---------------------------------------------------------------- read a selection
def custom_gradient(code, gid, view):
    m = re.fullmatch(r"linear-gradient\(\s*(-?[\d.]+)deg\s*,\s*(#[0-9a-fA-F]{3,8})\s*,\s*(#[0-9a-fA-F]{3,8})\s*\)", code)
    if not m:
        return None
    ang, c1, c2 = float(m[1]), m[2], m[3]
    ox, oy, side = view
    length, cx, cy = side / PHI, ox + side / 2, oy + side / 2
    dx, dy = math.sin(math.radians(ang)), -math.cos(math.radians(ang))
    return (f'<linearGradient id="{gid}" gradientUnits="userSpaceOnUse" x1="{fmt(cx - dx * length / 2)}" '
            f'y1="{fmt(cy - dy * length / 2)}" x2="{fmt(cx + dx * length / 2)}" y2="{fmt(cy + dy * length / 2)}">'
            f'<stop offset="0" stop-color="{c1}"/><stop offset="1" stop-color="{c2}"/></linearGradient>')


def read(page_path, code, out):
    with open(page_path, encoding="utf-8") as fh:
        page = fh.read()
    const = {m[1]: json.loads(m[2]) for m in re.finditer(r"^const (DATA|SCALE|DEFS_SVG|VIEW|COLORS) = (.*);$", page, re.M)}
    match = re.search(r"mode=(\w+)\s*(.*)", code.strip(), re.S)
    if not match or match[1] not in const["DATA"]:
        raise SystemExit("not a selection code: expected 'LOGO-COLORS logo=\"...\" mode=shapes|fine <colour>: ids | ...'")
    mode, k = match[1], const["SCALE"]
    md = const["DATA"][mode]
    faces, nodes, curves = md["faces"], [tuple(p) for p in md["nodes"]], md["curves"]
    by_code = {c["code"]: c["paint"] for c in const["COLORS"] if c["code"]}
    defs = [const["DEFS_SVG"]]
    chosen, groups = {}, {}
    for group in match[2].split("|"):
        if ":" not in group:
            continue
        token, ids = group.rsplit(":", 1)
        token = token.strip()
        paint = by_code.get(token) or by_code.get(token.lower())
        if not paint:
            if token.startswith("#"):
                paint = token.upper()
            else:
                gid = f"cg{len(defs)}"
                d = custom_gradient(token, gid, const["VIEW"])
                if not d:
                    raise SystemExit(f"unknown colour in selection: {token}")
                defs.append(d)
                paint = f"url(#{gid})"
        for i in ids.split(","):
            if i.strip():
                chosen[int(i)] = paint
                groups.setdefault(token, (paint, []))[1].append(int(i))
    bad = [i for i in chosen if not 0 <= i < len(faces)]
    if bad:
        raise SystemExit(f"area numbers out of range for mode {mode}: {bad[:5]}")

    def where(i):
        pts = [nodes[n] for n in faces[i]["loops"][0]]
        x0, y0, x1, y1 = gl.bbox(pts)
        return f"x {x0 / k:.1f}..{x1 / k:.1f}, y {y0 / k:.1f}..{y1 / k:.1f}"

    added = [i for i in chosen if not faces[i]["orig"]]
    recolored = [i for i in chosen if faces[i]["orig"] and chosen[i] != faces[i]["orig"]]
    empty = [i for i, f in enumerate(faces) if f["orig"] and i not in chosen]
    print(f"mode {mode}: {len(chosen)} areas filled")
    print(f"ADDED outside the logo: {len(added)}")
    for i in added:
        print(f"  area {i} {chosen[i]}: {where(i)}")
    print(f"RECOLOURED parts of the logo: {len(recolored)}")
    for i in recolored:
        print(f"  area {i} {faces[i]['part']} {faces[i]['orig']} -> {chosen[i]}: {where(i)}")
    print(f"LEFT EMPTY inside the logo: {len(empty)}")
    for i in empty[:8]:
        print(f"  area {i} {faces[i]['part']}: {where(i)}")

    # merge each colour into outlines: an edge shared by two chosen areas cancels out
    body, summary, allpts = [], {}, []
    for token, (paint, ids) in groups.items():
        edges = {}
        for i in ids:
            for loop, srcs in zip(faces[i]["loops"], faces[i]["srcs"]):
                for m in range(len(loop)):
                    a, b = loop[m], loop[(m + 1) % len(loop)]
                    if (b, a) in edges:
                        del edges[(b, a)]
                    else:
                        edges[(a, b)] = srcs[m]
        outgoing = {}
        for (a, b), s in edges.items():
            outgoing.setdefault(a, []).append((b, s))
        loops, used = [], set()
        for (a0, b0) in list(edges):
            if (a0, b0) in used:
                continue
            loop, srcs, a, b = [], [], a0, b0
            while (a, b) not in used:
                used.add((a, b))
                loop.append(a)
                srcs.append(edges[(a, b)])
                nxt = [e for e in outgoing.get(b, []) if (b, e[0]) not in used]
                if not nxt:
                    break
                a, b = b, nxt[0][0]
            loops.append((loop, srcs))
        d, arcs = "", []
        for loop, srcs in loops:
            part, ar = loop_path(loop, srcs, nodes, curves, 1 / k)
            d += part
            arcs += ar
            allpts += [nodes[n] for n in loop]
        body.append(f'<path d="{d}" fill-rule="evenodd" fill="{paint}"/>')
        radii = gl.distinct([a[1] for a in arcs if a[0] == "circle"], 0.05)
        summary[token] = dict(paint=paint, areas=sorted(ids), outlines=len(loops), d=d,
                              arc_radii=[round(r, 2) for r in radii])
        print(f"colour {token}: {len(ids)} areas -> {len(loops)} outline(s); arc radii "
              + (", ".join(geom.grid_name(r) for r in radii) or "none"))
    if allpts:
        x0, y0, x1, y1 = gl.bbox(allpts)
        name, ratio, err = geom.nearest_ratio((x1 - x0) / k, (y1 - y0) / k)
        print(f"selection box {(x1 - x0) / k:.1f} x {(y1 - y0) / k:.1f}, ratio 1 : {ratio:.3f} "
              f"(nearest {name}, {err:+.1f}%)")
    ox, oy, side = const["VIEW"]
    gdefs = "".join(defs)
    if abs(k - 1) > 1e-9:   # gradients are in page units; the paths are in logo units
        gdefs = gdefs.replace("<linearGradient ", f'<linearGradient gradientTransform="scale({1 / k:.6f})" ')
    os.makedirs(out, exist_ok=True)
    target = os.path.join(out, "selection.svg")
    with open(target, "w", encoding="utf-8") as fh:
        fh.write(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{fmt(ox / k)} {fmt(oy / k)} {fmt(side / k)} '
                 f'{fmt(side / k)}" width="1024" height="1024"><defs>{gdefs}</defs>{"".join(body)}</svg>\n')
    with open(os.path.join(out, "selection.json"), "w", encoding="utf-8") as fh:
        json.dump(dict(mode=mode, scale_note="paths are in logo units", colours=summary), fh, indent=1)
    print("written:", target, "and selection.json")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("spec", nargs="?")
    ap.add_argument("--read", nargs=2, metavar=("PAGE", "CODE"))
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    if args.read:
        read(args.read[0], args.read[1], args.out)
    elif args.spec:
        build(args.spec, args.out)
    else:
        ap.error("give a spec.json, or --read PAGE CODE")


if __name__ == "__main__":
    main()
