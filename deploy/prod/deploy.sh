#!/usr/bin/env bash
set -euo pipefail

BRANCH="${1:-${BRANCH:-main}}"
BASE_DIR="${BASE_DIR:-/edu/jh_edu}"
REPO_URL="${REPO_URL:-}"
GIT_SSH_COMMAND="${GIT_SSH_COMMAND:-ssh -i /root/.ssh/id_ed25519 -o IdentitiesOnly=yes}"
export GIT_SSH_COMMAND
REPO_DIR="${REPO_DIR:-$BASE_DIR/repo}"
RELEASES_DIR="${RELEASES_DIR:-$BASE_DIR/releases}"
CURRENT_LINK="${CURRENT_LINK:-$BASE_DIR/current}"
FRONTEND_RELEASES_DIR="${FRONTEND_RELEASES_DIR:-$BASE_DIR/frontend/releases}"
FRONTEND_CURRENT_LINK="${FRONTEND_CURRENT_LINK:-$BASE_DIR/frontend/current}"
SHARED_DIR="${SHARED_DIR:-$BASE_DIR/shared}"
SCRIPTS_DIR="${SCRIPTS_DIR:-$BASE_DIR/scripts}"
STATE_DIR="${STATE_DIR:-$BASE_DIR/state}"
BACKEND_ENV_SOURCE="${BACKEND_ENV_SOURCE:-$SHARED_DIR/backend.env}"
FRONTEND_ENV_SOURCE="${FRONTEND_ENV_SOURCE:-$SHARED_DIR/frontend.env}"
BACKEND_KEEP_RELEASES="${BACKEND_KEEP_RELEASES:-5}"
FRONTEND_KEEP_RELEASES="${FRONTEND_KEEP_RELEASES:-3}"
RUN_MIGRATE="${RUN_MIGRATE:-0}"
DRAIN_TIMEOUT="${DRAIN_TIMEOUT:-180}"
NGINX_BIN="${NGINX_BIN:-/usr/local/nginx/sbin/nginx}"
NGINX_UPSTREAM_CONF="${NGINX_UPSTREAM_CONF:-/usr/local/nginx/conf/conf.d/jh_edu_backend_upstream.conf}"
SYSTEMD_ENV_DIR="${SYSTEMD_ENV_DIR:-/etc/jh_edu}"
UV_BIN="${UV_BIN:-uv}"
BLUE_PORT="${BLUE_PORT:-8173}"
GREEN_PORT="${GREEN_PORT:-8174}"
HEALTH_PATH="${HEALTH_PATH:-/health}"
RELEASE_ID="${RELEASE_ID:-}"
LEGACY_BACKEND_SERVICE="${LEGACY_BACKEND_SERVICE:-jh-edu-backend.service}"

log() {
  printf '[deploy] %s\n' "$*"
}

fail() {
  printf '[deploy] ERROR: %s\n' "$*" >&2
  exit 1
}

require_file() {
  local path="$1"
  [[ -e "$path" ]] || fail "missing required file: $path"
}

color_port() {
  case "$1" in
    blue) echo "$BLUE_PORT" ;;
    green) echo "$GREEN_PORT" ;;
    *) fail "unknown color: $1" ;;
  esac
}

opposite_color() {
  case "$1" in
    blue) echo "green" ;;
    green) echo "blue" ;;
    none|legacy) echo "blue" ;;
    *) fail "unknown active color: $1" ;;
  esac
}

active_color() {
  if [[ -f "$STATE_DIR/active_color" ]]; then
    local saved
    saved="$(tr -d '[:space:]' < "$STATE_DIR/active_color")"
    if [[ "$saved" == "blue" || "$saved" == "green" ]]; then
      echo "$saved"
      return 0
    fi
  fi

  if [[ -f "$NGINX_UPSTREAM_CONF" ]]; then
    if grep -q "127.0.0.1:$BLUE_PORT" "$NGINX_UPSTREAM_CONF"; then
      echo "blue"
      return 0
    fi
    if grep -q "127.0.0.1:$GREEN_PORT" "$NGINX_UPSTREAM_CONF"; then
      echo "green"
      return 0
    fi
  fi

  if systemctl is-active --quiet jh-edu-backend@blue.service; then
    echo "blue"
    return 0
  fi
  if systemctl is-active --quiet jh-edu-backend@green.service; then
    echo "green"
    return 0
  fi
  if systemctl is-active --quiet "$LEGACY_BACKEND_SERVICE"; then
    echo "legacy"
    return 0
  fi

  echo "none"
}

write_instance_env() {
  local color="$1"
  local port="$2"
  local release_dir="$3"
  local scheduler_enabled="$4"
  local env_file="$SYSTEMD_ENV_DIR/backend-$color.env"

  install -d "$SYSTEMD_ENV_DIR"
  cat > "$env_file" <<EOF
APP_COLOR=$color
APP_PORT=$port
APP_RELEASE_ID=$RELEASE_ID
APP_RELEASE_DIR=$release_dir
SCHEDULED_JOB_SCHEDULER_ENABLED=$scheduler_enabled
REMINDER_SCHEDULER_ENABLED=$scheduler_enabled
EOF
}

write_upstream_conf() {
  local color="$1"
  local port="$2"
  local tmp_file
  tmp_file="$(mktemp)"
  cat > "$tmp_file" <<EOF
upstream jh_edu_backend {
    server 127.0.0.1:$port max_fails=3 fail_timeout=10s;
    keepalive 32;
}
# active_color=$color
EOF
  install -m 0644 "$tmp_file" "$NGINX_UPSTREAM_CONF"
  rm -f "$tmp_file"
}

reload_nginx() {
  "$NGINX_BIN" -t
  "$NGINX_BIN" -s reload
}

wait_health() {
  local port="$1"
  local deadline=$((SECONDS + 90))
  until curl -fsS "http://127.0.0.1:$port$HEALTH_PATH" >/dev/null; do
    if (( SECONDS >= deadline )); then
      journalctl -u "jh-edu-backend@$NEXT_COLOR.service" -n 120 --no-pager || true
      fail "health check timed out on port $port"
    fi
    sleep 2
  done
}

active_connections() {
  local port="$1"
  ss -Htan "sport = :$port" 2>/dev/null | awk '$1 ~ /ESTAB|FIN-WAIT|SYN-RECV|CLOSE-WAIT/ {count++} END {print count + 0}'
}

drain_old_backend() {
  local color="$1"
  local port="$2"
  [[ "$color" == "none" || "$color" == "legacy" ]] && return 0

  log "draining old backend color=$color port=$port timeout=${DRAIN_TIMEOUT}s"
  local deadline=$((SECONDS + DRAIN_TIMEOUT))
  local count
  while true; do
    count="$(active_connections "$port")"
    if [[ "$count" == "0" ]]; then
      log "old backend drained"
      return 0
    fi
    if (( SECONDS >= deadline )); then
      log "drain timeout reached with $count active connection(s); stopping old backend"
      return 0
    fi
    sleep 2
  done
}

ensure_repo() {
  mkdir -p "$BASE_DIR" "$RELEASES_DIR" "$FRONTEND_RELEASES_DIR" "$SHARED_DIR" "$SCRIPTS_DIR" "$STATE_DIR"
  if [[ -d "$REPO_DIR/.git" ]]; then
    return 0
  fi
  [[ -n "$REPO_URL" ]] || fail "repo not found at $REPO_DIR and REPO_URL is empty"
  git clone "$REPO_URL" "$REPO_DIR"
}

copy_source() {
  local target="$1"
  rsync -a --delete \
    --exclude ".git" \
    --exclude "backend/.venv" \
    --exclude "frontend/node_modules" \
    --exclude "frontend/dist" \
    --exclude "student-portal/node_modules" \
    --exclude "chrome-extension/node_modules" \
    --exclude ".env" \
    --exclude ".env.*" \
    "$REPO_DIR/" "$target/"
}

prepare_backend() {
  local release_dir="$1"
  cd "$release_dir/backend"
  cp "$BACKEND_ENV_SOURCE" .env
  if [[ -x "$CURRENT_LINK/backend/.venv/bin/python" ]]; then
    cp -a "$CURRENT_LINK/backend/.venv" .venv
  else
    "$UV_BIN" venv --python 3.12
  fi
  "$UV_BIN" pip install -e .
  if [[ "$RUN_MIGRATE" == "1" ]]; then
    .venv/bin/alembic upgrade heads
  fi
}

prepare_frontend() {
  local release_dir="$1"
  local frontend_release_dir="$2"
  cd "$release_dir/frontend"
  cp "$FRONTEND_ENV_SOURCE" .env.production
  npm ci
  npm run build:fast
  mkdir -p "$frontend_release_dir"
  rsync -a --delete dist/ "$frontend_release_dir/"
}

prune_releases() {
  local dir="$1"
  local keep="$2"
  local current_real="$3"
  find "$dir" -mindepth 1 -maxdepth 1 -type d | sort -r | while read -r release; do
    [[ "$release" == "$current_real" ]] && continue
    printf '%s\n' "$release"
  done | tail -n +"$keep" | xargs -r rm -rf
}

require_file "$BACKEND_ENV_SOURCE"
require_file "$FRONTEND_ENV_SOURCE"
require_file "$NGINX_BIN"

ensure_repo
cd "$REPO_DIR"
log "fetching branch=$BRANCH"
git fetch origin "$BRANCH"
git checkout "$BRANCH"
git reset --hard "origin/$BRANCH"
GIT_SHA="$(git rev-parse --short HEAD)"
if [[ -z "$RELEASE_ID" ]]; then
  RELEASE_ID="$(date +%Y%m%d%H%M%S)-$GIT_SHA"
fi

RELEASE_DIR="$RELEASES_DIR/$RELEASE_ID"
FRONTEND_RELEASE_DIR="$FRONTEND_RELEASES_DIR/$RELEASE_ID"
OLD_COLOR="$(active_color)"
NEXT_COLOR="$(opposite_color "$OLD_COLOR")"
NEXT_PORT="$(color_port "$NEXT_COLOR")"
OLD_PORT=""
if [[ "$OLD_COLOR" != "none" && "$OLD_COLOR" != "legacy" ]]; then
  OLD_PORT="$(color_port "$OLD_COLOR")"
fi

log "release=$RELEASE_ID old=$OLD_COLOR next=$NEXT_COLOR next_port=$NEXT_PORT"
mkdir -p "$RELEASE_DIR"
copy_source "$RELEASE_DIR"

cat > "$RELEASE_DIR/release.json" <<EOF
{
  "releaseId": "$RELEASE_ID",
  "branch": "$BRANCH",
  "gitSha": "$GIT_SHA",
  "color": "$NEXT_COLOR",
  "port": $NEXT_PORT,
  "builtAt": "$(date -Iseconds)"
}
EOF

log "preparing backend"
prepare_backend "$RELEASE_DIR"

log "preparing frontend"
prepare_frontend "$RELEASE_DIR" "$FRONTEND_RELEASE_DIR"

log "starting next backend with scheduler enabled"
write_instance_env "$NEXT_COLOR" "$NEXT_PORT" "$RELEASE_DIR" "true"
systemctl daemon-reload
systemctl restart "jh-edu-backend@$NEXT_COLOR.service"
wait_health "$NEXT_PORT"

log "switching frontend"
ln -sfn "$FRONTEND_RELEASE_DIR" "$FRONTEND_CURRENT_LINK"

log "switching nginx upstream"
write_upstream_conf "$NEXT_COLOR" "$NEXT_PORT"
reload_nginx
curl -fsS "http://127.0.0.1:$NEXT_PORT$HEALTH_PATH" >/dev/null

if [[ "$OLD_COLOR" == "legacy" ]]; then
  log "stopping legacy backend service"
  systemctl stop "$LEGACY_BACKEND_SERVICE" || true
elif [[ "$OLD_COLOR" != "none" ]]; then
  drain_old_backend "$OLD_COLOR" "$OLD_PORT"
  log "stopping old backend color=$OLD_COLOR"
  systemctl stop "jh-edu-backend@$OLD_COLOR.service" || true
fi

log "switching backend current"
ln -sfn "$RELEASE_DIR" "$CURRENT_LINK"

printf '%s\n' "$NEXT_COLOR" > "$STATE_DIR/active_color"
printf '%s\n' "$RELEASE_ID" > "$STATE_DIR/active_release"

log "external health checks"
curl -fsS "https://bns.hlxfjy.cn$HEALTH_PATH" >/dev/null

log "pruning old releases"
prune_releases "$RELEASES_DIR" "$BACKEND_KEEP_RELEASES" "$(readlink -f "$CURRENT_LINK")"
prune_releases "$FRONTEND_RELEASES_DIR" "$FRONTEND_KEEP_RELEASES" "$(readlink -f "$FRONTEND_CURRENT_LINK")"

log "done release=$RELEASE_ID color=$NEXT_COLOR frontend=https://fns.hlxfjy.cn backend=https://bns.hlxfjy.cn"
