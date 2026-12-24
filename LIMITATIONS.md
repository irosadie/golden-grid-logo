# Known limits

What the skill cannot do yet.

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
