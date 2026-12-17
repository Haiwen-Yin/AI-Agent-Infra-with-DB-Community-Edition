# Sourced by platform entry points before Python discovery.
cx_activate_platform_runtime() {
    local package="$1" root="$1/platform-runtime" libdir database
    shift
    read -r libdir < "$root/libdir" || return 1
    [[ "$libdir" == lib || "$libdir" == lib64 ]] || return 1
    export PYTHON_BIN="$root/bin/python"
    export PYTHONHOME="$root" PYTHONNOUSERSITE=1 PYTHONDONTWRITEBYTECODE=1 PYTHONSAFEPATH=1
    export PYTHONPYCACHEPREFIX="${CX_PYTHONPYCACHEPREFIX:-$package/.runtime/python-cache}"
    export LD_LIBRARY_PATH="$root/$libdir"
    export PYTHONPATH="$package/scripts:$root/common"
    # A single-backend package keeps cryptography alongside its sole driver.
    # Encrypted configuration must be readable during database selection.
    local profiles=("$root"/profiles/*)
    if [[ ${#profiles[@]} -eq 1 && -d "${profiles[0]}" ]]; then
        export PYTHONPATH="$PYTHONPATH:${profiles[0]}"
    fi
    database="$("$PYTHON_BIN" -S -m lib.database_selection "$@")" || return 1
    case "$database" in
        pg|oracle|yashandb) ;;
        *) return 1 ;;
    esac
    local profile="$root/profiles/$database"
    [[ -d "$profile" ]] || return 1
    export CX_DATABASE_DIALECT="$database"
    export PYTHONPATH="$package/scripts:$root/common:$profile"
    if [[ "$database" == yashandb ]]; then
        export CX_YASHAN_LIB_DIR="$profile/lib"
        export LD_LIBRARY_PATH="$LD_LIBRARY_PATH:$CX_YASHAN_LIB_DIR"
    fi
}
