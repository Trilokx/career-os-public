<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/assets/banner-dark.webp">
    <img src="docs/assets/banner-light.webp" alt="Career OS — your job search, on autopilot" width="100%">
  </picture>
</p>

<p align="center">
  <b>The career operating system that does the busywork, so you only make the decisions.</b><br>
  A daily vacancy radar, honest AI fit reports, letters in your own voice and an application board that keeps itself up to date from your inbox.
</p>

<p align="center">
  <a href="#features">Features</a> ·
  <a href="#tour">Tour</a> ·
  <a href="#how-it-works">How it works</a> ·
  <a href="#getting-started">Getting started</a> ·
  <a href="docs/">Documentation</a>
</p>

<p align="center">
  <img alt="Status" src="https://img.shields.io/badge/status-self--hosted-22c55e?style=flat-square">
  <img alt="Python" src="https://img.shields.io/badge/python-3.13-7c6cff?style=flat-square">
  <img alt="React" src="https://img.shields.io/badge/react-19-38bdf8?style=flat-square">
  <img alt="Postgres" src="https://img.shields.io/badge/postgres-17-336791?style=flat-square">
  <img alt="PWA" src="https://img.shields.io/badge/PWA-installable-f59e0b?style=flat-square">
  <img alt="Private by design" src="https://img.shields.io/badge/data-self--hosted-17130e?style=flat-square">
</p>

---

## Why Career OS

A serious job search is a second job: checking ten portals every morning, reading vacancy texts that all sound the same, rewriting the same letter, and keeping a spreadsheet of who replied. Most of that is not judgement, it is maintenance.

Career OS takes the maintenance. It reads the market for you every morning, tells you plainly which roles fit and why, drafts the letter in your own writing style, and moves an application along the board the moment a rejection or an invitation lands in your inbox. You decide what to apply for and you press send. Everything else runs by itself.

## Features

| | |
|---|---|
| **Daily radar** | Every morning at 08:00 the radar reads Dutch government portals, municipal job boards and hosted ATS data (Greenhouse, Lever, Recruitee and more), filters on your search profile and selects the best new matches. Closed vacancies are detected and dropped automatically. |
| **Layered AI** | Jev screens every new vacancy for a fraction of a cent; GPT-6.1 on your own ChatGPT subscription writes the fit reports and letters, today's picks first. An optional cheap tier can take the bulk within a monthly cap. |
| **AI fit reports** | Each selected vacancy gets a structured report: what you would actually do, what they offer, every requirement checked against your own evidence, risks, level fit and what to verify before applying. Grounded in your dossier, never invented. |
| **Letters in your voice** | One tap drafts a motivation letter from the vacancy and your evidence, then runs it through a humanizer pass so it reads like you and not like a model. You edit, you send. |
| **Self-updating board** | Read-only Gmail sync (inbox, spam and promotions) recognises receipts, rejections, invitations and offers. Certain matches move the card automatically, with one-tap undo. Anything ambiguous asks you once on the Today screen. |
| **Koers insights** | A weekly goal, a response funnel, results per career direction and per source, an eight-week rhythm and plain-language observations, so you can see whether your approach works. |
| **Dossier** | Profile, CVs, writing sample, evidence library, search profile (titles, followed employers, directions) and system status in one place. |
| **Zero maintenance** | A background worker verifies vacancies, runs assessments, backs up the database nightly, test-restores the backup weekly and pushes a phone alert when anything needs attention. |
| **Anywhere** | Installable PWA for desktop and phone, light and dark mode, served privately over your Tailscale network. |

## Tour

<table>
  <tr>
    <td width="50%"><b>Today</b> — one focus, mail that needs a tap, what to follow up.<br><br>
      <picture><source media="(prefers-color-scheme: dark)" srcset="docs/assets/today-dark.webp"><img src="docs/assets/today-light.webp" alt="Today"></picture></td>
    <td width="50%"><b>Kansen</b> — the board from new to done, with skip, save and move in one tap.<br><br>
      <picture><source media="(prefers-color-scheme: dark)" srcset="docs/assets/kansen-dark.webp"><img src="docs/assets/kansen-light.webp" alt="Board"></picture></td>
  </tr>
  <tr>
    <td><b>Vacancy</b> — the role in plain words, the fit per requirement and the letter.<br><br>
      <picture><source media="(prefers-color-scheme: dark)" srcset="docs/assets/detail-dark.webp"><img src="docs/assets/detail-light.webp" alt="Vacancy detail"></picture></td>
    <td><b>Koers</b> — weekly goal, funnel, directions, sources and rhythm.<br><br>
      <picture><source media="(prefers-color-scheme: dark)" srcset="docs/assets/koers-dark.webp"><img src="docs/assets/koers-light.webp" alt="Insights"></picture></td>
  </tr>
  <tr>
    <td colspan="2"><b>Dossier</b> — who you are, what you have done and what you are looking for.<br><br>
      <picture><source media="(prefers-color-scheme: dark)" srcset="docs/assets/dossier-dark.webp"><img src="docs/assets/dossier-light.webp" alt="Dossier"></picture></td>
  </tr>
</table>

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/assets/phones-dark.webp">
    <img src="docs/assets/phones-light.webp" alt="Career OS on the phone" width="100%">
  </picture>
  <br><sub>Built mobile-first: the same app installs on your phone's home screen.</sub>
</p>

<sub>All screenshots use the bundled demo environment (<code>scripts/demo.py</code>). The example profile ("Noor Bakker") and every employer in it are fictional; they do not describe a real person or company.</sub>

## How it works

```mermaid
flowchart LR
  subgraph Sources
    G[Government portals]
    A[Hosted ATS data]
    R[Followed employers]
  end
  subgraph Radar["Radar · 08:00 daily"]
    F[Filter · dedupe · score]
  end
  subgraph Core["Career OS · Postgres"]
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

- **Radar** (`src/`): source adapters, normalisation, deduplication and selection. Writes every scan into Career OS.
- **Core** (`careeros/`): FastAPI app, Postgres schema `cos`, background worker, AI layer, Gmail sync, alerts and backups.
- **Web** (`web/`): React 19 + Vite + Tailwind 4 PWA, served as a static bundle by the API.

Read the full [architecture](docs/architecture.md).

## Getting started

Career OS is self-hosted. The reference deployment is a Mac mini running Docker (Postgres) and two launchd services, reachable over Tailscale.

```bash
git clone <repository-url> career-os && cd career-os
uv venv -p 3.13 .venv && uv pip install -e ".[app,career,dev]"
(cd web && npm ci && npm run build)

# Postgres 17 on loopback, and a private runtime file that points at it
PW=$(openssl rand -hex 24)
docker run -d --name career-os-postgres --restart unless-stopped -p 127.0.0.1:55439:5432   -e POSTGRES_USER=career_os -e POSTGRES_DB=career_os -e POSTGRES_PASSWORD=$PW postgres:17
mkdir -p state/career-os && umask 077 && echo "{\"port\": 55439, \"password\": \"$PW\"}" > state/career-os/runtime.json

.venv/bin/python -m careeros setup      # migrations + least-privilege app role
.venv/bin/python -m careeros serve      # http://127.0.0.1:8790
.venv/bin/python -m careeros worker     # background jobs
```

Want to look around first? Two demos run on their own throwaway databases with fictional data (they need the Postgres from the step above):

```bash
# 1. One fictional vacancy, radar to application board, fully offline. A simulated model stands in for the AI: no API key, no mail.
.venv/bin/python examples/demo.py

# 2. A fictional full environment with a web UI (also the source of the screenshots above)
.venv/bin/python scripts/demo.py        # http://127.0.0.1:8791
```

Expected output of `examples/demo.py` (abridged):

```json
{
  "fictional_data": true,
  "simulated_ai": true,
  "radar": { "raw": 2, "unique": 1, "duplicates": 1, "selected": 1, "jobs": 1, "created": 1 },
  "board_after_radar": { "nieuw": 1 },
  "fit": { "status": "ok", "verdict": "apply", "score": 4 },
  "letter": { "status": "draft", "first_line": "Geachte heer, mevrouw,", "signed_by": "Noor Bakker" },
  "board_after_letter": { "voorbereiden": 1 },
  "board_ready": { "klaar": 1 },
  "board_submitted": { "verstuurd": 1 },
  "board_in_process": { "gesprek": 1 },
  "timeline": ["Geselecteerd door de radar", "Beoordeeld: apply · 4/5", "Sollicitatie gestart", "Motivatiebrief geschreven (versie 1)",
               "Motivatiebrief goedgekeurd", "preparing → ready", "ready → submitted", "submitted → in_process"]
}
```

The vacancy, employer ("Havenstad Cargo"), candidate ("Noor Bakker"), CV and letter are made up, and the model is simulated.
Nothing is sent anywhere. `examples/demo.py` points at your local Postgres (`state/career-os/runtime.json`, or `COS_ADMIN_DATABASE_URL`)
and only ever touches its own `career_os_example` database.

Then connect the optional integrations:

```bash
.venv/bin/python -m careeros google-auth    # read-only Gmail
.venv/bin/python -m careeros alerts-setup   # phone alerts via ntfy
```

See [configuration](docs/configuration.md) and [operations](docs/operations.md) for production setup, deploys and backups.

## Privacy & security

- **Your data stays home.** Postgres runs on your own machine; there is no Career OS cloud.
- **Read-only mail.** Gmail access uses the `gmail.readonly` scope. Message bodies are read in memory to classify and are never stored; only sender, subject, a snippet and a one-line summary are kept.
- **Private network only.** The app binds to localhost and is exposed through Tailscale with an allow-list of hosts and tailnet users. Cross-site requests are refused.
- **You press send.** Career OS never submits an application or sends an email on your behalf.
- **Budgeted AI.** Every model call is logged with its cost and capped by a monthly budget.

Details in [security](docs/security.md).

## This repository and the private version

This is the public, self-hostable edition of Career OS. It contains the application code, migrations, tests, documentation and a
fictional demo. It does **not** contain anyone's real search profile, CVs, letters, vacancies, application history, mail, database
dumps, credentials or runtime state; those live only on the machine that runs it (`state/`, `~/.config/careeros/`, all git-ignored).
The author's own production instance runs from a private repository with that personal configuration; the code is the same, the data is not.
The dossier, search profile and AI context you see here are placeholders or fictional examples (`tests/fixtures/`, `examples/`, `scripts/demo.py`).
`python scripts/privacy_scan.py` (also run in CI, next to gitleaks) checks the tracked files for personal paths, real-looking e-mail
addresses and key shapes.

## Documentation

| Guide | |
|---|---|
| [Architecture](docs/architecture.md) | Components, data model, the worker and the AI layer |
| [Configuration](docs/configuration.md) | Search profile, AI models, Gmail, alerts, environment |
| [Operations](docs/operations.md) | Deploys, services, backups, restore tests, troubleshooting |
| [Security](docs/security.md) | Threat model, access control, secrets, data retention |
| [Development](docs/development.md) | Local setup, tests, demo data, conventions |

## Tech stack

Python 3.13 · FastAPI · psycopg 3 · PostgreSQL 17 · React 19 · TypeScript · Vite · Tailwind CSS 4 · TanStack Query · Tailscale · launchd · Docker

## Credits

Career OS builds on [ats-scrapers](https://github.com/kalil0321/ats-scrapers) for hosted ATS data and on [humanizer](https://github.com/blader/humanizer) for the letter style pass. See [THIRD-PARTY.md](THIRD-PARTY.md).

<p align="center"><sub>MIT licensed · © 2026 Trilokx</sub></p>
