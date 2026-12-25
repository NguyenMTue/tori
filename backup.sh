#!/usr/bin/env bash
set -euo pipefail
umask 077
cd -- "$(dirname -- "$0")"

export COMPOSE_PROJECT_NAME=${COMPOSE_PROJECT_NAME:-tori-prod}
backups=${TORI_DEPLOY_DIR:-.tori-deploy}/backups
mkdir -p -- "$backups"
exec 8>"$backups/.lock"
flock 8

temporary=$(mktemp -d -- "$backups/.backup.XXXXXX")
trap 'rm -rf -- "$temporary"' EXIT
compose() {
    docker compose --env-file "${TORI_ENV_FILE:-.env.prod}" -f compose.prod.yaml "$@"
}
# A backup outlives the day, so it must not name addresses: not the ones that count
# attempts, and not the keys that the assistant hides them with.
compose exec -T postgres sh -ec \
    'PGPASSWORD="$POSTGRES_PASSWORD" pg_dump -h 127.0.0.1 -U "$POSTGRES_USER" -d "$POSTGRES_DB" --format=custom --exclude-table-data=assistant_address_keys --exclude-table-data=login_limits' \
    > "$temporary/database.dump"
# After the database: photo files are never changed or removed, so every row has its file.
compose run --rm -T photos -cf - . > "$temporary/photos.tar"
tar -C "$temporary" -cf "$temporary/backup.tar" database.dump photos.tar
backup=$backups/tori-$(date -u +%Y%m%dT%H%M%SZ)-${temporary##*.}.tar
mv -- "$temporary/backup.tar" "$backup"

export LC_ALL=C
older=()
for file in "$backups"/tori-*.tar; do
    if [[ $file != "$backup" ]]; then older+=("$file"); fi
done
if (( ${#older[@]} > 6 )); then
    rm -- "${older[@]:0:${#older[@]}-6}"
fi
printf '%s\n' "$backup"
