# Windows diagnostic for the 8K case. Run from the repository root after make gcc_auto tools.
$ErrorActionPreference = 'Stop'
$work = New-Item -ItemType Directory -Path (Join-Path (Resolve-Path bin) ([guid]::NewGuid().ToString()))
$source = Join-Path $work.FullName 'in.pgm'
$output = Join-Path $work.FullName 'out.pgm'
try {
    & ./bin/gen_image.exe 7680 4320 $source
    if ($LASTEXITCODE -ne 0) { throw 'Image generation failed' }
    $rows = foreach ($name in 'gcc_auto_8','gcc_hinted_8','gcc_rows_8') {
        $info = [Diagnostics.ProcessStartInfo]::new((Resolve-Path "bin/$name.exe").Path)
        $info.UseShellExecute = $false
        $info.CreateNoWindow = $true
        $info.RedirectStandardOutput = $true
        $info.Arguments = '"{0}" "{1}"' -f $source,$output
        $process = [Diagnostics.Process]::Start($info)
        $peak = 0
        while (-not $process.WaitForExit(2)) {
            $process.Refresh()
            $peak = [Math]::Max($peak, $process.Threads.Count)
        }
        if ($process.ExitCode -ne 0) { throw "$name failed" }
        $wall = ($process.ExitTime - $process.StartTime).TotalMilliseconds
        $cpu = $process.TotalProcessorTime.TotalMilliseconds
        [pscustomobject]@{
            program = $name
            peak_sampled_threads = $peak
            process_wall_ms = [Math]::Round($wall, 3)
            process_cpu_ms = $cpu
            cpu_over_wall = [Math]::Round($cpu / $wall, 2)
        }
        $process.Dispose()
    }
    New-Item -ItemType Directory -Force -Path results/gcc_auto/combined | Out-Null
    $rows | Export-Csv results/gcc_auto/combined/runtime.csv -NoTypeInformation
    $rows
} finally {
    Remove-Item -LiteralPath $source,$output -ErrorAction SilentlyContinue
    Remove-Item -LiteralPath $work.FullName
}
