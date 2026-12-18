# Configuration

Almost everything is configured in the app itself. Files on disk hold only secrets and machine settings, and they never live in the repository.

## In the app

| Where | Setting |
|---|---|
| Dossier → Profiel | Name, pitch, current role, education, next step, CVs (synced from a Drive folder), writing sample, **Mijn verhaal**, evidence |
| Dossier → Zoekprofiel → Waar wil je werken | Any combination of: Netherlands (on site or hybrid), remote from the Netherlands, remote in Europe, remote anywhere, target region on site, employer in the target region with remote. Drives the sources, the hard rules, Jev and GPT |
| Dossier → Zoekprofiel → Harde grenzen | Minimum salary, languages you work in, the most years of specific experience a vacancy may ask, senior roles yes/no |
| Dossier → Zoekprofiel | Titles and priority per direction, travel and office days (Netherlands), followed employers (Recruitee), words that rule a vacancy out |
| Dossier → Systeem → AI | Model for the top tier (subscription or OpenRouter) and its scope: *selection* (recommended; the bulk tier covers the rest) or *board* |
| Dossier → Systeem → Uiterlijk | Light, dark or system theme |
| Koers | Weekly application goal (tap the ring) |

The search profile is versioned in `cos.criteria`; the radar reads the latest version at the next scan.

## Target region (optional)

A region abroad is configuration, not product: add a `target_region` block to the search profile and it appears as two extra work areas (*region on site*, *employer in the region, remote*). Pay floors are yours to fill in; nothing is assumed when they are empty.

```yaml
target_region:
  enabled: true
  name: Singapore                  # shown in the app and in match reasons
  country_codes: [SG]              # ISO 3166-1 alpha-2
  location_terms: [singapore]      # place names that mark a location inside the region
  nationals_only_terms: [singapore citizens only]
  indeed_country: singapore
  boards: [indeed, linkedin]       # job boards searched at the region's location
  currency: SGD                    # local pay currency
  salary_floor_month: 5000         # net per month in `currency`; leave empty for no local floor
  search_queries: [Singapore implementation specialist]
```

A Gulf example would use `name: Dubai`, `country_codes: [AE]`, `location_terms: [dubai, abu dhabi, united arab emirates]`, `currency: AED` and a floor of your own; the example profile in this repository deliberately ships with a different region. The yearly floor in euro is `mission_matching.floor_eur_year` and is empty in the repository until you set it (`scripts/criteria_mission.py --floor-eur-year`).

## Files on the server

All under `~/.config/careeros/` with mode `600`, unless noted.

| File | Contents | Created by |
|---|---|---|
| `ai.env` | `COS_AI_PROVIDER=codex`, `COS_CODEX_MODEL`, `COS_CODEX_HOME`, `COS_CODEX_ROUTER` | you |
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
| `COS_ADMIN_DATABASE_URL` | from `runtime.json` | Owner DSN for migrations and backups |
| `COS_BACKUP_DIR` | `~/career-os-backups` | Where nightly dumps go |
| `COS_AI_PROVIDER` | — | `codex` uses your ChatGPT subscription; otherwise an OpenRouter key, then an Anthropic key |
| `COS_CODEX_MODEL` | `gpt-6.1-sol` | Model for the Codex client |
| `COS_CODEX_HOME` | — | Isolated Codex profile for the app |
| `COS_CODEX_ROUTER` | — | Local router URL, e.g. `http://127.0.0.1:4202` |
| `COS_OPENROUTER_MODEL` | `anthropic/claude-opus-5.5` | Model slug when using OpenRouter |
| `COS_NTFY_TOPIC` | — | Enables phone alerts |
| `COS_BULK_MODEL` | `deepseek/deepseek-v4.1-flash` | Cheap model that assesses the rest of Nieuw |
| `COS_TEST_ADMIN_DSN` | — | Postgres for the test suite |

### Radar (`scripts/job-radar-v2.env`)

| Variable | Purpose |
|---|---|
| `JOB_RADAR_LIMIT` | Vacancies selected per day |
| `GOV_SOURCES_ENABLED` | Include Dutch government portals |
| `GOV_RESERVED_SLOTS` | Places reserved for Dutch sources in the daily selection |
| `CAREER_OS_SINK` | Write every scan into Career OS |
| `COS_CRITERIA_FILE` | Read the search profile from a YAML/JSON file instead of Career OS (demos, development). Production leaves it unset |
| `JOB_BOARDS_ENABLED`, `JOB_BOARDS_QUERIES` | Indeed and LinkedIn via JobSpy, and how many searches per board |
| `JEV_ENABLED`, `JEV_SHADOW_MODE` | Jev as gatekeeper (`true`, `false`), or only observing (`true`, `true`) |
| `JEV_BLOCK_AT`, `JEV_BLOCK_SENIORITY_AT` | Probability at which one blocker question rejects (0.80; seniority 0.95) |
| `JEV_REJECT_BELOW`, `JEV_SHORTLIST_MIN_PROBABILITY` | "Worth reviewing" thresholds (0.25 and 0.50), calibrated against GPT verdicts |

### One OpenRouter key

The radar (Jev), the worker (fit reports, mail) and the API all use **one** key: `~/.config/careeros/openrouter.env`
(`OPENROUTER_API_KEY=…`, mode `600`). `careeros/keys.py` reads it on every call and re-reads it when the file changes,
so a new key works without a restart, and a stale key in a long-running process or an old `.env` cannot shadow it.
`~/.config/job-radar/openrouter.env` may be a symlink to the same file for older tooling; it is not read by the code.

A key or credit failure never passes as a quiet `DEGRADED`:

| Where | What happens on 401/402/403 |
|---|---|
| Radar | A free preflight (`GET /api/v1/key`) fails the scan before any work; a 401 during Jev stops after the first call and the run ends `FAILED` with an immediate phone alert |
| Worker | The assessment run ends `failed` with the reason; the call is logged as `auth_error`; the 30-minute alert check pushes "AI-sleutel werkt niet" |
| Health | `/api/health` shows a red `ai` check, or amber when less than $5 credit is left |

Other provider errors are retried with exponential back-off (honouring `Retry-After`); OpenRouter then falls back to
`COS_OPENROUTER_FALLBACK_MODELS` (default `z-ai/glm-5.3-flash,google/gemini-3.8-flash`).

## Gmail

1. In Google Cloud, create a project and enable the **Gmail API**.
2. Configure the OAuth consent screen as **External** and **publish it to production**. In *Testing* mode refresh tokens expire after seven days.
3. Create an OAuth client of type **Desktop app**, download the JSON and place it at `~/.config/careeros/google-client.json` (`chmod 600`).
4. Run `careeros google-auth`. It prints a link and listens on a loopback port. When the server is remote, forward that port over SSH first and open the link locally.
5. The first scan follows within 15 minutes. Dossier → Systeem → Gmail shows the status and counts.

The consent screen needs a privacy policy and terms URL; a static page is enough.

## Phone alerts

`careeros alerts-setup` creates a random ntfy topic and shows it once in your terminal. Subscribe to it in the ntfy app. Alerts never contain personal data and fire at most once per cause per day:

- the morning scan did not succeed by 09:30;
- a background job failed three times in a row;
- no backup for more than 36 hours, or the weekly restore test failed;
- the Gmail token expired.

## AI budget

Model calls are capped by the `ai_budget_usd_month` setting (default $30 per month); the optional bulk tier has its own cap, `bulk_budget_usd_month` (set it to 0 to keep it off, as in production). When the cap is reached, calls are logged as `over_budget` and the app keeps working without new reports until the next month.
