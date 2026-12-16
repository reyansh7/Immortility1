<#
Real-window test for "Explain this" (D24) on a canary build.

Drives the packaged Tauri window with UI Automation: clicks "Explain this", points at
text inside Immortility's OWN window (never another app), confirms the preview, and checks
in the canary DB (read-only probe) that the turn ran on the local model with no cloud
usage, no tools and no new memory. Then relaunches in cloud mode and checks the button
is disabled. Refuses to run unless the PC has been idle (no keyboard/mouse) for
-IdleSeconds, restores the cursor, and only stops the process it started.
The production data dir is never written; the canary dir is a copy.
#>
param(
    [Parameter(Mandatory = $true)][string]$Exe,
    [string]$Source = "$env:LOCALAPPDATA\Immortility\canary-0232-m15",
    [string]$Canary = "$env:LOCALAPPDATA\Immortility\canary-explain-m2",
    [string]$Python = "",
    [ValidateRange(90, 86400)][int]$IdleSeconds = 90,
    [string]$Out = ""
)
$ErrorActionPreference = "Stop"
if (-not $Python) { $Python = Join-Path (Split-Path $PSScriptRoot -Parent) ".venv\Scripts\python.exe" }
Add-Type -AssemblyName UIAutomationClient
Add-Type -AssemblyName UIAutomationTypes
Add-Type -AssemblyName System.Windows.Forms
if (-not ("ImmExplainInput" -as [type])) {
    Add-Type @"
using System;
using System.Text;
using System.Runtime.InteropServices;
public static class ImmExplainInput {
    [StructLayout(LayoutKind.Sequential)] struct LASTINPUTINFO { public uint cbSize; public uint dwTime; }
    [DllImport("user32.dll")] static extern bool GetLastInputInfo(ref LASTINPUTINFO info);
    [DllImport("kernel32.dll")] static extern uint GetTickCount();
    [DllImport("user32.dll")] public static extern bool SetCursorPos(int x, int y);
    [DllImport("user32.dll")] public static extern bool SetProcessDpiAwarenessContext(IntPtr value);
    public static uint LastInputTick() {
        LASTINPUTINFO i = new LASTINPUTINFO(); i.cbSize = (uint)Marshal.SizeOf(i);
        if (!GetLastInputInfo(ref i)) throw new System.InvalidOperationException("Cannot verify desktop input.");
        return i.dwTime;
    }
    public static double IdleSeconds() { return (GetTickCount() - LastInputTick()) / 1000.0; }
}
"@
}
# Per-monitor DPI aware (like the reader worker), so UIA rectangles and SetCursorPos use the
# same physical pixels on a scaled display.
try { [void][ImmExplainInput]::SetProcessDpiAwarenessContext([IntPtr](-4)) } catch { }
$AE = [System.Windows.Automation.AutomationElement]
$Scope = [System.Windows.Automation.TreeScope]
$root = $AE::RootElement
$class = New-Object System.Windows.Automation.PropertyCondition($AE::ClassNameProperty, "Tauri Window")
$probe = Join-Path $PSScriptRoot "explain-window-probe.py"
$production = "$env:LOCALAPPDATA\Immortility"
function Test-ExplainProfile($path, $parent) {
    $full = [IO.Path]::GetFullPath($path).TrimEnd('\')
    return [IO.Path]::GetDirectoryName($full) -eq $parent -and
        [IO.Path]::GetFileName($full) -match '^canary-explain-[A-Za-z0-9_-]+$'
}
if (-not (Test-ExplainProfile $Canary $production) -or (Test-Path -LiteralPath $Canary)) {
    throw "A fresh canary-explain- profile under the Immortility data directory is required."
}
$report = [ordered]@{
    test = "explain-this real window (D24)"; executable = $Exe
    exe_sha256 = (Get-FileHash -Algorithm SHA256 -LiteralPath $Exe).Hash; canary = $Canary
    inference = "live local model (Ollama loopback); no cloud"; started = (Get-Date).ToString("o")
    checks = [ordered]@{}; outside_input = @()
}
function Check($name, $ok, $detail) { $report.checks[$name] = [ordered]@{ pass = [bool]$ok; detail = $detail } }

# Preflight: idle, nothing else running.
$idle = [ImmExplainInput]::IdleSeconds()
$report.preflight = [ordered]@{
    idle_seconds = [math]::Floor($idle * 10) / 10
    desktop_running = [bool](Get-Process immortility-desktop -ErrorAction SilentlyContinue)
}
if ($report.preflight.desktop_running) { throw "An Immortility window is already open." }
if ($idle -lt $IdleSeconds) {
    throw "BLOCKED: the PC was used $($report.preflight.idle_seconds)s ago (needs $IdleSeconds s idle). Not moving the pointer."
}
$tick0 = [ImmExplainInput]::LastInputTick()

# Canary copy (never the production dir); local model opted in for this dir only.
if (-not (Test-Path -LiteralPath $Canary)) {
    New-Item -ItemType Directory -Path $Canary | Out-Null
    Get-ChildItem -LiteralPath $Source -Force | Where-Object { $_.Name -notlike "*.log*" -and $_.Name -notlike "*.lock" -and $_.Name -ne "window-suite.json" } |
        ForEach-Object { Copy-Item -LiteralPath $_.FullName -Destination $Canary -Recurse -Force }
}
# Live local model only: this copy must not carry the simulated fixture or the gateway flag.
foreach ($f in "simulated-inference.json", "hermes-gateway.json") {
    $p = Join-Path $Canary $f; if (Test-Path -LiteralPath $p) { Remove-Item -LiteralPath $p }
}
Set-Content -LiteralPath (Join-Path $Canary "local-model.json") -Value '{"enabled": true}' -Encoding ascii
$db = Join-Path $Canary "state.sqlite3"
function Set-Mode($mode) {
    $code = "import sqlite3,sys,json; c=sqlite3.connect(sys.argv[1]); c.execute('CREATE TABLE IF NOT EXISTS model_preferences(id INTEGER PRIMARY KEY CHECK(id=1), body TEXT NOT NULL)'); c.execute('INSERT INTO model_preferences VALUES(1,?) ON CONFLICT(id) DO UPDATE SET body=excluded.body',(json.dumps({'mode':sys.argv[2],'route_id':None}),)); c.commit()"
    & $Python -c $code $db $mode
}
function Probe { return (& $Python $probe --db $db | ConvertFrom-Json) }

$script:proc = $null
function Window {
    if (-not $script:proc -or $script:proc.HasExited) { return $null }
    $owner = New-Object System.Windows.Automation.PropertyCondition($AE::ProcessIdProperty, $script:proc.Id)
    $match = New-Object System.Windows.Automation.AndCondition($class, $owner)
    return $root.FindFirst($Scope::Children, $match)
}
function Find-Named($name) {
    $w = Window; if (-not $w) { return $null }
    return $w.FindFirst($Scope::Descendants, (New-Object System.Windows.Automation.PropertyCondition($AE::NameProperty, $name)))
}
function Invoke($el) { $el.GetCurrentPattern([System.Windows.Automation.InvokePattern]::Pattern).Invoke() }
function Launch {
    $psi = New-Object System.Diagnostics.ProcessStartInfo
    $psi.FileName = $Exe; $psi.UseShellExecute = $false
    $psi.EnvironmentVariables["IMMORTILITY_CANARY_DATA"] = $Canary
    if ($psi.EnvironmentVariables.ContainsKey("WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS")) { $psi.EnvironmentVariables.Remove("WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS") }
    $t0 = Get-Date
    $script:proc = [System.Diagnostics.Process]::Start($psi)
    $deadline = (Get-Date).AddSeconds(120)
    while ((Get-Date) -lt $deadline) {
        if ($script:proc.HasExited) { throw "Desktop exited early ($($script:proc.ExitCode))." }
        if (Find-Named "Message") { break }
        $open = Find-Named "Open quick chat"; if ($open) { Invoke $open }
        Start-Sleep -Milliseconds 500
    }
    $button = $null
    while ((Get-Date) -lt $deadline) {
        $button = Find-Named "Explain this"
        if ($button -and ((Find-Named "Ready") -or $button.Current.IsEnabled)) { break }
        Start-Sleep -Milliseconds 500
    }
    Start-Sleep -Seconds 2
    return [ordered]@{ pid = $script:proc.Id; window_ms = [math]::Round(((Get-Date) - $t0).TotalMilliseconds) }
}
function Close-Started {
    if (-not $script:proc -or $script:proc.HasExited) { return }
    $started = $script:proc.StartTime
    $kids = @(Get-CimInstance Win32_Process | Where-Object { $_.ParentProcessId -eq $script:proc.Id -and $_.CreationDate -ge $started })
    [void]$script:proc.CloseMainWindow()
    if (-not $script:proc.WaitForExit(15000)) { Stop-Process -Id $script:proc.Id -Force }
    Start-Sleep -Seconds 3
    foreach ($k in $kids) { if (Get-Process -Id $k.ProcessId -ErrorAction SilentlyContinue) { Stop-Process -Id $k.ProcessId -Force } }
}
function Outside-Input($where, $grace) {
    $tick = [ImmExplainInput]::LastInputTick()
    if ($tick -ne $script:lastTick) {
        $script:lastTick = $tick
        if ((Get-Date) -gt $grace) { $report.outside_input += [ordered]@{ at = (Get-Date).ToString("o"); where = $where }; return $true }
    }
    return $false
}

$cursor = [System.Windows.Forms.Cursor]::Position
$report.cursor_before = "$($cursor.X),$($cursor.Y)"
try {
    # Phase 1: local model selected -> full flow.
    Set-Mode "local_qwen"
    $before = Probe
    $report.launch_local = Launch
    $button = Find-Named "Explain this"
    Check "button_enabled_local" ($button -and $button.Current.IsEnabled) "Explain this enabled with Local Qwen"

    if ([ImmExplainInput]::LastInputTick() -ne $tick0) { throw "BLOCKED: outside input before cancel test." }
    Invoke $button
    Start-Sleep -Milliseconds 350
    $cancel = Find-Named "Cancel"
    if (-not $cancel) { throw "No countdown cancellation button." }
    Invoke $cancel
    Start-Sleep -Seconds 5
    $button = Find-Named "Explain this"
    $cancelled = $button -and $button.Current.IsEnabled -and (Probe).counts.tasks -eq $before.counts.tasks
    Check "cancel_countdown" $cancelled "no model task after cancellation"
    if (-not $cancelled) { throw "BLOCKED: cancellation failed." }
    Set-Content -LiteralPath (Join-Path $Canary "screen-owner.pid") -Value $script:proc.Id -Encoding ascii

    # Target: a text element inside Immortility's own window.
    $w = Window; $wr = $w.Current.BoundingRectangle
    $textType = New-Object System.Windows.Automation.PropertyCondition($AE::ControlTypeProperty, [System.Windows.Automation.ControlType]::Text)
    # Prefer static UI text (the composer hint); chat bubbles scroll while the log settles.
    $target = $null
    foreach ($t in $w.FindAll($Scope::Descendants, $textType)) {
        $n = $t.Current.Name; $r = $t.Current.BoundingRectangle
        if ($t.Current.IsOffscreen -or $r.IsEmpty -or $r.Width -lt 40 -or $n -match "Explain|Point at") { continue }
        if ($r.Left -lt $wr.Left -or $r.Right -gt $wr.Right -or $r.Top -lt $wr.Top -or $r.Bottom -gt $wr.Bottom) { continue }
        # The composer hint is the bottom-most match (earlier Explain turns echo it in the log).
        if ($n -match "^Enter to send . Shift\+Enter for a new line$" -and (-not $target -or $r.Top -gt $target.Current.BoundingRectangle.Top)) { $target = $t; continue }
    }
    if (-not $target) { throw "No visible text element inside the Immortility window to point at." }
    function Aim {
        $tr = $target.Current.BoundingRectangle
        # Over the first word of the first line (a wrapped block's centre can be blank space).
        return @([int]($tr.Left + [math]::Min(20, $tr.Width / 4)), [int]($tr.Top + [math]::Min(9, $tr.Height / 2)))
    }
    $aim = Aim
    $report.target = [ordered]@{ name = $target.Current.Name; point = "$($aim[0]),$($aim[1])"; window = "$($wr.Left),$($wr.Top),$($wr.Width)x$($wr.Height)" }

    $script:lastTick = [ImmExplainInput]::LastInputTick()
    if ($script:lastTick -ne $tick0) { throw "BLOCKED: outside input before the pointer step." }
    $grace = (Get-Date).AddSeconds(6)
    Invoke $button
    Start-Sleep -Milliseconds 600   # the countdown line may shift the layout; re-aim
    $aim = Aim; $report.target.point_after_layout = "$($aim[0]),$($aim[1])"
    [void][ImmExplainInput]::SetCursorPos($aim[0], $aim[1])
    $t1 = Get-Date
    $dialog = $null
    while (((Get-Date) - $t1).TotalSeconds -lt 30 -and -not $dialog) { Start-Sleep -Milliseconds 250; $dialog = Find-Named "Explain this text?" }
    [void][ImmExplainInput]::SetCursorPos($cursor.X, $cursor.Y)
    $report.read_ms = [math]::Round(((Get-Date) - $t1).TotalMilliseconds)
    if (-not $dialog) {
        $msg = @($w.FindAll($Scope::Descendants, $textType) | ForEach-Object { $_.Current.Name } | Where-Object { $_ -match "readable|protected|fail|nothing" })
        throw "No preview appeared. UI says: $($msg -join ' | ')"
    }
    [void](Outside-Input "pointer-step" $grace)
    $preview = @($dialog.FindAll($Scope::Descendants, [System.Windows.Automation.Condition]::TrueCondition) | ForEach-Object { $_.Current.Name } | Where-Object { $_ }) -join " | "
    if (-not $preview.Contains($report.target.name) -or $preview -notlike "*stays on this PC*" -or $report.outside_input.Count) {
        throw "BLOCKED: expected only the canary composer hint with a local preview and no interference."
    }
    $report.preview = $preview
    $word = ($report.target.name -split "\s+" | Where-Object { $_.Length -ge 4 } | Select-Object -First 1)
    Check "preview_shows_pointed_text" ($preview -like "*$word*") "preview contains '$word'"
    Check "preview_says_local" ($preview -like "*stays on this PC*") "label present"

    $explain = $dialog.FindFirst($Scope::Descendants, (New-Object System.Windows.Automation.PropertyCondition($AE::NameProperty, "Explain")))
    $t2 = Get-Date
    Remove-Item -LiteralPath (Join-Path $Canary "screen-owner.pid")
    Invoke $explain
    $task = $null
    while (((Get-Date) - $t2).TotalSeconds -lt 120) {
        $p = Probe
        if ($p.screen_task -and $p.screen_task.status -in @("succeeded", "failed", "blocked", "cancelled")) { $task = $p; break }
        Start-Sleep -Milliseconds 500
    }
    $report.answer_ms = [math]::Round(((Get-Date) - $t2).TotalMilliseconds)
    if (-not $task) { throw "The screen task did not finish in 120 s." }
    $report.screen_task = $task.screen_task
    $answer = $task.screen_task.answer
    Check "answer_explains_shortcuts" ($answer -match "Enter.{0,80}send" -and $answer -match "Shift.{0,80}(new line|newline|line break)") "Enter sends and Shift+Enter inserts a line"
    $report.counts_before = $before.counts; $report.counts_after = $task.counts
    Check "task_succeeded" ($task.screen_task.status -eq "succeeded") $task.screen_task.status
    Check "local_model" ("$($task.screen_task.model)" -match "qwen|local|ollama") "$($task.screen_task.model)"
    # Every model call is metered, local ones too; none may be on a non-local provider.
    Check "no_cloud_usage" ($task.screen_task.cloud_usage_calls -eq 0) ("by provider: " + ($task.screen_task.usage_by_provider | ConvertTo-Json -Compress))
    Check "no_tools" ($task.screen_task.tool_events -eq 0) "$($task.screen_task.tool_events) tool events"
    Check "no_memory_written" ($task.counts.memory_items -eq $before.counts.memory_items -and $task.counts.confirmed_facts -eq $before.counts.confirmed_facts) "memory $($before.counts.memory_items) -> $($task.counts.memory_items)"
    Check "personal" ($task.screen_task.privacy -eq "personal") $task.screen_task.privacy
    Close-Started

    # Phase 2: cloud mode -> the button must be disabled (no read, no request).
    Set-Mode "auto_cloud"
    $report.launch_cloud = Launch
    $b2 = Find-Named "Explain this"
    Check "button_disabled_cloud" ($b2 -and -not $b2.Current.IsEnabled) "help text: $($b2.Current.HelpText)"
    Close-Started
} finally {
    [void][ImmExplainInput]::SetCursorPos($cursor.X, $cursor.Y)
    Close-Started
    $marker = Join-Path $Canary "screen-owner.pid"
    if (Test-Path -LiteralPath $marker) { Remove-Item -LiteralPath $marker }
    try { Set-Mode "local_qwen" } catch { }
    $report.finished = (Get-Date).ToString("o")
    $report.passed = @($report.checks.Values | Where-Object { $_.pass }).Count
    $report.total = $report.checks.Count
    $report.attended = $report.outside_input.Count -gt 0
    $json = $report | ConvertTo-Json -Depth 8
    if ($Out) { Set-Content -LiteralPath $Out -Value $json -Encoding utf8 }
    $json
}
