# S-Ribbon — AI Reference Example (Image → Golden Grid)

End-to-end example showing how to turn a blurry raster logo into an exact golden-grid SVG,
construction sheet, and interactive coloring page using this skill's scripts.

## Input

![Blurry 219x235 raster input](input.png)

A blurry `219×235` PNG of a two-part folded-ribbon **S** mark (`#387EA2` body, `#2C669B` fold shadow).

## Prompt

```text
/golden-grid-logo fix and redraw this logo on a golden grid
```

## AI Reference Breakdown

Follow this workflow when using this example as a reference:

1. **Read the idea from the image (not the raw pixel sizes):**
   - Two identical folded-ribbon halves with exact `C₂` (`180°`) rotational symmetry.
   - Each half has a straight diagonal band, a large rounded outer turn, a concentric inner concave
     bend into a short vertical spine, a rounded outer peak, small rounded tips, and a diagonal
     fold-shadow crease running parallel to the main band from the inner-bend tangent point to the
     return edge.
   - Dominant colours sampled from the image core: `#387EA2` (ribbon body) and `#2C669B` (fold shadow).

2. **Set the doubled-Fibonacci even grid (`SKILL.md`):**
   - Tokens used: `26` (`2×13`), `68` (`2×34`), `110` (`2×55`), `178` (`2×89`).
   - Ribbon width `W = 178` (`110 × φ`).
   - Outer turn radius `R_out = 110` and inner concave bend radius `R_in = 110`.
   - Outer peak radius `r_peak = 68` (`110 / φ`).
   - End-tip and inner-tip radii `r_tip = 26` (`110 / φ³`).
   - Central vertical bridge gap `Gv = 110` (diameter of the `r = 55` construction circle at `(0, 0)`),
     so each inner bend circle `R_in = 110` is tangent to the opposite half's vertical spine (`x = ±55`).
   - Straight vertical spine run between the inner-bend tangent and the inner-tip tangent: `26`.
   - Diagonal corridor perpendicular gap `Gd = 110 / cos θ` = `129.31`: it follows from `Gv` and `θ`,
     so it is the one gap that is not a token.
   - Main diagonal angle `θ = arctan(1 / φ) = 31.72°` (`110 : 178`).
   - Outer end-cap angle `β = arctan(1 / φ²) = 20.91°` (kept to match the reference silhouette;
     this triggers the intentional warning about having two slanted angles).
   - Balanced arm lengths: `V_left` is placed along the inner diagonal so
     `|V_in → V_left| = |V_right → V_tip|`.
   - Fold shadow uses `"overlay"` clipped to each ribbon path, cutting from the inner-bend diagonal
     tangent straight down-right at `+θ` to the return edge.

3. **Save the JSON spec** at [`../../assets/example-s-ribbon.json`](../../assets/example-s-ribbon.json)
   and run the skill scripts from the repository root:

   ```bash
   python3 scripts/golden_logo.py assets/example-s-ribbon.json --out examples/s-ribbon/
   python3 scripts/coloring_page.py assets/example-s-ribbon.json --out examples/s-ribbon/
   python3 examples/s-ribbon/render_spec_sheet.py
   ```

4. **Check the report:**
   - Box: `466.9 × 572.1`, ratio `1 : 1.225` (no named ratio is close: `3 : 4` is `8.1%` away).
   - Corner radii: `26 (2×13)`, `68 (2×34)`, `110 (2×55)`.
   - Ribbon thickness: `178 (2×89)`.
   - Edge angles: `20.91° (arctan(1/phi^2))`, `31.72° (arctan(1/phi))`, `90° (vertical)`.
   - Construction circle: `r = 55` (Fibonacci — diameter `110`, bridging both vertical spines).
   - Silhouette fit: `python3 scripts/measure_image.py examples/s-ribbon/input.png --compare
     assets/example-s-ribbon.json` prints **IoU 94.8%** (edge taken halfway between paper and ink).
   - Two expected warnings, both intentional: `more than one slanted angle: 20.91°, 31.72°` (keeps
     the flatter outer end-cap cut of the input logo) and `more than two corner radii: 26, 68, 110`
     (the outer peak is one golden step tighter than the bends).

## Outputs

- [`before-after.png`](before-after.png) — Input → final logo → construction sheet side by side
- [`logo.svg`](logo.svg) / [`logo.png`](logo.png) — Final vector mark (exact arcs, zero wobble)
- [`logo-preview.svg`](logo-preview.svg) / [`icon.svg`](icon.svg) — Square preview and icon exports
- [`construction.svg`](construction.svg) / [`construction.png`](construction.png) — Construction sheet from `golden_logo.py`
- [`spec-sheet.svg`](spec-sheet.svg) / [`spec-sheet.png`](spec-sheet.png) — HD (`2960×1840`) architectural Geometric Logo Spec sheet with measurements, circle scale, and light/flat/dark variants
- [`render_spec_sheet.py`](render_spec_sheet.py) — Rebuilds `spec-sheet.svg` directly from `assets/example-s-ribbon.json`
- [`coloring.html`](coloring.html) — Interactive coloring page (`141` large areas / `364` fine areas)
