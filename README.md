<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/assets/banner-dark.webp">
    <img src="docs/assets/banner-light.webp" alt="Career OS — your job search, on autopilot" width="100%">
  </picture>
</p>

<h1 align="center">Career OS</h1>

<p align="center"><strong>Self-hosted career operating system with a daily vacancy radar, AI fit reports, letters and a Gmail-synced board.</strong></p>

<p align="center">
  <a href="https://github.com/Trilokx/career-os-public/actions/workflows/ci.yml"><img src="https://github.com/Trilokx/career-os-public/actions/workflows/ci.yml/badge.svg" alt="CI status"></a>
  <a href="LICENSE"><img src="https://img.shields.io/github/license/Trilokx/career-os-public" alt="License"></a>
  <a href="https://github.com/Trilokx/career-os-public/releases"><img src="https://img.shields.io/github/v/release/Trilokx/career-os-public" alt="Latest release"></a>
  <img src="https://img.shields.io/badge/python-3.13-3776ab" alt="Python 3.13">
  <img src="https://img.shields.io/badge/PostgreSQL-17-336791" alt="PostgreSQL 17">
</p>

<p align="center">
  <a href="#demo">Demo</a> ·
  <a href="#quick-start">Quick start</a> ·
  <a href="docs/README.md">Docs</a> ·
  <a href="docs/architecture.md">Architecture</a> ·
  <a href="CONTRIBUTING.md">Contributing</a>
</p>

A serious job search is a second job: checking portals every morning, reading vacancy texts that all sound the same, rewriting the same letter and keeping a spreadsheet of who replied. Career OS runs that maintenance on hardware you own: it reads the market, explains which roles fit, drafts letters in your voice and updates an application board from your inbox. You decide what to apply for and you press send.

## Why Career OS

Most of a job search is maintenance, not judgement. Career OS takes the repetitive part: a daily scan with deterministic filters and a low-cost screening pass, evidence-grounded fit reports, letter drafts with a humanizer pass, and an application board that moves when mail arrives. Everything runs self-hosted against your own PostgreSQL database, reachable only on your private network, with every AI call logged and budgeted.

## Features

- **Daily vacancy radar** — every morning the radar reads public-sector portals, municipal and commercial job boards, hosted ATS feeds and remote-work boards, applies your search profile, removes duplicates and selects the strongest new matches. Closed vacancies are detected and dropped automatically.
- **Layered screening** — a fast, low-cost screening pass reviews every new vacancy before it reaches your board. Configurable higher-tier models then write fit reports and letters, with a monthly budget cap that stops calls before overspending.
- **Evidence-grounded fit reports** — each selected vacancy gets a structured report: what the role actually involves, what the employer offers, every requirement checked against your own evidence, risks, level fit and what to verify before applying. Reports never invent experience.
- **Letters in your voice** — one action drafts a motivation letter from the vacancy and your evidence, then a second pass removes common AI tells. You edit, approve and send it yourself.
- **Self-updating application board** — optional read-only Gmail sync recognises receipts, rejections, invitations and offers. High-confidence matches move the card automatically with one-tap undo; ambiguous messages wait for your confirmation on the Today screen.
- **Insights** — a weekly goal, response funnel, results per career direction and source, an eight-week rhythm and plain-language observations so you can see whether your approach works.
- **Profile and document package** — profile, CVs, writing sample, evidence library, search profile and system status in one place. One action prepares a tailored CV, motivation letter and screening answers from your master CV; contradictions and gaps are flagged rather than invented.
- **Private, low-maintenance deployment** — an installable PWA for desktop and phone with light and dark themes, served from your own machine. A background worker verifies vacancy liveness, refreshes thin texts, backs up nightly, test-restores weekly and sends phone alerts when something needs attention.

## Demo

The visuals below are **illustrative mockups with fictional demo data**, not real screenshots. The candidate (Alex Morgan) and every employer shown are invented; no real company logos appear and nothing implies endorsement. See [docs/assets/README.md](docs/assets/README.md) for attribution.

<table>
  <tr>
    <td width="50%"><b>Today</b> — one focus, mail that needs a tap, what to follow up.<br><br>
      <picture><source media="(prefers-color-scheme: dark)" srcset="docs/assets/today-dark.webp"><img src="docs/assets/today-light.webp" alt="Illustrative mockup of the Today screen with fictional matches and inbox prompts"></picture></td>
    <td width="50%"><b>Board</b> — from new to done, with skip, save and move actions.<br><br>
      <picture><source media="(prefers-color-scheme: dark)" srcset="docs/assets/board-dark.webp"><img src="docs/assets/board-light.webp" alt="Illustrative mockup of the board with lanes from New to Sent and fictional vacancies"></picture></td>
  </tr>
  <tr>
    <td><b>Vacancy</b> — the role in plain words, the fit per requirement and the letter workspace.<br><br>
      <picture><source media="(prefers-color-scheme: dark)" srcset="docs/assets/vacancy-dark.webp"><img src="docs/assets/vacancy-light.webp" alt="Illustrative mockup of a fictional vacancy with AI fit summary and preparation actions"></picture></td>
    <td><b>Insights</b> — weekly goal, funnel, directions, sources and rhythm.<br><br>
      <picture><source media="(prefers-color-scheme: dark)" srcset="docs/assets/insights-dark.webp"><img src="docs/assets/insights-light.webp" alt="Illustrative mockup of the insights screen with response funnel, sources and rhythm"></picture></td>
  </tr>
  <tr>
    <td colspan="2"><b>Profile</b> — who you are, what you have done and what you are looking for.<br><br>
      <picture><source media="(prefers-color-scheme: dark)" srcset="docs/assets/profile-dark.webp"><img src="docs/assets/profile-light.webp" alt="Illustrative mockup of the profile screen with fictional candidate Alex Morgan"></picture></td>
  </tr>
</table>

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/assets/phones-dark.webp">
    <img src="docs/assets/phones-light.webp" alt="Illustrative mockup of Career OS on phone screens with fictional demo data" width="100%">
  </picture>
  <br><sub>Built mobile-first: the same app installs on your phone's home screen.</sub>
</p>

> **Illustrative mockups, fictional data.** These images are design mockups, not real screenshots. Alex Morgan, Northwind Logistics, Harbor Health, Brightline Media, Summit Software, Rivermark Retail, Lakeside Systems and all other names, figures and vacancies are fictional; they do not describe a real person or company and imply no endorsement.

## Quick start

**Prerequisites:** Python 3.13 and [uv](https://docs.astral.sh/uv/), Node.js 22+, Docker (for PostgreSQL 17) or a reachable PostgreSQL 17 instance. macOS or Linux for the backend; the web app builds on either. No AI key or Gmail account is needed for the local demo.

Career OS is self-hosted. The reference deployment runs Docker (PostgreSQL) and two background services on macOS, reachable over a private network. For a first local run:

```bash
git clone https://github.com/Trilokx/career-os-public.git career-os && cd career-os
uv venv -p 3.13 .venv && uv pip install -e ".[app,career,dev]"
(cd web && npm ci && npm run build)

# PostgreSQL 17 on loopback and a private runtime file pointing at it
PW=$(openssl rand -hex 24) && docker run -d --name career-os-postgres --restart unless-stopped -p 127.0.0.1:55439:5432 -e POSTGRES_USER=career_os -e POSTGRES_DB=career_os -e POSTGRES_PASSWORD=$PW postgres:17 && mkdir -p state/career-os && umask 077 && echo "{\"port\": 55439, \"password\": \"$PW\"}" > state/career-os/runtime.json

.venv/bin/python -m careeros setup      # migrations + least-privilege app role
.venv/bin/python -m careeros serve      # http://127.0.0.1:8790
.venv/bin/python -m careeros worker     # background jobs, in a second terminal
```

Expected setup output (the migration list is the full list of applied migrations on a fresh database):

```json
{"applied": ["0001_core", "0002_radar_selection", "0003_ai_calls", "0004_liveness", "0005_profile", "0006_logos", "0007_letters", "0008_mail", "0009_ai_auth_status", "0010_document_revisions", "0011_organization_trust"], "classified": 0}
```

Check the running API with `curl -s http://127.0.0.1:8790/api/health`. On a fresh instance it reports two expected red checks until the first scan and backup have completed:

```json
{"database":"ok","last_scan":null,"opportunities":0,"checks":[{"level":"red","check":"scan","detail":"No scan has run yet"},{"level":"red","check":"backup","detail":"No recent backup"}]}
```

After the first successful radar scan and nightly backup, `checks` is empty (`[]`).

Time to first result: about 3–5 minutes on a machine with the prerequisites and the PostgreSQL image already cached; dependency install and the web build dominate.

Want to look around before connecting any AI provider or mailbox? Two self-contained demos run against their own throwaway databases with fictional data, using the PostgreSQL from above:

```bash
# 1. One fictional vacancy from radar to application board, fully offline.
#    A simulated model stands in for the AI: no API key, no network, no mail.
.venv/bin/python examples/demo.py

# 2. A fictional demo environment with the web UI.
.venv/bin/python scripts/demo.py        # http://127.0.0.1:8791
```

Expected output of `examples/demo.py` (abridged):

```json
{
  "fictional_data": true,
  "simulated_ai": true,
  "radar": { "raw": 2, "unique": 1, "duplicates": 1, "selected": 1, "jobs": 1, "created": 1 },
  "board_after_radar": { "new": 1 },
  "fit": { "status": "ok", "verdict": "apply", "score": 4 },
  "letter": { "status": "draft", "first_line": "Dear Hiring Manager,", "signed_by": "Alex Morgan" },
  "board_after_letter": { "preparing": 1 },
  "board_ready": { "ready": 1 },
  "board_submitted": { "submitted": 1 },
  "board_in_process": { "in_process": 1 },
  "timeline": ["Selected by the radar", "Assessed: apply · 4/5", "Application started", "Motivation letter written (version 1)",
               "Motivation letter approved", "preparing → ready", "ready → submitted", "submitted → in_process"]
}
```

The vacancy, employer ("Northwind Logistics"), candidate ("Alex Morgan"), CV and letter are made up, and the model is simulated. Nothing is sent anywhere. `examples/demo.py` uses your local PostgreSQL (`state/career-os/runtime.json`, or `COS_ADMIN_DATABASE_URL`) and only ever touches its own `career_os_example` database; `scripts/demo.py` uses `career_os_demo`.

Then connect the optional integrations when you want them:

```bash
.venv/bin/python -m careeros google-auth    # read-only Gmail
.venv/bin/python -m careeros alerts-setup   # phone alerts via ntfy
```

See [configuration](docs/configuration.md) and [operations](docs/operations.md) for production setup, deploys and backups.

## How it works

```mermaid
flowchart LR
  subgraph Sources
    G[Public-sector and municipal portals]
    A[Hosted ATS feeds]
    R[Followed employers and job boards]
  end
  subgraph Radar["Radar · 08:00 daily"]
    F[Filter · dedupe · score]
  end
  subgraph Core["Career OS · PostgreSQL"]
    O[(Opportunities)]
    AP[(Applications)]
    E[(Evidence & documents)]
  end
  subgraph Worker["Background worker"]
    V[Verify liveness]
    AS[AI assessment]
    M[Gmail scan]
    B[Backup · restore test · alerts]
  end
  G & A & R --> F --> O
  O --> V
  O --> AS --> O
  M --> AP
  E --> AS
  O & AP & E --> UI[Web app · PWA]
  UI -->|you decide| AP
```

- **Radar** (`src/`): source adapters, normalisation, deduplication, mission scoring and daily selection. Writes every scan into Career OS.
- **Core** (`careeros/`): FastAPI app, PostgreSQL schema `cos`, background worker, AI layer, Gmail sync, alerts and backups.
- **Web** (`web/`): React 19 + Vite + Tailwind CSS 4 PWA, served as a static bundle by the API.

Read the full [architecture](docs/architecture.md) for data flow, source adapters, AI tiers and trust boundaries.

## Repository layout

```text
career-os/
├── careeros/         Core app: FastAPI API, Postgres migrations, worker, AI, Gmail, alerts, backups
├── src/              Radar: source adapters, pipeline filters, mission scoring, dedupe, SQLite scan history
├── web/              React 19 + TypeScript + Vite PWA
├── docs/             Architecture, configuration, operations, security, development and assets
├── examples/         Offline end-to-end demo with one fictional vacancy
├── scripts/          Demo environment, privacy scan, deploy and service helpers
├── tests/            Radar and core test suite with fictional fixtures
└── .github/          CI workflow: tests, demo, web lint/build, privacy scan and secret scan
```

## Documentation

| Guide | Covers |
|---|---|
| [Architecture](docs/architecture.md) | Components, data model, radar pipeline, worker, AI layer, Gmail sync, web app, deployment |
| [Configuration](docs/configuration.md) | In-app settings, secrets, environment variables, AI providers and budget, Gmail, alerts |
| [Operations](docs/operations.md) | Deploy, rollback, logs, backups and restore tests, network, troubleshooting |
| [Security](docs/security.md) | Threat model, access control, database roles, secrets, retention, third parties |
| [Development](docs/development.md) | Local setup, demos, tests, CI, conventions, mockup assets |
| [Contributing](CONTRIBUTING.md) | Issues, pull requests, coding standards and community expectations |
| [Security policy](SECURITY.md) | Supported versions and private vulnerability reporting |
| [Asset attribution](docs/assets/README.md) | Sources, licenses and fictional-data notes for every image |

## Configuration

Runtime secrets stay outside the repository: files under `~/.config/careeros/` (mode `600`, git-ignored) and the local `state/career-os/runtime.json`. `.env.example` documents the variables and files; most day-to-day settings live in the app itself. The main environment variables:

| Variable | Required | Default | Description |
|---|---|---|---|
| `COS_ADMIN_DATABASE_URL` | no | from `runtime.json` | Owner DSN for migrations, backups and the demos |
| `COS_DATABASE_URL` | no | from `runtime.json` | Least-privilege application role DSN |
| `COS_AI_PROVIDER` | no | — | `codex` uses a local subscription router; otherwise OpenRouter, then Anthropic if configured |
| `COS_CODEX_MODEL` | no | `gpt-6.1-sol` | Model for the subscription router client |
| `COS_OPENROUTER_MODEL` | no | `anthropic/claude-opus-5.5` | Model slug when using OpenRouter |
| `COS_BULK_MODEL` | no | `deepseek/deepseek-v4.1-flash` | Low-cost model for the optional bulk assessment tier |
| `COS_BACKUP_DIR` | no | `~/career-os-backups` | Directory for nightly database dumps |
| `COS_NTFY_TOPIC` | no | — | Enables phone alerts through ntfy |
| `COS_TEST_ADMIN_DSN` | for tests | — | Superuser PostgreSQL DSN used by the test suite |

Radar-specific flags (`JOB_RADAR_LIMIT`, `GOV_SOURCES_ENABLED`, `GOV_RESERVED_SLOTS`, `JOB_BOARDS_ENABLED`, `JEV_*`, `DEEPSEEK_*`, `REMOTE_BOARDS_*`, `CAREER_OS_SINK`, `COS_CRITERIA_FILE`) are documented in [configuration](docs/configuration.md#radar) and can be kept in `scripts/job-radar-v2.env` or environment files.

## Usage

```bash
# Assess the current selection or the rest of the board
.venv/bin/python -m careeros assess

# Scan the connected mailbox manually (read-only Gmail access)
.venv/bin/python -m careeros scan-mail

# Restore the latest backup into a scratch database to verify it
.venv/bin/python -m careeros restore-test

# Import a master CV as JSON for tailored CV and answer generation
.venv/bin/python -m careeros cv-import path/to/master-cv.json
```

All actions that touch your data go through the same API and stage rules, whether you use the web app or the CLI. See [operations](docs/operations.md) for scheduled jobs and routine maintenance.

## Testing & quality

```bash
export COS_TEST_ADMIN_DSN=postgresql://postgres:postgres@localhost:5432/postgres
.venv/bin/python -m pytest -q

python scripts/privacy_scan.py
(cd web && npm run lint && npm run build)
```

The test suite covers the radar pipeline, source adapters, API, database migrations, AI contracts, Gmail classification, letters, liveness checks, logos, alerts and backups with mocked external HTTP and a disposable PostgreSQL database. CI runs the test suite and offline demo, the web lint and production build, a tracked-file privacy scan and a full-history secret scan on every push and pull request.

## Security & privacy

- **Your data stays home.** PostgreSQL runs on your own machine; there is no Career OS cloud and no telemetry.
- **Read-only mail.** Gmail access uses the `gmail.readonly` scope. Message bodies are read in memory to classify and are never stored; only sender, subject, a snippet, a one-line summary and classification are kept.
- **Private network only.** The app binds to loopback and is exposed through a private network with an allow-list of hosts and user identities. Cross-site requests are refused and every write requires the custom `X-COS` header.
- **You press send.** Career OS never submits an application or sends an email on your behalf.
- **Budgeted AI.** Every model call is logged with its cost and blocked once its monthly budget is reached.
- **Fictional repository data.** This repository contains application code, migrations, tests, documentation and fictional demo data. It does not contain real search profiles, CVs, letters, vacancies, application history, mail, database dumps, credentials or runtime state; those stay on the machine that runs Career OS (`state/`, `~/.config/careeros/`, all git-ignored). `python scripts/privacy_scan.py` checks tracked files for personal paths, real-looking email addresses and key shapes.
- **Reporting.** Report vulnerabilities privately as described in [SECURITY.md](SECURITY.md). Details of the threat model are in [docs/security.md](docs/security.md).

## Limitations

- **Single-user by design.** Access control is a host and identity allow-list for a private network; there are no user accounts, roles or multi-tenant isolation. Run it for yourself, not as a shared service.
- **Vacancy sources are external and change.** Job boards and public portals alter markup, rate limits and terms; adapters can break or temporarily return partial results, and some commercial boards require the optional `python-jobspy` extra. Liveness checks are best-effort.
- **AI features need a configured provider.** Fit reports, letters and mail classification require a subscription router or an API key and incur usage costs; without one, the radar and board still work but AI steps pause. Model output can be wrong and is always yours to review before sending.
- **Gmail access is optional and read-only.** OAuth refresh tokens in a Google Cloud project left in *Testing* mode expire after seven days; publishing the consent screen avoids that. Career OS never sends mail.
- **Reference deployment is macOS-oriented.** The launchd, deploy and Tailscale helper scripts target macOS. The API, worker, radar and tests run on Linux as well, and the web app builds anywhere Node.js 22+ is available. There is no native mobile app; the installable PWA is the mobile experience.

## Roadmap

Planned improvements are tracked in [GitHub Issues](https://github.com/Trilokx/career-os-public/issues). No dated commitments are published here.

## Contributing

Contributions are welcome. See [CONTRIBUTING.md](CONTRIBUTING.md) for setup, coding standards and the pull-request process, and [docs/development.md](docs/development.md) for local development, demos and tests.

## License & credits

Career OS is released under the [MIT License](LICENSE).

Third-party components and assets are listed in [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) and [docs/assets/README.md](docs/assets/README.md).

All product names, logos and brands are property of their respective owners. Use of these names, logos and brands does not imply endorsement.

<p align="center"><sub>MIT licensed · © 2026 Trilokx</sub></p>
