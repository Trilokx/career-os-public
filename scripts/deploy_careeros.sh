#!/bin/zsh
# Update and restart Career OS on the host. Shares data/, state/ and .env with the radar checkout.
# Override the locations with CAREER_OS_HOME and CAREER_OS_SHARED.
set -euo pipefail
export PATH="$HOME/.local/bin:/opt/homebrew/bin:$PATH"
APP="${CAREER_OS_HOME:-$HOME/career-os}"
SHARED="${CAREER_OS_SHARED:-$HOME/career-os-shared}"
cd "$APP"
git pull -q --ff-only
for link in data state .env; do ln -sfn "$SHARED/$link" "$APP/$link"; done
[ -d .venv ] || uv venv -q -p 3.13 .venv
uv pip install -q -p .venv/bin/python -e ".[app,career]"
(cd web && npm ci --silent && npm run build --silent >/dev/null)
.venv/bin/python -m careeros setup
mkdir -p logs
for svc in com.careeros com.careeros.worker; do
  plist="$HOME/Library/LaunchAgents/$svc.plist"
  [ -f "$plist" ] || sed "s#__APP__#$APP#g" "scripts/$svc.plist.template" > "$plist"
  launchctl kickstart -k "gui/$(id -u)/$svc" 2>/dev/null || launchctl bootstrap "gui/$(id -u)" "$plist"
done
sleep 3
curl -sf http://127.0.0.1:8790/api/health >/dev/null && echo "Career OS running"
# Tailscale: Career OS owns https port 8444 only; never touch other ports on the same host.
tailscale serve status 2>/dev/null | grep -q ":8444" || tailscale serve --bg --https=8444 http://127.0.0.1:8790 >/dev/null
# Own address (career.<tailnet>.ts.net) via a separate tailnet device; :8444 stays as a fallback.
zsh scripts/careeros_tailnet.sh
