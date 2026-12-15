#!/usr/bin/env python3
"""Benchmark of the POSIX Threads version against the sequential baseline. Linux / WSL only,
standard library only. Nothing is written inside the repository.

  python3 scripts/benchmark_pthreads.py --out <results folder>
  python3 scripts/benchmark_pthreads.py --out <results folder> --sessions main

Sessions (each has its own sequential baseline and its own raw CSV):
  main       sequential, pthreads, openmp on the five synthetic images  -> primary results
  replicate  the same again with another random order                   -> reproducibility check
  scalar     sequential, pthreads built with -fno-tree-vectorize        -> threads without SIMD
  real       sequential, pthreads on one DIV2K photograph               -> real-image check

Protocol: every round runs each configuration once, in random order. Rounds 1-2 are warm-up,
rounds 3-12 are measured. Nothing is pinned. Every output is compared with the sequential
reference, outside the timed region. The time is the one printed by the program itself.
"""
import argparse
import datetime
import hashlib
import json
import os
import platform
import random
import re
import shutil
import subprocess
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SIZES = [("SD", 640, 480), ("HD", 1280, 720), ("FHD", 1920, 1080), ("4K", 3840, 2160),
         ("8K", 7680, 4320)]
THREADS = [1, 2, 4, 8, 16]
WARMUP, MEASURED = 2, 10
MAX_ATTEMPTS = 3
REAL_IMAGE = "datasets/DIV2K/PGM/0001.pgm"
SCALAR_OPT = "-O3 -march=native -fno-tree-vectorize"

SESSIONS = {   # name: (raw file, random seed, parallel methods, OPT override, images)
    "main": ("pthreads_raw_results.csv", 444, ["pthreads", "openmp"], None, "synthetic"),
    "replicate": ("replicate_raw_results.csv", 445, ["pthreads", "openmp"], None, "synthetic"),
    "scalar": ("scalar_raw_results.csv", 446, ["pthreads"], SCALAR_OPT, "synthetic"),
    "real": ("real_image_raw_results.csv", 447, ["pthreads"], None, "real"),
}
COLUMNS = ["session", "order", "utc", "phase", "repetition", "attempt", "method", "resolution",
           "width", "height", "pixels", "requested_threads", "actual_threads", "time_ms",
           "exit_status", "differing_pixels", "valid", "failure_reason", "clock_step_us",
           "load_1min", "input_sha256", "source_sha256"]


def read(path):
    with open(path, "rb") as f:
        return f.read()


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def source_hash(name):
    """Hash with LF line endings, so Windows and Linux checkouts give the same value."""
    return sha256(read(os.path.join(ROOT, name)).replace(b"\r\n", b"\n"))


def output_of(*command):
    try:
        r = subprocess.run(command, capture_output=True, text=True, timeout=30)
        return (r.stdout or r.stderr).strip()
    except OSError:
        return "not available"


def build(work, opt):
    """Builds in a temporary LF copy with the project's own Makefile."""
    folder = tempfile.mkdtemp(prefix="build_", dir=work)
    for name in ["Makefile", "include", "src", "tools"]:
        source, target = os.path.join(ROOT, name), os.path.join(folder, name)
        shutil.copytree(source, target) if os.path.isdir(source) else shutil.copy(source, target)
    for base, _, files in os.walk(folder):
        for name in files:
            path = os.path.join(base, name)
            data = read(path).replace(b"\r\n", b"\n")
            with open(path, "wb") as f:
                f.write(data)
    command = ["make", "dirs", "sequential", "pthreads", "openmp", "tools"]
    if opt:
        command.append("OPT=" + opt)
    r = subprocess.run(command, cwd=folder, capture_output=True, text=True)
    if r.returncode != 0 or "warning" in r.stderr:
        sys.exit("build failed or gave warnings:\n" + r.stdout + r.stderr)
    return os.path.join(folder, "bin"), r.stdout.splitlines()


def prepare_images(kind, bin_folder, shm):
    """Returns [(label, path, width, height)]."""
    if kind == "real":
        path = os.path.join(shm, "real.pgm")
        shutil.copy(os.path.join(ROOT, REAL_IMAGE), path)
        found = re.match(rb"P5\n(\d+) (\d+)\n255\n", read(path))
        if not found:   # e.g. header changed by Git line-ending conversion
            sys.exit(f"{REAL_IMAGE} is damaged")
        images = [("DIV2K-0001", path, int(found[1]), int(found[2]))]
    else:
        images = []
        for label, w, h in SIZES:
            path = os.path.join(shm, label + ".pgm")
            subprocess.run([os.path.join(bin_folder, "gen_image"), str(w), str(h), path], check=True)
            images.append((label, path, w, h))
    for label, path, w, h in images:
        if os.path.getsize(path) != len(b"P5\n%d %d\n255\n" % (w, h)) + w * h:
            sys.exit(f"{label}: wrong file size")
    return images


def run_once(command, out, method, w, h, threads, reference):
    """Runs one program. Returns (result fields, failure reason or '')."""
    env = {k: v for k, v in os.environ.items() if not k.startswith(("OMP_", "GOMP_"))}
    if os.path.exists(out):
        os.remove(out)
    # The shared Timer uses the system clock. Comparing it with the monotonic clock
    # around the run shows whether the system clock was stepped meanwhile.
    before = time.time_ns() - time.monotonic_ns()
    try:
        r = subprocess.run(command, capture_output=True, text=True, timeout=60, env=env)
    except subprocess.TimeoutExpired:
        return {"exit_status": "timeout"}, "timeout"
    step = (time.time_ns() - time.monotonic_ns() - before) / 1000
    result = {"exit_status": r.returncode, "clock_step_us": f"{step:.1f}"}
    if r.returncode != 0:
        return result, "nonzero exit: " + r.stderr.strip().replace(",", ";").replace("\n", " ")
    found = re.fullmatch(rf"{method},{w},{h},{threads},(\d+\.\d+)\n", r.stdout)
    if not found:
        return result, "malformed CSV line"
    result["time_ms"] = found[1]
    note = re.search(r"using (\d+) workers", r.stderr)
    result["actual_threads"] = int(note[1]) if note else threads
    actual = read(out)
    if len(actual) != len(reference):
        return result, "wrong output size"
    result["differing_pixels"] = (0 if actual == reference
                                  else sum(a != b for a, b in zip(actual, reference)))
    if result["differing_pixels"]:
        return result, "output differs from reference"
    if float(found[1]) <= 0:
        return result, "time is not positive"
    return result, ""


def run_session(name, out_folder, work, shm):
    raw_name, seed, methods, opt, kind = SESSIONS[name]
    bin_folder, commands = build(work, opt)
    images = prepare_images(kind, bin_folder, shm)
    out = os.path.join(shm, "out.pgm")
    references, inputs = {}, {}
    for label, path, w, h in images:
        subprocess.run([os.path.join(bin_folder, "sequential"), path, out], check=True,
                       capture_output=True)
        references[label], inputs[label] = read(out), sha256(read(path))
    hashes = {m: source_hash(f"src/{m}.cpp") for m in ["sequential"] + methods}

    configs = [(image, "sequential", 1) for image in images]
    configs += [(image, m, t) for image in images for m in methods for t in THREADS]
    shuffler = random.Random(seed)
    order = failed = 0
    started = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")
    with open(os.path.join(out_folder, "raw", raw_name), "w", newline="\n") as raw:
        raw.write(",".join(COLUMNS) + "\n")
        for round_number in range(1, WARMUP + MEASURED + 1):
            warm = round_number <= WARMUP
            shuffler.shuffle(configs)
            for (label, path, w, h), method, threads in configs:
                command = [os.path.join(bin_folder, method), path, out]
                if method != "sequential":
                    command.append(str(threads))
                for attempt in range(1, MAX_ATTEMPTS + 1):
                    order += 1
                    fields, reason = run_once(command, out, method, w, h, threads, references[label])
                    failed += bool(reason)
                    row = {"session": name, "order": order,
                           "utc": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="milliseconds"),
                           "phase": "warmup" if warm else "measured",
                           "repetition": round_number if warm else round_number - WARMUP,
                           "attempt": attempt, "method": method, "resolution": label, "width": w,
                           "height": h, "pixels": w * h, "requested_threads": threads,
                           "valid": int(not reason), "failure_reason": reason,
                           "load_1min": os.getloadavg()[0], "input_sha256": inputs[label],
                           "source_sha256": hashes[method], **fields}
                    raw.write(",".join(str(row.get(c, "")) for c in COLUMNS) + "\n")
                    if not reason:
                        break
            print(f"{name}: round {round_number}/{WARMUP + MEASURED} done", flush=True)
    return {
        "raw_file": "raw/" + raw_name, "seed": seed, "started_utc": started,
        "finished_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
        "configurations": len(configs), "runs": order, "failed_attempts": failed,
        "build_commands": commands, "source_sha256": hashes,
        "images": [{"resolution": label, "width": w, "height": h, "pixels": w * h,
                    "format": "PGM P5, 8-bit grayscale", "file_bytes": os.path.getsize(path),
                    "sha256": inputs[label], "reference_output_sha256": sha256(references[label]),
                    "origin": REAL_IMAGE if kind == "real" else "tools/gen_image.cpp (fixed seed 12345)"}
                   for label, path, w, h in images],
    }


def main():
    parser = argparse.ArgumentParser(description="Pthreads benchmark")
    parser.add_argument("--out", required=True, help="results folder, outside the repository")
    parser.add_argument("--sessions", nargs="+", choices=list(SESSIONS), default=list(SESSIONS))
    args = parser.parse_args()
    out_folder = os.path.abspath(args.out)
    if os.path.commonpath([out_folder, ROOT]) == ROOT:
        sys.exit("--out must be outside the repository")
    for name in args.sessions:
        if os.path.exists(os.path.join(out_folder, "raw", SESSIONS[name][0])):
            sys.exit(f"raw results of session '{name}' already exist; they are never overwritten")
    for name in ["raw", "environment"]:
        os.makedirs(os.path.join(out_folder, name), exist_ok=True)

    manifest_path = os.path.join(out_folder, "environment", "experiment_manifest.json")
    manifest = json.loads(read(manifest_path)) if os.path.exists(manifest_path) else {"sessions": {}}
    manifest.update({
        "protocol": {"warmup_runs": WARMUP, "measured_runs": MEASURED, "threads": THREADS,
                     "order": "randomized complete rounds", "affinity": "none for any method",
                     "timer": "shared Timer in include/common.hpp (high_resolution_clock)",
                     "working_files": "memory file system (/dev/shm)"},
        "platform": {"kernel": platform.release(), "machine": platform.machine(),
                     "os": output_of("sh", "-c", ". /etc/os-release; echo $PRETTY_NAME"),
                     "compiler": output_of("g++", "--version").splitlines()[0],
                     "libpthread": output_of("getconf", "GNU_LIBPTHREAD_VERSION"),
                     "cpus_allowed": sorted(os.sched_getaffinity(0)),
                     "clocksource": read("/sys/devices/system/clocksource/clocksource0/current_clocksource").decode().strip()},
        "git_head": output_of("git", "-c", f"safe.directory={ROOT}", "-C", ROOT, "rev-parse", "HEAD"),
        "shared_source_sha256": {n: source_hash(n) for n in ["include/common.hpp", "Makefile", "tools/gen_image.cpp"]},
    })
    with open(os.path.join(out_folder, "environment", "system_info.txt"), "w", newline="\n") as f:
        for command in [["uname", "-srvm"], ["lscpu"], ["free", "-m"], ["g++", "--version"], ["make", "--version"]]:
            f.write(f"$ {' '.join(command)}\n{output_of(*command)}\n\n")

    shm_root = "/dev/shm" if os.path.isdir("/dev/shm") else None
    with tempfile.TemporaryDirectory(prefix="bench_") as work, \
            tempfile.TemporaryDirectory(prefix="bench_", dir=shm_root) as shm:
        for name in args.sessions:
            manifest["sessions"][name] = run_session(name, out_folder, work, shm)
            with open(manifest_path, "w", newline="\n") as f:
                json.dump(manifest, f, indent=2)
    print("raw results and manifest saved in", out_folder)


if __name__ == "__main__":
    main()
