#!/bin/sh
# Pick a Python 3 interpreter that actually starts, then run a plugin script.
#
# Windows ships `python3` and `python` as App Execution Alias stubs in
# WindowsApps. `command -v` finds them, but they only print "Python was not
# found" and exit 9009 (49 after the shell truncates it). The python.org
# installer adds no `python3`, so a plain `command -v python3` lookup picks
# the stub. Each candidate is started once before it is used.
#
# Run:    sh nmem-python.sh [--notify-missing] SCRIPT [ARGS...]
# Source: . nmem-python.sh; nmem_find_python && "$NMEM_PY" $NMEM_PY_FLAG ...

nmem_find_python() {
  NMEM_PY=
  NMEM_PY_FLAG=
  for nmem_name in python py python3; do
    nmem_path="$(command -v "$nmem_name" 2>/dev/null)" || continue
    [ -n "$nmem_path" ] || continue
    nmem_flag=
    [ "$nmem_name" = py ] && nmem_flag=-3
    # The hooks use assignment expressions (3.8+). Skill outcome reporting
    # also evaluates tuple[str, str] at import time (3.9+).
    nmem_tier=$("$nmem_path" $nmem_flag -c '
import sys
if sys.version_info >= (3, 9):
    sys.stdout.write("full")
elif sys.version_info >= (3, 8):
    sys.stdout.write("basic")
' </dev/null 2>/dev/null) || continue
    case "$nmem_tier" in
      full) ;;
      basic) [ -z "$NMEM_PY" ] || continue ;;
      *) continue ;;
    esac
    NMEM_PY="$nmem_path"
    NMEM_PY_FLAG="$nmem_flag"
    if [ "$nmem_tier" = full ]; then
      return 0
    fi
  done
  [ -n "$NMEM_PY" ]
}

nmem_python_main() {
  nmem_notify=
  if [ "${1:-}" = "--notify-missing" ]; then
    nmem_notify=1
    shift
  fi
  nmem_script="${1:-}"
  [ -n "$nmem_script" ] && [ -f "$nmem_script" ] || exit 0
  shift
  if nmem_find_python; then
    exec "$NMEM_PY" $NMEM_PY_FLAG "$nmem_script" "$@"
  fi
  if [ -n "$nmem_notify" ]; then
    echo "[Nowledge Mem] No working Python 3.8+ was found (tried python, py -3, python3), so this session was not saved to Mem." >&2
    exit 1
  fi
  exit 0
}

case "${0##*[\\/]}" in
  nmem-python.sh) nmem_python_main "$@" ;;
esac
