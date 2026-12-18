"""One OpenRouter key for the whole system, read from ~/.config/careeros/openrouter.env.

The file wins over the environment and is re-read when it changes, so a new key takes effect in the
radar, the worker and the API without a restart, and no stale key in a long-running process or an old
`.env` can shadow it. Only without the file does OPENROUTER_API_KEY from the environment count.
"""
from __future__ import annotations

import json
import os
import time
from pathlib import Path

import httpx

KEY_FILE = Path(os.path.expanduser(os.getenv('COS_OPENROUTER_KEY_FILE', '~/.config/careeros/openrouter.env')))
KEY_URL = 'https://openrouter.ai/api/v1/key'
# OpenRouter answers these when the key is wrong, revoked, or out of credit: retrying cannot help.
AUTH_STATUSES = {401, 402, 403}
LOW_CREDIT_USD = 5.0

_cache: dict = {'mtime': None, 'key': None}
_status_cache: dict = {'at': 0.0, 'key': None, 'value': None}


class AIAuthError(RuntimeError):
    """The OpenRouter key is invalid or its credit is used up. Fail loudly; never degrade silently."""

    def __init__(self, status: int, detail: str = ''):
        self.status = status
        reason = 'tegoed op of limiet bereikt' if status == 402 else 'sleutel ongeldig of ingetrokken'
        super().__init__(f'OpenRouter {status}: {reason}. Zet een geldige sleutel in {KEY_FILE}. {detail[:160]}'.strip())


def _read(path: Path) -> str | None:
    for line in path.read_text(encoding='utf-8').splitlines():
        line = line.strip()
        if line.startswith('export '):
            line = line[7:]
        if line.startswith('OPENROUTER_API_KEY='):
            return line.split('=', 1)[1].strip().strip('"\'') or None
    return None


def openrouter_key() -> str | None:
    """The current key: the key file when it exists (re-read on change), otherwise the environment."""
    try:
        mtime = KEY_FILE.stat().st_mtime
    except OSError:
        return os.getenv('OPENROUTER_API_KEY') or None
    if _cache['mtime'] != mtime:
        _cache.update(mtime=mtime, key=_read(KEY_FILE))
    return _cache['key'] or os.getenv('OPENROUTER_API_KEY') or None


def key_status(http: httpx.Client | None = None, max_age: float = 600.0) -> dict:
    """{'ok', 'status', 'limit', 'usage', 'remaining'} for the current key, cached for `max_age` seconds.

    Uses OpenRouter's key endpoint, which costs nothing. Network trouble is reported as ok=None (unknown),
    never as a broken key.
    """
    key = openrouter_key()
    if not key:
        return {'ok': False, 'status': None, 'detail': 'geen OpenRouter-sleutel'}
    now = time.monotonic()
    if _status_cache['key'] == key and _status_cache['value'] and now - _status_cache['at'] < max_age:
        return _status_cache['value']
    try:
        client = http or httpx.Client(timeout=10.0)
        response = client.get(KEY_URL, headers={'Authorization': f'Bearer {key}'})
    except httpx.HTTPError as exc:
        return {'ok': None, 'status': None, 'detail': f'niet bereikbaar: {type(exc).__name__}'}
    if response.status_code in AUTH_STATUSES:
        value = {'ok': False, 'status': response.status_code, 'detail': 'sleutel ongeldig of ingetrokken'}
    elif response.status_code != 200:
        return {'ok': None, 'status': response.status_code, 'detail': 'onverwacht antwoord'}
    else:
        try:
            data = response.json().get('data') or {}
        except json.JSONDecodeError:
            data = {}
        limit, usage = data.get('limit'), data.get('usage')
        remaining = data.get('limit_remaining')
        if remaining is None and limit is not None and usage is not None:
            remaining = float(limit) - float(usage)
        value = {'ok': True, 'status': 200, 'limit': limit, 'usage': usage,
                 'remaining': None if remaining is None else round(float(remaining), 4)}
    _status_cache.update(at=now, key=key, value=value)
    return value


def credit_checks(status: dict) -> list[dict]:
    """Health signals for the AI key, in the same shape as the API's other checks."""
    if status.get('ok') is False:
        return [{'level': 'red', 'check': 'ai', 'detail': f"AI uit: {status.get('detail')}"}]
    remaining = status.get('remaining')
    if status.get('ok') and remaining is not None and remaining < LOW_CREDIT_USD:
        return [{'level': 'amber', 'check': 'ai', 'detail': f'AI-tegoed bijna op: ${remaining:.2f} over'}]
    return []
