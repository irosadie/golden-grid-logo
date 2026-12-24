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
7. Snapping a measured logo
8. How to use them in a logo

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

## 8. How to use them in a logo

1. Set the tokens (a, g, r, R, angle, grid unit).
2. Write every side as a line (point + direction) and every curve as a circle.
3. A polygon corner = `intersect_lines` of two sides; a gap = `offset_line` by g.
4. Side into curve = `tangents_from_point` or `common_tangents`; a small corner where a side
   meets an arc = `fillet_line_circle`.
5. Put the points in the spec (two decimals are enough) and the helper circles in
   `construction`; the `golden_logo.py` report proves thickness, gaps, radii, angles and
   tangencies.
