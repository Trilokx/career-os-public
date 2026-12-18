# Security

Career OS holds a complete picture of someone's career: CVs, evidence, applications and the mail around them. It is built so that this data stays on hardware you own and is reachable only by you.

## Threat model

| Asset | Threat | Control |
|---|---|---|
| Career data in PostgreSQL | Network exposure | Database bound to loopback in Docker; no public port |
| Web app and API | Access by others on the network or internet | Loopback bind, private-network-only exposure, host and identity allow-list |
| Browser session | Cross-site request forgery | Guard middleware rejects cross-site requests except plain GET navigations; CORS limited to known origins |
| Gmail | Over-broad access, data leakage | `gmail.readonly` scope; bodies never stored; token file `600` |
| Mail content | Prompt injection via email | Mail is passed to the model as untrusted data with a strict output schema; only stage changes from a fixed set are possible, and they are undoable |
| AI spend | Runaway cost | Monthly budget enforced before every call; every call logged |
| Applications | Unwanted submission | The app never sends applications or email. Submitting is always a human action outside the app |
| Backups | Loss or exposure | Daily dumps in a `700` directory, weekly restore test, two weeks retention |

## Access control

The API runs behind a guard middleware (`careeros/api/app.py`) that checks every request:

- **Proxied requests** (anything carrying `X-Forwarded-For`, which `tailscale serve` always adds) need an allowed host **and** an allowed `Tailscale-User-Login` identity, whatever `Host` they claim.
- **Direct requests** are accepted only on `localhost` / `127.0.0.1` at the app's own port.
- An `Origin` outside the known origins is refused, and so is any cross-site request except a top-level page navigation (so links from mail or other apps open normally; cross-site API calls never work).
- Every write needs the custom `X-COS` header, which a browser cannot send cross-site without a CORS preflight that the app never grants.
- API responses are `no-store`; the OpenAPI docs endpoints are disabled.

The allow-list lives in `state/career-os/runtime.json`, outside the repository.

## Database roles

- The **owner** role runs migrations and backups.
- The **application** role used by the API and worker can read and write but cannot `DELETE`. History is append-only: superseded items are marked, not removed.

## Secrets

- No secrets in the repository. `.gitignore` excludes `.env*`, `state/`, `data/`, keys and databases.
- Secrets live in `~/.config/careeros/` (mode `600`) or `state/career-os/runtime.json`.
- Commands that create secrets (`google-auth`, `alerts-setup`) write them to disk and show them only in your own terminal.
- Alert messages never contain names, employers or mail content.

## Data retention

| Data | Kept |
|---|---|
| Vacancies, assessments, applications, events | Indefinitely, as your history |
| Mail | Sender, subject, snippet, one-line summary and classification. Bodies are never written to disk |
| AI calls | Model, purpose, tokens, cost and status. Prompts and answers of assessments are stored as the report itself |
| Backups | 14 days |

## Third parties

| Service | Receives | When |
|---|---|---|
| Vacancy sources | Plain HTTP requests | Daily scan, liveness checks, text refresh |
| AI provider (OpenAI via Codex, OpenRouter or Anthropic) | Vacancy text, relevant evidence, relevant mail text | Assessments, letters, mail classification |
| Google | OAuth and Gmail API calls | Every 15 minutes when connected |
| ntfy.sh | A short message without personal data | Only when something needs attention |
| Tailscale | Encrypted tunnel metadata | Always |

## Reporting a vulnerability

Please report vulnerabilities privately through GitHub's [private vulnerability reporting](https://github.com/Trilokx/career-os-public/security/advisories/new); do not open a public issue. See [SECURITY.md](../SECURITY.md) for supported versions and what to include.
