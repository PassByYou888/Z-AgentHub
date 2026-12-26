# Build the Z-AgentHub unified offline Windows installer (one per bundled llama.cpp variant).
# Usage:
#   powershell -ExecutionPolicy Bypass -File installer\build_installer.ps1 -Variant cpu
#   powershell -ExecutionPolicy Bypass -File installer\build_installer.ps1 -AllVariants
# Variants: cpu (llama.cpp CPU build), vulkan (Vulkan build), cuda (CUDA 12.4 build + CUDA runtime DLLs).
param(
    [ValidateSet('cpu', 'vulkan', 'cuda')]
    [string]$Variant = 'cpu',
    [switch]$AllVariants,
    [string]$LlamaTag = 'b13723',
    [string]$Iscc = '',
    [string]$OutDir = '',
    [string]$EmbeddedPython = '',
    [string]$WikiApp = '',
    [string]$Version = '1.1.3',
    [switch]$SkipMarkitdown,
    [switch]$RefreshPydeps
)

$ErrorActionPreference = 'Stop'
if ($AllVariants) {
    foreach ($v in @('cpu', 'vulkan', 'cuda')) {
        $childArgs = @('-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', $PSCommandPath, '-Variant', $v, '-LlamaTag', $LlamaTag, '-Version', $Version)
        if ($Iscc) { $childArgs += @('-Iscc', $Iscc) }
        if ($OutDir) { $childArgs += @('-OutDir', $OutDir) }
        if ($EmbeddedPython) { $childArgs += @('-EmbeddedPython', $EmbeddedPython) }
        if ($WikiApp) { $childArgs += @('-WikiApp', $WikiApp) }
        if ($SkipMarkitdown) { $childArgs += '-SkipMarkitdown' }
        if ($RefreshPydeps) { $childArgs += '-RefreshPydeps' }
        Write-Host ("===== 构建 Windows 变体：" + $v + " =====")
        & powershell.exe @childArgs
        if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
    }
    exit 0
}
$InstallerDir = $PSScriptRoot
$Repo = Split-Path -Parent $InstallerDir
$LlamaCache = Join-Path $InstallerDir ("cache\llama\" + $LlamaTag)
$LlamaVariantAssets = @{
    cpu = @("llama-$LlamaTag-bin-win-cpu-x64.zip")
    vulkan = @("llama-$LlamaTag-bin-win-vulkan-x64.zip")
    cuda = @("llama-$LlamaTag-bin-win-cuda-12.4-x64.zip", "cudart-llama-bin-win-cuda-12.4-x64.zip")
}
$Stage = Join-Path $InstallerDir 'stage'
$CacheBase = Join-Path $InstallerDir 'cache\base'
$CacheMarkitdown = Join-Path $InstallerDir 'cache\markitdown'
$CacheBaseMarker = Join-Path $CacheBase '.ready'
$CacheMarkitdownMarker = Join-Path $CacheMarkitdown '.ready'

function Write-Step { param([string]$Text) Write-Host ("==> " + $Text) }
function Write-Warn { param([string]$Text) Write-Host ("[提醒] " + $Text) -ForegroundColor Yellow }

function Get-LlamaAsset {
    param([string]$Name)
    New-Item -ItemType Directory -Force -Path $LlamaCache | Out-Null
    $dest = Join-Path $LlamaCache $Name
    if (Test-Path -LiteralPath $dest) {
        $len = (Get-Item -LiteralPath $dest).Length
        if ($len -gt 1024) { return $dest }
    }
    $url = "https://github.com/ggml-org/llama.cpp/releases/download/$LlamaTag/$Name"
    $tmp = $dest + '.part'
    if (Test-Path -LiteralPath $tmp) { Remove-Item -LiteralPath $tmp -Force }
    Write-Step ("下载 llama.cpp 资产：" + $Name)
    & curl.exe -L --fail --retry 3 --retry-delay 2 -o $tmp $url
    if ($LASTEXITCODE -ne 0 -or -not (Test-Path -LiteralPath $tmp)) {
        throw ("下载失败：" + $url)
    }
    Move-Item -LiteralPath $tmp -Destination $dest -Force
    return $dest
}

function Copy-CleanTree {
    param([string]$Source, [string]$Destination)
    if (-not (Test-Path -LiteralPath $Source)) { throw "Source not found: $Source" }
    $parent = Split-Path -Parent $Destination
    if ($parent) { New-Item -ItemType Directory -Force -Path $parent | Out-Null }
    Copy-Item -LiteralPath $Source -Destination $Destination -Recurse -Force
    if (Test-Path -LiteralPath $Destination -PathType Container) {
        Get-ChildItem -LiteralPath $Destination -Recurse -Directory -Filter '__pycache__' -ErrorAction SilentlyContinue |
            Remove-Item -Recurse -Force -ErrorAction SilentlyContinue
        Get-ChildItem -LiteralPath $Destination -Recurse -File -ErrorAction SilentlyContinue |
            Where-Object { $_.Extension -eq '.pyc' -or $_.Extension -eq '.pyo' } |
            Remove-Item -Force -ErrorAction SilentlyContinue
    }
}

function Resolve-Tool {
    param([string]$Explicit, [string]$EnvName, [string[]]$Candidates, [string]$Label)
    if ($Explicit -and (Test-Path -LiteralPath $Explicit)) { return (Get-Item -LiteralPath $Explicit).FullName }
    if ($EnvName) {
        $v = [Environment]::GetEnvironmentVariable($EnvName)
        if ($v -and (Test-Path -LiteralPath $v)) { return $v }
    }
    foreach ($c in $Candidates) {
        if ($c -and (Test-Path -LiteralPath $c)) { return (Get-Item -LiteralPath $c).FullName }
    }
    $cmd = Get-Command $Label -ErrorAction SilentlyContinue
    if ($cmd) { return $cmd.Source }
    return ''
}

try {
    $env:PYTHONDONTWRITEBYTECODE = '1'
    $isccPath = Resolve-Tool -Explicit $Iscc -EnvName 'INNO_SETUP_ISCC' -Label 'ISCC.exe' -Candidates @(
        'C:\Tools\InnoSetup7\ISCC.exe', 'C:\Tools\InnoSetup6\ISCC.exe', 'C:\Program Files (x86)\Inno Setup 7\ISCC.exe', 'C:\Program Files\Inno Setup 7\ISCC.exe', 'C:\Program Files (x86)\Inno Setup 6\ISCC.exe', 'C:\Program Files\Inno Setup 6\ISCC.exe'
    )
    if (-not $isccPath) { throw '未找到 Inno Setup 6/7 的 ISCC.exe，请使用 -Iscc 参数或设置 INNO_SETUP_ISCC。' }
    Write-Step "ISCC: $isccPath"

    $desktopExe = Join-Path $Repo 'bin\ZAgentHub.Desktop.exe'
    if (-not (Test-Path -LiteralPath $desktopExe)) { throw "桌面端未编译：$desktopExe（先运行 lazbuild --build-mode=Release desktop\ZAgentHub.Desktop.lpi）" }
    Write-Step "桌面端：$desktopExe ($([math]::Round((Get-Item -LiteralPath $desktopExe).Length / 1MB, 2)) MB)"

    if (-not $EmbeddedPython) {
        if ($env:ZAH_EMBEDDED_PYTHON) { $EmbeddedPython = $env:ZAH_EMBEDDED_PYTHON }
        elseif (Test-Path -LiteralPath 'R:\Z-AgentChat\bin\runtime\python\python.exe') { $EmbeddedPython = 'R:\Z-AgentChat\bin\runtime\python' }
        else { $EmbeddedPython = 'R:\zWiki-LF\installer\stage\payload\runtime\python' }
    }
    if (-not (Test-Path -LiteralPath (Join-Path $EmbeddedPython 'python.exe'))) {
        throw "未找到内置 Python 运行时：$EmbeddedPython\python.exe（可用 -EmbeddedPython 指定）"
    }
    if (-not $WikiApp) {
        if ($env:ZAH_WIKI_APP) { $WikiApp = $env:ZAH_WIKI_APP }
        elseif (Test-Path -LiteralPath 'R:\zWiki-LF\wiki_lf_service.py') { $WikiApp = 'R:\zWiki-LF' }
        else { $WikiApp = 'R:\zWiki-LF\installer\stage\payload\app' }
    }
    if (-not (Test-Path -LiteralPath (Join-Path $WikiApp 'wiki_lf_service.py'))) {
        throw "未找到 zWiki-LF 应用：$WikiApp\wiki_lf_service.py（可用 -WikiApp 指定）"
    }

    Write-Step '清理并创建 stage 目录...'
    if (Test-Path -LiteralPath $Stage) { Remove-Item -LiteralPath $Stage -Recurse -Force }
    New-Item -ItemType Directory -Force -Path $Stage | Out-Null

    Write-Step '复制 Z-AgentHub 源码与资源...'
    Copy-CleanTree -Source (Join-Path $Repo 'src') -Destination (Join-Path $Stage 'src')
    Copy-CleanTree -Source (Join-Path $Repo 'docs') -Destination (Join-Path $Stage 'docs')
    Copy-CleanTree -Source (Join-Path $Repo 'demo\weaver') -Destination (Join-Path $Stage 'demo\weaver')
    Copy-CleanTree -Source (Join-Path $Repo 'assets\branding') -Destination (Join-Path $Stage 'assets\branding')
    Copy-CleanTree -Source (Join-Path $Repo 'assets\icons') -Destination (Join-Path $Stage 'assets\icons')
    Copy-Item -LiteralPath (Join-Path $Repo 'assets\branding\z-agenthub.ico') -Destination (Join-Path $Stage 'assets\icons\z-agenthub.ico') -Force
    foreach ($file in @('z_agenthub.example.json', 'README.md', 'README_en.md', 'LICENSE', 'THIRD_PARTY_NOTICES.md', 'MODELS.md')) {
        $srcFile = Join-Path $Repo $file
        if (Test-Path -LiteralPath $srcFile) { Copy-Item -LiteralPath $srcFile -Destination (Join-Path $Stage $file) -Force }
    }
    if (Test-Path -LiteralPath (Join-Path $Repo 'LICENSES')) {
        Copy-CleanTree -Source (Join-Path $Repo 'LICENSES') -Destination (Join-Path $Stage 'LICENSES')
    }
    New-Item -ItemType Directory -Force -Path (Join-Path $Stage 'bin') | Out-Null
    Copy-Item -LiteralPath $desktopExe -Destination (Join-Path $Stage 'bin\ZAgentHub.Desktop.exe') -Force

    Write-Step '复制安装期脚本...'
    Copy-CleanTree -Source (Join-Path $InstallerDir 'scripts') -Destination (Join-Path $Stage 'scripts')

    Write-Step ("内置 llama.cpp 运行时（变体 " + $Variant + "，tag " + $LlamaTag + "）...")
    $rtDir = Join-Path $Stage ("runtime\llama\" + $Variant)
    New-Item -ItemType Directory -Force -Path $rtDir | Out-Null
    $extractRoot = Join-Path $Stage '_llama_extract'
    if (Test-Path -LiteralPath $extractRoot) { Remove-Item -LiteralPath $extractRoot -Recurse -Force }
    $assets = $LlamaVariantAssets[$Variant]
    if (-not $assets) { throw ("未知的 llama.cpp 变体：" + $Variant) }
    foreach ($asset in $assets) {
        $zip = Get-LlamaAsset -Name $asset
        $sub = Join-Path $extractRoot ([System.IO.Path]::GetFileNameWithoutExtension($asset))
        New-Item -ItemType Directory -Force -Path $sub | Out-Null
        & tar.exe -xf $zip -C $sub
        if ($LASTEXITCODE -ne 0) { throw ("解压 llama.cpp 资产失败：" + $asset) }
        $server = Get-ChildItem -LiteralPath $sub -Recurse -File -Filter 'llama-server.exe' | Select-Object -First 1
        if ($server) {
            Copy-Item -LiteralPath $server.FullName -Destination (Join-Path $rtDir 'llama-server.exe') -Force
        }
        Get-ChildItem -LiteralPath $sub -Recurse -File -Filter '*.dll' | ForEach-Object {
            Copy-Item -LiteralPath $_.FullName -Destination (Join-Path $rtDir $_.Name) -Force
        }
        $lic = Get-ChildItem -LiteralPath $sub -Recurse -File -Filter 'LICENSE*' | Select-Object -First 1
        if ($lic) { Copy-Item -LiteralPath $lic.FullName -Destination (Join-Path $rtDir 'LICENSE-llama.cpp.txt') -Force }
    }
    if (-not (Test-Path -LiteralPath (Join-Path $rtDir 'llama-server.exe'))) {
        throw ("llama.cpp 运行时缺少 llama-server.exe：" + $Variant)
    }
    if (-not (Test-Path -LiteralPath (Join-Path $rtDir 'LICENSE-llama.cpp.txt'))) {
        $repoLicense = Join-Path $Repo 'LICENSES\llama.cpp.LICENSE.txt'
        if (Test-Path -LiteralPath $repoLicense) { Copy-Item -LiteralPath $repoLicense -Destination (Join-Path $rtDir 'LICENSE-llama.cpp.txt') -Force }
    }
    $notice = @(
        "Z-AgentHub bundled llama.cpp runtime",
        "variant=$Variant",
        "tag=$LlamaTag",
        "assets=" + ($assets -join ', '),
        "source=https://github.com/ggml-org/llama.cpp/releases/tag/$LlamaTag",
        "license=MIT (see LICENSE-llama.cpp.txt)"
    ) -join "`n"
    [System.IO.File]::WriteAllText((Join-Path $rtDir 'BUILD.txt'), $notice + "`n", (New-Object System.Text.UTF8Encoding($false)))
    Remove-Item -LiteralPath $extractRoot -Recurse -Force -ErrorAction SilentlyContinue
    $rtFiles = Get-ChildItem -LiteralPath $rtDir -Recurse -File
    Write-Step ("内置运行时完成：" + $Variant + " · " + $rtFiles.Count + " 个文件 · " + [math]::Round((($rtFiles | Measure-Object Length -Sum).Sum / 1MB), 1) + " MB")

    Write-Step '复制 zWiki-LF 应用（仅复制运行所需目录，排除旧 service.local.json）...'
    $wikiDest = Join-Path $Stage 'wiki\app'
    New-Item -ItemType Directory -Force -Path $wikiDest | Out-Null
    foreach ($entry in @('wiki_lf_service.py', 'wiki_cli.py', 'wiki_mcp.py', 'LICENSE', 'README.md', 'CHANGELOG.md', 'llms.txt', 'THIRD_PARTY_NOTICES.md')) {
        $srcEntry = Join-Path $WikiApp $entry
        if (Test-Path -LiteralPath $srcEntry) { Copy-Item -LiteralPath $srcEntry -Destination (Join-Path $wikiDest $entry) -Force }
    }
    foreach ($dirName in @('src', 'web', 'deploy', 'integrations', 'requirements', 'config', 'LICENSES')) {
        $srcDir = Join-Path $WikiApp $dirName
        if (Test-Path -LiteralPath $srcDir) { Copy-CleanTree -Source $srcDir -Destination (Join-Path $wikiDest $dirName) }
    }
    $staleLocal = Join-Path $wikiDest 'config\service.local.json'
    if (Test-Path -LiteralPath $staleLocal) { Remove-Item -LiteralPath $staleLocal -Force }
    foreach ($dirName in @('data', 'logs')) {
        $runtimeDir = Join-Path $wikiDest $dirName
        if (Test-Path -LiteralPath $runtimeDir) { Remove-Item -LiteralPath $runtimeDir -Recurse -Force }
    }

    Write-Step '复制内置 Python 运行时并装配依赖...'
    Copy-CleanTree -Source $EmbeddedPython -Destination (Join-Path $Stage 'python')
    $stagePython = Join-Path $Stage 'python\python.exe'
    $stageSite = Join-Path $Stage 'python\Lib\site-packages'

    Write-Step '准备 Flask / markdown-it 等 Web 运行依赖...'
    if ($RefreshPydeps -or -not (Test-Path -LiteralPath $CacheBaseMarker)) {
        if (Test-Path -LiteralPath $CacheBase) { Remove-Item -LiteralPath $CacheBase -Recurse -Force }
        New-Item -ItemType Directory -Force -Path $CacheBase | Out-Null
        & $stagePython -m pip install --disable-pip-version-check --no-warn-script-location `
            --target $CacheBase 'Flask>=3.0' 'markdown-it-py>=3.0' 'Werkzeug>=3.0'
        if ($LASTEXITCODE -ne 0 -or -not (Test-Path -LiteralPath (Join-Path $CacheBase 'flask'))) {
            throw "Web 依赖安装失败（pip exit $LASTEXITCODE）；请检查网络后重试。"
        }
        $utf8 = New-Object System.Text.UTF8Encoding($false)
        [System.IO.File]::WriteAllText($CacheBaseMarker, 'flask + markdown-it installed', $utf8)
    }
    Copy-Item -Path (Join-Path $CacheBase '*') -Destination $stageSite -Recurse -Force

    if (-not $SkipMarkitdown) {
        Write-Step '准备 MarkItDown 文档转换依赖...'
        if ($RefreshPydeps -or -not (Test-Path -LiteralPath $CacheMarkitdownMarker)) {
            if (Test-Path -LiteralPath $CacheMarkitdown) { Remove-Item -LiteralPath $CacheMarkitdown -Recurse -Force }
            New-Item -ItemType Directory -Force -Path $CacheMarkitdown | Out-Null
            Write-Host '    正在下载/装配 markitdown[docx,pdf,pptx,xlsx]（首次构建需要网络，之后走缓存）...'
            & $stagePython -m pip install --disable-pip-version-check --no-warn-script-location `
                --target $CacheMarkitdown 'markitdown[docx,pdf,pptx,xlsx]>=0.1.10,<0.2'
            if ($LASTEXITCODE -eq 0 -and (Test-Path -LiteralPath (Join-Path $CacheMarkitdown 'markitdown'))) {
                $utf8 = New-Object System.Text.UTF8Encoding($false)
                [System.IO.File]::WriteAllText($CacheMarkitdownMarker, 'markitdown extras installed', $utf8)
                Write-Host '    MarkItDown 依赖装配完成，已缓存。'
            } else {
                Write-Warn "MarkItDown 依赖安装失败（pip exit $LASTEXITCODE）；安装包将使用内置回退转换器。"
            }
        }
        if (Test-Path -LiteralPath $CacheMarkitdownMarker) {
            Copy-Item -Path (Join-Path $CacheMarkitdown '*') -Destination $stageSite -Recurse -Force
        }
    } else {
        Write-Warn '按要求跳过 MarkItDown，安装包仅使用内置回退转换器。'
    }
    Get-ChildItem -LiteralPath $stageSite -Recurse -Directory -Filter '__pycache__' -ErrorAction SilentlyContinue |
        Remove-Item -Recurse -Force -ErrorAction SilentlyContinue

    Write-Step '补充 LingoFuse Python 绑定（zWiki-LF 可选原生 IPC 支持）...'
    $lfSrc = Join-Path $Repo 'src\lingofuse'
    if (Test-Path -LiteralPath $lfSrc) {
        Copy-CleanTree -Source $lfSrc -Destination (Join-Path $stageSite 'lingofuse')
    }

    Write-Step '生成离线使用说明 HTML...'
    $manualHtml = Join-Path $Stage '使用说明.html'
    $manualMd = Join-Path $Repo 'docs\INSTALL_GUIDE.md'
    & $stagePython -X utf8 (Join-Path $InstallerDir 'tools\build_manual_html.py') --input $manualMd --output $manualHtml
    if ($LASTEXITCODE -ne 0) { throw "生成使用说明 HTML 失败：exit $LASTEXITCODE" }

    $utf8 = New-Object System.Text.UTF8Encoding($false)
    [System.IO.File]::WriteAllText((Join-Path $Stage 'VERSION'), $Version, $utf8)
    # 防御性检查：stage 中不能出现本机配置或旧本地覆盖文件
    foreach ($forbidden in @('z_agenthub.json', 'config\wiki-service.json', 'wiki\app\config\service.local.json')) {
        $p = Join-Path $Stage $forbidden
        if (Test-Path -LiteralPath $p) { Remove-Item -LiteralPath $p -Force }
    }

    $stageFiles = Get-ChildItem -LiteralPath $Stage -Recurse -File
    $stageMb = [math]::Round((($stageFiles | Measure-Object Length -Sum).Sum / 1MB), 1)
    Write-Step "stage 完成：$($stageFiles.Count) 个文件，$stageMb MB"

    if (-not $OutDir) { $OutDir = Join-Path $Repo 'dist' }
    New-Item -ItemType Directory -Force -Path $OutDir | Out-Null
    $OutDir = (Resolve-Path -LiteralPath $OutDir).Path

    Write-Step '调用 Inno Setup 编译安装程序...'
    $iss = Join-Path $InstallerDir 'ZAgentHub.iss'
    $variantLabel = @{ cpu = 'CPU'; vulkan = 'Vulkan'; cuda = 'CUDA 12.4' }[$Variant]
    & $isccPath ("/DMyAppVersion=" + $Version) ("/DMyVariant=" + $Variant) ("/DMyVariantLabel=" + $variantLabel) ("/O" + $OutDir) $iss
    if ($LASTEXITCODE -ne 0) { throw "Inno Setup 编译失败：exit $LASTEXITCODE" }

    $setupExe = Join-Path $OutDir ("Z-AgentHub-Setup-$Version-win-$Variant.exe")
    if (-not (Test-Path -LiteralPath $setupExe)) { throw "未生成安装程序：$setupExe" }
    $item = Get-Item -LiteralPath $setupExe
    $hash = (Get-FileHash -LiteralPath $setupExe -Algorithm SHA256).Hash
    $hashFile = Join-Path $OutDir ("Z-AgentHub-Setup-$Version-win-$Variant.sha256.txt")
    [System.IO.File]::WriteAllText($hashFile, ($hash.ToLower() + '  ' + $item.Name + "`r`n"), $utf8)

    Write-Host ''
    Write-Host '============================================================'
    Write-Host ("Z-AgentHub 一体化安装程序（Windows · " + $Variant + "）构建完成")
    Write-Host ("  安装程序：" + $item.FullName)
    Write-Host ("  文件体积：" + [math]::Round($item.Length / 1MB, 2) + ' MB')
    Write-Host ("  SHA256  ：" + $hash)
    Write-Host ("  校验文件：" + $hashFile)
    Write-Host '============================================================'
    exit 0
} catch {
    Write-Host ("构建失败：" + $_.Exception.Message) -ForegroundColor Red
    exit 1
}