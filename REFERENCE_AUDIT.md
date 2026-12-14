# Reference audit — Neno Technology

Inspected live at `https://www.nenotechnology.com/` on 2026-11-20 with a headless
Chromium session at 1440×900, walking the full document and reading computed
styles, DOM structure and interaction state directly rather than relying on
screenshots alone.

## What the reference actually is

Worth stating first, because it changes the implementation strategy:

| Property | Finding |
|---|---|
| Framework | Next.js (Turbopack chunk names) |
| `<canvas>` elements | **0** |
| SVG elements | **208** |
| GSAP / ScrollTrigger | **not loaded** |
| Three.js | **not loaded** |
| Smooth-scroll library | not detected |
| `position: sticky` elements | 2 |
| Page height | 16,097 px at 1440 wide |

So the benchmark's sophistication comes from **React state + CSS transitions +
inline SVG**, not from a WebGL or animation-library stack. That matters: the
"interaction quality" to reproduce is precise state machines, hand-authored SVG
geometry, and typographic discipline — not heavy rendering.

## Component-by-component findings

### 1. Hero — agentic workflow mesh (`Hero-module`, `WorkflowMesh-module`)

A two-column hero: 575 px copy column, 648 px visual column.

The visual is a **simulated application window**, not a decorative graphic:

```
window           648 × 448, rounded, border, subtle inner shadow
├── bar          646 × 59   three traffic-light dots (10 px), title with icon,
│                           status pill ("Online" + 6 px dot)
├── mesh         602 × 285
│   ├── svg.wiresWide  two SVGs: one wide, one tall — the tall one is 0×0 at
│   │                  desktop and swaps in at narrow widths
│   ├── path.wire      6 bezier paths, no fill, 1 px stroke
│   ├── path.particle  6 duplicates of the same paths, animated
│   └── div.node × 5   absolutely positioned at measured offsets:
│                       Input (0, 114) · Agent A (221, 27) · Supervisor (221, 114)
│                       Agent B (221, 201) · Deployed (443, 114)
└── console       typed log line, blinking caret, three chips
```

Node anatomy: 26 px icon tile, 15 px uppercase kicker, 14 px title, 12 px detail.
Width 158 px, height 57 px. Each node carries a status modifier class that changes
border colour — idle `rgba(243,241,236,.12)`, active `rgba(232,224,207,.19)`,
supervisor `rgba(217,199,167,.32)`, completed `rgba(217,200,168,.73)`.

Wires are cubic beziers from a shared origin:

```
M200 180 C240 180 240 70  280 70     (to top node)
M200 180 L280 180                     (straight centre)
M200 180 C240 180 240 290 280 290     (to bottom node)
```

Particles reuse the identical `d` attribute and animate with `@keyframes travel`,
duration **2.8 s**. This is the key trick: the particle is a *dashed copy of the
wire path* whose `stroke-dashoffset` animates, so it travels exactly along the
wire with no JS.

Console: a prompt glyph `›`, a single line that types out
(`[agent-b] evals and guardrail checks passed`), and three status chips
(`Evals passing`, `Guardrails on`, `Human review required`). A small `label`
reads **"Illustrative"** — the site explicitly marks the simulation as such.

**Interaction:** none by the visitor. It is an ambient loop. There is no pause,
replay, or scenario selection.

### 2. Services showcase (`#services`)

Header: eyebrow "What we build", `h2`, lead paragraph, "All services" button.

Two-column `zone showcase`:

- **Left** `<ol class="list">` — six `<li class="item">`, active item gets
  `itemActive`. Each: `01` number, 50 px name, 46 px arrow. Active row is
  115 px tall; the description `<p class="itemLine">` is collapsed to 0 height
  on inactive rows and expands on the active one.
- **Right** `<div class="rail">` → `<a class="stage">` — 556 × 647, containing:
  `stageTop` (badge + `02 / 06` count), `scene` (490 × 294 layered illustration),
  `stageLine` (description), `stageFoot` (duration + CTA), and `segments` —
  six 2 px bars, `segmentOn` for visited.

**Interaction:** clicking a list row switches the rail. The expanding
description on the active row and the six progress segments are the notable
details — the rail is a *slide*, and the segments show position in a sequence.

### 3. Delivery methodology (`#process`)

"From first call to production AI, in three deliberate phases." Three phases,
each with its own visual. Static reveal on scroll.

### 4. Products (`#products`) — 2,269 px tall

Five `<article>` blocks, 24 SVGs, **zero images**, zero `<button>`, zero tabs.
Each product is a long-form panel: name, description, an SVG interface mock,
a numbered "how it works" list, and stat chips (e.g. Voice: `<200ms` latency,
`12+` languages).

The interface mocks are **authored SVG/DOM**, e.g. a WhatsApp-style thread with
three chat bubbles (Caller / Agent / Caller), a voice latency readout, and a
four-step numbered flow.

**Interaction:** none. The demos are *illustrations of interface*, not live
widgets. The conversation text is static markup.

### 5. Solutions (`#projects`) and industries (`#industries`)

Card grids with industry labels, descriptions and a metrics strip. Industries
use selectable chips with a large panel.

### 6. Technology ecosystem

"Built on the tools your team already trusts" — grouped logo clusters in a
compact section, 1,066 px.

### 7. Remaining sections

Standards ("Senior engineers, production standards, no surprises"), founder,
FAQ, insights, closing CTA. All conventional scroll-revealed blocks.

## Motion inventory

| Technique | Where | Notes |
|---|---|---|
| `@keyframes travel` on `stroke-dashoffset` | mesh particles | 2.8 s, path-relative |
| Typing simulation | console | JS interval, single line |
| Height transition on active row | services list | 0 → auto |
| Segment fill | services rail | CSS width/opacity |
| Scroll reveal | most sections | opacity + translateY |
| Hover states | cards, buttons | border + background |

There are no scroll-driven scrubs, no horizontal scroll-jacking, and no
canvas work anywhere on the page.

## Feature mapping to Humisense

| Reference component | Humisense target | Implementation approach |
|---|---|---|
| Hero mesh + console | Hero agentic workflow mesh | Author the same 5-node bezier topology in SVG, but drive it from a real state machine with 6 states, a coordinated console, and pause/replay — a superset of the reference |
| Services list + rail | Services showcase (6 services) | Same left-list / right-rail split, reusing Humisense's 6 core services and existing tokens |
| Process phases | Delivery methodology (4 phases) | Selectable stages with deliverables; reference is static, so this is an upgrade |
| Product panels | 5 product demos | Reference mocks are static markup. Build genuinely interactive widgets instead — voice transcript, chat, node builder, analytics, research — the main place to exceed the benchmark |
| Solutions cards | Solution blueprints | 6 blueprints with architecture + approval points |
| Industry chips | Industry explorer | 6 industries, selectable |
| Logo clusters | Technology ecosystem | Category filter + marquee, grouped by stack layer |
| Standards | Engineering standards | 8 practice cards |
| — | Agent ecosystem | Not in reference; Humisense already has agents, so add collaboration diagram |

## Deliberate divergences from the reference

1. **The reference mesh does not actually animate its nodes.** Node borders
   shift but there is no per-node state machine and no log coordination. The
   brief asks for idle → queued → processing → completed → review → failed, so
   the Humisense version implements a real sequencer.
2. **Reference product demos are static.** The brief explicitly requires working
   simulations, so these are built as interactive widgets with real state.
3. **No animation library.** The reference proves it is unnecessary; adding GSAP
   would be a new dependency with no matching gain. A single shared rAF ticker
   plus CSS transitions covers every pattern found.
4. **Reference marks its simulation "Illustrative".** Humisense will do the same,
   and go further with an explicit "no live customer data" note.
