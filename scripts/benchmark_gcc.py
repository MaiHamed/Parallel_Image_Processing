"""Run from the repository root after building the Member 5 targets."""
import argparse
import csv
import os
from pathlib import Path
import statistics
import subprocess
import tempfile

RESULTS = Path("results/gcc_auto")
SIZES = {"sd": (640, 480), "hd": (1280, 720), "fhd": (1920, 1080),
         "4k": (3840, 2160), "8k": (7680, 4320)}
COUNTS = (1, 2, 4, 8, 16)


def run(program, *args):
    exe = Path("bin") / (program + (".exe" if os.name == "nt" else ""))
    return subprocess.check_output([exe, *map(str, args)], text=True).strip()


def benchmark(cores, methods, tmp, results):
    source, ref, out = (tmp / name for name in ("in.pgm", "ref.pgm", "out.pgm"))
    cases = {"single": (1, 1), "thin": (1, 9), "flat": (19, 2),
             "tiny": (3, 3), "odd": (33, 9), **SIZES}
    with (results / "checks.csv").open("w", newline="") as checks, \
         (results / "runs.csv").open("w", newline="") as runs, \
         (results / "summary.csv").open("w", newline="") as summary:
        check, raw, stats = map(csv.writer, (checks, runs, summary))
        check.writerow(["image", "method", "threads", "comparison"])
        header = ["image", "method", "threads"]
        raw.writerow(header + ["rep", "time_ms"])
        stats.writerow(header + ["median_ms", "min_ms", "max_ms", "speedup", "efficiency_pct"])
        for label, (w, h) in cases.items():
            print(label, flush=True)
            run("gen_image", w, h, source)
            run("sequential", source, ref)
            configs = [("sequential", 1)] + [(m, p) for p in COUNTS for m in methods
                                             if m.startswith("gcc_") or p <= cores]
            for method, p in configs:
                cmd = (method, source, out)
                if method.startswith("gcc_"):
                    cmd = (f"{method}_{p}", source, out)
                elif method != "sequential":
                    cmd += (p,)
                key = [label, method, p]
                out.unlink(missing_ok=True)
                run(*cmd)
                check.writerow(key + [run("compare", ref, out)])
                if label not in SIZES or p > cores:
                    continue
                for _ in range(2):
                    run(*cmd)
                times = []
                for rep in range(1, 11):
                    row = run(*cmd).split(",")
                    if row[:4] != [method, str(w), str(h), str(p)]:
                        raise ValueError(row)
                    times.append(float(row[4]))
                    raw.writerow(key + [rep, row[4]])
                median = statistics.median(times)
                if method == "sequential":
                    baseline = median
                speedup = baseline / median
                stats.writerow(key + [round(median, 5), min(times), max(times),
                                      round(speedup, 4), round(100 * speedup / p, 2)])
            summary.flush()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--rows", action="store_true", help="compare all GCC builds in rows/")
    mode.add_argument("--combined", action="store_true",
                      help="compare all GCC builds, OpenMP and Pthreads in combined/")
    parser.add_argument("--cores", required=True, type=int, help="physical core count")
    parser.add_argument("--compare", nargs="*", choices=["openmp", "pthreads"], default=[])
    args = parser.parse_args()
    if args.cores < 1:
        parser.error("cores must be positive")
    if args.combined and args.compare:
        parser.error("--combined already includes OpenMP and Pthreads")
    results = RESULTS
    if args.combined:
        results /= "combined"
        args.compare = ["openmp", "pthreads"]
    elif args.rows:
        results /= "rows"
    results.mkdir(parents=True, exist_ok=True)
    methods = ["gcc_auto", "gcc_hinted"]
    if args.rows or args.combined:
        methods.append("gcc_rows")
    os.environ["OMP_DYNAMIC"] = "FALSE"
    if os.name != "nt":  # MSYS2 libgomp does not support CPU affinity.
        os.environ.update(OMP_PROC_BIND="close", OMP_PLACES="cores")
    with tempfile.TemporaryDirectory(dir="bin") as directory:
        benchmark(args.cores, methods + args.compare, Path(directory), results)
