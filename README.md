# TorderTable-EDK2

Torder R10D 平板的 EDK2 UEFI 固件适配，提供 UEFI Shell 和 Windows ARM64 WinPE 引导。

## 设备信息

- 处理器为 Rockchip RK3566，内存为 4 GB LPDDR3。
- 板级 DDR 初始化使用 780 MHz 配置。
- 调试串口波特率为 1500000。

## 构建

### GitHub Actions

手动运行 **Build R10D UEFI**。工作流下载固定的 780 MHz DDR 文件和 `build-inputs-v1` 的 R10D DTB，核验哈希后生成 UEFI Shell 和 WinPE 引导固件。

### 本地构建

在 Linux 或 WSL Ubuntu 中使用 ARM64 交叉工具链。构建脚本基于固定的 quartz64_uefi v2.0 源码。将 `EDK2/inputs/SHA256SUMS` 所列 DDR 文件和 R10D DTB 放到 `EDK2/inputs/`。 [quartz64_uefi v2.0](https://github.com/jaredmcneill/quartz64_uefi/tree/v2.0) · [Armbian 780 MHz DDR 文件](https://github.com/armbian/rkbin/blob/98f106532c684c1741c10d027566bfd3662a4698/rk35/rk3568_ddr_780MHz_v1.10.bin) · [R10D DTB](https://github.com/JasonYANG170/TorderTable-EDK2/releases/tag/build-inputs-v1)

~~~bash
bash EDK2/build.sh
bash EDK2/build-winpe.sh --xhci-only-acpi
~~~

第一条命令生成 UEFI Shell 固件。第二条生成带 R10D 内屏和 USB 引导适配的 WinPE 固件。构建 ARM64 WinPE 安装介质时需另行准备微软 ADK 和 WinPE 扩展，脚本校验 WinPE 内部版本为 25398。 [Windows ADK](https://learn.microsoft.com/windows-hardware/get-started/adk-install)

## RKDevTool 烧录

- UEFI Shell 固件为 `EDK2/output/Torder-R10D-EDK2-UEFI-Shell-780MHz.img`。
- WinPE 引导固件为 `EDK2/output/winpe/xhci-only-acpi/Torder-R10D-EDK2-WinPE-780MHz-XHCI-ACPI.img`。

Actions 也提供这两个 16 MiB RAW 固件。平板进入 MASKROM 后，在 RKDevTool「下载镜像」页用 R10D 的完整 RAM Loader 填写 `LoaderToDDR`（`0xCCCCCCCC`），并用选定的 UEFI 固件填写 `Image`（`0x00000000`）。保持存储列为空并勾选「强制按地址写」。烧录会覆盖 eMMC 的分区表和启动区。

## 系统引导

R10D 已进入 UEFI Shell、ARM64 WinPE 命令行和 Windows 11 安装界面。Windows 11 ARM64 专业版的外置盘直启仍停在 `INACCESSIBLE_BOOT_DEVICE`。

WinPE 安装介质单独写入 USB 启动盘，再由 UEFI 引导。

~~~bash
bash EDK2/build-winpe-media.sh /path/to/WinPE/arm64
~~~
