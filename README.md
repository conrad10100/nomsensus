# Nomsensus

Groups pick a place to eat. A host creates a room (cuisines, city or "near me", price), friends join by code or link and rank their top 3-5 of 10 restaurants, and the top 3 appear as soon as everyone has voted.

## Frontend (React + Vite)

```sh
cd frontend
npm install
npm run dev        # http://localhost:5173, proxies /api (incl. WebSockets) to :8000
```

Pages: `/` (start a room or enter a code) and `/r/{CODE}` (join, vote, live progress, results). Your identity in each room is kept in localStorage, so refreshing doesn't make you a new participant.

In production there is no separate frontend server: `npm run build` outputs `frontend/dist`, and FastAPI serves it alongside the API. The root `Dockerfile` builds both into one image.

## Backend (FastAPI + Redis)

```sh
docker compose up -d redis          # or any local Redis on :6379
cd backend
cp .env.example .env
uv sync
uv run uvicorn app.main:app --reload
```

API docs: http://localhost:8000/docs. Tests: `uv run pytest` (they use fakeredis, so Redis doesn't need to be running).

`PLACES_PROVIDER=fake` serves generated restaurants so you can build without a Google key. Set `PLACES_PROVIDER=google` and `GOOGLE_PLACES_API_KEY` for real data.

### API

| Method | Path | Notes |
|---|---|---|
| GET | `/api/cuisines` | Cuisine options |
| POST | `/api/rooms` | `{host_name, filters}` → room + host's `token` + `host_token`. 10/day total across all users |
| GET | `/api/rooms/{code}` | Room state |
| POST | `/api/rooms/{code}/join` | `{name}` → `participant_id`, `token`. Max 10 people |
| POST | `/api/rooms/{code}/ballot` | `{token, picks: [id, ...]}` 1-5 picks, best first. Can resubmit until voting ends |
| POST | `/api/rooms/{code}/close` | `{host_token}` ends voting early |
| WS | `/api/rooms/{code}/ws` | Full room state on connect and after every change |

Filters: `{"cuisines": ["chinese"], "price_levels": [1, 2], "location": {"kind": "city", "city": "Toronto"}}` or `"location": {"kind": "point", "lat": 43.65, "lng": -79.38}`.

### How it works

- **Restaurants**: one Places query per cuisine (max 3), run in parallel. Results are ranked by Bayesian average rating, so a 4.6 with 3,000 reviews beats a 5.0 with 4. Cuisines take turns filling the 10 slots. Results are cached in Redis for 1 hour per (location, cuisines, price); "near me" locations round to a ~1 km grid.
- **Voting**: 1st pick = 5 points ... 5th = 1. Ties break on first-place votes, then rating. Voting ends when every participant has voted or the host closes it, and in both cases only once at least 2 people have voted (`MIN_VOTES`).
- **State**: rooms live only in Redis and expire after 24h. Joins and ballots run as Lua scripts, so the room-size cap and "everyone voted" check stay correct across multiple app instances.
- **Realtime**: each instance subscribes to `room:*:events` in Redis and pushes updates to its own WebSocket clients.

## Before going public

- Restrict the Google API key to the Places API and set a budget alert + daily quota in Google Cloud.
- Review Google's Places caching terms; `PLACES_CACHE_TTL_SECONDS` controls the query cache.
