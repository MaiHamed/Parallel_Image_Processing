"""Paired 8K control with GCC tree vectorization on and off, four requested threads."""
import csv
import statistics
import subprocess
import tempfile
from pathlib import Path

from benchmark_gcc import RESULTS, run

results = RESULTS / "combined"
results.mkdir(parents=True, exist_ok=True)
variants = {
    "sequential": [],
    "gcc_auto": [],
    "gcc_hinted": ["-DGCC_HINTED"],
    "gcc_rows": ["-DGCC_ROWS"],
}


def measure(folder, method, vectorize, source, ref, output):
    src = "sequential" if method == "sequential" else "gcc_auto"
    flags = variants[method].copy()
    if src == "gcc_auto":
        flags += ["-DGCC_AUTO_THREADS=4", "-ftree-parallelize-loops=4"]
    if not vectorize:
        flags.append("-fno-tree-vectorize")
    binary = folder / (method + ".exe")
    subprocess.run(["g++", "-std=c++17", "-O3", "-march=native", "-Iinclude",
                    *flags, f"src/{src}.cpp", "-o", binary], check=True)
    cmd = [binary, source, output]
    output.unlink(missing_ok=True)
    for _ in range(2):
        subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL)
    times = [float(subprocess.check_output(cmd, text=True).split(",")[-1]) for _ in range(10)]
    return [method, "on" if vectorize else "off", statistics.median(times),
            min(times), max(times), run("compare", ref, output)]


with tempfile.TemporaryDirectory(dir="bin") as tmp:
    folder = Path(tmp)
    source, ref, output = (folder / f"{name}.pgm" for name in ("in", "ref", "out"))
    run("gen_image", 7680, 4320, source)
    run("sequential", source, ref)
    measurements = [measure(folder, method, enabled, source, ref, output)
                    for method in variants for enabled in (True, False)]
    with (results / "simd_8k.csv").open("w", newline="") as dest:
        writer = csv.writer(dest)
        writer.writerow(["method", "tree_vectorization", "median_ms", "min_ms", "max_ms", "comparison"])
        writer.writerows(measurements)
