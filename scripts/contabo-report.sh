#!/bin/sh
set -eu

root=$(CDPATH='' cd -- "$(dirname -- "$0")" && pwd)
exec docker run --rm \
  --user "$(id -u):$(id -g)" \
  --network rag_ionis_default \
  --cpus 1 --memory 768m --pids-limit 96 \
  --cap-drop ALL --security-opt no-new-privileges --read-only --tmpfs /tmp:rw,nosuid,nodev,size=96m \
  --env-file "$root/.env" \
  --mount "type=bind,src=$root/runs,dst=/app/runs" \
  --mount "type=bind,src=$root/output,dst=/app/output" \
  agent-sql-rapport:0.1.0 "$@"
