# Architecture

Career OS is three parts in one repository: the **radar**, which finds vacancies; the **core**, which stores and enriches everything and runs the background work; and the **web app** that you use.

```mermaid
flowchart LR
  subgraph Radar["Radar (src/)"]
    S[Sources] --> N[Normalise] --> F[Filter · dedupe · score] --> SL[Select]
  end
  SL --> Sink[careeros/sink.py] --> DB[(PostgreSQL · schema cos)]
  DB --> API[FastAPI · careeros/api/app.py]
  API --> Web[Web app · PWA]
  Worker[careeros/worker.py] --> DB
  Worker --> AI[AI layer]
  Worker --> Mail[Gmail sync]
  Worker --> Backup[Backups · restore test · alerts]
```

The radar and the core share one PostgreSQL database (schema `cos`). The radar never writes straight to tables; it hands scans to `careeros/sink.py`. The web app talks only to the FastAPI API, which serves both the JSON endpoints and the built static bundle.

## Radar (`src/`)

| Module | Role |
|---|---|
| `sources/ats_scrapers_source.py` | The hosted [ats-scrapers](https://github.com/kalil0321/ats-scrapers) dataset: relevant providers (Greenhouse, Lever, Ashby, Workday, SmartRecruiters, Recruitee, Personio, Teamtailor, Welcome to the Jungle and more) plus **EURES**, the European public employment feed. SQL scoping restricts results to Netherlands roles and remote roles open to Europe or worldwide |
| `sources/job_boards.py` | **Indeed** and **LinkedIn** (only with a direct apply link) through [JobSpy](https://github.com/speedyapply/JobSpy), plus the boards listed in `target_region.boards` (searched at the region's location) when the target region is a chosen work area: one modest round a day without an account, backing off on HTTP 429 |
| `sources/government.py` | Public-sector and municipal vacancy portals (werkenvoornederland.nl and gemeentebanen.nl): sitemap discovery, schema.org `JobPosting` parsing, and full page text when the structured description is thin |
| `sources/remote_boards.py` | **Himalayas** (searched per role family with the target region's country code, so only roles open to someone living there), **Remotive** and **Jobicy** through their official public APIs. Remotive and Jobicy receive one request a day; apply links stay unchanged and the board is credited as the source, as their terms ask. Enabled only with mission matching |
| `sources/recruitee.py` | Employers you follow from the search profile |
| `pipeline/` | Normalisation, title, location, remote and region-lock gates, commute estimate, career-track classification and deduplication |
| `ai/jev.py`, `ai/production.py` | **Jev**, the gatekeeper: every new candidate is screened before the daily selection (see below) |
| `storage/` | SQLite scan history, with stale-run cleanup and cached screening decisions |
| `careeros/sink.py` | Writes each scan and its selection into Career OS |
| `cli.py` | `python -m src.cli scan`, scheduled daily at 08:00 in the reference deployment |

### Work areas

Every job is sorted into one work area: Netherlands, remote from the Netherlands, remote in Europe, remote anywhere, target region on site, or employer in the target region with remote work (`src/pipeline/filters.py`). A job stays when the search profile includes an area that can take it (a worldwide-remote job also suits someone living in the Netherlands). Jobs in the target region are judged as regional jobs: local office-day, commute and on-site rules do not apply, and roles reserved for nationals are filtered out. The region is pure configuration (`target_region` in the search profile, see [configuration](configuration.md)); nothing is built in.

### Mission matching (work from a target region)

With `mission_matching.enabled` in the search profile, `src/pipeline/mission.py` replaces the local location rules. After the cheap hard rules (nationals only, excluded employers and titles, senior titles, other languages, 5+ years, call-centre and heavy engineering roles), every vacancy gets an explainable score from 0 to 100:

| Part | Max | Question |
|---|---|---|
| Route | 40 | Can it be done while living in the target region? Worldwide or an employer there 40, wider-region remote (EMEA) 34, on site in the region 30, Asia/APAC 28, plain "Remote" 16, EU-only 16; country-locked elsewhere, local-language-only and on-site elsewhere are rejected. US working hours cost 12 |
| Role | 25 | The role family of the title, weighted in the profile (implementation/onboarding, immigration and global mobility, functional/application support, government services/PRO, business analysis, recruitment, customer success, operations; quota sales ranks low) |
| Level | 15 | Junior-to-medior; 3+ years asked or enterprise/strategic accounts cost points |
| Salary | 10 | Published pay against your yearly floor (`mission_matching.floor_eur_year`; day and hour rates converted) or, for on-site roles in the region, the monthly floor in its local currency (`target_region.salary_floor_month`); clearly lower pay rejects, unknown pay is neutral |
| Training | 10 | Traineeship, academy, paid certification or training on the job |

Each vacancy carries short `mission_reasons` and `mission_gaps` (stored in `signals`), so the board can say why it is there and what to check. In mission mode the daily selection has no cap on jobs abroad and no slots reserved for local portals. `scripts/criteria_mission.py` writes the profile version that switches it on.

### From thousands of vacancies to a shortlist

```text
read (~12,000)  →  hard rules: duplicates, location, level, region lock, languages, 3+ years, relevance (free)
  →  screening pass: four blocker questions + "worth reviewing?" (~$0.0002 each, cached per vacancy)  →  rejects never reach the board
  →  New: higher-tier fit verdicts first, then the screening shortlist; what the AI advises against folds away
```

**Jev (v4)** answers precise yes/no questions it is good at: does the vacancy require a language other than the working languages, three or more years in this specific field, a senior/lead role, or a specialist qualification? One clear yes (0.80; seniority 0.95) rejects. A low "worth reviewing" (≤ 0.25) rejects too. Thresholds are calibrated against the higher-tier model's verdict: a vacancy rated apply or stretch stays in the New lane even if the screening pass would have filtered it out.

**AI tiers:**

| Tier | Model | Assesses | Cost |
|---|---|---|---|
| Gate | Jev (OpenRouter) | Every new candidate in the daily scan | ~$1/month |
| Fit | GPT-6.1 via a ChatGPT subscription router (Codex) | The whole board: today's selection first, then the shortlist, then the rest; on demand; letters | Subscription |
| Bulk (optional, off) | DeepSeek V4.1 Flash (OpenRouter) | The rest of the New lane when the subscription should be spared | `bulk_budget_usd_month` (0 = off) |

Every fit report keeps verdict and score consistent (skip 1–2, stretch 3, apply 4–5). The New lane shows what the latest scan saw; a card untouched for two weeks leaves the lane unless the AI recommends it.

LinkedIn jobs only count when they carry a direct link to the employer's own application page.

The radar reads its search profile from Career OS (the only source; `COS_CRITERIA_FILE` points at a file for demos and development) and writes every result into it (`CAREER_OS_SINK=true`). Each scan marks its selection with a run id, which is what the board shows as *new*.

## Core (`careeros/`)

### Data model (schema `cos`)

| Table | Holds |
|---|---|
| `opportunities` | Every vacancy the radar has seen: text, source, signals (salary, commute, work mode), track, triage state, liveness |
| `organizations` | Employers, websites and logos |
| `assessments` | Structured AI fit reports (`FitReport`), versioned by prompt |
| `applications` | One per vacancy you pursue, with its stage and dates |
| `events` | The timeline: stage changes, notes, mail, assessments. Append-only |
| `documents` | CVs, letters (with model and review notes) and other files |
| `evidence` | Your projects, results and qualifications, used to ground every report and letter |
| `messages` | Mail metadata, classification and what was done with it. No bodies |
| `criteria` | Versioned search profile |
| `settings` | Profile, AI model, weekly goal, budget |
| `runs`, `ai_calls` | Job runs and every model call with tokens, cost and status |

Migrations live in `careeros/migrations/` and are applied in order by `careeros setup`. They are additive; the application role cannot delete rows.

### Application stages

`careeros/stages.py` is the single source of truth for the board:

```text
interested → preparing → ready → submitted → in_process → offer → accepted
                                       ↘ rejected   ↘ withdrawn   ↘ closed
```

Moves walk one step at a time so the timeline stays complete; a rejection or offer may skip ahead because mail can beat your own bookkeeping. The API, the board and the Gmail scan all use the same `walk()`.

### Background worker (`worker.py`)

One long-running process with a small scheduler. Each job runs only when it has work (`pending`) and its interval has passed.

| Job | Every | Does |
|---|---|---|
| `verify_liveness` | 10 min | Checks that selected vacancies are still open |
| `assess_selected` | 10 min | Writes fit reports for the scope you chose (selection or whole board) |
| `fetch_logos` | 15 min | Finds employer logos |
| `scan_mail` | 15 min | Reads new Gmail messages and updates applications |
| `refresh_texts` | 1 h | Re-fetches thin vacancy texts |
| `backup` | daily | `pg_dump` of schema `cos` in custom format; keeps two weeks |
| `backup_verify` | weekly | Restores the latest dump into a scratch database and counts rows |
| `alerts` | 30 min | Pushes a phone notification when something needs attention |

### AI layer (`ai.py`)

- `call_structured()` sends a prompt with a strict JSON schema and validates the answer with Pydantic. Bounded numbers use `Literal` enums, because strict schemas drop `ge`/`le`.
- Clients: `CodexClient` (OpenAI models through a local router on a ChatGPT subscription) and `OpenRouterClient`. `configured_client(conn)` picks the model chosen in Profile → System.
- Every call is logged in `ai_calls` with its cost and blocked once the monthly budget is reached.
- Letters get a second pass with the bundled humanizer prompt (`prompts/humanizer.md`).

### Application package (`package.py`)

One click on a vacancy (`POST /api/opportunities/{id}/package`) prepares a **tailored CV**, the **motivation letter**
(unless one exists) and **answers to the screening questions** you paste in, plus an **answer sheet** with the fields
every form asks (contact, work authorisation, salary floor, notice period). Nothing is ever sent.

- **Truth by construction:** the master CV (`careeros cv-import <file>`, stored in `cos.settings`) is the only source
  of experience. The model only chooses and orders existing lines by id and writes a headline and a short summary;
  roles, employers, dates, bullets, projects and skills are copied from the master. No role can disappear.
- **Checked:** names and numbers in the summary or the answers that occur neither in the master CV nor in the vacancy
  are listed under *check before sending*; requirements the CV does not cover are listed as gaps, never claimed;
  unknowns such as notice period stay marked as blanks for you to fill in.
- **History:** every version of every document is kept in `cos.document_revisions` (append-only, filled by a trigger).
  Moving an application to *submitted* marks its documents `sent`, so the exact text you sent stays retrievable.
- `GET /api/documents/{id}/view` shows the CV as a clean one-column page to print to PDF.

Cost depends on the configured model and prompt size; every call is logged in `cos.ai_calls`.

### Gmail sync (`gmail.py`)

1. List new messages with `includeSpamTrash`, excluding sent, chats and trash, so inbox, spam and promotions are covered.
2. A cheap pre-filter on keywords and known ATS senders.
3. Candidates are read in memory and classified (`receipt`, `rejection`, `invitation`, `offer`, …) with a confidence level.
4. Matched to an open application by sender domain, company and title.
5. **High confidence and exactly one match** → the stage moves and the step can be undone. **Otherwise** → a one-tap question on Today. Rejections for applications that are already closed are only noted.

### API (`api/app.py`)

A FastAPI app that serves the JSON API under `/api` and the built web bundle at `/`. A guard middleware enforces the host and tailnet-user allow-list and rejects cross-site writes (see [security](security.md)).

## Web app (`web/`)

React 19, TypeScript, Vite and Tailwind CSS 4, with TanStack Query for data. Hash routing keeps it a single static bundle with deep links that survive reloads. A service worker and manifest make it installable; `public/theme.js` applies the saved theme before first paint.

| Screen | Shows |
|---|---|
| Today | Focus for the day, inbox prompts, follow-ups, progress and recent events |
| Board | Lanes or list from new to done, with skip, save, prepare and stage moves |
| Vacancy detail | Role text, fit report, package, letter workspace and timeline |
| Insights | Weekly goal, funnel, results per direction and source, rhythm |
| Profile | Profile, search profile, documents, evidence, goals and system status |

Design tokens live in `src/index.css`; shared components in `src/ui.tsx`. The README mockups are illustrative English mockups of these screens with fictional data; see [assets](assets/README.md).

## Deployment topology

```text
Reference host (macOS)
├── Docker: career-os-postgres (PostgreSQL 17)
├── Docker: careeros-tailscale (own tailnet device "career", HTTPS 443 → app)
├── launchd: com.careeros              → careeros serve  (127.0.0.1:8790)
├── launchd: com.careeros.worker       → careeros worker
└── launchd: com.careeros.job-discovery → radar scan, daily 08:00
```

See [operations](operations.md).
