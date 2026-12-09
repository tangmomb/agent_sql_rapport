#!/usr/bin/env bash
set -euo pipefail

commit=${1:?Commit required}
repo=${2:?Bare repository required}
root=/srv/agent_sql_rapport
private=$root/private
image=agent-sql-rapport:0.1.0
candidate=agent-sql-rapport:deployment-candidate
stage=$(mktemp -d "$private/release-${commit:0:12}.XXXXXX")
public_stage=
old_image=
app_backed_up=false
app_installed=false
studio_backed_up=false
studio_installed=false
image_updated=false
launcher_updated=false

finish() {
    local status=$?
    trap - EXIT
    if (( status != 0 )); then
        set +e
        if $image_updated && [[ -n $old_image ]]; then
            docker tag "$old_image" "$image"
        fi
        if $launcher_updated; then
            mv -T "$stage/report-before" "$private/report"
        fi
        if $studio_installed; then
            sudo -n mv -T "$root/studio" "$stage/studio-failed"
        fi
        if $studio_backed_up; then
            sudo -n mv -T "$stage/studio-before" "$root/studio"
        fi
        if $app_installed; then
            mv -T "$private/app" "$stage/app-failed"
        fi
        if $app_backed_up; then
            mv -T "$stage/app-before" "$private/app"
        fi
        echo "Deployment failed. Build log and staged files: $stage" >&2
    fi
    if [[ -n $public_stage && -d $public_stage ]]; then
        sudo -n rm -r -- "$public_stage"
    fi
    exit "$status"
}
trap finish EXIT

mkdir "$stage/app"
git --git-dir="$repo" archive "$commit" studio src scripts pyproject.toml uv.lock |
    tar -xf - -C "$stage/app"
if ! docker build -f "$stage/app/scripts/contabo.Dockerfile" -t "$candidate" "$stage/app" > "$stage/build.log" 2>&1; then
    tail -40 "$stage/build.log" >&2
    exit 1
fi
docker run --rm --network none "$candidate" --help > /dev/null

public_stage=$(sudo -n mktemp -d "$root/.studio-next.XXXXXX")
sudo -n rsync -r --chmod=D755,F644 "$stage/app/studio/" "$public_stage/"
sudo -n chmod 755 "$public_stage"
old_image=$(docker image inspect --format '{{.Id}}' "$image" 2>/dev/null || true)

chmod 700 "$stage/app"
mv -T "$private/app" "$stage/app-before"
app_backed_up=true
mv -T "$stage/app" "$private/app"
app_installed=true
sudo -n mv -T "$root/studio" "$stage/studio-before"
studio_backed_up=true
sudo -n mv -T "$public_stage" "$root/studio"
studio_installed=true
docker tag "$candidate" "$image"
image_updated=true

cp -p "$private/report" "$stage/report-before"
install -m 700 "$private/app/scripts/contabo-report.sh" "$stage/report-next"
mv -T "$stage/report-next" "$private/report"
launcher_updated=true
"$private/report" --help > /dev/null
site=https://agent-sql-rapport.tanguym.fr
for asset in index.html demo.js rapport.html rapport.css rapport.js studio.js; do
    curl --fail --silent --show-error --max-time 15 "$site/$asset" |
        cmp "$private/app/studio/$asset" -
done

if [[ -n $old_image && $old_image != "$(docker image inspect --format '{{.Id}}' "$image")" ]]; then
    docker tag "$old_image" agent-sql-rapport:previous
fi
printf '%s\n' "$commit" > "$stage/commit"
mv -f "$stage/commit" "$private/deployed-commit"
printf 'Deployed %s\n' "$commit"
