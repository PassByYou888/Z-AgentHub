# Shared helpers for Z-AgentHub installer scripts (Windows PowerShell 5.1+ compatible).

$ErrorActionPreference = 'Stop'

function Get-ZahAppRoot {
    param([string]$ScriptDir)
    if (-not $ScriptDir) { $ScriptDir = $PSScriptRoot }
    return (Split-Path -Parent $ScriptDir)
}

function Get-ZahDataRoot {
    if ($env:Z_AGENTHUB_DATA_ROOT -and $env:Z_AGENTHUB_DATA_ROOT.Trim()) {
        return $env:Z_AGENTHUB_DATA_ROOT.Trim()
    }
    if (-not $env:LOCALAPPDATA) { throw 'LOCALAPPDATA is empty' }
    return (Join-Path $env:LOCALAPPDATA 'Z-AgentHub')
}

function Get-ZahPythonExe {
    param([string]$AppRoot)
    $candidates = @(
        (Join-Path $AppRoot 'python\python.exe'),
        (Join-Path (Get-ZahDataRoot) 'python\python.exe')
    )
    foreach ($candidate in $candidates) {
        if (Test-Path -LiteralPath $candidate) { return $candidate }
    }
    throw "Embedded Python not found under: $AppRoot\python\python.exe"
}

function Read-ZahHubConfig {
    param([string]$AppRoot)
    $path = Join-Path $AppRoot 'z_agenthub.json'
    if (-not (Test-Path -LiteralPath $path)) { return $null }
    try {
        return (Get-Content -LiteralPath $path -Raw -Encoding UTF8 | ConvertFrom-Json)
    } catch {
        return $null
    }
}

function Get-ZahOperatorToken {
    param($Config)
    if ($null -eq $Config) { return '' }
    try {
        $tokens = $Config.deployment.auth.tokens
        foreach ($item in $tokens) {
            if ($item.role -eq 'operator' -and $item.token) { return [string]$item.token }
        }
        foreach ($item in $tokens) {
            if ($item.token) { return [string]$item.token }
        }
    } catch { }
    return ''
}

function Get-ZahHubBaseUrl {
    param($Config)
    $hostValue = '127.0.0.1'
    $portValue = 19200
    try {
        if ($Config.deployment.host) { $hostValue = [string]$Config.deployment.host }
        if ($Config.deployment.port) { $portValue = [int]$Config.deployment.port }
    } catch { }
    if ($hostValue -eq '' -or $hostValue -eq '0.0.0.0' -or $hostValue -eq '::') { $hostValue = '127.0.0.1' }
    return "http://${hostValue}:${portValue}"
}

function Show-ZahMessage {
    param(
        [string]$Text,
        [string]$Title = 'Z-AgentHub',
        [string]$Icon = 'Information'
    )
    try {
        Add-Type -AssemblyName System.Windows.Forms | Out-Null
        [System.Windows.Forms.MessageBox]::Show($Text, $Title,
            [System.Windows.Forms.MessageBoxButtons]::OK,
            [System.Windows.Forms.MessageBoxIcon]::$Icon) | Out-Null
    } catch {
        Write-Host $Text
    }
}

function Show-ZahYesNo {
    param(
        [string]$Text,
        [string]$Title = 'Z-AgentHub',
        [string]$Icon = 'Question'
    )
    try {
        Add-Type -AssemblyName System.Windows.Forms | Out-Null
        $result = [System.Windows.Forms.MessageBox]::Show($Text, $Title,
            [System.Windows.Forms.MessageBoxButtons]::YesNo,
            [System.Windows.Forms.MessageBoxIcon]::$Icon)
        return ($result -eq [System.Windows.Forms.DialogResult]::Yes)
    } catch {
        return $false
    }
}

function Test-ZahHttpOk {
    param(
        [string]$Url,
        [int]$TimeoutMs = 1500
    )
    try {
        $request = [System.Net.HttpWebRequest]::Create($Url)
        $request.Method = 'GET'
        $request.Timeout = $TimeoutMs
        $request.ReadWriteTimeout = $TimeoutMs
        $request.Proxy = $null
        $response = $request.GetResponse()
        try {
            $status = [int]$response.StatusCode
            return ($status -ge 200 -and $status -lt 300)
        } finally {
            $response.Close()
        }
    } catch {
        return $false
    }
}

function Wait-ZahHttpOk {
    param(
        [string]$Url,
        [int]$Attempts = 40,
        [int]$IntervalMs = 300
    )
    for ($i = 0; $i -lt $Attempts; $i++) {
        if (Test-ZahHttpOk -Url $Url -TimeoutMs 1200) { return $true }
        Start-Sleep -Milliseconds $IntervalMs
    }
    return $false
}

function Get-ZahRunningDesktop {
    param([string]$DesktopExe)
    try {
        $target = [System.IO.Path]::GetFullPath($DesktopExe)
        $procs = Get-CimInstance Win32_Process -Filter "Name = 'ZAgentHub.Desktop.exe'" -ErrorAction SilentlyContinue
        foreach ($p in $procs) {
            if ($p.ExecutablePath -and ([System.IO.Path]::GetFullPath($p.ExecutablePath) -ieq $target)) {
                return $p
            }
        }
    } catch { }
    return $null
}