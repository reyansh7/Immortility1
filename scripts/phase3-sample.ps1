param([Parameter(Mandatory)][ValidateSet('cpu','gpu','voice','mock')][string]$Run)
$ErrorActionPreference = "Stop"
$root = Split-Path $PSScriptRoot -Parent
$out = Join-Path $root "benchmarks\results\p3-$Run-$([DateTime]::UtcNow.Ticks).csv"
$py = Join-Path $root ".venv\Scripts\python.exe"
$command = switch ($Run) {
    "voice" { $env:PYTHONPATH="$root\services\broker\src;$root\services\tts\src"; "scripts/voice-e2e-local.py" }
    "mock" { "-m benchmarks.performance" }
    default { "-m benchmarks.placement $Run" }
}
$proc = Start-Process $py -ArgumentList $command -WorkingDirectory $root -PassThru -WindowStyle Hidden -RedirectStandardOutput "$out.out" -RedirectStandardError "$out.err"
"at,cpu_pct,free_mb,gpu_pct,vram_mb,ollama_ws_mb" | Set-Content $out -Encoding ascii
while (-not $proc.HasExited) {
    $gpu = & nvidia-smi --query-gpu=utilization.gpu,memory.used --format=csv,noheader,nounits
    $cpu = (Get-CimInstance Win32_PerfFormattedData_PerfOS_Processor -Filter "Name='_Total'").PercentProcessorTime
    $free = (Get-CimInstance Win32_OperatingSystem).FreePhysicalMemory
    $ws = (Get-Process ollama -ErrorAction SilentlyContinue | Measure-Object WS -Sum).Sum
    "$([DateTime]::UtcNow.ToString('o')),$cpu,$([int]($free/1024)),$gpu,$([int]($ws/1MB))" | Add-Content $out -Encoding ascii
    Start-Sleep -Milliseconds 500
}
$out
Get-Content "$out.out" | Select-Object -Last 2
if ($proc.ExitCode) { Get-Content "$out.err" | Select-Object -Last 3 }
exit $proc.ExitCode
