#!/usr/bin/env bash
# Inject the ABI-specific SD boot helper into the assembled kernel .deb.
set -euo pipefail
deb=$(realpath "${1:?kernel deb required}")
abi=${2:?kernel abi required}
version=${3:?package version required}
helper=$(dirname "$0")/../device-tree/boot/debian-tegra-extlinux
[[ $abi =~ ^6\.12\.[0-9]+-tegra-tx1$ && $version =~ ^6\.12\.[0-9]+-[0-9][A-Za-z0-9.+~]*$ ]]
test "$(dpkg-deb -f "$deb" Package)" = "linux-image-$abi"
test "$(dpkg-deb -f "$deb" Version)" = "$version"

work=$(mktemp -d)
trap 'rm -rf "$work"; rm -f "$deb.partial"' EXIT
dpkg-deb --raw-extract "$deb" "$work/package"
path="usr/lib/linux-image-$abi/debian-tegra-extlinux"
install -D -m 755 "$helper" "$work/package/$path"
postinst=$work/package/DEBIAN/postinst
test "$(tail -n 1 "$postinst")" = 'exit 0'
sed -i '$d' "$postinst"
cat >>"$postinst" <<SCRIPT
# A matching DTB package calls this again when installed after the kernel.
if [ "\$1" = configure ] && [ -x /usr/bin/python3 ]; then
    /$path '$abi' '$version'
fi
exit 0
SCRIPT
if [[ -f $work/package/DEBIAN/md5sums ]]; then
  (cd "$work/package" && md5sum "$path" >>DEBIAN/md5sums)
fi
dpkg-deb --build --root-owner-group "$work/package" "$deb.partial"
mv -f "$deb.partial" "$deb"
