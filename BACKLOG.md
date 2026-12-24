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

## Animate the finished logo (idea, not started)

After building a logo, the agent also animates it, from the same spec, so nobody has to ask for
it separately.

- Outputs: `logo-animated.svg` (plays once and rests on the finished logo), `logo-loop.svg`
  (repeats without a jump), a dark-background version of both, and an MP4 when a browser and
  ffmpeg are available.
- The motion comes from the logo's own construction (its circles, bars, centres and grid tokens),
  not from a generic fade or spin. The last frame is exactly the logo in `logo.svg`.
- The SVGs are self-contained (no script) and show the still logo for `prefers-reduced-motion`.
- The agent looks at rendered frames before delivering.

What is needed:
- `scripts/animate_logo.py`: spec (and a motion choice) to the animated files.
- `references/animation.md`: how to choose the motion for a shape, timing, and what to check.
- A step in SKILL.md, after the coloring page.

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
