#!/usr/bin/env python3
import hashlib
import lzma
import struct
import subprocess
import sys
from pathlib import Path
from uuid import UUID


def require(condition, message):
    if not condition:
        raise SystemExit(message)


def fit_property(node, name, value_type):
    return subprocess.check_output(
        ["fdtget", "-t", value_type, str(fit_path), node, name], text=True
    ).strip()


image_path, idblock_path, fit_path, ddr_path, fd_path = map(Path, sys.argv[1:])
image = image_path.read_bytes()
idblock = idblock_path.read_bytes()
fit = fit_path.read_bytes()
firmware = fd_path.read_bytes()
sector = 512
fit_lba = 20480
fit_capacity = (30720 - fit_lba) * sector
require(len(image) == 16 * 1024 * 1024, "Unexpected raw image size")
require(len(idblock) <= (fit_lba - 64) * sector, "ID block overlaps the FIT")
require(len(fit) <= fit_capacity, "FIT exceeds its GPT partition")
require(image[64 * sector : 64 * sector + len(idblock)] == idblock,
        "Image ID block mismatch")
require(ddr_path.read_bytes() in idblock, "ID block does not contain the exact DDR blob")
require(image[fit_lba * sector : fit_lba * sector + len(fit)] == fit, "Image FIT mismatch")
magic, fdt_size = struct.unpack_from(">II", fit)
require(magic == 0xD00DFEED, "Invalid FIT header")
uefi_offset = int(fit_property("/images/uboot", "data-position", "x"), 16)
uefi_size = int(fit_property("/images/uboot", "data-size", "x"), 16)
require(uefi_offset == 0x100000 and uefi_size == 0x200000, "Unexpected firmware layout")
require(len(firmware) == uefi_size, "Incorrect UEFI firmware size")
require(fit[uefi_offset : uefi_offset + uefi_size] == firmware, "UEFI firmware mismatch")
require(firmware[40:44] == b"_FVH", "UEFI volume header missing")

# Rockchip mkimage aligns the external data area to a 512-byte boundary.
external_base = (fdt_size + sector - 1) // sector * sector
for name in ("atf-1", "atf-2", "atf-3", "atf-4", "atf-5", "atf-6", "optee", "fdt"):
    node = f"/images/{name}"
    offset = external_base + int(fit_property(node, "data-offset", "x"), 16)
    length = int(fit_property(node, "data-size", "x"), 16)
    data = fit[offset : offset + length]
    digest = bytes(int(byte, 16) for byte in fit_property(node + "/hash", "value", "bx").split())
    require(len(data) == length and hashlib.sha256(data).digest() == digest,
            f"FIT payload hash mismatch: {name}")
    if name == "fdt":
        require(data == Path("dtb/rk3566-torder-r10d.dtb").read_bytes(),
                "R10D device tree mismatch")

# Read the compressed DXE volume from the firmware embedded in the image.
container_guid = UUID("9E21FD93-9C72-4C15-8C4B-E77F1DB2D792").bytes_le
container = firmware.find(container_guid)
require(container >= 0, "DXE volume file is missing")
section = container + 24
section_size = int.from_bytes(firmware[section : section + 3], "little")
lzma_guid = UUID("EE4E5898-3914-4259-9D6E-DC7BD79403CF").bytes_le
require(firmware[section + 3] == 2 and firmware[section + 4 : section + 20] == lzma_guid,
        "DXE volume is not in the expected LZMA section")
data_offset = struct.unpack_from("<H", firmware, section + 20)[0]
compressed = firmware[section + data_offset : section + section_size]
try:
    fv = lzma.decompress(compressed, format=lzma.FORMAT_ALONE)
except lzma.LZMAError as error:
    raise SystemExit(f"Cannot decompress the DXE volume: {error}") from error
require((fd_path.parent / "FVMAIN.Fv").read_bytes() in fv, "DXE firmware volume mismatch")
shell_guid = UUID("7C04A583-9E3E-4F1C-AD65-E05268D0B4D1").bytes_le
shell_start = fv.find(shell_guid)
require(shell_start >= 0, "UEFI Shell file is absent from the DXE firmware volume")
shell_file_size = int.from_bytes(fv[shell_start + 20 : shell_start + 23], "little")
shell_file = fv[shell_start : shell_start + shell_file_size]
pe_offset = shell_file.find(b"MZ")
require(pe_offset >= 0, "UEFI Shell executable is missing from the firmware file")
coff_offset = pe_offset + struct.unpack_from("<I", shell_file, pe_offset + 60)[0]
require(shell_file[coff_offset : coff_offset + 6] == b"PE\0\0\x64\xaa",
        "UEFI Shell executable is not AArch64")
print("Verified GPT payloads, unchanged 780 MHz DDR, R10D DTB and embedded AArch64 UEFI Shell")
print(f"UEFI firmware SHA256: {hashlib.sha256(firmware).hexdigest()}")
