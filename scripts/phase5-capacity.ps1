function Get-Phase5Reading {
    param([Parameter(Mandatory)][string]$NvidiaSmi, [ValidateRange(1,5)][int]$TimeoutSeconds = 5)
    $start = New-Object System.Diagnostics.ProcessStartInfo
    $start.FileName = $NvidiaSmi
    $start.UseShellExecute = $false
    $start.CreateNoWindow = $true
    $start.RedirectStandardOutput = $true
    $start.Arguments = '--query-gpu=memory.used,memory.total,utilization.gpu --format=csv,noheader,nounits'
    $query = [Diagnostics.Process]::Start($start)
    try {
        if (!$query.WaitForExit(1000 * $TimeoutSeconds)) {
            if (!$query.HasExited) { Stop-Process -InputObject $query }
            throw 'GPU telemetry timeout'
        }
        if ($query.ExitCode) { throw 'GPU telemetry failed' }
        $gpu = $query.StandardOutput.ReadToEnd().Trim()
    } finally {
        $query.Dispose()
    }
    $ram = (Get-CimInstance Win32_OperatingSystem -OperationTimeoutSec $TimeoutSeconds).FreePhysicalMemory
    @{Ram=$ram; Gpu=$gpu}
}

function Wait-Phase5Capacity {
    param(
        [Parameter(Mandatory)][scriptblock]$Sample,
        [ValidateRange(0,900)][int]$Seconds = 0,
        [ValidateRange(1,30)][int]$Interval = 5
    )
    $clock = [Diagnostics.Stopwatch]::StartNew()
    do {
        $reading = & $Sample
        if ($Seconds -and $clock.Elapsed.TotalSeconds -ge $Seconds) { throw 'capacity deadline exceeded' }
        $values = ConvertFrom-PhaseReading $reading
        if ($values.Ram -ge 3000000 -and $values.Used -le 1600 -and $values.Util -le 20) {
            return
        }
        if ($clock.Elapsed.TotalSeconds + $Interval -gt $Seconds) {
            throw 'insufficient idle resources'
        }
        Start-Sleep -Seconds $Interval
    } while ($true)
}

function Get-PhasePanel {
    param([Parameter(Mandatory)][string]$Panel)
    if ($Panel -cmatch '^p6(pilot|live|smoke|check|demo|rev)$') {
        return @{Arguments="-m benchmarks.p6_live $Panel"; Prefix="p6-$($Matches[1])"; Limit=7200; Monitor=$true}
    }
    $limit = @{baseline=540;reads=1920;pairs=720;cancel=240;stop=900}[$Panel]
    if (!$limit) { throw 'Invalid panel' }
    $argsText = if ($Panel -eq 'stop') {'-m benchmarks.p5_stop --live'} else {"-m benchmarks.p5_live $Panel"}
    @{Arguments=$argsText; Prefix="p5-$Panel"; Limit=$limit; Monitor=$false}
}

function ConvertFrom-PhaseReading {
    param([Parameter(Mandatory)][hashtable]$Reading)
    if ($Reading.Ram -notmatch '^[0-9]+$' -or $Reading.Gpu -isnot [string] -or
        $Reading.Gpu -notmatch '^\s*(\d+),\s*(\d+),\s*(\d+)\s*$' -or
        [int]$Matches[2] -le 0 -or [int]$Matches[1] -gt [int]$Matches[2] -or
        [int]$Matches[3] -gt 100) {
        throw 'invalid resource sample'
    }
    @{Ram=[long]$Reading.Ram; Used=[int]$Matches[1]; Total=[int]$Matches[2]; Util=[int]$Matches[3]}
}

function Get-Phase6Telemetry {
    param(
        [Parameter(Mandatory)][hashtable]$Reading,
        [Parameter(Mandatory)][hashtable]$State,
        [Parameter(Mandatory)][long]$Milliseconds
    )
    if ($Milliseconds - $State.Last -gt 5000) { throw 'stale resource sample' }
    $State.Last = $Milliseconds
    $values = ConvertFrom-PhaseReading $Reading
    if ($values.Ram -lt 1048576 -or ($values.Total - $values.Used) -lt 512) {
        if (!$State.ContainsKey('Since')) { $State.Since = $Milliseconds }
        if ($Milliseconds - $State.Since -ge 30000) { throw 'persistent resource pressure' }
    } else {
        $State.Remove('Since')
    }
    [Math]::Floor($Milliseconds / 1000),$values.Ram,$values.Used,$values.Total,$values.Util -join ','
}

function Start-PhaseChild {
    param(
        [Parameter(Mandatory)][string]$FilePath,
        [Parameter(Mandatory)][string]$ArgumentList,
        [Parameter(Mandatory)][string]$OutputBase
    )
    $child=Start-Process -FilePath $FilePath -ArgumentList $ArgumentList -WorkingDirectory "$PWD" -WindowStyle Hidden -PassThru -RedirectStandardOutput "$OutputBase.out.log" -RedirectStandardError "$OutputBase.err.log"
    # Windows PowerShell drops ExitCode for a redirected child unless its handle is held.
    $null=$child.Handle
    $child
}

function Add-Phase6Sample {
    param(
        [Parameter(Mandatory)][scriptblock]$Sample,
        [Parameter(Mandatory)][hashtable]$State,
        [Parameter(Mandatory)][scriptblock]$Now
    )
    try { $reading=& $Sample } catch {
        # One slow query is not lost telemetry while the last good sample is within 5 s.
        if ((& $Now) - $State.Last -gt 5000) { throw }
        return
    }
    Get-Phase6Telemetry -Reading $reading -State $State -Milliseconds (& $Now)
}
