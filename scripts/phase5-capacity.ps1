function Wait-Phase5Capacity {
    param(
        [Parameter(Mandatory)][scriptblock]$Sample,
        [ValidateRange(0,900)][int]$Seconds = 0,
        [ValidateRange(1,30)][int]$Interval = 5
    )
    $clock = [Diagnostics.Stopwatch]::StartNew()
    do {
        $reading = & $Sample
        if ($reading.Ram -notmatch '^[0-9]+$' -or $reading.Gpu -isnot [string] -or
            $reading.Gpu -notmatch '^\s*(\d+),\s*(\d+),\s*(\d+)\s*$') {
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
