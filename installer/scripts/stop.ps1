# Stop only background Python services that belong to this Z-AgentHub installation.
param(
    [switch]$Quiet
)

. (Join-Path $PSScriptRoot '_common.ps1')

try {
    $AppRoot = [System.IO.Path]::GetFullPath((Get-ZahAppRoot -ScriptDir $PSScriptRoot))
    $escaped = [Regex]::Escape($AppRoot)
    $stopped = @()
    $procs = Get-CimInstance Win32_Process -Filter "Name = 'python.exe' OR Name = 'pythonw.exe'" -ErrorAction SilentlyContinue
    foreach ($p in $procs) {
        $cmd = [string]$p.CommandLine
        if (-not $cmd) { continue }
        if ($cmd -notmatch $escaped) { continue }
        if ($cmd -notmatch 'hub_server\.py|wiki_lf_service\.py') { continue }
        try {
            Stop-Process -Id $p.ProcessId -Force -ErrorAction Stop
            $stopped += $p.ProcessId
        } catch { }
    }
    if (-not $Quiet) {
        if ($stopped.Count -gt 0) {
            Write-Host ("已停止后台服务进程：" + ($stopped -join ', '))
        } else {
            Write-Host '没有发现本安装目录启动的后台服务进程。'
        }
    }
    exit 0
} catch {
    if (-not $Quiet) { Write-Host ("停止服务失败：" + $_.Exception.Message) }
    exit 1
}