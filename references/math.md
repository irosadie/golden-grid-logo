# Construction formulas

The formulas behind `scripts/geom.py`. Coordinates are SVG style: y grows downward. A line is
written as a point `p` and a direction `d`; `u` = d/|d|; `perp(v)` = (−vy, vx); `×` = 2D cross
product (ax·by − ay·bx). `python3 scripts/geom.py selftest` checks every formula numerically.

## Contents

1. Golden numbers and Fibonacci
2. Lines
3. Circles
4. Corner circles (fillets)
5. Ellipses and ovals
6. Golden figures
7. How to use them in a logo

## 1. Golden numbers and Fibonacci

- φ = (1 + √5)/2 = 1.618034; 1/φ = φ − 1 = 0.618; 1/φ² = 1 − 1/φ = 0.382.
- Golden section of a length L: L/φ + L/φ² = L (`golden_cuts`). Example: 343 → 211.99 + 131.01.
- Ring series: r, r/φ, r/φ², … (`phi_series`).
- Fibonacci F(n+1)/F(n) → φ; 55/34 = 1.6176. A value outside the series may be a sum of two
  terms (47 = 13 + 34) (`grid_name`, `snap_fib`).
- Nearest named ratio of long/short (`nearest_ratio`).
- Golden angles: arctan(1/φ) = 31.72°, arctan(φ) = 58.28°, arctan(1/φ²) = 20.91°,
  360°/φ² = 137.51° (`angle_name` folds angles into 0..90° so that mirrors count as the same).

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
- Best circle through many points (Kasa): solve x² + y² + Dx + Ey + F = 0 by least squares;
  centre (−D/2, −E/2), r = √(cx² + cy² − F). The function also returns the largest leftover error
  (`fit_circle`).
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
- **Two circles:** the centre is r1 ± r from c1 and r2 ± r from c2, the intersection of two
  helper circles (`fillet_circles`).
- Concentric inner corner: same centre as the outer corner across from it, radius r + g.

## 5. Ellipses and ovals

- Point: c + R(rot)·(rx·cos t, ry·sin t) (`ellipse_point`); tangent direction:
  R(rot)·(−rx·sin t, ry·cos t) (`ellipse_tangent`).
- Parameter of a point q: rotate back to the ellipse axes, t = atan2(y/ry, x/rx)
  (`ellipse_param`).
- Line–ellipse: rotate and scale so the ellipse becomes the unit circle, cut, map back
  (`ellipse_line`).
- Golden ellipse of width w: rx = w/2, ry = rx/φ (`golden_ellipse`).
- Ring thickness of ellipses (rx, ry) and (rx − t, ry − t), measured as the shortest distance;
  the result is a min to max range, never one number (`ellipse_ring_thickness`).
- Four-centre oval for axes a ≥ b: A = (a, 0), B = (0, −b); E on AB at distance a − b from B;
  the perpendicular bisector of AE cuts the x axis at the centre of the small arc and the y axis
  at the centre of the large arc. Small radius = a − cx, large radius = b + |cy|. The arcs are
  tangent (`four_centre_oval`). Example 144 × 89: small r 67.17 at x ±76.83; large r 213.3 at
  y ±124.3.

## 6. Golden figures

- Golden rectangle: short side s, long side s·φ (`golden_rectangle`).
- Pentagon: points at c + r·(cos(rot + 72k), sin(rot + 72k)); diagonal : side = φ (`pentagon`).
- Golden triangle: apex 36°, leg = base·φ (`golden_triangle`).

## 7. How to use them in a logo

1. Set the tokens (a, g, r, R, angle, grid unit).
2. Write every side as a line (point + direction) and every curve as a circle.
3. A polygon corner = `intersect_lines` of two sides; a gap = `offset_line` by g.
4. Side into curve = `tangents_from_point` or `common_tangents`; a small corner where a side
   meets an arc = `fillet_line_circle`.
5. Put the points in the spec (two decimals are enough) and the helper circles in
   `construction`; the `golden_logo.py` report proves thickness, gaps, radii, angles and
   tangencies.
