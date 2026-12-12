# Golden Grid Logo

A Claude skill that builds logos from a golden ratio grid. Circles, square grids, guide lines
and ellipses are computed from one set of tokens, so every size follows the same proportions.

Every run delivers three files from the same spec:

- `logo.svg`: the logo as exact vector paths (arcs, not sampled curves).
- `construction.svg`: a construction sheet with every circle, line and measurement the logo was built from.
- `coloring.html`: an interactive coloring page, the logo split into closed areas.

## Keywords

golden ratio logo · golden grid · logo grid · geometric logo construction · Fibonacci logo ·
circle grid logo · SVG logo generator · logo from image · optical spacing · Claude skill

## How it works

1. **Set the grid.** Sizes are even and come from the Fibonacci series doubled
   (10, 16, 26, 42, 68, 110, 178), each step × φ.
2. **Draw from the grid.** Shapes are polygons with rounded corners, circles, ellipses and
   exact ring segments. Tangents and intersections come from formulas in `scripts/geom.py`.
3. **Check the result.** The report warns about sizes off the grid, uneven spacing, and extra angles.

## Files

| File | Purpose |
|---|---|
| `SKILL.md` | Instructions Claude follows |
| `scripts/geom.py` | Formulas: intersections, tangents, corner circles, ellipses, Fibonacci tokens |
| `scripts/golden_logo.py` | Spec → logo, construction sheet, report |
| `scripts/spacing.py` | Optical spacing between letters and symbols |
| `scripts/coloring_page.py` | Spec → coloring page |
| `scripts/measure_image.py` | Reference image → box, ratio, colours, measuring grid |
| `references/` | Grid choices and the math behind each function |
| `assets/` | Example specs |

## Test

```bash
python3 scripts/geom.py selftest
```

## Status

See [BACKLOG.md](BACKLOG.md) for planned work, including grids built from a brief or from an image.
