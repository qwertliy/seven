#!/usr/bin/env bash
set -euo pipefail

BRANCH="${1:-rb_mac}"
BASE_DIR="${BASE_DIR:-/root/jobFlam/jh_edu}"
REPO_DIR="${REPO_DIR:-$BASE_DIR/repo}"
CURRENT_LINK="${CURRENT_LINK:-$BASE_DIR/current}"
SHARED_DIR="${SHARED_DIR:-$BASE_DIR/shared}"
RELEASES_DIR="${RELEASES_DIR:-$BASE_DIR/releases}"
KEEP_RELEASES="${KEEP_RELEASES:-5}"
RELEASE_ID="${RELEASE_ID:-$(date +%Y%m%d%H%M%S)}"
RELEASE_DIR="$RELEASES_DIR/$RELEASE_ID"
BACKEND_ENV_SOURCE="${BACKEND_ENV_SOURCE:-$SHARED_DIR/backend.env}"
FRONTEND_ENV_SOURCE="${FRONTEND_ENV_SOURCE:-$SHARED_DIR/frontend.env}"
PREVIOUS_RELEASE="${PREVIOUS_RELEASE:-$CURRENT_LINK}"
NGINX_BIN="${NGINX_BIN:-}"

log() {
  printf '[deploy] %s\n' "$*"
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

require_file() {
  local path="$1"
  if [[ ! -e "$path" ]]; then
    echo "missing required file: $path" >&2
    exit 1
  fi
}

log "branch=$BRANCH release=$RELEASE_ID"
require_file "$REPO_DIR/.git"
require_file "$BACKEND_ENV_SOURCE"
require_file "$FRONTEND_ENV_SOURCE"

cd "$REPO_DIR"
log "fetching code"
git fetch origin "$BRANCH"
git checkout "$BRANCH"
git reset --hard "origin/$BRANCH"

log "creating release dir"
mkdir -p "$RELEASE_DIR"

log "copying source"
rsync -a --delete \
  --exclude ".git" \
  --exclude "backend/.venv" \
  --exclude "frontend/node_modules" \
  --exclude "frontend/dist" \
  --exclude ".env" \
  --exclude ".env.*" \
  "$REPO_DIR/" "$RELEASE_DIR/"

log "preparing backend"
cd "$RELEASE_DIR/backend"
cp "$BACKEND_ENV_SOURCE" .env
if [[ -d "$PREVIOUS_RELEASE/backend/.venv" ]]; then
  rm -rf .venv
  cp -a "$PREVIOUS_RELEASE/backend/.venv" .venv
else
  echo "missing previous backend venv: $PREVIOUS_RELEASE/backend/.venv" >&2
  exit 1
fi
if [[ ! -x .venv/bin/python ]]; then
  echo "backend venv is not runnable: $RELEASE_DIR/backend/.venv/bin/python" >&2
  exit 1
fi

log "preparing frontend"
cd "$RELEASE_DIR/frontend"
cp "$FRONTEND_ENV_SOURCE" .env.production
npm ci
npm run build:fast

log "switching current release"
ln -sfn "$RELEASE_DIR" "$CURRENT_LINK"

log "restarting backend"
systemctl restart jh-edu-backend

log "reloading nginx"
reload_nginx

log "health checks"
curl -f http://127.0.0.1:8173/health
curl -f https://bns.hlxfjy.cn/health

log "pruning old releases"
cd "$RELEASES_DIR"
ls -1dt */ 2>/dev/null | tail -n +"$((KEEP_RELEASES + 1))" | xargs -r rm -rf

log "done $RELEASE_ID"
