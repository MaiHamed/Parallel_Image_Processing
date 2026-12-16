#!/usr/bin/env bash
# Runs every method on every image for several thread/process counts.
# Protocol (matches the proposal): WARMUP discarded runs + REPS measured runs per configuration.
# Output: results/results.csv  (method,image,width,height,threads,rep,time_ms)
# Run on an idle machine. Override any setting from the environment, e.g.:
#   REPS=5 THREADS="1 2 4" IMAGES="sd hd" bash scripts/benchmark.sh
set -u
cd "$(dirname "$0")/.."
mkdir -p results

REPS=${REPS:-10}
WARMUP=${WARMUP:-2}
IMAGES=${IMAGES:-"sd hd fhd 4k 8k"}
OUT=results/results.csv

# --- physical core count (thread counts must not exceed it) ---
PHYS=$(lscpu -p=core,socket 2>/dev/null | grep -v '^#' | sort -u | wc -l)
[ "${PHYS:-0}" -gt 0 ] 2>/dev/null || PHYS=$(sysctl -n hw.physicalcpu 2>/dev/null || nproc 2>/dev/null || echo 1)
if [ -z "${THREADS:-}" ]; then
  THREADS=""; p=1
  while [ "$p" -le "$PHYS" ] && [ "$p" -le 16 ]; do THREADS="$THREADS $p"; p=$((p*2)); done
fi
echo "Physical cores: $PHYS | thread counts: $THREADS | warm-up: $WARMUP | reps: $REPS"

# --- record the machine (the paper must report CPU and caches) ---
{ lscpu 2>/dev/null || sysctl -a 2>/dev/null | grep -E 'machdep.cpu|hw\.(ncpu|physicalcpu|memsize|l[123]cachesize)'; } > results/machine.txt
gcc --version 2>/dev/null | head -n1 >> results/machine.txt

# --- thread pinning (affects libgomp: openmp and gcc_auto) ---
export OMP_PROC_BIND=close
export OMP_PLACES=cores

echo "method,image,width,height,threads,rep,time_ms" > "$OUT"
TMP=$(mktemp -d)
trap 'rm -rf "$TMP"' EXIT

run() { # image method threads cmd...
  local img=$1 m=$2 t=$3; shift 3
  local w r line
  for w in $(seq 1 "$WARMUP"); do "$@" >/dev/null 2>&1; done   # warm-up, discarded
  for r in $(seq 1 "$REPS"); do
    line=$("$@" 2>/dev/null | tail -n1)
    IFS=',' read -r _ wd ht _ ms <<< "$line"
    if [ -z "${ms:-}" ]; then echo "  !! $m/$img/$t run $r produced no timing" >&2; continue; fi
    echo "$m,$img,$wd,$ht,$t,$r,$ms" >> "$OUT"
  done
}

for img in $IMAGES; do
  f=images/$img.pgm
  [ -f "$f" ] || { echo "missing $f (run: make images)"; continue; }
  echo ">> $img"
  run "$img" sequential 1 bin/sequential "$f" "$TMP/o.pgm"
  for t in $THREADS; do
    echo "   threads=$t"
    run "$img" openmp     "$t" bin/openmp     "$f" "$TMP/o.pgm" "$t"
    run "$img" pthreads   "$t" bin/pthreads   "$f" "$TMP/o.pgm" "$t"
    run "$img" std_thread "$t" bin/std_thread "$f" "$TMP/o.pgm" "$t"
    # gcc_auto: thread count is fixed at compile time -> one binary per count
    for method in gcc_auto gcc_hinted gcc_rows; do
      if [ -x "bin/${method}_$t" ]; then
        run "$img" "$method" "$t" "bin/${method}_$t" "$f" "$TMP/o.pgm"
      else
        echo "   (no bin/${method}_$t, skipping; add $t to GCC_AUTO_THREADS and rebuild)"
      fi
    done
    if [ -x bin/mpi_sharpen ]; then
      run "$img" mpi "$t" mpirun --oversubscribe -np "$t" bin/mpi_sharpen "$f" "$TMP/o.pgm"
    fi
  done
done
echo "Saved $OUT and results/machine.txt. Next: python3 scripts/analyze.py"
