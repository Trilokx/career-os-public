# Development

## Prerequisites

- Python 3.13 and [uv](https://docs.astral.sh/uv/)
- Node.js 22+ and npm (CI uses Node 22)
- Docker (for PostgreSQL 17)
- macOS or Linux. The radar uses Unix file locking, so the backend test suite does not run on Windows; the web app builds anywhere.

## Setup

```bash
uv venv -p 3.13 .venv
uv pip install -p .venv/bin/python -e ".[app,career,dev]"
(cd web && npm ci)
```

## Run locally

The seeded demo is the easiest way in: it uses its own database, fictional employers and a fictional candidate, and needs no integrations.

```bash
.venv/bin/python scripts/demo.py           # API + built web app on http://127.0.0.1:8791
```

The demo data is English and fictional (candidate Alex Morgan and invented employers such as Northwind Logistics and Harbor Health). Every run of `scripts/demo.py` drops and recreates the `career_os_demo` database. It never touches real data.

The API serves the built bundle from `web/dist`, so for frontend work rebuild and reload:

```bash
cd web && npm run build
```

For the smallest end-to-end check, `examples/demo.py` sends one fictional English vacancy through radar, storage, a simulated AI fit report and
letter, and the application board (new → preparing → ready → submitted → in process), then prints the result as JSON. It needs no AI key and no
mail account, uses the throwaway database `career_os_example`, and is covered by `tests/careeros/test_example_demo.py` and CI.

Before publishing or opening a pull request, run `python scripts/privacy_scan.py`: it fails on personal paths, non-example email addresses, key shapes
and private repo names in tracked files. Keep fixtures, examples and mockups fictional (`.example`/`.test` domains, invented employers and people).

## Tests

The suite needs a disposable PostgreSQL. Point `COS_TEST_ADMIN_DSN` at a superuser connection; each test creates and drops its own database. Without it the database tests are skipped locally, but in CI a missing database fails the run, so green never means skipped.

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
| Offline end-to-end demo | `tests/careeros/test_example_demo.py` |

External HTTP is always mocked (`httpx.MockTransport`, `pytest-httpx`); no test calls a real model or mailbox. The offline demo (`examples/demo.py`) needs the local PostgreSQL but no network or API key.

## Web build and lint

```bash
cd web && npm run lint && npm run build      # oxlint, strict tsc and vite; unused imports fail the build
```

## CI

GitHub Actions (`.github/workflows/ci.yml`) runs on every push and pull request:

- **test:** Python 3.13 with a PostgreSQL 17 service, `pytest -q`, then the offline demo;
- **web:** Node 22, `npm ci`, `npm run lint` and `npm run build`;
- **privacy:** `python scripts/privacy_scan.py` over tracked files;
- **secrets:** [gitleaks](https://github.com/gitleaks/gitleaks) over the full history.

## Conventions

- **Language:** code, comments, commits, documentation and demo data are in English. Keep public copy and mockups English and vendor-neutral; do not position the project through a short list of AI vendors.
- **Commits:** imperative subject line that says what changes for the user; small, focused commits on `main`.
- **Migrations:** new numbered file in `careeros/migrations/`, additive only. Never edit an applied migration.
- **Stages:** change the board only through `careeros/stages.py` (`walk`, `set_stage`), so the timeline stays complete.
- **AI output:** always through `call_structured` with a Pydantic model. Use `Literal` for bounded values.
- **Events:** order by `occurred_at desc, id desc` so events in the same instant stay stable.
- **UI:** reuse the components in `web/src/ui.tsx` and the tokens in `web/src/index.css`; check phone (375 px) and desktop (1440 px) in light and dark.
- **Secrets:** never in code, tests, logs or commits.

## Mockup assets

README visuals are illustrative mockups with fictional demo data (candidate Alex Morgan and invented employers), not real screenshots. Their sources (HTML/CSS and generator) live in `docs/assets/src/`; `python3 docs/assets/src/build.py` regenerates the HTML and PNG renders with headless Chrome, and `cwebp` encodes the WebP files. The attribution log is [docs/assets/README.md](assets/README.md).

For local exploration, `scripts/demo.py` serves the seeded fictional demo environment (`COS_DEMO_PORT` picks another port; `COS_AI_PROVIDER=codex` keeps the status card independent of the keys on your machine). Never put real profile data, mail, vacancies or credentials in README assets or fixtures.
