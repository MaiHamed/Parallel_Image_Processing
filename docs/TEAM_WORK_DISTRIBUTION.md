# Team Work Distribution

**Project:** Image Sharpening, comparing five parallelization approaches.

Each member owns one implementation: code, correctness testing, performance experiments, and the results section of the report for that approach.

| Member | Approach | File | Responsibilities |
|---|---|---|---|
| Member 1 | OpenMP | `src/openmp.cpp` | Loop parallelization with directives; test different thread counts; measure time, speedup, efficiency |
| Member 2 | POSIX Threads | `src/pthreads.cpp` | Manual thread creation/joining, workload distribution; measure and analyze performance |
| Member 3 | C++ `std::thread` | `src/std_thread.cpp` | Thread management and image row partitioning; measure and analyze performance |
| Member 4 | MPI | `src/mpi_sharpen.cpp` | Divide image across processes, halo rows, scatter/gather; analyze communication overhead |
| Member 5 | GCC Auto-Parallelization | `src/gcc_auto.cpp` | Compiler flags and optimization reports; identify which loops GCC parallelizes; measure and analyze |

## Shared responsibilities (all members)
- Sequential baseline (`src/sequential.cpp`) and shared kernel (`include/common.hpp`)
- Correctness verification (`scripts/verify.sh`)
- Benchmark setup: same kernel, same images (SD, HD, Full HD, 4K, 8K), same machine, same thread counts
- Comparison of execution time, speedup, efficiency, scalability and memory overhead
- Final report and presentation

## Deliverables
1. Sequential baseline
2. Five parallel implementations
3. Correctness testing for all implementations
4. Performance comparison tables and graphs
5. Final report
