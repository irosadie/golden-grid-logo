# Backlog

## Two entry paths (idea, not started)

The skill needs two ways to start:

1. **Grid from scratch (AI-made).** From a brand name, a wanted shape, or keywords ("round",
   "bold", "modular"), the AI proposes 2 to 3 size chains built on different grids (Fibonacci
   circles, modular squares, lines and angles). The user picks one. All sizes are fixed first,
   then the shape is drawn on that grid.
2. **Grid from an existing logo.** The logo is measured (`measure_image.py`), each measured size
   is matched to the nearest grid token, and the difference is shown in percent. The logo is
   used as an idea; its sizes are not carried over. `trace` mode is only for an exact copy.

What is needed:
- `scripts/snap_logo.py`: size-to-grid matching and a table of differences.
- `references/from-prompt.md` and `references/from-logo.md`.
- Step 1 of SKILL.md split into the two paths above.
