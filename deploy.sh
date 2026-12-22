#!/usr/bin/env bash
set -euo pipefail
umask 077
cd -- "$(dirname -- "$0")"

if [[ $# != 1 ]]; then
    echo 'Usage: ./deploy.sh COMMIT' >&2
    exit 2
fi

TORI_DEPLOY_DIR=$(realpath -m -- "${TORI_DEPLOY_DIR:-.tori-deploy}")
TORI_ENV_FILE=$(realpath -e -- "${TORI_ENV_FILE:-.env.prod}")
export TORI_DEPLOY_DIR TORI_ENV_FILE
export COMPOSE_PROJECT_NAME=${COMPOSE_PROJECT_NAME:-tori-prod}
state=$TORI_DEPLOY_DIR
mkdir -p -- "$state/releases"
exec 9>"$state/deploy.lock"
flock -n 9 || { echo 'Another deployment or restore is running.' >&2; exit 1; }

current=
previous=
if [[ -f $state/active ]]; then
    { read -r current; read -r previous; } < "$state/active"
fi

compose() {
    local release=$1
    shift
    TORI_RELEASE=$release docker compose --env-file "$TORI_ENV_FILE" \
        -f "$state/releases/$release/compose.prod.yaml" "$@"
}

start() {
    compose "$1" up -d --no-deps --no-build --pull never --wait --wait-timeout 90 api web
}

staging=
staged_state=
switching=0
cleanup() {
    local status=$?
    if (( status != 0 && switching )); then
        if [[ -n $current ]]; then
            echo "Activation failed; restarting $current." >&2
            start "$current" || echo 'Recovery failed; check service logs and database compatibility.' >&2
        else
            compose "$target" rm -sf api web || echo 'Could not remove failed application containers.' >&2
        fi
    fi
    if [[ -n $staging ]]; then rm -rf -- "$staging"; fi
    if [[ -n $staged_state ]]; then rm -f -- "$staged_state"; fi
    exit "$status"
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

if [[ $1 == --rollback ]]; then
    target=$previous
    if [[ -z $target ]]; then
        echo 'No previous release is recorded.' >&2
        exit 1
    fi
    docker image inspect "$COMPOSE_PROJECT_NAME-api:$target" "$COMPOSE_PROJECT_NAME-web:$target" >/dev/null
else
    target=$(git rev-parse --verify --end-of-options "$1^{commit}")
    if [[ $target == "$current" ]]; then
        echo "$target is already active."
        exit 0
    fi
    if [[ ! -d $state/releases/$target ]]; then
        staging=$(mktemp -d -- "$state/releases/.build.XXXXXX")
        git archive "$target" | tar --same-permissions --no-same-owner -xf - -C "$staging"
        test -f "$staging/compose.prod.yaml"
        mv -T -- "$staging" "$state/releases/$target"
        staging=
    fi
    compose "$target" build api web
    compose "${current:-$target}" up -d --no-recreate --wait --wait-timeout 90 postgres
    ./backup.sh
    compose "$target" run --rm --no-deps --pull never -e 'PGOPTIONS=-c lock_timeout=5s' api alembic upgrade head
fi

staged_state=$(mktemp -- "$state/.active.XXXXXX")
printf '%s\n%s\n' "$target" "$current" > "$staged_state"
switching=1
start "$target"
mv -fT -- "$staged_state" "$state/active"
switching=0
echo "Active release: $target"
