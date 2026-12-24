# Backlog

## Done

- **Two ways to build a grid**: rule-first (`scripts/propose_grid.py`, `references/from-prompt.md`)
  and measure-first (`scripts/snap_logo.py`, `references/from-logo.md`), with step 1 of SKILL.md
  split into the two paths.
- **Audit of the logic and the maths** (December 2026). Rewritten: `snap_logo.py` (from rounding
  each point to one constrained least-squares solve that keeps tangency, concentric parts and
  symmetry), the circle fit (no inward bias on short arcs), the measuring code of
  `golden_logo.py` (hidden edges, curves against sides, near misses, arcs and ellipses checked like
  every size, logo without background). Corrected: the ellipse ring rule, golden angles, the
  weights and proportions of `propose_grid.py`, pale colours in `measure_image.py`. New:
  `measure_image.py --compare`, `geom.oval_from_radius`, and a test for chance in the snap report.
- **Animate the finished logo** (December 2026): `scripts/animate_logo.py`, `references/animation.md` and
  step 9 of SKILL.md. Each shape moves from its own construction; the film rests on `logo.svg`, checked
  pixel by pixel in a browser. SVG (once and loop), dark versions, MP4.
- **The snap report says that the grid-first rule is weaker** when the sizes come from an existing logo.

## Known limits (open)

- `propose_grid.py` reads English style words only, and its specimens are generic shapes, not the
  user's logo.
- Reading an image for the grid choice is a rough guess from edge directions.
- `snap_logo.py` works on a spec. Points and curves still have to be read from the image by hand;
  there is no automatic tracing.
- `snap_logo.py` takes places closer than 0.8% of its shorter side as one, so it flattens a small deliberate
  overshoot, and it does not solve arc ends or gaps next to an ellipse.
- Snapping an already snapped logo again can still move a part by a few units when its sizes exclude
  each other (7 of 180 random logos). Snap the measurement, not the result.
- Gaps between an ellipse and anything else are not measured by `golden_logo.py`.
- Stacked layouts (symbol above name) are not covered by `spacing.py`.
- Curves other than circle arcs and ellipses are not supported by the spec.
- `animate_logo.py` can take a long, thin shape with branches (a wide E) for a ribbon, and does not
  recognise shapes painted in the background colour. Set the move by hand, or use `holes`.
