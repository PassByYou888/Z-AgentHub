#!/usr/bin/env bash
# Fetch the glibc 2.39 / libstdc++ runtime bundle used by the Linux CUDA installer.
#
# The upstream llama.cpp Linux CUDA binaries are built on Ubuntu 24.04 and require
# GLIBC 2.38+ / GLIBCXX 3.4.32.  Z-AgentHub ships this self-contained loader bundle in
# runtime/llama/cuda/glibc-compat/ and launches llama-server through it, so hosts with
# an older glibc (e.g. Ubuntu 22.04 / glibc 2.35) still work without touching system libs.
#
# Usage:
#   bash installer/linux/fetch_glibc_compat.sh
#   GLIBC_COMPAT_MIRROR=https://mirrors.ustc.edu.cn/ubuntu/pool/main bash installer/linux/fetch_glibc_compat.sh
#
# Output: installer/cache/glibc-2.39-x64/ (ld-linux-x86-64.so.2 + libc + libstdc++ + libgcc)
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO="$(cd "$HERE/../.." && pwd)"
DEST="${GLIBC_COMPAT_DEST:-$REPO/installer/cache/glibc-2.39-x64}"
MIRROR="${GLIBC_COMPAT_MIRROR:-http://mirrors.aliyun.com/ubuntu/pool/main}"

DEB_LIBC="glibc/libc6_2.39-0ubuntu8.14_amd64.deb"
DEB_GCC="gcc-14/libstdc%2B%2B6_14.2.0-4ubuntu2~24.04.2_amd64.deb"
DEB_LIBGCC="gcc-14/libgcc-s1_14.2.0-4ubuntu2~24.04.2_amd64.deb"

for tool in curl dpkg-deb; do
    command -v "$tool" >/dev/null 2>&1 || { echo "缺少构建工具：$tool" >&2; exit 1; }
done

TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
for deb in "$DEB_LIBC" "$DEB_GCC" "$DEB_LIBGCC"; do
    name="$(basename "$deb" | sed 's/%2B/+/g')"
    echo "==> 下载 ${name}"
    curl -fsSL --retry 3 --retry-delay 2 -o "$TMP/$name" "$MIRROR/$deb"
    dpkg-deb -x "$TMP/$name" "$TMP/root"
done

mkdir -p "$DEST"
LIBDIR="$TMP/root/usr/lib/x86_64-linux-gnu"
for f in ld-linux-x86-64.so.2 libc.so.6 libm.so.6 libpthread.so.0 libdl.so.2 \
         librt.so.1 libresolv.so.2 libgcc_s.so.1 libstdc++.so.6.0.33; do
    cp -f "$LIBDIR/$f" "$DEST/$f"
done
chmod +x "$DEST/ld-linux-x86-64.so.2"
ln -sf libstdc++.so.6.0.33 "$DEST/libstdc++.so.6"
cp -f "$TMP/root/usr/share/doc/libc6/copyright" "$DEST/LICENSE-glibc.txt"
echo "==> glibc 2.39 兼容运行时已就绪：$DEST"
ls -1 "$DEST"