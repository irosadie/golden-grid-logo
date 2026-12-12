# Golden ratio grids

**Sizes are even.** The examples here quote single Fibonacci numbers to explain the ratios; in a
spec, double them (13, 21, 34, 55, 89 become 26, 42, 68, 110, 178).

φ = 1.618034 · 1/φ = 0.618 · 1/φ² = 0.382 · 1/φ³ = 0.236 · 1/φ⁴ = 0.146

## Contents

1. Fibonacci circle grid
2. Concentric φⁿ circles
3. Golden rectangle and golden spiral
4. Phi grid
5. Golden angles
6. Golden triangle and pentagon
7. Lockup, clear space, minimum size
8. Optical corrections
9. Square (modular) grid
10. Guide lines and angles
11. Ellipses and ovals
12. Root rectangles and named ratios
13. Canvas circles (app icons)
14. From image to grid

## 1. Fibonacci circle grid

Circles with radius 8, 13, 21, 34, 55, 89, 144. The logo's curves are taken from these circles,
and the straight sides are tangent lines between them.

Good for: organic symbols (leaf, bird, round letters).
Rule: circles are tangent or concentric; avoid more than 4 sizes.
Spec: corner radii in `radii`.

## 2. Concentric φⁿ circles

One centre, radii R, R/φ, R/φ², R/φ³. They set rings, thickness and inner space.
Example: outer curve 55, gap 34, inner space 21 (55 − 34).

Good for: monograms with a bowl, app icons, targets, signals.
Spec: `"rings": {"center": [x, y], "radii": [21, 34, 55, 89]}`.

## 3. Golden rectangle and golden spiral

A 1 : φ rectangle. Cutting off one square leaves a smaller golden rectangle. A quarter circle in
each square forms the spiral.

Good for: setting the bounding box, focal points, "flowing" curves.
Rule: important points fall on square boundaries. A spiral laid over a logo without touching its
shape proves nothing; do not use it that way.
Spec: `"grids": ["spiral"]`.

## 4. Phi grid

Lines at 38.2% and 61.8% of the width and height (parts 1 : 0.618 : 1).

Good for: placing eyes, holes, the centre of weight, lockup composition.
Spec: `"grids": ["phi"]`.

## 5. Golden angles

| Angle | Origin | Use for |
|---|---|---|
| 31.72° | arctan(1/φ) | side slant, folds |
| 58.28° | arctan(φ) | steep diagonal |
| 20.91° | arctan(1/φ²) | gentle slant |
| 36° / 72° | pentagon | stars, five-way forms |
| 137.5° | 360°/φ² | rotational layout (petals, spiral points) |

Use one main angle for all diagonals.

## 6. Golden triangle and pentagon

- Golden triangle: 36°-72°-72°, leg : base = φ.
- Golden gnomon: 108°-36°-36°, base : leg = φ.
- Pentagon: diagonal : side = φ.

Good for: sharp-cornered logos, stars, arrows, origami.

## 7. Lockup, clear space, minimum size

H = icon height.

| Measure | Value |
|---|---|
| Cap height (stacked layout) | H/φ³ |
| Icon-to-text distance (stacked) | H/φ⁴ |
| Cap height (horizontal) | H/φ² |
| Icon-to-text distance (horizontal) | H/φ⁴ |
| Clear space all around | the stroke thickness `a` |

Test at 16 px and 32 px: if a gap disappears (less than 1 px), make a small version with a wider
gap. At 32 px the minimum gap is about 1/32 of the icon height.

## 8. Optical corrections

Equal sizes do not always look equal.

- Round shapes look smaller than flat ones: overshoot the line by 1 to 3%.
- Sharp tips look recessed: align their corner circles, not the theoretical point.
- Horizontal bars look thicker than vertical ones: reducing them by 2 to 5% is allowed.
- The optical centre sits slightly above the geometric centre.

Record every correction in the report to the user, because it departs from the grid numbers.

## 9. Square (modular) grid

Equal squares, unit `u` from Fibonacci (13, 21, 34). All edges, circle centres and tangent points
fall on a grid line or in the middle of a cell.

Good for: UI icons, pixel or monoline logos, geometric letters, icon sets that must be uniform.
Rules:
- line thickness = a multiple of `u` or `u/2`; radius = `u`, `u/2` or `u × φ`
- the logo box is a whole number of cells (e.g. 8 × 13 cells, a Fibonacci ratio close to φ)
- square grid and phi grid can be combined: phi sets the large proportions, squares the detail

Spec: `"grids": ["square"]`, `"square_grid": {"unit": 21, "origin": [x, y]}`. The report counts
how many shape points fall on the grid; points off the grid must be intentional.

## 10. Guide lines and angles

Guide lines (keylines) are lines that really form sides: side extensions, tangents of two
circles, symmetry axes, box diagonals.

Rules:
- One main angle for all diagonals (table in section 5); its mirror (180° − α) counts as the
  same.
- Parallel sides that form a gap are a perpendicular distance `g` apart; the vertical offset is
  `g × √(1 + m²)`.
- A straight side that runs into a curve must be tangent to that circle
  (`geom.tangents_from_point`, `geom.common_tangents`), not merely touch it.
- The diagonal of a 1 : φ box lies at arctan(1/φ) = 31.72°, so the diagonal and a slanted side
  can share one line.

Spec: `"construction": {"lines": [[x1, y1, x2, y2], ...]}`, `"grids": ["edges", "diagonal"]`.

## 11. Ellipses and ovals

- **Golden ellipse:** long axis : short axis = φ (`geom.golden_ellipse(w)`: rx = w/2,
  ry = rx/φ).
- **Rotated ellipse:** rotate by the logo's main angle, not a random one.
- **The offset of an ellipse is not an ellipse.** A ring made of ellipses (rx, ry) and
  (rx − t, ry − t) is thinner at the ends of the long axis. When the thickness must be even, use
  circles or a four-centre oval.
- **Four-centre oval** (`geom.four_centre_oval(a, b)`): four circle arcs tangent to each other,
  close to an ellipse. Because all are circles, its offset is still a four-centre oval with radii
  r ± t, so the ring is even and each radius can be rounded to Fibonacci.
- Tangent of an ellipse at parameter t: `geom.ellipse_tangent`; line–ellipse intersection:
  `geom.ellipse_line`.

Spec: `{"type": "ellipse", "center": [x, y], "rx": 55, "ry": 34, "rotate": 0}`,
`"construction": {"ellipses": [[x, y, rx, ry, rot], ...]}`. The report states the rx : ry ratio
and the minimum and maximum thickness of an ellipse ring.

## 12. Root rectangles and named ratios

| Ratio | Value | Origin |
|---|---|---|
| 1 : 1 | 1 | square, app icon |
| 1 : φ | 1.618 | golden rectangle |
| 1 : √2 | 1.414 | diagonal of a square, A paper |
| 1 : √3 | 1.732 | equilateral triangle, hexagon |
| 1 : √5 | 2.236 | two golden rectangles side by side |
| 1 : φ² | 2.618 | long wordmark |
| 2 : 3, 3 : 4, 9 : 16 | | screen and photo ratios |

The report always names the nearest ratio and the difference. Claim a ratio only when the
difference is below about 0.5%.

## 13. Canvas circles (app icons)

For a logo on a square canvas of size S: circles Ø S, Ø S/φ (61.8%) and Ø S/φ² (38.2%) centred
on the canvas. The main symbol usually fits inside Ø 61.8%; the icon's safe area (not clipped by
a round mask) lies inside Ø S. A large logo curve may be taken straight from the 61.8% circle so
that the curve "belongs" to the canvas.

## 14. From image to grid

1. `measure_image.py` → box, ratio, colours and `reference-grid.svg` in logo units.
2. Read corner points and points on curves from that grid.
3. Curves: `geom.py fit-circle` (3+ points). A small leftover error means a circle; a large one
   means an ellipse or a free curve that has to be replaced by arcs.
4. Round every size to a Fibonacci token, recompute positions with formulas, and note the
   difference from the original image (e.g. "roof angle 20.55°, nearest arctan(1/φ²) = 20.91°").
5. Set the image as `"reference"` in the spec so it shows under the construction sheet and the
   coloring page.
