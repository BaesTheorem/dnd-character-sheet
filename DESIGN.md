# Design rules

The rules for any new screen in the sheet. The Universal Character Sheet theme (`ucs`) is the default and the reference. Classic is a separate, pixel-faithful rebuild of the official PDF and does not follow these rules.

## Type

- The system font stack only: `-apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif`. No bundled or web fonts.
- Numbers that change in play use `font-variant-numeric: tabular-nums`.
- Section headings: 11px, weight 800, uppercase, letter-spacing .13em, in `--ucs-gold` (`#a07d22` light, `#c6a458` dark).
- On phones, every input is at least 16px, so iOS does not zoom when it gets focus.

## Palette

Five named tokens, light and dark. Each one is a CSS variable already in `index.html`.

| Token | Light | Dark | Use |
|---|---|---|---|
| `--card` | `#ffffff` | `#16181c` | Surfaces: cards, bars, menus |
| `--ink` | `#1d1f23` | `#e4e5e8` | Body text and labels you read |
| `--muted` | `#6a6f78` | `#8a8f98` | Sublabels, hints, inactive tabs |
| `--accent` | `#8a6d22` | `#e2c477` | Gold. Computed values, active states, links, filled pips |
| `--ucs-hp` | `#9e2b25` | `#d4534a` | Hit points only |

The neutrals behind them (`--bg`, `--field`, `--line`) and the heading gold (`--ucs-gold`, also `--line2` for gold rules) are in the same blocks. On a dark accent fill, ink is near-black (`#141414`), because white on the light gold fails contrast. Every tinted state class needs a `body.dark` twin.

## Space and shape

- Spacing on an 8px scale: 8, 16, 24, 32, with 4 as the half step inside dense controls.
- One border radius: 0. Square corners everywhere (the flat/sharp block enforces it).
- No gradients and no shadows. Hairline borders (`1px var(--line)`) and tonal surfaces separate layers. The one exception is the shadow under the 3D dice, which is part of the dice scene, not the interface.
- Icons are inline SVG with `currentColor`, stroke width 1.4 to 1.6. No emoji as icons. The six icons of the phone frame (five of the tab bar, and Search) are paths from Material Symbols, Outlined, weight 300 (Google LLC, Apache License 2.0). They are drawn with a fill of `currentColor`.
- On phones, every tap target is at least 44 × 44 px, including pips and small buttons (pad the hit area if the mark is smaller). The play frame has three stated exceptions, where the neighbors leave no room: a skill row (34 px high), a resource box (a pad of 32 × 44 px) and a badge (a pad 34 px high). `tests/test_phone.py` holds these floors and measures each target.

## Phone layout

The phone view is a play surface: the numbers a player gets asked for at the table are on screen or one tap away, on every tab. The spec, the evidence behind it and the player test that judges it are in [`plans/phone-play-layout.md`](plans/phone-play-layout.md). Release 2 shipped in 2.201.0 as the play frame: a top row, a stats bar and a badge strip that stay on screen, a tab bar at the bottom, and a Play page in turn order. Its mockup is [`plans/mockups/phone-core-r2.html`](plans/mockups/phone-core-r2.html), and the first draft is [`design/drafts/phone-play-r2-v1.html`](design/drafts/phone-play-r2-v1.html).

The frame follows every rule above and adds three.

- The ids and classes that the frame defines for its own elements start with `m-`, and it sets `mplay`, `mfull` and `msheet` on `body`. Its CSS is under `@media screen`, apart from one rule that hides those elements in other media, so a print never shows the frame.
- Hit points in dark mode use `#e0685f` (`--m-hp`), where the sheet has `#d4534a`. The Damage button puts near-black ink on that color: the contrast is 5.23:1 on `#e0685f` and 4.26:1 on `#d4534a`.
- A value that a tap rolls is a `button`, and its name for a screen reader holds the text on screen. The letter of an advantage or disadvantage mark is the one part that the name leaves out: the name gives the word.

## Landing page

The web address opens a download page in place of the sheet. Its layout is direction 2 (procedure) from the mockup in [`design/drafts/landing-gate-v1.html`](design/drafts/landing-gate-v1.html): the pitch and a picture of the sheet on the left, numbered steps on the right, one column on a phone. It follows every rule above and adds three.

- Its colors are its own variables (`--lp-*`, the UCS values, light and dark). The page paints from the first 60 KB of the file, before the main script has set a theme.
- Its layout switches on media queries (900px and 600px), not on `html.mobile`, for the same reason.
- Each screen has one filled button: 56px tall, `--accent` fill, white ink (near-black ink on the dark gold).

The picture of the sheet is two hosted files, `landing-shot-light.png` and `landing-shot-dark.png`. They are not baked into the sheet. `design/landing-shot.py` builds the sample character and captures them again after a visual change to the Core page.
