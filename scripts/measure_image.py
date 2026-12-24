#!/usr/bin/env python3
"""Measure a reference logo image so its geometry can be rebuilt in logo units.

Usage: python3 measure_image.py logo.png --out OUTDIR [--height 466] [--unit 26]
       python3 measure_image.py logo.png --compare spec.json      how well a spec covers the image
       python3 measure_image.py selftest

Prints the content box and its ratio, the dominant colours, and the "reference" block for the
spec. Writes OUTDIR/reference-grid.svg (square, previewable): the image under a labelled grid in
logo units, with the box, its phi lines and diagonals, so that points can be read off precisely.
Points read off a curve go to `geom.py fit-circle x,y x,y x,y` to get its circle (5 or more points
over at least 60 degrees of the curve; three close points say little about the radius).
--compare prints the overlap (intersection / union, IoU) and the mean distance between the two
outlines, so a claim about the fit can be repeated.
Needs Pillow (pip install pillow).
"""
import argparse
import base64
import io
import json
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import geom  # noqa: E402

try:
    from PIL import Image, ImageChops, ImageDraw
except ImportError:
    raise SystemExit("Pillow is not installed: pip install pillow")


def n2(v):
    return f"{v:.2f}".rstrip("0").rstrip(".")


def pixels(img):
    """All pixels as a list, on old and new Pillow."""
    return list(img.get_flattened_data() if hasattr(img, "get_flattened_data") else img.getdata())


def content_mask(img, threshold=48, keep_white=False):
    """(mask 0/255, transparent, background): what differs from the background, for an RGBA image.

    The difference is the largest of the three channels. Grey values hide colours: pale yellow on
    white differs by 102 in blue, but only by 12 in grey. On a transparent background the opaque part
    counts, unless it is mostly white with something on it: then the white is paper too.
    """
    w, h = img.size
    corners = [img.getpixel(p) for p in ((0, 0), (w - 1, 0), (0, h - 1), (w - 1, h - 1))]
    alpha = img.getchannel("A").point(lambda v: 255 if v > 128 else 0)
    clear = sum(c[3] < 16 for c in corners) >= 3
    if clear:
        light = [c[3] > 128 and min(c[:3]) >= 240 for c in pixels(img)]
        solid = sum(1 for v in pixels(alpha) if v)
        if keep_white or not 0.3 * solid < sum(light) < 0.97 * solid:
            return alpha, True, None
        bg = (255, 255, 255)                 # a white card with transparent corners: the card is paper
    else:
        bg = max(set(corners), key=corners.count)[:3]
    r, g, b = ImageChops.difference(img.convert("RGB"), Image.new("RGB", img.size, bg)).split()
    far = ImageChops.lighter(ImageChops.lighter(r, g), b).point(lambda v: 255 if v > threshold else 0)
    return ImageChops.multiply(far, alpha), False, bg


def compare(image, spec, threshold=None, keep_white=False, side=500):
    """dict(iou, offset (mean outline distance, logo units), scale px per unit, x, y).

    The spec is laid over the image by its "reference" block when it has one. Otherwise scale and
    place are searched (from box on box) for the largest overlap: the two only share a shape.
    Without a threshold the edge is taken halfway between paper and ink, where a blurred edge really is.
    """
    import golden_logo as gl
    image = image.convert("RGBA")
    mask, clear, bg = content_mask(image, threshold or 48, keep_white)
    if not threshold and not clear:
        ink = sorted(max(abs(c[i] - bg[i]) for i in range(3)) for c, m in zip(pixels(image), pixels(mask)) if m)
        if ink:
            mask = content_mask(image, max(48, min(110, ink[len(ink) // 2] // 2)), keep_white)[0]
    box = mask.getbbox()
    if not box:
        raise SystemExit("no content found: try a lower --threshold")
    rendered = [gl.render_shape(s, []) for s in spec["shapes"]]
    x0, y0, x1, y1 = gl.bbox([p for r in rendered for p in r["outline"]])
    ref, factor = spec.get("reference"), min(1.0, side / max(image.size))
    size = tuple(max(1, round(v * factor)) for v in image.size)
    mask = mask.resize(size).point(lambda v: 255 if v > 127 else 0)
    box = mask.getbbox()

    def draw(k, x, y):
        out = Image.new("L", size, 0)
        place = lambda poly: [(p[0] * k + x, p[1] * k + y) for p in poly]
        for r in rendered:
            one = Image.new("L", size, 0)
            pen = ImageDraw.Draw(one)
            pen.polygon(place(r["outline"]), fill=255)
            for h in r["holes"]:
                pen.polygon(place(h), fill=0)
            out = ImageChops.lighter(out, one)
        return out

    def overlap(k, x, y):
        mine = draw(k, x, y)
        both = ImageChops.multiply(mine, mask).histogram()[255]
        either = ImageChops.lighter(mine, mask).histogram()[255]
        return both / either if either else 0.0, either - both

    if ref:
        k = ref["width"] and size[0] / ref["width"]
        spot = (k, -ref.get("x", 0) * k, -ref.get("y", 0) * k)
        best = overlap(*spot)
    else:
        k = (box[3] - box[1]) / (y1 - y0)
        spot = (k, (box[0] + box[2]) / 2 - (x0 + x1) / 2 * k, (box[1] + box[3]) / 2 - (y0 + y1) / 2 * k)
        best, step = overlap(*spot), 4.0
        cx, cy, reach = (x0 + x1) / 2, (y0 + y1) / 2, max(x1 - x0, y1 - y0)
        while step >= 0.25:
            tries = [(spot[0], spot[1] + dx, spot[2] + dy) for dx, dy in ((step, 0), (-step, 0), (0, step), (0, -step))]
            for f in (1, -1):                              # grow or shrink around the middle
                dk = f * step / reach
                tries.append((spot[0] + dk, spot[1] - cx * dk, spot[2] - cy * dk))
            found = max(((overlap(*t), t) for t in tries), key=lambda v: v[0][0])
            if found[0][0] > best[0]:
                best, spot = found
            else:
                step /= 2
    edge = sum(math.dist(a, b) for r in rendered for poly in [r["outline"]] + r["holes"]
               for a, b in zip(poly, poly[1:] + poly[:1]))
    return dict(iou=best[0], offset=best[1] / spot[0] ** 2 / edge, scale=spot[0] / factor,
                x=spot[1] / factor, y=spot[2] / factor)


def selftest():
    """Draw known pictures and measure them back."""
    checks = 0

    def ok(cond, what):
        nonlocal checks
        assert cond, what
        checks += 1

    pic = Image.new("RGB", (500, 500), "white")
    pen = ImageDraw.Draw(pic)
    pen.rectangle((50, 50, 399, 449), fill="#FFFF99")
    pen.rectangle((100, 60, 200, 440), fill="#112233")
    found = content_mask(pic.convert("RGBA"))
    ok(found[0].getbbox() == (50, 50, 400, 450) and found[2] == (255, 255, 255), f"pale colour lost: {found[0].getbbox()}")
    card = Image.new("RGBA", (300, 300), (0, 0, 0, 0))
    pen = ImageDraw.Draw(card)
    pen.ellipse((0, 0, 299, 299), fill="white")
    ok(content_mask(card)[0].getbbox() == (0, 0, 300, 300), "a white disc alone is the logo")
    pen.rectangle((100, 80, 179, 219), fill="#3A7EA4")
    ok(content_mask(card)[0].getbbox() == (100, 80, 180, 220), "a white card under a logo is paper")
    ok(content_mask(card, keep_white=True)[0].getbbox() == (0, 0, 300, 300), "--keep-white")
    spec = {"shapes": [{"id": "ring", "type": "circle", "center": [110, 110], "r": 110,
                        "holes": [{"type": "circle", "center": [110, 110], "r": 42}]},
                       {"id": "bar", "points": [[262, 0], [330, 0], [330, 356], [262, 356]]}]}
    big = Image.new("RGB", (2000, 2000), "white")
    pen = ImageDraw.Draw(big)
    at = lambda x, y: (x * 4 + 300, y * 4 + 240)
    pen.ellipse((*at(0, 0), *at(220, 220)), fill="#B00020")
    pen.ellipse((*at(68, 68), *at(152, 152)), fill="white")
    pen.rectangle((*at(262, 0), *at(330, 356)), fill="#B00020")
    small = big.resize((500, 500))
    fit = compare(small, spec)
    ok(fit["iou"] > 0.98 and abs(fit["scale"] - 1) < 0.01 and abs(fit["x"] - 75) < 1, f"own drawing: {fit}")
    fit = compare(small, {"shapes": spec["shapes"][:1]})
    ok(fit["iou"] < 0.8, f"half a logo must not fit: {fit}")
    placed = dict(spec, reference={"image": "", "x": -75, "y": -60, "width": 500, "height": 500})
    ok(compare(small, placed)["iou"] > 0.98, "placed by its reference block")
    print(f"selftest: all {checks} checks passed")


def main():
    if sys.argv[1:2] == ["selftest"]:
        return selftest()
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("image")
    ap.add_argument("--out")
    ap.add_argument("--compare", metavar="SPEC", help="measure how well this spec covers the image, then stop")
    ap.add_argument("--height", type=float, default=466, help="logo units for the content height (default 466)")
    ap.add_argument("--unit", type=float, help="grid spacing in logo units (default: an even token near height/16)")
    ap.add_argument("--threshold", type=float, help="colour difference (0 to 255) that counts as content "
                    "(default 48; halfway to the ink colour with --compare)")
    ap.add_argument("--keep-white", action="store_true", help="white on a transparent background is part of the logo")
    args = ap.parse_args()
    img = Image.open(args.image).convert("RGBA")
    if args.compare:
        with open(args.compare, encoding="utf-8") as fh:
            fit = compare(img, json.load(fh), args.threshold, args.keep_white)
        print(f"overlap (IoU) {fit['iou'] * 100:.1f}%, outlines {fit['offset']:.1f} logo units apart on average "
              f"(1 logo unit = {fit['scale']:.3f} px)")
        return
    if not args.out:
        raise SystemExit("give --out OUTDIR, or --compare SPEC")
    args.threshold = args.threshold or 48
    w_px, h_px = img.size
    small = img.copy()
    small.thumbnail((600, 600))
    mask, transparent, bg = content_mask(img, args.threshold, args.keep_white)
    if not mask.getbbox():
        raise SystemExit("no content found: try a lower --threshold")
    bx0, by0, bx1, by1 = mask.getbbox()
    # the box comes from the full-size image; the thumbnail is only for colours
    small_mask = content_mask(small, args.threshold, args.keep_white)[0]
    colours = [c[:3] for c, m in zip(pixels(small), pixels(small_mask)) if m] or [(0, 0, 0)]
    bw, bh = bx1 - bx0, by1 - by0
    scale = args.height / bh
    name, ratio, err = geom.nearest_ratio(bw, bh)

    # dominant colours of the content pixels
    strip = Image.new("RGB", (len(colours), 1))
    strip.putdata(colours)
    quant = strip.quantize(colors=6, method=Image.Quantize.MEDIANCUT)
    pal = quant.getpalette()
    counts = sorted(quant.getcolors(), reverse=True)
    dominant = []
    for count, idx in counts:
        r, g, b = pal[idx * 3: idx * 3 + 3]
        share = count / len(colours) * 100
        if share >= 2:
            dominant.append((f"#{r:02X}{g:02X}{b:02X}", share))

    lw, lh = bw * scale, bh * scale
    unit = args.unit or 2 * geom.snap_fib(args.height / 32)
    ref = {"image": os.path.abspath(args.image), "x": round(-bx0 * scale, 2), "y": round(-by0 * scale, 2),
           "width": round(w_px * scale, 2), "height": round(h_px * scale, 2), "opacity": 0.35}

    print(f"image {w_px} x {h_px} px, background {'transparent' if transparent else '#%02X%02X%02X' % bg}")
    print(f"content box {bw:.0f} x {bh:.0f} px at ({bx0:.0f}, {by0:.0f}) -> {lw:.1f} x {lh:.1f} logo units "
          f"(1 logo unit = {1 / scale:.3f} px)")
    print(f"ratio 1 : {ratio:.3f}, nearest {name} ({err:+.1f}%)")
    print("dominant colours: " + ", ".join(f"{c} {s:.0f}%" for c, s in dominant))
    print('spec block: "reference": ' + json.dumps(ref))

    # overlay: the image in logo units, the grid, the box, phi lines and diagonals
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    href = "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()
    pad = unit * 2
    side = max(lw, lh) + 2 * pad
    vx, vy = lw / 2 - side / 2, lh / 2 - side / 2
    sw_ = side / 900
    font = side / 70
    parts = [f'<rect x="{n2(vx)}" y="{n2(vy)}" width="{n2(side)}" height="{n2(side)}" fill="#FFFFFF"/>',
             f'<image href="{href}" x="{n2(ref["x"])}" y="{n2(ref["y"])}" width="{n2(ref["width"])}" '
             f'height="{n2(ref["height"])}" opacity="0.55" preserveAspectRatio="none"/>']
    k = math.ceil(vx / unit)
    while k * unit <= vx + side:
        x = k * unit
        major = k % 2 == 0
        parts.append(f'<line x1="{n2(x)}" y1="{n2(vy)}" x2="{n2(x)}" y2="{n2(vy + side)}" stroke="#2563EB" '
                     f'stroke-width="{n2(sw_ * (1 if major else .5))}" opacity="{0.55 if major else 0.3}"/>')
        if major:
            parts.append(f'<text x="{n2(x + sw_ * 2)}" y="{n2(vy + font * 1.2)}" font-family="Arial" '
                         f'font-size="{n2(font)}" fill="#1D4ED8">{n2(x)}</text>')
        k += 1
    k = math.ceil(vy / unit)
    while k * unit <= vy + side:
        y = k * unit
        major = k % 2 == 0
        parts.append(f'<line x1="{n2(vx)}" y1="{n2(y)}" x2="{n2(vx + side)}" y2="{n2(y)}" stroke="#2563EB" '
                     f'stroke-width="{n2(sw_ * (1 if major else .5))}" opacity="{0.55 if major else 0.3}"/>')
        if major:
            parts.append(f'<text x="{n2(vx + sw_ * 3)}" y="{n2(y - sw_ * 3)}" font-family="Arial" '
                         f'font-size="{n2(font)}" fill="#1D4ED8">{n2(y)}</text>')
        k += 1
    parts.append(f'<rect x="0" y="0" width="{n2(lw)}" height="{n2(lh)}" fill="none" stroke="#E8743B" '
                 f'stroke-width="{n2(sw_ * 2)}" stroke-dasharray="{n2(side / 120)}"/>')
    for f in (1 / geom.PHI ** 2, 1 / geom.PHI):
        parts.append(f'<line x1="{n2(lw * f)}" y1="0" x2="{n2(lw * f)}" y2="{n2(lh)}" stroke="#E8743B" '
                     f'stroke-width="{n2(sw_)}"/>')
        parts.append(f'<line x1="0" y1="{n2(lh * f)}" x2="{n2(lw)}" y2="{n2(lh * f)}" stroke="#E8743B" '
                     f'stroke-width="{n2(sw_)}"/>')
    parts.append(f'<path d="M0 0L{n2(lw)} {n2(lh)}M{n2(lw)} 0L0 {n2(lh)}" stroke="#94A3B8" '
                 f'stroke-width="{n2(sw_)}" fill="none"/>')
    parts.append(f'<text x="{n2(vx + font)}" y="{n2(vy + side - font)}" font-family="Arial" font-size="{n2(font * 1.1)}" '
                 f'fill="#0F172A">box {n2(lw)} x {n2(lh)} · grid {n2(unit)} · ratio 1 : {ratio:.3f} ({name})</text>')
    os.makedirs(args.out, exist_ok=True)
    target = os.path.join(args.out, "reference-grid.svg")
    with open(target, "w", encoding="utf-8") as fh:
        fh.write(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{n2(vx)} {n2(vy)} {n2(side)} {n2(side)}" '
                 f'width="1200" height="1200">' + "".join(parts) + "</svg>\n")
    print("written:", target)


if __name__ == "__main__":
    main()
