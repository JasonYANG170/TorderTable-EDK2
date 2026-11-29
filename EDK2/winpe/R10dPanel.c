/* SPDX-License-Identifier: BSD-2-Clause-Patent */
#include "DisplayDxe.h"
#include <IndustryStandard/Rk356x.h>
#include <IndustryStandard/Rk356xCru.h>
#include <Library/CruLib.h>
#include <Library/GpioLib.h>
#include <Library/TimerLib.h>
#include "R10dPanel.h"
#include "R10dPanelSequence.h"

#define DSI0              0xFE060000U
#define DPHY0             0xFE850000U
#define PANEL_PWM         0xFE700020U
#define CRU_SOFTRST(n)    (CRU_BASE + 0x400 + 4 * (n))
#define GRF_HIWORD(m, v)   (((UINT32)(m) << 16) | (v))

#define DSI_VERSION       (DSI0 + 0x00)
#define DSI_PWR           (DSI0 + 0x04)
#define DSI_CLKMGR        (DSI0 + 0x08)
#define DSI_DPI_VCID      (DSI0 + 0x0c)
#define DSI_DPI_COLOR     (DSI0 + 0x10)
#define DSI_DPI_POL       (DSI0 + 0x14)
#define DSI_PACKET_CFG    (DSI0 + 0x2c)
#define DSI_MODE          (DSI0 + 0x34)
#define DSI_VIDEO_CFG     (DSI0 + 0x38)
#define DSI_PACKET_SIZE   (DSI0 + 0x3c)
#define DSI_HSA           (DSI0 + 0x48)
#define DSI_HBP           (DSI0 + 0x4c)
#define DSI_HLINE         (DSI0 + 0x50)
#define DSI_VSA           (DSI0 + 0x54)
#define DSI_VBP           (DSI0 + 0x58)
#define DSI_VFP           (DSI0 + 0x5c)
#define DSI_VACTIVE       (DSI0 + 0x60)
#define DSI_CMD_CFG       (DSI0 + 0x68)
#define DSI_CMD_HEADER    (DSI0 + 0x6c)
#define DSI_CMD_STATUS    (DSI0 + 0x74)
#define DSI_TIMEOUT       (DSI0 + 0x78)
#define DSI_LPCLK         (DSI0 + 0x94)
#define DSI_TMR_LPCLK     (DSI0 + 0x98)
#define DSI_TMR           (DSI0 + 0x9c)
#define DSI_PHY_RSTZ      (DSI0 + 0xa0)
#define DSI_PHY_IF        (DSI0 + 0xa4)
#define DSI_PHY_STATUS    (DSI0 + 0xb0)
#define DSI_PHY_TEST      (DSI0 + 0xb4)
#define DSI_TMR_READ      (DSI0 + 0xf4)

STATIC BOOLEAN mPanelReady;

STATIC BOOLEAN
WaitForBits (UINTN Address, UINT32 Mask, UINT32 Expected)
{
  UINTN Poll;

  for (Poll = 0; Poll < 2000; ++Poll) {
    if ((MmioRead32 (Address) & Mask) == Expected) {
      return TRUE;
    }
    MicroSecondDelay (10);
  }

  DEBUG ((DEBUG_ERROR, "R10D DSI: timeout at %x (status %x)\n",
          Address, MmioRead32 (Address)));
  return FALSE;
}

STATIC VOID
PhyUpdate (UINTN Bank, UINTN Register, UINT32 Mask, UINT32 Value)
{
  MmioAndThenOr32 (DPHY0 + 4 * (32 * Bank + Register), ~Mask, Value);
}

STATIC VOID
R10dStartDphy (VOID)
{
  UINTN Lane;

  // 24 MHz / 2 times 37 gives the 444 Mbps lane rate observed in stock U-Boot.
  PhyUpdate (0, 0x00, 0x83, 0x01);
  PhyUpdate (7, 0x03, 0x07, 0x01);
  PhyUpdate (0, 0x03, 0x3f, 1);
  PhyUpdate (0, 0x04, 0xff, 37);
  PhyUpdate (0, 0x08, BIT5, BIT5);
  PhyUpdate (0, 0x0b, 0x0f, 0x0f);
  PhyUpdate (0, 0x01, BIT1 | BIT0, 0);
  PhyUpdate (0, 0x01, BIT2, BIT2);
  MicroSecondDelay (1);
  PhyUpdate (0, 0x01, BIT2, 0);
  PhyUpdate (1, 0x00, BIT0, 0);
  MicroSecondDelay (1);
  PhyUpdate (1, 0x00, BIT0, BIT0);

  // INNO D-PHY RK3568 timing values for the 400–500 Mbps band.
  for (Lane = 2; Lane <= 6; ++Lane) {
    PhyUpdate (Lane, 0x05, 0x3f, 0x03);
    PhyUpdate (Lane, 0x06, 0xff, 0x7c);
    PhyUpdate (Lane, 0x07, 0x3f, Lane == 2 ? 0x1b : 0x07);
    PhyUpdate (Lane, 0x08, 0x7f, 0x08);
    PhyUpdate (Lane, 0x09, 0x1f, 6); // 100 ns, byte clock 55.5 MHz.
    PhyUpdate (Lane, 0x0a, 0x0f, 10);
    PhyUpdate (Lane, 0x0c, 0x03, 3);
    PhyUpdate (Lane, 0x0d, 0xff, 0xff);
    PhyUpdate (Lane, 0x0e, 0x0f, 1);
    PhyUpdate (Lane, 0x10, 0x1f, 4);
    PhyUpdate (Lane, 0x11, 0x3f, 1);
    PhyUpdate (Lane, 0x12, 0x1f, 5);
  }

  PhyUpdate (0, 0x00, 0x7c, 0x7c);
}

STATIC EFI_STATUS
R10dSendPanelCommands (VOID)
{
  UINTN Offset;
  UINT8 Type;
  UINT8 Length;
  UINT32 Header;

  for (Offset = 0; Offset < sizeof (mR10dPanelSequence);) {
    Type = mR10dPanelSequence[Offset];
    Length = mR10dPanelSequence[Offset + 2];
    Header = Type | ((UINT32)mR10dPanelSequence[Offset + 3] << 8);
    if (Length == 2) {
      Header |= (UINT32)mR10dPanelSequence[Offset + 4] << 16;
    }

    if (!WaitForBits (DSI_CMD_STATUS, BIT1, 0)) {
      return EFI_TIMEOUT;
    }

    MmioWrite32 (DSI_CMD_HEADER, Header);
    if (!WaitForBits (DSI_CMD_STATUS, BIT2 | BIT0, BIT2 | BIT0)) {
      return EFI_TIMEOUT;
    }

    MicroSecondDelay (1000U * mR10dPanelSequence[Offset + 1]);
    Offset += 3 + Length;
  }

  return EFI_SUCCESS;
}

STATIC VOID
R10dPanelPower (BOOLEAN Enable)
{
  // Enable is GPIO3_B1 active high, reset is GPIO3_C3 active low.
  GpioPinWrite (3, GPIO_PIN_PB1, Enable);
  GpioPinWrite (3, GPIO_PIN_PC3, FALSE);
  GpioPinSetFunction (3, GPIO_PIN_PB1, 0);
  GpioPinSetFunction (3, GPIO_PIN_PC3, 0);
  GpioPinSetDirection (3, GPIO_PIN_PB1, GPIO_PIN_OUTPUT);
  GpioPinSetDirection (3, GPIO_PIN_PC3, GPIO_PIN_OUTPUT);

  if (Enable) {
    MicroSecondDelay (40000);
    GpioPinWrite (3, GPIO_PIN_PC3, TRUE);
    MicroSecondDelay (20000);
  }
}

EFI_STATUS
R10dPanelPrepare (VOID)
{
  EFI_STATUS Status;

  if (mPanelReady) {
    return EFI_SUCCESS;
  }

  // VOP0, its bus, DSI0 APB, PHY0 APB and the 24 MHz PHY reference.
  MmioWrite32 (CRU_GATE_CON (20), GRF_HIWORD (0x747, 0));
  CruEnableClock (21, 6);
  CruEnableClock (31, 6);
  CruEnableClock (33, 14);
  PmuCruEnableClock (2, 3);
  MmioWrite32 (PMUCRU_PMUCLKSEL_CON (8), GRF_HIWORD (BIT2, BIT2));

  // Power up the VO domain and release its bus idle request.
  MmioWrite32 (PMU_BASE + 0xa0, GRF_HIWORD (BIT7, 0));
  if (!WaitForBits (PMU_BASE + 0x98, BIT7, 0)) {
    return EFI_TIMEOUT;
  }
  MmioWrite32 (PMU_BASE + 0x50, GRF_HIWORD (BIT4, 0));
  if (!WaitForBits (PMU_BASE + 0x60, BIT4, 0) ||
      !WaitForBits (PMU_BASE + 0x68, BIT4, 0)) {
    return EFI_TIMEOUT;
  }

  MmioWrite32 (CRU_SOFTRST (17), GRF_HIWORD (BIT0, 0));
  MmioWrite32 (CRU_SOFTRST (27), GRF_HIWORD (BIT11, 0));
  MmioWrite32 (SYS_GRF + 0x368, GRF_HIWORD (0xf8f5, 0));
  MmioWrite32 (DSI_PWR, 0);
  MmioWrite32 (DSI_PHY_RSTZ, 0);
  MmioWrite32 (DSI_PHY_TEST, 1);
  MmioWrite32 (DSI_PHY_TEST, 0);
  MmioWrite32 (DSI_CLKMGR, (10U << 8) | 3U);
  MmioWrite32 (DSI_DPI_VCID, 0);
  MmioWrite32 (DSI_DPI_COLOR, 5); // RGB888.
  MmioWrite32 (DSI_DPI_POL, BIT2 | BIT1);
  MmioWrite32 (DSI_PACKET_CFG, BIT4 | BIT3 | BIT2);
  MmioWrite32 (DSI_MODE, 1);
  MmioWrite32 (DSI_VIDEO_CFG, 0x3f02); // Burst mode with LP during blanking.
  MmioWrite32 (DSI_PACKET_SIZE, 800);
  MmioWrite32 (DSI_HSA, 15);
  MmioWrite32 (DSI_HBP, 15);
  MmioWrite32 (DSI_HLINE, 708); // ceil(854 * 55.5 / 67).
  MmioWrite32 (DSI_VSA, 4);
  MmioWrite32 (DSI_VBP, 8);
  MmioWrite32 (DSI_VFP, 24);
  MmioWrite32 (DSI_VACTIVE, 1280);
  MmioWrite32 (DSI_CMD_CFG, BIT17 | BIT16);
  MmioWrite32 (DSI_TIMEOUT, (1000U << 16) | 1000U);
  MmioWrite32 (DSI_TMR_LPCLK, (0x40U << 16) | 0x40U);
  if ((MmioRead32 (DSI_VERSION) & 0xffffff00U) >= 0x31333100U) {
    MmioWrite32 (DSI_TMR, (0x14U << 16) | 0x10U);
    MmioWrite32 (DSI_TMR_READ, 10000);
  } else {
    MmioWrite32 (DSI_TMR, (0x14U << 24) | (0x10U << 16) | 10000U);
  }

  MmioWrite32 (DSI_PHY_IF, (0x20U << 8) | 3U);
  R10dStartDphy ();
  MmioWrite32 (DSI_PHY_RSTZ, 0x0f);
  if (!WaitForBits (DSI_PHY_STATUS, BIT0 | BIT2, BIT0 | BIT2)) {
    return EFI_TIMEOUT;
  }
  MmioWrite32 (DSI_PWR, 1);
  R10dPanelPower (TRUE);
  Status = R10dSendPanelCommands ();
  if (EFI_ERROR (Status)) {
    R10dPanelPower (FALSE);
    return Status;
  }

  DEBUG ((DEBUG_INFO, "R10D DSI: panel commands complete\n"));
  mPanelReady = TRUE;
  return EFI_SUCCESS;
}

VOID
R10dPanelEnableVideo (VOID)
{
  MmioWrite32 (DSI_PWR, 0);
  MmioWrite32 (DSI_MODE, 0);
  MmioWrite32 (DSI_LPCLK, BIT1 | BIT0);
  MmioWrite32 (DSI_PWR, 1);
  MicroSecondDelay (120000);

  // PWM1 on GPIO3_C4. A 24 MHz source gives 600 counts at 40 kHz.
  CruEnableClock (31, 10);
  CruEnableClock (31, 11);
  MmioWrite32 (CRU_CLKSEL_CON (72), GRF_HIWORD (3U << 8, 1U << 8));
  GpioPinSetFunction (3, GPIO_PIN_PC4, 1);
  MmioWrite32 (PANEL_PWM + 0x0c, 0);
  MmioWrite32 (PANEL_PWM + 0x04, 600);
  MmioWrite32 (PANEL_PWM + 0x08, 240);
  MmioWrite32 (PANEL_PWM + 0x0c, BIT3 | BIT1 | BIT0);
  DEBUG ((DEBUG_INFO, "R10D DSI: 800x1280 GOP, backlight enabled\n"));
}
