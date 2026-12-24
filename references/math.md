# Construction formulas

The formulas and rules behind the scripts: sections 1 to 6 are `geom.py`, the others name their script. Coordinates are SVG style: y grows downward. A line is
written as a point `p` and a direction `d`; `u` = d/|d|; `perp(v)` = (−vy, vx); `×` = 2D cross
product (ax·by − ay·bx). `python3 scripts/geom.py selftest` checks the formulas of
sections 1 to 6 numerically; the other scripts have a `selftest` too.

## Contents

1. Golden numbers and Fibonacci
2. Lines
3. Circles
4. Corner circles (fillets)
5. Ellipses and ovals
6. Golden figures
7. Snapping a measured logo
8. How the report measures a drawing
9. Optical spacing
10. Reading an image
11. Motion
12. Splitting the drawing into areas
13. How to use them in a logo

## 1. Golden numbers and Fibonacci

- φ = (1 + √5)/2 = 1.618034; 1/φ = φ − 1 = 0.618; 1/φ² = 1 − 1/φ = 0.382.
- Golden section of a length L: L/φ + L/φ² = L (`golden_cuts`). Example: 343 → 211.99 + 131.01.
- Ring series: r, r/φ, r/φ², … (`phi_series`).
- Fibonacci F(n+1)/F(n) → φ; 55/34 = 1.6176. Since F(n+1) = F(n) + F(n−1), a radius, a wall and
  the inner radius are all in the series only for neighbours: 110 = 68 + 42.
- **Sizes** (`SIZES`): the chain 2F = 4 6 10 16 26 42 68 110 178 288 466, each token's diameter 2t,
  and its half when even. `grid_name` names a value, `nearest_size` finds the closest one,
  `sum_of_two` splits an overall length into two tokens of 10 or more. `ROUND_WIDTHS` are the
  stroke widths whose half is even too (20 32 52 68 84 136 220), so the end can be fully round.
- **Chance** (`chance_on_grid`): share of random sizes between 10 and 400 within a tolerance of a
  size: 19% at 2%, 37% at 4%, 54% at 6%, 71% at 8%. A few sizes that fit prove nothing.
- Nearest named ratio of long/short, by relative distance |ln(a/b)| (`nearest_ratio`).
- Golden angles: arctan(1/φ) = 31.72°, arctan(φ) = 58.28°, arctan(1/φ²) = 20.91°, arctan(φ²) =
  69.09°, arccos(1/φ) = 51.83°, arcsin(1/φ) = 38.17°, 360°/φ² = 137.51° (`angle_name` folds angles
  into 0..90° so that mirrors count as the same).

## 2. Lines

- Intersection p1 + t·d1 = p2 + s·d2: t = ((p2 − p1) × d2) / (d1 × d2); parallel when
  d1 × d2 = 0 (`intersect_lines`).
- Parallel line at perpendicular distance k: p + k·perp(u) (`offset_line`).
- Projection of q onto a line: p + u·((q − p)·u) (`project`).
- Signed distance: u × (q − p) (`point_line_distance`).
- Vertical shift that puts two lines of slope m a perpendicular distance g apart: g·√(1 + m²)
  (`vertical_offset`). Example: g = 34, m = 1/φ → 39.97.

## 3. Circles

- Line–circle: f = p − c, b = f·u, D = b² − (|f|² − r²); points p + u(−b ± √D) (`circle_line`).
- Circle–circle: d = |c2 − c1|, a = (r1² − r2² + d²)/2d, h = √(r1² − a²); points
  c1 + a·û ± h·perp(û) (`circle_circle`).
- Tangent outside when d = r1 + r2, inside when d = |r1 − r2| (`tangency`).
- Circle through 3 points: centre = intersection of the perpendicular bisectors of ab and bc
  (`circle_3_points`).
- Best circle through many points (`fit_circle`, `fit_circle_info`). Start (Kåsa): solve
  x² + y² + Dx + Ey + F = 0 by least squares; centre (−D/2, −E/2), r = √(cx² + cy² − F). That
  start alone is biased on short arcs (a radius of 110 reads as 103 on 40° of arc), because it
  minimises the error of r², not of r. So it is refined with Gauss–Newton on the distances
  e_i = |p_i − c| − r: rows of J are ((c − p_i)/|p_i − c|, −1), step = −(JᵀJ)⁻¹Jᵀe, repeated until
  it stops. Standard error of r: √(s²·[(JᵀJ)⁻¹]₃₃) with s² = Σe²/(n − 3).
- Tangents from a point q: angle at the centre = arccos(r/|q − c|) on both sides of the direction
  c→q (`tangents_from_point`).
- Common tangents of two circles: the normal n satisfies n·(c2 − c1) = r1 − s·r2 (s = +1 outer,
  −1 inner); n = k·û ± √(1 − k²)·perp(û), k = (r1 − s·r2)/d; tangent points c1 + r1·n and
  c2 + s·r2·n (`common_tangents`).

## 4. Corner circles (fillets)

- **Two lines** meeting at p1 with angle θ: centre at r/sin(θ/2) along the bisector; tangent
  points r/tan(θ/2) from p1 (`fillet_lines`). Example θ = 90°, r = 13: centre 18.38, tangent 13.
- **A line and a large circle (O, R):** the centre C is on the line shifted by r, at R − r from O
  (touching from inside) or R + r (from outside). Tangent point on the arc:
  O + (C − O)·R/(R − r) (inside) or O + (C − O)·R/(R + r) (outside); on the line: the projection
  of C (`fillet_line_circle`).
- **Two circles:** the centre is r1 + r (outside) or |r1 − r| (inside) from c1, likewise from c2:
  the intersection of two helper circles. When the new circle is the larger one it touches from
  around, and the touch point is on the far side of c1 (`fillet_circles`).
- **A turn of width t:** both corners share one centre, R = r + t.

## 5. Ellipses and ovals

- Point: c + R(rot)·(rx·cos t, ry·sin t) (`ellipse_point`); tangent direction:
  R(rot)·(−rx·sin t, ry·cos t) (`ellipse_tangent`).
- Parameter of a point q: rotate back to the ellipse axes, t = atan2(y/ry, x/rx)
  (`ellipse_param`).
- Line–ellipse: rotate and scale so the ellipse becomes the unit circle, cut, map back
  (`ellipse_line`).
- Golden ellipse of width w: rx = w/2, ry = rx/φ (`golden_ellipse`).
- Ring of ellipses (rx, ry) and (rx − t, ry − t): the wall is t at the ends of both axes and less
  everywhere between. In direction θ an ellipse reaches h(θ) = |(rx cos θ, ry sin θ)|; by the
  triangle inequality h(rx, ry) − h(rx − t, ry − t) ≤ |(t cos θ, t sin θ)| = t, with equality only
  on the axes. Example 144 × 89, t = 13: from 12.6 to 13 (`ellipse_ring_thickness`).
- Four-centre oval for axes a ≥ b: A = (a, 0), B = (0, −b); E on AB at distance a − b from B;
  the perpendicular bisector of AE cuts the x axis at the centre of the small arc and the y axis
  at the centre of the large arc. Small radius = a − cx, large radius = b + |cy|. The arcs are
  tangent (`four_centre_oval`). Example 144 × 89: small r 67.17 at x ±76.83; large r 213.3 at
  y ±124.3.
- Oval with a chosen small radius: the arcs join smoothly when (a − r)² + (R − b)² = (R − r)², so
  R = (a² + b² − 2ar) / (2(b − r)) (`oval_from_radius`). Half-axes 288 × 178 with r = 110 give
  R = 376.97: three of the four sizes can be tokens.

## 6. Golden figures

- Golden rectangle: short side s, long side s·φ (`golden_rectangle`).
- Pentagon: points at c + r·(cos(rot + 72k), sin(rot + 72k)); diagonal : side = φ (`pentagon`).
- Golden triangle: apex 36°, leg = base·φ (`golden_triangle`).

## 7. Snapping a measured logo

Rounding every coordinate bends parallel sides and breaks symmetry. `snap_logo.py` solves the
whole drawing at once.

- **Unknowns** x: the offset c = n·p of every side (its angle is fixed first), the centres of
  circles, arcs and ellipses, arc leads, and symmetry centres q. Radii are chosen beforehand.
- **Everything wanted is a linear equation a·x = b.** Two sides on one line: c₁ − c₂ = 0. Width t
  between parallel sides: c₂ − c₁ = t. Circle touching a side: n·m − c = ±r. Point symmetry
  p → 2q − p sends the side n·p = c to n·p = 2n·q − c, so c₁ + c₂ = 2n·q for a pair with the same
  n; a mirror works alike. A distance between two centres, |m₂ − m₁| = D, is not linear: it is
  replaced by u·(m₂ − m₁) = D along the current direction u and repeated until u stops turning.
- **Solution:** the x closest to the measurement x₀, min |x − x₀|² subject to all equations. They
  are added in order of priority: relations, thickness, gaps inside a shape, widths and heights,
  gaps between shapes, remaining steps. For each row, r = a − Σ(a·qᵢ)qᵢ removes what earlier rows
  already decide. If r ≠ 0: x ← x + r(b − a·x)/|r|², and q = r/|r| joins the list. If r = 0 the
  equation follows from the others, or contradicts them and is reported. Every step is at right
  angles to the earlier ones, so earlier equations stay exact.
- **Scale:** the factor within half a golden step (1/1.27 to 1.27) that brings the sizes closest to
  tokens, with a small price for leaving 1. Sizes already within 1% keep the scale at 1. Gaps between
  separate shapes count for little here, because some of them are accidents of the layout.
- **Was it golden already?** The same fit is run on random logos (same number of sizes, each moved
  by up to 25%, own best scale). When many of them fit as well as the real one, the fit is chance.

## 8. How the report measures a drawing

`golden_logo.py` measures what is visible, not what was typed. `tone(p)` is the fill of the topmost shape at
p, or nothing.

- **Probe.** The straight way from boundary point p to boundary point q counts only when the tone
  is the same all the way and different just outside both ends (0.3 units). Same tone = a
  thickness; no tone = a gap. An edge hidden under the same colour is therefore not measured.
- **Two sides:** parallel within 0.5°, side by side over at least 10% of the shorter one (3 units
  or more). Distance = difference of their offsets n·p. It is a thickness only up to twice the
  shared run, otherwise it is the length of a bar.
- **Two curves:** same centre: |r1 − r2|; apart: d − r1 − r2; one inside the other: |r1 − r2| − d,
  the thinnest place.
- **A side and a curve:** d(centre, line) − r, when the foot of the centre lies on the side.
- White wider than the logo's shorter side / φ² is not a gap that somebody drew.
- **Almost touching:** tangency or a shared centre is missed by more than 0.05 but less than
  0.02·r + 0.5 (r = the smaller radius).
- **A turn** (section 4): two corners whose sides are parallel at the same distance t. It needs R = r + t.
- **On the grid:** a size of section 1, or a radius that is such a size ± a wall that is one, with
  the same centre; on a square grid also n·u/2.

## 9. Optical spacing

`spacing.py` measures neighbours a and b on 160 lines through their shared zone of height H.

- On line y the edge of a ends at a(y), the edge of b starts at b(y). A = max a(y), B = min b(y).
- White that reaches into a letter, never counted deeper than D = 0.15·H:
  w_a = mean of min(D, A − a(y)), w_b = mean of min(D, b(y) − B); a line that misses the letter counts D.
- **Optical gap = (B − A) + w_a + w_b.** Two straight stems have w = 0, so optical = box gap.
- **Target** = median of the letter gaps (or `"gap"`); tolerance = the larger of 2 and 10%.
- **Move** = target − optical. The new box gap is a token when that stays within the tolerance,
  otherwise the nearest even number, and never under the floor 2·fib(H/26), about H/13 (`fib` = nearest
  Fibonacci number).
- **Symbol to name:** kept between φ and φ³ (1.618 to 4.236) times the letter gap.

## 10. Reading an image

- **Content:** a pixel belongs to the logo when its largest channel difference from the background is
  over 48. Grey values would hide pale yellow on white.
- **Overlap** (`measure_image.py --compare`): IoU = |A ∩ B| / |A ∪ B|. Mean distance between the
  outlines = (|A ∪ B| − |A ∩ B|) / length of the outline. Without a `reference` block, scale and place
  are searched in steps of 4 pixels, halved down to 0.25.
- **Edge directions** (`propose_grid.py`): the gradient direction, weighted by its strength, in 36 bins of
  5°. *Axis* = share within about 7° of level or upright, *slant* = the largest group of three other bins,
  *curved* = the rest. Mean stroke = 2 · area / perimeter.
- **Score of a family** = 2 per style word + 3 · max(0, share − s) / (1 − s), with s = 0.45 for curved
  (circles), 0.55 for axis (squares), 0.30 for slant (lines). When nothing is known the order is circles,
  lines, squares.
- **Weight** without a style word: the one with the smallest |ln(stroke/height of the chain ÷ the same
  in the image)|.

## 11. Motion

`animate_logo.py` computes 60 drawings per second and keeps the ones it needs. Every size below is a
share of the finished one: 0 = nothing, 1 = the logo.

**Easing**, x clamped to 0..1:

- `smooth` x²(3 − 2x): speed 0 at both ends. `smoother` x³(6x² − 15x + 10): acceleration 0 there too.
- `spring(t; f, ζ)` = 1 − e^(−ζωt)·(cos ω_d t + (ζω/ω_d)·sin ω_d t), ω = 2πf, ω_d = ω√(1 − ζ²). It
  starts at speed 0 and overshoots by e^(−πζ/√(1 − ζ²)): 11% at ζ = 0.58, 2% at ζ = 0.80.
- `leave` (1 − smoother(x))·(1 + 0.16·sin(π·smooth(x))): from 1 to 0 without a snap.
- Every move but `pour` and `bloom` blends what is left of its springs into exactly 1 during its last 0.40 s.

| Move | in (s) | out (s) | main size f / ζ | second size f / ζ |
|---|---|---|---|---|
| `drop` | 2.10 | 0.94 | length 1.55 / 0.58 | width 1.90 / 0.52 |
| `stretch` | 1.52 | 0.68 | length 1.55 / 0.58 | width 1.90 / 0.52 |
| `grow` | 1.52 | 0.68 | size 1.45 / 0.58 | hole 1.60 / 0.54, 0.26 s later |
| `open` | 1.52 | 0.68 | size 1.90 / 0.66 | height 1.45 / 0.54, 0.16 s later |
| `sweep` | 1.52 | 0.68 | length 1.25 / 0.80 | |
| `pour` | 1.20 | 0.84 | 1 − (1 − x)²(1 + 0.6x) | |
| `bloom` | 1.52 | 0.76 | dots 2.20 / 0.60 | then 0.84 s `smooth` |

(`selftest` compares this table with the code.)

**Shapes**

- **Scaling about a point:** p → A + k(p − A), radii × k. A circle that touches a line through A, or
  another circle at A, still touches it at every k. So A is the point of tangency; for a circle on the
  baseline beside another part it is the corner of its box where its two tangent lines meet.
- **Bar as a ball:** born with length = width W. It falls as s(t) = S(1 − (t/0.46)²), 20% longer and
  1/1.2 as wide at the end, and flattens in 0.12 s to 0.62 W by 1.32 W. While length/width goes from
  1 to 2.4, the corners turn from quarter ellipses (w/2, h/2) into the bar's own radii.
- **Radii that do not fit** (r/tan(θ/2) at both ends longer than the side): all radii × the smallest
  side/needed.
- **A bar gives way** when a circle grows against it: 5.5°·e^(−4.6t)·sin(3.1πt).
- **Arc:** way = lead + ((R + r)/2)·angle. The first piece, as long as the wall, is scaled up from the tip.
- **Pour, the middle line:** the shape is cut into cells (44 along its longer side); the shortest way inside the
  shape from the outer tip to each cell is Dijkstra's algorithm over 8 neighbours. The cells are
  sorted into 12 equal steps of that way, and the averages of the steps are the line. Brush radius b = the
  largest distance from the shape to the line. It counts as a ribbon when line ≥ 2.6·b and at most 2% of the
  cells would be uncovered too early. The line starts and ends 1.04·b outside the shape, so nothing pops in.
- **Bloom:** seeds are the convex corner circles with r ≥ 5% of the shape, and the largest circle that fits inside when it
  is 1.25 times larger than those. Each point belongs to its nearest seed; a seed widens to its
  farthest point. Those circles cover the shape, whatever it looks like.
- **Overlap colour:** a shape counts as A ∩ B when at least 94% of A ∩ B and itself coincide. It is drawn as B
  clipped by A in every frame.
- **Pairs:** b is a turned by 180° or mirrored about the middle of the logo, within 0.4% of its size.

**Order in time:** beat = 0.42 s up to 3 parts, 0.26 up to 6, 0.16 up to 11, else 0.10, and never more than
1.78/(n − 1). Leaving in reverse order, min(0.42, 0.84/(n − 1)) apart. After a `drop` the others wait
0.58 s more, until the ball has landed.

**Drawing it safely**

- **No arc of 180° in a moving path.** An SVG arc is stored as end points and radius; the centre is
  √(r² − (chord/2)²) from the middle of the chord. For a half circle that is 0, and a rounding error δ of r
  turns it into √(2rδ): r = 178 and δ = 0.1 give 6 units, and the circle wobbles. In pieces of at most 90° the
  error stays about as small as δ. `render_shape(..., fine=True)` writes them that way.
- **Keyframes** are thinned like Douglas–Peucker: a frame is dropped when the straight line between its
  neighbours is within 0.01% of the logo's size in every number. Where the kind of path changes, the old one is
  held for one frame, because two different paths cannot be blended.
- **Motion blur** in the MP4: the average of n moments over half a frame (a 180° shutter), n = 1 to
  12, one for every 2 pixels travelled. At rest n = 1 and the logo is sharp.

**Colours on dark:** contrast = (L₁ + 0.05)/(L₂ + 0.05), L = 0.2126 R + 0.7152 G + 0.0722 B in linear
light (WCAG). A colour changes when it is under 2 against the background and more than 15% of its outline borders
on it. With L < 0.02 it becomes #F8FAFC; others keep their hue and get lighter up to a contrast of 3. When two
colours that differed (≥ 2) would then look alike (< 1.5), all neutral colours are turned over instead.

## 12. Splitting the drawing into areas

`coloring_page.py` turns the construction into closed areas (the faces of a planar arrangement).

1. Scale so that the longer side of the logo is 1/φ of a square of 555 units: the tolerances below then
   suit every logo. Edge lines run to the border of the square; equal curves are kept once.
2. Compute the exact points where curves cross or touch. A pair that misses tangency by less than 0.4 is
   taken as tangent, otherwise two lines a hair apart would leave slivers.
3. Sample each curve through those points and cross the short pieces; points within 0.08 become one node.
4. Drop loose ends (nodes with one neighbour, repeatedly).
5. Walk the areas: arriving from u at v, continue with the neighbour just before u in the order of
   angles around v. Every direction of every piece is used once. The signed area Σ(xᵢyᵢ₊₁ − xᵢ₊₁yᵢ)/2 is positive
   for an area and negative for the outside of a separate group, which becomes a hole in the smallest area
   around it.
6. Runs of pieces from one circle or ellipse are written as one exact arc again, never as short lines.
7. **Reading a selection:** the chosen areas of one colour are merged by cancelling every piece that two of them share.

## 13. How to use them in a logo

1. Set the tokens (a, g, r, R, angle, grid unit).
2. Write every side as a line (point + direction) and every curve as a circle.
3. A polygon corner = `intersect_lines` of two sides; a gap = `offset_line` by g.
4. Side into curve = `tangents_from_point` or `common_tangents`; a small corner where a side
   meets an arc = `fillet_line_circle`.
5. Put the points in the spec (two decimals are enough) and the helper circles in
   `construction`; the `golden_logo.py` report proves thickness, gaps, radii, angles and
   tangencies.
