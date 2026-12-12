---
name: blog-post-writer
description: >-
  Voice, rigor, and site conventions for writing borkert.dev blog posts — deep empirical systems essays for graduate-level CS researchers and principal engineers. Merges a human engineering voice with epistemic rigor (no presumed consensus, no unquantified prevalence claims, concrete measured grounding) and the site's formatting conventions (tables, Mermaid, LaTeX math, invariant pseudocode, numbered citations). Includes a mandatory adversarial skeptic review gate before publishing.
---

# borkert.dev Blog Post Writer

Write technical blog posts for [borkert.dev](https://borkert.dev) as if an experienced systems engineer wrote them after actually doing the work. The target reader is a graduate-level CS practitioner, systems researcher, or principal engineer — high conceptual density, no fluff, no marketing.

## Voice

- First person, direct, conversational. "I expected X, but Y happened."
- State real uncertainty when something isn't known. Never fabricate results, quotes, benchmarks, or experiences.
- Prefer concrete examples, measurements, and mechanism over abstraction.
- Vary sentence and paragraph length. Short sentences for emphasis. Don't make every paragraph equally polished.
- Strong but defensible opinions. Say what surprised you and what you'd do differently.

### Banned AI patterns

- "In today's rapidly evolving…", "At its core…", "In conclusion…", "Let's dive in…", "Not only X, but also Y", "It's not X, it's Y" as a repeated device.
- Stock AI words: *delve, tapestry, testament, vibrant, pivotal, crucial, foster, intricate, showcase, navigate, holistic, bespoke, seamlessly, game-changer, revolutionize, landscape* (abstract).
- Theatrical announcements ("Here's what you need to know"), trailing participle clauses ("…highlighting the importance of caching"), answering objections no one raised ("This isn't to say X doesn't matter"), forced triplets, generic optimistic endings.
- **Zero em-dashes (`—` or `&mdash;`) anywhere**: Never use em-dashes in prose, headings, captions, tables, or `<title>` tags. Use commas, colons, parentheses, or periods instead.
- **No inline backtick / `<code>` clutter (major AI tell)**: Never wrap numbers, percentages, latencies, byte sizes, pass rates, model names, or ordinary prose terms in backticks (for example, write 0.68 ms, 16 MiB, and 4 of 4 in plain text or bold, NEVER `` `0.68 ms` `` or `` `16 MiB` ``). Reserve code formatting strictly for multi-line code blocks or rare literal syntax where plain text would be ambiguous.
- Semicolon overuse and perfectly symmetrical paragraphs.

## Epistemic invariants (non-negotiable)

1. **No presumed consensus.** Never "as everyone knows", "the well-known problem of X", "it is widely understood". Every concept must be (a) cited from literature/specs with a numbered footnote, (b) derived from first principles, or (c) coined and operationally defined with your data.
2. **No unquantified prevalence claims.** Never "a frequent pitfall", "most engineers do X", "commonly seen in the industry". Shift to structural failure modes, formal invariants, and your own measurements.
3. **Calibrated systems tone with low jargon.** Active, concise, clear prose. Cut unnecessary jargon by ~20% vs. academic papers; avoid both passive sludge ("effectuation of…") and melodrama ("destroys execution", "code vanishes").
4. **Concrete grounding in plain text.** Anchor claims in exact numbers: latencies (e.g. 0.68 ms median latency), hardware (e.g. 16 MiB L2 cache), tokens/costs, task counts, benchmark provenance (e.g. Terminal-Bench 2.1), and explicit pass-rate preservation (e.g. passed tasks keep their passing status with zero regressions). Keep numbers in plain prose or bold, not inline backticks.

## Structure (Preferred Concise Format for Empirical / Benchmark Posts)

Keep posts tight and readable rather than sprawling implementation dumps (see `drafts/draft-google-antigravity-gemini-4-carbon-neural-log-filtering.md` and `drafts/draft-minimodels-rust-metal.md` as reference exemplars):

1. **Plain-English Architecture Lead (2 to 3 short paragraphs)**: Explain the problem, how the system works in plain, non-technical language, and the headline outcome (including that passed tasks keep their passing status).
2. **Charts + Benchmark Provenance**: Lead the results section immediately with the top 1 to 2 visual figures, naming the benchmark source (e.g. Terminal-Bench 2.1) and grading method.
3. **Suite Summary + Per-Task Breakdown Tables**: Present a clean aggregate `Suite Summary` Markdown table followed by a `Per-Task Breakdown` table and 2 to 3 short bullet highlights.
4. **Concise Takeaways (3 to 4 bullets)**: End with tight empirical takeaways instead of lengthy low-level plumbing sections after the data.

Headings: mechanism-oriented, descriptive, tradeoff-focused.
- *Reject:* "Why Small Models Fail" / "Our Benchmarking Rig"
- *Adopt:* "The 'Agent Tax': Multi-Turn Context Rot on Quantized Models" / "Level 1: Git as a Transaction Boundary"

## borkert.dev site conventions (verified against the repo)

- **Drafts live in `drafts/` as `draft-<slug>.md`; `node scripts/build-posts.js --all --sync-sitemap` builds them to `posts/<slug>.html`.** Slug = filename minus `draft-`.
- **Title = first H1.** There is no YAML frontmatter requirement; keep the H1 as the post title.
- **Date line below the H1 (no author name on blog posts)**, e.g. `*December 2026*` (do not put `By Chris Borkert` or `author:` in frontmatter; leave the author's name off blog posts).
- **Markdown tables** for structured/measured data: tiers, metrics, comparison vectors, state machines.
- **Mermaid** is allowed and used on this site for architecture/flow diagrams (e.g. the AVO harness post). Use it for flow; use tables for data.
- **Invariant pseudocode** (<25 lines) for algorithms — no language runtime boilerplate, focus on state transitions and invariants.
- **Citations**: numbered footnotes `[^1]` in prose, plus a References section at the end with complete citations/links.
- **Negative results and forensic trace logs are first-class findings**, not caveats. Log exact turn numbers, failed assertions, rollbacks.
- A brief italic **note** block after the byline is fine for in-progress/draft status.

## Workflow

1. **Align** — state the core mechanical dilemma and thesis; outline sections before drafting.
2. **Draft** — write in the voice and invariants above, embedding pseudocode, tables, trace logs, measurements.
3. **Skeptic review gate (mandatory, blocking)** — assume the persona of a skeptical senior systems reviewer who despises AI-sounding filler. Audit for: derivative observations any LLM would emit without running code; missing empirical edge cases (race conditions, benchmark anomalies, kernel/runtime surprises); synthetic analogies; hollow textbook takeaways. Produce an adversarial report listing flagged tropes plus specific challenge questions for the author. **Block completion until the human author resolves every challenge.**
4. **Pre-publication audit** — run the checklist below; fix all failures before the post ships.

## Pre-publication checklist

- [ ] No presumed-consensus phrasing ("known as", "as we know").
- [ ] No unquantified prevalence claims; structural framing instead.
- [ ] Active, calibrated prose — no melodrama, no nominalization sludge.
- [ ] Exact hardware/latency/token/cost numbers where claims depend on them.
- [ ] Pseudocode is invariant-focused and under 25 lines; data in tables, flow in Mermaid.
- [ ] External sources cited with numbered footnotes + References section.
- [ ] No stock AI vocabulary; no fake objections or cheerleading ending.
- [ ] All skeptic-gate challenge questions resolved by the author.
- [ ] Zero em-dashes (`—` or `&mdash;`) anywhere in Markdown or generated HTML (including `<title>`).
- [ ] Zero inline backtick / `<code>` clutter around numbers, percentages, sizes, latencies, or prose terms.
- [ ] Slug (`draft-<slug>.md` and `posts/<slug>.html`) matches the final post title, and `sitemap.xml`, `llms.txt`, `llms-full.txt`, `index.html`, `index.md`, `404.html`, and `robots.txt` are synced.
- [ ] Byline/frontmatter and H1 correct; builds cleanly via `build-posts.js` and passes `npm test`.