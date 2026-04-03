---
name: query
description: "Research questions against the urogynecology wiki knowledge base. Use when the user asks a clinical question, wants a literature summary, asks 'what does the evidence say about X', or wants to explore a topic. Reads wiki indexes and relevant articles, synthesizes answers, outputs as markdown in outputs/."
---

# Query

Research a question against the wiki and produce a structured answer.

## Workflow

1. Read `wiki/INDEX.md` to see all available concepts and categories.
2. Identify relevant concept articles from the index. Read those files.
3. If more detail is needed, follow `[[source]]` links to read specific source files.
4. Synthesize an answer with full citations.
5. Write to `outputs/query-YYYY-MM-DD-{slug}.md`.
6. Ask the user: "File this into wiki/concepts/ as a permanent article?" If yes, move/adapt it.

## Output format

```markdown
---
title: "Query: [Question]"
date: YYYY-MM-DD
type: query-result
sources_consulted: ["[[source1]]", "[[source2]]"]
concepts_consulted: ["[[concept1]]", "[[concept2]]"]
---

# [Question]

## Summary
2-3 sentence direct answer.

## Evidence
Detailed findings by theme, with [[wikilinks]] to sources and concepts.

## Strength of Evidence
Number of sources, study types, consistency, gaps.

## Clinical Bottom Line
Practical takeaway.

## Further Questions
What this analysis couldn't answer — potential new ingestions or research directions.
```

## Query strategies by type

- **Broad topic** → read category index, then relevant concept articles
- **Specific clinical question** → jump to concept articles, drill into sources for numbers
- **Comparison** (X vs Y) → find both concept articles, cross-reference shared sources
- **Quantitative** (rates, outcomes) → go to source files for exact data

## Rules

- Always cite with `[[wikilinks]]`.
- Distinguish evidence from opinion.
- Preserve exact numbers — never round.
- If the wiki can't answer the question, say what's missing and suggest papers to add to `hopper/`.
- Keep context bounded: read INDEX first, then only the files you need.
