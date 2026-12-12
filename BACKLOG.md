# Backlog

## Two ways to build a grid (idea, not started)

Both paths build a new grid that follows the skill rules. They differ in where the sizes come from.

1. **Rule-first grid (from scratch).** The grid is chosen by the rules. The AI proposes 2 to 3
   size chains on different grids (Fibonacci circles, modular squares, lines and angles), and the
   user picks one. The shape is then built on that grid.
   - Input: a text brief (for example "round, bold, modular"), or an image, or both.
   - With an image, the shape, parts and proportions are copied as closely as the grid allows.
     No measured size is taken from the image; every size comes from the chosen chain.
   - Works with text only, without any image.
2. **Measure-first grid (from an existing logo).** The sizes are measured from the image
   (`measure_image.py`), each one is snapped to the nearest grid token, and the difference is
   shown in percent.
   - Input: an image only.
   - `trace` mode is only for an exact copy.

What is needed:
- Path 1: a chain chooser that takes a brief or an image and proposes 2 to 3 chains, and
  `references/from-prompt.md`.
- Path 2: `scripts/snap_logo.py` (size-to-grid matching and a table of differences), and
  `references/from-logo.md`.
- Step 1 of SKILL.md split into the two paths above.
