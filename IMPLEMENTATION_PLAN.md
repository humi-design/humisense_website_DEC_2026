# Implementation plan

## Strategy

Neno is Next.js with no canvas, no GSAP and no Three.js (see `REFERENCE_AUDIT.md`).
Its quality comes from hand-authored SVG, precise state machines and typographic
discipline. So the approach here is **not** "add animation libraries". It is:

- one shared rAF ticker, no new dependencies
- hand-authored SVG topology for the mesh
- real state machines driving every interactive widget
- CSS transitions for everything that can be a transition
- every colour read from existing `--env-*` / global tokens

## Files

```
static/js/xp/
  core.js        ticker, IO gating, reduced motion, tiny DOM helpers
  mesh.js        hero workflow mesh + supervisor console (6 states)
  showcase.js    services rail + delivery methodology
  products.js    5 product demos (voice, chat, studio, analytics, research)
  solutions.js   blueprints, agent ecosystem, industry explorer
  tech.js        technology ecosystem filter + marquee
  standards.js   engineering standards + quick assessment

static/css/xp.css   all new component styles, token-driven only

templates/components/
  xp_hero_mesh.html
  xp_services.html
  xp_delivery.html
  xp_products.html
  xp_blueprints.html
  xp_agents.html
  xp_industries.html
  xp_tech.html
  xp_standards.html
  xp_assessment.html
```

Loaded in `base.html` alongside existing assets. Homepage includes each
component at its logical position.

## Core engine contract (`core.js`)

Exposes `window.XP` with:

- `XP.reduced` — live `prefers-reduced-motion` match
- `XP.onTick(fn)` — registers a frame callback, returns unsubscribe
- `XP.observe(el, {onEnter, onExit})` — IntersectionObserver gate
- `XP.loop(fn, opts)` — only runs `fn` while element is visible; auto-pauses on
  tab hide; auto-stops when the element leaves the viewport
- `XP.onVisible(el, cb)` — one-shot
- `XP.mount(name, initFn)` — runs init once, guarded

Rules enforced by the engine:
1. Nothing ticks unless its element is intersecting.
2. Nothing ticks when `document.hidden`.
3. When `XP.reduced`, `loop()` runs exactly one frame and stops; widgets are
   initialised into their final state.
4. One rAF for the whole page, subscribers added/removed.

## Component specs

### Hero mesh (`xp_hero_mesh.html`, `mesh.js`)

Five nodes on the reference's measured topology, authored in SVG viewBox
`0 0 602 285`:

```
Input(0,114) → AgentA(221,27) / Supervisor(221,114) / AgentB(221,201) → Output(443,114)
```

Wires: 6 cubic beziers (two into each middle node from Input, two out to Output).
Packets: `<path>` copies with `stroke-dasharray` animated by JS `stroke-dashoffset`
so travel is exact and cancellable.

State machine — six states, each with node class + console lines:

| State | Node emphasis | Console |
|---|---|---|
| `idle` | none | `Workflow initialised` |
| `queued` | input | `Business request received`, `Decomposing task` |
| `processing` | orchestrator, A, B | `Retrieving information`, `Checking tool permissions`, `Processing structured data` |
| `validating` | supervisor | `Evaluating output` |
| `completed` | output | `Workflow completed` |
| `review` | supervisor (amber) | `Human review required` |

Sequence loops: idle → queued → processing → validating → completed → pause →
(idle). A `review` state is shown on the second pass to demonstrate the branch.

Console: `[timestamp] [CATEGORY] message`, category colour-coded, scrollable,
autoscroll, max 40 lines. Controls: pause / resume, replay, and a status pill.

Accessibility: `aria-live="polite"` on the status only (not the log, to avoid
screen-reader spam); controls are real buttons; SVG is `aria-hidden` with a text
summary in `.visually-hidden`.

Mobile: below 760 px the SVG is replaced by a vertical list of the same five
nodes with a connector rail and the same state classes, so the narrative survives.

### Services (`xp_services.html`)

Left: six rows, `01`–`06`, active row expands its line (height transition).
Right: rail with badge, `0n / 06`, scene (per-service SVG motif), description,
capability chips, integration chips, CTA, and six progress segments.
Keyboard: rows are `<button>`s inside a listbox pattern with arrow-key support.

### Delivery (`xp_delivery.html`)

Four stages. Selecting one updates: stage number, title, description,
deliverables list (animated stagger), and a phase diagram. Deliverables are real
engineering artefacts, no invented durations.

### Products (`xp_products.html`)

Five independent widgets, each with its own JS controller:

1. **Voice** — scenario select, start/pause/replay, waveform (canvas-free, CSS
   bars driven by JS), transcript lines appearing in sequence, intent chip,
   CRM update toast.
2. **Sentinel Chat** — sidebar of conversations, message input (works locally),
   retrieval indicator, scripted responses per keyword, context panel.
3. **Agent Studio** — 7 node types, click to select and edit properties, run
   button walks execution states with logs.
4. **Analytics** — KPI tiles, SVG trend chart, data table, NL query input with
   scripted analytical answers, anomaly marker.
5. **Research** — question input, staged search progress, paper cards, summary,
   citation graph (SVG), hypothesis list.

All five carry a visible "Illustrative simulation — sample data" label.

### Blueprints / agents / industries / tech

- Blueprints: 6, selectable, each with problem, inputs, AI components,
  integrations, human approval points, measurement framework.
- Agents: 6 selectable + a collaboration flow diagram showing a 5-step
  cross-agent handoff ending in human approval.
- Industries: 6, selectable, challenge → application → workflow → systems → outcome.
- Tech: category filter chips + marquee rows; only technologies already implied
  by the stack (Python, Flask, FastAPI, JS, PostgreSQL, pgvector, Docker, etc.).

### Standards + assessment

- Standards: 8 practice cards (production readiness, data security, evaluation,
  human oversight, documentation, integration, maintenance, optimisation). No
  certification claims.
- Assessment: multi-select challenges → live recommendation mapping to real
  service pages, then a CTA that links to the existing contact form. No new
  backend; no change to `/api/contact`.

## Placement in `home.html`

```
hero (mesh replaces sculpture visual)
services grid (keep)  →  NEW services showcase
products (keep)       →  NEW product demos
process (keep)        →  NEW delivery methodology
intelligence (keep)
academy (keep) / research (keep)
demonstrations (keep) →  NEW blueprints
ecosystem             →  NEW agents
                      →  NEW industries
                      →  NEW tech ecosystem
                      →  NEW standards
                      →  NEW assessment
about (keep) / contact-cta (keep)
```

Existing sections stay; new ones are added around them. Nothing is deleted.

## Testing

Per component: desktop 1440, tablet 834, mobile 390 and 360. Checks:
console errors, horizontal overflow, interaction correctness, reduced-motion
final state, keyboard reachability, contrast. Screenshots reviewed for each
major section before and after.
