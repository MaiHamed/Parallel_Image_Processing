#!/usr/bin/env bash
# Verifies every implementation produces output identical to the sequential baseline.
set -u
cd "$(dirname "$0")/.."
mkdir -p tmp
bin/gen_image 800 600 tmp/test.pgm
bin/sequential tmp/test.pgm tmp/ref.pgm >/dev/null
fail=0
check() { # name, command...
  name=$1; shift
  "$@" >/dev/null 2>&1
  out=$(bin/compare tmp/ref.pgm tmp/out.pgm)
  printf "%-12s %s\n" "$name" "$out"
  [[ "$out" == OK* ]] || fail=1
}
for T in 1 2 3 4 7; do
  check "openmp/$T"     bin/openmp     tmp/test.pgm tmp/out.pgm $T
  check "pthreads/$T"   bin/pthreads   tmp/test.pgm tmp/out.pgm $T
  check "std_thread/$T" bin/std_thread tmp/test.pgm tmp/out.pgm $T
  OMP_NUM_THREADS=$T check "gcc_auto/$T" bin/gcc_auto tmp/test.pgm tmp/out.pgm
done
if [ -x bin/mpi_sharpen ]; then
  for P in 1 2 3 4; do
    check "mpi/$P" mpirun --oversubscribe -np $P bin/mpi_sharpen tmp/test.pgm tmp/out.pgm
  done
fi
rm -rf tmp
exit $fail
