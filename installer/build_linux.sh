#!/usr/bin/env bash
# Build the Z-AgentHub Linux self-extracting installer.
#
# Usage (from anywhere, inside a Linux checkout of Z-AgentHub):
#   bash installer/build_linux.sh --variant cpu|vulkan|cuda [--version 1.1.3] [--out DIR]
#   bash installer/build_linux.sh --all-variants
#   [--llama-tag b13723]   pinned ggml-org/llama.cpp release tag
#
# Output:
#   dist/Z-AgentHub-Setup-<version>-linux-<variant>.run            (chmod +x, self-extracting)
#   dist/Z-AgentHub-Setup-<version>-linux-<variant>.run.sha256.txt
#
# The package contains the Hub runtime (src/), Web console assets, docs, brand icons,
# Weaver demo docs, the Linux install script, launcher/systemd/.desktop templates and ONE
# bundled llama.cpp runtime variant under runtime/llama/<variant>/ (llama-server + shared libs).
# No model weights or API keys are bundled.
set -euo pipefail

VERSION="1.1.3"
VARIANT="cpu"
ALL_VARIANTS=0
LLAMA_TAG="b13723"
OUT=""
while [ $# -gt 0 ]; do
    case "$1" in
        --version) VERSION="$2"; shift 2 ;;
        --out) OUT="$2"; shift 2 ;;
        --variant) VARIANT="$2"; shift 2 ;;
        --all-variants) ALL_VARIANTS=1; shift ;;
        --llama-tag) LLAMA_TAG="$2"; shift 2 ;;
        -h|--help) sed -n '2,19p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
        *) echo "未知参数：$1" >&2; exit 2 ;;
    esac
done

case "$VARIANT" in
    cpu|vulkan|cuda) ;;
    *) echo "未知的 llama.cpp 变体：$VARIANT（可选 cpu / vulkan / cuda）" >&2; exit 2 ;;
esac

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO="$(cd "$HERE/.." && pwd)"
OUT="${OUT:-$REPO/dist}"
if [ "$ALL_VARIANTS" = "1" ]; then
    for _v in cpu vulkan cuda; do
        bash "$0" --version "$VERSION" --out "$OUT" --variant "$_v" --llama-tag "$LLAMA_TAG"
    done
    exit 0
fi
STAGE="$REPO/build/linux-stage"
PAYLOAD="$STAGE/payload"
NAME="Z-AgentHub-Setup-${VERSION}-linux-${VARIANT}.run"
LLAMA_CACHE="$REPO/installer/cache/llama/$LLAMA_TAG"

for tool in tar gzip awk sed sha256sum curl; do
    command -v "$tool" >/dev/null 2>&1 || { echo "缺少构建工具：$tool" >&2; exit 1; }
done

get_llama_asset() {
    local name="$1"
    mkdir -p "$LLAMA_CACHE"
    local dest="$LLAMA_CACHE/$name"
    if [ ! -s "$dest" ]; then
        echo "==> 下载 llama.cpp 资产：$name" >&2
        curl -L --fail --retry 3 --retry-delay 2 -o "$dest.part" \
            "https://github.com/ggml-org/llama.cpp/releases/download/${LLAMA_TAG}/${name}"
        mv -f "$dest.part" "$dest"
    fi
    printf '%s\n' "$dest"
}

echo "==> Z-AgentHub Linux 安装包构建 ${VERSION} · ${VARIANT} （llama.cpp ${LLAMA_TAG}）"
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
copy_tree installer/linux "$PAYLOAD/installer"
cp -f "$REPO/installer/linux/install.sh" "$PAYLOAD/install.sh"
chmod +x "$PAYLOAD/install.sh"
for f in "$PAYLOAD/installer/linux/launchers/"*; do chmod +x "$f"; done

for f in README.md README_en.md LICENSE requirements.txt z_agenthub.example.json; do
    [ -f "$REPO/$f" ] && cp -f "$REPO/$f" "$PAYLOAD/$f"
done

# ---- 内置 llama.cpp 运行时（runtime/llama/<variant>/：llama-server + 共享库）----
case "$VARIANT" in
    cpu)    LLAMA_ASSETS=("llama-${LLAMA_TAG}-bin-ubuntu-x64.tar.gz") ;;
    vulkan) LLAMA_ASSETS=("llama-${LLAMA_TAG}-bin-ubuntu-vulkan-x64.tar.gz") ;;
    cuda)   LLAMA_ASSETS=("llama-${LLAMA_TAG}-bin-ubuntu-cuda-12.8-x64.tar.gz" "cudart-llama-${LLAMA_TAG}-bin-ubuntu-cuda-12.8-x64.tar.gz") ;;
esac
RT_DIR="$PAYLOAD/runtime/llama/$VARIANT"
mkdir -p "$RT_DIR"
LLAMA_EXTRACT="$STAGE/llama-extract"
rm -rf "$LLAMA_EXTRACT"
for asset in "${LLAMA_ASSETS[@]}"; do
    archive="$(get_llama_asset "$asset")"
    sub="$LLAMA_EXTRACT/${asset%.tar.gz}"
    mkdir -p "$sub"
    tar -xzf "$archive" -C "$sub"
    server="$(find "$sub" -type f -name 'llama-server' | head -n 1)"
    if [ -n "$server" ]; then
        cp -a "$server" "$RT_DIR/llama-server"
        chmod +x "$RT_DIR/llama-server"
    fi
    while IFS= read -r -d '' so; do
        cp -a "$so" "$RT_DIR/$(basename "$so")"
    done < <(find "$sub" \( -type f -o -type l \) -name '*.so*' -print0)
    if [ -z "${LLAMA_LICENSE_DONE:-}" ]; then
        lic="$(find "$sub" -type f -name 'LICENSE*' | head -n 1)"
        if [ -n "$lic" ]; then cp -f "$lic" "$RT_DIR/LICENSE-llama.cpp.txt"; LLAMA_LICENSE_DONE=1; fi
    fi
done
if [ ! -f "$RT_DIR/llama-server" ]; then
    echo "内置 llama.cpp 运行时缺少 llama-server（${VARIANT}）" >&2
    exit 1
fi
if [ ! -f "$RT_DIR/LICENSE-llama.cpp.txt" ] && [ -f "$REPO/LICENSE" ]; then
    echo "llama.cpp license not found in archive; please add LICENSES/llama.cpp.LICENSE.txt" >&2
fi
cat > "$RT_DIR/BUILD.txt" <<EOF
Z-AgentHub bundled llama.cpp runtime
variant=${VARIANT}
tag=${LLAMA_TAG}
assets=${LLAMA_ASSETS[*]}
source=https://github.com/ggml-org/llama.cpp/releases/tag/${LLAMA_TAG}
license=MIT (see LICENSE-llama.cpp.txt)
EOF
# CUDA 上游 Linux 构建基于 Ubuntu 24.04（要求 GLIBC 2.38 与 GLIBCXX 3.4.32）。
# 包内附带独立 glibc 2.39 加载器与运行库，由 llama-server 包装脚本显式调用，
# 让 Ubuntu 22.04 等较旧发行版也能直接运行，且不改动宿主系统的 glibc。
GLIBC_COMPAT_DIR="$REPO/installer/cache/glibc-2.39-x64"
if [ "$VARIANT" = "cuda" ] && [ -x "$GLIBC_COMPAT_DIR/ld-linux-x86-64.so.2" ]; then
    mv "$RT_DIR/llama-server" "$RT_DIR/llama-server.bin"
    mkdir -p "$RT_DIR/glibc-compat"
    cp -a "$GLIBC_COMPAT_DIR"/. "$RT_DIR/glibc-compat/"
    cat > "$RT_DIR/llama-server" <<'WRAP'
#!/bin/sh
# Z-AgentHub bundled CUDA llama-server wrapper:
# run the upstream binary with its bundled glibc 2.39 loader so older distros work too.
DIR="$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)"
exec "$DIR/glibc-compat/ld-linux-x86-64.so.2" \
    --library-path "$DIR/glibc-compat:$DIR" \
    "$DIR/llama-server.bin" "$@"
WRAP
    chmod +x "$RT_DIR/llama-server"
    printf '%s\n' 'glibc_compat=2.39 bundled (ld-linux + libc + libstdc++); entry=llama-server wrapper' >> "$RT_DIR/BUILD.txt"
    echo "==> 已附加 glibc 2.39 兼容运行时（CUDA）"
fi
rm -rf "$LLAMA_EXTRACT"
echo "==> 内置运行时完成：${VARIANT} · $(du -sh "$RT_DIR" | awk '{print $1}')"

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
if [ "${ZAH_GZIP_LEVEL:-}" = "" ]; then
    if [ "$VARIANT" = "cuda" ]; then ZAH_GZIP_LEVEL=1; else ZAH_GZIP_LEVEL=6; fi
fi
tar -C "$STAGE" -cf "$STAGE/payload.tar" payload
gzip -n -"$ZAH_GZIP_LEVEL" -c "$STAGE/payload.tar" > "$STAGE/payload.tar.gz"
rm -f "$STAGE/payload.tar"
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