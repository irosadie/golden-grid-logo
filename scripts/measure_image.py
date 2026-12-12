#!/usr/bin/env python3
"""Measure a reference logo image so its geometry can be rebuilt in logo units.

Usage: python3 measure_image.py logo.png --out OUTDIR [--height 343] [--unit 21]

Prints the content box and its ratio, the dominant colours, and the "reference" block for the
spec. Writes OUTDIR/reference-grid.svg (square, previewable): the image under a labelled grid in
logo units, with the box, its phi lines and diagonals, so that points can be read off precisely.
Points read off a curve go to `geom.py fit-circle x,y x,y x,y` to get its circle.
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
    from PIL import Image
except ImportError:
    raise SystemExit("Pillow is not installed: pip install pillow")


def n2(v):
    return f"{v:.2f}".rstrip("0").rstrip(".")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("image")
    ap.add_argument("--out", required=True)
    ap.add_argument("--height", type=float, default=343, help="logo units for the content height (default 343)")
    ap.add_argument("--unit", type=float, help="grid spacing in logo units (default: a Fibonacci value near height/16)")
    ap.add_argument("--threshold", type=float, default=48, help="colour distance that counts as content")
    args = ap.parse_args()

    img = Image.open(args.image).convert("RGBA")
    w_px, h_px = img.size
    small = img.copy()
    small.thumbnail((600, 600))
    k_px = w_px / small.size[0]
    px = small.load()
    sw, sh = small.size
    corners = [px[0, 0], px[sw - 1, 0], px[0, sh - 1], px[sw - 1, sh - 1]]
    transparent = sum(c[3] < 16 for c in corners) >= 3
    bg = max(set(corners), key=corners.count)

    def is_content(c):
        if transparent:
            return c[3] > 128
        return c[3] > 128 and math.dist(c[:3], bg[:3]) > args.threshold

    xs, ys, colours = [], [], []
    for y in range(sh):
        for x in range(sw):
            c = px[x, y]
            if is_content(c):
                xs.append(x)
                ys.append(y)
                colours.append(c[:3])
    if not xs:
        raise SystemExit("no content found: try a lower --threshold")
    # the box is measured on the full-size image; the thumbnail is only for colours
    if transparent:
        mask = img.getchannel("A").point(lambda v: 255 if v > 128 else 0)
    else:
        from PIL import ImageChops
        diff = ImageChops.difference(img.convert("RGB"), Image.new("RGB", img.size, bg[:3]))
        mask = diff.convert("L").point(lambda v: 255 if v > args.threshold / 2 else 0)
    bx0, by0, bx1, by1 = mask.getbbox() or (min(xs) * k_px, min(ys) * k_px, (max(xs) + 1) * k_px, (max(ys) + 1) * k_px)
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

    print(f"image {w_px} x {h_px} px, background {'transparent' if transparent else '#%02X%02X%02X' % bg[:3]}")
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
