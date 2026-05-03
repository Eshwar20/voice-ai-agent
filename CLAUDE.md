# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What This Project Does

A Python/FastAPI voice IVR (Interactive Voice Response) system for appliance repair scheduling. Incoming phone calls via Twilio are handled through a multi-turn conversation that identifies the caller's appliance type and zip code, then matches them with an available technician from a SQLite database.

## Running the App

```bash
# Install dependencies
pip install -r requirements.txt

# Run locally (port 8001)
uvicorn app.main:app --host 0.0.0.0 --port 8001

# Run with Docker Compose
docker-compose up

# Build Docker image
docker build -t voice-agent .
```

No test suite is configured. Use the built-in test endpoints during development:
- `GET /test/technicians` — list all seeded technicians
- `GET /test/find/{zip_code}/{appliance}` — test technician lookup (e.g. `/test/find/76101/washer`)

## Required Environment Variables

Create a `.env` file (excluded from git):
```
OPENAI_API_KEY=...
TWILIO_ACCOUNT_SID=...
TWILIO_AUTH_TOKEN=...
```

Loaded via `app/config.py` (Pydantic BaseSettings). Note: `OPENAI_API_KEY` is loaded but the OpenAI SDK is not currently called anywhere in the codebase.

## Architecture

**Call flow:**
1. Twilio sends a `POST /voice/incoming` webhook when a call arrives
2. App responds with TwiML that prompts the caller to describe their appliance issue
3. Twilio sends the transcribed speech to `POST /voice/process` as `SpeechResult`
4. `app/voice_handler.py::get_ai_response()` parses the speech, updates per-caller state, and returns a text response
5. `app/main.py` wraps the response in TwiML and returns it to Twilio (uses Amazon Polly Joanna voice)

**Conversation state** is kept in an in-memory dict (`conversation_state` in `voice_handler.py`) keyed by caller phone number. State is lost on restart and will not work across multiple instances.

**Technician matching** (`databse/db.py`) queries SQLite for technicians whose `service_areas` include the caller's zip code and whose `specialties` include the detected appliance type. Sample data covers Fort Worth, TX zip codes (76101–76177).

## Key Files

| File | Purpose |
|---|---|
| `app/main.py` | FastAPI app, all HTTP endpoints, TwiML generation |
| `app/voice_handler.py` | Conversation logic: appliance keyword detection, zip code extraction (regex), state machine, `find_technician()` call |
| `databse/db.py` | SQLite schema (`technicians`, `service_areas`, `availability`), seeding, and lookup query. Note the folder name is misspelled as `databse/` |
| `app/config.py` | Pydantic Settings — reads `.env` |

## Known Limitations

- **Database path is hardcoded** to `/app/technicians.db` (assumes Docker). Running locally writes the DB to the project root instead.
- **`databse/` folder name is misspelled** — do not rename without updating all imports.
- **`app/models.py` is empty** and unused.
- **OpenAI SDK is installed** but not called; the conversation responses are rule-based, not LLM-generated.
