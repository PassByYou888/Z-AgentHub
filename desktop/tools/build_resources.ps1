# -*- coding: utf-8 -*-
$ErrorActionPreference = 'Stop'
$repo = Split-Path (Split-Path $PSScriptRoot -Parent) -Parent
$candidates = @()
if ($env:WINDIRES) { $candidates += $env:WINDIRES }
$cmd = Get-Command windres.exe -ErrorAction SilentlyContinue
if ($cmd) { $candidates += $cmd.Source }
if ($env:LAZARUS_DIR) {
    $candidates += (Join-Path $env:LAZARUS_DIR 'fpc\3.2.2\bin\x86_64-win64\windres.exe')
    $candidates += (Join-Path $env:LAZARUS_DIR 'fpc\3.2.2\bin\i386-win32\windres.exe')
} else {
    $lazRoot = Join-Path $env:SystemDrive 'lazarus\fpc\3.2.2\bin'
    $candidates += (Join-Path $lazRoot 'x86_64-win64\windres.exe')
    $candidates += (Join-Path $lazRoot 'i386-win32\windres.exe')
}
$windres = $candidates | Where-Object { $_ -and (Test-Path -LiteralPath $_) } | Select-Object -First 1
if (-not $windres) { throw 'windres.exe not found; set WINDIRES or LAZARUS_DIR' }
$ico = (Join-Path $repo 'assets\branding\z-agenthub.ico').Replace('\','/')
if (-not (Test-Path -LiteralPath (Join-Path $repo 'assets\branding\z-agenthub.ico'))) { throw "missing icon: $ico" }
$tmp = Join-Path $repo 'build\resources'
New-Item -ItemType Directory -Force -Path $tmp | Out-Null
$rc = Join-Path $tmp 'zagenthub.rc'
$body = @"
1 ICON "$ico"
1 VERSIONINFO
FILEVERSION 1,1,1,0
PRODUCTVERSION 1,1,1,0
FILEFLAGSMASK 0x3fL
FILEFLAGS 0x0L
FILEOS 0x40004L
FILETYPE 0x1L
FILESUBTYPE 0x0L
BEGIN
  BLOCK "StringFileInfo"
  BEGIN
    BLOCK "040904b0"
    BEGIN
      VALUE "CompanyName", "Z-Studio / PassByYou888"
      VALUE "FileDescription", "Z-AgentHub Desktop Console"
      VALUE "FileVersion", "1.1.1.0"
      VALUE "InternalName", "ZAgentHub.Desktop"
      VALUE "LegalCopyright", "MIT License"
      VALUE "OriginalFilename", "ZAgentHub.Desktop.exe"
      VALUE "ProductName", "Z-AgentHub"
      VALUE "ProductVersion", "1.1.1"
    END
  END
  BLOCK "VarFileInfo"
  BEGIN
    VALUE "Translation", 0x409, 1200
  END
END
"@
[System.IO.File]::WriteAllText($rc, $body, [System.Text.Encoding]::ASCII)
& $windres -i $rc -o (Join-Path $repo 'desktop\zagenthub.res') -O coff
if ($LASTEXITCODE -ne 0) { throw "windres failed: $LASTEXITCODE" }
Write-Output "resource file generated: desktop\zagenthub.res"
