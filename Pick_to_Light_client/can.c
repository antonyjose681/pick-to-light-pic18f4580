#include "pic_specific.h"
#include "can.h"
#include "main.h"

/* Global CAN payload buffer */
unsigned char can_payload[13];

/* Configure the ECAN module for 250 kbps @ Fosc = 20 MHz */
void init_can(void)
{
	unsigned int timeout;

#ifndef BOARD_PICGENIOS
	/* CAN_TX = RB2 (output), CAN_RX = RB3 (input) */
	TRISBbits.TRISB2 = 0;
	TRISBbits.TRISB3 = 1;
#endif

	/* Request Configuration mode via CANCON (CANSTAT is read-only) */
	CANCON = (CANCON & 0x1F) | 0x80;
	timeout = 5000U;
	while (((CANSTAT & 0xE0) != 0x80) && --timeout)
	{
		;
	}

	/* Legacy Mode 0 */
	ECANCON = 0x00;

	/*
	 * Bit Timing for exact 250 kbps @ Fosc = 20 MHz:
	 *   BRP = 1  -> TQ = 2 * (BRP + 1) / Fosc = 4 / 20 MHz = 0.2 us
	 *   SJW = 2 TQ (bits 7:6 = 01)           -> BRGCON1 = 0x41
	 *   SEG2PHTS = 1, SAM = 0,
	 *   Phase_Seg1 = 8 TQ (7), Prop = 7 TQ (6) -> BRGCON2 = 0xBE
	 *   Phase_Seg2 = 4 TQ (3)                -> BRGCON3 = 0x03
	 *   Total = 1(Sync) + 7(Prop) + 8(PS1) + 4(PS2) = 20 TQ = 4.0 us (250 kbps)
	 *   Sample Point = (1 + 7 + 8) / 20 = 80.0%
	 */
	BRGCON1 = 0x41;
	BRGCON2 = 0xBE;
	BRGCON3 = 0x03;

	/* Enable Acceptance Filter 0 */
	RXFCON0 = 0x01;

	/* Acceptance Filter 0: Standard Identifier 0x35E */
	RXF0EIDH = 0x00;
	RXF0EIDL = 0x00;
	RXF0SIDH = CAN_SIDH_VAL;
	RXF0SIDL = CAN_SIDL_VAL;

	/* Acceptance Mask 0: Match all 11 standard ID bits */
	RXM0EIDH = 0x00;
	RXM0EIDL = 0x00;
	RXM0SIDH = 0xFF;
	RXM0SIDL = 0xE0;

	/* Request Normal Operation mode */
	CANCON = (CANCON & 0x1F) | 0x00;
	timeout = 5000U;
	while (((CANSTAT & 0xE0) != 0x00) && --timeout)
	{
		;
	}

	/* Receive only valid Standard Identifier messages matching filter 0 */
	RXB0CON = 0x20;
}

/* Poll RXB0 for an incoming CAN message */
unsigned char can_receive(void)
{
	if (RXB0CONbits.RXFUL)
	{
		can_payload[EIDH] = RXB0EIDH;
		can_payload[EIDL] = RXB0EIDL;
		can_payload[SIDH] = RXB0SIDH;
		can_payload[SIDL] = RXB0SIDL;
		can_payload[DLC]  = RXB0DLC;
		can_payload[D0]   = RXB0D0;
		can_payload[D1]   = RXB0D1;
		can_payload[D2]   = RXB0D2;
		can_payload[D3]   = RXB0D3;
		can_payload[D4]   = RXB0D4;
		can_payload[D5]   = RXB0D5;
		can_payload[D6]   = RXB0D6;
		can_payload[D7]   = RXB0D7;

		RXB0CONbits.RXFUL = 0;
		PIR3bits.RXB0IF = 0;

		return TRUE;
	}

	return FALSE;
}

/* Transmit an 8-byte CAN message via TXB0 */
void can_transmit(const unsigned char payload[])
{
	unsigned int timeout = 5000U;

	/* Wait until previous transmission completes (bounded for simulator safety) */
	while (TXB0CONbits.TXREQ && --timeout)
	{
		;
	}

	TXB0EIDH = payload[EIDH];
	TXB0EIDL = payload[EIDL];

	TXB0SIDH = payload[SIDH];
	TXB0SIDL = payload[SIDL];

	TXB0DLC  = payload[DLC];
	TXB0D0   = payload[D0];
	TXB0D1   = payload[D1];
	TXB0D2   = payload[D2];
	TXB0D3   = payload[D3];
	TXB0D4   = payload[D4];
	TXB0D5   = payload[D5];
	TXB0D6   = payload[D6];
	TXB0D7   = payload[D7];

	/* Trigger transmission */
	TXB0CONbits.TXREQ = 1;
}
