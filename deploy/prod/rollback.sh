#!/usr/bin/env bash
set -euo pipefail

TARGET_RELEASE="${1:-}"
BASE_DIR="${BASE_DIR:-/edu/jh_edu}"
RELEASES_DIR="${RELEASES_DIR:-$BASE_DIR/releases}"
CURRENT_LINK="${CURRENT_LINK:-$BASE_DIR/current}"
FRONTEND_RELEASES_DIR="${FRONTEND_RELEASES_DIR:-$BASE_DIR/frontend/releases}"
FRONTEND_CURRENT_LINK="${FRONTEND_CURRENT_LINK:-$BASE_DIR/frontend/current}"
STATE_DIR="${STATE_DIR:-$BASE_DIR/state}"
SYSTEMD_ENV_DIR="${SYSTEMD_ENV_DIR:-/etc/jh_edu}"
NGINX_BIN="${NGINX_BIN:-/usr/local/nginx/sbin/nginx}"
NGINX_UPSTREAM_CONF="${NGINX_UPSTREAM_CONF:-/usr/local/nginx/conf/conf.d/jh_edu_backend_upstream.conf}"
BLUE_PORT="${BLUE_PORT:-8173}"
GREEN_PORT="${GREEN_PORT:-8174}"
HEALTH_PATH="${HEALTH_PATH:-/health}"
DRAIN_TIMEOUT="${DRAIN_TIMEOUT:-180}"

log() {
  printf '[rollback] %s\n' "$*"
}

fail() {
  printf '[rollback] ERROR: %s\n' "$*" >&2
  exit 1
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
    none) echo "blue" ;;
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
  echo "none"
}

release_id_from_path() {
  basename "$1"
}

resolve_target_release() {
  if [[ -n "$TARGET_RELEASE" ]]; then
    if [[ -d "$TARGET_RELEASE" ]]; then
      readlink -f "$TARGET_RELEASE"
      return 0
    fi
    if [[ -d "$RELEASES_DIR/$TARGET_RELEASE" ]]; then
      readlink -f "$RELEASES_DIR/$TARGET_RELEASE"
      return 0
    fi
    fail "target release not found: $TARGET_RELEASE"
  fi

  local current_real
  current_real="$(readlink -f "$CURRENT_LINK" 2>/dev/null || true)"
  find "$RELEASES_DIR" -mindepth 1 -maxdepth 1 -type d | sort -r | while read -r release; do
    local release_real
    release_real="$(readlink -f "$release")"
    [[ "$release_real" == "$current_real" ]] && continue
    echo "$release_real"
  done | head -n 1
}

write_instance_env() {
  local color="$1"
  local port="$2"
  local release_dir="$3"
  local scheduler_enabled="$4"
  local release_id
  release_id="$(release_id_from_path "$release_dir")"
  install -d "$SYSTEMD_ENV_DIR"
  cat > "$SYSTEMD_ENV_DIR/backend-$color.env" <<EOF
APP_COLOR=$color
APP_PORT=$port
APP_RELEASE_ID=$release_id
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
  local color="$1"
  local port="$2"
  local deadline=$((SECONDS + 90))
  until curl -fsS "http://127.0.0.1:$port$HEALTH_PATH" >/dev/null; do
    if (( SECONDS >= deadline )); then
      journalctl -u "jh-edu-backend@$color.service" -n 120 --no-pager || true
      fail "health check timed out on port $port"
    fi
    sleep 2
  done
}

active_connections() {
  local port="$1"
  ss -Htan "sport = :$port" 2>/dev/null | awk '$1 ~ /ESTAB|FIN-WAIT|SYN-RECV|CLOSE-WAIT/ {count++} END {print count + 0}'
}

drain_backend() {
  local color="$1"
  local port="$2"
  [[ "$color" == "none" ]] && return 0
  local deadline=$((SECONDS + DRAIN_TIMEOUT))
  local count
  while true; do
    count="$(active_connections "$port")"
    [[ "$count" == "0" ]] && return 0
    (( SECONDS >= deadline )) && return 0
    sleep 2
  done
}

TARGET_DIR="$(resolve_target_release)"
[[ -n "$TARGET_DIR" ]] || fail "no previous release found"

TARGET_ID="$(release_id_from_path "$TARGET_DIR")"
FRONTEND_TARGET_DIR="$FRONTEND_RELEASES_DIR/$TARGET_ID"
[[ -d "$FRONTEND_TARGET_DIR" ]] || fail "frontend release not found: $FRONTEND_TARGET_DIR"
[[ -x "$TARGET_DIR/backend/.venv/bin/python" ]] || fail "backend venv is not runnable: $TARGET_DIR/backend/.venv/bin/python"
[[ -x "$NGINX_BIN" ]] || fail "nginx binary is not executable: $NGINX_BIN"

OLD_COLOR="$(active_color)"
NEXT_COLOR="$(opposite_color "$OLD_COLOR")"
NEXT_PORT="$(color_port "$NEXT_COLOR")"
OLD_PORT=""
if [[ "$OLD_COLOR" != "none" ]]; then
  OLD_PORT="$(color_port "$OLD_COLOR")"
fi

log "target=$TARGET_ID old=$OLD_COLOR next=$NEXT_COLOR"
write_instance_env "$NEXT_COLOR" "$NEXT_PORT" "$TARGET_DIR" "true"
systemctl daemon-reload
systemctl restart "jh-edu-backend@$NEXT_COLOR.service"
wait_health "$NEXT_COLOR" "$NEXT_PORT"

ln -sfn "$FRONTEND_TARGET_DIR" "$FRONTEND_CURRENT_LINK"
write_upstream_conf "$NEXT_COLOR" "$NEXT_PORT"
reload_nginx

if [[ "$OLD_COLOR" != "none" ]]; then
  drain_backend "$OLD_COLOR" "$OLD_PORT"
  systemctl stop "jh-edu-backend@$OLD_COLOR.service" || true
fi

ln -sfn "$TARGET_DIR" "$CURRENT_LINK"

mkdir -p "$STATE_DIR"
printf '%s\n' "$NEXT_COLOR" > "$STATE_DIR/active_color"
printf '%s\n' "$TARGET_ID" > "$STATE_DIR/active_release"
curl -fsS "https://bns.hlxfjy.cn$HEALTH_PATH" >/dev/null

log "rollback complete release=$TARGET_ID color=$NEXT_COLOR"
