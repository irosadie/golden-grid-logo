# Rule-first grid: from a brief or an image

The grid is chosen by the rules, then the shape is drawn on it. No size is measured from
anything. Use this for a new logo, and for a redraw where only the idea of the old logo has to
stay.

## Steps

1. **Turn the request into style words.** The script reads English words; translate the user's
   own words when they write in another language. Words that change the result:

   | Effect | Words |
   |---|---|
   | circles first | round, organic, soft, friendly, smooth, playful, elegant |
   | squares first | modular, square, pixel, tech, digital, icon, uniform |
   | lines first | sharp, angular, dynamic, fast, diagonal, sport, arrow |
   | stroke weight | light, thin, minimal / bold, heavy, strong |
   | gentler slant | wide, stable, calm |

2. **Propose the chains.** Each family keeps its own golden relation in every weight:

   | Family | Fixed | Light / regular / bold stroke |
   |---|---|---|
   | circles | R 110 = inner radius + stroke; cap : x-height = φ | 42 / 68 / 84 |
   | squares | unit u = 34; cap 13 u, x-height 8 u | 1 u / 2 u / 3 u |
   | lines | stroke : gap = φ, one golden angle | 42 / 68 / 84 |

   ```bash
   python3 scripts/propose_grid.py --brief "round, bold, modular" --out grid/
   python3 scripts/propose_grid.py --image old-logo.png --out grid/            # or both flags
   ```

   It writes `grid-options.svg` (three specimens side by side; `grid-options-preview.svg` is the
   same on a square canvas, for previews), `grid-<family>.json` (starter
   specs) and `grid-options.json`. An image only decides the order and, for each family, the
   weight whose stroke : height is closest; it gives no size. The image reading is a rough guess from edge directions, so look at the image yourself
   and add `--brief` words when the order is wrong.

3. **Let the user pick.** Show `grid-options.svg` and say in one line per option what it suits.
   The specimens are generic shapes that show the grid; they are not the logo. When the user
   cannot be asked, take the first one and say that you did.

4. **Draw the logo on the chosen chain.** Start from `grid-<family>.json`: replace the specimen
   shapes, keep the grid settings. Every size comes from the printed tokens or another doubled
   Fibonacci value. Compute positions with `geom.py`. Then render with `golden_logo.py` and
   follow the rest of the workflow in `SKILL.md`.

## With an image

Copy the shape, the parts and the proportions as closely as the grid allows: which part is
taller, what overlaps what, where the holes are. Do not copy numbers. When a part does not fit,
change the part, not the token, and say what changed.
