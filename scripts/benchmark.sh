#!/usr/bin/env bash
# Runs every method on every image for several thread/process counts, REPS times each.
# Output: results/results.csv  (method,image,width,height,threads,rep,time_ms)
set -u
cd "$(dirname "$0")/.."
REPS=${REPS:-5}
THREADS=${THREADS:-"1 2 4 8"}
IMAGES=${IMAGES:-"sd hd fhd 4k 8k"}
OUT=results/results.csv
echo "method,image,width,height,threads,rep,time_ms" > $OUT
TMP=$(mktemp -d)
run() { # image method threads cmd...
  img=$1; m=$2; t=$3; shift 3
  for r in $(seq 1 $REPS); do
    line=$("$@" 2>/dev/null | tail -n1)
    IFS=',' read -r _ w h _ ms <<< "$line"
    echo "$m,$img,$w,$h,$t,$r,$ms" >> $OUT
  done
}
for img in $IMAGES; do
  f=images/$img.pgm
  [ -f "$f" ] || { echo "missing $f (run: make images)"; continue; }
  echo ">> $img"
  run $img sequential 1 bin/sequential $f $TMP/o.pgm
  for t in $THREADS; do
    run $img openmp     $t bin/openmp     $f $TMP/o.pgm $t
    run $img pthreads   $t bin/pthreads   $f $TMP/o.pgm $t
    run $img std_thread $t bin/std_thread $f $TMP/o.pgm $t
    OMP_NUM_THREADS=$t run $img gcc_auto $t bin/gcc_auto $f $TMP/o.pgm
    if [ -x bin/mpi_sharpen ]; then
      run $img mpi $t mpirun --oversubscribe -np $t bin/mpi_sharpen $f $TMP/o.pgm
    fi
  done
done
rm -rf $TMP
echo "Saved $OUT. Next: python3 scripts/analyze.py"
