"""Daily picks: after the morning scan, prepare the best few vacancies as ready-to-send applications.

For each pick the worker starts the application, writes a tailored CV and a letter (the same one-click package as
the vacancy screen) and sends one phone alert. Nothing is ever sent to an employer: you read it and press send.
"""
from __future__ import annotations

import logging
import re
from datetime import datetime
from zoneinfo import ZoneInfo

from . import ai, alerts, letters, package, trust

log = logging.getLogger('careeros.picks')
AMS = ZoneInfo('Europe/Amsterdam')
PICKS_PER_DAY = 3
MAX_TRUST_CHECKS = 30  # new employers judged per run; known ones are cached
LATEST_SCAN = "(select id from cos.runs where job = 'radar_scan' and status in ('success', 'degraded') order by started_at desc limit 1)"

# Staffing agencies, outsourcers and gig platforms: not the stable employers the search is for.
LOW_QUALITY = re.compile(
    r'mercor|people partners|remotepeople|rise data labs|recruityard|velenosi|cross border|patrique mercier|jobs europe|'
    r'worknomads|teleperformance|concentrix|majorel|transcom|sitel|foundever|webhelp|ttec|taskus|pabum|pavago|'
    r'teams squared|helloteam|neolytix|outsourc|staffing|recruitment|recruiting', re.I)


def _excluded(conn) -> list[str]:
    row = conn.execute('select config from cos.criteria order by version desc limit 1').fetchone()
    return [c.lower() for c in ((row or {}).get('config') or {}).get('mission_matching', {}).get('exclude_companies', [])]


def ran_today(conn) -> bool:
    today = datetime.now(AMS).date()
    row = conn.execute("""select 1 from cos.runs where job = 'daily_picks' and status in ('success', 'degraded')
                          and (started_at at time zone 'Europe/Amsterdam')::date = %s limit 1""", (today,)).fetchone()
    return row is not None


def pending(conn, client=None) -> bool:
    """Once a day, after today's scan finished and after 08:30 Amsterdam."""
    if client is None or ran_today(conn):
        return False
    now = datetime.now(AMS)
    if now.hour * 60 + now.minute < 8 * 60 + 30:
        return False
    scan = conn.execute(f"""select (started_at at time zone 'Europe/Amsterdam')::date as d from cos.runs
                            where id = {LATEST_SCAN}""").fetchone()
    return bool(scan and scan['d'] == now.date())


def candidates(conn, limit: int = PICKS_PER_DAY, client=None) -> list[dict]:
    """The best new vacancies at established employers. Without a model client the trust gate is skipped (tests)."""
    rows = conn.execute(f"""select o.* from cos.opportunities o
                            where o.selected_run = {LATEST_SCAN} and o.triage = 'new'
                              and coalesce(o.liveness, 'unknown') <> 'closed'
                              and not exists (select 1 from cos.applications a where a.opportunity_id = o.id)
                            order by o.radar_score desc nulls last""").fetchall()
    excluded = _excluded(conn)
    picks, checks = [], 0
    for o in rows:
        company = (o['company'] or '').lower()
        if LOW_QUALITY.search(company) or any(x and x in company for x in excluded):
            continue
        if client is not None:
            verdict = trust.cached(trust._org(conn, o))
            if verdict is None:
                if checks >= MAX_TRUST_CHECKS:
                    continue
                try:
                    verdict = trust.check(conn, client, o)
                except ai.BudgetExceeded:
                    break
                checks += 1
                conn.commit()
            if verdict != 'established':
                continue
        picks.append(o)
        if len(picks) >= limit:
            break
    return picks


def sweep(conn, client, limit: int = 120) -> int:
    """Judge every employer in the latest selection that has no verdict yet (cheap, cached for 90 days)."""
    rows = conn.execute(f"""select o.* from cos.opportunities o
                            left join cos.organizations g on g.id = o.organization_id
                            where o.radar_result = 'candidate' and o.triage = 'new'
                              and o.last_seen_at >= (select started_at from cos.runs where id = {LATEST_SCAN})
                              and (g.id is null or g.trust is null or g.trust_checked_at < now() - interval '90 days')
                            limit %s""", (limit,)).fetchall()
    done = 0
    for o in rows:
        if LOW_QUALITY.search(o['company'] or ''):
            continue
        try:
            trust.check(conn, client, o)
        except ai.BudgetExceeded:
            break
        conn.commit()
        done += 1
    return done


def run(conn, client) -> dict:
    if client is None:
        return {'skipped': 'no model configured'}
    client = ai.configured_client(conn, client)
    header = conn.execute("select value from cos.settings where key = 'profile'").fetchone()
    name = (header['value'] if header else {}).get('name', '')
    done, failed, cost = [], [], 0.0
    sweep(conn, client)
    for o in candidates(conn, client=client):
        a = conn.execute("insert into cos.applications (opportunity_id, stage) values (%s, 'preparing') "
                         "on conflict (opportunity_id) do nothing returning *", (o['id'],)).fetchone()
        if not a:
            continue
        conn.execute("update cos.opportunities set triage = 'saved' where id = %s", (o['id'],))
        conn.execute("insert into cos.events (opportunity_id, application_id, kind, actor, summary) "
                     "values (%s, %s, 'stage_changed', 'ai', 'Dagkeuze: sollicitatie klaargezet')", (o['id'], a['id']))
        conn.commit()
        try:
            result = package.build(conn, client, o, a['id'])
            letter = letters.write(conn, client, o, name)
            letters.save(conn, a['id'], o, letter)
            cost += result.get('cost_usd', 0) + letter.get('cost_usd', 0)
            conn.commit()
            done.append(f"{o['title']} · {o['company']}")
        except ai.BudgetExceeded:
            conn.commit()
            failed.append(f"{o['title']} (AI-budget op)")
            break
        except Exception as exc:  # one bad vacancy must not stop the others
            conn.rollback()
            log.exception('daily pick failed for %s', o['id'])
            failed.append(f"{o['title']} ({type(exc).__name__})")
    if done:
        try:
            alerts.send(f'{len(done)} sollicitaties klaar', 'Cv en brief staan klaar in Career OS. Lees na en verstuur:\n- '
                        + '\n- '.join(done))
        except Exception:
            log.exception('daily picks alert failed')
    return {'prepared': len(done), 'picks': done, 'failed': failed, 'cost_usd': round(cost, 6)}
