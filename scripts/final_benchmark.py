import argparse
import csv
import os
import random
import statistics
import subprocess
import time
from pathlib import Path

BIN = Path("bin")
OUT = Path("results/final")
IMAGES = Path("images")
SIZES = {"sd": (640, 480), "hd": (1280, 720), "fhd": (1920, 1080),
         "4k": (3840, 2160), "8k": (7680, 4320)}
EDGE = {"1x1": (1, 1), "1x9": (1, 9), "19x2": (19, 2), "3x3": (3, 3), "17x4": (17, 4),
        "4x40": (4, 40), "33x9": (33, 9), "800x600": (800, 600)}
RUNTIME = ("openmp", "pthreads", "std_thread")
COMPILED = ("gcc_auto", "gcc_hinted", "gcc_rows")
ENV = dict(os.environ, OMP_PROC_BIND="close", OMP_PLACES="cores", OMP_DYNAMIC="false")


def command(method, p, src, dst, bindir=BIN):
    if method == "sequential":
        return [bindir / "sequential", src, dst]
    if method in RUNTIME:
        return [bindir / method, src, dst, str(p)]
    if method in COMPILED:
        return [bindir / f"{method}_{p}", src, dst]
    if method == "mpi":
        return ["mpirun", "--oversubscribe", "-np", str(p), bindir / "mpi_sharpen", src, dst]
    raise ValueError(method)


def launch(cmd):
    t0 = time.perf_counter()
    proc = subprocess.Popen([str(c) for c in cmd], stdout=subprocess.PIPE,
                            stderr=subprocess.DEVNULL, env=ENV, text=True)
    _, status, usage = os.wait4(proc.pid, 0)
    wall = (time.perf_counter() - t0) * 1e3
    out = proc.stdout.read().strip().splitlines()
    proc.stdout.close()
    proc.returncode = os.waitstatus_to_exitcode(status)
    if proc.returncode != 0 or not out:
        raise RuntimeError(f"{cmd} failed with {proc.returncode}")
    fields = out[-1].split(",")
    cpu = (usage.ru_utime + usage.ru_stime) * 1e3
    return float(fields[4]), wall, cpu, fields


def compare(ref, test):
    r = subprocess.run([BIN / "compare", ref, test], capture_output=True, text=True)
    return r.stdout.strip() or r.stderr.strip()


def gen(w, h, path):
    if not path.exists():
        subprocess.run([BIN / "gen_image", str(w), str(h), path], check=True)


def correctness(tmp):
    rows = []
    cases = {**EDGE, **SIZES}
    for label, (w, h) in cases.items():
        src = IMAGES / f"{label}.pgm" if label in SIZES else tmp / f"{label}.pgm"
        gen(w, h, src)
        ref, out = tmp / "ref.pgm", tmp / "out.pgm"
        launch(command("sequential", 1, src, ref))
        configs = [(m, p) for m in RUNTIME for p in (1, 2, 3, 4, 7, 8, 16)]
        configs += [(m, p) for m in COMPILED for p in (1, 2, 4, 8, 16)]
        configs += [("mpi", p) for p in (1, 2, 3, 4, 8)]
        for m, p in configs:
            out.unlink(missing_ok=True)
            try:
                launch(command(m, p, src, out))
                result = compare(ref, out)
            except RuntimeError as e:
                result = f"FAIL: {e}"
            rows.append([label, w, h, m, p, result])
        bad = [r for r in rows if r[0] == label and not r[-1].startswith("OK")]
        print(f"  {label:8s} {len(configs)} comparisons, {len(bad)} failures", flush=True)
    with (OUT / "checks.csv").open("w", newline="") as f:
        csv.writer(f).writerows([["image", "width", "height", "method", "threads", "result"], *rows])
    failures = sum(not r[-1].startswith("OK") for r in rows)
    print(f"correctness: {len(rows)} comparisons, {failures} failures")
    return failures


def timing(counts, methods, images, warmup, reps, tmp, runs_file, bindir=BIN, tag=""):
    rng = random.Random(444)
    writer = csv.writer(runs_file)
    for label in images:
        w, h = SIZES[label]
        src, dst = IMAGES / f"{label}.pgm", tmp / "o.pgm"
        gen(w, h, src)
        configs = [("sequential", 1)] + [(m, p) for p in counts for m in methods]
        for m, p in configs:
            for _ in range(warmup):
                launch(command(m, p, src, dst, bindir))
        for rep in range(1, reps + 1):
            order = configs[:]
            rng.shuffle(order)
            for m, p in order:
                k, wall, cpu, fields = launch(command(m, p, src, dst, bindir))
                assert fields[0] == m and int(fields[1]) == w and int(fields[2]) == h
                writer.writerow([tag, label, w, h, m, p, rep, k, round(wall, 3), round(cpu, 3)])
        runs_file.flush()
        print(f"  timed {tag or 'main'} {label}", flush=True)


def summarize():
    rows = list(csv.DictReader((OUT / "runs.csv").open()))
    groups = {}
    for r in rows:
        groups.setdefault((r["variant"], r["image"], r["method"], int(r["threads"])), []).append(r)
    out = []
    for (variant, image, method, p), rs in groups.items():
        k = sorted(float(r["kernel_ms"]) for r in rs)
        q = statistics.quantiles(k, n=4)
        base = groups[(variant, image, "sequential", 1)]
        t_s = statistics.median(float(r["kernel_ms"]) for r in base)
        t_p = statistics.median(k)
        w, h = int(rs[0]["width"]), int(rs[0]["height"])
        wall = statistics.median(float(r["wall_ms"]) for r in rs)
        cpu = statistics.median(float(r["cpu_ms"]) for r in rs)
        out.append([variant, image, w, h, method, p, round(t_p, 4), round(k[0], 4),
                    round(k[-1], 4), round(q[2] - q[0], 4), round(t_s / t_p, 4),
                    round(100 * t_s / t_p / p, 2), round(w * h / t_p / 1e3, 1),
                    round(wall, 2), round(cpu, 2)])
    order = {m: i for i, m in enumerate(("sequential",) + RUNTIME + COMPILED + ("mpi",))}
    out.sort(key=lambda r: (r[0], r[2] * r[3], order[r[4]], r[5]))
    with (OUT / "summary.csv").open("w", newline="") as f:
        csv.writer(f).writerows([["variant", "image", "width", "height", "method", "threads",
                                  "median_ms", "min_ms", "max_ms", "iqr_ms", "speedup",
                                  "efficiency_pct", "mpixel_per_s", "wall_ms", "cpu_ms"], *out])


def machine():
    keys = ["machdep.cpu.brand_string", "hw.physicalcpu", "hw.logicalcpu",
            "hw.perflevel0.physicalcpu", "hw.perflevel1.physicalcpu", "hw.perflevel0.l2cachesize",
            "hw.perflevel1.l2cachesize", "hw.l1dcachesize", "hw.memsize"]
    lines = [subprocess.run(["sysctl", k], capture_output=True, text=True).stdout.strip() for k in keys]
    lines += [subprocess.run(["g++-16", "--version"], capture_output=True, text=True).stdout.splitlines()[0],
              subprocess.run(["mpirun", "--version"], capture_output=True, text=True).stdout.splitlines()[0],
              subprocess.run(["sw_vers"], capture_output=True, text=True).stdout.replace("\n", " ")]
    (OUT / "machine.txt").write_text("\n".join(lines) + "\n")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--reps", type=int, default=10)
    ap.add_argument("--warmup", type=int, default=2)
    ap.add_argument("--skip-checks", action="store_true")
    ap.add_argument("--novec", help="directory of -fno-tree-vectorize builds to time at 4K/8K")
    args = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    IMAGES.mkdir(exist_ok=True)
    tmp = Path("tmp")
    tmp.mkdir(exist_ok=True)
    machine()
    if not args.skip_checks and correctness(tmp):
        raise SystemExit("correctness failures: see results/final/checks.csv")
    with (OUT / "runs.csv").open("w", newline="") as f:
        csv.writer(f).writerow(["variant", "image", "width", "height", "method", "threads", "rep",
                                "kernel_ms", "wall_ms", "cpu_ms"])
        timing((1, 2, 4, 8), RUNTIME + COMPILED + ("mpi",), list(SIZES), args.warmup,
               args.reps, tmp, f, tag="vec")
        if args.novec:
            timing((4, 8), ("openmp", "pthreads", "gcc_auto", "gcc_rows"), ["4k", "8k"],
                   args.warmup, args.reps, tmp, f, bindir=Path(args.novec), tag="novec")
    summarize()
    print("wrote", OUT)
