---
name: ingest
description: "Process ONE research PDF from hopper/ into structured markdown in sources/. Use when the user says 'ingest', 'process PDFs', 'add papers', 'import research', or when triggered by a cron/hook monitoring hopper/. Processes exactly one PDF per invocation to stay within context limits. Moves the PDF to raw/ on success, leaves it in hopper/ on failure."
---

# Ingest

Process exactly ONE PDF from `hopper/` into a structured markdown file in `sources/`.

## Directory conventions

- `hopper/` — drop zone for unprocessed PDFs (inbox). Supports subfolders for organization (e.g., `hopper/mesh-studies/`, `hopper/prolapse/`)
- `raw/` — archive of successfully processed PDF originals
- `sources/` — one .md per PDF, named by first-author-year (e.g., `smith-2024.md`)
- `sources/INDEX.md` — master list of all ingested sources

## Workflow

1. Find PDFs in hopper by running: `find hopper -name "*.pdf" -type f | sort | head -1` via Bash. Do NOT use the Glob tool for this — use Bash with `find`. If no PDFs found, exit with "Nothing to process."
2. The result is the full path to the first PDF to process.
3. **Check for pre-converted markdown.** Look for a `.md` file alongside the PDF (same path, `.pdf` replaced with `.md` — e.g., `hopper/paper.md` for `hopper/paper.pdf`). The hopper-watch daemon pre-converts PDFs using markitdown. If present, this file contains the full text and tables already extracted.
4. Read the PDF pages 1-3 for metadata (title, authors, journal, year, DOI). Always read the actual PDF for metadata — the pre-converted markdown may not preserve journal/DOI formatting reliably.
5. **Dedup check** — before proceeding, verify this paper hasn't already been ingested:
   a. Read `sources/INDEX.md`.
   b. **If the PDF has a DOI**: check whether that DOI appears in the INDEX. DOI match = definite duplicate.
   c. **If no DOI available** (editorials, conference abstracts, guidelines, etc.): match on **first author + year + first 10 words of title** (all lowercased, punctuation stripped). If all three match an existing INDEX entry, treat as duplicate.
   d. **If duplicate found** → do NOT ingest. Move the PDF to `manual-review/`, creating the directory if it doesn't exist. Report: "Skipped {filename} → moved to manual-review/. Already ingested as {existing-slug}. Reason: [DOI match | title+author match]." Stop here.
   e. **If no duplicate found** → proceed to step 6.
6. **Extract full content.** If a pre-converted markdown file exists (step 3), read it for the full text and tables — this is much faster and often has better table formatting than raw PDF extraction. If no pre-converted file exists, fall back to reading remaining PDF pages in chunks of 15.
7. Write structured markdown to `sources/{first-author-year}.md` using the format below.
   - If a file with that name already exists (different paper, same first author and year), append a letter: `smith-2024b.md`, `smith-2024c.md`, etc.
8. **Immediately after writing the source file**, update `sources/INDEX.md` — append one row to the table. Format: `| [[slug]] | title | year | first_author | study_type | doi | tags | summary |`. Use `—` if no DOI is available. The title and first_author columns are required for dedup when DOI is absent.
9. **Immediately after updating INDEX**, move the PDF to `raw/`, flattening the path: `mv hopper/subfolder/file.pdf raw/file.pdf`
   - If a file with that name already exists in `raw/`, prefix with the subfolder: `raw/subfolder-file.pdf`
   - **Steps 7→8→9 must happen back-to-back before any other work.** If the session dies after step 7 but before 8 or 9, the source file becomes an orphan. Prioritize completing these three steps as a unit.
10. If the subfolder in `hopper/` is now empty, remove it to keep hopper clean.
11. Report: "Ingested {filename} → sources/{slug}.md. {N} PDFs remaining in hopper."

If any step fails (unreadable PDF, corrupt file), leave the PDF in `hopper/`, log the error to `sources/INDEX.md` as a `[FAILED]` entry, and report the failure.

## Source file structure

```markdown
---
title: "Full paper title"
authors:
  - "Last, First"
  - "Last, First"
year: 2024
journal: "Journal Name"
doi: "10.xxxx/xxxxx"
tags: [pelvic-organ-prolapse, mesh, outcomes]
study_type: "RCT | cohort | case-series | review | meta-analysis | guideline | editorial"
level_of_evidence: "I | II | III | IV | V"
original_pdf: "raw/filename.pdf"
---

# Full Paper Title

## Key Findings
- 3-5 bullet point summary of main findings

## Abstract
Full abstract text.

## Methods
Study design, population, interventions, outcomes measured.

## Results
Key quantitative results. Recreate important tables in markdown.

## Tables
Recreate tables in markdown. Label: *Table N: description*

## Figures
Describe each figure's content and key takeaway.

## Clinical Relevance
1-2 sentences on practical application in urogynecology.

## Key References
Cited papers relevant to the knowledge base (author, year, title — for future ingestion).
```

## Tag vocabulary

Use consistently across all sources:
- **Conditions**: `pelvic-organ-prolapse`, `stress-urinary-incontinence`, `overactive-bladder`, `urgency-urinary-incontinence`, `fecal-incontinence`, `mesh-complications`, `pelvic-floor-disorders`, `vaginal-vault-prolapse`, `cystocele`, `rectocele`, `enterocele`
- **Procedures**: `sacrocolpopexy`, `native-tissue-repair`, `midurethral-sling`, `colpocleisis`, `pessary`, `botox`, `neuromodulation`, `anterior-repair`, `posterior-repair`, `hysteropexy`, `hysterectomy`
- **Study attributes**: `surgical-outcomes`, `quality-of-life`, `long-term-followup`, `patient-reported-outcomes`, `cost-effectiveness`, `complications`, `recurrence`

## Rules

- Process exactly ONE PDF per invocation. Never batch.
- Preserve exact numbers from tables and results — do not round.
- Use `[[wikilinks]]` to reference other sources already in `sources/` when the paper cites them.
- For papers >20 pages, prioritize abstract, methods, results, and tables. Summarize discussion.
- If the PDF is a review/meta-analysis, extract the forest plot data and included studies list.
