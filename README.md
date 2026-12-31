# Halvora: AI hotel voice agent

A voice concierge called Aria for Halvora Hotels & Retreats, a **fictional**
hotel group. This is a portfolio project built with FastAPI and React.

[![CI](https://github.com/subha-pradeep/halvora-voice-agent/actions/workflows/ci.yml/badge.svg)](https://github.com/subha-pradeep/halvora-voice-agent/actions/workflows/ci.yml)

**Status:** early development. You can talk to Aria in the browser, and
she can book and cancel rooms. A dashboard shows how fast she answers. A live site
is still to come.

## Tech stack

- **Backend:** Python 3.12, FastAPI, Uvicorn, SQLModel with SQLite, pytest
- **Frontend:** React, Vite, Tailwind CSS, shadcn/ui, Recharts

## Run it locally

You need Python 3.12 or newer and Node.js 22.22 or newer.

**1. Settings** (optional for now, because the defaults work)

```bash
cp .env.example .env
```

**2. Backend**

```bash
cd backend
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/uvicorn app.main:app --reload --reload-dir app
```

- Health check: http://localhost:8000/healthz
- API docs: http://localhost:8000/docs

**3. Frontend**, in a second terminal

```bash
cd frontend
npm install
npm run dev
```

Open http://localhost:5173.

## Where the hotel facts live

Every hotel, price, policy and FAQ is in `backend/app/data/hotel_data.py`. The
website reads them through `/api/site/...`, so changing that one file changes
the site.

## Bookings

Aria's tools are in `backend/app/tools.py`. To try them without a voice agent:

```bash
cd backend
.venv/bin/python try_booking.py
```

- **No double booking:** a room is reserved for every night in one database
  transaction, so two guests can't both get the last room.
- **Cancelling takes two steps:** the guest hears the fee first, and the code
  refuses to cancel until they have replied.
- **Opening a booking** needs the confirmation code and the last 4 digits of
  the phone number. Five failed tries block it for that conversation.

Bookings are saved in `backend/storage/halvora.db`, which git ignores.

## Search

The search box on the Questions page and Aria's `search_hotel_info` tool share
one knowledge base, in `backend/app/kb.py`. It cuts the hotel facts into short
chunks and ranks them with BM25, in memory, with no outside service. Each
visitor can search 30 times a minute.

## Chatting with Aria

Copy `.env.example` to `.env` and add a Gemini key, a Groq key or both. Then:

```bash
cd backend
.venv/bin/python chat.py
```

The same agent answers at `POST /api/chat`.

- **Two providers:** the standard mode asks Gemini first and the low latency
  mode asks Groq first. If one fails before it has said anything, the other
  answers.
- **Facts, not guesses:** each message is sent with the hotel facts that match
  it, and Aria has six tools for everything else.
- **Limits:** 10 messages a minute for each visitor, and at most two rounds of
  tools for each message. Conversations are kept in memory only, and are
  forgotten after 30 quiet minutes.

## Aria's ears and voice

Both come from Deepgram, over WebSockets, in `backend/app/deepgram.py`. Add
`DEEPGRAM_API_KEY` to `.env`, then hear her and see what she makes of it:

```bash
cd backend
.venv/bin/python speak.py
```

- **Compressed:** the guest's voice goes to Deepgram as Opus, which needs less
  than a tenth of the data. On a poor connection, plain sound came 8 seconds
  late, and compressed sound less than 1.
- **Hearing:** words arrive while the guest is still speaking, and a short
  pause ends their turn. The hotel names are sent along, so that they are
  spelled correctly.
- **Speaking:** one connection stays open for the whole conversation. When the
  guest interrupts, the rest of the old sentence is thrown away.

## Talking to Aria

With all keys in `.env` and both servers running, open
http://localhost:5173/talk. The browser and the server share one WebSocket,
`/ws/talk`, which carries the sound both ways while everyone is still talking.
The server side is in `backend/app/pipelines/cascade.py`, and the browser side
in `frontend/src/audio/`.

- **Interrupting:** real words stop Aria at once, but a cough doesn't. A
  booking that is being saved is still finished and remembered.
- **Limits:** 15 minutes for each conversation, 2 at once for each visitor and
  5 in all (`MAX_SESSIONS`). Only pages from `PUBLIC_BASE_URL` can connect.
- **Latency:** the page measures from the guest's last sound to Aria's first.
- **Warnings:** the page says so if the microphone hasn't picked up a voice, or
  if the guest's words reach Deepgram more than 3 seconds late.

What keeps the wait short:

- **Hearing the pause ourselves:** the server measures how loud the microphone
  is. After a pause (0.5 s in Standard, 0.2 s in Low latency) it tells Deepgram
  to finish the sentence. Deepgram's own, slower detection is the backup.
- **Pausing to think:** if the guest goes on before Aria has made a sound, she
  drops the half question and answers the whole one.
- **Starting early:** Low latency speaks the first few words before the first
  sentence is complete.
- **Ready-made phrases:** the greeting and "Let me check that" are made once,
  in the first conversation after the server starts, and then played at once.

## Latency dashboard

http://localhost:5173/dashboard compares Standard with Low latency, using only
real conversations. After each answer, the browser sends the timings to
`POST /api/metrics`: how long the guest waited, and how long each stage took.
What was said is never saved. Values that can't be true are refused.

- **Typical wait** is the median, and **slow wait** is the 90th percentile.
- Answers from the backup AI are marked, and can be shown separately.
- A poor internet connection makes the waits longer.

To clear the measurements, put a long random value in `ADMIN_TOKEN` in `.env`
(`openssl rand -hex 32` makes one), restart the backend and run this from the
project folder. It can't be undone.

```bash
curl -X DELETE http://localhost:8000/api/metrics \
  -H "Authorization: Bearer $(grep '^ADMIN_TOKEN=' .env | cut -d= -f2)"
```

## Photos

The photos show the real towns, not the fictional hotels. They come from
Wikimedia Commons under open licences; the credits are in
`frontend/src/photos.js` and in the website's footer.

## Tests

```bash
cd backend
.venv/bin/python -m pytest
```
