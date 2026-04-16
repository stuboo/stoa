#!/usr/bin/env python3
"""Post-session evaluation of URPS voice quiz transcripts using Claude Code CLI.

Usage:
    python evaluate.py scores/voice-XXXXX.md
"""

import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

from case_loader import load_cases

BASE_DIR = Path(__file__).resolve().parent
SCORES_DIR = BASE_DIR / "scores"


def parse_transcript(filepath: Path) -> dict:
    """Parse a voice transcript markdown file.

    Returns dict with keys: session_id, category, date, duration_seconds,
    cases_loaded, status, transcript_text.
    """
    text = filepath.read_text(encoding="utf-8")

    # Split YAML frontmatter from body
    parts = text.split("---", 2)
    if len(parts) < 3:
        raise ValueError(f"No YAML frontmatter found in {filepath}")

    frontmatter = parts[1].strip()
    body = parts[2].strip()

    meta = {}
    for line in frontmatter.splitlines():
        if ":" in line:
            key, _, val = line.partition(":")
            key = key.strip()
            val = val.strip()
            meta[key] = val

    # Parse cases_loaded list from YAML (inline list format)
    cases_loaded = []
    cases_raw = meta.get("cases_loaded", "")
    if cases_raw.startswith("[") and cases_raw.endswith("]"):
        inner = cases_raw[1:-1]
        cases_loaded = [c.strip().strip("'\"") for c in inner.split(",") if c.strip()]
    elif cases_raw:
        cases_loaded = [c.strip().strip("'\"") for c in cases_raw.split(",") if c.strip()]

    return {
        "session_id": meta.get("session_id", ""),
        "category": meta.get("category", ""),
        "date": meta.get("date", ""),
        "duration_seconds": meta.get("duration_seconds", "0"),
        "cases_loaded": cases_loaded,
        "status": meta.get("status", "complete"),
        "transcript_text": body,
    }


def load_rubric_cases(cases_loaded: list[str]) -> list[dict]:
    """Load full case data for the cases discussed in the session."""
    all_cases = load_cases("all", sample=False)
    case_map = {c["id"]: c for c in all_cases}
    matched = []
    for cid in cases_loaded:
        if cid in case_map:
            matched.append(case_map[cid])
        else:
            print(f"  Warning: case {cid} not found in annotated CSVs")
    return matched


def build_evaluation_prompt(transcript_text: str, rubric_cases: list[dict]) -> str:
    """Build the evaluation prompt for Claude."""
    rubric_block = ""
    for case in rubric_cases:
        rubric_block += f"\n### Case {case['id']} — {case['diagnosis']}\n"
        rubric_block += f"Treatment: {case['treatment']}\n"
        rubric_block += f"Outcome: {case['status']}\n"
        if case.get("hospital_nights"):
            rubric_block += f"Hospital nights/visits: {case['hospital_nights']}\n"
        rubric_block += f"\n**Standard of Care Notes:**\n{case['soc_notes']}\n"
        rubric_block += f"\n**Expected Examiner Probes:**\n{case['examiner_probes']}\n"
        rubric_block += f"\n**What-If Scenarios:**\n{case['what_if']}\n"

    if not rubric_block:
        rubric_block = "(No rubric cases matched.)"

    return f"""You are a URPS (Urogynecology Recertification and Proficiency Standards) oral board examiner evaluating a recorded practice session.

## Session Transcript
{transcript_text}

## Per-Case Rubric
{rubric_block}

## Instructions
Evaluate the candidate's performance in this voice practice session. For EACH case that was discussed in the transcript, provide:

### Case [ID] — [Diagnosis]
- **Completeness (1-5):** Did the candidate address all key aspects? List what was covered and what was missed.
- **Accuracy (1-5):** Were clinical details and recommendations correct? Note inaccuracies.
- **Clinical Reasoning (1-5):** Did the candidate demonstrate sound decision-making?
- **Evidence Awareness (1-5):** Did the candidate show knowledge of the evidence base? Examiners do NOT expect candidates to cite specific study names or exact percentages from memory. Flag only claims that are factually inaccurate or wildly off.

### Overall Session Assessment
- **Strengths:** What the candidate did well across all cases.
- **Critical Gaps to Study:** Specific knowledge gaps that need attention.
- **Topics to Review:** Concrete study recommendations.

IMPORTANT: Only reference information from the Per-Case Rubric above. If the rubric does not cover a topic, say "insufficient source material to evaluate this aspect" rather than fabricating information. Never invent trial names, study acronyms, or statistics."""


def evaluate_transcript(filepath: Path) -> Path:
    """Parse transcript, load rubric, score with Claude, save evaluation."""
    print(f"Evaluating: {filepath.name}")

    data = parse_transcript(filepath)
    session_id = data["session_id"]
    category = data["category"]
    cases_loaded = data["cases_loaded"]

    if not cases_loaded:
        print("  Warning: No cases_loaded in frontmatter — evaluation may be limited")

    print(f"  Session: {session_id} | Category: {category} | Cases: {len(cases_loaded)}")

    # Load rubric cases
    rubric_cases = load_rubric_cases(cases_loaded)
    print(f"  Matched {len(rubric_cases)} rubric cases from annotated CSVs")

    # Build prompt and score
    prompt = build_evaluation_prompt(data["transcript_text"], rubric_cases)
    print("  Scoring with Claude (this may take a minute)...")

    result = subprocess.run(
        ["claude", "-p", "--model", "sonnet", prompt],
        capture_output=True,
        text=True,
        timeout=180,
    )
    if result.returncode != 0:
        raise RuntimeError(
            f"claude CLI exited with code {result.returncode}: {result.stderr.strip()}"
        )
    feedback = result.stdout.strip()

    # Write evaluation file
    SCORES_DIR.mkdir(parents=True, exist_ok=True)
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    eval_path = SCORES_DIR / f"eval-{session_id}.md"

    cases_yaml = ", ".join(cases_loaded)
    content = f"""---
session_id: {session_id}
category: {category}
date: {now}
duration_seconds: {data['duration_seconds']}
cases_loaded: [{cases_yaml}]
type: evaluation
---

# Voice Session Evaluation — {category.title()}

**Session:** {session_id}
**Date:** {data['date']}
**Duration:** {data['duration_seconds']}s
**Cases:** {len(cases_loaded)}

## Evaluation
{feedback}
"""
    eval_path.write_text(content, encoding="utf-8")
    print(f"  Evaluation saved to {eval_path.name}")
    return eval_path


def main():
    if len(sys.argv) != 2:
        print("Usage: python evaluate.py scores/voice-XXXXX.md")
        sys.exit(1)

    transcript_arg = sys.argv[1]
    filepath = Path(transcript_arg)
    if not filepath.is_absolute():
        filepath = BASE_DIR / filepath

    if not filepath.exists():
        print(f"Error: Transcript file not found: {filepath}")
        sys.exit(1)

    eval_path = evaluate_transcript(filepath)
    print(f"\nDone. View evaluation:\n  {eval_path}")


if __name__ == "__main__":
    main()
