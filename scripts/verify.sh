#!/usr/bin/env bash
# Verifies every implementation produces output identical to the sequential baseline.
# Tests: (1) tiny / odd-shaped images (fewer rows than threads, etc.), (2) every benchmark resolution.
# Set FULL_RES=0 to skip 4K/8K for a quick run.
set -u
cd "$(dirname "$0")/.."
mkdir -p tmp

THREADS=${THREADS:-"1 2 3 4 7 16"}
MPI_PROCS=${MPI_PROCS:-"1 2 3 4"}
FULL_RES=${FULL_RES:-1}
fail=0

check() { # name, command...
  local name=$1; shift
  local out
  rm -f tmp/out.pgm
  if "$@" >/dev/null 2>&1; then
    out=$(bin/compare tmp/ref.pgm tmp/out.pgm 2>&1)
  else
    out="FAIL (program exited with an error)"
  fi
  printf "  %-16s %s\n" "$name" "$out"
  [[ "$out" == OK* ]] || fail=1
}

verify_image() { # label, input.pgm
  local label=$1 in=$2 T P b
  if ! bin/sequential "$in" tmp/ref.pgm >/dev/null 2>&1; then
    echo "== $label: sequential baseline failed, skipping"; fail=1; return
  fi
  echo "== $label"
  for T in $THREADS; do
    check "openmp/$T"     bin/openmp     "$in" tmp/out.pgm "$T"
    check "pthreads/$T"   bin/pthreads   "$in" tmp/out.pgm "$T"
    check "std_thread/$T" bin/std_thread "$in" tmp/out.pgm "$T"
  done
  for b in bin/gcc_auto_* bin/gcc_hinted_* bin/gcc_rows_*; do
    [ -x "$b" ] || continue
    b=${b%.exe}
    check "${b#bin/}" "$b" "$in" tmp/out.pgm
  done
  if [ -x bin/mpi_sharpen ]; then
    for P in $MPI_PROCS; do
      check "mpi/$P" mpirun --oversubscribe -np "$P" bin/mpi_sharpen "$in" tmp/out.pgm
    done
  fi
}

echo "##### Edge cases (small images, fewer rows than threads) #####"
for size in "3 3" "5 5" "17 4" "4 40" "33 9" "800 600"; do
  set -- $size
  bin/gen_image "$1" "$2" tmp/test.pgm >/dev/null 2>&1 || { echo "== ${1}x${2}: gen_image failed, skipping"; continue; }
  verify_image "${1}x${2}" tmp/test.pgm
done

echo
echo "##### Benchmark resolutions #####"
RES="sd:640:480 hd:1280:720 fhd:1920:1080"
[ "$FULL_RES" = "1" ] && RES="$RES 4k:3840:2160 8k:7680:4320"
for r in $RES; do
  IFS=':' read -r name w h <<< "$r"
  bin/gen_image "$w" "$h" tmp/test.pgm >/dev/null 2>&1 || { echo "== $name: gen_image failed"; fail=1; continue; }
  verify_image "$name (${w}x${h})" tmp/test.pgm
done

rm -rf tmp
echo
if [ "$fail" -eq 0 ]; then echo "ALL CHECKS PASSED"; else echo "SOME CHECKS FAILED"; fi
exit $fail
