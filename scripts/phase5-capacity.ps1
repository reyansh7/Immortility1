function Get-Phase5Reading {
    param([Parameter(Mandatory)][string]$NvidiaSmi)
    $start = New-Object System.Diagnostics.ProcessStartInfo
    $start.FileName = $NvidiaSmi
    $start.UseShellExecute = $false
    $start.CreateNoWindow = $true
    $start.RedirectStandardOutput = $true
    $start.Arguments = '--query-gpu=memory.used,memory.total,utilization.gpu --format=csv,noheader,nounits'
    $query = [Diagnostics.Process]::Start($start)
    try {
        if (!$query.WaitForExit(5000)) {
            if (!$query.HasExited) { Stop-Process -InputObject $query }
            throw 'GPU telemetry timeout'
        }
        if ($query.ExitCode) { throw 'GPU telemetry failed' }
        $gpu = $query.StandardOutput.ReadToEnd().Trim()
    } finally {
        $query.Dispose()
    }
    $ram = (Get-CimInstance Win32_OperatingSystem -OperationTimeoutSec 5).FreePhysicalMemory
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
        if ($reading.Ram -notmatch '^[0-9]+$' -or $reading.Gpu -isnot [string] -or
            $reading.Gpu -notmatch '^\s*(\d+),\s*(\d+),\s*(\d+)\s*$' -or
            [int]$Matches[2] -le 0 -or [int]$Matches[1] -gt [int]$Matches[2] -or
            [int]$Matches[3] -gt 100) {
            throw 'invalid resource sample'
        }
        if ([long]$reading.Ram -ge 3000000 -and [int]$Matches[1] -le 1600 -and [int]$Matches[3] -le 20) {
            return
        }
        if ($clock.Elapsed.TotalSeconds + $Interval -gt $Seconds) {
            throw 'insufficient idle resources'
        }
        Start-Sleep -Seconds $Interval
    } while ($true)
}
