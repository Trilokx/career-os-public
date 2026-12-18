"""Phone alerts via ntfy when Career OS needs you: a failed scan, a stuck job, an old or broken back-up, an expired Gmail link.

The topic is a long random name only you know (ntfy topics are public by name), and messages carry no personal data.
At most one alert per cause per day.
"""
from __future__ import annotations

import os
import secrets
from datetime import UTC, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import httpx
from psycopg.types.json import Jsonb

CONFIG = Path(os.path.expanduser('~/.config/careeros'))
TOPIC_FILE = CONFIG / 'ntfy.env'
SERVER = 'https://ntfy.sh'
LOCAL = ZoneInfo('Europe/Amsterdam')


def topic() -> str | None:
    if os.getenv('COS_NTFY_TOPIC'):
        return os.environ['COS_NTFY_TOPIC']
    if TOPIC_FILE.exists():
        for line in TOPIC_FILE.read_text(encoding='utf-8').splitlines():
            if line.startswith('COS_NTFY_TOPIC='):
                return line.split('=', 1)[1].strip()
    return None


def send(title: str, message: str, priority: str = 'default', http: httpx.Client | None = None) -> None:
    name = topic()
    if not name:
        return
    client = http or httpx.Client(timeout=10.0)
    client.post(f'{SERVER}/{name}', content=message.encode('utf-8'),
                headers={'Title': title, 'Priority': priority, 'Tags': 'briefcase'}).raise_for_status()


def setup() -> None:
    """Create a private topic once and send a test alert; the topic is printed only in your own terminal."""
    CONFIG.mkdir(parents=True, exist_ok=True)
    if not topic():
        TOPIC_FILE.write_text(f'COS_NTFY_TOPIC=careeros-{secrets.token_urlsafe(18)}\n', encoding='utf-8')
        TOPIC_FILE.chmod(0o600)
    send('Career OS', 'Meldingen staan aan. Je hoort alleen iets als er iets misgaat.')
    print(f'Abonneer in de ntfy-app op dit topic (server ntfy.sh):\n  {topic()}')


def problems(conn, now: datetime | None = None) -> dict[str, str]:
    """Causes that need attention right now, as {cause: message without personal data}."""
    from . import gmail
    from .worker import BACKUP_DIR
    now = now or datetime.now(UTC)
    local = now.astimezone(LOCAL)
    found: dict[str, str] = {}
    if (local.hour, local.minute) >= (9, 30):
        start = local.replace(hour=0, minute=0, second=0, microsecond=0)
        ok = conn.execute("""select exists (select 1 from cos.runs where job = 'radar_scan' and status in ('success', 'degraded')
                             and started_at >= %s) as e""", (start,)).fetchone()['e']
        if not ok:
            found['scan'] = 'De radar-scan van vanochtend is niet gelukt of niet gestart.'
    recent = [r['status'] for r in conn.execute('''select status from cos.runs where job = 'radar_scan'
                                                   order by started_at desc limit 2''')]
    if len(recent) == 2 and all(s == 'degraded' for s in recent):
        found['scan_degraded'] = 'De radar-scan is twee dagen op rij maar gedeeltelijk gelukt. Kijk in Systeem wat er misgaat.'
    from . import keys
    last_ai = conn.execute('''select status from cos.ai_calls where created_at > now() - interval '1 day'
                              order by created_at desc limit 1''').fetchone()
    status = keys.key_status()
    if (last_ai and last_ai['status'] == 'auth_error') or status.get('ok') is False:
        found['ai_key'] = 'De AI-sleutel (OpenRouter) werkt niet: ongeldig of tegoed op. Beoordelingen en mail staan stil.'
    elif status.get('ok') and status.get('remaining') is not None and status['remaining'] < keys.LOW_CREDIT_USD:
        found['ai_credit'] = f"Het AI-tegoed is bijna op: ${status['remaining']:.2f} over."
    for job in ('verify_liveness', 'assess_selected', 'backup', 'scan_mail', 'fetch_logos', 'refresh_texts', 'backup_verify', 'sync_cvs', 'assess_board', 'offsite_backup'):
        last = [r['status'] for r in conn.execute('select status from cos.runs where job = %s order by started_at desc limit 3', (job,))]
        if len(last) == 3 and all(s == 'failed' for s in last):
            found[f'job:{job}'] = f'Achtergrondtaak "{job}" is drie keer op rij mislukt.'
    dumps = sorted(BACKUP_DIR.glob('cos-*.dump'))
    if not dumps or datetime.fromtimestamp(dumps[-1].stat().st_mtime, UTC) < now - timedelta(hours=36):
        found['backup'] = 'Er is al meer dan 36 uur geen back-up gemaakt.'
    verify = conn.execute("select status from cos.runs where job = 'backup_verify' order by started_at desc limit 1").fetchone()
    if verify and verify['status'] == 'failed':
        found['restore'] = 'De wekelijkse hersteltest van de back-up is mislukt.'
    from . import offsite
    if offsite.recipient() and offsite.connected():
        last = conn.execute("""select max(finished_at) as t from cos.runs where job = 'offsite_backup' and status = 'success'
                               and stats ? 'uploaded'""").fetchone()['t']
        if last is None or last < now - timedelta(days=3):
            found['offsite'] = 'De externe back-up naar Google Drive is al meer dan 3 dagen niet gelukt.'
    if gmail.connected():
        mail = conn.execute("select status, error from cos.runs where job = 'scan_mail' order by started_at desc limit 1").fetchone()
        error = (mail or {}).get('error') or ''
        # A 401 from the AI provider is not a Gmail problem; only Google's own token errors count here.
        if mail and mail['status'] == 'failed' and 'OpenRouter' not in error and any(k in error for k in ('invalid_grant', 'RefreshError', '401')):
            found['gmail'] = 'De Gmail-koppeling is verlopen. Koppel opnieuw met careeros google-auth.'
    return found


def pending(conn, client=None) -> bool:
    return topic() is not None


def check(conn, client=None, http: httpx.Client | None = None, now: datetime | None = None) -> dict:
    now = now or datetime.now(UTC)
    today = now.astimezone(LOCAL).date().isoformat()
    row = conn.execute("select value from cos.settings where key = 'alerts_sent'").fetchone()
    sent = dict(row['value']) if row else {}
    fired = []
    for cause, message in problems(conn, now).items():
        if sent.get(cause) == today:
            continue
        send('Career OS heeft je nodig', message, 'high' if cause in ('scan', 'restore', 'gmail', 'ai_key') else 'default', http)
        sent[cause] = today
        fired.append(cause)
    conn.execute('''insert into cos.settings (key, value) values ('alerts_sent', %s)
                    on conflict (key) do update set value = excluded.value, updated_at = now()''', (Jsonb(sent),))
    return {'sent': fired}
