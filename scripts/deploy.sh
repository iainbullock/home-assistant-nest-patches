#!/bin/sh
# Run from this checkout on the Docker host. No download, upgrade or pruning.
set -eu
umask 077
cd "$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)"
exec 9>/var/run/homeassistant-compose-deploy.lock
flock -n 9 || { echo 'Another deployment is active'; exit 1; }
[ "$(docker exec homeassistant cat /config/.HA_VERSION)" = '2026.11.2' ] || { echo 'Unsupported HA version'; exit 1; }
mkdir -p .deploy-state
state=$(mktemp -d "$PWD/.deploy-state/run-XXXXXXXX")
docker inspect homeassistant > "$state/before.json"
docker compose -p hass config --format json > "$state/desired.json"
image=ghcr.io/home-assistant/home-assistant:2026.11.2@sha256:493a07e8f6530fc640223f4a0a5248f20a61ca2f718bb1d31efbf08a2c5ea28f
docker run --rm --pull never --network none -v "$PWD:/project:ro" --entrypoint python "$image" /project/scripts/preflight.py /project "/project/.deploy-state/$(basename "$state")"
docker exec homeassistant python -c 'import json; from pathlib import Path; assert all(json.loads((Path("/mnt/local-data/snapshots")/c/".recording.json").read_text()).get("finished") is not None for c in ("driveway","garage")), "Recorder active or unresolved; defer deployment"'
if [ "${1:-}" = '--check' ]; then echo 'Read-only deployment preflight passed'; exit 0; fi
[ "$#" -eq 0 ] || { echo 'Usage: sh scripts/deploy.sh [--check]'; exit 1; }
docker compose -p hass up -d --no-deps --no-build --pull never hass
printf '%s\n' "$state" > .deploy-state/latest
