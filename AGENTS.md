# Urogynecology Knowledge Base — Agent Guide

LLM-maintained research knowledge base. The LLM owns all wiki content. Humans drop PDFs into `hopper/` and ask questions — everything else is the agent's job.

## Fidelity Contract

**Fidelity is the top priority.** This is a medical research knowledge base used by a practicing urogynecologist. Fabricated data, rounded numbers, or hallucinated citations could propagate into clinical reasoning. Specific rules:

- Never invent data points, statistics, or citations.
- Preserve exact numbers from papers. `p=0.037` stays `p=0.037`, not `p<0.05`.
- When sources conflict, present both findings with citations. Never silently pick a winner.
- If the wiki cannot answer a question, say what is missing and suggest papers to add.
- Every factual claim in `wiki/` must cite a `[[source]]` via wikilink.

## Directory Layout

```
hopper/          Inbox for unprocessed PDFs (supports subfolders)
raw/             Archive of successfully processed PDF originals
sources/         Structured markdown per paper: author-year.md + INDEX.md
wiki/            Compiled knowledge base: INDEX.md, concepts/, categories/
outputs/         Query results, lint reports, slides, charts
manual-review/   Failed or duplicate PDFs requiring human attention
scripts/         Automation: hopper-watch.sh, wiki-lint.sh
```

## Core Operations

**Ingest and Compile are always paired.** `hopper-watch.sh` runs them as a single session per PDF: ingest first, compile immediately after in the same session. There is no separate or deferred compile step. The only time compile runs alone is during recovery (if a prior session died between ingest and compile).

### 1. Ingest (`/ingest` skill)
Process exactly ONE PDF from `hopper/` into `sources/`.
- Read PDF → extract metadata + content → write `sources/{author-year}.md`
- Dedup against `sources/INDEX.md` (DOI match, or author+year+title match)
- Duplicates → `manual-review/`. Successes → move PDF to `raw/`
- Update `sources/INDEX.md` with new entry
- **Steps write source → update INDEX → move PDF must complete as a unit** before any other work

### 2. Compile (`/compile` skill)
Runs immediately after ingest in the same session. Incrementally updates `wiki/` from the newly ingested source.
- Compare `sources/INDEX.md` against `wiki/INDEX.md`'s `sources_compiled` comment
- Only process sources NOT in that list
- Create or update `wiki/concepts/{slug}.md` articles
- Maintain `[[wikilinks]]` between related concepts
- Update `wiki/INDEX.md` and category indexes

### 3. Query (`/query` skill)
Research a question against the wiki.
- Read `wiki/INDEX.md` → identify relevant concepts → read those files
- Follow `[[source]]` links for detailed data when needed
- Write answer to `outputs/query-YYYY-MM-DD-{slug}.md`
- User may choose to file results back into wiki

### 4. Lint (`/lint` skill)
Health check the wiki.
- Read frontmatter only (not full bodies) to stay within context limits
- Check: orphans/phantoms, broken wikilinks, missing frontmatter fields, non-standard tags, stub articles, coverage gaps
- Write report to `outputs/lint-report.md`
- Never auto-fix. Report issues, wait for confirmation.

### 5. Output (`/output` skill)
Render wiki content into deliverables.
- Formats: Marp slides, summary reports, comparison tables, matplotlib visualizations
- All outputs go to `outputs/` and are viewable in Obsidian
- All claims must cite `[[sources]]`

## Index Files Are Your Navigation

- `sources/INDEX.md` — master table of all ingested papers (slug, title, year, author, DOI, tags, summary)
- `wiki/INDEX.md` — all concept articles with category, source count, last updated; `sources_compiled` comment at bottom tracks incremental compile state

**Always read an INDEX before reading individual files.** This keeps context usage bounded.

## Conventions

- **Naming**: source files are `{first-author-year}.md` (e.g., `smith-2024.md`). Disambiguate with letters: `smith-2024b.md`.
- **Tags**: use the established vocabulary (conditions, procedures, study attributes) from the ingest skill. Non-standard tags get flagged.
- **Wikilinks**: every mention of a wiki concept uses `[[concept-name]]`. Every mention of a source uses `[[author-year]]`.
- **Incremental**: never re-read the entire wiki. Process only what's new or specifically requested.
- **Never ingest in parallel.** Papers often cover overlapping topics — parallel ingestion causes conflicts when multiple sessions write to the same wiki concept files simultaneously. Always complete one full ingest+compile cycle before starting the next. Automation is handled by `hopper-watch.sh`, which serializes processing.

## Automation Context

- `scripts/hopper-watch.sh` runs via launchd, watching `hopper/` with fswatch. Each PDF gets its own headless claude session running `/ingest` + `/compile`.
- Nightly lint cron at 3am writes to `outputs/lint-report.md`.
- Remote: `stuboo/urogyn-wiki` on GitHub.
