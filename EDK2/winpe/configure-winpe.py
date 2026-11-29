#!/usr/bin/env python3
"""Apply the R10D WinPE profile to a dedicated quartz64_uefi checkout."""
import argparse
import shutil
import subprocess
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("root", type=Path)
parser.add_argument("project", type=Path)
parser.add_argument("--xhci-only-acpi", action="store_true")
args = parser.parse_args()
root, project = args.root, args.project
assets = project / "winpe"
rockchip = root / "edk2-rockchip"
platform = rockchip / "Platform/Rockchip/Rk356x"
silicon = rockchip / "Silicon/Rockchip/Rk356x"
display = silicon / "Drivers/DisplayDxe"
board = rockchip / "Platform/Torder/Torder-R10D"
board.mkdir(parents=True, exist_ok=True)


def replace(path, old, new):
    content = path.read_text()
    if new in content:
        return
    if content.count(old) != 1:
        raise SystemExit(f"Unexpected upstream text in {path}: {old}")
    path.write_text(content.replace(old, new))


dsc = (project / "platform/Torder-R10D.dsc").read_text()
dsc = dsc.replace("E2649F4D-88BC-4680-8AC5-4ECD7A74DF62",
                  "05E874E4-6FD3-46BB-9112-E69DA2B3B1C3")
dsc = dsc.replace("= Torder-R10D\n", "= Torder-R10D-WinPE\n")
dsc = dsc.replace("/Torder-R10D.fdf.inc", "/Torder-R10D-WinPE.fdf.inc")
dsc += """
  gRk356xTokenSpaceGuid.PcdXhc0Status|0xF
  gRk356xTokenSpaceGuid.PcdEhc0Status|0xF
  gRk356xTokenSpaceGuid.PcdEhc1Status|0xF
  gRk356xTokenSpaceGuid.PcdOhc0Status|0xF
  gRk356xTokenSpaceGuid.PcdOhc1Status|0xF

[BuildOptions]
  GCC:*_*_*_CC_FLAGS = -DR10D_WINPE_TEST

[Components.common]
  Platform/Rockchip/Rk356x/AcpiTables/Torder-R10D-WinPE.inf
"""
(board / "Torder-R10D-WinPE.dsc").write_text(dsc)

(board / "Torder-R10D-WinPE.fdf.inc").write_text("""# SPDX-License-Identifier: BSD-2-Clause-Patent
INF Silicon/Rockchip/Rk356x/Drivers/DisplayDxe/DisplayDxe.inf
INF Silicon/Rockchip/Rk356x/Drivers/UsbHcdInitDxe/UsbHcd.inf
INF MdeModulePkg/Universal/Acpi/AcpiTableDxe/AcpiTableDxe.inf
INF MdeModulePkg/Universal/Acpi/BootGraphicsResourceTableDxe/BootGraphicsResourceTableDxe.inf
INF Platform/Rockchip/Rk356x/Drivers/PlatformAcpiDxe/PlatformAcpiDxe.inf
INF RuleOverride = ACPITABLE Platform/Rockchip/Rk356x/AcpiTables/Torder-R10D-WinPE.inf
INF MdeModulePkg/Universal/SmbiosDxe/SmbiosDxe.inf
INF Platform/Rockchip/Rk356x/Drivers/PlatformSmbiosDxe/PlatformSmbiosDxe.inf
""")

tables = platform / "AcpiTables"
acpi = (tables / "PineTab2.inf").read_text()
# PlatformAcpiDxe locates the board ACPI data by this shared file GUID.
assert "0FBE0D20-3528-4F07-838B-9A711C62654F" in acpi
acpi = acpi.replace("  PineTab2/Dsdt.asl", "  WinPeDsdt.asl").replace("  Mcfg.aslc\n", "")
(tables / "Torder-R10D-WinPE.inf").write_text(acpi)
dsdt = (assets / "WinPeDsdt.asl").read_text()
if args.xhci_only_acpi:
    # Keep the firmware's EHCI/OHCI DXE support for reading the WinPE RAM disk.
    # Describe only xHCI to the OS so it never binds the legacy controllers.
    usb2_include = '        include ("Usb2.asl")\n'
    if dsdt.count(usb2_include) != 1:
        raise SystemExit("WinPE DSDT must contain exactly one Usb2.asl include")
    dsdt = dsdt.replace(usb2_include, "")
(tables / "WinPeDsdt.asl").write_text(dsdt)

replace(tables / "Spcr.aslc",
        "  EFI_ACPI_SERIAL_PORT_CONSOLE_REDIRECTION_TABLE_BAUD_RATE_115200,",
        """#ifdef R10D_WINPE_TEST
  0,                      /* Leave the boot UART at its existing 1.5 Mbaud. */
#else
  EFI_ACPI_SERIAL_PORT_CONSOLE_REDIRECTION_TABLE_BAUD_RATE_115200,
#endif""")

shutil.copyfile(assets / "R10dPanel.c", display / "R10dPanel.c")
shutil.copyfile(assets / "R10dPanel.h", display / "R10dPanel.h")
dtb = project / "inputs/rk3566-torder-r10d.dtb"
panel = "/dsi@fe060000/panel@0"
data = subprocess.check_output(
    ["fdtget", "-t", "bx", dtb, panel, "panel-init-sequence"], text=True
)
sequence = bytes(int(item, 16) for item in data.split())
offset = 0
while offset < len(sequence):
    kind, delay, length = sequence[offset:offset + 3]
    if {0x05: 1, 0x15: 2}.get(kind) != length or offset + 3 + length > len(sequence):
        raise SystemExit(f"Unsupported panel packet at offset {offset}")
    offset += 3 + length
header = "/* R10D panel commands extracted from the pinned board DTB. */\n"
header += "STATIC CONST UINT8 mR10dPanelSequence[] = {\n"
for offset in range(0, len(sequence), 12):
    header += "  " + ", ".join(f"0x{byte:02x}" for byte in sequence[offset:offset + 12]) + ",\n"
(display / "R10dPanelSequence.h").write_text(header + "};\n")

replace(display / "DisplayDxe.inf", "  Vop2.c\n", "  Vop2.c\n  R10dPanel.c\n")
replace(display / "DisplayDxe.c", '#include "Vop2.h"\n',
        '#include "Vop2.h"\n#include "R10dPanel.h"\n')
replace(display / "DisplayDxe.c",
        'STATIC HDMI_DISPLAY_TIMING mDefaultTimings = {\n    .Vic = 4,',
        """STATIC HDMI_DISPLAY_TIMING mDefaultTimings = {
#ifdef R10D_WINPE_TEST
    .FrequencyKHz = 67000,
    .HDisplay = 800, .HSyncStart = 818, .HSyncEnd = 836, .HTotal = 854,
    .VDisplay = 1280, .VSyncStart = 1304, .VSyncEnd = 1308, .VTotal = 1316,
#else
    .Vic = 4,""")
replace(display / "DisplayDxe.c", "    .VDisplay = 720,  .VSyncStart = 725,  .VSyncEnd = 730,  .VTotal = 750,  .VSyncPol = TRUE,\n",
        "    .VDisplay = 720,  .VSyncStart = 725,  .VSyncEnd = 730,  .VTotal = 750,  .VSyncPol = TRUE,\n#endif\n")
replace(display / "DisplayDxe.c", "  /* Start HDMI TX */\n  DwHdmiEnable (&mPreferredTimings);",
        """#ifdef R10D_WINPE_TEST
  R10dPanelEnableVideo ();
#else
  DwHdmiEnable (&mPreferredTimings);
#endif""")
replace(display / "DisplayDxe.c", "  return Status;\n}\n\nSTATIC\nEFI_STATUS\nEFIAPI\nDriverSupported (\n  IN EFI_DRIVER_BINDING_PROTOCOL *This,",
        """#ifdef R10D_WINPE_TEST
  // Connect during DXE so the non-PCI panel has GOP before BDS boots USB.
  Status = gBS->ConnectController (mDevice, NULL, NULL, FALSE);
  if (EFI_ERROR (Status)) {
    DEBUG ((DEBUG_WARN, "R10D GOP unavailable: %r\\n", Status));
  }
  return EFI_SUCCESS;
#else
  return Status;
#endif
}

STATIC
EFI_STATUS
EFIAPI
DriverSupported (
  IN EFI_DRIVER_BINDING_PROTOCOL *This,""")
replace(display / "DisplayDxe.c", '  if (DwHdmiDetect (&mPreferredTimings) == FALSE) {',
        """#ifdef R10D_WINPE_TEST
  Status = R10dPanelPrepare ();
  if (EFI_ERROR (Status)) {
    goto Done;
  }
#else
  if (DwHdmiDetect (&mPreferredTimings) == FALSE) {""")
replace(display / "DisplayDxe.c", '    Status = EFI_NOT_FOUND;\n    goto Done;\n  }\n',
        '    Status = EFI_NOT_FOUND;\n    goto Done;\n  }\n#endif\n')
replace(display / "DisplayDxe.c", '  DisplaySetMode (&gDisplayProto, 0);',
        """  Status = DisplaySetMode (&gDisplayProto, 0);
  if (EFI_ERROR (Status)) {
    goto Done;
  }""")
replace(display / "DisplayDxe.c", '    if (gDisplayProto.Mode->Info != NULL) {',
        '    if (gDisplayProto.Mode != NULL && gDisplayProto.Mode->Info != NULL) {')

vop = display / "Vop2.c"
replace(vop, '#include <IndustryStandard/Rk356x.h>\n',
        '#include <IndustryStandard/Rk356x.h>\n#include <IndustryStandard/Rk356xCru.h>\n')
replace(vop, '    CruSetHdmiClockRate (mCurrentTimings->FrequencyKHz * 1000);',
        """#ifdef R10D_WINPE_TEST
    // VP0 uses HPLL at 603 MHz divided by 9, matching stock's 67 MHz pixel clock.
    CruSetHdmiClockRate (603000000);
    MmioWrite32 (CRU_CLKSEL_CON (39), (0x0cffU << 16) | 8U);
#else
    CruSetHdmiClockRate (mCurrentTimings->FrequencyKHz * 1000);
#endif""")
replace(vop, '    /* Enable HDMI interface */',
        """#ifdef R10D_WINPE_TEST
    // Route MIPI0 to VP0. Keep the input timings active-low as in the panel DT.
    MmioAndThenOr32 (VOP2_SYS_DSP_INFACE_EN, ~(BIT1 | (3U << 16)), BIT4);
    MmioAndThenOr32 (VOP2_SYS_DSP_INFACE_POL, ~(0xfU << 16),
                     VOP2_SYS_DSP_INFACE_POL_REGDONE_IMD_EN);
#else
    /* Enable HDMI interface */""")
replace(vop, '    MmioWrite32 (VOP2_SYS_DSP_INFACE_POL, Val);\n',
        '    MmioWrite32 (VOP2_SYS_DSP_INFACE_POL, Val);\n#endif\n')
replace(vop, '    Val |= VOP2_POSTn_DSP_CTRL_DSP_OUT_MODE_30BIT;',
        """#ifdef R10D_WINPE_TEST
    Val |= VOP2_POSTn_DSP_CTRL_DSP_OUT_MODE_24BIT;
#else
    Val |= VOP2_POSTn_DSP_CTRL_DSP_OUT_MODE_30BIT;
#endif""")
replace(silicon / "Library/CruLib/CruLib.c", "STATIC CRU_PLL_RATE CruPllRates[] = {\n",
        """STATIC CRU_PLL_RATE CruPllRates[] = {
    { .Rate = 603000000, .RefDiv = 2, .FbDiv = 201, .PostDiv1 = 4, .PostDiv2 = 1, .Dsmpd = 1, .Frac = 0 },
""")

usb = silicon / "Drivers/UsbHcdInitDxe"
replace(usb / "UsbHcd.c", '#include "UsbHcd.h"',
        '#include "UsbHcd.h"\n#include "R10dUsb.h"')
replace(usb / "UsbHcd.c", '  /* Enable USB PHYs */',
        """#ifdef R10D_WINPE_TEST
  R10dInitHostPower ();
#endif

  /* Enable USB PHYs */""")
replace(usb / "UsbHcd.c", '  MmioAndThenOr32 ((UINTN)&Dwc3Reg->DCfg, ~DCFG_SPEED_MASK, DCFG_SPEED_SS);',
        """#ifdef R10D_WINPE_TEST
  MmioAndThenOr32 ((UINTN)&Dwc3Reg->DCfg, ~DCFG_SPEED_MASK, 0); // DT caps OTG at USB high speed.
#else
  MmioAndThenOr32 ((UINTN)&Dwc3Reg->DCfg, ~DCFG_SPEED_MASK, DCFG_SPEED_SS);
#endif""")
replace(usb / "UsbHcd.inf", "  UsbHcd.c\n", "  UsbHcd.c\n  R10dUsb.c\n")
shutil.copyfile(assets / "R10dUsb.c", usb / "R10dUsb.c")
shutil.copyfile(assets / "R10dUsb.h", usb / "R10dUsb.h")

replace(usb / "UsbHcd.inf", "  IoLib\n", "  IoLib\n  TimerLib\n  GpioLib\n")
