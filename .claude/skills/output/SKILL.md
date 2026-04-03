---
name: output
description: "Render wiki content into presentation formats: Marp slides, summary reports, comparison tables, or matplotlib visualizations. Use when the user says 'make slides', 'create a report', 'comparison table', 'visualize', 'output as slides', 'summarize for presentation', or wants wiki content in a specific deliverable format. Saves to outputs/ for Obsidian viewing."
---

# Output

Render wiki content into specific deliverable formats.

## Supported formats

### Marp slides
For presentations. Write to `outputs/slides-{topic}-YYYY-MM-DD.md`.

```markdown
---
marp: true
theme: default
paginate: true
---

# Slide Title

---

## Slide 2 Title

- Bullet points
- With [[source]] citations

---

<!-- _class: split -->

| Left | Right |
|------|-------|
| data | data  |
```

### Summary report
Narrative synthesis of a topic. Write to `outputs/report-{topic}-YYYY-MM-DD.md`.

### Comparison table
Side-by-side comparison of procedures, outcomes, etc. Write to `outputs/comparison-{topic}-YYYY-MM-DD.md`.

### Visualization
Python matplotlib charts saved as PNG in `outputs/`. Embed in a companion .md file with `![[filename.png]]` for Obsidian viewing.

```python
# Save to outputs/viz-{topic}-YYYY-MM-DD.png
import matplotlib.pyplot as plt
# ... generate chart ...
plt.savefig('outputs/viz-{topic}-YYYY-MM-DD.png', dpi=150, bbox_inches='tight')
```

## Workflow

1. Ask user what format and topic (if not specified).
2. Read `wiki/INDEX.md`, identify relevant concepts and sources.
3. Read only the files needed for the requested output.
4. Generate the output in the requested format.
5. Save to `outputs/`.
6. Ask user: "File this back into wiki/ for future reference?"

## Rules

- All claims must cite `[[sources]]`.
- Keep slides concise: max 7 bullets per slide, max 20 slides per deck.
- For visualizations, use data directly from source files — never fabricate data points.
- Outputs should be viewable in Obsidian without additional tooling (except Marp plugin for slide preview).
