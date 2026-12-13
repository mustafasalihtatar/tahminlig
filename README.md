[![CI](https://github.com/mustafasalihtatar/tahminlig/actions/workflows/ci.yml/badge.svg)](https://github.com/mustafasalihtatar/tahminlig/actions/workflows/ci.yml)

# tahminlig

A score prediction league for groups of friends. Users create private leagues with
invite codes, predict match scores for the Big 5 European leagues, the Turkish
Süper Lig and the UEFA Champions League, and compete on a league table.

**Live demo:** <https://tahminlig.onrender.com>
(free tier: the first request after a quiet period takes ~30–60 s while the app wakes up)

<!-- Add a screenshot: save it as docs/screenshot.png, then replace this line with
     ![tahminlig](docs/screenshot.png) -->
_Screenshot: coming soon_

**Scoring**

| Prediction                  | Points |
|-----------------------------|--------|
| Exact score                 | 3      |
| Correct goal difference     | 2      |
| Correct result (W / D / L)  | 1      |

## Architecture

```
 GitHub push ──> GitHub Actions CI ──(tests pass)──> Render auto-deploy
                  (pytest on SQLite + PostgreSQL,
                   docker build)

 GitHub Actions cron ──POST /admin/sync (Bearer token)──┐
                                                        v
 Browser ──HTTPS──> Render (Docker, FastAPI) ──SQL──> Neon (PostgreSQL)
                          │
                          └──HTTPS──> API-Football (fixtures, results)
```

- **App:** FastAPI with server-rendered Jinja2 pages, one Docker image.
- **Database:** SQLite locally, PostgreSQL (Neon) in production; chosen by `DATABASE_URL`.
- **Hosting:** Render free web service. It sleeps when idle, so fixtures are fetched by
  a scheduled GitHub Actions workflow that calls the app (which also wakes it up).
- **CI:** tests run twice, on SQLite and on a `postgres:16` service container.
- **Secrets:** environment variables only (Render env vars, GitHub Secrets); see `.env.example`.

## Tech stack

Python 3.12, FastAPI, SQLAlchemy 2, Jinja2, SQLite / PostgreSQL (psycopg 3), pytest,
Docker, GitHub Actions, Render, Neon.

## Running locally

Requirements: Python 3.12+

```bash
# 1. Create and activate a virtual environment
python -m venv .venv
# Windows (PowerShell)
.venv\Scripts\Activate.ps1
# macOS / Linux
source .venv/bin/activate

# 2. Install dependencies
pip install -r requirements-dev.txt

# 3. (Optional) add sample matches; safe to run again, never touches existing data
python -m app.seed
# remove them again (also removes predictions on them)
python -m app.seed --clear

# 4. Start the development server
uvicorn app.main:app --reload
```

Then open <http://127.0.0.1:8000> in your browser.
Health check: <http://127.0.0.1:8000/health> returns `{"status": "ok"}`.

## Fetching real fixtures

Matches and results come from a data provider chosen by `DATA_PROVIDER`:
[API-Football](https://www.api-football.com/) (`api_football`, default, key in
`FOOTBALL_API_KEY`) or [football-data.org](https://www.football-data.org/)
(`football_data`, key in `FOOTBALL_DATA_KEY`; no Süper Lig). See `.env.example`, then:

```bash
python -m app.sync full    # yesterday .. 7 days ahead
python -m app.sync recent  # yesterday and today
```

API-Football makes one request per day (9 / 2); football-data fetches the whole range in
one request. At most 80 requests per day are made (API-Football's free plan allows 100). In production the
`Veri çekme` workflow calls `POST /admin/sync?mode=full|recent` on a schedule, with
`Authorization: Bearer <SYNC_TOKEN>`. It is skipped until the repository variable
`SYNC_ENABLED` is `true`; it needs the `APP_URL` and `SYNC_TOKEN` secrets.

## Running with Docker

```bash
docker build -t tahminlig .
docker run --rm -p 8000:8000 tahminlig
# custom port
docker run --rm -e PORT=9000 -p 9000:9000 tahminlig
```

Then open <http://127.0.0.1:8000>. The image has a `HEALTHCHECK` that calls `/health`;
see its status with `docker ps`.

## Running tests

```bash
pytest
```

To run the same tests on PostgreSQL, start a throwaway database and point `DATABASE_URL`
at it. Tests drop their tables, so they refuse any host other than `localhost`.

```bash
docker run -d --rm --name pgtest -e POSTGRES_USER=test -e POSTGRES_PASSWORD=test \
  -e POSTGRES_DB=tahminlig_test -p 5432:5432 postgres:16
DATABASE_URL=postgresql://test:test@localhost:5432/tahminlig_test pytest
```

## Configuration

| Variable           | Notes |
|--------------------|-------|
| `DATABASE_URL`     | `sqlite:///...` or `postgresql://...?sslmode=require` (rewritten to the psycopg 3 driver automatically) |
| `ENV`              | `production` makes `SECRET_KEY`, `SYNC_TOKEN` and `DATABASE_URL` mandatory and sends the session cookie over HTTPS only |
| `SECRET_KEY`       | signs session cookies |
| `SYNC_TOKEN`       | protects `POST /admin/sync` |
| `DATA_PROVIDER`    | `api_football` (default) or `football_data` |
| `FOOTBALL_API_KEY` | API-Football key |
| `FOOTBALL_DATA_KEY`| football-data.org key |

See `.env.example`. Deployment steps and background: [docs/notlar/07-yayin.md](docs/notlar/07-yayin.md).

## Learning notes

Each stage has a short note (Turkish) in [docs/notlar/](docs/notlar/): what was done, why,
the concepts involved and likely interview questions.

## Project structure

```
app/
  main.py            # FastAPI app setup
  routes.py          # pages and form handlers
  admin.py           # token-protected POST /admin/sync
  providers/         # data providers: api_football.py, football_data.py
  sync.py            # fetch fixtures/results and upsert them
  models.py          # database tables (SQLAlchemy)
  scoring.py         # pure scoring function
  standings.py       # league tables, computed on request
  clock.py           # "now" and Istanbul time helpers
  seed.py            # sample matches
  templates/         # Jinja2 HTML templates
tests/               # pytest tests
docs/notlar/         # Learning notes for each stage (Turkish)
```

## Roadmap

1. [x] **Skeleton** — FastAPI app, Jinja2 page, health endpoint, tests
2. [x] **Docker** — containerize the app
3. [x] **CI** — GitHub Actions: run tests on every push
4. [x] **Users and leagues** — accounts, invite codes and links
5. [x] **Matches, predictions, scoring** — fixture page, prediction lock at kickoff, weekly and overall league tables
6. [x] **Fixture data** — fetch matches and results from a football data API
7. [x] **Deployment + PostgreSQL** — Render + Neon, tests on PostgreSQL in CI
