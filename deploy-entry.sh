#!/usr/bin/env bash
# Forced command of the deploy-only SSH key used by .github/workflows/deploy.yml.
# Installed as /usr/local/bin/tori-deploy-entry (DEPLOY.md, section 7), outside /srv/tori, so a
# deployment cannot rewrite the check that lets it in. Accepts one commit id and nothing else.
set -euo pipefail
umask 077

sha=${SSH_ORIGINAL_COMMAND-}
if [[ ! $sha =~ ^[0-9a-f]{40}$ ]]; then
    echo 'Expected one 40-character commit id.' >&2
    exit 2
fi

cd /srv/tori
git fetch -q https://github.com/dinh144/tori.git main
# Only the present tip of main: an old run started again must not bring back an older release.
if [[ $(git rev-parse FETCH_HEAD) != "$sha" ]]; then
    echo "$sha is not the tip of main any more; nothing deployed." >&2
    exit 1
fi
# The same refs ~/work/bin/tori-deploy pushes from the laptop, then the same command.
git push -q . "$sha:refs/heads/main" "$sha:refs/remotes/origin/main"

# Output goes to a file first: a dropped or cancelled connection must not stop a deployment half-way.
trap '' HUP
log=.tori-deploy/actions-deploy.log
status=0
./deploy.sh origin/main >"$log" 2>&1 || status=$?
cat -- "$log"
exit "$status"
