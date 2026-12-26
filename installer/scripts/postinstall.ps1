# Post-install bootstrap: generate per-user data dirs, Hub config and zWiki config.
param(
    [string]$AppRoot = '',
    [string]$Version = '1.1.3',
    [switch]$Quiet
)

. (Join-Path $PSScriptRoot '_common.ps1')

if (-not $AppRoot) { $AppRoot = Get-ZahAppRoot -ScriptDir $PSScriptRoot }
$AppRoot = [System.IO.Path]::GetFullPath($AppRoot)
$DataRoot = Get-ZahDataRoot
$logDir = Join-Path $DataRoot 'logs'
New-Item -ItemType Directory -Force -Path $logDir | Out-Null
$logPath = Join-Path $logDir 'install.log'

function Write-InstallLog {
    param([string]$Line)
    $stamp = (Get-Date).ToString('yyyy-MM-dd HH:mm:ss')
    $text = "[$stamp] $Line"
    if (-not $Quiet) { Write-Host $text }
    try { Add-Content -LiteralPath $logPath -Value $text -Encoding UTF8 } catch { }
}

try {
    $python = Get-ZahPythonExe -AppRoot $AppRoot
    $setup = Join-Path $AppRoot 'src\hub_setup.py'
    if (-not (Test-Path -LiteralPath $setup)) { throw "Missing setup script: $setup" }
    New-Item -ItemType Directory -Force -Path $DataRoot | Out-Null

    Write-InstallLog "初始化数据目录与配置..."
    & $python -X utf8 $setup init-install --app-root $AppRoot --data-root $DataRoot --version $Version 2>&1 | ForEach-Object {
        if ($_ -ne $null -and "$_".Trim() -ne '') { Write-InstallLog ("  " + $_) }
    }
    if ($LASTEXITCODE -ne 0) { throw "hub_setup.py init-install failed: exit $LASTEXITCODE" }

    $installInfo = [ordered]@{
        app_root = $AppRoot
        data_root = $DataRoot
        version = $Version
        installed_at = (Get-Date).ToString('o')
    }
    $installJson = ($installInfo | ConvertTo-Json -Depth 4)
    $utf8 = New-Object System.Text.UTF8Encoding($false)
    [System.IO.File]::WriteAllText((Join-Path $DataRoot 'install.json'), $installJson, $utf8)
    Write-InstallLog "安装初始化完成。"
    exit 0
} catch {
    Write-InstallLog ("安装初始化失败：" + $_.Exception.Message)
    exit 1
}