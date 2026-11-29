# SPDX-License-Identifier: BSD-2-Clause-Patent

[Defines]
  PLATFORM_NAME           = Torder-R10D
  PLATFORM_GUID           = E2649F4D-88BC-4680-8AC5-4ECD7A74DF62
  PLATFORM_VERSION        = 0.1
  DSC_SPECIFICATION       = 0x0001001A
  OUTPUT_DIRECTORY        = Build/$(PLATFORM_NAME)
  SUPPORTED_ARCHITECTURES = AARCH64
  BUILD_TARGETS           = DEBUG|RELEASE
  SKUID_IDENTIFIER        = DEFAULT
  FLASH_DEFINITION        = Platform/Rockchip/Rk356x/Rk356x.fdf
  BOARD_DXE_FV_COMPONENTS = Platform/Torder/Torder-R10D/Torder-R10D.fdf.inc
  DEFINE R10D_SHELL_TEST  = TRUE
  DEFINE DEBUG_PRINT_ERROR_LEVEL = 0x8000004F

!include MdePkg/MdeLibs.dsc.inc
!include ../../Rockchip/Rk356x/Rk356x.dsc.inc

[PcdsFixedAtBuild.common]
  gRk356xTokenSpaceGuid.PcdPlatformName|"Torder R10D"
  gRk356xTokenSpaceGuid.PcdPlatformVendorName|"Torder"
  gRk356xTokenSpaceGuid.PcdFamilyName|"R10D"
  gRk356xTokenSpaceGuid.PcdCpuName|"Rockchip RK3566 (Cortex-A55)"
  gRk356xTokenSpaceGuid.PcdMemoryVendorName|"Unknown"
  gEfiMdeModulePkgTokenSpaceGuid.PcdSerialBaudRate|1500000
  gEfiMdeModulePkgTokenSpaceGuid.PcdEmuVariableNvModeEnable|TRUE
  gArmTokenSpaceGuid.PcdUefiShellDefaultBootEnable|TRUE
  # Base required by the shared PCI segment library. The host bridge is omitted.
  gEfiMdePkgTokenSpaceGuid.PcdPciExpressBaseAddress|0x0000000300000000
