"""Full vacancy texts for the board: government portals often publish only a teaser in their structured data.

Each thin text on the board is fetched once more from its page; the longest version wins. The AI judges (and you read)
the whole vacancy instead of half of it, and the item is re-assessed with the fuller text.
"""
from __future__ import annotations

from datetime import UTC, datetime

from psycopg.types.json import Jsonb

from . import ai, liveness

THIN = 800
BOARD = '''from cos.opportunities o left join cos.applications a on a.opportunity_id = o.id
           where o.source = 'government-nl' and length(coalesce(o.description, '')) < %s
             and coalesce(o.liveness, 'unknown') <> 'closed' and not (o.signals ? 'text_refreshed_at')
             and ((o.triage = 'new' and o.radar_result = 'candidate' and o.last_seen_at > now() - interval '3 days')
                  or o.triage = 'saved' or a.stage in ('interested', 'preparing', 'ready'))'''


def pending(conn, client=None) -> bool:
    return conn.execute('select exists (select 1 ' + BOARD + ') as e', (THIN,)).fetchone()['e']


def refresh(conn, client=None, http=None, limit: int = 40) -> dict:
    from src.sources.government import parse_job_posting
    done = {'longer': 0, 'unchanged': 0, 'failed': 0}
    rows = conn.execute('select o.id, o.url, o.description, o.raw ' + BOARD + ' limit %s', (THIN, limit)).fetchall()
    with (http or liveness.http_client()) as h:
        for r in rows:
            text = None
            try:
                response = h.get(r['url'], follow_redirects=True)
                if response.status_code == 200:
                    row = parse_job_posting(response.text, r['url'], (r['raw'] or {}).get('portal') or 'portal')
                    text = row and row.get('description')
            except Exception:  # one portal hiccup must not stop the rest
                text = None
            longer = bool(text) and len(text) > len(r['description'] or '')
            conn.execute('''update cos.opportunities set description = case when %s then %s else description end,
                            signals = signals || %s where id = %s''',
                         (longer, text, Jsonb({'text_refreshed_at': datetime.now(UTC).isoformat()}), r['id']))
            if longer:
                # The fit report was made on the teaser: keep it as history, but let the worker assess the full text.
                conn.execute("update cos.assessments set prompt_version = prompt_version || '-teaser' where opportunity_id = %s and prompt_version = %s",
                             (r['id'], ai.FIT_PROMPT_VERSION))
            done['longer' if longer else 'unchanged' if text else 'failed'] += 1
            conn.commit()
    return done
