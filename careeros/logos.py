"""Employer logos, fetched once on the Mac and served by Career OS, so the phone never talks to third parties.

A wrong logo is worse than a monogram: a website only counts when its domain or page title matches the
employer's name, and an icon only counts when it is large enough to look sharp.
"""
from __future__ import annotations

import re
import struct
from urllib.parse import urljoin, urlsplit

import httpx

MIN_PX = 32  # many employers only publish a 32px favicon; still clearer than initials
MAX_BYTES = 300_000
UA = {'User-Agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 14_0) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Safari/605.1.15'}
NOISE = {'gemeente', 'ministerie', 'van', 'de', 'het', 'the', 'en', 'and', 'bv', 'b', 'v', 'nv', 'n', 'inc', 'ltd', 'llc', 'gmbh',
         'group', 'groep', 'holding', 'holdings', 'company', 'co', 'nederland', 'netherlands', 'nl', 'europe', 'international'}
# Hosts that belong to job platforms, never to the employer.
PLATFORMS = ('ashbyhq.com', 'greenhouse.io', 'lever.co', 'smartrecruiters.com', 'workable.com', 'recruitee.com', 'teamtailor.com',
             'personio.de', 'personio.com', 'myworkdayjobs.com', 'workday.com', 'bamboohr.com', 'jobvite.com', 'icims.com', 'join.com',
             'werkenvoornederland.nl', 'gemeentebanen.nl', 'linkedin.com', 'indeed.com', 'weworkremotely.com', 'notion.so', 'google.com',
             'youtube.com', 'instagram.com', 'facebook.com', 'twitter.com', 'x.com', 'glassdoor.com', 'wellfound.com', 'ycombinator.com',
             'rippling.com', 'pinpointhq.com', 'breezy.hr', 'welcometothejungle.com', 'homerun.co', 'gem.com', 'onlyfy.jobs', 'werken.nl')
RIJK = 'rijksoverheid.nl'


def words(name: str) -> list[str]:
    return [w for w in re.findall(r'[a-z0-9]+', (name or '').lower()) if w not in NOISE]


def key(name: str) -> str:
    return ''.join(words(name))


def site(host: str) -> str:
    """Registrable domain, good enough for .nl/.com/.io (two labels) and .co.uk style (three)."""
    parts = host.lower().removeprefix('www.').split('.')
    return '.'.join(parts[-3:] if len(parts) > 2 and parts[-2] in {'co', 'com', 'org', 'gov'} else parts[-2:])


def matches(domain: str, name: str) -> bool:
    label, k = domain.split('.')[0], key(name)
    return bool(k) and len(label) >= 2 and (label == k or (len(label) >= 4 and (label in k or k in label)))


def is_platform(domain: str) -> bool:
    return any(domain == p or domain.endswith('.' + p) for p in PLATFORMS)


def candidates(name: str, url: str | None, text: str, source: str | None) -> list[tuple[str, bool]]:
    """Possible employer domains, most trustworthy first, with whether the evidence alone is enough.

    Untrusted guesses (name + .com) must also show the employer's name in the page title: centric.com
    is a different company than Centric.
    """
    found: list[tuple[str, bool]] = []
    lower = (name or '').lower()
    if lower.startswith('gemeente '):
        # Guesses, not facts: westland.nl is a militaria shop, the municipality is gemeentewestland.nl.
        found += [(f'{key(name)}.nl', False), (f'gemeente{key(name)}.nl', False)]
    if lower.startswith('ministerie') or (source == 'government-nl' and 'werkenvoornederland' in (url or '')):
        found.append((RIJK, True))
    if url:
        host = urlsplit(url).hostname or ''
        if host and not is_platform(site(host)):
            found.append((site(host), matches(site(host), name)))
        elif host and matches(site(host), name):
            found.append((site(host), True))  # the platform hiring for itself: Ashby on ashbyhq.com
    for link in re.findall(r'''https?://[^\s)\]>"']+''', text or '')[:80]:
        host = urlsplit(link).hostname or ''
        if host and not is_platform(site(host)) and matches(site(host), name):
            found.append((site(host), True))
    k = key(name)
    if k and len(k) >= 3:
        tlds = ('nl', 'com', 'io') if source in ('government-nl', 'employer-nl') else ('com', 'nl', 'io')
        found += [(f'{k}.{tld}', False) for tld in tlds]
    seen: dict[str, bool] = {}
    for domain, trusted in found:
        seen[domain] = seen.get(domain, False) or trusted
    return list(seen.items())


def png_size(data: bytes) -> int:
    return struct.unpack('>I', data[16:20])[0] if data[:8] == b'\x89PNG\r\n\x1a\n' and len(data) > 24 else 0


def ico_size(data: bytes) -> int:
    if data[:4] != b'\x00\x00\x01\x00' or len(data) < 6:
        return 0
    count = struct.unpack('<H', data[4:6])[0]
    return max((data[6 + 16 * i] or 256 for i in range(count) if 6 + 16 * i < len(data)), default=0)


def image_ok(data: bytes, content_type: str) -> str | None:
    """The media type to serve when the image is real and sharp enough, else None."""
    if not data or len(data) > MAX_BYTES:
        return None
    if data[:8] == b'\x89PNG\r\n\x1a\n':
        return 'image/png' if png_size(data) >= MIN_PX else None
    if data[:4] == b'\x00\x00\x01\x00':
        return 'image/x-icon' if ico_size(data) >= MIN_PX else None
    if data[:3] == b'\xff\xd8\xff':
        return 'image/jpeg'
    if data[:4] == b'RIFF' and data[8:12] == b'WEBP':
        return 'image/webp'
    head = data[:600].lstrip().lower()
    if b'<svg' in head and (head.startswith(b'<svg') or head.startswith(b'<?xml')) and 'svg' in content_type:
        # Theme-aware SVGs turn light in dark mode and vanish on the white logo tile; prefer the next icon.
        return None if b'prefers-color-scheme' in data else 'image/svg+xml'
    return None


ICON_LINK = re.compile(r'<link\b[^>]*>', re.I)


def head(html: str) -> str:
    """The document head; modern sites inline megabytes of CSS before <title> (xapobank.com: 279k characters)."""
    end = html.lower().find('</head>')
    return html[:end] if end > 0 else html[:1_000_000]


def icon_links(html: str, base: str) -> list[str]:
    """apple-touch-icon and sized icons from a homepage, largest first."""
    ranked = []
    for tag in ICON_LINK.findall(head(html)):
        rel = re.search(r'rel=["\']?([^"\'>]+)', tag, re.I)
        href = re.search(r'href=["\']?([^"\'\s>]+)', tag, re.I)
        if not rel or not href or 'icon' not in rel.group(1).lower():
            continue
        sizes = re.search(r'sizes=["\']?(\d+)', tag, re.I)
        size = int(sizes.group(1)) if sizes else (180 if 'apple' in rel.group(1).lower() else 32 if 'svg' not in tag.lower() else 512)
        ranked.append((size, urljoin(base, href.group(1))))
    return [u for _, u in sorted(ranked, reverse=True)]


def title_matches(html: str, name: str) -> bool:
    """A part of the page title (or og:site_name) must be exactly the employer: 'Centric Software' is not 'Centric'."""
    title = re.search(r'<title[^>]*>(.*?)</title>', head(html), re.I | re.S)
    site_name = re.search(r'''og:site_name["']\s+content=["']([^"']+)''', head(html), re.I)
    parts = [p for x in (title, site_name) if x for p in re.split(r'\s[|:\-–—·]\s|[|:–—·]\s|\s[|–—·]', x.group(1))]
    k = key(name)
    return bool(k) and any(key(p) == k for p in parts)


def fetch(client: httpx.Client, url: str) -> httpx.Response | None:
    try:
        response = client.get(url)
        return response if response.status_code == 200 else None
    except (httpx.HTTPError, ValueError):
        return None


def find_logo(client: httpx.Client, name: str, url: str | None, text: str, source: str | None) -> tuple[str, bytes, str] | None:
    """(domain, image bytes, media type) for the first trustworthy domain with a sharp icon."""
    for domain, trusted in candidates(name, url, text, source)[:6]:
        home = fetch(client, f'https://{domain}/') or fetch(client, f'https://www.{domain}/')
        if home is None and not trusted:
            continue
        # A trusted domain whose homepage blocks robots (denhaag.nl) can still have its icon fetched directly.
        html = home.text if home is not None and 'html' in home.headers.get('content-type', '') else ''
        if not trusted and not title_matches(html, name):
            continue
        tries = (icon_links(html, str(home.url)) if home is not None else []) + [f'https://{domain}/apple-touch-icon.png',
                 f'https://t1.gstatic.com/faviconV2?client=SOCIAL&type=FAVICON&fallback_opts=TYPE,SIZE,URL&url=https://{domain}&size=128']
        for icon in tries[:6]:
            r = fetch(client, icon)
            kind = r is not None and image_ok(r.content, r.headers.get('content-type', ''))
            if kind:
                return domain, r.content, kind
        return None  # the right site, but no sharp icon: keep the monogram rather than guess further
    return None


def http_client() -> httpx.Client:
    return httpx.Client(timeout=httpx.Timeout(10.0, connect=6.0), headers=UA, follow_redirects=True, max_redirects=4)
