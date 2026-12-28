# SportMate (スポーツメイト)

Find people to play with in Okinawa, across sports: soccer, futsal, basketball,
volleyball, badminton, tennis and more. A host posts a game, players join, and the
game is confirmed the moment the roster fills. When someone drops out, the next
person on the waitlist is offered the seat.

SportMate is a PWA: it installs to the home screen and works like an app without an
app store.

## Stack

| Area | Choice |
| --- | --- |
| API | Python 3.12, FastAPI, Pydantic v2 |
| Database | PostgreSQL 17 + PostGIS, SQLAlchemy 2.0 (async), Alembic |
| Cache / locks / live events | Redis 7 (counters, Pub/Sub behind the WebSocket) |
| Web | React, TypeScript, Vite, TanStack Query, vite-plugin-pwa |
| Local env | Docker Compose |
| CI | GitHub Actions |
| Hosting | AWS: CloudFront, S3, EC2 (Docker), RDS, Terraform, GitHub Actions deploy on merge ([docs/deployment.md](docs/deployment.md)) |

## Repository layout

```
backend/            FastAPI service
  app/
    api/            HTTP layer: routers and dependency wiring (thin)
    schemas/        Pydantic request/response models
    services/       Use cases and business rules, e.g. for a game's places:
      participation_service.py  taking a place (join, confirm, approve/reject)
      withdrawal_service.py     giving it back (leave, remove, call off, expiry, account deletion)
      participation_queries.py  read side (roster, my games)
      factory.py                wiring shared by the API (api/deps.py) and the worker
    domain/         Value types, interfaces and shared errors (enums, CapacityGuard, errors.py)
    repositories/   Database access
    models/         SQLAlchemy ORM tables
    core/           Settings, DB engine, Redis client
    realtime/       WebSocket connections and the Redis Pub/Sub that feeds them
    worker.py       Background jobs that run on the clock
  alembic/          Migrations
  scripts/seed.py   Reference data (sports, venues)
  data/             Seed CSVs
  tests/
frontend/           React PWA
  src/api/          HTTP calls (no fetch in components)
  src/auth/         Signed-in state and token storage
  src/components/   App frame (layout/), shared UI (ui/) and screen sections
  src/hooks/        Screen state and actions
  src/pages/        Screen components
  src/styles/       Design tokens and component styles
docs/               Design notes
infra/              AWS: Terraform, production compose file, deploy script
```

## Getting started

Requirements: Docker Desktop, Node.js 22.12 or later (`frontend/.nvmrc`).

```bash
cp .env.example .env          # then set POSTGRES_PASSWORD and JWT_SECRET
docker compose up -d --build  # db, redis, api (runs migrations on start), worker
docker compose exec api python -m scripts.seed
```

- API docs: http://localhost:8000/docs
- Health check: http://localhost:8000/api/v1/health

Web app:

```bash
cd frontend
npm install
npm run dev                   # http://localhost:5173, proxies /api to :8000
```

### Demo data

To try the screens by hand, fill the local database with demo accounts, friends,
games, chats and notifications:

```bash
docker compose exec api python -m scripts.demo_data
```

Sign in as `demo@sportmate.dev` with the password `sportmate-demo` (if LINE/Google
keys are set, open 「メールアドレスでログイン」 under the buttons first). Eight more accounts
(`kenta@`, `yui@`, `hiro@`, `sakura@`, `daichi@`, `mio@`, `taro@`, `rin@sportmate.dev`)
use the same password, so a second browser window can play the other side.

Check-in opens 30 minutes before a game and a held waitlist seat lasts 15 minutes, so
those screens are only shown close to the start. The script adds such a pair of games
each time it runs; run it again later for a fresh pair. To start over,
`docker compose down -v` removes the database.

### Google Maps (optional)

Posting a game at a park or a beach uses a Google map: search for the place or tap
the map to drop a pin. Without a key the form still works, with the device's current
position as the only way to pin a spot.

1. In the [Google Cloud console](https://console.cloud.google.com/), create a project
   and attach a billing account (the monthly free usage covers local development).
2. Enable **Maps JavaScript API** and **Places API (New)**. (A pin's area comes from
   the API's own municipality boundaries, not from Google's geocoder.)
3. Under *APIs & Services > Credentials*, create an API key. Restrict it to
   *Websites* `http://localhost:5173/*` and `http://localhost:4173/*` (add your deployed
   origin later) and to the two APIs above. The key ships in the browser bundle,
   so these restrictions are what protect it.
4. Create `frontend/.env.local` (git-ignored; see `frontend/.env.example`), set
   `VITE_GOOGLE_MAPS_API_KEY`, and restart `npm run dev`.

### On a phone

`npm run dev -- --host` also serves the app on your network. Open the `Network:` address
it prints on a phone on the same Wi-Fi. Web Push and installing to the home screen
need HTTPS (or `localhost`), so try those on the computer: generate keys with
`docker compose exec api python -m scripts.vapid_keys`, put them in `.env`, run
`docker compose up -d --force-recreate api worker`, then `npm run build && npm run preview`
(http://localhost:4173), where the service worker is active.

## Common tasks

```bash
# Tests (inside the api container, against the compose database)
docker compose exec api pytest

# Lint and format
docker compose exec api ruff check .
docker compose exec api ruff format .

# New migration after changing app/models
docker compose exec api alembic revision --autogenerate -m "describe change"
docker compose exec api alembic upgrade head
```

## Data

`backend/data/okinawa_venues_seed.csv` lists 41 venues on Okinawa Island, collected
from public facility listings. Entries are stored with `verified = false` until
checked on site; coordinates are filled in as venues are confirmed. The seed script
upserts by venue name, so it is safe to run again after editing the file.

See [docs/database.md](docs/database.md) for the schema and
[docs/auth.md](docs/auth.md) for sign-up, login and profiles, and
[docs/media.md](docs/media.md) for profile pictures: checks, resizing and S3 storage, and
[docs/games.md](docs/games.md) for posting and finding games, and
[docs/participation.md](docs/participation.md) for joining, leaving and host approval, and
[docs/phone-verification.md](docs/phone-verification.md) for SMS phone verification and why
deleting an account does not clear its no-shows,
[docs/abuse.md](docs/abuse.md) for the rules that stop applying together from being misused, and
[docs/schedule.md](docs/schedule.md) for schedule overlaps and the minimum-players check, and
[docs/concurrency.md](docs/concurrency.md) for how seats are kept within capacity under load, and
[docs/waitlist.md](docs/waitlist.md) for how a freed seat reaches the waitlist, and
[docs/social.md](docs/social.md) for friend requests and blocks, and
[docs/reports.md](docs/reports.md) for reporting players, the automatic hold and admin decisions, and
[docs/attendance.md](docs/attendance.md) for check-in and how attendance is decided, and
[docs/urgent-call.md](docs/urgent-call.md) for calling substitutes when a player is missing during a game, and
[docs/host-transfer.md](docs/host-transfer.md) for handing a game to another player, and
[docs/chat.md](docs/chat.md) for direct messages, game chats and live delivery, and
[docs/notifications.md](docs/notifications.md) for the notification inbox and how notifications are delivered, and
[docs/deployment.md](docs/deployment.md) for the AWS setup, costs, monitoring and runbook.
