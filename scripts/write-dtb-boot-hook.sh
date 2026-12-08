#!/usr/bin/env bash
set -euo pipefail
stage=${1:?package staging directory required}
board=${2:?board required}
abi=${3:?kernel ABI required}
version=${4:?package version required}
[[ $board == tx1 || $board == nano ]]
[[ $abi =~ ^6\.12\.[0-9]+-tegra-tx1$ && $version =~ ^6\.12\.[0-9]+-[0-9][A-Za-z0-9.+~]*$ ]]
cat > "$stage/DEBIAN/postinst" <<SCRIPT
#!/bin/sh
set -e
if [ "\$1" = configure ]; then
    /usr/lib/linux-image-$abi/debian-tegra-extlinux '$abi' '$version' --board '$board'
fi
SCRIPT
chmod 755 "$stage/DEBIAN/postinst"
