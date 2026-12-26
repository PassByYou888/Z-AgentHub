# Interactive model / embedding / wiki configuration wizard.
param(
    [switch]$NoPause
)

. (Join-Path $PSScriptRoot '_common.ps1')

try {
    try { chcp 65001 | Out-Null } catch { }
    try { [Console]::OutputEncoding = New-Object System.Text.UTF8Encoding($false) } catch { }
    $Host.UI.RawUI.WindowTitle = 'Z-AgentHub 模型与系统配置'

    $AppRoot = Get-ZahAppRoot -ScriptDir $PSScriptRoot
    $python = Get-ZahPythonExe -AppRoot $AppRoot
    $setup = Join-Path $AppRoot 'src\hub_setup.py'
    $configPath = Join-Path $AppRoot 'z_agenthub.json'
    if (-not (Test-Path -LiteralPath $configPath)) {
        & $python -X utf8 $setup init-install --app-root $AppRoot --data-root (Get-ZahDataRoot) | Out-Null
    }
    & $python -X utf8 $setup configure --config $configPath --interactive
    $code = $LASTEXITCODE
    Write-Host ''
    if ($code -eq 0) {
        Write-Host '配置已保存。若 Z-AgentHub 正在运行，请关闭桌面端后重新打开（或点击“停止服务”再“一键部署并启动”）使配置生效。'
    } else {
        Write-Host "配置向导异常退出（代码 $code）。"
    }
} catch {
    Write-Host ("配置向导失败：" + $_.Exception.Message)
    $code = 1
}

if (-not $NoPause) {
    try { Read-Host '按回车键关闭' | Out-Null } catch { }
}
exit $code