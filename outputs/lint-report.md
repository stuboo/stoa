---
title: "Wiki Lint Report"
date: 2026-04-04
type: lint-report
---

# Wiki Health — 2026-04-04 (post-fix)

## Score: 9/10

## Stats
- Sources: 241 | Concepts: 208 | Categories: 7
- Links: 443 unique base targets, 0 broken | Tags: 338 unique
- Sources compiled: 241 / 241 (all compiled)
- Source frontmatter: 0 missing fields | Concept frontmatter: 0 missing fields
- Stubs: 0

## Critical (data integrity)
None.

## Warnings (quality)

### Singleton tags (169)
338 unique tags; 169 appear in only one source. Most are legitimate rare topics. No obvious typos remain after fixing `genitourinary-syndrome-menopause`, `ureter-injury`, and `urinary-tract-infections` in the prior pass.

## Suggestions (enhancement)

### Candidate concept articles
These tags appear in 3+ sources but lack a dedicated concept article:
- Consider `[[Urgency Urinary Incontinence]]` — distinct from OAB, has specific surgical/pharmacologic management
- Consider `[[Ischial Spine]]` anatomy article — referenced as landmark across multiple procedure articles

### Source for ingestion
- `Claerhout 2014` — cited in `presacral-space-anatomy.md` (sacrocolpopexy learning curve data) but never ingested. Consider adding to `hopper/`.

### Preventive improvements made this session
- Ingest skill: steps 6→7→8 (write source → update INDEX → move PDF) now marked as atomic unit
- hopper-watch.sh: added `recover_uncompiled()` function — runs at top of every drain cycle + hourly background check
- Lint skill: updated to read full frontmatter block, not just first 20 lines
