#!/usr/bin/env bash
set -euo pipefail

BASE_DIR="${BASE_DIR:-/root/jobFlam/jh_edu}"
CURRENT_LINK="${CURRENT_LINK:-$BASE_DIR/current}"
RELEASES_DIR="${RELEASES_DIR:-$BASE_DIR/releases}"

log() {
  printf '[rollback] %s\n' "$*"
}

CURRENT_TARGET="$(readlink -f "$CURRENT_LINK")"
PREVIOUS_RELEASE="$(find "$RELEASES_DIR" -mindepth 1 -maxdepth 1 -type d | sort -r | grep -v "^$CURRENT_TARGET$" | head -n 1 || true)"

if [[ -z "${PREVIOUS_RELEASE:-}" ]]; then
  echo "No previous release found." >&2
  exit 1
fi

log "switching to $PREVIOUS_RELEASE"
ln -sfn "$PREVIOUS_RELEASE" "$CURRENT_LINK"

log "restarting backend"
systemctl restart jh-edu-backend

log "reloading nginx"
nginx -t
systemctl reload nginx

log "health checks"
curl -f http://127.0.0.1:8173/health
curl -f https://bns.hlxfjy.cn/health

log "rollback complete"
