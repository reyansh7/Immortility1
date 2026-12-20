[CmdletBinding(DefaultParameterSetName='Run')]
param(
    [Parameter(Mandatory,ParameterSetName='Run')][ValidateSet('baseline','reads','pairs','cancel','stop')][string]$Panel,
    [Parameter(Mandatory,ParameterSetName='Run')][string]$Python,
    [Parameter(ParameterSetName='Run')][ValidateRange(0,900)][int]$WaitSeconds=0,
    [Parameter(Mandatory,ParameterSetName='Verify')][switch]$VerifyOnly
)
$ErrorActionPreference='Stop'
. "$PSScriptRoot/phase5-capacity.ps1"
if ((Resolve-Path .).Path -ne (Split-Path $PSScriptRoot -Parent)) { throw 'Run at the worktree root' }

function Assert-LocalDirectory([string]$Path) {
    $item=Get-Item -LiteralPath $Path -Force
    if (!$item.PSIsContainer -or ($item.Attributes -band [IO.FileAttributes]::ReparsePoint)) {
        throw "Expected a real directory: $Path"
    }
}

function Assert-OllamaDistribution([string]$Root, [System.Collections.Generic.List[IO.Stream]]$Locks) {
    Add-Type -AssemblyName System.IO.Compression
    Assert-LocalDirectory $Root
    $bin="$Root\bin"
    Assert-LocalDirectory $bin
    $archive=[IO.File]::OpenRead("$Root\ollama.zip")
    try {
        $pin='8c07d3b7cdc20d8d5a5e129b44f2001e1bd55a06623c448ddcfa91673103f0a8'
        if ((Get-FileHash -InputStream $archive -Algorithm SHA256).Hash -ne $pin) { throw 'Archive mismatched' }
        $archive.Position=0
        $zip=[IO.Compression.ZipArchive]::new($archive,[IO.Compression.ZipArchiveMode]::Read)
        try {
            $expected=@{}
            foreach ($entry in $zip.Entries) {
                if ($entry.Name) { $expected.Add($entry.FullName,$entry) }
            }
            $pending=[System.Collections.Generic.Stack[string]]::new()
            $pending.Push($bin)
            while ($pending.Count) {
                foreach ($item in Get-ChildItem -LiteralPath $pending.Pop() -Force) {
                    if ($item.Attributes -band [IO.FileAttributes]::ReparsePoint) { throw 'Redirected runtime path' }
                    if ($item.PSIsContainer) {
                        $pending.Push($item.FullName)
                        continue
                    }
                    $name=$item.FullName.Substring($bin.Length+1).Replace('\','/')
                    $entry=$expected[$name]
                    if (!$entry -or $entry.Length -ne $item.Length) { throw "Unexpected runtime file: $name" }
                    # Keep the validated files open without write/delete sharing until shutdown.
                    $file=[IO.File]::OpenRead($item.FullName)
                    $Locks.Add($file)
                    $source=$entry.Open()
                    try {
                        if ((Get-FileHash -InputStream $file -Algorithm SHA256).Hash -ne
                            (Get-FileHash -InputStream $source -Algorithm SHA256).Hash) {
                            throw "Runtime file mismatched: $name"
                        }
                    } finally { $source.Dispose() }
                    $expected.Remove($name)
                }
            }
            if ($expected.Count) { throw 'Incomplete runtime distribution' }
        } finally { $zip.Dispose() }
    } finally { $archive.Dispose() }
}

$root="$env:TEMP\immortility-ollama-p3-04022"
$locks=[System.Collections.Generic.List[IO.Stream]]::new()
$process=$null
$child=$null
try {
    Assert-OllamaDistribution $root $locks
    Assert-LocalDirectory "$PWD\benchmarks"
    $results="$PWD\benchmarks\results"
    $null=[IO.Directory]::CreateDirectory($results)
    Assert-LocalDirectory $results
    git check-ignore --quiet -- benchmarks/results/
    if ($LASTEXITCODE) { throw 'Benchmark results directory must be git-ignored' }
    if ($PSCmdlet.ParameterSetName -eq 'Verify') {
        "Verified $($locks.Count) files against pinned archive and checked results directory"
        return
    }

    $py=(Resolve-Path -LiteralPath $Python).Path
    $env:PYTHONPATH="$PWD\services\broker\src;$PWD\services\tts\src"
    $env:PYTHONDONTWRITEBYTECODE='1'
    & $py -c "import importlib.util as u; assert u.find_spec('immortility_broker') and u.find_spec('benchmarks')"
    if ($LASTEXITCODE) { throw 'Missing local source paths' }
    $launchId=[DateTimeOffset]::UtcNow.ToUnixTimeMilliseconds()
    $arguments=if ($Panel -eq 'stop') {'-m benchmarks.p5_stop --live'} else {"-m benchmarks.p5_live $Panel"}
    $limit=@{baseline=540;reads=1920;pairs=720;cancel=240;stop=900}[$Panel]
    $env:OLLAMA_NO_CLOUD='1'
    $env:OLLAMA_HOST='127.0.0.1:11439'
    $exe="$root\bin\ollama.exe"
    if(Get-NetTCPConnection -State Listen -LocalPort 11439,8642 -ErrorAction SilentlyContinue){throw 'port occupied'}
    $process=Start-Process -FilePath $exe -ArgumentList serve -PassThru -WindowStyle Hidden -RedirectStandardError "$PWD\benchmarks\results\p5-$Panel-$launchId-server.log" -RedirectStandardOutput "$PWD\benchmarks\results\p5-$Panel-$launchId-stdout.log"
     Start-Sleep 4
     if ($process.HasExited -or (Get-NetTCPConnection -State Listen -LocalPort 11439).OwningProcess -ne $process.Id) {throw 'listener mismatch'}

    $stamp=[DateTimeOffset]::UtcNow.ToUnixTimeMilliseconds()
    $base="$PWD/benchmarks/results/p5-$Panel-$stamp"
    $nv=(Get-Command nvidia-smi.exe).Source
    [GC]::Collect()
    'utc,ram_kib,gpu_mib,total_mib,util_percent' | Set-Content "$base.preflight.csv"
    Wait-Phase5Capacity -Seconds $WaitSeconds -Sample {
        $gpu=& $nv --query-gpu=memory.used,memory.total,utilization.gpu --format=csv,noheader,nounits
        if ($LASTEXITCODE) {throw 'GPU telemetry failed'}
        $ram=(Get-CimInstance Win32_OperatingSystem).FreePhysicalMemory
        "$([DateTime]::UtcNow.ToString('s')),$ram,$gpu" | Add-Content "$base.preflight.csv"
        @{Ram=$ram; Gpu=$gpu}
    }
    if ($process.HasExited -or (Get-NetTCPConnection -State Listen -LocalPort 11439).OwningProcess -ne $process.Id) {throw 'listener mismatch'}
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
    if ($process -and !$process.HasExited) {
        Stop-Process -InputObject $process
        $null=$process.WaitForExit(5000)
    }
    foreach ($lock in $locks) { $lock.Dispose() }
}
