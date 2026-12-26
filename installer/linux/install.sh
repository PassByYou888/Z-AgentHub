#!/usr/bin/env bash
# Z-AgentHub Linux installer (run from a self-extracting .run package or extracted tree).
#
# Usage:
#   ./Z-AgentHub-Setup-1.1.3-linux-<variant>.run [--prefix DIR] [--data-root DIR] [--no-desktop]
#   bash install.sh --payload <payload-dir> [--prefix DIR] [--data-root DIR] [--no-desktop]
#
# Installs:
#   <prefix>/src, docs, assets, demo, installer, z_agenthub.example.json ...
#   <prefix>/bin/z-agenthub, z-agenthub-serve, z-agenthub-configure,
#                  z-agenthub-doctor, z-agenthub-stop, z-agenthub-uninstall
#   ~/.local/bin/<launcher> symlinks (when ~/.local/bin is usable)
#   ~/.local/share/applications/z-agenthub.desktop
#   ~/.config/systemd/user/z-agenthub.service  (template; enable manually)
#   <data-root>/data/{workspace,rag,wiki}, <data-root>/logs, <data-root>/run
set -euo pipefail

VERSION="1.1.3"
PREFIX="${HOME}/.local/share/Z-AgentHub"
DATA_ROOT="${HOME}/.local/share/Z-AgentHub-data"
PAYLOAD=""
NO_DESKTOP=0

usage() {
    cat <<EOF
Z-AgentHub ${VERSION} Linux installer
  --prefix DIR     安装目录（默认 ~/.local/share/Z-AgentHub）
  --data-root DIR  数据目录（默认 ~/.local/share/Z-AgentHub-data）
  --payload DIR    payload 目录（由 .run 自解压头自动传入）
  --version VER    写入配置的版本号
  --no-desktop     不生成 .desktop / systemd 用户单元 / ~/.local/bin 链接
  -h, --help       显示帮助
EOF
}

while [ $# -gt 0 ]; do
    case "$1" in
        --prefix) PREFIX="$2"; shift 2 ;;
        --data-root) DATA_ROOT="$2"; shift 2 ;;
        --payload) PAYLOAD="$2"; shift 2 ;;
        --version) VERSION="$2"; shift 2 ;;
        --no-desktop) NO_DESKTOP=1; shift ;;
        -h|--help) usage; exit 0 ;;
        *) echo "未知参数：$1（--help 查看用法）" >&2; exit 2 ;;
    esac
done

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
if [ -z "$PAYLOAD" ]; then
    if [ -d "$SCRIPT_DIR/payload" ]; then
        PAYLOAD="$SCRIPT_DIR/payload"
    else
        PAYLOAD="$SCRIPT_DIR"
    fi
fi
[ -f "$PAYLOAD/src/hub_server.py" ] || { echo "payload 不完整：缺少 src/hub_server.py" >&2; exit 1; }

PY="${Z_AGENTHUB_PYTHON:-}"
if [ -z "$PY" ]; then
    for cand in python3 python3.12 python3.11 python3.10 python; do
        if command -v "$cand" >/dev/null 2>&1; then PY="$cand"; break; fi
    done
fi
[ -n "$PY" ] || { echo "未找到 python3（需要 Python 3.10 及以上）" >&2; exit 1; }
if ! "$PY" -c 'import sys; raise SystemExit(0 if sys.version_info >= (3, 10) else 1)'; then
    echo "Python 版本过低：$("$PY" -V 2>&1)，需要 3.10 及以上" >&2
    exit 1
fi

PREFIX="${PREFIX/#\~/$HOME}"
DATA_ROOT="${DATA_ROOT/#\~/$HOME}"
mkdir -p "$PREFIX" "$DATA_ROOT"

echo "==> 安装 Z-AgentHub ${VERSION} 到 ${PREFIX}"
REPLACED="$PREFIX/.replaced"
rm -rf "$REPLACED"
mkdir -p "$REPLACED"
for item in src docs assets demo wiki runtime z_agenthub.example.json README.md README_en.md LICENSE requirements.txt; do
    if [ -e "$PREFIX/$item" ]; then
        mv "$PREFIX/$item" "$REPLACED/"
    fi
done
cp -a "$PAYLOAD/." "$PREFIX/"
if [ -f "$PREFIX/install.sh" ]; then
    cp -f "$PREFIX/install.sh" "$PREFIX/installer/linux/install.sh" 2>/dev/null || true
    rm -f "$PREFIX/install.sh"
fi
rm -rf "$REPLACED"
find "$PREFIX" -type d -name '__pycache__' -prune -exec rm -rf {} + 2>/dev/null || true
find "$PREFIX/src" -type f \( -name '*.pyc' -o -name '*.pyo' \) -delete 2>/dev/null || true

echo "==> 初始化配置与数据目录（${DATA_ROOT}）"
"$PY" -X utf8 "$PREFIX/src/hub_setup.py" init-install --app-root "$PREFIX" --data-root "$DATA_ROOT" --version "$VERSION"
# Linux 精简包不附带 zWiki-LF Wiki 服务：默认关闭 Wiki 联动，接入自建 Wiki 时再打开。
"$PY" -X utf8 "$PREFIX/src/hub_setup.py" configure --config "$PREFIX/z_agenthub.json" --no-wiki >/dev/null

echo "==> 写入启动器"
BIN="$PREFIX/bin"
mkdir -p "$BIN"
for f in z-agenthub z-agenthub-serve z-agenthub-configure z-agenthub-doctor z-agenthub-stop z-agenthub-uninstall; do
    cp -f "$PREFIX/installer/linux/launchers/$f" "$BIN/$f"
    chmod +x "$BIN/$f"
done
# 记录安装期确定的路径（启动器从同目录的 install.env 读取）
cat > "$BIN/install.env" <<EOF
Z_AGENTHUB_PREFIX="$PREFIX"
Z_AGENTHUB_DATA_ROOT="$DATA_ROOT"
Z_AGENTHUB_CONFIG="$PREFIX/z_agenthub.json"
Z_AGENTHUB_PYTHON="$PY"
Z_AGENTHUB_VERSION="$VERSION"
EOF
chmod 644 "$BIN/install.env"

echo "$VERSION" > "$PREFIX/VERSION"
cat > "$PREFIX/install-manifest.txt" <<EOF
name=Z-AgentHub
version=${VERSION}
prefix=${PREFIX}
data_root=${DATA_ROOT}
python=$("$PY" -V 2>&1)
installed_at=$(date -u +%Y-%m-%dT%H:%M:%SZ)
EOF

if [ "$NO_DESKTOP" -eq 0 ]; then
    echo "==> 写入桌面入口与 systemd 用户单元"
    APPS="${HOME}/.local/share/applications"
    mkdir -p "$APPS"
    sed -e "s|@PREFIX@|${PREFIX}|g" -e "s|@VERSION@|${VERSION}|g" \
        "$PREFIX/installer/linux/templates/z-agenthub.desktop.in" > "$APPS/z-agenthub.desktop"
    chmod 644 "$APPS/z-agenthub.desktop"
    if [ -d "${HOME}/Desktop" ]; then
        cp -f "$APPS/z-agenthub.desktop" "${HOME}/Desktop/z-agenthub.desktop" 2>/dev/null || true
        chmod +x "${HOME}/Desktop/z-agenthub.desktop" 2>/dev/null || true
    fi
    UNIT_DIR="${HOME}/.config/systemd/user"
    mkdir -p "$UNIT_DIR"
    sed -e "s|@PREFIX@|${PREFIX}|g" -e "s|@DATA_ROOT@|${DATA_ROOT}|g" -e "s|@PYTHON@|${PY}|g" \
        "$PREFIX/installer/linux/templates/z-agenthub.service.in" > "$UNIT_DIR/z-agenthub.service"
    chmod 644 "$UNIT_DIR/z-agenthub.service"
    if [ -d "${HOME}/.local/bin" ] || mkdir -p "${HOME}/.local/bin" 2>/dev/null; then
        for f in z-agenthub z-agenthub-configure z-agenthub-doctor z-agenthub-stop; do
            ln -sf "$BIN/$f" "${HOME}/.local/bin/$f" 2>/dev/null || true
        done
    fi
fi

echo
echo "Z-AgentHub ${VERSION} 安装完成"
echo "  安装目录：${PREFIX}"
echo "  数据目录：${DATA_ROOT}"
echo "  启动：${BIN}/z-agenthub            （后台启动 Hub 并在浏览器打开控制台）"
echo "  配置：${BIN}/z-agenthub-configure  （模型 / 推理运行时 CPU·CUDA·Vulkan·vLLM / Embedding）"
echo "  诊断：${BIN}/z-agenthub-doctor"
echo "  停止：${BIN}/z-agenthub-stop"
echo "  卸载：${BIN}/z-agenthub-uninstall  （保留数据目录）"
echo "  开机自启：systemctl --user enable --now z-agenthub.service"