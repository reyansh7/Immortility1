# Offline guard regression tests. No desktop process, UI query or input is needed.
$ErrorActionPreference = "Stop"
foreach ($scriptName in "desktop-window-suite.ps1", "explain-window-test.ps1") {
    $errors = $null
    $ast = [System.Management.Automation.Language.Parser]::ParseFile(
        (Join-Path $PSScriptRoot $scriptName), [ref]$null, [ref]$errors
    )
    if ($errors.Count) { throw $errors[0] }
    if ($scriptName -eq "desktop-window-suite.ps1") {
        $function = $ast.Find({
            param($node)
            $node -is [System.Management.Automation.Language.FunctionDefinitionAst] -and
                $node.Name -eq "Test-CanaryRelease"
        }, $false)
        if (-not $function) { throw "Missing release check." }
        $check = $function.Body.GetScriptBlock()
        function Test-Verdict($passed, $count, $unattended, $orphans, $listener) {
            return & $check
        }
        if (-not (Test-Verdict 18 18 $true 0 $null)) { throw "Clean run rejected." }
        if (Test-Verdict 18 18 $false 0 $null) { throw "Outside input accepted." }
        if (Test-Verdict 17 17 $true 0 $null) { throw "Incomplete run accepted." }
        if (Test-Verdict 16 18 $true 0 $null) { throw "Failure accepted." }
        if (Test-Verdict 18 18 $true 1 $null) { throw "Orphan accepted." }
        if (Test-Verdict 18 18 $true 0 123) { throw "Listener accepted." }
    }
}
Write-Output "Both scripts parse. Six release checks passed."
