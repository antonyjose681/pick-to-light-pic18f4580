#include "pic_specific.h"
#include "uart.h"

void init_uart(void)
{
	/* Configure RC7 (RX) as input and RC6 (TX) as output */
	RX_PIN = 1;
	TX_PIN = 0;

	/* TXSTA: Asynchronous, 8-bit, TX enabled, High Baud Rate (BRGH = 1) */
	TXSTAbits.CSRC  = 0;
	TXSTAbits.TX9   = 0;
	TXSTAbits.TXEN  = 1;
	TXSTAbits.SYNC  = 0;
	TXSTAbits.SENDB = 0;
	TXSTAbits.BRGH  = 1;
	TXSTAbits.TX9D  = 0;

	/* RCSTA: Serial port enabled, 8-bit, continuous receive enabled */
	RCSTAbits.SPEN  = 1;
	RCSTAbits.RX9   = 0;
	RCSTAbits.SREN  = 0;
	RCSTAbits.CREN  = 1;
	RCSTAbits.ADDEN = 0;

	/* BAUDCON: 8-bit baud rate generator (BRG16 = 0) */
	BAUDCONbits.SCKP  = 0;
	BAUDCONbits.BRG16 = 0;
	BAUDCONbits.WUE   = 0;
	BAUDCONbits.ABDEN = 0;

	/*
	 * Baud Rate @ Fosc = 20 MHz, BRGH = 1, BRG16 = 0:
	 *   SPBRG = 10  -> 113,636 bps (~115200, -1.36% error)
	 *   SPBRG = 64  -> 19,231 bps  (~19200)
	 *   SPBRG = 129 -> 9,615 bps   (~9600)
	 */
	SPBRG = 10;

	/* Polled UART operation: keep interrupts disabled */
	PIE1bits.TXIE = 0;
	PIE1bits.RCIE = 0;
}

void putch(unsigned char byte)
{
	while (!PIR1bits.TXIF)
	{
		;
	}
	TXREG = byte;
}

int puts(const char *s)
{
	while (*s != '\0')
	{
		putch((unsigned char)(*s++));
	}
	return 0;
}

unsigned char uart_data_ready(void)
{
	/* Recover from receive overrun error (clears lockup on hardware) */
	if (RCSTAbits.OERR)
	{
		RCSTAbits.CREN = 0;
		RCSTAbits.CREN = 1;
	}

	/* Discard framing error byte if present */
	if (RCSTAbits.FERR)
	{
		volatile unsigned char dummy = RCREG;
		(void)dummy;
		return 0;
	}

	return PIR1bits.RCIF;
}

unsigned char getch(void)
{
	while (!uart_data_ready())
	{
		;
	}
	return RCREG;
}
