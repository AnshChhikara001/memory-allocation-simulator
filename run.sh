#!/usr/bin/env bash
# =====================================================================
#  Memory Allocation Simulator - Bash launcher
#  ENCS303 Operating Systems Lab - Capstone (Section C)
#
#  Usage: ./run.sh [command] [args]
#    menu                 interactive Python menu (default)
#    classic              textbook fixed-partition example
#    run  <file> <strat>  one dataset, one strategy, full trace
#    compare <file>       all strategies on one dataset (+ charts)
#    analyze              every dataset in data/ + benchmark -> results/
#    benchmark            30 random workloads, mean +/- std per strategy
#    sysmem               simulate using THIS machine's real memory size
#    test                 run the unit-test suite
#    check                check Python version and optional packages
#    clean                delete generated results and logs
#    help                 show this help
# =====================================================================
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT"

PY="${PYTHON:-python3}"
LOG_DIR="$ROOT/logs"
mkdir -p "$LOG_DIR"
SHELL_LOG="$LOG_DIR/run_sh.log"

log() { printf '%s | %-6s | %s\n' "$(date '+%Y-%m-%d %H:%M:%S')" "$1" "$2" >> "$SHELL_LOG"; }
die() { echo "error: $*" >&2; log ERROR "$*"; exit 1; }

require_python() {
    command -v "$PY" >/dev/null 2>&1 || die "python3 not found. Install Python 3.8 or newer."
    "$PY" - <<'PYEOF' || die "Python 3.8 or newer is required."
import sys
sys.exit(0 if sys.version_info >= (3, 8) else 1)
PYEOF
}

require_file() {
    [[ -n "${1:-}" ]] || die "missing dataset file argument"
    [[ -f "$1" ]] || die "file not found: $1"
}

usage() { sed -n '6,17p' "$0" | sed 's/^#  \{0,1\}//'; }

cmd="${1:-menu}"
shift || true
require_python
log INFO "command=$cmd args=$*"

case "$cmd" in
    menu)     exec "$PY" main.py menu ;;
    classic)  "$PY" main.py classic ;;
    run)
        require_file "${1:-}"
        "$PY" main.py run -f "$1" -s "${2:-first}" "${@:3}" ;;
    compare)
        require_file "${1:-}"
        "$PY" main.py compare -f "$1" --charts "${@:2}" ;;
    analyze)  "$PY" main.py analyze && "$PY" main.py benchmark ;;
    benchmark) "$PY" main.py benchmark "$@" ;;
    sysmem)   bash "$ROOT/scripts/system_memory.sh" ;;
    test)
        echo "Running unit tests..."
        "$PY" -m unittest discover -s tests -v 2>&1 | tee "$ROOT/results/test_report.txt"
        status=${PIPESTATUS[0]}
        log INFO "tests exit=$status"
        exit "$status" ;;
    check)
        "$PY" --version
        "$PY" -c "import matplotlib; print('matplotlib', matplotlib.__version__, '(charts enabled)')" \
            2>/dev/null || echo "matplotlib not installed: charts disabled (pip install -r requirements.txt)" ;;
    clean)
        rm -rf "$ROOT/results/charts" "$ROOT/results/tables" "$ROOT/results/traces" "$LOG_DIR"/*.log*
        echo "results and logs removed" ;;
    help|-h|--help) usage ;;
    *) usage; die "unknown command '$cmd'" ;;
esac
