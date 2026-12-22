#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")/.."

DATASET="datasets/DIV2K/PGM"
OUTDIR="results/openmp"
CSV="$OUTDIR/benchmark.csv"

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

    echo "[$count/50] Processing $image"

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
echo "Results saved to $CSV"
