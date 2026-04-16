"""Token server for URPS Voice Quiz — mints OpenAI Realtime ephemeral keys."""

import fcntl
import json
import os
import sys
import urllib.error
import urllib.request
from datetime import datetime, timezone
from http.server import HTTPServer, SimpleHTTPRequestHandler
from urllib.parse import parse_qs, urlparse

from dotenv import load_dotenv

from case_loader import build_system_prompt, load_cases

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
LOCK_FILE = os.path.join(BASE_DIR, ".server.lock")

load_dotenv(os.path.join(BASE_DIR, ".env"))

OPENAI_API_KEY = os.environ.get("OPENAI_API_KEY", "")


def acquire_lock():
    """Acquire exclusive file lock to prevent duplicate server instances."""
    lock_fh = open(LOCK_FILE, "w")
    try:
        fcntl.flock(lock_fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        print("ERROR: Another server instance is already running.", file=sys.stderr)
        sys.exit(1)
    lock_fh.write(str(os.getpid()))
    lock_fh.flush()
    return lock_fh  # Keep open so lock persists


def mint_ephemeral_token(category):
    """Load cases, build system prompt, and mint an OpenAI Realtime ephemeral token."""
    cases = load_cases(category, sample=True, max_cases=8)
    prompt = build_system_prompt(cases, category)
    cases_loaded = [c["id"] for c in cases]

    body = json.dumps({
        "session": {
            "type": "realtime",
            "model": "gpt-realtime",
            "audio": {
                "input": {
                    "transcription": {"model": "gpt-4o-mini-transcribe"},
                },
                "output": {"voice": "ash"},
            },
            "instructions": prompt,
        }
    }).encode()

    req = urllib.request.Request(
        "https://api.openai.com/v1/realtime/client_secrets",
        data=body,
        headers={
            "Authorization": f"Bearer {OPENAI_API_KEY}",
            "Content-Type": "application/json",
        },
        method="POST",
    )

    resp = urllib.request.urlopen(req)
    data = json.loads(resp.read())
    token = data["value"]

    return {
        "token": token,
        "case_count": len(cases),
        "category": category,
        "cases_loaded": cases_loaded,
    }


SCORES_DIR = os.path.join(BASE_DIR, "scores")


def save_transcript(data):
    """Save a voice session transcript as Obsidian-compatible markdown."""
    session_id = data["session_id"]
    category = data["category"]
    transcript = data["transcript"]
    duration_seconds = data.get("duration_seconds", 0)
    cases_loaded = data.get("cases_loaded", [])
    status = data.get("status", "complete")

    os.makedirs(SCORES_DIR, exist_ok=True)

    date_str = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    lines = [
        "---",
        f"session_id: {session_id}",
        f"category: {category}",
        f"date: {date_str}",
        f"duration_seconds: {duration_seconds}",
        f"cases_loaded: [{', '.join(str(c) for c in cases_loaded)}]",
        f"status: {status}",
        "---",
        "",
        f"# Voice Quiz Session — {category}",
        "",
    ]

    for entry in transcript:
        role = entry.get("role", "unknown")
        text = entry.get("text", "")
        ts = entry.get("timestamp", 0)
        # Format timestamp as HH:MM:SS relative to session start
        total_secs = int(ts)
        h = total_secs // 3600
        m = (total_secs % 3600) // 60
        s = total_secs % 60
        ts_str = f"{h:02d}:{m:02d}:{s:02d}"

        if role == "examiner":
            lines.append(f"**[{ts_str}] Examiner:** {text}")
        elif role == "candidate":
            lines.append(f"**[{ts_str}] Candidate:** {text}")
        else:
            lines.append(f"**[{ts_str}] {role}:** {text}")
        lines.append("")

    filename = f"voice-{session_id}.md"
    filepath = os.path.join(SCORES_DIR, filename)

    with open(filepath, "w") as f:
        f.write("\n".join(lines))

    return {"ok": True, "path": f"scores/{filename}"}


class QuizHandler(SimpleHTTPRequestHandler):
    """HTTP handler: serves static files, /token, and /save-transcript endpoints."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=BASE_DIR, **kwargs)

    def do_GET(self):
        parsed = urlparse(self.path)

        if parsed.path == "/token":
            self._handle_token(parsed)
        else:
            super().do_GET()

    def do_POST(self):
        parsed = urlparse(self.path)

        if parsed.path == "/save-transcript":
            self._handle_save_transcript()
        else:
            self._json_error(404, "Not found")

    def _handle_token(self, parsed):
        if not OPENAI_API_KEY:
            self._json_error(500, "OPENAI_API_KEY not set in .env")
            return

        qs = parse_qs(parsed.query)
        category = qs.get("category", ["all"])[0]
        valid = ("prolapse", "incontinence", "nultd", "all")
        if category not in valid:
            self._json_error(400, f"Invalid category. Must be one of: {', '.join(valid)}")
            return

        try:
            result = mint_ephemeral_token(category)
            self._json_response(200, result)
        except urllib.error.HTTPError as e:
            err_body = e.read().decode(errors="replace")
            self._json_error(502, f"OpenAI API error {e.code}: {err_body}")
        except urllib.error.URLError as e:
            self._json_error(502, f"OpenAI connection error: {e.reason}")
        except Exception as e:
            self._json_error(500, f"Server error: {e}")

    def _handle_save_transcript(self):
        try:
            length = int(self.headers.get("Content-Length", 0))
            body = self.rfile.read(length)
            data = json.loads(body)
        except (json.JSONDecodeError, ValueError) as e:
            self._json_error(400, f"Invalid JSON: {e}")
            return

        required = ("session_id", "category", "transcript")
        missing = [k for k in required if k not in data]
        if missing:
            self._json_error(400, f"Missing required fields: {', '.join(missing)}")
            return

        if not isinstance(data["transcript"], list):
            self._json_error(400, "transcript must be an array")
            return

        try:
            result = save_transcript(data)
            self._json_response(200, result)
        except Exception as e:
            self._json_error(500, f"Server error: {e}")

    def _json_response(self, code, data):
        body = json.dumps(data).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _json_error(self, code, message):
        self._json_response(code, {"error": message})

    def log_message(self, fmt, *args):
        """Prefix log lines with [server]."""
        sys.stderr.write(f"[server] {fmt % args}\n")


def main():
    if not OPENAI_API_KEY:
        print("WARNING: OPENAI_API_KEY not set — /token will return errors.", file=sys.stderr)

    lock_fh = acquire_lock()  # noqa: F841 — must keep handle open

    server = HTTPServer(("127.0.0.1", 8080), QuizHandler)
    print(f"URPS Voice Quiz server listening on http://127.0.0.1:8080")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down.")
        server.server_close()


if __name__ == "__main__":
    main()
