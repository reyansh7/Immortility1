# Run one preregistered study on the existing verified portable CUDA distribution.
param(
    [Parameter(Mandatory)][ValidateSet('baseline','reads','cancel','stop')][string]$Panel,
    [Parameter(Mandatory)][string]$Python
)
$py=(Resolve-Path -LiteralPath $Python).Path
if ((Resolve-Path .).Path -ne (Split-Path $PSScriptRoot -Parent)) { throw 'Run at the worktree root' }
$env:PYTHONPATH="$PWD\services\broker\src;$PWD\services\tts\src"
$env:PYTHONDONTWRITEBYTECODE='1'
& $py -c "import importlib.util as u; assert u.find_spec('immortility_broker') and u.find_spec('benchmarks')"
if ($LASTEXITCODE) { throw 'Missing local source paths' }
$launchId=[DateTimeOffset]::UtcNow.ToUnixTimeMilliseconds()
$arguments=if ($Panel -eq 'stop') {'-m benchmarks.p5_stop --live'} else {"-m benchmarks.p5_live $Panel"}
$limit=@{baseline=540;reads=1920;cancel=240;stop=900}[$Panel]
$ErrorActionPreference='Stop'
$root="$env:TEMP\immortility-ollama-p3-04022"
$env:OLLAMA_NO_CLOUD='1'
$env:OLLAMA_HOST='127.0.0.1:11439'
$exe="$root\bin\ollama.exe"

if((Get-FileHash "$root\ollama.zip" -Algorithm SHA256).Hash.ToLowerInvariant() -ne '8c07d3b7cdc20d8d5a5e129b44f2001e1bd55a06623c448ddcfa91673103f0a8'){throw 'Archive mismatched'}
if(Get-NetTCPConnection -State Listen -LocalPort 11439,8642 -ErrorAction SilentlyContinue){throw 'port occupied'}
$process=Start-Process -FilePath $exe -ArgumentList serve -PassThru -WindowStyle Hidden -RedirectStandardError "$PWD\benchmarks\results\p5-$Panel-$launchId-server.log" -RedirectStandardOutput "$PWD\benchmarks\results\p5-$Panel-$launchId-stdout.log"
$child=$null
try {
     Start-Sleep 4
     if ($process.HasExited -or (Get-NetTCPConnection -State Listen -LocalPort 11439).OwningProcess -ne $process.Id) {throw 'listener mismatch'}

    $stamp=[DateTimeOffset]::UtcNow.ToUnixTimeMilliseconds()
    $base="$PWD/benchmarks/results/p5-$Panel-$stamp"
    $os=Get-CimInstance Win32_OperatingSystem
    $nv=(Get-Command nvidia-smi.exe).Source
    $gpu=& $nv --query-gpu=memory.used,memory.total,utilization.gpu --format=csv,noheader,nounits
    if ($os.FreePhysicalMemory -lt 3000000 -or [int]($gpu.Split(',')[0]) -gt 1600 -or [int]($gpu.Split(',')[2]) -gt 20){throw 'insufficient idle resources'}
    $child=Start-Process -FilePath $py -ArgumentList $arguments -WorkingDirectory "$PWD" -WindowStyle Hidden -PassThru -RedirectStandardOutput "$base.out.log" -RedirectStandardError "$base.err.log"
    $started=Get-Date
    "elapsed,free_ram_kib,gpu_used_mib,gpu_total_mib,gpu_percent"|Set-Content "$base.csv"
    while(!$child.HasExited){
     $t=[int]((Get-Date)-$started).TotalSeconds
     if ($t -gt $limit){if (!$child.HasExited ){ Stop-Process -InputObject $child }
    throw 'elapsed deadline'}
     $ram=(Get-CimInstance Win32_OperatingSystem).FreePhysicalMemory
     $gpu=& $nv --query-gpu=memory.used,memory.total,utilization.gpu --format=csv,noheader,nounits
     "$t,$ram,$gpu"|Add-Content "$base.csv"
     $null=$child.WaitForExit(5000)
}
    $child.WaitForExit()
    $base
    Get-Content "$base.out.log" -Tail 5 | ForEach-Object {$_.Substring(0,[Math]::Min($_.Length,220))}
    if ($child.ExitCode -ne 0){Get-Content "$base.err.log" -Tail 12;throw 'capture interrupted'}


} finally {
     if ($child -and !$child.HasExited) {Stop-Process -InputObject $child}
     if (!$process.HasExited){ Stop-Process -InputObject $process
    $null=$process.WaitForExit(5000) }
}
