# Measure-first grid: from an existing logo

The image is the truth for the shape. Its sizes are measured, and the whole drawing is moved to the
closest one that sits on the grid. Use this when the user wants their own logo, cleaned up on the
grid, not redesigned. The grid-first rule is weaker here: say so in the report.

For an exact copy (no rounding at all) do not use this path; set `"trace": true` in the spec.

## Steps

1. **Measure.**

   ```bash
   python3 scripts/measure_image.py logo.png --out measure/
   python3 scripts/geom.py fit-circle x,y x,y x,y x,y x,y      # for every curve
   ```

   Take 5 or more points per curve, spread over at least 60° of it. The script prints how certain
   the radius is.

2. **Write `measured.json`** in the normal spec format with the numbers exactly as read. Do not
   round them yourself. Put in the `"reference"` block printed by `measure_image.py`, so the
   sheet shows the image under the new lines.

3. **Snap.**

   ```bash
   python3 scripts/snap_logo.py measured.json --out snap/        # --tolerance 6, --scale auto
   python3 scripts/golden_logo.py snap/snapped.json --out out/
   python3 scripts/measure_image.py logo.png --compare snap/snapped.json
   ```

4. **Read `snap-report.md` and the renderer warnings.** Tell the user how far the outline moved,
   the largest size change, every size kept off the grid, and the overlap with the image.

## What the script does

- **Angles.** Sides that agree within reading error share one angle; mirrored sides too. A family
  within 1.5° of a golden angle takes it (1° for 30, 36, 45, 60, 72), and sides within 3° of level
  or upright become exactly so.
- **Relations.** It finds what belongs together in the measurement and keeps it exact: sides on one
  line, shared centres, circles that touch a side or each other, equal heights, point symmetry and
  mirror symmetry of the logo and of each shape. Full round ends stay half the width.
- **Sizes.** Radii, thickness and gaps are measured the way the renderer measures them. Equal ones
  are grouped, so they cannot end on different tokens. Each group takes the nearest token within
  `--tolerance` percent, after one overall scale near 1 that suits all of them. When a radius, a
  wall and an inner radius cannot all be tokens, the wall and one radius are, and the other is
  their sum or difference.
- **Solve.** The result is the drawing closest to the measurement that satisfies all of this
  (`references/math.md`, section 7). A size that the others already decide is not forced; the
  report shows the value it gets.
- **Widths and heights** take a token or a sum of two within 3%, else the nearest even number. The
  length of the whole logo follows from its parts.

## Reading the report

- **"Was it golden already?"** compares the fit with random logos of the same number of sizes. A
  high percentage means the golden grid is new, not something found in the original. Never tell
  the user their old logo "turns out to be golden" on the strength of small differences.
- **"Decided by the other sizes, off grid"** means two wishes exclude each other, for example three
  bars and two gaps inside a fixed width. Choose with the user which one gives way.
- **"More than two corner radii"**: merge the closest ones in `measured.json` and run again.

## Check by eye

- Places closer together than the reading error (0.8% of the shorter side, or `--noise`) are taken as one.
  That also removes a small deliberate overshoot of round letters; put it back afterwards and say so.
- Two parts that really are a little apart in the original (a step of a few units) are merged for
  the same reason: lower `--noise`.
- Arc ends (`from`, `to`) and free curves are not solved, only cleaned near golden angles.
- Compare `out/logo.svg` with the original image before delivering.
