# NenoTechnology Reference Audit

Design research for the Humisense sitewide transformation.

Reference site: <https://www.nenotechnology.com/>

## Method and limitations

The reference site was mapped with a crawler that returned 150+ URLs, then the
significant templates were read in full: the landing pages for products,
services, project solutions, industries, about, case studies, FAQ, blog,
contact, training and careers, plus one product detail page
(`/products/neno-connect`) and one service detail page
(`/services/agentic-ai-development`).

Two limits apply, and nothing below claims more than was actually read:

- Pages were read as extracted text and structure, not rendered in a browser.
  Motion and hover behaviour are therefore inferred from the markup patterns,
  not observed frame by frame.
- Individual blog articles, individual industry pages and the
  `hire-engineers` profiles were confirmed to exist by URL but only sampled
  where their template matched one already read. They are marked as sampled.

## Site shape

The reference site runs five connected practices, and the navigation reflects
that rather than a product catalogue:

| Section | URL | Role |
| --- | --- | --- |
| Products | `/products` | Five owned SaaS products |
| Services | `/services` | Six engineering service lines |
| Project solutions | `/project-solutions` | End-to-end project delivery |
| Consulting | `/consulting` | Advisory sprints and retainers |
| Hire engineers | `/hire-engineers` | Staff augmentation by role |
| Training | `/training` | Corporate upskilling |
| Industries | `/industries` | Six verticals |
| Case studies | `/case-studies` | Project outcomes |
| About | `/about-us` | Company and offices |
| Blog | `/blog` | ~52 engineering articles, category-filtered |
| FAQ | `/faq` | Buyer questions |
| Contact | `/contact-us` | Intent-scoped enquiry |
| Careers | `/careers` | Application form |
| Legal | `/terms`, `/privacy-policy` | Policy pages |

## The core structural pattern

Every commercial page on the reference site is built from the same three
moves, and this is the single most transferable finding.

**1. A declarative hero that states what the thing is.**
Not a slogan. A sentence a buyer could repeat to a colleague.

> "AI Engineering Services Built for Production"
> "AI solutions designed around the way your industry works."
> "Questions buyers ask before hiring us"

**2. Numbered sections that walk a buyer through a decision.**
The numbering is literal and visible in the markup — `01`, `02`, `03` — and
the sequence is the same across page types:

| Detail page section | Product page | Service page |
| --- | --- | --- |
| 01 | Product overview | Core capabilities |
| 02 | Key features | Tangible deliverables |
| 03 | Step 01–03 workflow | Step 01–04 process |
| 04 | Integrations | Technologies |
| 05 | Key benefits / Ideal for | Business benefits / Ideal for |

The numbering does real work: it tells the reader how long the page is and
where they are in the argument.

**3. A single closing band with one primary action.**
Always the same shape — a question, a short reassurance, one filled button and
one ghost button.

> "Ready to get started with Neno Connect?" / "7-day free trial, no card
> needed." / `Start free trial` `Book a demo`

## Per-page findings

### Products landing — `/products`

- Hero: eyebrow `PRODUCTS` absent; a plain declarative H1 plus one sentence
  listing all five products in a single breath, then "Start with the one your
  team needs."
- Body: five full-width alternating rows, not a card grid. Each row carries a
  category eyebrow ("WhatsApp CRM"), an H3, a paragraph, a "Learn More" link,
  and — critically — **a working interface preview**. The Neno Connect row
  shows a shared inbox list with named contacts and assignment states, beside
  a WhatsApp thread rendered as chat bubbles with a pipeline strip
  (`New enquiry → Site visit → Won`).
- Closing: "Not Sure Where to Start?" with a 30-minute discovery call offer and
  two buttons.
- **Transferable:** the interface preview is the whole point. A product page
  that only describes is weaker than one that shows the screen.

### Product detail — `/products/neno-connect`

- Hero carries a numeric proof point set as a stat pair ("7 Days / Free Trial").
- Sections: 01 Product overview → 02 Key features (numbered list, `01`–`04`) →
  Step 01/02/03 workflow (Reply, Automate & Broadcast) → 04 Integrations →
  Key benefits (bullets) → Ideal for (bullets, named scenarios).
- Integrations render as a four-column strip of name + one-line descriptor:
  "WhatsApp Cloud API / your own number and Meta account".
- Closing: "Ready to get started?" with trial + demo buttons.
- **Transferable:** the "Ideal for" section names concrete situations
  ("Clinics sending appointment reminders and moving appointment slots") rather
  than abstract personas.

### Services landing — `/services`

- Hero: "AI Engineering Services Built for Production" plus a sentence about
  scope, delivery and measurement.
- Body: six rows. Each has a **duration chip above the title** ("6 to 14 Weeks
  (Milestone-Based)", "Ongoing Retainer or Project-Based"), then title,
  paragraph, Learn More.
- Below the rows: a full technology grid — "SUPPORTED ENTERPRISE STACK" — of
  ~12 named technologies each with a category label underneath
  ("Anthropic Claude / Foundation Models").
- **Transferable:** the duration chip sets expectations before the reader
  commits to reading. The tech grid is credibility, not decoration.

### Service detail — `/services/agentic-ai-development`

- Sections: 01 Core capabilities (numbered 01–06) → 02 Tangible deliverables →
  Step 01–04 process → Business benefits → Ideal for → 05 Technologies.
- **Transferable:** "Tangible deliverables" is a section most sites omit. It
  answers "what do I actually receive" before the reader has to ask.

### Industries — `/industries`

- Hero: "AI solutions designed around the way your industry works."
- Body: each industry is numbered at section level (`INDUSTRY 01`, `INDUSTRY 02`),
  then a three-part block: a one-line summary, **"Industry Challenges We Solve"**
  (a paragraph of real operational pain), then **"What We Build"** (bulleted
  capabilities).
- Each block ends with a tag row (`Predictive Maintenance`, `Computer Vision QA`,
  `Supply Chain Agents`) and a scoped link ("Explore Manufacturing Solutions").
- **Transferable:** challenges-before-capabilities. Naming the operational pain
  first is what makes the capability list land.

### Case studies — `/case-studies`

- Hero: "Real-World AI Deployments. Measurable Outcomes."
- Closing band: "Have an Enterprise Challenge You'd Like to Solve?" with an
  offer of a proof-of-concept in under two weeks.

### About — `/about-us`

- A four-phase company timeline, each phase labelled
  (`Phase 1 · Foundation`, `Phase 2 · Accreditation`).
- A locations block with HQ, regional offices, registered address, phone, email.
- An infrastructure list (AI lab, SOC 2, airport connectivity, dual-redundant
  fiber).
- Closing band.

### Blog — `/blog`

- Hero: "Research & Insights" plus a count ("52 articles").
- A **featured latest article** block, visually larger, with category and read
  time, then a card grid where every card carries: category, read time, title,
  excerpt, author.
- Category filter via query string (`?category=Agentic%20AI`).
- **Transferable:** read time on every card, and one featured item to give the
  page a focal point.

### Contact — `/contact-us`

- Hero: "Talk to an AI engineering lead" plus what happens next.
- A **three-step "What happens next"** list (01 Share your brief, 02 Free
  30-minute technical call, 03 Written estimate) placed *before* the form.
- The form is a single short panel titled "Tell us about your project".
- Direct-contact fallbacks beside the form: email, phone, WhatsApp.
- Office list.
- **Transferable:** putting the process before the form lowers the cost of
  starting.

### FAQ — `/faq`

- Hero: "Questions buyers ask before hiring us".
- Long-form Q&A, answers written as complete paragraphs.

### Training — `/training`

- Three offerings, each with a "Key focus areas" bullet list and a scoped
  enquiry link.
- A sample 5-module curriculum block.

## Visual language observations

- **Restraint.** One accent per page region. Backgrounds alternate between
  near-white and a single deep section; there is no gradient-per-section.
- **Typography** does the hierarchy work: a large display H1, a mid-size lead,
  and small uppercase eyebrows with wide tracking for section labels.
- **Numbers as structure** (`01`, `02`, `INDUSTRY 01`, `Phase 1`) — used
  consistently, never decoratively.
- **Cards are quiet.** Hairline borders, small radii, no drop shadows competing
  for attention.
- **Motion** appears to be limited to entrance reveals and the product previews;
  no parallax-heavy scroll hijacking.

## What Humisense should take, and what it should not

Take:

1. The numbered-section spine, applied to every commercial page.
2. Challenges-before-capabilities ordering on industry pages.
3. Duration/effort chips on service rows.
4. The "Ideal for" section naming concrete situations.
5. Interface previews on product pages.
6. The three-step "what happens next" ahead of the contact form.
7. Read time and a featured item on the blog index.
8. One consistent closing CTA band per page.

Do not take:

1. Neno's specific colours, typefaces or brand marks — Humisense keeps its own
   approved identity (`humi.css` tokens).
2. Neno's claims, metrics, client names or office addresses — none of it
   applies to Humisense.
3. Neno's location-specific content (GIFT City, SOC 2, DPIIT). Humisense makes
   no such claims and must not appear to.
4. Heavy product-preview chrome where Humisense has no real product screen to
   show. Humisense product previews must be explicitly labelled as
   illustrative, never implied to be live.
