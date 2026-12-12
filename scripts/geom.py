#!/usr/bin/env python3
"""Exact construction formulas for geometric logos: lines, circles, ellipses and golden ratio.

Every function states the formula it uses, so a construction can be explained and checked.
Coordinates are SVG-style (y grows downward). Points and vectors are (x, y) tuples.

Use from Python (scripts/ on sys.path):
    import geom
    c, t1, t2 = geom.fillet_lines(p0, p1, p2, 13)          # corner circle between two edges
    geom.fillet_line_circle(p, d, centre, 171.5, 13, side=1)  # corner where an edge meets an arc

Command line:
    python3 geom.py selftest                     check every formula numerically
    python3 geom.py fib 66                       nearest Fibonacci value and a+b sums
    python3 geom.py ratio 212 343                nearest named ratio (1, phi, sqrt2, ...)
    python3 geom.py golden 343                   golden cuts and the phi series of a length
    python3 geom.py fit-circle 0,55 55,0 39,39   least-squares circle through read-off points
    python3 geom.py oval 144 89                  four-centre oval (circle arcs only) for an ellipse
"""
import math
import sys

PHI = (1 + 5 ** 0.5) / 2
FIB = [1, 2, 3, 5, 8, 13, 21, 34, 55, 89, 144, 233, 377, 610, 987]
RATIOS = [("1 : 1", 1.0), ("1 : phi", PHI), ("1 : sqrt2", 2 ** 0.5), ("1 : sqrt3", 3 ** 0.5),
          ("1 : 2", 2.0), ("1 : sqrt5", 5 ** 0.5), ("3 : 4", 4 / 3), ("2 : 3", 1.5),
          ("9 : 16", 16 / 9), ("1 : phi^2", PHI ** 2)]
GOLDEN_ANGLES = [(0.0, "horizontal"), (90.0, "vertical"), (math.degrees(math.atan(1 / PHI)), "arctan(1/phi)"),
                 (math.degrees(math.atan(PHI)), "arctan(phi)"), (math.degrees(math.atan(1 / PHI ** 2)), "arctan(1/phi^2)"),
                 (36.0, "pentagon 36"), (72.0, "pentagon 72"),
                 (45.0, "45"), (30.0, "30"), (60.0, "60")]
GOLDEN_SWEEP = 360 / PHI ** 2          # 137.5 deg, the golden angle of phyllotaxis


# ---------------------------------------------------------------- numbers and ratios
def snap_fib(v):
    """Nearest Fibonacci number."""
    return min(FIB, key=lambda f: abs(f - v))


def is_even(v, tol=0.05):
    """True for an even whole number, the only kind of size a logo here should have."""
    return abs(v - 2 * round(v / 2)) <= tol


def on_grid(v, tol=0.05):
    """True for a Fibonacci number, its double, or 4 x (the diameter of a doubled radius)."""
    return any(abs(v - k * f) <= tol for k in (1, 2, 4) for f in FIB)


def grid_name(v, tol=0.6):
    """'55 (Fibonacci)', '42 (2 x 21)', '47 (13 + 34)' or '66 (off grid)'."""
    for f in FIB:
        if abs(v - f) < tol:
            return f"{_n(v)} (Fibonacci)"
    for f in FIB:
        if abs(v - 2 * f) < tol:
            return f"{_n(v)} (2 x {f})"
    for f in FIB:
        if abs(v - 4 * f) < tol:
            return f"{_n(v)} (4 x {f})"
    for a in FIB:
        for b in FIB:
            if a <= b and abs(v - a - b) < tol:
                return f"{_n(v)} ({a} + {b})"
    return f"{_n(v)} (off grid)"


def nearest_ratio(w, h):
    """(name, value, error %) of the named ratio closest to long/short."""
    r = max(w, h) / min(w, h)
    name, value = min(RATIOS, key=lambda nv: abs(nv[1] - r))
    return name, r, (r - value) / value * 100


def golden_cuts(length):
    """length/phi and length/phi^2: the two parts of a golden section (they sum to length)."""
    return length / PHI, length / PHI ** 2


def phi_series(r, n=5):
    """r, r/phi, r/phi^2, ... : concentric ring radii."""
    return [r / PHI ** k for k in range(n)]


def angle_name(deg, tol=0.35):
    """Name an edge direction, folded to 0..90 so that mirrored slopes count as the same angle."""
    a = deg % 180
    a = min(a, 180 - a)
    for value, name in GOLDEN_ANGLES:
        if abs(a - value) < tol:
            return a, name
    return a, None


# ---------------------------------------------------------------- vectors
def add(a, b): return (a[0] + b[0], a[1] + b[1])
def sub(a, b): return (a[0] - b[0], a[1] - b[1])
def mul(a, k): return (a[0] * k, a[1] * k)
def dot(a, b): return a[0] * b[0] + a[1] * b[1]
def cross(a, b): return a[0] * b[1] - a[1] * b[0]
def norm(a): return math.hypot(a[0], a[1])
def dist(a, b): return math.hypot(a[0] - b[0], a[1] - b[1])
def perp(a): return (-a[1], a[0])


def unit(a):
    n = norm(a)
    return (a[0] / n, a[1] / n)


def direction(deg):
    """Unit vector at deg, measured from +x toward +y (downward on screen)."""
    r = math.radians(deg)
    return (math.cos(r), math.sin(r))


def rotate(p, deg, about=(0.0, 0.0)):
    r = math.radians(deg)
    x, y = p[0] - about[0], p[1] - about[1]
    return (about[0] + x * math.cos(r) - y * math.sin(r), about[1] + x * math.sin(r) + y * math.cos(r))


# ---------------------------------------------------------------- lines (point p, direction d)
def intersect_lines(p1, d1, p2, d2):
    """p1 + t d1 = p2 + s d2  ->  t = cross(p2 - p1, d2) / cross(d1, d2). None when parallel."""
    den = cross(d1, d2)
    if abs(den) < 1e-12:
        return None
    t = cross(sub(p2, p1), d2) / den
    return add(p1, mul(d1, t))


def offset_line(p, d, distance):
    """Parallel line at a perpendicular distance; positive goes to the left normal (-dy, dx)."""
    return add(p, mul(perp(unit(d)), distance)), d


def project(q, p, d):
    """Foot of the perpendicular from q onto the line."""
    u = unit(d)
    return add(p, mul(u, dot(sub(q, p), u)))


def point_line_distance(q, p, d):
    """Signed: cross(d, q - p) / |d| (positive on the left normal side)."""
    return cross(unit(d), sub(q, p))


def vertical_offset(gap, slope):
    """Vertical shift that makes two lines of this slope a perpendicular gap apart: g * sqrt(1 + m^2)."""
    return gap * math.hypot(1, slope)


# ---------------------------------------------------------------- circles
def circle_line(c, r, p, d):
    """Points where the line meets the circle: solve |p + t u - c|^2 = r^2 (u unit)."""
    u = unit(d)
    f = sub(p, c)
    b = dot(f, u)
    disc = b * b - (dot(f, f) - r * r)
    if disc < -1e-9:
        return []
    if abs(disc) <= 1e-9:
        return [add(p, mul(u, -b))]
    s = math.sqrt(disc)
    return [add(p, mul(u, -b - s)), add(p, mul(u, -b + s))]


def circle_circle(c1, r1, c2, r2):
    """Intersections: a = (r1^2 - r2^2 + d^2) / 2d along the centre line, h = sqrt(r1^2 - a^2) across."""
    d = dist(c1, c2)
    if d < 1e-12 or d > r1 + r2 + 1e-9 or d < abs(r1 - r2) - 1e-9:
        return []
    a = (r1 * r1 - r2 * r2 + d * d) / (2 * d)
    h = math.sqrt(max(0.0, r1 * r1 - a * a))
    u = unit(sub(c2, c1))
    m = add(c1, mul(u, a))
    if h < 1e-9:
        return [m]
    return [add(m, mul(perp(u), h)), add(m, mul(perp(u), -h))]


def tangency(c1, r1, c2, r2, tol=0.05):
    """'external' when d = r1 + r2, 'internal' when d = |r1 - r2|, else None."""
    d = dist(c1, c2)
    if abs(d - (r1 + r2)) <= tol:
        return "external"
    if d > 1e-9 and abs(d - abs(r1 - r2)) <= tol:
        return "internal"
    return None


def circle_3_points(a, b, c):
    """Circumcircle: the centre is where the perpendicular bisectors of ab and bc meet."""
    m1, m2 = mul(add(a, b), 0.5), mul(add(b, c), 0.5)
    o = intersect_lines(m1, perp(sub(b, a)), m2, perp(sub(c, b)))
    if o is None:
        raise ValueError("points are collinear")
    return o, dist(o, a)


def fit_circle(points):
    """Least-squares circle (Kasa): x^2 + y^2 + D x + E y + F = 0, centre (-D/2, -E/2), r = sqrt(cx^2 + cy^2 - F)."""
    if len(points) < 3:
        raise ValueError("need at least 3 points")
    s = [[0.0] * 3 for _ in range(3)]
    v = [0.0] * 3
    for x, y in points:
        row, z = (x, y, 1.0), -(x * x + y * y)
        for i in range(3):
            v[i] += row[i] * z
            for j in range(3):
                s[i][j] += row[i] * row[j]
    d_, e_, f_ = _solve3(s, v)
    c = (-d_ / 2, -e_ / 2)
    r = math.sqrt(max(0.0, c[0] ** 2 + c[1] ** 2 - f_))
    worst = max(abs(dist(p, c) - r) for p in points)
    return c, r, worst


def tangents_from_point(q, c, r):
    """Touch points of the two tangents from q: angle at the centre = acos(r / |qc|)."""
    d = dist(q, c)
    if d <= r:
        return []
    base = math.atan2(q[1] - c[1], q[0] - c[0])
    a = math.acos(r / d)
    return [(c[0] + r * math.cos(base + s * a), c[1] + r * math.sin(base + s * a)) for s in (1, -1)]


def common_tangents(c1, r1, c2, r2):
    """Tangent lines touching both circles, as (touch1, touch2) pairs.

    For each sign s (external s=+1, internal s=-1) the unit normal n satisfies
    n . (c2 - c1) = r1 - s r2, so n = ((r1 - s r2) / d) u  +/-  sqrt(1 - ((r1 - s r2) / d)^2) perp(u).
    """
    d = dist(c1, c2)
    if d < 1e-12:
        return []
    u = unit(sub(c2, c1))
    out = []
    for s in (1, -1):
        k = (r1 - s * r2) / d
        if abs(k) > 1:
            continue
        h = math.sqrt(max(0.0, 1 - k * k))
        for sign in (1, -1):
            n = add(mul(u, k), mul(perp(u), sign * h))
            out.append((add(c1, mul(n, r1)), add(c2, mul(n, s * r2))))
    return out


def fillet_lines(p0, p1, p2, r):
    """Corner circle at p1 between edges p1->p0 and p1->p2.

    theta = angle between the edges, centre at r / sin(theta/2) along the bisector,
    tangent points at r / tan(theta/2) from p1. Returns (centre, touch on p1p0, touch on p1p2).
    """
    a, b = unit(sub(p0, p1)), unit(sub(p2, p1))
    th = math.acos(max(-1.0, min(1.0, dot(a, b))))
    bis = unit(add(a, b))
    c = add(p1, mul(bis, r / math.sin(th / 2)))
    t = r / math.tan(th / 2)
    return c, add(p1, mul(a, t)), add(p1, mul(b, t))


def fillet_line_circle(p, d, c, big_r, r, side=1, inside=True):
    """Circle of radius r touching the line and the circle (c, big_r).

    Its centre lies on the line shifted r toward `side` (+1 = left normal) and on the circle
    of radius big_r - r (touching from inside) or big_r + r (from outside).
    Returns [(centre, touch on line, touch on circle), ...].
    """
    q, _ = offset_line(p, d, side * r)
    out = []
    for o in circle_line(c, big_r - r if inside else big_r + r, q, d):
        foot = project(o, p, d)
        k = big_r / (big_r - r) if inside else big_r / (big_r + r)
        out.append((o, foot, add(c, mul(sub(o, c), k))))
    return out


def fillet_circles(c1, r1, c2, r2, r, inside1=False, inside2=False):
    """Circle of radius r touching two circles: centre at r1 -/+ r from c1 and r2 -/+ r from c2."""
    out = []
    for o in circle_circle(c1, r1 - r if inside1 else r1 + r, c2, r2 - r if inside2 else r2 + r):
        t1 = add(c1, mul(unit(sub(o, c1)), r1))
        t2 = add(c2, mul(unit(sub(o, c2)), r2))
        out.append((o, t1, t2))
    return out


# ---------------------------------------------------------------- ellipses
def ellipse_point(c, rx, ry, rot, t):
    """c + R(rot) (rx cos t, ry sin t)."""
    x, y = rx * math.cos(t), ry * math.sin(t)
    a = math.radians(rot)
    return (c[0] + x * math.cos(a) - y * math.sin(a), c[1] + x * math.sin(a) + y * math.cos(a))


def ellipse_tangent(c, rx, ry, rot, t):
    """Direction of the tangent at parameter t: R(rot) (-rx sin t, ry cos t)."""
    x, y = -rx * math.sin(t), ry * math.cos(t)
    a = math.radians(rot)
    return unit((x * math.cos(a) - y * math.sin(a), x * math.sin(a) + y * math.cos(a)))


def ellipse_param(c, rx, ry, rot, q):
    """Parameter t of the point q (taken on the ray from the centre): atan2(y'/ry, x'/rx)."""
    x, y = rotate(sub(q, c), -rot)
    return math.atan2(y / ry, x / rx)


def ellipse_line(c, rx, ry, rot, p, d):
    """Line-ellipse points: map to the frame where the ellipse is the unit circle, solve, map back."""
    lp = rotate(sub(p, c), -rot)
    ld = rotate(d, -rot)
    lp, ld = (lp[0] / rx, lp[1] / ry), (ld[0] / rx, ld[1] / ry)
    out = []
    for q in circle_line((0.0, 0.0), 1.0, lp, ld):
        out.append(add(c, rotate((q[0] * rx, q[1] * ry), rot)))
    return out


def golden_ellipse(width):
    """Semi-axes of an ellipse whose axes are in golden ratio: rx = w/2, ry = rx/phi."""
    return width / 2, width / 2 / PHI


def ellipse_ring_thickness(rx, ry, t, samples=720):
    """Wall thickness of the ring between ellipses (rx, ry) and (rx - t, ry - t): (min, max).

    An offset of an ellipse is not an ellipse, so this ring is never exactly even.
    """
    inner = [(math.cos(k * 2 * math.pi / samples) * (rx - t), math.sin(k * 2 * math.pi / samples) * (ry - t))
             for k in range(samples)]
    walls = []
    for k in range(0, samples, 4):
        a = k * 2 * math.pi / samples
        p = (rx * math.cos(a), ry * math.sin(a))
        walls.append(min(dist(p, q) for q in inner))
    return min(walls), max(walls)


def four_centre_oval(a, b):
    """Draftsman's oval made of circle arcs only, for semi-axes a >= b.

    E is the point on AB (A = (a, 0), B = (0, -b)) at distance a - b from B; the perpendicular
    bisector of AE meets the axes at the two centres. Returns (small r, small centre x,
    large r, large centre y) for the oval centred at the origin; arcs meet tangentially.
    """
    if a < b:
        raise ValueError("a must be >= b")
    A, B = (a, 0.0), (0.0, -b)
    L = dist(A, B)
    E = add(B, mul(sub(A, B), (a - b) / L))
    m, n = mul(add(A, E), 0.5), perp(sub(A, B))
    c1 = intersect_lines(m, n, (0.0, 0.0), (1.0, 0.0))
    c2 = intersect_lines(m, n, (0.0, 0.0), (0.0, 1.0))
    return a - c1[0], c1[0], b + c2[1], c2[1]


# ---------------------------------------------------------------- golden figures
def golden_rectangle(short):
    return short, short * PHI


def pentagon(c, r, rot=-90):
    """Vertices of a regular pentagon (point up by default); diagonal / side = phi."""
    return [add(c, mul(direction(rot + 72 * k), r)) for k in range(5)]


def golden_triangle(base):
    """Apex 36 deg, legs = base * phi: returns (left, right, apex) with the base on y = 0."""
    leg = base * PHI
    h = math.sqrt(leg * leg - (base / 2) ** 2)
    return (0.0, 0.0), (base, 0.0), (base / 2, -h)


# ---------------------------------------------------------------- helpers
def _n(v):
    return f"{v:.2f}".rstrip("0").rstrip(".")


def _solve3(a, b):
    m = [row[:] + [b[i]] for i, row in enumerate(a)]
    for col in range(3):
        piv = max(range(col, 3), key=lambda r: abs(m[r][col]))
        m[col], m[piv] = m[piv], m[col]
        if abs(m[col][col]) < 1e-12:
            raise ValueError("points do not define a circle")
        for r in range(3):
            if r != col:
                f = m[r][col] / m[col][col]
                m[r] = [x - f * y for x, y in zip(m[r], m[col])]
    return [m[i][3] / m[i][i] for i in range(3)]


def selftest():
    import random
    rnd = random.Random(7)
    checks = 0

    def ok(cond, what):
        nonlocal checks
        if not cond:
            raise AssertionError(what)
        checks += 1

    for _ in range(200):
        c = (rnd.uniform(-50, 50), rnd.uniform(-50, 50))
        r = rnd.uniform(5, 80)
        p = (rnd.uniform(-90, 90), rnd.uniform(-90, 90))
        d = direction(rnd.uniform(0, 360))
        for q in circle_line(c, r, p, d):
            ok(abs(dist(q, c) - r) < 1e-7 and abs(point_line_distance(q, p, d)) < 1e-7, "circle_line")
        c2, r2 = (rnd.uniform(-50, 50), rnd.uniform(-50, 50)), rnd.uniform(5, 80)
        for q in circle_circle(c, r, c2, r2):
            ok(abs(dist(q, c) - r) < 1e-7 and abs(dist(q, c2) - r2) < 1e-7, "circle_circle")
        for t1, t2 in common_tangents(c, r, c2, r2):
            dd = sub(t2, t1)
            if norm(dd) > 1e-6:
                ok(abs(abs(point_line_distance(c, t1, dd)) - r) < 1e-6 and
                   abs(abs(point_line_distance(c2, t1, dd)) - r2) < 1e-6, "common_tangents")
        for t in tangents_from_point(p, c, r):
            ok(abs(dot(sub(t, c), sub(t, p))) < 1e-6, "tangents_from_point")
        for o, t1, t2 in fillet_circles(c, r, c2, r2, 8):
            ok(tangency(o, 8, c, r, 1e-6) == "external" and tangency(o, 8, c2, r2, 1e-6) == "external",
               "fillet_circles")
        for o, foot, touch in fillet_line_circle(p, d, c, r + 20, 8, side=1, inside=True):
            ok(abs(point_line_distance(o, p, d) - 8) < 1e-6, "fillet_line_circle line")
            ok(tangency(o, 8, c, r + 20, 1e-6) == "internal" and abs(dist(touch, c) - r - 20) < 1e-6,
               "fillet_line_circle circle")
        a, b, cc = p, add(p, mul(direction(rnd.uniform(0, 360)), rnd.uniform(10, 60))), c
        if abs(cross(sub(b, a), sub(cc, a))) > 1:
            o, rr = circle_3_points(a, b, cc)
            ok(all(abs(dist(o, q) - rr) < 1e-6 for q in (a, b, cc)), "circle_3_points")
        rx, ry, rot = rnd.uniform(20, 90), rnd.uniform(10, 60), rnd.uniform(0, 180)
        for q in ellipse_line(c, rx, ry, rot, p, d):
            x, y = rotate(sub(q, c), -rot)
            ok(abs((x / rx) ** 2 + (y / ry) ** 2 - 1) < 1e-7, "ellipse_line")
        t = rnd.uniform(-math.pi, math.pi)
        ok(abs(ellipse_param(c, rx, ry, rot, ellipse_point(c, rx, ry, rot, t)) - t) < 1e-7, "ellipse_param")
    p0, p1, p2 = (0.0, 100.0), (0.0, 0.0), (100.0, 40.0)
    o, t1, t2 = fillet_lines(p0, p1, p2, 13)
    ok(abs(abs(point_line_distance(o, p1, sub(p0, p1))) - 13) < 1e-9 and
       abs(abs(point_line_distance(o, p1, sub(p2, p1))) - 13) < 1e-9, "fillet_lines")
    pts = [(55 * math.cos(a) + 3, 55 * math.sin(a) - 7) for a in (0.1, 0.9, 2.0, 2.8, 4.4)]
    (cx, cy), r, worst = fit_circle(pts)
    ok(abs(cx - 3) < 1e-6 and abs(cy + 7) < 1e-6 and abs(r - 55) < 1e-6 and worst < 1e-6, "fit_circle")
    for a_, b_ in ((144, 89), (100, 60), (55, 34)):
        rs, xs, rl, yl = four_centre_oval(a_, b_)
        ok(abs(dist((xs, 0), (0, yl)) - (rl - rs)) < 1e-6, "four_centre_oval tangent")
        ok(abs(xs + rs - a_) < 1e-9 and abs(rl - yl - b_) < 1e-9, "four_centre_oval axes")
    ok(abs(sum(golden_cuts(343)) - 343) < 1e-9, "golden_cuts")
    pent = pentagon((0, 0), 50)
    ok(abs(dist(pent[0], pent[2]) / dist(pent[0], pent[1]) - PHI) < 1e-9, "pentagon")
    l, rr_, ap = golden_triangle(34)
    ok(abs(dist(l, ap) / dist(l, rr_) - PHI) < 1e-9, "golden_triangle")
    ok(abs(vertical_offset(34, 1 / PHI) - 34 * math.hypot(1, 1 / PHI)) < 1e-12, "vertical_offset")
    ok(angle_name(148.28)[1] == "arctan(1/phi)", "angle_name mirror")
    lo, hi = ellipse_ring_thickness(144, 89, 13)
    ok(lo <= 13 + 1e-6 and hi >= lo, "ellipse_ring_thickness")
    print(f"selftest: all {checks} checks passed")


def main(argv):
    if not argv or argv[0] in ("-h", "--help"):
        print(__doc__)
        return
    cmd, args = argv[0], argv[1:]
    if cmd == "selftest":
        selftest()
    elif cmd == "fib":
        for a in args:
            print(grid_name(float(a)), "| nearest even token:", 2 * snap_fib(float(a) / 2))
    elif cmd == "ratio":
        name, r, err = nearest_ratio(float(args[0]), float(args[1]))
        print(f"1 : {r:.4f} -> nearest {name} ({err:+.2f}%)")
    elif cmd == "golden":
        length = float(args[0])
        big, small = golden_cuts(length)
        print(f"golden cut of {_n(length)}: {_n(big)} + {_n(small)}")
        print("phi series:", ", ".join(_n(v) for v in phi_series(length, 6)))
    elif cmd == "fit-circle":
        pts = [tuple(map(float, a.split(","))) for a in args]
        (cx, cy), r, worst = fit_circle(pts)
        print(f"centre ({_n(cx)}, {_n(cy)}), r {grid_name(r)}, worst point off by {_n(worst)}")
        print(f"nearest Fibonacci radius: {snap_fib(r)}")
    elif cmd == "oval":
        rs, xs, rl, yl = four_centre_oval(float(args[0]), float(args[1]))
        print(f"small arcs r {_n(rs)} at x = +/-{_n(xs)}; large arcs r {_n(rl)} at y = +/-{_n(yl)}")
    else:
        raise SystemExit(f"unknown command {cmd}; see --help")


if __name__ == "__main__":
    main(sys.argv[1:])
