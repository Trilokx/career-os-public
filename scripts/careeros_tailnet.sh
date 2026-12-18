#!/bin/zsh
# Gives Career OS its own tailnet device and address (https://career.<tailnet>.ts.net),
# so it never shares a hostname or port with FinOS or other apps on this Mac.
# A userspace tailscaled in a container proxies 443 to the app on the host's loopback.
# We run tailscaled directly instead of the image's boot script: that script gives
# up on an unapproved login after 60s and restarts, so every login link died within a minute.
# First run prints a login link that stays valid until you approve it.
set -euo pipefail
NAME=careeros-tailscale
if ! docker inspect "$NAME" >/dev/null 2>&1; then
  docker run -d --name "$NAME" --restart unless-stopped -v careeros-tailscale-state:/var/lib/tailscale \
    --entrypoint tailscaled tailscale/tailscale:stable \
    --tun=userspace-networking --statedir=/var/lib/tailscale --socket=/tmp/tailscaled.sock >/dev/null
fi
docker start "$NAME" >/dev/null
ts() { docker exec "$NAME" tailscale --socket=/tmp/tailscaled.sock "$@"; }
sleep 2
if ts status >/dev/null 2>&1; then
  ts serve status 2>/dev/null | grep -q 8790 || ts serve --bg --https=443 http://host.docker.internal:8790 >/dev/null
  exit 0
fi
# A login is already waiting for approval: show that link instead of replacing it with a new one.
pending=$(ts status 2>&1 | grep -o 'https://login.tailscale.com/[^ ]*' | head -1 || true)
if [ -n "$pending" ]; then echo "Approve this device: $pending"; exit 0; fi
# Not logged in yet: start a login that waits indefinitely, then configure serve once approved.
docker exec -d "$NAME" sh -c 'tailscale --socket=/tmp/tailscaled.sock up --hostname=career --accept-dns=false --timeout=0 &&
  tailscale --socket=/tmp/tailscaled.sock serve --bg --https=443 http://host.docker.internal:8790'
sleep 5
docker exec "$NAME" tailscale --socket=/tmp/tailscaled.sock status 2>&1 | grep -o 'https://login.tailscale.com/[^ ]*' | head -1 | sed 's/^/Approve this device: /'
