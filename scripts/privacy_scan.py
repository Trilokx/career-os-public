"""Light privacy and secret scan over the files Git tracks; run in CI and before publishing.

    python scripts/privacy_scan.py

Fails (exit 1) on: personal home paths, e-mail addresses outside reserved example domains, API-key/token shapes,
private-key blocks, IBAN/BSN-like numbers, names of the private predecessor repos/paths and personal targets (a real
employer name, salary floors, home town, the Gulf region outside the documented example config, personal launchd labels). Findings print file:line and the
rule name only, never the matched value. gitleaks (see CI) additionally scans the whole history.
"""
from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKIP = {'web/package-lock.json'}
SKIP_SUFFIX = {'.webp', '.png', '.svg', '.ico', '.woff2'}
EXAMPLE_DOMAIN = re.compile(r'(example|test|invalid|localhost)(\.[a-z]+)?$|^(users\.noreply\.github\.com|noreply\.github\.com)$', re.I)

RULES = {
    'home-path': re.compile(r'(/Users/[A-Za-z0-9._-]+|/home/[A-Za-z0-9._-]+|[A-Za-z]:\\Users\\[A-Za-z0-9._-]+)'),
    'private-name': re.compile(r'career-os-v2|job-discovery-engine|obsidian-brain|Trilokx/career-os\b(?!-public)'),
    'api-key': re.compile(r'(sk-[A-Za-z0-9_-]{20,}|sk-or-v1-[A-Za-z0-9]{20,}|ghp_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{30,}'
                          r'|xox[bpa]-[A-Za-z0-9-]{10,}|AIza[0-9A-Za-z_-]{30,}|AKIA[0-9A-Z]{16}|ya29\.[0-9A-Za-z_-]{20,})'),
    'private-key': re.compile(r'-----BEGIN [A-Z ]*PRIVATE KEY-----'),
    'iban': re.compile(r'\b[A-Z]{2}[0-9]{2}[A-Z]{4}[0-9]{10}\b'),
    'personal-employer': re.compile(r'(?i)kademaker'),
    'personal-salary': re.compile(r'(?i)(€\s?45\s?k\b|\b45k\b|\b(?:floor_eur_year|salary_hard_floor)\W{1,4}45[.,]?000\b|\bAED\s?12[.,]?000\b|\bAED\s?12\s?k\b|\b12k net\b)'),
    'personal-home': re.compile(r"(?i)(home_base\W{1,4}rotterdam|'location'\W{1,3}rotterdam|primary_regions:.*rotterdam)"),
    'personal-launchd-label': re.compile(r'com\.trlx\b'),
    'secret-assignment': re.compile(r'(?i)\b(password|secret|token|api[_-]?key)\b\s*[:=]\s*["\'][A-Za-z0-9/+_-]{16,}["\']'),
}
# The Gulf may only appear in the documented example configuration, never as a built-in route.
REGION_EXAMPLE_FILES = {'docs/configuration.md'}
GULF = re.compile(r'(?i)\b(dubai|emirates|emirati\w*|abu dhabi|uae|vae)\b')
EMAIL = re.compile(r'[A-Za-z0-9._%+-]+@([A-Za-z0-9.-]+\.[A-Za-z]{2,})')


def tracked() -> list[Path]:
    out = subprocess.run(['git', 'ls-files', '-z'], cwd=ROOT, capture_output=True, check=True).stdout.decode().split('\0')
    return [ROOT / p for p in out if p and p not in SKIP and Path(p).suffix not in SKIP_SUFFIX]


def main() -> int:
    findings = []
    for path in tracked():
        try:
            text = path.read_text(encoding='utf-8')
        except (UnicodeDecodeError, FileNotFoundError):
            continue
        rel = path.relative_to(ROOT).as_posix()
        for number, line in enumerate(text.splitlines(), 1):
            if rel != 'scripts/privacy_scan.py':
                findings += [(rel, number, name) for name, rule in RULES.items() if rule.search(line)]
            if rel not in REGION_EXAMPLE_FILES and rel != 'scripts/privacy_scan.py' and GULF.search(line):
                findings.append((rel, number, 'gulf-region-outside-example-config'))
            findings += [(rel, number, 'email') for m in EMAIL.finditer(line)
                         if not EXAMPLE_DOMAIN.search(m.group(1)) and not m.group(1).lower().endswith(('googleapis.com', 'npmjs.org'))]
    for rel, number, name in findings:
        print(f'{rel}:{number}: {name}')
    print(f'privacy scan: {len(findings)} finding(s)')
    return 1 if findings else 0


if __name__ == '__main__':
    sys.exit(main())
