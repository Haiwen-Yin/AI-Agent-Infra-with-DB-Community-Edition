#!/usr/bin/env bash
# Chuanxu Bootstrap Deployment Agent wrapper.  The Python command owns all
# database actions; this shell wrapper never constructs SQL or prints secrets.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"
source "$SCRIPT_DIR/python_runtime.sh"
if [[ -e "$ROOT_DIR/platform-runtime" || -L "$ROOT_DIR/platform-runtime" ]]; then
  source "$ROOT_DIR/platform-runtime/activate.sh"
  cx_db_args=()
  cx_args=("$@")
  for ((i=0; i<${#cx_args[@]}; i++)); do
    case "${cx_args[i]}" in
      --database) cx_db_args+=(--database "${cx_args[i+1]:-}") ;;
      --database=*) cx_db_args+=(--database "${cx_args[i]#*=}") ;;
      --config) export CX_CONFIG_PATH="${cx_args[i+1]:-}" ;;
      --config=*) export CX_CONFIG_PATH="${cx_args[i]#*=}" ;;
    esac
  done
  if [[ ${#cx_db_args[@]} -eq 0 && ( " $* " == *" --help "* || " $* " == *" -h "* ) ]]; then
    runtime="$ROOT_DIR/platform-runtime"
    read -r libdir < "$runtime/libdir"
    [[ "$libdir" == lib || "$libdir" == lib64 ]] || exit 1
    export LD_LIBRARY_PATH="$runtime/$libdir"
    export PYTHONHOME="$runtime" PYTHONNOUSERSITE=1 PYTHONDONTWRITEBYTECODE=1 PYTHONSAFEPATH=1
    export PYTHONPATH="$SCRIPT_DIR:$runtime/common"
    exec "$runtime/bin/python" "$SCRIPT_DIR/bootstrap_deployment_agent.py" "$@"
  fi
  cx_activate_platform_runtime "$ROOT_DIR" "${cx_db_args[@]}"
  "$PYTHON_BIN" -ISB "$ROOT_DIR/platform-runtime/verify.py" "$CX_DATABASE_DIALECT" >&2
fi
VENV_PYTHON="${CX_VENV_DIR:-$ROOT_DIR/.venv}/bin/python"
if [[ -z "${PYTHON_BIN:-}" && -x "$VENV_PYTHON" ]]; then
  PYTHON_BIN="$VENV_PYTHON"
elif ! PYTHON_BIN="$(cx_resolve_python "${PYTHON_BIN:-}")"; then
  echo "Python 3.14+ is required; set PYTHON_BIN to an accessible interpreter." >&2
  exit 1
fi
cx_prepare_python_environment "$PYTHON_BIN"
exec "$PYTHON_BIN" "$SCRIPT_DIR/bootstrap_deployment_agent.py" "$@"
