#include "main.h"

void write_internal_eeprom(unsigned char address, unsigned char data)
{
	unsigned char gie_state;
	unsigned int timeout = 10000U;

	EEADR  = address;
	EEDATA = data;

	/* Select data EEPROM memory */
	EECON1bits.EEPGD = 0;
	EECON1bits.CFGS  = 0;
	EECON1bits.WREN  = 1;

	/* Preserve GIE state across required atomic unlock sequence */
	gie_state = INTCONbits.GIE;
	INTCONbits.GIE = 0;

	EECON2 = 0x55;
	EECON2 = 0xAA;
	EECON1bits.WR = 1;

	INTCONbits.GIE = gie_state;

	/* Wait for EEPROM write completion (bounded for simulator compatibility) */
	while (EECON1bits.WR && --timeout)
	{
		;
	}

	EECON1bits.WREN = 0;
	PIR2bits.EEIF = 0;
}

unsigned char read_internal_eeprom(unsigned char address)
{
	EEADR = address;

	EECON1bits.WREN  = 0;
	EECON1bits.EEPGD = 0;
	EECON1bits.CFGS  = 0;
	EECON1bits.RD    = 1;

	return EEDATA;
}
