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
    python3 geom.py oval 288 178 110             the same with the small radius chosen by you
"""
import bisect
import math
import sys

PHI = (1 + 5 ** 0.5) / 2
FIB = [1, 2, 3, 5, 8, 13, 21, 34, 55, 89, 144, 233, 377, 610, 987]
RATIOS = [("1 : 1", 1.0), ("1 : phi", PHI), ("1 : sqrt2", 2 ** 0.5), ("1 : sqrt3", 3 ** 0.5),
          ("1 : 2", 2.0), ("1 : sqrt5", 5 ** 0.5), ("3 : 4", 4 / 3), ("2 : 3", 1.5),
          ("9 : 16", 16 / 9), ("1 : phi^2", PHI ** 2)]
GOLDEN_ANGLES = [(0.0, "horizontal"), (90.0, "vertical"), (math.degrees(math.atan(1 / PHI)), "arctan(1/phi)"),
                 (math.degrees(math.atan(PHI)), "arctan(phi)"), (math.degrees(math.atan(1 / PHI ** 2)), "arctan(1/phi^2)"),
                 (math.degrees(math.acos(1 / PHI)), "arccos(1/phi)"), (math.degrees(math.asin(1 / PHI)), "arcsin(1/phi)"),
                 (math.degrees(math.atan(PHI ** 2)), "arctan(phi^2)"),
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


# The size system, in even numbers. One chain (each step x phi), plus the two sizes a chain
# token brings with it: its diameter and, when even, its half (the full round end of a stroke).
CHAIN = [2 * f for f in FIB if f > 1]                                  # 4 6 10 16 26 42 68 110 178 288 466 ...
SIZES = sorted({v for c in CHAIN for v in (c, 2 * c, c // 2) if v >= 4 and v % 2 == 0 and (v != c // 2 or c % 4 == 0)})
ROUND_WIDTHS = [v for v in SIZES if v % 4 == 0 and v // 2 in SIZES]     # stroke widths whose round end is a size too


def on_grid(v, tol=0.05):
    """True for a Fibonacci number, its double, or 4 x (the diameter of a doubled radius).

    Odd values pass here; is_even is the separate test that rejects them.
    """
    return any(abs(v - k * f) <= tol for k in (1, 2, 4) for f in FIB)


def nearest_size(v, sizes=None):
    """The size of the system closest to v (in percent of v that is also the closest in units)."""
    sizes = sizes or SIZES                     # always sorted
    i = bisect.bisect_left(sizes, v)
    return min(sizes[max(0, i - 1):i + 1], key=lambda s: abs(s - v))


def sum_of_two(v, tol=0.05):
    """(a, b) when v is a sum of two chain tokens from 10 up, allowed for overall lengths only; else None."""
    for a in CHAIN:
        for b in CHAIN:
            if a >= b >= 10 and abs(v - a - b) <= tol:
                return a, b
    return None


def chance_on_grid(rel_tol, lo=10.0, hi=400.0, samples=4000):
    """Share of random sizes that lie within rel_tol of a size of the system. Snapping proves
    nothing about the original unless far more of its sizes fit than this."""
    hits = 0
    for k in range(samples):
        v = lo * (hi / lo) ** ((k + 0.5) / samples)
        hits += abs(nearest_size(v) - v) <= rel_tol * v
    return hits / samples


def grid_name(v, tol=0.1):
    """'55 (Fibonacci)', '42 (2 x 21)', '126 (110 + 16)' (two chain tokens) or '66 (off grid)'."""
    for k in (1, 2, 4):
        for f in FIB:
            if abs(v - k * f) <= tol:
                return f"{_n(v)} (Fibonacci)" if k == 1 else f"{_n(v)} ({k} x {f})"
    pair = sum_of_two(v, tol)
    return f"{_n(v)} ({pair[0]} + {pair[1]})" if pair else f"{_n(v)} (off grid)"


def nearest_ratio(w, h):
    """(name, value, error %) of the named ratio closest to long/short."""
    r = max(w, h) / min(w, h)
    name, value = min(RATIOS, key=lambda nv: abs(math.log(nv[1] / r)))      # relative distance: ratios multiply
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
    value, name = min(GOLDEN_ANGLES, key=lambda vn: abs(vn[0] - a))
    return a, name if abs(a - value) < tol else None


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
    """Best circle through read-off points: (centre, r, worst leftover distance)."""
    return fit_circle_info(points)[:3]


def fit_circle_info(points):
    """(centre, r, worst leftover, standard error of r or None, arc covered in degrees).

    Start: Kasa's algebraic fit, x^2 + y^2 + D x + E y + F = 0 by least squares. On its own it
    pulls the radius inward on short arcs (110 reads as 103 on a 40 degree arc). So the result is
    refined by Gauss-Newton on the real distances e_i = |p_i - c| - r, whose sum of squares is the
    true least-squares circle. The standard error comes from s^2 (J^T J)^-1 and needs 4+ points.
    """
    n = len(points)
    if n < 3:
        raise ValueError("need at least 3 points")
    mx, my = sum(p[0] for p in points) / n, sum(p[1] for p in points) / n
    size = max(math.hypot(x - mx, y - my) for x, y in points)
    if size < 1e-12:
        raise ValueError("points do not define a circle")
    q = [((x - mx) / size, (y - my) / size) for x, y in points]      # centred and scaled: well conditioned
    a, v = [[0.0] * 3 for _ in range(3)], [0.0] * 3
    for x, y in q:
        row, z = (x, y, 1.0), -(x * x + y * y)
        for i in range(3):
            v[i] += row[i] * z
            for j in range(3):
                a[i][j] += row[i] * row[j]
    d_, e_, f_ = _solve3(a, v)
    cx, cy = -d_ / 2, -e_ / 2
    r = math.sqrt(max(0.0, cx * cx + cy * cy - f_))
    cost = lambda c0, c1, rr: sum((math.hypot(x - c0, y - c1) - rr) ** 2 for x, y in q)
    now, jtj = cost(cx, cy, r), None
    for _ in range(60):
        jtj, g = [[0.0] * 3 for _ in range(3)], [0.0] * 3
        for x, y in q:
            d = math.hypot(x - cx, y - cy)
            if d < 1e-12:
                continue
            row, err = ((cx - x) / d, (cy - y) / d, -1.0), d - r
            for i in range(3):
                g[i] -= row[i] * err
                for j in range(3):
                    jtj[i][j] += row[i] * row[j]
        try:
            step = _solve3(jtj, g)
        except ValueError:
            break
        t = 1.0
        while t > 1e-6 and cost(cx + t * step[0], cy + t * step[1], r + t * step[2]) > now:
            t /= 2                                      # never accept a worse circle
        if t <= 1e-6:
            break
        cx, cy, r = cx + t * step[0], cy + t * step[1], r + t * step[2]
        now = cost(cx, cy, r)
        if max(map(abs, step)) < 1e-12:
            break
    error = None
    if n > 3 and jtj:
        try:
            error = math.sqrt(max(0.0, now / (n - 3) * _solve3(jtj, [0.0, 0.0, 1.0])[2])) * size
        except ValueError:
            pass
    c = (mx + cx * size, my + cy * size)
    r *= size
    angles = sorted(math.atan2(y - c[1], x - c[0]) for x, y in points)
    gaps = [b - a_ for a_, b in zip(angles, angles[1:])] + [angles[0] + 2 * math.pi - angles[-1]]
    return c, r, max(abs(dist(p, c) - r) for p in points), error, 360 - math.degrees(max(gaps))


def tangents_from_point(q, c, r):
    """Touch points of the two tangents from q: angle at the centre = acos(r / |qc|)."""
    d = dist(q, c)
    if d < r - 1e-9:
        return []
    if d <= r + 1e-9:
        return [q]                       # q is on the circle: it is the touch point itself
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
    if dist(p0, p1) < 1e-9 or dist(p1, p2) < 1e-9:
        raise ValueError("a corner needs three different points")
    a, b = unit(sub(p0, p1)), unit(sub(p2, p1))
    th = math.acos(max(-1.0, min(1.0, dot(a, b))))
    if th < 1e-6 or math.pi - th < 1e-6:
        raise ValueError("no corner to round: the two sides are on one line")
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
    if inside and abs(big_r - r) < 1e-9:
        return []                        # the same circle, not a corner
    q, _ = offset_line(p, d, side * r)
    out = []
    for o in circle_line(c, big_r - r if inside else big_r + r, q, d):
        foot = project(o, p, d)
        k = big_r / (big_r - r) if inside else big_r / (big_r + r)
        out.append((o, foot, add(c, mul(sub(o, c), k))))
    return out


def fillet_circles(c1, r1, c2, r2, r, inside1=False, inside2=False):
    """Circle of radius r touching two circles: centre at r1 + r (outside) or |r1 - r| (inside) from c1,
    likewise from c2. When r is the larger one, it touches a circle from around it: the touch
    point is then on the far side, c - R (o - c)/|o - c|."""
    d1, d2 = (abs(r1 - r) if inside1 else r1 + r), (abs(r2 - r) if inside2 else r2 + r)
    if d1 < 1e-9 or d2 < 1e-9:
        return []
    out = []
    for o in circle_circle(c1, d1, c2, d2):
        far1, far2 = inside1 and r > r1, inside2 and r > r2
        t1 = add(c1, mul(unit(sub(o, c1)), -r1 if far1 else r1))
        t2 = add(c2, mul(unit(sub(o, c2)), -r2 if far2 else r2))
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

    The wall is exactly t at the ends of both axes and thinner everywhere between them: the inner
    ellipse reaches past the true offset, because |(rx c, ry s)| - |(t c, t s)| <= |((rx-t) c, (ry-t) s)|
    (triangle inequality on the support functions). Only a circle ring is even.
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


def oval_from_radius(a, b, r):
    """Four-centre oval with semi-axes a > b and a chosen small radius r < b.

    The arcs join smoothly when (a - r)^2 + (R - b)^2 = (R - r)^2, so the large radius is not
    free: R = (a^2 + b^2 - 2 a r) / (2 (b - r)). Three of the four sizes can be tokens, never
    all four by choice. Same return value as four_centre_oval.
    """
    if not 0 < r < b <= a:
        raise ValueError("need 0 < r < b <= a")
    big = (a * a + b * b - 2 * a * r) / (2 * (b - r))
    return r, a - r, big, big - b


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
    for a_, b_, r_ in ((288, 178, 110), (144, 89, 55), (110, 68, 42)):
        rs, xs, rl, yl = oval_from_radius(a_, b_, r_)
        ok(abs(dist((xs, 0), (0, yl)) - (rl - rs)) < 1e-9 and abs(xs + rs - a_) < 1e-9 and abs(rl - yl - b_) < 1e-9,
           "oval_from_radius")
        base = four_centre_oval(a_, b_)
        ok(all(abs(u - v) < 1e-6 for u, v in zip(base, oval_from_radius(a_, b_, base[0]))), "both ovals agree")
    noise = random.Random(4)
    for arc in (40, 90, 360):                # short arcs: the radius must not be pulled inward
        got = []
        for _ in range(200):
            got.append(fit_circle([(500 + 110 * math.cos(math.radians(arc * i / 9)) + noise.gauss(0, 0.8),
                                    400 + 110 * math.sin(math.radians(arc * i / 9)) + noise.gauss(0, 0.8))
                                   for i in range(9)])[1])
        ok(abs(sorted(got)[100] - 110) < 3, f"fit_circle on a {arc} degree arc: {sorted(got)[100]:.1f}")
    for bad in ([(0, 0), (1, 1), (2, 2)], [(0, 0), (0.1, 0.3), (0.2, 0.6), (0.3, 0.9)], [(5, 5)] * 3):
        try:
            c_, r_ = fit_circle(bad)[:2]
            ok(r_ > 1e6, "collinear points must not give a normal circle")
        except ValueError:
            ok(True, "")
    for _ in range(100):                     # touching from inside, also when the new circle is the larger one
        c1_, c2_ = (0.0, 0.0), (rnd.uniform(20, 60), 0.0)
        for r_ in (20, 90):
            for o, t1, t2 in fillet_circles(c1_, 50, c2_, 40, r_, inside1=True, inside2=True):
                ok(abs(dist(o, t1) - r_) < 1e-6 and abs(dist(o, t2) - r_) < 1e-6 and abs(dist(c1_, t1) - 50) < 1e-6
                   and abs(dist(c2_, t2) - 40) < 1e-6, "fillet_circles inside")
    for deg in (20, 51.83, 70):              # measured on real lines, not by repeating the formula
        d_ = direction(deg)
        ok(abs(abs(point_line_distance((0.0, vertical_offset(68, math.tan(math.radians(deg)))), (0.0, 0.0), d_)) - 68) < 1e-9,
           "vertical_offset")
        ok(abs(abs(point_line_distance(offset_line((3.0, 4.0), d_, 42)[0], (3.0, 4.0), d_)) - 42) < 1e-9, "offset_line")
    for t in (0.3, 1.2, 2.9):
        e1, e2 = ellipse_point((5, 6), 80, 30, 25, t - 1e-6), ellipse_point((5, 6), 80, 30, 25, t + 1e-6)
        ok(abs(cross(unit(sub(e2, e1)), ellipse_tangent((5, 6), 80, 30, 25, t))) < 1e-5, "ellipse_tangent")
    ok(all(is_even(v) and on_grid(v) for v in SIZES), "every size is even and on the grid")
    ok({10, 16, 26, 42, 68, 110, 178, 288} <= set(CHAIN) and all(abs(b / a - PHI) < 0.02 for a, b in zip(CHAIN[2:], CHAIN[3:])),
       "chain steps are phi")
    ok(set(ROUND_WIDTHS) >= {68, 84, 136} and 110 not in ROUND_WIDTHS, "round widths")
    ok(grid_name(126) == "126 (110 + 16)" and grid_name(76) == "76 (off grid)" and grid_name(67.5) == "67.5 (off grid)",
       "grid_name")
    ok(angle_name(51.827)[1] == "arccos(1/phi)", "angle_name knows the recommended angle")
    ok(abs(sum(golden_cuts(343)) - 343) < 1e-9, "golden_cuts")
    pent = pentagon((0, 0), 50)
    ok(abs(dist(pent[0], pent[2]) / dist(pent[0], pent[1]) - PHI) < 1e-9, "pentagon")
    l, rr_, ap = golden_triangle(34)
    ok(abs(dist(l, ap) / dist(l, rr_) - PHI) < 1e-9, "golden_triangle")
    ok(abs(vertical_offset(34, 1 / PHI) - 34 * math.hypot(1, 1 / PHI)) < 1e-12, "vertical_offset")
    ok(angle_name(148.28)[1] == "arctan(1/phi)", "angle_name mirror")
    lo, hi = ellipse_ring_thickness(144, 89, 13)
    ok(abs(hi - 13) < 0.01 and 12.5 < lo < 12.7, f"ellipse_ring_thickness {lo} {hi}: t at the axes, thinner between")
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
            print(grid_name(float(a)), "| nearest size:", nearest_size(float(a)), "| nearest chain token:", nearest_size(float(a), CHAIN))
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
        (cx, cy), r, worst, error, arc = fit_circle_info(pts)
        print(f"centre ({_n(cx)}, {_n(cy)}), r {grid_name(r)}, worst point off by {_n(worst)}")
        size = nearest_size(r)
        print(f"nearest size: {size} ({(size - r) / r * 100:+.1f}%)")
        print(f"arc covered: {arc:.0f} degrees, radius uncertainty: "
              + (f"+/- {_n(2 * error)}" if error is not None else "unknown with 3 points, read at least 5"))
        if arc < 60 or (error is not None and 2 * error > 0.06 * r):
            print("WARNING: too little of the curve to trust this radius; read points further apart")
    elif cmd == "oval":
        rs, xs, rl, yl = (oval_from_radius if len(args) > 2 else four_centre_oval)(*map(float, args))
        print(f"small arcs r {_n(rs)} at x = +/-{_n(xs)}; large arcs r {_n(rl)} at y = +/-{_n(yl)}")
    else:
        raise SystemExit(f"unknown command {cmd}; see --help")


if __name__ == "__main__":
    main(sys.argv[1:])
