"""Token server for URPS Voice Quiz — mints OpenAI Realtime ephemeral keys."""

import fcntl
import json
import os
import sys
import urllib.error
import urllib.request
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


class QuizHandler(SimpleHTTPRequestHandler):
    """HTTP handler: serves static files and the /token endpoint."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=BASE_DIR, **kwargs)

    def do_GET(self):
        parsed = urlparse(self.path)

        if parsed.path == "/token":
            self._handle_token(parsed)
        else:
            super().do_GET()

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
