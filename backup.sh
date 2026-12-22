#!/usr/bin/env bash
set -euo pipefail
umask 077
cd -- "$(dirname -- "$0")"

export COMPOSE_PROJECT_NAME=${COMPOSE_PROJECT_NAME:-tori-prod}
backups=${TORI_DEPLOY_DIR:-.tori-deploy}/backups
mkdir -p -- "$backups"
exec 8>"$backups/.lock"
flock 8

temporary=$(mktemp -- "$backups/.dump.XXXXXX")
trap 'rm -f -- "$temporary"' EXIT
docker compose --env-file "${TORI_ENV_FILE:-.env.prod}" -f compose.prod.yaml exec -T postgres sh -ec \
    'PGPASSWORD="$POSTGRES_PASSWORD" pg_dump -h 127.0.0.1 -U "$POSTGRES_USER" -d "$POSTGRES_DB" --format=custom' \
    > "$temporary"
dump=$backups/tori-$(date -u +%Y%m%dT%H%M%SZ)-${temporary##*.}.dump
mv -- "$temporary" "$dump"

export LC_ALL=C
older=()
for file in "$backups"/tori-*.dump; do
    if [[ $file != "$dump" ]]; then older+=("$file"); fi
done
if (( ${#older[@]} > 6 )); then
    rm -- "${older[@]:0:${#older[@]}-6}"
fi
printf '%s\n' "$dump"
