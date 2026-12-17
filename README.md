# Parallel Image Sharpening

Comparison of **five parallelization approaches** applied to the same image sharpening algorithm (3x3 sharpen kernel on grayscale images):

| # | Approach | Source |
|---|---|---|
| 0 | Sequential baseline | `src/sequential.cpp` |
| 1 | OpenMP | `src/openmp.cpp` |
| 2 | POSIX Threads (Pthreads) | `src/pthreads.cpp` |
| 3 | C++ `std::thread` | `src/std_thread.cpp` |
| 4 | MPI | `src/mpi_sharpen.cpp` |
| 5 | GCC auto-parallelization | `src/gcc_auto.cpp` |

All versions use the same sharpening formula and border policy. The original and
hinted GCC builds call helpers in [common.hpp](include/common.hpp). The
[`gcc_rows` variant](src/gcc_auto.cpp) writes the equivalent formula directly
with two-dimensional indexing so GCC can analyze row independence. It uses a
GNU C++ extension for runtime-width rows. The verification scripts compare
outputs pixel by pixel. See [team responsibilities](docs/TEAM_WORK_DISTRIBUTION.md).

## Kernel
```
 0 -1  0
-1  5 -1
 0 -1  0
```
Border pixels are copied unchanged. Images use the binary PGM (P5) grayscale format, so there are no external dependencies.

## Requirements
- g++ (C++17), make
- OpenMP (comes with GCC)
- OpenMPI or MPICH for the MPI version: `sudo apt install openmpi-bin libopenmpi-dev`
- Python 3 with `pandas` and `matplotlib` for analysis

## Build and run
```bash
make                 # build everything into bin/
make test            # verify all methods match the sequential output
make bench           # generate SD/HD/FHD/4K/8K images and run all benchmarks
python3 scripts/analyze.py   # speedup, efficiency tables and plots in results/
```

Run a single method:
```bash
bin/gen_image 1920 1080 images/fhd.pgm
bin/sequential images/fhd.pgm out.pgm
bin/openmp     images/fhd.pgm out.pgm 4
bin/pthreads   images/fhd.pgm out.pgm 4
bin/std_thread images/fhd.pgm out.pgm 4
bin/gcc_auto_4 images/fhd.pgm out.pgm
bin/gcc_hinted_4 images/fhd.pgm out.pgm
bin/gcc_rows_4 images/fhd.pgm out.pgm
mpirun -np 4 bin/mpi_sharpen images/fhd.pgm out.pgm
```
Each program prints one CSV line: `method,width,height,threads,time_ms` (compute time only; for MPI it includes scatter and gather).

Benchmark options: `REPS=10 THREADS="1 2 4" IMAGES="hd 4k" bash scripts/benchmark.sh`

## GCC auto-parallelization
For a single comparison of sequential, all three GCC variants, OpenMP and
Pthreads, run these commands in MSYS2 UCRT64 Bash from the project root.
Replace 8 with the physical core count on your machine.

```bash
make -j4 sequential tools gcc_auto openmp pthreads
python3 scripts/benchmark_gcc.py --cores 8 --combined
python3 scripts/plot_gcc.py --combined
python3 scripts/check_gcc_simd.py
```

The [combined results](results/gcc_auto/combined/) include a separate 8K
vectorization comparison. For process thread counts on Windows, run
[`scripts/check_gcc_runtime.ps1`](scripts/check_gcc_runtime.ps1) in PowerShell
with the UCRT64 toolchain on PATH. See the [experiment notes](docs/GCC_AUTO.md).

### Earlier comparisons
Run the GCC experiment independently in Bash (MSYS2 UCRT64 on Windows).

```bash
make -j4 sequential tools gcc_auto openmp pthreads
python3 scripts/benchmark_gcc.py --cores 8 --compare openmp pthreads
python3 scripts/plot_gcc.py
```

Use your physical core count for `--cores`. The script checks all five builds
(1, 2, 4, 8, 16) and times only counts within that limit. Omit `--compare openmp pthreads`
to run just GCC and the baseline. For a single thread count use
`make gcc_auto GCC_AUTO_THREADS=4`. Each binary reports the **requested** thread count.
See [GCC findings](docs/GCC_AUTO.md) and [compiler reports and timings](results/gcc_auto/).

To compare the original kernel, inner-loop and outer-loop GCC versions together,
run `python3 scripts/benchmark_gcc.py --cores 8 --rows` after the build above,
then `python3 scripts/plot_gcc.py --rows`. These results go in
`results/gcc_auto/rows/`. To build only the outer-loop variant use `make gcc_rows`.

## Phase II paper: final unified run
The [final paper](paper/main.pdf) ([LaTeX source](paper/main.tex)) uses one run of
all seven versions on one machine (Apple M3, GCC 16.2, Open MPI 5.0.11). The results are in
[results/final/](results/final/): 533 correctness checks in `checks.csv`, timings in
`runs.csv` and `summary.csv`, a phase profile, GCC reports in `gcc_reports/`, and
libgomp symbol checks.

```bash
make CXX=g++-16 sequential openmp pthreads std_thread tools gcc_auto
OMPI_CXX=g++-16 mpicxx -O3 -march=native -std=c++17 -Iinclude src/mpi_sharpen.cpp -o bin/mpi_sharpen
# optional SIMD control: same sources with -fno-tree-vectorize into bin/novec/
python3 scripts/final_benchmark.py --novec bin/novec
python3 scripts/plot_final.py           # figures -> paper/figures/
g++-16 -O3 -march=native -std=c++17 -Iinclude tools/profile_phases.cpp -o bin/profile_phases
bin/profile_phases images/8k.pgm 21     # read/copy/sharpen/write breakdown
cd paper && tectonic main.tex           # builds paper/main.pdf
```

On macOS, `make` writes GCC reports into `results/gcc_auto/`, which overwrites the
committed Windows reports. Restore them with `git checkout -- results/gcc_auto`.
If Homebrew GCC fails with `_bounds.h: No such file or directory`, the Command Line Tools
SDK is older than the one GCC was built against. Update the Command Line Tools, or add
`-idirafter <dir>` pointing to a stub `_bounds.h` that defines the `_LIBC_*` macros as empty.

## Metrics
- **Speedup** = T_sequential / T_parallel
- **Efficiency** = Speedup / number of threads (or processes)
- Scalability: speedup versus thread count and image size
- Memory overhead: discussed in the report (for example, MPI keeps separate local buffers per process)

## Team
| Member | Approach |
|---|---|
| 1 | OpenMP |
| 2 | Pthreads |
| 3 | C++ std::thread |
| 4 | MPI |
| 5 | GCC auto-parallelization |

## Notes
- The MPI version needs OpenMPI/MPICH installed. `make` skips it with a message if `mpicxx` is missing; `scripts/verify.sh` and `scripts/benchmark.sh` skip MPI automatically in that case.
- With `-ftree-parallelize-loops`, GCC may choose to parallelize the inner (x) loop rather than the outer (y) loop. Check the report to see what it actually did, and discuss this in the results.
- Use `--oversubscribe` (already in the scripts) when running MPI with more processes than physical cores.
