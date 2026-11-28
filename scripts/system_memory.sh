#!/usr/bin/env bash
# ---------------------------------------------------------------------
# Bash integration: read the REAL physical memory and free memory of this
# machine (Linux: /proc/meminfo, macOS: sysctl + vm_stat), scale it down
# to a simulated memory, then run all four strategies on a random workload
# sized for that machine.
#
#   1 simulated KB = 1 real MB   (so 8 GB RAM -> 8192 KB simulated)
# ---------------------------------------------------------------------
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PY="${PYTHON:-python3}"

os="$(uname -s)"
case "$os" in
    Linux)
        total_kb=$(awk '/^MemTotal:/ {print $2}' /proc/meminfo)
        avail_kb=$(awk '/^MemAvailable:/ {print $2}' /proc/meminfo)
        ;;
    Darwin)
        total_kb=$(( $(sysctl -n hw.memsize) / 1024 ))
        page=$(sysctl -n hw.pagesize)
        free_pages=$(vm_stat | awk '/Pages free/ {gsub("\\.","",$3); print $3}')
        inactive=$(vm_stat | awk '/Pages inactive/ {gsub("\\.","",$3); print $3}')
        avail_kb=$(( (free_pages + inactive) * page / 1024 ))
        ;;
    *)
        echo "Unsupported OS '$os'; using a default of 8 GB." >&2
        total_kb=$((8 * 1024 * 1024)); avail_kb=$((4 * 1024 * 1024)) ;;
esac

total_mb=$(( total_kb / 1024 ))
avail_mb=$(( avail_kb / 1024 ))
used_pct=$(( 100 - avail_mb * 100 / total_mb ))

echo "Host OS            : $os"
echo "Physical memory    : ${total_mb} MB"
echo "Available memory   : ${avail_mb} MB  (~${used_pct}% in use)"
echo "Simulated memory   : ${total_mb} KB  (1 real MB = 1 simulated KB)"

# Requests between 0.5% and 6% of memory; 300 allocations; fixed seed.
min=$(( total_mb / 200 )); [[ $min -lt 1 ]] && min=1
max=$(( total_mb * 6 / 100 ))
out="$ROOT/results/system_workload.txt"
mkdir -p "$ROOT/results"
"$PY" "$ROOT/main.py" generate -n 300 -m "$total_mb" --min "$min" --max "$max" \
      -p 0.45 --seed 99 -o "$out"
sed -i.bak "s/^NAME .*/NAME This machine (${total_mb} MB RAM)/" "$out" && rm -f "$out.bak"
echo
"$PY" "$ROOT/main.py" compare -f "$out"
