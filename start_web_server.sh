#!/usr/bin/env bash
# Chuanxu v5.1.6 - AI Agent Infra v5.1.6 - PostgreSQL Community unified FastAPI/Uvicorn server controller.

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
RUNTIME_HELPER="$SCRIPT_DIR/scripts/python_runtime.sh"
if [[ ! -f "$RUNTIME_HELPER" ]]; then
  echo "Python runtime helper is missing: $RUNTIME_HELPER" >&2
  exit 1
fi
source "$RUNTIME_HELPER"
if [[ -e "$SCRIPT_DIR/platform-runtime" || -L "$SCRIPT_DIR/platform-runtime" ]]; then
  source "$SCRIPT_DIR/platform-runtime/activate.sh"
  cx_activate_platform_runtime "$SCRIPT_DIR"
  "$PYTHON_BIN" -ISB "$SCRIPT_DIR/platform-runtime/verify.py" "$CX_DATABASE_DIALECT" >&2
fi
VENV_PYTHON="${CX_VENV_DIR:-$SCRIPT_DIR/.venv}/bin/python"
if [[ -z "${PYTHON_BIN:-}" && -x "$VENV_PYTHON" ]]; then
  PYTHON="$VENV_PYTHON"
elif ! PYTHON="$(cx_resolve_python "${PYTHON_BIN:-}")"; then
  echo "Python 3.14+ is required; set PYTHON_BIN to an accessible interpreter." >&2
  exit 1
fi
cx_prepare_python_environment "$PYTHON"
YASHAN_CLIENT_LIB="${CX_YASHAN_LIB_DIR:-$SCRIPT_DIR/.runtime/yashandb-client/lib}"
if [[ -d "$YASHAN_CLIENT_LIB" ]]; then
  export LD_LIBRARY_PATH="$YASHAN_CLIENT_LIB${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
fi

cd "$SCRIPT_DIR"
export PYTHONPATH="$SCRIPT_DIR/scripts:$SCRIPT_DIR${PYTHONPATH:+:$PYTHONPATH}"
if [[ "${1:-start}" =~ ^(start|restart)$ && -z "${CX_CONFIG_PATH:-}" && ! -f "$SCRIPT_DIR/config.json" ]]; then
  "$SCRIPT_DIR/scripts/config_wizard.sh"
fi
# Validate selection before importing any native driver or opening a socket.
DB_DIALECT="$("$PYTHON" -m lib.database_selection --dialect)"
PROFILE="${CX_RUNTIME_PROFILE:-production}"
HOST="${MEMORY_SERVER_HOST:-0.0.0.0}"
PORT="${MEMORY_SERVER_PORT:-8000}"
PID_FILE="${CX_WEB_PID_FILE:-$SCRIPT_DIR/.runtime/web.pid}"
LOG_FILE="${CX_WEB_LOG_FILE:-$SCRIPT_DIR/chuanxu_web.log}"

export CX_DATABASE_DIALECT="$DB_DIALECT"
export CX_REQUIREMENTS_FILE="$("$PYTHON" -m lib.database_selection --requirements)"
export CX_RUNTIME_PROFILE="$PROFILE"
export AI_AGENT_RELEASE_DATE="2027-01-01"

read_config() {
  "$PYTHON" - "$1" "$2" <<'PY'
import sys
try:
    from lib.config import get_config
    cfg = get_config()
    section, key = sys.argv[1:3]
    value = getattr(getattr(cfg, section), key, "")
    print(value if value is not None else "")
except Exception:
    print("")
PY
}

if [[ -z "${MEMORY_SERVER_HOST:-}" ]]; then
  HOST="$(read_config server host || true)"
  HOST="${HOST:-0.0.0.0}"
fi
if [[ -z "${MEMORY_SERVER_PORT:-}" ]]; then
  PORT="$(read_config server port || true)"
  PORT="${PORT:-8000}"
fi
export MEMORY_SERVER_HOST="$HOST"
export MEMORY_SERVER_PORT="$PORT"
export CX_SITE_TLS_DIR="${CX_SITE_TLS_DIR:-$(dirname "${CX_CONFIG_PATH:-$SCRIPT_DIR/config.json}")/.runtime/site-tls}"
site_tls() {
  "$PYTHON" -c 'from lib.site_tls import main; main()' "$@"
}
TLS_ARGS=()
if [[ "${1:-}" == tls ]]; then
  shift
  site_tls "$@"
  exit
fi
if [[ "${1:-}" =~ ^(start|restart|serve)$ ]] || {
  [[ "${1:-status}" =~ ^(status|config)$ ]] && [[ -e "$CX_SITE_TLS_DIR/active.json" ]]
}; then
  unset CX_TLS_CERT CX_TLS_NAME
  settings="$(site_tls launch)" || exit 1
  mapfile -t tls <<<"$settings"
  case "${tls[0]}" in
    auto|managed)
      TLS_ARGS=(--ssl-certfile "${tls[1]}" --ssl-keyfile "${tls[2]}")
      export CX_WEB_SECURE_COOKIE=1 CX_TLS_NAME="${tls[3]}" CX_TLS_CERT="${tls[1]}"
      PORT="${tls[4]}"
      export MEMORY_SERVER_PORT="$PORT"
      ;;
    proxy)
      HOST=127.0.0.1
      export MEMORY_SERVER_HOST="$HOST" CX_WEB_SECURE_COOKIE=1
      ;;
    *) exit 1 ;;
  esac
fi

is_running() {
  [[ -f "$PID_FILE" ]] || return 1
  local pid
  pid="$(<"$PID_FILE")"
  [[ -n "$pid" ]] && kill -0 "$pid" 2>/dev/null
}

health_ready() {
  "$PYTHON" - "$HOST" "$PORT" <<'PY' >/dev/null 2>&1
import http.client, os, ssl, sys
host, port = sys.argv[1:]
client = http.client.HTTPConnection("127.0.0.1" if host in ("0.0.0.0","::") else host, int(port), timeout=1)
client.connect()
if os.environ.get("CX_TLS_CERT"):
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    ctx.load_verify_locations(os.environ["CX_TLS_CERT"])
    ctx.verify_flags |= ssl.VERIFY_X509_PARTIAL_CHAIN
    client.sock = ctx.wrap_socket(client.sock, server_hostname=os.environ["CX_TLS_NAME"])
client.request("GET", "/api/health")
response = client.getresponse()
if response.status != 200:
    sys.exit(1)
response.read()
PY
}

stop_server() {
  if ! is_running; then
    rm -f "$PID_FILE"
    echo "Chuanxu is stopped."
    return 0
  fi
  local pid
  pid="$(<"$PID_FILE")"
  kill "$pid" 2>/dev/null || true
  for _ in {1..20}; do
    if ! kill -0 "$pid" 2>/dev/null; then
      rm -f "$PID_FILE"
      echo "Chuanxu stopped."
      return 0
    fi
    sleep 0.25
  done
  kill -KILL "$pid" 2>/dev/null || true
  rm -f "$PID_FILE"
  echo "Chuanxu stopped after forced termination."
}

check_dependencies() {
  if [[ -f "$SCRIPT_DIR/scripts/verify_deps.py" ]] && ! "$PYTHON" "$SCRIPT_DIR/scripts/verify_deps.py"; then
    echo "Offline dependency verification failed; resolve the reported vendor/ and platform errors before starting." >&2
    exit 1
  fi
  if ! "$PYTHON" -c 'import fastapi, uvicorn' >/dev/null 2>&1; then
    echo "FastAPI and Uvicorn are not installed for the selected Python. Run scripts/install_offline.sh with the same Python 3.14+ interpreter, then retry." >&2
    exit 1
  fi
}

start_server() {
  mkdir -p "$(dirname "$PID_FILE")"
  if is_running; then
    echo "Chuanxu is already running (PID $(<"$PID_FILE"))."
    return 0
  fi
  rm -f "$PID_FILE"
  if health_ready; then
    echo "Port $PORT is already serving an untracked process; stop it before starting Chuanxu." >&2
    return 1
  fi
  if [[ -x "$SCRIPT_DIR/scripts/config_wizard.sh" && ! -f "$SCRIPT_DIR/config.json" && -z "${CX_CONFIG_PATH:-}" ]]; then
    "$SCRIPT_DIR/scripts/config_wizard.sh"
  fi
  check_dependencies
  echo "Starting Chuanxu v5.1.6 ($DB_DIALECT, $PROFILE) on $HOST:$PORT"
  setsid nohup "$PYTHON" -m uvicorn web_app:app --host "$HOST" --port "$PORT" \
    "${TLS_ARGS[@]}" --no-proxy-headers --no-access-log >>"$LOG_FILE" 2>&1 &
  echo "$!" >"$PID_FILE"
  for _ in {1..40}; do
    if is_running; then
      if health_ready; then
        # A different process may own the port while this child is still
        # failing startup. Require the launched PID to survive beyond the
        # health response before reporting success.
        sleep 0.5
        if is_running; then
          echo "Chuanxu started (PID $(<"$PID_FILE"))."
          return 0
        fi
      fi
    fi
    sleep 0.5
  done
  echo "Chuanxu failed to start; see $LOG_FILE." >&2
  stop_server || true
  exit 1
}

case "${1:-status}" in
  serve)
    check_dependencies
    exec "$PYTHON" -m uvicorn web_app:app --host "$HOST" --port "$PORT" \
      "${TLS_ARGS[@]}" --no-proxy-headers --no-access-log
    ;;
  start) start_server ;;
  stop) stop_server ;;
  restart) stop_server; start_server ;;
  status)
    if is_running; then
      echo "Chuanxu is running (PID $(<"$PID_FILE"), $DB_DIALECT, $PROFILE, $HOST:$PORT)."
    else
      echo "Chuanxu is stopped ($DB_DIALECT, $HOST:$PORT)."
      exit 1
    fi
    ;;
  config)
    echo "database=$DB_DIALECT"
    echo "profile=$PROFILE"
    echo "host=$HOST"
    echo "port=$PORT"
    echo "python=$PYTHON"
    echo "pid=$PID_FILE"
    echo "log=$LOG_FILE"
    ;;
  log) tail -50 "$LOG_FILE" 2>/dev/null || true ;;
  *) echo "Usage: $0 {start|serve|stop|restart|status|config|log|tls}" >&2; exit 2 ;;
esac
