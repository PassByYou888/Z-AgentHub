# Unified launcher: optional first-run model wizard prompt, then start the desktop
# console with auto-start for Hub + zWiki-LF and auto-open the Web console.
param(
    [ValidateSet('dashboard', 'chat', 'weaver', 'tasks', 'workflows', 'triggers', 'system')]
    [string]$View = 'dashboard',
    [switch]$NoWizardPrompt,
    [switch]$NoBrowser
)

. (Join-Path $PSScriptRoot '_common.ps1')

$AppRoot = Get-ZahAppRoot -ScriptDir $PSScriptRoot
$DesktopExe = Join-Path $AppRoot 'bin\ZAgentHub.Desktop.exe'
$ConfigPath = Join-Path $AppRoot 'z_agenthub.json'

try {
    if (-not (Test-Path -LiteralPath $DesktopExe)) {
        Show-ZahMessage -Text "未找到桌面程序：`n$DesktopExe`n`n请重新安装 Z-AgentHub。" -Title 'Z-AgentHub' -Icon 'Error'
        exit 1
    }
    if (-not (Test-Path -LiteralPath $ConfigPath)) {
        $post = Join-Path $PSScriptRoot 'postinstall.ps1'
        if (Test-Path -LiteralPath $post) {
            & powershell.exe -NoProfile -ExecutionPolicy Bypass -File $post -AppRoot $AppRoot -Quiet
        }
    }
    if (-not (Test-Path -LiteralPath $ConfigPath)) {
        Show-ZahMessage -Text "配置文件缺失：`n$ConfigPath`n`n请使用“系统诊断”查看详情或重新安装。" -Title 'Z-AgentHub' -Icon 'Error'
        exit 1
    }

    $config = Read-ZahHubConfig -AppRoot $AppRoot
    $needsWizard = $true
    try {
        if ($config -and $config.agent -and $config.agent.model -and ([string]$config.agent.model).Trim() -ne '') {
            $needsWizard = $false
        }
    } catch { }

    if ($needsWizard -and (-not $NoWizardPrompt)) {
        $runWizard = Show-ZahYesNo -Title 'Z-AgentHub 首次启动' `
            -Text "尚未选择对话模型。`n`n是否现在打开“模型与系统配置”向导？`n`n选择“否”仍可继续启动：知识库/RAG 检索可离线使用，对话与知识库问答需要配置模型。"
        if ($runWizard) {
            $wizard = Join-Path $PSScriptRoot 'configure.ps1'
            if (Test-Path -LiteralPath $wizard) {
                Start-Process -FilePath 'powershell.exe' -Wait -ArgumentList @(
                    '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', ('"' + $wizard + '"')
                ) | Out-Null
                $config = Read-ZahHubConfig -AppRoot $AppRoot
            }
        }
    }

    $existing = Get-ZahRunningDesktop -DesktopExe $DesktopExe
    if ($existing) {
        if (-not $NoBrowser) {
            $baseUrl = Get-ZahHubBaseUrl -Config $config
            $token = Get-ZahOperatorToken -Config $config
            $url = $baseUrl + '/#view=' + $View
            if ($token) { $url += '&token=' + [uri]::EscapeDataString($token) }
            Start-Process $url | Out-Null
        }
        exit 0
    }

    $env:Z_AGENTHUB_AUTOSTART = '1'
    if ($NoBrowser) {
        Remove-Item Env:Z_AGENTHUB_OPEN_CONSOLE -ErrorAction SilentlyContinue
        Remove-Item Env:Z_AGENTHUB_CONSOLE_VIEW -ErrorAction SilentlyContinue
    } else {
        $env:Z_AGENTHUB_OPEN_CONSOLE = '1'
        $env:Z_AGENTHUB_CONSOLE_VIEW = $View
    }
    Start-Process -FilePath $DesktopExe -WorkingDirectory $AppRoot | Out-Null
    exit 0
} catch {
    Show-ZahMessage -Text ("启动 Z-AgentHub 失败：`n" + $_.Exception.Message) -Title 'Z-AgentHub' -Icon 'Error'
    exit 1
}