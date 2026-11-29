#!/usr/bin/env bash
set -euo pipefail

project_dir=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
adk_dir=${1:-"$HOME/torder-source/r10d-winpe-adk/Program Files/Windows Kits/10/Assessment and Deployment Kit/Windows Preinstallation Environment/arm64"}
output_dir="$project_dir/output/winpe"
image_name=Windows11-ADK-25398-ARM64-WinPE-USB.img
mkdir -p "$output_dir"
stage=$(mktemp -d)
trap 'rm -r -- "$stage"' EXIT
cd "$stage"

test -r "$adk_dir/Media/EFI/Boot/bootaa64.efi"
test -r "$adk_dir/Media/EFI/Microsoft/Boot/BCD"
test -r "$adk_dir/Media/Boot/boot.sdi"
wimlib-imagex info "$adk_dir/en-us/winpe.wim" | tee wiminfo.txt
grep -Eq 'Architecture:[[:space:]]+ARM64' wiminfo.txt
grep -Eq 'Build:[[:space:]]+25398' wiminfo.txt
file "$adk_dir/Media/EFI/Boot/bootaa64.efi" | grep -Ei 'Aarch64|ARM64'

cp -r "$adk_dir/Media" media
mkdir -p media/sources
cp "$adk_dir/en-us/winpe.wim" media/sources/boot.wim

start=2048
end=1046527
truncate -s 512M "$image_name"
sgdisk --clear --new=1:"$start":"$end" --typecode=1:ef00 --change-name=1:WINPE "$image_name"
fat="$image_name@@$((start * 512))"
mformat -i "$fat" -F -T "$((end - start + 1))" -H "$start" -v R10DWINPE ::
mcopy -i "$fat" -s media/* ::/
sgdisk --verify "$image_name"

for file in EFI/Boot/bootaa64.efi EFI/Microsoft/Boot/BCD Boot/boot.sdi sources/boot.wim; do
    mcopy -i "$fat" "::/$file" readback.bin
    cmp "media/$file" readback.bin
    rm -- readback.bin
    printf '%s verified\n' "$file"
done
sha256sum "$image_name" > WINPE-USB-SHA256SUMS
install -m 0644 "$image_name" WINPE-USB-SHA256SUMS "$output_dir/"
cat WINPE-USB-SHA256SUMS
