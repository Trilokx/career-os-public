from __future__ import annotations

import httpx


def verify_url(url: str, timeout: float = 8.0) -> tuple[bool | None, str]:
    """Lightweight liveness check; None means inconclusive and is not a false claim."""
    try:
        with httpx.Client(timeout=timeout, follow_redirects=True, headers={"User-Agent": "Mozilla/5.0 career-os-radar"}) as client:
            response = client.head(url)
            if response.status_code in {403, 405, 429}:
                response = client.get(url, headers={"Range": "bytes=0-2048"})
            return response.status_code < 400, f"HTTP {response.status_code}"
    except httpx.HTTPError as exc:
        return None, f"inconclusive: {type(exc).__name__}"
