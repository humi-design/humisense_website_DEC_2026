# Page Reference Mapping

How each Humisense page maps to a NenoTechnology reference, and what is
actually being built on it.

## Primary mappings

| Humisense page | Reference | Techniques taken | Humisense content | Interaction |
| --- | --- | --- | --- | --- |
| `/products` | `/products` | Alternating full-width rows, interface preview per product, category eyebrow, closing CTA band | 6 products, real stages (live / prototype / development) | Product row selector swapping a labelled interface preview |
| `/products/<id>` | `/products/neno-connect` | 01 overview → 02 features → 03 workflow → 04 integrations → benefits → ideal for → CTA | Existing product fields | Step-through workflow, integration chips |
| `/services` | `/services` | Duration chips above title, six rows, technology grid | 12 services | Discipline filter (kept), duration chips added |
| Service detail pages | `/services/agentic-ai-development` | 01 capabilities → 02 deliverables → 03 process → benefits → ideal for | Existing `approach`, `features` | Process stepper (kept), deliverables block added |
| `/industries` | `/industries` | `INDUSTRY 01` numbering, challenges-before-capabilities, tag rows | 6 industries | Sector filter (kept) |
| `/industries/<slug>` | `/industries` blocks | Challenges → what we build → tags | Existing industry content | Challenge/capability reveal |
| `/courses` | `/training` | Offering rows, key focus areas, sample curriculum | 11 courses | Level filter (kept), learning path strip |
| `/courses/<id>` | `/training` curriculum block | Module list, outcomes, enquiry | Existing curriculum | Curriculum accordion (kept) |
| `/research` | `/blog` | Featured item + grid + category filter | Papers | Area filter (kept), featured paper |
| `/blog` | `/blog` | Featured latest, read time on every card, category filter | 12 articles | Category filter (kept), read time |
| `/blog/<slug>` | `/blog` article | Article typography, related content | Existing articles | TOC scroll-spy (kept) |
| `/about` | `/about-us` | Phase timeline, locations, closing band | Real company info only | Timeline |
| `/contact` | `/contact-us` | Three-step "what happens next" before form, direct fallbacks | Existing form | Form preserved exactly |
| `/faqs` | `/faq` | Q&A long form | 18 answers | Search + accordion (kept) |
| `/case-studies` | `/case-studies` | Sector framing, closing CTA | 4 sectors | Sector filter (kept) |
| `/resources` | `/blog` | Hub framing | Existing links | — |
| Legal pages | `/terms`, `/privacy-policy` | Plain document layout | Existing text | — |

## Pages with no direct reference

`/masterclass/<slug>` and `/premium` have no NenoTechnology equivalent. They
are promotional and alternate-homepage routes. **Decision: left untouched.**
They are not part of the public navigation, carry no SEO weight, and touching
them risks the homepage-adjacent surface for no gain.

## Design rules applied everywhere

1. Humisense keeps its own tokens — `humi.css` colours, `Sora`/`Inter`/`JetBrains
   Mono`, radii, spacing. Neno contributes *structure*, never styling.
2. Section numbering (`01`, `02`) is used on commercial pages only, where it
   helps a buyer navigate a long argument. Not on legal or contact pages.
3. Every page ends with one closing CTA band, same shape, different words.
4. No fabricated metrics, clients, testimonials, certifications or offices.
   Where Humisense has no proof point, the page says what it does instead.
5. Any interface preview is explicitly labelled as illustrative.
