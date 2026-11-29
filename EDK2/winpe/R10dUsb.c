/* SPDX-License-Identifier: BSD-2-Clause-Patent */
#include <Base.h>
#include <IndustryStandard/Rk356x.h>
#include <IndustryStandard/Rk356xCru.h>
#include <Library/DebugLib.h>
#include <Library/GpioLib.h>
#include <Library/IoLib.h>
#include <Library/TimerLib.h>
#include "R10dUsb.h"

VOID
R10dInitHostPower (VOID)
{
  UINTN Poll;

  // Enable the USB host bus clocks before touching the switches or controllers.
  MmioWrite32 (CRU_GATE_CON (10), (BIT0 | BIT8 | BIT9 | BIT10) << 16);
  MmioWrite32 (CRU_GATE_CON (16), (BIT1 | BIT2 | BIT12 | BIT13 | BIT14 | BIT15) << 16);
  MmioWrite32 (CRU_GATE_CON (31), BIT6 << 16);
  MmioWrite32 (PMU_BASE + 0xa0, BIT8 << 16);
  for (Poll = 0; Poll < 2000 && (MmioRead32 (PMU_BASE + 0x98) & BIT8) != 0; ++Poll) {
    MicroSecondDelay (10);
  }
  if (Poll < 2000) {
    MmioWrite32 (PMU_BASE + 0x50, BIT11 << 16);
    for (Poll = 0; Poll < 2000 && (MmioRead32 (PMU_BASE + 0x68) & BIT11) != 0; ++Poll) {
      MicroSecondDelay (10);
    }
  }
  if (Poll == 2000) {
    DEBUG ((DEBUG_WARN, "R10D USB: PIPE power domain not ready\n"));
  }

  // Drive only the fixed host VBUS rails. The RK817 OTG switch is not forced.
  GpioPinWrite (3, GPIO_PIN_PB7, TRUE);
  GpioPinWrite (3, GPIO_PIN_PC0, TRUE);
  GpioPinSetFunction (3, GPIO_PIN_PB7, 0);
  GpioPinSetFunction (3, GPIO_PIN_PC0, 0);
  GpioPinSetDirection (3, GPIO_PIN_PB7, GPIO_PIN_OUTPUT);
  GpioPinSetDirection (3, GPIO_PIN_PC0, GPIO_PIN_OUTPUT);
  MicroSecondDelay (20000);
  DEBUG ((DEBUG_INFO, "R10D USB: fixed host rails enabled\n"));
}
