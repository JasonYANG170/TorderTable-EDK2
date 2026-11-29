#!/usr/bin/env bash
set -eo pipefail

project_dir=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
base_dir=${EDK2_R10D_SOURCE:-"$HOME/torder-source/edk2-r10d"}
source_dir=${EDK2_R10D_WINPE_SOURCE:-"$HOME/torder-source/edk2-r10d-winpe"}
revision=c1ecd45bc7db5a36515acf36b67c4ecaa6270a93
jobs=${EDK2_R10D_JOBS:-10}
output_dir="$project_dir/output/winpe"
firmware_version=R10D-UEFI-WinPE-v0.3
image_name=Torder-R10D-EDK2-WinPE-780MHz.img
profile_args=()

if [[ "${1:-}" == --xhci-only-acpi && $# == 1 ]]; then
    output_dir="$output_dir/xhci-only-acpi"
    firmware_version=R10D-UEFI-WinPE-v0.4-xhci-only-acpi
    image_name=Torder-R10D-EDK2-WinPE-780MHz-XHCI-ACPI.img
    profile_args+=(--xhci-only-acpi)
    shift
elif (( $# != 0 )); then
    echo "Usage: $0 [--xhci-only-acpi]" >&2
    exit 2
fi

cd "$project_dir/inputs"
sha256sum -c SHA256SUMS
test -f "$base_dir/edk2/edksetup.sh"
if [[ ! -d "$source_dir/.git" ]]; then
    git clone --no-hardlinks --depth 1 --branch v2.0 "file://$(realpath -- "$base_dir")" "$source_dir"
fi
cd "$source_dir"
if [[ "$(git rev-parse HEAD)" != "$revision" ]]; then
    echo "Expected quartz64_uefi v2.0 at $revision in $source_dir" >&2
    exit 1
fi

if [[ -L edk2 && "$(realpath edk2)" == "$(realpath "$base_dir/edk2")" ]]; then
    unlink edk2
fi
if [[ ! -f edk2/edksetup.sh ]]; then
    mkdir -p edk2
    cp -a --reflink=auto "$base_dir/edk2/." edk2/
fi
mkdir -p Conf "$output_dir"
patch_file="$project_dir/platform/r10d-shell.patch"
if ! git apply --reverse --check "$patch_file" 2>/dev/null; then
    git apply "$patch_file"
fi
python3 "$project_dir/winpe/configure-winpe.py" "$source_dir" "$project_dir" "${profile_args[@]}"

export WORKSPACE="$PWD"
export CONF_PATH="$PWD/Conf"
export PACKAGES_PATH="$PWD/edk2:$PWD/edk2-rockchip"
export GCC_AARCH64_PREFIX=aarch64-linux-gnu-
export PYTHON_COMMAND=python3
. edk2/edksetup.sh
build -n "$jobs" -b DEBUG -a AARCH64 -t GCC \
    --pcd gEfiMdePkgTokenSpaceGuid.PcdUartDefaultBaudRate=1500000 \
    -D FIRMWARE_VER="$firmware_version" \
    -p Platform/Torder/Torder-R10D/Torder-R10D-WinPE.dsc

bash "$project_dir/package.sh" "$source_dir" "$project_dir/inputs" "$output_dir" \
    Torder-R10D-WinPE "$image_name"
