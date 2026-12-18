#!/bin/zsh
set -euo pipefail

PROJECT_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
PYTHON="$PROJECT_ROOT/.venv/bin/python"

# Non-secret Job Radar v2 feature flags and runtime limits.
if [ -f "$PROJECT_ROOT/scripts/job-radar-v2.env" ]; then
  set -a
  . "$PROJECT_ROOT/scripts/job-radar-v2.env"
  set +a
fi

# One OpenRouter key for the whole system: ~/.config/careeros/openrouter.env. The Python code reads that file
# itself (careeros/keys.py), so a stale key exported here or in an old .env can never shadow it.
unset OPENROUTER_API_KEY

mkdir -p "$PROJECT_ROOT/logs"
cd "$PROJECT_ROOT"

exec "$PYTHON" -m src.cli scan --days 14 --limit "${JOB_RADAR_LIMIT:-20}"
