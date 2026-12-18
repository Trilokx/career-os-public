# Development

## Prerequisites

- Python 3.13 and [uv](https://docs.astral.sh/uv/)
- Node 22
- Docker (for Postgres 17)
- macOS or Linux. The radar uses Unix file locking, so the backend test suite does not run on Windows; the web app builds anywhere.

## Setup

```bash
uv venv -p 3.13 .venv
uv pip install -p .venv/bin/python -e ".[app,career,dev]"
(cd web && npm ci)
```

## Run locally

Easiest is the demo: its own database, fictional employers and a fictional candidate, no integrations needed.

```bash
.venv/bin/python scripts/demo.py           # API + built web app on http://127.0.0.1:8791
```

The API serves the built bundle from `web/dist`, so for frontend work rebuild and reload:

```bash
cd web && npm run build
```

Every run of `scripts/demo.py` drops and recreates the `career_os_demo` database. It never touches the real data.

For the smallest end-to-end check, `examples/demo.py` sends one fictional vacancy through radar, storage, a simulated AI fit report and
letter, and the application board (Nieuw → Voorbereiden → Klaar → Verstuurd → Gesprek), then prints the result as JSON. It needs no AI key and no
mail account, uses the throwaway database `career_os_example`, and is covered by `tests/careeros/test_example_demo.py` and CI.

Before publishing or opening a PR, run `python scripts/privacy_scan.py`: it fails on personal paths, non-example e-mail addresses, key shapes
and private repo names in tracked files. Keep fixtures, examples and screenshots fictional (`.example`/`.test` domains, invented employers).

## Tests

The suite needs a disposable Postgres. Point `COS_TEST_ADMIN_DSN` at a superuser connection; each test creates and drops its own database. Without it the database tests are skipped locally, but in CI a missing database fails the run, so green never means skipped.

```bash
docker run -d --name cos-test -e POSTGRES_PASSWORD=postgres -p 5432:5432 postgres:17
export COS_TEST_ADMIN_DSN=postgresql://postgres:postgres@localhost:5432/postgres
.venv/bin/python -m pytest -q
```

| Area | Tests |
|---|---|
| Radar sources, filters, dedupe, storage | `tests/test_*.py` |
| API, board, insights, criteria | `tests/careeros/test_api.py` |
| AI layer (with a fake client) | `tests/careeros/test_ai.py` |
| Gmail sync (mock transport, fake AI) | `tests/careeros/test_gmail.py` |
| Letters, liveness, logos, sink, health, alerts, texts | `tests/careeros/test_*.py` |

External HTTP is always mocked (`httpx.MockTransport`, `pytest-httpx`); no test calls a real model or mailbox.

Offline radar demo without a database:

```bash
.venv/bin/python -m examples.demo
```

## Web build

```bash
cd web && npm run build      # strict tsc + vite; unused imports fail the build
```

## CI

GitHub Actions (`.github/workflows/ci.yml`) runs on every push and pull request:

- **test:** Python 3.13 with a Postgres 17 service, `pytest -q`;
- **web:** Node 22, `npm ci && npm run build`.

## Conventions

- **Language:** code, comments, commits and docs in English; the product UI is Dutch.
- **Commits:** imperative subject line that says what changes for the user; small, focused commits on `main`.
- **Migrations:** new numbered file in `careeros/migrations/`, additive only. Never edit an applied migration.
- **Stages:** change the board only through `careeros/stages.py` (`walk`, `set_stage`), so the timeline stays complete.
- **AI output:** always through `call_structured` with a Pydantic model. Use `Literal` for bounded values.
- **Events:** order by `occurred_at desc, id desc` so events in the same instant stay stable.
- **UI:** reuse the components in `web/src/ui.tsx` and the tokens in `web/src/index.css`; check phone (375 px) and desktop (1440 px) in light and dark.
- **Secrets:** never in code, tests, logs or commits.

## Screenshots

README images come from the demo environment (fictional candidate, fictional employers). Start `scripts/demo.py` (`COS_DEMO_PORT` picks another port, `COS_AI_PROVIDER=codex` keeps the status card independent of the keys on your machine), then capture the screens at 1440×900 (desktop) and 390×844 (phone), in both themes, into `docs/assets/`.
