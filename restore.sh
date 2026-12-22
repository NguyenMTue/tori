#!/usr/bin/env bash
set -euo pipefail
umask 077

if [[ $# != 2 || ! $2 =~ ^[a-z_][a-z0-9_]{0,62}$ ]]; then
    echo 'Usage: ./restore.sh BACKUP_FILE NEW_DATABASE (a lowercase PostgreSQL identifier)' >&2
    exit 2
fi
dump=$(realpath -- "$1")
test -s "$dump"
cd -- "$(dirname -- "$0")"
export COMPOSE_PROJECT_NAME=${COMPOSE_PROJECT_NAME:-tori-prod}
state=${TORI_DEPLOY_DIR:-.tori-deploy}
mkdir -p -- "$state"
exec 9>"$state/deploy.lock"
flock -n 9 || { echo 'Another deployment or restore is running.' >&2; exit 1; }

docker compose --env-file "${TORI_ENV_FILE:-.env.prod}" -f compose.prod.yaml exec -T postgres sh -ec '
    export PGPASSWORD="$POSTGRES_PASSWORD" PGHOST=127.0.0.1 PGUSER="$POSTGRES_USER"
    createdb --template=template0 -- "$1"
    pg_restore --single-transaction --exit-on-error --dbname="$1"
' sh "$2" < "$dump"
echo "Restored into $2; the live database was not changed."
