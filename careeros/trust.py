"""Employer trust: only offer vacancies at real, established companies.

A cheap model judges each employer once (cached for 90 days on cos.organizations). Anything it does not recognise
with confidence counts as 'unknown' and is not picked: an obscure name is exactly what a careful job seeker does not want.
"""
from __future__ import annotations

import logging
from typing import Literal
from urllib.parse import urlparse

from pydantic import BaseModel

from . import ai, organizations

log = logging.getLogger('careeros.trust')
RECHECK_DAYS = 90

SYSTEM = """You judge whether an employer is a real, established and stable company that a careful job seeker can trust.

Answer "established" only when you recognise this specific company with confidence AND it is clearly stable:
a well-known brand, a public body, a listed company, or a real company with roughly 50+ employees that has operated
for several years (for example a known SaaS scale-up, bank, airline, government, large retailer).

Answer "unknown" when you do not recognise the company with confidence, when it looks like a tiny or very young
startup, a one-person business, or when the name is generic. When in doubt, answer "unknown".

Answer "avoid" for staffing or recruitment agencies, outsourcing or BPO call centres, gig or freelance marketplaces,
"talent network" or "remote team" resellers, MLM, unpaid or commission-only work, and anything with scam signals.

employees: your best estimate such as "10,000+", "200-500", or "unknown".
reason: one short Dutch sentence a job seeker understands, e.g. "Bekende Amerikaanse analytics-SaaS, ca. 400 medewerkers.\""""


class TrustVerdict(BaseModel):
    verdict: Literal['established', 'unknown', 'avoid']
    employees: str
    reason: str


def _org(conn, opportunity: dict):
    org_id = opportunity.get('organization_id') or organizations.organization_id(conn, opportunity.get('company') or '')
    if not org_id:
        return None
    return conn.execute('select * from cos.organizations where id = %s', (org_id,)).fetchone()


def cached(org) -> str | None:
    if org and org.get('trust') and org.get('trust_checked_at'):
        from datetime import datetime, timedelta, timezone
        if datetime.now(timezone.utc) - org['trust_checked_at'] < timedelta(days=RECHECK_DAYS):
            return org['trust']
    return None


def check(conn, client, opportunity: dict) -> str:
    """Return 'established', 'unknown' or 'avoid' for the employer of this vacancy."""
    org = _org(conn, opportunity)
    if org is None:
        return 'unknown'
    hit = cached(org)
    if hit:
        return hit
    domain = urlparse(opportunity.get('apply_url') or opportunity.get('url') or '').netloc
    prompt = (f"Company: {opportunity.get('company')}\n"
              f"Vacancy: {opportunity.get('title')} ({opportunity.get('location') or 'location unknown'})\n"
              f"Posting found on: {domain}\n"
              f"Start of the posting:\n{(opportunity.get('description') or '')[:1500]}")
    for _ in range(2):  # the cheap model sometimes returns an empty reply; one retry is enough
        result = ai.call_structured(conn, client, purpose='company_trust', system=SYSTEM, prompt=prompt,
                                    schema=TrustVerdict, effort='low', max_tokens=3000, opportunity_id=opportunity.get('id'))
        if result.status == 'ok' and result.data:
            break
    if result.status != 'ok' or not result.data:
        log.warning('trust check failed for %s: %s', opportunity.get('company'), result.status)
        return 'unknown'  # not stored: try again next time
    data = result.data
    conn.execute('''update cos.organizations set trust = %s, trust_reason = %s, trust_employees = %s,
                    trust_checked_at = now(), updated_at = now() where id = %s''',
                 (data['verdict'], data['reason'][:300], data['employees'][:40], org['id']))
    return data['verdict']
