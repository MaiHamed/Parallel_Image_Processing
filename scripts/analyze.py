#!/usr/bin/env python3
"""Computes mean time, speedup, efficiency from results/results.csv and plots them.
Requires: pandas, matplotlib  (pip install pandas matplotlib)"""
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

df = pd.read_csv("results/results.csv")
mean = df.groupby(["method", "image", "threads"], as_index=False)["time_ms"].mean()
seq = mean[mean.method == "sequential"].set_index("image")["time_ms"]
par = mean[mean.method != "sequential"].copy()
par["speedup"] = par.apply(lambda r: seq[r.image] / r.time_ms, axis=1)
par["efficiency"] = par["speedup"] / par["threads"]
par.to_csv("results/summary.csv", index=False)
print(par.round(3).to_string(index=False))

order = ["sd", "hd", "fhd", "4k", "8k"]
for metric in ["time_ms", "speedup", "efficiency"]:
    imgs = [i for i in order if i in par.image.unique()]
    fig, axes = plt.subplots(1, len(imgs), figsize=(4 * len(imgs), 3.5), squeeze=False)
    for ax, img in zip(axes[0], imgs):
        for m, g in par[par.image == img].groupby("method"):
            ax.plot(g.threads, g[metric], marker="o", label=m)
        ax.set_title(img.upper()); ax.set_xlabel("threads / processes"); ax.set_ylabel(metric)
        ax.grid(alpha=.3)
    axes[0][0].legend(fontsize=8)
    fig.tight_layout(); fig.savefig(f"results/{metric}.png", dpi=150); plt.close(fig)
print("Plots saved in results/")
