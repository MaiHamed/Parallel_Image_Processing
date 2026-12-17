from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

SRC = Path("results/final")
OUT = Path("paper/figures")
OUT.mkdir(parents=True, exist_ok=True)

METHODS = [
    ("openmp", "OpenMP (V3)", "#257de0", "o"),
    ("pthreads", "Pthreads", "#f47230", "s"),
    ("std_thread", "std::thread", "#00b894", "^"),
    ("gcc_auto", "GCC V2 (original)", "#f2a600", "v"),
    ("gcc_hinted", "GCC V2b (inner loop)", "#ee7fac", "D"),
    ("gcc_rows", "GCC V2c (row loop)", "#008a17", "P"),
    ("mpi", "MPI", "#6a4ce2", "X"),
]
LABEL = {k: l for k, l, _, _ in METHODS}
RES = ["sd", "hd", "fhd", "4k", "8k"]
RES_LABEL = {"sd": "SD", "hd": "HD", "fhd": "Full HD", "4k": "4K", "8k": "8K"}
TEXT, MUTED, GRID = "#191919", "#666666", "#e4e4e4"

plt.rcParams.update({
    "font.family": "serif", "font.serif": ["Times New Roman", "Times", "DejaVu Serif"],
    "font.size": 7.5, "axes.titlesize": 8, "axes.labelsize": 7.5, "legend.fontsize": 6.5,
    "xtick.labelsize": 7, "ytick.labelsize": 7, "axes.edgecolor": MUTED,
    "axes.labelcolor": TEXT, "xtick.color": MUTED, "ytick.color": MUTED, "text.color": TEXT,
    "axes.spines.top": False, "axes.spines.right": False, "axes.grid": True,
    "grid.color": GRID, "grid.linewidth": 0.6, "lines.linewidth": 1.3, "lines.markersize": 4,
    "savefig.dpi": 300, "pdf.fonttype": 42,
})

df = pd.read_csv(SRC / "summary.csv")
vec = df[df.variant == "vec"]


def save(fig, name):
    fig.savefig(OUT / f"{name}.pdf", bbox_inches="tight", pad_inches=0.02)
    fig.savefig(OUT / f"{name}.png", bbox_inches="tight", pad_inches=0.02)
    plt.close(fig)


def speedup_vs_threads():
    fig, axes = plt.subplots(1, 2, figsize=(7.16, 2.35), sharey=True)
    for ax, res in zip(axes, ["4k", "8k"]):
        d = vec[vec.image == res]
        ax.plot([1, 8], [1, 8], ls=(0, (3, 3)), color=MUTED, lw=0.9, zorder=1)
        ax.text(4.6, 6.4, "ideal", color=MUTED, fontsize=6.5, ha="right")
        ax.axhline(1, color=MUTED, lw=0.8, zorder=1)
        for k, l, c, m in METHODS:
            s = d[d.method == k].sort_values("threads")
            ax.plot(s.threads, s.speedup, color=c, marker=m, label=l, zorder=3,
                    markeredgecolor="white", markeredgewidth=0.5)
        ax.set_xscale("log", base=2)
        ax.set_xticks([1, 2, 4, 8], ["1", "2", "4", "8"])
        ax.set_yscale("log", base=2)
        ax.set_yticks([0.125, 0.25, 0.5, 1, 2, 4, 8], ["1/8", "1/4", "1/2", "1", "2", "4", "8"])
        ax.set_title(f"{RES_LABEL[res]} ({d.width.iloc[0]}×{d.height.iloc[0]})", loc="left")
        ax.set_xlabel("threads / processes  p")
    axes[0].set_ylabel("speedup  S(p) = Ts / Tp")
    lo = vec[vec.image.isin(["4k", "8k"]) & (vec.method != "sequential")].speedup.min()
    axes[0].set_ylim(min(0.1, lo * 0.8), 10)
    handles, labels = axes[0].get_legend_handles_labels()
    fig.legend(handles, labels, loc="upper center", ncol=7, frameon=False,
               bbox_to_anchor=(0.5, 1.07), handlelength=1.6, columnspacing=1.0)
    save(fig, "speedup_threads")


def speedup_heatmap():
    import numpy as np
    from matplotlib.colors import LinearSegmentedColormap, LogNorm, TwoSlopeNorm
    cmap = LinearSegmentedColormap.from_list(
        "div", [(0, "#ec4647"), (0.25, "#f6b3b3"), (0.5, "#efefef"), (0.75, "#84b9f3"), (1, "#1757ac")])
    fig, axes = plt.subplots(1, 2, figsize=(7.16, 2.0), sharey=True)
    for ax, p in zip(axes, [4, 8]):
        grid = np.array([[vec[(vec.image == r) & (vec.method == k) & (vec.threads == p)].speedup.iloc[0]
                          for r in RES] for k, *_ in METHODS])
        norm = TwoSlopeNorm(vmin=np.log2(1 / 64), vcenter=0, vmax=np.log2(8))
        ax.imshow(np.log2(grid), cmap=cmap, norm=norm, aspect="auto")
        from matplotlib.colors import to_rgb
        for i in range(grid.shape[0]):
            for j in range(grid.shape[1]):
                v = grid[i, j]
                txt = f"{v:.2f}" if v < 10 else f"{v:.1f}"
                r, g, b = to_rgb(cmap(norm(np.log2(v))))
                dark = 0.2126 * r + 0.7152 * g + 0.0722 * b < 0.45
                ax.text(j, i, txt + "×", ha="center", va="center", fontsize=6.3,
                        color="white" if dark else TEXT)
        ax.set_xticks(range(len(RES)), [RES_LABEL[r] for r in RES])
        ax.set_yticks(range(len(METHODS)), [l for _, l, *_ in METHODS])
        ax.grid(False)
        for s in ax.spines.values():
            s.set_visible(False)
        ax.tick_params(length=0)
        ax.set_title(f"p = {p}", loc="left")
    save(fig, "speedup_heatmap")


def throughput():
    fig, ax = plt.subplots(figsize=(3.5, 2.45))
    mp = {r: vec[vec.image == r].width.iloc[0] * vec[vec.image == r].height.iloc[0] / 1e6 for r in RES}
    seq = vec[vec.method == "sequential"].set_index("image")
    ax.plot([mp[r] for r in RES], [seq.loc[r, "mpixel_per_s"] for r in RES], color=TEXT,
            ls=(0, (4, 2)), marker="o", markerfacecolor="white", label="Sequential (V1)", zorder=4)
    for k, l, c, m in METHODS:
        s = vec[(vec.method == k) & (vec.threads == 8)].set_index("image")
        ax.plot([mp[r] for r in RES], [s.loc[r, "mpixel_per_s"] for r in RES], color=c,
                marker=m, label=l, markeredgecolor="white", markeredgewidth=0.5)
    ax.set_xscale("log")
    ax.set_yscale("log")
    ax.set_xticks([mp[r] for r in RES], [RES_LABEL[r] for r in RES])
    ax.minorticks_off()
    ax.set_xlabel("image size (0.31 – 33.2 Mpixel, log scale)")
    ax.set_ylabel("throughput (Mpixel/s, log)")
    ax.legend(loc="upper left", frameon=False, ncol=2, fontsize=5.8, handlelength=1.5,
              bbox_to_anchor=(0.0, 1.32), columnspacing=0.8)
    save(fig, "throughput")


def simd_vs_threads():
    import numpy as np
    d = df[df.image == "8k"]
    rows = [("sequential", 1, "Sequential"), ("gcc_auto", 8, "GCC V2, p=8"),
            ("gcc_rows", 4, "GCC V2c, p=4"), ("gcc_rows", 8, "GCC V2c, p=8"),
            ("openmp", 4, "OpenMP, p=4"), ("openmp", 8, "OpenMP, p=8"),
            ("pthreads", 8, "Pthreads, p=8")]
    fig, ax = plt.subplots(figsize=(3.5, 2.2))
    y = np.arange(len(rows))
    h = 0.36
    for off, variant, col, lab in [(-h / 2 - 0.02, "novec", "#f47230", "-fno-tree-vectorize (scalar)"),
                                   (h / 2 + 0.02, "vec", "#257de0", "default -O3 (NEON SIMD)")]:
        vals = [d[(d.variant == variant) & (d.method == m) & (d.threads == p)].median_ms.iloc[0]
                for m, p, _ in rows]
        ax.barh(y + off, vals, height=h, color=col, label=lab, zorder=3)
        for yi, v in zip(y + off, vals):
            ax.text(v + 0.4, yi, f"{v:.1f}", va="center", fontsize=6, color=TEXT)
    ax.set_yticks(y, [r[2] for r in rows])
    ax.invert_yaxis()
    ax.set_xlabel("8K kernel time (ms, median of 10)")
    ax.grid(axis="y", visible=False)
    ax.legend(loc="lower right", frameon=False)
    save(fig, "simd_threads")


def efficiency():
    fig, axes = plt.subplots(1, 3, figsize=(3.5, 1.75), sharey=True)
    seq_blues = {"sd": "#84b9f3", "hd": "#519ced", "fhd": "#2370cd", "4k": "#1757ac", "8k": "#0e3d7e"}
    marks = {"sd": "o", "hd": "s", "fhd": "^", "4k": "D", "8k": "P"}
    for ax, k in zip(axes, ["gcc_rows", "openmp", "mpi"]):
        for r in RES:
            s = vec[(vec.method == k) & (vec.image == r)].sort_values("threads")
            ax.plot(s.threads, s.efficiency_pct, color=seq_blues[r], marker=marks[r],
                    label=RES_LABEL[r], markeredgecolor="white", markeredgewidth=0.5)
        ax.set_xscale("log", base=2)
        ax.set_xticks([1, 2, 4, 8], ["1", "2", "4", "8"])
        ax.set_title({"gcc_rows": "GCC V2c", "openmp": "OpenMP", "mpi": "MPI"}[k], loc="left")
        ax.set_xlabel("p")
        ax.tick_params(labelsize=6)
        ax.axhline(100, color=MUTED, lw=0.8, ls=(0, (3, 3)))
    axes[0].set_ylabel("efficiency E(p) (%)")
    axes[0].set_ylim(0, 115)
    handles, labels = axes[0].get_legend_handles_labels()
    fig.legend(handles, labels, loc="upper center", ncol=5, frameon=False, fontsize=6,
               bbox_to_anchor=(0.5, 1.1), handlelength=1.4, columnspacing=0.9)
    save(fig, "efficiency")


speedup_vs_threads()
speedup_heatmap()
throughput()
simd_vs_threads()
efficiency()
print("figures in", OUT)
