#!/usr/bin/env bash
# Build the Z-AgentHub Linux self-extracting installer.
#
# Usage (from anywhere, inside a Linux checkout of Z-AgentHub):
#   bash installer/build_linux.sh [--version 1.1.2] [--out DIR]
#
# Output:
#   dist/Z-AgentHub-Setup-<version>-linux.run            (chmod +x, self-extracting)
#   dist/Z-AgentHub-Setup-<version>-linux.run.sha256.txt
#
# The package contains the stdlib-only Hub runtime (src/), Web console assets, docs, brand
# icons, Weaver demo docs, the Linux install script and launcher/systemd/.desktop templates.
# No model weights, API keys or GPU-specific binaries are bundled.
set -euo pipefail

VERSION="1.1.2"
OUT=""
while [ $# -gt 0 ]; do
    case "$1" in
        --version) VERSION="$2"; shift 2 ;;
        --out) OUT="$2"; shift 2 ;;
        -h|--help) sed -n '2,15p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
        *) echo "未知参数：$1" >&2; exit 2 ;;
    esac
done

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO="$(cd "$HERE/.." && pwd)"
OUT="${OUT:-$REPO/dist}"
STAGE="$REPO/build/linux-stage"
PAYLOAD="$STAGE/payload"
NAME="Z-AgentHub-Setup-${VERSION}-linux.run"

for tool in tar gzip awk sed sha256sum; do
    command -v "$tool" >/dev/null 2>&1 || { echo "缺少构建工具：$tool" >&2; exit 1; }
done

echo "==> Z-AgentHub Linux 安装包构建 ${VERSION}"
echo "==> 仓库：${REPO}"
rm -rf "$STAGE"
mkdir -p "$PAYLOAD" "$OUT"

copy_tree() {
    local src="$1" dst="$2"
    [ -e "$REPO/$src" ] || { echo "缺少：$src" >&2; exit 1; }
    mkdir -p "$dst"
    tar -C "$REPO" \
        --exclude='__pycache__' --exclude='*.pyc' --exclude='*.pyo' \
        --exclude='.DS_Store' --exclude='Thumbs.db' \
        -cf - "$src" | tar -C "$dst" --strip-components=1 -xf -
}

echo "==> 组装 payload：src / docs / assets / demo / installer/linux"
copy_tree src "$PAYLOAD/src"
copy_tree docs "$PAYLOAD/docs"
copy_tree assets/branding "$PAYLOAD/assets/branding"
copy_tree assets/icons "$PAYLOAD/assets/icons"
copy_tree demo "$PAYLOAD/demo"
copy_tree installer/linux "$PAYLOAD/installer/linux"
cp -f "$REPO/installer/linux/install.sh" "$PAYLOAD/install.sh"
chmod +x "$PAYLOAD/install.sh"
for f in "$PAYLOAD/installer/linux/launchers/"*; do chmod +x "$f"; done

for f in README.md README_en.md LICENSE requirements.txt z_agenthub.example.json; do
    [ -f "$REPO/$f" ] && cp -f "$REPO/$f" "$PAYLOAD/$f"
done

# 最小 Wiki 服务配置模板：init-install 需要它来生成配置（Linux 精简包不附带 zWiki-LF 本体）
mkdir -p "$PAYLOAD/wiki/app/config"
printf '{}\n' > "$PAYLOAD/wiki/app/config/service.json"
printf '%s\n' "$VERSION" > "$PAYLOAD/VERSION"

echo "==> 逐文件排除缓存残留"
find "$PAYLOAD" -type d -name '__pycache__' -prune -exec rm -rf {} + 2>/dev/null || true
find "$PAYLOAD" -type f \( -name '*.pyc' -o -name '*.pyo' \) -delete 2>/dev/null || true

echo "==> 生成自解压头"
cat > "$STAGE/header.sh" <<EOF
#!/usr/bin/env bash
# Z-AgentHub ${VERSION} Linux self-extracting installer.
# Usage: ./Z-AgentHub-Setup-${VERSION}-linux.run [--prefix DIR] [--data-root DIR] [--no-desktop]
set -euo pipefail
VERSION="${VERSION}"
SELF="\${BASH_SOURCE[0]}"
ARCHIVE_LINE="\$(awk '/^__ZAH_ARCHIVE_BELOW__\$/ { print NR + 1; exit 0 }' "\$SELF")"
TMP="\$(mktemp -d "\${TMPDIR:-/tmp}/z-agenthub-setup.XXXXXX")"
cleanup() { rm -rf "\$TMP"; }
trap cleanup EXIT
tail -n +"\$ARCHIVE_LINE" "\$SELF" | tar -xz -C "\$TMP"
bash "\$TMP/payload/install.sh" --payload "\$TMP/payload" --version "\$VERSION" "\$@"
exit 0
__ZAH_ARCHIVE_BELOW__
EOF
chmod +x "$STAGE/header.sh"

echo "==> 压缩 payload 并拼接为 .run"
tar -C "$STAGE" -czf "$STAGE/payload.tar.gz" payload
cat "$STAGE/header.sh" "$STAGE/payload.tar.gz" > "$OUT/$NAME"
chmod +x "$OUT/$NAME"

echo "==> 生成 SHA256"
(
    cd "$OUT"
    if command -v sha256sum >/dev/null 2>&1; then
        sha256sum "$NAME" > "$NAME.sha256.txt"
    else
        shasum -a 256 "$NAME" > "$NAME.sha256.txt"
    fi
)

echo "==> 完成"
ls -lh "$OUT/$NAME"
cat "$OUT/$NAME.sha256.txt"