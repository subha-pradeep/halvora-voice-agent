# Halvora: AI hotel voice agent

A voice concierge called Aria for Halvora Hotels & Retreats, a **fictional**
hotel group. This is a portfolio project built with FastAPI and React.

[![CI](https://github.com/subha-pradeep/halvora-voice-agent/actions/workflows/ci.yml/badge.svg)](https://github.com/subha-pradeep/halvora-voice-agent/actions/workflows/ci.yml)

**Status:** early development. The website works, you can chat with Aria
in text, and she can hear and speak; talking to her in the browser is still to
come.

## Tech stack

- **Backend:** Python 3.12, FastAPI, Uvicorn, SQLModel with SQLite, pytest
- **Frontend:** React, Vite, Tailwind CSS, shadcn/ui

## Run it locally

You need Python 3.11 or newer and Node.js 22.22 or newer.

**1. Settings** (optional for now, because the defaults work)

```bash
cp .env.example .env
```

**2. Backend**

```bash
cd backend
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/uvicorn app.main:app --reload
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

- **Hearing:** words arrive while the guest is still speaking, and a short
  pause ends their turn. The hotel names are sent along, so that they are
  spelled correctly.
- **Speaking:** one connection stays open for the whole conversation. When the
  guest interrupts, the rest of the old sentence is thrown away.

## Photos

The photos show the real towns, not the fictional hotels. They come from
Wikimedia Commons under open licences; the credits are in
`frontend/src/photos.js` and in the website's footer.

## Tests

```bash
cd backend
.venv/bin/python -m pytest
```
