#!/usr/bin/env python3
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

df = pd.read_csv("results/results.csv")

stats = (
    df.groupby(["method", "image", "threads"])
      .agg(time_ms=("time_ms", "median"),
           std_ms=("time_ms", "std"),
           min_ms=("time_ms", "min"),
           max_ms=("time_ms", "max"),
           width=("width", "first"),
           height=("height", "first"),
           runs=("time_ms", "count"))
      .reset_index()
)

seq = stats[stats.method == "sequential"].set_index("image")["time_ms"]
par = stats[stats.method != "sequential"].copy()
par = par[par.image.isin(seq.index)]

par["speedup"] = par.image.map(seq) / par.time_ms
par["efficiency_pct"] = par["speedup"] / par["threads"] * 100
par["throughput_mpix_s"] = (par.width * par.height / 1e6) / (par.time_ms / 1000)

# Overhead of each parallel binary on 1 thread: T1/Ts - 1
t1 = par[par.threads == 1].set_index(["method", "image"])["time_ms"]
overhead = t1.reset_index().rename(columns={"time_ms": "T1_ms"})
overhead["Ts_ms"] = overhead.image.map(seq)
overhead["overhead_pct"] = (overhead.T1_ms / overhead.Ts_ms - 1) * 100
overhead.to_csv("results/overhead.csv", index=False)

order = ["sd", "hd", "fhd", "4k", "8k"]
par["image"] = pd.Categorical(par.image, [i for i in order if i in par.image.unique()], ordered=True)
par = par.sort_values(["image", "method", "threads"])
par.to_csv("results/summary.csv", index=False)

pd.set_option("display.width", 200)
print(par.round(3).to_string(index=False))
print("\n1-thread overhead (%):")
print(overhead.round(2).to_string(index=False))

imgs = [i for i in order if i in par.image.astype(str).unique()]
metrics = [("time_ms", "median time (ms)"),
           ("speedup", "speedup S(p)"),
           ("efficiency_pct", "efficiency E(p) (%)"),
           ("throughput_mpix_s", "throughput (Mpixel/s)")]

for metric, label in metrics:
    fig, axes = plt.subplots(1, len(imgs), figsize=(4 * len(imgs), 3.6), squeeze=False)
    for ax, img in zip(axes[0], imgs):
        sub = par[par.image == img]
        for m, g in sub.groupby("method", observed=True):
            if metric == "time_ms":
                ax.errorbar(g.threads, g[metric], yerr=g.std_ms.fillna(0), marker="o", capsize=2, label=m)
            else:
                ax.plot(g.threads, g[metric], marker="o", label=m)
        if metric == "speedup":
            th = sorted(sub.threads.unique())
            ax.plot(th, th, "k--", alpha=.4, label="ideal")
        if metric == "efficiency_pct":
            ax.axhline(100, color="k", ls="--", alpha=.4)
        ax.set_xscale("log", base=2)
        ax.set_xticks(sorted(sub.threads.unique()))
        ax.get_xaxis().set_major_formatter(matplotlib.ticker.ScalarFormatter())
        ax.set_title(img.upper())
        ax.set_xlabel("threads / processes")
        ax.set_ylabel(label)
        ax.grid(alpha=.3)
    axes[0][0].legend(fontsize=8)
    fig.tight_layout()
    fig.savefig(f"results/{metric}.png", dpi=150)
    plt.close(fig)

# OpenMP-only view across resolutions (for the OpenMP results section)
omp = par[par.method == "openmp"]
if not omp.empty:
    fig, axes = plt.subplots(1, 2, figsize=(9, 3.6))
    for img, g in omp.groupby("image", observed=True):
        axes[0].plot(g.threads, g.speedup, marker="o", label=str(img).upper())
        axes[1].plot(g.threads, g.efficiency_pct, marker="o", label=str(img).upper())
    th = sorted(omp.threads.unique())
    axes[0].plot(th, th, "k--", alpha=.4, label="ideal")
    axes[0].set_ylabel("speedup S(p)")
    axes[1].set_ylabel("efficiency E(p) (%)")
    for ax in axes:
        ax.set_xscale("log", base=2)
        ax.set_xticks(th)
        ax.get_xaxis().set_major_formatter(matplotlib.ticker.ScalarFormatter())
        ax.set_xlabel("threads")
        ax.grid(alpha=.3)
        ax.legend(fontsize=8)
    fig.suptitle("OpenMP scalability across resolutions")
    fig.tight_layout()
    fig.savefig("results/openmp_scalability.png", dpi=150)
    plt.close(fig)

print("Saved results/summary.csv, results/overhead.csv and plots in results/")