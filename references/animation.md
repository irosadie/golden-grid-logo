# Animating the finished logo

`scripts/animate_logo.py` moves the logo with the numbers that drew it. Every part is born from a
circle, bar or centre of its own construction, and each frame is a drawing of the same spec with
other sizes. It is not a fade or a spin laid over a picture. The film rests on `logo.svg` itself.

```bash
python3 scripts/animate_logo.py spec.json --out out/            # everything
python3 scripts/animate_logo.py spec.json --out out/ --no-video # quick, while choosing
```

| File | What it is |
|---|---|
| `logo-animated.svg` | plays once, then rests on the logo: site header, splash |
| `logo-loop.svg` | repeats, empty at both ends so there is no jump: loader, presentation |
| `logo-animated-dark.svg`, `logo-loop-dark.svg` | the same on a dark background |
| `logo-loop.mp4`, `logo-loop-dark.mp4` | 1080 x 1080, 60 fps, with motion blur on fast parts, for social posts and video; white background when the logo has none |
| `motion-frames.png` | twelve frames of the play-once file and twelve of the dark loop, to check, not to deliver |

The SVGs need no script and no internet. With "reduce motion" switched on in the system they show the
still logo. The MP4s need Chrome, Edge or Chromium (or `CHROME=/path`) and ffmpeg; without them the
script says so and still writes the SVGs.

## The moves

The script picks one per shape and prints its choice.

| Move | Shape | What happens | From the construction |
|---|---|---|---|
| `drop` | first upright bar on the baseline, up to three elements | falls in as a ball, lands, springs up | ball = the bar's thickness |
| `stretch` | any bar (four sides, at least 1.42 times as long as wide) | grows out of its ball, away from the part it stands on | same |
| `grow` | circle, ring; any shape on request | grows from its seat; the hole opens a beat later | seat = tangent point, or the corner of the lines it touches, so it keeps touching |
| `open` | ellipse | opens like an eye | half-axes |
| `sweep` | arc, hook | is drawn along its own circle, stem first | centre and radii |
| `pour` | ribbon, S, Z, bent band | fills from its outer tip along its middle line | middle line of the shape |
| `bloom` | anything else | corner circles and the largest inner circle appear, then widen until they fill it | corner circles |

The formulas, times and thresholds are in `references/math.md`, section 11.

Worked out without asking:

- **An overlap colour** (a shape that is exactly where two parts cover each other) follows those two parts.
- **Mirrored or turned pairs** move at the same time and take the same way.
- **A bar gives way** a few degrees when a circle grows against it.
- **A name set in a font** (`"wordmark"`) rises letter by letter after the symbol.

Parts start one beat apart: 0.42 s for up to three, then 0.26, 0.16 and 0.10 s, the token chain in
hundredths. Everything has started within about 2.4 s.

## Choosing something else

Change the choice when the story of the logo asks for it, not for variety.

```json
"motion": {
  "parts": {"ring": "bloom"},
  "order": ["ring", "stem"],
  "guides": true,
  "hold": 1.6,
  "dark": {"background": "#0B1020", "fills": {"#1E3A8A": "#93B4FF"}}
}
```

- `parts`: a move per shape id. A move that does not fit is refused, with the ones that do.
- `order`: which part comes first. Good reasons: the letter's main stem first, then what hangs on it;
  the outer form before what lies inside it.
- `guides` (or `--guides`): the construction circles draw themselves first and fade at the end. For
  showing how the logo is built; leave it off for a loader or a splash.
- `hold`: how long the loop rests on the logo, in seconds.
- `dark`: background and colours by hand. On its own the script changes only a colour that borders on
  the background and has less than 2 : 1 contrast with it: near-black becomes near-white, other
  colours get lighter. When that would swallow a detail (a white eye in a black face), all neutral colours are
  turned over. Every change is printed: **tell the user**, because it changes a brand colour.

## Before delivering

1. **Open `motion-frames.png`.** Look for: a part that shows up in the wrong place, a stray piece away
   from the moving front, a seam between two parts, a part cut off by the edge of the picture, colours
   that disappear on dark.
2. Check that the order reads well: the eye should follow one thing at a time. Then play the MP4 once: twelve
   still frames do not show a jerk.
3. Say which move each part got, how long the film is, and what changed on dark.
4. Rebuild after every revision of the logo, together with the other files.

Known limits: a branching shape that is long and thin (a wide E) may be taken for a ribbon; set
`"bloom"` or `"grow"` if the result looks like a wipe. Shapes painted in the background colour to cut something
away move like any other part and can show for a moment; use `holes` instead.

Checks: `animate_logo.py selftest` (geometry and files), `selftest --browser` (also compares pictures
of the resting film with `logo.svg`, pixel by pixel; needs Chrome and Pillow).
