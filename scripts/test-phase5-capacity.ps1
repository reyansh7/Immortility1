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
'Capacity checks passed'
