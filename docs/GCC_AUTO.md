# Member 5 · GCC automatic parallelization

## Combined comparison

Use this run to compare the three GCC builds against OpenMP and Pthreads.
All methods used the same generated PGM images and sequential baseline per
resolution. Earlier runs below have different baselines. Each entry is the
median kernel time in milliseconds after two warm-ups and ten measured launches.
Parallel columns show four requested threads. Windows thread affinity was unavailable.

| Image | Sequential | GCC original | GCC inner | GCC rows | OpenMP | Pthreads |
|---|---:|---:|---:|---:|---:|---:|
| SD | 0.107 | 0.107 | 19.478 | 0.801 | 0.755 | 0.889 |
| HD | 0.292 | 0.305 | 32.032 | 0.850 | 0.843 | 1.042 |
| Full HD | 0.690 | 0.671 | 39.782 | 1.065 | 0.996 | 1.213 |
| 4K | 2.833 | 2.705 | 79.227 | 1.834 | 2.082 | 2.088 |
| 8K | 11.502 | 11.216 | 175.249 | 4.963 | 4.536 | 5.461 |

At four threads, GCC rows reached 1.54× sequential speed on 4K and 2.32× on
8K. OpenMP had the lowest 8K median at this count. The row build was slower
than sequential at Full HD and below. The [summary](../results/gcc_auto/combined/summary.csv)
includes ranges, speedup and efficiency for 1, 2, 4 and 8 requested threads.
All [240 comparisons](../results/gcc_auto/combined/checks.csv) passed, including
10 baseline checks and 16-thread correctness tests for GCC.

[1,050 raw timings](../results/gcc_auto/combined/runs.csv) ·
[Speedup chart](../results/gcc_auto/combined/speedup.svg)

### Separate 8K diagnostics

- The [Windows process sample](../results/gcc_auto/combined/runtime.csv) peaked
  at 4 threads for the original build and 11 for both parallel variants at
  eight requested threads. GCC rows used 46.88 ms of CPU over 81.47 ms of
  process wall time. This includes file operations and runtime threads. The
  sample shows extra threads but cannot establish how many worked concurrently.
- The [paired vectorization check](../results/gcc_auto/combined/simd_8k.csv)
  built sequential and all three GCC variants twice. With four requested threads,
  GCC rows took 5.43 ms with default optimization and 11.32 ms with
  `-fno-tree-vectorize`. All eight outputs matched sequential. These diagnostics
  ran separately from the timing table.

Follow the [combined run instructions](../README.md#gcc-auto-parallelization).
The diagnostic scripts now save under `results/gcc_auto/combined/`. The
original runtime and SIMD CSVs linked below are historical samples.

## Outer-loop follow-up (V2c)

**GCC 16.2 automatically parallelized rows and vectorized columns** in
[`gcc_rows`](../src/gcc_auto.cpp#L22). The two nested loops access contiguous
grayscale storage with `src[y][x]` and `dst[y][x]`. The runtime-width row type
uses a GNU C++ extension. Separate restricted buffers and a pre-copied border
leave just one output write per interior pixel. The arithmetic is identical to
the shared kernel. Keeping the two indices visible helped GCC analyze independent
row writes. This is compiler-dependent. No threading directive selects the loop.

The [four-thread compiler report](../results/gcc_auto/rows-4.txt) identifies
line 31 as the parallel outer loop and line 32 as a SIMD loop. The 2, 8 and
16 thread reports agree. The 1 thread build retains SIMD. In contrast to
V2b, the parallel region spans the row loop, avoiding repeated distribution
of columns at every row.

Reproduce from the repository root in MSYS2 UCRT64 Bash:

```bash
make -j4 sequential tools gcc_auto
python3 scripts/benchmark_gcc.py --cores 8 --rows
python3 scripts/plot_gcc.py --rows
```

All [50 V2c comparisons](../results/gcc_auto/rows/checks.csv) matched sequential
exactly. The follow-up measured all three GCC versions and a fresh sequential
baseline together. Each time below is the median of ten runs in milliseconds
after two warm-ups. Compare within this run, since the earlier baseline differed.

| Image | Sequential | Inner loop, 4 | Rows, 2 | Rows, 4 | Rows, 8 | Row speedup, 4 threads |
|---|---:|---:|---:|---:|---:|---:|
| Full HD | 0.688 | 39.263 | 1.024 | 0.995 | 1.154 | 0.69× |
| 4K | 2.825 | 86.290 | 2.146 | 1.856 | 2.131 | 1.52× |
| 8K | 11.030 | 151.013 | 6.693 | 4.571 | 5.299 | 2.41× |

Four threads performed best on 4K and 8K. At Full HD the overhead still
outweighed the savings. The best count can vary by machine and workload.
[Full summary](../results/gcc_auto/rows/summary.csv) ·
[650 timed samples](../results/gcc_auto/rows/runs.csv) ·
[Speedup chart](../results/gcc_auto/rows/speedup.svg)

## Original experiment (V2 and V2b)

GCC 16.2 vectorized the shared kernel. With a separate input/output
aliasing contract and simpler border handling, GCC also distributed columns among
threads. Repeating that work distribution for every row made 8K sharpening slower.

## 1. Start with the same algorithm

[The program](../src/gcc_auto.cpp) reads a P5 grayscale image, copies it into a
separate output buffer, times sharpening and writes the result. Each output pixel
uses five times the center minus the four direct neighbors, clamped to 0–255.
Overlapping input reads are safe because no worker changes the input. Each output
pixel has a single writer. Both builds use the team's pixel calculation in
[common.hpp](../include/common.hpp). Neither contains manual threading directives.

- **gcc_auto (V2)** calls the exact same `sharpen_rows` as sequential.
- **gcc_hinted (V2b)** uses `__restrict__` because the vectors have separate
  storage. It keeps the row loop in a separate function, skips the already copied
  first and last rows and calls `sharpen_row` for interior rows. This tests the
  changes together. It cannot isolate the effect of `__restrict__` alone.

## 2. Build and reproduce

From the project root in MSYS2 UCRT64 Bash, with GCC, Make and Python 3 available:

```bash
make -j4 sequential tools gcc_auto openmp pthreads
python3 scripts/benchmark_gcc.py --cores 8 --compare openmp pthreads
python3 scripts/plot_gcc.py
python3 scripts/check_gcc_simd.py
```

For the separate Windows runtime check in PowerShell, run the following from the project root.

```powershell
$env:Path = "C:\msys64\ucrt64\bin;$env:Path"
./scripts/check_gcc_runtime.ps1
```

Rerunning replaces the corresponding Member 5 results. The Makefile sets
`-O3 -march=native` for everyone and adds `-ftree-parallelize-loops=N` for
each GCC build. The CSV count is the compile-time request. At N=1 the parallel
pass is disabled, so there may be no detailed dump.

## 3. Read the compiler evidence

1. In [auto-4-details.txt](../results/gcc_auto/auto-4-details.txt), search for
   `FAILED:`. GCC cannot analyze the border memcpy for the row loop and reports
   dependencies for the column loop. The [optimization report](../results/gcc_auto/auto-4.txt)
   shows runtime alias checks and 32-byte vectorization at common.hpp line 62.
   SIMD lets one core process several pixels per instruction.
2. [hinted-4.txt](../results/gcc_auto/hinted-4.txt) says
   `parallelizing inner loop 2` at common.hpp line 62. The row loop still fails
   dependency analysis. The [detailed dump](../results/gcc_auto/hinted-4-details.txt)
   shows the parallel region GCC inserted inside the row loop.
3. The [eight-thread dump](../results/gcc_auto/hinted-8-details.txt) tests
   `width - 3 > 798` for widths above two. SD (640) takes the serial path.
   HD (1280) and wider images take the parallel path. This threshold is specific
   to this compiler build.

## 4. Check correctness and measure performance

Windows, MSYS2 UCRT64 GCC 16.2.0, Intel Core i9-10885H, 8 physical cores and
16 logical processors. [All checks](../results/gcc_auto/checks.csv) include five
edge cases and five benchmark resolutions. Both GCC variants matched sequential
pixel for pixel at 1, 2, 4, 8 and 16 requested threads (100 comparisons).
The timed sweep stops at eight physical cores. Each configuration uses two
discarded launches and ten measured launches, timing only the kernel including
thread overhead. Each launch starts a fresh process. The input is the repository's
deterministic synthetic grayscale PGM, different from the proposal's RGB PNG.
Windows libgomp reported affinity unsupported, so these results are unpinned.
The repository's std::thread and MPI source files were empty during testing.

Median kernel time in milliseconds with eight requested threads for parallel builds

| Image | Sequential | GCC original | GCC hinted | OpenMP | Pthreads |
|---|---:|---:|---:|---:|---:|
| 4K | 5.546 | 5.036 | 242.922 | 4.270 | 3.910 |
| 8K | 21.018 | 26.525 | 522.580 | 7.728 | 7.827 |
| FHD | 1.361 | 1.274 | 129.473 | 2.570 | 2.147 |
| HD | 0.674 | 0.687 | 93.060 | 2.077 | 2.207 |
| SD | 0.194 | 0.197 | 0.197 | 1.858 | 2.059 |

[Raw measurements](../results/gcc_auto/runs.csv) · [Medians, ranges, speedup and efficiency](../results/gcc_auto/summary.csv)

![Speedup by image size and requested threads](../results/gcc_auto/speedup.svg)

Speedup is sequential median divided by method median. Efficiency is 100 times
speedup divided by requested threads. For a serial fallback this describes
performance relative to the requested resources, not measured CPU utilization.

## 5. Interpret the result

At 8K the hinted build can enter a parallel region for each of 4,318 interior
rows. Repeated scheduling and synchronization are a likely explanation for
the 522.58 ms median. The experiment did not separately time those costs.
OpenMP distributes rows in one region and took 7.73 ms with eight threads.
Small changes around 1× for the original GCC version do not prove parallelism.

The [Windows process sample](../results/gcc_auto/runtime.csv) found four total
threads at peak for the original build and eleven for the hinted build, consistent
with seven additional workers. CPU time divided by wall time rose from 0.96 to
1.20. This diagnostic includes file I/O and runtime threads. It does not measure
the exact number of simultaneously busy workers.

In an [8K control](../results/gcc_auto/no_vectorize_8k.csv) with
`-fno-tree-vectorize`, sequential took 78.90 ms and the original four-thread
request took 72.09 ms, compared with 21.02 and 21.79 ms in the main run.
The hinted four-thread control took 370.75 ms. These separate runs support a
substantial SIMD benefit for the single-core kernel. Absolute timings vary
with system load. Repeat on the team's common machine for the final comparison.
