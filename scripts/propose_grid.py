#!/usr/bin/env python3
"""Rule-first grid: propose size chains for a brief and/or an image, for the user to pick.

Usage: python3 propose_grid.py --out OUTDIR [--brief "round, bold, modular"] [--image ref.png]
       python3 propose_grid.py selftest

Three grid families are always proposed, best match first:
  circles  tangent Fibonacci circles          squares  modular square cells
  lines    one golden angle and parallel gaps
Writes OUTDIR/grid-options.svg (the three specimens side by side) and
grid-options-preview.svg (the same on a square canvas), OUTDIR/grid-<family>.json
(a starter spec for golden_logo.py: replace its specimen shapes with the logo) and
OUTDIR/grid-options.json (the tokens).

The brief is read as English style words. An image only informs the choice (which family, which
weight); no size is ever taken from it. --image needs Pillow.
"""
import argparse
import json
import math
import os
import re
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import geom  # noqa: E402
import golden_logo  # noqa: E402

PHI = geom.PHI
FAMILIES = ("circles", "squares", "lines")
FILL = "#0F172A"
WORDS = {
    "circles": "round circle circular organic soft friendly curvy curve smooth warm playful natural "
               "flowing elegant bubbly ring",
    "squares": "modular square pixel grid tech technical digital system icon ui blocky block monoline "
               "structured solid industrial architectural uniform",
    "lines": "sharp angular dynamic speed fast diagonal slant slanted arrow sport energetic forward "
             "triangle edgy aggressive motion italic",
    "light": "light thin fine delicate airy minimal slim hairline",
    "bold": "bold heavy thick strong chunky solid powerful",
    "wide": "wide stable calm low",
}
WEIGHTS = ("light", "regular", "bold")


def has(words, key):
    return sorted(words & set(WORDS[key].split()))


# ---------------------------------------------------------------- image traits
def image_traits(path, threshold=48):
    """{ratio, stroke (mean stroke / content height), axis, oblique, curved (boundary shares)}."""
    try:
        from PIL import Image, ImageFilter
    except ImportError:
        raise SystemExit("--image needs Pillow: pip install pillow")
    import measure_image
    img = Image.open(path).convert("RGBA")
    img.thumbnail((400, 400))
    mask = measure_image.content_mask(img, threshold)[0]
    box = mask.getbbox()
    if not box:
        raise SystemExit("no content found in the image")
    mask = mask.crop(box)
    bw, bh = mask.size
    pad = Image.new("L", (bw + 8, bh + 8), 0)
    pad.paste(mask, (4, 4))
    area = sum(1 for v in pad.tobytes() if v)
    soft = pad.filter(ImageFilter.GaussianBlur(2)).load()
    hist = [0.0] * 36                                   # edge direction, 5 degree bins over 180
    for y in range(1, pad.size[1] - 1):
        for x in range(1, pad.size[0] - 1):
            gx = soft[x + 1, y] - soft[x - 1, y]
            gy = soft[x, y + 1] - soft[x, y - 1]
            m = math.hypot(gx, gy)
            if m > 20:
                hist[int((math.degrees(math.atan2(gy, gx)) % 180 + 2.5) // 5) % 36] += m
    total = sum(hist) or 1
    axis = sum(hist[i] for i in (35, 0, 1, 17, 18, 19)) / total
    rest = [0 if i in (35, 0, 1, 17, 18, 19) else hist[i] for i in range(36)]
    peaks = sorted((rest[i - 1] + rest[i] + rest[(i + 1) % 36] for i in range(36)), reverse=True)
    oblique = peaks[0] / total
    curved = max(0.0, 1 - axis - oblique)
    # perimeter from the gradient sum: a blurred step of 255 adds about 2 x 255 per pixel of edge
    perimeter = sum(hist) / (2 * 255) or 1
    return {"ratio": max(bw, bh) / min(bw, bh), "stroke": 2 * area / perimeter / bh,
            "axis": axis, "oblique": oblique, "curved": curved}


# ---------------------------------------------------------------- chains
def rank(brief, traits):
    """(families best first, weight or None when only the image can tell, {family: reason})."""
    words = set(re.findall(r"[a-z]+", brief.lower()))
    score = {"circles": 0.3, "squares": 0.1, "lines": 0.2}          # tie order when nothing is known
    why = {f: [] for f in FAMILIES}
    for f in FAMILIES:
        hit = has(words, f)
        score[f] += 2 * len(hit)
        if hit:
            why[f].append("brief says " + ", ".join(hit))
    if traits:
        # about 0.5 of a round logo's edges are curved; boxy logos are mostly axis aligned
        for f, value, floor, label in (("circles", traits["curved"], 0.45, "curved"),
                                       ("squares", traits["axis"], 0.55, "horizontal or vertical"),
                                       ("lines", traits["oblique"], 0.3, "on one slant")):
            score[f] += 1.5 * max(0.0, value - floor) / (1 - floor) * 2
            if value > floor:
                why[f].append(f"image edges are {value:.0%} {label}")
    weight = "regular"
    if has(words, "bold") and not has(words, "light"):
        weight = "bold"
    elif has(words, "light"):
        weight = "light"
    elif traits and traits.get("stroke"):
        weight = None
    return sorted(FAMILIES, key=lambda f: -score[f]), weight, why


def weight_near(family, stroke):
    """The weight of this family whose stroke / height is closest to the one seen in the image."""
    def share(weight):
        tokens = chain(family, weight)[0]
        return tokens["stroke"] / tokens["cap"]
    return min(WEIGHTS, key=lambda w: abs(math.log(share(w) / stroke)))


def poly(sid, points, radii):
    return {"id": sid, "points": [[round(x, 2), round(y, 2)] for x, y in points], "radii": radii, "fill": FILL}


def chain(family, weight, brief=""):
    """(tokens, starter spec) for one family and weight.

    circles: R = r + stroke, all three tokens (110 = 68 + 42 = 42 + 68 = 26 + 84), cap = 2R x phi.
    squares: whole units u: cap 13 u, x-height 8 u, stroke 1, 2 or 3 u; u is the token.
    lines:   stroke = gap x phi, both measured at right angles to the slant.
    """
    i = WEIGHTS.index(weight)
    wide = bool(has(set(re.findall(r"[a-z]+", brief.lower())), "wide"))
    if family == "circles":
        big, stroke, inner, corner = 110, (42, 68, 84)[i], (68, 42, 26)[i], (16, 34, 42)[i]
        cap = 356
        tokens = {"cap": cap, "x_height": 2 * big, "R": big, "stroke": stroke, "r": inner,
                  "corner": corner, "letter_gap": [42, 26], "symbol_gap": 68, "angle": 51.83}
        cx, cy = big, cap - big              # the bowl touches the stem's outer side: one wall, stroke wide
        shapes = [poly("stem", [(0, 0), (stroke, 0), (stroke, cap), (0, cap)], corner),
                  {"id": "bowl", "type": "circle", "center": [cx, cy], "r": big, "fill": FILL,
                   "holes": [{"type": "circle", "center": [cx, cy], "r": inner}]}]
        extra = {"grids": ["edges", "box"],
                 "levels": {"cap": 0, "x": cap - 2 * big, "baseline": cap, "descender": cap + big}}
    elif family == "squares":
        u, k = 34, i + 1
        stroke, side, cap = k * u, 8 * u, 13 * u
        hole, corner = side - 2 * stroke, 10 if k == 1 else u       # u / 2 = 17 would be odd
        tokens = {"cap": cap, "x_height": side, "unit": u, "stroke": stroke, "r": corner,
                  "letter_gap": [u], "symbol_gap": 2 * u, "angle": 90}
        top = cap - side
        shapes = [poly("stem", [(0, 0), (stroke, 0), (stroke, cap), (0, cap)], corner),
                  {"id": "bowl", "points": [[0, top], [side, top], [side, cap], [0, cap]], "radii": corner,
                   "fill": FILL, "holes": [{"points": [[stroke, top + stroke], [stroke + hole, top + stroke],
                                                       [stroke + hole, cap - stroke], [stroke, cap - stroke]]}]}]
        extra = {"grids": ["edges", "box", "square"], "square_grid": {"unit": u, "origin": [0, 0]},
                 "levels": {"cap": 0, "x": top, "baseline": cap, "descender": cap + 2 * u}}
    elif family == "lines":
        stroke, gap, corner, cap = (42, 68, 84)[i], (26, 42, 52)[i], 10, 288
        angle = math.degrees(math.atan(1 / PHI if wide else PHI))        # from the horizontal
        tokens = {"cap": cap, "stroke": stroke, "gap": gap, "corner": corner, "symbol_gap": 68,
                  "angle": round(angle, 2)}
        run = cap / math.tan(math.radians(angle))
        sin = math.sin(math.radians(angle))
        wx, gx = stroke / sin, gap / sin                  # horizontal offsets of perpendicular sizes
        shapes = [poly(f"band{n + 1}", [(run + x, 0), (run + x + wx, 0), (x + wx, cap), (x, cap)], corner)
                  for n, x in enumerate((0, wx + gx))]
        extra = {"grids": ["edges", "box"],
                 "construction": {"lines": [[0, cap, round(run, 2), 0]]}}
    else:
        raise ValueError(f"unknown grid family {family}")
    spec = dict({"name": f"{family} {weight}", "shapes": shapes}, **extra)
    return tokens, spec


# ---------------------------------------------------------------- output
def options_svg(options, square=False):
    """The specimens side by side, on their own guides, at one common scale."""
    col, height, parts = 560, 760, []
    zoom = 440 / max(o["tokens"]["cap"] + 2 * o["tokens"].get("unit", 0) for o in options)   # one scale for all
    for n, opt in enumerate(options):
        spec, tok = opt["spec"], opt["tokens"]
        rendered = [golden_logo.render_shape(s, []) for s in spec["shapes"]]
        defs, body = golden_logo.logo_body(spec["shapes"], rendered)
        x0, y0, x1, y1 = golden_logo.bbox([p for r in rendered for p in r["outline"]])
        dx, dy = n * col + (col - (x1 - x0) * zoom) / 2 - x0 * zoom, 540 - y1 * zoom
        g = [defs]
        if opt["family"] == "squares":
            u = tok["unit"]
            for k in range(-1, int((x1 - x0) / u) + 2):
                g.append(golden_logo.line((x0 + k * u, y0 - u), (x0 + k * u, y1 + u), "#CBD5E1", 1))
            for k in range(-1, int((y1 - y0) / u) + 2):
                g.append(golden_logo.line((x0 - u, y0 + k * u), (x1 + u, y0 + k * u), "#CBD5E1", 1))
        g.append(f'<g opacity="0.82">{body}</g>')
        for r in rendered:
            for c in r["corners"]:
                g.append(golden_logo.circle(c["c"], c["r"], golden_logo.GUIDE, 1.2))
            for cv in r["curves"]:
                if cv[0] == "circle":
                    g.append(golden_logo.circle(cv[1], cv[2], golden_logo.GUIDE, 1.2))
        for a in spec.get("construction", {}).get("lines", []):
            g.append(golden_logo.line(a[:2], a[2:], golden_logo.TEAL, 1.2, "6 6"))
        parts.append(f'<g transform="translate({dx:.2f} {dy:.2f}) scale({zoom:.4f})">' + "".join(g) + "</g>")
        left = n * col + 40
        sizes = ", ".join(f"{k.replace('_', ' ')} {v if not isinstance(v, list) else '/'.join(map(str, v))}"
                          for k, v in tok.items())
        parts.append(golden_logo.text(left, 620, f"{n + 1}. {opt['family']} ({opt['weight']})", 26, FILL, True))
        words, row, rows = sizes.split(", "), "", []
        for word in words:
            if len(row) + len(word) > 44:
                rows.append(row)
                row = ""
            row += (", " if row else "") + word
        rows.append(row)
        parts += [golden_logo.text(left, 654 + 24 * k, s, 17, "#334155") for k, s in enumerate(rows)]
    w = col * len(options)
    h = max(w, height) if square else height          # previewers such as qlmanage crop other shapes
    top = (height - h) // 2
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 {top} {w} {h}" width="{w}" height="{h}">'
            f'<rect y="{top}" width="{w}" height="{h}" fill="#FFFFFF"/>' + "".join(parts) + "</svg>\n")


def propose(brief, traits):
    order, weight, why = rank(brief, traits)
    out = []
    for f in order:
        w = weight or weight_near(f, traits["stroke"])
        tokens, spec = chain(f, w, brief)
        out.append({"family": f, "weight": w, "why": why[f], "tokens": tokens, "spec": spec})
    return out


def selftest():
    checks = 0

    def ok(cond, what):
        nonlocal checks
        if not cond:
            raise AssertionError(what)
        checks += 1

    ok(rank("round, bold, modular", None)[1] == "bold", "weight from brief")
    ok(rank("sharp fast", None)[0][0] == "lines", "lines first")
    ok(rank("pixel tech icon", None)[0][0] == "squares", "squares first")
    ok(rank("", None)[0][0] == "circles", "default order")
    for f in FAMILIES:                       # a heavier weight is heavier, and the proportions are golden
        shares = [chain(f, w)[0]["stroke"] / chain(f, w)[0]["cap"] for w in WEIGHTS]
        ok(shares[0] * 1.2 < shares[1] and shares[1] * 1.2 < shares[2], f"{f}: stroke / cap {shares}")
        for w in WEIGHTS:
            t = chain(f, w)[0]
            golden = t["stroke"] / t["gap"] if f == "lines" else t["cap"] / t["x_height"]
            ok(abs(golden / PHI - 1) < 0.01, f"{f} {w}: {golden:.3f} is not phi")
            ok(weight_near(f, t["stroke"] / t["cap"]) == w, f"{f} {w} is found again from its stroke")
    specimens = propose("round", None)
    for square, size in ((False, 'width="1680" height="760"'), (True, 'width="1680" height="1680"')):
        ok(size in options_svg(specimens, square).split(">")[0], f"specimen sheet, square={square}")
    with tempfile.TemporaryDirectory() as tmp:
        runs = []
        for f in FAMILIES:
            for weight in WEIGHTS:
                for brief in ("", "wide"):
                    tokens, spec = chain(f, weight, brief)
                    sizes = [v for k, val in tokens.items() if k != "angle"
                             for v in (val if isinstance(val, list) else [val])]
                    ok(all(geom.is_even(v) for v in sizes), f"{f} {weight}: even tokens {sizes}")
                    path = os.path.join(tmp, f"{f}-{weight}-{brief}.json")
                    with open(path, "w", encoding="utf-8") as fh:
                        json.dump(spec, fh)
                    runs.append((path, subprocess.Popen(
                        [sys.executable, os.path.join(HERE, "golden_logo.py"), path, "--out", path[:-5]],
                        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)))
        for path, proc in runs:
            text = proc.communicate()[0]
            ok(proc.returncode == 0, f"{path}: renderer failed\n{text}")
            bad = [l for l in text.splitlines() if l.startswith("WARNING")]
            ok(not bad, f"{os.path.basename(path)}: {bad}")
    print(f"selftest: all {checks} checks passed")


def main():
    if sys.argv[1:2] == ["selftest"]:
        return selftest()
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--brief", default="")
    ap.add_argument("--image")
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    if not args.brief and not args.image:
        raise SystemExit("give --brief, --image, or both")
    traits = image_traits(args.image) if args.image else None
    options = propose(args.brief, traits)
    os.makedirs(args.out, exist_ok=True)
    if traits:
        name, ratio, err = geom.nearest_ratio(traits["ratio"], 1)
        print(f"image: ratio 1 : {ratio:.3f} (nearest {name}), edges {traits['curved']:.0%} curved, "
              f"{traits['axis']:.0%} axis, {traits['oblique']:.0%} one slant, stroke/height {traits['stroke']:.2f}")
    for n, opt in enumerate(options, 1):
        with open(os.path.join(args.out, f"grid-{opt['family']}.json"), "w", encoding="utf-8") as fh:
            json.dump(opt["spec"], fh, indent=1)
        print(f"{n}. {opt['family']} ({opt['weight']}): {'; '.join(opt['why']) or 'alternative'}")
        print("   " + json.dumps(opt["tokens"]))
    with open(os.path.join(args.out, "grid-options.svg"), "w", encoding="utf-8") as fh:
        fh.write(options_svg(options))
    with open(os.path.join(args.out, "grid-options-preview.svg"), "w", encoding="utf-8") as fh:
        fh.write(options_svg(options, square=True))
    with open(os.path.join(args.out, "grid-options.json"), "w", encoding="utf-8") as fh:
        json.dump([{k: v for k, v in o.items() if k != "spec"} for o in options], fh, indent=1)
    print("written: grid-options.svg, grid-options-preview.svg, grid-options.json, " +
          ", ".join(f"grid-{o['family']}.json" for o in options))


if __name__ == "__main__":
    main()
