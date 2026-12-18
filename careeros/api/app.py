from __future__ import annotations

import json
import re
import mimetypes
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal
from uuid import UUID

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, Response
from psycopg.types.json import Jsonb
from psycopg_pool import ConnectionPool
from psycopg.rows import dict_row
from pydantic import BaseModel, Field

from .. import db, keys
from ..picks import LOW_QUALITY
from ..stages import STAGES, TRANSITIONS, StageError, set_stage
from ..stages import stage_path as _stage_path

WEB_DIST = db.ROOT / 'web/dist'
mimetypes.add_type('application/manifest+json', '.webmanifest')
SUMMARY_COLUMNS = '''o.id, o.title, o.company, o.location, o.url, o.track, o.radar_score, o.radar_result, o.triage,
                     o.source, o.liveness, o.verified_at, o.signals, o.first_seen_at, o.last_seen_at, o.closes_at, a.id as application_id, a.stage, fit.verdict, fit.fit_score, fit.summary as fit_summary,
                     o.organization_id, exists (select 1 from cos.organizations g where g.id = o.organization_id and g.logo is not null) as has_logo'''
# Only employers that inspire trust: not judged unknown/avoid by the trust check (careeros/trust.py), not an agency.
TRUSTED = ("not exists (select 1 from cos.organizations g where g.id = o.organization_id and g.trust in ('avoid', 'unknown'))"
           f" and o.company !~* '{LOW_QUALITY.pattern}'")
# Following up an open CV registration at a recruitment agency is noise.
FOLLOW_WORTHY = ("o.title !~* '^open (application|cv)' and not exists (select 1 from cos.organizations g "
                 f"where g.id = o.organization_id and g.trust = 'avoid') and o.company !~* '{LOW_QUALITY.pattern}'")
# Latest AI assessment per opportunity, joined into every list.
FIT_JOIN = ''' left join lateral (select verdict, fit_score, summary from cos.assessments s where s.opportunity_id = o.id
                              order by s.created_at desc limit 1) fit on true'''


class Triage(BaseModel):
    triage: Literal['new', 'saved', 'skipped', 'dismissed']
    reason: str | None = Field(default=None, max_length=500)


class StageChange(BaseModel):
    stage: Literal[STAGES]
    note: str | None = Field(default=None, max_length=2000)


class Note(BaseModel):
    text: str = Field(min_length=1, max_length=4000)


class NewApplication(BaseModel):
    stage: Literal['interested', 'preparing'] = 'interested'


BOARD_COLUMNS = ('nieuw', 'bewaard', 'voorbereiden', 'klaar', 'verstuurd', 'gesprek', 'afgewezen', 'afgerond')
COLUMN_STAGE = {'voorbereiden': 'preparing', 'klaar': 'ready', 'verstuurd': 'submitted', 'gesprek': 'in_process'}
# Fit from the AI when there is one, otherwise the radar's own match; the same number the score ring shows.
ANYWHERE = ("(o.signals->>'work_location_fit' = 'remote_global_confirmed' or o.signals->>'remote_type' = 'worldwide' "
            "or o.signals->>'mission_route' = 'anywhere')")
# Mission scores are already 0-100; older radar scores (about 0-6) are mapped onto that scale.
SCORE = ('coalesce(fit.fit_score * 20, case when o.radar_score > 10 then round(o.radar_score) '
         'else greatest(10, least(99, round(o.radar_score / 5.5 * 100))) end)')
MISSION_ROUTES = {'anywhere', 'region_remote', 'emea', 'asia', 'region_onsite', 'remote_unclear', 'europe_contract'}


class Move(BaseModel):
    opportunity_id: UUID
    to: Literal[BOARD_COLUMNS]
    note: str | None = Field(default=None, max_length=500)


def stage_path(current: str, target: str) -> list[str]:
    try:
        return _stage_path(current, target)
    except StageError as exc:
        raise HTTPException(409, str(exc)) from exc


TRACKS = ('public_sector_digital_process', 'digital_process_business_ops', 'tech_implementation', 'commercial_b2b')


class CriteriaChange(BaseModel):
    """The levers you can pull from the phone; everything else in the configuration stays as it is."""
    track_weights: dict[Literal[TRACKS], float] | None = None
    commute_max_minutes: int | None = Field(default=None, ge=10, le=180)
    commute_max_minutes_low_office: int | None = Field(default=None, ge=10, le=240)
    max_office_days: int | None = Field(default=None, ge=0, le=5)
    public_sector_max_office_days: int | None = Field(default=None, ge=0, le=5)
    salary_floor_month: int | None = Field(default=None, ge=0, le=20000)
    max_longshots_per_run: int | None = Field(default=None, ge=0, le=10)
    exclude_title_terms: list[str] | None = Field(default=None, max_length=60)
    # Job titles per direction: the radar searches the sources with these, so this changes what comes in.
    track_titles: dict[Literal[TRACKS], list[str]] | None = None
    target_region_enabled: bool | None = None
    # Employers followed directly through their Recruitee career site (slug as in https://<slug>.recruitee.com).
    recruitee: list[str] | None = Field(default=None, max_length=80)
    # Where you want to work; any combination (see src/pipeline/filters.py WORK_AREAS).
    work_areas: list[Literal['nl', 'remote_nl', 'remote_eu', 'remote_anywhere', 'region_onsite', 'region_remote']] | None = None
    # Hard limits: languages you work in, most years of specific experience a vacancy may ask, and senior roles.
    accepted_languages: list[str] | None = Field(default=None, max_length=12)
    experience_reject_years: int | None = Field(default=None, ge=1, le=15)
    reject_too_senior: bool | None = None


class MessageApply(BaseModel):
    stage: Literal[STAGES]


class Goal(BaseModel):
    target: int = Field(ge=1, le=50)


class AISettings(BaseModel):
    model: str | None = Field(default=None, max_length=100)
    auto: Literal['board', 'selection', 'off'] | None = None


class PackageRequest(BaseModel):
    questions: list[str] = Field(default_factory=list, max_length=30)
    letter: bool = True


class DocumentEdit(BaseModel):
    content: str = Field(max_length=20000)


class ProfileHeader(BaseModel):
    name: str = Field(default='', max_length=120)
    now: str = Field(max_length=200)
    education: str = Field(max_length=200)
    next: str = Field(max_length=300)
    pitch: str = Field(max_length=500)


def apply_criteria(config: dict, change: CriteriaChange) -> tuple[dict, list[str]]:
    """Return the new configuration and a Dutch description of what changed; raises ValueError when the radar would reject it."""
    from src.config.models import JobSearchConfig
    new = json.loads(json.dumps(config))
    loc, prefs, appl = new.setdefault('location', {}), new.setdefault('preferences', {}), new.setdefault('application', {})
    notes: list[str] = []

    def put(target: dict, key: str, value, label: str):
        if value is not None and target.get(key) != value:
            target[key] = value
            notes.append(label)

    for track, weight in (change.track_weights or {}).items():
        put(new.setdefault('career_tracks', {}).setdefault(track, {}), 'weight', round(min(max(weight, 0.0), 1.0), 2), 'voorrang richtingen')
    put(loc, 'commute_max_minutes', change.commute_max_minutes, 'reistijd')
    put(loc, 'commute_max_minutes_low_office', change.commute_max_minutes_low_office, 'reistijd bij weinig kantoor')
    if change.max_office_days is not None:
        put(loc, 'reject_office_days_per_week_gte', change.max_office_days + 1, 'kantoordagen')
    if change.public_sector_max_office_days is not None:
        put(loc, 'public_sector_reject_office_days_per_week_gte', change.public_sector_max_office_days + 1, 'kantoordagen overheid')
    if change.salary_floor_month is not None:
        put(prefs, 'salary_hard_floor', float(change.salary_floor_month * 12), 'minimumsalaris')
    put(appl, 'max_longshots_per_run', change.max_longshots_per_run, 'longshots')
    if change.exclude_title_terms is not None:
        terms = list(dict.fromkeys(t.strip().lower() for t in change.exclude_title_terms if t.strip()))
        put(new, 'exclude_title_terms', terms, 'uitsluitingen')
    for track, titles in (change.track_titles or {}).items():
        clean = list(dict.fromkeys(t.strip() for t in titles if t.strip()))[:40]
        if not clean:
            raise ValueError(f'{track}: minstens één functietitel nodig')
        put(new.setdefault('career_tracks', {}).setdefault(track, {}), 'titles', clean, 'zoektermen')
    if change.recruitee is not None:
        slugs = list(dict.fromkeys(s.strip().lower() for s in change.recruitee if s.strip()))
        if any(not re.fullmatch(r'[a-z0-9][a-z0-9-]{0,62}', s) for s in slugs):
            raise ValueError('ongeldige Recruitee-naam')
        put(new.setdefault('employer_sources', {}), 'recruitee', slugs, 'werkgevers')
    if change.target_region_enabled is not None:
        put(new.setdefault('target_region', {}), 'enabled', change.target_region_enabled, 'doelregio')
    if change.work_areas is not None:
        areas = [a for a in ('nl', 'remote_nl', 'remote_eu', 'remote_anywhere', 'region_onsite', 'region_remote') if a in change.work_areas]
        if not areas:
            raise ValueError('kies minstens één werkgebied')
        put(new, 'work_areas', areas, 'werkgebieden')
        # The target-region switch follows the areas, so everything that still reads it agrees.
        put(new.setdefault('target_region', {}), 'enabled', any(a.startswith('region') for a in areas), 'doelregio')
    if change.accepted_languages is not None:
        languages = list(dict.fromkeys(l.strip().lower() for l in change.accepted_languages if l.strip()))
        if not languages:
            raise ValueError('kies minstens één taal')
        put(prefs, 'accepted_languages', languages, 'talen')
    level = new.setdefault('career_level', {})
    put(level, 'experience_reject_years', change.experience_reject_years, 'ervaringsgrens')
    put(level, 'reject_too_senior', change.reject_too_senior, 'senior-rollen')
    if notes:
        new['updated_at'] = datetime.now(UTC).date().isoformat()
    JobSearchConfig.model_validate(new)
    return new, list(dict.fromkeys(notes))


SCAN_STALE_HOURS = 26


def health_checks(last: dict | None, history: list[dict], now: datetime | None = None) -> list[dict]:
    """Red/amber signals only; a quiet system has an empty list. history[0] is the latest scan's stats."""
    now = now or datetime.now(UTC)
    if not last:
        return [{'level': 'red', 'check': 'scan', 'detail': 'Nog geen scan'}]
    checks = []
    age = (now - last['started_at']).total_seconds() / 3600
    if age > SCAN_STALE_HOURS:
        checks.append({'level': 'red', 'check': 'scan', 'detail': f'Laatste geslaagde scan {age:.0f} uur geleden'})
    if last['status'] == 'degraded':
        checks.append({'level': 'amber', 'check': 'scan', 'detail': 'Laatste scan gedeeltelijk geslaagd'})
    latest = history[0] if history else {}
    current = latest.get('providers', {})
    # Compare only with scans that used the same search profile: a deliberate change (e.g. the Netherlands switched off)
    # is not a broken source.
    profile = (latest.get('criteria_snapshot') or {}).get('sha256')
    earlier = [h for h in history[1:] if (h.get('criteria_snapshot') or {}).get('sha256') == profile]
    for provider in sorted({p for h in earlier for p in (h.get('providers') or {})}):
        previous = sorted((h.get('providers') or {}).get(provider, 0) for h in earlier)
        median = previous[len(previous) // 2]
        count = current.get(provider, 0)
        # A source that used to deliver and suddenly returns little or nothing has usually changed or broken.
        if median >= 5 and count < 0.3 * median:
            checks.append({'level': 'amber', 'check': f'bron:{provider}', 'detail': f'{count} vacatures, normaal ~{median}'})
    return checks


def backup_checks(last_backup: datetime | None, now: datetime | None = None) -> list[dict]:
    now = now or datetime.now(UTC)
    if last_backup is None or (now - last_backup).total_seconds() > 36 * 3600:
        return [{'level': 'red', 'check': 'backup', 'detail': 'Geen recente back-up'}]
    return []


def remote_access() -> dict:
    """Same allowlist as v1: tailnet hosts reached through `tailscale serve` plus permitted Tailscale logins."""
    try:
        remote = json.loads(db.RUNTIME.read_text()).get('remote_access') or {}
    except (OSError, ValueError):
        remote = {}
    return {'hosts': {h.lower() for h in remote.get('hosts', [])}, 'users': {u.casefold() for u in remote.get('tailscale_users', [])}}


def create_app(dsn: str | None = None, port: int = 8790, remote: dict | None = None) -> FastAPI:
    remote = remote if remote is not None else remote_access()
    local_hosts = {f'127.0.0.1:{port}', f'localhost:{port}'}
    origins = {f'http://{h}' for h in local_hosts} | {f'https://{h}' for h in remote['hosts']}

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        app.state.pool = ConnectionPool(dsn or db.app_dsn(), min_size=1, max_size=4, kwargs={'row_factory': dict_row}, open=True)
        yield
        app.state.pool.close()

    app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)

    @app.middleware('http')
    async def guard(request: Request, call_next):
        host = (request.headers.get('host') or '').lower()
        # `tailscale serve` passes the client's Host header through unchanged but always adds X-Forwarded-For and
        # sets the identity headers itself. Anything proxied must carry an allowed identity, whatever Host it claims.
        if 'x-forwarded-for' in request.headers:
            allowed = host in remote['hosts'] and request.headers.get('tailscale-user-login', '').casefold() in remote['users']
        else:
            allowed = host in local_hosts
        origin = request.headers.get('origin')
        # Following a link from elsewhere (a mail, a chat, the installed app) is a cross-site *navigation* to the page;
        # that is fine for an allowed identity. Cross-site calls to the API or for page resources stay blocked.
        navigation = (request.method in {'GET', 'HEAD'} and request.headers.get('sec-fetch-mode') == 'navigate'
                      and not request.url.path.startswith('/api/'))
        cross_site = request.headers.get('sec-fetch-site') == 'cross-site' and not navigation
        if not allowed or (origin and origin not in origins) or cross_site:
            return JSONResponse({'error': 'forbidden'}, status_code=403)
        # A custom header cannot be sent cross-site without a CORS preflight, which this app never grants.
        if request.method not in {'GET', 'HEAD'} and request.headers.get('x-cos') != '1':
            return JSONResponse({'error': 'forbidden'}, status_code=403)
        response = await call_next(request)
        if 'Cache-Control' not in response.headers or request.url.path.startswith('/api/') and not request.url.path.startswith('/api/logos/'):
            response.headers['Cache-Control'] = 'no-store' if request.url.path.startswith('/api/') else 'no-cache'
        response.headers['X-Content-Type-Options'] = 'nosniff'
        response.headers['Referrer-Policy'] = 'no-referrer'
        response.headers.setdefault('Content-Security-Policy', ("default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; "
                                                                "connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'"))
        return response

    def conn(request: Request):
        return request.app.state.pool.connection()

    def target_terms(c) -> list[str]:
        row = c.execute('select config from cos.criteria order by version desc limit 1').fetchone()
        return list(((row or {}).get('config') or {}).get('target_region', {}).get('location_terms') or [])

    def latest_scan(c):
        return c.execute("select * from cos.runs where job = 'radar_scan' and status in ('success', 'degraded') order by started_at desc limit 1").fetchone()

    @app.get('/api/health')
    def health(request: Request):
        with conn(request) as c:
            last = latest_scan(c)
            history = c.execute('''select stats from cos.runs where job = 'radar_scan' and status in ('success', 'degraded')
                                   order by started_at desc limit 8''').fetchall()
            backup = c.execute("select max(finished_at) as at from cos.runs where job = 'backup' and status = 'success'").fetchone()['at']
            return {'database': 'ok', 'last_scan': last and {'at': last['started_at'], 'status': last['status']},
                    'opportunities': c.execute('select count(*) as n from cos.opportunities').fetchone()['n'],
                    'checks': health_checks(last, [h['stats'] for h in history]) + backup_checks(backup)
                              + keys.credit_checks(keys.key_status())}

    @app.get('/api/today')
    def today(request: Request):
        with conn(request) as c:
            last = latest_scan(c)
            run = last['id'] if last else ''
            apps = f'''select {SUMMARY_COLUMNS}, a.submitted_at from cos.applications a join cos.opportunities o on o.id = a.opportunity_id{FIT_JOIN}'''
            # Work you can finish yourself, the nearest deadline first.
            todo = c.execute(apps + """ where a.stage in ('ready', 'preparing', 'interested')
                                    and coalesce(o.liveness, 'unknown') <> 'closed' and (o.closes_at is null or o.closes_at >= now())
                                    order by o.closes_at nulls last, (a.stage = 'ready') desc, a.updated_at""").fetchall()
            submitted = apps + " where a.stage = 'submitted' and "
            follow_up = c.execute(submitted + """coalesce(a.follow_up_at, (a.submitted_at + interval '10 days')::date) <= current_date
                                    and a.submitted_at > now() - interval '35 days' and """ + FOLLOW_WORTHY + " order by a.submitted_at").fetchall()
            # Five weeks without a word is an answer; offer to close these instead of nagging.
            silent = c.execute(submitted + "a.submitted_at <= now() - interval '35 days' and " + FOLLOW_WORTHY
                               + " order by a.submitted_at").fetchall()
            selection = f'''select {SUMMARY_COLUMNS} from cos.opportunities o left join cos.applications a on a.opportunity_id = o.id{FIT_JOIN}
                             where o.triage = 'new' and o.selected_run = %s and coalesce(o.liveness, 'unknown') <> 'closed'
                               and coalesce(fit.verdict, '') <> 'skip' and {TRUSTED} '''  # what the AI advises against is no top pick
            # Verified-open first; Dutch roles before international longshots; then fit and radar score.
            picks = c.execute(selection + ''' order by (o.liveness = 'open') desc nulls last,
                                (o.source in ('government-nl', 'employer-nl') or o.signals->>'employer_geo' = 'netherlands') desc,
                                fit.fit_score desc nulls last, o.radar_score desc nulls last limit 3''', (run,)).fetchall()
            remaining = c.execute('select count(*) as n from (' + selection + ') s', (run,)).fetchone()['n'] - len(picks)
            stages = {r['stage']: r['n'] for r in c.execute('select stage, count(*) as n from cos.applications group by 1')}
            inbox = c.execute('''select e.occurred_at, e.kind, e.summary, e.opportunity_id, o.title, o.company from cos.events e
                                 left join cos.opportunities o on o.id = e.opportunity_id
                                 where e.actor in ('system', 'ai') and e.kind <> 'discovered' and e.occurred_at > now() - interval '3 days'
                                 order by e.occurred_at desc limit 6''').fetchall()
            focus = ({'kind': 'ready' if todo[0]['stage'] == 'ready' else 'prepare', 'item': todo[0]} if todo
                     else {'kind': 'pick', 'item': picks[0]} if picks
                     else {'kind': 'follow_up', 'item': follow_up[0]} if follow_up else None)
            return {'focus': focus, 'picks': picks, 'more': max(remaining, 0), 'todo': todo, 'follow_up': follow_up, 'silent': silent,
                    'pipeline': {'ready': stages.get('ready', 0), 'preparing': stages.get('preparing', 0) + stages.get('interested', 0),
                                 'active': stages.get('submitted', 0) + stages.get('in_process', 0), 'offers': stages.get('offer', 0),
                                 'rejected': stages.get('rejected', 0)},
                    'inbox': inbox, 'last_scan': last and {'at': last['started_at'], 'status': last['status']}}

    @app.get('/api/opportunities')
    def opportunities(request: Request, view: Literal['current', 'saved', 'applications', 'all'] = 'current',
                      q: str = '', limit: int = 50, offset: int = 0, sort: Literal['default', 'score', 'deadline'] = 'default',
                      track: str = '', anywhere: bool = False, region: bool = False, route: str = '', training: bool = False,
                      min_score: int = 0):
        where, params = ['true'], []
        with conn(request) as c:
            if view == 'current':
                last = latest_scan(c)
                where.append("o.radar_result = 'candidate' and o.triage = 'new' and coalesce(o.liveness, 'unknown') <> 'closed' "
                             "and o.last_seen_at >= %s and " + TRUSTED)
                params.append(last['started_at'] if last else datetime(1970, 1, 1, tzinfo=UTC))
            elif view == 'saved':
                where.append("o.triage = 'saved' and a.id is null")
            elif view == 'applications':
                where.append('a.id is not null')
            if q.strip():
                where.append("to_tsvector('dutch', o.title || ' ' || o.company || ' ' || o.location) @@ plainto_tsquery('dutch', %s)")
                params.append(q.strip())
            if track:
                where.append('o.track = %s')
                params.append(track)
            if anywhere:  # remote with no residence requirement: workable from abroad
                where.append(ANYWHERE)
            if region:  # located in the target region of the search profile (terms are matched as whole words)
                terms = [re.escape(t.lower()) for t in target_terms(c) if t.strip()]
                where.append("o.location ~* %s" if terms else 'false')
                if terms:
                    params.append(r'\m(' + '|'.join(terms) + r')\M')
            routes = [r for r in route.split(',') if r in MISSION_ROUTES]
            if routes:  # the mission's route to the target region (src/pipeline/mission.py)
                where.append("o.signals->>'mission_route' = any(%s)")
                params.append(routes)
            if training:
                where.append("(o.signals->>'training')::boolean")
            if min_score:
                where.append(f'{SCORE} >= %s')
                params.append(min_score)
            clause = ' and '.join(where)
            total = c.execute(f'select count(*) as n from cos.opportunities o left join cos.applications a on a.opportunity_id = o.id{FIT_JOIN} where {clause}', params).fetchone()['n']
            order = (f'{SCORE} desc nulls last, o.last_seen_at desc' if sort == 'score' else
                     'o.closes_at asc nulls last, o.last_seen_at desc' if sort == 'deadline' else
                     'a.updated_at desc' if view == 'applications' else
                     'o.selected_at desc nulls last, o.radar_score desc nulls last' if view == 'current' else
                     'o.radar_score desc nulls last, o.last_seen_at desc')
            items = c.execute(f'''select {SUMMARY_COLUMNS} from cos.opportunities o left join cos.applications a on a.opportunity_id = o.id{FIT_JOIN}
                                  where {clause} order by {order} limit %s offset %s''',
                              [*params, min(max(limit, 1), 200), max(offset, 0)]).fetchall()
            return {'items': items, 'total': total}

    @app.get('/api/opportunities/{opportunity_id}')
    def opportunity(request: Request, opportunity_id: UUID):
        with conn(request) as c:
            o = c.execute('''select o.*, exists (select 1 from cos.organizations g where g.id = o.organization_id and g.logo is not null) as has_logo
                             from cos.opportunities o where o.id = %s''', (opportunity_id,)).fetchone()
            if not o:
                raise HTTPException(404, 'not found')
            a = c.execute('select * from cos.applications where opportunity_id = %s', (opportunity_id,)).fetchone()
            return {'opportunity': o, 'application': a,
                    'events': c.execute('select * from cos.events where opportunity_id = %s order by occurred_at desc, id desc limit 100', (opportunity_id,)).fetchall(),
                    'assessments': c.execute('select * from cos.assessments where opportunity_id = %s order by created_at desc', (opportunity_id,)).fetchall(),
                    'documents': c.execute('''select id, kind, title, status, version, external_url, updated_at, content, notes, source, model
                                              from cos.documents where application_id = %s order by updated_at desc''', (a['id'],)).fetchall() if a else []}

    @app.post('/api/opportunities/{opportunity_id}/triage')
    def triage(request: Request, opportunity_id: UUID, body: Triage):
        with conn(request) as c, c.transaction():
            o = c.execute('update cos.opportunities set triage = %s, triage_reason = %s where id = %s returning id, title',
                          (body.triage, body.reason, opportunity_id)).fetchone()
            if not o:
                raise HTTPException(404, 'not found')
            c.execute("insert into cos.events (opportunity_id, kind, actor, summary, data) values (%s, 'triaged', 'user', %s, %s)",
                      (opportunity_id, {'saved': 'Bewaard', 'skipped': 'Overgeslagen', 'dismissed': 'Gesloten', 'new': 'Teruggezet'}[body.triage],
                       Jsonb(body.model_dump())))
            return {'id': o['id'], 'triage': body.triage}

    @app.post('/api/opportunities/{opportunity_id}/application', status_code=201)
    def start_application(request: Request, opportunity_id: UUID, body: NewApplication):
        with conn(request) as c, c.transaction():
            if not c.execute('select 1 from cos.opportunities where id = %s', (opportunity_id,)).fetchone():
                raise HTTPException(404, 'not found')
            a = c.execute('insert into cos.applications (opportunity_id, stage) values (%s, %s) on conflict (opportunity_id) do nothing returning *',
                          (opportunity_id, body.stage)).fetchone()
            if not a:
                raise HTTPException(409, 'application exists')
            c.execute("update cos.opportunities set triage = 'saved' where id = %s", (opportunity_id,))
            c.execute("insert into cos.events (opportunity_id, application_id, kind, actor, summary) values (%s, %s, 'stage_changed', 'user', 'Sollicitatie gestart')",
                      (opportunity_id, a['id']))
            return a

    @app.post('/api/applications/{application_id}/stage')
    def change_stage(request: Request, application_id: UUID, body: StageChange):
        with conn(request) as c, c.transaction():
            a = c.execute('select * from cos.applications where id = %s for update', (application_id,)).fetchone()
            if not a:
                raise HTTPException(404, 'not found')
            if body.stage not in TRANSITIONS[a['stage']]:
                raise HTTPException(409, f"{a['stage']} → {body.stage} is not allowed")
            return set_stage(c, a, body.stage, body.note)

    @app.get('/api/board')
    def board(request: Request):
        """The whole flow in columns: what came in, what you kept, what you are working on, what is out, what ended."""
        with conn(request) as c:
            last = latest_scan(c)
            since = last['started_at'] if last else datetime(1970, 1, 1, tzinfo=UTC)
            base = f'''select {SUMMARY_COLUMNS}, a.submitted_at, a.updated_at as stage_at, {SCORE} as score
                       from cos.opportunities o left join cos.applications a on a.opportunity_id = o.id{FIT_JOIN} where '''
            where = {
                # GPT has the last word: what it rated apply or stretch stays in Nieuw even if Jev screened it out.
                'nieuw': ("a.id is null and o.triage = 'new' and (o.radar_result = 'candidate' or (o.radar_result = 'jev_reject' "
                          "and (select s.verdict from cos.assessments s where s.opportunity_id = o.id order by s.created_at desc limit 1) "
                          "in ('apply', 'stretch'))) and coalesce(o.liveness, 'unknown') <> 'closed' "
                          # Two weeks untouched is an answer too; what the AI recommends stays until you decide.
                          "and (coalesce(o.first_seen_at, o.last_seen_at) >= now() - interval '14 days' or (select s.verdict from cos.assessments s "
                          "where s.opportunity_id = o.id order by s.created_at desc limit 1) in ('apply', 'stretch')) "
                          "and o.last_seen_at >= %(since)s",
                          # GPT's apply/stretch first, then Jev's shortlist, then the rest by score.
                          "(fit.verdict in ('apply', 'stretch')) desc nulls last, (o.signals->>'ai_route' = 'SHORTLIST') desc nulls last, "
                          "score desc nulls last", 60),
                'bewaard': ("a.id is null and o.triage = 'saved' and coalesce(o.liveness, 'unknown') <> 'closed'", 'score desc nulls last', 60),
                'voorbereiden': ("a.stage in ('interested', 'preparing')", 'o.closes_at nulls last, a.updated_at desc', 60),
                'klaar': ("a.stage = 'ready'", 'o.closes_at nulls last', 60),
                'verstuurd': ("a.stage = 'submitted'", 'a.submitted_at desc nulls last', 60),
                'gesprek': ("a.stage in ('in_process', 'offer', 'accepted')", 'a.updated_at desc', 60),
                'afgewezen': ("a.stage = 'rejected'", 'a.updated_at desc', 30),
                'afgerond': ("a.stage in ('withdrawn', 'closed')", 'a.updated_at desc', 30),
            }
            columns = {}
            for name, (clause, order, limit) in where.items():
                items = c.execute(f'{base}{clause} order by {order} limit {limit}', {'since': since}).fetchall()
                total = c.execute(f'select count(*) as n from cos.opportunities o left join cos.applications a on a.opportunity_id = o.id where {clause}',
                                  {'since': since}).fetchone()['n']
                columns[name] = {'items': items, 'total': total}
            return {'columns': columns}

    @app.post('/api/board/move')
    def move(request: Request, body: Move):
        """Drag a card to a column; the server takes the real steps so stage rules and the timeline stay intact."""
        with conn(request) as c, c.transaction():
            o = c.execute('select id, triage from cos.opportunities where id = %s for update', (body.opportunity_id,)).fetchone()
            if not o:
                raise HTTPException(404, 'not found')
            a = c.execute('select * from cos.applications where opportunity_id = %s for update', (body.opportunity_id,)).fetchone()
            if body.to in ('nieuw', 'bewaard'):
                if a:
                    raise HTTPException(409, 'Er loopt al een sollicitatie; trek die in via Afgerond.')
                triage = 'new' if body.to == 'nieuw' else 'saved'
                c.execute('update cos.opportunities set triage = %s where id = %s', (triage, o['id']))
                c.execute("insert into cos.events (opportunity_id, kind, actor, summary) values (%s, 'triaged', 'user', %s)",
                          (o['id'], 'Bewaard' if triage == 'saved' else 'Teruggezet'))
                return {'ok': True}
            if body.to == 'afgewezen':
                if not a or 'rejected' not in TRANSITIONS[a['stage']]:
                    raise HTTPException(409, 'Alleen een verstuurde sollicitatie kan worden afgewezen; kies anders Gestopt.')
                set_stage(c, a, 'rejected', body.note)
                return {'ok': True}
            if body.to == 'afgerond':
                if not a:
                    c.execute("update cos.opportunities set triage = 'skipped' where id = %s", (o['id'],))
                    c.execute("insert into cos.events (opportunity_id, kind, actor, summary) values (%s, 'triaged', 'user', 'Overgeslagen')", (o['id'],))
                    return {'ok': True}
                end = next((s for s in ('withdrawn', 'closed') if s in TRANSITIONS[a['stage']]), None)
                if not end:
                    raise HTTPException(409, 'Deze sollicitatie is al afgerond.')
                set_stage(c, a, end, body.note)
                return {'ok': True}
            target = COLUMN_STAGE[body.to]
            if not a:
                a = c.execute("insert into cos.applications (opportunity_id, stage) values (%s, 'interested') returning *", (o['id'],)).fetchone()
                c.execute("update cos.opportunities set triage = 'saved' where id = %s", (o['id'],))
                c.execute("insert into cos.events (opportunity_id, application_id, kind, actor, summary) values (%s, %s, 'stage_changed', 'user', 'Sollicitatie gestart')",
                          (o['id'], a['id']))
            for step in stage_path(a['stage'], target):
                a = set_stage(c, a, step, None)
            return {'ok': True, 'stage': a['stage']}

    @app.post('/api/opportunities/{opportunity_id}/assess')
    def assess_now(request: Request, opportunity_id: UUID):
        from .. import ai
        if ai.client_from_env() is None:
            raise HTTPException(503, 'Geen AI-sleutel ingesteld')
        with conn(request) as c:
            client = ai.configured_client(c)
            o = c.execute('select * from cos.opportunities where id = %s', (opportunity_id,)).fetchone()
            if not o:
                raise HTTPException(404, 'not found')
            try:
                return ai.assess(c, client, o)
            except ai.BudgetExceeded as exc:
                raise HTTPException(402, str(exc))

    @app.post('/api/opportunities/{opportunity_id}/letter')
    def write_letter(request: Request, opportunity_id: UUID):
        """Draft a letter (first draft, then a humanizer pass); starts the application when there is none yet."""
        from .. import ai, letters
        if ai.client_from_env() is None:
            raise HTTPException(503, 'Geen AI ingesteld')
        with conn(request) as c:
            o = c.execute('select * from cos.opportunities where id = %s', (opportunity_id,)).fetchone()
            if not o:
                raise HTTPException(404, 'not found')
            a = c.execute('select * from cos.applications where opportunity_id = %s', (opportunity_id,)).fetchone()
            if not a:
                a = c.execute("insert into cos.applications (opportunity_id, stage) values (%s, 'preparing') returning *", (opportunity_id,)).fetchone()
                c.execute("update cos.opportunities set triage = 'saved' where id = %s", (opportunity_id,))
                c.execute("insert into cos.events (opportunity_id, application_id, kind, actor, summary) values (%s, %s, 'stage_changed', 'user', 'Sollicitatie gestart')",
                          (opportunity_id, a['id']))
                c.commit()
            header = c.execute("select value from cos.settings where key = 'profile'").fetchone()
            try:
                result = letters.write(c, ai.configured_client(c), o, (header['value'] if header else {}).get('name', ''))
            except ai.BudgetExceeded as exc:
                c.commit()
                raise HTTPException(402, str(exc))
            except RuntimeError as exc:
                c.commit()
                raise HTTPException(502, str(exc))
            doc = letters.save(c, a['id'], o, result)
            c.commit()
            return doc

    @app.put('/api/documents/{document_id}')
    def edit_document(request: Request, document_id: UUID, body: DocumentEdit):
        with conn(request) as c:
            doc = c.execute('''update cos.documents set content = %s, status = case when status = 'approved' then 'draft' else status end,
                               updated_at = now() where id = %s returning *''', (body.content, document_id)).fetchone()
            if not doc:
                raise HTTPException(404, 'not found')
            return doc

    @app.post('/api/documents/{document_id}/humanize')
    def humanize_document(request: Request, document_id: UUID):
        """Run the humanizer over the current text, for example a letter you pasted in from Drive."""
        from .. import ai, letters
        if ai.client_from_env() is None:
            raise HTTPException(503, 'Geen AI ingesteld')
        with conn(request) as c:
            doc = c.execute('''select d.*, a.opportunity_id from cos.documents d left join cos.applications a on a.id = d.application_id
                               where d.id = %s''', (document_id,)).fetchone()
            if not doc or not doc['content'].strip():
                raise HTTPException(404, 'Geen tekst om te redigeren')
            header = c.execute("select value from cos.settings where key = 'profile'").fetchone()
            result = letters.humanize(c, ai.configured_client(c), doc['content'], doc['opportunity_id'])
            c.commit()
            if not result.data:
                raise HTTPException(502, f'Redigeren lukte niet ({result.status}).')
            text = letters.render(result.data, (header['value'] if header else {}).get('name', ''))
            doc = c.execute('''update cos.documents set content = %s, notes = %s, model = %s, status = 'draft', version = version + 1,
                               updated_at = now() where id = %s returning *''',
                            (text, Jsonb(result.data.get('verify', [])), result.model, document_id)).fetchone()
            c.commit()
            return doc

    @app.post('/api/documents/{document_id}/approve')
    def approve_document(request: Request, document_id: UUID):
        with conn(request) as c, c.transaction():
            doc = c.execute('''update cos.documents d set status = 'approved', updated_at = now() where id = %s
                               returning d.*, (select opportunity_id from cos.applications where id = d.application_id) as opportunity_id''',
                            (document_id,)).fetchone()
            if not doc:
                raise HTTPException(404, 'not found')
            c.execute("insert into cos.events (opportunity_id, application_id, kind, actor, summary) values (%s, %s, 'letter', 'user', 'Motivatiebrief goedgekeurd')",
                      (doc['opportunity_id'], doc['application_id']))
            return doc

    @app.get('/api/settings/cv')
    def get_cv(request: Request):
        from .. import package
        with conn(request) as c:
            cv = package.master(c)
            return cv.model_dump() if cv else None

    @app.post('/api/settings/cv')
    def set_cv(request: Request, body: dict):
        """The master CV: the only source of experience for tailored CVs and screening answers."""
        from .. import package
        with conn(request) as c, c.transaction():
            try:
                return package.save_master(c, body).model_dump()
            except ValueError as exc:
                raise HTTPException(422, str(exc))

    @app.post('/api/opportunities/{opportunity_id}/package')
    def make_package(request: Request, opportunity_id: UUID, body: PackageRequest):
        """One click: tailored CV, letter (unless one exists) and answers to the screening questions. Nothing is sent."""
        from .. import ai, letters, package
        if ai.client_from_env() is None:
            raise HTTPException(503, 'Geen AI ingesteld')
        with conn(request) as c:
            o = c.execute('select * from cos.opportunities where id = %s', (opportunity_id,)).fetchone()
            if not o:
                raise HTTPException(404, 'not found')
            a = c.execute('select * from cos.applications where opportunity_id = %s', (opportunity_id,)).fetchone()
            if not a:
                a = c.execute("insert into cos.applications (opportunity_id, stage) values (%s, 'preparing') returning *", (opportunity_id,)).fetchone()
                c.execute("update cos.opportunities set triage = 'saved' where id = %s", (opportunity_id,))
                c.execute("insert into cos.events (opportunity_id, application_id, kind, actor, summary) values (%s, %s, 'stage_changed', 'user', 'Sollicitatie gestart')",
                          (opportunity_id, a['id']))
                c.commit()
            client = ai.configured_client(c)
            try:
                result = package.build(c, client, o, a['id'], [q.strip() for q in body.questions if q.strip()])
                has_letter = c.execute("select 1 from cos.documents where application_id = %s and kind = 'letter'", (a['id'],)).fetchone()
                if body.letter and not has_letter:
                    header = c.execute("select value from cos.settings where key = 'profile'").fetchone()
                    letter = letters.write(c, client, o, (header['value'] if header else {}).get('name', ''))
                    result['letter'] = dict(letters.save(c, a['id'], o, letter))
                    result['cost_usd'] = round(result['cost_usd'] + letter['cost_usd'], 6)
            except ai.BudgetExceeded as exc:
                c.commit()
                raise HTTPException(402, str(exc))
            except RuntimeError as exc:
                c.commit()
                raise HTTPException(502, str(exc))
            c.commit()
            return result

    @app.get('/api/documents/{document_id}/view')
    def view_document(request: Request, document_id: UUID):
        """A CV as a printable page (print to PDF in the browser); other documents as plain text."""
        with conn(request) as c:
            doc = c.execute('select kind, content from cos.documents where id = %s', (document_id,)).fetchone()
        if not doc:
            raise HTTPException(404, 'not found')
        if doc['kind'] == 'cv':
            return Response(doc['content'], media_type='text/html; charset=utf-8',
                            headers={'Content-Security-Policy': "default-src 'none'; style-src 'unsafe-inline'"})
        return Response(doc['content'], media_type='text/plain; charset=utf-8')

    @app.get('/api/documents/{document_id}/revisions')
    def document_revisions(request: Request, document_id: UUID):
        with conn(request) as c:
            return c.execute("select id, version, status, created_at, length(content) as size from cos.document_revisions "
                             "where document_id = %s order by id desc", (document_id,)).fetchall()

    @app.post('/api/opportunities/{opportunity_id}/note')
    def note(request: Request, opportunity_id: UUID, body: Note):
        with conn(request) as c, c.transaction():
            if not c.execute('select 1 from cos.opportunities where id = %s', (opportunity_id,)).fetchone():
                raise HTTPException(404, 'not found')
            return c.execute("insert into cos.events (opportunity_id, kind, actor, summary) values (%s, 'note', 'user', %s) returning *",
                             (opportunity_id, body.text.strip())).fetchone()

    @app.get('/api/funnel')
    def funnel(request: Request):
        with conn(request) as c:
            rows = c.execute('''select coalesce(o.track, 'unknown') as track, a.stage, count(*) as n
                                from cos.applications a join cos.opportunities o on o.id = a.opportunity_id group by 1, 2''').fetchall()
            return {'rows': rows}

    @app.get('/api/insights')
    def insights(request: Request):
        """Is the approach working? Totals, a weekly goal, what each direction and source yields, and the rhythm."""
        with conn(request) as c:
            totals = c.execute('''
                select count(*) filter (where submitted_at is not null) as submitted,
                       count(*) filter (where submitted_at is not null and stage in ('in_process', 'offer', 'accepted', 'rejected')) as responses,
                       count(*) filter (where stage in ('in_process', 'offer', 'accepted')) as interviews,
                       count(*) filter (where stage in ('offer', 'accepted')) as offers,
                       count(*) filter (where stage = 'rejected') as rejections,
                       count(*) filter (where stage = 'submitted') as waiting
                from cos.applications''').fetchone()
            median = c.execute('''
                select percentile_cont(0.5) within group (order by extract(epoch from e.occurred_at - a.submitted_at) / 86400) as days
                from cos.events e join cos.applications a on a.id = e.application_id
                where e.kind in ('stage_changed', 'mail') and e.data->>'to' in ('rejected', 'in_process', 'offer')
                  and a.submitted_at is not null and e.occurred_at > a.submitted_at''').fetchone()['days']
            totals = {**totals, 'median_days_to_response': round(float(median)) if median is not None else None}
            weeks = c.execute('''
                with w as (select generate_series(date_trunc('week', now()) - interval '7 weeks', date_trunc('week', now()), interval '1 week')::date as week)
                select w.week,
                       count(e.id) filter (where e.kind = 'assessed') as assessed,
                       count(e.id) filter (where e.kind = 'triaged' and e.summary = 'Bewaard') as saved,
                       -- sent dates, not events: imported applications have a submitted_at but no stage event
                       (select count(*) from cos.applications a where date_trunc('week', a.submitted_at)::date = w.week) as submitted,
                       count(e.id) filter (where e.data->>'to' in ('rejected', 'in_process', 'offer')) as responses
                from w left join cos.events e on date_trunc('week', e.occurred_at)::date = w.week
                group by w.week order by w.week''').fetchall()
            per_track = c.execute('''
                with latest as (select distinct on (opportunity_id) opportunity_id, verdict, fit_score from cos.assessments
                                order by opportunity_id, created_at desc)
                select coalesce(o.track, 'unknown') as track, count(l.opportunity_id) as assessed,
                       count(*) filter (where l.verdict = 'apply') as apply, count(*) filter (where l.verdict = 'stretch') as stretch,
                       count(*) filter (where l.verdict = 'skip') as skip, round(avg(l.fit_score)::numeric, 1) as avg_fit,
                       count(a.id) filter (where a.submitted_at is not null) as submitted,
                       count(a.id) filter (where a.submitted_at is not null and a.stage in ('in_process', 'offer', 'accepted', 'rejected')) as responded,
                       count(a.id) filter (where a.stage in ('in_process', 'offer', 'accepted')) as interviews
                from cos.opportunities o left join latest l on l.opportunity_id = o.id left join cos.applications a on a.opportunity_id = o.id
                where l.opportunity_id is not null or a.id is not null
                group by 1 order by submitted desc, assessed desc''').fetchall()
            per_source = c.execute('''
                select o.source, count(*) filter (where o.radar_result = 'candidate') as candidates,
                       count(*) filter (where o.triage = 'saved' or a.id is not null) as kept,
                       count(a.id) filter (where a.submitted_at is not null) as applied
                from cos.opportunities o left join cos.applications a on a.opportunity_id = o.id
                where o.last_seen_at > now() - interval '14 days' or a.updated_at > now() - interval '14 days'
                group by 1 having count(*) filter (where o.radar_result = 'candidate') > 0 or count(a.id) > 0
                order by kept desc, candidates desc''').fetchall()
            goal_row = c.execute("select value from cos.settings where key = 'weekly_goal'").fetchone()
            goal = int((goal_row['value'] or {}).get('target', 5)) if goal_row else 5
            this_week = c.execute("select count(*) as n from cos.applications where submitted_at >= date_trunc('week', now())").fetchone()['n']
            return {'totals': totals, 'weeks': weeks, 'per_track': per_track, 'per_source': per_source,
                    'goal': {'target': goal, 'this_week': this_week},
                    'stages': {r['stage']: r['n'] for r in c.execute('select stage, count(*) as n from cos.applications group by 1')}}

    @app.post('/api/settings/goal')
    def set_goal(request: Request, body: Goal):
        with conn(request) as c:
            c.execute('''insert into cos.settings (key, value) values ('weekly_goal', %s)
                         on conflict (key) do update set value = excluded.value, updated_at = now()''', (Jsonb({'target': body.target}),))
        return {'target': body.target}

    @app.get('/api/profile')
    def profile(request: Request):
        with conn(request) as c:
            criteria = c.execute('select version, created_at, note, actor, config from cos.criteria order by version desc limit 1').fetchone()
            header = c.execute("select value from cos.settings where key = 'profile'").fetchone()
            storage = (criteria['config'] if criteria else {}).get('storage') or {}
            # Every CV version in the documents ledger (synced from Drive); the configured masters are the fallback.
            cv = [{'label': r['title'], 'url': r['external_url'], 'language': r['language'], 'updated_at': r['updated_at']}
                  for r in c.execute('''select title, external_url, language, updated_at from cos.documents
                                        where kind = 'cv' and status <> 'archived' order by updated_at desc''').fetchall()]
            if not cv:
                cv = [{'label': label, 'url': f'https://drive.google.com/file/d/{storage[key]}/view', 'language': key[10:12], 'updated_at': None}
                      for label, key in (('Nederlands', 'master_cv_nl_file_id'), ('Engels', 'master_cv_en_file_id')) if storage.get(key)]
            sample = c.execute("select value from cos.settings where key = 'writing_sample'").fetchone()
            story = c.execute("select value from cos.settings where key = 'story'").fetchone()
            return {'header': header['value'] if header else None, 'cv': cv, 'writing_sample': (sample['value'] if sample else {}).get('text', ''),
                    'story': (story['value'] if story else {}).get('text', ''),
                    'evidence': c.execute('select id, kind, title, summary, skills, url, verified from cos.evidence order by kind, title').fetchall(),
                    'goals': c.execute('select id, title, status, target, due_date, progress from cos.development_goals order by status, title').fetchall(),
                    'documents': c.execute('''select d.id, d.kind, d.title, d.status, d.external_url, d.updated_at, d.source, o.company,
                                                     o.id as opportunity_id, o.organization_id,
                                                     exists (select 1 from cos.organizations g where g.id = o.organization_id and g.logo is not null) as has_logo
                                              from cos.documents d left join cos.applications a on a.id = d.application_id
                                              left join cos.opportunities o on o.id = a.opportunity_id
                                              where d.kind <> 'cv' order by d.updated_at desc''').fetchall(),
                    'criteria': criteria,
                    'criteria_history': c.execute('select version, created_at, note, actor from cos.criteria order by version desc limit 6').fetchall()}

    @app.post('/api/profile')
    def update_profile(request: Request, body: ProfileHeader):
        with conn(request) as c:
            c.execute('''insert into cos.settings (key, value) values ('profile', %s)
                         on conflict (key) do update set value = excluded.value, updated_at = now()''', (Jsonb(body.model_dump()),))
            return body.model_dump()

    @app.post('/api/settings/writing-sample')
    def writing_sample(request: Request, body: DocumentEdit):
        """A text you wrote yourself; letters copy its tone and sentence length, never its content."""
        with conn(request) as c:
            c.execute('''insert into cos.settings (key, value) values ('writing_sample', %s)
                         on conflict (key) do update set value = excluded.value, updated_at = now()''', (Jsonb({'text': body.content.strip()}),))
        return {'ok': True}

    @app.post('/api/settings/story')
    def story(request: Request, body: DocumentEdit):
        """Your own story: why this step, what drives you, where you want to go. Fit reports and letters build on it."""
        with conn(request) as c:
            c.execute('''insert into cos.settings (key, value) values ('story', %s)
                         on conflict (key) do update set value = excluded.value, updated_at = now()''', (Jsonb({'text': body.content.strip()}),))
        return {'ok': True}

    @app.post('/api/criteria')
    def change_criteria(request: Request, body: CriteriaChange):
        """A new criteria version; the radar uses it from its next scan (08:00)."""
        with conn(request) as c, c.transaction():
            current = c.execute('select version, config from cos.criteria order by version desc limit 1 for update').fetchone()
            if not current:
                raise HTTPException(409, 'Geen criteria om aan te passen')
            try:
                config, notes = apply_criteria(current['config'], body)
            except ValueError as error:
                raise HTTPException(422, f'Ongeldige criteria: {error}') from error
            if not notes:
                return {'version': current['version'], 'changed': False}
            note = 'Aangepast in de app: ' + ', '.join(notes)
            version = c.execute("insert into cos.criteria (actor, note, config) values ('user', %s, %s) returning version",
                                (note, Jsonb(config))).fetchone()['version']
            c.execute("insert into cos.events (kind, actor, summary, data) values ('criteria_changed', 'user', %s, %s)",
                      (f"Zoekprofiel aangepast: {', '.join(notes)}", Jsonb({'version': version})))
            return {'version': version, 'changed': True, 'note': note}

    @app.get('/api/logos/{organization_id}')
    def logo(request: Request, organization_id: UUID):
        with conn(request) as c:
            row = c.execute('select logo, logo_type from cos.organizations where id = %s and logo is not null', (organization_id,)).fetchone()
        if not row:
            raise HTTPException(404, 'no logo')
        # Images come from third-party sites: never let one run script on this origin (an SVG opened directly could).
        return Response(bytes(row['logo']), media_type=row['logo_type'], headers={
            'Cache-Control': 'private, max-age=604800', 'Content-Security-Policy': "default-src 'none'; style-src 'unsafe-inline'; sandbox"})

    @app.get('/api/settings/ai')
    def get_ai_settings(request: Request):
        from .. import ai
        with conn(request) as c:
            current = ai.ai_settings(c)
            client = ai.configured_client(c)
        return {**current, 'model': ai.active_model(client) if client else None, 'route': type(client).__name__ if client else None,
                'options': [{k: v for k, v in m.items() if k != 'price'} for m in ai.MODEL_OPTIONS]}

    @app.post('/api/settings/ai')
    def set_ai_settings(request: Request, body: AISettings):
        from .. import ai
        if body.model and body.model not in {m['id'] for m in ai.MODEL_OPTIONS}:
            raise HTTPException(422, 'Onbekend model')
        with conn(request) as c:
            value = {**ai.ai_settings(c), **body.model_dump(exclude_none=True)}
            c.execute('''insert into cos.settings (key, value) values ('ai', %s)
                         on conflict (key) do update set value = excluded.value, updated_at = now()''', (Jsonb(value),))
        return get_ai_settings(request)

    @app.get('/api/employers/recruitee/{slug}')
    def check_recruitee(slug: str):
        """Does this employer publish on Recruitee? Name and open vacancies, before it is added to the search profile."""
        import httpx
        slug = slug.strip().lower()
        if not re.fullmatch(r'[a-z0-9][a-z0-9-]{0,62}', slug):
            raise HTTPException(422, 'Ongeldige naam')
        try:
            r = httpx.get(f'https://{slug}.recruitee.com/api/offers/', timeout=10.0, follow_redirects=True)
            offers = r.json().get('offers', []) if r.status_code == 200 else None
        except (httpx.HTTPError, ValueError):
            offers = None
        if offers is None:
            return {'ok': False, 'slug': slug}
        company = next((o.get('company_name') for o in offers if o.get('company_name')), slug)
        return {'ok': True, 'slug': slug, 'company': company, 'offers': len(offers)}

    @app.get('/api/mail/status')
    def mail_status(request: Request):
        from .. import gmail
        with conn(request) as c:
            last = c.execute("select started_at, status, stats, error from cos.runs where job = 'scan_mail' order by started_at desc limit 1").fetchone()
            counts = {r['status']: r['n'] for r in c.execute('''select status, count(*) as n from cos.messages
                                                                 where received_at > now() - interval '30 days' group by 1''')}
        return {'connected': gmail.connected(), 'client_file': gmail.CLIENT_FILE.exists(), 'last_scan': last, 'counts': counts}

    @app.get('/api/mail/review')
    def mail_review(request: Request):
        """What mail needs a tap (review) and what it changed by itself lately (applied, can be undone)."""
        columns = '''m.id, m.received_at, m.sender, m.subject, m.summary, m.classification, m.status, m.suggested_stage, m.from_stage,
                     a.stage, o.id as opportunity_id, o.title, o.company, o.organization_id,
                     exists (select 1 from cos.organizations g where g.id = o.organization_id and g.logo is not null) as has_logo'''
        joins = ' from cos.messages m left join cos.applications a on a.id = m.application_id left join cos.opportunities o on o.id = a.opportunity_id'
        with conn(request) as c:
            review = c.execute(f"select {columns}{joins} where m.status = 'review' order by m.received_at desc limit 20").fetchall()
            applied = c.execute(f'''select {columns}{joins} where m.status = 'applied' and m.processed_at > now() - interval '3 days'
                                    order by m.received_at desc limit 10''').fetchall()
        return {'review': review, 'applied': applied}

    @app.post('/api/messages/{message_id}/apply')
    def apply_message(request: Request, message_id: UUID, body: MessageApply):
        from ..stages import walk
        with conn(request) as c, c.transaction():
            m = c.execute("select * from cos.messages where id = %s and status = 'review'", (message_id,)).fetchone()
            if not m or not m['application_id']:
                raise HTTPException(409, 'Deze mail is niet aan een sollicitatie gekoppeld')
            a = c.execute('select * from cos.applications where id = %s for update', (m['application_id'],)).fetchone()
            try:
                walk(c, a, body.stage, f"Gmail: {m['subject'][:120]}", kind='mail', data={'message_id': str(m['id'])})
            except StageError as exc:
                raise HTTPException(409, str(exc)) from exc
            c.execute("update cos.messages set status = 'applied', from_stage = %s where id = %s", (a['stage'], message_id))
            return {'ok': True}

    @app.post('/api/messages/{message_id}/ignore')
    def ignore_message(request: Request, message_id: UUID):
        with conn(request) as c:
            c.execute("update cos.messages set status = 'ignored' where id = %s", (message_id,))
        return {'ok': True}

    @app.post('/api/messages/{message_id}/undo')
    def undo_message(request: Request, message_id: UUID):
        from .. import gmail
        with conn(request) as c, c.transaction():
            result = gmail.undo(c, message_id)
            if not result:
                raise HTTPException(409, 'Niets om terug te draaien')
            return result

    @app.get('/api/system')
    def system(request: Request):
        from .. import ai
        with conn(request) as c:
            runs = c.execute('''select distinct on (job) job, started_at, finished_at, status, stats, error from cos.runs
                                order by job, started_at desc''').fetchall()
            client = ai.client_from_env()
            return {'runs': runs, 'ai': {'configured': client is not None, 'model': ai.active_model(client),
                                         'month_spend_usd': ai.month_spend(c), 'budget_usd': ai.budget(c)}}

    @app.get('/{path:path}', include_in_schema=False)
    def web(path: str):
        if path.startswith('api/'):
            raise HTTPException(404, 'not found')
        target = (WEB_DIST / path).resolve()
        if path and target.is_file() and WEB_DIST.resolve() in target.parents:
            return FileResponse(target)
        index = WEB_DIST / 'index.html'
        if not index.exists():
            return JSONResponse({'error': 'web app not built'}, status_code=503)
        return FileResponse(index)

    return app
