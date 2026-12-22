
#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")/.."

DATASET="datasets/DIV2K/PGM"
OUTDIR="results/openmp"
CSV="$OUTDIR/benchmark.csv"
MEDIAN_CSV="$OUTDIR/median_results.csv"

REPS=${REPS:-10}
WARMUP=${WARMUP:-2}
THREADS=${THREADS:-"1 2 4 8"}

mkdir -p "$OUTDIR"

echo "method,image,width,height,threads,rep,time_ms" > "$CSV"

count=0

for input in "$DATASET"/*.pgm; do
    [ -f "$input" ] || continue

    image=$(basename "$input")
    count=$((count + 1))

    echo "[$count] Processing $image"

    # Sequential baseline
    for ((r=1; r<=WARMUP; r++)); do
        bin/sequential "$input" /tmp/div2k_out.pgm >/dev/null
    done

    for ((r=1; r<=REPS; r++)); do
        line=$(bin/sequential "$input" /tmp/div2k_out.pgm)
        IFS=',' read -r method width height actual_threads ms <<< "$line"
        echo "sequential,$image,$width,$height,1,$r,$ms" >> "$CSV"
    done

    # OpenMP configurations
    for t in $THREADS; do
        echo "    OpenMP threads=$t"

        for ((r=1; r<=WARMUP; r++)); do
            bin/openmp "$input" /tmp/div2k_out.pgm "$t" >/dev/null
        done

        for ((r=1; r<=REPS; r++)); do
            line=$(bin/openmp "$input" /tmp/div2k_out.pgm "$t")
            IFS=',' read -r method width height actual_threads ms <<< "$line"
            echo "openmp,$image,$width,$height,$t,$r,$ms" >> "$CSV"
        done
    done
done

echo
echo "Benchmark completed."
echo "Images processed: $count"
echo "Raw results saved to $CSV"

# Calculate medians, speedup, and efficiency
python3 - <<'PY'
import pandas as pd

df = pd.read_csv("results/openmp/benchmark.csv")

# Median execution time for each image and configuration
medians = (
    df.groupby(
        ["method", "image", "width", "height", "threads"],
        as_index=False
    )
    .agg(median_time_ms=("time_ms", "median"))
)

# Sequential baseline for each image
sequential = (
    medians[medians["method"] == "sequential"]
    [["image", "median_time_ms"]]
    .rename(columns={"median_time_ms": "sequential_median_ms"})
)

# Compare every configuration against its image's sequential baseline
summary = medians.merge(sequential, on="image", how="left")

# Speedup and efficiency
summary["speedup"] = (
    summary["sequential_median_ms"] / summary["median_time_ms"]
)

summary["efficiency_pct"] = (
    summary["speedup"] / summary["threads"] * 100
)

summary.to_csv(
    "results/openmp/median_results.csv",
    index=False
)

print("\nMedian benchmark results:")
print(summary.to_string(index=False))

print("\nSaved median results to results/openmp/median_results.csv")

# Overall average of per-image median execution times
overall = (
    summary.groupby(["method", "threads"], as_index=False)
    .agg(
        average_median_ms=("median_time_ms", "mean"),
        average_speedup=("speedup", "mean"),
        average_efficiency_pct=("efficiency_pct", "mean")
    )
)

overall.to_csv(
    "results/openmp/overall_summary.csv",
    index=False
)

print("\nOverall summary:")
print(overall.to_string(index=False))

print("\nSaved overall summary to results/openmp/overall_summary.csv")
PY

echo
echo "All reports generated successfully."
