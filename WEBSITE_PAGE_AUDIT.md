# Website page audit

Scope: every public page except the homepage. The homepage is locked and is not
part of this work.

Audited at commit `790da55` (the merged interactive-experience layer) on branch
`feature/sitewide-design-upgrade`.

## Baseline protected before any edit

| Artefact | Hash / value |
| --- | --- |
| `/` rendered HTML | `b7841d94…` (186,209 bytes) |
| `templates/home.html` | `7288e1e7…` |
| `templates/components/xp_*.html` (10 files) | see `/tmp/audit/home-assets.sha256` |
| `static/js/xp/*.js` (7 files) | see `/tmp/audit/home-assets.sha256` |
| `static/css/xp.css` | `a55ecfd9…` |
| Homepage height at 1440px | 23,607px |

The rendered HTML hash and the asset hashes are re-checked after every batch.

## Architecture facts established during the audit

- Flask + Jinja. No build step, no Node dependency at runtime.
- `base.html` loads `humi.css`, `legacy.css`, `hero-system.css`,
  `environments.css`, `hero.css`, `intelligence.css`, `xp.css` on **every**
  page. Any page-specific CSS must therefore be class-scoped, never global.
- `xp.css` is entirely class-scoped (verified: no bare element or attribute
  selectors at top level), so extending it cannot affect the homepage.
- `legacy.css` supplies the Tailwind-style utilities used by older templates
  (`md:grid-cols-2`, `gap-4xl`, `text-tertiary`). No Tailwind build exists.
- Design tokens live in `humi.css`: `--ink*`, `--line*`, `--t-*`, `--r-*`,
  `--dur-*`, `--ease-*`. Section palettes come from `environments.css`
  (`--env-bg`, `--env-ink`, `--env-accent`, `--env-card`, `--env-btn-*`).
- `humi.js` already provides: theme toggle, `data-reveal` intersection reveals,
  `.faq-item` accordion, `.tabs` → `.tab-content` switching, consent banner.
  It respects `prefers-reduced-motion`.
- `page_hero.html` already exposes ten hero variants: `kinetic`, `lattice`,
  `showcase`, `flow`, `grid`, `data`, `story`, `signal`, `slate`, `course`.

## Route inventory and current state

Status legend: **OK** = renders, styled, no errors. **Thin** = renders but has
little or no interaction beyond reveals. **Upgrade** = this task's target.

| Route | Template | Hero variant | State before work | Action |
| --- | --- | --- | --- | --- |
| `/` | `home.html` | mesh | **LOCKED** | none |
| `/products` | `products.html` | showcase | OK, static cards | upgrade |
| `/products/<id>` (6) | `product_detail.html` | showcase | OK, tabs exist | upgrade |
| `/services` | `services.html` | lattice | OK | upgrade |
| `/services/<slug>` (12) | `service_page.html` | flow | OK | upgrade |
| `/courses` | `courses.html` | grid | OK | upgrade |
| `/courses/<id>` (11) | `course_detail.html` | course | OK | upgrade |
| `/research` | `research.html` | data | OK | upgrade |
| `/research/<id>` (4) | `research.html` | — | OK | upgrade |
| `/about` | `about.html` | story | OK | upgrade |
| `/contact` | `contact.html` | signal | OK, form works | upgrade |
| `/industries` | `industry_page.html` | lattice | OK | upgrade |
| `/industries/<slug>` (6) | `industry_page.html` | flow | OK | upgrade |
| `/case-studies` | `case_studies_page.html` | grid | **Thin** (58 lines) | upgrade |
| `/faqs` | `faqs_page.html` | story | **Thin** (62 lines) | upgrade |
| `/blog` | `blog_index.html` | data | **Thin** (46 lines) | upgrade |
| `/blog/<slug>` | `blog_article.html` | — | OK | upgrade |
| `/resources` | `hub_page.html` | slate | OK | upgrade |
| `/privacy`, `/terms`, `/cookies` | `legal_page.html` | slate | **Thin** (40 lines) | upgrade |
| `/sitemap.xml`, `/robots.txt` | — | — | OK | preserve |
| `/admin/*` | `admin/*` | — | internal, not public | out of scope |

Measured before work (1440×900): all 15 sampled routes returned 200, zero
horizontal overflow, zero console errors, zero page errors.

## Content inventory (must be preserved, not invented)

- Products (6): Humisense API, Sentinel Chat, Humisense Agent Studio,
  AI Social Automation, Custom AI Agents, Intelligent Business Automation.
  Stages: 2 live, 2 prototype, 2 development.
- Services (12): Web Development, Mobile App Development, AI Automation,
  Agentic AI, AI Agents, Machine Learning, Data Science, Power BI,
  Analytics & Reporting, AI Consulting, Cloud Deployment, MLOps.
- Courses (11): python-ai, machine-learning, deep-learning, generative-ai,
  llm-engineering, prompt-engineering, ai-agents-course, data-science-course,
  power-bi-course, flask-development, mlops-course.
- Research (4): agent-coordination, document-understanding, evaluation-methods,
  hybrid-automation.
- Industries (6), articles (12), FAQs.

No customer names, testimonials, metrics or certifications exist in the data.
None may be invented.

## Design gap identified

The homepage's distinction is not colour or typography — those are already
shared. It is **depth of interaction**: a workflow sculpture, live product
simulations, filterable technology layers, an assessment that maps answers to
real services.

The other pages use `page_hero` + `.seo-card` grids + `data-reveal`. They look
consistent but stop at static cards. The gap to close is purposeful interaction
per page, not decoration.

## Per-batch status

| Batch | Scope | Status |
| --- | --- | --- |
| 1 | Products listing + 6 product pages | **done** — see below |
| 2 | Services listing + 10 service pages | **done** — see below |
| 3 | Courses listing + 11 course pages | **done** — see below |
| 4 | Research + articles | **done** — see below |
| 5 | Company pages (about, contact, industries, case studies, faqs, blog, legal, resources) | **done** — see below |
| 6 | Integration, responsive, regression | see below |

### Batch 1 — Products (complete)

Built: `static/css/pages.css` (new, namespaced `pg-`, class-scoped),
`static/js/pages.js` (new), product explorer in `products.html`, single-product
demo in `product_detail.html`.

The explorer lets a visitor select any of the six products and watch a
simulation of that product's actual job: a streaming speech transcript for the
API, a grounded Q&A thread for Sentinel Chat, a four-stage agent pipeline for
Agent Studio, a content pipeline, a tool-using agent trace, and a document
intake pipeline. Stage chips read from the real `stage` field, so a prototype is
never shown as available.

Measured:

| Check | Result |
| --- | --- |
| `/products` and all 6 `/products/<id>` | 200 |
| Tab selection, all 6 products | correct name, chip, demo |
| Console / page errors | 0 |
| Horizontal overflow, 5 viewports | 0px |
| Homepage HTML hash | unchanged (`b7841d94…`) |

### Batch 2 — Services (complete)

Built: process stepper on `service_page.html`, discipline filter on
`services.html`, `.pg-step*` and `.pg-cap*` styles.

The approach list on each service page was a static ordered list. It is now a
navigable sequence: select a stage to read what happens at it, with a rail that
fills to the stage's position so progress through the method is visible. The
listing gained a discipline filter (AI and agents, data and analytics, product
engineering, platform and MLOps, strategy) with a live count.

Measured:

| Check | Result |
| --- | --- |
| 10 service pages, stepper present | 5 steps each, correct titles |
| Stepper selection, click + arrow keys | detail and rail update, 1 selected |
| `/services` filter | 12 of 12; groups sum to 12 |
| Console / page errors | 0 |
| Horizontal overflow, 5 viewports | 0px |
| Homepage HTML hash | unchanged |

### Batch 3 — Courses (complete)

Built: curriculum accordion + progress meter on `course_detail.html`, level
filter on `courses.html`, `.pg-acc*` and `.pg-meter*` styles.

A fourteen-module course rendered every module and every topic at once. It is
now one line per module with the first open, and a meter reporting how much of
the curriculum is expanded. `aria-expanded` and panel `hidden` are kept in sync.

Measured:

| Check | Result |
| --- | --- |
| 11 course pages, accordion present | 6–14 items, 1 open on load |
| Toggle behaviour | data-open, aria-expanded, panel hidden all agree |
| Meter text | updates 1 of N to 3 of N |
| `/courses` level filter | 3 beginner + 3 intermediate + 5 advanced = 11 |
| Console / page errors | 0 |
| Horizontal overflow, 5 viewports | 0px |
| Homepage HTML hash | unchanged |

### Batch 4 — Research and articles (complete)

Built: research area filter + abstract accordion on `research.html`,
scroll-spy table of contents on `blog_article.html`, `.pg-toc*` styles.

Research notes were static cards with the abstract always visible. They are now
one line per note with the abstract, keywords and status behind a toggle, and a
filter by research area. Only areas that actually have a note are offered.

Long guides gained a contents panel. Section IDs are generated from the same
loop that builds the list, so a link can never point at a heading that does not
exist, and the current section is tracked with one observer rather than a
scroll handler.

Measured:

| Check | Result |
| --- | --- |
| `/research` filter | 4 of 4; only 3 areas offered, each non-empty |
| `/research` accordion | toggles, 1 open on load |
| 12 article pages | 200, TOC links == H2 ids, 0 broken anchors |
| Duplicate element IDs | 0 on all 12 articles |
| Scroll-spy | exactly 1 current section |
| Console / page errors | 0 |
| Horizontal overflow, 5 viewports | 0px |
| Homepage HTML hash | unchanged |

### Batch 5 — Company pages (complete)

Built: FAQ search + accordion on `faqs_page.html`, topic filter on
`blog_index.html`, sector filter on `case_studies_page.html`, `.pg-search*`
styles.

The FAQ page is the AEO surface, so its answers must stay readable without
JavaScript. They do: all 18 questions and 18 answers are present in the raw
HTML, and the accordion only hides panels visually. Search filters question and
answer text and hides a group once none of its questions match.

Measured:

| Check | Result |
| --- | --- |
| `/faqs` items in raw HTML (no JS) | 18 questions, 18 answers, 3,307 words |
| `/faqs` search: RFQ / cost / agent / no-match | 3 / 2 / 3 / 0 with empty state |
| `/faqs` clear button and Escape | restore all 18 |
| `/blog` topic filter | 8 topics, counts sum to 12 |
| `/case-studies` sector filter | 4 sectors, counts sum to 4 |
| Contact form validation | still returns 400 for missing name/email |
| Console / page errors | 0 |
| Horizontal overflow, 5 viewports | 0px |
| Homepage HTML hash | unchanged |

### Batch 6 — Final regression and verification (complete)

Fixed one real accessibility defect: the course enrolment form had six labels
with no `for` attribute and inputs with no `id`, so a screen reader announced
those fields as unlabelled. Labels and inputs are now bound, and the name, email,
phone and company fields carry `autocomplete` hints.

Measured across the whole site:

| Check | Result |
| --- | --- |
| Public routes swept | 48 — all 200, one H1, title set, no noindex |
| Sitemap URLs reachable | 60 of 60 return 200 and are indexable |
| Broken internal links | 0 of 59 discovered |
| Duplicate titles / descriptions / canonicals | none |
| JSON-LD parse errors | 0; `@id` scheme consistent |
| FAQ schema questions visible in page | 18/18, 5/5, 4/4 |
| Unnamed form controls (13 pages) | 0 |
| Images missing `alt` | 0 of 14 |
| GTM installs per page | 1, plus noscript |
| No-JS crawlable words | 534–3,045 per page, JSON-LD present |
| LCP (desktop, local) | 144–288 ms |
| CLS | 0.005–0.055 |
| TTFB | 6–9 ms |
| Horizontal overflow, 5 viewports | 0px on every page |
| Reduced-motion running animations | 0 |
| Homepage HTML hash | unchanged |
| Homepage pixels vs `origin/main` | 0.0255% differ (below the 0.06% run-to-run noise) |

### Indexing-safety check (the site is already indexed)

Because the live site is already indexed, the constraint is not "is it
crawlable" but "does anything that is already indexed change". Everything was
compared against `origin/main` served on a second port, so the comparison is
old code against new code rather than against a memory of the old design.

Unchanged, 24 pages compared: title, meta description, canonical, robots, H1,
JSON-LD. Unchanged: the sitemap URL set (60 URLs), robots.txt, the route table.

This check found a real defect that the earlier sweep missed. Two interactive
patterns moved body text out of the HTML and rebuilt it in JavaScript:

- the service stepper stored each stage's explanation in a `data-text`
  attribute and rendered it only on click, so service pages lost 73-92 words
  for any client that does not run scripts;
- the product explorer emptied its detail panel and refilled it from a hidden
  data block, so `/products` lost 63 words.

Both now render their content as markup: the stepper toggles `hidden` between
panels that are all present, and each product entry carries its description in
the list. Re-measured across all 60 sitemap URLs: no page lost content, 35
gained. The only text difference anywhere is the course module numbers, which
now render `01`-`09` instead of `1`-`9`.

The lesson worth keeping: an accordion or stepper that is correct on screen can
still be wrong for a crawler. Content must exist in the document before any
script runs.

(Each batch is updated with measured results as it completes.)
