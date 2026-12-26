#!/usr/bin/env bash
# Interrupt only this project's local broker. Restore it even if the booking check fails.
set -euo pipefail
export DOCKER_CONTEXT=default
export TRAEFIK_PORT="$(sed -n 's/^TRAEFIK_PORT=//p' .env)"
compose=(docker compose --env-file .env -f platform/compose.yaml)
restore_broker() {
    "${compose[@]}" up -d --wait redpanda
}
trap restore_broker EXIT
"${compose[@]}" stop redpanda
trip_id=$(uv run python platform/recovery_check.py)
restore_broker
trap - EXIT
uv run python platform/recovery_check.py "$trip_id"
