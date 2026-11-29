#!/usr/bin/env bash
set -eo pipefail

project_dir=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
source_dir=${EDK2_R10D_SOURCE:-"$HOME/torder-source/edk2-r10d"}
upstream=https://github.com/jaredmcneill/quartz64_uefi.git
revision=c1ecd45bc7db5a36515acf36b67c4ecaa6270a93
jobs=${EDK2_R10D_JOBS:-10}
output_dir="$project_dir/output"
mkdir -p "$project_dir/logs" "$output_dir"

cd "$project_dir/inputs"
sha256sum -c SHA256SUMS

if [[ ! -d "$source_dir/.git" ]]; then
    git clone --branch v2.0 --depth 1 "$upstream" "$source_dir"
fi
cd "$source_dir"
if [[ "$(git rev-parse HEAD)" != "$revision" ]]; then
    echo "Expected quartz64_uefi v2.0 at $revision in $source_dir" >&2
    exit 1
fi

git submodule update --init --depth 1 edk2
# Use edk2's pinned direct dependencies. Mbed TLS's framework is the only nested
# dependency needed here. OpenSSL's nested submodules are for its own tests.
git -C edk2 submodule update --init --depth 1 --jobs "$jobs"
git -C edk2/CryptoPkg/Library/MbedTlsLib/mbedtls submodule update --init --depth 1 framework

patch_file="$project_dir/platform/r10d-shell.patch"
if ! git apply --reverse --check "$patch_file" 2>/dev/null; then
    git apply "$patch_file"
fi

board_dir=edk2-rockchip/Platform/Torder/Torder-R10D
install -d "$board_dir"
install -m 0644 "$project_dir/platform/"Torder-R10D.{dsc,fdf.inc} "$board_dir/"

export WORKSPACE="$PWD"
export PACKAGES_PATH="$PWD/edk2:$PWD/edk2-rockchip"
export GCC_AARCH64_PREFIX=aarch64-linux-gnu-
export PYTHON_COMMAND=python3

. edk2/edksetup.sh
make -C edk2/BaseTools -j"$jobs"
build -n "$jobs" -b DEBUG -a AARCH64 -t GCC \
    --pcd gEfiMdePkgTokenSpaceGuid.PcdUartDefaultBaudRate=1500000 \
    -D FIRMWARE_VER=R10D-UEFI-Shell-v0.1 \
    -p Platform/Torder/Torder-R10D/Torder-R10D.dsc

bash "$project_dir/package.sh" "$source_dir" "$project_dir/inputs" "$output_dir"
