# Operations

The runbook for a self-hosted production instance. The reference deployment runs on a macOS host; every step assumes you are logged in there (or prefix commands with `ssh your-host`).

## At a glance

| Component | How it runs | Check |
|---|---|---|
| Web app + API | launchd `com.careeros` → `careeros serve` on `127.0.0.1:8790` | `curl -s localhost:8790/api/health` |
| Worker | launchd `com.careeros.worker` → `careeros worker` | Profile → System, or `cos.runs` |
| Radar | launchd `com.careeros.job-discovery`, daily 08:00 | Today → status card |
| Database | Docker `career-os-postgres` (PostgreSQL 17) | `docker ps` |
| Optional job-board extra | `uv pip install -e ".[boards]"` (JobSpy) in the radar environment | `.venv/bin/python -c 'import jobspy'` |
| Private HTTPS | Docker `careeros-tailscale`, tailnet device `career` | `https://career.<tailnet>.ts.net` |

`GET /api/health` returns `checks: []` when everything is fine; each entry in `checks` names a problem in plain language.

## Deploy

```bash
pgrep -fl "src.cli scan" || zsh ~/career-os/scripts/deploy_careeros.sh
```

Do not deploy while a radar scan runs. The script (`scripts/deploy_careeros.sh`, configurable with `CAREER_OS_HOME` and `CAREER_OS_SHARED`):

1. pulls `main` (fast-forward only);
2. links the shared `data/`, `state/` and `.env` from the shared runtime directory;
3. installs Python dependencies with `uv` and builds the web bundle;
4. runs `careeros setup` (migrations and track backfill);
5. restarts the launchd services and waits for `/api/health`;
6. makes sure the tailnet device and the fallback port are serving.

Migrations are additive and run inside a transaction; a failed migration leaves the previous schema intact and the services keep running the previous code until the restart.

### Rollback

Revert the faulty commit on `main`, push, and deploy again:

```bash
git revert <bad-commit> && git push origin main
ssh your-host 'zsh ~/career-os/scripts/deploy_careeros.sh'
```

Because migrations only add columns and tables, older code runs against a newer schema.

## Logs

| File | Contents |
|---|---|
| `~/career-os/logs/api.log` | API server |
| `~/career-os/logs/worker.log` | Worker jobs |
| `~/career-os-shared/logs/` | Daily radar runs |

Job history with status and errors is also in the database:

```sql
select job, started_at, status, left(error, 120) from cos.runs order by started_at desc limit 20;
```

## Backups

- **Nightly:** `pg_dump` of schema `cos` in custom format to `COS_BACKUP_DIR` (default `~/career-os-backups`), mode `700`. Two weeks are kept.
- **Weekly restore test:** the newest dump is restored into a scratch database inside the container, rows are counted per table, and the scratch database is dropped. A failure raises a phone alert.
- **On demand:** `careeros restore-test`.
- **Off-site:** every night the newest dump is encrypted with [age](https://age-encryption.org) and uploaded to the Google Drive folder *Career OS backups* (14 kept). The host holds only the public recipient (`~/.config/careeros/offsite.env`) and cannot decrypt; the private key is shown once by `careeros offsite-setup` and belongs in a password manager. An alert fires when no off-site copy succeeded for 3 days.

### Restore from Google Drive (host lost)

```bash
age -d -i key.txt cos-YYYYMMDD.dump.age > cos.dump      # key.txt: the AGE-SECRET-KEY from the password manager
docker exec -i career-os-postgres pg_restore -U career_os -d career_os --clean --if-exists --schema cos < cos.dump
```

### Restore

```bash
docker exec -i career-os-postgres pg_restore -U career_os -d career_os --clean --if-exists --schema cos < ~/career-os-backups/cos-YYYYMMDD.dump
launchctl kickstart -k gui/$(id -u)/com.careeros
launchctl kickstart -k gui/$(id -u)/com.careeros.worker
```

Stop the worker first if you restore while it is running.

## Alerts

With `ntfy.env` in place the worker checks every 30 minutes and pushes at most one notification per cause per day. See [configuration](configuration.md#phone-alerts) for the causes.

## Network

- The app listens on loopback only.
- `careeros-tailscale` gives Career OS its own tailnet device and HTTPS certificate. It proxies 443 to `host.docker.internal:8790`.
- `tailscale serve` on the host exposes port **8444** as a fallback. Other ports on the host belong to other apps; the deploy script only ever touches 8444.
- First run of `scripts/careeros_tailnet.sh` prints a login link. Approve it, then disable key expiry for the device in the Tailscale admin console.

## Routine tasks

| Task | Command |
|---|---|
| Run a job now | `.venv/bin/python -c "from careeros.worker import run_job; print(run_job('<job>', force=True))"` |
| Assess the current selection | `careeros assess` |
| Assess the rest of the New lane now | `.venv/bin/python -c "from careeros.worker import run_job; print(run_job('assess_board', force=True))"` |
| Scan mail now | `careeros scan-mail` |
| Reconnect Gmail | `careeros google-auth` |
| New alert topic | `careeros alerts-setup` |
| Start the demo | `.venv/bin/python scripts/demo.py` |

## Troubleshooting

| Symptom | Likely cause | Fix |
|---|---|---|
| Today shows "scan failed" | Source outage or network at 08:00 | Check `~/career-os-shared/logs/`; rerun `scripts/daily_codex_job_discovery.sh` |
| No new fit reports | AI route down or monthly budget reached | Profile → System → AI; `select status, count(*) from cos.ai_calls group by 1` |
| Gmail card says "expired" | Refresh token revoked or consent screen in *Testing* | Publish the consent screen; run `careeros google-auth` |
| `forbidden` in the browser | Host or tailnet user not on the allow-list | Add it to `remote_access` in `state/career-os/runtime.json`, restart the API |
| Board empty after reboot | Docker not started yet | Start Docker Desktop; services retry automatically |

## Self-healing morning scan

launchd starts the radar at 08:00. When the host was off or asleep then, the worker notices: after 09:15 local time (Europe/Amsterdam in the reference deployment), with no radar scan started today and none running, it starts `com.careeros.job-discovery` itself (`radar_catchup`, every 15 minutes). A failed or degraded scan is never restarted automatically; it alerts instead.

## Logs and secrets

`COS_LOG_FORMAT=json` makes the radar and worker write one JSON object per line (`ts`, `level`, `logger`, `msg`, `exc`); without it the text format stays. API keys and bearer tokens are masked in both formats (`careeros/logs.py`). CI runs [gitleaks](https://github.com/gitleaks/gitleaks) over the whole history on every push and pull request; a committed secret fails the build. Run it locally with:

```bash
docker run --rm -v "$PWD:/repo" zricethezav/gitleaks:v8.24.3 detect --source /repo --redact --log-opts="--all"
```

## After a reboot

Auto-login starts Docker, launchd starts the services (`RunAtLoad`, `KeepAlive`) and the tailnet container restarts itself; a missed morning scan is caught up by the worker after 09:15. Verify with `/api/health` and by opening the app on your phone.
