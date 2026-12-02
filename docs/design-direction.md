# Design direction

Applies to the whole site (the live pages now, Phase 6 later). Written 2026-12-02 from the
builder's brief, after loading these skills: impeccable, taste-skill (design-taste-frontend),
hallmark, ui-ux-pro-max, frontend-design, emil-design-eng, make-interfaces-feel-better,
motion-patterns and dataviz.

## Brief (from the builder)

Dark theme. A fresh palette with several distinct colours and none of the cyan, blue and purple
gradient look: no neon on black, no glassmorphism. A point of view, contrast checked to WCAG AA,
safe for colour-blind readers. It must not look generated: real typographic hierarchy, real data
on screen, intentional spacing, no stock hero, no emoji icons, no lorem. It must run well on a
phone: 375 x 812, 44 px targets, nothing hover-only, touch scrolling that works, 3D that falls
back to a cheap tier (2 MB cap for phone frames, PLAN m11), reduced motion respected, no sideways
scroll. Realistic 3D, fluid animation and creative scrolling still stand (PLAN 13.2 patterns).

## Subject and world

The site shows which public status pages report trouble, and tests which outages follow which.
The world is **field geology and seismology**: strata, a fault that has slipped, a station log.
That gives a ground (basalt), a material (layered rock in muted earth tones), a signature (a
fault line that slips once on load) and a voice (plain, measured, a survey notebook, no claims
beyond the data). It is not a SaaS dashboard and not a network-map cliché.

Mode: the home page is Operate with one Persuade moment (the first screen); Methods is Read.

## Palette

| Role | Value | Use |
|---|---|---|
| Ground | `#1D211C` | page; basalt with a green cast |
| Raised, higher, rule | `#262B24`, `#2F352C`, `#3B4237` | panels, hover, borders |
| Ink | `#EDE6D8` | text (about 13:1 on ground) |
| Ink, quiet | `#B9B4A4`, `#9A9686` | secondary text, meta (both at least 4.5:1) |
| Severity: minor | `#FAB219` | status palette, reserved |
| Severity: major | `#EC835A` | status palette, reserved |
| Severity: critical | `#D03B3B` | status palette, reserved |
| Identity (service tiles) | `#D55181`, `#199E70`, `#C98500`, `#0CA30C` | one stable hue per service, by name |

Strata tones (decoration only, below 1.4:1 against the ground so they never carry text) run from
`#232821` to `#343B2E` with one ochre seam.

Checks run with the dataviz validator (`validate_palette.js --mode dark --surface "#1D211C"`):
the five-hue candidate `#D95926 #199E70 #C98500 #D55181 #0CA30C` passes lightness band, chroma
floor, colour-blind separation (worst adjacent 8.4, protan), normal-vision floor (19.3) and 3:1
contrast. The site uses four of those hues for identity and takes severity from the reserved status
set, so a status colour never doubles as a series. Where an identity hue sits near a status hue
(ochre and minor), meaning never rests on colour: severity is a shape plus a word (ring, triangle,
filled diamond; "Minor", "Major", "Critical"), and identity is always beside the service name.
Severity text is always the ink colour; only the shape and the left rule carry the hue, so text
contrast never depends on the red.

Avoided on purpose: cyan, blue and violet as accents, gradients between them, glass panels, neon
glow, a warm-cream page with a terracotta accent, acid green on black, eyebrow labels in tracked
capitals, middle-dot meta strings, a numbered 01/02/03 trio.

## Type

- **Bricolage Grotesque** for the headline, labels and interface (variable weight and optical
  size; it has a slightly odd, hand-cut character that suits a field notebook).
- **Source Serif 4** for long reading (Methods) at 18 px, 62 characters wide, line height 1.65.
- Scale (fluid, one ratio): 14, 16, 18, 22, 30, 44, up to 88 px for the home headline. Headings
  use one weight and one colour. Labels are the body face, sentence case, a step smaller, not
  tracked. Numbers use tabular figures.

## Layout and motion

- One column up to 720 px, then a 12-column grid with a 1120 px cap and equal side gutters. The
  open-incident list is cards on a phone and a ruled table-like grid from 760 px.
- First screen: the question as the headline (seven words), one sentence, and the live readout:
  the number of open incidents, split by severity, and how long ago the collector last ran. All of
  it comes from the live API; nothing is invented.
- Under it, the ledger of open incidents (service, title, severity, how long it has been open).
- One entrance moment: the strata appear and the right-hand block slips down once (transform
  only, 700 ms, ease-out); the headline block rises in a short stagger (no more than 60 ms apart).
  Nothing else moves unprompted. Press states scale to 0.97. Hover effects sit behind
  `(hover: hover)`. `prefers-reduced-motion` removes all movement and keeps fades under 150 ms.
- 3D and scroll scenes (PLAN 13.2 patterns A to D) are built later in `/lab` on the same tokens:
  the cheap tier (CSS only, this page) is the default on phones; WebGL is opt-in by frame-time
  tier and capped at 2 MB for a phone frame.

## Quality floor (checked, not promised)

Contrast at least 4.5:1 for text and 3:1 for shapes; 44 px targets; focus ring on every control;
no horizontal scroll at 320 px; text at least 14 px (body 16); Lighthouse mobile run and the
numbers recorded in `docs/results/lighthouse-home.report.json`.

Result on 2026-12-02 for the restyled home page against the live API (static export, phone
emulation, Lighthouse mobile): performance 100, accessibility 100, best practices 100, SEO 100;
LCP 0.8 s, total blocking time 20 ms, layout shift under 0.02. Checked at 375 x 812, 768 x 1024
and 1280 x 800: no horizontal scroll, text at least 15 px, no tappable control under 44 px
outside running text. Reports: `docs/results/lighthouse-home.report.html` and `.json`.
Not yet done: the `/lab` scroll and 3D scenes (step 2.10, H6) and the Phase 6 pages.
