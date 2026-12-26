#!/usr/bin/env bash
# Give the simulated fleet an isolated, ephemeral location index.
set -euo pipefail
export DOCKER_CONTEXT=default
instance=$(docker run --rm -d -p 127.0.0.1::6379 redis:7.4.11-alpine redis-server --save "" --appendonly no)
trap 'docker stop "$instance" >/dev/null' EXIT
port=$(docker port "$instance" 6379/tcp | cut -d: -f2)
uv run python load/fleet.py --port "$port" "$@"
