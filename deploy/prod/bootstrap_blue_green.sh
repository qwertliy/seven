#!/usr/bin/env bash
set -euo pipefail

BASE_DIR="${BASE_DIR:-/edu/jh_edu}"
OLD_BASE_DIR="${OLD_BASE_DIR:-/root/jobFlam/jh_edu}"
NGINX_BIN="${NGINX_BIN:-/usr/local/nginx/sbin/nginx}"
NGINX_CONF_DIR="${NGINX_CONF_DIR:-/usr/local/nginx/conf/conf.d}"
SYSTEMD_DIR="${SYSTEMD_DIR:-/etc/systemd/system}"
SYSTEMD_ENV_DIR="${SYSTEMD_ENV_DIR:-/etc/jh_edu}"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

log() {
  printf '[bootstrap] %s\n' "$*"
}

install -d \
  "$BASE_DIR/repo" \
  "$BASE_DIR/releases" \
  "$BASE_DIR/frontend/releases" \
  "$BASE_DIR/shared" \
  "$BASE_DIR/scripts" \
  "$BASE_DIR/state" \
  "$BASE_DIR/backups" \
  "$SYSTEMD_ENV_DIR"

if [[ -f "$OLD_BASE_DIR/shared/backend.env" && ! -f "$BASE_DIR/shared/backend.env" ]]; then
  log "copying backend.env from old base"
  install -m 0600 "$OLD_BASE_DIR/shared/backend.env" "$BASE_DIR/shared/backend.env"
fi

if [[ -f "$OLD_BASE_DIR/shared/frontend.env" && ! -f "$BASE_DIR/shared/frontend.env" ]]; then
  log "copying frontend.env from old base"
  install -m 0600 "$OLD_BASE_DIR/shared/frontend.env" "$BASE_DIR/shared/frontend.env"
fi

log "installing scripts"
install -m 0755 "$SCRIPT_DIR/deploy.sh" "$BASE_DIR/scripts/deploy.sh"
install -m 0755 "$SCRIPT_DIR/rollback.sh" "$BASE_DIR/scripts/rollback.sh"

log "installing systemd template"
install -m 0644 "$SCRIPT_DIR/templates/jh-edu-backend@.service" "$SYSTEMD_DIR/jh-edu-backend@.service"
systemctl daemon-reload

log "installing nginx templates"
if [[ -f "$NGINX_CONF_DIR/jh_edu.conf" ]]; then
  cp "$NGINX_CONF_DIR/jh_edu.conf" "$BASE_DIR/backups/jh_edu.conf.$(date +%Y%m%d%H%M%S)"
fi
install -m 0644 "$SCRIPT_DIR/templates/jh_edu.nginx.conf" "$NGINX_CONF_DIR/jh_edu.conf"
if [[ ! -f "$NGINX_CONF_DIR/jh_edu_backend_upstream.conf" ]]; then
  install -m 0644 "$SCRIPT_DIR/templates/jh_edu_backend_upstream.conf" "$NGINX_CONF_DIR/jh_edu_backend_upstream.conf"
fi

"$NGINX_BIN" -t

log "bootstrap complete. Confirm /edu/jh_edu/shared/*.env, then run: bash $BASE_DIR/scripts/deploy.sh <branch>"
