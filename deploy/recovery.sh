#!/usr/bin/env bash
# Local PostgreSQL snapshots and an isolated restore drill.
set -euo pipefail
umask 077
cd "$(dirname "$0")/.."
export DOCKER_CONTEXT=default
compose=(docker compose --env-file .env -f platform/compose.yaml)
databases=(identity trips payments)

snapshot() {
  mkdir -p .backups
  archive=$(mktemp -d ".backups/$(date -u +%Y%m%dT%H%M%SZ)-XXXXXX")
  for db in "${databases[@]}"; do
    "${compose[@]}" exec -T postgres sh -c 'exec pg_dump -U "$POSTGRES_USER" -Fc "$1"' sh "$db" > "$archive/$db.dump"
  done
  (cd "$archive" && sha256sum identity.dump trips.dump payments.dump > manifest.tmp && mv manifest.tmp SHA256SUMS)
  echo "Snapshot saved in $archive"
}

drill() {
  archive=$1
  (cd "$archive" && sha256sum --check SHA256SUMS)
  # Use the same role bootstrap as the local stack with disposable credentials.
  container=$(docker run -d --rm --network none --memory 512m \
    -v "$PWD/platform/postgres/init:/docker-entrypoint-initdb.d:ro" \
    -e POSTGRES_PASSWORD="$(openssl rand -hex 24)" -e SERVICE_DB_PASSWORD="$(openssl rand -hex 24)" \
    postgres:18.6-alpine)
  trap 'docker stop -t 5 "$container" >/dev/null' EXIT
  ready=false
  for _ in {1..60}; do
    if docker exec "$container" pg_isready -h 127.0.0.1 -U postgres >/dev/null; then
      ready=true
      break
    fi
    sleep 1
  done
  "$ready" || { echo "Restore database failed to start" >&2; exit 1; }
  for db in "${databases[@]}"; do
    docker exec -i "$container" pg_restore -U postgres --exit-on-error --single-transaction -d "$db" < "$archive/$db.dump"
  done
  docker exec "$container" psql -v ON_ERROR_STOP=1 -U identity_app -d identity -c 'SELECT count(*) AS riders FROM identity_rider'
  docker exec "$container" psql -v ON_ERROR_STOP=1 -U trips_app -d trips -c 'SELECT count(*) AS rides FROM trips_trip'
  docker exec "$container" psql -v ON_ERROR_STOP=1 -U payments_app -d payments -c 'SELECT count(*) AS credits FROM wallet_credits'
  result=$(docker exec "$container" psql -v ON_ERROR_STOP=1 -U payments_app -d payments -Atc 'SELECT count(*) FROM journal WHERE rider+driver+platform<>0')
  [[ $result == 0 ]] || { echo "Unbalanced journal" >&2; exit 1; }
  echo "All three databases restored in isolation. Journal balanced."
}

case "${1:-}" in
  backup) snapshot ;;
  drill) if [[ -z ${2:-} ]]; then snapshot; else archive=$2; fi; drill "$archive" ;;
  daily) while true; do snapshot; sleep 86400; done ;;
  *) echo "Use backup, drill [directory], or daily" >&2; exit 2 ;;
esac
