#!/usr/bin/env python3
"""URPS Oral Board Practice Engine — Worker.

Polls Twilio for new recordings, downloads audio, transcribes via Whisper,
retrieves wiki context, and scores answers using Claude Code CLI.

Usage:
    python worker.py             # Process new recordings
    python worker.py --dry-run   # Use fixture data, no real API calls
"""

import argparse
import os
import re
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from dotenv import load_dotenv

# ─── Paths ──────────────────────────────────────────────────────
BASE_DIR = Path(__file__).resolve().parent
SCORES_DIR = BASE_DIR / "scores"
PROCESSED_FILE = SCORES_DIR / ".processed"
ENV_FILE = BASE_DIR / ".env"
WIKI_DIR = BASE_DIR.parent / "wiki"

# ─── Questions (must match index.html) ─────────────────────────
QUESTIONS = {
    "q1":  {"urps_id": "URP1.4", "heading": "Pelvic Organ Prolapse: Apical Surgical Management",
            "question_text": "Discuss your patient selection and counseling for sacrocolpopexy versus uterosacral ligament suspension."},
    "q2":  {"urps_id": "URP1.3", "heading": "Pelvic Organ Prolapse: Nonsurgical Management",
            "question_text": "A 72-year-old woman presents with symptomatic stage III pelvic organ prolapse. She prefers nonsurgical management."},
    "q3":  {"urps_id": "URP2.5", "heading": "Anorectal Disorders: Sphincteroplasty",
            "question_text": "A 38-year-old woman presents with fecal incontinence 6 months after a fourth-degree obstetric laceration repair."},
    "q4":  {"urps_id": "URP4.3", "heading": "Stress Urinary Incontinence: Treatment",
            "question_text": "Discuss your approach to the evaluation and management of recurrent stress urinary incontinence after a failed midurethral sling."},
    "q5":  {"urps_id": "URP4.4", "heading": "Overactive Bladder: Treatment",
            "question_text": "Describe your stepwise approach to managing refractory overactive bladder."},
    "q6":  {"urps_id": "URP5.3", "heading": "Neurogenic Bladder: Treatment",
            "question_text": "A 45-year-old woman with multiple sclerosis presents with urinary retention and recurrent UTIs."},
    "q7":  {"urps_id": "URP7.3", "heading": "Bladder Pain Syndrome: Treatment",
            "question_text": "Describe your multimodal approach to managing a patient with painful bladder syndrome/interstitial cystitis."},
    "q8":  {"urps_id": "URP8.2", "heading": "Urinary Tract Injury: Bladder Injury Management",
            "question_text": "During a laparoscopic hysterectomy, you identify a 2 cm cystotomy at the dome of the bladder."},
    "q9":  {"urps_id": "URP9.1", "heading": "Congenital Anomalies of the Female Urogenital System",
            "question_text": "A 16-year-old presents with primary amenorrhea and cyclic pelvic pain."},
    "q10": {"urps_id": "URP1.2", "heading": "Pelvic Organ Prolapse: Diagnosis and Examination",
            "question_text": "Describe the components of the POP-Q examination system."},
}

# ─── URPS → wiki category mapping ─────────────────────────────
URPS_CATEGORY_MAP: dict[str, list[str]] = {
    "URP1": ["procedures", "anatomy", "conditions"],
    "URP2": ["conditions", "procedures"],
    "URP3": ["conditions", "diagnostics"],
    "URP4": ["conditions", "procedures", "pharmacology"],
    "URP5": ["conditions", "diagnostics"],
    "URP6": ["conditions", "diagnostics"],
    "URP7": ["conditions", "pharmacology"],
    "URP8": ["procedures"],
    "URP9": ["procedures", "conditions"],
}

# Max wiki context budget in words (~8000 tokens ≈ 6000 words)
WIKI_CONTEXT_MAX_WORDS = 6000

# ─── Load env ───────────────────────────────────────────────────
load_dotenv(ENV_FILE)

TWILIO_ACCOUNT_SID = os.getenv("TWILIO_ACCOUNT_SID", "")
TWILIO_AUTH_TOKEN = os.getenv("TWILIO_AUTH_TOKEN", "")
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "")
SYNC_SERVICE_SID = os.getenv("SYNC_SERVICE_SID", "")


def get_processed_sids() -> set[str]:
    """Return set of already-processed recording SIDs."""
    if not PROCESSED_FILE.exists():
        return set()
    return {
        line.strip()
        for line in PROCESSED_FILE.read_text().splitlines()
        if line.strip()
    }


def mark_processed(recording_sid: str) -> None:
    """Append a recording SID to the processed list."""
    SCORES_DIR.mkdir(parents=True, exist_ok=True)
    with open(PROCESSED_FILE, "a") as f:
        f.write(recording_sid + "\n")


def extract_attempt_id(recording) -> str | None:
    """Extract attempt_id from the recording's status callback URL."""
    callback_url = getattr(recording, "status_callback", None) or ""
    if not callback_url:
        return None
    parsed = urlparse(callback_url)
    params = parse_qs(parsed.query)
    ids = params.get("attempt_id", [])
    return ids[0] if ids else None


def fetch_new_recordings(client) -> list:
    """Fetch recordings from Twilio, filtering out already-processed ones."""
    processed = get_processed_sids()
    recordings = client.recordings.list(limit=50)
    # Sort by date_created descending (most recent first)
    recordings.sort(key=lambda r: r.date_created, reverse=True)

    new_recordings = []
    for rec in recordings:
        if rec.sid not in processed:
            new_recordings.append(rec)
    return new_recordings


def download_recording(client, recording, tmp_dir: str) -> str:
    """Download a recording's audio file to tmp_dir. Returns the file path."""
    # Twilio recording media URL
    uri = f"https://api.twilio.com/2010-04-01/Accounts/{TWILIO_ACCOUNT_SID}/Recordings/{recording.sid}.wav"

    import requests

    resp = requests.get(uri, auth=(TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN))
    resp.raise_for_status()

    file_path = os.path.join(tmp_dir, f"{recording.sid}.wav")
    with open(file_path, "wb") as f:
        f.write(resp.content)

    print(f"  Downloaded {recording.sid} → {file_path} ({len(resp.content)} bytes)")
    return file_path


def transcribe_audio(audio_path: str, question_text: str) -> str | None:
    """Transcribe audio using OpenAI Whisper API.

    Uses the question text as a prompt to improve medical terminology accuracy.
    Returns the transcription text, or None if the recording is too short/silent.
    """
    from openai import OpenAI

    client = OpenAI(api_key=OPENAI_API_KEY)

    with open(audio_path, "rb") as audio_file:
        transcription = client.audio.transcriptions.create(
            model="whisper-1",
            file=audio_file,
            prompt=question_text,
        )

    text = transcription.text.strip()
    word_count = len(text.split())

    if word_count < 10:
        print(f"  WARNING: Transcription too short ({word_count} words) — skipping.")
        return None

    print(f"  Transcribed: {word_count} words")
    return text


def lookup_question_from_sync(client, attempt_id: str) -> dict | None:
    """Look up the staged question data from Twilio Sync by attempt_id.

    Returns dict with question_id, heading, question_text, urps_id or None.
    Falls back to local QUESTIONS dict if Sync lookup fails.
    """
    if not SYNC_SERVICE_SID:
        return None
    try:
        doc = (
            client.sync.v1
            .services(SYNC_SERVICE_SID)
            .documents(attempt_id)
            .fetch()
        )
        data = doc.data
        question_id = data.get("question_id", "")
        # Enrich with local question data for URPS ID
        local = QUESTIONS.get(question_id, {})
        return {
            "question_id": question_id,
            "heading": data.get("heading", ""),
            "question_text": data.get("question_text", ""),
            "urps_id": local.get("urps_id", ""),
        }
    except Exception as e:
        print(f"  WARNING: Sync lookup failed for {attempt_id}: {e}")
        return None


def parse_category_concepts(category_path: Path) -> list[dict[str, str]]:
    """Parse a wiki category .md file, extracting concept slugs and display names.

    Category files use markdown table rows like:
        | [[slug|Display Name]] | 3 | Summary text |
    """
    concepts = []
    text = category_path.read_text()
    # Match [[slug|Display Name]] or [[slug\|Display Name]] (Obsidian escapes | in tables)
    for match in re.finditer(r"\[\[([^\]|\\]+?)(?:\\?\|([^\]]+?))?\]\]", text):
        slug = match.group(1)
        display = match.group(2) or slug
        concepts.append({"slug": slug, "display": display})
    return concepts


def score_concept_relevance(concept_display: str, question_text: str) -> int:
    """Score how relevant a concept is to a question based on keyword overlap."""
    # Normalize both strings to lowercase words
    concept_words = set(concept_display.lower().replace("-", " ").split())
    question_words = set(question_text.lower().split())
    # Remove short/common words
    stopwords = {"a", "an", "the", "and", "or", "of", "for", "in", "to", "is",
                 "with", "on", "by", "at", "from", "as", "your", "you", "how",
                 "do", "does", "what", "when", "this", "that", "her", "his",
                 "she", "he", "are", "was", "were", "be", "been", "being",
                 "have", "has", "had", "not", "but", "if", "its", "it"}
    concept_words -= stopwords
    question_words -= stopwords
    return len(concept_words & question_words)


def retrieve_wiki_context(urps_id: str, question_text: str) -> str:
    """Retrieve relevant wiki context for a question.

    Maps the URPS category to wiki categories, finds relevant concept articles
    by keyword matching, reads them, and returns combined text within budget.
    Wiki directory is READ-ONLY — this function only reads.
    """
    # Extract the URP prefix (e.g., "URP1" from "URP1.4")
    urps_prefix = urps_id.split(".")[0] if "." in urps_id else urps_id
    wiki_categories = URPS_CATEGORY_MAP.get(urps_prefix, [])

    if not wiki_categories:
        print(f"  WARNING: No wiki category mapping for {urps_prefix}")
        return ""

    if not WIKI_DIR.exists():
        print(f"  WARNING: Wiki directory not found at {WIKI_DIR}")
        return ""

    # Collect all concepts from relevant categories
    all_concepts: list[dict[str, str]] = []
    seen_slugs: set[str] = set()
    for cat_name in wiki_categories:
        cat_path = WIKI_DIR / "categories" / f"{cat_name}.md"
        if not cat_path.exists():
            print(f"  WARNING: Category file not found: {cat_path.name}")
            continue
        for concept in parse_category_concepts(cat_path):
            if concept["slug"] not in seen_slugs:
                seen_slugs.add(concept["slug"])
                all_concepts.append(concept)

    if not all_concepts:
        print("  WARNING: No concepts found in relevant wiki categories")
        return ""

    # Score and rank concepts by relevance to the question
    scored = []
    for concept in all_concepts:
        score = score_concept_relevance(concept["display"], question_text)
        # Also check slug words
        slug_score = score_concept_relevance(concept["slug"], question_text)
        scored.append((max(score, slug_score), concept))

    scored.sort(key=lambda x: x[0], reverse=True)

    # Select top 3-5 concepts (at least 3 if available, up to 5 with nonzero score)
    selected = []
    for score, concept in scored:
        if len(selected) >= 5:
            break
        if len(selected) >= 3 and score == 0:
            break
        selected.append(concept)

    if not selected:
        print("  WARNING: No relevant wiki concepts found for this question")
        return ""

    # Read selected concept articles, staying within word budget
    context_parts = []
    total_words = 0
    for concept in selected:
        article_path = WIKI_DIR / "concepts" / f"{concept['slug']}.md"
        if not article_path.exists():
            continue
        content = article_path.read_text()
        word_count = len(content.split())
        if total_words + word_count > WIKI_CONTEXT_MAX_WORDS and context_parts:
            # Budget exceeded — stop adding more
            break
        context_parts.append(f"## {concept['display']}\n\n{content}")
        total_words += word_count

    if not context_parts:
        print("  WARNING: No wiki concept articles could be read")
        return ""

    context = "\n\n---\n\n".join(context_parts)
    print(f"  Wiki context: {len(context_parts)} articles, ~{total_words} words")
    return context


def build_scoring_prompt(
    question_text: str,
    heading: str,
    urps_id: str,
    transcription: str,
    wiki_context: str,
) -> str:
    """Build the prompt sent to Claude Code CLI for examiner-style scoring."""
    context_block = wiki_context if wiki_context else "(No wiki context available for this topic.)"
    return f"""You are a URPS (Urogynecology Recertification and Proficiency Standards) oral board examiner.
A candidate has answered the following question out loud. Their spoken answer was transcribed below.

## Question
**{urps_id}: {heading}**

{question_text}

## Candidate's Answer (transcribed from audio)
{transcription}

## Reference Material from Knowledge Base
{context_block}

## Instructions
Score and evaluate this answer as a URPS oral board examiner would. Provide structured feedback with these sections:

### Overall Assessment
One paragraph summary of the candidate's performance.

### Completeness (1-5)
Did the candidate address all key aspects of the question? List specific topics that were covered and any that were missed.

### Accuracy (1-5)
Were the clinical details and recommendations correct? Note any inaccuracies.

### Clinical Reasoning (1-5)
Did the candidate demonstrate sound clinical decision-making and a logical approach?

### Use of Evidence (1-5)
Did the candidate reference evidence-based guidelines, outcomes data, or key studies?

### Areas for Improvement
Specific, actionable feedback on what the candidate should study or practice.

### Key Points Missed
Bullet list of important topics or details the candidate did not address.

IMPORTANT: Only reference information from the Reference Material above. If the reference material does not cover a topic relevant to the question, say "insufficient source material to evaluate this aspect" rather than fabricating information. Never invent trial names, study acronyms, or statistics."""


def score_with_claude(prompt: str) -> str:
    """Invoke the claude CLI to score an answer. Returns Claude's response text."""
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
    return result.stdout.strip()


def write_score_file(
    question_id: str,
    recording_sid: str,
    question_text: str,
    heading: str,
    urps_id: str,
    attempt_id: str | None,
    transcription: str,
    feedback: str,
) -> Path:
    """Write the examiner feedback to scores/{question_id}-{recording_sid}.md."""
    SCORES_DIR.mkdir(parents=True, exist_ok=True)
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    filename = f"{question_id}-{recording_sid}.md"
    filepath = SCORES_DIR / filename

    content = f"""---
question_id: {question_id}
recording_sid: {recording_sid}
attempt_id: {attempt_id or "unknown"}
urps_id: {urps_id}
date: {now}
---

# {urps_id}: {heading}

## Question
{question_text}

## Candidate's Answer (transcribed)
{transcription}

## Examiner Feedback
{feedback}
"""
    filepath.write_text(content)
    print(f"  Score written to {filepath.name}")
    return filepath


def run(dry_run: bool = False) -> None:
    """Main worker loop: poll, download, transcribe, retrieve context, and score."""
    if dry_run:
        print("[DRY RUN] Using fixture data — no Twilio API calls.")
        print("[DRY RUN] Found 1 new recording (fixture)")
        print("[DRY RUN] Recording SID: RE_fixture_001")
        print("[DRY RUN] Attempt ID: 00000000-0000-4000-8000-000000000001")
        print("[DRY RUN] Download skipped (fixture mode)")
        fixture_transcription = (
            "For sacrocolpopexy versus uterosacral ligament suspension, "
            "I consider several patient factors. Sacrocolpopexy is my preferred "
            "approach for younger, sexually active patients with significant "
            "apical prolapse. The procedure offers superior long-term anatomical "
            "outcomes with durability rates above 90 percent at five years. "
            "However, it requires general anesthesia and carries risks of mesh "
            "exposure and sacral hemorrhage. For uterosacral ligament suspension, "
            "I favor this in patients who prefer a native tissue repair or have "
            "contraindications to mesh. The vaginal approach offers shorter "
            "operative time and recovery but has a notable risk of ureteral kinking "
            "requiring intraoperative cystoscopy."
        )
        print(f"[DRY RUN] Transcription: {len(fixture_transcription.split())} words")
        print(f"[DRY RUN] '{fixture_transcription[:80]}...'")
        # Wiki context retrieval (uses real wiki files even in dry-run)
        fixture_urps_id = "URP1.4"
        fixture_question = (
            "Discuss your patient selection and counseling for sacrocolpopexy "
            "versus uterosacral ligament suspension."
        )
        print(f"[DRY RUN] Retrieving wiki context for {fixture_urps_id}...")
        wiki_context = retrieve_wiki_context(fixture_urps_id, fixture_question)
        if wiki_context:
            print(f"[DRY RUN] Wiki context retrieved: ~{len(wiki_context.split())} words")
        else:
            print("[DRY RUN] WARNING: No wiki context available")
        # ── Claude Code scoring ──
        fixture_heading = "Pelvic Organ Prolapse: Apical Surgical Management"
        fixture_question_id = "q1"
        fixture_recording_sid = "RE_fixture_001"
        fixture_attempt_id = "00000000-0000-4000-8000-000000000001"

        print("[DRY RUN] Building scoring prompt...")
        prompt = build_scoring_prompt(
            question_text=fixture_question,
            heading=fixture_heading,
            urps_id=fixture_urps_id,
            transcription=fixture_transcription,
            wiki_context=wiki_context,
        )
        print(f"[DRY RUN] Prompt length: ~{len(prompt.split())} words")

        print("[DRY RUN] Invoking claude CLI for scoring...")
        try:
            feedback = score_with_claude(prompt)
            print(f"[DRY RUN] Claude response: ~{len(feedback.split())} words")
        except Exception as e:
            print(f"[DRY RUN] ERROR from claude CLI: {e}")
            return

        score_path = write_score_file(
            question_id=fixture_question_id,
            recording_sid=fixture_recording_sid,
            question_text=fixture_question,
            heading=fixture_heading,
            urps_id=fixture_urps_id,
            attempt_id=fixture_attempt_id,
            transcription=fixture_transcription,
            feedback=feedback,
        )
        print(f"[DRY RUN] Score file: {score_path}")
        print("[DRY RUN] V1-008 scoring pipeline complete.")
        return

    # Validate credentials
    if not TWILIO_ACCOUNT_SID or not TWILIO_AUTH_TOKEN:
        print("ERROR: TWILIO_ACCOUNT_SID and TWILIO_AUTH_TOKEN must be set in .env")
        sys.exit(1)
    if not OPENAI_API_KEY:
        print("ERROR: OPENAI_API_KEY must be set in .env")
        sys.exit(1)

    from twilio.rest import Client

    client = Client(TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN)

    print("Polling Twilio for new recordings...")
    new_recordings = fetch_new_recordings(client)

    if not new_recordings:
        print("No new recordings found. Nothing to do.")
        return

    print(f"Found {len(new_recordings)} new recording(s).")

    with tempfile.TemporaryDirectory(prefix="urps_") as tmp_dir:
        for rec in new_recordings:
            attempt_id = extract_attempt_id(rec)
            print(f"\nProcessing recording {rec.sid}")
            print(f"  Date: {rec.date_created}")
            print(f"  Duration: {rec.duration}s")
            print(f"  Attempt ID: {attempt_id or 'unknown'}")

            try:
                audio_path = download_recording(client, rec, tmp_dir)
            except Exception as e:
                print(f"  ERROR downloading {rec.sid}: {e}")
                continue

            # ── Transcribe via Whisper ──
            # Use the question heading as context for medical term accuracy
            question_context = f"URPS oral board question. Attempt ID: {attempt_id or 'unknown'}"
            try:
                transcription = transcribe_audio(audio_path, question_context)
            except Exception as e:
                print(f"  ERROR transcribing {rec.sid}: {e}")
                continue

            if transcription is None:
                # Too short / silent — skip but mark processed to avoid re-polling
                mark_processed(rec.sid)
                print(f"  Marked {rec.sid} as processed (skipped — too short).")
                continue

            # ── Look up question data ──
            question_data = None
            if attempt_id:
                question_data = lookup_question_from_sync(client, attempt_id)
            if question_data:
                urps_id = question_data["urps_id"]
                full_question = question_data["question_text"]
                print(f"  Question: {question_data['question_id']} ({urps_id})")
            else:
                urps_id = ""
                full_question = question_context
                print("  WARNING: Could not identify question — using generic context")

            # ── Wiki context retrieval ──
            if urps_id:
                wiki_context = retrieve_wiki_context(urps_id, full_question)
            else:
                wiki_context = ""
            if not wiki_context:
                print("  WARNING: Proceeding with reduced context (no wiki articles)")

            # ── Score with Claude Code CLI ──
            question_id = question_data["question_id"] if question_data else "unknown"
            heading = question_data["heading"] if question_data else "Unknown"

            print("  Scoring with Claude Code CLI...")
            prompt = build_scoring_prompt(
                question_text=full_question,
                heading=heading,
                urps_id=urps_id,
                transcription=transcription,
                wiki_context=wiki_context,
            )

            try:
                feedback = score_with_claude(prompt)
                print(f"  Claude response: ~{len(feedback.split())} words")
            except Exception as e:
                print(f"  ERROR scoring {rec.sid}: {e}")
                continue

            write_score_file(
                question_id=question_id,
                recording_sid=rec.sid,
                question_text=full_question,
                heading=heading,
                urps_id=urps_id,
                attempt_id=attempt_id,
                transcription=transcription,
                feedback=feedback,
            )

            mark_processed(rec.sid)
            print(f"  Marked {rec.sid} as processed.")

    print("\nDone.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="URPS Practice Engine Worker")
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Use fixture data instead of real API calls",
    )
    args = parser.parse_args()
    run(dry_run=args.dry_run)
