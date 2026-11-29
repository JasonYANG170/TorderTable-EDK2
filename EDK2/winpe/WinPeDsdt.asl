/* SPDX-License-Identifier: BSD-2-Clause-Patent */
#include <IndustryStandard/Acpi60.h>

DefinitionBlock ("DsdtTable.aml", "DSDT",
                 EFI_ACPI_6_0_DIFFERENTIATED_SYSTEM_DESCRIPTION_TABLE_REVISION,
                 "TORDER", "R10D    ", FixedPcdGet32 (PcdAcpiDefaultOemRevision)) {
    Scope (_SB) {
        include ("Cpu.asl")
        include ("Usb2.asl")
        include ("Usb3.asl")
    }
}
