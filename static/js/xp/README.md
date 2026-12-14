# Interactive experience layer

Everything in `static/js/xp/`, `static/css/xp.css` and `templates/components/xp_*.html`
belongs to this layer. It is additive: it sits on top of the existing design system
and does not modify it.

## Design rules

These components read the site's existing tokens (`--env-bg`, `--env-ink`,
`--env-accent`, `--env-line`, `--t-*`, `--ease-out`, `--dur-*`, `--r-*`) rather than
declaring their own palette. That is why the same markup renders correctly on
`env--cream`, `env--charcoal` and `env--deepblue` without per-section overrides.

Filled interactive states use mustard (`--mustard`) with `#16130a` ink, not
`--env-accent`. `--env-accent` resolves to dark blue on the light sections, which
fails contrast when paired with dark text. Mustard on `#16130a` is 9.79:1 on every
section.

## Shared engine — `core.js`

Loaded first, exposes `window.XP`:

| Helper | Purpose |
| --- | --- |
| `XP.mount(name, fn)` | Run `fn` only if `[data-xp="name"]` exists on the page |
| `XP.onTick(fn)` | Single shared `requestAnimationFrame` loop; returns an unsubscribe |
| `XP.onVisible(el, fn)` | `IntersectionObserver` that fires once, then disconnects |
| `XP.reduced()` | `prefers-reduced-motion` check |
| `XP.sequence(steps, ms)` | Cancellable timer chain for staged animations |
| `XP.type(el, text, ms)` | Cancellable typewriter effect |

The single rAF loop stops entirely while the tab is hidden, which is why a full
page scroll produces zero long tasks and no measurable memory growth.

## Modules

Each file is an IIFE that guards on `window.XP`, so a missing module degrades to
static markup rather than throwing.

- `mesh.js` — hero workflow sculpture, six-state cycle with a bounded console
- `showcase.js` — six services, each with its own scene
- `products.js` — five self-contained product simulations
- `solutions.js` — blueprints, agent ecosystem, industry explorer
- `tech.js` — technology filter and marquee
- `standards.js` — quick assessment (client-side only, posts nothing)

## Attribute conventions

Two namespaces, deliberately kept apart:

- `data-src-*` on a control carries the payload to render
- `data-xa-*`, `data-bp-*`, `data-ind-*`, `data-demo-*` are **targets** in the panel

They must never collide. An earlier version used the same name for both, and
`querySelector` matched the control instead of the panel, wiping the payload. New
components should keep payloads in `data-src-*` for this reason.

Panel roots are also namespaced (`data-xp-agents`, not `data-agents`) because the
pre-existing `intelligence_flow.html` component already claims `[data-agents]`.

## Reduced motion

Every module checks `XP.reduced()` and renders its **final** state immediately
instead of animating: the mesh settles at `completed` with a full log, transcripts
and research summaries are present on load, all collaboration steps are lit, and the
marquee animation is set to `none`. Nothing depends on an animation completing for
content to be visible.

## Adding a section

1. Add `templates/components/xp_<name>.html` with `data-xp="<name>"` on the root.
2. Add a module file that calls `XP.mount('<name>', ...)`.
3. Add the `<script defer>` tag in `templates/base.html`.
4. Verify: no console errors, no horizontal overflow at 1440/1024/834/760/390,
   contrast at or above 4.5:1 in both themes, and a sane reduced-motion state.
