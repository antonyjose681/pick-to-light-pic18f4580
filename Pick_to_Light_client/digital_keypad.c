#include "main.h"
#include "digital_keypad.h"

void init_digital_keypad(void)
{
	/* Configure RC0..RC2 as inputs (leave RC3/RC4 untouched for I2C/EEPROM) */
	TRISC |= INPUT_PINS;

#ifdef BOARD_PICGENIOS
	/* PICGenios simulator push buttons: RB1 (INC), RB2 (CF/DEC), RB3 (ACK) */
	TRISBbits.TRISB1 = 1;
	TRISBbits.TRISB2 = 1;
	TRISBbits.TRISB3 = 1;
#endif
}

unsigned char read_digital_keypad(unsigned char detection_type)
{
	static unsigned char once = 1;
	unsigned char keys = (unsigned char)(KEY_PORT & INPUT_PINS);

#ifdef BOARD_PICGENIOS
	/* Active-low PICGenios board buttons (only when compiled for PICGenios) */
	if (!PORTBbits.RB1)
	{
		keys &= (unsigned char)(~0x01U); /* SWITCH1 (INC) */
	}
	if (!PORTBbits.RB2)
	{
		keys &= (unsigned char)(~0x02U); /* SWITCH2 (CF / DEC) */
	}
	if (!PORTBbits.RB3)
	{
		keys &= (unsigned char)(~0x04U); /* SWITCH3 (ACK) */
	}
#endif

	if (detection_type == STATE_CHANGE)
	{
		if ((keys != ALL_RELEASED) && once)
		{
			once = 0;
			return keys;
		}
		else if (keys == ALL_RELEASED)
		{
			once = 1;
		}
	}
	else if (detection_type == LEVEL)
	{
		return keys;
	}

	return NO_KEY;
}
