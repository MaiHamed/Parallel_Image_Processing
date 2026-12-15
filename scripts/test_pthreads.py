#!/usr/bin/env python3
"""Tests for the POSIX Threads version (src/pthreads.cpp). Linux / WSL, standard library only.

  make dirs sequential pthreads tools
  python3 scripts/test_pthreads.py               # all tests except 4K and 8K
  python3 scripts/test_pthreads.py --full        # also 4K and 8K

Expected pixels come from reference(), a plain 3x3 convolution written here, so the shared
C++ kernel is not only compared with itself. Exits with 1 if any test fails.
"""
import argparse
import os
import random
import re
import resource
import signal
import subprocess
import sys
import tempfile
from collections import Counter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
THREADS = [1, 2, 3, 4, 7, 8, 16]
KERNEL = [[0, -1, 0], [-1, 5, -1], [0, -1, 0]]
SEED = 444

# LD_PRELOAD library that makes thread calls fail on purpose, without changing the program.
# FAIL_CREATE=n / FAIL_JOIN=n fail the n-th call. Every call is logged to stderr.
SHIM = r"""
#include <dlfcn.h>
#include <errno.h>
#include <pthread.h>
#include <stdio.h>
#include <stdlib.h>
static pthread_t started[64]; static int n_started, creates, joins;
static int hit(const char* name, int n) { const char* v = getenv(name); return v && atoi(v) == n; }
extern "C" int pthread_create(pthread_t* t, const pthread_attr_t* a, void* (*f)(void*), void* p) {
    typedef int (*Fn)(pthread_t*, const pthread_attr_t*, void* (*)(void*), void*);
    if (hit("FAIL_CREATE", ++creates)) { fputs("LOG create-fail\n", stderr); return EAGAIN; }
    int e = ((Fn)dlsym(RTLD_NEXT, "pthread_create"))(t, a, f, p);
    if (e == 0) started[n_started++] = *t;
    fputs("LOG create\n", stderr);
    return e;
}
extern "C" int pthread_join(pthread_t t, void** r) {
    typedef int (*Fn)(pthread_t, void**);
    int known = 0;
    for (int i = 0; i < n_started; ++i) known |= pthread_equal(started[i], t);
    if (!known) { fputs("LOG join-INVALID\n", stderr); return ESRCH; }
    if (hit("FAIL_JOIN", ++joins)) { fputs("LOG join-fail\n", stderr); return EINVAL; }
    fputs("LOG join\n", stderr);
    return ((Fn)dlsym(RTLD_NEXT, "pthread_join"))(t, r);
}
__attribute__((destructor)) static void at_exit() { fputs("LOG normal-exit\n", stderr); }
"""

counts = {}


def record(group, name, problem):
    """problem: None = pass, text = failure."""
    counter = counts.setdefault(group, Counter())
    counter["FAIL" if problem else "PASS"] += 1
    if problem:
        print(f"FAIL [{group}] {name}: {problem}")


def skip(group, name, reason):
    counts.setdefault(group, Counter())["SKIP"] += 1
    print(f"SKIP [{group}] {name}: {reason}")


def pgm(w, h, pixels):
    return b"P5\n%d %d\n255\n" % (w, h) + bytes(pixels)


def write(path, data):
    with open(path, "wb") as f:
        f.write(data)


def read(path):
    with open(path, "rb") as f:
        return f.read()


def reference(w, h, px):
    out = list(px)
    for y in range(1, h - 1):
        for x in range(1, w - 1):
            total = sum(KERNEL[i][j] * px[(y + i - 1) * w + x + j - 1]
                        for i in range(3) for j in range(3))
            out[y * w + x] = min(max(total, 0), 255)
    return out


def execute(*args, **options):
    return subprocess.run([str(a) for a in args], capture_output=True, text=True,
                          timeout=120, **options)


def sanitizer_report(result):
    return "Sanitizer" in result.stderr or "runtime error:" in result.stderr


def check_success(exe, src, dst, expected, w, h, threads):
    """Runs one valid configuration and returns a problem description or None."""
    if os.path.exists(dst):
        os.remove(dst)
    r = execute(exe, src, dst, threads)
    if sanitizer_report(r):
        return "sanitizer report:\n" + r.stderr
    if r.returncode != 0:
        return f"exit {r.returncode}: {r.stderr.strip()}"
    if not re.fullmatch(rf"pthreads,{w},{h},{threads},\d+\.\d{{4}}\n", r.stdout):
        return f"bad CSV: {r.stdout!r}"
    if (f"using {h} workers" in r.stderr) != (threads > h):
        return f"unexpected worker note: {r.stderr!r}"
    actual = read(dst)
    if len(actual) != len(expected):
        return f"size {len(actual)}, expected {len(expected)}"
    if actual != expected:
        return f"{sum(a != b for a, b in zip(actual, expected))} bytes differ"
    return None


def check_failure(exe, args, output=None, keep=None, forbid=None, **options):
    """Runs a configuration that must fail cleanly and leave no new or damaged files."""
    if output and os.path.exists(output):
        os.remove(output)
    if keep:
        write(keep, b"previous result")
    folder = os.path.dirname(output or keep or "") or "."
    before = set(os.listdir(folder))
    r = execute(exe, *args, **options)
    if sanitizer_report(r):
        return "sanitizer report:\n" + r.stderr
    if r.returncode <= 0:
        return f"exit {r.returncode}, expected a normal nonzero exit"
    if r.stdout:
        return f"printed to stdout: {r.stdout!r}"
    if not r.stderr:
        return "no error message"
    if forbid and forbid in r.stderr:
        return f"stderr contains {forbid!r}"
    if keep and read(keep) != b"previous result":
        return "existing output file was damaged"
    if set(os.listdir(folder)) != before:
        return f"left files behind: {set(os.listdir(folder)) - before}"
    return None


def test_math(exe, seq, tmp):
    rng = random.Random(SEED)
    cases = {
        "example 230": (3, 3, [50, 60, 70, 40, 100, 80, 30, 90, 110], 230),
        "clamp high": (3, 3, [0, 20, 0, 30, 200, 25, 0, 35, 0], 255),
        "clamp low": (3, 3, [0, 60, 0, 70, 10, 80, 0, 90, 0], 0),
        "black": (13, 11, [0] * 143, 0),
        "white": (13, 11, [255] * 143, 255),
        "mid-gray": (13, 11, [128] * 143, 128),
        "checkerboard": (12, 9, [255 * ((x + y) % 2) for y in range(9) for x in range(12)], None),
        "gradient": (25, 10, [x * 7 + y * 5 for y in range(10) for x in range(25)], None),
        "bright pixel": (9, 9, [200 if i == 40 else 50 for i in range(81)], None),
        "dark pixel": (9, 9, [10 if i == 40 else 150 for i in range(81)], None),
        "random": (31, 23, [rng.randrange(256) for _ in range(31 * 23)], None),
    }
    src, dst = tmp + "/in.pgm", tmp + "/out.pgm"
    for name, (w, h, px, center) in cases.items():
        expected = reference(w, h, px)
        if center is not None:
            assert expected[(h // 2) * w + w // 2] == center, name   # hand-computed value
        write(src, pgm(w, h, px))
        execute(seq, src, dst)
        record("math: sequential baseline", name,
               None if read(dst) == pgm(w, h, expected) else "differs from reference")
        for t in (1, 2, 4):
            record("math: pthreads", f"{name} T={t}",
                   check_success(exe, src, dst, pgm(w, h, expected), w, h, t))


def test_dimensions(exe, tmp):
    rng = random.Random(SEED + 1)
    sizes = [(1, 1), (1, 9), (9, 1), (2, 2), (2, 9), (9, 2), (3, 3), (17, 4), (4, 40),
             (33, 9), (21, 16), (19, 23)]
    src, dst = tmp + "/in.pgm", tmp + "/out.pgm"
    for w, h in sizes:
        px = [rng.randrange(256) for _ in range(w * h)]
        write(src, pgm(w, h, px))
        expected = pgm(w, h, reference(w, h, px))
        for t in THREADS:
            record("dimensions", f"{w}x{h} T={t}", check_success(exe, src, dst, expected, w, h, t))


def test_resolutions(exe, seq, gen, tmp, full):
    src, ref, dst = tmp + "/big.pgm", tmp + "/ref.pgm", tmp + "/out.pgm"
    for w, h in [(640, 480), (1280, 720), (1920, 1080), (3840, 2160), (7680, 4320)]:
        if w > 1920 and not full:
            skip("resolutions", f"{w}x{h}", "use --full")
            continue
        execute(gen, w, h, src)
        execute(seq, src, ref)
        expected = read(ref)
        for t in (1, 2, 4, 8, 16):
            problem = check_success(exe, src, dst, expected, w, h, t)
            record("resolutions", f"{w}x{h} T={t}", problem)
            print(f"  {w}x{h} requested={t} workers={min(t, h)}: {problem or '0 differing pixels'}")
    for path in (src, ref, dst):
        if os.path.exists(path):
            os.remove(path)


def test_stress(exe, seq, gen, tmp, repeats):
    src, ref, dst = tmp + "/in.pgm", tmp + "/ref.pgm", tmp + "/out.pgm"
    for w, h, t in [(320, 241, 2), (320, 241, 4), (320, 241, 7), (320, 241, 8), (320, 241, 16),
                    (64, 3, 16), (64, 5, 8), (640, 480, 8)]:
        execute(gen, w, h, src)
        execute(seq, src, ref)
        expected = read(ref)
        for i in range(repeats):
            record("stress runs", f"{w}x{h} T={t} run {i}",
                   check_success(exe, src, dst, expected, w, h, t))


def test_input(exe, tmp):
    src, dst = tmp + "/in.pgm", tmp + "/new.pgm"
    write(src, pgm(8, 6, range(48)))
    for value in ["0", "-1", "2.5", "abc", "4x", "", " 4", "+4", "2147483648", "9" * 30]:
        record("input validation", f"threads={value!r}", check_failure(exe, [src, dst, value], dst))
    for name, args in [("no arguments", []), ("one argument", [src]),
                       ("extra argument", [src, dst, 2, 9]),
                       ("missing input", [tmp + "/none.pgm", dst, 2]),
                       ("input is a directory", [tmp, dst, 2])]:
        record("input validation", name, check_failure(exe, args, dst))

    bad = tmp + "/bad.pgm"
    for name, data in {
        "empty file": b"", "magic only": b"P5", "wrong magic P2": b"P2\n1 1\n255\n5",
        "PNG file": b"\x89PNG\r\n\x1a\n" + bytes(40), "text width": b"P5\nab 4\n255\n" + bytes(16),
        "maxval 65535": b"P5\n2 2\n65535\n" + bytes(8), "no maxval": b"P5\n2 2\n",
        "zero width": b"P5\n0 5\n255\n", "zero height": b"P5\n5 0\n255\n",
        "both negative": b"P5\n-1 -1\n255\nx", "negative width": b"P5\n-2 5\n255\n" + bytes(10),
        "dimension overflows int": b"P5\n4294967297 1\n255\nx",
        "truncated by one byte": pgm(9, 9, bytes(80)),
    }.items():
        write(bad, data)
        record("input validation", name,
               check_failure(exe, [bad, dst, 2], dst, forbid="vector"))


def test_oversized_header(exe, tmp):
    """900 MB claimed by a tiny file: must be rejected before allocating (limit: 512 MB)."""
    bad, dst = tmp + "/bad.pgm", tmp + "/new.pgm"
    write(bad, b"P5\n30000 30000\n255\nxx")
    limit = lambda: resource.setrlimit(resource.RLIMIT_AS, (512 << 20, 512 << 20))
    record("input validation", "huge dimensions in a tiny file",
           check_failure(exe, [bad, dst, 2], dst, forbid="bad_alloc", preexec_fn=limit))


def test_output(exe, tmp):
    folder = tmp + "/results"
    os.mkdir(folder)
    src, dst, keep = tmp + "/in.pgm", folder + "/new.pgm", folder + "/old.pgm"
    w, h = 200, 200
    px = [(x * y) % 256 for y in range(h) for x in range(w)]
    write(src, pgm(w, h, px))
    expected = pgm(w, h, reference(w, h, px))
    group = "output handling"

    def small_files():   # writes beyond 4 KB fail, like a full disk
        signal.signal(signal.SIGXFSZ, signal.SIG_IGN)   # get a write error, not a signal
        resource.setrlimit(resource.RLIMIT_FSIZE, (4096, 4096))

    record(group, "missing directory", check_failure(exe, [src, folder + "/no/o.pgm", 2], dst))
    record(group, "destination is a directory", check_failure(exe, [src, folder, 2], dst))
    record(group, "/dev/full", check_failure(exe, [src, "/dev/full", 2], dst))
    record(group, "write fails, new file", check_failure(exe, [src, dst, 2], dst, preexec_fn=small_files))
    record(group, "write fails, existing file kept",
           check_failure(exe, [src, keep, 2], keep=keep, preexec_fn=small_files))
    record(group, "bad input, existing file kept", check_failure(exe, [tmp + "/none", keep, 2], keep=keep))

    if os.geteuid() == 0:
        skip(group, "permission tests", "running as root")
    else:
        write(keep, b"previous result")
        os.chmod(keep, 0o444)
        r = execute(exe, src, keep, 2)
        record(group, "read-only file kept", None if r.returncode == 1 and not r.stdout
               and read(keep) == b"previous result" else "read-only file was replaced")
        os.chmod(keep, 0o644)
        if os.path.exists(dst):
            os.remove(dst)
        os.chmod(folder, 0o555)
        record(group, "read-only directory", check_failure(exe, [src, dst, 2], dst))
        os.chmod(folder, 0o755)

    write(dst, b"previous result")
    r = execute(exe, src, dst, 4)
    record(group, "existing file replaced on success",
           None if r.returncode == 0 and read(dst) == expected else "not replaced")
    link = folder + "/link.pgm"
    os.symlink(dst, link)
    write(dst, b"previous result")
    execute(exe, src, link, 4)
    record(group, "symbolic link followed",
           None if os.path.islink(link) and read(dst) == expected else "link was replaced")
    execute(exe, src, src, 4)
    record(group, "input and output are the same file", None if read(src) == expected else "wrong result")
    left = set(os.listdir(folder)) - {"new.pgm", "old.pgm", "link.pgm"}
    record(group, "no temporary files left", f"found {left}" if left else None)


def test_injected_failures(exe, tmp):
    group = "failure injection"
    write(tmp + "/shim.cpp", SHIM.encode())
    built = execute("g++", "-shared", "-fPIC", "-O1", tmp + "/shim.cpp", "-o", tmp + "/shim.so", "-ldl")
    if built.returncode != 0:
        skip(group, "all", "cannot build the LD_PRELOAD library")
        return
    folder = tmp + "/inject"
    os.mkdir(folder)
    src, dst = tmp + "/in.pgm", folder + "/out.pgm"
    write(src, pgm(40, 33, [i % 256 for i in range(40 * 33)]))

    def calls(args, **env):
        r = execute(exe, *args, env={**os.environ, "LD_PRELOAD": tmp + "/shim.so", **env})
        return r, [line[4:] for line in r.stderr.splitlines() if line.startswith("LOG ")]

    r, log = calls([src, dst, 4])
    expected = ["create"] * 4 + ["join"] * 4 + ["normal-exit"]
    record(group, "control: no failure", None if r.returncode == 0 and log == expected else f"{log}")
    os.remove(dst)

    for n in (1, 2, 4, 8):
        r, log = calls([src, dst, 8], FAIL_CREATE=str(n))
        expected = ["create"] * (n - 1) + ["create-fail"] + ["join"] * (n - 1) + ["normal-exit"]
        ok = (r.returncode == 1 and not r.stdout and not os.listdir(folder) and log == expected
              and "pthread_create failed" in r.stderr)
        record(group, f"create fails after {n - 1} workers", None if ok else f"exit {r.returncode}, {log}")

    for n in (1, 3, 4):
        r, log = calls([src, dst, 4], FAIL_JOIN=str(n))
        # No "normal-exit": the process must end without destroying buffers still in use.
        expected = ["create"] * 4 + ["join"] * (n - 1) + ["join-fail"]
        ok = (r.returncode == 1 and not r.stdout and not os.listdir(folder) and log == expected
              and "pthread_join failed" in r.stderr)
        record(group, f"join {n} fails", None if ok else f"exit {r.returncode}, {log}")


def main():
    parser = argparse.ArgumentParser(description="Tests for src/pthreads.cpp")
    parser.add_argument("--bin", default=os.path.join(ROOT, "bin"), help="folder with the executables")
    parser.add_argument("--exe", help="pthreads executable to test (default: <bin>/pthreads)")
    parser.add_argument("--full", action="store_true", help="also test 4K and 8K")
    parser.add_argument("--repeats", type=int, default=25, help="runs per stress configuration")
    parser.add_argument("--sanitized", action="store_true",
                        help="skip tests that cannot run in a sanitizer build")
    args = parser.parse_args()
    exe = os.path.abspath(args.exe or os.path.join(args.bin, "pthreads"))
    seq, gen = (os.path.abspath(os.path.join(args.bin, n)) for n in ("sequential", "gen_image"))
    for path in (exe, seq, gen):
        if not os.access(path, os.X_OK):
            sys.exit(f"missing {path} (run: make dirs sequential pthreads tools)")

    with tempfile.TemporaryDirectory(prefix="test_pthreads_") as tmp:
        test_math(exe, seq, tmp)
        test_dimensions(exe, tmp)
        test_input(exe, tmp)
        test_output(exe, tmp)
        if args.sanitized:
            skip("input validation", "huge dimensions in a tiny file", "needs a memory limit")
            skip("failure injection", "all", "LD_PRELOAD conflicts with sanitizers")
        else:
            test_oversized_header(exe, tmp)
            test_injected_failures(exe, tmp)
        test_stress(exe, seq, gen, tmp, args.repeats)
        test_resolutions(exe, seq, gen, tmp, args.full)

    print(f"\n{'group':<28}{'PASS':>6}{'FAIL':>6}{'SKIP':>6}")
    for group, c in counts.items():
        print(f"{group:<28}{c['PASS']:>6}{c['FAIL']:>6}{c['SKIP']:>6}")
    failed = sum(c["FAIL"] for c in counts.values())
    print("ALL TESTS PASSED" if failed == 0 else f"{failed} TEST(S) FAILED")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
