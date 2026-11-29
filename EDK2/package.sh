#!/usr/bin/env bash
set -euo pipefail

source_dir=$(realpath -- "$1")
input_dir=$(realpath -- "$2")
output_dir=$(realpath -- "$3")
project_dir=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
rkbin="$source_dir/edk2-rockchip-non-osi/rkbin"
firmware="$source_dir/Build/${4:-Torder-R10D}/DEBUG_GCC"
fd="$firmware/FV/RK356X_EFI.fd"
image_name=${5:-Torder-R10D-EDK2-UEFI-Shell-780MHz.img}
stage=$(mktemp -d)
trap 'rm -r -- "$stage"' EXIT

cd "$stage"
ln -s "$rkbin/bin" bin
ln -s "$rkbin/tools" tools
mkdir dtb
cp "$input_dir/rk3566-torder-r10d.dtb" dtb/
cp "$input_dir/rk3568_ddr_780MHz_v1.10.bin" R10D-DDR.bin

sed -E 's@bin/rk35/rk3568_ddr_[^[:space:]]+\.bin@R10D-DDR.bin@g; s@^PATH=.*@PATH=R10D-loader.bin@' \
    "$rkbin/RKBOOT/RK3568MINIALL.ini" > R10D.ini
./tools/boot_merger R10D.ini
./tools/boot_merger unpack -i R10D-loader.bin -o .
cat FlashHead.bin FlashData.bin FlashBoot.bin > idblock.bin

bl31=$(sed -n 's/^PATH=\(.*_bl31_.*\.elf\)$/\1/p' "$rkbin/RKTRUST/RK3568TRUST.ini")
mkdir -p edk2-rockchip-non-osi
ln -s "$rkbin" edk2-rockchip-non-osi/rkbin
python3 "$source_dir/scripts/extractbl31.py" "$rkbin/$bl31"
sed 's/@BOARDTYPE@/rk3566-torder-r10d/g' "$source_dir/uefi.its" > R10D.its
./tools/mkimage -f R10D.its -E R10D.itb
dd if="$fd" of=R10D.itb bs=512 seek=2048 conv=notrunc status=none

truncate -s 16M "$image_name"
sgdisk --clear --set-alignment=1 \
    --new=1:64:20479 --change-name=1:loader \
    --new=2:20480:30719 --change-name=2:uboot "$image_name"
dd if=idblock.bin of="$image_name" bs=512 seek=64 conv=notrunc status=none
dd if=R10D.itb of="$image_name" bs=512 seek=20480 conv=notrunc status=none
sgdisk --verify "$image_name"
python3 "$project_dir/verify-image.py" "$image_name" idblock.bin R10D.itb "$input_dir/rk3568_ddr_780MHz_v1.10.bin" "$fd"
sha256sum "$image_name" > SHA256SUMS
install -m 0644 "$image_name" SHA256SUMS "$output_dir/"
cat "$output_dir/SHA256SUMS"
