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
import sys
import tempfile
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from dotenv import load_dotenv

# ─── Paths ──────────────────────────────────────────────────────
BASE_DIR = Path(__file__).resolve().parent
SCORES_DIR = BASE_DIR / "scores"
PROCESSED_FILE = SCORES_DIR / ".processed"
ENV_FILE = BASE_DIR / ".env"

# ─── Load env ───────────────────────────────────────────────────
load_dotenv(ENV_FILE)

TWILIO_ACCOUNT_SID = os.getenv("TWILIO_ACCOUNT_SID", "")
TWILIO_AUTH_TOKEN = os.getenv("TWILIO_AUTH_TOKEN", "")
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "")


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


def run(dry_run: bool = False) -> None:
    """Main worker loop: poll, download, (future: transcribe + score)."""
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
        print("[DRY RUN] V1-006 transcription step complete.")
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

            # TODO: V1-007 will add wiki context retrieval here
            # TODO: V1-008 will add Claude Code scoring here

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
