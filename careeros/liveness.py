"""Is a vacancy still open? Checked at the source before it is shown, so you never click into a dead posting.

Each check asks the platform's own job API where one exists (an SPA page can load fine for a closed job).
Anything ambiguous (blocked, timeout, unknown platform) is 'unknown', never 'open'.
"""
from __future__ import annotations

import re
from datetime import UTC, datetime

import httpx

OPEN, CLOSED, UNKNOWN = 'open', 'closed', 'unknown'
UA = {'User-Agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 14_0) career-os/1.0'}


def _status(client: httpx.Client, url: str, **kwargs) -> int | None:
    try:
        return client.get(url, **kwargs).status_code
    except httpx.HTTPError:
        return None


def _by_code(code: int | None) -> str:
    return OPEN if code == 200 else CLOSED if code in (404, 410) else UNKNOWN


def check(client: httpx.Client, url: str, closes_at: datetime | None = None) -> str:
    if closes_at and closes_at < datetime.now(UTC):
        return CLOSED
    if not url:
        return UNKNOWN
    if m := re.match(r'https://jobs\.ashbyhq\.com/([^/]+)/([0-9a-f-]{36})', url):
        try:
            board = client.get(f'https://api.ashbyhq.com/posting-api/job-board/{m.group(1)}')
        except httpx.HTTPError:
            return UNKNOWN
        if board.status_code != 200:
            return _by_code(board.status_code)
        return OPEN if any(j.get('id') == m.group(2) for j in board.json().get('jobs', [])) else CLOSED
    if m := re.match(r'https://(?:job-boards|boards)\.greenhouse\.io/([^/]+)/jobs/(\d+)', url):
        return _by_code(_status(client, f'https://boards-api.greenhouse.io/v1/boards/{m.group(1)}/jobs/{m.group(2)}'))
    if m := re.match(r'https://jobs\.lever\.co/([^/]+)/([0-9a-f-]{36})', url):
        return _by_code(_status(client, f'https://api.lever.co/v0/postings/{m.group(1)}/{m.group(2)}'))
    if m := re.match(r'https://jobs\.smartrecruiters\.com/([^/]+)/(\d+)', url):
        return _by_code(_status(client, f'https://api.smartrecruiters.com/v1/companies/{m.group(1)}/postings/{m.group(2)}'))
    if m := re.match(r'https://apply\.workable\.com/(?:([^/]+)/)?j/([0-9A-Z]+)', url):
        account = m.group(1)
        if not account:
            try:
                landed = str(client.get(url, follow_redirects=True).url)
            except httpx.HTTPError:
                return UNKNOWN
            found = re.match(r'https://apply\.workable\.com/([^/]+)/j/', landed)
            if not found:
                return CLOSED if 'apply.workable.com' in landed else UNKNOWN
            account = found.group(1)
        return _by_code(_status(client, f'https://apply.workable.com/api/v2/accounts/{account}/jobs/{m.group(2)}'))
    # Portals and career sites: the vacancy page itself. A redirect away from the vacancy means it is gone.
    try:
        page = client.get(url, follow_redirects=True)
    except httpx.HTTPError:
        return UNKNOWN
    if page.status_code in (404, 410):
        return CLOSED
    if page.status_code != 200:
        return UNKNOWN
    vacancy_id = re.search(r'/(\d{4,})(?:/|$)', url)
    if vacancy_id and vacancy_id.group(1) not in str(page.url):
        return CLOSED
    return OPEN


def http_client() -> httpx.Client:
    return httpx.Client(timeout=httpx.Timeout(15.0, connect=8.0), headers=UA, follow_redirects=False)
