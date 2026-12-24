#!/usr/bin/env python3
"""Measure-first grid: snap a spec measured from an existing logo to the golden grid.

Usage: python3 snap_logo.py measured.json --out OUTDIR [--tolerance 6] [--scale auto|1.0] [--noise UNITS]
       python3 snap_logo.py selftest

measured.json is a golden_logo.py spec holding the numbers exactly as read from the image
(measure_image.py, geom.py fit-circle). Nothing in it is snapped point by point: that bends
parallel sides and breaks symmetry. Instead the logo is solved as a whole.

  1. Angles. Sides within reading error of each other share one angle, a golden one within 1.5 degrees.
  2. Relations. Sides on one line, shared centres, touching curves, point and mirror symmetry are
     found in the measured drawing and must hold exactly in the result.
  3. Sizes. Radii, thickness, gaps and overall lengths are measured like golden_logo.py measures
     them, equal ones are grouped, and each group gets one token within --tolerance percent.
  4. Solve. Of all drawings that satisfy 2 and 3, take the one closest to the measurement
     (least squares with equality constraints). A size that the others already decide is not
     forced; it is reported with the value it gets.

Writes OUTDIR/snapped.json and OUTDIR/snap-report.md.
"""
import argparse
import copy
import json
import math
import os
import random
import sys
from operator import mul

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import geom  # noqa: E402
import golden_logo as gl  # noqa: E402
import spacing  # noqa: E402

AXIS = 3.0            # a side within this many degrees of horizontal or vertical is meant to be so
NAMED, PLAIN = 1.5, 1.0      # an angle family this close to a golden angle takes it; to 30, 45, 60, 36, 72 only this close
LONG = 3.0            # percent a whole width or height may change: it moves everything in between
SUMS = sorted(v for v in range(20, 2000, 2) if geom.sum_of_two(v) and v not in geom.SIZES)
LENGTHS = sorted(set(SUMS) | set(geom.SIZES))


def even(v):
    return 2 * round(v / 2)


def pct(new, old):
    return (new - old) / old * 100 if old else 0.0


def mean(values, weights=None):
    weights = weights or [1.0] * len(values)
    return sum(v * w for v, w in zip(values, weights)) / sum(weights)


def as_list(shape):
    r = shape.get("radii", 0)
    return list(r) if isinstance(r, list) else [r] * len(shape["points"])


def walk(shapes, prefix=""):
    """Every shape and hole, with a readable id."""
    for n, s in enumerate(shapes):
        sid = prefix + str(s.get("id", f"shape{n + 1}" if not prefix else f"hole{n + 1}"))
        yield sid, s
        yield from walk(s.get("holes", []), sid + ".")


def groups_of(values, limit):
    """Indices of values that are one size: sorted, and within limit(mean) of the group's mean."""
    out = []
    for i in sorted(range(len(values)), key=lambda i: values[i]):
        if out:
            m = mean([values[j] for j in out[-1]])
            if values[i] - m <= limit(m):
                out[-1].append(i)
                continue
        out.append([i])
    return out


# ---------------------------------------------------------------- linear expressions
# {unknown: factor, 1: constant}. Unknowns: ("c", side), ("x"|"y", centre), ("r", radius), ("lead", arc),
# ("qx"|"qy", symmetry). Radii are chosen before the solve, so there they are known numbers.
def expr(*terms):
    out = {}
    for factor, e in terms:
        for k, v in e.items():
            out[k] = out.get(k, 0.0) + factor * v
    return out


def value(e, at):
    return sum(v if k == 1 else v * at[k] for k, v in e.items())


def solve(start, known, wanted, limit):
    """Closest point to start that satisfies the wanted equations, in order of priority.

    wanted: [dict(e=expression that must be 0) or dict(pair=(x1, y1, x2, y2), e=expression of the
    distance between the two centres)]. Each equation first loses what the earlier ones already
    decide, r = a - sum (a.q) q over the orthonormal q of the earlier rows; what is left moves the
    drawing by the shortest step (b - a.x) r / |r|^2. Nothing left: the equation follows from the
    others ("implied") or contradicts them ("conflict"). Distances between centres are not linear,
    so they are repeated along the latest direction until nothing moves.
    Returns (values, states).
    """
    keys = sorted(start, key=str)
    index, at0 = {k: i for i, k in enumerate(keys)}, [start[k] for k in keys]
    dot = lambda a, b: sum(map(mul, a, b))
    states, x, last = [], at0, None
    for _ in range(60):
        basis, x, states, here = [], list(at0), [], last or at0
        for w in wanted:
            row, b = [0.0] * len(keys), 0.0
            for k, f in w["e"].items():
                if k in index:
                    row[index[k]] += f
                else:
                    b -= f if k == 1 else f * known[k]
            if "pair" in w:
                x1, y1, x2, y2 = (index[k] for k in w["pair"])
                dx, dy = here[x2] - here[x1], here[y2] - here[y1]
                d = math.hypot(dx, dy) or 1.0
                b, row = -b, [0.0] * len(keys)
                for i, f in ((x2, dx / d), (x1, -dx / d), (y2, dy / d), (y1, -dy / d)):
                    row[i] += f
            size = math.sqrt(dot(row, row))
            rest = row
            for _twice in (0, 1):                    # a second pass removes the rounding error
                for q in basis:
                    f = dot(rest, q)
                    if abs(f) > 1e-14:
                        rest = [u - f * v for u, v in zip(rest, q)]
            left = math.sqrt(dot(rest, rest))
            miss = b - dot(row, x)
            if left < 1e-7 * max(size, 1e-9):
                states.append("implied" if abs(miss) < 1e-4 * max(size, 1.0) else "conflict")
                continue
            if abs(miss) / left > limit:             # would tear the drawing apart: not what was measured
                states.append("conflict")
                continue
            x = [u + miss / (left * left) * v for u, v in zip(x, rest)]
            basis.append([v / left for v in rest])
            states.append("set")
        if not any("pair" in w for w in wanted) or (last and max(abs(a - b) for a, b in zip(x, last)) < 1e-10):
            break
        last = x
    return dict(zip(keys, x)), states


# ---------------------------------------------------------------- the drawing as unknowns
class Drawing:
    """The measured spec as side offsets, centres and radii, with every side angle already final."""

    def __init__(self, spec, slop):
        self.spec, self.slop, self.angles = copy.deepcopy(spec), slop, []
        shapes = [(sid, s, False) for sid, s in walk(self.spec["shapes"])]
        self.guides = [dict(type="circle", center=list(c[:2]), r=c[2])
                       for c in self.spec.get("construction", {}).get("circles", [])]
        shapes += [(f"construction circle {i}", g, True) for i, g in enumerate(self.guides)]
        self.polys, self.sides, self.rounds, self.radii, self.at = [], [], [], [], {}
        for sid, s, guide in shapes:
            kind = gl.shape_kind(s)
            if kind == "polygon":
                pts, radii = [tuple(p) for p in s["points"]], as_list(s)
                keep = [i for i in range(len(pts)) if math.dist(pts[i], pts[i - 1]) > 1e-6]
                s["points"], s["radii"] = [list(pts[i]) for i in keep], [radii[i] for i in keep]
                poly = dict(sid=sid, s=s, old=[pts[i] for i in keep], sides=[], radii=[])
                for i, p in enumerate(poly["old"]):
                    q = poly["old"][(i + 1) % len(keep)]
                    poly["sides"].append(len(self.sides))
                    self.sides.append(dict(sid=sid, i=i, p=p, q=q, run=math.dist(p, q),
                                           deg=math.degrees(math.atan2(q[1] - p[1], q[0] - p[0])) % 180))
                    poly["radii"].append(self.radius(s["radii"][i], f"{sid} corner") if s["radii"][i] else None)
                self.polys.append(poly)
                continue
            j = len(self.rounds)
            self.at[("x", j)], self.at[("y", j)] = map(float, s["center"])
            item = dict(sid=sid, s=s, kind=kind, guide=guide, radii={}, corner=None)
            for key in ("rx", "ry") if kind == "ellipse" else ("r", "inner") if kind == "arc" else ("r",):
                item["radii"][key] = self.radius(s[key], f"{sid} {key}", guide)
            if kind == "arc":
                self.at[("lead", j)] = float(s.get("lead", 0))
                if s.get("radii"):
                    item["corner"] = self.radius(s["radii"], f"{sid} corner")
                for key in ("from", "to"):
                    s[key] = self.clean_angle(s[key], f"{sid} {key}")
            elif kind == "ellipse":
                s["rotate"] = self.clean_angle(s.get("rotate", 0), f"{sid} rotate")
            self.rounds.append(item)
        self.mark_arcs()
        self.share_angles()
        for i, side in enumerate(self.sides):
            side["d"] = geom.direction(side["deg"])
            side["n"] = (-side["d"][1], side["d"][0])
            self.at[("c", i)] = (geom.dot(side["n"], side["p"]) + geom.dot(side["n"], side["q"])) / 2
        self.place()

    def radius(self, v, label, guide=False):
        self.radii.append(dict(v=float(v), label=label, guide=guide))
        self.at[("r", len(self.radii) - 1)] = float(v)
        return len(self.radii) - 1

    # ---- angles
    def clean_angle(self, deg, label):
        axis = 90 * round(deg / 90)
        fold, _ = geom.angle_name(deg)
        named = min((a for a, _ in geom.GOLDEN_ANGLES), key=lambda a: abs(a - fold))
        if abs(deg - axis) <= AXIS:
            new = axis
        elif abs(named - fold) <= 1.0:
            new = min((deg + named - fold, deg - named + fold), key=lambda a: abs(geom.angle_name(a)[0] - named))
        else:
            return round(deg, 2)
        if abs(new - deg) >= 0.05:
            self.angles.append((label, deg, round(new, 2)))
        return round(new, 2)

    def mark_arcs(self):
        """A side used up by its two corner arcs is only the tangent they share, not a straight side."""
        for p in self.polys:
            n, pts = len(p["sides"]), p["old"]
            cut = []
            for k in range(n):
                a, b = geom.sub(pts[k - 1], pts[k]), geom.sub(pts[(k + 1) % n], pts[k])
                half = math.acos(max(-1.0, min(1.0, geom.dot(geom.unit(a), geom.unit(b))))) / 2
                r = p["s"]["radii"][k]
                cut.append(r / math.tan(half) if r and 1e-3 < half < math.pi / 2 - 1e-3 else 0.0)
            for k, i in enumerate(p["sides"]):
                side = self.sides[i]
                before, after = self.sides[p["sides"][k - 1]], self.sides[p["sides"][(k + 1) % n]]
                gone = side["run"] - cut[k] - cut[(k + 1) % n] <= max(0.05 * side["run"], 0.5 * self.slop)
                bend = abs((before["deg"] - after["deg"] + 90) % 180 - 90)
                square = abs((side["deg"] - before["deg"]) % 180 - 90) <= 8
                full = all(abs(2 * p["s"]["radii"][j] - side["run"]) <= max(self.slop, 0.1 * side["run"]) for j in (k, (k + 1) % n))
                side["arc"] = "end" if gone and square and full and bend <= AXIS else "tangent" if gone else None
                side["next"] = before

    def share_angles(self):
        """Long sides first: they carry the least reading error. One family holds the sides at a, its
        mirror 180 - a, and those at right angles to them, so square corners stay square."""
        families = []                    # [sides], only the slanted ones
        for side in sorted(self.sides, key=lambda s: -s["run"]):
            side["old"] = side["deg"]
            if side["arc"] == "tangent" and min(side["deg"] % 90, 90 - side["deg"] % 90) > 0.5:
                continue
            error = math.degrees(math.atan(1.5 * self.slop / side["run"]))
            fold = min(side["deg"], 180 - side["deg"])
            if min(fold, 90 - fold) <= max(AXIS, min(8.0, error)):
                side["deg"] = 0.0 if fold < 45 else 90.0
                continue
            if side["arc"] == "end":
                continue
            fold = min(fold, 90 - fold)
            close = [f for f in families if abs(f["mean"] - fold) <= max(2.5, min(8.0, error))]
            if close:
                f = min(close, key=lambda f: abs(f["mean"] - fold))
            else:
                f = dict(sides=[], mean=fold)
                families.append(f)
            f["sides"].append(side)
            f["mean"] = mean([min(s["old"] % 90, 90 - s["old"] % 90) for s in f["sides"]], [s["run"] for s in f["sides"]])
        for f in families:
            close = [b for a, name in geom.GOLDEN_ANGLES if 0 < a < 90 for b in (a, 90 - a)
                     if abs(b - f["mean"]) <= (NAMED if "phi" in name else PLAIN)]
            new = min(close, key=lambda a: abs(a - f["mean"])) if close else round(f["mean"], 2)
            for side in f["sides"]:
                side["deg"] = min((new, 90 - new, 90 + new, 180 - new), key=lambda a: abs(a - side["old"]))
            for old in gl.distinct([geom.angle_name(s["old"])[0] for s in f["sides"]], 5):
                mine = [s for s in f["sides"] if abs(geom.angle_name(s["old"])[0] - old) <= 5]
                self.angles.append((f"{len(mine)} side{'s' if len(mine) > 1 else ''}",
                                    mean([geom.angle_name(s["old"])[0] for s in mine], [s["run"] for s in mine]),
                                    geom.angle_name(mine[0]["deg"])[0]))
        for side in self.sides:                       # a full round end is square to its bar
            if side["arc"] == "end" and side["deg"] % 90:
                side["deg"] = (side["next"]["deg"] + 90) % 180

    # ---- geometry from the numbers
    def place(self, at=None):
        """Write the numbers back into the shapes: corners are intersections of neighbouring sides."""
        at = at or self.at
        for poly in self.polys:
            pts, n = [], len(poly["sides"])
            for k in range(n):
                i, j = poly["sides"][k - 1], poly["sides"][k]
                a, b = self.sides[i], self.sides[j]
                den = geom.cross(a["d"], b["d"])
                if abs(den) < 0.05:                    # a point in the middle of a straight side
                    p = poly["s"]["points"][k]
                    off = at[("c", j)] - geom.dot(b["n"], p)
                    pts.append([p[0] + b["n"][0] * off, p[1] + b["n"][1] * off])
                    continue
                ca, cb = at[("c", i)], at[("c", j)]
                pts.append([(ca * b["d"][0] - cb * a["d"][0]) / den, (ca * b["d"][1] - cb * a["d"][1]) / den])
            poly["s"]["points"] = pts
            poly["s"]["radii"] = [at[("r", r)] if r is not None else 0 for r in poly["radii"]]
        for j, item in enumerate(self.rounds):
            item["s"]["center"] = [at[("x", j)], at[("y", j)]]
            for key, r in item["radii"].items():
                item["s"][key] = at[("r", r)]
            if item["corner"] is not None:
                item["s"]["radii"] = at[("r", item["corner"])]
            if item["kind"] == "arc" and item["s"].get("lead"):
                item["s"]["lead"] = at[("lead", j)]

    def scale(self, k):
        self.at = {key: v * k for key, v in self.at.items()}
        self.slop *= k
        for r in self.radii:
            r["v"] *= k
        for side in self.sides:
            side["run"] *= k
        self.place()

    def centre(self, j, n):
        return {("x", j): n[0], ("y", j): n[1]}

    def lines(self):
        """Straight boundaries: [dict(n, e = offset along n, side)], polygon sides first, then arc ends."""
        out = [dict(n=s["n"], e={("c", i): 1.0}, sid=s["sid"]) for i, s in enumerate(self.sides)]
        for j, item in enumerate(self.rounds):
            if item["kind"] != "arc":
                continue
            s = item["s"]
            for key, deg, lead in (("from", s["from"], -1.0), ("to", s["to"], 0.0)):
                f = geom.direction(deg + 90)
                out.append(dict(n=f, e=expr((1, self.centre(j, f)), (lead, {("lead", j): 1.0})), sid=item["sid"]))
            if s.get("lead"):
                u = geom.direction(s["from"])
                for r in item["radii"].values():
                    out.append(dict(n=u, e=expr((1, self.centre(j, u)), (1, {("r", r): 1.0})), sid=item["sid"]))
        return out

    # ---- relations
    def relations(self):
        """Equations read from the drawing: [dict(e | e + pair, what)]."""
        out, slop, at = [], self.slop, self.at
        out += self.symmetry()
        levels = {0: [], 1: []}                       # everything with a place on an axis
        mids = {0: [], 1: []}
        for i, s in enumerate(self.sides):
            if s["deg"] in (0.0, 90.0):
                axis = 1 if s["deg"] == 0.0 else 0
                sign = s["n"][axis]
                levels[axis].append(dict(e={("c", i): sign}, side=True, who=("side", i)))
        for j, item in enumerate(self.rounds):
            turned = item["kind"] == "ellipse" and item["s"]["rotate"] % 180 == 90
            for axis, key in ((0, "x"), (1, "y")):
                c = {(key, j): 1.0}
                levels[axis].append(dict(e=c, who=("centre", j), guide=item["guide"]))
                mids[axis].append(dict(e=c, who=("centre", j)))
                if item["kind"] == "ellipse":
                    if item["s"]["rotate"] % 90:
                        continue
                    rs = [item["radii"][("rx", "ry")[axis ^ turned]]]
                else:
                    rs = list(item["radii"].values())
                for r in rs:
                    for sign in (1, -1):
                        deg = {(0, 1): 0, (0, -1): 180, (1, 1): 90, (1, -1): 270}[(axis, sign)]
                        if item["kind"] == "arc" and (deg - item["s"]["from"] + 1) % 360 > item["s"]["to"] - item["s"]["from"] + 2:
                            continue
                        levels[axis].append(dict(e=expr((1, c), (sign, {("r", r): 1.0})), who=("edge", j), guide=item["guide"]))
        for p in self.polys:
            for axis in (0, 1):
                here = sorted((value(l["e"], at), n) for n, l in enumerate(levels[axis])
                              if l["who"][0] == "side" and self.sides[l["who"][1]]["sid"] == p["sid"])
                edge = [v[axis] for v in p["s"]["points"]]
                if here and here[0][0] - min(edge) < slop and max(edge) - here[-1][0] < slop and here[-1][0] - here[0][0] > slop:
                    mids[axis].append(dict(e=expr(*((0.5, levels[axis][here[n][1]]["e"]) for n in (0, -1))),
                                           who=("middle", p["sid"])))
        self.levels = {}
        for axis in (0, 1):
            rows = levels[axis]
            clusters = groups_of([value(l["e"], at) for l in rows], lambda m: slop)
            self.levels[axis] = [[rows[i] for i in g] for g in clusters]
            for source, same in ((rows, clusters), (mids[axis], groups_of([value(l["e"], at) for l in mids[axis]], lambda m: slop))):
                for g in same:
                    for i in g[1:]:
                        a, b = source[g[0]], source[i]
                        pair = {a["who"][0], b["who"][0]}
                        if a["who"] == b["who"]:
                            continue
                        what = ("shared line" if pair == {"side"} else "shared centre line" if pair <= {"centre", "middle"}
                                else "touching or level")
                        out.append(dict(e=expr((1, a["e"]), (-1, b["e"])), what=what))
        slanted = [i for i, s in enumerate(self.sides) if s["deg"] not in (0.0, 90.0)]
        for n, i in enumerate(slanted):
            for j in slanted[n + 1:]:
                if self.sides[i]["deg"] == self.sides[j]["deg"] and abs(at[("c", i)] - at[("c", j)]) <= slop:
                    out.append(dict(e={("c", i): 1.0, ("c", j): -1.0}, what="shared line"))
        full = [(j, item) for j, item in enumerate(self.rounds) if item["kind"] != "ellipse"]
        for i in slanted:
            s = self.sides[i]
            for j, item in full:
                c = item["s"]["center"]
                off = geom.dot(s["n"], c) - at[("c", i)]
                along = geom.dot(geom.sub(c, s["p"]), s["d"]) * (1 if geom.dot(geom.sub(s["q"], s["p"]), s["d"]) > 0 else -1)
                if not -slop <= along <= s["run"] + slop:
                    continue
                for r in item["radii"].values():
                    if abs(abs(off) - at[("r", r)]) <= slop:
                        out.append(dict(e=expr((1, self.centre(j, s["n"])), (-1, {("c", i): 1.0}),
                                               (-1 if off > 0 else 1, {("r", r): 1.0})), what="touching or level"))
        for n, (i, one) in enumerate(full):
            for j, two in full[n + 1:]:
                d = math.dist(one["s"]["center"], two["s"]["center"])
                if d <= 1.5 * slop:
                    continue
                for ra in one["radii"].values():
                    for rb in two["radii"].values():
                        a, b = at[("r", ra)], at[("r", rb)]
                        if abs(d - a - b) <= 1.5 * slop:             # six numbers were read for this, not two
                            e = {("r", ra): 1.0, ("r", rb): 1.0}
                        elif abs(d - abs(a - b)) <= 1.5 * slop:
                            e = {("r", ra): 1.0 if a > b else -1.0, ("r", rb): -1.0 if a > b else 1.0}
                        else:
                            continue
                        out.append(dict(pair=(("x", i), ("y", i), ("x", j), ("y", j)), e=e, what="touching circles"))
        return out

    def symmetry(self):
        """Point symmetry and left-right / top-bottom symmetry of the whole logo and of single shapes."""
        out = []
        rounds = [j for j, r in enumerate(self.rounds) if not r["guide"]]
        scopes = [("the logo", self.polys, rounds)]
        if len(self.polys) + len(rounds) > 1:
            scopes += [(p["sid"], [p], []) for p in self.polys]
        for name, polys, items in scopes:
            if not polys or (len(polys) == 1 and not items and len(polys[0]["sides"]) == 4
                             and all(self.sides[i]["deg"] in (0.0, 90.0) for i in polys[0]["sides"])):
                continue                                # a plain bar is symmetric by itself
            corners = [(p, k) for p in polys for k in range(len(p["sides"]))]
            spot = lambda c: c[0]["s"]["points"][c[1]]
            box = gl.bbox([spot(c) for c in corners] + [
                [self.rounds[j]["s"]["center"][a] + f * max(self.at[("r", r)] for r in self.rounds[j]["radii"].values())
                 for a in (0, 1)] for j in items for f in (-1, 1)])
            q = ((box[0] + box[2]) / 2, (box[1] + box[3]) / 2)
            tol = 3 * self.slop
            for kind, flip in (("point symmetry", (-1, -1)), ("left-right symmetry", (-1, 1)), ("top-bottom symmetry", (1, -1))):
                image = lambda p: tuple(2 * q[a] - p[a] if flip[a] < 0 else p[a] for a in (0, 1))
                match = {}
                for c in corners:
                    p = image(spot(c))
                    best = min(corners, key=lambda o: math.dist(spot(o), p))
                    if math.dist(spot(best), p) > tol:
                        break
                    match[(id(c[0]), c[1])] = best
                rmatch = {j: next((m for m in items if math.dist(self.rounds[m]["s"]["center"], image(self.rounds[j]["s"]["center"])) <= tol
                                   and self.rounds[m]["kind"] == self.rounds[j]["kind"] and all(
                                       abs(self.at[("r", a)] - self.at[("r", b)]) <= tol for a, b in
                                       zip(self.rounds[m]["radii"].values(), self.rounds[j]["radii"].values()))), None) for j in items}
                if len(match) < len(corners) or None in rmatch.values() or any(self.rounds[j]["kind"] == "arc" for j in items):
                    continue
                pairs = []
                for p in polys:
                    n = len(p["sides"])
                    for k in range(n):
                        (pa, ka), (pb, kb) = match[(id(p), k)], match[(id(p), (k + 1) % n)]
                        m = len(pa["sides"])
                        if pa is not pb or (kb - ka) % m not in (1, m - 1):
                            pairs = None
                            break
                        pairs.append((p["sides"][k], pa["sides"][ka if (kb - ka) % m == 1 else kb]))
                    if pairs is None:
                        break
                if not pairs:
                    continue
                s = len([k for k in self.at if k[0] == "qx"])
                for a, key in ((0, "qx"), (1, "qy")):
                    self.at[(key, s)] = q[a]
                done = set()
                for i, j in pairs:
                    if frozenset((i, j)) in done:
                        continue
                    done.add(frozenset((i, j)))
                    a, b = self.sides[i], self.sides[j]
                    n = (a["n"][0] * flip[0], a["n"][1] * flip[1])           # the side's normal after the flip
                    sign = 1 if geom.dot(n, b["n"]) > 0 else -1
                    e = {("c", j): sign}
                    e = expr((1, e), (-1, {("c", i): 1.0}))
                    for ax, key in ((0, "qx"), (1, "qy")):
                        if flip[ax] < 0:
                            e = expr((1, e), (2 * a["n"][ax], {(key, s): 1.0}))
                    out.append(dict(e=e, what=f"{kind} of {name}"))
                for i, j in rmatch.items():
                    for ax, key in ((0, "x"), (1, "y")):
                        e = {(key, i): 1.0}
                        e = expr((1, e), (1, {(key, j): 1.0}), (-2, {(("qx", "qy")[ax], s): 1.0})) if flip[ax] < 0 \
                            else expr((1, e), (-1, {(key, j): 1.0}))
                        if any(abs(v) > 1e-12 for v in e.values()):
                            out.append(dict(e=e, what=f"{kind} of {name}"))
                for p in polys:                       # mirrored corners are one size
                    for k in range(len(p["sides"])):
                        o, m = match[(id(p), k)]
                        if p["radii"][k] is not None and o["radii"][m] is not None:
                            self.same_radius(p["radii"][k], o["radii"][m])
        return out

    def same_radius(self, a, b):
        self.twins = getattr(self, "twins", [])
        self.twins.append((a, b))

    # ---- sizes
    def sizes(self):
        """Thickness and gap measures: [dict(kind, v, e = expression equal to v, pair, who, run)]."""
        shapes = self.spec["shapes"]
        rendered = [gl.render_shape(s, []) for s in shapes]
        tone, box = gl.tone_test(shapes, rendered), gl.bbox([p for r in rendered for p in r["outline"]])
        extent = max(box[2] - box[0], box[3] - box[1])
        lines, edges, arcs = self.lines(), [], []
        numbers = {id(p["s"]): p for p in self.polys}
        for _, s in walk(shapes):
            kind = gl.shape_kind(s)
            if kind not in ("polygon", "arc"):
                continue
            _, _, found, _ = (gl.round_polygon if kind == "polygon" else gl.arc_band)(dict(s, id="?"), [])
            own = numbers[id(s)]["sides"] if kind == "polygon" else [
                n for n, l in enumerate(lines) if n >= len(self.sides) and any(
                    k[0] in "xy" and self.rounds[k[1]]["s"] is s for k in l["e"])]
            for a, b, _ in found:
                d = geom.unit(geom.sub(b, a))
                fits = [n for n in own if abs(geom.dot(lines[n]["n"], d)) < 1e-3
                        and abs(geom.dot(lines[n]["n"], a) - value(lines[n]["e"], self.at)) < 0.05]
                if fits:
                    edges.append((a, b, ("line", fits[0])))
        for j, item in enumerate(self.rounds):
            if item["kind"] == "ellipse" or item["guide"]:
                continue
            full = item["kind"] == "circle"
            for r in item["radii"].values():
                arcs.append(dict(c=tuple(item["s"]["center"]), r=self.at[("r", r)], id=("round", j, r), corner=None,
                                 lo=None if full else item["s"]["from"], hi=None if full else item["s"]["to"]))
        shape_of = lambda label: lines[label[1]]["sid"] if label[0] == "line" else self.rounds[label[1]]["sid"]
        letters = {}
        spaced = spacing.measure(shapes, rendered, self.spec.get("spacing"))
        if spaced:
            tops = [sid for sid, _ in walk([dict(s, holes=[]) for s in shapes])]
            letters = {tops[i]: e["name"] for e in spaced["elements"] for i in e["members"]}
        out = []
        for kind, v, la, lb in gl.parallel_measures(edges, tone) + gl.curve_measures(arcs, edges, tone, extent, gl.reach_of(box)):
            m = dict(kind=kind, v=v, who=tuple(dict.fromkeys((shape_of(la), shape_of(lb)))), pair=None, wall=None)
            tops_ = [letters.get(shape_of(l).split(".")[0]) for l in (la, lb)]
            m["letters"] = bool(kind == "gap" and letters and tops_[0] != tops_[1])
            if kind == "gap" and len({w.split(".")[0] for w in m["who"]}) > 1 and v > gl.reach_of(box):
                continue                                # far apart: not a gap somebody drew
            if la[0] == lb[0] == "line":
                a, b = lines[la[1]], lines[lb[1]]
                e = expr((1 if geom.dot(a["n"], b["n"]) > 0 else -1, b["e"]), (-1, a["e"]))
                m["e"] = e if value(e, self.at) > 0 else expr((-1, e))
                m["ends"] = (la[1], lb[1])
            elif la[0] == "line":
                a, (_, j, r) = lines[la[1]], lb
                e = expr((1, self.centre(j, a["n"])), (-1, a["e"]))
                m["e"] = expr((1 if value(e, self.at) > 0 else -1, e), (-1, {("r", r): 1.0}))
            else:
                (_, i, ra), (_, j, rb) = la, lb
                big, small = (ra, rb) if self.at[("r", ra)] > self.at[("r", rb)] else (rb, ra)
                d = math.dist(self.rounds[i]["s"]["center"], self.rounds[j]["s"]["center"])
                if d < 0.5:
                    m["wall"], m["e"] = (big, small), {("r", big): 1.0, ("r", small): -1.0}
                else:
                    m["pair"] = (("x", i), ("y", i), ("x", j), ("y", j))
                    apart = d >= self.at[("r", ra)] + self.at[("r", rb)]
                    # distance between centres as a function of the measure: r1 + r2 + v, or R - r - v
                    m["e"] = {("r", big): 1.0, ("r", small): 1.0 if apart else -1.0}
                    m["sign"] = 1 if apart else -1
            out.append(m)
        self.turns = []
        found = gl.arcs_of([p["s"] for p in self.polys], [
            dict(curves=[], corners=gl.round_polygon(dict(p["s"], id="?"), [])[1]) for p in self.polys])
        spots = [(p, k) for p in self.polys for k in range(len(p["sides"])) if p["radii"][k] is not None and
                 abs(geom.cross(self.sides[p["sides"][k - 1]]["d"], self.sides[p["sides"][k]]["d"])) > 1e-6]
        if len(spots) == len(found):
            for arc, (p, k) in zip(found, spots):
                arc["id"] = p["radii"][k]
            self.turns = [(a["id"], b["id"], t) for a, b, t in gl.turns(found, tone)]
        return out

    def round_ends(self):
        """{corner radius index: (side, side)}: two corners that each take half of the bar's end."""
        out = {}
        for p in self.polys:
            n = len(p["sides"])
            for k in range(n):
                i, j = p["radii"][k], p["radii"][(k + 1) % n]
                a, b = p["sides"][k - 1], p["sides"][(k + 1) % n]
                if i is None or j is None or a == b or self.sides[a]["deg"] != self.sides[b]["deg"]:
                    continue
                sign = 1 if geom.dot(self.sides[a]["n"], self.sides[b]["n"]) > 0 else -1
                width = abs(self.at[("c", a)] - sign * self.at[("c", b)])
                if width and all(abs(2 * self.at[("r", r)] - width) <= max(min(self.slop, 0.15 * width), 0.04 * width) for r in (i, j)):
                    out[i] = out[j] = (a, b)
        return out


# ---------------------------------------------------------------- choosing the sizes
def fit_cost(sizes, k):
    """Weighted squared relative distance to the nearest size of the system, at scale k.
    sizes: [(value, weight, None | "round" for a bar with full round ends, whose half should be even too)]."""
    total = 0.0
    for v, w, extra in sizes:
        total += w * min(0.01, (geom.nearest_size(v * k) / (v * k) - 1) ** 2)
        if extra:
            total += w * min(0.0005, (geom.nearest_size(v * k, geom.ROUND_WIDTHS) / (v * k) - 1) ** 2)
    return total / sum(w for _, w, _ in sizes)


def scales(steps):
    return [1.27 ** (i / steps) for i in range(-steps, steps + 1)]         # half a golden step each way


def best_scale(sizes, lengths=(), steps=200):
    """The scale near 1 with the least cost; a change of scale has to pay for itself. The lengths
    only decide between scales that suit the sizes about equally: they may stay free."""
    if fit_cost(sizes, 1.0) <= 1e-4:                    # within 1% already: keep the user's own units
        return 1.0
    long_ = lambda k: sum(min(LONG / 100, abs(geom.nearest_size(v * k, LENGTHS) / (v * k) - 1)) ** 2 for v in lengths)
    return min(scales(steps), key=lambda k: fit_cost(sizes, k) + 0.1 * long_(k) / max(1, len(lengths))
               + 0.0002 * math.log(k) ** 2)


def luck(sizes, k, free, trials=150):
    """Share of random logos (same number of sizes, each moved up to 25%) that fit at least as well."""
    if not sizes:
        return None
    rnd, tries = random.Random(1), scales(40) if free else [k]
    best = lambda group: min(fit_cost(group, t) for t in tries)
    mine = best(sizes) if free else fit_cost(sizes, k)
    return sum(best([(v * math.exp(rnd.uniform(-0.25, 0.25)), w, g) for v, w, g in sizes]) <= mine for _ in range(trials)) / trials


def token_for(v, tolerance, values=None):
    t = geom.nearest_size(v, values)
    return t if abs(pct(t, v)) <= tolerance else None


def spans_of(d, at):
    """[(upper end, lower end, label, named)]: each shape's width and height, then the steps between
    neighbouring levels. The whole logo comes last: its length is the result of its parts."""
    out, last, here = [], [], lambda e: value(e, at)
    for axis, name in ((0, "x"), (1, "y")):
        real = [[l for l in g if not l.get("guide")] for g in d.levels[axis]]
        real = sorted((g for g in real if g), key=lambda g: here(g[0]["e"]))
        ends = [g[0]["e"] for g in real if any(l["who"][0] != "centre" for l in g)]
        side = "width" if axis == 0 else "height"

        def label(who, shapes, low, high):         # slanted or cut corners may reach further than the sides
            box = out_box(dict(shapes=shapes))
            whole = abs(high - low - (box[axis + 2] - box[axis])) <= d.slop
            return f"{who} {side}" if whole else f"{who}, first to last {'vertical' if axis == 0 else 'horizontal'} side"
        if len(ends) > 1:
            last.append((ends[-1], ends[0], label("overall", d.spec["shapes"], here(ends[0]), here(ends[-1])), True))
        for p in d.polys:
            own = [l["e"] for g in real for l in g if l["who"][0] == "side" and d.sides[l["who"][1]]["sid"] == p["sid"]]
            if len(own) > 1:
                out.append((own[-1], own[0], label(p["sid"], [dict(p["s"], holes=[])], here(own[0]), here(own[-1])), True))
        out += [(b[0]["e"], a[0]["e"], f"{name}{i + 2} - {name}{i + 1}", False) for i, (a, b) in enumerate(zip(real, real[1:]))]
    return out + last


def snap(spec, tolerance=6.0, scale=None, noise=None):
    """dict(spec, rows, notes, warnings, scale, luck, moved, relations)."""
    raw = [p for _, s in walk(spec["shapes"]) for p in s.get("points", [])]
    raw += [[s["center"][a] + f * s.get("r", s.get(("rx", "ry")[a], 0)) for a in (0, 1)]
            for _, s in walk(spec["shapes"]) if "center" in s for f in (-1, 1)]
    box = gl.bbox(raw)
    long_side, short_side = sorted((box[2] - box[0], box[3] - box[1]), reverse=True)
    extent = long_side
    d = Drawing(spec, noise or 0.008 * max(short_side, long_side / 3))
    warnings, rows = [], []

    # equal radii first, then the clean drawing: relations hold, sizes still as measured
    d.symmetry()                                          # fills d.twins
    d.at = {k: v for k, v in d.at.items() if k[0] not in ("qx", "qy")}
    near = lambda m: max(0.8 * d.slop, 0.03 * m)
    parent = list(range(len(d.radii)))

    def root(i):
        while parent[i] != i:
            i = parent[i]
        return i
    for g in groups_of([r["v"] for r in d.radii], near):
        for i in g[1:]:
            parent[root(i)] = root(g[0])
    for a, b in getattr(d, "twins", []):
        parent[root(a)] = root(b)
    radius_groups = {}
    for i in range(len(d.radii)):
        radius_groups.setdefault(root(i), []).append(i)
    radius_groups = list(radius_groups.values())
    for g in radius_groups:
        m = mean([d.radii[i]["v"] for i in g])
        for i in g:
            d.at[("r", i)] = m
    relations = d.relations()
    split = lambda at: ({k: v for k, v in at.items() if k[0] != "r"}, {k: v for k, v in at.items() if k[0] == "r"})
    free, known = split(d.at)
    solved, states = solve(free, known, relations, 6 * d.slop)
    relations = [r for r, s in zip(relations, states) if s != "conflict"]
    d.at.update(solved)
    d.place()

    # measure the clean drawing and group equal sizes
    measures = d.sizes()
    ends = d.round_ends()
    for a, b in sorted(set(ends.values())):            # a rounded bar has a width, also where other shapes cross it
        if not any(set(m.get("ends", ())) == {a, b} for m in measures):
            sign = 1 if geom.dot(d.sides[a]["n"], d.sides[b]["n"]) > 0 else -1
            e = expr((sign, {("c", b): 1.0}), (-1, {("c", a): 1.0}))
            e = e if value(e, d.at) > 0 else expr((-1, e))
            measures.append(dict(kind="thickness", v=value(e, d.at), e=e, who=(d.sides[a]["sid"],), pair=None, wall=None,
                                 letters=False, ends=(a, b)))
    walls = {tuple(sorted(m["wall"])) for m in measures if m["wall"]}
    sizes, seen = [], []
    for kind in ("thickness", "gap"):
        pool = [m for m in measures if m["kind"] == kind and not m["letters"]]
        for g in groups_of([m["v"] for m in pool], near):
            capped = any(set(pool[i].get("ends", ())) == set(e) for i in g for e in ends.values())
            seen.append(dict(kind=kind, all=[pool[i] for i in g], v=mean([pool[i]["v"] for i in g]), capped=capped))
            loose = kind == "gap" and all(len({w.split(".")[0] for w in pool[i]["who"]}) > 1 for i in g)
            sizes.append((seen[-1]["v"], 0.3 if loose else len(g), "round" if capped else None))
    linked = {r for pair in walls for r in pair}
    for g in radius_groups:
        if not all(d.radii[i]["guide"] for i in g) and not all(i in ends for i in g):
            sizes.append((d.at[("r", g[0])], 0.5 if set(g) & linked else 1, None))      # half: its wall counts too
    named_spans = spans_of(d, d.at)
    lengths = {(round(value(h, d.at), 1), round(value(l, d.at), 1)) for h, l, label, named in named_spans
               if named and not label.startswith("overall")}
    k = scale or (best_scale(sizes, [hi - lo for hi, lo in lengths]) if sizes else 1.0)
    chance = luck(sizes, k, not scale)
    d.scale(k)
    for s in seen:
        s["v"] *= k
        for m in s["all"]:
            m["v"] *= k
    old_shapes = copy.deepcopy(d.spec["shapes"])
    before = dict(d.at)

    # tokens: thickness and gaps, then the radii that belong to them
    for s in seen:
        s["new"] = (s["capped"] and token_for(s["v"], tolerance, geom.ROUND_WIDTHS)) or token_for(s["v"], tolerance) or max(2, even(s["v"]))
    wall_of = {}
    for s in seen:
        for m in s["all"]:
            if m["wall"]:
                wall_of[m["wall"]] = s["new"]
    for outer, inner, t in d.turns:                    # concentric corners: outer r = inner r + width
        t *= k
        if abs(d.at[("r", outer)] - d.at[("r", inner)] - t) <= near(t):
            width = min(seen, key=lambda s: abs(s["v"] - t), default=None)
            if width and abs(width["v"] - t) <= near(t):
                wall_of.setdefault((outer, inner), width["new"])
    group_of = {i: n for n, g in enumerate(radius_groups) for i in g}
    chosen = {}                                        # group -> (value, note)
    links = {}
    for (big, small), t in wall_of.items():
        links.setdefault(tuple(sorted((group_of[big], group_of[small]))), (group_of[big], group_of[small], t))
    size_now = lambda n: d.at[("r", radius_groups[n][0])]

    def options(n):
        v = size_now(n)
        return [t for t in geom.SIZES if abs(pct(t, v)) <= tolerance]
    for big, small, t in sorted(links.values(), key=lambda v: -size_now(v[0])):
        if big == small:
            continue
        picks = []
        for R in [chosen[big][0]] if big in chosen else options(big):
            if R > t:
                r = R - t
                bonus = 0 if geom.on_grid(r) else 0.0009      # all three on the grid is worth 3%
                picks.append(((pct(R, size_now(big)) / 100) ** 2 + (pct(r, size_now(small)) / 100) ** 2 + bonus, R, r))
        for r in [chosen[small][0]] if small in chosen else options(small):
            R = r + t
            bonus = 0 if geom.on_grid(R) else 0.0009
            picks.append(((pct(R, size_now(big)) / 100) ** 2 + (pct(r, size_now(small)) / 100) ** 2 + bonus, R, r))
        picks = [p for p in picks if chosen.get(big, (p[1],))[0] == p[1] and chosen.get(small, (p[2],))[0] == p[2]
                 and p[0] <= 2 * (tolerance / 100) ** 2 + 0.0009]
        if picks:
            _, R, r = min(picks)
            chosen.setdefault(big, (R, "" if geom.on_grid(R) else f"{r:g} + {t:g}"))
            chosen.setdefault(small, (r, "" if geom.on_grid(r) else f"{R:g} - {t:g}"))
    for n, g in enumerate(radius_groups):
        if n not in chosen and all(d.radii[i]["guide"] for i in g):      # a guide may be odd (r 55 is diameter 110)
            t = min(geom.SIZES + geom.FIB, key=lambda f: abs(f - size_now(n)))
            chosen[n] = (t if abs(pct(t, size_now(n))) <= tolerance else size_now(n), "guide")
        if n not in chosen:
            t = token_for(size_now(n), tolerance)
            chosen[n] = (t, "") if t else (max(2, even(size_now(n))), "off grid")
    fixed = {("r", i): float(chosen[n][0]) for n, g in enumerate(radius_groups) for i in g}
    d.at.update(fixed)

    # everything wanted, in order of priority
    wanted = list(relations)
    between = []                                       # gaps between two shapes give way to the shapes' own sizes
    for kind in ("thickness", "gap"):
        for s in seen:
            if s["kind"] == kind:
                for m in s["all"]:
                    if not m["wall"]:
                        apart = kind == "gap" and len({w.split(".")[0] for w in m["who"]}) > 1
                        (between if apart else wanted).append(dict(measure(m, s["new"]), size=s))
    for m in measures:
        if m["letters"]:                               # letter gaps are the business of spacing.py
            m["v"] *= k
            new = token_for(m["v"], min(tolerance, LONG)) or even(m["v"])
            between.append(dict(measure(m, new), size=dict(kind="letter gap", v=m["v"], new=new, all=[m])))
    here = lambda e: value(e, before)
    spans = spans_of(d, before)
    for hi, lo, label, named in spans:
        v = here(hi) - here(lo)
        if v < 2:
            continue
        t = token_for(v, min(tolerance, LONG))
        s = token_for(v, min(tolerance, LONG), SUMS) if named else None
        if s and (not t or abs(s - v) + 0.01 * v < abs(t - v)):         # a token beats a sum
            t = s
        new = t or max(2, even(v))
        if not named and between:
            wanted, between = wanted + between, []
        wanted.append(dict(e=expr((1, hi), (-1, lo), (-new, {1: 1.0})), span=(label, v, new, named)))
    wanted += between
    for key in d.at:
        if key[0] == "lead" and d.at[key]:
            new = token_for(d.at[key], tolerance) or max(2, even(d.at[key]))
            wanted.append(dict(e={key: 1.0, 1: -new}, span=(f"{d.rounds[key[1]]['sid']} lead", d.at[key], new, True)))
        elif key[0] == "lead":
            wanted.insert(0, dict(e={key: 1.0}, what="no lead"))
    for axis in (0, 1):                                # the whole logo may still slide: put it on even numbers
        if d.levels[axis]:
            first = d.levels[axis][0][0]["e"]
            wanted.append(dict(e=expr((1, first), (-even(here(first)), {1: 1.0})), what="origin"))

    free, known = split(d.at)
    solved, states = solve(free, known, wanted, 0.1 * extent * k)
    d.at.update(solved)
    ends_done = {}
    for i, (a, b) in ends.items():                     # full round end: exactly half the new width
        sign = 1 if geom.dot(d.sides[a]["n"], d.sides[b]["n"]) > 0 else -1
        d.at[("r", i)] = ends_done[i] = abs(d.at[("c", a)] - sign * d.at[("c", b)]) / 2
    d.place()

    # ---- report rows: what was asked, what came out
    for label, old, new in d.angles:
        if abs(new - old) >= 0.05:
            rows.append(("angle", label, old, new, (geom.angle_name(new)[1] or "") if new % 90 else ""))
    state = {}
    for w, st in zip(wanted, states):
        if "size" in w:
            state.setdefault(id(w["size"]), []).append((w["size"], st))
    for s in seen:
        who = ", ".join(sorted({n for m in s["all"] for n in m["who"]}))
        got = [value_of(m, d.at) for m in s["all"]]
        for v in gl.distinct(got, 0.02):
            count = sum(abs(g - v) <= 0.02 for g in got)
            note = "" if geom.on_grid(v) else "off grid" if abs(v - s["new"]) <= 0.02 else "decided by the other sizes, off grid"
            rows.append((s["kind"], f"{who}" + (f" x{count}" if count > 1 else ""), s["v"], v, note))
    for n, g in enumerate(radius_groups):
        real = [i for i in g if not d.radii[i]["guide"]]
        for part, note in (([i for i in real if i in ends_done], "half the width"), ([i for i in real if i not in ends_done], chosen[n][1])):
            if part:
                names = ", ".join(sorted({d.radii[i]["label"] for i in part}))
                rows.append(("radius", names, before[("r", part[0])], d.at[("r", part[0])], note))
    for m in measures:
        if m["letters"]:
            rows.append(("letter gap", " to ".join(m["who"]), m["v"], value_of(m, d.at), "set these with spacing.py"))
    for w in wanted:
        if "span" in w and w["span"][3]:
            label, v, _, _ = w["span"]
            got = value(w["e"], d.at) + w["span"][2]
            pair = geom.sum_of_two(got) if not geom.on_grid(got) else None
            rows.append(("length", label, v, got, "" if geom.on_grid(got) else f"{pair[0]} + {pair[1]}" if pair else "free length"))
    rows = list(dict.fromkeys((a, b, round(c, 2), round(e, 2), f) for a, b, c, e, f in rows))

    out = finish(spec, d, old_shapes, before, k)
    moved = outline_shift(old_shapes, out["shapes"])
    final = gl.sizes_of(out["shapes"], [gl.render_shape(s, []) for s in out["shapes"]], out_box(out))
    owner = {frozenset(m["who"]) for m in measures if m["letters"]}
    left = [v for kind in ("thickness", "gap") for v in gl.distinct(
        [m[1] for m in final["pairs"] if m[0] == kind and frozenset(map(str, m[2:])) not in owner], 0.05)]
    left += final["corner"] + final["circle"] + final["ellipse"]
    off = gl.distinct([v for v in left if not geom.on_grid(v) and round(v, 2) not in final["derived"]], 0.05)
    if off:
        warnings.append("still off the grid: " + ", ".join(gl.n2(v) for v in off)
                        + f" (no token within {tolerance:g}%, or decided by the other sizes); change them by hand or raise --tolerance")
    odd = gl.distinct([v for v in left if not geom.is_even(v)], 0.05)
    if odd:
        warnings.append("not even: " + ", ".join(gl.n2(v) for v in odd) + ("; a full round end needs a width of "
                        + ", ".join(map(str, geom.ROUND_WIDTHS[3:10])) if ends else ""))
    if len(final["families"]) > 2:
        warnings.append("more than two corner radii: " + ", ".join(gl.n2(min(f)) for f in final["families"]))
    for s in out["shapes"]:
        gl.render_shape(s, warnings)
    dropped = [w["what"] for w, st in zip(wanted, states) if st == "conflict" and "what" in w]
    if dropped:
        warnings.append("relations that no longer fit: " + ", ".join(sorted(set(dropped))))
    kept = {}
    for r in relations:
        kept[r["what"]] = kept.get(r["what"], 0) + 1
    return dict(spec=out, rows=rows, warnings=warnings, scale=k, luck=chance, moved=moved, relations=kept,
                off=off, chance=geom.chance_on_grid(tolerance / 100), sizes=len(sizes))


def measure(m, new):
    """The equation 'this measure is new'."""
    if m["pair"]:
        return dict(pair=m["pair"], e=expr((1, m["e"]), (m["sign"] * new, {1: 1.0})))
    return dict(e=expr((1, m["e"]), (-new, {1: 1.0})))


def value_of(m, at):
    if m["pair"]:
        d = math.dist((at[m["pair"][0]], at[m["pair"][1]]), (at[m["pair"][2]], at[m["pair"][3]]))
        return m["sign"] * (d - value(m["e"], at))
    return value(m["e"], at)


# ---------------------------------------------------------------- the rest of the spec
def out_box(spec):
    return gl.bbox([p for s in spec["shapes"] for p in gl.render_shape(s, [])["outline"]])


def outline_shift(old, new):
    """(largest distance between the old and new outline, where), after sliding one over the other."""
    def spread(shape):
        out = []
        for poly in [r["outline"]] + r["holes"] if (r := gl.render_shape(shape, [])) else []:
            for a, b in zip(poly, poly[1:] + poly[:1]):
                n = max(1, math.ceil(math.dist(a, b) / 8))
                out += [(a[0] + (b[0] - a[0]) * i / n, a[1] + (b[1] - a[1]) * i / n) for i in range(n)]
        return out
    old, new = [spread(s) for s in old], [spread(s) for s in new]
    boxes = [gl.bbox([p for s in sets for p in s]) for sets in (old, new)]
    slide = [((boxes[1][a] + boxes[1][a + 2]) - (boxes[0][a] + boxes[0][a + 2])) / 2 for a in (0, 1)]
    worst = (0.0, (0, 0))
    for a, b in zip(old, new):
        a = [(p[0] + slide[0], p[1] + slide[1]) for p in a]
        for one, two in ((a, b), (b, a)):
            segments = list(zip(two, two[1:] + two[:1]))
            for p in one[::3]:
                q = min(range(len(two)), key=lambda i: (two[i][0] - p[0]) ** 2 + (two[i][1] - p[1]) ** 2)
                off = min(to_segment(p, *segments[i]) for i in (q - 1, q))
                worst = max(worst, (off, p))
    return worst


def to_segment(p, a, b):
    d = geom.sub(b, a)
    length = geom.dot(d, d)
    t = max(0.0, min(1.0, geom.dot(geom.sub(p, a), d) / length)) if length else 0.0
    return math.dist(p, geom.add(a, geom.mul(d, t)))


def tidy(v):
    """Two decimals, and no 67.999999 for 68."""
    return round(v) if abs(v - round(v)) < 1e-6 else round(v, 4)


def finish(spec, d, old_shapes, before, k):
    """The solved numbers as a spec, with overlays, guides, levels and the reference image moved along."""
    out = d.spec
    anchors = []                                       # (measured place x k, new place)
    for (sid, old), (_, new) in zip(walk(old_shapes), walk(out["shapes"])):
        anchors += list(zip(old.get("points", []), new.get("points", [])))
        if "center" in old:
            anchors.append((old["center"], new["center"]))

    def move(p):
        """Follow the nearby corners and centres (weights 1/distance^2); on one of them, go where it goes."""
        p = (p[0] * k, p[1] * k)
        total, shift = 0.0, [0.0, 0.0]
        for a, b in anchors:
            gap = math.dist(a, p)
            if gap < 0.02:
                return [tidy(b[0]), tidy(b[1])]
            w = 1 / gap ** 2
            total += w
            shift = [shift[i] + w * (b[i] - a[i]) for i in (0, 1)]
        return [round(p[i] + shift[i] / total, 2) for i in (0, 1)]

    def along(axis, v):
        """Where a horizontal or vertical line goes: with the level it lies on, else between its neighbours."""
        marks = sorted((mean([value(l["e"], before) for l in g]), value(g[0]["e"], d.at)) for g in d.levels[axis])
        v *= k
        if not marks:
            return tidy(v)
        near = min(marks, key=lambda m: abs(m[0] - v))
        if abs(near[0] - v) <= d.slop:
            return tidy(near[1])
        for (a, na), (b, nb) in zip(marks, marks[1:]):
            if a < v < b:
                return round(na + (nb - na) * (v - a) / (b - a), 2)
        return round(v + near[1] - near[0], 2)

    def on_sides(p):
        """A point drawn on one or two sides stays on them (an overlay's edge, a guide)."""
        spot = (p[0] * k, p[1] * k)
        hits = []
        for i, s in enumerate(d.sides):
            if abs(geom.dot(s["n"], spot) - before[("c", i)]) <= d.slop and not any(
                    abs(geom.cross(s["d"], d.sides[j]["d"])) < 0.05 for j in hits):
                hits.append(i)
        if len(hits) >= 2:
            a, b = (d.sides[i] for i in hits[:2])
            return [tidy(v) for v in geom.intersect_lines(geom.mul(a["n"], d.at[("c", hits[0])]), a["d"],
                                                           geom.mul(b["n"], d.at[("c", hits[1])]), b["d"])]
        q = move(p)
        if hits:
            s = d.sides[hits[0]]
            off = d.at[("c", hits[0])] - geom.dot(s["n"], q)
            q = [round(q[0] + s["n"][0] * off, 3), round(q[1] + s["n"][1] * off, 3)]
        return q

    for _, s in walk(out["shapes"]):
        if "points" in s:
            s["points"] = [[tidy(v) for v in p] for p in s["points"]]
            s["radii"] = [tidy(r) for r in s["radii"]]
            s["radii"] = s["radii"][0] if len(set(s["radii"])) == 1 else s["radii"]
        elif s.get("radii"):
            s["radii"] = tidy(s["radii"])
        if "center" in s:
            s["center"] = [tidy(v) for v in s["center"]]
        for key in ("r", "inner", "lead", "rx", "ry"):
            if key in s:
                s[key] = tidy(s[key])
        if s.get("overlay"):
            s["overlay"]["points"] = [on_sides(p) for p in s["overlay"]["points"]]
        if isinstance(s.get("fill"), dict):
            s["fill"].update({key: move(s["fill"][key]) for key in ("from", "to") if key in s["fill"]})
    con = out.get("construction", {})
    if "circles" in con:
        con["circles"] = [[tidy(v) for v in (*g["center"], g["r"])] for g in d.guides]
    if "lines" in con:
        con["lines"] = [on_sides(a[:2]) + on_sides(a[2:]) for a in con["lines"]]
    if "ellipses" in con:
        con["ellipses"] = [move(c[:2]) + [geom.nearest_size(v * k) for v in c[2:4]] + c[4:] for c in con["ellipses"]]
    if out.get("levels"):
        out["levels"] = {name: along(1, v) for name, v in out["levels"].items()}
    if out.get("rings"):
        out["rings"] = {"center": move(out["rings"]["center"]), "radii": [geom.nearest_size(r * k) for r in out["rings"]["radii"]]}
    if out.get("square_grid"):
        grid = out["square_grid"]
        if grid.get("unit"):
            grid["unit"] = geom.nearest_size(grid["unit"] * k)
        if grid.get("origin"):
            grid["origin"] = [along(0, grid["origin"][0]), along(1, grid["origin"][1])]
    if out.get("wordmark"):
        for key in ("cap_height", "gap"):
            if out["wordmark"].get(key):
                out["wordmark"][key] = geom.nearest_size(out["wordmark"][key] * k)
    for key in ("clear_space",):
        if out.get(key):
            out[key] = even(out[key] * k)
    if out.get("reference") and anchors:               # keep the image under the new outline
        ref = out["reference"]
        for axis, key, size in ((0, "x", "width"), (1, "y", "height")):
            ref[key] = round(ref.get(key, 0) * k + mean([b[axis] - a[axis] for a, b in anchors]), 2)
            ref[size] = round(ref[size] * k, 2)
    out.pop("trace", None)                             # trace is for exact copies; off-grid sizes must keep warning
    return out


# ---------------------------------------------------------------- report
def report(result, tolerance):
    rows, box = result["rows"], out_box(result["spec"])
    extent = max(box[2] - box[0], box[3] - box[1])
    sized = [r for r in rows if r[0] in ("thickness", "gap", "radius")]
    worst = max(sized, key=lambda r: abs(pct(r[3], r[2])), default=None)
    off, spot = result["moved"]
    lines = ["# Snap report", "",
             f"- Scale applied to the measurement: {result['scale']:.4f}. Everything below is after that scale.",
             f"- The outline moved at most {off:.1f} units ({off / extent * 100:.1f}% of the logo), near ({spot[0]:.0f}, {spot[1]:.0f})."]
    lines.append("- The sizes come from the original drawing, so the grid-first rule is weaker here: the grid "
                 "corrected this logo, it did not decide its shape.")
    if worst and abs(pct(worst[3], worst[2])) >= 0.05:
        lines.append(f"- Largest size change: {worst[0]} {worst[1]}, {worst[2]:g} to {worst[3]:g} ({pct(worst[3], worst[2]):+.1f}%).")
    lines.append("- Off the grid: " + (", ".join(gl.n2(v) for v in result["off"]) if result["off"] else "none") + ".")
    if result["relations"]:
        lines.append("- Kept exact: " + "; ".join(f"{k} ({v})" if v > 1 else k for k, v in sorted(result["relations"].items())) + ".")
    if result["luck"] is not None:
        few = result["luck"]
        verdict = ("the original was probably drawn on such a grid" if few <= 0.05 else
                   "no sign that the original was drawn on a golden grid; the grid is new, not recovered" if few > 0.2 else
                   "weak evidence for a golden grid in the original")
        lines.append(f"- Was it golden already? Random logos with {result['sizes']} sizes fit this well in {few:.0%} of cases: {verdict}. "
                     f"(A single random size is within {tolerance:g}% of a token {result['chance']:.0%} of the time.)")
    lines += ["", "| Size | Where | Measured | Grid | Difference | Note |", "|---|---|---:|---:|---:|---|"]
    for kind, label, old, new, note in rows:
        change = f"{new - old:+.2f}°" if kind == "angle" else f"{pct(new, old):+.1f}%"
        lines.append(f"| {kind} | {label} | {old:g} | {new:g} | {change} | {note} |")
    if result["warnings"]:
        lines += ["", "## Warnings", ""] + [f"- {w}" for w in result["warnings"]]
    return "\n".join(lines) + "\n"


# ---------------------------------------------------------------- selftest
def selftest():
    checks, rnd, phi = 0, random.Random(3), geom.PHI

    def ok(cond, what):
        nonlocal checks
        if not cond:
            raise AssertionError(what)
        checks += 1

    def shaken(spec, amount, k=1.0):
        """The spec as someone would read it off an image: every number wrong by up to amount, then scaled."""
        j = lambda v: (v + rnd.uniform(-amount, amount)) * k
        out = copy.deepcopy(spec)
        for _, s in walk(out["shapes"]):
            if "points" in s:
                s["points"] = [[j(v) for v in p] for p in s["points"]]
                s["radii"] = [j(r) if r else 0 for r in as_list(s)]
            else:
                s["center"] = [j(v) for v in s["center"]]
                for key in ("r", "inner", "lead", "rx", "ry", "radii"):
                    if s.get(key):
                        s[key] = j(s[key])
        return out

    # the solver: closest point on the constraints, implied and contradicting rows
    x, st = solve({("x", 0): 3.0, ("y", 0): 5.0}, {("r", 0): 2.0}, [
        dict(e={("x", 0): 1.0, ("y", 0): 1.0, 1: -4.0}), dict(e={("x", 0): 2.0, ("y", 0): 2.0, 1: -8.0}),
        dict(e={("x", 0): 1.0, ("y", 0): 1.0, 1: -5.0})], 100)
    ok(abs(x[("x", 0)] - 1) < 1e-9 and abs(x[("y", 0)] - 3) < 1e-9 and st == ["set", "implied", "conflict"], (x, st))
    x, _ = solve({("x", 0): 0.0, ("y", 0): 0.0, ("x", 1): 200.0, ("y", 1): 70.0}, {("r", 0): 110.0, ("r", 1): 42.0}, [
        dict(e={("x", 0): 1.0}), dict(e={("y", 0): 1.0}), dict(e={("y", 1): 1.0, 1: -68.0}),
        dict(pair=(("x", 0), ("y", 0), ("x", 1), ("y", 1)), e={("r", 0): 1.0, ("r", 1): 1.0})], 100)
    ok(abs(math.hypot(x[("x", 1)], x[("y", 1)]) - 152) < 1e-6 and abs(x[("y", 1)] - 68) < 1e-9, f"tangent circles {x}")

    circle = lambda i, x, y, r, *holes: dict(id=i, type="circle", center=[x, y], r=r,
                                             holes=[dict(type="circle", center=[x, y], r=h) for h in holes])
    letter = {"shapes": [{"id": "stem", "points": [[0, 0], [68, 0], [68, 356], [0, 356]], "radii": 10},
                         circle("bowl", 110, 246, 110, 42)]}
    for _ in range(40):                              # a letter b, read with errors, at any scale
        k = rnd.uniform(0.9, 1.1)
        r = snap(shaken(letter, 1.0, k), scale=1 / k)
        stem, bowl = r["spec"]["shapes"]
        w = [max(p[a] for p in stem["points"]) - min(p[a] for p in stem["points"]) for a in (0, 1)]
        ok(w == [68, 356], f"stem {w}")
        ok((bowl["r"], bowl["holes"][0]["r"]) == (110, 42) and bowl["center"] == bowl["holes"][0]["center"], f"bowl {bowl}")
        ok(abs(bowl["center"][0] - 110 - min(p[0] for p in stem["points"])) < 1e-6
           and abs(bowl["center"][1] + 110 - max(p[1] for p in stem["points"])) < 1e-6, "bowl sits on the stem's side and foot")
        ok(not r["off"] and not r["warnings"], r["warnings"])
    ok(abs(snap(copy.deepcopy(letter))["scale"] - 1) < 0.01, "exact spec keeps its scale")

    # a slanted band: golden angle, parallel sides, perpendicular thickness
    a = math.atan(phi)
    run, wide = 288 / math.tan(a), 68 / math.sin(a)
    band = {"shapes": [{"id": "band", "points": [[run, 0], [run + wide, 0], [wide, 288], [0, 288]], "radii": 10}]}
    for _ in range(40):
        p = snap(shaken(band, 2.0), scale=1.0)["spec"]["shapes"][0]["points"]
        deg = [math.degrees(math.atan2(p[i][1] - p[j][1], p[i][0] - p[j][0])) % 180 for i, j in ((0, 3), (1, 2))]
        ok(all(abs(v - 180 + math.degrees(a)) < 0.01 for v in deg), f"band angles {deg}")
        ok(abs((p[1][0] - p[0][0]) * math.sin(a) - 68) < 0.01 and abs(p[2][1] - p[1][1] - 288) < 1e-3, f"band {p}")

    # point symmetry survives: a Z of two bars and a slanted band, turned onto itself by half a turn
    z = [[0, 0], [288, 0], [288, 68], [110, 288], [288, 288], [288, 356], [0, 356], [0, 288], [178, 68], [0, 68]]
    for _ in range(25):
        r = snap({"shapes": shaken({"shapes": [{"id": "z", "points": z, "radii": 10}]}, 1.0)["shapes"]}, scale=1.0)
        p = r["spec"]["shapes"][0]["points"]
        q = [(p[0][i] + p[5][i]) / 2 for i in (0, 1)]
        ok(all(abs(p[i][a] + p[(i + 5) % 10][a] - 2 * q[a]) < 1e-3 for i in range(10) for a in (0, 1)), f"symmetry lost: {p}")
        ok(any("point symmetry" in w for w in r["relations"]), r["relations"])

    # circles that touch keep touching, inside and outside
    chain = {"shapes": [circle("a", 0, 0, 110), circle("b", 152 * math.cos(0.6), 152 * math.sin(0.6), 42)]}
    for _ in range(25):
        s = snap(shaken(chain, 0.8), scale=1.0)["spec"]["shapes"]
        ok(abs(math.dist(s[0]["center"], s[1]["center"]) - 152) < 1e-3 and (s[0]["r"], s[1]["r"]) == (110, 42), f"touch {s}")

    # a full round end stays full; a thickness that has no token keeps its even value and says so
    r = snap({"shapes": [{"id": "pill", "points": [[0, 0], [66, 0], [66, 300], [0, 300]], "radii": 33}]}, scale=1.0)
    p = r["spec"]["shapes"][0]
    ok(p["points"][1][0] - p["points"][0][0] == 68 and p["radii"] == 34, f"round end {p}")
    r = snap({"shapes": [{"id": "bar", "points": [[0, 0], [75, 0], [75, 356], [0, 356]]}]}, scale=1.0)
    ok(r["off"] == [76] and r["warnings"], f"75 has no token within 6%: {r['off']} {r['warnings']}")
    # a ring whose wall and radius are tokens: the inner radius follows and is named
    r = snap({"shapes": [circle("o", 0, 0, 177, 151)]}, scale=1.0)
    s = r["spec"]["shapes"][0]
    ok((s["r"], s["holes"][0]["r"]) == (178, 152) and not r["off"], f"ring {s} {r['off']}")
    # concentric corners of a bent band
    bent = {"shapes": [{"id": "l", "points": [[0, 0], [288, 0], [288, 68], [68, 68], [68, 288], [0, 288]],
                        "radii": [110, 0, 0, 42, 0, 0]}]}
    for _ in range(25):
        s = snap(shaken(bent, 1.0), scale=1.0)["spec"]["shapes"][0]
        ok(s["radii"] == [110, 0, 0, 42, 0, 0], f"bend {s['radii']}")
    # arcs, ellipses, levels and guides go through; the ellipse rule is checked like every size
    mix = {"shapes": [{"id": "a", "type": "arc", "center": [200, 200], "r": 113, "inner": 41, "from": 0, "to": 128,
                       "lead": 215, "radii": 11},
                      {"id": "e", "type": "ellipse", "center": [420, 200], "rx": 57, "ry": 33},
                      {"id": "t", "points": [[520, 90], [640, 313], [480, 313]], "radii": [9, 11, 10]}],
           "levels": {"x": 90, "baseline": 313}, "rings": {"center": [200, 200], "radii": [70, 112]},
           "construction": {"circles": [[200, 200, 113]], "lines": [[0, 313, 640, 313]]}}
    r = snap(mix, tolerance=8)
    s = r["spec"]
    ok(all(geom.on_grid(v) for v in (s["shapes"][0]["r"], s["shapes"][0]["inner"], s["shapes"][1]["rx"], s["shapes"][1]["ry"])), s)
    ok(s["construction"]["circles"][0][:2] == s["shapes"][0]["center"] and s["construction"]["circles"][0][2] == s["shapes"][0]["r"], s)
    ok(s["levels"]["baseline"] == s["shapes"][2]["points"][1][1] == s["construction"]["lines"][0][1], s)
    ok("| radius |" in report(r, 8), "report")
    ok("grid-first rule is weaker" in report(r, 8), "the report says which rule gave way")
    # a slanted bar with full round ends keeps square ends; a snapped logo is not snapped again
    a = math.radians(51.83)
    u, n = (math.cos(a), math.sin(a)), (-math.sin(a), math.cos(a))
    rod = {"shapes": [{"id": "rod", "radii": 34, "points": [
        [400 + u[0] * s + n[0] * t, 300 + u[1] * s + n[1] * t] for s, t in ((0, 0), (288, 0), (288, 68), (0, 68))]}]}
    for _ in range(10):
        r = snap(shaken(rod, 0.8))
        p = r["spec"]["shapes"][0]
        side = [geom.sub(p["points"][(i + 1) % 4], p["points"][i]) for i in range(4)]
        ok(abs(geom.dot(side[0], side[1])) < 1 and abs(p["radii"] * 2 - geom.norm(side[1])) < 0.01, f"rod {p}")
        ok(not r["warnings"], r["warnings"])
    for spec in (letter, band, bent, {"shapes": [{"id": "z", "points": z, "radii": 10}]}, chain):
        one = snap(shaken(spec, 0.8))
        two = snap(copy.deepcopy(one["spec"]))
        ok(abs(two["scale"] - 1) < 1e-9 and two["moved"][0] < 0.5, f"second snap: {two['scale']} {two['moved']}")
    # the honest sentence: a golden logo stands out, a random one does not
    grid = [(v, 1, None) for v in (10, 26, 42, 68, 110, 178, 110, 68)]
    ok(luck(grid, 1.0, True) <= 0.05, "tokens are recognised")
    fair = [luck([(rnd.uniform(20, 300), 1, None) for _ in range(8)], 1.0, True) for _ in range(12)]
    ok(sum(v > 0.05 for v in fair) >= 9, f"random sizes are not called golden: {fair}")
    print(f"selftest: all {checks} checks passed")


def main():
    if sys.argv[1:2] == ["selftest"]:
        return selftest()
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("spec")
    ap.add_argument("--out", required=True)
    ap.add_argument("--tolerance", type=float, default=6.0, help="largest size change in percent (default 6)")
    ap.add_argument("--scale", default="auto", help='"auto" (default) or a factor applied before snapping')
    ap.add_argument("--noise", type=float, help="reading error in units (default 0.8%% of the shorter side): "
                                                "places closer than this are taken as one")
    args = ap.parse_args()
    with open(args.spec, encoding="utf-8") as fh:
        spec = json.load(fh)
    result = snap(spec, args.tolerance, None if args.scale == "auto" else float(args.scale), args.noise)
    out = result["spec"]
    os.makedirs(args.out, exist_ok=True)
    ref = out.get("reference")
    if ref and not os.path.isabs(ref["image"]):
        source = os.path.join(os.path.dirname(os.path.abspath(args.spec)), ref["image"])
        ref["image"] = os.path.relpath(source, os.path.abspath(args.out))
    with open(os.path.join(args.out, "snapped.json"), "w", encoding="utf-8") as fh:
        json.dump(out, fh, indent=1)
    text = report(result, args.tolerance)
    with open(os.path.join(args.out, "snap-report.md"), "w", encoding="utf-8") as fh:
        fh.write(text)
    print(text)
    print("written: snapped.json, snap-report.md")


if __name__ == "__main__":
    main()
