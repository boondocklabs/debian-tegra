#!/usr/bin/env bash
# Run in a clean Debian 13 container using only these authenticated suites.
set -euo pipefail
cd "$(dirname "$0")/.."
source kernel/source.env
[[ $TEGRA_REVISION =~ ^[1-9][0-9]*$ ]]

scratch=$(mktemp -d)
trap 'rm -rf "$scratch"' EXIT
cat >"$scratch/sources.list" <<'APT'
deb [signed-by=/usr/share/keyrings/debian-archive-keyring.gpg] http://deb.debian.org/debian trixie main
deb [signed-by=/usr/share/keyrings/debian-archive-keyring.gpg] http://deb.debian.org/debian trixie-updates main
deb [signed-by=/usr/share/keyrings/debian-archive-keyring.gpg] http://deb.debian.org/debian-security trixie-security main
APT
mkdir -p "$scratch/lists/partial"
chmod 755 "$scratch"
options=(-o "Dir::Etc::sourcelist=$scratch/sources.list" -o Dir::Etc::sourceparts=-
         -o "Dir::State::lists=$scratch/lists")
apt-get "${options[@]}" -o APT::Update::Error-Mode=any update >&2
record=$(apt-cache "${options[@]}" --no-all-versions show linux-source-6.12)
field() { printf '%s\n' "$record" | awk -v key="$1:" '$1 == key {print $2; n++} END {if (n != 1) exit 1}'; }
version=$(field Version)
sha=$(field SHA256)
filename=$(field Filename)
[[ $version =~ ^(6\.12\.[0-9]+)-[0-9]+([+~][A-Za-z0-9.+~]+)?$ ]]
abi=${BASH_REMATCH[1]}-tegra-tx1
[[ $sha =~ ^[a-f0-9]{64}$ ]]
dpkg --compare-versions "$version" ge "$DEBIAN_SOURCE_VERSION" || {
  echo "Debian candidate is older than the checked-in source pin" >&2
  exit 1
}
package=linux-source-6.12_${version}_all.deb
case $filename in
  "pool/updates/main/l/linux/$package") archive=https://deb.debian.org/debian-security ;;
  "pool/main/l/linux/$package") archive=https://deb.debian.org/debian ;;
  *) echo "Unexpected Debian source bundle path: $filename" >&2; exit 1 ;;
esac
printf '%s\n' "DEBIAN_SOURCE_VERSION=$version" "DEBIAN_SOURCE_URL=$archive/$filename" \
  "DEBIAN_SOURCE_SHA256=$sha" "DEBIAN_KERNEL_ABI=$abi" "TEGRA_REVISION=$TEGRA_REVISION" \
  "DEBIAN_KERNEL_VERSION=$version+tegra$TEGRA_REVISION"
