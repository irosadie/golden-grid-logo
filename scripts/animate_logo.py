#!/usr/bin/env python3
"""Animate a finished logo from the same JSON spec that drew it.

Usage: python3 animate_logo.py spec.json --out OUTDIR [--motion bloom] [--guides] [--dark "#0F172A"]
                                         [--no-video] [--no-look] [--size 1080]
       python3 animate_logo.py selftest [--browser]

Writes  logo-animated.svg, logo-animated-dark.svg   play once, then rest on exactly logo.svg
        logo-loop.svg, logo-loop-dark.svg           repeat without a jump
        logo-loop.mp4, logo-loop-dark.mp4           when Chrome (or Edge, Chromium) and ffmpeg are found
        motion-frames.png                           frames to look at before delivering (needs Chrome)

Every part is born from the circle, bar or centre it was constructed from, and each frame is a
drawing made by golden_logo.py with other numbers. The moves:

  drop     a bar falls in as a ball of its own thickness, lands, and springs up into the bar
  stretch  a bar grows out of that ball where it stands
  grow     a circle or ring grows from the point where it touches the rest; its hole opens after it
  open     an ellipse opens like an eye
  sweep    an arc is drawn along its own circle, stem ("lead") first
  pour     a ribbon or bent letter fills from its outer tip along its own middle line
  bloom    any shape: its corner circles appear as dots, then widen until they fill it

Optional spec block (everything has a default):
  "motion": {"parts": {"stem": "drop", "ring": "grow"},     # move per shape id
             "order": ["stem", "ring"],                     # default: elements left to right, then spec order
             "guides": true,                                # draw the construction circles first
             "hold": 1.1,                                   # seconds the loop rests on the logo
             "dark": {"background": "#0F172A", "fills": {"#0F172A": "#F8FAFC"}}}
"""
import argparse
import colorsys
import copy
import heapq
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from xml.sax.saxutils import escape

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import geom  # noqa: E402
import golden_logo as gl  # noqa: E402
import spacing  # noqa: E402

FPS = 60
BEATS = (0.42, 0.26, 0.16, 0.10, 0.06)      # seconds between parts, the token chain in hundredths
FALL, SQUASH = 0.46, 0.12
SETTLE = 0.40                               # the last part of a move: what is left of the spring fades out
DARK, PALE = "#0F172A", "#F8FAFC"
SPRINGS = {"drop": ((1.55, 0.58), (1.90, 0.52)), "stretch": ((1.55, 0.58), (1.90, 0.52)),   # (swings per second,
           "grow": ((1.45, 0.58), (1.60, 0.54)), "open": ((1.90, 0.66), (1.45, 0.54)),      # damping) of the
           "sweep": ((1.25, 0.80),), "bloom": ((2.20, 0.60),)}                              # two sizes
MOVES = ("drop", "stretch", "grow", "open", "sweep", "pour", "bloom")


# ---------------------------------------------------------------- easing
def spring(t, f, z):
    """0 to 1 with overshoot: f swings per second, z damping (below 1)."""
    if t <= 0:
        return 0.0
    w = 2 * math.pi * f
    d = w * math.sqrt(1 - z * z)
    return 1 - math.exp(-z * w * t) * (math.cos(d * t) + z * w / d * math.sin(d * t))


def clamp(x):
    return max(0.0, min(1.0, x))


def smooth(x):
    x = clamp(x)
    return x * x * (3 - 2 * x)


def smoother(x):
    """Like smooth, with no kick at either end."""
    x = clamp(x)
    return x * x * x * (x * (6 * x - 15) + 10)


def leave(x):
    """1 to 0: swells a little, then shrinks and arrives at nothing without a snap."""
    x = clamp(x)
    return (1 - smoother(x)) * (1 + 0.16 * math.sin(math.pi * smooth(x)))


def mix(a, b, k):
    return a + (b - a) * k


# ---------------------------------------------------------------- geometry of a moving shape
def fit_radii(points, radii):
    """The radii, scaled down together when the sides are too short for them."""
    n = len(points)
    need = []
    for i in range(n):
        a, b = geom.sub(points[i - 1], points[i]), geom.sub(points[(i + 1) % n], points[i])
        th = abs(math.atan2(geom.cross(a, b), geom.dot(a, b)))
        need.append(radii[i] / math.tan(th / 2) if th > 1e-6 else 0.0)
    k = 1.0
    for i in range(n):
        length, wanted = math.dist(points[i], points[(i + 1) % n]), need[i] + need[(i + 1) % n]
        if wanted > length + 0.01:
            k = min(k, length / wanted)
    return radii if k == 1.0 else [r * k for r in radii]


def as_list(shape):
    r = shape.get("radii", 0)
    return list(r) if isinstance(r, list) else [r] * len(shape["points"])


def scaled(shape, anchor, k, hole=1.0):
    """The shape enlarged k times about an anchor; its holes also by `hole`, about their own centres.
    A circle that touches a line through the anchor keeps touching it at every k."""
    at = lambda p: [anchor[0] + (p[0] - anchor[0]) * k, anchor[1] + (p[1] - anchor[1]) * k]

    def one(s, k):
        s = dict(s)
        if "points" in s:
            s["points"] = [at(p) for p in s["points"]]
            s["radii"] = [r * k for r in as_list(s)]
        else:
            s["center"] = at(s["center"])
            for key in ("r", "inner", "lead", "radii", "rx", "ry"):
                if s.get(key):
                    s[key] = s[key] * k
        return s
    out = one(shape, k)
    out["holes"] = []
    for h in shape.get("holes", []):
        s = one(h, k)
        if hole != 1.0:
            c = s["center"] if "center" in s else middle(gl.bbox(s["points"]))
            s = scaled(dict(s, holes=[]), c, hole)
        out["holes"].append(s)
    return out


def middle(box):
    return ((box[0] + box[2]) / 2, (box[1] + box[3]) / 2)


def bar_frame(points):
    """dict(foot, axis, length, width) of a four-sided bar, or None for any other polygon."""
    if len(points) != 4:
        return None
    sides = [geom.sub(points[(i + 1) % 4], points[i]) for i in range(4)]
    k = max(range(4), key=lambda i: geom.norm(sides[i]))
    if geom.norm(sides[k]) < 1e-6:
        return None
    u = geom.unit(sides[k])
    opposite = sides[(k + 2) % 4]
    if geom.norm(opposite) < 1e-6 or abs(geom.cross(u, geom.unit(opposite))) > 0.03:
        return None                                     # the long sides are not parallel
    if u[1] > 0.02 or (abs(u[1]) <= 0.02 and u[0] < 0):
        u = (-u[0], -u[1])                              # upwards, or left to right
    v = geom.perp(u)
    along, across = [geom.dot(p, u) for p in points], [geom.dot(p, v) for p in points]
    length, width, m = max(along) - min(along), max(across) - min(across), (max(across) + min(across)) / 2
    if width < 1e-6 or length < 1.42 * width:
        return None
    foot = geom.add(geom.mul(u, min(along)), geom.mul(v, m))
    return dict(foot=foot, axis=u, length=length, width=width)


def bar_at(shape, bar, lift, su, sv, lean):
    """The bar with su of its length and sv of its width, lifted along its axis and tilted about its foot."""
    u, v, foot = bar["axis"], geom.perp(bar["axis"]), bar["foot"]
    pts = []
    for p in shape["points"]:
        d = geom.sub(p, foot)
        q = geom.add(foot, geom.add(geom.mul(u, geom.dot(d, u) * su + lift), geom.mul(v, geom.dot(d, v) * sv)))
        pts.append(geom.rotate(q, lean, foot))
    ball = min(bar["length"] * su, bar["width"] * sv) / 2       # fully round: half of the shorter size
    born = bar["width"] / bar["length"]
    k = smooth((su - born) / (0.42 * (1 - born)))               # corners reach their own radius early
    radii = [ball if r >= 0.49 * bar["width"] else mix(ball, r, k) for r in as_list(shape)]
    return dict(shape, points=pts, radii=fit_radii(pts, radii))


def bar_path(shape, bar, lift, su, sv, lean):
    """The moving bar as a path. While it is a ball its corners are elliptical, so it flattens and
    stretches like a ball; they turn into the bar's own corners as it gets longer."""
    u, v, foot = bar["axis"], geom.perp(bar["axis"]), bar["foot"]
    ends = [geom.dot(geom.sub(p, foot), u) for p in shape["points"]]
    if any(0.01 * bar["length"] < e < 0.99 * bar["length"] for e in ends):      # slanted ends
        return motion_path(bar_at(shape, bar, lift, su, sv, lean))
    h, w = bar["length"] * su, bar["width"] * sv
    own = as_list(shape)
    ball = 1 - smooth((h / w - 1) / 1.4)
    turn = math.degrees(math.atan2(v[1], v[0])) + lean
    at = lambda along, across: geom.rotate(geom.add(foot, geom.add(geom.mul(u, along + lift), geom.mul(v, across))), lean, foot)
    corners = []
    for p, r in zip(shape["points"], own):
        d = geom.sub(p, foot)
        top, side = geom.dot(d, u) > bar["length"] / 2, 1 if geom.dot(d, v) > 0 else -1
        r = min(w, h) / 2 if r >= 0.49 * bar["width"] else min(r, w / 2, h / 2)
        corners.append((top, side, mix(r, w / 2, ball), mix(r, h / 2, ball)))
    order = [next(c for c in corners if c[:2] == k) for k in ((False, -1), (True, -1), (True, 1), (False, 1))]
    sweep = 1 if geom.cross(u, v) > 0 else 0
    out = []
    for k, (top, side, rx, ry) in enumerate(order):
        end, inward = (h, h - ry) if top else (0.0, ry)
        flat, upright = at(end, side * (w / 2 - rx)), at(inward, side * w / 2)
        first, last = (flat, upright) if k in (0, 2) else (upright, flat)
        out.append(f"{'L' if k else 'M'}{first[0]:.4f} {first[1]:.4f}"
                   f"A{rx:.4f} {ry:.4f} {turn:.4f} 0 {sweep} {last[0]:.4f} {last[1]:.4f}")
    return "".join(out) + "Z"


def motion_path(shape):
    """A frame as a path of short arcs. A half circle must not be written as one arc here: its centre
    follows from the end points, and rounding them by 0.1 would push it several units aside."""
    return gl.render_shape(shape, [], fine=True)["d"]


def arc_at(shape, p, backwards):
    """The first p of an arc, measured along its middle line, stem first."""
    if p == 1.0:
        return shape
    r, inner = shape["r"], shape["inner"]
    a0, a1, lead, wall = math.radians(shape["from"]), math.radians(shape["to"]), shape.get("lead", 0), r - inner
    mid = (r + inner) / 2
    total = lead + mid * (a1 - a0)
    run = max(total * p, wall * 0.02)
    k = min(shape.get("radii", 0), wall / 2)
    if lead and run <= lead + mid * 0.02:       # still on the straight stem
        cx, cy = shape["center"]
        out, fwd = (math.cos(a0), math.sin(a0)), (-math.sin(a0), math.cos(a0))
        at = lambda rad, s: [cx + rad * out[0] + fwd[0] * s, cy + rad * out[1] + fwd[1] * s]
        pts = [at(r, -lead), at(r, min(0.0, run - lead)), at(inner, min(0.0, run - lead)), at(inner, -lead)]
        return dict(id=shape.get("id"), points=pts, radii=fit_radii(pts, [k] * 4))
    sweep = min((run - lead) / mid, a1 - a0 + math.radians(4), math.radians(356))
    s = math.sin(min(sweep * 0.98, math.pi / 2) / (1 if lead else 2))
    k = min(k, inner * s / (1 - s) if s < 0.999 else k)         # both corners of an end have to fit
    frm, to = (a1 - sweep, a1) if backwards else (a0, a0 + sweep)
    return dict(shape, **{"from": math.degrees(frm), "to": math.degrees(to), "radii": k})


# ---------------------------------------------------------------- the parts and their moves
class Part:
    """One shape with its move. state(t) gives the shape to draw at time t, or None when it is not there."""

    def __init__(self, i, shape, rendered):
        self.i, self.shape, self.r = i, shape, rendered
        self.id = shape.get("id", f"shape{i}")
        self.box = gl.bbox(rendered["outline"])
        self.anchor, self.backwards, self.lean = middle(self.box), False, None
        self.kind, self.move, self.start, self.leave = gl.shape_kind(shape), None, 0.0, None
        self.bar = bar_frame(shape["points"]) if self.kind == "polygon" else None
        self.pair = None                    # (lower part, upper part) when this is their overlap
        self.dots = []                      # bloom: (centre, own radius, covering radius, delay 0..1)
        self.drop = 0.0
        self.spine = None                   # pour: (points of the middle line, brush radius)

    def allowed(self):
        plain = not self.shape.get("overlay")
        moves = ["bloom"]
        if plain and self.bar and not self.shape.get("holes"):
            moves += ["stretch"] + (["drop"] if self.bar["axis"][1] < -0.98 else [])
        if plain and self.kind == "arc" and not self.shape.get("holes"):
            moves.append("sweep")
        if plain and self.kind == "ellipse":
            moves.append("open")
        if self.kind == "polygon" and self.spine:
            moves.append("pour")
        return moves + (["grow"] if plain else [])

    def natural(self):
        a = self.allowed()
        if self.kind == "circle" and "grow" in a:
            return "grow"
        return next((m for m in ("stretch", "sweep", "open", "pour") if m in a), "bloom")

    @property
    def length(self):
        return {"drop": 2.10, "bloom": 1.52, "pour": 1.20}.get(self.move, 1.52)

    @property
    def exit(self):
        return {"drop": 0.94, "bloom": 0.76, "pour": 0.84}.get(self.move, 0.68)

    # channels are (size, second size, lift); at rest (1, 1, 0)
    def enter(self, u):
        one, two = (SPRINGS[self.move] * 2)[:2]
        if self.move == "drop":
            ball = self.bar["width"] / self.bar["length"]
            if u < FALL:
                k = u / FALL
                s = 1 + 0.20 * k
                return ball * s, 1 / s, self.drop * (1 - k * k)
            if u < FALL + SQUASH:
                k = math.sin((u - FALL) / SQUASH * math.pi / 2)
                return ball * mix(1.2, 0.62, k), mix(1 / 1.2, 1.32, k), 0.0
            u -= FALL + SQUASH
            return mix(ball * 0.62, 1, spring(u, *one)), mix(1.32, 1, spring(u, *two)), 0.0
        if self.move == "stretch":
            ball = self.bar["width"] / self.bar["length"]
            k = smooth(u / 0.26)                    # the ball is still growing when it starts to stretch
            return k * mix(ball, 1, spring(u - 0.10, *one)), k * mix(1.16, 1, spring(u - 0.10, *two)), 0.0
        if self.move == "grow":
            return spring(u, *one), spring(u - 0.26, *two), 0.0
        if self.move == "open":
            return spring(u, *one), spring(u - 0.16, *two), 0.0
        return spring(u, *one), 1.0, 0.0           # sweep

    def go(self, v):
        """The way out, v from 0 to 1."""
        if self.move in ("drop", "stretch"):
            ball = self.bar["width"] / self.bar["length"]
            if self.move == "drop":                 # crouches, then jumps out with one steady push
                if v < 0.5:
                    k = smoother(v / 0.5)
                    return mix(1, ball * 0.62, k), mix(1, 1.32, k), 0.0
                w = (v - 0.5) / 0.5
                k = smooth(w / 0.42)
                s = mix(0.62, 1.18, k)
                return ball * s, mix(1.32, 1 / 1.18, k), self.drop * 1.12 * (w * w * (1.7 - 0.7 * w))
            k, w = smooth(v / 0.62), 1 - smooth((v - 0.62) / 0.38)
            return mix(1, ball, k) * w, mix(1, 1.16, k) * w, 0.0
        if self.move == "grow":
            return leave(v / 0.98), 1 - smoother(v / 0.66), 0.0
        if self.move == "open":
            return 1 - smooth((v - 0.45) / 0.55), leave(v / 0.86), 0.0
        return 1 - smoother(v), 1.0, 0.0

    def phase(self, t):
        """('in', seconds) | ('rest', 0) | ('out', 0..1) | None"""
        if t < self.start or (self.leave is not None and t >= self.leave + self.exit):
            return None
        if self.leave is not None and t > self.leave:
            return "out", (t - self.leave) / self.exit
        return ("in", t - self.start) if t < self.start + self.length else ("rest", 0.0)

    def path(self, t, faults):
        """The frame at time t as path data, or None when the part is not there."""
        s = self.state(t)
        if s is None:
            return None
        gl.render_shape(s, faults, self.id)                 # says so when a radius does not fit
        return self.outline if isinstance(self.outline, str) else motion_path(s)

    def state(self, t):
        self.outline = None
        now = self.phase(t)
        if not now:
            return None
        lean = self.leaning(t)
        if now[0] == "rest" and not lean:
            if self.move in ("drop", "stretch"):
                self.outline = bar_path(self.shape, self.bar, 0.0, 1.0, 1.0, 0.0)
            return self.shape
        c = (1.0, 1.0, 0.0)
        if now[0] == "out":
            c = self.go(now[1])
        elif now[0] == "in":
            c = self.enter(now[1])
            k = smooth((now[1] - self.length + SETTLE) / SETTLE)
            c = tuple(mix(a, b, k) for a, b in zip(c, (1.0, 1.0, 0.0)))
        a, b, lift = c
        if self.move in ("drop", "stretch"):
            pose = (self.shape, self.bar, lift, max(a, 0.002), max(b, 0.002), lean)
            self.outline = bar_path(*pose)
            return bar_at(*pose)
        if self.move == "sweep":
            return self.along(max(a, 0.0))
        a = max(a, 0.002)
        if self.move == "open":
            b = max(b, 0.03)
            c, s = self.shape["center"], dict(self.shape)
            s["rx"], s["ry"] = s["rx"] * a, s["ry"] * a * b
            s["holes"] = [scaled(dict(h, holes=[]), c, a * clamp(b)) for h in self.shape.get("holes", [])]
            return s
        return scaled(self.shape, self.anchor, a, self.hole(a, b))

    def along(self, p):
        """An arc p of the way; its first piece, as long as the band is wide, swells from the tip."""
        s, tip = self.shape, self.shape["to" if self.backwards else "from"]
        wall, mid = s["r"] - s["inner"], (s["r"] + s["inner"]) / 2
        total = s.get("lead", 0) + mid * math.radians(s["to"] - s["from"])
        first = min(1.0, wall / total)
        if p >= first:
            return arc_at(s, p, self.backwards)
        out = geom.direction(tip)
        start = geom.add(tuple(s["center"]), geom.add(geom.mul(out, mid), geom.mul(geom.perp(out), -s.get("lead", 0))))
        return scaled(arc_at(s, first, self.backwards), start, max(p / first, 0.002))

    def hole(self, size, opened):
        """How far the hole is open, never wider than the wall allows while the outside still grows."""
        limit = 1.0
        for h in self.shape.get("holes", []):
            if self.kind == "circle" and gl.shape_kind(h) == "circle":
                room = self.shape["r"] - math.dist(self.shape["center"], h["center"])
                limit = max(1.0, min(1.25, 0.85 * room / h["r"]))
        return max(0.002, min(opened / size if opened < size else mix(1, opened / size, 0.5), limit))

    def leaning(self, t):
        """Degrees a bar gives way when a circle grows against it."""
        if not self.lean or t <= self.lean[0]:
            return 0.0
        u = t - self.lean[0]
        return 0.0 if u >= 1 else self.lean[1] * math.exp(-4.6 * u) * math.sin(3.1 * math.pi * u) * (1 - smooth((u - 0.7) / 0.3))

    def dot(self, j, t):
        """bloom: radius of dot j at time t."""
        now = self.phase(t)
        _, own, cover, late = self.dots[j]
        if not now:
            return 0.0
        if now[0] == "rest":
            return cover
        if now[0] == "in":
            u = now[1] - 0.42 * late
            return max(0.0, own * spring(u, *SPRINGS["bloom"][0])) + (cover - own) * smooth((u - 0.26) / 0.84)
        x = clamp((now[1] - 0.3 * (1 - late)) / 0.7)
        return mix(cover, own, smooth(x / 0.68)) * (1 - smooth((x - 0.68) / 0.32))


    def flow(self, t):
        """pour: how far the brush is, 0 to 1 while it fills and 1 to 2 while the shape drains the same way."""
        now = self.phase(t)
        if not now:
            return 0.0 if t < self.start + self.length else 2.0
        if now[0] == "in":
            x = now[1] / self.length
            return 1 - (1 - x) ** 2 * (1 + 0.6 * x)              # quick start, soft landing
        return 1.0 if now[0] == "rest" else 1 + now[1] ** 1.6


def samples(part, n=44):
    """Points of the shape itself (not of its holes), dense enough to check a cover."""
    x0, y0, x1, y1 = part.box
    step = max(x1 - x0, y1 - y0) / n
    pts = [p for ring in [part.r["outline"]] + part.r["holes"] for p in ring]
    y = y0 + step / 2
    while y < y1:
        x = x0 + step / 2
        while x < x1:
            if gl.inside((x, y), part.r["outline"]) and not any(gl.inside((x, y), h) for h in part.r["holes"]):
                pts.append((x, y))
            x += step
        y += step
    return pts, step


def plant_dots(part, centre):
    """The circles a shape blooms from: its convex corner circles, unless they are mere softened corners,
    and the largest circle that fits inside."""
    size = max(part.box[2] - part.box[0], part.box[3] - part.box[1])
    seeds = []
    for c in part.r["corners"]:
        if c["r"] >= 0.05 * size and gl.inside(c["c"], part.r["outline"]) and not any(gl.inside(c["c"], h) for h in part.r["holes"]) \
                and all(math.dist(c["c"], s[0]) > 0.5 for s in seeds):
            seeds.append((c["c"], c["r"]))
    pts, step = samples(part)
    inner = pts[sum(len(r) for r in [part.r["outline"]] + part.r["holes"]):]
    if inner:                # the largest circle that fits inside fills the middle
        edge = [p for ring in [part.r["outline"]] + part.r["holes"]
                for a, b in zip(ring, ring[1:] + ring[:1]) for k in range(max(1, math.ceil(math.dist(a, b) / step)))
                for p in [geom.add(a, geom.mul(geom.sub(b, a), k * step / max(step, math.dist(a, b))))]]
        room, heart = max((min(math.dist(p, e) for e in edge), p) for p in inner)
        if room > 1.25 * max([r for _, r in seeds] + [0]) and all(math.dist(heart, c) > 0.5 * room for c, _ in seeds):
            seeds.append((heart, room))
    seeds = seeds or [(middle(part.box), 0.0)]
    cover = [r for _, r in seeds]
    for p in pts:
        d = [math.dist(p, c) for c, _ in seeds]
        j = d.index(min(d))
        cover[j] = max(cover[j], d[j])
    away = [math.dist(c, centre) for c, _ in seeds]
    lo, hi = min(away), max(away)
    part.dots = [(c, r, big + step, (hi - a) / (hi - lo) if hi - lo > 0.5 else 0.0)     # outer tips first
                 for (c, r), big, a in zip(seeds, cover, away)]


def off_line(p, line):
    """(distance from p to a polyline, how far along the line that is)"""
    best, run = (float("inf"), 0.0), 0.0
    for a, b in zip(line, line[1:]):
        d, long = geom.sub(b, a), math.dist(a, b)
        k = clamp(geom.dot(geom.sub(p, a), d) / (long * long)) if long > 1e-9 else 0.0
        best = min(best, (math.dist(p, geom.add(a, geom.mul(d, k))), run + long * k))
        run += long
    return best


def find_spine(part, centre):
    """(middle line, brush radius) of a shape that is one long band, else None.

    The way from the outer tip is measured inside the shape; places equally far along it are averaged.
    In a shape with branches those averages leave the shape and the brush gets too wide to use.
    """
    pts, step = samples(part)
    inner = pts[sum(len(r) for r in [part.r["outline"]] + part.r["holes"]):]
    if len(inner) < 40:
        return None
    x0, y0 = part.box[0], part.box[1]
    cell = {(round((x - x0) / step - 0.5), round((y - y0) / step - 0.5)): (x, y) for x, y in inner}
    first = max(cell, key=lambda c: math.dist(cell[c], centre))
    way, queue = {first: 0.0}, [(0.0, first)]
    while queue:
        d, c = heapq.heappop(queue)
        if d > way[c]:
            continue
        for i in (-1, 0, 1):
            for j in (-1, 0, 1):
                n = (c[0] + i, c[1] + j)
                far = d + math.hypot(i, j) * step
                if n in cell and far < way.get(n, float("inf")) - 1e-9:
                    way[n] = far
                    heapq.heappush(queue, (far, n))
    if len(way) < 0.98 * len(cell):
        return None                                     # not in one piece
    total, bins = max(way.values()), 12
    rows = [[] for _ in range(bins)]
    for c, d in way.items():
        rows[min(bins - 1, int(d / total * bins))].append(cell[c])
    line = [(sum(p[0] for p in r) / len(r), sum(p[1] for p in r) / len(r)) for r in rows if r]
    brush = max(off_line(p, line)[0] for p in pts) + step
    length = sum(math.dist(a, b) for a, b in zip(line, line[1:]))
    if length < 2.6 * brush:
        return None
    early = sum(1 for c, d in way.items() for x in [[k for k, q in enumerate(line) if math.dist(q, cell[c]) <= brush]]
                if x and d / total * len(line) - x[0] > 3.4 * brush / (length / len(line)))
    if early > 0.02 * len(way):
        return None                                     # the brush would uncover a later bend too soon
    # start and end outside the shape, so nothing pops in
    reach = 1.04 * brush + max([geom.dot(geom.sub(p, line[0]), geom.unit(geom.sub(line[0], line[1]))) for p in pts
                                if math.dist(p, line[0]) < 1.5 * brush] + [step])
    tail = 1.04 * brush + max([geom.dot(geom.sub(p, line[-1]), geom.unit(geom.sub(line[-1], line[-2]))) for p in pts
                               if math.dist(p, line[-1]) < 1.5 * brush] + [step])
    a = geom.add(line[0], geom.mul(geom.unit(geom.sub(line[0], line[1])), reach))
    b = geom.add(line[-1], geom.mul(geom.unit(geom.sub(line[-1], line[-2])), tail))
    return [a] + line + [b], brush


def is_overlap(x, a, b):
    """x is the lens where a and b cover each other (a third colour for the overlap)."""
    pts, _ = samples(x, 24)
    solid = lambda p, r: gl.inside(p, r["outline"]) and not any(gl.inside(p, h) for h in r["holes"])
    box = (max(a.box[0], b.box[0]), max(a.box[1], b.box[1]), min(a.box[2], b.box[2]), min(a.box[3], b.box[3]))
    if box[2] - box[0] < 1e-6 or box[3] - box[1] < 1e-6:
        return False
    n = both = same = 0
    for i in range(48):
        for j in range(48):
            p = (mix(box[0], box[2], (i + 0.5) / 48), mix(box[1], box[3], (j + 0.5) / 48))
            lens, mine = solid(p, a.r) and solid(p, b.r), solid(p, x.r)
            n += lens or mine
            both += lens
            same += lens and mine
    if not both or same < 0.94 * n:
        return False
    inside = sum(solid(p, a.r) and solid(p, b.r) for p in pts[len(x.r["outline"]):])
    return inside >= 0.94 * max(1, len(pts) - len(x.r["outline"]))


def twins(a, b, centre):
    """The flip (sx, sy) about the middle of the logo that turns a into b (half turn or mirror), or None.
    Such a pair moves together."""
    p, q = a.r["outline"], b.r["outline"]
    if a.kind != b.kind or len(p) != len(q):
        return None
    tol = 0.004 * max(a.box[2] - a.box[0], a.box[3] - a.box[1]) + 0.05
    for sx, sy in ((-1, -1), (-1, 1), (1, -1)):
        flip = [(centre[0] + sx * (x - centre[0]), centre[1] + sy * (y - centre[1])) for x, y in p[::4]]
        if all(min(math.dist(f, z) for z in q) <= tol + 0.05 * tol for f in flip):
            return sx, sy
    return None


def touching(a, b, tol):
    return a.box[0] <= b.box[2] + tol and b.box[0] <= a.box[2] + tol \
        and a.box[1] <= b.box[3] + tol and b.box[1] <= a.box[3] + tol


def direct(spec, made, warnings, style=None):
    """Choose a move, a starting point and a time for every part: the timeline."""
    shapes, conf = spec["shapes"], spec.get("motion") or {}
    parts = [Part(i, s, r) for i, (s, r) in enumerate(zip(shapes, made["rendered"]))]
    wanted, ids = conf.get("parts") or {}, [p.id for p in parts]
    for name in list(wanted) + list(conf.get("order") or []):
        if name not in ids:
            raise SystemExit(f'"motion" names "{name}", which is not a shape id (there are: {", ".join(ids)})')
    centre = middle(made["box"])
    size = max(made["box"][2] - made["box"][0], made["box"][3] - made["box"][1])
    tol = size * 0.004

    for k, x in enumerate(parts):           # an overlap colour follows the two parts below it
        if x.id in wanted or x.shape.get("overlay"):
            continue
        below = [p for p in parts[:k] if not p.pair]
        x.pair = next(((a, b) for i, a in enumerate(below) for b in below[i + 1:]
                       if touching(a, b, 0) and is_overlap(x, a, b)), None)
    groups = spacing.elements(shapes, made["rendered"])
    symbols = set((spec.get("spacing") or {}).get("symbol", ("icon", "symbol", "mark")))
    groups.sort(key=lambda e: e["name"] not in symbols)         # the symbol opens, letters follow
    order = [i for e in groups for i in sorted(e["members"])]
    if conf.get("order"):
        first = [ids.index(n) for n in conf["order"]]
        order = first + [i for i in order if i not in first]
    acts = [parts[i] for i in order if not parts[i].pair]
    owner = {i: k for k, e in enumerate(groups) for i in e["members"]}
    floor = (spec.get("levels") or {}).get("baseline", made["box"][3])

    for k, p in enumerate(acts):
        if p.kind == "polygon" and not p.bar:
            pair = next(((q, f) for q in acts[:k] if not q.bar for f in [twins(q, p, centre)] if f), None)
            flip = lambda c: (centre[0] + pair[1][0] * (c[0] - centre[0]), centre[1] + pair[1][1] * (c[1] - centre[1]))
            if pair:                        # the same way for both, not two nearly equal ones
                p.spine = pair[0].spine and ([flip(c) for c in pair[0].spine[0]], pair[0].spine[1])
            else:
                p.spine = find_spine(p, centre)
        p.move = wanted.get(p.id) or (style if style in p.allowed() else None) or p.natural()
        if p.move not in p.allowed():
            raise SystemExit(f'{p.id}: "{p.move}" does not fit this shape; use {" or ".join(p.allowed())}')
        stands = p.bar and p.bar["axis"][1] < -0.98 and abs(p.box[3] - floor) <= tol
        if k == 0 and p.move == "stretch" and stands and len(groups) <= 3 and not wanted.get(p.id) and style is None:
            p.move = "drop"
        p.drop = p.box[3] - made["view"][1] + size * 0.02 if p.move == "drop" else 0.0
        before = [q for q in acts[:k] if owner[q.i] == owner[p.i] and touching(p, q, tol)]
        if p.move == "grow":
            p.anchor = seat(p, before, floor, tol)
        if p.move == "stretch" and before:              # grow away from the part it stands on
            b = p.bar
            head = geom.add(b["foot"], geom.mul(b["axis"], b["length"]))
            near = lambda q: min(math.dist(q, o) for s in before for o in s.r["outline"])
            if near(head) + tol < near(b["foot"]):
                p.bar = dict(b, foot=head, axis=geom.mul(b["axis"], -1))
        if p.move == "sweep" and before and not p.shape.get("lead"):
            c, m = p.shape["center"], (p.shape["r"] + p.shape["inner"]) / 2
            tips = [geom.add(c, geom.mul(geom.direction(p.shape[key]), m)) for key in ("from", "to")]
            near = [min(math.dist(t, o) for s in before for o in s.r["outline"]) for t in tips]
            p.backwards = near[1] + tol < near[0]
        if p.move == "bloom":
            plant_dots(p, centre)

    # times: parts one beat apart, twins together, everything started within 1.78 s
    slots = []
    for p in acts:
        twin = next((s for s in slots if len(groups) <= 2 and any(twins(q, p, centre) and q.move == p.move for q in s)), None)
        twin.append(p) if twin else slots.append([p])
    n = len(slots)
    beat = BEATS[0] if n <= 3 else BEATS[1] if n <= 6 else BEATS[2] if n <= 11 else BEATS[3]
    beat = min(beat, 1.78 / max(1, n - 1))
    guides = conf.get("guides", False)
    t0 = 0.68 if guides else 0.0
    for k, slot in enumerate(slots):
        for p in slot:
            p.start = t0 + k * beat + (FALL + SQUASH if k and slots[0][0].move == "drop" else 0.0)
    for p in acts:                          # a bar gives way when a circle grows against it
        if p.move in ("drop", "stretch") and p.bar["axis"][1] < -0.98 and len(groups[owner[p.i]]["members"]) <= 3:
            late = next((q for q in acts if q.move == "grow" and q.start > p.start and owner[q.i] == owner[p.i]
                         and touching(p, q, tol)), None)
            if late and late.start >= p.start + 0.4:
                side = middle(late.box)[0] - middle(p.box)[0]
                if abs(side) > tol:
                    p.lean = (late.start + 0.06, -5.5 if side > 0 else 5.5)
    text_start = max(p.start for p in acts) + (0.42 if acts else 0)
    glyphs = re.findall(r'<path d="[^"]*"/>', made["mark"])
    letter_beat = min(BEATS[4], 0.68 / max(1, len(glyphs)))
    end = max([p.start + p.length for p in acts] + [p.lean[0] + 1 for p in acts if p.lean])
    if glyphs:
        end = max(end, text_start + letter_beat * len(glyphs) + 1.0)
    hold = conf.get("hold", 1.1)
    out = end + hold
    back = min(0.42, 0.84 / max(1, n - 1))
    for k, slot in enumerate(reversed(slots)):
        for p in slot:
            p.leave = out + k * back
    loop = max(p.leave + p.exit for p in acts) + 0.16
    return dict(parts=parts, slots=slots, end=end, out=out, loop=loop, guides=guides, glyphs=glyphs,
                text=(text_start, letter_beat), size=size, faults=[])


def seat(p, before, floor, tol):
    """The point a circle grows from: where it touches an earlier part, or stands on the baseline."""
    c = p.shape.get("center") or middle(p.box)
    x, y = c
    for q in before:
        if p.kind == "circle" and q.kind == "circle" and geom.tangency(c, p.shape["r"], q.shape["center"], q.shape["r"], tol):
            u = geom.unit(geom.sub(q.shape["center"], c))
            k = p.shape["r"] if math.dist(c, q.shape["center"]) > abs(q.shape["r"] - p.shape["r"]) + tol else -p.shape["r"]
            return geom.add(c, geom.mul(u, k))
    if abs(p.box[3] - floor) <= tol:
        y = p.box[3]
    if before:
        side = middle(before[-1].box)[0] - c[0]
        if abs(side) > (p.box[2] - p.box[0]) * 0.1:
            x = p.box[0] if side < 0 else p.box[2]
    return x, y


# ---------------------------------------------------------------- keyframes
def split_path(d):
    """(what the path is made of, its numbers): only paths with the same first value can be blended."""
    kind, nums, cmd, k = [], [], "", 0
    for tok in re.findall(r"[A-Za-z]|-?\d*\.?\d+", d):
        if tok.isalpha():
            cmd, k = tok, 0
            kind.append(tok)
        elif cmd == "A" and k % 7 in (3, 4):
            kind.append(tok)
            k += 1
        else:
            nums.append(float(tok))
            k += 1
    return tuple(kind), nums


def join_path(kind, nums, fmt):
    out, it, k = [], iter(nums), 0
    size = {"M": 2, "L": 2, "A": 7, "Z": 0}
    i = 0
    while i < len(kind):
        cmd = kind[i]
        i += 1
        vals = []
        for k in range(size[cmd]):
            if cmd == "A" and k in (3, 4):
                vals.append(kind[i])
                i += 1
            else:
                vals.append(fmt(next(it)))
        out.append(cmd + " ".join(vals))
    return "".join(out)


def thin(times, rows, tol):
    """Indexes of the frames that are needed: the others lie on the straight line between them."""
    keep, stack = {0, len(rows) - 1}, [(0, len(rows) - 1)]
    while stack:
        a, b = stack.pop()
        worst, at = tol, None
        for i in range(a + 1, b):
            k = (times[i] - times[a]) / (times[b] - times[a])
            e = max(abs(mix(x, y, k) - z) for x, y, z in zip(rows[a], rows[b], rows[i]))
            if e > worst:
                worst, at = e, i
        if at is not None:
            keep.add(at)
            stack += [(a, at), (at, b)]
    return sorted(keep)


class Clock:
    """Turns values over time into <animate> elements that share one duration."""

    def __init__(self, seconds, loop, size):
        self.n = round(seconds * FPS)
        self.dur, self.loop = self.n / FPS, loop
        self.times = [i / FPS for i in range(self.n + 1)]
        self.places = 2 if size >= 200 else 3 if size >= 20 else 4
        self.tol = size * 0.0001

    def fmt(self, v):
        s = f"{v:.{self.places}f}"
        s = s.rstrip("0").rstrip(".") if "." in s else s
        return "0" if s in ("-0", "") else s

    def tail(self):
        return f'dur="{self.dur:.4f}s" ' + ('repeatCount="indefinite"' if self.loop else 'fill="freeze"')

    def stamp(self, t):
        return f"{t / self.dur:.5f}".rstrip("0").rstrip(".") or "0"

    def switch(self, attribute, values):
        """Steps, for example visible and hidden."""
        keys = [i for i, v in enumerate(values) if i == 0 or v != values[i - 1]]
        if len(keys) == 1:
            return ""
        return (f'<animate attributeName="{attribute}" calcMode="discrete" {self.tail()} '
                f'keyTimes="{";".join(self.stamp(self.times[i]) for i in keys)}" values="{";".join(values[i] for i in keys)}"/>')

    def ramp(self, rows, write, tag, kinds=None):
        """Blended values. Where the kind of path changes, the old one is held for one frame."""
        kinds = kinds or [None] * len(rows)
        runs, a = [], 0
        for i in range(1, len(rows) + 1):
            if i == len(rows) or kinds[i] != kinds[a]:
                runs.append((a, i))
                a = i
        keys = []
        for a, b in runs:
            if keys:
                keys.append((self.times[a] - 0.0001 * self.dur, keys[-1][1]))
            keys += [(self.times[a + i], a + i) for i in thin(self.times[a:b], rows[a:b], self.tol)]
        if len(runs) == 1 and all(rows[i] == rows[keys[0][1]] for _, i in keys):
            return ""
        return (f'<{tag} {self.tail()} keyTimes="{";".join(self.stamp(t) for t, _ in keys)}" '
                f'values="{";".join(write(kinds[i], rows[i]) for _, i in keys)}"/>')

    def path(self, drawings, attributes):
        """An animated <path>; drawings holds a path per frame, or None while there is nothing."""
        seen = [d is not None for d in drawings]
        if not any(seen):
            return ""
        first = seen.index(True)
        filled, last = [], drawings[first]
        for d in drawings:
            last = d or last
            filled.append(last)
        split = [split_path(d) for d in filled]
        write = lambda kind, nums: join_path(kind, nums, self.fmt)
        return (f'<path d="{write(*split[-1])}" {attributes}>'
                + self.ramp([s[1] for s in split], write, 'animate attributeName="d"', [s[0] for s in split])
                + self.switch("visibility", ["visible" if v else "hidden" for v in seen]) + "</path>")


# ---------------------------------------------------------------- the SVG
def build(spec, made, plan, loop, background=None):
    size = plan["size"]
    clock = Clock(plan["loop"] if loop else plan["end"] + 0.1, loop, size)
    times, silent, defs, body = clock.times, plan["faults"], [], []
    fills = [gl.paint(s, r["outline"], i, []) for i, (s, r) in enumerate(zip(spec["shapes"], made["rendered"]))]
    at = lambda t: t if loop else min(t, plan["end"])           # the play-once file never leaves
    drawn = {}

    def drawings(p):
        if p.i not in drawn:
            out = []
            for t in times:
                out.append(p.path(at(t), silent))
            drawn[p.i] = out
        return drawn[p.i]

    def dots(p, name):
        rings = []
        for j, (c, *_) in enumerate(p.dots):
            rows = [[p.dot(j, at(t))] for t in times]
            rings.append(f'<circle cx="{gl.n2(c[0])}" cy="{gl.n2(c[1])}" r="{clock.fmt(rows[-1][0])}">'
                         + clock.ramp(rows, lambda _, v: clock.fmt(v[0]), 'animate attributeName="r"') + "</circle>")
        defs.append(f'<clipPath id="{name}">{"".join(rings)}</clipPath>')

    def pour(p, name):
        line, brush = p.spine
        long = sum(math.dist(a, b) for a, b in zip(line, line[1:]))
        rows = [[long * (1 - p.flow(at(t)))] for t in times]
        x0, y0, x1, y1 = p.box
        defs.append(f'<mask id="{name}" maskUnits="userSpaceOnUse" x="{gl.n2(x0 - 2)}" y="{gl.n2(y0 - 2)}" '
                    f'width="{gl.n2(x1 - x0 + 4)}" height="{gl.n2(y1 - y0 + 4)}"><polyline points="'
                    + " ".join(f"{gl.n2(x)},{gl.n2(y)}" for x, y in line)
                    + f'" fill="none" stroke="#fff" stroke-width="{gl.n2(2 * brush)}" stroke-linejoin="round" stroke-linecap="round" '
                    f'stroke-dasharray="{gl.n2(long)} {gl.n2(3 * long)}">'
                    + clock.ramp(rows, lambda _, v: clock.fmt(v[0]), 'animate attributeName="stroke-dashoffset"')
                    + "</polyline></mask>")

    def shown_by(p, name):
        """The attribute that uncovers what p has drawn so far."""
        if p.move == "pour":
            pour(p, name)
            return f'mask="url(#{name})"'
        if p.move == "bloom":
            dots(p, name)
        else:
            defs.append(f'<clipPath id="{name}">{clock.path(drawings(p), rule(p, "clip").strip())}</clipPath>')
        return f'clip-path="url(#{name})"'

    def rule(p, word):
        return f' {word}-rule="evenodd"' if p.shape.get("holes") else ""

    for p in plan["parts"]:
        if p.pair and p.pair[1].move not in ("bloom", "pour"):
            a, b = p.pair
            body.append(f'<g {shown_by(a, f"m{p.i}")}>{clock.path(drawings(b), f"""fill="{fills[p.i]}"{rule(b, "fill")}""")}</g>')
        elif p.pair:                        # an overlap is there only where both parts have arrived
            inner = gl.shape_svg(p.shape, p.r, p.i, [])
            for k, q in enumerate(p.pair):
                inner = f'<g {shown_by(q, f"m{p.i}x{k}")}>{inner}</g>'
            body.append(inner)
        elif p.move in ("bloom", "pour"):
            body.append(f'<g {shown_by(p, f"m{p.i}")}>{gl.shape_svg(p.shape, p.r, p.i, [])}</g>')
        else:
            body.append(clock.path(drawings(p), f'fill="{fills[p.i]}"{rule(p, "fill")}'))

    if plan["glyphs"]:                      # a name set in a font rises from behind its baseline
        x0, y0, x1, y1 = made["wbox"]
        deep = y1 - y0
        defs.append(f'<clipPath id="mt"><rect x="{gl.n2(x0 - deep)}" y="{gl.n2(y0)}" width="{gl.n2(x1 - x0 + 2 * deep)}" '
                    f'height="{gl.n2(deep)}"/></clipPath>')
        letters = []
        for k, g in enumerate(plan["glyphs"]):
            rows = []
            for t in map(at, times):
                rows.append([0.0, deep * sunk(plan, k, t)])
            letters.append(f'<g>{g}' + clock.ramp(rows, lambda _, v: f"0 {clock.fmt(v[1])}",
                                                  'animateTransform attributeName="transform" type="translate"') + "</g>")
        body.append(f'<g clip-path="url(#mt)"><g fill="{spec["wordmark"].get("fill", gl.INK)}">{"".join(letters)}</g></g>')

    if plan["guides"]:
        body.append(guide_lines(spec, made, plan, clock, at))

    # rest: logo.svg itself, not a copy of the last frame
    still = [loop and not plan["end"] <= t <= plan["out"] or not loop and t < plan["end"] for t in times]
    rest = f'<g id="mr">{made["body"]}{made["mark"]}</g>'
    inner = (
        "<style>.mr{display:none}@media (prefers-reduced-motion:reduce){.mp{display:none}.mr{display:inline}}</style>\n"
        f'{made["defs"]}\n<defs>{rest}{"".join(defs)}</defs>\n'
        f'<g class="mp"><g display="none">{"".join(body)}{clock.switch("display", ["inline" if s else "none" for s in still])}</g>'
        f'<use href="#mr">{clock.switch("display", ["none" if s else "inline" for s in still])}</use></g>\n'
        '<use class="mr" href="#mr"/>')
    return gl.svg(made["view"], inner, spec.get("name", "Logo"), even=spec.get("even", True), background=background)


def sunk(plan, k, t):
    """How far letter k of the name is still below its place, 1 to 0."""
    start, beat = plan["text"]
    if t > plan["out"]:
        return smoother((t - plan["out"] - k * beat * 0.4) / 0.52)
    u = t - start - k * beat
    return (1 - spring(u, 1.3, 0.82)) * (1 - smooth((u - 0.6) / 0.4))


def rush(plan, made, t, step):
    """The longest way anything travels from t to t + step, in logo units."""
    far = 0.0
    for p in plan["parts"]:
        if p.pair or not p.move:
            continue
        if p.move == "bloom":
            far = max([far] + [abs(p.dot(j, t + step) - p.dot(j, t)) for j in range(len(p.dots))])
        elif p.move == "pour":
            line = p.spine[0]
            far = max(far, abs(p.flow(t + step) - p.flow(t)) * sum(math.dist(a, b) for a, b in zip(line, line[1:])))
        else:
            a, b = p.state(t), p.state(t + step)
            if a and b and a is not b:
                boxes = [gl.bbox(gl.render_shape(s, [])["outline"]) for s in (a, b)]
                far = max([far] + [abs(x - y) for x, y in zip(*boxes)])
    if plan["glyphs"]:
        deep = made["wbox"][3] - made["wbox"][1]
        far = max([far] + [deep * abs(sunk(plan, k, t + step) - sunk(plan, k, t)) for k in range(len(plan["glyphs"]))])
    return far


def guide_lines(spec, made, plan, clock, at):
    """The construction circles draw themselves before the parts arrive, and fade when the logo stands."""
    seen, rings, stroke = set(), [], plan["size"] / 420
    circles = [(cv[1], cv[2]) for r in made["rendered"] for cv in r["curves"] if cv[0] == "circle"]
    circles += [(c["c"], c["r"]) for r in made["rendered"] for c in r["corners"]]
    circles += [((x, y), r) for x, y, r in (spec.get("construction") or {}).get("circles", [])]
    for c, r in circles:
        key = (round(c[0], 1), round(c[1], 1), round(r, 1))
        if key not in seen:
            seen.add(key)
            rings.append((c, r))
    rings.sort(key=lambda v: -v[1])
    out, beat = [], 0.42 / max(1, len(rings))
    for k, (c, r) in enumerate(rings):
        around = 2 * math.pi * r
        rows = [[around * (1 - smooth((t - k * beat) / 0.68))] for t in map(at, clock.times)]
        out.append(f'<circle cx="{gl.n2(c[0])}" cy="{gl.n2(c[1])}" r="{gl.n2(r)}" stroke-dasharray="{gl.n2(around + 1)}">'
                   + clock.ramp(rows, lambda _, v: clock.fmt(v[0]), 'animate attributeName="stroke-dashoffset"') + "</circle>")
    fade = [[100 * (1 - smooth((t - plan["end"] + 0.8) / 0.6))] for t in map(at, clock.times)]
    return (f'<g fill="none" stroke="{gl.GUIDE}" stroke-width="{gl.n2(stroke)}">{"".join(out)}'
            + clock.ramp(fade, lambda _, v: f"{v[0] / 100:.3f}", 'animate attributeName="opacity"') + "</g>")


# ---------------------------------------------------------------- dark background
def rgb(color):
    c = color.lstrip("#")
    c = "".join(ch * 2 for ch in c) if len(c) == 3 else c
    return tuple(int(c[i:i + 2], 16) / 255 for i in (0, 2, 4))


def light(color):
    lin = [v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4 for v in rgb(color)]
    return 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2]


def contrast(a, b):
    hi, lo = sorted((light(a), light(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


def readable(color, background):
    """The same hue, lighter, until it stands out; near-black becomes near-white."""
    if light(color) < 0.02:
        return PALE
    h, l, s = colorsys.rgb_to_hls(*rgb(color))
    while l < 0.96:
        l += 0.02
        lighter = "#" + "".join(f"{round(v * 255):02X}" for v in colorsys.hls_to_rgb(h, l, s))
        if contrast(lighter, background) >= 3:
            return lighter
    return PALE


def for_dark(spec, made, background):
    """(spec to use on the dark background, {old colour: new colour}). Only a colour that would vanish
    changes, and only where the shape really borders on the background."""
    spec, given, swapped = copy.deepcopy(spec), dict(((spec.get("motion") or {}).get("dark") or {}).get("fills") or {}), {}
    given = {k.upper(): v for k, v in given.items()}
    tone, size = gl.tone_test(spec["shapes"], made["rendered"]), max(made["view"][2:])

    def borders(r):
        edge = [p for ring in [r["outline"]] + r["holes"] for p in ring[::3]]
        bare = sum(any(tone((x + size * 0.006 * math.cos(a), y + size * 0.006 * math.sin(a))) is None
                       for a in (0, 1.05, 2.09, 3.14, 4.19, 5.24)) for x, y in edge)
        return bare > 0.15 * len(edge)                  # a tip that just reaches the edge does not count

    def new(color, seen):
        if color.upper() in given:
            swapped[color] = given[color.upper()]
        elif seen and re.fullmatch(r"#(?:[0-9a-fA-F]{3}){1,2}", color) and contrast(color, background) < 2:
            swapped[color] = readable(color, background)
        else:
            return color
        return swapped[color]

    def recolour(spec, new):
        for s, r in zip(spec["shapes"], made["rendered"]):
            seen, fill = borders(r), s.get("fill", gl.INK)
            s["fill"] = new(fill, seen) if isinstance(fill, str) else dict(fill, colors=[new(c, seen) for c in fill["colors"]])
            if s.get("overlay"):
                s["overlay"]["fill"] = new(s["overlay"]["fill"], seen)
        if spec.get("wordmark"):
            spec["wordmark"]["fill"] = new(spec["wordmark"].get("fill", gl.INK), True)
        return spec

    source, everything = copy.deepcopy(spec), set()
    recolour(copy.deepcopy(spec), lambda c, seen: everything.add(c) or c)
    everything = sorted(c for c in everything if re.fullmatch(r"#(?:[0-9a-fA-F]{3}){1,2}", c))
    spec = recolour(spec, new)
    pairs = [(a, b) for a in everything for b in everything
             if contrast(a, b) >= 2 and contrast(swapped.get(a, a), swapped.get(b, b)) < 1.5]
    if pairs and not given:                             # a white eye in a black face: turn all neutrals over
        for c in everything:
            if max(rgb(c)) - min(rgb(c)) < 0.2:
                swapped[c] = background if light(c) > 0.2 else PALE
        spec = recolour(copy.deepcopy(source), lambda c, seen: swapped.get(c, c))
    return spec, swapped


# ---------------------------------------------------------------- browser: video and frames to look at
def find_browser():
    spots = [os.environ.get("CHROME", ""), "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
             "/Applications/Chromium.app/Contents/MacOS/Chromium",
             "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
             r"C:\Program Files\Google\Chrome\Application\chrome.exe",
             r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"]
    spots += [shutil.which(n) or "" for n in ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser",
                                              "chrome", "microsoft-edge")]
    return next((s for s in spots if s and os.path.exists(s)), None)


def shoot(browser, cells, columns, cell, png, still=False):
    """One picture of many frames. cells: (svg text, seconds or None for the reduced-motion view, background).
    Each cell holds the real animated file, stopped at its time. A list of times gives their average,
    like a shutter that stays open."""
    texts = list(dict.fromkeys(c[0] for c in cells))
    data = json.dumps([[texts.index(s), t if isinstance(t, list) else [t], bg] for s, t, bg in cells])
    rows = math.ceil(len(cells) / columns)
    page = f"""<!DOCTYPE html><meta charset="utf-8"><style>html,body{{margin:0;background:#fff}}
#g{{display:grid;grid-template-columns:repeat({columns},{cell}px);grid-auto-rows:{cell}px}}</style><div id="g"></div><script>
const T={json.dumps(texts).replace("</", "<" + chr(92) + "/")},C={data};
for(const [i,q,b] of C){{const c=document.createElement('div');c.style.position='relative';g.append(c);q.forEach((t,n)=>{{
const h=document.createElement('div');h.style.cssText=`position:absolute;inset:0;background:${{b}};opacity:${{1/(n+1)}}`;c.append(h);
const r=h.attachShadow({{mode:'open'}});r.innerHTML=T[i];const s=r.querySelector('svg');
s.setAttribute('width',{cell});s.setAttribute('height',{cell});s.style.display='block';
if(t!==null){{s.pauseAnimations();s.setCurrentTime(t)}}}})}}</script>"""
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        path = os.path.join(tmp, "page.html")
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(page)
        cmd = [browser, "--headless", "--disable-gpu", "--no-first-run", "--hide-scrollbars", "--force-device-scale-factor=1",
               f"--user-data-dir={tmp}/profile", f"--window-size={columns * cell},{rows * cell}",
               f"--screenshot={os.path.abspath(png)}"]
        if still:
            cmd.append("--force-prefers-reduced-motion")
        subprocess.run(cmd + ["file://" + path], check=True, timeout=120, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    if not os.path.exists(png):
        raise RuntimeError("the browser wrote no picture")


def shutter(plan, made, frame, size):
    """The moments one film frame is exposed to: half a frame long, and only where something is fast.
    Without it quick parts flicker from place to place; at rest one moment keeps the logo sharp."""
    t, wide = frame / FPS, 0.5 / FPS
    pixels = rush(plan, made, max(0.0, t - wide / 2), wide) * size / max(made["view"][2:])
    n = max(1, min(12, math.ceil(pixels / 2)))
    return [round(max(0.0, t + ((k + 0.5) / n - 0.5) * wide), 5) for k in range(n)]


def film(browser, ffmpeg, text, plan, made, background, out, size, workers=4):
    """The loop as an MP4, photographed from the SVG frame by frame, with motion blur."""
    count, per = round(plan["loop"] * FPS), max(1, 12000 // size)
    exposed = [shutter(plan, made, f, size) for f in range(count)]
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        jobs = [range(a, min(a + per, count)) for a in range(0, count, per)]

        def job(k):
            cells = [(text, exposed[f], background) for f in jobs[k]]
            cells += [cells[-1]] * (per - len(cells))
            shoot(browser, cells, 1, size, os.path.join(tmp, f"s{k:04d}.png"))
        with ThreadPoolExecutor(workers) as pool:
            list(pool.map(job, range(len(jobs))))
        subprocess.run([ffmpeg, "-y", "-loglevel", "error", "-framerate", f"{FPS}/{per}", "-i", os.path.join(tmp, "s%04d.png"),
                        "-vf", f"untile=1x{per},scale=out_color_matrix=bt709:out_range=tv,format=yuv420p",
                        "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-r", str(FPS), "-frames:v", str(count), "-c:v", "libx264", "-crf", "14",
                        "-preset", "slow", "-pix_fmt", "yuv420p", "-movflags", "+faststart", out], check=True)


# ---------------------------------------------------------------- the whole run
def animate(spec, style=None, guides=None, dark=None):
    """dict(files {name: svg}, plan, notes, swapped, backgrounds)"""
    notes = []
    spec = copy.deepcopy(spec)
    if guides is not None:
        spec.setdefault("motion", {})["guides"] = guides
    made = gl.compose(spec, [])
    plan = direct(spec, made, notes, style)
    paper = spec.get("background")
    night = dark or ((spec.get("motion") or {}).get("dark") or {}).get("background") or DARK
    dark_spec, swapped = for_dark(spec, made, night)
    dark_made = gl.compose(dark_spec, [])
    dark_plan = direct(dark_spec, dark_made, [], style)
    files = {}
    for suffix, s, m, p, bg in (("", spec, made, plan, paper), ("-dark", dark_spec, dark_made, dark_plan, night)):
        files[f"logo-animated{suffix}.svg"] = build(s, m, p, False, bg)
        files[f"logo-loop{suffix}.svg"] = build(s, m, p, True, bg)
    return dict(files=files, plan=plan, dark_plan=dark_plan, made=made, swapped=swapped, backgrounds=(paper or "#FFFFFF", night))


def describe(plan):
    lines = []
    for slot in plan["slots"]:
        lines.append(f"{slot[0].start:.2f} s  " + ", ".join(f"{p.id}: {p.move}" for p in slot))
    follow = [f"{p.id} (overlap of {p.pair[0].id} and {p.pair[1].id})" for p in plan["parts"] if p.pair]
    if follow:
        lines.append("follows: " + ", ".join(follow))
    if plan["glyphs"]:
        lines.append(f"{plan['text'][0]:.2f} s  name: rises, {len(plan['glyphs'])} letters")
    lines.append(f"rests on the logo from {plan['end']:.2f} s; the loop leaves at {plan['out']:.2f} s and lasts "
                 f"{round(plan['loop'] * FPS) / FPS:.2f} s")
    return lines


def look_at(browser, done, png):
    """The play-once file on its own background, then the loop on dark: twelve frames each."""
    plan, cells = done["plan"], []
    for name, last, bg in (("logo-animated.svg", plan["end"] + 0.1, done["backgrounds"][0]),
                           ("logo-loop-dark.svg", plan["loop"], done["backgrounds"][1])):
        if "loop" in name:
            leave = plan["loop"] - plan["out"]
            times = [plan["end"] * k / 6 for k in range(6)] + [plan["out"] + leave * k / 6.5 for k in range(6)]
        else:
            times = [last * k / 11 for k in range(12)]
        cells += [(done["files"][name], round(t, 4), bg) for t in times]
    shoot(browser, cells, 6, 240, png)


def main():
    if sys.argv[1:2] == ["selftest"]:
        return selftest("--browser" in sys.argv)
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("spec")
    ap.add_argument("--out", required=True)
    ap.add_argument("--motion", choices=MOVES, help="use this move for every shape it fits; the others keep their own")
    ap.add_argument("--guides", action="store_true", default=None, help="draw the construction circles first")
    ap.add_argument("--dark", help=f"background of the dark files (default {DARK})")
    ap.add_argument("--size", type=int, default=1080, help="width and height of the MP4 (default 1080)")
    ap.add_argument("--no-video", action="store_true", help="no MP4")
    ap.add_argument("--no-look", action="store_true", help="no motion-frames.png")
    args = ap.parse_args()
    if args.size < 64 or args.size % 2:
        raise SystemExit("--size must be even and at least 64")
    with open(args.spec, encoding="utf-8") as fh:
        spec = json.load(fh)
    done = animate(spec, args.motion, args.guides, args.dark)
    os.makedirs(args.out, exist_ok=True)
    for name, text in done["files"].items():
        with open(os.path.join(args.out, name), "w", encoding="utf-8") as fh:
            fh.write(text)
        print(f"{name}: {len(text) / 1024:.0f} KB")
    print("\n".join(describe(done["plan"])))
    for old, new in done["swapped"].items():
        print(f'WARNING: on dark, {old} is shown as {new} so it stays visible ("motion": {{"dark": {{"fills": ...}}}} to choose)')
    browser, ffmpeg = find_browser(), shutil.which("ffmpeg")
    if not browser:
        print("WARNING: no Chrome, Edge or Chromium found (set CHROME to its path): no MP4 and no motion-frames.png; "
              "open logo-loop.svg in a browser to check it")
        return
    if not args.no_look:
        look_at(browser, done, os.path.join(args.out, "motion-frames.png"))
        print("motion-frames.png: look at it before delivering")
    if args.no_video:
        return
    if not ffmpeg:
        print("WARNING: ffmpeg not found: no MP4")
        return
    for name, bg in (("logo-loop", done["backgrounds"][0]), ("logo-loop-dark", done["backgrounds"][1])):
        film(browser, ffmpeg, done["files"][name + ".svg"], done["plan"], done["made"], bg,
             os.path.join(args.out, name + ".mp4"), args.size)
        print(f"{name}.mp4: {args.size} x {args.size}, {FPS} fps")


# ---------------------------------------------------------------- selftest
def examples():
    """Small logos that between them use every move and every kind of shape."""
    bar = lambda i, x0, y0, x1, y1, r=10, **k: dict(id=i, points=[[x0, y0], [x1, y0], [x1, y1], [x0, y1]], radii=r, **k)
    ring = lambda i, x, y, r, h=0, **k: dict(id=i, type="circle", center=[x, y], r=r, **k, **(
        {"holes": [dict(type="circle", center=[x, y], r=h)]} if h else {}))
    arc = lambda i, a, b, **k: dict(dict(id=i, type="arc", center=[0, 0], r=110, inner=42, radii=10, **{"from": a, "to": b}), **k)
    lens = [[136, 148.057], [68, 201.508], [68, 370.473], [130.918, 423.794], [136, 411.398]]
    star = [[(288 if k % 2 == 0 else 126) * f(math.radians(36 * k - 90)) for f in (math.cos, math.sin)] for k in range(10)]
    half = [[-222.67, -213.62], [-13.41, -293.55], [332.67, -79.66], [55, 91.95], [55, -42.02]]
    turned = [[-x, -y] for x, y in half]
    fold = dict(points=[[2.83, -74.26], [197.4, 45.99], [197.4, 151.95], [2.83, 151.95]], fill="#2C669B")
    return {
        "b": dict(shapes=[bar("stem", 0, 0, 136, 466, 68, fill="#FC2E5E", element="b"),
                          ring("ring", 246, 288, 178, 68, fill="#47E6FC", element="b"),
                          dict(id="overlap", points=lens, radii=[0, 178, 178, 0, 68], fill="#4B1FA8", element="b")],
                  clear_space=68),
        "ribbon": dict(shapes=[dict(id="one", points=half, radii=[26, 68, 110, 26, 110], fill="#387EA2", overlay=fold),
                               dict(id="two", points=turned, radii=[26, 68, 110, 26, 110], fill="#387EA2")]),
        "word": dict(shapes=[bar("i", 0, 136, 68, 356), ring("dot", 34, 34, 34), ring("o", 220, 246, 110, 42),
                             arc("n", 180, 360, center=[482, 246], lead=110, element="n"),
                             bar("leg", 524, 246, 592, 356, element="n"),
                             dict(id="slash", points=[[640, 356], [708, 356], [838, 0], [770, 0]], radii=10)],
                     levels=dict(cap=0, x=136, baseline=356)),
        "eye": dict(shapes=[dict(id="eye", type="ellipse", center=[0, 0], rx=178, ry=110, rotate=20,
                                 holes=[dict(type="circle", center=[0, 0], r=84)]),
                            ring("iris", 0, 0, 68, fill="#FFFFFF"), ring("pupil", 0, 0, 42)]),
        "hooks": dict(shapes=[arc("j", 0, 128, lead=220, fill=dict(colors=["#F97316", "#DB2777"])),
                              arc("c", 40, 320, center=[330, 0], r=110, inner=68, radii=0),
                              bar("level", 420, -34, 560, 34, 34)], background="#FFFFFF"),
        "star": dict(shapes=[dict(id="star", points=star, radii=16, fill="#F59E0B")], motion=dict(guides=True, hold=0.5)),
        "tiny": dict(shapes=[bar("a", 0, 0, 6.8, 28.8, 1), ring("o", 17.8, 17.8, 11, 4.2)], even=False),
    }


def trace_path(d, step=8):
    """Points on path data, with every arc worked out from its end points the way a browser does it."""
    pts, here = [], None
    toks = re.findall(r"[A-Za-z]|-?\d*\.?\d+", d)
    i, cmd = 0, ""
    while i < len(toks):
        if toks[i].isalpha():
            cmd = toks[i]
            i += 1
            if cmd == "Z":
                continue
        if cmd in "ML":
            here = (float(toks[i]), float(toks[i + 1]))
            pts.append(here)
            i += 2
            continue
        rx, ry, rot, large, sweep, x, y = map(float, toks[i:i + 7])
        i += 7
        end, a = (x, y), math.radians(rot)
        if rx < 1e-9 or ry < 1e-9 or math.dist(here, end) < 1e-9:
            here = end
            pts += [here] * step
            continue
        dx, dy = (here[0] - x) / 2, (here[1] - y) / 2
        px, py = math.cos(a) * dx + math.sin(a) * dy, -math.sin(a) * dx + math.cos(a) * dy
        grow = (px / rx) ** 2 + (py / ry) ** 2
        if grow > 1:
            rx, ry, grow = rx * math.sqrt(grow), ry * math.sqrt(grow), 1.0
        k = math.sqrt(max(0.0, (1 - grow) / grow)) * (-1 if large == sweep else 1)
        qx, qy = k * rx * py / ry, -k * ry * px / rx
        c = (math.cos(a) * qx - math.sin(a) * qy + (here[0] + x) / 2, math.sin(a) * qx + math.cos(a) * qy + (here[1] + y) / 2)
        t0, t1 = math.atan2((py - qy) / ry, (px - qx) / rx), math.atan2((-py - qy) / ry, (-px - qx) / rx)
        turn = (t1 - t0) % (2 * math.pi) if sweep else -((t0 - t1) % (2 * math.pi))
        pts += [geom.ellipse_point(c, rx, ry, rot, t0 + turn * j / step) for j in range(1, step + 1)]
        here = end
    return pts


def selftest(browser=False):
    import xml.etree.ElementTree as ET
    checks = 0

    def ok(cond, what):
        nonlocal checks
        checks += 1
        if not cond:
            raise AssertionError(what)

    ok(spring(0, 1.7, 0.5) == 0 and abs(spring(9, 1.7, 0.5) - 1) < 1e-6, "a spring ends at 1")
    ok(split_path("M0 1A5 5 0 0 1 2 -3Z") == (("M", "A", "0", "1", "Z"), [0, 1, 5, 5, 0, 2, -3]), "path numbers")
    made = {name: animate(dict(spec, name=name)) for name, spec in examples().items()}
    moves = {name: {p.id: p.move for p in d["plan"]["parts"]} for name, d in made.items()}
    ok(moves["b"] == dict(stem="drop", ring="grow", overlap=None), moves["b"])
    ok(moves["ribbon"] == dict(one="pour", two="pour"), moves["ribbon"])
    ok(moves["word"] == dict(i="stretch", dot="grow", o="grow", n="sweep", leg="stretch", slash="stretch"), moves["word"])
    ok(moves["eye"]["eye"] == "open" and moves["star"]["star"] == "bloom" and moves["hooks"]["c"] == "sweep", moves)

    for name, d in made.items():
        spec, plan = dict(examples()[name], name=name), d["plan"]
        ok(not plan["faults"] and not d["dark_plan"]["faults"], f"{name}: {plan['faults'][:3]}")
        logo = gl.compose(spec, [])
        for file, text in d["files"].items():
            where, loop, dark = f"{name} {file}", "loop" in file, "dark" in file
            root = ET.fromstring(text)
            ok("<script" not in text and "http" not in text.replace("http://www.w3.org/2000/svg", ""), f"{where}: not self-contained")
            ok("prefers-reduced-motion" in text, where)
            still = gl.svg(logo["view"], "", name, even=spec.get("even", True))
            ok(root.get("viewBox") == ET.fromstring(still).get("viewBox"), f"{where}: another view than logo.svg")
            ok(dark or f'<g id="mr">{logo["body"]}{logo["mark"]}</g>' in text, f"{where}: does not rest on logo.svg")
            names = re.findall(r'\bid="([^"]+)"', text)
            ok(len(names) == len(set(names)), f"{where}: an id twice")
            ok(set(re.findall(r'(?:url\(|href=")#([^")]+)', text)) <= set(names), f"{where}: a reference to nothing")
            tags = [e for e in root.iter() if e.tag.split("}")[1].startswith("animate")]
            ok(len({e.get("dur") for e in tags}) == 1, f"{where}: durations differ")
            for e in tags:
                times, values = [float(v) for v in e.get("keyTimes").split(";")], e.get("values").split(";")
                ok(len(times) == len(values) and times[0] == 0 and times[-1] <= 1, f"{where}: {e.get('attributeName')} keys")
                ok(all(a < b for a, b in zip(times, times[1:])), f"{where}: {e.get('attributeName')} times go back")
                ok(e.get("calcMode") == "discrete" or times[-1] == 1, f"{where}: {e.get('attributeName')} stops early")
                ok((e.get("repeatCount") == "indefinite") == loop and (e.get("fill") == "freeze") != loop, where)

        for p in plan["parts"]:
            if p.pair:
                continue
            ok(p.phase(plan["end"]) == ("rest", 0.0) and p.phase(plan["out"]) == ("rest", 0.0), f"{name} {p.id}: not at rest")
            ok(p.phase(plan["loop"]) is None, f"{name} {p.id}: still there when the loop starts again")
            if p.move not in ("bloom", "pour"):
                ok(p.state(plan["end"]) == p.shape and p.state(plan["out"]) == p.shape, f"{name} {p.id}: rests on another shape")
                before, after = (gl.render_shape(p.state(t), [])["outline"] for t in (p.start + p.length - 1e-4, plan["out"]))
                ok(max(math.dist(a, b) for a, b in zip(before, after)) < plan["size"] * 0.002, f"{name} {p.id}: jumps into rest")
            if p.move == "bloom":
                ok(all(any(math.dist(q, c) <= r for c, _, r, _ in p.dots) for q in samples(p, 60)[0]), f"{name} {p.id}: not filled")
            if p.move == "pour":
                line, brush = p.spine
                ok(all(off_line(q, line)[0] <= brush for q in samples(p, 60)[0]), f"{name} {p.id}: not filled")
                ok(all(math.dist(q, e) >= brush for q in p.r["outline"] for e in (line[0], line[-1])), f"{name} {p.id}: pops in")

        # what the file draws between two keys is the shape the geometry means, not only near its numbers:
        # an arc can be right in every digit and still bulge
        clock = Clock(plan["loop"], True, plan["size"])
        for p in plan["parts"]:
            if p.pair or p.move in ("bloom", "pour"):
                continue
            text = clock.path([p.path(t, []) for t in clock.times], "")
            tag = re.search(r'attributeName="d"[^>]*keyTimes="([^"]*)" values="([^"]*)"', text)
            keys, values = [float(v) * clock.dur for v in tag[1].split(";")], [split_path(v) for v in tag[2].split(";")]
            for f in range(0, clock.n, 3):
                t = clock.times[f]
                want = p.path(t, [])
                if want is None:
                    continue
                j = max(k for k, v in enumerate(keys) if v <= t + 1e-4)
                n = min(j + 1, len(keys) - 1)
                k = clamp((t - keys[j]) / (keys[n] - keys[j])) if n > j and values[j][0] == values[n][0] else 0
                got = join_path(values[j][0], [mix(x, y, k) for x, y in zip(values[j][1], values[n][1])], lambda v: f"{v:.6f}")
                got, want = trace_path(got), trace_path(want)
                ok(len(got) == len(want) and max(map(math.dist, got, want)) < plan["size"] * 0.001,
                   f"{name} {p.id} at {t:.2f} s: drawn {max(map(math.dist, got, want)):.2f} units off")
                s_ = p.state(t)
                if p.kind == "circle":
                    c, rr = s_["center"], [s_["r"]] + [h["r"] for h in s_.get("holes", [])]
                    ok(all(min(abs(math.dist(q, c) - r) for r in rr) < plan["size"] * 0.0006 for q in got), f"{name} {p.id}: not round")

        # nothing jumps: the speed changes little from frame to frame, except when the ball lands
        for p in plan["parts"]:
            if p.pair or p.move in ("bloom", "pour"):
                continue
            boxes = [s_ and gl.bbox(gl.render_shape(s_, [])["outline"]) for s_ in map(p.state, clock.times)]
            for f in range(2, len(boxes)):
                x, y, z = boxes[f - 2:f + 1]
                if x and y and z and not (p.move == "drop" and abs(clock.times[f] - p.start - FALL) < 0.05):
                    kick = max(abs(a - 2 * b + c) for a, b, c in zip(x, y, z))
                    ok(kick < plan["size"] * 0.025, f"{name} {p.id} at {clock.times[f]:.2f} s: jerks by {kick:.1f}")
            there = [f for f, v in enumerate(boxes) if v]
            for f in (there[0], there[-1]):                 # comes from nothing, or from outside the picture, and goes there
                v, view = boxes[f], d["made"]["view"]
                ok(max(v[2] - v[0], v[3] - v[1]) < 0.03 * plan["size"] or v[3] < view[1] + 0.05 * plan["size"],
                   f"{name} {p.id}: pops at {clock.times[f]:.2f} s, {v}")

    b, ribbon = made["b"]["plan"], made["ribbon"]["plan"]
    stem, ring, lens = b["parts"]
    ok(lens.pair == (stem, ring), "the overlap follows its two parts")
    for k in range(60):                     # the ring keeps standing on the baseline and on the stem's axis
        s = ring.state(ring.start + k / 40)
        ok(abs(s["center"][1] + s["r"] - 466) < 1e-6 and abs(s["center"][0] - s["r"] - 68) < 1e-6, f"ring leaves its seat {s}")
        ok(s["holes"][0]["r"] < 0.9 * s["r"], f"the hole breaks the ring {s}")
        s = stem.state(k / 30)
        low = max(q[1] for q in trace_path(stem.path(k / 30, [])))
        ok(low <= 466 + 1.6 or stem.leaning(k / 30), f"the stem sinks into the ground: {low}")
    ok(gl.bbox(gl.render_shape(stem.state(0.0), [])["outline"])[3] <= made["b"]["made"]["view"][1] + 10, "the ball starts out of sight")
    one, two = ribbon["parts"]
    ok(one.start == two.start and one.leave == two.leave, "twins move together")
    ok(all(math.dist(a, (-x[0], -x[1])) < 0.02 for a, x in zip(one.spine[0], two.spine[0])), "twins take the same way")

    # colours on dark: only what would vanish, and a face with eyes keeps its eyes
    ok(made["b"]["swapped"] == {}, f"the overlap colour never meets the background: {made['b']['swapped']}")
    ok(made["word"]["swapped"] == {gl.INK: PALE}, made["word"]["swapped"])
    ok(made["eye"]["swapped"] == {gl.INK: PALE, "#FFFFFF": DARK}, made["eye"]["swapped"])
    navy = animate({"shapes": [dict(id="o", type="circle", center=[0, 0], r=110, fill="#1E3A8A")]})
    ok(contrast(navy["swapped"]["#1E3A8A"], DARK) >= 3, navy["swapped"])
    asked = animate({"shapes": [dict(id="o", type="circle", center=[0, 0], r=110, fill="#1E3A8A")],
                     "motion": {"dark": {"background": "#000000", "fills": {"#1e3a8a": "#FFFFFF"}}}})
    ok(asked["swapped"] == {"#1E3A8A": "#FFFFFF"} and 'fill="#000000"' in asked["files"]["logo-loop-dark.svg"], "dark colours by hand")

    # references/math.md says what the code does
    with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "references", "math.md"), encoding="utf-8") as fh:
        rows = re.findall(r"^\| `(\w+)` \| ([\d.]+) \| ([\d.]+) \|(.*)$", fh.read(), re.M)
    ok({r[0] for r in rows} == set(MOVES), f"math.md lists other moves: {[r[0] for r in rows]}")
    p = copy.copy(stem)
    for move, inward, outward, rest in rows:
        p.move = move
        ok((float(inward), float(outward)) == (p.length, p.exit), f"math.md has other times for {move}")
        pairs = tuple((float(a), float(b)) for a, b in re.findall(r"([\d.]+) / ([\d.]+)", rest))
        ok(pairs == SPRINGS.get(move, ()), f"math.md has other springs for {move}: {pairs}")

    # the user's choices
    base = examples()["b"]
    d = animate(dict(base, motion={"parts": {"stem": "bloom"}, "order": ["ring"]}))
    p = d["plan"]["parts"]
    ok((p[0].move, p[1].start) == ("bloom", 0.0) and p[0].start > 0, "motion block")
    for name, spec in examples().items():
        for style in MOVES:
            logo = gl.compose(spec, [])
            plan = direct(spec, logo, [], style)
            ET.fromstring(build(spec, logo, plan, True))
            ok(not plan["faults"], f"{name} with {style}: {plan['faults'][:2]}")
    for wrong in ({"parts": {"ring": "drop"}}, {"parts": {"nobody": "grow"}}):
        try:
            animate(dict(base, motion=wrong))
            ok(False, f"accepted {wrong}")
        except SystemExit:
            checks += 1

    if browser:
        checks += in_browser(made)
    print(f"selftest: all {checks} checks passed" + ("" if browser else " (add --browser to compare the pictures too)"))


def in_browser(made):
    """In a real browser: the last frame is logo.svg, the loop starts and ends empty."""
    from PIL import Image, ImageChops
    chrome = find_browser()
    if not chrome:
        raise SystemExit("no Chrome, Edge or Chromium found (set CHROME to its path)")
    checks, size = 0, 300

    def run(item):
        name, d = item
        plan, found = d["plan"], 0
        spec = dict(examples()[name], name=name)
        logo = gl.compose(spec, [])
        still = gl.svg(logo["view"], logo["defs"] + logo["body"], name, even=spec.get("even", True))
        once, loop = d["files"]["logo-animated.svg"], d["files"]["logo-loop.svg"]
        rest = (plan["end"] + plan["out"]) / 2
        cells = [(once, plan["end"]), (once, plan["end"] - 1 / FPS), (loop, plan["loop"] - 1 / FPS), (once, plan["end"] * 0.5)]
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            def photo(k, shots, calm=False):        # edges are smoothed differently per place on the page:
                png = os.path.join(tmp, f"{k}.png")     # what has to be equal is taken at the same place
                shoot(chrome, [(t, s, "#fff") for t, s in shots], len(shots), size, png, still=calm)
                return Image.open(png).convert("RGB")
            logo_, *same = [photo(k, [shot]) for k, shot in enumerate((
                (still, None), (once, plan["end"] + 5), (loop, rest), (loop, 3 * round(plan["loop"] * FPS) / FPS + rest)))]
            same.append(photo("calm", [(loop, 0.3)], True))
            a = photo("row", cells)
        cut = lambda k: a.crop((k * size, 0, (k + 1) * size, size))
        worst = lambda x, y: max(hi for _, hi in ImageChops.difference(x, y).getextrema())
        white = Image.new("RGB", (size, size), "#fff")
        for picture, what in zip(same, ("play-once at rest", "loop at rest", "loop at rest, fourth round", "reduced motion")):
            assert worst(logo_, picture) == 0, f"{name}: {what} is not logo.svg"
            found += 1
        jump = ImageChops.difference(logo_, cut(1)).convert("L").point(lambda v: 255 if v > 90 else 0).histogram()[255]
        assert jump < size * size * 0.0006, f"{name}: a jump into rest, {jump} pixels"
        assert worst(cut(2), white) == 0, f"{name}: the loop does not end empty"
        assert worst(cut(3), white) > 0 and worst(cut(3), cut(0)) > 0, f"{name}: nothing moves"
        return found + 3
    with ThreadPoolExecutor(5) as pool:
        checks += sum(pool.map(run, made.items()))
    return checks


if __name__ == "__main__":
    main()
