#!/usr/bin/env bash
set -euo pipefail

BASE_DIR="${BASE_DIR:-/root/jobFlam/jh_edu}"
CURRENT_LINK="${CURRENT_LINK:-$BASE_DIR/current}"
RELEASES_DIR="${RELEASES_DIR:-$BASE_DIR/releases}"
NGINX_BIN="${NGINX_BIN:-}"

log() {
  printf '[rollback] %s\n' "$*"
}

detect_nginx_bin() {
  if [[ -n "${NGINX_BIN:-}" ]]; then
    echo "$NGINX_BIN"
    return 0
  fi

  local candidate
  for candidate in "$(command -v nginx 2>/dev/null || true)" /usr/sbin/nginx /usr/local/nginx/sbin/nginx /opt/homebrew/bin/nginx; do
    if [[ -n "${candidate:-}" && -x "$candidate" ]]; then
      echo "$candidate"
      return 0
    fi
  done

  return 1
}

reload_nginx() {
  if systemctl list-unit-files 2>/dev/null | awk '{print $1}' | grep -qx 'nginx.service'; then
    systemctl reload nginx
    return 0
  fi

  local nginx_bin
  if nginx_bin="$(detect_nginx_bin)"; then
    "$nginx_bin" -t
    "$nginx_bin" -s reload
    return 0
  fi

  echo "unable to reload nginx: no systemd unit and no nginx binary found" >&2
  return 1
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
reload_nginx

log "health checks"
curl -f http://127.0.0.1:8173/health
curl -f https://bns.hlxfjy.cn/health

log "rollback complete"
