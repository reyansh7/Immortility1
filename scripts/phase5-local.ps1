[CmdletBinding(DefaultParameterSetName='Run')]
param(
    [Parameter(Mandatory,ParameterSetName='Run')][ValidateSet('baseline','reads','pairs','cancel','stop','p6pilot','p6live','p6smoke','p6check','p6demo')][string]$Panel,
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
    $plan=Get-PhasePanel -Panel $Panel.ToLowerInvariant()
    $env:OLLAMA_NO_CLOUD='1'
    $env:OLLAMA_HOST='127.0.0.1:11439'
    $exe="$root\bin\ollama.exe"
    if(Get-NetTCPConnection -State Listen -LocalPort 11439,8642 -ErrorAction SilentlyContinue){throw 'port occupied'}
    $process=Start-Process -FilePath $exe -ArgumentList serve -PassThru -WindowStyle Hidden -RedirectStandardError "$PWD\benchmarks\results\$($plan.Prefix)-$launchId-server.log" -RedirectStandardOutput "$PWD\benchmarks\results\$($plan.Prefix)-$launchId-stdout.log"
     Start-Sleep 4
     if ($process.HasExited -or (Get-NetTCPConnection -State Listen -LocalPort 11439).OwningProcess -ne $process.Id) {throw 'listener mismatch'}

    $stamp=[DateTimeOffset]::UtcNow.ToUnixTimeMilliseconds()
    $base="$PWD/benchmarks/results/$($plan.Prefix)-$stamp"
    $nv=(Get-Command nvidia-smi.exe).Source
    [GC]::Collect()
    'utc,ram_kib,gpu_mib,total_mib,util_percent' | Set-Content "$base.preflight.csv"
    $initial=@{}
    $capacityClock=[Diagnostics.Stopwatch]::StartNew()
    Wait-Phase5Capacity -Seconds $WaitSeconds -Sample {
        $sampleData=Get-Phase5Reading -NvidiaSmi $nv
        $initial.Reading=$sampleData
        "$([DateTime]::UtcNow.ToString('s')),$($sampleData.Ram),$($sampleData.Gpu)" | Add-Content "$base.preflight.csv"
        $sampleData
    }
    if ($process.HasExited -or (Get-NetTCPConnection -State Listen -LocalPort 11439).OwningProcess -ne $process.Id) {throw 'listener mismatch'}
    if ($WaitSeconds -and $capacityClock.Elapsed.TotalSeconds -ge $WaitSeconds) {throw 'capacity deadline exceeded'}
    $telemetry="$base.csv"
    $header='elapsed,free_ram_kib,gpu_used_mib,gpu_total_mib,gpu_percent'
    $state=@{}
    $clock=[Diagnostics.Stopwatch]::StartNew()
    if ($plan.Monitor) {
        # Publish the first valid sample before the child can dispatch.
        $row=Get-Phase6Telemetry -Reading $initial.Reading -State $state -Milliseconds 0
        $null=New-Item -ItemType File -Path $telemetry
        @($header,$row) | Set-Content -LiteralPath $telemetry -Encoding ascii
    }
    $previousTelemetry=$env:IMMORTILITY_P6_TELEMETRY
    try {
        if ($plan.Monitor) { $env:IMMORTILITY_P6_TELEMETRY=$telemetry }
        $child=Start-Process -FilePath $py -ArgumentList $plan.Arguments -WorkingDirectory "$PWD" -WindowStyle Hidden -PassThru -RedirectStandardOutput "$base.out.log" -RedirectStandardError "$base.err.log"
    } finally {
        if ($plan.Monitor) { $env:IMMORTILITY_P6_TELEMETRY=$previousTelemetry }
    }
    if ($plan.Monitor) {
        try {
            # Allow two seconds for queries and one second for scheduling overhead.
            while (!$child.WaitForExit(2000)) {
                if ($clock.Elapsed.TotalSeconds -ge $plan.Limit) { throw 'elapsed deadline' }
                $reading=Get-Phase5Reading -NvidiaSmi $nv -TimeoutSeconds 1
                $row=Get-Phase6Telemetry -Reading $reading -State $state -Milliseconds $clock.ElapsedMilliseconds
                $row | Add-Content -LiteralPath $telemetry -Encoding ascii
            }
            if ($clock.Elapsed.TotalSeconds -ge $plan.Limit) { throw 'elapsed deadline' }
        } catch {
            # The child cancels its active task and verifies cleanup before exit.
            'cancel' | Set-Content -LiteralPath "$telemetry.stop" -Encoding ascii
            $null=$child.WaitForExit(30000)
            throw
        }
    } else {
        $header | Set-Content -LiteralPath $telemetry
        while (!$child.HasExited) {
            $t=[int]$clock.Elapsed.TotalSeconds
            if ($t -gt $plan.Limit) { throw 'elapsed deadline' }
            $reading=Get-Phase5Reading -NvidiaSmi $nv
            "$t,$($reading.Ram),$($reading.Gpu)" | Add-Content -LiteralPath $telemetry
            $null=$child.WaitForExit(5000)
        }
    }

    $child.WaitForExit()
    $base
    Get-Content "$base.out.log" -Tail 5 | ForEach-Object {$_.Substring(0,[Math]::Min($_.Length,220))}
    if ($child.ExitCode -ne 0){Get-Content "$base.err.log" -Tail 12;throw 'capture interrupted'}


} finally {
     if ($child -and !$child.HasExited) {Stop-Process -InputObject $child; $null=$child.WaitForExit(5000)}
    if ($process -and !$process.HasExited) {
        Stop-Process -InputObject $process
        $null=$process.WaitForExit(5000)
    }
    foreach ($lock in $locks) { $lock.Dispose() }
}
