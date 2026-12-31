# Halvora: AI hotel voice agent

A voice concierge called Aria for Halvora Hotels & Retreats, a **fictional**
hotel group. This is a portfolio project built with FastAPI and React.

**Status:** early development. The website and its content API work; the
booking tools and the voice agent are still to come.

## Tech stack

- **Backend:** Python 3.12, FastAPI, Uvicorn, pytest
- **Frontend:** React, Vite, Tailwind CSS, shadcn/ui

## Run it locally

You need Python 3.11 or newer and Node.js 22.12 or newer.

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

## Photos

The photos show the real towns, not the fictional hotels. They come from
Wikimedia Commons under open licences; the credits are in
`frontend/src/photos.js` and in the website's footer.

## Tests

```bash
cd backend
.venv/bin/python -m pytest
```
