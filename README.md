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

All versions share the same kernel (`include/common.hpp`), so output is identical and performance is directly comparable. See [docs/TEAM_WORK_DISTRIBUTION.md](docs/TEAM_WORK_DISTRIBUTION.md) for the team split.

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
OMP_NUM_THREADS=4 bin/gcc_auto images/fhd.pgm out.pgm
mpirun -np 4 bin/mpi_sharpen images/fhd.pgm out.pgm
```
Each program prints one CSV line: `method,width,height,threads,time_ms` (compute time only; for MPI it includes scatter and gather).

Benchmark options: `REPS=10 THREADS="1 2 4" IMAGES="hd 4k" bash scripts/benchmark.sh`

## GCC auto-parallelization
Built with `-O3 -ftree-parallelize-loops=N` (default N=4, change with `make gcc_auto GCC_AUTO_N=8`). The compiler report is saved to `results/gcc_autopar_report.txt` and shows which loops GCC did or did not parallelize.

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
