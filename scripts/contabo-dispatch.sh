#!/usr/bin/env bash
set -euo pipefail

if [[ ! ${SSH_ORIGINAL_COMMAND:-} =~ ^deploy\ ([0-9a-f]{40})$ ]]; then
    echo "Expected a deployment command with a commit SHA." >&2
    exit 1
fi
commit=${BASH_REMATCH[1]}
private=/srv/agent_sql_rapport/private
repo=$private/deploy-repo.git

exec 9>"$private/deploy.lock"
flock -w 1200 9
if [[ ! -d $repo ]]; then
    git init --bare "$repo"
fi
git --git-dir="$repo" fetch --no-tags https://github.com/tangmomb/agent_sql_rapport.git \
    +refs/heads/master:refs/heads/master
tip=$(git --git-dir="$repo" rev-parse refs/heads/master)
if [[ $commit != "$tip" ]]; then
    echo "Skipping $commit because master now points to $tip."
    exit 0
fi
if [[ -f $private/deployed-commit && $(<"$private/deployed-commit") == "$tip" ]]; then
    echo "$tip is already deployed."
    exit 0
fi
git --git-dir="$repo" show "$tip:scripts/deploy-contabo.sh" | bash -s -- "$tip" "$repo"
