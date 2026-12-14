# Humisense audit — existing site and codebase

Inspected the running app at `http://127.0.0.1:5000` plus the source tree, on
2026-11-20. Section list below is read from `templates/home.html`, not from
memory.

## Architecture

| Layer | Reality |
|---|---|
| Backend | Flask, single `app.py`, **93 routes** |
| Templating | Jinja2, `templates/` + `templates/components/` |
| Content | `content/` Python modules (`home`, `services`, `industries`, `faqs`, `articles`, `pages`) |
| Data | SQLite via `models.py`, `database_schema.sql`; `data/` for JSON-ish stores |
| Forms | WTForms in `forms.py` — 9 form classes, CSRF via Flask-WTF |
| CSS | 7 files, token-driven (`humi.css` defines ~120 custom properties) |
| JS | 8 files, all vanilla; `humi.js` is the main behaviour layer |
| SEO | `seo.py` with per-page metadata + JSON-LD graph |

## Actual homepage section order

This is the real order, and it differs from the brief's list:

| # | Section | `id` | Env theme |
|---|---|---|---|
| 1 | Hero | — (`components/home_hero.html`) | — |
| 2 | What we do (eyebrow strip) | — | `paper` |
| 3 | Services grid (8 tiles) | `services` | `cream` textured |
| 4 | Products (6 cards) | `products` | `deepblue` |
| 5 | Process ("From possibility to reality") | `process` | `golden` |
| 6 | Intelligence flow (7 stages + agents) | `intelligence` | `deepblue` |
| 7 | Academy | `academy` | `paper` |
| 8 | Research | `research` | `charcoal` |
| 9 | Demonstrations + ecosystem + transformation | `demonstrations`, `ecosystem`, `transformation` | `cream` / `charcoal` / `paper` |
| 10 | About | — | `cream` |
| 11 | Contact CTA | `contact-cta` | `orange` textured |

Document height at 1440 px: **13,441 px**.

## Where the brief's assumptions do not match the code

Four items in the brief describe sections that **do not exist**. Flagging these
rather than inventing them:

| Brief says | Reality | Decision |
|---|---|---|
| "Quick Assessment" section with selectable challenges | No such section. There are contact forms (`/api/contact`) and a demo-request form, but no multi-select assessment widget. | Build it as a new, self-contained section that posts to the **existing** `/api/contact` endpoint. Existing submission logic untouched. |
| "Results That Matter" / "Success Stories" with metrics | `/case-studies` route exists (`case_studies_page.html`) but the homepage has no results/metrics section. | Present as solution blueprints with measurement *frameworks*, no invented figures. |
| "Testimonials" | `testimonials_data` is **empty (0 records)**. The component exists but renders nothing. | Leave empty. Do not fabricate testimonials. |
| "Autonomous AI Agents" as its own homepage section | Agents appear inside the Intelligence flow (stage list + agent row), not as a standalone section. | Build a proper standalone agent ecosystem section. |

## Existing functionality that must not break

- **93 routes** — 40 public, 53 admin. None may be removed.
- **Contact / newsletter / enroll / research / demo APIs** — all POST endpoints with CSRF and validation.
- **Admin panel** — login, leads, products, services, courses, research, testimonials, team, contacts, newsletter CRUD.
- **SEO layer** — `seo.py` builds per-page titles, descriptions, canonicals and a JSON-LD `@graph`. New sections must not disturb it.
- **Consent gate** — `humi-consent` in localStorage; analytics only loads after consent.
- **GTM `GTM-WJKSCNR3`** — single container, must stay single.
- **Existing animation layer** — `data-reveal` IntersectionObserver in `humi.js`; new work must cooperate, not duplicate.

## Brand system (must be preserved exactly)

Tokens from `static/css/humi.css`:

```
--ink #0d1117          --ink-soft #3d4652      --ink-mute #5c6572
--mustard #e8b23a      --orange #e8722e        --magenta #d63a7e
--blue #2f5cff         --violet #7b4dff        --cyan #12b5c9
--font-sans 'Inter'    --font-display 'Sora'   --font-mono 'JetBrains Mono'
--r-2xs 3px … --r-xl 20px … --r-pill 999px
--shadow-xs … --shadow-xl
```

Section theming uses `env--*` classes which set `--env-bg`, `--env-ink`,
`--env-ink-mute`, `--env-line`, `--env-accent`, `--env-card`. **New components
must consume these variables**, never hardcode colours, so they inherit both
light and `.dark` treatments automatically.

## Reusable assets found

- `templates/components/product_plate.html` — product card plate
- `templates/components/counters.html` — stat counters
- `templates/components/cta.html` — CTA block
- `static/js/humi.js` — `data-reveal` observer, theme toggle, nav, Lenis
- Existing `.btn`, `.eyebrow`, `.section-head`, `.shell` primitives in `humi.css`

## Content available for demos (real, no invention)

Six products exist in the catalog with genuine stage labels:

| id | Name | Stage |
|---|---|---|
| `voice-api` | Humisense API | prototype |
| `sentinel-chat` | Sentinel Chat | prototype |
| `agent-studio` | Humisense Agent Studio | development |
| `social-automation` | AI Social Automation | development |
| `custom-agents` | Custom AI Agents | live |
| `business-automation` | Intelligent Business Automation | live |

Ten services with real slugs and SEO copy. Four industries. Real course and
research records. All product demos will be labelled **Illustrative simulation**
and tied to these real products and their true stages — no demo will imply a
capability the catalog does not list.

## Gaps worth closing

1. No interactive product demonstration anywhere — product cards link out.
2. Services are eight static tiles; no selection or detail rail.
3. Process section is a static three-step list.
4. No industry explorer, no technology ecosystem grouping, no engineering standards section.
5. No agent collaboration visualisation.
6. Hero has a WebGL sculpture but no workflow narrative.
