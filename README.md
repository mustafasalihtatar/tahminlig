[![CI](https://github.com/mustafasalihtatar/tahminlig/actions/workflows/ci.yml/badge.svg)](https://github.com/mustafasalihtatar/tahminlig/actions/workflows/ci.yml)

# tahminlig

A score prediction league for groups of friends.

Users create private leagues with invite codes, predict scores for matches in the
Big 5 European leagues, the Turkish Süper Lig and the UEFA Champions League, and
compete on a league table.

**Scoring**

| Prediction                  | Points |
|-----------------------------|--------|
| Exact score                 | 3      |
| Correct goal difference     | 2      |
| Correct result (W / D / L)  | 1      |

## Tech stack

- Python + FastAPI (server-rendered pages with Jinja2 templates)
- SQLite (PostgreSQL later)
- pytest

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

# 4. Start the development server
uvicorn app.main:app --reload
```

Then open <http://127.0.0.1:8000> in your browser.
Health check: <http://127.0.0.1:8000/health> returns `{"status": "ok"}`.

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

## Project structure

```
app/
  main.py            # FastAPI app setup
  routes.py          # pages and form handlers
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
6. [ ] **Fixture data** — fetch matches and results from a football data API
7. [ ] **Deployment + PostgreSQL** — host the app online, move from SQLite to PostgreSQL
