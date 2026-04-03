---
name: compile
description: "Incrementally build or update wiki/ from sources/. Use when the user says 'compile', 'build wiki', 'update wiki', or after a successful ingest. Processes only new or changed sources — does not re-read the entire wiki. Generates concept articles with [[wikilinks]], category indexes, and a master index for Obsidian."
---

# Compile

Incrementally update `wiki/` from new or changed sources.

## Directory conventions

- `sources/` — ingested paper markdown (input)
- `wiki/INDEX.md` — master index of all wiki articles
- `wiki/concepts/` — individual concept articles
- `wiki/categories/` — category index pages grouping related concepts

## Workflow

1. Read `sources/INDEX.md` to get the full source list.
2. Read `wiki/INDEX.md` (if exists) to get current wiki state.
3. Determine what's new: compare source list against wiki index's `sources_compiled` list at the bottom of `wiki/INDEX.md`.
4. For each uncompiled source (typically just one after an ingest):
   a. Read the source file.
   b. Extract concepts: conditions, procedures, findings, outcomes mentioned.
   c. For each concept:
      - If `wiki/concepts/{concept-slug}.md` exists → read it, append new evidence from this source, update frontmatter sources list.
      - If it doesn't exist → create it using the template below.
   d. Add `[[wikilinks]]` between related concepts.
5. Update category indexes in `wiki/categories/`.
6. Rebuild `wiki/INDEX.md` — add new articles, update the `sources_compiled` list.

## Concept article template

```markdown
---
title: "Concept Name"
aliases: ["alternative names", "abbreviations"]
category: "conditions | procedures | anatomy | diagnostics | outcomes | pharmacology"
related: ["[[Other Concept]]"]
sources: ["[[smith-2024]]"]
last_updated: YYYY-MM-DD
---

# Concept Name

## Overview
2-3 sentence definition and clinical significance.

## Evidence
Findings organized by source. Cite with [[wikilinks]].

### From [[smith-2024]]
- Specific finding with data

## Clinical Practice
Current guidelines and practical application.

## Open Questions
Areas of disagreement or insufficient evidence.

## See Also
- [[Related Concept]] — relationship description
```

## wiki/INDEX.md format

```markdown
# Urogynecology Knowledge Base

## Concepts

| Article | Category | Sources | Updated |
|---------|----------|---------|---------|
| [[Sacrocolpopexy]] | procedures | 3 | 2024-01-15 |
| [[Pelvic Organ Prolapse]] | conditions | 5 | 2024-01-15 |

## Categories
- [[procedures]] (N articles)
- [[conditions]] (N articles)

---
<!-- sources_compiled: smith-2024, jones-2023, ... -->
```

The `sources_compiled` HTML comment at the bottom tracks which sources have been compiled. This is the mechanism for incremental builds — only sources NOT in this list get processed.

## Rules

- **Bounded work**: Only process sources not yet in `sources_compiled`. Typically 1 after an ingest.
- **Read light**: Only read concept files you need to update, not the entire wiki.
- **No hallucination**: Every claim in a concept article must cite a `[[source]]`. If synthesizing across sources, cite all.
- **Conflict handling**: When sources disagree, present both with citations. Do not pick winners.
- **Wikilinks**: Every mention of another concept that exists in wiki/ must use `[[wikilinks]]`.
- **Idempotent**: Running compile twice with no new sources should change nothing.
