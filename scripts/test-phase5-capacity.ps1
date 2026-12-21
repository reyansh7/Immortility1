$ErrorActionPreference = 'Stop'
. "$PSScriptRoot/phase5-capacity.ps1"
$script:count = 0
$sample = {
    $script:count++
    @{ Ram = $(if ($script:count -eq 1) { 2999999 } else { 3000000 })
       Gpu = '1600, 8188, 20' }
}
Wait-Phase5Capacity -Sample $sample -Seconds 5 -Interval 1
if ($script:count -ne 2) { throw 'Unexpected readiness decision' }
foreach ($gpu in '1601, 8188, 20','1600, 8188, 21','missing','','0, 0, 0','100, 99, 10') {
    $rejected = $false
    try { Wait-Phase5Capacity -Sample { @{ Ram = 3500000; Gpu = $gpu } } -Seconds 0 }
    catch { if ($_.Exception.Message -notin 'insufficient idle resources','invalid resource sample') { throw }; $rejected = $true }
    if (!$rejected) { throw 'Resource gate did not fail closed' }
}
$rejected = $false
try { Wait-Phase5Capacity -Sample { @{ Ram = 'invalid'; Gpu = '0, 8188, 0' } } }
catch { if ($_.Exception.Message -ne 'invalid resource sample') { throw }; $rejected = $true }
if (!$rejected) { throw 'Invalid RAM sample accepted' }
$rejected = $false
try {
    Wait-Phase5Capacity -Seconds 1 -Sample {
        Start-Sleep -Milliseconds 1100
        @{ Ram = 3500000; Gpu = '0, 8188, 0' }
    }
} catch { if ($_.Exception.Message -ne 'capacity deadline exceeded') { throw }; $rejected = $true }
if (!$rejected) { throw 'Late sample authorized a launch' }
foreach ($name in 'p6pilot','p6live','p6smoke','p6check','p6demo') {
    $plan = Get-PhasePanel -Panel $name
    if ($plan.Arguments -ne "-m benchmarks.p6_live $name" -or $plan.Limit -ne 7200 -or
        $plan.Prefix -ne ('p6-' + $name.Substring(2))) { throw 'Incorrect Phase 6 launch contract' }
}
if ((Get-PhasePanel -Panel 'stop').Arguments -ne '-m benchmarks.p5_stop --live' -or
    (Get-PhasePanel -Panel 'reads').Limit -ne 1920) { throw 'Phase 5 dispatch changed' }

$state = @{}
$normal = @{Ram=1048576; Gpu='7676, 8188, 100'}
$lowRam = @{Ram=1048575; Gpu='7676, 8188, 100'}
$lowGpu = @{Ram=1048576; Gpu='7677, 8188, 100'}
$row = Get-Phase6Telemetry -Reading $normal -State $state -Milliseconds 0
if ($row -ne '0,1048576,7676,8188,100' -or $state.ContainsKey('Since')) {
    throw 'Boundary sample was rejected'
}
$null = Get-Phase6Telemetry -Reading $lowRam -State $state -Milliseconds 3000
if ($state.Since -ne 3000) { throw 'Low RAM missed' }
$null = Get-Phase6Telemetry -Reading $normal -State $state -Milliseconds 6000
if ($state.ContainsKey('Since')) { throw 'Recovery did not clear pressure' }
foreach ($time in 10,15,20,25,30,35) {
    $null = Get-Phase6Telemetry -Reading $lowGpu -State $state -Milliseconds ($time*1000)
}
if ($state.Since -ne 10000) { throw 'Low GPU memory missed' }
foreach ($case in @(
    @{State=$state; Reading=$lowRam; Milliseconds=40000; Reason='persistent resource pressure'}
    @{State=@{Last=0}; Reading=$normal; Milliseconds=5001; Reason='stale resource sample'}
    @{State=@{}; Reading=@{Ram=1048576; Gpu='invalid'}; Milliseconds=0; Reason='invalid resource sample'}
)) {
    $rejected = $false
    try { $null = Get-Phase6Telemetry -State $case.State -Reading $case.Reading -Milliseconds $case.Milliseconds }
    catch { if ($_.Exception.Message -ne $case.Reason) { throw }; $rejected = $true }
    if (!$rejected) { throw "Expected $($case.Reason)" }
}
# One slow query is tolerated only while the last good sample is recent.
$monitor = @{Last=10000}
$slow = { throw 'GPU telemetry timeout' }
if ($null -ne (Add-Phase6Sample -Sample $slow -State $monitor -Now { 14000 })) { throw 'Invented a sample' }
$rejected = $false
try { $null = Add-Phase6Sample -Sample $slow -State $monitor -Now { 15001 } }
catch { if ($_.Exception.Message -ne 'GPU telemetry timeout') { throw }; $rejected = $true }
if (!$rejected) { throw 'Lost telemetry was accepted' }
$row = Add-Phase6Sample -Sample { $normal } -State $monitor -Now { 14500 }
if ($row -ne '14,1048576,7676,8188,100') { throw "Wrong sample row: $row" }

$revision = Get-PhasePanel -Panel 'p6rev'
if ($revision.Prefix -ne 'p6-rev' -or !$revision.Monitor) { throw 'The revision panel is not monitored' }

# A redirected child must still report how it ended.
$capture = Join-Path ([IO.Path]::GetTempPath()) "p6-child-$PID"
foreach ($code in 0,3) {
    $child = Start-PhaseChild -FilePath (Join-Path $PSHOME 'powershell.exe') `
        -ArgumentList "-NoProfile -Command exit $code" -OutputBase $capture
    if (!$child.WaitForExit(30000)) { throw 'Child did not end' }
    if ($child.ExitCode -ne $code) { throw "Lost exit code $code" }
}
Remove-Item -LiteralPath "$capture.out.log","$capture.err.log" -Confirm:$false
'Capacity checks passed'
