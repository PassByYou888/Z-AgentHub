# Run system diagnostics and save a redacted local report.
param(
    [switch]$NoPause,
    [switch]$Json
)

. (Join-Path $PSScriptRoot '_common.ps1')

$code = 0
$reportPath = ''
try {
    try { chcp 65001 | Out-Null } catch { }
    try { [Console]::OutputEncoding = New-Object System.Text.UTF8Encoding($false) } catch { }
    $Host.UI.RawUI.WindowTitle = 'Z-AgentHub 系统诊断'

    $AppRoot = Get-ZahAppRoot -ScriptDir $PSScriptRoot
    $python = Get-ZahPythonExe -AppRoot $AppRoot
    $setup = Join-Path $AppRoot 'src\hub_setup.py'
    $configPath = Join-Path $AppRoot 'z_agenthub.json'
    $DataRoot = Get-ZahDataRoot
    $reportsDir = Join-Path $DataRoot 'reports'
    New-Item -ItemType Directory -Force -Path $reportsDir | Out-Null
    $stamp = (Get-Date).ToString('yyyyMMdd-HHmmss')
    $reportPath = Join-Path $reportsDir ("doctor-$stamp.txt")

    $args = @('-X', 'utf8', $setup, 'doctor', '--config', $configPath)
    if ($Json) { $args += '--json' }
    $output = & $python @args 2>&1
    $code = $LASTEXITCODE
    $text = ($output | ForEach-Object { "$_" }) -join "`r`n"
    $utf8 = New-Object System.Text.UTF8Encoding($false)
    [System.IO.File]::WriteAllText($reportPath, $text + "`r`n", $utf8)
    Write-Host $text
    Write-Host ''
    Write-Host "诊断报告已保存：$reportPath"
} catch {
    Write-Host ("系统诊断失败：" + $_.Exception.Message)
    $code = 1
}

if (-not $NoPause) {
    try { Read-Host '按回车键关闭' | Out-Null } catch { }
}
exit $code