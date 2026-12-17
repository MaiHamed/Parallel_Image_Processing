
$images = [ordered]@{
    sd  = "images/sd.pgm"
    hd  = "images/hd.pgm"
    fhd = "images/fhd.pgm"
    "4k" = "images/4k.pgm"
    "8k" = "images/8k.pgm"
}

$threadCounts = @(1, 2, 4, 8)
$reps = 10
$warmups = 2

New-Item -ItemType Directory -Force results, tmp | Out-Null

$csv = "results/std_thread_results.csv"
"method,image,width,height,threads,rep,time_ms" |
    Set-Content $csv

foreach ($image in $images.Keys) {
    $input = $images[$image]

    foreach ($method in @("sequential", "std_thread")) {
        $counts = if ($method -eq "sequential") { @(1) } else { $threadCounts }

        foreach ($threads in $counts) {
            Write-Host "Running $method | $image | threads=$threads"

            for ($r = 1; $r -le ($warmups + $reps); $r++) {
                $output = "tmp/out.pgm"

                if ($method -eq "sequential") {
                    $lines = & .\bin\sequential.exe $input $output 2>&1
                } else {
                    $lines = & .\bin\std_thread.exe $input $output $threads 2>&1
                }

                if ($LASTEXITCODE -ne 0) {
                    throw "$method failed on $image"
                }

                $line = $lines | Select-Object -Last 1
                $parts = "$line" -split ','

                if ($parts.Count -ne 5) {
                    throw "Unexpected timing output: $line"
                }

                if ($r -gt $warmups) {
                    $record = "$method,$image,$($parts[1]),$($parts[2]),$threads,$($r - $warmups),$($parts[4])"
                    Add-Content $csv $record
                }
            }
        }
    }
}

Write-Host "Benchmark complete. Results saved to $csv"
