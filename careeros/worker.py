"""Background jobs with a run ledger. One long-running process; each job is idempotent and safe to retry."""
from __future__ import annotations

import logging
import os
import shutil
import subprocess
import time
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path

from psycopg.types.json import Jsonb

from . import ai, alerts, db, drive, liveness, logos, offsite, picks, texts

log = logging.getLogger('careeros.worker')
ASSESS_PER_RUN = 15


LATEST_SCAN = "(select id from cos.runs where job = 'radar_scan' and status in ('success', 'degraded') order by started_at desc limit 1)"
SCOPE = {
    # Everything on the board you might act on: what came in with the latest scan, what you kept, what you work on.
    'board': f"""(o.selected_run = {LATEST_SCAN}
                  or (o.triage = 'new' and o.radar_result = 'candidate'
                      and o.last_seen_at >= (select started_at from cos.runs where id = {LATEST_SCAN}))
                  or o.triage = 'saved'
                  or exists (select 1 from cos.applications ap where ap.opportunity_id = o.id and ap.stage in ('interested', 'preparing', 'ready')))""",
    'selection': f"(o.selected_run = {LATEST_SCAN} and o.triage = 'new')",
}


def unassessed(scope: str) -> str:
    return f"""
        from cos.opportunities o
        where {SCOPE[scope]} and o.triage not in ('skipped', 'dismissed') and coalesce(o.liveness, 'unknown') <> 'closed'
          and not exists (select 1 from cos.assessments a where a.opportunity_id = o.id and a.prompt_version = %s)
          -- Two failed attempts in a day: stop spending usage on this one until tomorrow.
          and (select count(*) from cos.ai_calls c where c.opportunity_id = o.id and c.status <> 'ok'
               and c.created_at > now() - interval '1 day') < 2"""


def assess_pending(conn, client) -> bool:
    scope = ai.ai_settings(conn)['auto']
    return (client is not None and scope != 'off'
            and conn.execute('select exists (select 1 ' + unassessed(scope) + ') as e', (ai.FIT_PROMPT_VERSION,)).fetchone()['e'])


def assess_selected(conn, client) -> dict:
    """Assess the radar's latest selection once per prompt version; skipped entirely without a configured model."""
    if client is None:
        return {'skipped': 'no model configured'}
    scope = ai.ai_settings(conn)['auto']
    if scope == 'off':
        return {'skipped': 'automatic assessment is off'}
    client = ai.configured_client(conn, client)
    # Today's selection first, then Jev's shortlist, then the rest of the board by radar score.
    rows = conn.execute('select o.* ' + unassessed(scope) + f''' order by (o.selected_run = {LATEST_SCAN}) desc nulls last,
                        (o.signals->>'ai_route' = 'SHORTLIST') desc nulls last, o.radar_score desc nulls last limit %s''',
                        (ai.FIT_PROMPT_VERSION, ASSESS_PER_RUN)).fetchall()
    done = {'assessed': 0, 'failed': 0, 'cost_usd': 0.0}
    for row in rows:
        try:
            result = ai.assess(conn, client, row)
            conn.commit()
            done['assessed' if result['status'] == 'ok' else 'failed'] += 1
            done['cost_usd'] += result['cost_usd']
        except ai.BudgetExceeded:
            conn.commit()
            done['budget'] = 'reached'
            break
        except ai.AIAuthError:
            raise  # a dead key fails the run loudly instead of 15 quiet 'degraded' misses
        except Exception as exc:
            conn.rollback()
            done['failed'] += 1
            log.warning('assessment failed for %s: %s', row['id'], exc)
    return done


TO_VERIFY = '''
        from cos.opportunities o left join cos.applications a on a.opportunity_id = o.id
        where (o.verified_at is null or o.verified_at < now() - interval '20 hours')
          and coalesce(o.liveness, '') <> 'closed'
          and ((o.triage = 'new' and o.selected_run = (select id from cos.runs where job = 'radar_scan'
                                                       and status in ('success', 'degraded') order by started_at desc limit 1))
               -- the Nieuw lane on the board shows every candidate of the latest scan, so check those too
               or (o.triage = 'new' and a.id is null and o.radar_result = 'candidate'
                   and o.last_seen_at >= (select started_at from cos.runs where job = 'radar_scan'
                                          and status in ('success', 'degraded') order by started_at desc limit 1))
               or (o.triage = 'saved' and a.id is null)
               or a.stage in ('interested', 'preparing', 'ready'))'''


BULK_PER_RUN = 20


def bulk_pending(conn, client) -> bool:
    return (ai.bulk_client() is not None and ai.bulk_spend(conn) < ai.bulk_budget(conn)
            and conn.execute('select exists (select 1 ' + unassessed('board') + f' and o.selected_run is distinct from {LATEST_SCAN}) as e',
                             (ai.FIT_PROMPT_VERSION,)).fetchone()['e'])


def assess_board(conn, client) -> dict:
    """The rest of the board with a cheap model: Jev's shortlist first, capped by its own monthly budget."""
    bulk = ai.bulk_client()
    if bulk is None:
        return {'skipped': 'no OpenRouter key'}
    # Today's selection stays with the subscription model (assess_selected); the cheap model takes the rest.
    rows = conn.execute('select o.* ' + unassessed('board') + f''' and o.selected_run is distinct from {LATEST_SCAN}
                        order by (o.signals->>'ai_route' = 'SHORTLIST') desc nulls last, o.radar_score desc nulls last limit %s''',
                        (ai.FIT_PROMPT_VERSION, BULK_PER_RUN)).fetchall()
    done = {'assessed': 0, 'failed': 0, 'cost_usd': 0.0}
    for row in rows:
        if ai.bulk_spend(conn) >= ai.bulk_budget(conn):
            done['budget'] = 'reached'
            break
        try:
            result = ai.assess(conn, bulk, row, purpose='fit_bulk')
            conn.commit()
            done['assessed' if result['status'] == 'ok' else 'failed'] += 1
            done['cost_usd'] += result['cost_usd']
        except ai.AIAuthError:
            raise
        except Exception as exc:  # one bad call must not stop the run
            conn.rollback()
            done['failed'] += 1
            log.warning('bulk assess failed: %s', exc)
    done['cost_usd'] = round(done['cost_usd'], 4)
    return done


def verify_pending(conn, client) -> bool:
    return conn.execute('select exists (select 1 ' + TO_VERIFY + ') as e').fetchone()['e']


def verify_liveness(conn, client, http=None) -> dict:
    """Re-check open status at the source; a closed vacancy leaves your attention with a timeline entry."""
    rows = conn.execute('select o.id, o.url, o.apply_url, o.closes_at, o.triage, a.id as application_id ' + TO_VERIFY + ' limit 80').fetchall()
    counts = {'open': 0, 'closed': 0, 'unknown': 0}
    with (http or liveness.http_client()) as session:
        for r in rows:
            state = liveness.check(session, r['url'] or r['apply_url'], r['closes_at'])
            counts[state] += 1
            conn.execute('update cos.opportunities set liveness = %s, verified_at = now() where id = %s', (state, r['id']))
            if state == 'closed':
                if r['application_id'] is None and r['triage'] in ('new', 'saved'):
                    conn.execute("update cos.opportunities set triage = 'dismissed', triage_reason = 'Vacature gesloten' where id = %s", (r['id'],))
                conn.execute("insert into cos.events (opportunity_id, application_id, kind, actor, summary) values (%s, %s, 'closed', 'system', 'Vacature is gesloten')",
                             (r['id'], r['application_id']))
            conn.commit()
    return counts


BACKUP_DIR = Path(os.getenv('COS_BACKUP_DIR', str(Path.home() / 'career-os-backups')))
BACKUP_KEEP = 14


def backup_target() -> Path:
    return BACKUP_DIR / f"cos-{datetime.now(UTC):%Y%m%d}.dump"


def backup_pending(conn, client) -> bool:
    return not (backup_target().exists() and backup_target().stat().st_size > 0)


def backup(conn, client) -> dict:
    """Daily pg_dump of the Career OS schema (custom format, restorable with pg_restore). Keeps two weeks."""
    BACKUP_DIR.mkdir(mode=0o700, parents=True, exist_ok=True)
    target = backup_target()
    docker = shutil.which('docker') or next((p for p in ('/opt/homebrew/bin/docker', '/usr/local/bin/docker') if os.path.exists(p)), 'docker')
    partial = target.with_suffix('.partial')
    with open(partial, 'wb') as out:
        subprocess.run([docker, 'exec', 'career-os-postgres', 'pg_dump', '-U', 'career_os', '-d', 'career_os', '-n', 'cos', '-Fc'],
                       stdout=out, stderr=subprocess.PIPE, check=True, timeout=600)
    if partial.stat().st_size < 1024:
        partial.unlink()
        raise RuntimeError('backup is unexpectedly small')
    partial.rename(target)
    target.chmod(0o600)
    for old in sorted(BACKUP_DIR.glob('cos-*.dump'))[:-BACKUP_KEEP]:
        old.unlink()
    return {'file': target.name, 'bytes': target.stat().st_size}


# name: (job, check interval in seconds, precondition). Only real work is recorded in the ledger.
# Employers on any list you see (today, Pijplijn 'Nieuw', saved, applications) whose logo was never looked up,
# or not found a month ago.
LOGO_TARGETS = '''
        from cos.organizations g
        where (g.logo_checked_at is null or (g.logo is null and g.logo_checked_at < now() - interval '30 days'))
          and exists (select 1 from cos.opportunities o left join cos.applications a on a.opportunity_id = o.id
                      where o.organization_id = g.id and (o.selected_run is not null or o.triage = 'saved' or a.id is not null
                            or (o.radar_result = 'candidate' and o.last_seen_at > now() - interval '3 days')))'''
LOGOS_PER_RUN = 60


def logos_pending(conn, client) -> bool:
    return conn.execute('select exists (select 1 ' + LOGO_TARGETS + ') as e').fetchone()['e']


def fetch_logos(conn, client, http=None) -> dict:
    """Look up logos in parallel (network bound); database writes stay on this thread."""
    from concurrent.futures import ThreadPoolExecutor
    jobs = []
    for org in conn.execute('select g.id, g.name ' + LOGO_TARGETS + ' limit %s', (LOGOS_PER_RUN,)).fetchall():
        ops = conn.execute('''select url, apply_url, description, source from cos.opportunities where organization_id = %s
                               order by last_seen_at desc nulls last limit 3''', (org['id'],)).fetchall()
        url = next((o['url'] or o['apply_url'] for o in ops if o['url'] or o['apply_url']), None)
        jobs.append((org, url, '\n'.join(o['description'] or '' for o in ops), ops[0]['source'] if ops else None))
    found = missing = 0
    with (http or logos.http_client()) as h, ThreadPoolExecutor(max_workers=8) as pool:
        results = pool.map(lambda j: logos.find_logo(h, j[0]['name'], j[1], j[2], j[3]), jobs)
        for (org, *_), result in zip(jobs, results):
            if result:
                domain, data, kind = result
                conn.execute('''update cos.organizations set website = coalesce(website, %s), logo = %s, logo_type = %s, logo_checked_at = now()
                                where id = %s''', (f'https://{domain}', data, kind, org['id']))
                found += 1
            else:
                conn.execute('update cos.organizations set logo_checked_at = now() where id = %s', (org['id'],))
                missing += 1
            conn.commit()
    return {'found': found, 'missing': missing}


def mail_pending(conn, client) -> bool:
    from . import gmail
    return client is not None and gmail.connected()


def scan_mail(conn, client) -> dict:
    """Read new mail (inbox, spam, promotions) and update applications; nothing happens without a Gmail token."""
    from . import gmail
    return gmail.scan(conn, ai.configured_client(conn, client))


def cvs_pending(conn, client) -> bool:
    return drive.connected() and drive.folder(conn) is not None


def sync_cvs(conn, client) -> dict:
    """A new CV in the Drive folder becomes the current one; the version it replaces is archived."""
    return drive.sync(conn)


def latest_dump() -> Path | None:
    dumps = sorted(BACKUP_DIR.glob('cos-*.dump'))
    return dumps[-1] if dumps else None


def offsite_pending(conn, client) -> bool:
    dump = latest_dump()
    if not offsite.pending_for(dump):
        return False
    done = conn.execute("""select 1 from cos.runs where job = 'offsite_backup' and status = 'success'
                           and stats->>'uploaded' = %s""", (dump.name + '.age',)).fetchone()
    return done is None


def offsite_backup(conn, client) -> dict:
    """The newest nightly dump, encrypted for the owner's key, to Google Drive; two weeks are kept there."""
    return offsite.run(latest_dump())


def backup_verify_pending(conn, client) -> bool:
    last = conn.execute("select max(started_at) as t from cos.runs where job = 'backup_verify'").fetchone()['t']
    return any(BACKUP_DIR.glob('cos-*.dump')) and (last is None or last < datetime.now(UTC) - timedelta(days=7))


def backup_verify(conn, client) -> dict:
    """Weekly proof that the back-up restores: load the newest dump into a scratch database, count rows, drop it."""
    dumps = sorted(BACKUP_DIR.glob('cos-*.dump'))
    if not dumps:
        raise RuntimeError('geen back-up gevonden')
    docker = shutil.which('docker') or next((p for p in ('/opt/homebrew/bin/docker', '/usr/local/bin/docker') if os.path.exists(p)), 'docker')
    exec_ = [docker, 'exec', '-i', 'career-os-postgres']
    scratch = 'cos_restore_test'
    subprocess.run([*exec_, 'dropdb', '-U', 'career_os', '--if-exists', scratch], check=True, capture_output=True, timeout=120)
    subprocess.run([*exec_, 'createdb', '-U', 'career_os', scratch], check=True, capture_output=True, timeout=120)
    try:
        with open(dumps[-1], 'rb') as dump:
            subprocess.run([*exec_, 'pg_restore', '-U', 'career_os', '-d', scratch, '--no-owner', '--no-privileges'],
                           stdin=dump, check=True, capture_output=True, timeout=600)
        counts = {}
        for table in ('opportunities', 'applications', 'events', 'assessments', 'documents', 'criteria'):
            out = subprocess.run([*exec_, 'psql', '-U', 'career_os', '-d', scratch, '-Atc', f'select count(*) from cos.{table}'],
                                 check=True, capture_output=True, text=True, timeout=60)
            counts[table] = int(out.stdout.strip())
        if counts['opportunities'] == 0 or counts['criteria'] == 0:
            raise RuntimeError(f'back-up herstelt, maar is leeg: {counts}')
        return {'dump': dumps[-1].name, **counts}
    finally:
        subprocess.run([*exec_, 'dropdb', '-U', 'career_os', '--if-exists', scratch], capture_output=True, timeout=120)


RADAR_LABEL = 'com.careeros.job-discovery'
# launchd skips a calendar job when the Mac was off at 08:00 (and a sleeping Mac may run it late): after this time
# the worker starts the morning scan itself when today has none and none is running.
CATCHUP_AFTER = (9, 15)


def _scan_running() -> bool:
    return subprocess.run(['pgrep', '-f', 'src.cli scan'], capture_output=True).returncode == 0


def _kick_radar() -> None:
    subprocess.run(['launchctl', 'kickstart', f'gui/{os.getuid()}/{RADAR_LABEL}'], check=True, capture_output=True, timeout=30)


def radar_catchup_pending(conn, client=None, now: datetime | None = None, running=None) -> bool:
    local = (now or datetime.now(UTC)).astimezone(alerts.LOCAL)
    if (local.hour, local.minute) < CATCHUP_AFTER or shutil.which('launchctl') is None and running is None:
        return False
    start = local.replace(hour=0, minute=0, second=0, microsecond=0)
    scanned = conn.execute("select exists (select 1 from cos.runs where job = 'radar_scan' and started_at >= %s) as e",
                           (start,)).fetchone()['e']
    return not scanned and not (running or _scan_running)()


def radar_catchup(conn, client=None, kick=None) -> dict:
    (kick or _kick_radar)()
    log.warning('no radar scan today yet: started %s', RADAR_LABEL)
    return {'started': RADAR_LABEL}


JOBS = {'radar_catchup': (radar_catchup, 900, radar_catchup_pending), 'verify_liveness': (verify_liveness, 600, verify_pending), 'assess_selected': (assess_selected, 600, assess_pending),
        'backup': (backup, 3600, backup_pending), 'fetch_logos': (fetch_logos, 900, logos_pending),
        'scan_mail': (scan_mail, 900, mail_pending), 'refresh_texts': (texts.refresh, 3600, texts.pending),
        'backup_verify': (backup_verify, 3600, backup_verify_pending), 'alerts': (alerts.check, 1800, alerts.pending),
        'sync_cvs': (sync_cvs, 900, cvs_pending), 'assess_board': (assess_board, 600, bulk_pending),
        'offsite_backup': (offsite_backup, 3600, offsite_pending), 'daily_picks': (picks.run, 900, picks.pending)}


def run_job(name: str, dsn: str | None = None, client=None, force: bool = False) -> dict:
    func, _, pending = JOBS[name]
    run_id = f"{name}-{datetime.now(UTC):%Y%m%d-%H%M%S}-{uuid.uuid4().hex[:6]}"
    with db.connect(dsn or db.app_dsn()) as conn:
        if not force and not pending(conn, client):
            return {'skipped': 'nothing to do'}
        conn.execute("insert into cos.runs (id, job, started_at, status) values (%s, %s, now(), 'running')", (run_id, name))
        conn.commit()
        try:
            stats = func(conn, client)
            status = 'degraded' if stats.get('failed') or stats.get('budget') else 'success'
            conn.execute('update cos.runs set finished_at = now(), status = %s, stats = %s where id = %s', (status, Jsonb(stats), run_id))
        except Exception as exc:
            conn.rollback()
            conn.execute("update cos.runs set finished_at = now(), status = 'failed', error = %s where id = %s", (f'{type(exc).__name__}: {exc}'[:500], run_id))
            stats = {'error': str(exc)}
        conn.commit()
    return stats


def main() -> None:
    from .logs import setup as setup_logging
    setup_logging('%(asctime)s %(levelname)s %(message)s')
    client = ai.client_from_env()
    last: dict[str, float] = {}
    while True:
        for name, (_, interval, _) in JOBS.items():
            if time.monotonic() - last.get(name, -interval) >= interval:
                last[name] = time.monotonic()
                try:
                    log.info('%s: %s', name, run_job(name, client=client))
                except Exception:
                    log.exception('%s crashed', name)
        time.sleep(30)
