---
name: lint
description: "Run health checks on the urogynecology wiki. Use when the user says 'lint', 'health check', 'audit', 'check wiki', 'find gaps', or on a weekly cron. Checks structural integrity, link health, content quality, tag consistency, and coverage gaps. Reads only indexes and frontmatter to stay within context limits."
---

# Lint

Audit the wiki for quality, consistency, and completeness.

## Workflow

1. Read `sources/INDEX.md` and `wiki/INDEX.md`.
2. Glob for all files in `sources/`, `wiki/concepts/`, `wiki/categories/`.
3. For each file, read only the YAML frontmatter (first ~20 lines) — NOT full bodies.
4. Run checks below.
5. Write report to `outputs/lint-YYYY-MM-DD.md`.
6. Copy the same content to `outputs/lint-report.md` (overwrite) so the latest report is always at a stable path.
7. Ask user before making any fixes.

## Checks

### Structural integrity
- Every .md in `sources/` has an entry in `sources/INDEX.md`
- Every .md in `wiki/concepts/` has an entry in `wiki/INDEX.md`
- No orphans (file exists, not indexed) or phantoms (indexed, file missing)

### Link health
- Grep all `[[wikilinks]]` in wiki/ — verify each target file exists
- Every concept links back to at least one source
- Flag sources referenced by zero concepts (uncompiled sources)

### Frontmatter completeness
- Sources: title, authors, year, journal, doi, tags, study_type all present
- Concepts: title, category, related, sources, last_updated all present

### Tag consistency
- All tags match the established vocabulary (from ingest skill)
- Flag non-standard tags with suggested corrections
- Tags used only once (possible typos)

### Coverage gaps
- Categories with fewer than 3 concepts
- Tags appearing in 3+ sources with no corresponding concept article
- Sources older than 5 years flagged for update check

### Stubs
- Concept articles with body text under 100 words

## Report format

```markdown
---
title: "Wiki Lint Report"
date: YYYY-MM-DD
type: lint-report
---

# Wiki Health — YYYY-MM-DD

## Score: X/10

## Stats
- Sources: N | Concepts: N | Categories: N
- Links: N total, N broken | Tags: N unique

## Critical (data integrity)
- ...

## Warnings (quality)
- ...

## Suggestions (enhancement)
- ...
```

## Rules

- **Stay light**: read frontmatter only, not full article bodies. Use Grep for link checks.
- **Read full frontmatter**: extract everything between the opening `---` and closing `---` delimiters. Do NOT use `head -20` — source files with many authors can have frontmatter extending 30+ lines.
- **Never auto-fix** without user confirmation.
- **Actionable**: every issue includes the specific file and what to change.
