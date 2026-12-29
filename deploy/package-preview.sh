#!/usr/bin/env bash
# Package only a committed, reviewed tree. Never copy local environment files or volumes.
set -euo pipefail
cd "$(git rev-parse --show-toplevel)"
git cat-file -e HEAD:services/trips/src/trips/migrations/0012_trip_repeat_count_trip_series_id_trip_series_index.py
git archive --format=tar.gz HEAD -- .dockerignore .env.example .python-version Makefile README.md pyproject.toml uv.lock apps/rider-web contracts packages platform services deploy/Dockerfile.web
