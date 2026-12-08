#!/usr/bin/env bash
set -euo pipefail
source "$(dirname "$0")/../kernel/source.env"
cd "${1:?package directory required}"
shopt -s nullglob
debs=(*.deb)
(( ${#debs[@]} == 6 ))
image=linux-image-$DEBIAN_KERNEL_ABI
for pkg in "$image" "linux-headers-$DEBIAN_KERNEL_ABI" \
  debian-tegra-{nvmap,nvgpu}-tx1 debian-tegra-{tx1,nano}-device-tree; do
  file=${pkg}_${DEBIAN_KERNEL_VERSION}_arm64.deb
  test "$(dpkg-deb -f "$file" Package)" = "$pkg"
  test "$(dpkg-deb -f "$file" Version)" = "$DEBIAN_KERNEL_VERSION"
  test "$(dpkg-deb -f "$file" Architecture)" = arm64
  case $pkg in
    debian-tegra-*)
      deps=$(dpkg-deb -f "$file" Depends)
      [[ ", $deps," == *", $image (= $DEBIAN_KERNEL_VERSION),"* ]] ;;
  esac
done
sha256sum -- *.deb > SHA256SUMS
