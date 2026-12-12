#!/usr/bin/env python3
"""Spacing between the elements of a logo: symbol, letters, dots.

Usage:
  python3 spacing.py spec.json                      measure and print the suggested moves
  python3 spacing.py spec.json --apply spaced.json  write a copy of the spec with the moves made
  options: --gap N (target optical gap), --symbol-gap N (target gap from symbol to first letter)

An element is what the eye reads as one thing: a symbol, a letter, an exclamation mark. Give the
shapes of one element the same "element": "name". Without it, shapes that touch, or that sit
above one another (a dot over a stem), are grouped automatically.

Optional spec block:
  "spacing": {"symbol": ["icon"],     # elements that are not letters (default: icon, symbol, mark)
              "band": [top, bottom],  # zone the optical gap is measured in (default: shared zone)
              "depth": 18,            # how far white counts into a letter (default: 15% of the zone)
              "gap": 24, "symbol_gap": 55, "min": 8}

Optical gap = distance between the two extreme edges in the zone + the average white that reaches
into each side (never deeper than "depth"). Two straight stems have optical gap = box gap; round
and open sides have more white, so they need a smaller box gap to look equally spaced.
"""
import argparse
import json
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import geom  # noqa: E402

PHI = geom.PHI
SYMBOL_NAMES = ("icon", "symbol", "mark")
LINES = 160          # scanlines through the zone


GRID = [2 * f for f in sorted(set(geom.FIB[:16]))]   # sizes stay even


def n1(v):
    return f"{v:.1f}".rstrip("0").rstrip(".")


# ---------------------------------------------------------------- elements
def _segments(poly):
    return [(poly[i - 1], poly[i]) for i in range(len(poly))]


def _point_segment(p, a, b):
    dx, dy = b[0] - a[0], b[1] - a[1]
    length2 = dx * dx + dy * dy
    t = 0.0 if length2 == 0 else max(0.0, min(1.0, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / length2))
    return math.hypot(p[0] - a[0] - dx * t, p[1] - a[1] - dy * t)


def _cross(p1, p2, q1, q2):
    d = (p2[0] - p1[0]) * (q2[1] - q1[1]) - (p2[1] - p1[1]) * (q2[0] - q1[0])
    if d == 0:
        return False
    t = ((q1[0] - p1[0]) * (q2[1] - q1[1]) - (q1[1] - p1[1]) * (q2[0] - q1[0])) / d
    u = ((q1[0] - p1[0]) * (p2[1] - p1[1]) - (q1[1] - p1[1]) * (p2[0] - p1[0])) / d
    return 0 <= t <= 1 and 0 <= u <= 1


def closest(a, b):
    """Shortest distance between two sets of closed outlines (0 when they cross or touch)."""
    ax0, ay0, ax1, ay1 = _box(a)
    bx0, by0, bx1, by1 = _box(b)
    if ax0 <= bx1 and bx0 <= ax1 and ay0 <= by1 and by0 <= ay1:
        other = [s for poly in b for s in _segments(poly)
                 if min(s[0][0], s[1][0]) <= ax1 and max(s[0][0], s[1][0]) >= ax0
                 and min(s[0][1], s[1][1]) <= ay1 and max(s[0][1], s[1][1]) >= ay0]
        for poly in a:
            for p1, p2 in _segments(poly):
                if any(_cross(p1, p2, q1, q2) for q1, q2 in other):
                    return 0.0
    best = math.inf
    for first, second in ((a, b), (b, a)):
        segs = [s for poly in second for s in _segments(poly)]
        for poly in first:
            for p in poly:
                for s0, s1 in segs:
                    if min(s0[0], s1[0]) - p[0] > best or p[0] - max(s0[0], s1[0]) > best:
                        continue
                    d = _point_segment(p, s0, s1)
                    if d < best:
                        best = d
    return best


def _box(polys):
    xs = [p[0] for poly in polys for p in poly]
    ys = [p[1] for poly in polys for p in poly]
    return min(xs), min(ys), max(xs), max(ys)


def _crosses(a, b):
    ax0, ay0, ax1, ay1 = _box(a)
    bx0, by0, bx1, by1 = _box(b)
    if ax1 < bx0 - 0.5 or bx1 < ax0 - 0.5 or ay1 < by0 - 0.5 or by1 < ay0 - 0.5:
        return False
    return closest(a, b) < 0.5


def _stacked(a, b):
    """One part above the other and close to it: a dot over its stem."""
    ax0, ay0, ax1, ay1 = _box(a)
    bx0, by0, bx1, by1 = _box(b)
    overlap = min(ax1, bx1) - max(ax0, bx0)
    if overlap < 0.5 * min(ax1 - ax0, bx1 - bx0):
        return False
    apart = max(by0 - ay1, ay0 - by1)
    return apart <= min(ay1 - ay0, by1 - by0)


def _name(ids):
    prefix = os.path.commonprefix(ids).rstrip("-_ .")
    return prefix or ids[0]


def elements(shapes, rendered):
    """[{name, ids, parts: [outline], outlines: [...]}] sorted from left to right."""
    ids = [s.get("id", f"shape{i}") for i, s in enumerate(shapes)]
    outlines = [[r["outline"]] + r["holes"] for r in rendered]
    parent = list(range(len(shapes)))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    def join(i, j):
        parent[find(i)] = find(j)

    named = {}
    for i, s in enumerate(shapes):
        if s.get("element"):
            if s["element"] in named:
                join(i, named[s["element"]])
            named.setdefault(s["element"], i)
    for i in range(len(shapes)):
        for j in range(i + 1, len(shapes)):
            if shapes[i].get("element") or shapes[j].get("element"):
                continue
            a, b = [rendered[i]["outline"]], [rendered[j]["outline"]]
            if _crosses(a, b) or _stacked(a, b):
                join(i, j)
    groups = {}
    for i in range(len(shapes)):
        groups.setdefault(find(i), []).append(i)
    out = []
    for members in groups.values():
        name = shapes[members[0]].get("element") or _name([ids[i] for i in members])
        polys = [p for i in members for p in outlines[i]]
        out.append(dict(name=name, members=members, polys=polys,
                        outer=[rendered[i]["outline"] for i in members], box=_box(polys)))
    out.sort(key=lambda e: (e["box"][0] + e["box"][2]))
    return out


# ---------------------------------------------------------------- measuring
def profile(element, y):
    """(leftmost, rightmost) x of the element on the scanline y, or None."""
    xs = []
    for poly in element["outer"]:
        for (x1, y1), (x2, y2) in _segments(poly):
            if (y1 > y) != (y2 > y):
                xs.append(x1 + (x2 - x1) * (y - y1) / (y2 - y1))
    return (min(xs), max(xs)) if xs else None


def optical(a, b, band, depth):
    """(optical gap, gap between the extreme edges inside the zone, those two x positions)."""
    lo, hi = band
    ys = [lo + (hi - lo) * (k + 0.5) / LINES for k in range(LINES)]
    pa = [profile(a, y) for y in ys]
    pb = [profile(b, y) for y in ys]
    rights = [p[1] for p in pa if p]
    lefts = [p[0] for p in pb if p]
    if not rights or not lefts:
        return None
    edge_a, edge_b = max(rights), min(lefts)
    white_a = sum(min(depth, edge_a - p[1]) if p else depth for p in pa) / LINES
    white_b = sum(min(depth, p[0] - edge_b) if p else depth for p in pb) / LINES
    gap = edge_b - edge_a
    return gap + white_a + white_b, gap, edge_a, edge_b


def measure(shapes, rendered, cfg=None, gap=None, symbol_gap=None):
    """Measure neighbouring elements in a row. Returns None when there is nothing to compare."""
    cfg = cfg or {}
    els = elements(shapes, rendered)
    symbols = set(cfg.get("symbol", SYMBOL_NAMES))
    # two parts of one mark are not a row: need 3+ elements, a symbol, or an explicit "spacing" block
    if len(els) < 2 or (len(els) < 3 and not cfg and not any(e["name"] in symbols for e in els)):
        return None
    letters = [e for e in els if e["name"] not in symbols]
    if cfg.get("band"):
        band = tuple(cfg["band"])
    else:
        pool = letters if len(letters) > 1 else els
        band = (max(e["box"][1] for e in pool), min(e["box"][3] for e in pool))
    if band[1] - band[0] <= 0:
        return None                     # not a row: the elements share no horizontal zone
    depth = cfg.get("depth") or (band[1] - band[0]) * 0.15
    floor = cfg.get("min") or 2 * geom.snap_fib((band[1] - band[0]) / 26)

    pairs = []
    for a, b in zip(els, els[1:]):
        found = optical(a, b, band, depth)
        if not found:
            continue
        pairs.append(dict(a=a, b=b, optical=found[0], box=found[1], x0=found[2], x1=found[3],
                          closest=closest(a["outer"], b["outer"]),
                          symbol=a["name"] in symbols or b["name"] in symbols))

    letter_pairs = sorted(p["optical"] for p in pairs if not p["symbol"])
    target = gap or cfg.get("gap")
    if not target and letter_pairs:
        k = len(letter_pairs)
        target = (letter_pairs[(k - 1) // 2] + letter_pairs[k // 2]) / 2
    target_symbol = symbol_gap or cfg.get("symbol_gap")
    tol = max(2.0, 0.1 * target) if target else 2.0

    shift, moves = 0, {els[0]["name"]: 0}
    for p in pairs:
        if p["symbol"]:
            want = target_symbol
            if not want and target:
                ratio = p["optical"] / target
                if ratio < PHI:
                    want = target * PHI
                elif ratio > PHI ** 3:
                    want = target * PHI ** 3
        else:
            want = target if target and abs(p["optical"] - target) > tol else None
        dx = 0.0 if not want else want - p["optical"]
        dx = max(dx, floor - p["closest"]) if p["closest"] < floor or dx < 0 else dx
        if dx:                          # the new box gap is even; a doubled Fibonacci if still even-looking
            fits = [v for v in GRID if not p["symbol"] and abs(p["optical"] + v - p["box"] - target) <= tol
                    and p["closest"] + v - p["box"] >= floor]
            aim = p["box"] + dx
            dx = (min(fits, key=lambda v: abs(v - aim)) if fits else 2 * round(aim / 2)) - p["box"]
        dx = round(dx, 1) if abs(dx) >= 0.5 else 0
        p["want"], p["dx"] = want, dx
        shift = round(shift + dx, 1)
        moves[p["b"]["name"]] = shift

    inner = []                          # gap between the separate parts of one element (dots)
    for e in els:
        parts = e["outer"]
        for i in range(len(parts)):
            for j in range(i + 1, len(parts)):
                d = closest([parts[i]], [parts[j]])
                if d >= 0.5:
                    inner.append((e["name"], d))
    return dict(elements=els, pairs=pairs, band=band, depth=depth, floor=floor, target=target,
                tolerance=tol, moves=moves, inner=inner)


def summary(m):
    """(report lines, warnings) for golden_logo.py and the command line."""
    lines = ["spacing, optical/box: " + ", ".join(
        f"{p['a']['name']}|{p['b']['name']} {n1(p['optical'])}/{n1(p['box'])}" for p in m["pairs"])]
    warnings = []
    letters = [p for p in m["pairs"] if not p["symbol"]]
    if m["target"] and letters:
        off = [p for p in letters if abs(p["optical"] - m["target"]) > m["tolerance"]]
        if off:
            warnings.append(
                f"uneven letter spacing (target {n1(m['target'])} +/- {n1(m['tolerance'])}): "
                + ", ".join(f"{p['a']['name']}|{p['b']['name']} {n1(p['optical'])}" for p in off))
        for p in m["pairs"]:
            if p["symbol"]:
                ratio = p["optical"] / m["target"]
                lines.append(f"symbol gap: {n1(p['optical'])} = {ratio:.2f} x letter gap")
                if not PHI * 0.97 <= ratio <= PHI ** 3 * 1.03:
                    warnings.append(f"symbol gap {p['a']['name']}|{p['b']['name']} is {ratio:.2f} x the letter "
                                    f"gap; keep it between {PHI:.2f} and {PHI ** 3:.2f} x")
    close = [p for p in m["pairs"] if p["closest"] < m["floor"] - 0.05]
    if close:
        warnings.append(f"elements nearly touch (under {n1(m['floor'])}): " + ", ".join(
            f"{p['a']['name']}|{p['b']['name']} {n1(p['closest'])}" for p in close))
    if m["inner"]:
        lines.append("gaps inside elements: " + ", ".join(f"{name} {n1(d)}" for name, d in m["inner"]))
        values = [d for _, d in m["inner"]]
        if max(values) - min(values) > max(1.5, 0.1 * min(values)):
            warnings.append("gaps inside elements differ: " + ", ".join(
                f"{name} {n1(d)}" for name, d in m["inner"]))
    moving = {k: v for k, v in m["moves"].items() if v}
    if moving:
        warnings.append("to even the spacing, move (x): " + ", ".join(f"{k} {v:+g}" for k, v in moving.items())
                        + "  (spacing.py --apply does it)")
    return lines, warnings


# ---------------------------------------------------------------- applying the moves
def _move_shape(s, dx):
    s = dict(s)
    if "points" in s:
        s["points"] = [[p[0] + dx, p[1]] for p in s["points"]]
    if "center" in s:
        s["center"] = [s["center"][0] + dx, s["center"][1]]
    if isinstance(s.get("fill"), dict):
        s["fill"] = dict(s["fill"])
        for key in ("from", "to"):
            if key in s["fill"]:
                s["fill"][key] = [s["fill"][key][0] + dx, s["fill"][key][1]]
    if s.get("overlay"):
        s["overlay"] = dict(s["overlay"], points=[[p[0] + dx, p[1]] for p in s["overlay"]["points"]])
    if s.get("holes"):
        s["holes"] = [_move_shape(h, dx) for h in s["holes"]]
    return s


def apply(spec, m):
    """Copy of the spec with every element (and the guides that belong to it) moved."""
    spec = json.loads(json.dumps(spec))
    moved = []
    for e in m["elements"]:
        dx = m["moves"].get(e["name"], 0)
        moved.append((e["box"][0] - 0.5, e["box"][2] + 0.5, dx))
        for i in e["members"]:
            spec["shapes"][i] = _move_shape(spec["shapes"][i], dx)

    def offset(x):
        for lo, hi, dx in moved:
            if lo <= x <= hi:
                return dx
        return 0

    cons = spec.get("construction", {})
    for key in ("circles", "ellipses"):
        for item in cons.get(key, []):
            item[0] += offset(item[0])
    for ln in cons.get("lines", []):
        if abs(ln[1] - ln[3]) > 1e-9:           # horizontal guides span the whole logo and stay
            dx = offset(ln[0])
            ln[0] += dx
            ln[2] += dx
        else:
            ln[2] += max(m["moves"].values(), default=0)
    return spec


def main():
    import golden_logo as gl
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("spec")
    ap.add_argument("--gap", type=float)
    ap.add_argument("--symbol-gap", type=float)
    ap.add_argument("--apply", metavar="OUT")
    args = ap.parse_args()
    with open(args.spec, encoding="utf-8") as fh:
        spec = json.load(fh)
    rendered = [gl.render_shape(s, []) for s in spec["shapes"]]
    m = measure(spec["shapes"], rendered, spec.get("spacing"), args.gap, args.symbol_gap)
    if not m:
        print("nothing to compare: fewer than two elements in a row")
        return
    print("elements:", ", ".join(e["name"] for e in m["elements"]))
    print(f"zone {n1(m['band'][0])}..{n1(m['band'][1])}, depth {n1(m['depth'])}, "
          f"target {n1(m['target']) if m['target'] else '-'}, closest allowed {n1(m['floor'])}")
    print(f"{'pair':<16}{'optical':>9}{'box':>8}{'closest':>9}{'move':>7}")
    for p in m["pairs"]:
        print(f"{p['a']['name'] + '|' + p['b']['name']:<16}{p['optical']:>9.1f}{p['box']:>8.1f}"
              f"{p['closest']:>9.1f}{p['dx']:>+7g}")
    lines, warnings = summary(m)
    for line in lines[1:]:
        print(line)
    for w in warnings:
        print("WARNING:", w)
    if args.apply:
        with open(args.apply, "w", encoding="utf-8") as fh:
            json.dump(apply(spec, m), fh, indent=1)
        print("written:", args.apply)


if __name__ == "__main__":
    main()
