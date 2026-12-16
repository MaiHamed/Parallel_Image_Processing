"""Draw a dependency-free speedup chart from the Member 5 summary."""
import argparse
import csv
import math
from pathlib import Path

parser = argparse.ArgumentParser()
mode = parser.add_mutually_exclusive_group()
mode.add_argument("--rows", action="store_true", help="plot the outer-loop comparison")
mode.add_argument("--combined", action="store_true", help="plot GCC, OpenMP and Pthreads")
args = parser.parse_args()
folder = Path("results/gcc_auto")
if args.combined:
    folder /= "combined"
elif args.rows:
    folder /= "rows"
with (folder / "summary.csv").open() as data:
    rows = list(csv.DictReader(data))
colors = {"gcc_auto": "#1261b4", "gcc_hinted": "#ba4125",
          "gcc_rows": "#007864", "openmp": "#b15b00", "pthreads": "#8038a6"}
methods = [m for m in colors if any(r["method"] == m for r in rows)]
svg = ['<svg xmlns="http://www.w3.org/2000/svg" width="1100" height="405">',
       '<rect width="100%" height="100%" fill="white"/>',
       '<g font-family="Arial,sans-serif" font-size="14" fill="#172f49">']


def label(x, y, text, size=14, color="#172f49"):
    svg.append(f'<text x="{x}" y="{y}" text-anchor="middle" font-size="{size}" '
               f'fill="{color}">{text}</text>')


label(550, 29, "Sharpening speedup relative to sequential (log scale)", 21)
for i, method in enumerate(methods):
    label(550 + 160*(i - (len(methods)-1)/2), 59, method, 16, colors[method])
counts = sorted({int(r["threads"]) for r in rows})
values = [float(r["speedup"]) for r in rows]
low = min(-1, math.floor(math.log10(min(values))))
high = max(1, math.ceil(math.log10(max(values))))


def height(value):
    return 105 + 225 * (high - math.log10(value)) / (high - low)


for i, image in enumerate(dict.fromkeys(r["image"] for r in rows)):
    start = 85 + 205*i
    label(start+80, 91, image.upper(), 16)
    x = {p: start+160*j/max(1, len(counts)-1) for j, p in enumerate(counts)}
    for p in counts:
        label(x[p], 355, p)
    for k in range(low, high+1):
        y = height(10**k)
        color = "#556678" if k == 0 else "#d5dee7"
        svg.append(f'<path d="M{start} {y}h160" stroke="{color}"/>')
        if i == 0:
            label(37, y+5, f"{10**k:g}×")
    for m in methods:
        points = [(x[int(r["threads"])], height(float(r["speedup"]))) for r in rows
                  if r["method"] == m and r["image"] == image]
        coords = " ".join(f"{a},{b:.2f}" for a, b in points)
        svg.append(f'<polyline points="{coords}" fill="none" stroke="{colors[m]}" stroke-width="2"/>')
        for a, b in points:
            svg.append(f'<circle cx="{a}" cy="{b:.2f}" r="3.5" fill="{colors[m]}"/>')
label(550, 387, "Requested threads per build or run  •  Above 1× is faster than sequential")
svg.append("</g></svg>")
(folder / "speedup.svg").write_text("\n".join(svg), encoding="utf-8")
