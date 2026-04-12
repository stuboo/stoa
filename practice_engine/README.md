# URPS Oral Board Practice Engine

Voice-based oral board exam practice for URPS certification. Shows questions on a slide, records spoken answers via Twilio, transcribes with Whisper, and scores against the urogynecology wiki using Claude Code CLI.

## Setup

### 1. Environment variables

Copy `.env.example` to `.env` and fill in real values:

```bash
cp .env.example .env
```

Required variables:

| Variable | Used by | Description |
|----------|---------|-------------|
| `TWILIO_ACCOUNT_SID` | worker.py | Twilio account SID |
| `TWILIO_AUTH_TOKEN` | worker.py | Twilio auth token |
| `TWILIO_NUMBER` | index.html | Twilio phone number (tel: format) |
| `SYNC_SERVICE_SID` | stage.js, voice.js, worker.py | Twilio Sync service SID |
| `STAGE_URL` | index.html | Twilio Function URL for `/stage` |
| `AUTH_SECRET` | stage.js, index.html | Shared secret for staging auth |
| `ALLOWED_CALLER` | voice.js | Your phone number for caller validation |
| `OPENAI_API_KEY` | worker.py | OpenAI API key for Whisper transcription |

No `ANTHROPIC_API_KEY` needed — scoring uses `claude` CLI with a Claude Max plan.

### 2. Deploy Twilio Functions

Deploy the two functions in `twilio-functions/` to your Twilio Serverless service:

- **`/stage`** — `twilio-functions/stage.js` — Stages a question in Twilio Sync before each call
- **`/voice`** — `twilio-functions/voice.js` — Voice webhook that greets the caller and records the answer

Set `SYNC_SERVICE_SID`, `AUTH_SECRET`, and `ALLOWED_CALLER` as environment variables in your Twilio Function service.

Configure your Twilio phone number's Voice webhook to point to the `/voice` function URL.

### 3. Configure index.html

Edit the `CONFIG` object at the top of the `<script>` block in `index.html`:

```js
var CONFIG = {
  STAGE_URL: 'https://your-service.twil.io/stage',
  TWILIO_NUMBER: '+15551234567',
  AUTH_SECRET: 'your-shared-secret'
};
```

Open `index.html` directly in a browser (works from `file://` URLs on mobile Safari).

### 4. Run the worker

```bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
python worker.py
```

Use `--dry-run` to test the pipeline with fixture data (no real API calls):

```bash
python worker.py --dry-run
```

Score files are written to `scores/`.
