# Open the bundled zWiki-LF Wiki in the browser, starting it on demand.
param(
    [switch]$NoBrowser
)

. (Join-Path $PSScriptRoot '_common.ps1')

try {
    $AppRoot = Get-ZahAppRoot -ScriptDir $PSScriptRoot
    $DataRoot = Get-ZahDataRoot
    $wikiConfig = Join-Path $AppRoot 'config\wiki-service.json'
    if (-not (Test-Path -LiteralPath $wikiConfig)) {
        Show-ZahMessage -Text "未找到 Wiki 配置：`n$wikiConfig" -Title 'zWiki-LF' -Icon 'Error'
        exit 1
    }
    $cfg = Get-Content -LiteralPath $wikiConfig -Raw -Encoding UTF8 | ConvertFrom-Json
    $hostValue = '127.0.0.1'
    $portValue = 8790
    try {
        if ($cfg.host) { $hostValue = [string]$cfg.host }
        if ($cfg.port) { $portValue = [int]$cfg.port }
    } catch { }
    if ($hostValue -eq '' -or $hostValue -eq '0.0.0.0' -or $hostValue -eq '::') { $hostValue = '127.0.0.1' }
    $baseUrl = "http://${hostValue}:${portValue}"
    $healthUrl = $baseUrl + '/api/health'

    if (-not (Test-ZahHttpOk -Url $healthUrl -TimeoutMs 1200)) {
        $python = Get-ZahPythonExe -AppRoot $AppRoot
        $script = Join-Path $AppRoot 'wiki\app\wiki_lf_service.py'
        if (-not (Test-Path -LiteralPath $script)) {
            Show-ZahMessage -Text "未找到 zWiki-LF 服务脚本：`n$script" -Title 'zWiki-LF' -Icon 'Error'
            exit 1
        }
        $logDir = Join-Path $DataRoot 'logs\wiki'
        New-Item -ItemType Directory -Force -Path $logDir | Out-Null
        $outLog = Join-Path $logDir 'wiki-web.out.log'
        $errLog = Join-Path $logDir 'wiki-web.err.log'
        Start-Process -FilePath $python -WorkingDirectory (Split-Path -Parent $script) -WindowStyle Hidden `
            -RedirectStandardOutput $outLog -RedirectStandardError $errLog `
            -ArgumentList @('-X', 'utf8', ('"' + $script + '"'), '--config', ('"' + $wikiConfig + '"')) | Out-Null
        if (-not (Wait-ZahHttpOk -Url $healthUrl -Attempts 45 -IntervalMs 300)) {
            Show-ZahMessage -Text "zWiki-LF 服务未能启动。`n请查看日志：$errLog`n或打开 Z-AgentHub 的“系统诊断”。" -Title 'zWiki-LF' -Icon 'Error'
            exit 1
        }
    }

    if (-not $NoBrowser) { Start-Process ($baseUrl + '/') | Out-Null }
    exit 0
} catch {
    Show-ZahMessage -Text ("启动 zWiki-LF 失败：`n" + $_.Exception.Message) -Title 'zWiki-LF' -Icon 'Error'
    exit 1
}