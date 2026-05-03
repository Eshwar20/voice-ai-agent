# Voice AI Agent — Home Appliance Repair

An AI-powered phone assistant that handles inbound repair calls. Callers describe their appliance problem, receive guided diagnostics, and book a technician — all through a natural voice conversation driven by GPT-4o.

---

## Tech Stack

| Layer | Technology |
|---|---|
| API server | FastAPI + Uvicorn |
| Voice / telephony | Twilio Programmable Voice (TwiML) |
| Text-to-speech | Amazon Polly (Joanna voice, via Twilio) |
| AI conversation | OpenAI GPT-4o (tool use) |
| Database | SQLite |
| Containerisation | Docker + Docker Compose |
| Local tunnel | ngrok (development) |

---

## How a Call Flows

```
Caller
  │
  ▼
Twilio  ──POST /voice/incoming──►  ngrok tunnel
                                        │
                                        ▼
                                   FastAPI (port 8001)
                                        │
                                   voice_handler.py
                                        │
                              ┌─────────┴─────────┐
                              ▼                   ▼
                         OpenAI GPT-4o       SQLite DB
                         (conversation)   (find / book tech)
                              │
                              ▼
                         TwiML response
                              │
                              ▼
                           Twilio
                              │
                              ▼
                        Caller hears Polly
```

1. **Incoming call** — Twilio hits `POST /voice/incoming`. The server returns a TwiML `<Gather>` that prompts the caller and collects their speech.
2. **Speech processing** — The transcript is posted to `POST /voice/process`. `voice_handler.get_ai_response()` appends it to that caller's message history and calls GPT-4o.
3. **Diagnostics** — GPT-4o asks targeted diagnostic questions over one or more turns, maintaining full conversation history per caller.
4. **Technician lookup** — When the caller is ready to schedule, GPT-4o calls the `find_technician` tool (backed by SQLite) with the caller's zip code and appliance type.
5. **Booking** — Once the caller confirms a time slot, GPT-4o calls the `book_appointment` tool, which writes the appointment row and marks that slot unavailable.
6. **Voice response** — Every GPT-4o reply is wrapped in TwiML `<Say voice="Polly.Joanna">` and read back to the caller.

---

## Environment Variables

Create a `.env` file in the project root:

```env
OPENAI_API_KEY=sk-...
TWILIO_ACCOUNT_SID=AC...
TWILIO_AUTH_TOKEN=...
```

| Variable | Where to find it |
|---|---|
| `OPENAI_API_KEY` | platform.openai.com → API keys |
| `TWILIO_ACCOUNT_SID` | Twilio Console → Account Info |
| `TWILIO_AUTH_TOKEN` | Twilio Console → Account Info |

---

## Running with Docker

```bash
# Build and start
docker-compose up --build

# Run in background
docker-compose up --build -d

# Stop
docker-compose down
```

The server listens on **port 8001**. The SQLite database is created at `/app/technicians.db` inside the container and seeded with sample technicians on first start.

### Running locally (without Docker)

```bash
pip install -r requirements.txt
uvicorn app.main:app --host 0.0.0.0 --port 8001 --reload
```

When running locally the database file is written to the project root directory.

---

## Configuring the Twilio Webhook

Twilio needs a public HTTPS URL to reach your server. Use [ngrok](https://ngrok.com) in development:

```bash
ngrok http 8001
```

ngrok prints a forwarding URL such as `https://abc123.ngrok.io`.

In the [Twilio Console](https://console.twilio.com):

1. Go to **Phone Numbers → Manage → Active Numbers** and click your number.
2. Under **Voice & Fax → A call comes in**, set:
   - **Webhook:** `https://abc123.ngrok.io/voice/incoming`
   - **HTTP Method:** `POST`
3. Save.

In production, replace the ngrok URL with your deployed server's domain.

---

## API Endpoints

| Method | Path | Description |
|---|---|---|
| `GET` | `/` | Returns `{"status": "running"}` — basic liveness check |
| `GET` | `/health` | Returns `{"status": "healthy"}` |
| `POST` | `/voice/incoming` | Twilio webhook — answers an inbound call and prompts the caller |
| `POST` | `/voice/process` | Twilio webhook — receives `SpeechResult`, calls GPT-4o, returns TwiML |
| `GET` | `/test/technicians` | Lists all technicians in the database (dev/debug) |
| `GET` | `/test/find/{zip_code}/{appliance}` | Tests technician lookup, e.g. `/test/find/76101/washer` |

`/voice/incoming` and `/voice/process` are called by Twilio, not directly by users or clients.

---

## Database Schema

Four tables are created automatically on startup inside `databse/db.py`.

### `technicians`
| Column | Type | Description |
|---|---|---|
| `id` | INTEGER PK | Auto-increment |
| `name` | TEXT | Technician full name |
| `phone` | TEXT | Contact number |
| `specialties` | TEXT | Comma-separated list, e.g. `washer,dryer,refrigerator` |

### `service_areas`
| Column | Type | Description |
|---|---|---|
| `id` | INTEGER PK | Auto-increment |
| `technician_id` | INTEGER FK | References `technicians.id` |
| `zip_code` | TEXT | 5-digit zip code this technician serves |

### `availability`
| Column | Type | Description |
|---|---|---|
| `id` | INTEGER PK | Auto-increment |
| `technician_id` | INTEGER FK | References `technicians.id` |
| `day_of_week` | TEXT | e.g. `Monday` |
| `time_slot` | TEXT | e.g. `9:00 AM` |
| `is_available` | INTEGER | `1` = open, `0` = booked |

### `appointments`
| Column | Type | Description |
|---|---|---|
| `id` | INTEGER PK | Auto-increment |
| `customer_phone` | TEXT | Caller's phone number from Twilio |
| `technician_id` | INTEGER FK | References `technicians.id` |
| `technician_name` | TEXT | Denormalised for easy querying |
| `day_of_week` | TEXT | Booked day |
| `time_slot` | TEXT | Booked time |
| `created_at` | DATETIME | UTC timestamp, set automatically |

---

## Sample Technician Data

Eight technicians covering Fort Worth, TX (zip codes 76101 – 76177) are seeded automatically on first run.

| Name | Specialties | Zip Codes |
|---|---|---|
| John Smith | washer, dryer, dishwasher | 76101, 76102, 76103 |
| Maria Garcia | refrigerator, freezer, oven | 76104, 76105, 76106 |
| David Chen | washer, dryer, refrigerator, dishwasher | 76107, 76108, 76109 |
| Sarah Johnson | oven, stove, dishwasher | 76110, 76111, 76112 |
| Michael Brown | washer, dryer, refrigerator, oven, dishwasher | 76115, 76116, 76117 |
| Lisa Anderson | television, electronics | 76118, 76119, 76120 |
| Robert Taylor | refrigerator, freezer | 76131, 76132, 76133 |
| Jennifer Lee | washer, dryer, oven | 76140, 76148, 76177 |

Each technician has availability slots Monday – Friday at 9:00 AM, 11:00 AM, 1:00 PM, and 3:00 PM. Slots are marked unavailable as appointments are booked.
