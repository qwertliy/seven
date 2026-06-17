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

log() {
  printf '[deploy] %s\n' "$*"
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
if [[ ! -x .venv/bin/python ]]; then
  uv venv
fi
. .venv/bin/activate
uv pip install -e .

if command -v alembic >/dev/null 2>&1; then
  if [[ -f alembic.ini ]]; then
    log "running alembic"
    alembic upgrade head
  fi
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
nginx -t
systemctl reload nginx

log "health checks"
curl -f http://127.0.0.1:8173/health
curl -f https://bns.hlxfjy.cn/health

log "pruning old releases"
cd "$RELEASES_DIR"
ls -1dt */ 2>/dev/null | tail -n +"$((KEEP_RELEASES + 1))" | xargs -r rm -rf

log "done $RELEASE_ID"
