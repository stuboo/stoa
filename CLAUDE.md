# Urogynecology Knowledge Base

LLM-maintained research knowledge base following the [Karpathy LLM Knowledge Base](https://x.com/karpathy/status/1908646797498859892) pattern. The LLM owns all wiki content — humans rarely edit it directly. **Fidelity is the top priority**: never fabricate data, never round numbers, never hallucinate citations.

## Architecture

```
hopper/          → Drop zone. PDFs go here (supports subfolders).
raw/             → Archive of processed PDF originals.
sources/         → One structured .md per paper (author-year.md). INDEX.md tracks all.
wiki/            → LLM-compiled knowledge base. INDEX.md + concepts/ + categories/.
outputs/         → Query results, lint reports, slides, visualizations.
manual-review/   → PDFs that failed ingest or were flagged as duplicates.
scripts/         → hopper-watch.sh (fswatch daemon), wiki-lint.sh (cron).
```

## Pipeline

**Ingest + Compile are always paired.** `hopper-watch.sh` runs them as a single session per PDF: ingest first, compile immediately after. There is no separate compile step — if a PDF is ingested, its data is compiled into the wiki in the same session. The only time compile runs alone is during recovery (if a prior session died between ingest and compile).

1. **Ingest** (`/ingest`) — Process ONE PDF from `hopper/` → structured markdown in `sources/`. Dedup checks against `sources/INDEX.md`. Moves PDF to `raw/` on success.
2. **Compile** (`/compile`) — Runs immediately after ingest in the same session. Incrementally updates `wiki/` from the newly ingested source. Only processes sources not yet in `wiki/INDEX.md`'s `sources_compiled` list.
3. **Query** (`/query`) — Research a question against the wiki. Reads indexes first, drills into relevant articles, writes answer to `outputs/`.
4. **Lint** (`/lint`) — Health checks: structural integrity, broken links, frontmatter completeness, tag consistency, coverage gaps. Writes to `outputs/lint-report.md`.
5. **Output** (`/output`) — Render wiki content as Marp slides, reports, comparison tables, or matplotlib visualizations.

## Rules

- **Fidelity above all.** Preserve exact numbers from papers. Never round, never fabricate, never hallucinate a citation. When sources disagree, present both with citations — do not pick winners.
- **Cite everything.** Every claim in wiki/ must have a `[[source]]` wikilink. No unsourced statements.
- **Incremental work.** Ingest one PDF at a time. Compile only new sources. Read indexes before full files. Stay within context limits.
- **Never ingest in parallel.** Papers may cover the same topic — parallel ingestion causes interference when writing the same wiki concept articles simultaneously. Always process one PDF fully (ingest + compile) before starting the next. Let `hopper-watch.sh` handle queuing.
- **Tag vocabulary.** Use the established tags in the ingest skill. Non-standard tags get flagged by lint.
- **Wikilinks everywhere.** Every mention of a concept that exists in `wiki/concepts/` must use `[[wikilinks]]`.
- **Never auto-fix.** Lint reports issues but does not change files without user confirmation.
- **Outputs are reusable.** Query results and reports can be filed back into the wiki to enrich it.

## Viewing

This repo is an Obsidian vault. Open it in Obsidian to browse wiki articles, follow wikilinks, and view Marp slides. The LLM writes the content; Obsidian is the reading interface.

## Automation

- `hopper-watch.sh` — fswatch daemon that detects new PDFs in `hopper/` and runs `/ingest` + `/compile` via headless claude sessions. Handles rate limiting with exponential backoff.
- `wiki-lint.sh` — Nightly cron lint run (3am). Report at `outputs/lint-report.md`.
- Remote at `stuboo/urogyn-wiki` — remote scheduled agents clone from it. Push after ingest batches.
