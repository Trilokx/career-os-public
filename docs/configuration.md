# Configuration

Almost everything is configured in the app itself. Files on disk hold only secrets and machine settings, and they never live in the repository.

## In the app

| Where | Setting |
|---|---|
| Profile → Profile | Name, pitch, current role, education, next step, CVs (synced from a Drive folder), writing sample, **story**, evidence |
| Profile → Search profile → Where you want to work | Any combination of: Netherlands (on site or hybrid), remote from the Netherlands, remote in Europe, remote anywhere, target region on site, employer in the target region with remote work. Drives the sources, the hard rules and AI assessment |
| Profile → Search profile → Hard limits | Minimum salary, working languages, the most years of specific experience a vacancy may ask, senior roles yes/no |
| Profile → Search profile | Titles and priority per direction, travel and office days (Netherlands), followed employers (Recruitee), words that rule a vacancy out |
| Profile → System → AI | Model for the top tier (subscription or OpenRouter) and its scope: *selection* (recommended; the bulk tier covers the rest) or *board* |
| Profile → System → Appearance | Light, dark or system theme |
| Insights | Weekly application goal (tap the ring) |

The search profile is versioned in `cos.criteria`; the radar reads the latest version at the next scan.

## Target region (optional)

A region is configuration, not product: add a `target_region` block to the search profile and it appears as two extra work areas (*region on site*, *employer in the region, remote*). Pay floors are yours to fill in; nothing is assumed when they are empty.

```yaml
target_region:
  enabled: true
  name: Singapore                  # shown in the app and in match reasons
  country_codes: [SG]              # ISO 3166-1 alpha-2
  location_terms: [singapore]      # place names that mark a location inside the region
  nationals_only_terms: [singapore citizens only]
  indeed_country: singapore
  board_location: Singapore
  boards: [indeed, linkedin]       # job boards searched at the region's location
  currency: SGD                    # local pay currency
  salary_floor_month: 5000         # net per month in `currency`; leave empty for no local floor
  search_queries: [Singapore implementation specialist]
```

Use any region name, ISO country codes, local place names and currency. Nothing region-specific is built in. The yearly floor in euro is `mission_matching.floor_eur_year` and is empty until you set it (`scripts/criteria_mission.py --floor-eur-year`).

## Files on the server

All under `~/.config/careeros/` with mode `600`, unless noted.

| File | Contents | Created by |
|---|---|---|
| `ai.env` | `COS_AI_PROVIDER=codex`, `COS_CODEX_MODEL`, `COS_CODEX_HOME`, `COS_CODEX_ROUTER`, `COS_OPENROUTER_MODEL`, `COS_MODEL` | you |
| `openrouter.env` | `OPENROUTER_API_KEY`: the one key for radar, worker and API (see below) | you |
| `anthropic.env` | `ANTHROPIC_API_KEY`, only when neither Codex nor OpenRouter is configured | you |
| `google-client.json` | Google OAuth client of type *Desktop app* | you, from Google Cloud |
| `google-token.json` | Gmail refresh token (read-only scope) | `careeros google-auth` |
| `ntfy.env` | `COS_NTFY_TOPIC`, a random unguessable topic | `careeros alerts-setup` |
| `state/career-os/runtime.json` (repo-relative, git-ignored) | Database port and password, remote-access allow-list | `careeros setup` |

## Environment variables

Each can also be set in the matching file above. Without any AI route the radar and board keep working; only reports and letters pause.

| Variable | Default | Purpose |
|---|---|---|
| `COS_DATABASE_URL` | from `runtime.json` | Application role DSN |
| `COS_ADMIN_DATABASE_URL` | from `runtime.json` | Owner DSN for migrations, backups and the demos |
| `COS_BACKUP_DIR` | `~/career-os-backups` | Where nightly dumps go |
| `COS_AI_PROVIDER` | — | `codex` uses your ChatGPT subscription; otherwise an OpenRouter key, then an Anthropic key |
| `COS_CODEX_MODEL` | `gpt-6.1-sol` | Model for the Codex client |
| `COS_CODEX_HOME` | — | Isolated Codex profile for the app |
| `COS_CODEX_ROUTER` | — | Local router URL, e.g. `http://127.0.0.1:4202` |
| `COS_MODEL` | `claude-opus-5-5` | Fallback Anthropic model identifier and default model label |
| `COS_OPENROUTER_MODEL` | `anthropic/claude-opus-5.5` | Model slug when using OpenRouter |
| `COS_OPENROUTER_FALLBACK_MODELS` | `z-ai/glm-5.3-flash,google/gemini-3.8-flash` | Comma-separated fallback models after provider errors |
| `COS_OPENROUTER_KEY_FILE` | `~/.config/careeros/openrouter.env` | Path to the shared OpenRouter key file |
| `COS_NTFY_TOPIC` | — | Enables phone alerts |
| `COS_BULK_MODEL` | `deepseek/deepseek-v4.1-flash` | Cheap model that assesses the rest of the New lane |
| `COS_LOG_FORMAT` | — | Set to `json` for one JSON object per log line |
| `COS_DEMO_PORT` | `8791` | Port for `scripts/demo.py` |
| `COS_TEST_ADMIN_DSN` | — | Superuser PostgreSQL DSN for the test suite |
| `AI_REQUEST_TIMEOUT_SECONDS` | `60` | Timeout for AI provider requests |
| `CAREER_OS_HOME`, `CAREER_OS_SHARED` | `~/career-os`, `~/career-os-shared` | Paths used by `scripts/deploy_careeros.sh` |

### Radar

Radar flags live in `scripts/job-radar-v2.env` (read by `scripts/daily_codex_job_discovery.sh`), in the environment, or in `.env` for local runs.

| Variable | Purpose |
|---|---|
| `JOB_RADAR_LIMIT` | Vacancies selected per day (shell default `20`) |
| `GOV_SOURCES_ENABLED` | Include public-sector and municipal vacancy portals |
| `GOV_RESERVED_SLOTS` | Places reserved for public-sector sources in the daily selection |
| `CAREER_OS_SINK` | Write every scan into Career OS |
| `COS_CRITERIA_FILE` | Read the search profile from a YAML/JSON file instead of Career OS (demos, development). Production leaves it unset |
| `JOB_BOARDS_ENABLED`, `JOB_BOARDS_QUERIES` | Indeed and LinkedIn via JobSpy, and how many searches per board |
| `JOB_BOARDS_HOURS_OLD` | Maximum age in hours of job-board results (default `72`) |
| `REMOTE_BOARDS_ENABLED`, `REMOTE_BOARDS_QUERIES` | Himalayas, Remotive and Jobicy searches (only with mission matching) |
| `JEV_ENABLED`, `JEV_SHADOW_MODE` | Screening pass as gatekeeper (`true`, `false`), or only observing (`true`, `true`) |
| `JEV_MODEL`, `JEV_BATCH_SIZE` | Screening model and batch size |
| `JEV_BLOCK_AT`, `JEV_BLOCK_SENIORITY_AT` | Probability at which one blocker question rejects (0.80; seniority 0.95) |
| `JEV_REJECT_BELOW`, `JEV_SHORTLIST_MIN_PROBABILITY` | "Worth reviewing" thresholds (0.25 and 0.50 in the reference profile), calibrated against higher-tier verdicts |
| `JEV_HARD_REJECT_MIN_PROBABILITY` | Minimum probability for a hard reject (default `0.97`) |
| `DEEPSEEK_MATCHING_ENABLED`, `DEEPSEEK_SHADOW_MODE` | Optional matching tier and its shadow mode |
| `JOB_MATCH_MODEL`, `JOB_MATCH_REASONING_EFFORT` | Optional matching model slug and reasoning effort |
| `DEEPSEEK_CONCURRENCY`, `DEEPSEEK_REJECT_MIN_CONFIDENCE` | Concurrency cap and minimum confidence for the optional tier |
| `JOB_ENGINE_ROOT` | Repository root override used by the radar CLI |

### One OpenRouter key

The radar (screening), the worker (fit reports, mail) and the API all use **one** key: `~/.config/careeros/openrouter.env`
(`OPENROUTER_API_KEY=…`, mode `600`). `careeros/keys.py` reads it on every call and re-reads it when the file changes,
so a new key works without a restart, and a stale key in a long-running process or an old `.env` cannot shadow it.

A key or credit failure never passes as a quiet `DEGRADED`:

| Where | What happens on 401/402/403 |
|---|---|
| Radar | A free preflight (`GET /api/v1/key`) fails the scan before any work; a 401 during screening stops after the first call and the run ends `FAILED` with an immediate phone alert |
| Worker | The assessment run ends `failed` with the reason; the call is logged as `auth_error`; the 30-minute alert check pushes an authentication alert |
| Health | `/api/health` shows a red `ai` check, or amber when less than $5 credit is left |

Other provider errors are retried with exponential back-off (honouring `Retry-After`); OpenRouter then falls back to
`COS_OPENROUTER_FALLBACK_MODELS` (default `z-ai/glm-5.3-flash,google/gemini-3.8-flash`).

## Gmail

1. In Google Cloud, create a project and enable the **Gmail API**.
2. Configure the OAuth consent screen as **External** and **publish it to production**. In *Testing* mode refresh tokens expire after seven days.
3. Create an OAuth client of type **Desktop app**, download the JSON and place it at `~/.config/careeros/google-client.json` (`chmod 600`).
4. Run `careeros google-auth`. It prints a link and listens on a loopback port. When the server is remote, forward that port over SSH first and open the link locally.
5. The first scan follows within 15 minutes. Profile → System → Gmail shows the status and counts.

The consent screen needs a privacy policy and terms URL; a static page is enough.

## Phone alerts

`careeros alerts-setup` creates a random ntfy topic and shows it once in your terminal. Subscribe to it in the ntfy app. Alerts never contain personal data and fire at most once per cause per day:

- the morning scan did not succeed by 09:30;
- a background job failed three times in a row;
- no backup for more than 36 hours, or the weekly restore test failed;
- the Gmail token expired.

## AI budget

Model calls are capped by the `ai_budget_usd_month` setting (default $30 per month); the optional bulk tier has its own cap, `bulk_budget_usd_month` (set it to 0 to keep it off, as in production). When the cap is reached, calls are logged as `over_budget` and the app keeps working without new reports until the next month.
